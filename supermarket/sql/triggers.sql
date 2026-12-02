<<<<<<< HEAD
-- =============================================================================
-- Automated Inventory Reorder System - SQLite Triggers
-- =============================================================================

-- Guard 1: Prevent inserting a negative stock quantity
CREATE TRIGGER IF NOT EXISTS trg_stock_no_negative_insert
BEFORE INSERT ON stock
FOR EACH ROW
WHEN NEW.quantity_on_hand < 0
BEGIN
    SELECT RAISE(ABORT, 'Stock cannot go negative');
END;

-- Guard 2: Prevent updating stock to a negative quantity
CREATE TRIGGER IF NOT EXISTS trg_stock_no_negative_update
BEFORE UPDATE ON stock
FOR EACH ROW
WHEN NEW.quantity_on_hand < 0
BEGIN
    SELECT RAISE(ABORT, 'Stock cannot go negative');
END;

-- Audit 1: Log new products created
CREATE TRIGGER IF NOT EXISTS trg_product_after_insert
AFTER INSERT ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
=======
-- =============================================================
-- Automated Inventory Reorder System — Triggers
-- =============================================================

PRAGMA foreign_keys = ON;

-- =============================================================
-- SECTION A: Audit triggers
-- Capture INSERT / UPDATE / DELETE on product, stock,
-- purchase_order and write a row to audit_log.
-- old_value / new_value are simple key=value strings for
-- portability — swap to JSON in Postgres if preferred.
-- =============================================================

-- ---- product ------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_audit_product_insert
AFTER INSERT ON product
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
    VALUES (
        'product',
        NEW.product_id,
        'INSERT',
        NULL,
<<<<<<< HEAD
        'sku=' || NEW.sku || ', name=' || NEW.name || ', price=' || NEW.unit_price || ', reorder_level=' || NEW.reorder_level,
        datetime('now')
    );
END;

-- Audit 2: Log product updates (price, reorder level, active flag)
CREATE TRIGGER IF NOT EXISTS trg_product_after_update
AFTER UPDATE ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
=======
        'sku=' || NEW.sku || ',name=' || NEW.name
            || ',unit_price=' || NEW.unit_price
            || ',is_active='  || NEW.is_active
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_product_update
AFTER UPDATE ON product
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
    VALUES (
        'product',
        NEW.product_id,
        'UPDATE',
<<<<<<< HEAD
        'price=' || OLD.unit_price || ', reorder_level=' || OLD.reorder_level || ', active=' || OLD.is_active,
        'price=' || NEW.unit_price || ', reorder_level=' || NEW.reorder_level || ', active=' || NEW.is_active,
        datetime('now')
    );
END;

-- Audit 3: Log product deletions
CREATE TRIGGER IF NOT EXISTS trg_product_after_delete
AFTER DELETE ON product
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
=======
        'sku=' || OLD.sku || ',name=' || OLD.name
            || ',unit_price=' || OLD.unit_price
            || ',is_active='  || OLD.is_active,
        'sku=' || NEW.sku || ',name=' || NEW.name
            || ',unit_price=' || NEW.unit_price
            || ',is_active='  || NEW.is_active
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_product_delete
AFTER DELETE ON product
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
    VALUES (
        'product',
        OLD.product_id,
        'DELETE',
<<<<<<< HEAD
        'sku=' || OLD.sku || ', name=' || OLD.name,
        NULL,
        datetime('now')
    );
END;

-- Audit 4: Log initial stock creation
CREATE TRIGGER IF NOT EXISTS trg_stock_after_insert
AFTER INSERT ON stock
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
    VALUES (
        'stock',
        NEW.stock_id,
        'INSERT',
        NULL,
        'product_id=' || NEW.product_id || ', qty=' || NEW.quantity_on_hand,
        datetime('now')
    );
END;

-- Audit 5: Log every stock quantity change
CREATE TRIGGER IF NOT EXISTS trg_stock_after_update
AFTER UPDATE ON stock
FOR EACH ROW
WHEN OLD.quantity_on_hand != NEW.quantity_on_hand
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
    VALUES (
        'stock',
        NEW.stock_id,
        'UPDATE',
        'product_id=' || OLD.product_id || ', qty=' || OLD.quantity_on_hand,
        'product_id=' || NEW.product_id || ', qty=' || NEW.quantity_on_hand,
        datetime('now')
    );
END;

-- Audit 6: Log new purchase orders
CREATE TRIGGER IF NOT EXISTS trg_po_after_insert
AFTER INSERT ON purchase_order
FOR EACH ROW
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
=======
        'sku=' || OLD.sku || ',name=' || OLD.name,
        NULL
    );
END;

-- ---- stock --------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_audit_stock_insert
AFTER INSERT ON stock
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'stock',
        NEW.product_id,
        'INSERT',
        NULL,
        'quantity_on_hand=' || NEW.quantity_on_hand
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_stock_update
AFTER UPDATE ON stock
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
    VALUES (
        'stock',
        NEW.product_id,
        'UPDATE',
        'quantity_on_hand=' || OLD.quantity_on_hand,
        'quantity_on_hand=' || NEW.quantity_on_hand
    );
END;

-- ---- purchase_order -----------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_audit_po_insert
AFTER INSERT ON purchase_order
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
    VALUES (
        'purchase_order',
        NEW.po_id,
        'INSERT',
        NULL,
<<<<<<< HEAD
        'supplier_id=' || NEW.supplier_id || ', status=' || NEW.status || ', total_cost=' || NEW.total_cost,
        datetime('now')
    );
END;

-- Audit 7: Log purchase order status updates (PENDING -> SENT -> RECEIVED / CANCELLED)
CREATE TRIGGER IF NOT EXISTS trg_po_after_update
AFTER UPDATE ON purchase_order
FOR EACH ROW
WHEN OLD.status != NEW.status
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, created_at)
=======
        'status=' || NEW.status || ',supplier_id=' || NEW.supplier_id
            || ',is_auto_generated=' || NEW.is_auto_generated
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_po_update
AFTER UPDATE ON purchase_order
BEGIN
    INSERT INTO audit_log(table_name, record_id, action, old_value, new_value)
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
    VALUES (
        'purchase_order',
        NEW.po_id,
        'UPDATE',
        'status=' || OLD.status,
<<<<<<< HEAD
        'status=' || NEW.status,
        datetime('now')
    );
END;
=======
        'status=' || NEW.status
    );
END;

-- =============================================================
-- SECTION B: Stock integrity trigger
-- Prevent quantity_on_hand from going negative.
-- Note: The main reorder logic lives in the Python service
-- (check_and_reorder) inside a single transaction for
-- atomicity and the complex smart-quantity calculation.
-- This trigger is a last-resort DB-level guard.
-- =============================================================

CREATE TRIGGER IF NOT EXISTS trg_stock_no_negative
BEFORE UPDATE OF quantity_on_hand ON stock
WHEN NEW.quantity_on_hand < 0
BEGIN
    SELECT RAISE(ABORT, 'INSUFFICIENT_STOCK: quantity_on_hand cannot go below 0');
END;
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
