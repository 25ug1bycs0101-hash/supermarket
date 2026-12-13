"""Initialize and safely migrate inventory.db from SQL files in sql/."""

import argparse
from pathlib import Path

from app.db import BASE_DIR, get_connection, get_db_path

SQL_DIR = BASE_DIR / "sql"
CORE_SCRIPTS = ("schema.sql", "triggers.sql", "views.sql")

DEFAULT_USERS_SQL = """
-- Seed default ADMIN and USER accounts with PBKDF2-SHA256 hashed passwords
INSERT OR IGNORE INTO users (username, password_hash, role, created_at) VALUES
    ('admin',    'pbkdf2_sha256$18e362843d674e19cf51c71a1f8e59bc$8373700049f3ef2e25259cf82c8cc669edb3993cab5205e8dc8efb31a801926f', 'ADMIN', date('now')),
    ('cashier1', 'pbkdf2_sha256$243cfa49678f61c339dfcb612728a9d6$2a1fd9e929c85d15d94ef286d3a9ebe2bae425e58e8c33b409786130a3a676d9', 'USER',  date('now')),
    ('manager1', 'pbkdf2_sha256$595ec769c027b3bea20ca6e11fa7b8fd$669a6be6ac3bf9d0d0eee885ac15cf5669c8f95c5660995cba4df8b7fa5458e6', 'ADMIN', date('now'));
"""


def run_sql_file(conn, path: Path) -> None:
    """Run all SQL statements in a .sql script file."""
    sql_text = path.read_text(encoding="utf-8")
    conn.executescript(sql_text)
    conn.execute("PRAGMA foreign_keys = ON;")


def _table_columns(conn, table_name: str) -> set[str]:
    """Return existing column names for a SQLite table."""
    rows = conn.execute(f"PRAGMA table_info({table_name});").fetchall()
    return {row["name"] for row in rows}


def migrate_database(conn) -> None:
    """Apply auth and product-management schema updates without deleting existing data."""
    conn.execute(
        """
        -- Create users table if it does not already exist
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            role          TEXT    NOT NULL CHECK (role IN ('USER', 'ADMIN')),
            created_at    TEXT    NOT NULL DEFAULT (date('now'))
        );
        """
    )

    # Complete interrupted audit_log table swap if audit_log_new exists without audit_log.
    has_audit_log = conn.execute(
        "-- Check if audit_log table exists\n"
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'audit_log';"
    ).fetchone()
    has_audit_log_new = conn.execute(
        "-- Check if audit_log_new staging table exists from an interrupted migration\n"
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'audit_log_new';"
    ).fetchone()
    if has_audit_log is None and has_audit_log_new is not None:
        conn.executescript(
            """
            DROP TRIGGER IF EXISTS trg_audit_product_insert;
            DROP TRIGGER IF EXISTS trg_audit_product_update;
            DROP TRIGGER IF EXISTS trg_audit_product_delete;
            DROP TRIGGER IF EXISTS trg_audit_stock_insert;
            DROP TRIGGER IF EXISTS trg_audit_stock_update;
            DROP TRIGGER IF EXISTS trg_audit_po_insert;
            DROP TRIGGER IF EXISTS trg_audit_po_update;
            ALTER TABLE audit_log_new RENAME TO audit_log;
            """
        )
        run_sql_file(conn, SQL_DIR / "triggers.sql")

    product_cols = _table_columns(conn, "product")
    if "is_active" not in product_cols:
        conn.execute(
            """
            -- Add is_active soft-delete flag to product table (default 1 = active)
            ALTER TABLE product
            ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;
            """
        )

    if "supplier_id" not in product_cols:
        conn.execute(
            """
            -- Add primary supplier_id foreign key to product table
            ALTER TABLE product
            ADD COLUMN supplier_id INTEGER REFERENCES supplier(supplier_id) ON DELETE SET NULL;
            """
        )

    # Backfill supplier_id from existing product_supplier records if still NULL.
    conn.execute(
        """
        -- Backfill product.supplier_id from preferred product_supplier rows
        UPDATE product
        SET supplier_id = (
            SELECT ps.supplier_id
            FROM product_supplier ps
            WHERE ps.product_id = product.product_id
            ORDER BY ps.is_preferred DESC, ps.unit_cost ASC
            LIMIT 1
        )
        WHERE supplier_id IS NULL;
        """
    )

    audit_cols = _table_columns(conn, "audit_log")
    if "changed_by" not in audit_cols:
        conn.execute(
            """
            -- Add changed_by column to audit_log to track which user made each change
            ALTER TABLE audit_log
            ADD COLUMN changed_by TEXT NOT NULL DEFAULT 'system';
            """
        )

    # Ensure users table uses ('USER', 'ADMIN') (migrating legacy STAFF -> USER) and
    # audit_log permits USER_SIGNUP, ADMIN_SIGNUP, FAILED_ADMIN_SIGNUP, PRODUCT_DELETED, PRODUCT_DEACTIVATED.
    users_ddl_row = conn.execute(
        "-- Read users table definition to check whether STAFF still needs migration to USER\n"
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users';"
    ).fetchone()
    users_sql = users_ddl_row["sql"] or "" if users_ddl_row is not None else ""

    audit_ddl_row = conn.execute(
        "-- Read audit_log table definition to check allowed audit action values\n"
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'audit_log';"
    ).fetchone()
    audit_sql = audit_ddl_row["sql"] or "" if audit_ddl_row is not None else ""

    needs_role_migration = users_ddl_row is not None and ("'STAFF'" in users_sql or "'USER'" not in users_sql)
    needs_audit_migration = audit_ddl_row is not None and (
        "USER_SIGNUP" not in audit_sql
        or "ADMIN_SIGNUP" not in audit_sql
        or "FAILED_ADMIN_SIGNUP" not in audit_sql
        or "PRODUCT_DELETED" not in audit_sql
        or "PRODUCT_DEACTIVATED" not in audit_sql
    )
    if needs_role_migration or needs_audit_migration:
        run_sql_file(conn, SQL_DIR / "migration_role_selection.sql")
        run_sql_file(conn, SQL_DIR / "triggers.sql")

    conn.executescript(DEFAULT_USERS_SQL)
    conn.execute("PRAGMA foreign_keys = ON;")


def init_database(
    db_path: str | Path | None = None,
    seed: bool = False,
    fresh: bool = False,
    migrate: bool = False,
) -> Path:
    """Create, migrate, or rebuild the SQLite database and optionally load seed.sql."""
    target = Path(db_path) if db_path is not None else Path(get_db_path())

    if fresh and target.exists():
        target.unlink()
        print(f"Deleted existing database: {target}")

    conn = get_connection(target)
    try:
        # Check if core tables already exist (existing DB being migrated vs fresh DB).
        existing_product = conn.execute(
            "-- Check whether product table already exists\n"
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'product';"
        ).fetchone()

        if existing_product is not None and not fresh:
            # Migrate existing tables first so triggers/views referencing new columns succeed.
            migrate_database(conn)
            print("Applied safe schema migration (existing data preserved)")

        for script_name in CORE_SCRIPTS:
            run_sql_file(conn, SQL_DIR / script_name)
            print(f"Executed sql/{script_name}")

        if seed:
            row = conn.execute(
                "-- Count existing categories before seeding sample data\n"
                "SELECT COUNT(*) AS cnt FROM category;"
            ).fetchone()
            if row["cnt"] == 0:
                run_sql_file(conn, SQL_DIR / "seed.sql")
                print("Executed sql/seed.sql")
            else:
                conn.executescript(DEFAULT_USERS_SQL)
                print(
                    "Database already has inventory data; ensured default users exist "
                    "(use --fresh --seed to rebuild from scratch)."
                )
        elif migrate:
            migrate_database(conn)

        conn.commit()
    finally:
        conn.close()

    return target


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Initialize or migrate SQLite database (inventory.db) from sql/."
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Load sample data from sql/seed.sql.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Delete inventory.db and rebuild from scratch.",
    )
    parser.add_argument(
        "--migrate",
        action="store_true",
        help="Add auth and product management columns/tables without deleting data.",
    )
    args = parser.parse_args()

    db_file = init_database(seed=args.seed, fresh=args.fresh, migrate=args.migrate)
    print(f"Database ready at: {db_file}")


if __name__ == "__main__":
    main()
