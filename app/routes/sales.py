"""
app/routes/sales.py
POST /sales — record a sale and trigger the automated reorder flow (authenticated)
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import require_user
from app.db import get_db
from app.services.inventory import SupplierStrategy, record_sale

router = APIRouter(tags=["Sales"])


class SaleRequest(BaseModel):
    product_id: int
    qty: int
    strategy: SupplierStrategy = SupplierStrategy.CHEAPEST


@router.post("/sales")
def make_sale(body: SaleRequest, current_user: dict = Depends(require_user)):
    """Record a sale and automatically trigger a purchase order if stock falls low."""
    try:
        with get_db() as conn:
            result = record_sale(
                body.product_id,
                body.qty,
                conn,
                body.strategy,
                changed_by=current_user["username"],
            )
    except ValueError as exc:
        detail = (
            "Insufficient stock: requested quantity exceeds available stock."
            if str(exc) == "INSUFFICIENT_STOCK"
            else str(exc)
        )
        raise HTTPException(status_code=400, detail=detail) from exc
    return result
