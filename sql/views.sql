-- =============================================================
-- Automated Inventory Reorder System — SQLite Reporting Views
-- Simple SQL only: no CTEs, no window functions, no nested subqueries.
-- =============================================================

-- View 1: Find products whose stock is at or below the reorder level
DROP VIEW IF EXISTS v_low_stock;
CREATE VIEW v_low_stock AS
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    c.name AS category,
    s.quantity_on_hand,
    p.reorder_level,
    (p.reorder_level - s.quantity_on_hand) AS deficit,
    p.reorder_quantity,
    s.last_updated
FROM product p
INNER JOIN stock s ON s.product_id = p.product_id
LEFT JOIN category c ON c.category_id = p.category_id
WHERE p.is_active = 1
  AND s.quantity_on_hand <= p.reorder_level
ORDER BY deficit DESC, p.name ASC;

-- View 2: Rank active products from fastest to slowest movers over the last 30 days
DROP VIEW IF EXISTS v_fast_slow_movers;
CREATE VIEW v_fast_slow_movers AS
SELECT
    p.product_id,
    p.sku,
    p.name AS product_name,
    c.name AS category,
    COALESCE(SUM(ABS(t.quantity)), 0) AS units_sold_30d,
    ROUND(COALESCE(SUM(ABS(t.quantity)), 0) / 30.0, 2) AS avg_daily_sales
FROM product p
LEFT JOIN category c ON c.category_id = p.category_id
LEFT JOIN stock_transaction t
       ON t.product_id = p.product_id
      AND t.txn_type = 'SALE'
      AND t.created_at >= datetime('now', '-30 days')
WHERE p.is_active = 1
GROUP BY p.product_id, p.sku, p.name, c.name
ORDER BY units_sold_30d DESC, p.name ASC;

-- View 3: Summarize supplier order counts, on-time delivery rate, and actual lead time
DROP VIEW IF EXISTS v_supplier_performance;
CREATE VIEW v_supplier_performance AS
SELECT
    su.supplier_id,
    su.name AS supplier_name,
    su.reliability_score,
    su.lead_time_days AS quoted_lead_days,
    COUNT(po.po_id) AS total_orders,
    COALESCE(SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END), 0) AS received_orders,
    ROUND(
        100.0 * SUM(
            CASE WHEN po.status = 'RECEIVED'
                      AND po.received_at IS NOT NULL
                      AND po.expected_date IS NOT NULL
                      AND date(po.received_at) <= po.expected_date
                 THEN 1 ELSE 0 END
        ) / NULLIF(
            SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END), 0
        ),
        1
    ) AS on_time_pct,
    ROUND(
        AVG(
            CASE WHEN po.received_at IS NOT NULL AND po.created_at IS NOT NULL
                 THEN julianday(po.received_at) - julianday(po.created_at)
            END
        ),
        1
    ) AS avg_actual_lead_days
FROM supplier su
LEFT JOIN purchase_order po ON po.supplier_id = su.supplier_id
GROUP BY su.supplier_id, su.name, su.reliability_score, su.lead_time_days
ORDER BY received_orders DESC, su.reliability_score DESC;

-- View 4: Summarize purchase order counts, total units, and spend per calendar month
DROP VIEW IF EXISTS v_monthly_purchase_summary;
CREATE VIEW v_monthly_purchase_summary AS
SELECT
    strftime('%Y-%m', po.created_at) AS month,
    COUNT(DISTINCT po.po_id) AS po_count,
    ROUND(COALESCE(SUM(pi.quantity * pi.unit_cost), 0), 2) AS total_value,
    COALESCE(SUM(pi.quantity), 0) AS total_units,
    ROUND(
        COALESCE(
            SUM(CASE WHEN po.status = 'RECEIVED' THEN pi.quantity * pi.unit_cost ELSE 0 END),
            0
        ),
        2
    ) AS received_value
FROM purchase_order po
INNER JOIN po_item pi ON pi.po_id = po.po_id
WHERE po.status != 'CANCELLED'
GROUP BY strftime('%Y-%m', po.created_at)
ORDER BY month DESC;
