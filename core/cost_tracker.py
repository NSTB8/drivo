"""Rastreamento de custos de API por agente e modelo."""

import logging
from dataclasses import dataclass
from typing import Optional

from config.settings import settings

logger = logging.getLogger(__name__)

# Preços por modelo (USD por milhão de tokens)
# Actualizar quando os preços mudarem
MODEL_PRICES: dict[str, dict[str, float]] = {
    "claude-haiku-3-5": {
        "input": 0.08,
        "output": 0.40,
        "cache_write": 0.10,
        "cache_read": 0.008,
    },
    "claude-sonnet-4-5": {
        "input": 3.00,
        "output": 15.00,
        "cache_write": 3.75,
        "cache_read": 0.30,
    },
    # Alias de conveniência
    "haiku": {
        "input": 0.08,
        "output": 0.40,
        "cache_write": 0.10,
        "cache_read": 0.008,
    },
    "sonnet": {
        "input": 3.00,
        "output": 15.00,
        "cache_write": 3.75,
        "cache_read": 0.30,
    },
}


@dataclass
class CallCost:
    """Custo calculado de uma chamada à API."""
    model: str
    tokens_in: int
    tokens_out: int
    tokens_cache_write: int
    tokens_cache_read: int
    cost_usd: float

    @property
    def cost_eur(self) -> float:
        return self.cost_usd * 0.92  # aproximação EUR/USD


def calculate_cost(
    model: str,
    tokens_in: int,
    tokens_out: int,
    tokens_cache_write: int = 0,
    tokens_cache_read: int = 0,
) -> CallCost:
    """Calcula o custo de uma chamada à API Claude."""
    prices = MODEL_PRICES.get(model, MODEL_PRICES["claude-haiku-3-5"])

    cost = (
        (tokens_in / 1_000_000) * prices["input"]
        + (tokens_out / 1_000_000) * prices["output"]
        + (tokens_cache_write / 1_000_000) * prices["cache_write"]
        + (tokens_cache_read / 1_000_000) * prices["cache_read"]
    )

    return CallCost(
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        tokens_cache_write=tokens_cache_write,
        tokens_cache_read=tokens_cache_read,
        cost_usd=cost,
    )


class CostTracker:
    """Rastreia custos de API em tempo de execução.

    Mantém acumulador em memória para verificação de limite diário.
    O registo persistente é feito pelo AuditLogger.
    """

    def __init__(self) -> None:
        self._daily_total: float = 0.0
        self._per_agent: dict[str, float] = {}

    def record(self, agent_id: str, cost: CallCost) -> None:
        """Regista o custo de uma chamada."""
        self._daily_total += cost.cost_usd
        self._per_agent[agent_id] = self._per_agent.get(agent_id, 0.0) + cost.cost_usd

        if self._daily_total >= settings.max_daily_cost_usd * 0.8:
            logger.warning(
                f"Custo diário a aproximar-se do limite: "
                f"${self._daily_total:.4f} / ${settings.max_daily_cost_usd:.2f}"
            )

    def would_exceed_limit(self, estimated_cost: float) -> bool:
        """Verifica se uma nova chamada excederia o limite diário."""
        return (self._daily_total + estimated_cost) > settings.max_daily_cost_usd

    def get_daily_total(self) -> float:
        return self._daily_total

    def get_agent_total(self, agent_id: str) -> float:
        return self._per_agent.get(agent_id, 0.0)

    def reset_daily(self) -> None:
        """Chamado à meia-noite UTC para reiniciar acumuladores."""
        logger.info(
            f"Reset de custo diário. Total do dia: ${self._daily_total:.4f}"
        )
        self._daily_total = 0.0
        self._per_agent.clear()

    def summary(self) -> dict:
        return {
            "daily_total_usd": round(self._daily_total, 4),
            "daily_limit_usd": settings.max_daily_cost_usd,
            "utilization_pct": round(
                (self._daily_total / settings.max_daily_cost_usd) * 100, 1
            ),
            "per_agent": {k: round(v, 4) for k, v in self._per_agent.items()},
        }


# Instância global partilhada entre todos os agentes
cost_tracker = CostTracker()
