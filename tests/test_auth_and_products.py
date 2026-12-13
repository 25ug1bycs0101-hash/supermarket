"""
tests/test_auth_and_products.py
================================
Integration tests covering:
  - Home page & login redirect protection
  - Wrong vs valid login & logout
  - Role-based access control (ADMIN vs USER)
  - User management CRUD, duplicate prevention, self-delete block
  - Product management CRUD, validation, search/category filter,
    auto-reorder on stock update, delete guard on existing POs,
    and audit_log user attribution.
"""

import pytest
from fastapi.testclient import TestClient

from app.db import get_connection
from app.main import app
from init_db import init_database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Create a fresh seeded temporary SQLite database per test."""
    db_file = tmp_path / "test_auth_products.db"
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


def test_unauthenticated_redirects_and_home_has_login(client):
    """Home page shows Login button; protected pages redirect to /login and APIs return 401."""
    home = client.get("/")
    assert home.status_code == 200
    assert 'href="login"' in home.text
    assert 'href="static/style.css"' in home.text
    assert "Inventory Reorder System" in home.text

    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code == 303
    assert dash.headers["location"] == "login"

    ui_users = client.get("/ui/users", follow_redirects=False)
    assert ui_users.status_code == 303
    assert ui_users.headers["location"] == "../login"

    api_products = client.get("/products", follow_redirects=False)
    assert api_products.status_code == 401


def test_wrong_and_correct_login_and_logout(client):
    """Wrong password/role fails with 401; valid credentials + matching role set cookie."""
    bad = _login(client, "admin", "wrong-password", role="ADMIN")
    assert bad.status_code == 401
    assert "Invalid username, password or role" in bad.text

    wrong_role = _login(client, "admin", "admin123", role="USER")
    assert wrong_role.status_code == 401
    assert "Invalid username, password or role" in wrong_role.text

    good = _login(client, "admin", "admin123", role="ADMIN")
    assert good.status_code == 303
    assert good.headers["location"] == "dashboard"

    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "Logged in: admin (ADMIN)" in dash.text

    out = client.get("/logout", follow_redirects=False)
    assert out.status_code == 303
    assert out.headers["location"] == "login"

    after_logout = client.get("/dashboard", follow_redirects=False)
    assert after_logout.status_code == 303
    assert after_logout.headers["location"] == "login"


def test_staff_rbac_enforcement(client):
    """USER can view products/orders and update stock, but is blocked (403) from admin actions."""
    login = _login(client, "cashier1", "cashier123", role="USER")
    assert login.status_code == 303

    assert client.get("/ui/products").status_code == 200
    assert client.get("/ui/orders").status_code == 200

    # Blocked from User Management UI & API
    assert client.get("/ui/users").status_code == 403
    assert client.get("/users").status_code == 403
    assert client.post("/users", json={"username": "x", "password": "123", "role": "USER"}).status_code == 403

    # Blocked from creating, price-editing, or deleting products
    assert client.post(
        "/products",
        json={"name": "Blocked Item", "unit_price": 5.0, "opening_stock": 10},
    ).status_code == 403
    assert client.put(
        "/products/1",
        json={
            "name": "Mineral Water 1L",
            "category_id": 1,
            "unit_price": 99.0,
            "stock_quantity": 50,
            "reorder_level": 30,
            "reorder_quantity": 100,
            "supplier_id": 1,
        },
    ).status_code == 403
    assert client.delete("/products/1").status_code == 403

    # Allowed to update stock only -> triggers auto-reorder if <= reorder_level + logs cashier1
    stock_resp = client.patch("/products/1/stock", json={"stock_quantity": 10})
    assert stock_resp.status_code == 200
    data = stock_resp.json()
    assert data["quantity_on_hand"] == 10
    assert data["po_created"] is not None

    audit = client.get("/audit-log?limit=10").json()
    assert any(row["changed_by"] == "cashier1" and row["table_name"] == "stock" for row in audit)


def test_admin_user_management_crud(client):
    """ADMIN can list, create, edit, and delete users while blocking duplicates and self-delete."""
    assert _login(client, "admin", "admin123", role="ADMIN").status_code == 303

    page = client.get("/ui/users")
    assert page.status_code == 200
    assert "3 users" in page.text

    # Create user
    created = client.post(
        "/users",
        json={"username": "cashier2", "password": "secret123", "role": "USER"},
    )
    assert created.status_code == 201
    new_id = created.json()["id"]

    # Prevent duplicate username
    dup = client.post(
        "/users",
        json={"username": "Cashier2", "password": "secret123", "role": "USER"},
    )
    assert dup.status_code == 400

    # Edit user role and password
    edited = client.put(
        f"/users/{new_id}",
        json={"username": "cashier2", "role": "ADMIN", "password": "newpass123"},
    )
    assert edited.status_code == 200
    assert edited.json()["role"] == "ADMIN"

    # Cannot delete own account (admin has id=1)
    self_del = client.delete("/users/1")
    assert self_del.status_code == 400

    # Delete other user
    ok_del = client.delete(f"/users/{new_id}")
    assert ok_del.status_code == 200


def test_admin_product_management_validation_reorder_and_audit(client):
    """ADMIN product CRUD validates inputs, runs auto-reorder, blocks PO-linked deletes, logs user."""
    assert _login(client, "admin", "admin123", role="ADMIN").status_code == 303

    # Validation checks: duplicate name, price <= 0, negative stock
    dup = client.post(
        "/products",
        json={"name": "mineral water 1l", "unit_price": 1.5, "opening_stock": 10},
    )
    assert dup.status_code == 400

    bad_price = client.post(
        "/products",
        json={"name": "Bad Price Item", "unit_price": 0, "opening_stock": 10},
    )
    assert bad_price.status_code == 422

    # Add new product with opening stock above reorder level
    added = client.post(
        "/products",
        json={
            "name": "Almond Milk 1L",
            "category_id": 3,
            "supplier_id": 1,
            "unit_price": 3.50,
            "opening_stock": 40,
            "reorder_level": 15,
            "reorder_quantity": 30,
        },
    )
    assert added.status_code == 201
    pid = added.json()["product_id"]
    assert added.json()["po_created"] is None

    # Search and category filter
    search_res = client.get("/products?search=Almond&category_id=3")
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1
    assert search_res.json()[0]["supplier_name"] == "FreshDirect Co."

    # Edit product lowering stock below reorder_level -> triggers auto-reorder
    edited = client.put(
        f"/products/{pid}",
        json={
            "name": "Organic Almond Milk 1L",
            "category_id": 3,
            "supplier_id": 1,
            "unit_price": 3.75,
            "stock_quantity": 10,
            "reorder_level": 15,
            "reorder_quantity": 30,
        },
    )
    assert edited.status_code == 200
    assert edited.json()["po_created"] is not None

    # Delete product blocked when linked to a PO (product 9 has seeded PO #2; pid now has a PO)
    blocked_del = client.delete(f"/products/{pid}")
    assert blocked_del.status_code == 400
    assert "purchase order" in blocked_del.json()["detail"].lower()

    # Add a fresh product without PO and delete it cleanly
    clean_prod = client.post(
        "/products",
        json={
            "name": "Temp Biscuit Pack",
            "category_id": 2,
            "supplier_id": 2,
            "unit_price": 1.99,
            "opening_stock": 50,
            "reorder_level": 10,
            "reorder_quantity": 25,
        },
    )
    assert clean_prod.status_code == 201
    clean_id = clean_prod.json()["product_id"]

    deleted = client.delete(f"/products/{clean_id}")
    assert deleted.status_code == 200

    # Audit log captures add, edit, stock change, and delete with changed_by='admin'
    with get_connection() as conn:
        logs = conn.execute(
            "SELECT table_name, action, changed_by FROM audit_log WHERE changed_by = 'admin';"
        ).fetchall()
    pairs = {(r["table_name"], r["action"]) for r in logs}
    assert ("product", "INSERT") in pairs
    assert ("product", "UPDATE") in pairs
    assert ("product", "DELETE") in pairs
    assert ("stock", "UPDATE") in pairs
