-- =============================================================
-- Automated Inventory Reorder System — Triggers (MySQL 8+)
-- =============================================================
-- Changes from SQLite version:
--   • PRAGMA removed
--   • CREATE TRIGGER IF NOT EXISTS → DROP TRIGGER IF EXISTS first
--   • || string concatenation → CONCAT(...)
--   • SELECT RAISE(ABORT,...) → SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT=...
--   • FOR EACH ROW added (required by MySQL)
-- =============================================================

-- ---- product ------------------------------------------------

DROP TRIGGER IF EXISTS trg_audit_product_insert;
CREATE TRIGGER trg_audit_product_insert
AFTER INSERT ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'product',
        NEW.product_id,
        'INSERT',
        NULL,
        CONCAT('sku=', COALESCE(NEW.sku,''),
               ',name=', COALESCE(NEW.name,''),
               ',unit_price=', NEW.unit_price,
               ',is_active=',  NEW.is_active)
    );
END;

DROP TRIGGER IF EXISTS trg_audit_product_update;
CREATE TRIGGER trg_audit_product_update
AFTER UPDATE ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'product',
        NEW.product_id,
        'UPDATE',
        CONCAT('sku=', COALESCE(OLD.sku,''),
               ',name=', COALESCE(OLD.name,''),
               ',unit_price=', OLD.unit_price,
               ',is_active=',  OLD.is_active),
        CONCAT('sku=', COALESCE(NEW.sku,''),
               ',name=', COALESCE(NEW.name,''),
               ',unit_price=', NEW.unit_price,
               ',is_active=',  NEW.is_active)
    );
END;

DROP TRIGGER IF EXISTS trg_audit_product_delete;
CREATE TRIGGER trg_audit_product_delete
AFTER DELETE ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'product',
        OLD.product_id,
        'DELETE',
        CONCAT('sku=', COALESCE(OLD.sku,''),
               ',name=', COALESCE(OLD.name,'')),
        NULL
    );
END;

-- ---- stock --------------------------------------------------

DROP TRIGGER IF EXISTS trg_audit_stock_insert;
CREATE TRIGGER trg_audit_stock_insert
AFTER INSERT ON stock
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'stock',
        NEW.product_id,
        'INSERT',
        NULL,
        CONCAT('quantity_on_hand=', NEW.quantity_on_hand)
    );
END;

DROP TRIGGER IF EXISTS trg_audit_stock_update;
CREATE TRIGGER trg_audit_stock_update
AFTER UPDATE ON stock
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'stock',
        NEW.product_id,
        'UPDATE',
        CONCAT('quantity_on_hand=', OLD.quantity_on_hand),
        CONCAT('quantity_on_hand=', NEW.quantity_on_hand)
    );
END;

-- ---- purchase_order -----------------------------------------

DROP TRIGGER IF EXISTS trg_audit_po_insert;
CREATE TRIGGER trg_audit_po_insert
AFTER INSERT ON purchase_order
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'purchase_order',
        NEW.po_id,
        'INSERT',
        NULL,
        CONCAT('status=', NEW.status,
               ',supplier_id=', NEW.supplier_id,
               ',is_auto_generated=', NEW.is_auto_generated)
    );
END;

DROP TRIGGER IF EXISTS trg_audit_po_update;
CREATE TRIGGER trg_audit_po_update
AFTER UPDATE ON purchase_order
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'purchase_order',
        NEW.po_id,
        'UPDATE',
        CONCAT('status=', OLD.status),
        CONCAT('status=', NEW.status)
    );
END;

-- ---- Stock integrity trigger ---------------------------------
-- Prevents quantity_on_hand from going negative.
-- SQLite: SELECT RAISE(ABORT, '...')
-- MySQL:  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = '...'

DROP TRIGGER IF EXISTS trg_stock_no_negative;
CREATE TRIGGER trg_stock_no_negative
BEFORE UPDATE ON stock
FOR EACH ROW
BEGIN
    IF NEW.quantity_on_hand < 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'INSUFFICIENT_STOCK: quantity_on_hand cannot go below 0';
    END IF;
END;
