"""Jinja2 server-rendered UI routes and HTML form handlers."""

from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.routers.api import get_db_conn
from app.services import inventory

FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"
templates = Jinja2Templates(directory=str(FRONTEND_DIR / "templates"))

router = APIRouter()


def _redirect_with_flash(path: str, msg: Optional[str] = None, error: Optional[str] = None) -> RedirectResponse:
    """Redirect to a UI route with an optional status or error query parameter."""
    if msg:
        return RedirectResponse(url=f"{path}?msg={quote_plus(msg)}", status_code=303)
    if error:
        return RedirectResponse(url=f"{path}?error={quote_plus(error)}", status_code=303)
    return RedirectResponse(url=path, status_code=303)


@router.get("/", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    msg: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    conn=Depends(get_db_conn),
):
    """Render the main inventory dashboard with KPIs and quick sale form."""
    summary = inventory.get_dashboard_summary(conn)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "active_page": "dashboard",
            "summary": summary,
            "msg": msg,
            "error": error,
        },
    )


@router.post("/ui/sales")
def submit_sale_form(
    product_id: int = Form(...),
    qty: int = Form(...),
    strategy: str = Form("CHEAPEST"),
    reference_note: Optional[str] = Form(None),
    conn=Depends(get_db_conn),
):
    """Handle dashboard sale submission and show result or error banner."""
    try:
        result = inventory.process_sale(
            conn=conn,
            product_id=product_id,
            qty=qty,
            strategy=strategy,
            reference_note=reference_note or None,
        )
        return _redirect_with_flash("/", msg=result["message"])
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/", error=str(exc))


@router.get("/products", response_class=HTMLResponse)
def products_page(
    request: Request,
    msg: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    conn=Depends(get_db_conn),
):
    """Render products, stock levels, and add/adjust forms."""
    products = inventory.list_products(conn)
    categories = inventory.list_categories(conn)
    return templates.TemplateResponse(
        request=request,
        name="products.html",
        context={
            "active_page": "products",
            "products": products,
            "categories": categories,
            "msg": msg,
            "error": error,
        },
    )


@router.post("/ui/products")
def submit_new_product(
    sku: str = Form(...),
    name: str = Form(...),
    category_id: int = Form(...),
    unit_price: float = Form(...),
    reorder_level: int = Form(10),
    reorder_quantity: int = Form(25),
    initial_stock: int = Form(0),
    conn=Depends(get_db_conn),
):
    """Create a new product from the UI form."""
    try:
        product = inventory.create_product(
            conn=conn,
            sku=sku,
            name=name,
            category_id=category_id,
            unit_price=unit_price,
            reorder_level=reorder_level,
            reorder_quantity=reorder_quantity,
            initial_stock=initial_stock,
        )
        return _redirect_with_flash("/products", msg=f"Added product {product['name']} ({product['sku']}).")
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/products", error=str(exc))


@router.post("/ui/stock/{product_id}")
def submit_stock_adjustment(
    product_id: int,
    quantity_on_hand: int = Form(...),
    conn=Depends(get_db_conn),
):
    """Adjust stock on hand from the products table."""
    try:
        product = inventory.update_stock_quantity(conn, product_id, quantity_on_hand)
        return _redirect_with_flash(
            "/products",
            msg=f"Updated stock for {product['name']} to {product['quantity_on_hand']}.",
        )
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/products", error=str(exc))


@router.get("/suppliers", response_class=HTMLResponse)
def suppliers_page(
    request: Request,
    msg: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    conn=Depends(get_db_conn),
):
    """Render suppliers, linked product offers, and creation forms."""
    suppliers = inventory.list_suppliers(conn)
    products = inventory.list_products(conn)
    return templates.TemplateResponse(
        request=request,
        name="suppliers.html",
        context={
            "active_page": "suppliers",
            "suppliers": suppliers,
            "products": products,
            "msg": msg,
            "error": error,
        },
    )


@router.post("/ui/suppliers")
def submit_new_supplier(
    name: str = Form(...),
    contact_email: str = Form(...),
    phone: Optional[str] = Form(None),
    reliability_score: float = Form(0.90),
    conn=Depends(get_db_conn),
):
    """Create a supplier from the UI form."""
    try:
        sup = inventory.create_supplier(
            conn=conn,
            name=name,
            contact_email=contact_email,
            phone=phone or None,
            reliability_score=reliability_score,
        )
        return _redirect_with_flash("/suppliers", msg=f"Added supplier {sup['name']}.")
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/suppliers", error=str(exc))


@router.post("/ui/product-suppliers")
def submit_product_supplier_link(
    product_id: int = Form(...),
    supplier_id: int = Form(...),
    unit_cost: float = Form(...),
    lead_time_days: int = Form(...),
    conn=Depends(get_db_conn),
):
    """Link a product to a supplier from the UI form."""
    try:
        inventory.link_product_supplier(
            conn=conn,
            product_id=product_id,
            supplier_id=supplier_id,
            unit_cost=unit_cost,
            lead_time_days=lead_time_days,
        )
        return _redirect_with_flash("/suppliers", msg="Linked product and supplier offer.")
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/suppliers", error=str(exc))


@router.get("/purchase-orders", response_class=HTMLResponse)
def purchase_orders_page(
    request: Request,
    status: str = Query("ALL"),
    msg: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    conn=Depends(get_db_conn),
):
    """Render purchase orders list with status filtering and action buttons."""
    orders = inventory.list_purchase_orders(conn, status=status)
    return templates.TemplateResponse(
        request=request,
        name="purchase_orders.html",
        context={
            "active_page": "purchase_orders",
            "orders": orders,
            "current_status": status,
            "msg": msg,
            "error": error,
        },
    )


@router.post("/ui/purchase-orders/{po_id}/send")
def ui_send_po(po_id: int, conn=Depends(get_db_conn)):
    """Mark PO SENT from UI."""
    try:
        res = inventory.update_po_status(conn, po_id, "SENT")
        return _redirect_with_flash("/purchase-orders", msg=res["message"])
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/purchase-orders", error=str(exc))


@router.post("/ui/purchase-orders/{po_id}/receive")
def ui_receive_po(po_id: int, conn=Depends(get_db_conn)):
    """Receive PO and restock inventory from UI."""
    try:
        res = inventory.receive_purchase_order(conn, po_id)
        return _redirect_with_flash("/purchase-orders", msg=res["message"])
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/purchase-orders", error=str(exc))


@router.post("/ui/purchase-orders/{po_id}/cancel")
def ui_cancel_po(po_id: int, conn=Depends(get_db_conn)):
    """Cancel open PO from UI."""
    try:
        res = inventory.update_po_status(conn, po_id, "CANCELLED")
        return _redirect_with_flash("/purchase-orders", msg=res["message"])
    except inventory.InventoryError as exc:
        return _redirect_with_flash("/purchase-orders", error=str(exc))


@router.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request, conn=Depends(get_db_conn)):
    """Render all 4 SQL reporting views plus the trigger-populated audit log."""
    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context={
            "active_page": "reports",
            "low_stock": inventory.get_low_stock_report(conn),
            "movers": inventory.get_product_movement_report(conn),
            "supplier_perf": inventory.get_supplier_performance_report(conn),
            "monthly_summary": inventory.get_monthly_summary_report(conn),
            "audit_logs": inventory.get_audit_logs(conn, limit=40),
        },
    )
