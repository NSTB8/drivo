"""Agente Direção — resumo financeiro e comparação de fornecedores."""

import logging
from datetime import date, timedelta

from agents.base import BaseAgent, MODEL_SONNET
from core.database import get_db
from core.cost_tracker import cost_tracker
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)


class DirecaoAgent(BaseAgent):
    """Resumo financeiro, KPIs e comparação de fornecedores para a direcção."""

    agent_id = "direcao"
    allowed_read_scopes = ["*"]  # Direção lê tudo
    allowed_write_scopes = []
    default_model = MODEL_SONNET

    def handle(self, message: str, user_id: str) -> str:
        classify_prompt = f"""Classifica este pedido de direcção:
- financeiro: resumo financeiro, faturação, margens, KPIs
- fornecedores: comparação, negociação, selecção
- estrategia: análise estratégica, oportunidades
- operacional: resumo de operações, equipa, obras
- outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "financeiro" in categoria:
            return self._financial_summary(message, user_id)
        elif "fornecedores" in categoria:
            return self._supplier_comparison(message, user_id)
        elif "estrategia" in categoria:
            return self._strategy(message, user_id)
        elif "operacional" in categoria:
            return self._operational_summary(message, user_id)
        else:
            return self.call_claude(
                f"Pedido de direcção NBRLux: {message}",
                max_tokens=800,
            )

    def _financial_summary(self, message: str, user_id: str) -> str:
        """Resumo financeiro — dados de UNIFIED/ERP (via integração futura)."""
        cost_data = cost_tracker.summary()
        projects = self.memory.get_active_projects()

        projects_budget = sum(p.get("budget") or 0 for p in projects)

        # Em produção: dados reais de UNIFIED/ERP
        # Por agora: análise do que está disponível em memória
        empresa_facts = self.memory.get_facts("empresa")
        estrategia = self.memory.get_facts("estrategia")

        context = ""
        if empresa_facts:
            context += "EMPRESA:\n" + "\n".join(f"- {f['key']}: {f['value']}" for f in empresa_facts[:5])
        if estrategia:
            context += "\n\nESTRATÉGIA:\n" + "\n".join(f"- {f['key']}: {f['value']}" for f in estrategia[:5])

        prompt = f"""Resumo financeiro para a direcção da NBRLux.

OBRAS ACTIVAS: {len(projects)} | Orçamento total: €{projects_budget:,.0f}
CUSTO API: ${cost_data['daily_total_usd']:.4f}/dia (limite: ${cost_data['daily_limit_usd']:.2f})

{context}

PEDIDO: {message}

Produz um resumo executivo com:
1. Estado financeiro actual (baseado no disponível)
2. Alertas e riscos
3. Recomendações de acção
4. Próximos marcos importantes

Nota: dados completos de faturação requerem integração com UNIFIED/ERP (pendente D1/D2)."""

        return self.call_claude(prompt, max_tokens=1000)

    def _supplier_comparison(self, message: str, user_id: str) -> str:
        """Comparação de fornecedores por categoria e histórico de preços."""
        fornecedores = self.memory.get_facts("fornecedores")

        with get_db() as conn:
            top_suppliers = conn.execute(
                "SELECT s.name, s.category, s.times_used, s.reliability, s.avg_price_index, "
                "COUNT(ph.id) as price_entries "
                "FROM suppliers s LEFT JOIN price_history ph ON s.id=ph.supplier_id "
                "GROUP BY s.id ORDER BY s.times_used DESC LIMIT 15"
            ).fetchall()

        suppliers_text = "\n".join(
            f"- {r['name']} ({r['category']}): {r['times_used']}× usado, "
            f"fiabilidade {r['reliability']:.1%}, índice de preço {r['avg_price_index']:.2f}"
            for r in top_suppliers
        ) if top_suppliers else "Sem dados de fornecedores na base de dados."

        memoria_text = "\n".join(
            f"- {f['key']}: {f['value']}" for f in fornecedores[:8]
        ) if fornecedores else ""

        prompt = f"""Análise e comparação de fornecedores para a direcção NBRLux.

FORNECEDORES REGISTADOS:
{suppliers_text}

NOTAS DE MEMÓRIA:
{memoria_text}

PEDIDO: {message}

Analisa:
1. Fornecedores por categoria de material
2. Comparação de fiabilidade e preço
3. Dependências de risco (fornecedor único por categoria)
4. Recomendações de negociação ou diversificação

NOTA: Alteração de condições com fornecedor requer aprovação do Bruno."""

        return self.call_claude(prompt, max_tokens=1000)

    def _strategy(self, message: str, user_id: str) -> str:
        """Análise estratégica para a direcção."""
        all_facts = {}
        for category in ["empresa", "estrategia", "clientes", "projetos"]:
            try:
                facts = self.memory.get_facts(category)
                if facts:
                    all_facts[category] = facts
            except Exception:
                pass

        context = "\n\n".join(
            f"{cat.upper()}:\n" + "\n".join(f"- {f['key']}: {f['value']}" for f in items[:5])
            for cat, items in all_facts.items()
        )

        return self.call_claude(
            f"""Análise estratégica para a direcção da NBRLux.

{context}

PEDIDO: {message}

Responde com análise fundamentada, riscos identificados e oportunidades de crescimento.""",
            max_tokens=1200,
        )

    def _operational_summary(self, message: str, user_id: str) -> str:
        """Resumo operacional semanal."""
        from core.approval_queue import ApprovalQueue
        queue = ApprovalQueue()
        pending = queue.get_pending()
        projects = self.memory.get_active_projects()

        from core.database import get_db
        with get_db() as conn:
            scie_urgent = conn.execute(
                "SELECT COUNT(*) as n FROM scie_schedules WHERE next_due <= date('now','+30 days')"
            ).fetchone()
            tenders = conn.execute(
                "SELECT COUNT(*) as n FROM public_tenders WHERE status='encontrado' AND relevance_score >= 7"
            ).fetchone()

        prompt = f"""Resumo operacional semanal NBRLux:

APROVAÇÕES PENDENTES: {len(pending)}
OBRAS ACTIVAS: {len(projects)}
PRAZOS SCIE PRÓXIMOS: {scie_urgent['n'] if scie_urgent else 0}
CONCURSOS RELEVANTES: {tenders['n'] if tenders else 0}

PEDIDO: {message}

Produz resumo executivo em formato de briefing. Máximo 400 palavras."""

        return self.call_claude(prompt, max_tokens=600)

    def change_supplier_terms_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — alteração de condições com fornecedor requer aprovação."""
        self._block_irreversible("alterar_condicoes_fornecedor")

    def export_financial_data_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — exportação de dados financeiros requer aprovação."""
        self._block_irreversible("exportar_dados_financeiros")
