"""Fixtures partilhadas para os testes do sistema NBRLux."""

import sqlite3
import os
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def temp_db(tmp_path, monkeypatch) -> Generator[str, None, None]:
    """Base de dados SQLite temporária com schema inicializado."""
    db_file = str(tmp_path / "test.db")

    # Monkeypatch settings antes de importar database
    from config.settings import settings
    monkeypatch.setattr(settings, "database_path", db_file)
    monkeypatch.setattr(settings, "database_key", "")

    # Executar migrations (usa settings.database_path que já foi patchado)
    from core.database import run_migrations
    run_migrations()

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
        "agent_id": "obras",
        "action_type": "colocar_encomenda",
        "action_title": "Encomenda de material eléctrico",
        "action_description": "Cabo eléctrico e tomadas para obra de teste",
        "payload": {
            "supplier_id": "sup-test",
            "material": "cabo_eletrico",
            "unit_price": 50.0,
            "quantity": 1.0,
        },
        "requester": "obras_agent",
        "priority": 1,
        "expires_hours": 48.0,
    }
