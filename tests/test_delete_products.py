"""Tests for Admin Delete Products sidebar tab, confirmation flow, PO block, deactivate, audit log, and RBAC."""

import sqlite3

from fastapi.testclient import TestClient
import pytest

from app.db import get_db
from app.main import app
from init_db import init_database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Run every test against an isolated temporary SQLite database."""
    db_file = tmp_path / "test_delete_products.db"
    monkeypatch.setenv("INVENTORY_DB_PATH", str(db_file))
    init_database(db_path=db_file, seed=True, fresh=True)
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str, role: str = "USER"):
    return client.post(
        "/login",
        data={"username": username, "password": password, "role": role},
        follow_redirects=False,
    )


def test_delete_products_sidebar_visibility_and_rbac(client: TestClient):
    """ADMIN sees and accesses Delete Products; USER has tab hidden and routes blocked (403)."""
    # Unauthenticated UI request redirects to relative login page
    anon = client.get("/ui/products/delete", follow_redirects=False)
    assert anon.status_code == 303
    assert anon.headers["location"] == "../../login"

    # USER: tab hidden in sidebar and endpoints return 403
    assert _login(client, "cashier1", "cashier123", role="USER").status_code == 303
    dash_user = client.get("/dashboard")
    assert dash_user.status_code == 200
    assert "Logged in: cashier1 (USER)" in dash_user.text
    assert "ui/products/delete" not in dash_user.text

    assert client.get("/ui/products/delete").status_code == 403
    assert client.delete("/products/1").status_code == 403
    assert client.patch("/products/1/deactivate").status_code == 403
    assert client.post("/products/1/deactivate").status_code == 403
    client.get("/logout")

    # ADMIN: tab visible right after Products & Stock, and page renders with count badge & modal
    assert _login(client, "admin", "admin123", role="ADMIN").status_code == 303
    del_page = client.get("/ui/products/delete")
    assert del_page.status_code == 200
    assert "Delete Products" in del_page.text
    assert 'href="../../ui/products/delete"' in del_page.text
    assert "Are you sure you want to delete" in del_page.text
    assert "confirmDeleteModal" in del_page.text
    assert "Delete Selected" in del_page.text
    assert "window.alert" not in del_page.text
    assert "window.confirm" not in del_page.text
    assert " products</span>" in del_page.text


def test_delete_product_without_orders_clears_low_stock_and_logs_audit(client: TestClient):
    """Deleting a product with no POs deletes stock/low-stock alert and writes PRODUCT_DELETED."""
    assert _login(client, "admin", "admin123", role="ADMIN").status_code == 303

    # Create a low-stock disposable item with no supplier (so no auto-PO is created)
    created = client.post(
        "/products",
        json={
            "name": "Temp Low Stock Item",
            "category_id": 2,
            "unit_price": 4.50,
            "opening_stock": 5,
            "reorder_level": 20,
            "reorder_quantity": 30,
        },
    )
    assert created.status_code == 201
    pid = created.json()["product_id"]
    assert created.json()["po_created"] is None

    # Confirm it currently appears in low-stock report
    low_before = client.get("/reports/low-stock").json()
    assert any(item["product_id"] == pid for item in low_before)

    # Delete product
    resp = client.delete(f"/products/{pid}")
    assert resp.status_code == 200
    assert resp.json()["message"] == "Product deleted"

    # Confirm product, stock, and low-stock alerts are completely removed
    low_after = client.get("/reports/low-stock").json()
    assert not any(item["product_id"] == pid for item in low_after)

    with get_db() as conn:
        assert conn.execute("SELECT 1 FROM product WHERE product_id = ?;", (pid,)).fetchone() is None
        assert conn.execute("SELECT 1 FROM stock WHERE product_id = ?;", (pid,)).fetchone() is None
        audit = conn.execute(
            """
            SELECT action, old_value, changed_by, changed_at
            FROM audit_log
            WHERE table_name = 'product' AND record_id = ? AND action = 'PRODUCT_DELETED';
            """,
            (pid,),
        ).fetchone()
        assert audit is not None
        assert "Temp Low Stock Item" in audit["old_value"]
        assert audit["changed_by"] == "admin"
        assert audit["changed_at"]

    # Deleting non-existent ID returns 404
    missing = client.delete(f"/products/{pid}")
    assert missing.status_code == 404

    # Refreshed UI page with success query displays green alert
    refreshed = client.get("/ui/products/delete?msg=Product+deleted")
    assert refreshed.status_code == 200
    assert "Product deleted" in refreshed.text
    assert "Temp Low Stock Item" not in refreshed.text


def test_delete_blocked_when_po_exists_and_deactivate_works(client: TestClient):
    """Products with PO history block DELETE and offer Deactivate; reports & auto-reorder keep working."""
    assert _login(client, "admin", "admin123", role="ADMIN").status_code == 303

    # Trigger a PO for Product #1 (Mineral Water 1L) or use seeded PO product (#9)
    # Create a new product with low opening stock + supplier so an auto-PO is raised immediately.
    created = client.post(
        "/products",
        json={
            "name": "Sparkling Water PO Item",
            "category_id": 1,
            "supplier_id": 1,
            "unit_price": 2.25,
            "opening_stock": 5,
            "reorder_level": 20,
            "reorder_quantity": 40,
        },
    )
    assert created.status_code == 201
    pid = created.json()["product_id"]
    po_id = created.json()["po_created"]
    assert po_id is not None

    # Attempt delete -> blocked with exact required message and can_deactivate=True
    blocked = client.delete(f"/products/{pid}")
    assert blocked.status_code == 400
    data = blocked.json()
    assert data["detail"] == "This product has purchase order history and cannot be deleted."
    assert data["can_deactivate"] is True

    # Deactivate instead
    deact = client.patch(f"/products/{pid}/deactivate")
    assert deact.status_code == 200
    assert deact.json()["message"] == "Product deactivated"

    # Hidden from active product listings, Delete Products table, and low-stock alerts
    assert not any(p["product_id"] == pid for p in client.get("/products").json())
    assert not any(p["product_id"] == pid for p in client.get("/reports/low-stock").json())
    assert "Sparkling Water PO Item" not in client.get("/ui/products").text
    assert "Sparkling Water PO Item" not in client.get("/ui/products/delete").text

    # Ignored by sales / auto-reorder once deactivated
    sale_deactivated = client.post("/sales", json={"product_id": pid, "qty": 1})
    assert sale_deactivated.status_code == 400

    # Existing purchase orders and reports still work cleanly
    po_resp = client.get(f"/purchase-orders/{po_id}")
    assert po_resp.status_code == 200
    assert any(item["product_id"] == pid for item in po_resp.json()["items"])
    assert client.get("/ui/orders").status_code == 200
    assert "Sparkling Water PO Item" in client.get("/ui/orders").text
    assert client.get("/ui/reports").status_code == 200

    # Audit log has PRODUCT_DEACTIVATED with product name, admin username, and timestamp
    with get_db() as conn:
        audit = conn.execute(
            """
            SELECT action, old_value, new_value, changed_by, changed_at
            FROM audit_log
            WHERE table_name = 'product' AND record_id = ? AND action = 'PRODUCT_DEACTIVATED';
            """,
            (pid,),
        ).fetchone()
        assert audit is not None
        assert "Sparkling Water PO Item" in audit["old_value"]
        assert audit["new_value"] == "is_active=0"
        assert audit["changed_by"] == "admin"
        assert audit["changed_at"]

    # Auto-reorder still works for remaining active products (Product #1 has stock=120, reorder_level=30)
    reorder_sale = client.post("/sales", json={"product_id": 1, "qty": 95, "strategy": "CHEAPEST"})
    assert reorder_sale.status_code == 200
    assert reorder_sale.json()["po_created"] is not None


def test_migration_delete_products_preserves_audit_rows(tmp_path):
    """Upgrading a DB lacking PRODUCT_DELETED/PRODUCT_DEACTIVATED preserves audit_log data."""
    db_file = tmp_path / "pre_delete_tab.db"
    init_database(db_path=db_file, seed=True, fresh=True)

    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        DROP TRIGGER IF EXISTS trg_audit_product_insert;
        DROP TRIGGER IF EXISTS trg_audit_product_update;
        DROP TRIGGER IF EXISTS trg_audit_product_delete;
        DROP TRIGGER IF EXISTS trg_audit_stock_insert;
        DROP TRIGGER IF EXISTS trg_audit_stock_update;
        DROP TRIGGER IF EXISTS trg_audit_po_insert;
        DROP TRIGGER IF EXISTS trg_audit_po_update;
        DROP TABLE audit_log;
        CREATE TABLE audit_log (
            log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT    NOT NULL,
            record_id  INTEGER NOT NULL,
            action     TEXT    NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE', 'USER_SIGNUP')),
            old_value  TEXT,
            new_value  TEXT,
            changed_by TEXT    NOT NULL DEFAULT 'system',
            changed_at TEXT    NOT NULL DEFAULT (datetime('now'))
        );
        INSERT INTO audit_log (table_name, record_id, action, new_value, changed_by)
        VALUES ('users', 2, 'USER_SIGNUP', 'username=cashier_new,role=STAFF', 'cashier_new');
        """
    )
    conn.close()

    init_database(db_path=db_file, migrate=True)

    conn = sqlite3.connect(db_file)
    try:
        preserved = conn.execute(
            "SELECT action, changed_by FROM audit_log WHERE record_id = 2 AND action = 'USER_SIGNUP';"
        ).fetchone()
        assert preserved == ("USER_SIGNUP", "cashier_new")

        conn.execute(
            "INSERT INTO audit_log (table_name, record_id, action, old_value, changed_by) "
            "VALUES ('product', 88, 'PRODUCT_DELETED', 'name=Sample', 'admin');"
        )
        conn.execute(
            "INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by) "
            "VALUES ('product', 89, 'PRODUCT_DEACTIVATED', 'name=SamplePO', 'is_active=0', 'admin');"
        )
        conn.commit()
    finally:
        conn.close()
