-- =============================================================
-- Automated Inventory Reorder System — Seed Data (MySQL 8+)
-- =============================================================
-- Changes from SQLite version:
--   • PRAGMA removed
--   • datetime('now', '-N days') → NOW() - INTERVAL N DAY
-- =============================================================

-- Categories
INSERT INTO category(name) VALUES
    ('Beverages'),
    ('Snacks'),
    ('Dairy'),
    ('Produce'),
    ('Frozen Foods');

-- Suppliers
INSERT INTO supplier(name, contact_email, contact_phone, lead_time_days, reliability_score) VALUES
    ('FreshDirect Co.',    'orders@freshdirect.com',   '+1-800-111-2222',  3, 9.2),
    ('BulkBuy Wholesale',  'supply@bulkbuy.com',       '+1-800-333-4444',  7, 7.5),
    ('QuickShip Ltd.',     'fulfil@quickship.com',     '+1-800-555-6666',  2, 8.8),
    ('ValueVend Inc.',     'purchase@valuevend.com',   '+1-800-777-8888', 10, 6.0);

-- Products (reorder_level/reorder_quantity as per original)
INSERT INTO product(sku, name, category_id, unit_price, reorder_level, reorder_quantity) VALUES
    ('BEV-001', 'Mineral Water 1L',      1,  0.99, 30, 100),
    ('BEV-002', 'Orange Juice 1L',       1,  2.49, 20,  60),
    ('BEV-003', 'Energy Drink 250ml',    1,  1.89, 25,  80),
    ('SNK-001', 'Potato Chips 200g',     2,  1.49, 20,  60),
    ('SNK-002', 'Mixed Nuts 500g',       2,  5.99, 15,  40),
    ('SNK-003', 'Granola Bar 6-pack',    2,  3.29, 20,  50),
    ('SNK-004', 'Pretzels 300g',         2,  1.79, 15,  45),
    ('DAI-001', 'Whole Milk 2L',         3,  1.89, 25,  70),
    ('DAI-002', 'Cheddar Cheese 500g',   3,  4.49, 15,  40),
    ('DAI-003', 'Greek Yogurt 500g',     3,  3.99, 15,  35),
    ('PRD-001', 'Banana Bunch (6)',      4,  1.29, 20,  50),
    ('PRD-002', 'Apple Bag 1.5kg',       4,  3.49, 15,  40),
    ('FRZ-001', 'Frozen Pizza 400g',     5,  4.99, 20,  50),
    ('FRZ-002', 'Frozen Peas 1kg',       5,  2.29, 15,  40),
    ('FRZ-003', 'Ice Cream Tub 1L',      5,  5.49, 10,  30);

-- product_supplier (each product has 1-3 suppliers)
INSERT INTO product_supplier(product_id, supplier_id, unit_cost, is_preferred) VALUES
    (1, 1, 0.52, 1), (1, 2, 0.48, 0), (1, 3, 0.55, 0),
    (2, 1, 1.40, 1), (2, 4, 1.30, 0),
    (3, 2, 1.05, 1), (3, 3, 1.10, 0),
    (4, 2, 0.80, 1), (4, 4, 0.75, 0),
    (5, 1, 3.50, 1), (5, 2, 3.40, 0), (5, 4, 3.20, 0),
    (6, 3, 1.80, 1), (6, 4, 1.70, 0),
    (7, 2, 0.95, 1), (7, 4, 0.90, 0),
    (8, 1, 1.05, 1), (8, 3, 1.00, 0),
    (9, 1, 2.50, 1), (9, 2, 2.40, 0),
    (10, 1, 2.20, 1), (10, 3, 2.15, 0),
    (11, 1, 0.70, 1), (11, 3, 0.68, 0),
    (12, 1, 1.90, 1), (12, 2, 1.85, 0),
    (13, 2, 2.75, 1), (13, 4, 2.65, 0),
    (14, 2, 1.25, 1), (14, 3, 1.20, 0),
    (15, 2, 3.00, 1), (15, 4, 2.90, 0);

-- Initial stock (comfortably above reorder levels)
INSERT INTO stock(product_id, quantity_on_hand) VALUES
    (1, 120), (2,  80), (3,  95), (4,  75), (5,  55),
    (6,  70), (7,  60), (8,  90), (9,  50), (10, 45),
    (11, 85), (12, 60), (13, 70), (14, 55), (15, 40);

-- 60 days of historic sales
-- SQLite: datetime('now', '-N days')  →  MySQL: NOW() - INTERVAL N DAY
INSERT INTO stock_transaction(product_id, txn_type, quantity, created_at) VALUES
(1,'SALE',-55, NOW() - INTERVAL 60 DAY),
(1,'SALE',-48, NOW() - INTERVAL 55 DAY),
(1,'SALE',-60, NOW() - INTERVAL 50 DAY),
(1,'SALE',-52, NOW() - INTERVAL 45 DAY),
(1,'SALE',-58, NOW() - INTERVAL 40 DAY),
(1,'SALE',-50, NOW() - INTERVAL 35 DAY),
(1,'SALE',-62, NOW() - INTERVAL 30 DAY),
(1,'SALE',-55, NOW() - INTERVAL 25 DAY),
(1,'SALE',-48, NOW() - INTERVAL 20 DAY),
(1,'SALE',-53, NOW() - INTERVAL 15 DAY),
(1,'SALE',-57, NOW() - INTERVAL 10 DAY),
(1,'SALE',-45, NOW() - INTERVAL  5 DAY),
(2,'SALE',-28, NOW() - INTERVAL 60 DAY),
(2,'SALE',-25, NOW() - INTERVAL 50 DAY),
(2,'SALE',-30, NOW() - INTERVAL 40 DAY),
(2,'SALE',-27, NOW() - INTERVAL 30 DAY),
(2,'SALE',-22, NOW() - INTERVAL 20 DAY),
(2,'SALE',-25, NOW() - INTERVAL 10 DAY),
(3,'SALE',-35, NOW() - INTERVAL 58 DAY),
(3,'SALE',-30, NOW() - INTERVAL 48 DAY),
(3,'SALE',-38, NOW() - INTERVAL 38 DAY),
(3,'SALE',-32, NOW() - INTERVAL 28 DAY),
(3,'SALE',-36, NOW() - INTERVAL 18 DAY),
(3,'SALE',-31, NOW() - INTERVAL  8 DAY),
(4,'SALE',-20, NOW() - INTERVAL 57 DAY),
(4,'SALE',-22, NOW() - INTERVAL 47 DAY),
(4,'SALE',-18, NOW() - INTERVAL 37 DAY),
(4,'SALE',-21, NOW() - INTERVAL 27 DAY),
(4,'SALE',-19, NOW() - INTERVAL 17 DAY),
(4,'SALE',-20, NOW() - INTERVAL  7 DAY),
(5,'SALE',-14, NOW() - INTERVAL 56 DAY),
(5,'SALE',-12, NOW() - INTERVAL 42 DAY),
(5,'SALE',-15, NOW() - INTERVAL 28 DAY),
(5,'SALE',-13, NOW() - INTERVAL 14 DAY),
(6,'SALE',-21, NOW() - INTERVAL 55 DAY),
(6,'SALE',-18, NOW() - INTERVAL 45 DAY),
(6,'SALE',-22, NOW() - INTERVAL 35 DAY),
(6,'SALE',-20, NOW() - INTERVAL 25 DAY),
(6,'SALE',-19, NOW() - INTERVAL 15 DAY),
(6,'SALE',-17, NOW() - INTERVAL  5 DAY),
(7,'SALE',-13, NOW() - INTERVAL 54 DAY),
(7,'SALE',-12, NOW() - INTERVAL 40 DAY),
(7,'SALE',-14, NOW() - INTERVAL 26 DAY),
(7,'SALE',-11, NOW() - INTERVAL 12 DAY),
(8,'SALE',-35, NOW() - INTERVAL 59 DAY),
(8,'SALE',-32, NOW() - INTERVAL 49 DAY),
(8,'SALE',-38, NOW() - INTERVAL 39 DAY),
(8,'SALE',-34, NOW() - INTERVAL 29 DAY),
(8,'SALE',-36, NOW() - INTERVAL 19 DAY),
(8,'SALE',-33, NOW() - INTERVAL  9 DAY),
(9,'SALE',-14, NOW() - INTERVAL 53 DAY),
(9,'SALE',-13, NOW() - INTERVAL 39 DAY),
(9,'SALE',-15, NOW() - INTERVAL 25 DAY),
(9,'SALE',-12, NOW() - INTERVAL 11 DAY),
(10,'SALE',-13, NOW() - INTERVAL 52 DAY),
(10,'SALE',-12, NOW() - INTERVAL 38 DAY),
(10,'SALE',-14, NOW() - INTERVAL 24 DAY),
(10,'SALE',-11, NOW() - INTERVAL 10 DAY),
(11,'SALE',-28, NOW() - INTERVAL 59 DAY),
(11,'SALE',-25, NOW() - INTERVAL 49 DAY),
(11,'SALE',-30, NOW() - INTERVAL 39 DAY),
(11,'SALE',-26, NOW() - INTERVAL 29 DAY),
(11,'SALE',-27, NOW() - INTERVAL 19 DAY),
(11,'SALE',-24, NOW() - INTERVAL  9 DAY),
(12,'SALE',-20, NOW() - INTERVAL 58 DAY),
(12,'SALE',-22, NOW() - INTERVAL 44 DAY),
(12,'SALE',-19, NOW() - INTERVAL 30 DAY),
(12,'SALE',-21, NOW() - INTERVAL 16 DAY),
(13,'SALE',-21, NOW() - INTERVAL 57 DAY),
(13,'SALE',-18, NOW() - INTERVAL 43 DAY),
(13,'SALE',-22, NOW() - INTERVAL 29 DAY),
(13,'SALE',-20, NOW() - INTERVAL 15 DAY),
(14,'SALE',-13, NOW() - INTERVAL 56 DAY),
(14,'SALE',-12, NOW() - INTERVAL 42 DAY),
(14,'SALE',-15, NOW() - INTERVAL 28 DAY),
(14,'SALE',-11, NOW() - INTERVAL 14 DAY),
(15,'SALE', -8, NOW() - INTERVAL 60 DAY),
(15,'SALE', -7, NOW() - INTERVAL 45 DAY),
(15,'SALE', -9, NOW() - INTERVAL 30 DAY),
(15,'SALE', -6, NOW() - INTERVAL 15 DAY);
