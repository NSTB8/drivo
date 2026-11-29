"""Auditoria de todas as acções do sistema."""

import uuid
import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from core.database import get_db

logger = logging.getLogger(__name__)

# Campos que NUNCA devem aparecer em logs de auditoria
_SENSITIVE_FIELDS = {
    "password", "token", "api_key", "salary", "salario",
    "faturacao", "margem", "nib", "iban", "nif",
    "email_body", "proposal_content", "contract_text",
}


def _redact_payload(payload: dict) -> dict:
    """Remove campos sensíveis do payload antes de guardar em log."""
    if not isinstance(payload, dict):
        return {}
    return {
        k: "[REDACTED]" if k.lower() in _SENSITIVE_FIELDS else v
        for k, v in payload.items()
        if isinstance(k, str)
    }


def _hash_payload(payload: dict) -> str:
    """Gera SHA-256 do payload para verificação de integridade."""
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode()).hexdigest()


class AuditLogger:
    """Regista todas as acções dos agentes para auditoria.

    NUNCA guarda: conteúdo de emails, propostas, dados financeiros,
    dados pessoais de colaboradores, chaves de API.
    """

    def log(
        self,
        agent_id: str,
        action_type: str,
        description: str,
        payload: Optional[dict] = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        tokens_cache: int = 0,
        model: Optional[str] = None,
        cost_usd: float = 0.0,
        duration_ms: int = 0,
        success: bool = True,
        error_code: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> str:
        """Regista uma acção. Retorna o ID do log."""
        log_id = str(uuid.uuid4())
        payload_hash = _hash_payload(payload) if payload else None

        with get_db() as conn:
            conn.execute(
                """INSERT INTO audit_log(
                    id, agent_id, action_type, description, payload_hash,
                    tokens_in, tokens_out, tokens_cache, model, cost_usd,
                    duration_ms, success, error_code, user_id, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    log_id,
                    agent_id,
                    action_type,
                    description,
                    payload_hash,
                    tokens_in,
                    tokens_out,
                    tokens_cache,
                    model,
                    cost_usd,
                    duration_ms,
                    1 if success else 0,
                    error_code,
                    user_id,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

        if not success:
            logger.warning(
                f"[AUDIT] FALHA agente={agent_id} acção={action_type} "
                f"erro={error_code} desc={description}"
            )

        return log_id

    def log_blocked_action(
        self, agent_id: str, action_attempted: str, user_id: Optional[str] = None
    ) -> str:
        """Regista tentativa de acção irreversível bloqueada — incidente de segurança."""
        logger.error(
            f"[SEGURANÇA] Acção irreversível bloqueada: agente={agent_id} "
            f"acção='{action_attempted}'"
        )
        return self.log(
            agent_id=agent_id,
            action_type="irreversible_blocked",
            description=f"BLOQUEADO: tentativa de acção irreversível '{action_attempted}' sem aprovação",
            success=False,
            error_code="IRREVERSIBLE_ACTION_BLOCKED",
            user_id=user_id,
        )

    def get_daily_cost(self, agent_id: Optional[str] = None) -> float:
        """Retorna custo total da API hoje (todos os agentes ou um específico)."""
        with get_db() as conn:
            if agent_id:
                row = conn.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0) as total FROM audit_log "
                    "WHERE agent_id=? AND date(created_at)=date('now')",
                    (agent_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0) as total FROM audit_log "
                    "WHERE date(created_at)=date('now')"
                ).fetchone()
        return float(row["total"]) if row else 0.0

    def get_recent_logs(self, limit: int = 50, agent_id: Optional[str] = None) -> list[dict]:
        """Retorna logs recentes para monitorização."""
        with get_db() as conn:
            if agent_id:
                rows = conn.execute(
                    "SELECT * FROM audit_log WHERE agent_id=? ORDER BY created_at DESC LIMIT ?",
                    (agent_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]
