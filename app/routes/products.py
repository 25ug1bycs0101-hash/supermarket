"""
app/routes/products.py
GET    /products            — list active products + current stock (authenticated)
POST   /products            — create product + opening stock + supplier link (ADMIN only)
PUT    /products/{id}       — edit full product details & stock (ADMIN only)
PATCH  /products/{id}/stock — update stock quantity only (ADMIN or USER)
DELETE /products/{id}       — delete product if no PO references exist (ADMIN only)
GET    /stock               — list stock levels for all products (authenticated)
"""

import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.auth import require_admin, require_user
from app.db import get_db
from app.services.inventory import (
    ProductHasPurchaseOrdersError,
    ProductNotFoundError,
    create_product_with_stock,
    deactivate_product,
    delete_product,
    update_product_full,
    update_product_stock,
)

router = APIRouter(tags=["Products & Stock"])


class ProductCreate(BaseModel):
    sku: Optional[str] = None
    name: str
    category_id: Optional[int] = None
    unit_price: float = Field(..., gt=0)
    opening_stock: int = Field(0, ge=0)
    reorder_level: int = Field(20, ge=0)
    reorder_quantity: int = Field(50, gt=0)
    supplier_id: Optional[int] = None


class ProductUpdate(BaseModel):
    name: str
    category_id: Optional[int] = None
    unit_price: float = Field(..., gt=0)
    stock_quantity: int = Field(..., ge=0)
    reorder_level: int = Field(..., ge=0)
    reorder_quantity: int = Field(..., gt=0)
    supplier_id: Optional[int] = None


class StockUpdate(BaseModel):
    stock_quantity: int = Field(..., ge=0)


@router.get("/products")
def list_products(
    search: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None),
    current_user: dict = Depends(require_user),
):
    """List active products with optional name search and category filter."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- List all active products with category, primary supplier, and stock level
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
                p.is_active,
                s.quantity_on_hand,
                CASE WHEN s.quantity_on_hand <= p.reorder_level THEN 1 ELSE 0 END AS needs_reorder,
                s.last_updated
            FROM product p
            LEFT JOIN category c ON c.category_id = p.category_id
            LEFT JOIN supplier su ON su.supplier_id = p.supplier_id
            LEFT JOIN stock s    ON s.product_id = p.product_id
            WHERE p.is_active = 1
            ORDER BY p.name ASC;
            """
        ).fetchall()

    results = [dict(r) for r in rows]
    if search:
        term = search.strip().lower()
        results = [
            r
            for r in results
            if term in r["name"].lower() or term in r["sku"].lower()
        ]
    if category_id is not None:
        results = [r for r in results if r["category_id"] == category_id]
    return results


@router.post("/products", status_code=201)
def create_product(body: ProductCreate, current_user: dict = Depends(require_admin)):
    """Create a new product with opening stock and supplier link (ADMIN only)."""
    with get_db() as conn:
        try:
            return create_product_with_stock(
                conn=conn,
                name=body.name,
                unit_price=body.unit_price,
                opening_stock=body.opening_stock,
                reorder_level=body.reorder_level,
                reorder_quantity=body.reorder_quantity,
                category_id=body.category_id,
                supplier_id=body.supplier_id,
                sku=body.sku,
                changed_by=current_user["username"],
            )
        except (ValueError, sqlite3.IntegrityError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/products/{product_id}")
def edit_product(
    product_id: int,
    body: ProductUpdate,
    current_user: dict = Depends(require_admin),
):
    """Update all product fields and stock quantity (ADMIN only)."""
    with get_db() as conn:
        try:
            return update_product_full(
                conn=conn,
                product_id=product_id,
                name=body.name,
                unit_price=body.unit_price,
                stock_quantity=body.stock_quantity,
                reorder_level=body.reorder_level,
                reorder_quantity=body.reorder_quantity,
                category_id=body.category_id,
                supplier_id=body.supplier_id,
                changed_by=current_user["username"],
            )
        except (ValueError, sqlite3.IntegrityError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/products/{product_id}/stock")
def edit_product_stock(
    product_id: int,
    body: StockUpdate,
    current_user: dict = Depends(require_user),
):
    """Update stock quantity only (ADMIN and USER) and run auto-reorder check."""
    with get_db() as conn:
        try:
            return update_product_stock(
                conn=conn,
                product_id=product_id,
                stock_quantity=body.stock_quantity,
                changed_by=current_user["username"],
            )
        except (ValueError, sqlite3.IntegrityError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/products/{product_id}")
def remove_product(
    product_id: int,
    current_user: dict = Depends(require_admin),
):
    """Delete a product (ADMIN only; blocked if referenced by purchase orders)."""
    with get_db() as conn:
        try:
            return delete_product(
                conn=conn,
                product_id=product_id,
                changed_by=current_user["username"],
            )
        except ProductNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProductHasPurchaseOrdersError as exc:
            return JSONResponse(
                status_code=400,
                content={
                    "detail": str(exc),
                    "can_deactivate": True,
                    "product_id": exc.product_id,
                    "po_count": exc.po_count,
                },
            )
        except (ValueError, sqlite3.IntegrityError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/products/{product_id}/deactivate")
@router.post("/products/{product_id}/deactivate")
def deactivate_product_endpoint(
    product_id: int,
    current_user: dict = Depends(require_admin),
):
    """Deactivate a product (is_active = 0) when purchase orders prevent deletion (ADMIN only)."""
    with get_db() as conn:
        try:
            return deactivate_product(
                conn=conn,
                product_id=product_id,
                changed_by=current_user["username"],
            )
        except ProductNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValueError, sqlite3.IntegrityError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stock")
def list_stock(current_user: dict = Depends(require_user)):
    """List stock levels for all active products, putting low-stock items first."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- List stock levels for active products ordered by reorder priority
            SELECT
                p.product_id,
                p.sku,
                p.name,
                s.quantity_on_hand,
                p.reorder_level,
                CASE WHEN s.quantity_on_hand <= p.reorder_level THEN 1 ELSE 0 END AS needs_reorder,
                s.last_updated
            FROM product p
            INNER JOIN stock s ON s.product_id = p.product_id
            WHERE p.is_active = 1
            ORDER BY needs_reorder DESC, p.name ASC;
            """
        ).fetchall()
    return [dict(r) for r in rows]
