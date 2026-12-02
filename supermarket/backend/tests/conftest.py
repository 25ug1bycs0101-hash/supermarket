"""
tests/conftest.py — shared pytest fixtures for MySQL tests.

Session scope:  creates 'inventory_test' database with full schema + triggers + views.
Function scope: truncates all tables and re-seeds minimal data before each test.
"""

import os
import re
import sys
from pathlib import Path

import pymysql
import pymysql.cursors
import pytest
from dotenv import load_dotenv

# Allow imports from backend/
sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv(Path(__file__).parent.parent / ".env")

TEST_DB  = "inventory_test"
SQL_DIR  = Path(__file__).parent.parent / "sql"

_CONN_ARGS = dict(
    host     = os.getenv("MYSQL_HOST",     "localhost"),
    port     = int(os.getenv("MYSQL_PORT", "3306")),
    user     = os.getenv("MYSQL_USER",     "root"),
    password = os.getenv("MYSQL_PASSWORD", ""),
    charset  = "utf8mb4",
)


# ── SQL splitter (copy from init_db.py so conftest has no import dependency) ──
def _split_statements(sql: str) -> list[str]:
    sql = re.sub(r"--[^\n]*", "", sql)
    sql = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    statements: list[str] = []
    buf: list[str] = []
    depth = 0
    for line in sql.splitlines():
        s = line.strip()
        su = s.upper()
        if not s:
            continue
        if re.match(r"^BEGIN\s*$", su):
            depth += 1
        buf.append(line)
        if s.endswith(";"):
            if re.match(r"^END\s*;$", su) and depth > 0:
                depth -= 1
            if depth == 0:
                stmt = "\n".join(buf).strip().rstrip(";")
                if stmt:
                    statements.append(stmt)
                buf = []
    remaining = "\n".join(buf).strip().rstrip(";")
    if remaining:
        statements.append(remaining)
    return [s for s in statements if s.strip()]


def _run_script(cur, path: Path):
    sql = path.read_text(encoding="utf-8")
    for stmt in _split_statements(sql):
        if stmt.strip():
            cur.execute(stmt)


# ── Session fixture: build test DB once per pytest run ───────────────────────
@pytest.fixture(scope="session", autouse=True)
def mysql_test_db():
    """Create inventory_test, install schema/triggers/views; drop at end."""
    admin = pymysql.connect(**_CONN_ARGS)
    with admin.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
        cur.execute(
            f"CREATE DATABASE `{TEST_DB}` "
            f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
    admin.commit()
    admin.close()

    db_conn = pymysql.connect(**_CONN_ARGS, database=TEST_DB)
    with db_conn.cursor() as cur:
        for script in ("schema.sql", "triggers.sql", "views.sql"):
            _run_script(cur, SQL_DIR / script)
    db_conn.commit()
    db_conn.close()

    yield  # ── tests run here ──

    cleanup = pymysql.connect(**_CONN_ARGS)
    with cleanup.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
    cleanup.commit()
    cleanup.close()


# ── Function fixture: fresh minimal data for every test ──────────────────────
_TABLES_FK_ORDER = [
    "audit_log", "po_item", "purchase_order",
    "stock_transaction", "stock", "product_supplier",
    "product", "supplier", "category",
]


@pytest.fixture
def conn():
    """
    Yields a ConnWrapper backed by inventory_test.
    Before yielding: truncates all tables + inserts one product/supplier/stock row.
    After test: connection is closed (no explicit rollback — truncation is the reset).
    """
    from app.db import ConnWrapper  # import after sys.path is patched

    raw = pymysql.connect(
        **_CONN_ARGS,
        database=TEST_DB,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )

    # ── Reset state ──────────────────────────────────────────────────────────
    with raw.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        for tbl in _TABLES_FK_ORDER:
            cur.execute(f"TRUNCATE TABLE `{tbl}`")
        cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    raw.commit()

    # ── Minimal seed ─────────────────────────────────────────────────────────
    with raw.cursor() as cur:
        cur.execute("INSERT INTO category(name) VALUES ('Test Category')")
        cur.execute(
            """
            INSERT INTO product(sku, name, category_id, unit_price,
                                reorder_level, reorder_quantity)
            VALUES ('TEST-001', 'Test Widget', 1, 9.99, 20, 50)
            """
        )
        cur.execute(
            """
            INSERT INTO supplier(name, contact_email, lead_time_days, reliability_score)
            VALUES ('Test Supplier', 'test@example.com', 5, 8.0)
            """
        )
        cur.execute(
            """
            INSERT INTO product_supplier(product_id, supplier_id, unit_cost, is_preferred)
            VALUES (1, 1, 5.00, 1)
            """
        )
        cur.execute(
            "INSERT INTO stock(product_id, quantity_on_hand) VALUES (1, 30)"
        )
    raw.commit()

    yield ConnWrapper(raw)

    raw.close()
