"""Pydantic request schemas for the Automated Inventory Reorder System."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

StrategyType = Literal["CHEAPEST", "FASTEST", "MOST_RELIABLE"]


class SaleRequest(BaseModel):
    product_id: int = Field(..., gt=0)
    qty: int = Field(..., gt=0)
    strategy: StrategyType = "CHEAPEST"
    reference_note: Optional[str] = None


class ProductCreateRequest(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    category_id: int = Field(..., gt=0)
    unit_price: float = Field(..., gt=0)
    reorder_level: int = Field(10, ge=0)
    reorder_quantity: int = Field(25, ge=1)
    initial_stock: int = Field(0, ge=0)


class StockUpdateRequest(BaseModel):
    quantity_on_hand: int = Field(..., ge=0)
    reference_note: Optional[str] = "Manual stock adjustment"


class SupplierCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    contact_email: str = Field(..., min_length=3, max_length=200)
    phone: Optional[str] = None
    reliability_score: float = Field(0.90, ge=0.0, le=1.0)


class ProductSupplierLinkRequest(BaseModel):
    product_id: int = Field(..., gt=0)
    supplier_id: int = Field(..., gt=0)
    unit_cost: float = Field(..., gt=0)
    lead_time_days: int = Field(..., ge=1)
    is_preferred: int = Field(0, ge=0, le=1)
