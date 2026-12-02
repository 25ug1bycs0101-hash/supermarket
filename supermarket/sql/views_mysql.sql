-- =============================================================
-- Automated Inventory Reorder System — Views (MySQL 8+)
-- =============================================================
-- Changes from SQLite version:
--   • PRAGMA removed
--   • DROP VIEW / CREATE VIEW → CREATE OR REPLACE VIEW
--   • datetime('now', '-30 days') → NOW() - INTERVAL 30 DAY
--   • strftime('%Y-%m', col)      → DATE_FORMAT(col, '%%Y-%%m')
--     (Note: %% → literal % when executed via Python; use DATE_FORMAT directly in mysql CLI)
--   • julianday(a)-julianday(b)   → DATEDIFF(a, b)
--   • ORDER BY col DESC NULLS LAST → ORDER BY (col IS NULL), col DESC
--   • RANK() OVER (...)            — supported natively in MySQL 8+
-- =============================================================

-- -------------------------------------------------------------
-- v_low_stock
-- Products at or below their reorder level with current stock.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_low_stock AS
SELECT
    p.product_id,
    p.sku,
    p.name                                       AS product_name,
    c.name                                       AS category,
    s.quantity_on_hand,
    p.reorder_level,
    p.reorder_level - s.quantity_on_hand         AS deficit,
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
CREATE OR REPLACE VIEW v_fast_slow_movers AS
SELECT
    p.product_id,
    p.sku,
    p.name                                                 AS product_name,
    c.name                                                 AS category,
    COALESCE(SUM(ABS(t.quantity)), 0)                      AS units_sold_30d,
    ROUND(COALESCE(SUM(ABS(t.quantity)), 0) / 30.0, 2)    AS avg_daily_sales,
    RANK() OVER (ORDER BY COALESCE(SUM(ABS(t.quantity)), 0) DESC) AS sales_rank
FROM product p
LEFT JOIN category c ON c.category_id = p.category_id
LEFT JOIN stock_transaction t
       ON t.product_id = p.product_id
      AND t.txn_type   = 'SALE'
      AND t.created_at >= NOW() - INTERVAL 30 DAY
WHERE p.is_active = 1
GROUP BY p.product_id, p.sku, p.name, c.name
ORDER BY units_sold_30d DESC;

-- -------------------------------------------------------------
-- v_supplier_performance
-- Per-supplier: PO count, on-time delivery %, avg lead time.
-- On-time = received_at <= expected_date.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_supplier_performance AS
SELECT
    su.supplier_id,
    su.name                                                       AS supplier_name,
    su.reliability_score,
    su.lead_time_days                                             AS quoted_lead_days,
    COUNT(po.po_id)                                               AS total_orders,
    SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END)      AS received_orders,
    ROUND(
        100.0 * SUM(
            CASE WHEN po.status = 'RECEIVED'
                      AND po.received_at  IS NOT NULL
                      AND po.expected_date IS NOT NULL
                      AND po.received_at  <= po.expected_date
                 THEN 1 ELSE 0 END
        ) / NULLIF(
            SUM(CASE WHEN po.status = 'RECEIVED' THEN 1 ELSE 0 END), 0
        ), 1
    )                                                             AS on_time_pct,
    ROUND(
        AVG(
            CASE WHEN po.received_at IS NOT NULL AND po.created_at IS NOT NULL
                 THEN DATEDIFF(po.received_at, po.created_at)
            END
        ), 1
    )                                                             AS avg_actual_lead_days
FROM supplier su
LEFT JOIN purchase_order po ON po.supplier_id = su.supplier_id
GROUP BY su.supplier_id, su.name, su.reliability_score, su.lead_time_days
ORDER BY (on_time_pct IS NULL), on_time_pct DESC;

-- -------------------------------------------------------------
-- v_monthly_purchase_summary
-- Total PO value and count per calendar month.
-- -------------------------------------------------------------
CREATE OR REPLACE VIEW v_monthly_purchase_summary AS
SELECT
    DATE_FORMAT(po.created_at, '%Y-%m')     AS month,
    COUNT(DISTINCT po.po_id)                AS po_count,
    SUM(pi.quantity * pi.unit_cost)         AS total_value,
    SUM(pi.quantity)                        AS total_units,
    SUM(CASE WHEN po.status = 'RECEIVED'
             THEN pi.quantity * pi.unit_cost ELSE 0 END) AS received_value
FROM purchase_order po
JOIN po_item pi ON pi.po_id = po.po_id
WHERE po.status != 'CANCELLED'
GROUP BY DATE_FORMAT(po.created_at, '%Y-%m')
ORDER BY month DESC;
