"""Agente SCIE — segurança contra incêndio, inspeções e prazos."""

import logging
from datetime import date, timedelta

from agents.base import BaseAgent, MODEL_HAIKU, MODEL_SONNET
from core.database import get_db
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)

# Periodicidades legais por tipo de inspecção (dias)
INSPECTION_FREQUENCIES = {
    "verificacao_anual": 365,
    "manutencao_extintores": 365,
    "manutencao_sprinklers": 180,
    "inspecao_central_incendio": 365,
    "simulacro": 730,
    "revisao_plano_emergencia": 1095,
}


class SCIEAgent(BaseAgent):
    """SCIE — projetos, inspeções e prazos de manutenção de segurança contra incêndio."""

    agent_id = "scie"
    allowed_read_scopes = ["projetos", "clientes", "conhecimento_tecnico"]
    allowed_write_scopes = ["scie"]
    default_model = MODEL_HAIKU

    def handle(self, message: str, user_id: str) -> str:
        classify_prompt = f"""Classifica este pedido SCIE:
- prazos: verificar ou listar prazos de inspecção
- analise: analisar projecto ou documentação SCIE
- relatorio: preparar relatório de inspecção
- manutencao: programar ou registar manutenção
- normativa: questão sobre normas ou regulamentos
- outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "prazos" in categoria:
            return self._check_deadlines(message, user_id)
        elif "analise" in categoria:
            return self._analyze_scie_doc(message, user_id)
        elif "relatorio" in categoria:
            return self._prepare_report(message, user_id)
        elif "normativa" in categoria:
            return self._normative_query(message, user_id)
        else:
            return self._general_scie(message, user_id)

    def _check_deadlines(self, message: str, user_id: str) -> str:
        """Lista prazos de inspecção SCIE por urgência."""
        today = date.today()
        d7 = (today + timedelta(days=7)).isoformat()
        d30 = (today + timedelta(days=30)).isoformat()
        d90 = (today + timedelta(days=90)).isoformat()

        with get_db() as conn:
            urgent = conn.execute(
                "SELECT * FROM scie_schedules WHERE next_due <= ? ORDER BY next_due",
                (d7,),
            ).fetchall()
            upcoming_30 = conn.execute(
                "SELECT * FROM scie_schedules WHERE next_due > ? AND next_due <= ? ORDER BY next_due",
                (d7, d30),
            ).fetchall()
            upcoming_90 = conn.execute(
                "SELECT * FROM scie_schedules WHERE next_due > ? AND next_due <= ? ORDER BY next_due",
                (d30, d90),
            ).fetchall()

        lines = [f"📋 Prazos SCIE — {today.strftime('%d/%m/%Y')}\n"]

        if urgent:
            lines.append("🔴 URGENTE (≤ 7 dias):")
            for r in urgent:
                lines.append(f"  • {r['client']} — {r['inspection_type']} — {r['next_due']}")

        if upcoming_30:
            lines.append("\n🟡 PRÓXIMOS 30 DIAS:")
            for r in upcoming_30:
                lines.append(f"  • {r['client']} — {r['inspection_type']} — {r['next_due']}")

        if upcoming_90:
            lines.append("\n🟢 PRÓXIMOS 90 DIAS:")
            for r in upcoming_90:
                lines.append(f"  • {r['client']} — {r['inspection_type']} — {r['next_due']}")

        if not urgent and not upcoming_30 and not upcoming_90:
            lines.append("✅ Sem prazos urgentes nos próximos 90 dias.")

        return "\n".join(lines)

    def _analyze_scie_doc(self, message: str, user_id: str) -> str:
        """Analisa documentação SCIE (usa Sonnet para precisão regulatória)."""
        conhecimento = self.memory.get_facts("conhecimento_tecnico")
        context = "\n".join(
            f"- {f['key']}: {f['value']}" for f in conhecimento[:5]
        ) if conhecimento else ""

        prompt = f"""Analisa o seguinte pedido de análise de documentação SCIE.

CONHECIMENTO TÉCNICO DISPONÍVEL:
{context}

REGULAMENTAÇÃO APLICÁVEL:
- Decreto-Lei 220/2008 (RJ-SCIE)
- Portaria 1532/2008 (RT-SCIE)
- NP EN 671, NP EN 54, etc.

PEDIDO: {message}

Verifica:
1. Conformidade regulatória (DL 220/2008, Portaria 1532/2008)
2. Categorias de risco e utilizações-tipo
3. Lacunas ou não conformidades identificadas
4. Acções corretivas recomendadas
5. Documentação a submeter à ANPC

Sê preciso nas referências regulatórias."""

        return self.call_claude(prompt, model=MODEL_SONNET, max_tokens=1500)

    def _prepare_report(self, message: str, user_id: str) -> str:
        """Prepara rascunho de relatório de inspecção — requer aprovação para submeter."""
        prompt = f"""Prepara um rascunho de relatório de inspecção SCIE para:
{message}

Inclui:
- Dados da instalação
- Checklist de verificação (extintores, sinalização, iluminação de emergência, central, sprinklers)
- Observações e não conformidades
- Recomendações
- Prazo para regularização

Este rascunho deve ser revisto antes de ser enviado ao cliente ou submetido à ANPC."""

        draft = self.call_claude(prompt, model=MODEL_SONNET, max_tokens=1500)
        return (
            f"📄 Rascunho de relatório SCIE:\n\n{draft}\n\n"
            "⚠️ Requer revisão e aprovação antes de submeter a qualquer entidade."
        )

    def _normative_query(self, message: str, user_id: str) -> str:
        """Responde a questões sobre normas SCIE."""
        return self.call_claude(
            f"Questão sobre regulamentação SCIE (DL 220/2008, Portaria 1532/2008, NP EN): {message}",
            model=MODEL_SONNET,
            max_tokens=800,
        )

    def _general_scie(self, message: str, user_id: str) -> str:
        return self.call_claude(
            f"Pedido SCIE: {message}",
            system="Especialista em SCIE com conhecimento do RJ-SCIE e RT-SCIE.",
            max_tokens=600,
        )

    def submit_report_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — relatórios só podem ser submetidos após aprovação humana."""
        self._block_irreversible("submeter_relatorio_scie")
