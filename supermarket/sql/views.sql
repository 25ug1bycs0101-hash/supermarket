<<<<<<< HEAD
-- =============================================================================
-- Automated Inventory Reorder System - SQLite Reporting Views
-- =============================================================================

-- View 1: Low stock products that are at or below their reorder level
CREATE VIEW IF NOT EXISTS v_low_stock AS
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    c.name AS category_name,
    s.quantity_on_hand,
    p.reorder_level,
    p.reorder_quantity,
    (p.reorder_level - s.quantity_on_hand) AS units_below_threshold
FROM product p
INNER JOIN category c ON c.category_id = p.category_id
INNER JOIN stock s    ON s.product_id = p.product_id
WHERE p.is_active = 1
  AND s.quantity_on_hand <= p.reorder_level
ORDER BY units_below_threshold DESC, p.name ASC;

-- View 2: Fast and slow moving products based on last 30 days of sales
CREATE VIEW IF NOT EXISTS v_product_movement AS
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    c.name AS category_name,
    s.quantity_on_hand,
    COALESCE(SUM(st.quantity), 0) AS total_sold_30d,
    COUNT(st.tx_id) AS sale_count_30d,
    ROUND(COALESCE(SUM(st.quantity), 0) / 30.0, 2) AS avg_daily_30d,
    CASE
        WHEN COALESCE(SUM(st.quantity), 0) >= 30 THEN 'FAST'
        WHEN COALESCE(SUM(st.quantity), 0) >= 10 THEN 'MODERATE'
        ELSE 'SLOW'
    END AS movement_speed
FROM product p
INNER JOIN category c ON c.category_id = p.category_id
INNER JOIN stock s    ON s.product_id = p.product_id
LEFT JOIN stock_transaction st
    ON st.product_id = p.product_id
   AND st.tx_type = 'SALE'
   AND st.created_at >= datetime('now', '-30 days')
WHERE p.is_active = 1
GROUP BY p.product_id, p.sku, p.name, c.name, s.quantity_on_hand
ORDER BY total_sold_30d DESC, p.name ASC;

-- View 3: Supplier performance summary across all purchase orders
CREATE VIEW IF NOT EXISTS v_supplier_performance AS
SELECT
    sup.supplier_id,
    sup.name AS supplier_name,
    sup.contact_email,
    sup.reliability_score,
    COUNT(po.po_id) AS total_orders,
    COALESCE(SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END), 0) AS received_orders,
    COALESCE(SUM(CASE WHEN po.status IN ('PENDING', 'SENT') THEN 1 ELSE 0 END), 0) AS open_orders,
    COALESCE(SUM(CASE WHEN po.status = 'CANCELLED' THEN 1 ELSE 0 END), 0) AS cancelled_orders,
    ROUND(COALESCE(SUM(po.total_cost), 0), 2) AS total_spend,
    ROUND(COALESCE(AVG(po.total_cost), 0), 2) AS avg_order_value
FROM supplier sup
LEFT JOIN purchase_order po ON po.supplier_id = sup.supplier_id
GROUP BY sup.supplier_id, sup.name, sup.contact_email, sup.reliability_score
ORDER BY total_orders DESC, sup.reliability_score DESC;

-- View 4: Monthly summary of sales units, sales revenue, and restock units
CREATE VIEW IF NOT EXISTS v_monthly_summary AS
SELECT
    strftime('%Y-%m', st.created_at) AS month,
    COALESCE(SUM(CASE WHEN st.tx_type = 'SALE' THEN st.quantity ELSE 0 END), 0) AS total_sales_qty,
    ROUND(COALESCE(SUM(CASE WHEN st.tx_type = 'SALE' THEN st.quantity * p.unit_price ELSE 0 END), 0), 2) AS total_sales_revenue,
    COALESCE(SUM(CASE WHEN st.tx_type = 'RESTOCK' THEN st.quantity ELSE 0 END), 0) AS total_restock_qty,
    COUNT(st.tx_id) AS total_transactions
FROM stock_transaction st
INNER JOIN product p ON p.product_id = st.product_id
GROUP BY strftime('%Y-%m', st.created_at)
=======
-- =============================================================
-- Automated Inventory Reorder System — Views
-- =============================================================

PRAGMA foreign_keys = ON;

-- -------------------------------------------------------------
-- v_low_stock
-- Products at or below their reorder level with current stock.
-- -------------------------------------------------------------
DROP VIEW IF EXISTS v_low_stock;
CREATE VIEW v_low_stock AS
SELECT
    p.product_id,
    p.sku,
    p.name                         AS product_name,
    c.name                         AS category,
    s.quantity_on_hand,
    p.reorder_level,
    p.reorder_level - s.quantity_on_hand  AS deficit,
    p.reorder_quantity,
    s.last_updated
FROM product p
JOIN stock   s ON s.product_id = p.product_id
LEFT JOIN category c ON c.category_id = p.category_id
WHERE p.is_active = 1
  AND s.quantity_on_hand <= p.reorder_level
ORDER BY deficit DESC;

-- -------------------------------------------------------------
-- v_fast_slow_movers
-- Units sold in the last 30 days, ranked fastest to slowest.
-- -------------------------------------------------------------
DROP VIEW IF EXISTS v_fast_slow_movers;
CREATE VIEW v_fast_slow_movers AS
SELECT
    p.product_id,
    p.sku,
    p.name                                          AS product_name,
    c.name                                          AS category,
    COALESCE(SUM(ABS(t.quantity)), 0)               AS units_sold_30d,
    ROUND(COALESCE(SUM(ABS(t.quantity)), 0) / 30.0, 2) AS avg_daily_sales,
    RANK() OVER (ORDER BY COALESCE(SUM(ABS(t.quantity)), 0) DESC) AS sales_rank
FROM product p
LEFT JOIN category c ON c.category_id = p.category_id
LEFT JOIN stock_transaction t
       ON t.product_id = p.product_id
      AND t.txn_type   = 'SALE'
      AND t.created_at >= datetime('now', '-30 days')
WHERE p.is_active = 1
GROUP BY p.product_id, p.sku, p.name, c.name
ORDER BY units_sold_30d DESC;

-- -------------------------------------------------------------
-- v_supplier_performance
-- Per-supplier: PO count, on-time delivery %, avg lead time.
-- On-time = received_at <= expected_date.
-- -------------------------------------------------------------
DROP VIEW IF EXISTS v_supplier_performance;
CREATE VIEW v_supplier_performance AS
SELECT
    su.supplier_id,
    su.name                                              AS supplier_name,
    su.reliability_score,
    su.lead_time_days                                    AS quoted_lead_days,
    COUNT(po.po_id)                                      AS total_orders,
    SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END) AS received_orders,
    ROUND(
        100.0 * SUM(
            CASE WHEN po.status = 'RECEIVED'
                      AND po.received_at IS NOT NULL
                      AND po.expected_date IS NOT NULL
                      AND po.received_at <= po.expected_date
                 THEN 1 ELSE 0 END
        ) / NULLIF(
            SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END), 0
        ), 1
    )                                                    AS on_time_pct,
    ROUND(
        AVG(
            CASE WHEN po.received_at IS NOT NULL AND po.created_at IS NOT NULL
                 THEN CAST(
                     (julianday(po.received_at) - julianday(po.created_at))
                     AS REAL)
            END
        ), 1
    )                                                    AS avg_actual_lead_days
FROM supplier su
LEFT JOIN purchase_order po ON po.supplier_id = su.supplier_id
GROUP BY su.supplier_id, su.name, su.reliability_score, su.lead_time_days
ORDER BY on_time_pct DESC NULLS LAST;

-- -------------------------------------------------------------
-- v_monthly_purchase_summary
-- Total PO value and count per calendar month.
-- -------------------------------------------------------------
DROP VIEW IF EXISTS v_monthly_purchase_summary;
CREATE VIEW v_monthly_purchase_summary AS
SELECT
    strftime('%Y-%m', po.created_at)          AS month,
    COUNT(DISTINCT po.po_id)                  AS po_count,
    SUM(pi.quantity * pi.unit_cost)           AS total_value,
    SUM(pi.quantity)                          AS total_units,
    SUM(CASE WHEN po.status = 'RECEIVED'
             THEN pi.quantity * pi.unit_cost ELSE 0 END) AS received_value
FROM purchase_order po
JOIN po_item pi ON pi.po_id = po.po_id
WHERE po.status != 'CANCELLED'
GROUP BY strftime('%Y-%m', po.created_at)
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
ORDER BY month DESC;
