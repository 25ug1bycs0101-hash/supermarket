"""
tests/test_reorder.py — pytest suite for the MySQL-backed reorder system.

Test cases
----------
a) A sale that drops stock below reorder_level creates exactly 1 PO.
b) A second sale does NOT create a duplicate PO (open-PO guard).
c) Receiving the PO restores stock correctly.
d) audit_log is populated after each change.
e) A sale that exceeds stock is rejected.
"""

import pytest
from app.services.inventory import record_sale, receive_po, SupplierStrategy


# ── a) Sale below reorder_level → exactly one PO ─────────────────────────────
def test_a_sale_creates_exactly_one_po(conn):
    # Stock = 30, reorder_level = 20 → sell 15 → remaining = 15 ≤ 20 → PO raised
    result = record_sale(1, 15, conn)
    conn.commit()

    assert result["qty_remaining"] == 15
    assert result["po_created"] is not None, "Expected a PO to be created"

    pos = conn.execute(
        "SELECT * FROM purchase_order WHERE status IN ('PENDING','SENT')"
    ).fetchall()
    assert len(pos) == 1, f"Expected 1 open PO, got {len(pos)}"

    items = conn.execute(
        "SELECT * FROM po_item WHERE po_id = %s", (pos[0]["po_id"],)
    ).fetchall()
    assert len(items) == 1
    assert items[0]["product_id"] == 1


# ── b) Second sale must NOT raise a duplicate PO ─────────────────────────────
def test_b_no_duplicate_po_on_second_sale(conn):
    record_sale(1, 15, conn)   # → creates PO
    conn.commit()
    record_sale(1, 5, conn)    # → open PO exists, no new PO
    conn.commit()

    pos = conn.execute(
        "SELECT * FROM purchase_order WHERE status IN ('PENDING','SENT')"
    ).fetchall()
    assert len(pos) == 1, f"Expected 1 open PO after two sales, got {len(pos)}"


# ── c) Receiving the PO restores stock ───────────────────────────────────────
def test_c_receiving_po_restores_stock(conn):
    record_sale(1, 15, conn)
    conn.commit()

    po_row = conn.execute(
        "SELECT po_id FROM purchase_order WHERE status = 'PENDING'"
    ).fetchone()
    assert po_row is not None

    po_id = po_row["po_id"]
    qty_before = conn.execute(
        "SELECT quantity_on_hand FROM stock WHERE product_id = 1"
    ).fetchone()["quantity_on_hand"]

    receive_po(po_id, conn)
    conn.commit()

    # PO should be RECEIVED
    po = conn.execute(
        "SELECT status FROM purchase_order WHERE po_id = %s", (po_id,)
    ).fetchone()
    assert po["status"] == "RECEIVED"

    # Stock should have increased by the PO quantity
    ordered_qty = conn.execute(
        "SELECT quantity FROM po_item WHERE po_id = %s", (po_id,)
    ).fetchone()["quantity"]

    qty_after = conn.execute(
        "SELECT quantity_on_hand FROM stock WHERE product_id = 1"
    ).fetchone()["quantity_on_hand"]
    assert qty_after == qty_before + ordered_qty


# ── d) audit_log is written for each relevant change ─────────────────────────
def test_d_audit_log_populated(conn):
    record_sale(1, 15, conn)
    conn.commit()

    logs = conn.execute(
        "SELECT * FROM audit_log WHERE table_name IN ('stock','purchase_order')"
    ).fetchall()

    # Expect at minimum: 1 stock UPDATE + 1 PO INSERT
    tables_logged = {row["table_name"] for row in logs}
    assert "stock"          in tables_logged, "stock audit entry missing"
    assert "purchase_order" in tables_logged, "purchase_order audit entry missing"


# ── e) Oversized sale is rejected ─────────────────────────────────────────────
def test_e_sale_exceeding_stock_is_rejected(conn):
    with pytest.raises(ValueError, match="INSUFFICIENT_STOCK"):
        record_sale(1, 999, conn)   # stock = 30, requesting 999

    # Stock must be unchanged
    qty = conn.execute(
        "SELECT quantity_on_hand FROM stock WHERE product_id = 1"
    ).fetchone()["quantity_on_hand"]
    assert qty == 30, "Stock should be unchanged after rejected sale"
