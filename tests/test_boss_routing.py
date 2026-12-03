"""Testes de roteamento do BossAgent."""

import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture(autouse=True)
def use_temp_db(temp_db):
    pass


def _make_boss(mock_anthropic):
    from agents.boss import BossAgent
    from agents.obras import ObrasAgent
    from agents.scie import SCIEAgent
    from agents.concursos import ConcursosAgent

    boss = BossAgent()
    boss.register_agent(ObrasAgent())
    boss.register_agent(SCIEAgent())
    boss.register_agent(ConcursosAgent())

    return boss


def test_boss_routes_to_obras(mock_anthropic):
    """Mensagem sobre orçamento deve ser roteada para o agente obras."""
    boss = _make_boss(mock_anthropic)

    # Mock da classificação para retornar "obras"
    with patch.object(boss, "_classify", return_value="obras"):
        # Mock do agente obras para verificar que é chamado
        mock_obras = MagicMock()
        mock_obras.agent_id = "obras"
        mock_obras.handle.return_value = "Orçamento preparado"
        boss._agents["obras"] = mock_obras

        result = boss.route("quero fazer um orçamento para obra", "user_123")

    mock_obras.handle.assert_called_once()
    assert result == "Orçamento preparado"


def test_boss_routes_to_scie(mock_anthropic):
    """Mensagem sobre SCIE deve ser roteada para o agente scie."""
    boss = _make_boss(mock_anthropic)

    with patch.object(boss, "_classify", return_value="scie"):
        mock_scie = MagicMock()
        mock_scie.agent_id = "scie"
        mock_scie.handle.return_value = "Prazos SCIE verificados"
        boss._agents["scie"] = mock_scie

        result = boss.route("verificar prazos de inspecção SCIE", "user_123")

    mock_scie.handle.assert_called_once()
    assert result == "Prazos SCIE verificados"


def test_boss_routes_to_concursos(mock_anthropic):
    """Mensagem sobre concursos públicos deve ser roteada para o agente concursos."""
    boss = _make_boss(mock_anthropic)

    with patch.object(boss, "_classify", return_value="concursos"):
        mock_concursos = MagicMock()
        mock_concursos.agent_id = "concursos"
        mock_concursos.handle.return_value = "3 concursos encontrados"
        boss._agents["concursos"] = mock_concursos

        result = boss.route("pesquisar concursos públicos", "user_123")

    mock_concursos.handle.assert_called_once()
    assert result == "3 concursos encontrados"


def test_boss_daily_digest_runs(mock_anthropic):
    """daily_digest() deve retornar um string não vazio."""
    boss = _make_boss(mock_anthropic)
    result = boss.daily_digest()
    assert isinstance(result, str)
    assert len(result) > 0


def test_boss_unknown_agent_fallback(mock_anthropic):
    """Se classificação retornar agente desconhecido, boss responde directamente."""
    boss = _make_boss(mock_anthropic)

    with patch.object(boss, "_classify", return_value="agente_inexistente"), \
         patch.object(boss, "call_claude", return_value="Resposta directa do Boss"):
        result = boss.route("pergunta genérica", "user_123")

    # Deve retornar alguma resposta sem levantar excepção
    assert isinstance(result, str)
    assert len(result) > 0
