"""Memória partilhada do sistema com controlo de acesso por scope."""

import uuid
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from core.database import get_db
from core.exceptions import InsufficientPermissions

logger = logging.getLogger(__name__)

# Mapa de permissões por agente
# Formato: agent_id -> {"read": [scopes], "write": [scopes]}
# "*" significa acesso total
AGENT_PERMISSIONS: dict[str, dict[str, list[str]]] = {
    "boss": {
        "read": ["*"],  # Boss lê tudo
        "write": [],    # Boss não escreve directamente
    },
    "obras": {
        "read": ["projetos", "fornecedores", "processos", "conhecimento_tecnico"],
        "write": ["projetos"],
    },
    "empresa": {
        "read": ["equipa", "frota", "processos"],
        "write": ["equipa", "frota"],
    },
    "scie": {
        "read": ["projetos", "clientes", "conhecimento_tecnico"],
        "write": ["scie"],
    },
    "renovaveis": {
        "read": ["projetos", "clientes", "conhecimento_tecnico"],
        "write": ["renovaveis"],
    },
    "concursos": {
        "read": ["empresa", "estrategia", "conhecimento_tecnico"],
        "write": ["concursos"],
    },
    "digital": {
        "read": ["empresa", "clientes", "estrategia"],
        "write": [],  # Digital não escreve memória
    },
    "direcao": {
        "read": ["*"],  # Direção lê tudo
        "write": [],    # Direção não escreve
    },
}

# Scopes válidos de company_facts
VALID_CATEGORIES = {
    "empresa", "clientes", "fornecedores", "projetos",
    "equipa", "processos", "conhecimento_tecnico", "estrategia",
}

# Scopes de agent_memory (podem ser usados livremente dentro das permissões)
VALID_AGENT_SCOPES = VALID_CATEGORIES | {
    "scie", "renovaveis", "concursos", "frota", "rh",
}


def _has_read_permission(agent_id: str, scope: str) -> bool:
    perms = AGENT_PERMISSIONS.get(agent_id, {"read": [], "write": []})
    return "*" in perms["read"] or scope in perms["read"]


def _has_write_permission(agent_id: str, scope: str) -> bool:
    perms = AGENT_PERMISSIONS.get(agent_id, {"read": [], "write": []})
    return "*" in perms.get("write", []) or scope in perms.get("write", [])


class SharedMemory:
    """Acesso à memória partilhada com aplicação de permissões por scope.

    Cada instância está vinculada a um agent_id. Tentativas de leitura
    ou escrita fora do scope permitido levantam InsufficientPermissions.
    """

    def __init__(self, agent_id: str):
        self.agent_id = agent_id

    # ── Factos da empresa ──────────────────────────────────────────────────

    def get_facts(self, category: str) -> list[dict]:
        """Lê factos de uma categoria da memória empresarial."""
        if not _has_read_permission(self.agent_id, category):
            raise InsufficientPermissions(self.agent_id, category, "ler")

        with get_db() as conn:
            rows = conn.execute(
                "SELECT id, category, key, value, source, updated_at "
                "FROM company_facts WHERE category = ? ORDER BY key",
                (category,),
            ).fetchall()
        return [dict(row) for row in rows]

    def set_fact(self, category: str, key: str, value: str) -> str:
        """Escreve ou actualiza um facto empresarial."""
        if not _has_write_permission(self.agent_id, category):
            raise InsufficientPermissions(self.agent_id, category, "escrever")

        fact_id = str(uuid.uuid4())
        with get_db() as conn:
            existing = conn.execute(
                "SELECT id FROM company_facts WHERE category=? AND key=?",
                (category, key),
            ).fetchone()

            if existing:
                conn.execute(
                    "UPDATE company_facts SET value=?, agent_id=?, updated_at=? "
                    "WHERE category=? AND key=?",
                    (value, self.agent_id, datetime.now(timezone.utc).isoformat(), category, key),
                )
                return existing["id"]
            else:
                conn.execute(
                    "INSERT INTO company_facts(id, category, key, value, source, agent_id) "
                    "VALUES (?,?,?,?,'agente',?)",
                    (fact_id, category, key, value, self.agent_id),
                )
                return fact_id

    def get_all_facts_for_context(self) -> dict[str, list[dict]]:
        """Retorna todos os factos a que o agente tem acesso — para prompt de contexto."""
        result: dict[str, list[dict]] = {}
        perms = AGENT_PERMISSIONS.get(self.agent_id, {"read": [], "write": []})
        categories = VALID_CATEGORIES if "*" in perms["read"] else set(perms["read"])

        for cat in categories:
            if cat in VALID_CATEGORIES:
                try:
                    result[cat] = self.get_facts(cat)
                except InsufficientPermissions:
                    pass
        return result

    # ── Projetos ──────────────────────────────────────────────────────────

    def get_project(self, project_id: str) -> Optional[dict]:
        """Lê um projecto pelo ID."""
        if not _has_read_permission(self.agent_id, "projetos"):
            raise InsufficientPermissions(self.agent_id, "projetos", "ler")

        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id=?", (project_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_active_projects(self) -> list[dict]:
        """Lista projectos em curso."""
        if not _has_read_permission(self.agent_id, "projetos"):
            raise InsufficientPermissions(self.agent_id, "projetos", "ler")

        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM projects WHERE status IN ('adjudicado','em_obra') "
                "ORDER BY start_date DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    # ── Fornecedores ──────────────────────────────────────────────────────

    def get_supplier(self, supplier_id: str) -> Optional[dict]:
        """Lê um fornecedor pelo ID."""
        if not _has_read_permission(self.agent_id, "fornecedores"):
            raise InsufficientPermissions(self.agent_id, "fornecedores", "ler")

        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM suppliers WHERE id=?", (supplier_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_supplier_price_history(
        self, supplier_id: str, material: str
    ) -> list[dict]:
        """Lê historial de preços de um material de um fornecedor."""
        if not _has_read_permission(self.agent_id, "fornecedores"):
            raise InsufficientPermissions(self.agent_id, "fornecedores", "ler")

        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM price_history WHERE supplier_id=? AND material=? "
                "ORDER BY date DESC LIMIT 20",
                (supplier_id, material),
            ).fetchall()
        return [dict(row) for row in rows]

    # ── Memória do agente ─────────────────────────────────────────────────

    def set_agent_memory(self, key: str, value: Any, scope: Optional[str] = None) -> None:
        """Guarda um valor na memória do agente.

        O scope é validado contra as permissões de escrita do agente.
        """
        effective_scope = scope or self.agent_id
        if not _has_write_permission(self.agent_id, effective_scope):
            # Agentes sem permissão de escrita podem guardar na sua própria scope
            if effective_scope != self.agent_id:
                raise InsufficientPermissions(self.agent_id, effective_scope, "escrever")

        with get_db() as conn:
            conn.execute(
                """INSERT INTO agent_memory(id, agent_id, scope, key, value, updated_at)
                   VALUES (?,?,?,?,?,?)
                   ON CONFLICT(agent_id, scope, key) DO UPDATE
                   SET value=excluded.value, updated_at=excluded.updated_at""",
                (
                    str(uuid.uuid4()),
                    self.agent_id,
                    effective_scope,
                    key,
                    str(value),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def get_agent_memory(self, key: str, scope: Optional[str] = None) -> Optional[str]:
        """Lê um valor da memória do agente."""
        effective_scope = scope or self.agent_id
        if not _has_read_permission(self.agent_id, effective_scope):
            if effective_scope != self.agent_id:
                raise InsufficientPermissions(self.agent_id, effective_scope, "ler")

        with get_db() as conn:
            row = conn.execute(
                "SELECT value FROM agent_memory WHERE agent_id=? AND scope=? AND key=? "
                "AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)",
                (self.agent_id, effective_scope, key),
            ).fetchone()
        return row["value"] if row else None
