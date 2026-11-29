"""Testes da fila de aprovação — ApprovalQueue."""

import sqlite3
import pytest

from core.approval_queue import ApprovalQueue


@pytest.fixture(autouse=True)
def use_temp_db(temp_db):
    """Garante que todos os testes usam a BD temporária."""
    pass


def _make_queue() -> ApprovalQueue:
    return ApprovalQueue()


def test_create_approval(sample_approval):
    """create() deve retornar um UUID e aparecer em get_pending()."""
    q = _make_queue()
    approval_id = q.create(**sample_approval)

    assert approval_id  # deve ser uma string não vazia
    assert len(approval_id) == 36  # UUID4

    pending = q.get_pending()
    ids = [p["id"] for p in pending]
    assert approval_id in ids


def test_approve_action(sample_approval):
    """Aprovar uma acção deve mudar o seu estado para 'approved'."""
    q = _make_queue()
    approval_id = q.create(**sample_approval)
    q.approve(approval_id, "admin_123")

    item = q.get_by_id(approval_id)
    assert item["status"] == "approved"
    assert item["decided_by"] == "admin_123"


def test_reject_action(sample_approval):
    """Rejeitar uma acção deve mudar o seu estado para 'rejected'."""
    q = _make_queue()
    approval_id = q.create(**sample_approval)
    q.reject(approval_id, "admin_123", "Motivo de teste")

    item = q.get_by_id(approval_id)
    assert item["status"] == "rejected"


def test_auto_approve_small_value(temp_db, sample_approval):
    """Encomenda de baixo valor a fornecedor frequente deve ser auto-aprovada."""
    import sqlite3
    from config.settings import settings

    # Registar fornecedor com 5 utilizações
    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "INSERT INTO suppliers(id, name, category, times_used) VALUES (?,?,?,?)",
        ("sup-1", "TestFornecedor Lda", "material", 5),
    )
    conn.commit()
    conn.close()

    q = _make_queue()
    # Valor abaixo do limite (€100) e fornecedor com 5 usos (>= 3)
    payload = {
        "supplier": "TestFornecedor Lda",
        "value": 50.0,
        "unit_price": 50.0,
        "description": "Material de teste",
    }
    result = q._check_auto_approvable_order(payload)
    assert result is True


def test_no_auto_approve_large_value(temp_db):
    """Encomenda de valor elevado não deve ser auto-aprovada."""
    import sqlite3

    conn = sqlite3.connect(temp_db)
    conn.execute(
        "INSERT INTO suppliers(id, name, category, times_used) VALUES (?,?,?,?)",
        ("sup-2", "FornecedorGrande Lda", "equipamento", 10),
    )
    conn.commit()
    conn.close()

    q = _make_queue()
    payload = {
        "supplier": "FornecedorGrande Lda",
        "value": 500.0,
        "unit_price": 500.0,
        "description": "Equipamento caro",
    }
    result = q._check_auto_approvable_order(payload)
    assert result is False


def test_no_auto_approve_new_supplier(temp_db):
    """Encomenda a fornecedor novo (< 3 usos) não deve ser auto-aprovada."""
    import sqlite3

    conn = sqlite3.connect(temp_db)
    conn.execute(
        "INSERT INTO suppliers(id, name, category, times_used) VALUES (?,?,?,?)",
        ("sup-3", "FornecedorNovo Lda", "material", 1),
    )
    conn.commit()
    conn.close()

    q = _make_queue()
    payload = {
        "supplier": "FornecedorNovo Lda",
        "value": 30.0,
        "unit_price": 30.0,
        "description": "Material barato",
    }
    result = q._check_auto_approvable_order(payload)
    assert result is False


def test_get_pending_excludes_resolved(sample_approval):
    """Aprovações já decididas não devem aparecer em get_pending()."""
    q = _make_queue()
    approval_id = q.create(**sample_approval)
    q.approve(approval_id, "admin")

    pending = q.get_pending()
    ids = [p["id"] for p in pending]
    assert approval_id not in ids
