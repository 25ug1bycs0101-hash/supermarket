"""
app/routes/products.py
GET  /products          — list all active products + current stock
POST /products          — create a new product
GET  /stock             — list stock levels for all products

Migrated from SQLite → MySQL:  ? → %s placeholders
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.db import get_db

router = APIRouter(tags=["Products & Stock"])


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class ProductCreate(BaseModel):
    sku:              str
    name:             str
    category_id:      Optional[int] = None
    unit_price:       float = 0.0
    reorder_level:    int   = 20
    reorder_quantity: int   = 50


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/products")
def list_products():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT p.product_id, p.sku, p.name, c.name AS category,
                   p.unit_price, p.reorder_level, p.reorder_quantity,
                   p.is_active, s.quantity_on_hand, s.last_updated
            FROM   product p
            LEFT JOIN category c ON c.category_id = p.category_id
            LEFT JOIN stock    s ON s.product_id   = p.product_id
            WHERE  p.is_active = 1
            ORDER  BY p.name
            """
        ).fetchall()
    return list(rows)


@router.post("/products", status_code=201)
def create_product(body: ProductCreate):
    with get_db() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO product(sku, name, category_id, unit_price,
                                    reorder_level, reorder_quantity)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (body.sku, body.name, body.category_id, body.unit_price,
                 body.reorder_level, body.reorder_quantity)
            )
            product_id = cur.lastrowid
            # Initialise stock row
            conn.execute(
                "INSERT INTO stock(product_id, quantity_on_hand) VALUES (%s, 0)",
                (product_id,)
            )
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    return {"product_id": product_id, "sku": body.sku}


@router.get("/stock")
def list_stock():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT p.product_id, p.sku, p.name,
                   s.quantity_on_hand, p.reorder_level,
                   CASE WHEN s.quantity_on_hand <= p.reorder_level
                        THEN 1 ELSE 0 END AS needs_reorder,
                   s.last_updated
            FROM   product p
            JOIN   stock s ON s.product_id = p.product_id
            WHERE  p.is_active = 1
            ORDER  BY needs_reorder DESC, p.name
            """
        ).fetchall()
    return list(rows)
