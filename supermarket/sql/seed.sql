<<<<<<< HEAD
-- =============================================================================
-- Automated Inventory Reorder System - Sample Seed Data
-- =============================================================================

-- 1. Categories
INSERT INTO category (category_id, name, description) VALUES
(1, 'Dairy & Eggs',          'Milk, eggs, cheese, and chilled dairy staples'),
(2, 'Beverages',             'Water, coffee, tea, and bottled drinks'),
(3, 'Bakery & Grains',       'Fresh breads, rice, flour, and dry grains'),
(4, 'Snacks & Confectionery','Chips, chocolate, and packaged snacks'),
(5, 'Fresh Produce',         'Seasonal fruits and fresh vegetables');

-- 2. Suppliers
INSERT INTO supplier (supplier_id, name, contact_email, phone, reliability_score) VALUES
(1, 'FreshFarm Distributors', 'orders@freshfarm.example.com', '555-0101', 0.96),
(2, 'Metro Wholesale Supply', 'purchasing@metrowholesale.example.com', '555-0102', 0.91),
(3, 'QuickRoute Logistics',   'dispatch@quickroute.example.com', '555-0103', 0.88),
(4, 'GreenValley Organics',   'supply@greenvalley.example.com', '555-0104', 0.98);

-- 3. Products
INSERT INTO product (product_id, sku, name, category_id, unit_price, reorder_level, reorder_quantity, is_active) VALUES
(1,  'MILK-1L',   'Whole Milk 1L',                 1, 2.50, 15, 40, 1),
(2,  'EGG-12PK',  'Free-Range Eggs 12pk',          1, 4.20, 12, 30, 1),
(3,  'CHEE-250G', 'Cheddar Cheese 250g',           1, 3.80, 10, 25, 1),
(4,  'WATR-500M', 'Sparkling Water 500ml',         2, 1.20, 20, 60, 1),
(5,  'COFF-500G', 'Arabica Ground Coffee 500g',    2, 7.50, 10, 24, 1),
(6,  'BRED-SD',   'Sourdough Loaf',                3, 3.40, 12, 30, 1),
(7,  'RICE-2KG',  'Basmati Rice 2kg',              3, 5.60, 8,  20, 1),
(8,  'CHIP-150G', 'Sea Salt Potato Chips 150g',    4, 2.10, 15, 45, 1),
(9,  'CHOC-100G', 'Dark Chocolate Bar 100g',       4, 2.90, 10, 30, 1),
(10, 'APPL-1KG',  'Organic Apples 1kg',            5, 3.90, 14, 35, 1);

-- 4. Product-Supplier links (different costs, lead times, and reliability for strategy demos)
INSERT INTO product_supplier (product_id, supplier_id, unit_cost, lead_time_days, is_preferred) VALUES
-- Whole Milk 1L: Metro=cheapest ($1.45), QuickRoute=fastest (1d), FreshFarm=most reliable (0.96)
(1, 2, 1.45, 5, 1),
(1, 3, 1.80, 1, 0),
(1, 1, 1.65, 3, 0),
-- Free-Range Eggs 12pk
(2, 1, 2.75, 2, 1),
(2, 2, 2.55, 4, 0),
(2, 4, 3.05, 3, 0),
-- Cheddar Cheese 250g
(3, 1, 2.30, 3, 1),
(3, 2, 2.15, 5, 0),
-- Sparkling Water 500ml
(4, 2, 0.55, 4, 1),
(4, 3, 0.72, 1, 0),
-- Arabica Ground Coffee 500g
(5, 2, 4.60, 5, 1),
(5, 4, 5.20, 3, 0),
-- Sourdough Loaf
(6, 1, 1.90, 1, 1),
(6, 3, 2.05, 1, 0),
-- Basmati Rice 2kg
(7, 2, 3.40, 6, 1),
(7, 4, 3.95, 3, 0),
-- Sea Salt Potato Chips 150g
(8, 2, 1.10, 4, 1),
(8, 3, 1.30, 2, 0),
-- Dark Chocolate Bar 100g
(9, 4, 1.85, 3, 1),
(9, 2, 1.60, 5, 0),
-- Organic Apples 1kg
(10, 4, 2.40, 2, 1),
(10, 1, 2.25, 3, 0);

-- 5. Current stock levels (Milk=20 just above threshold 15; Cheese=8 & Apples=10 already low)
INSERT INTO stock (product_id, quantity_on_hand) VALUES
(1,  20),
(2,  18),
(3,  8),
(4,  55),
(5,  22),
(6,  16),
(7,  25),
(8,  30),
(9,  14),
(10, 10);

-- 6. Historical stock transactions (last month + last 30 days; product 9 intentionally has 0 sales)
INSERT INTO stock_transaction (product_id, tx_type, quantity, reference_note, created_at) VALUES
-- Previous month activity (for monthly summary report)
(1,  'RESTOCK', 60, 'Initial monthly delivery',    datetime('now', '-36 days')),
(1,  'SALE',    35, 'Previous month retail sales', datetime('now', '-34 days')),
(4,  'RESTOCK', 80, 'Beverage restock',            datetime('now', '-33 days')),
(4,  'SALE',    40, 'Previous month retail sales', datetime('now', '-32 days')),
-- Last 30 days activity (drives fast/slow movers and 30d average formula)
(1,  'SALE',    35, 'Counter sales batch 1',       datetime('now', '-20 days')),
(1,  'SALE',    30, 'Counter sales batch 2',       datetime('now', '-10 days')),
(1,  'SALE',    25, 'Counter sales batch 3',       datetime('now', '-3 days')),
(2,  'SALE',    20, 'Weekend egg demand',          datetime('now', '-14 days')),
(2,  'SALE',    25, 'Weekday egg sales',           datetime('now', '-5 days')),
(3,  'SALE',    10, 'Deli section sales',          datetime('now', '-8 days')),
(4,  'SALE',    60, 'Beverage promotion',          datetime('now', '-15 days')),
(4,  'SALE',    45, 'Regular water sales',         datetime('now', '-4 days')),
(5,  'SALE',    8,  'Morning coffee shoppers',     datetime('now', '-18 days')),
(6,  'SALE',    15, 'Bakery weekend rush',         datetime('now', '-6 days')),
(6,  'SALE',    15, 'Fresh bread daily sales',     datetime('now', '-2 days')),
(7,  'SALE',    2,  'Dry pantry purchase',         datetime('now', '-22 days')),
(8,  'SALE',    12, 'Snack aisle sales',           datetime('now', '-9 days')),
(10, 'SALE',    18, 'Produce section sales',       datetime('now', '-7 days')),
(6,  'RESTOCK', 30, 'PO #1 delivery received',     datetime('now', '-12 days'));

-- 7. Sample purchase orders (1 historical RECEIVED, 1 active SENT for Cheddar Cheese)
INSERT INTO purchase_order (po_id, supplier_id, status, strategy_used, total_cost, email_log, created_at, received_at) VALUES
(1, 1, 'RECEIVED', 'FASTEST',  57.00, 'SIMULATED EMAIL TO orders@freshfarm.example.com: PO #1 for 30 x Sourdough Loaf', datetime('now', '-14 days'), datetime('now', '-12 days')),
(2, 2, 'SENT',     'CHEAPEST', 53.75, 'SIMULATED EMAIL TO purchasing@metrowholesale.example.com: PO #2 for 25 x Cheddar Cheese 250g', datetime('now', '-2 days'), NULL);

-- 8. Purchase order line items
INSERT INTO po_item (po_id, product_id, ordered_qty, unit_cost, line_total) VALUES
(1, 6, 30, 1.90, 57.00),
(2, 3, 25, 2.15, 53.75);
=======
-- =============================================================
-- Automated Inventory Reorder System — Seed Data
-- 5 categories, 15 products, 4 suppliers, ~60 days sales history
-- =============================================================

PRAGMA foreign_keys = ON;

-- -------------------------------------------------------------
-- Categories
-- -------------------------------------------------------------
INSERT INTO category(name) VALUES
    ('Beverages'),
    ('Snacks'),
    ('Dairy'),
    ('Produce'),
    ('Frozen Foods');

-- -------------------------------------------------------------
-- Suppliers
-- -------------------------------------------------------------
INSERT INTO supplier(name, contact_email, contact_phone, lead_time_days, reliability_score) VALUES
    ('FreshDirect Co.',    'orders@freshdirect.com',   '+1-800-111-2222',  3, 9.2),
    ('BulkBuy Wholesale',  'supply@bulkbuy.com',       '+1-800-333-4444',  7, 7.5),
    ('QuickShip Ltd.',     'fulfil@quickship.com',     '+1-800-555-6666',  2, 8.8),
    ('ValueVend Inc.',     'purchase@valuevend.com',   '+1-800-777-8888', 10, 6.0);

-- -------------------------------------------------------------
-- Products  (reorder_level=20, reorder_quantity=50 defaults)
-- -------------------------------------------------------------
INSERT INTO product(sku, name, category_id, unit_price, reorder_level, reorder_quantity) VALUES
    -- Beverages (category 1)
    ('BEV-001', 'Mineral Water 1L',      1,  0.99, 30, 100),
    ('BEV-002', 'Orange Juice 1L',       1,  2.49, 20,  60),
    ('BEV-003', 'Energy Drink 250ml',    1,  1.89, 25,  80),
    -- Snacks (category 2)
    ('SNK-001', 'Potato Chips 200g',     2,  1.49, 20,  60),
    ('SNK-002', 'Mixed Nuts 500g',       2,  5.99, 15,  40),
    ('SNK-003', 'Granola Bar 6-pack',    2,  3.29, 20,  50),
    ('SNK-004', 'Pretzels 300g',         2,  1.79, 15,  45),
    -- Dairy (category 3)
    ('DAI-001', 'Whole Milk 2L',         3,  1.89, 25,  70),
    ('DAI-002', 'Cheddar Cheese 500g',   3,  4.49, 15,  40),
    ('DAI-003', 'Greek Yogurt 500g',     3,  3.99, 15,  35),
    -- Produce (category 4)
    ('PRD-001', 'Banana Bunch (6)',      4,  1.29, 20,  50),
    ('PRD-002', 'Apple Bag 1.5kg',       4,  3.49, 15,  40),
    -- Frozen Foods (category 5)
    ('FRZ-001', 'Frozen Pizza 400g',     5,  4.99, 20,  50),
    ('FRZ-002', 'Frozen Peas 1kg',       5,  2.29, 15,  40),
    ('FRZ-003', 'Ice Cream Tub 1L',      5,  5.49, 10,  30);

-- -------------------------------------------------------------
-- product_supplier  (each product has 1-3 suppliers)
-- unit_cost is approximately 55-70% of unit_price
-- -------------------------------------------------------------
INSERT INTO product_supplier(product_id, supplier_id, unit_cost, is_preferred) VALUES
    -- BEV-001
    (1, 1, 0.52, 1),
    (1, 2, 0.48, 0),
    (1, 3, 0.55, 0),
    -- BEV-002
    (2, 1, 1.40, 1),
    (2, 4, 1.30, 0),
    -- BEV-003
    (3, 2, 1.05, 1),
    (3, 3, 1.10, 0),
    -- SNK-001
    (4, 2, 0.80, 1),
    (4, 4, 0.75, 0),
    -- SNK-002
    (5, 1, 3.50, 1),
    (5, 2, 3.40, 0),
    (5, 4, 3.20, 0),
    -- SNK-003
    (6, 3, 1.80, 1),
    (6, 4, 1.70, 0),
    -- SNK-004
    (7, 2, 0.95, 1),
    (7, 4, 0.90, 0),
    -- DAI-001
    (8, 1, 1.05, 1),
    (8, 3, 1.00, 0),
    -- DAI-002
    (9, 1, 2.50, 1),
    (9, 2, 2.40, 0),
    -- DAI-003
    (10, 1, 2.20, 1),
    (10, 3, 2.15, 0),
    -- PRD-001
    (11, 1, 0.70, 1),
    (11, 3, 0.68, 0),
    -- PRD-002
    (12, 1, 1.90, 1),
    (12, 2, 1.85, 0),
    -- FRZ-001
    (13, 2, 2.75, 1),
    (13, 4, 2.65, 0),
    -- FRZ-002
    (14, 2, 1.25, 1),
    (14, 3, 1.20, 0),
    -- FRZ-003
    (15, 2, 3.00, 1),
    (15, 4, 2.90, 0);

-- -------------------------------------------------------------
-- Initial stock  (comfortably above reorder levels)
-- -------------------------------------------------------------
INSERT INTO stock(product_id, quantity_on_hand, last_updated) VALUES
    (1,  120, datetime('now')),
    (2,   80, datetime('now')),
    (3,   95, datetime('now')),
    (4,   75, datetime('now')),
    (5,   55, datetime('now')),
    (6,   70, datetime('now')),
    (7,   60, datetime('now')),
    (8,   90, datetime('now')),
    (9,   50, datetime('now')),
    (10,  45, datetime('now')),
    (11,  85, datetime('now')),
    (12,  60, datetime('now')),
    (13,  70, datetime('now')),
    (14,  55, datetime('now')),
    (15,  40, datetime('now'));

-- -------------------------------------------------------------
-- 60 days of historic sales (stock_transaction rows only —
-- we intentionally do NOT adjust stock here so the seeded
-- stock above represents "current" on-hand levels after those
-- sales, which is realistic for a going-concern store).
--
-- We insert roughly 1-4 sale transactions per product per week
-- spread over the last 60 days. The exact dates are synthetic.
-- avg_daily_sales can then be computed from these rows.
-- -------------------------------------------------------------

-- Helper: generate dates going back 1-60 days
-- Products sell at different velocities

-- BEV-001  (fast mover ~8/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(1,'SALE',-55, datetime('now','-60 days')),
(1,'SALE',-48, datetime('now','-55 days')),
(1,'SALE',-60, datetime('now','-50 days')),
(1,'SALE',-52, datetime('now','-45 days')),
(1,'SALE',-58, datetime('now','-40 days')),
(1,'SALE',-50, datetime('now','-35 days')),
(1,'SALE',-62, datetime('now','-30 days')),
(1,'SALE',-55, datetime('now','-25 days')),
(1,'SALE',-48, datetime('now','-20 days')),
(1,'SALE',-53, datetime('now','-15 days')),
(1,'SALE',-57, datetime('now','-10 days')),
(1,'SALE',-45, datetime('now','-5 days'));

-- BEV-002  (~4/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(2,'SALE',-28, datetime('now','-60 days')),
(2,'SALE',-25, datetime('now','-50 days')),
(2,'SALE',-30, datetime('now','-40 days')),
(2,'SALE',-27, datetime('now','-30 days')),
(2,'SALE',-22, datetime('now','-20 days')),
(2,'SALE',-25, datetime('now','-10 days'));

-- BEV-003  (~5/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(3,'SALE',-35, datetime('now','-58 days')),
(3,'SALE',-30, datetime('now','-48 days')),
(3,'SALE',-38, datetime('now','-38 days')),
(3,'SALE',-32, datetime('now','-28 days')),
(3,'SALE',-36, datetime('now','-18 days')),
(3,'SALE',-31, datetime('now','-8 days'));

-- SNK-001  (~3/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(4,'SALE',-20, datetime('now','-57 days')),
(4,'SALE',-22, datetime('now','-47 days')),
(4,'SALE',-18, datetime('now','-37 days')),
(4,'SALE',-21, datetime('now','-27 days')),
(4,'SALE',-19, datetime('now','-17 days')),
(4,'SALE',-20, datetime('now','-7 days'));

-- SNK-002  (~2/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(5,'SALE',-14, datetime('now','-56 days')),
(5,'SALE',-12, datetime('now','-42 days')),
(5,'SALE',-15, datetime('now','-28 days')),
(5,'SALE',-13, datetime('now','-14 days'));

-- SNK-003  (~3/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(6,'SALE',-21, datetime('now','-55 days')),
(6,'SALE',-18, datetime('now','-45 days')),
(6,'SALE',-22, datetime('now','-35 days')),
(6,'SALE',-20, datetime('now','-25 days')),
(6,'SALE',-19, datetime('now','-15 days')),
(6,'SALE',-17, datetime('now','-5 days'));

-- SNK-004  (~2/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(7,'SALE',-13, datetime('now','-54 days')),
(7,'SALE',-12, datetime('now','-40 days')),
(7,'SALE',-14, datetime('now','-26 days')),
(7,'SALE',-11, datetime('now','-12 days'));

-- DAI-001  (~5/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(8,'SALE',-35, datetime('now','-59 days')),
(8,'SALE',-32, datetime('now','-49 days')),
(8,'SALE',-38, datetime('now','-39 days')),
(8,'SALE',-34, datetime('now','-29 days')),
(8,'SALE',-36, datetime('now','-19 days')),
(8,'SALE',-33, datetime('now','-9 days'));

-- DAI-002  (~2/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(9,'SALE',-14, datetime('now','-53 days')),
(9,'SALE',-13, datetime('now','-39 days')),
(9,'SALE',-15, datetime('now','-25 days')),
(9,'SALE',-12, datetime('now','-11 days'));

-- DAI-003  (~2/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(10,'SALE',-13, datetime('now','-52 days')),
(10,'SALE',-12, datetime('now','-38 days')),
(10,'SALE',-14, datetime('now','-24 days')),
(10,'SALE',-11, datetime('now','-10 days'));

-- PRD-001  (~4/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(11,'SALE',-28, datetime('now','-59 days')),
(11,'SALE',-25, datetime('now','-49 days')),
(11,'SALE',-30, datetime('now','-39 days')),
(11,'SALE',-26, datetime('now','-29 days')),
(11,'SALE',-27, datetime('now','-19 days')),
(11,'SALE',-24, datetime('now','-9 days'));

-- PRD-002  (~3/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(12,'SALE',-20, datetime('now','-58 days')),
(12,'SALE',-22, datetime('now','-44 days')),
(12,'SALE',-19, datetime('now','-30 days')),
(12,'SALE',-21, datetime('now','-16 days'));

-- FRZ-001  (~3/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(13,'SALE',-21, datetime('now','-57 days')),
(13,'SALE',-18, datetime('now','-43 days')),
(13,'SALE',-22, datetime('now','-29 days')),
(13,'SALE',-20, datetime('now','-15 days'));

-- FRZ-002  (~2/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(14,'SALE',-13, datetime('now','-56 days')),
(14,'SALE',-12, datetime('now','-42 days')),
(14,'SALE',-15, datetime('now','-28 days')),
(14,'SALE',-11, datetime('now','-14 days'));

-- FRZ-003  (slow mover ~1/day)
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(15,'SALE', -8, datetime('now','-60 days')),
(15,'SALE', -7, datetime('now','-45 days')),
(15,'SALE', -9, datetime('now','-30 days')),
(15,'SALE', -6, datetime('now','-15 days'));
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
