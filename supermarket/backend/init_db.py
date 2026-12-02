"""
init_db.py — bootstrap the SQLite database.

Usage:
    python init_db.py              # schema + triggers + views only
    python init_db.py --seed       # also load seed data
    python init_db.py --fresh      # delete and recreate DB
    python init_db.py --fresh --seed
"""

import argparse
import sqlite3
import sys
from pathlib import Path

DB_PATH = Path(__file__).parent / "inventory.db"
SQL_DIR = Path(__file__).parent / "sql"

# Use SQLite versions of the SQL files
SQL_SCHEMA   = SQL_DIR / "schema_sqlite.sql"
SQL_TRIGGERS = SQL_DIR / "triggers_sqlite.sql"
SQL_VIEWS    = SQL_DIR / "views_sqlite.sql"
SQL_SEED     = SQL_DIR / "seed_sqlite.sql"


def init(seed: bool = False, fresh: bool = False) -> None:
    if fresh and DB_PATH.exists():
        DB_PATH.unlink()
        print("  [DEL] Deleted existing inventory.db")

    print(f"\n{'='*50}")
    print(f"  Initialising database: {DB_PATH}")
    print(f"{'='*50}")

    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")

    for path in (SQL_SCHEMA, SQL_TRIGGERS, SQL_VIEWS):
        print(f"  >> {path.name}")
        conn.executescript(path.read_text(encoding="utf-8"))

    if seed:
        print(f"  >> {SQL_SEED.name}")
        conn.executescript(SQL_SEED.read_text(encoding="utf-8"))
        print("\n  [OK] Seed data applied.")

    conn.commit()
    conn.close()
    print("\n  [OK] Database ready.\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed",  action="store_true")
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    init(seed=args.seed, fresh=args.fresh)
