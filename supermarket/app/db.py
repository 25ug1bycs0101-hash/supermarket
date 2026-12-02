<<<<<<< HEAD
"""Small SQLite connection helper for the inventory system."""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = str(BASE_DIR / "inventory.db")


def get_db_path() -> str:
    """Return the active SQLite database file path."""
    return os.environ.get("INVENTORY_DB_PATH", DB_PATH)


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled and dict-like rows."""
    target = str(db_path) if db_path is not None else get_db_path()
    conn = sqlite3.connect(target, timeout=10.0)
    # SQLite disables foreign key checks by default, so enable them on every connection.
    conn.execute("PRAGMA foreign_keys = ON;")
    # Return rows as sqlite3.Row so columns can be accessed by name like a dict.
    conn.row_factory = sqlite3.Row
    return conn
=======
"""
app/db.py — MySQL connection factory (migrated from SQLite).

Uses PyMySQL with DictCursor so every row is already a plain dict,
preserving the same dict(row) / row["field"] interface that the
old sqlite3.Row provided.

A lightweight _ConnWrapper lets all existing route / service code
continue to call:

    conn.execute(sql, params).fetchall()
    conn.execute(sql, params).fetchone()
    cur = conn.execute(sql, params); cur.lastrowid

without any other changes.
"""

import os
import pymysql
import pymysql.cursors
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()

_DB_CONFIG = {
    "host":        os.getenv("DB_HOST", "localhost"),
    "port":        int(os.getenv("DB_PORT", 3306)),
    "user":        os.getenv("DB_USER", "root"),
    "password":    os.getenv("DB_PASSWORD", ""),
    "database":    os.getenv("DB_NAME", "inventory_reoder_db"),
    "charset":     "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor,
    "autocommit":  False,
}


class _ConnWrapper:
    """
    Thin wrapper around a raw PyMySQL connection.

    Exposes the same .execute() / .commit() / .rollback() / .close()
    surface as the old sqlite3.Connection so no route or service code
    needs to change.

    NOTE: pass params=None (default) for queries that contain no %s
    placeholders — this tells PyMySQL to skip string-formatting, which
    is important for SQL that uses literal % characters (e.g. LIKE
    patterns or DATE_FORMAT format strings embedded in VIEW definitions).
    """

    def __init__(self, raw_conn: pymysql.connections.Connection):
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


def get_connection() -> _ConnWrapper:
    """Return a new wrapped MySQL connection."""
    raw = pymysql.connect(**_DB_CONFIG)
    return _ConnWrapper(raw)


@contextmanager
def get_db():
    """
    Context manager that yields a wrapped connection and
    commits on clean exit or rolls back on any exception.
    """
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
