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
    assert item["resolved_by"] == "admin_123"


def test_reject_action(sample_approval):
    """Rejeitar uma acção deve mudar o seu estado para 'rejected'."""
    q = _make_queue()
    approval_id = q.create(**sample_approval)
    q.reject(approval_id, "admin_123", "Motivo de teste")

    item = q.get_by_id(approval_id)
    assert item["status"] == "rejected"


def test_auto_approve_small_value(temp_db):
    """Encomenda de baixo valor a fornecedor frequente deve ser auto-aprovada."""
    import uuid

    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    # Fornecedor com 5 utilizações
    conn.execute(
        "INSERT INTO suppliers(id, name, category, times_used) VALUES (?,?,?,?)",
        ("sup-1", "TestFornecedor Lda", "material", 5),
    )
    # Histórico de preços (necessário para calcular média)
    conn.execute(
        "INSERT INTO price_history(id, supplier_id, material, unit_price, quantity, date) "
        "VALUES (?,?,?,?,?,date('now'))",
        (str(uuid.uuid4()), "sup-1", "cabo_eletrico", 48.0, 1.0),
    )
    conn.commit()
    conn.close()

    q = _make_queue()
    # Payload com campos correctos; valor €50 < €100 e fornecedor com 5 usos (>= 3)
    payload = {
        "supplier_id": "sup-1",
        "material": "cabo_eletrico",
        "unit_price": 50.0,
        "quantity": 1.0,
    }
    result = q._check_auto_approvable_order(payload)
    ok, reason = result
    assert ok is True
    assert reason is not None


def test_no_auto_approve_large_value(temp_db):
    """Encomenda de valor elevado não deve ser auto-aprovada."""
    q = _make_queue()
    # unit_price * quantity = 500 > 100 → rejeita imediatamente
    payload = {
        "supplier_id": "sup-2",
        "material": "quadro_eletrico",
        "unit_price": 500.0,
        "quantity": 1.0,
    }
    ok, reason = q._check_auto_approvable_order(payload)
    assert ok is False


def test_no_auto_approve_new_supplier(temp_db):
    """Encomenda a fornecedor novo (< 3 usos) não deve ser auto-aprovada."""
    conn = sqlite3.connect(temp_db)
    conn.execute(
        "INSERT INTO suppliers(id, name, category, times_used) VALUES (?,?,?,?)",
        ("sup-3", "FornecedorNovo Lda", "material", 1),
    )
    conn.commit()
    conn.close()

    q = _make_queue()
    payload = {
        "supplier_id": "sup-3",
        "material": "cabo_eletrico",
        "unit_price": 30.0,
        "quantity": 1.0,
    }
    ok, reason = q._check_auto_approvable_order(payload)
    assert ok is False


def test_get_pending_excludes_resolved(sample_approval):
    """Aprovações já decididas não devem aparecer em get_pending()."""
    q = _make_queue()
    approval_id = q.create(**sample_approval)
    q.approve(approval_id, "admin")

    pending = q.get_pending()
    ids = [p["id"] for p in pending]
    assert approval_id not in ids
