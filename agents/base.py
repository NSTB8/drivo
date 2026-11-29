"""Classe base para todos os agentes do sistema NBRLux."""

import time
import logging
from abc import ABC, abstractmethod
from typing import Optional

import anthropic

from config.settings import settings
from core.memory import SharedMemory
from core.approval_queue import ApprovalQueue
from core.audit import AuditLogger
from core.cost_tracker import cost_tracker, calculate_cost
from core.exceptions import (
    ApprovalRequired,
    DailyCostLimitExceeded,
    IrreversibleActionBlocked,
)

logger = logging.getLogger(__name__)

# Modelos disponíveis
MODEL_HAIKU = "claude-haiku-3-5-20241022"
MODEL_SONNET = "claude-sonnet-4-5"

# Contexto da empresa — colocado em cache para reduzir custo
_COMPANY_CONTEXT_CACHE: Optional[str] = None

# System prompt base — incluído em todos os agentes
BASE_SYSTEM_PROMPT = """És um agente de IA que apoia a operação da NBRLux Unipessoal Lda., \
uma empresa de instalações técnicas (eletricidade, telecomunicações, SCIE, domótica, \
carregamento de VE, solar, segurança eletrónica) sediada em Braga, Portugal.

REGRA FUNDAMENTAL E NÃO NEGOCIÁVEL:
NUNCA executes acções irreversíveis directamente.
Toda a acção que afecte sistemas externos, envie comunicações, modifique dados de \
terceiros, faça encomendas, submeta documentos ou publique conteúdo DEVE ser submetida \
à fila de aprovação humana. Os agentes preparam e recomendam; os humanos executam.

Responde sempre em português europeu, de forma directa e profissional."""


class BaseAgent(ABC):
    """Classe base com controlo de permissões, auditoria e custo.

    Cada agente especializado herda desta classe. Nenhum agente deve
    chamar a API Claude directamente — usa sempre call_claude().
    """

    agent_id: str
    allowed_read_scopes: list[str]
    allowed_write_scopes: list[str]
    default_model: str = MODEL_HAIKU

    def __init__(self) -> None:
        self.memory = SharedMemory(self.agent_id)
        self.queue = ApprovalQueue()
        self.audit = AuditLogger()
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def call_claude(
        self,
        prompt: str,
        system: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 2048,
        use_company_context: bool = True,
    ) -> str:
        """Chama a API Claude com controlo de custo, auditoria e caching.

        Lança DailyCostLimitExceeded se o limite diário seria excedido.
        """
        effective_model = model or self.default_model
        full_system = BASE_SYSTEM_PROMPT

        if system:
            full_system = f"{BASE_SYSTEM_PROMPT}\n\n{system}"

        # Estimativa de custo antes de fazer a chamada
        estimated_tokens = len(prompt) // 4 + len(full_system) // 4
        from core.cost_tracker import calculate_cost
        estimated_cost = calculate_cost(effective_model, estimated_tokens, 500).cost_usd

        if cost_tracker.would_exceed_limit(estimated_cost):
            raise DailyCostLimitExceeded(
                cost_tracker.get_daily_total(),
                settings.max_daily_cost_usd,
            )

        start_ms = int(time.time() * 1000)
        try:
            # Construir mensagens com suporte a caching do system prompt
            messages = [{"role": "user", "content": prompt}]

            response = self._client.messages.create(
                model=effective_model,
                max_tokens=max_tokens,
                system=[
                    {
                        "type": "text",
                        "text": full_system,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=messages,
            )

            duration_ms = int(time.time() * 1000) - start_ms

            usage = response.usage
            tokens_in = usage.input_tokens
            tokens_out = usage.output_tokens
            tokens_cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
            tokens_cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0

            call_cost = calculate_cost(
                effective_model, tokens_in, tokens_out,
                tokens_cache_write, tokens_cache_read,
            )
            cost_tracker.record(self.agent_id, call_cost)

            self.audit.log(
                agent_id=self.agent_id,
                action_type="claude_call",
                description=f"Chamada ao modelo {effective_model}",
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                tokens_cache=tokens_cache_read,
                model=effective_model,
                cost_usd=call_cost.cost_usd,
                duration_ms=duration_ms,
                success=True,
            )

            return response.content[0].text

        except DailyCostLimitExceeded:
            raise
        except Exception as e:
            duration_ms = int(time.time() * 1000) - start_ms
            self.audit.log(
                agent_id=self.agent_id,
                action_type="claude_call",
                description=f"ERRO na chamada ao modelo {effective_model}: {type(e).__name__}",
                model=effective_model,
                duration_ms=duration_ms,
                success=False,
                error_code=type(e).__name__,
            )
            raise

    def request_approval(
        self,
        action_type: str,
        title: str,
        description: str,
        payload: dict,
        priority: int = 1,
        expires_hours: float = 48.0,
        requester: str = "agente",
    ) -> None:
        """Submete uma acção para aprovação humana e lança ApprovalRequired.

        Este é o único caminho legítimo para acções irreversíveis.
        Lança sempre ApprovalRequired — o caller deve tratar esta excepção.
        """
        approval_id = self.queue.create(
            agent_id=self.agent_id,
            action_type=action_type,
            action_title=title,
            action_description=description,
            payload=payload,
            requester=requester,
            priority=priority,
            expires_hours=expires_hours,
        )

        self.audit.log(
            agent_id=self.agent_id,
            action_type="approval_requested",
            description=f"Acção submetida para aprovação: {title}",
            payload={"approval_id": approval_id, "action_type": action_type},
        )

        raise ApprovalRequired(approval_id=approval_id, action_title=title)

    def _block_irreversible(self, action: str) -> None:
        """Bloqueia e regista tentativa de acção irreversível sem aprovação.

        Deve ser chamado em qualquer método que tentasse executar
        directamente uma acção irreversível.
        """
        self.audit.log_blocked_action(
            agent_id=self.agent_id,
            action_attempted=action,
        )
        raise IrreversibleActionBlocked(action=action, agent_id=self.agent_id)

    @abstractmethod
    def handle(self, message: str, user_id: str) -> str:
        """Processa uma mensagem e retorna a resposta."""
        ...
