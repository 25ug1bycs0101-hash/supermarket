"""
app/routes/orders.py
GET   /purchase-orders             — list all POs (authenticated)
GET   /purchase-orders/{id}        — single PO with line items (authenticated)
PATCH /purchase-orders/{id}/status — advance PO lifecycle (authenticated)
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import require_user
from app.db import get_db
from app.services.inventory import update_po_status

router = APIRouter(tags=["Purchase Orders"])


class StatusUpdate(BaseModel):
    status: str


@router.get("/purchase-orders")
def list_purchase_orders(
    status: Optional[str] = None,
    current_user: dict = Depends(require_user),
):
    """List purchase orders, optionally filtered by status."""
    with get_db() as conn:
        if status:
            rows = conn.execute(
                """
                -- List purchase orders filtered by status with line count and total cost
                SELECT
                    po.po_id,
                    po.status,
                    po.created_at,
                    po.expected_date,
                    po.received_at,
                    po.is_auto_generated,
                    su.name AS supplier_name,
                    COUNT(pi.po_item_id) AS line_count,
                    ROUND(COALESCE(SUM(pi.quantity * pi.unit_cost), 0), 2) AS total_cost
                FROM purchase_order po
                INNER JOIN supplier su ON su.supplier_id = po.supplier_id
                LEFT JOIN po_item pi   ON pi.po_id = po.po_id
                WHERE po.status = ?
                GROUP BY
                    po.po_id, po.status, po.created_at, po.expected_date,
                    po.received_at, po.is_auto_generated, su.name
                ORDER BY po.created_at DESC, po.po_id DESC;
                """,
                (status.upper(),),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                -- List all purchase orders with supplier name, line count, and total cost
                SELECT
                    po.po_id,
                    po.status,
                    po.created_at,
                    po.expected_date,
                    po.received_at,
                    po.is_auto_generated,
                    su.name AS supplier_name,
                    COUNT(pi.po_item_id) AS line_count,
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
    return [dict(r) for r in rows]


@router.get("/purchase-orders/{po_id}")
def get_purchase_order(po_id: int, current_user: dict = Depends(require_user)):
    """Return a single purchase order along with its line items."""
    with get_db() as conn:
        po = conn.execute(
            """
            -- Fetch purchase order header and supplier contact details
            SELECT
                po.po_id,
                po.supplier_id,
                po.status,
                po.created_at,
                po.expected_date,
                po.received_at,
                po.is_auto_generated,
                su.name AS supplier_name,
                su.contact_email,
                su.lead_time_days
            FROM purchase_order po
            INNER JOIN supplier su ON su.supplier_id = po.supplier_id
            WHERE po.po_id = ?;
            """,
            (po_id,),
        ).fetchone()

        if po is None:
            raise HTTPException(status_code=404, detail=f"PO {po_id} not found")

        items = conn.execute(
            """
            -- Fetch all line items for this purchase order with product name and SKU
            SELECT
                pi.po_item_id,
                pi.po_id,
                pi.product_id,
                pi.quantity,
                pi.unit_cost,
                p.name AS product_name,
                p.sku
            FROM po_item pi
            INNER JOIN product p ON p.product_id = pi.product_id
            WHERE pi.po_id = ?;
            """,
            (po_id,),
        ).fetchall()

    return {**dict(po), "items": [dict(i) for i in items]}


@router.patch("/purchase-orders/{po_id}/status")
def patch_po_status(
    po_id: int,
    body: StatusUpdate,
    current_user: dict = Depends(require_user),
):
    """Advance PO status (PENDING -> SENT | CANCELLED, SENT -> RECEIVED | CANCELLED)."""
    try:
        with get_db() as conn:
            result = update_po_status(
                po_id,
                body.status.upper(),
                conn,
                changed_by=current_user["username"],
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result
