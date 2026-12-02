"""JSON REST API endpoints for sales, inventory, suppliers, POs, and reports."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import get_connection
from app.schemas import (
    ProductCreateRequest,
    ProductSupplierLinkRequest,
    SaleRequest,
    StockUpdateRequest,
    SupplierCreateRequest,
)
from app.services import inventory

router = APIRouter()


def get_db_conn():
    """Provide a SQLite connection per request and close it afterwards."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _handle_service_error(exc: inventory.InventoryError) -> HTTPException:
    """Map domain exceptions to clean HTTP status codes."""
    if isinstance(exc, inventory.NotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, (inventory.InsufficientStockError, inventory.ValidationError)):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


@router.get("/health")
def health_check():
    """Simple health probe."""
    return {"status": "ok", "database": "sqlite"}


@router.post("/sales", status_code=201)
def create_sale(payload: SaleRequest, conn=Depends(get_db_conn)):
    """Record a product sale and automatically trigger reorder if stock <= reorder_level."""
    try:
        return inventory.process_sale(
            conn=conn,
            product_id=payload.product_id,
            qty=payload.qty,
            strategy=payload.strategy,
            reference_note=payload.reference_note,
        )
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.get("/sales")
def get_recent_sales(limit: int = Query(20, ge=1, le=200), conn=Depends(get_db_conn)):
    """Return recent SALE transactions."""
    return inventory.list_recent_sales(conn, limit=limit)


@router.get("/api/categories")
def get_categories(conn=Depends(get_db_conn)):
    """List all product categories."""
    return inventory.list_categories(conn)


@router.get("/api/products")
def get_products(conn=Depends(get_db_conn)):
    """List all active products with current stock levels."""
    return inventory.list_products(conn)


@router.post("/api/products", status_code=201)
def add_product(payload: ProductCreateRequest, conn=Depends(get_db_conn)):
    """Create a new product and its initial stock record."""
    try:
        return inventory.create_product(
            conn=conn,
            sku=payload.sku,
            name=payload.name,
            category_id=payload.category_id,
            unit_price=payload.unit_price,
            reorder_level=payload.reorder_level,
            reorder_quantity=payload.reorder_quantity,
            initial_stock=payload.initial_stock,
        )
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/products/{product_id}")
def get_single_product(product_id: int, conn=Depends(get_db_conn)):
    """Fetch one product with stock and supplier offers."""
    try:
        return inventory.get_product(conn, product_id)
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.patch("/api/products/{product_id}/stock")
def adjust_product_stock(
    product_id: int,
    payload: StockUpdateRequest,
    conn=Depends(get_db_conn),
):
    """Set a product's stock level directly."""
    try:
        return inventory.update_stock_quantity(
            conn=conn,
            product_id=product_id,
            new_quantity=payload.quantity_on_hand,
            reference_note=payload.reference_note or "Manual stock adjustment",
        )
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/suppliers")
def get_suppliers(conn=Depends(get_db_conn)):
    """List all suppliers and their linked products."""
    return inventory.list_suppliers(conn)


@router.post("/api/suppliers", status_code=201)
def add_supplier(payload: SupplierCreateRequest, conn=Depends(get_db_conn)):
    """Create a new supplier."""
    try:
        return inventory.create_supplier(
            conn=conn,
            name=payload.name,
            contact_email=payload.contact_email,
            phone=payload.phone,
            reliability_score=payload.reliability_score,
        )
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.post("/api/product-suppliers", status_code=201)
def link_supplier(payload: ProductSupplierLinkRequest, conn=Depends(get_db_conn)):
    """Link a product to a supplier with unit cost and lead time."""
    try:
        return inventory.link_product_supplier(
            conn=conn,
            product_id=payload.product_id,
            supplier_id=payload.supplier_id,
            unit_cost=payload.unit_cost,
            lead_time_days=payload.lead_time_days,
            is_preferred=payload.is_preferred,
        )
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/purchase-orders")
def get_purchase_orders(
    status: Optional[str] = Query(None),
    conn=Depends(get_db_conn),
):
    """List purchase orders, optionally filtered by status."""
    return inventory.list_purchase_orders(conn, status=status)


@router.post("/api/purchase-orders/{po_id}/receive")
@router.post("/purchase-orders/{po_id}/receive")
def receive_order(po_id: int, conn=Depends(get_db_conn)):
    """Mark a purchase order RECEIVED and restore ordered units into stock."""
    try:
        return inventory.receive_purchase_order(conn, po_id)
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.post("/api/purchase-orders/{po_id}/send")
@router.post("/purchase-orders/{po_id}/send")
def send_order(po_id: int, conn=Depends(get_db_conn)):
    """Mark a PENDING purchase order as SENT."""
    try:
        return inventory.update_po_status(conn, po_id, "SENT")
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.post("/api/purchase-orders/{po_id}/cancel")
@router.post("/purchase-orders/{po_id}/cancel")
def cancel_order(po_id: int, conn=Depends(get_db_conn)):
    """Cancel an open purchase order."""
    try:
        return inventory.update_po_status(conn, po_id, "CANCELLED")
    except inventory.InventoryError as exc:
        raise _handle_service_error(exc) from exc


@router.get("/api/reports/low-stock")
def report_low_stock(conn=Depends(get_db_conn)):
    """Fetch low-stock report from v_low_stock view."""
    return inventory.get_low_stock_report(conn)


@router.get("/api/reports/movers")
def report_movers(conn=Depends(get_db_conn)):
    """Fetch fast/slow mover report from v_product_movement view."""
    return inventory.get_product_movement_report(conn)


@router.get("/api/reports/suppliers")
def report_suppliers(conn=Depends(get_db_conn)):
    """Fetch supplier performance report from v_supplier_performance view."""
    return inventory.get_supplier_performance_report(conn)


@router.get("/api/reports/monthly")
def report_monthly(conn=Depends(get_db_conn)):
    """Fetch monthly summary report from v_monthly_summary view."""
    return inventory.get_monthly_summary_report(conn)


@router.get("/api/audit-log")
def get_audit_log(limit: int = Query(50, ge=1, le=200), conn=Depends(get_db_conn)):
    """Fetch recent trigger-generated entries from audit_log."""
    return inventory.get_audit_logs(conn, limit=limit)
