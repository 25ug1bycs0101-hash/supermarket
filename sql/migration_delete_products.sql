-- =============================================================
-- Migration Script: Delete Products & Deactivate Support
-- Safely updates audit_log CHECK constraint to allow
-- 'PRODUCT_DELETED' and 'PRODUCT_DEACTIVATED' without losing rows.
-- =============================================================

-- 1. Temporarily drop audit triggers before replacing audit_log
DROP TRIGGER IF EXISTS trg_audit_product_insert;
DROP TRIGGER IF EXISTS trg_audit_product_update;
DROP TRIGGER IF EXISTS trg_audit_product_delete;
DROP TRIGGER IF EXISTS trg_audit_stock_insert;
DROP TRIGGER IF EXISTS trg_audit_stock_update;
DROP TRIGGER IF EXISTS trg_audit_po_insert;
DROP TRIGGER IF EXISTS trg_audit_po_update;

-- 2. Create staging audit_log table with product delete/deactivate actions allowed
CREATE TABLE IF NOT EXISTS audit_log_new (
    log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT    NOT NULL,
    record_id  INTEGER NOT NULL,
    action     TEXT    NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE', 'USER_SIGNUP', 'PRODUCT_DELETED', 'PRODUCT_DEACTIVATED')),
    old_value  TEXT,
    new_value  TEXT,
    changed_by TEXT    NOT NULL DEFAULT 'system',
    changed_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- 3. Copy all existing audit records into the staging table
INSERT INTO audit_log_new (log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at)
SELECT log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at
FROM audit_log;

-- 4. Swap the staging table into place
DROP TABLE audit_log;
ALTER TABLE audit_log_new RENAME TO audit_log;
