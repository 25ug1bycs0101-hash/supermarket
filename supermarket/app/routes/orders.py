"""
app/routes/orders.py
GET   /purchase-orders                  — list all POs
GET   /purchase-orders/{id}             — single PO with line items
PATCH /purchase-orders/{id}/status      — advance PO lifecycle

Migrated from SQLite → MySQL:
  • ? → %s placeholders
  • GROUP BY expanded to all non-aggregated columns (MySQL ONLY_FULL_GROUP_BY)
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import get_db
from app.services.inventory import update_po_status

router = APIRouter(tags=["Purchase Orders"])


class StatusUpdate(BaseModel):
    status: str


@router.get("/purchase-orders")
def list_purchase_orders(status: str = None):
    """List purchase orders, optionally filtered by status."""
    with get_db() as conn:
        if status:
            rows = conn.execute(
                """
                SELECT po.po_id, po.status, po.created_at, po.expected_date,
                       po.received_at, po.is_auto_generated,
                       su.name AS supplier_name,
                       COUNT(pi.po_item_id) AS line_count,
                       SUM(pi.quantity * pi.unit_cost) AS total_cost
                FROM   purchase_order po
                JOIN   supplier su ON su.supplier_id = po.supplier_id
                LEFT JOIN po_item pi ON pi.po_id = po.po_id
                WHERE  po.status = %s
                GROUP  BY po.po_id, po.status, po.created_at, po.expected_date,
                          po.received_at, po.is_auto_generated, su.name
                ORDER  BY po.created_at DESC
                """,
                (status.upper(),)
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT po.po_id, po.status, po.created_at, po.expected_date,
                       po.received_at, po.is_auto_generated,
                       su.name AS supplier_name,
                       COUNT(pi.po_item_id) AS line_count,
                       SUM(pi.quantity * pi.unit_cost) AS total_cost
                FROM   purchase_order po
                JOIN   supplier su ON su.supplier_id = po.supplier_id
                LEFT JOIN po_item pi ON pi.po_id = po.po_id
                GROUP  BY po.po_id, po.status, po.created_at, po.expected_date,
                          po.received_at, po.is_auto_generated, su.name
                ORDER  BY po.created_at DESC
                """
            ).fetchall()
    return list(rows)


@router.get("/purchase-orders/{po_id}")
def get_purchase_order(po_id: int):
    """Return a single PO with its line items."""
    with get_db() as conn:
        po = conn.execute(
            """
            SELECT po.*, su.name AS supplier_name,
                   su.contact_email, su.lead_time_days
            FROM   purchase_order po
            JOIN   supplier su ON su.supplier_id = po.supplier_id
            WHERE  po.po_id = %s
            """,
            (po_id,)
        ).fetchone()

        if po is None:
            raise HTTPException(status_code=404, detail=f"PO {po_id} not found")

        items = conn.execute(
            """
            SELECT pi.*, p.name AS product_name, p.sku
            FROM   po_item pi
            JOIN   product p ON p.product_id = pi.product_id
            WHERE  pi.po_id = %s
            """,
            (po_id,)
        ).fetchall()

    return {**po, "items": list(items)}


@router.patch("/purchase-orders/{po_id}/status")
def patch_po_status(po_id: int, body: StatusUpdate):
    """
    Advance PO status. Valid transitions:
    PENDING → SENT | CANCELLED
    SENT    → RECEIVED | CANCELLED
    RECEIVED / CANCELLED are terminal.

    Setting status=RECEIVED automatically processes stock delivery.
    """
    try:
        with get_db() as conn:
            result = update_po_status(po_id, body.status.upper(), conn)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result
