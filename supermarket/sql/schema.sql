<<<<<<< HEAD
-- =============================================================================
-- Automated Inventory Reorder System - SQLite Schema (9 Tables)
-- =============================================================================

-- 1. Product categories (e.g., Dairy & Eggs, Beverages, Bakery)
CREATE TABLE IF NOT EXISTS category (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 2. Supermarket products and reorder thresholds
CREATE TABLE IF NOT EXISTS product (
    product_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    sku              TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    category_id      INTEGER NOT NULL,
    unit_price       REAL NOT NULL CHECK (unit_price > 0),
    reorder_level    INTEGER NOT NULL DEFAULT 10 CHECK (reorder_level >= 0),
    reorder_quantity INTEGER NOT NULL DEFAULT 25 CHECK (reorder_quantity >= 1),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at       TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (category_id) REFERENCES category(category_id) ON DELETE RESTRICT
);

-- 3. External suppliers and reliability ratings
CREATE TABLE IF NOT EXISTS supplier (
    supplier_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT NOT NULL UNIQUE,
    contact_email     TEXT NOT NULL,
    phone             TEXT,
    reliability_score REAL NOT NULL DEFAULT 0.90 CHECK (reliability_score >= 0 AND reliability_score <= 1),
    created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 4. Many-to-many mapping between products and suppliers with cost and lead time
CREATE TABLE IF NOT EXISTS product_supplier (
    product_supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id          INTEGER NOT NULL,
    supplier_id         INTEGER NOT NULL,
    unit_cost           REAL NOT NULL CHECK (unit_cost > 0),
    lead_time_days      INTEGER NOT NULL DEFAULT 3 CHECK (lead_time_days >= 1),
    is_preferred        INTEGER NOT NULL DEFAULT 0 CHECK (is_preferred IN (0, 1)),
    UNIQUE (product_id, supplier_id),
    FOREIGN KEY (product_id)  REFERENCES product(product_id)   ON DELETE CASCADE,
    FOREIGN KEY (supplier_id) REFERENCES supplier(supplier_id) ON DELETE CASCADE
);

-- 5. Current stock on hand for each product
CREATE TABLE IF NOT EXISTS stock (
    stock_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id       INTEGER NOT NULL UNIQUE,
    quantity_on_hand INTEGER NOT NULL DEFAULT 0 CHECK (quantity_on_hand >= 0),
    last_updated     TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (product_id) REFERENCES product(product_id) ON DELETE CASCADE
);

-- 6. Historical log of all sales, restocks, and manual adjustments
CREATE TABLE IF NOT EXISTS stock_transaction (
    tx_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id     INTEGER NOT NULL,
    tx_type        TEXT NOT NULL CHECK (tx_type IN ('SALE', 'RESTOCK', 'ADJUSTMENT')),
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    reference_note TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (product_id) REFERENCES product(product_id) ON DELETE CASCADE
);

-- 7. Purchase order headers sent to suppliers
CREATE TABLE IF NOT EXISTS purchase_order (
    po_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id   INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'SENT', 'RECEIVED', 'CANCELLED')),
    strategy_used TEXT NOT NULL DEFAULT 'CHEAPEST' CHECK (strategy_used IN ('CHEAPEST', 'FASTEST', 'MOST_RELIABLE')),
    total_cost    REAL NOT NULL DEFAULT 0 CHECK (total_cost >= 0),
    email_log     TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    received_at   TEXT,
    FOREIGN KEY (supplier_id) REFERENCES supplier(supplier_id) ON DELETE RESTRICT
);

-- 8. Line items inside each purchase order
CREATE TABLE IF NOT EXISTS po_item (
    po_item_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    po_id       INTEGER NOT NULL,
    product_id  INTEGER NOT NULL,
    ordered_qty INTEGER NOT NULL CHECK (ordered_qty > 0),
    unit_cost   REAL NOT NULL CHECK (unit_cost > 0),
    line_total  REAL NOT NULL CHECK (line_total > 0),
    UNIQUE (po_id, product_id),
    FOREIGN KEY (po_id)      REFERENCES purchase_order(po_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES product(product_id)   ON DELETE RESTRICT
);

-- 9. Audit trail populated automatically by SQLite triggers
CREATE TABLE IF NOT EXISTS audit_log (
    log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,
    record_id  INTEGER NOT NULL,
    action     TEXT NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE')),
    old_value  TEXT,
    new_value  TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
=======
-- =============================================================
-- Automated Inventory Reorder System — Database Schema
-- Target: SQLite (PRAGMA foreign_keys=ON)
-- Portable to PostgreSQL / MySQL with minor dialect changes
-- =============================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- -------------------------------------------------------------
-- 1. category
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS category (
    category_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE
);

-- -------------------------------------------------------------
-- 2. product
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS product (
    product_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    sku               TEXT    NOT NULL UNIQUE,
    name              TEXT    NOT NULL,
    category_id       INTEGER REFERENCES category(category_id) ON DELETE SET NULL,
    unit_price        REAL    NOT NULL DEFAULT 0 CHECK(unit_price >= 0),
    reorder_level     INTEGER NOT NULL DEFAULT 20  CHECK(reorder_level >= 0),
    reorder_quantity  INTEGER NOT NULL DEFAULT 50  CHECK(reorder_quantity > 0),
    is_active         INTEGER NOT NULL DEFAULT 1   CHECK(is_active IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_product_sku ON product(sku);

-- -------------------------------------------------------------
-- 3. supplier
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS supplier (
    supplier_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL,
    contact_email     TEXT,
    contact_phone     TEXT,
    lead_time_days    INTEGER NOT NULL DEFAULT 7  CHECK(lead_time_days >= 0),
    reliability_score REAL    NOT NULL DEFAULT 5.0
                              CHECK(reliability_score >= 0 AND reliability_score <= 10)
);

-- -------------------------------------------------------------
-- 4. product_supplier  (many-to-many)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS product_supplier (
    product_id    INTEGER NOT NULL REFERENCES product(product_id)  ON DELETE CASCADE,
    supplier_id   INTEGER NOT NULL REFERENCES supplier(supplier_id) ON DELETE CASCADE,
    unit_cost     REAL    NOT NULL CHECK(unit_cost > 0),
    is_preferred  INTEGER NOT NULL DEFAULT 0 CHECK(is_preferred IN (0, 1)),
    PRIMARY KEY (product_id, supplier_id)
);

-- -------------------------------------------------------------
-- 5. stock  (one row per product, updated in-place)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock (
    product_id        INTEGER PRIMARY KEY REFERENCES product(product_id) ON DELETE CASCADE,
    quantity_on_hand  INTEGER NOT NULL DEFAULT 0 CHECK(quantity_on_hand >= 0),
    last_updated      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- -------------------------------------------------------------
-- 6. stock_transaction
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_transaction (
    txn_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id   INTEGER NOT NULL REFERENCES product(product_id) ON DELETE CASCADE,
    txn_type     TEXT    NOT NULL
                         CHECK(txn_type IN ('SALE','RETURN','DELIVERY','ADJUSTMENT')),
    quantity     INTEGER NOT NULL,          -- positive = in, negative = out
    reference_id INTEGER,                  -- nullable FK to purchase_order.po_id
    created_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_stxn_product_date
    ON stock_transaction(product_id, created_at);

-- -------------------------------------------------------------
-- 7. purchase_order
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_order (
    po_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id        INTEGER NOT NULL REFERENCES supplier(supplier_id),
    status             TEXT    NOT NULL DEFAULT 'PENDING'
                               CHECK(status IN ('PENDING','SENT','RECEIVED','CANCELLED')),
    created_at         TEXT    NOT NULL DEFAULT (datetime('now')),
    expected_date      TEXT,
    received_at        TEXT,
    is_auto_generated  INTEGER NOT NULL DEFAULT 1 CHECK(is_auto_generated IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_po_status ON purchase_order(status);

-- -------------------------------------------------------------
-- 8. po_item
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS po_item (
    po_item_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    po_id       INTEGER NOT NULL REFERENCES purchase_order(po_id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES product(product_id),
    quantity    INTEGER NOT NULL CHECK(quantity > 0),
    unit_cost   REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_po_item_product ON po_item(product_id);

-- -------------------------------------------------------------
-- 9. audit_log
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name  TEXT NOT NULL,
    record_id   INTEGER NOT NULL,
    action      TEXT NOT NULL CHECK(action IN ('INSERT','UPDATE','DELETE')),
    old_value   TEXT,
    new_value   TEXT,
    changed_at  TEXT NOT NULL DEFAULT (datetime('now'))
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
);
