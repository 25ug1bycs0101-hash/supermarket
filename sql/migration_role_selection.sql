-- =============================================================
-- Migration Script: Role Selection (USER / ADMIN) & Admin Signup Audit
-- 1. Safely renames legacy STAFF role values to USER without data loss
-- 2. Updates users.role CHECK constraint to ('USER', 'ADMIN')
-- 3. Updates audit_log.action CHECK constraint to allow
--    ADMIN_SIGNUP and FAILED_ADMIN_SIGNUP
-- =============================================================

-- 1. Move existing users into temporary table without the old CHECK constraint
CREATE TABLE IF NOT EXISTS users_temp (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (date('now'))
);

INSERT INTO users_temp (id, username, password_hash, role, created_at)
SELECT id, username, password_hash, role, created_at
FROM users;

DROP TABLE users;

-- 2. Migrate legacy STAFF role rows to USER before applying the new CHECK constraint
UPDATE users_temp
SET role = 'USER'
WHERE role = 'STAFF';

-- 3. Recreate users table with USER / ADMIN role constraint and restore all accounts
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('USER', 'ADMIN')),
    created_at    TEXT    NOT NULL DEFAULT (date('now'))
);

INSERT INTO users (id, username, password_hash, role, created_at)
SELECT id, username, password_hash, role, created_at
FROM users_temp;

DROP TABLE users_temp;

-- 4. Temporarily drop audit triggers before updating audit_log CHECK constraint
DROP TRIGGER IF EXISTS trg_audit_product_insert;
DROP TRIGGER IF EXISTS trg_audit_product_update;
DROP TRIGGER IF EXISTS trg_audit_product_delete;
DROP TRIGGER IF EXISTS trg_audit_stock_insert;
DROP TRIGGER IF EXISTS trg_audit_stock_update;
DROP TRIGGER IF EXISTS trg_audit_po_insert;
DROP TRIGGER IF EXISTS trg_audit_po_update;

-- 5. Rebuild audit_log with ADMIN_SIGNUP and FAILED_ADMIN_SIGNUP actions allowed
CREATE TABLE IF NOT EXISTS audit_log_new (
    log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT    NOT NULL,
    record_id  INTEGER NOT NULL,
    action     TEXT    NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE', 'USER_SIGNUP', 'ADMIN_SIGNUP', 'FAILED_ADMIN_SIGNUP', 'PRODUCT_DELETED', 'PRODUCT_DEACTIVATED')),
    old_value  TEXT,
    new_value  TEXT,
    changed_by TEXT    NOT NULL DEFAULT 'system',
    changed_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

INSERT INTO audit_log_new (log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at)
SELECT log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at
FROM audit_log;

DROP TABLE audit_log;
ALTER TABLE audit_log_new RENAME TO audit_log;
