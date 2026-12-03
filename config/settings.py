"""Configurações globais do sistema — carregadas a partir de variáveis de ambiente."""

import json
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Anthropic ────────────────────────────────────────────────────────────
    anthropic_api_key: str = Field(..., description="Chave de API do Claude")

    # ── Telegram ─────────────────────────────────────────────────────────────
    telegram_bot_token: str = Field(..., description="Token do bot Telegram")
    telegram_admin_chat_id: int = Field(..., description="Chat ID do administrador")
    telegram_allowed_users: list[int] = Field(
        default_factory=list,
        description="Lista de chat IDs autorizados",
    )

    @field_validator("telegram_allowed_users", mode="before")
    @classmethod
    def parse_allowed_users(cls, v):
        if isinstance(v, list):
            return v
        s = str(v).strip()
        if s.startswith("["):
            return json.loads(s)
        return [int(x.strip()) for x in s.split(",") if x.strip()]

    # ── Base de dados ─────────────────────────────────────────────────────────
    database_path: str = Field(default="./data/nbrlux.db")
    database_key: str = Field(..., description="Chave de cifra SQLCipher")

    # ── Redis ─────────────────────────────────────────────────────────────────
    redis_url: str = Field(default="redis://localhost:6379/0")

    # ── Ambiente ─────────────────────────────────────────────────────────────
    environment: str = Field(default="dev")

    # ── Limites de custo ─────────────────────────────────────────────────────
    max_daily_cost_usd: float = Field(
        default=5.0,
        description="Alerta quando custo diário da API excede este valor",
    )

    # ── Regras de aprovação automática ───────────────────────────────────────
    auto_approve_max_value_eur: float = Field(
        default=100.0,
        description="Valor máximo (EUR) para aprovação automática",
    )
    auto_approve_min_supplier_uses: int = Field(
        default=3,
        description="Nº mínimo de usos do fornecedor para aprovação automática",
    )
    auto_approve_price_tolerance: float = Field(
        default=0.10,
        description="Tolerância de preço para aprovação automática (0.10 = 10%)",
    )

    # ── Base.gov.pt ───────────────────────────────────────────────────────────
    base_gov_api_url: str = Field(default="https://www.base.gov.pt/base4/rest")
    tender_min_score: float = Field(
        default=7.0,
        description="Score mínimo (0-10) para alertar sobre concurso",
    )

    # ── Webhook ───────────────────────────────────────────────────────────────
    webhook_url: str = Field(default="")
    webhook_secret: str = Field(default="")

    @property
    def is_production(self) -> bool:
        return self.environment == "prod"


# Instância global — importar de outros módulos
settings = Settings()
