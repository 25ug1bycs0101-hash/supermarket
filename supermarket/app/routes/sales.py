"""
app/routes/sales.py
POST /sales  — record a sale and trigger the reorder flow
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import get_db
from app.services.inventory import record_sale, SupplierStrategy

router = APIRouter(tags=["Sales"])


class SaleRequest(BaseModel):
    product_id: int
    qty:        int
    strategy:   SupplierStrategy = SupplierStrategy.CHEAPEST


@router.post("/sales")
def make_sale(body: SaleRequest):
    """
    Record a sale transaction for `product_id` of `qty` units.

    - Decrements stock atomically.
    - If stock falls to/below reorder_level, creates a purchase order
      (unless an open PO already exists for that product).
    - Returns sale summary + po_id if a PO was auto-generated.
    """
    try:
        with get_db() as conn:
            result = record_sale(body.product_id, body.qty, conn, body.strategy)
    except ValueError as exc:
        detail = (
            "Insufficient stock: requested quantity exceeds available stock."
            if str(exc) == "INSUFFICIENT_STOCK"
            else str(exc)
        )
        raise HTTPException(status_code=400, detail=detail)
    return result
