"""Agente Projetos e Obras — orçamentos, documentação, encomendas."""

import logging
from typing import Optional

from agents.base import BaseAgent, MODEL_HAIKU, MODEL_SONNET
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)


class ObrasAgent(BaseAgent):
    """Análise de documentação de obra, orçamentos e acompanhamento de encomendas."""

    agent_id = "obras"
    allowed_read_scopes = ["projetos", "fornecedores", "processos", "conhecimento_tecnico"]
    allowed_write_scopes = ["projetos"]
    default_model = MODEL_HAIKU

    def handle(self, message: str, user_id: str) -> str:
        """Processa pedidos relacionados com obras e projectos."""
        # Classificar tipo de pedido com Haiku
        classify_prompt = f"""Classifica este pedido de obras em UMA categoria:
- analise_documento: analisar PDF, projecto, memória descritiva, caderno de encargos
- orcamento: preparar ou rever orçamento
- encomenda: colocar ou verificar encomenda de material
- estado_obra: verificar estado de uma obra
- outro: qualquer outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "analise_documento" in categoria:
            return self._handle_document_analysis(message, user_id)
        elif "orcamento" in categoria:
            return self._handle_budget(message, user_id)
        elif "encomenda" in categoria:
            return self._handle_order(message, user_id)
        elif "estado_obra" in categoria:
            return self._handle_project_status(message, user_id)
        else:
            return self._general_obras_response(message, user_id)

    def _handle_document_analysis(self, message: str, user_id: str) -> str:
        """Analisa documentação de obra (usa Sonnet para maior precisão)."""
        context_facts = self.memory.get_facts("conhecimento_tecnico")
        normas = "\n".join(
            f"- {f['key']}: {f['value']}" for f in context_facts[:5]
        ) if context_facts else "Sem contexto técnico em memória."

        prompt = f"""Analisa o seguinte pedido de análise de documentação de obra.

CONTEXTO TÉCNICO (NBRLux):
{normas}

PEDIDO: {message}

Extrai:
1. Tipo de instalação (eletricidade, SCIE, solar, telecomunicações, etc.)
2. Lista de materiais principais identificados
3. Trabalhos necessários
4. Alertas regulatórios (normas aplicáveis, licenças necessárias)
5. Próximos passos recomendados

Formato: lista estruturada, em português europeu."""

        return self.call_claude(prompt, model=MODEL_SONNET, max_tokens=1500)

    def _handle_budget(self, message: str, user_id: str) -> str:
        """Prepara rascunho de orçamento (requer aprovação antes de enviar)."""
        suppliers = self.memory.get_facts("fornecedores")
        supplier_context = "\n".join(
            f"- {f['key']}: {f['value']}" for f in suppliers[:5]
        ) if suppliers else "Sem fornecedores em memória."

        prompt = f"""Prepara um rascunho de estrutura de orçamento para o seguinte pedido.

FORNECEDORES HABITUAIS:
{supplier_context}

PEDIDO: {message}

Inclui:
- Descrição dos trabalhos
- Estimativa de materiais (quantidades e preços orientativos)
- Mão de obra estimada
- Total estimado
- Notas e condicionantes

IMPORTANTE: Este é apenas um rascunho para revisão interna.
O orçamento final DEVE ser validado pelo Bruno antes de ser enviado ao cliente."""

        draft = self.call_claude(prompt, model=MODEL_SONNET, max_tokens=1500)

        return (
            f"📋 Rascunho de orçamento preparado:\n\n{draft}\n\n"
            "⚠️ Este rascunho requer validação antes de ser enviado ao cliente. "
            "Para enviar, usa /aprovar após revisão."
        )

    def _handle_order(self, message: str, user_id: str) -> str:
        """Trata pedidos de encomenda — requer aprovação humana."""
        prompt = f"""Extrai os detalhes da seguinte encomenda:
Pedido: {message}

Extrai em formato JSON:
- supplier_name: nome do fornecedor
- material: descrição do material
- quantity: quantidade numérica
- unit_price: preço unitário estimado (0 se desconhecido)
- notes: observações

Responde APENAS com o JSON."""

        import json
        try:
            details_str = self.call_claude(prompt, max_tokens=300)
            # Extrair JSON da resposta
            start = details_str.find("{")
            end = details_str.rfind("}") + 1
            details = json.loads(details_str[start:end]) if start >= 0 else {}
        except Exception:
            details = {"material": message, "quantity": 1, "unit_price": 0}

        payload = {
            "supplier_name": details.get("supplier_name", "A definir"),
            "material": details.get("material", message),
            "quantity": details.get("quantity", 1),
            "unit_price": details.get("unit_price", 0),
            "notes": details.get("notes", ""),
            "requested_by": user_id,
        }

        try:
            self.request_approval(
                action_type="colocar_encomenda",
                title=f"Encomenda: {payload['material'][:50]}",
                description=(
                    f"Fornecedor: {payload['supplier_name']}\n"
                    f"Material: {payload['material']}\n"
                    f"Quantidade: {payload['quantity']}\n"
                    f"Preço unitário: €{payload['unit_price']:.2f}\n"
                    f"Total estimado: €{payload['quantity'] * payload['unit_price']:.2f}"
                ),
                payload=payload,
                priority=1,
                requester=user_id,
            )
        except ApprovalRequired as e:
            return (
                f"✅ Encomenda preparada e submetida para aprovação.\n"
                f"ID de aprovação: {e.approval_id}\n"
                f"Aguarda confirmação do Bruno via /pendentes"
            )

        return "Encomenda processada."

    def _handle_project_status(self, message: str, user_id: str) -> str:
        """Verifica estado de obras activas."""
        projects = self.memory.get_active_projects()
        if not projects:
            return "Não há obras activas em memória."

        projects_text = "\n".join(
            f"- {p['name']}: {p['status']} | Cliente: {p.get('client','?')} | "
            f"Notas: {p.get('agent_notes','') or 'sem notas'}"
            for p in projects[:10]
        )

        prompt = f"""Com base nas obras activas, responde ao seguinte pedido:

OBRAS ACTIVAS:
{projects_text}

PEDIDO: {message}"""

        return self.call_claude(prompt, max_tokens=600)

    def _general_obras_response(self, message: str, user_id: str) -> str:
        """Resposta genérica para questões de obras."""
        return self.call_claude(
            f"Pedido relacionado com obras: {message}",
            system="Responde como especialista em instalações técnicas (eletricidade, SCIE, solar).",
            max_tokens=600,
        )

    # ── Métodos bloqueados ────────────────────────────────────────────────────
    # Estes métodos existem para demonstrar que a tentativa directa é bloqueada

    def send_proposal_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — usar request_approval() com action_type='enviar_proposta'."""
        self._block_irreversible("enviar_proposta")

    def place_order_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — usar _handle_order() que passa pela fila de aprovação."""
        self._block_irreversible("colocar_encomenda")
