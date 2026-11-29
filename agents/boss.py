"""Boss — agente orquestrador do sistema NBRLux."""

import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from agents.base import BaseAgent, MODEL_HAIKU
from core.approval_queue import ApprovalQueue
from core.audit import AuditLogger
from core.cost_tracker import cost_tracker
from core.exceptions import AgentNotFound, DailyCostLimitExceeded

logger = logging.getLogger(__name__)

# Mapa de domínios → agent_id para encaminhamento
AGENT_DOMAINS = {
    "obras": (
        "projecto, obra, orçamento, material, encomenda, fornecedor, planta, "
        "memória descritiva, caderno de encargos, adjudicação, prazo de obra"
    ),
    "empresa": (
        "equipa, colaborador, recrutamento, viatura, frota, combustível, "
        "problema do dia, ausência, substituição, contrato de trabalho"
    ),
    "scie": (
        "incêndio, SCIE, extintor, sprinkler, central de incêndio, RJ-SCIE, "
        "inspeção SCIE, manutenção de incêndio, ANPC"
    ),
    "renovaveis": (
        "solar, fotovoltaico, painel solar, UPAC, UPP, carregador VE, "
        "veículo eléctrico, DGEG, condomínio solar, autoconsumo"
    ),
    "concursos": (
        "concurso público, ajuste directo, Base.gov, obra pública, "
        "concurso de serviços, CPV, procedimento concursal"
    ),
    "digital": (
        "redes sociais, publicação, LinkedIn, Instagram, marketing, "
        "conteúdo, post, marca, comunicação externa"
    ),
    "direcao": (
        "financeiro, faturação, margem, lucro, comparação de fornecedores, "
        "resumo financeiro, tesouraria, KPI, dashboard"
    ),
}


class BossAgent(BaseAgent):
    """Orquestrador central — recebe mensagens, classifica e encaminha."""

    agent_id = "boss"
    allowed_read_scopes = ["*"]
    allowed_write_scopes = []
    default_model = MODEL_HAIKU

    def __init__(self) -> None:
        super().__init__()
        self._agents: dict[str, BaseAgent] = {}

    def register_agent(self, agent: BaseAgent) -> None:
        """Regista um agente especializado para encaminhamento."""
        self._agents[agent.agent_id] = agent

    def route(self, message: str, user_id: str) -> str:
        """Classifica a mensagem e encaminha para o agente correcto."""
        agent_id = self._classify(message)

        if agent_id and agent_id in self._agents:
            agent = self._agents[agent_id]
            logger.info(f"Boss → encaminha para '{agent_id}': {message[:60]}...")
            try:
                return agent.handle(message, user_id)
            except DailyCostLimitExceeded as e:
                return str(e)
            except Exception as e:
                logger.error(f"Erro no agente '{agent_id}': {e}", exc_info=True)
                return (
                    f"O agente de {agent_id} encontrou um erro. "
                    f"Vou tentar de forma mais simples."
                )
        else:
            # Resposta directa do Boss para questões gerais
            return self.handle(message, user_id)

    def _classify(self, message: str) -> Optional[str]:
        """Usa Haiku para classificar qual o agente destino."""
        domains_text = "\n".join(
            f"- {aid}: {desc}" for aid, desc in AGENT_DOMAINS.items()
        )
        prompt = f"""Analisa a seguinte mensagem e determina qual o agente mais adequado.

AGENTES DISPONÍVEIS:
{domains_text}

MENSAGEM: {message}

Responde APENAS com o nome do agente (uma palavra): obras, empresa, scie, renovaveis, concursos, digital ou direcao.
Se a mensagem for uma saudação, pergunta geral ou não se encaixa em nenhum agente, responde: geral"""

        try:
            result = self.call_claude(prompt, max_tokens=20)
            agent_id = result.strip().lower().split()[0]
            if agent_id in AGENT_DOMAINS:
                return agent_id
            return None
        except Exception as e:
            logger.error(f"Erro na classificação: {e}")
            return None

    def handle(self, message: str, user_id: str) -> str:
        """Resposta directa do Boss para questões gerais."""
        context = self._build_context_summary()
        prompt = f"""Contexto actual da empresa:
{context}

Mensagem do utilizador: {message}

Responde de forma concisa e útil. Se precisares de um agente especializado, diz qual."""
        return self.call_claude(prompt, max_tokens=512)

    def daily_digest(self) -> str:
        """Resumo diário para enviar às 07:30."""
        queue = ApprovalQueue()
        audit = AuditLogger()

        pending = queue.get_pending()
        daily_cost = audit.get_daily_cost()
        cost_summary = cost_tracker.summary()

        try:
            active_projects = self.memory.get_active_projects()
            projects_text = "\n".join(
                f"  • {p['name']} ({p['status']}, cliente: {p.get('client','?')})"
                for p in active_projects[:5]
            )
        except Exception:
            projects_text = "  (não disponível)"

        # Prazos SCIE urgentes (próximos 30 dias)
        from core.database import get_db
        from datetime import date
        cutoff = (date.today() + timedelta(days=30)).isoformat()
        with get_db() as conn:
            scie_urgent = conn.execute(
                "SELECT client, inspection_type, next_due FROM scie_schedules "
                "WHERE next_due <= ? ORDER BY next_due LIMIT 5",
                (cutoff,),
            ).fetchall()

        scie_text = "\n".join(
            f"  • {r['client']} — {r['inspection_type']} até {r['next_due']}"
            for r in scie_urgent
        ) or "  Nenhum prazo urgente."

        digest_prompt = f"""Cria um resumo diário da NBRLux com base nestes dados:

APROVAÇÕES PENDENTES: {len(pending)} item(s)
{chr(10).join(f"  • [{p['priority']}] {p['action_title']}" for p in pending[:5]) if pending else "  Nenhuma pendente."}

OBRAS ACTIVAS:
{projects_text or "  Nenhuma."}

PRAZOS SCIE PRÓXIMOS (30 dias):
{scie_text}

CUSTO DE API ONTEM: ${daily_cost:.4f} (limite: ${cost_summary['daily_limit_usd']:.2f})

Formato: resumo conciso em 3-5 pontos de acção para o Bruno. Tom directo. Datas no formato DD/MM/AAAA."""

        try:
            return self.call_claude(digest_prompt, max_tokens=600)
        except Exception as e:
            logger.error(f"Erro ao gerar digest diário: {e}")
            return (
                f"📋 Resumo diário — {datetime.now().strftime('%d/%m/%Y')}\n"
                f"• {len(pending)} aprovação(ões) pendente(s)\n"
                f"• Custo de API ontem: ${daily_cost:.4f}\n"
                f"• (Erro ao gerar resumo completo: {e})"
            )

    def _build_context_summary(self) -> str:
        """Constrói um resumo de contexto para o Boss."""
        try:
            facts = self.memory.get_all_facts_for_context()
            lines = []
            for category, items in facts.items():
                if items:
                    lines.append(f"{category.upper()}:")
                    for item in items[:3]:
                        lines.append(f"  {item.get('key','')}: {item.get('value','')}")
            return "\n".join(lines) if lines else "Memória empresarial vazia."
        except Exception:
            return "Memória empresarial não disponível."
