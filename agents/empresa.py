"""Agente Empresa — equipa, frota, recrutamento, lista diária de problemas."""

import logging
from datetime import date, timedelta

from agents.base import BaseAgent, MODEL_HAIKU
from core.database import get_db
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)


class EmpresaAgent(BaseAgent):
    """Gestão de equipa, frota e operação diária da NBRLux."""

    agent_id = "empresa"
    allowed_read_scopes = ["equipa", "frota", "processos"]
    allowed_write_scopes = ["equipa", "frota"]
    default_model = MODEL_HAIKU

    def handle(self, message: str, user_id: str) -> str:
        classify_prompt = f"""Classifica este pedido de gestão interna:
- problemas_dia: lista de problemas do dia ou pendentes
- frota: viatura, combustível, revisão, inspecção, seguro
- recrutamento: contratação, CV, vaga, entrevista
- colaborador: ausência, substituição, horário
- outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "problemas_dia" in categoria:
            return self._daily_issues(message, user_id)
        elif "frota" in categoria:
            return self._fleet_status(message, user_id)
        elif "recrutamento" in categoria:
            return self._recruitment(message, user_id)
        elif "colaborador" in categoria:
            return self._collaborator(message, user_id)
        else:
            return self.call_claude(
                f"Pedido de gestão interna da NBRLux: {message}",
                max_tokens=500,
            )

    def _daily_issues(self, message: str, user_id: str) -> str:
        """Gera lista diária de problemas com responsável atribuído."""
        equipa = self.memory.get_facts("equipa")
        frota = self.memory.get_facts("frota")
        processos = self.memory.get_facts("processos")

        context = ""
        if equipa:
            context += "EQUIPA:\n" + "\n".join(f"- {f['key']}: {f['value']}" for f in equipa[:5])
        if frota:
            context += "\n\nFROTA:\n" + "\n".join(f"- {f['key']}: {f['value']}" for f in frota[:5])

        # Verificar viaturas com documentação a vencer
        with get_db() as conn:
            facts = conn.execute(
                "SELECT key, value FROM company_facts WHERE category='frota' "
                "AND key LIKE '%data%' OR key LIKE '%validade%'"
            ).fetchall()

        prompt = f"""Com base no contexto da empresa, gera a lista de problemas/tarefas de hoje.

{context}

PEDIDO: {message}

Para cada problema:
1. Descrição clara
2. Responsável sugerido
3. Prioridade (Alta/Média/Baixa)
4. Prazo sugerido

Formato de lista numerada. Máximo 8 itens."""

        return self.call_claude(prompt, max_tokens=700)

    def _fleet_status(self, message: str, user_id: str) -> str:
        """Estado da frota — alertas de documentação e manutenção."""
        frota_facts = self.memory.get_facts("frota")
        frota_context = "\n".join(
            f"- {f['key']}: {f['value']}" for f in frota_facts
        ) if frota_facts else "Sem dados de frota em memória."

        today = date.today()
        alert_date = (today + timedelta(days=30)).isoformat()

        prompt = f"""Estado actual da frota da NBRLux:

{frota_context}

Hoje: {today.isoformat()}
Verifica o pedido: {message}

Identifica:
- Viaturas com inspecção, revisão ou seguro a vencer nos próximos 30 dias
- Alertas de combustível ou avarias reportadas
- Recomendações de acção

Responde de forma concisa."""

        return self.call_claude(prompt, max_tokens=600)

    def _recruitment(self, message: str, user_id: str) -> str:
        """Apoio ao processo de recrutamento — rascunhos requerem aprovação."""
        prompt = f"""Pedido de recrutamento: {message}

Fornece:
1. Análise do pedido
2. Perfil sugerido para a vaga
3. Rascunho de anúncio de emprego (se aplicável)

NOTA: Qualquer comunicação a candidatos ou publicação de vaga requer aprovação humana."""

        response = self.call_claude(prompt, max_tokens=800)

        if "anúncio" in message.lower() or "publicar" in message.lower():
            response += (
                "\n\n⚠️ Para publicar este anúncio, submete para aprovação com /aprovar."
            )

        return response

    def _collaborator(self, message: str, user_id: str) -> str:
        """Gestão de colaboradores — alterações requerem aprovação."""
        equipa = self.memory.get_facts("equipa")
        context = "\n".join(f"- {f['key']}: {f['value']}" for f in equipa) if equipa else ""

        prompt = f"""Pedido de gestão de colaborador.

EQUIPA ACTUAL:
{context}

PEDIDO: {message}

Responde com recomendação. Qualquer alteração contratual ou comunicação formal requer aprovação."""

        return self.call_claude(prompt, max_tokens=600)

    def send_job_offer_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — usar request_approval() com action_type='enviar_proposta_emprego'."""
        self._block_irreversible("enviar_proposta_emprego")
