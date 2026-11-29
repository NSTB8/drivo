"""Agente Renováveis e Carregamento de VE."""

import logging
from datetime import date, timedelta

from agents.base import BaseAgent, MODEL_HAIKU
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)


class RenovaveisAgent(BaseAgent):
    """Solar, carregadores VE, regularização de consumos em condomínios."""

    agent_id = "renovaveis"
    allowed_read_scopes = ["projetos", "clientes", "conhecimento_tecnico"]
    allowed_write_scopes = ["renovaveis"]
    default_model = MODEL_HAIKU

    def handle(self, message: str, user_id: str) -> str:
        classify_prompt = f"""Classifica este pedido de renováveis/VE:
- solar: painel solar, UPAC, autoconsumo, fotovoltaico
- ve: carregador VE, ponto de carregamento, veículo eléctrico
- condominio: regularização de consumos em condomínio
- dgeg: processos DGEG, licenciamento, ligação à rede
- manutencao: manutenção ou avaria
- outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "solar" in categoria:
            return self._solar(message, user_id)
        elif "ve" in categoria:
            return self._ev_charging(message, user_id)
        elif "condominio" in categoria:
            return self._condominium(message, user_id)
        elif "dgeg" in categoria:
            return self._dgeg_process(message, user_id)
        elif "manutencao" in categoria:
            return self._maintenance(message, user_id)
        else:
            return self.call_claude(
                f"Pedido sobre renováveis ou VE: {message}", max_tokens=600
            )

    def _solar(self, message: str, user_id: str) -> str:
        conhecimento = self.memory.get_facts("conhecimento_tecnico")
        context = "\n".join(f"- {f['key']}: {f['value']}" for f in conhecimento[:3]) if conhecimento else ""

        return self.call_claude(
            f"""Pedido sobre instalação solar (UPAC/UPP):
{message}

REGULAMENTAÇÃO: Decreto-Lei 15/2022, Portaria 94-E/2020
DGEG: processos de registo e licenciamento
{context}

Responde com análise técnica e próximos passos regulatórios.""",
            max_tokens=800,
        )

    def _ev_charging(self, message: str, user_id: str) -> str:
        return self.call_claude(
            f"""Pedido sobre carregamento de veículos eléctricos:
{message}

Considera: RSIUEE, normas IEC 61851, modos de carregamento (Modo 1-4),
protecções necessárias, gestão de energia em condomínio.

Responde com recomendação técnica.""",
            max_tokens=700,
        )

    def _condominium(self, message: str, user_id: str) -> str:
        return self.call_claude(
            f"""Regularização de consumos de energia em condomínio:
{message}

Considera: RECS (Regulamento de Redes), facturação de energia partilhada,
ERSE, autoconsumo colectivo (Decreto-Lei 15/2022).

Explica processo e documentação necessária.""",
            max_tokens=800,
        )

    def _dgeg_process(self, message: str, user_id: str) -> str:
        response = self.call_claude(
            f"""Processo na DGEG para instalação renovável:
{message}

Detalha: documentação necessária, prazos típicos, taxas, portal DGEG.
Qualquer submissão formal requer aprovação humana.""",
            max_tokens=700,
        )
        return response + "\n\n⚠️ Submissão à DGEG requer aprovação via /aprovar."

    def _maintenance(self, message: str, user_id: str) -> str:
        return self.call_claude(
            f"Pedido de manutenção de instalação renovável: {message}",
            system="Técnico especialista em manutenção de sistemas solares e carregadores VE.",
            max_tokens=600,
        )

    def submit_to_dgeg_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — submissões à DGEG requerem aprovação humana."""
        self._block_irreversible("submeter_dgeg")
