"""Conector ERP — integração com o ERP proprietário da NBRLux.

Decisão Aberta D1: Definir como o ERP expõe dados (API REST? ODBC? export periódico?).
Até resolução de D1, todas as chamadas levantam IntegrationUnavailable.
"""

import logging
from typing import Any

from core.exceptions import IntegrationUnavailable

logger = logging.getLogger(__name__)

_D1_MSG = (
    "Integração com ERP não configurada (Decisão Aberta D1). "
    "Para activar: definir URL base e chave de API do ERP em .env, "
    "e implementar os métodos desta classe com a API real."
)


class ERPConnector:
    """Conector placeholder para o ERP proprietário da NBRLux.

    O ERP gere stocks, faturação, compras e fornecedores.
    Esta classe será preenchida após resolução da Decisão D1.
    """

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        self.base_url = base_url
        self.api_key = api_key
        if base_url:
            logger.warning("ERPConnector: base_url definida mas integração ainda não implementada.")

    async def get_invoices(self, since: str | None = None) -> list[dict[str, Any]]:
        """Retorna facturas emitidas desde a data indicada."""
        raise IntegrationUnavailable(_D1_MSG)

    async def get_invoice(self, invoice_id: str) -> dict[str, Any]:
        """Retorna detalhe de uma factura pelo ID."""
        raise IntegrationUnavailable(_D1_MSG)

    async def create_purchase_order(self, order: dict[str, Any]) -> dict[str, Any]:
        """Cria uma ordem de compra no ERP.

        NOTA: Esta acção é irreversível e requer aprovação humana prévia.
        Nunca chamar directamente sem aprovação via ApprovalQueue.
        """
        raise IntegrationUnavailable(_D1_MSG)

    async def get_stock_levels(self) -> dict[str, Any]:
        """Retorna níveis de stock actuais do ERP."""
        raise IntegrationUnavailable(_D1_MSG)

    async def get_suppliers(self) -> list[dict[str, Any]]:
        """Retorna lista de fornecedores do ERP."""
        raise IntegrationUnavailable(_D1_MSG)
