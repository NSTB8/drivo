"""Gestão de ligação à base de dados SQLite cifrada (SQLCipher)."""

import os
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

try:
    from sqlcipher3 import dbapi2 as sqlite3
    SQLCIPHER_AVAILABLE = True
except ImportError:
    import sqlite3  # type: ignore[no-redef]
    SQLCIPHER_AVAILABLE = False

from config.settings import settings

logger = logging.getLogger(__name__)


def _get_connection() -> sqlite3.Connection:
    """Cria uma ligação à base de dados com cifra (se SQLCipher disponível)."""
    db_path = Path(settings.database_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))

    if SQLCIPHER_AVAILABLE and settings.database_key:
        # Configurar cifra SQLCipher
        conn.execute(f"PRAGMA key = '{settings.database_key}'")
        conn.execute("PRAGMA cipher_page_size = 4096")
        conn.execute("PRAGMA kdf_iter = 64000")
        conn.execute("PRAGMA cipher_hmac_algorithm = HMAC_SHA1")
        conn.execute("PRAGMA cipher_kdf_algorithm = PBKDF2_HMAC_SHA1")
    elif not SQLCIPHER_AVAILABLE:
        logger.warning(
            "SQLCipher não disponível — base de dados não está cifrada. "
            "Instala sqlcipher3 para activar cifra em repouso."
        )

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Context manager para ligações à base de dados."""
    conn = _get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def run_migrations() -> None:
    """Aplica migrações pendentes por ordem numérica."""
    migrations_dir = Path(__file__).parent.parent / "schemas" / "migrations"

    with get_db() as conn:
        # Garantir que a tabela de versões existe
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_versions (
                version    INTEGER PRIMARY KEY,
                applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()

        applied = {
            row[0]
            for row in conn.execute("SELECT version FROM schema_versions")
        }

        migration_files = sorted(migrations_dir.glob("*.sql"))
        for migration_file in migration_files:
            version = int(migration_file.stem.split("_")[0])
            if version in applied:
                continue

            logger.info(f"A aplicar migração {migration_file.name}...")
            sql = migration_file.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.execute(
                "INSERT OR IGNORE INTO schema_versions(version) VALUES (?)",
                (version,),
            )
            conn.commit()
            logger.info(f"Migração {version} aplicada com sucesso.")
