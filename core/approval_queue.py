"""Fila de aprovação humana para acções irreversíveis."""

import uuid
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from core.database import get_db
from config.settings import settings

logger = logging.getLogger(__name__)


class ApprovalQueue:
    """Gere a fila de aprovação humana.

    Toda a acção irreversível (envio de emails, encomendas, publicações,
    submissões a entidades) deve passar por aqui antes de ser executada.
    Os agentes criam entradas; os humanos aprovam ou rejeitam via Telegram ou web.
    """

    def create(
        self,
        agent_id: str,
        action_type: str,
        action_title: str,
        action_description: str,
        payload: dict,
        requester: str,
        priority: int = 1,
        expires_hours: Optional[float] = 48.0,
    ) -> str:
        """Cria uma nova entrada na fila de aprovação.

        Verifica automaticamente se a acção é elegível para aprovação automática.
        Retorna o ID da entrada criada.
        """
        approval_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(hours=expires_hours)).isoformat() if expires_hours else None

        # Verificar aprovação automática para encomendas
        auto_approvable = False
        auto_reason = None
        if action_type == "colocar_encomenda":
            auto_approvable, auto_reason = self._check_auto_approvable_order(payload)

        status = "auto_approved" if auto_approvable else "pending"

        with get_db() as conn:
            conn.execute(
                """INSERT INTO approval_queue(
                    id, agent_id, action_type, action_title, action_description,
                    payload, requester, status, priority, auto_approvable, auto_reason,
                    created_at, expires_at, resolved_at, resolved_by
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    approval_id,
                    agent_id,
                    action_type,
                    action_title,
                    action_description,
                    json.dumps(payload, ensure_ascii=False),
                    requester,
                    status,
                    priority,
                    1 if auto_approvable else 0,
                    auto_reason,
                    now.isoformat(),
                    expires_at,
                    now.isoformat() if auto_approvable else None,
                    "sistema_auto" if auto_approvable else None,
                ),
            )

        if auto_approvable:
            logger.info(
                f"Aprovação automática: {action_title} (ID: {approval_id}). "
                f"Razão: {auto_reason}"
            )
        else:
            logger.info(
                f"Nova entrada na fila: {action_title} "
                f"(ID: {approval_id}, agente: {agent_id}, prioridade: {priority})"
            )

        return approval_id

    def _check_auto_approvable_order(self, payload: dict) -> tuple[bool, Optional[str]]:
        """Verifica se uma encomenda pode ser aprovada automaticamente.

        Regras (§6 dos princípios):
        - Fornecedor e material já vistos ≥ N vezes
        - Preço dentro de ±X% do histórico
        - Valor total inferior a €Y
        """
        supplier_id = payload.get("supplier_id")
        material = payload.get("material")
        unit_price = payload.get("unit_price", 0.0)
        quantity = payload.get("quantity", 1.0)
        total_value = unit_price * quantity

        if total_value > settings.auto_approve_max_value_eur:
            return False, None

        if not supplier_id or not material:
            return False, None

        with get_db() as conn:
            supplier = conn.execute(
                "SELECT times_used FROM suppliers WHERE id=?", (supplier_id,)
            ).fetchone()

            if not supplier or supplier["times_used"] < settings.auto_approve_min_supplier_uses:
                return False, None

            history = conn.execute(
                "SELECT AVG(unit_price) as avg_price FROM price_history "
                "WHERE supplier_id=? AND material=? AND date >= date('now','-6 months')",
                (supplier_id, material),
            ).fetchone()

        if not history or history["avg_price"] is None:
            return False, None

        avg_price = history["avg_price"]
        tolerance = settings.auto_approve_price_tolerance
        if abs(unit_price - avg_price) / avg_price > tolerance:
            return False, None

        reason = (
            f"Fornecedor visto {supplier['times_used']}× (mín: {settings.auto_approve_min_supplier_uses}), "
            f"preço €{unit_price:.2f} vs média €{avg_price:.2f} (tolerância {tolerance*100:.0f}%), "
            f"valor total €{total_value:.2f} (limite €{settings.auto_approve_max_value_eur:.0f})"
        )
        return True, reason

    def approve(self, approval_id: str, resolved_by: str) -> bool:
        """Aprova uma entrada pendente. Retorna True se aprovado com sucesso."""
        now = datetime.now(timezone.utc).isoformat()
        with get_db() as conn:
            result = conn.execute(
                "UPDATE approval_queue SET status='approved', resolved_at=?, resolved_by=? "
                "WHERE id=? AND status='pending'",
                (now, resolved_by, approval_id),
            )
            updated = result.rowcount > 0

        if updated:
            logger.info(f"Aprovação {approval_id} aprovada por {resolved_by}")
        return updated

    def reject(self, approval_id: str, resolved_by: str, reason: str) -> bool:
        """Rejeita uma entrada pendente."""
        now = datetime.now(timezone.utc).isoformat()
        with get_db() as conn:
            result = conn.execute(
                "UPDATE approval_queue SET status='rejected', resolved_at=?, "
                "resolved_by=?, rejection_reason=? WHERE id=? AND status='pending'",
                (now, resolved_by, reason, approval_id),
            )
            updated = result.rowcount > 0

        if updated:
            logger.info(f"Aprovação {approval_id} rejeitada por {resolved_by}: {reason}")
        return updated

    def get_pending(self) -> list[dict]:
        """Lista todas as entradas pendentes, por ordem de prioridade e data."""
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM approval_queue WHERE status='pending' "
                "ORDER BY priority DESC, created_at ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get_by_id(self, approval_id: str) -> Optional[dict]:
        """Lê uma entrada pelo ID."""
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM approval_queue WHERE id=?", (approval_id,)
            ).fetchone()
        return dict(row) if row else None

    def expire_old(self) -> int:
        """Marca como expiradas as entradas pendentes cuja data de expiração passou."""
        now = datetime.now(timezone.utc).isoformat()
        with get_db() as conn:
            result = conn.execute(
                "UPDATE approval_queue SET status='expired' "
                "WHERE status='pending' AND expires_at IS NOT NULL AND expires_at < ?",
                (now,),
            )
            count = result.rowcount

        if count > 0:
            logger.warning(f"{count} entrada(s) na fila de aprovação expiraram sem resposta.")
        return count
