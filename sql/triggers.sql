-- =============================================================
-- Automated Inventory Reorder System — SQLite Triggers
-- =============================================================

-- Audit 1: Log new products inserted into product table
DROP TRIGGER IF EXISTS trg_audit_product_insert;
CREATE TRIGGER trg_audit_product_insert
AFTER INSERT ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'product',
        NEW.product_id,
        'INSERT',
        NULL,
        'sku=' || NEW.sku || ',name=' || NEW.name
            || ',category_id=' || COALESCE(NEW.category_id, '')
            || ',unit_price=' || NEW.unit_price
            || ',reorder_level=' || NEW.reorder_level
            || ',reorder_quantity=' || NEW.reorder_quantity
            || ',supplier_id=' || COALESCE(NEW.supplier_id, '')
            || ',is_active=' || NEW.is_active,
        'system',
        datetime('now')
    );
END;

-- Audit 2: Log updates made to product rows
DROP TRIGGER IF EXISTS trg_audit_product_update;
CREATE TRIGGER trg_audit_product_update
AFTER UPDATE ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'product',
        NEW.product_id,
        'UPDATE',
        'sku=' || OLD.sku || ',name=' || OLD.name
            || ',category_id=' || COALESCE(OLD.category_id, '')
            || ',unit_price=' || OLD.unit_price
            || ',reorder_level=' || OLD.reorder_level
            || ',reorder_quantity=' || OLD.reorder_quantity
            || ',supplier_id=' || COALESCE(OLD.supplier_id, '')
            || ',is_active=' || OLD.is_active,
        'sku=' || NEW.sku || ',name=' || NEW.name
            || ',category_id=' || COALESCE(NEW.category_id, '')
            || ',unit_price=' || NEW.unit_price
            || ',reorder_level=' || NEW.reorder_level
            || ',reorder_quantity=' || NEW.reorder_quantity
            || ',supplier_id=' || COALESCE(NEW.supplier_id, '')
            || ',is_active=' || NEW.is_active,
        'system',
        datetime('now')
    );
END;

-- Audit 3: Log product deletions
DROP TRIGGER IF EXISTS trg_audit_product_delete;
CREATE TRIGGER trg_audit_product_delete
AFTER DELETE ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'product',
        OLD.product_id,
        'DELETE',
        'sku=' || OLD.sku || ',name=' || OLD.name || ',unit_price=' || OLD.unit_price,
        NULL,
        'system',
        datetime('now')
    );
END;

-- Audit 4: Log initial stock rows inserted
DROP TRIGGER IF EXISTS trg_audit_stock_insert;
CREATE TRIGGER trg_audit_stock_insert
AFTER INSERT ON stock
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'stock',
        NEW.product_id,
        'INSERT',
        NULL,
        'quantity_on_hand=' || NEW.quantity_on_hand,
        'system',
        datetime('now')
    );
END;

-- Audit 5: Log stock quantity changes
DROP TRIGGER IF EXISTS trg_audit_stock_update;
CREATE TRIGGER trg_audit_stock_update
AFTER UPDATE ON stock
FOR EACH ROW
WHEN OLD.quantity_on_hand != NEW.quantity_on_hand
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'stock',
        NEW.product_id,
        'UPDATE',
        'quantity_on_hand=' || OLD.quantity_on_hand,
        'quantity_on_hand=' || NEW.quantity_on_hand,
        'system',
        datetime('now')
    );
END;

-- Audit 6: Log new purchase orders created
DROP TRIGGER IF EXISTS trg_audit_po_insert;
CREATE TRIGGER trg_audit_po_insert
AFTER INSERT ON purchase_order
FOR EACH ROW
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'purchase_order',
        NEW.po_id,
        'INSERT',
        NULL,
        'status=' || NEW.status
            || ',supplier_id=' || NEW.supplier_id
            || ',is_auto_generated=' || NEW.is_auto_generated,
        'system',
        datetime('now')
    );
END;

-- Audit 7: Log purchase order status transitions
DROP TRIGGER IF EXISTS trg_audit_po_update;
CREATE TRIGGER trg_audit_po_update
AFTER UPDATE ON purchase_order
FOR EACH ROW
WHEN OLD.status != NEW.status
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value, changed_by, changed_at)
    VALUES (
        'purchase_order',
        NEW.po_id,
        'UPDATE',
        'status=' || OLD.status,
        'status=' || NEW.status,
        'system',
        datetime('now')
    );
END;

-- Guard 1: Prevent inserting negative stock on hand
DROP TRIGGER IF EXISTS trg_stock_no_negative_insert;
CREATE TRIGGER trg_stock_no_negative_insert
BEFORE INSERT ON stock
FOR EACH ROW
WHEN NEW.quantity_on_hand < 0
BEGIN
    SELECT RAISE(ABORT, 'Stock cannot go negative');
END;

-- Guard 2: Prevent updating stock on hand to a negative value
DROP TRIGGER IF EXISTS trg_stock_no_negative_update;
CREATE TRIGGER trg_stock_no_negative_update
BEFORE UPDATE OF quantity_on_hand ON stock
FOR EACH ROW
WHEN NEW.quantity_on_hand < 0
BEGIN
    SELECT RAISE(ABORT, 'Stock cannot go negative');
END;
