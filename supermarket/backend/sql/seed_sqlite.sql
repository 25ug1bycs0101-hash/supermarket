INSERT INTO category(name) VALUES('Beverages'),('Snacks'),('Dairy'),('Produce'),('Frozen Foods');

INSERT INTO supplier(name,contact_email,contact_phone,lead_time_days,reliability_score) VALUES
('FreshDirect Co.','orders@freshdirect.com','+1-800-111-2222',3,9.2),
('BulkBuy Wholesale','supply@bulkbuy.com','+1-800-333-4444',7,7.5),
('QuickShip Ltd.','fulfil@quickship.com','+1-800-555-6666',2,8.8),
('ValueVend Inc.','purchase@valuevend.com','+1-800-777-8888',10,6.0);

INSERT INTO product(sku,name,category_id,unit_price,reorder_level,reorder_quantity) VALUES
('BEV-001','Mineral Water 1L',1,0.99,30,100),
('BEV-002','Orange Juice 1L',1,2.49,20,60),
('BEV-003','Energy Drink 250ml',1,1.89,25,80),
('SNK-001','Potato Chips 200g',2,1.49,20,60),
('SNK-002','Mixed Nuts 500g',2,5.99,15,40),
('SNK-003','Granola Bar 6-pack',2,3.29,20,50),
('SNK-004','Pretzels 300g',2,1.79,15,45),
('DAI-001','Whole Milk 2L',3,1.89,25,70),
('DAI-002','Cheddar Cheese 500g',3,4.49,15,40),
('DAI-003','Greek Yogurt 500g',3,3.99,15,35),
('PRD-001','Banana Bunch (6)',4,1.29,20,50),
('PRD-002','Apple Bag 1.5kg',4,3.49,15,40),
('FRZ-001','Frozen Pizza 400g',5,4.99,20,50),
('FRZ-002','Frozen Peas 1kg',5,2.29,15,40),
('FRZ-003','Ice Cream Tub 1L',5,5.49,10,30);

INSERT INTO product_supplier(product_id,supplier_id,unit_cost,is_preferred) VALUES
(1,1,0.52,1),(1,2,0.48,0),(1,3,0.55,0),(2,1,1.40,1),(2,4,1.30,0),
(3,2,1.05,1),(3,3,1.10,0),(4,2,0.80,1),(4,4,0.75,0),(5,1,3.50,1),
(5,2,3.40,0),(5,4,3.20,0),(6,3,1.80,1),(6,4,1.70,0),(7,2,0.95,1),
(7,4,0.90,0),(8,1,1.05,1),(8,3,1.00,0),(9,1,2.50,1),(9,2,2.40,0),
(10,1,2.20,1),(10,3,2.15,0),(11,1,0.70,1),(11,3,0.68,0),(12,1,1.90,1),
(12,2,1.85,0),(13,2,2.75,1),(13,4,2.65,0),(14,2,1.25,1),(14,3,1.20,0),
(15,2,3.00,1),(15,4,2.90,0);

INSERT INTO stock(product_id,quantity_on_hand) VALUES
(1,120),(2,80),(3,95),(4,75),(5,55),(6,70),(7,60),(8,90),(9,50),(10,45),
(11,85),(12,60),(13,70),(14,55),(15,40);

INSERT INTO stock_transaction(product_id,txn_type,quantity,created_at) VALUES
(1,'SALE',-55,datetime('now','-60 days')),(1,'SALE',-48,datetime('now','-55 days')),
(1,'SALE',-60,datetime('now','-50 days')),(1,'SALE',-52,datetime('now','-45 days')),
(1,'SALE',-58,datetime('now','-40 days')),(1,'SALE',-50,datetime('now','-35 days')),
(1,'SALE',-62,datetime('now','-30 days')),(1,'SALE',-55,datetime('now','-25 days')),
(1,'SALE',-48,datetime('now','-20 days')),(1,'SALE',-53,datetime('now','-15 days')),
(1,'SALE',-57,datetime('now','-10 days')),(1,'SALE',-45,datetime('now','-5 days')),
(2,'SALE',-28,datetime('now','-60 days')),(2,'SALE',-25,datetime('now','-50 days')),
(2,'SALE',-30,datetime('now','-40 days')),(2,'SALE',-27,datetime('now','-30 days')),
(2,'SALE',-22,datetime('now','-20 days')),(2,'SALE',-25,datetime('now','-10 days')),
(3,'SALE',-35,datetime('now','-58 days')),(3,'SALE',-30,datetime('now','-48 days')),
(3,'SALE',-38,datetime('now','-38 days')),(3,'SALE',-32,datetime('now','-28 days')),
(3,'SALE',-36,datetime('now','-18 days')),(3,'SALE',-31,datetime('now','-8 days')),
(4,'SALE',-20,datetime('now','-57 days')),(4,'SALE',-22,datetime('now','-47 days')),
(4,'SALE',-18,datetime('now','-37 days')),(4,'SALE',-21,datetime('now','-27 days')),
(4,'SALE',-19,datetime('now','-17 days')),(4,'SALE',-20,datetime('now','-7 days')),
(5,'SALE',-14,datetime('now','-56 days')),(5,'SALE',-12,datetime('now','-42 days')),
(5,'SALE',-15,datetime('now','-28 days')),(5,'SALE',-13,datetime('now','-14 days')),
(6,'SALE',-21,datetime('now','-55 days')),(6,'SALE',-18,datetime('now','-45 days')),
(6,'SALE',-22,datetime('now','-35 days')),(6,'SALE',-20,datetime('now','-25 days')),
(6,'SALE',-19,datetime('now','-15 days')),(6,'SALE',-17,datetime('now','-5 days')),
(7,'SALE',-13,datetime('now','-54 days')),(7,'SALE',-12,datetime('now','-40 days')),
(7,'SALE',-14,datetime('now','-26 days')),(7,'SALE',-11,datetime('now','-12 days')),
(8,'SALE',-35,datetime('now','-59 days')),(8,'SALE',-32,datetime('now','-49 days')),
(8,'SALE',-38,datetime('now','-39 days')),(8,'SALE',-34,datetime('now','-29 days')),
(8,'SALE',-36,datetime('now','-19 days')),(8,'SALE',-33,datetime('now','-9 days')),
(9,'SALE',-14,datetime('now','-53 days')),(9,'SALE',-13,datetime('now','-39 days')),
(9,'SALE',-15,datetime('now','-25 days')),(9,'SALE',-12,datetime('now','-11 days')),
(10,'SALE',-13,datetime('now','-52 days')),(10,'SALE',-12,datetime('now','-38 days')),
(10,'SALE',-14,datetime('now','-24 days')),(10,'SALE',-11,datetime('now','-10 days')),
(11,'SALE',-28,datetime('now','-59 days')),(11,'SALE',-25,datetime('now','-49 days')),
(11,'SALE',-30,datetime('now','-39 days')),(11,'SALE',-26,datetime('now','-29 days')),
(11,'SALE',-27,datetime('now','-19 days')),(11,'SALE',-24,datetime('now','-9 days')),
(12,'SALE',-20,datetime('now','-58 days')),(12,'SALE',-22,datetime('now','-44 days')),
(12,'SALE',-19,datetime('now','-30 days')),(12,'SALE',-21,datetime('now','-16 days')),
(13,'SALE',-21,datetime('now','-57 days')),(13,'SALE',-18,datetime('now','-43 days')),
(13,'SALE',-22,datetime('now','-29 days')),(13,'SALE',-20,datetime('now','-15 days')),
(14,'SALE',-13,datetime('now','-56 days')),(14,'SALE',-12,datetime('now','-42 days')),
(14,'SALE',-15,datetime('now','-28 days')),(14,'SALE',-11,datetime('now','-14 days')),
(15,'SALE',-8,datetime('now','-60 days')),(15,'SALE',-7,datetime('now','-45 days')),
(15,'SALE',-9,datetime('now','-30 days')),(15,'SALE',-6,datetime('now','-15 days'));
