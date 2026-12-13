-- =============================================================
-- Migration Script: Login System, Role-Based Access, and Product Management
-- Adds users table, product.supplier_id FK, and audit_log.changed_by
-- safely without deleting any existing data.
-- =============================================================

-- 1. Create users table for authentication and role-based access control
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('ADMIN', 'STAFF')),
    created_at    TEXT    NOT NULL DEFAULT (date('now'))
);

-- 2. Seed default users with PBKDF2-SHA256 hashed passwords (never plain text)
--    Default passwords documented in README.md:
--      admin    -> admin123    (ADMIN)
--      cashier1 -> cashier123  (STAFF)
--      manager1 -> manager123  (ADMIN)
INSERT OR IGNORE INTO users (username, password_hash, role, created_at) VALUES
    ('admin',    'pbkdf2_sha256$18e362843d674e19cf51c71a1f8e59bc$8373700049f3ef2e25259cf82c8cc669edb3993cab5205e8dc8efb31a801926f', 'ADMIN', date('now')),
    ('cashier1', 'pbkdf2_sha256$243cfa49678f61c339dfcb612728a9d6$2a1fd9e929c85d15d94ef286d3a9ebe2bae425e58e8c33b409786130a3a676d9', 'STAFF', date('now')),
    ('manager1', 'pbkdf2_sha256$595ec769c027b3bea20ca6e11fa7b8fd$669a6be6ac3bf9d0d0eee885ac15cf5669c8f95c5660995cba4df8b7fa5458e6', 'ADMIN', date('now'));

-- 3. Add primary supplier_id foreign key column to existing product table
--    (Existing columns: product_id, name, category_id, unit_price, reorder_level, reorder_quantity;
--     current stock_quantity lives in stock.quantity_on_hand)
ALTER TABLE product
    ADD COLUMN supplier_id INTEGER REFERENCES supplier(supplier_id) ON DELETE SET NULL;

-- 4. Backfill product.supplier_id from existing product_supplier links without losing data
UPDATE product
SET supplier_id = (
    SELECT ps.supplier_id
    FROM product_supplier ps
    WHERE ps.product_id = product.product_id
    ORDER BY ps.is_preferred DESC, ps.unit_cost ASC
    LIMIT 1
)
WHERE supplier_id IS NULL;

-- 5. Add changed_by column to audit_log so every change records which user made it
ALTER TABLE audit_log
    ADD COLUMN changed_by TEXT NOT NULL DEFAULT 'system';
