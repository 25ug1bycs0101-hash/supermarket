"""
init_db_mysql.py — Bootstrap the MySQL database.

Reads .env for credentials, creates the database if needed,
then applies schema → triggers → views (and optionally seed data).

Usage:
    python init_db_mysql.py              # schema + triggers + views
    python init_db_mysql.py --seed       # + seed data
    python init_db_mysql.py --fresh      # drop DB first, then rebuild
    python init_db_mysql.py --fresh --seed

The script is idempotent: tables use CREATE TABLE IF NOT EXISTS,
views use CREATE OR REPLACE VIEW, triggers are DROP + CREATE.
"""

import argparse
import os
import re
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv

load_dotenv()

DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = int(os.getenv("DB_PORT", 3306))
DB_USER     = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME     = os.getenv("DB_NAME", "inventory_reoder_db")

SQL_DIR = Path(__file__).parent / "sql"

# Force UTF-8 console output on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------

def _connect(database: str = None) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=DB_HOST, port=DB_PORT,
        user=DB_USER, password=DB_PASSWORD,
        database=database,
        charset="utf8mb4",
        autocommit=True,
    )


# ---------------------------------------------------------------------------
# SQL parsers
# ---------------------------------------------------------------------------

def _split_plain_sql(sql: str) -> list:
    """Split a plain (no BEGIN...END) SQL file on semicolons."""
    sql = re.sub(r"--[^\n]*", "", sql)          # strip line comments
    return [s.strip() for s in sql.split(";") if s.strip()]


def _split_trigger_sql(sql: str) -> list:
    """
    Extract individual statements from a trigger SQL file.
    Returns a list of (DROP TRIGGER ...; and CREATE TRIGGER...END;) strings
    in the order they appear in the file.
    """
    sql = re.sub(r"--[^\n]*", "", sql)
    stmts = []

    for m in re.finditer(
        r"DROP\s+TRIGGER\s+IF\s+EXISTS\s+\w+\s*;",
        sql, re.IGNORECASE
    ):
        stmts.append((m.start(), m.group().strip()))

    for m in re.finditer(
        r"CREATE\s+TRIGGER\b.*?END\s*;",
        sql, re.IGNORECASE | re.DOTALL
    ):
        stmts.append((m.start(), m.group().strip()))

    stmts.sort(key=lambda x: x[0])
    return [s for _, s in stmts]


# ---------------------------------------------------------------------------
# Script runners
# ---------------------------------------------------------------------------

def run_plain_script(conn: pymysql.connections.Connection, path: Path) -> None:
    print(f"  >> {path.name}")
    sql = path.read_text(encoding="utf-8")
    cur = conn.cursor()
    for stmt in _split_plain_sql(sql):
        try:
            cur.execute(stmt)
        except pymysql.err.OperationalError as exc:
            # Warn on non-fatal errors (e.g. duplicate index)
            print(f"     WARNING: {exc}")
    cur.close()


def run_trigger_script(conn: pymysql.connections.Connection, path: Path) -> None:
    print(f"  >> {path.name}")
    sql = path.read_text(encoding="utf-8")
    stmts = _split_trigger_sql(sql)
    cur = conn.cursor()
    for stmt in stmts:
        cur.execute(stmt)
    cur.close()


# ---------------------------------------------------------------------------
# Database lifecycle
# ---------------------------------------------------------------------------

def create_database() -> None:
    conn = _connect()
    cur = conn.cursor()
    cur.execute(
        f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
        f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    print(f"  [OK] Database '{DB_NAME}' created (or already exists).")
    cur.close()
    conn.close()


def drop_database() -> None:
    conn = _connect()
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS `{DB_NAME}`")
    print(f"  [DEL] Database '{DB_NAME}' dropped.")
    cur.close()
    conn.close()


def init(seed: bool = False) -> None:
    print(f"\n{'=' * 52}")
    print(f"  Initialising MySQL database: {DB_NAME}")
    print(f"{'=' * 52}")

    conn = _connect(database=DB_NAME)
    try:
        cur = conn.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        cur.close()

        run_plain_script(conn, SQL_DIR / "schema_mysql.sql")
        run_trigger_script(conn, SQL_DIR / "triggers_mysql.sql")
        run_plain_script(conn, SQL_DIR / "views_mysql.sql")

        if seed:
            run_plain_script(conn, SQL_DIR / "seed_mysql.sql")
            print("  [OK] Seed data applied.")

        cur = conn.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS = 1")
        cur.close()

        print(f"\n  [OK] Database '{DB_NAME}' is ready.\n")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Initialise the MySQL inventory database."
    )
    parser.add_argument(
        "--seed", action="store_true",
        help="Load seed data after creating schema."
    )
    parser.add_argument(
        "--fresh", action="store_true",
        help="Drop and recreate the database before initialising."
    )
    args = parser.parse_args()

    if args.fresh:
        drop_database()

    create_database()
    init(seed=args.seed)
