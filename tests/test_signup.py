"""Tests for Login/Sign Up role selection (USER/ADMIN), Admin Secret Code, audit logging, and RBAC."""

import sqlite3

from fastapi.testclient import TestClient
import pytest

from app.auth import SESSION_COOKIE_NAME, create_session_token, verify_password
from app.db import get_db
from app.main import app
from app.routes.auth import _SIGNUP_ATTEMPTS
from init_db import init_database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Run every test against an isolated temporary SQLite database."""
    db_file = tmp_path / "test_signup.db"
    monkeypatch.setenv("INVENTORY_DB_PATH", str(db_file))
    _SIGNUP_ATTEMPTS.clear()
    init_database(db_path=db_file, seed=True, fresh=True)
    with TestClient(app) as c:
        yield c
    _SIGNUP_ATTEMPTS.clear()


def test_role_selectors_on_login_and_signup_pages(client: TestClient):
    home = client.get("/")
    assert home.status_code == 200
    assert 'href="/login"' in home.text
    assert 'href="/signup"' in home.text

    login = client.get("/login")
    assert login.status_code == 200
    assert 'data-role="USER"' in login.text
    assert 'data-role="ADMIN"' in login.text
    assert 'value="USER"' in login.text
    assert "New user?" in login.text
    assert 'href="/signup"' in login.text

    signup = client.get("/signup")
    assert signup.status_code == 200
    assert "Inventory Reorder System – Create your account" in signup.text
    assert 'data-role="USER"' in signup.text
    assert 'data-role="ADMIN"' in signup.text
    assert 'name="admin_code"' in signup.text
    assert "Admin Secret Code" in signup.text
    assert "Confirm Password" in signup.text
    assert "Already have an account?" in signup.text


def test_signup_as_user_creates_user_role_and_logs_audit(client: TestClient):
    resp = client.post(
        "/signup",
        data={
            "role": "USER",
            "username": "  cashier_new  ",
            "password": "secret123",
            "confirm_password": "secret123",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login?msg=Account+created.+Please+login."

    login_redirected = client.get(resp.headers["location"])
    assert login_redirected.status_code == 200
    assert "Account created. Please login." in login_redirected.text

    with get_db() as conn:
        user_row = conn.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username = ?;",
            ("cashier_new",),
        ).fetchone()
        assert user_row is not None
        assert user_row["role"] == "USER"
        assert verify_password("secret123", user_row["password_hash"])

        audit_row = conn.execute(
            "SELECT table_name, record_id, action, new_value, changed_by, changed_at "
            "FROM audit_log WHERE action = 'USER_SIGNUP' AND record_id = ?;",
            (user_row["id"],),
        ).fetchone()
        assert audit_row is not None
        assert audit_row["table_name"] == "users"
        assert audit_row["changed_by"] == "cashier_new"
        assert audit_row["new_value"] == "username=cashier_new,role=USER"
        assert audit_row["changed_at"]


def test_signup_as_admin_with_valid_and_invalid_secret_code(client: TestClient, monkeypatch):
    # Wrong Admin Secret Code -> blocked, NO user created, logged as FAILED_ADMIN_SIGNUP
    bad_admin = client.post(
        "/signup",
        data={
            "role": "ADMIN",
            "username": "rogue_admin",
            "password": "secret123",
            "confirm_password": "secret123",
            "admin_code": "WRONG999",
        },
        headers={"x-forwarded-for": "198.51.100.50"},
    )
    assert bad_admin.status_code == 400
    assert "Invalid admin code" in bad_admin.text

    # Blank Admin Secret Code / browser tamper sending role=ADMIN without code -> blocked
    tamper_admin = client.post(
        "/signup",
        json={
            "role": "ADMIN",
            "username": "tamper_admin",
            "password": "secret123",
            "confirm_password": "secret123",
        },
        headers={"x-forwarded-for": "198.51.100.51"},
    )
    assert tamper_admin.status_code == 400
    assert "Invalid admin code" in tamper_admin.text

    with get_db() as conn:
        assert conn.execute("SELECT 1 FROM users WHERE username = 'rogue_admin';").fetchone() is None
        assert conn.execute("SELECT 1 FROM users WHERE username = 'tamper_admin';").fetchone() is None
        failed_logs = conn.execute(
            "SELECT action, changed_by, changed_at FROM audit_log WHERE action = 'FAILED_ADMIN_SIGNUP';"
        ).fetchall()
        assert len(failed_logs) == 2
        assert {row["changed_by"] for row in failed_logs} == {"rogue_admin", "tamper_admin"}

    # Right Admin Secret Code (default ADMIN123) -> creates ADMIN & logs ADMIN_SIGNUP
    good_admin = client.post(
        "/signup",
        data={
            "role": "ADMIN",
            "username": "new_admin",
            "password": "AdminPass1",
            "confirm_password": "AdminPass1",
            "admin_code": "ADMIN123",
        },
        headers={"x-forwarded-for": "198.51.100.52"},
        follow_redirects=False,
    )
    assert good_admin.status_code == 303

    # Also verify ADMIN_SECRET_CODE can be overridden via environment/config
    monkeypatch.setenv("ADMIN_SECRET_CODE", "CUSTOM_CODE_99")
    custom_admin = client.post(
        "/signup",
        data={
            "role": "ADMIN",
            "username": "custom_admin",
            "password": "AdminPass2",
            "confirm_password": "AdminPass2",
            "admin_code": "CUSTOM_CODE_99",
        },
        headers={"x-forwarded-for": "198.51.100.53"},
        follow_redirects=False,
    )
    assert custom_admin.status_code == 303

    with get_db() as conn:
        for uname in ("new_admin", "custom_admin"):
            row = conn.execute("SELECT id, role FROM users WHERE username = ?;", (uname,)).fetchone()
            assert row is not None and row["role"] == "ADMIN"
            audit = conn.execute(
                "SELECT action, new_value, changed_by, changed_at "
                "FROM audit_log WHERE action = 'ADMIN_SIGNUP' AND record_id = ?;",
                (row["id"],),
            ).fetchone()
            assert audit is not None
            assert audit["changed_by"] == uname
            assert audit["new_value"] == f"username={uname},role=ADMIN"
            assert audit["changed_at"]

    # Confirm newly registered ADMIN can log in via Admin role & access Delete Products
    admin_login = client.post(
        "/login",
        data={"role": "ADMIN", "username": "new_admin", "password": "AdminPass1"},
        follow_redirects=False,
    )
    assert admin_login.status_code == 303
    dash = client.get("/dashboard")
    assert "Logged in: new_admin (ADMIN)" in dash.text
    assert 'href="/ui/products/delete"' in dash.text
    assert client.get("/ui/products/delete").status_code == 200


def test_login_role_mismatch_and_user_rbac_restrictions(client: TestClient):
    # Sign up as regular USER
    signup_resp = client.post(
        "/signup",
        data={
            "role": "USER",
            "username": "user_reg",
            "password": "MyPassword1",
            "confirm_password": "MyPassword1",
        },
        follow_redirects=False,
    )
    assert signup_resp.status_code == 303

    # Real USER cannot log in with Admin role selected
    user_as_admin = client.post(
        "/login",
        data={"role": "ADMIN", "username": "user_reg", "password": "MyPassword1"},
    )
    assert user_as_admin.status_code == 401
    assert "Invalid username, password or role" in user_as_admin.text

    # Real ADMIN cannot log in with User role selected
    admin_as_user = client.post(
        "/login",
        data={"role": "USER", "username": "admin", "password": "admin123"},
    )
    assert admin_as_user.status_code == 401
    assert "Invalid username, password or role" in admin_as_user.text

    # Missing user & wrong password show the same generic message
    missing = client.post(
        "/login",
        data={"role": "USER", "username": "no_such_user", "password": "wrongpassword"},
    )
    assert missing.status_code == 401
    assert "Invalid username, password or role" in missing.text

    # ADMIN sees new USER account, updated badge, USER_SIGNUP in reports
    client.cookies.set(SESSION_COOKIE_NAME, create_session_token(1, "admin", "ADMIN"))
    users_page = client.get("/ui/users")
    assert users_page.status_code == 200
    assert "user_reg" in users_page.text
    assert "4 users" in users_page.text
    assert "USER" in users_page.text
    assert "STAFF" not in users_page.text
    client.cookies.clear()

    # USER logs in cleanly with role=USER -> sees sidebar footer "(USER)" and NO Delete tab
    login_resp = client.post(
        "/login",
        data={"role": "USER", "username": "USER_REG", "password": "MyPassword1"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303
    assert login_resp.headers["location"] == "/dashboard"

    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "Logged in: user_reg (USER)" in dash.text
    assert 'href="/ui/products/delete"' not in dash.text
    assert 'href="/ui/users"' not in dash.text

    assert client.get("/ui/products").status_code == 200
    assert client.patch("/products/1/stock", json={"stock_quantity": 25}).status_code == 200

    # USER calling admin/delete routes directly must receive 403
    assert client.get("/ui/products/delete").status_code == 403
    assert client.delete("/products/1").status_code == 403
    assert client.patch("/products/1/deactivate").status_code == 403
    assert client.get("/ui/users").status_code == 403
    assert client.get("/users").status_code == 403
    assert client.post("/users", json={"username": "x", "password": "password1", "role": "ADMIN"}).status_code == 403
    assert client.post("/products", json={"name": "BlockedItem", "unit_price": 10.0}).status_code == 403


def test_signup_duplicate_and_validation_errors(client: TestClient):
    first = client.post(
        "/signup",
        data={
            "role": "USER",
            "username": "UserTwo",
            "password": "secret123",
            "confirm_password": "secret123",
        },
        headers={"x-forwarded-for": "198.51.100.1"},
        follow_redirects=False,
    )
    assert first.status_code == 303

    dup = client.post(
        "/signup",
        data={
            "role": "USER",
            "username": "  usertwo  ",
            "password": "secret123",
            "confirm_password": "secret123",
        },
        headers={"x-forwarded-for": "198.51.100.2"},
    )
    assert dup.status_code == 400
    assert "Username already taken" in dup.text

    cases = [
        ("   ", "secret123", "secret123", "Username is required."),
        ("ab", "secret123", "secret123", "Username must be between 3 and 20 characters."),
        ("bad-user", "secret123", "secret123", "Username may only contain letters, numbers, and underscores."),
        ("good_user", "12345", "12345", "Password must be at least 6 characters."),
        ("good_user", "secret123", "different", "Passwords do not match."),
    ]
    for idx, (username, password, confirm, expected_msg) in enumerate(cases):
        resp = client.post(
            "/signup",
            data={
                "role": "USER",
                "username": username,
                "password": password,
                "confirm_password": confirm,
            },
            headers={"x-forwarded-for": f"198.51.100.{idx + 10}"},
        )
        assert resp.status_code == 400
        assert expected_msg in resp.text


def test_signup_rate_limit(client: TestClient):
    headers_a = {"x-forwarded-for": "203.0.113.10"}
    for i in range(5):
        resp = client.post(
            "/signup",
            data={
                "role": "USER",
                "username": f"rate_user_{i}",
                "password": "secret123",
                "confirm_password": "secret123",
            },
            headers=headers_a,
            follow_redirects=False,
        )
        assert resp.status_code == 303

    sixth = client.post(
        "/signup",
        data={
            "role": "USER",
            "username": "rate_user_6",
            "password": "secret123",
            "confirm_password": "secret123",
        },
        headers=headers_a,
    )
    assert sixth.status_code == 429
    assert "Too many sign-up attempts" in sixth.text


def test_migration_converts_legacy_staff_to_user(tmp_path):
    db_file = tmp_path / "legacy_staff.db"
    init_database(db_path=db_file, seed=True, fresh=True)

    # Simulate an older database with ('ADMIN', 'STAFF') and a STAFF user row
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        DROP TABLE users;
        CREATE TABLE users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            role          TEXT    NOT NULL CHECK (role IN ('ADMIN', 'STAFF')),
            created_at    TEXT    NOT NULL DEFAULT (date('now'))
        );
        INSERT INTO users (id, username, password_hash, role) VALUES
            (1, 'admin',    'hash1', 'ADMIN'),
            (2, 'cashier1', 'hash2', 'STAFF');
        """
    )
    conn.close()

    init_database(db_path=db_file, migrate=True)

    conn = sqlite3.connect(db_file)
    try:
        rows = conn.execute("SELECT username, role FROM users ORDER BY id ASC;").fetchall()
        assert ("admin", "ADMIN") in rows
        assert ("cashier1", "USER") in rows
        assert all(role != "STAFF" for _, role in rows)

        conn.execute(
            "INSERT INTO audit_log (table_name, record_id, action, new_value, changed_by) "
            "VALUES ('users', 1, 'ADMIN_SIGNUP', 'username=admin,role=ADMIN', 'admin');"
        )
        conn.execute(
            "INSERT INTO audit_log (table_name, record_id, action, new_value, changed_by) "
            "VALUES ('users', 0, 'FAILED_ADMIN_SIGNUP', 'username=bad,reason=invalid_admin_code', 'bad');"
        )
        conn.commit()
    finally:
        conn.close()
