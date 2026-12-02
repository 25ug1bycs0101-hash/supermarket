"""
migrate_to_mysql.py — One-time data migration: SQLite → MySQL.

Reads every row from inventory.db (preserving all IDs and
foreign-key relationships) and INSERTs it into the MySQL database.

Run AFTER init_db_mysql.py has already created the schema.

Usage:
    python migrate_to_mysql.py
    python migrate_to_mysql.py --sqlite-path path/to/inventory.db
    python migrate_to_mysql.py --dry-run   (counts only, no writes)

IMPORTANT: inventory.db is NOT deleted by this script.
           Delete it manually only after you confirm everything works.
"""

import argparse
import os
import sqlite3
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
SQLITE_PATH = Path(__file__).parent / "inventory.db"

# Migration order respects FK dependency chain
TABLES = [
    "category",
    "product",
    "supplier",
    "product_supplier",
    "stock",
    "stock_transaction",
    "purchase_order",
    "po_item",
    "audit_log",
]

# Tables that have an integer PK whose AUTO_INCREMENT counter needs resetting
AUTO_INC_TABLES = {
    "category":          "category_id",
    "product":           "product_id",
    "supplier":          "supplier_id",
    "stock_transaction": "txn_id",
    "purchase_order":    "po_id",
    "po_item":           "po_item_id",
    "audit_log":         "log_id",
}

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def migrate(sqlite_path: Path, dry_run: bool = False) -> None:
    if not sqlite_path.exists():
        print(f"ERROR: SQLite file not found: {sqlite_path}")
        sys.exit(1)

    sq_conn = sqlite3.connect(sqlite_path)
    sq_conn.row_factory = sqlite3.Row

    my_conn = pymysql.connect(
        host=DB_HOST, port=DB_PORT,
        user=DB_USER, password=DB_PASSWORD,
        database=DB_NAME,
        charset="utf8mb4",
        autocommit=False,
    )

    print(f"\n{'=' * 52}")
    print(f"  Migrating: {sqlite_path}  →  MySQL:{DB_NAME}")
    print(f"{'=' * 52}")

    try:
        my_cur = my_conn.cursor()
        my_cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        my_cur.execute("SET SESSION sql_mode = ''")

        total = 0
        for table in TABLES:
            try:
                rows = sq_conn.execute(f"SELECT * FROM `{table}`").fetchall()
            except sqlite3.OperationalError as exc:
                print(f"  {table:<26}  SKIPPED ({exc})")
                continue

            if not rows:
                print(f"  {table:<26}  0 rows")
                continue

            cols = list(rows[0].keys())
            col_names   = ", ".join(f"`{c}`" for c in cols)
            placeholders = ", ".join(["%s"] * len(cols))
            sql = (
                f"INSERT IGNORE INTO `{table}` ({col_names}) "
                f"VALUES ({placeholders})"
            )

            count = len(rows)
            if dry_run:
                print(f"  {table:<26}  {count} rows  [DRY-RUN]")
                continue

            data = [tuple(r) for r in rows]
            my_cur.executemany(sql, data)
            print(f"  {table:<26}  {count} rows  inserted")
            total += count

        if not dry_run:
            # Reset AUTO_INCREMENT counters so new inserts won't collide
            for table, pk_col in AUTO_INC_TABLES.items():
                try:
                    row = sq_conn.execute(
                        f"SELECT MAX({pk_col}) FROM {table}"
                    ).fetchone()
                    max_id = row[0] if row and row[0] is not None else 0
                    my_cur.execute(
                        f"ALTER TABLE `{table}` AUTO_INCREMENT = %s",
                        (max_id + 1,)
                    )
                except Exception as exc:
                    print(f"  WARNING: Could not reset AUTO_INCREMENT for {table}: {exc}")

            my_cur.execute("SET FOREIGN_KEY_CHECKS = 1")
            my_conn.commit()
            print(f"\n  [OK] Migration complete — {total} total rows transferred.")
            print(f"  NOTE: inventory.db has NOT been deleted.")
            print(f"        Test everything, then delete it manually.\n")
        else:
            print(f"\n  [DRY-RUN] No data written to MySQL.\n")

    except Exception as exc:
        my_conn.rollback()
        print(f"\n  ERROR during migration: {exc}")
        raise
    finally:
        sq_conn.close()
        my_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate SQLite → MySQL")
    parser.add_argument(
        "--sqlite-path",
        default=str(SQLITE_PATH),
        help="Path to the SQLite .db file (default: inventory.db)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show row counts without writing anything."
    )
    args = parser.parse_args()
    migrate(Path(args.sqlite_path), dry_run=args.dry_run)
