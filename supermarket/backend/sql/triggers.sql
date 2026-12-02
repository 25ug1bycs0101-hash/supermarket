-- =============================================================
-- Automated Inventory Reorder System — MySQL Triggers
-- MySQL 8.0+ syntax: FOR EACH ROW, SIGNAL, DROP+CREATE pattern
-- NOTE: Executed programmatically via init_db.py — no DELIMITER
-- =============================================================

-- ============================================================
-- SECTION A: Audit triggers (product, stock, purchase_order)
-- ============================================================

-- ---- product: INSERT ----------------------------------------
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
        CONCAT('sku=', NEW.sku, ',name=', NEW.name,
               ',unit_price=', NEW.unit_price,
               ',is_active=',  NEW.is_active)
    );
END;

-- ---- product: UPDATE ----------------------------------------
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
        CONCAT('sku=', OLD.sku, ',name=', OLD.name,
               ',unit_price=', OLD.unit_price,
               ',is_active=',  OLD.is_active),
        CONCAT('sku=', NEW.sku, ',name=', NEW.name,
               ',unit_price=', NEW.unit_price,
               ',is_active=',  NEW.is_active)
    );
END;

-- ---- product: DELETE ----------------------------------------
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
        CONCAT('sku=', OLD.sku, ',name=', OLD.name),
        NULL
    );
END;

-- ---- stock: INSERT ------------------------------------------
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

-- ---- stock: UPDATE ------------------------------------------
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

-- ---- purchase_order: INSERT ----------------------------------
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

-- ---- purchase_order: UPDATE ----------------------------------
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

-- =============================================================
-- SECTION B: Stock integrity guard
-- Reject any UPDATE that would make quantity_on_hand negative.
-- =============================================================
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
