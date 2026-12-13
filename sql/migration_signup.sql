-- =============================================================
-- Migration Script: Self-Registration (Sign Up) Audit Action Support
-- Safely updates audit_log CHECK constraint to allow 'USER_SIGNUP'
-- without losing any existing audit records.
-- Note: Drops audit triggers before table replacement so SQLite can
-- rename audit_log_new cleanly; sql/triggers.sql restores them afterward.
-- =============================================================

-- 1. Temporarily drop triggers that reference audit_log before replacing the table
DROP TRIGGER IF EXISTS trg_audit_product_insert;
DROP TRIGGER IF EXISTS trg_audit_product_update;
DROP TRIGGER IF EXISTS trg_audit_product_delete;
DROP TRIGGER IF EXISTS trg_audit_stock_insert;
DROP TRIGGER IF EXISTS trg_audit_stock_update;
DROP TRIGGER IF EXISTS trg_audit_po_insert;
DROP TRIGGER IF EXISTS trg_audit_po_update;

-- 2. Create a temporary audit_log table with 'USER_SIGNUP' added to CHECK constraint
CREATE TABLE IF NOT EXISTS audit_log_new (
    log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT    NOT NULL,
    record_id  INTEGER NOT NULL,
    action     TEXT    NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE', 'USER_SIGNUP')),
    old_value  TEXT,
    new_value  TEXT,
    changed_by TEXT    NOT NULL DEFAULT 'system',
    changed_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- 3. Copy all existing audit log rows into the new table
INSERT INTO audit_log_new (log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at)
SELECT log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at
FROM audit_log;

-- 4. Replace the old table with the updated one
DROP TABLE audit_log;
ALTER TABLE audit_log_new RENAME TO audit_log;
