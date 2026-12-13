"""
app/main.py — FastAPI application entry point (SQLite + Jinja2 + Auth).

Run:
    uvicorn app.main:app --reload
"""

import logging
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.auth import (
    LoginRequiredRedirect,
    get_optional_user,
    require_admin,
    require_user,
)
from app.db import get_db
from app.routes import auth, orders, products, reports, sales, users

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)

app = FastAPI(
    title="Automated Inventory Reorder System",
    description="Watches stock levels and auto-raises purchase orders.",
    version="2.0.0",
)

BASE_DIR = Path(__file__).parent
FRONTEND_DIR = BASE_DIR.parent / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")
templates = Jinja2Templates(directory=FRONTEND_DIR / "templates")


@app.exception_handler(LoginRequiredRedirect)
def redirect_to_login(request: Request, exc: LoginRequiredRedirect):
    """Redirect unauthenticated browser requests to the login page."""
    return RedirectResponse(url="/login", status_code=303)


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(products.router)
app.include_router(sales.router)
app.include_router(orders.router)
app.include_router(reports.router)


@app.get("/", response_class=HTMLResponse)
def root(request: Request):
    """Home page: redirect to /dashboard when signed in, else show Login entry page."""
    current_user = get_optional_user(request)
    if current_user is not None:
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"current_user": None},
        media_type="text/html; charset=utf-8",
    )


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, current_user: dict = Depends(require_user)):
    """Render main dashboard with low-stock alerts, open POs, and quick-sale widget."""
    with get_db() as conn:
        low_stock = conn.execute(
            """
            -- Fetch top 20 low-stock products from v_low_stock view
            SELECT * FROM v_low_stock LIMIT 20;
            """
        ).fetchall()

        open_pos = conn.execute(
            """
            -- Fetch recent open purchase orders (PENDING or SENT) with line counts and totals
            SELECT
                po.po_id,
                po.status,
                po.created_at,
                po.expected_date,
                po.is_auto_generated,
                su.name AS supplier_name,
                COUNT(pi.po_item_id) AS lines,
                ROUND(COALESCE(SUM(pi.quantity * pi.unit_cost), 0), 2) AS total_cost
            FROM purchase_order po
            INNER JOIN supplier su ON su.supplier_id = po.supplier_id
            LEFT JOIN po_item pi   ON pi.po_id = po.po_id
            WHERE po.status IN ('PENDING', 'SENT')
            GROUP BY
                po.po_id, po.status, po.created_at, po.expected_date,
                po.is_auto_generated, su.name
            ORDER BY po.created_at DESC, po.po_id DESC
            LIMIT 10;
            """
        ).fetchall()

        products_list = conn.execute(
            """
            -- Fetch active products for the sale simulation dropdown
            SELECT p.product_id, p.sku, p.name
            FROM product p
            WHERE p.is_active = 1
            ORDER BY p.name ASC;
            """
        ).fetchall()

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "current_user": current_user,
            "low_stock": [dict(r) for r in low_stock],
            "open_pos": [dict(r) for r in open_pos],
            "products": [dict(r) for r in products_list],
        },
        media_type="text/html; charset=utf-8",
    )


@app.get("/ui/products", response_class=HTMLResponse)
def ui_products(request: Request, current_user: dict = Depends(require_user)):
    """Render product catalog, search/category filter, and role-aware management tools."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- List all active products with category, supplier, stock, and low-stock flag
            SELECT
                p.product_id,
                p.sku,
                p.name,
                p.category_id,
                c.name AS category,
                p.supplier_id,
                su.name AS supplier_name,
                p.unit_price,
                p.reorder_level,
                p.reorder_quantity,
                s.quantity_on_hand,
                CASE WHEN s.quantity_on_hand <= p.reorder_level THEN 1 ELSE 0 END AS needs_reorder
            FROM product p
            LEFT JOIN category c ON c.category_id = p.category_id
            LEFT JOIN supplier su ON su.supplier_id = p.supplier_id
            LEFT JOIN stock s    ON s.product_id = p.product_id
            WHERE p.is_active = 1
            ORDER BY needs_reorder DESC, p.name ASC;
            """
        ).fetchall()

        categories = conn.execute(
            """
            -- List all categories for dropdown filters and forms
            SELECT category_id, name
            FROM category
            ORDER BY name ASC;
            """
        ).fetchall()

        suppliers = conn.execute(
            """
            -- List all suppliers for the Add/Edit Product supplier dropdown
            SELECT supplier_id, name
            FROM supplier
            ORDER BY name ASC;
            """
        ).fetchall()

    return templates.TemplateResponse(
        request=request,
        name="products.html",
        context={
            "current_user": current_user,
            "products": [dict(r) for r in rows],
            "categories": [dict(r) for r in categories],
            "suppliers": [dict(r) for r in suppliers],
        },
        media_type="text/html; charset=utf-8",
    )


@app.get("/ui/products/delete", response_class=HTMLResponse)
def ui_delete_products(
    request: Request,
    msg: Optional[str] = Query(None),
    current_user: dict = Depends(require_admin),
):
    """Render Delete Products management page (ADMIN only)."""
    allowed_msgs = {"Product deleted", "Products deleted", "Product deactivated"}
    display_msg = msg if msg in allowed_msgs else None

    with get_db() as conn:
        rows = conn.execute(
            """
            -- List all active products for the Admin Delete Products page
            SELECT
                p.product_id,
                p.sku,
                p.name,
                p.category_id,
                c.name AS category,
                su.name AS supplier_name,
                p.unit_price,
                s.quantity_on_hand
            FROM product p
            LEFT JOIN category c ON c.category_id = p.category_id
            LEFT JOIN supplier su ON su.supplier_id = p.supplier_id
            LEFT JOIN stock s    ON s.product_id = p.product_id
            WHERE p.is_active = 1
            ORDER BY p.product_id ASC;
            """
        ).fetchall()

        categories = conn.execute(
            """
            -- List all categories for the category filter dropdown
            SELECT category_id, name
            FROM category
            ORDER BY name ASC;
            """
        ).fetchall()

    return templates.TemplateResponse(
        request=request,
        name="delete_products.html",
        context={
            "current_user": current_user,
            "products": [dict(r) for r in rows],
            "categories": [dict(r) for r in categories],
            "msg": display_msg,
        },
        media_type="text/html; charset=utf-8",
    )


@app.get("/ui/orders", response_class=HTMLResponse)
def ui_orders(request: Request, current_user: dict = Depends(require_user)):
    """Render purchase order lifecycle page."""
    with get_db() as conn:
        po_rows = conn.execute(
            """
            -- List all purchase orders with supplier name and total cost
            SELECT
                po.po_id,
                po.status,
                po.created_at,
                po.expected_date,
                po.received_at,
                po.is_auto_generated,
                su.name AS supplier_name,
                ROUND(COALESCE(SUM(pi.quantity * pi.unit_cost), 0), 2) AS total_cost
            FROM purchase_order po
            INNER JOIN supplier su ON su.supplier_id = po.supplier_id
            LEFT JOIN po_item pi   ON pi.po_id = po.po_id
            GROUP BY
                po.po_id, po.status, po.created_at, po.expected_date,
                po.received_at, po.is_auto_generated, su.name
            ORDER BY po.created_at DESC, po.po_id DESC;
            """
        ).fetchall()

        item_rows = conn.execute(
            """
            -- Fetch product names for each purchase order
            SELECT pi.po_id, p.name AS product_name
            FROM po_item pi
            INNER JOIN product p ON p.product_id = pi.product_id
            ORDER BY pi.po_item_id ASC;
            """
        ).fetchall()

    products_by_po: dict[int, list[str]] = {}
    for row in item_rows:
        products_by_po.setdefault(row["po_id"], []).append(row["product_name"])

    orders_list = []
    for row in po_rows:
        order = dict(row)
        order["products"] = ", ".join(products_by_po.get(order["po_id"], []))
        orders_list.append(order)

    return templates.TemplateResponse(
        request=request,
        name="orders.html",
        context={"current_user": current_user, "orders": orders_list},
        media_type="text/html; charset=utf-8",
    )


@app.get("/ui/reports", response_class=HTMLResponse)
def ui_reports(request: Request, current_user: dict = Depends(require_user)):
    """Render the 4 reporting views plus the trigger-driven audit log."""
    with get_db() as conn:
        low_stock = conn.execute(
            """
            -- Load low stock report from v_low_stock view
            SELECT * FROM v_low_stock;
            """
        ).fetchall()
        movers = conn.execute(
            """
            -- Load 30-day product sales ranking from v_fast_slow_movers view
            SELECT * FROM v_fast_slow_movers;
            """
        ).fetchall()
        suppliers = conn.execute(
            """
            -- Load supplier performance metrics from v_supplier_performance view
            SELECT * FROM v_supplier_performance;
            """
        ).fetchall()
        monthly = conn.execute(
            """
            -- Load monthly PO totals from v_monthly_purchase_summary view
            SELECT * FROM v_monthly_purchase_summary;
            """
        ).fetchall()
        audit = conn.execute(
            """
            -- Load latest 50 trigger-generated audit log rows with user attribution
            SELECT log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at
            FROM audit_log
            ORDER BY changed_at DESC, log_id DESC
            LIMIT 50;
            """
        ).fetchall()

    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context={
            "current_user": current_user,
            "low_stock": [dict(r) for r in low_stock],
            "movers": [dict(r) for r in movers],
            "suppliers": [dict(r) for r in suppliers],
            "monthly": [dict(r) for r in monthly],
            "audit": [dict(r) for r in audit],
        },
        media_type="text/html; charset=utf-8",
    )


@app.get("/ui/users", response_class=HTMLResponse)
def ui_users(request: Request, current_user: dict = Depends(require_admin)):
    """Render User Management page (ADMIN only)."""
    with get_db() as conn:
        user_rows = conn.execute(
            """
            -- List all system user accounts for ADMIN user management
            SELECT id, username, role, created_at
            FROM users
            ORDER BY id ASC;
            """
        ).fetchall()

    return templates.TemplateResponse(
        request=request,
        name="users.html",
        context={
            "current_user": current_user,
            "users": [dict(r) for r in user_rows],
        },
        media_type="text/html; charset=utf-8",
    )
