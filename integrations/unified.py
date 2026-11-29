"""Conector UNIFIED — integração com a plataforma web Lovable da NBRLux.

Decisão Aberta D2: Definir como UNIFIED expõe dados (API REST? webhook? export CSV?).
Até resolução de D2, todas as chamadas levantam IntegrationUnavailable.
"""

import logging
from typing import Any

from core.exceptions import IntegrationUnavailable

logger = logging.getLogger(__name__)

_D2_MSG = (
    "Integração com UNIFIED não configurada (Decisão Aberta D2). "
    "Para activar: definir URL base e chave de API do UNIFIED em .env, "
    "e implementar os métodos desta classe com a API real."
)


class UnifiedConnector:
    """Conector placeholder para o UNIFIED (Lovable project NBRLux).

    UNIFIED é a plataforma web de gestão de projectos e clientes da NBRLux.
    Esta classe será preenchida após resolução da Decisão D2.
    """

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        self.base_url = base_url
        self.api_key = api_key
        if base_url:
            logger.warning("UnifiedConnector: base_url definida mas integração ainda não implementada.")

    async def get_projects(self) -> list[dict[str, Any]]:
        """Retorna lista de projectos activos do UNIFIED."""
        raise IntegrationUnavailable(_D2_MSG)

    async def get_project(self, project_id: str) -> dict[str, Any]:
        """Retorna detalhe de um projecto pelo ID."""
        raise IntegrationUnavailable(_D2_MSG)

    async def update_project_status(self, project_id: str, status: str) -> bool:
        """Actualiza estado de um projecto no UNIFIED."""
        raise IntegrationUnavailable(_D2_MSG)

    async def get_financial_summary(self) -> dict[str, Any]:
        """Retorna resumo financeiro do UNIFIED (faturação, margens, pendentes)."""
        raise IntegrationUnavailable(_D2_MSG)

    async def get_clients(self) -> list[dict[str, Any]]:
        """Retorna lista de clientes do UNIFIED."""
        raise IntegrationUnavailable(_D2_MSG)
