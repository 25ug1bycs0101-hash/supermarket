# Automated Inventory Reorder System

A warehouse/store system that watches stock levels and automatically raises purchase orders to the right supplier, in the right quantity, when an item runs low. Includes session-based authentication with role selection (`USER` / `ADMIN`), role-based access control, user management, product delete/deactivate, and audit logging.

**Stack:** Python 3.11+ · FastAPI · SQLite (`sqlite3`) · Jinja2

---

## Running the App Locally (Python Backend Required)

> **Important:** This is a dynamic **FastAPI + Jinja2 + SQLite** application — **the Python backend must be running** for the UI, CSS (`/static/style.css`), login, database queries, and API routes to work. Static hosting such as **GitHub Pages** cannot execute Python/FastAPI or SQLite, so opening the repository on GitHub or viewing `frontend/templates/*.html` directly as static files will show unstyled/unrendered templates.

### Step-by-Step Local Setup

```bash
# 1. Clone the repository and enter the project folder
git clone https://github.com/25ug1bycs0101-hash/supermarket.git
cd supermarket

# 2. (Optional) Create & activate a virtual environment
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. (Optional) Configure Admin Secret Code in .env (default is ADMIN123)
copy .env.example .env   # or: cp .env.example .env

# 5. Create inventory.db (schema, triggers, views) and load seed data
python init_db.py --seed

# 6. Start the FastAPI backend server
python -m uvicorn app.main:app --reload
```

If hosting behind a reverse proxy under a subfolder (e.g. `https://example.com/supermarket/`), all HTML links, CSS paths (`static/style.css`), redirects, and API calls use relative `base_prefix` URLs and work both at `http://localhost:8000` and under a subfolder (e.g. `uvicorn app.main:app --root-path /supermarket`).

Open **http://localhost:8000** → Home Page (with **Login** and **Sign Up** buttons)  
Open **http://localhost:8000/login** → Sign In Page (with **User** / **Admin** role selector)  
Open **http://localhost:8000/signup** → Self-Registration Page (create a **User** account or an **Admin** account with the Admin Secret Code)  
Open **http://localhost:8000/docs** → Auto-generated API docs

### Self-Registration (Sign Up) & Role Selection
1. Click **Sign Up** on the Home page or **New user? Sign Up** on the Login page (or visit `/signup`).
2. Select **User** or **Admin** above the form fields (default: **User**):
   - **User:** Creates a standard `USER` account and logs `USER_SIGNUP` in `audit_log`.
   - **Admin:** Reveals the **Admin Secret Code** field and creates an `ADMIN` account only if the code matches `ADMIN_SECRET_CODE` configured in `.env` (default demo value: `ADMIN123`, configurable in `.env` or `app/config.py`). Failed code attempts are blocked with `"Invalid admin code"` and logged as `FAILED_ADMIN_SIGNUP`.
3. On `/login`, choose the matching **User** or **Admin** role along with username and password (both password and selected role must match the account).

### Default Login Credentials

| Username | Password | Role | Login Role Selector | Access |
|---|---|---|---|---|
| `admin` | `admin123` | `ADMIN` | **Admin** | Full access (Users, Products CRUD, Delete Products, Sales, POs, Reports) |
| `manager1` | `manager123` | `ADMIN` | **Admin** | Full access (Users, Products CRUD, Delete Products, Sales, POs, Reports) |
| `cashier1` | `cashier123` | `USER` | **User** | Dashboard, Sales, View Products, Update Stock, View POs & Reports |

Passwords are stored as salted PBKDF2-SHA256 hashes in the `users` table (`hashlib.pbkdf2_hmac`)—never in plain text.

### Upgrading an existing database (without losing data)

```bash
python init_db.py --migrate
```

Or rebuild from scratch:

```bash
python init_db.py --fresh --seed
```

**Admin Secret Code location:** Set `ADMIN_SECRET_CODE` inside `.env` at the project root (default: `ADMIN123`; fallback config in `app/config.py`). Change `ADMIN_SECRET_CODE` in `.env` before deploying.

---

## Project Structure

```text
.
├── sql/
│   ├── schema.sql                  ← 10 SQLite tables (including users)
│   ├── migration_auth_products.sql ← Safe SQL migration for users, supplier_id, changed_by
│   ├── migration_signup.sql        ← Safe SQL migration adding USER_SIGNUP to audit_log CHECK
│   ├── migration_delete_products.sql ← Safe SQL migration adding PRODUCT_DELETED/DEACTIVATED actions
│   ├── migration_role_selection.sql  ← Safe SQL migration renaming STAFF -> USER & adding ADMIN_SIGNUP audit
│   ├── triggers.sql                ← Audit triggers + negative-stock guard (RAISE ABORT)
│   ├── views.sql                   ← 4 simple SQL reporting views
│   ├── seed.sql                    ← Sample categories, products, suppliers, sales, users
│   └── queries.sql                 ← Numbered viva cheat sheet with 1-line explanations
├── app/
│   ├── main.py                     ← FastAPI app, protected UI pages, and auth redirect handler
│   ├── auth.py                     ← PBKDF2 password hashing, signed cookies, RBAC dependencies
│   ├── config.py                   ← Reads ADMIN_SECRET_CODE from .env / environment (default ADMIN123)
│   ├── templating.py               ← Shared Jinja2 templates + subfolder-safe base_prefix helper
│   ├── db.py                       ← sqlite3 connection helper (PRAGMA foreign_keys = ON, Row)
│   ├── services/
│   │   └── inventory.py            ← Reorder engine + product CRUD + audit tagging
│   └── routes/
│       ├── auth.py                 ← GET/POST /login, /signup, /logout (role selector + admin code)
│       ├── users.py                ← ADMIN-only GET/POST/PUT/DELETE /users
│       ├── products.py             ← Product CRUD, deactivate, stock update, search/filter
│       ├── sales.py                ← POST /sales
│       ├── orders.py               ← GET/PATCH /purchase-orders
│       └── reports.py              ← GET /reports/*, /audit-log
├── frontend/
│   ├── templates/                  ← home, login, signup, dashboard, products, delete_products, orders, reports, users
│   └── static/
│       └── style.css               ← Dark-mode UI stylesheet
├── tests/
│   ├── test_reorder.py             ← 5 core reorder & trigger tests
│   ├── test_auth_and_products.py   ← Auth, RBAC, user management & product CRUD tests
│   ├── test_signup.py              ← Role selector login/signup, admin secret code, audit & RBAC tests
│   ├── test_delete_products.py     ← Admin Delete Products tab, PO block, deactivate & audit tests
│   └── test_subfolder_paths.py     ← Subfolder-safe relative CSS/link/redirect verification tests
├── init_db.py                      ← Create, migrate, and seed inventory.db
├── requirements.txt
└── README.md
```

---

## Database Tables

| Table | Purpose |
|---|---|
| `users` | Login accounts (`id`, `username`, `password_hash`, `role`, `created_at`) |
| `category` | Product categories (`Beverages`, `Snacks`, …) |
| `product` | Catalogue: SKU, name, `unit_price`, reorder thresholds, primary `supplier_id` FK |
| `supplier` | Vendor details, lead time, reliability score |
| `product_supplier` | Many-to-many: which supplier sells which product at what cost |
| `stock` | Current on-hand quantity per product (one row, updated in place) |
| `stock_transaction` | Ledger: `SALE`, `RETURN`, `DELIVERY`, `ADJUSTMENT` |
| `purchase_order` | PO header: supplier, status, dates |
| `po_item` | PO line items: product, qty, unit cost |
| `audit_log` | Trigger-driven change history (`changed_by`, `old_value`, `new_value`, `changed_at`) |

---

## Role-Based Access & API Reference

| Method | Endpoint | Allowed Roles | Description |
|---|---|---|---|
| GET | `/` | Public | Home page (redirects to `/dashboard` if signed in) |
| GET/POST | `/login`, `/logout` | Public | Sign-in form (`User` / `Admin` role verification) and session cookie management |
| GET/POST | `/signup` | Public | Self-registration page (`USER` normal signup or `ADMIN` with `ADMIN_SECRET_CODE`; rate-limited to 5 attempts per 10 min per IP) |
| GET | `/ui/users` | `ADMIN` | User Management page |
| GET/POST/PUT/DELETE | `/users` | `ADMIN` | List, create, edit, delete users (blocks self-delete) |
| GET | `/products`, `/stock` | `ADMIN`, `USER` | List products (supports `?search=` and `?category_id=`) |
| POST | `/products` | `ADMIN` | Create product + opening stock + supplier link |
| PUT | `/products/{id}` | `ADMIN` | Edit product fields and stock + auto-reorder check |
| PATCH | `/products/{id}/stock` | `ADMIN`, `USER` | Update stock quantity only + auto-reorder check |
| GET | `/ui/products/delete` | `ADMIN` | Delete Products management page (supports single/bulk delete and safe deactivation when PO history exists) |
| PATCH/POST | `/products/{id}/deactivate` | `ADMIN` | Deactivate a product (`is_active = 0`) preserving purchase orders & reports |
| DELETE | `/products/{id}` | `ADMIN` | Delete product (blocked if referenced in POs, offers deactivation) |
| POST | `/sales` | `ADMIN`, `USER` | Record sale → 5-step reorder flow |
| GET/PATCH | `/purchase-orders` | `ADMIN`, `USER` | View/advance purchase orders |
| GET | `/reports/*`, `/audit-log` | `ADMIN`, `USER` | Reporting views and trigger audit log |

---

## Running Tests

```bash
python -m pytest tests/ -v
```
