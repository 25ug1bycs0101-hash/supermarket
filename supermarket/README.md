<<<<<<< HEAD
# Automated Inventory Reorder System (DBMS Project)

A supermarket inventory management and automated purchase-order system built with **Python 3.11+**, **FastAPI**, **Jinja2**, and **SQLite** (using Python's built-in `sqlite3` module—no external database server or `.env` database configuration required).
=======
# Automated Inventory Reorder System

A warehouse/store system that watches stock levels and automatically raises purchase orders to the right supplier, in the right quantity, when an item runs low.

**Stack:** Python 3.11 · FastAPI · MySQL · Jinja2
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70

---

## Quick Start

```bash
<<<<<<< HEAD
pip install -r requirements.txt
python init_db.py --seed
uvicorn app.main:app --reload
```

Open the web dashboard at `http://127.0.0.1:8000` (interactive API docs at `http://127.0.0.1:8000/docs`).

To delete `inventory.db` and rebuild everything from scratch with fresh sample data:

```bash
python init_db.py --fresh --seed
```

=======
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure MySQL connection settings in .env (DB_HOST, DB_PORT, DB_USER,
#    DB_PASSWORD, DB_NAME), then create the database and load seed data
python init_db_mysql.py --seed

# 3. Run the app
uvicorn app.main:app --reload
```

Open **http://localhost:8000** → Dashboard (UI)  
Open **http://localhost:8000/docs** → Auto-generated API docs

### Resetting the database

```bash
python init_db_mysql.py --fresh --seed
```

`--fresh` drops the database named by `DB_NAME` before rebuilding it.

>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
---

## Project Structure

<<<<<<< HEAD
```text
.
├── app/
│   ├── db.py                  # SQLite connection helper (PRAGMA foreign_keys = ON, sqlite3.Row)
│   ├── main.py                # FastAPI entry point & static file mount
│   ├── schemas.py             # Pydantic request models
│   ├── routers/
│   │   ├── api.py             # JSON REST API endpoints (/sales, /api/*)
│   │   └── pages.py           # Jinja2 UI routes (/, /products, /suppliers, /purchase-orders, /reports)
│   └── services/
│       └── inventory.py       # Atomic 5-step sale + reorder logic & reporting queries
├── frontend/
│   ├── static/style.css       # Clean dashboard stylesheet
│   └── templates/             # Jinja2 HTML pages (base, dashboard, products, suppliers, purchase_orders, reports)
├── sql/
│   ├── schema.sql             # 9 relational tables with FOREIGN KEY and CHECK constraints
│   ├── triggers.sql           # Audit logging triggers + negative-stock guard trigger
│   ├── views.sql              # 4 reporting views (low stock, movers, suppliers, monthly summary)
│   ├── seed.sql               # Sample supermarket categories, products, suppliers, stock, and sales history
│   └── queries.sql            # Numbered SQL cheat sheet with 1-line explanations for DBMS viva
├── tests/
│   └── test_reorder.py        # 5 pytest integration tests using a temporary SQLite DB
├── init_db.py                 # Creates inventory.db from sql/ files (--seed, --fresh)
└── requirements.txt
=======
```
.
├── sql/
│   ├── schema_mysql.sql      ← MySQL tables, constraints, and indexes
│   ├── triggers_mysql.sql    ← audit triggers + stock-negative guard
│   ├── views_mysql.sql       ← reporting views
│   └── seed_mysql.sql        ← sample categories, products, suppliers, and sales
├── app/
│   ├── main.py         ← FastAPI app, API routes, and frontend serving
│   ├── db.py           ← PyMySQL connection factory
│   ├── services/
│   │   └── inventory.py ← all business logic (record_sale, check_and_reorder, …)
│   ├── routes/
│   │   ├── products.py  ← GET/POST /products, GET /stock
│   │   ├── sales.py     ← POST /sales
│   │   ├── orders.py    ← GET/PATCH /purchase-orders
│   │   └── reports.py   ← GET /reports/*, /audit-log
├── frontend/
│   ├── templates/       ← Jinja2 UI pages served by FastAPI
│   └── static/
│       └── style.css    ← UI stylesheet served at /static/style.css
├── tests/
│   └── test_reorder.py  ← 5 pytest test cases
├── init_db_mysql.py   ← create and initialise the configured MySQL database
├── requirements.txt
└── README.md
```

The UI and API run on the same FastAPI server: browser requests such as `/sales`,
`/products`, and `/purchase-orders/{id}/status` are handled by the API routers.

---

## Database Tables

| Table | Purpose |
|---|---|
| `category` | Product categories (Beverages, Snacks, …) |
| `product` | Catalogue: SKU, price, reorder thresholds |
| `supplier` | Vendor details, lead time, reliability score |
| `product_supplier` | Many-to-many: which supplier sells which product at what cost |
| `stock` | Current on-hand quantity per product (one row, updated in place) |
| `stock_transaction` | Immutable ledger: SALE, RETURN, DELIVERY, ADJUSTMENT |
| `purchase_order` | PO header: supplier, status, dates |
| `po_item` | PO line items: product, qty, unit cost |
| `audit_log` | Trigger-driven change history for product, stock, purchase_order |

MySQL enforces the declared foreign-key constraints.

---

## 5-Step Reorder Flow

```
1. POST /sales  {product_id, qty}
        │
        ▼
2. stock.quantity_on_hand  −= qty
   (rejected if qty > on_hand)
        │
        ▼
3. Check: quantity_on_hand <= product.reorder_level ?
        │  No → done
        │  Yes ↓
4. Duplicate guard: open PO (PENDING/SENT) already exists?
        │  Yes → skip (no double-order)
        │  No  ↓
5. Select supplier  (CHEAPEST | FASTEST | MOST_RELIABLE)
   Calculate qty: CEIL(avg_daily_30d × lead_days) + safety_buffer − on_hand
   Create purchase_order + po_item  (status = PENDING)
   Log simulated email to supplier
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
```

---

<<<<<<< HEAD
## Database Design (SQLite)

### 9 Tables (`sql/schema.sql`)
1. `category` — product categories
2. `product` — SKU, name, `unit_price`, `reorder_level`, `reorder_quantity`
3. `supplier` — vendor contact details and `reliability_score`
4. `product_supplier` — supplier pricing (`unit_cost`) and delivery `lead_time_days` per product
5. `stock` — current `quantity_on_hand` (`CHECK (quantity_on_hand >= 0)`)
6. `stock_transaction` — `SALE`, `RESTOCK`, and `ADJUSTMENT` ledger
7. `purchase_order` — order header (`PENDING`, `SENT`, `RECEIVED`, `CANCELLED`), strategy, and simulated email log
8. `po_item` — line items belonging to each purchase order
9. `audit_log` — change history written automatically by SQLite triggers

### Triggers (`sql/triggers.sql`)
- `trg_stock_no_negative_insert` / `trg_stock_no_negative_update` — uses `RAISE(ABORT, 'Stock cannot go negative')`
- `trg_product_after_*`, `trg_stock_after_*`, `trg_po_after_*` — logs inserts, updates, and deletes into `audit_log` with `datetime('now')`

### Reporting Views (`sql/views.sql`)
- `v_low_stock` — active products at or below `reorder_level`
- `v_product_movement` — 30-day sales totals classifying `FAST`, `MODERATE`, and `SLOW` movers
- `v_supplier_performance` — total orders, received/open/cancelled counts, and spend per supplier
- `v_monthly_summary` — monthly sales volume, estimated revenue, and restock units

---

## 5-Step Automated Reorder Flow

1. **Receive sale**: `POST /sales` accepts `{ "product_id": 1, "qty": 6, "strategy": "CHEAPEST" }`.
2. **Deduct stock safely**: Runs `UPDATE stock SET quantity_on_hand = quantity_on_hand - ? WHERE product_id = ? AND quantity_on_hand >= ?` inside a single SQLite transaction; rejects oversells if `rowcount == 0` and rolls back on any error.
3. **Check threshold**: Tests whether `quantity_on_hand <= reorder_level`.
4. **Duplicate guard**: Skips PO creation if an open PO (`PENDING` or `SENT`) already exists for that product.
5. **Create PO & simulated email**: Picks the supplier using `CHEAPEST` (default), `FASTEST`, or `MOST_RELIABLE`, computes order quantity in Python (`app/services/inventory.py`), inserts `purchase_order` (`PENDING`) + `po_item`, and logs a simulated email.

### Order Quantity Formula
```python
order_qty = math.ceil(avg_daily_30d * lead_time_days) + math.ceil(avg_daily_30d * 7) - quantity_on_hand
```
- Falls back to `product.reorder_quantity` when there is no 30-day sales history.
- Clamped to a minimum of `1`.
=======
## ER Diagram

```mermaid
erDiagram
    category {
        int category_id PK
        text name
    }
    product {
        int product_id PK
        text sku
        text name
        int category_id FK
        real unit_price
        int reorder_level
        int reorder_quantity
        int is_active
    }
    supplier {
        int supplier_id PK
        text name
        text contact_email
        text contact_phone
        int lead_time_days
        real reliability_score
    }
    product_supplier {
        int product_id FK
        int supplier_id FK
        real unit_cost
        int is_preferred
    }
    stock {
        int product_id PK_FK
        int quantity_on_hand
        text last_updated
    }
    stock_transaction {
        int txn_id PK
        int product_id FK
        text txn_type
        int quantity
        int reference_id
        text created_at
    }
    purchase_order {
        int po_id PK
        int supplier_id FK
        text status
        text created_at
        text expected_date
        text received_at
        int is_auto_generated
    }
    po_item {
        int po_item_id PK
        int po_id FK
        int product_id FK
        int quantity
        real unit_cost
    }
    audit_log {
        int log_id PK
        text table_name
        int record_id
        text action
        text old_value
        text new_value
        text changed_at
    }

    category        ||--o{ product         : "has"
    product         ||--o{ product_supplier : "sold via"
    supplier        ||--o{ product_supplier : "supplies"
    product         ||--||  stock           : "tracked in"
    product         ||--o{ stock_transaction: "logged in"
    supplier        ||--o{ purchase_order   : "fulfils"
    purchase_order  ||--o{ po_item          : "contains"
    product         ||--o{ po_item          : "ordered in"
```

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/products` | List all active products with stock |
| POST | `/products` | Create a new product |
| GET | `/stock` | Stock levels for all products |
| POST | `/sales` | Record a sale → triggers reorder flow |
| GET | `/purchase-orders` | List all POs (filter by `?status=PENDING`) |
| GET | `/purchase-orders/{id}` | Single PO with line items |
| PATCH | `/purchase-orders/{id}/status` | Advance PO status |
| GET | `/reports/low-stock` | Products at/below reorder level |
| GET | `/reports/fast-slow` | Units sold last 30 days, ranked |
| GET | `/reports/supplier-performance` | PO stats per supplier |
| GET | `/reports/monthly-summary` | PO value/count per month |
| GET | `/audit-log` | Change history (filter by `?table_name=`) |

Full interactive docs at **http://localhost:8000/docs**.

---

## Supplier Selection Strategies

Pass `strategy` in the POST /sales body:

| Strategy | Rule |
|---|---|
| `CHEAPEST` (default) | Lowest `unit_cost` in `product_supplier` |
| `FASTEST` | Lowest `lead_time_days` in `supplier` |
| `MOST_RELIABLE` | Highest `reliability_score` in `supplier` |

---

## Smart Order Quantity

```
order_qty = CEIL(avg_daily_30d × lead_time_days)
            + CEIL(avg_daily_30d × 7)   # one-week safety buffer
            − quantity_on_hand

Fallback (no history): product.reorder_quantity
Minimum: 1 unit
```
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70

---

## Running Tests

```bash
python -m pytest tests/ -v
```

<<<<<<< HEAD
All 5 tests run against an isolated temporary SQLite database and cover:
1. One PO created when a sale crosses `reorder_level`
2. No duplicate PO while an open PO exists
3. Receiving a PO updates status to `RECEIVED` and restores stock
4. Triggers populate `audit_log` and block negative stock
5. Overselling returns HTTP `400` and leaves stock unchanged
=======
Expected output:
```
tests/test_reorder.py::test_a_sale_creates_exactly_one_po      PASSED
tests/test_reorder.py::test_b_no_duplicate_po_on_second_sale   PASSED
tests/test_reorder.py::test_c_receiving_po_restores_stock      PASSED
tests/test_reorder.py::test_d_audit_log_populated              PASSED
tests/test_reorder.py::test_e_sale_exceeding_stock_is_rejected PASSED
```

---

## Out of Scope

Authentication, multi-warehouse, payments, email sending (logged only), Docker.
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
