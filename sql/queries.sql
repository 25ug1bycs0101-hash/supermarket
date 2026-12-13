-- =============================================================
-- DBMS Viva Cheat Sheet: Core Queries in Automated Inventory Reorder System
-- Every query uses basic SQL only (no CTEs, no window functions, no nested subqueries).
-- =============================================================

-- 1. List all active products along with their category name, supplier, and current stock on hand.
SELECT
    p.product_id,
    p.sku,
    p.name,
    c.name AS category,
    su.name AS supplier_name,
    p.unit_price,
    p.reorder_level,
    p.reorder_quantity,
    s.quantity_on_hand,
    s.last_updated
FROM product p
LEFT JOIN category c ON c.category_id = p.category_id
LEFT JOIN supplier su ON su.supplier_id = p.supplier_id
LEFT JOIN stock s    ON s.product_id = p.product_id
WHERE p.is_active = 1
ORDER BY p.name ASC;

-- 2. Find products whose stock is at or below the reorder level.
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    s.quantity_on_hand,
    p.reorder_level,
    (p.reorder_level - s.quantity_on_hand) AS deficit
FROM product p
INNER JOIN stock s ON s.product_id = p.product_id
WHERE p.is_active = 1
  AND s.quantity_on_hand <= p.reorder_level
ORDER BY deficit DESC;

-- 3. Atomically deduct sold units only when sufficient stock exists on hand.
UPDATE stock
SET quantity_on_hand = quantity_on_hand - ?,
    last_updated = datetime('now')
WHERE product_id = ?
  AND quantity_on_hand >= ?;

-- 4. Record an outgoing sale transaction in stock_transaction history.
INSERT INTO stock_transaction (product_id, txn_type, quantity)
VALUES (?, 'SALE', ?);

-- 5. Check whether an open purchase order (PENDING or SENT) already exists for a product.
SELECT po.po_id
FROM po_item pi
INNER JOIN purchase_order po ON po.po_id = pi.po_id
WHERE pi.product_id = ?
  AND po.status IN ('PENDING', 'SENT')
LIMIT 1;

-- 6. Select the CHEAPEST supplier for a product based on lowest unit cost.
SELECT
    ps.supplier_id,
    ps.unit_cost,
    su.name AS supplier_name,
    su.lead_time_days,
    su.reliability_score,
    su.contact_email
FROM product_supplier ps
INNER JOIN supplier su ON su.supplier_id = ps.supplier_id
WHERE ps.product_id = ?
ORDER BY ps.unit_cost ASC
LIMIT 1;

-- 7. Select the FASTEST supplier for a product based on shortest lead time.
SELECT
    ps.supplier_id,
    ps.unit_cost,
    su.name AS supplier_name,
    su.lead_time_days,
    su.reliability_score,
    su.contact_email
FROM product_supplier ps
INNER JOIN supplier su ON su.supplier_id = ps.supplier_id
WHERE ps.product_id = ?
ORDER BY su.lead_time_days ASC
LIMIT 1;

-- 8. Select the MOST_RELIABLE supplier for a product based on highest reliability score.
SELECT
    ps.supplier_id,
    ps.unit_cost,
    su.name AS supplier_name,
    su.lead_time_days,
    su.reliability_score,
    su.contact_email
FROM product_supplier ps
INNER JOIN supplier su ON su.supplier_id = ps.supplier_id
WHERE ps.product_id = ?
ORDER BY su.reliability_score DESC
LIMIT 1;

-- 9. Sum total units sold for a product in the last 30 days for average daily demand.
SELECT COALESCE(SUM(ABS(t.quantity)), 0) AS total_sold
FROM stock_transaction t
WHERE t.product_id = ?
  AND t.txn_type = 'SALE'
  AND t.created_at >= datetime('now', '-30 days');

-- 10. Insert a new PENDING purchase order and its line item.
INSERT INTO purchase_order (supplier_id, status, expected_date, is_auto_generated)
VALUES (?, 'PENDING', ?, 1);

INSERT INTO po_item (po_id, product_id, quantity, unit_cost)
VALUES (?, ?, ?, ?);

-- 11. Receive a purchase order by adding stock back, logging DELIVERY, and setting RECEIVED.
INSERT INTO stock_transaction (product_id, txn_type, quantity, reference_id)
VALUES (?, 'DELIVERY', ?, ?);

UPDATE stock
SET quantity_on_hand = quantity_on_hand + ?,
    last_updated = datetime('now')
WHERE product_id = ?;

UPDATE purchase_order
SET status = 'RECEIVED',
    received_at = datetime('now')
WHERE po_id = ?;

-- 12. Rank products by total units sold in the last 30 days (fast/slow movers report).
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    COALESCE(SUM(ABS(t.quantity)), 0) AS units_sold_30d,
    ROUND(COALESCE(SUM(ABS(t.quantity)), 0) / 30.0, 2) AS avg_daily_sales
FROM product p
LEFT JOIN stock_transaction t
       ON t.product_id = p.product_id
      AND t.txn_type = 'SALE'
      AND t.created_at >= datetime('now', '-30 days')
WHERE p.is_active = 1
GROUP BY p.product_id, p.sku, p.name
ORDER BY units_sold_30d DESC;

-- 13. Summarize total purchase orders and received orders per supplier.
SELECT
    su.supplier_id,
    su.name AS supplier_name,
    COUNT(po.po_id) AS total_orders,
    COALESCE(SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END), 0) AS received_orders
FROM supplier su
LEFT JOIN purchase_order po ON po.supplier_id = su.supplier_id
GROUP BY su.supplier_id, su.name
ORDER BY received_orders DESC;

-- 14. Summarize purchase order count and total spend per calendar month.
SELECT
    strftime('%Y-%m', po.created_at) AS month,
    COUNT(DISTINCT po.po_id) AS po_count,
    ROUND(COALESCE(SUM(pi.quantity * pi.unit_cost), 0), 2) AS total_value
FROM purchase_order po
INNER JOIN po_item pi ON pi.po_id = po.po_id
WHERE po.status != 'CANCELLED'
GROUP BY strftime('%Y-%m', po.created_at)
ORDER BY month DESC;

-- 15. Inspect the most recent database trigger audit log entries along with who changed them.
SELECT
    al.log_id,
    al.table_name,
    al.record_id,
    al.action,
    al.old_value,
    al.new_value,
    al.changed_by,
    al.changed_at
FROM audit_log al
ORDER BY al.log_id DESC
LIMIT 50;

-- 16. Look up a user account case-insensitively by username during login authentication.
SELECT id, username, password_hash, role, created_at
FROM users
WHERE LOWER(username) = LOWER(?);

-- 17. List all registered users for the Admin User Management page.
SELECT id, username, role, created_at
FROM users
ORDER BY id ASC;

-- 18. Create a new user account with a hashed password and role.
INSERT INTO users (username, password_hash, role)
VALUES (?, ?, ?);

-- 19. Update a user's username, role, or hashed password.
UPDATE users
SET username = ?, role = ?, password_hash = ?
WHERE id = ?;

-- 20. Delete a user account by ID (blocked for self-deletion in backend).
DELETE FROM users
WHERE id = ?;

-- 21. Check for duplicate product names before adding or renaming a product.
SELECT product_id
FROM product
WHERE LOWER(name) = LOWER(?)
  AND is_active = 1;

-- 22. Update full product details (ADMIN only) and stock quantity.
UPDATE product
SET name = ?, category_id = ?, unit_price = ?, reorder_level = ?, reorder_quantity = ?, supplier_id = ?
WHERE product_id = ?;

UPDATE stock
SET quantity_on_hand = ?, last_updated = datetime('now')
WHERE product_id = ?;

-- 23. Check if a product is referenced by any purchase order items before deleting.
SELECT COUNT(*) AS cnt
FROM po_item
WHERE product_id = ?;

-- 24. Delete a product record when it has no purchase order references.
DELETE FROM product
WHERE product_id = ?;

-- 25. Check whether a username is already taken (case-insensitive) during sign-up.
SELECT id
FROM users
WHERE LOWER(username) = LOWER(?);

-- 26. Register a new USER or ADMIN account (ADMIN requires verified secret code) and record signup in audit_log.
INSERT INTO users (username, password_hash, role, created_at)
VALUES (?, ?, ?, date('now'));

INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by, changed_at)
VALUES ('users', ?, ?, NULL, ?, ?, datetime('now'));

-- 26b. Log a failed Admin Secret Code signup attempt without creating a user row.
INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by, changed_at)
VALUES ('users', 0, 'FAILED_ADMIN_SIGNUP', NULL, ?, ?, datetime('now'));

-- 27. List all active products for the Admin Delete Products page.
SELECT p.product_id, p.sku, p.name, c.name AS category, p.unit_price, s.quantity_on_hand, su.name AS supplier_name
FROM product p
LEFT JOIN category c ON c.category_id = p.category_id
LEFT JOIN supplier su ON su.supplier_id = p.supplier_id
LEFT JOIN stock s ON s.product_id = p.product_id
WHERE p.is_active = 1
ORDER BY p.product_id ASC;

-- 28. Delete a product's stock record and product row when it has no purchase orders, then log PRODUCT_DELETED.
DELETE FROM stock
WHERE product_id = ?;

DELETE FROM product
WHERE product_id = ?;

INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by, changed_at)
VALUES ('product', ?, 'PRODUCT_DELETED', ?, NULL, ?, datetime('now'));

-- 29. Deactivate a product that has purchase order history instead of deleting it, and log PRODUCT_DEACTIVATED.
UPDATE product
SET is_active = 0
WHERE product_id = ?;

INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by, changed_at)
VALUES ('product', ?, 'PRODUCT_DEACTIVATED', ?, 'is_active=0', ?, datetime('now'));
