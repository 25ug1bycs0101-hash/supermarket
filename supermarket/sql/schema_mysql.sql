-- =============================================================
-- Automated Inventory Reorder System — Database Schema
-- Target: MySQL 8+ / InnoDB / utf8mb4
-- (Original SQLite schema preserved in sql/schema.sql)
-- =============================================================

-- -------------------------------------------------------------
-- 1. category
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS category (
    category_id   INT          NOT NULL AUTO_INCREMENT,
    name          VARCHAR(255) NOT NULL,
    PRIMARY KEY (category_id),
    UNIQUE KEY uq_category_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 2. product
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS product (
    product_id        INT          NOT NULL AUTO_INCREMENT,
    sku               VARCHAR(100) NOT NULL,
    name              VARCHAR(255) NOT NULL,
    category_id       INT          NULL,
    unit_price        DOUBLE       NOT NULL DEFAULT 0,
    reorder_level     INT          NOT NULL DEFAULT 20,
    reorder_quantity  INT          NOT NULL DEFAULT 50,
    is_active         TINYINT(1)   NOT NULL DEFAULT 1,
    PRIMARY KEY (product_id),
    UNIQUE KEY uq_product_sku (sku),
    CONSTRAINT chk_product_price    CHECK (unit_price >= 0),
    CONSTRAINT chk_reorder_level    CHECK (reorder_level >= 0),
    CONSTRAINT chk_reorder_qty      CHECK (reorder_quantity > 0),
    CONSTRAINT chk_is_active        CHECK (is_active IN (0, 1)),
    CONSTRAINT fk_product_category  FOREIGN KEY (category_id)
        REFERENCES category(category_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX idx_product_sku ON product(sku);

-- -------------------------------------------------------------
-- 3. supplier
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS supplier (
    supplier_id       INT          NOT NULL AUTO_INCREMENT,
    name              VARCHAR(255) NOT NULL,
    contact_email     VARCHAR(255) NULL,
    contact_phone     VARCHAR(50)  NULL,
    lead_time_days    INT          NOT NULL DEFAULT 7,
    reliability_score DOUBLE       NOT NULL DEFAULT 5.0,
    PRIMARY KEY (supplier_id),
    CONSTRAINT chk_lead_time   CHECK (lead_time_days >= 0),
    CONSTRAINT chk_reliability CHECK (reliability_score >= 0 AND reliability_score <= 10)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 4. product_supplier  (many-to-many)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS product_supplier (
    product_id    INT        NOT NULL,
    supplier_id   INT        NOT NULL,
    unit_cost     DOUBLE     NOT NULL,
    is_preferred  TINYINT(1) NOT NULL DEFAULT 0,
    PRIMARY KEY (product_id, supplier_id),
    CONSTRAINT chk_ps_unit_cost CHECK (unit_cost > 0),
    CONSTRAINT chk_ps_preferred CHECK (is_preferred IN (0, 1)),
    CONSTRAINT fk_ps_product    FOREIGN KEY (product_id)
        REFERENCES product(product_id)  ON DELETE CASCADE,
    CONSTRAINT fk_ps_supplier   FOREIGN KEY (supplier_id)
        REFERENCES supplier(supplier_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 5. stock  (one row per product, updated in-place)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock (
    product_id        INT      NOT NULL,
    quantity_on_hand  INT      NOT NULL DEFAULT 0,
    last_updated      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                               ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id),
    CONSTRAINT chk_qty_on_hand  CHECK (quantity_on_hand >= 0),
    CONSTRAINT fk_stock_product FOREIGN KEY (product_id)
        REFERENCES product(product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 6. stock_transaction
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_transaction (
    txn_id       INT         NOT NULL AUTO_INCREMENT,
    product_id   INT         NOT NULL,
    txn_type     VARCHAR(20) NOT NULL,
    quantity     INT         NOT NULL,
    reference_id INT         NULL,
    created_at   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (txn_id),
    CONSTRAINT chk_txn_type    CHECK (txn_type IN ('SALE','RETURN','DELIVERY','ADJUSTMENT')),
    CONSTRAINT fk_stxn_product FOREIGN KEY (product_id)
        REFERENCES product(product_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX idx_stxn_product_date ON stock_transaction(product_id, created_at);

-- -------------------------------------------------------------
-- 7. purchase_order
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS purchase_order (
    po_id              INT        NOT NULL AUTO_INCREMENT,
    supplier_id        INT        NOT NULL,
    status             VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at         DATETIME   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expected_date      DATE       NULL,
    received_at        DATETIME   NULL,
    is_auto_generated  TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (po_id),
    CONSTRAINT chk_po_status   CHECK (status IN ('PENDING','SENT','RECEIVED','CANCELLED')),
    CONSTRAINT chk_po_auto_gen CHECK (is_auto_generated IN (0, 1)),
    CONSTRAINT fk_po_supplier  FOREIGN KEY (supplier_id)
        REFERENCES supplier(supplier_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX idx_po_status ON purchase_order(status);

-- -------------------------------------------------------------
-- 8. po_item
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS po_item (
    po_item_id  INT    NOT NULL AUTO_INCREMENT,
    po_id       INT    NOT NULL,
    product_id  INT    NOT NULL,
    quantity    INT    NOT NULL,
    unit_cost   DOUBLE NOT NULL,
    PRIMARY KEY (po_item_id),
    CONSTRAINT chk_po_item_qty CHECK (quantity > 0),
    CONSTRAINT fk_poi_po       FOREIGN KEY (po_id)
        REFERENCES purchase_order(po_id) ON DELETE CASCADE,
    CONSTRAINT fk_poi_product  FOREIGN KEY (product_id)
        REFERENCES product(product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE INDEX idx_po_item_product ON po_item(product_id);

-- -------------------------------------------------------------
-- 9. audit_log
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    log_id      INT          NOT NULL AUTO_INCREMENT,
    table_name  VARCHAR(100) NOT NULL,
    record_id   INT          NOT NULL,
    action      VARCHAR(20)  NOT NULL,
    old_value   TEXT         NULL,
    new_value   TEXT         NULL,
    changed_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (log_id),
    CONSTRAINT chk_audit_action CHECK (action IN ('INSERT','UPDATE','DELETE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
