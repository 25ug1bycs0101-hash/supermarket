-- =============================================================================
-- DBMS Viva Cheat Sheet: Core Queries Used in Automated Inventory Reorder System
-- All queries use only basic SQL (no CTEs, no window functions, no nested subqueries).
-- =============================================================================

-- 1. List all active products along with their category name and current stock.
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    c.name AS category_name,
    p.unit_price,
    p.reorder_level,
    p.reorder_quantity,
    s.quantity_on_hand
FROM product p
INNER JOIN category c ON c.category_id = p.category_id
INNER JOIN stock s    ON s.product_id = p.product_id
WHERE p.is_active = 1
ORDER BY p.name ASC;

-- 2. Find products whose stock is at or below the reorder level.
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    s.quantity_on_hand,
    p.reorder_level
FROM product p
INNER JOIN stock s ON s.product_id = p.product_id
WHERE p.is_active = 1
  AND s.quantity_on_hand <= p.reorder_level
ORDER BY s.quantity_on_hand ASC;

-- 3. Atomically deduct stock on a sale while ensuring stock never goes negative.
UPDATE stock
SET quantity_on_hand = quantity_on_hand - ?,
    last_updated = datetime('now')
WHERE product_id = ?
  AND quantity_on_hand >= ?;

-- 4. Record a sale or restock event in the stock transaction history table.
INSERT INTO stock_transaction (product_id, tx_type, quantity, reference_note)
VALUES (?, 'SALE', ?, ?);

-- 5. Check whether an open purchase order (PENDING or SENT) already exists for a product.
SELECT po.po_id
FROM purchase_order po
INNER JOIN po_item pi ON pi.po_id = po.po_id
WHERE pi.product_id = ?
  AND po.status IN ('PENDING', 'SENT')
LIMIT 1;

-- 6. Choose the CHEAPEST supplier for a product based on lowest unit cost.
SELECT
    sup.supplier_id,
    sup.name AS supplier_name,
    sup.contact_email,
    sup.reliability_score,
    ps.unit_cost,
    ps.lead_time_days
FROM product_supplier ps
INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
WHERE ps.product_id = ?
ORDER BY ps.unit_cost ASC, ps.lead_time_days ASC, sup.reliability_score DESC
LIMIT 1;

-- 7. Choose the FASTEST supplier for a product based on shortest lead time.
SELECT
    sup.supplier_id,
    sup.name AS supplier_name,
    sup.contact_email,
    sup.reliability_score,
    ps.unit_cost,
    ps.lead_time_days
FROM product_supplier ps
INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
WHERE ps.product_id = ?
ORDER BY ps.lead_time_days ASC, ps.unit_cost ASC, sup.reliability_score DESC
LIMIT 1;

-- 8. Choose the MOST_RELIABLE supplier for a product based on highest reliability score.
SELECT
    sup.supplier_id,
    sup.name AS supplier_name,
    sup.contact_email,
    sup.reliability_score,
    ps.unit_cost,
    ps.lead_time_days
FROM product_supplier ps
INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
WHERE ps.product_id = ?
ORDER BY sup.reliability_score DESC, ps.unit_cost ASC, ps.lead_time_days ASC
LIMIT 1;

-- 9. Calculate total units sold for a product in the last 30 days (for average daily demand).
SELECT COALESCE(SUM(st.quantity), 0) AS total_sold_30d
FROM stock_transaction st
WHERE st.product_id = ?
  AND st.tx_type = 'SALE'
  AND st.created_at >= datetime('now', '-30 days');

-- 10. Create a new PENDING purchase order header and its product line item.
INSERT INTO purchase_order (supplier_id, status, strategy_used, total_cost, email_log)
VALUES (?, 'PENDING', ?, ?, ?);

INSERT INTO po_item (po_id, product_id, ordered_qty, unit_cost, line_total)
VALUES (?, ?, ?, ?, ?);

-- 11. Receive a purchase order by adding ordered units back to stock and marking PO as RECEIVED.
UPDATE stock
SET quantity_on_hand = quantity_on_hand + ?,
    last_updated = datetime('now')
WHERE product_id = ?;

UPDATE purchase_order
SET status = 'RECEIVED',
    received_at = datetime('now')
WHERE po_id = ?;

-- 12. Classify products as FAST, MODERATE, or SLOW movers from 30-day sales totals.
SELECT
    p.product_id,
    p.name AS product_name,
    COALESCE(SUM(st.quantity), 0) AS total_sold_30d
FROM product p
LEFT JOIN stock_transaction st
    ON st.product_id = p.product_id
   AND st.tx_type = 'SALE'
   AND st.created_at >= datetime('now', '-30 days')
GROUP BY p.product_id, p.name
ORDER BY total_sold_30d DESC;

-- 13. Summarize supplier performance by total orders, received count, and total spend.
SELECT
    sup.supplier_id,
    sup.name AS supplier_name,
    COUNT(po.po_id) AS total_orders,
    ROUND(COALESCE(SUM(po.total_cost), 0), 2) AS total_spend,
    ROUND(COALESCE(AVG(po.total_cost), 0), 2) AS avg_order_value
FROM supplier sup
LEFT JOIN purchase_order po ON po.supplier_id = sup.supplier_id
GROUP BY sup.supplier_id, sup.name
ORDER BY total_orders DESC;

-- 14. Summarize monthly sales quantities and revenue across transactions.
SELECT
    strftime('%Y-%m', st.created_at) AS month,
    COALESCE(SUM(st.quantity), 0) AS total_units,
    ROUND(COALESCE(SUM(st.quantity * p.unit_price), 0), 2) AS total_revenue
FROM stock_transaction st
INNER JOIN product p ON p.product_id = st.product_id
WHERE st.tx_type = 'SALE'
GROUP BY strftime('%Y-%m', st.created_at)
ORDER BY month DESC;

-- 15. Inspect the latest database trigger audit log records.
SELECT
    al.log_id,
    al.table_name,
    al.record_id,
    al.action,
    al.old_value,
    al.new_value,
    al.created_at
FROM audit_log al
ORDER BY al.log_id DESC
LIMIT 50;
