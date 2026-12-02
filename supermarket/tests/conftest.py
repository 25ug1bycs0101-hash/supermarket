"""
tests/conftest.py — MySQL pytest fixtures.

Creates a dedicated test database (inventory_reoder_db_test) once per
test session, applies the MySQL schema / triggers / views, then for
each test function truncates every table and re-seeds a minimal dataset.

The _ConnWrapper defined here is intentionally identical to the one in
app/db.py so the inventory service functions work without any changes.
"""

import os
import re
import pytest
from pathlib import Path

import pymysql
import pymysql.cursors
from dotenv import load_dotenv

load_dotenv()

DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = int(os.getenv("DB_PORT", 3306))
DB_USER     = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
TEST_DB     = os.getenv("DB_NAME", "inventory_reoder_db") + "_test"

SQL_DIR = Path(__file__).parent.parent / "sql"


# ---------------------------------------------------------------------------
# SQL helpers (mirror init_db_mysql.py)
# ---------------------------------------------------------------------------

def _split_plain(sql: str) -> list:
    sql = re.sub(r"--[^\n]*", "", sql)
    return [s.strip() for s in sql.split(";") if s.strip()]


def _split_triggers(sql: str) -> list:
    sql = re.sub(r"--[^\n]*", "", sql)
    stmts = []
    for m in re.finditer(
        r"DROP\s+TRIGGER\s+IF\s+EXISTS\s+\w+\s*;", sql, re.IGNORECASE
    ):
        stmts.append((m.start(), m.group()))
    for m in re.finditer(
        r"CREATE\s+TRIGGER\b.*?END\s*;", sql, re.IGNORECASE | re.DOTALL
    ):
        stmts.append((m.start(), m.group()))
    stmts.sort(key=lambda x: x[0])
    return [s for _, s in stmts]


def _raw_connect(database=None, autocommit=True):
    cfg = dict(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
        charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
        autocommit=autocommit,
    )
    if database:
        cfg["database"] = database
    return pymysql.connect(**cfg)


# ---------------------------------------------------------------------------
# _ConnWrapper  (identical API to app/db.py)
# ---------------------------------------------------------------------------

class _ConnWrapper:
    def __init__(self, raw_conn):
        self._conn = raw_conn

    def execute(self, sql: str, params=None):
        cur = self._conn.cursor()
        cur.execute(sql, params)   # params=None → PyMySQL skips mogrify
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


# ---------------------------------------------------------------------------
# Session fixture: create / teardown test database
# ---------------------------------------------------------------------------

TRUNCATE_ORDER = [
    "audit_log", "po_item", "purchase_order",
    "stock_transaction", "stock", "product_supplier",
    "product", "supplier", "category",
]


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Create the test DB and apply schema once per session."""
    root = _raw_connect()
    cur = root.cursor()
    cur.execute(
        f"CREATE DATABASE IF NOT EXISTS `{TEST_DB}` "
        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cur.close()
    root.close()

    db = _raw_connect(database=TEST_DB)
    cur = db.cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")

    for stmt in _split_plain((SQL_DIR / "schema_mysql.sql").read_text(encoding="utf-8")):
        try:
            cur.execute(stmt)
        except Exception:
            pass   # table already exists

    for stmt in _split_triggers((SQL_DIR / "triggers_mysql.sql").read_text(encoding="utf-8")):
        cur.execute(stmt)

    for stmt in _split_plain((SQL_DIR / "views_mysql.sql").read_text(encoding="utf-8")):
        try:
            cur.execute(stmt)
        except Exception:
            pass

    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    cur.close()
    db.close()

    yield TEST_DB

    # Teardown: drop the test database
    root = _raw_connect()
    cur = root.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
    cur.close()
    root.close()


# ---------------------------------------------------------------------------
# Function fixture: clean slate + minimal seed per test
# ---------------------------------------------------------------------------

@pytest.fixture
def conn(test_database):
    """
    Fresh MySQL connection with a clean, minimally seeded dataset.
    Truncate order respects FK dependencies.
    """
    # Step 1: truncate with a separate autocommit connection
    setup = _raw_connect(database=test_database, autocommit=True)
    cur = setup.cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for t in TRUNCATE_ORDER:
        cur.execute(f"TRUNCATE TABLE `{t}`")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    cur.close()
    setup.close()

    # Step 2: give the test a non-autocommit wrapped connection
    raw = pymysql.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
        database=test_database, charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor, autocommit=False,
    )
    wrapped = _ConnWrapper(raw)

    # Minimal seed — mirrors the SQLite test fixture
    wrapped.execute(
        "INSERT INTO category(name) VALUES (%s)", ("Test Category",)
    )
    wrapped.execute(
        """INSERT INTO product(sku, name, category_id, unit_price,
                               reorder_level, reorder_quantity)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        ("TEST-001", "Test Widget", 1, 9.99, 20, 50),
    )
    wrapped.execute(
        """INSERT INTO supplier(name, contact_email, lead_time_days, reliability_score)
           VALUES (%s, %s, %s, %s)""",
        ("Test Supplier", "test@supplier.com", 5, 8.0),
    )
    wrapped.execute(
        """INSERT INTO product_supplier(product_id, supplier_id, unit_cost, is_preferred)
           VALUES (%s, %s, %s, %s)""",
        (1, 1, 5.00, 1),
    )
    # Start with 30 units on hand (reorder_level = 20)
    wrapped.execute(
        "INSERT INTO stock(product_id, quantity_on_hand) VALUES (%s, %s)",
        (1, 30),
    )
    wrapped.commit()

    yield wrapped
    wrapped.close()
