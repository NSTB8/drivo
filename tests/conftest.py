"""Fixtures partilhadas para os testes do sistema NBRLux."""

import sqlite3
import tempfile
import os
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def temp_db(tmp_path, monkeypatch) -> Generator[str, None, None]:
    """Base de dados SQLite temporária com schema inicializado."""
    db_file = str(tmp_path / "test.db")

    monkeypatch.setenv("DATABASE_PATH", db_file)
    monkeypatch.setenv("DATABASE_KEY", "")

    # Importar após monkeypatch para que settings use o novo valor
    from config.settings import settings
    monkeypatch.setattr(settings, "database_path", db_file)
    monkeypatch.setattr(settings, "database_key", "")

    # Executar migrations
    migrations_dir = Path(__file__).parent.parent / "schemas" / "migrations"
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row

    for sql_file in sorted(migrations_dir.glob("*.sql")):
        conn.executescript(sql_file.read_text())

    conn.commit()
    conn.close()

    yield db_file


@pytest.fixture
def mock_anthropic():
    """Mock do cliente Anthropic que retorna respostas de teste."""
    mock_usage = MagicMock()
    mock_usage.input_tokens = 100
    mock_usage.output_tokens = 50

    mock_content = MagicMock()
    mock_content.text = "Resposta de teste"

    mock_response = MagicMock()
    mock_response.content = [mock_content]
    mock_response.usage = mock_usage

    mock_messages = MagicMock()
    mock_messages.create.return_value = mock_response

    mock_client = MagicMock()
    mock_client.messages = mock_messages

    with patch("anthropic.Anthropic", return_value=mock_client):
        yield mock_client


@pytest.fixture
def sample_approval() -> dict:
    """Payload de aprovação de exemplo para testes."""
    return {
        "action_type": "colocar_encomenda",
        "agent_id": "obras",
        "user_id": "123456",
        "payload": {
            "supplier": "TestFornecedor Lda",
            "value": 50.0,
            "description": "Material de teste para obra",
        },
    }
