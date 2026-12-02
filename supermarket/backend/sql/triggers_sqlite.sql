-- Audit triggers for product
CREATE TRIGGER IF NOT EXISTS trg_audit_product_insert
AFTER INSERT ON product BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('product',NEW.product_id,'INSERT',NULL,
           'sku='||NEW.sku||',name='||NEW.name||',unit_price='||NEW.unit_price||',is_active='||NEW.is_active);
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_product_update
AFTER UPDATE ON product BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('product',NEW.product_id,'UPDATE',
           'sku='||OLD.sku||',name='||OLD.name||',unit_price='||OLD.unit_price||',is_active='||OLD.is_active,
           'sku='||NEW.sku||',name='||NEW.name||',unit_price='||NEW.unit_price||',is_active='||NEW.is_active);
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_product_delete
AFTER DELETE ON product BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('product',OLD.product_id,'DELETE','sku='||OLD.sku||',name='||OLD.name,NULL);
END;

-- Audit triggers for stock
CREATE TRIGGER IF NOT EXISTS trg_audit_stock_insert
AFTER INSERT ON stock BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('stock',NEW.product_id,'INSERT',NULL,'quantity_on_hand='||NEW.quantity_on_hand);
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_stock_update
AFTER UPDATE ON stock BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('stock',NEW.product_id,'UPDATE',
           'quantity_on_hand='||OLD.quantity_on_hand,
           'quantity_on_hand='||NEW.quantity_on_hand);
END;

-- Audit triggers for purchase_order
CREATE TRIGGER IF NOT EXISTS trg_audit_po_insert
AFTER INSERT ON purchase_order BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('purchase_order',NEW.po_id,'INSERT',NULL,
           'status='||NEW.status||',supplier_id='||NEW.supplier_id||',is_auto_generated='||NEW.is_auto_generated);
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_po_update
AFTER UPDATE ON purchase_order BEGIN
    INSERT INTO audit_log(table_name,record_id,action,old_value,new_value)
    VALUES('purchase_order',NEW.po_id,'UPDATE','status='||OLD.status,'status='||NEW.status);
END;

-- Negative stock guard
CREATE TRIGGER IF NOT EXISTS trg_stock_no_negative
BEFORE UPDATE ON stock
WHEN NEW.quantity_on_hand < 0
BEGIN
    SELECT RAISE(ABORT,'INSUFFICIENT_STOCK: quantity_on_hand cannot go below 0');
END;
