"""
app/main.py — FastAPI application entry point.

Mounts all API routers and serves Jinja2 template pages.

Run:
    uvicorn app.main:app --reload
"""

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.db import get_db
from app.routes import products, sales, orders, reports

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Automated Inventory Reorder System",
    description="Watches stock levels and auto-raises purchase orders.",
    version="1.0.0",
)

# Static files & templates
# backend/app/main.py -> up 2 levels to project root, then into frontend/
BASE_DIR     = Path(__file__).parent
PROJECT_ROOT = BASE_DIR.parent.parent          # .../dbms/
FRONTEND_DIR = PROJECT_ROOT / "frontend"
app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")
templates = Jinja2Templates(directory=FRONTEND_DIR / "templates")

# API routers
app.include_router(products.router)
app.include_router(sales.router)
app.include_router(orders.router)
app.include_router(reports.router)


# ---------------------------------------------------------------------------
# UI pages
# ---------------------------------------------------------------------------

@app.get("/", response_class=RedirectResponse)
def root():
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    with get_db() as conn:
        low_stock = conn.execute("SELECT * FROM v_low_stock LIMIT 20").fetchall()
        open_pos  = conn.execute(
            """
            SELECT po.po_id, po.status, po.created_at, po.expected_date,
                   su.name AS supplier_name,
                   COUNT(pi.po_item_id) AS `lines`,
                   SUM(pi.quantity * pi.unit_cost) AS total_cost
            FROM   purchase_order po
            JOIN   supplier su ON su.supplier_id = po.supplier_id
            LEFT JOIN po_item pi ON pi.po_id = po.po_id
            WHERE  po.status IN ('PENDING','SENT')
            GROUP  BY po.po_id
            ORDER  BY po.created_at DESC
            LIMIT  10
            """
        ).fetchall()
        products_list = conn.execute(
            "SELECT product_id, sku, name FROM product WHERE is_active=1 ORDER BY name"
        ).fetchall()

    return templates.TemplateResponse("dashboard.html", {
        "request":      request,
        "low_stock":    [dict(r) for r in low_stock],
        "open_pos":     [dict(r) for r in open_pos],
        "products":     [dict(r) for r in products_list],
    }, media_type="text/html; charset=utf-8")


@app.get("/ui/products", response_class=HTMLResponse)
def ui_products(request: Request):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT p.product_id, p.sku, p.name, c.name AS category,
                   p.unit_price, p.reorder_level, p.reorder_quantity,
                   s.quantity_on_hand,
                   CASE WHEN s.quantity_on_hand <= p.reorder_level
                        THEN 1 ELSE 0 END AS needs_reorder
            FROM   product p
            LEFT JOIN category c ON c.category_id = p.category_id
            LEFT JOIN stock s    ON s.product_id   = p.product_id
            WHERE  p.is_active = 1
            ORDER  BY needs_reorder DESC, p.name
            """
        ).fetchall()
        categories = conn.execute("SELECT * FROM category ORDER BY name").fetchall()
    return templates.TemplateResponse("products.html", {
        "request":    request,
        "products":   [dict(r) for r in rows],
        "categories": [dict(c) for c in categories],
    }, media_type="text/html; charset=utf-8")


@app.get("/ui/orders", response_class=HTMLResponse)
def ui_orders(request: Request):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT po.po_id, po.status, po.created_at, po.expected_date,
                   po.received_at, po.is_auto_generated,
                   su.name AS supplier_name,
                   GROUP_CONCAT(p.name, ', ') AS products,
                   SUM(pi.quantity * pi.unit_cost) AS total_cost
            FROM   purchase_order po
            JOIN   supplier su ON su.supplier_id = po.supplier_id
            LEFT JOIN po_item pi ON pi.po_id     = po.po_id
            LEFT JOIN product p  ON p.product_id = pi.product_id
            GROUP  BY po.po_id
            ORDER  BY po.created_at DESC
            """
        ).fetchall()
    return templates.TemplateResponse("orders.html", {
        "request": request,
        "orders":  [dict(r) for r in rows],
    }, media_type="text/html; charset=utf-8")


@app.get("/ui/reports", response_class=HTMLResponse)
def ui_reports(request: Request):
    with get_db() as conn:
        low_stock   = conn.execute("SELECT * FROM v_low_stock").fetchall()
        movers      = conn.execute("SELECT * FROM v_fast_slow_movers").fetchall()
        suppliers   = conn.execute("SELECT * FROM v_supplier_performance").fetchall()
        monthly     = conn.execute("SELECT * FROM v_monthly_purchase_summary").fetchall()
        audit       = conn.execute(
            "SELECT * FROM audit_log ORDER BY changed_at DESC LIMIT 50"
        ).fetchall()
    return templates.TemplateResponse("reports.html", {
        "request":   request,
        "low_stock": [dict(r) for r in low_stock],
        "movers":    [dict(r) for r in movers],
        "suppliers": [dict(r) for r in suppliers],
        "monthly":   [dict(r) for r in monthly],
        "audit":     [dict(r) for r in audit],
    }, media_type="text/html; charset=utf-8")
