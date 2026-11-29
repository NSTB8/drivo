"""Testes de permissões de memória — cada agente só acede aos seus scopes."""

import pytest

from core.memory import SharedMemory, AGENT_PERMISSIONS, _has_read_permission, _has_write_permission
from core.exceptions import InsufficientPermissions


@pytest.fixture(autouse=True)
def use_temp_db(temp_db):
    pass


# ------------------------------------------------------------------
# Boss — lê tudo
# ------------------------------------------------------------------

def test_boss_reads_projetos():
    """Boss pode ler scope 'projetos'."""
    assert _has_read_permission("boss", "projetos") is True


def test_boss_reads_equipa():
    assert _has_read_permission("boss", "equipa") is True


def test_boss_reads_estrategia():
    assert _has_read_permission("boss", "estrategia") is True


# ------------------------------------------------------------------
# Obras — lê projetos/fornecedores/processos/conhecimento_tecnico
# ------------------------------------------------------------------

def test_obras_reads_projetos():
    assert _has_read_permission("obras", "projetos") is True


def test_obras_reads_fornecedores():
    assert _has_read_permission("obras", "fornecedores") is True


def test_obras_cannot_read_equipa():
    """Obras não pode ler scope 'equipa'."""
    assert _has_read_permission("obras", "equipa") is False


def test_obras_cannot_read_estrategia():
    """Obras não pode ler scope 'estrategia'."""
    assert _has_read_permission("obras", "estrategia") is False


def test_obras_reading_equipa_raises(temp_db):
    """SharedMemory de obras levanta InsufficientPermissions ao tentar ler equipa."""
    m = SharedMemory("obras")
    with pytest.raises(InsufficientPermissions):
        m.get_facts("equipa")


# ------------------------------------------------------------------
# Digital — sem permissão de escrita
# ------------------------------------------------------------------

def test_digital_cannot_write_any_scope():
    """Digital não tem permissão de escrita em nenhum scope."""
    assert _has_write_permission("digital", "empresa") is False


def test_digital_cannot_write_projetos():
    assert _has_write_permission("digital", "projetos") is False


# ------------------------------------------------------------------
# SCIE — lê projetos/clientes/conhecimento_tecnico, escreve scie
# ------------------------------------------------------------------

def test_scie_writes_scie_scope():
    """SCIE pode escrever no scope 'scie'."""
    assert _has_write_permission("scie", "scie") is True


def test_scie_cannot_write_projetos():
    """SCIE não pode escrever no scope 'projetos'."""
    assert _has_write_permission("scie", "projetos") is False


def test_scie_reads_clientes():
    assert _has_read_permission("scie", "clientes") is True


def test_scie_cannot_read_equipa():
    assert _has_read_permission("scie", "equipa") is False


# ------------------------------------------------------------------
# Direção — lê tudo, não escreve
# ------------------------------------------------------------------

def test_direcao_reads_all_scopes():
    """Direção pode ler qualquer scope."""
    for scope in ["projetos", "clientes", "fornecedores", "equipa", "estrategia", "empresa"]:
        assert _has_read_permission("direcao", scope) is True


def test_direcao_cannot_write():
    """Direção não tem permissão de escrita."""
    assert _has_write_permission("direcao", "empresa") is False


# ------------------------------------------------------------------
# Verificar que AGENT_PERMISSIONS está definido para todos os agentes
# ------------------------------------------------------------------

def test_all_agents_have_permissions():
    """Todos os agentes esperados devem ter permissões definidas."""
    expected = {"boss", "obras", "empresa", "scie", "renovaveis", "concursos", "digital", "direcao"}
    assert expected.issubset(set(AGENT_PERMISSIONS.keys()))
