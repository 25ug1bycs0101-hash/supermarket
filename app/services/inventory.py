"""
app/services/inventory.py
=========================
Business logic for the Automated Inventory Reorder System (SQLite).

Key functions:
  - record_sale(product_id, qty, conn, strategy, changed_by)
  - check_and_reorder(product_id, conn, strategy)
  - receive_po(po_id, conn, changed_by)
  - update_po_status(po_id, new_status, conn, changed_by)
  - create_product_with_stock(...)
  - update_product_full(...)
  - update_product_stock(...)
  - delete_product(...)
"""

from datetime import datetime, timedelta, timezone
from enum import Enum
import logging
import math
import sqlite3
from typing import Optional

logger = logging.getLogger(__name__)


class SupplierStrategy(str, Enum):
    CHEAPEST = "CHEAPEST"
    FASTEST = "FASTEST"
    MOST_RELIABLE = "MOST_RELIABLE"


class ProductNotFoundError(ValueError):
    """Raised when a target active product ID does not exist."""


class ProductHasPurchaseOrdersError(ValueError):
    """Raised when deleting a product that is referenced by purchase orders."""

    def __init__(self, message: str, product_id: int, po_count: int) -> None:
        super().__init__(message)
        self.product_id = product_id
        self.po_count = po_count


VALID_TRANSITIONS: dict[str, list[str]] = {
    "PENDING": ["SENT", "CANCELLED"],
    "SENT": ["RECEIVED", "CANCELLED"],
    "RECEIVED": [],
    "CANCELLED": [],
}

# Explicit static SQL query per supplier strategy (no string formatting in SQL).
SUPPLIER_STRATEGY_QUERIES = {
    SupplierStrategy.CHEAPEST: """
        -- Choose the cheapest supplier for a product (lowest unit_cost)
        SELECT
            ps.supplier_id,
            ps.unit_cost,
            su.name AS supplier_name,
            su.lead_time_days,
            su.reliability_score,
            su.contact_email
        FROM product_supplier ps
        INNER JOIN supplier su ON su.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY ps.unit_cost ASC, su.lead_time_days ASC
        LIMIT 1;
    """,
    SupplierStrategy.FASTEST: """
        -- Choose the fastest supplier for a product (shortest lead_time_days)
        SELECT
            ps.supplier_id,
            ps.unit_cost,
            su.name AS supplier_name,
            su.lead_time_days,
            su.reliability_score,
            su.contact_email
        FROM product_supplier ps
        INNER JOIN supplier su ON su.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY su.lead_time_days ASC, ps.unit_cost ASC
        LIMIT 1;
    """,
    SupplierStrategy.MOST_RELIABLE: """
        -- Choose the most reliable supplier for a product (highest reliability_score)
        SELECT
            ps.supplier_id,
            ps.unit_cost,
            su.name AS supplier_name,
            su.lead_time_days,
            su.reliability_score,
            su.contact_email
        FROM product_supplier ps
        INNER JOIN supplier su ON su.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY su.reliability_score DESC, ps.unit_cost ASC
        LIMIT 1;
    """,
}


def get_max_audit_log_id(conn: sqlite3.Connection) -> int:
    """Read the highest existing audit_log.log_id before executing audited writes."""
    row = conn.execute(
        """
        -- Read latest audit_log id before making audited database changes
        SELECT COALESCE(MAX(log_id), 0) AS max_id
        FROM audit_log;
        """
    ).fetchone()
    return row["max_id"]


def tag_audit_user(conn: sqlite3.Connection, since_log_id: int, username: str) -> None:
    """Attach the logged-in username to audit_log rows generated in this transaction."""
    conn.execute(
        """
        -- Record which logged-in user triggered the newly inserted audit_log rows
        UPDATE audit_log
        SET changed_by = ?
        WHERE log_id > ?;
        """,
        (username, since_log_id),
    )


def _get_stock(product_id: int, conn: sqlite3.Connection) -> int:
    """Return current stock on hand for a product."""
    row = conn.execute(
        """
        -- Read current stock on hand for a product
        SELECT s.quantity_on_hand
        FROM stock s
        WHERE s.product_id = ?;
        """,
        (product_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"No stock row for product_id={product_id}")
    return row["quantity_on_hand"]


def _get_product(product_id: int, conn: sqlite3.Connection) -> dict:
    """Return active product row as a dict, or raise ValueError if missing."""
    row = conn.execute(
        """
        -- Load an active product by product_id
        SELECT
            p.product_id,
            p.sku,
            p.name,
            p.category_id,
            p.unit_price,
            p.reorder_level,
            p.reorder_quantity,
            p.supplier_id,
            p.is_active
        FROM product p
        WHERE p.product_id = ?
          AND p.is_active = 1;
        """,
        (product_id,),
    ).fetchone()
    if row is None:
        raise ProductNotFoundError(f"Product {product_id} not found or inactive")
    return dict(row)


def _select_supplier(
    product_id: int,
    strategy: SupplierStrategy,
    conn: sqlite3.Connection,
) -> Optional[dict]:
    """Select the best supplier for a product according to the given strategy."""
    query = SUPPLIER_STRATEGY_QUERIES[strategy]
    row = conn.execute(query, (product_id,)).fetchone()
    return dict(row) if row is not None else None


def _calc_order_qty(
    product_id: int,
    product: dict,
    supplier_row: dict,
    qty_on_hand: int,
    conn: sqlite3.Connection,
) -> int:
    """Calculate reorder quantity in Python using math.ceil and 30-day sales history.

    Formula:
      order_qty = ceil(avg_daily_30d * lead_time_days) + ceil(avg_daily_30d * 7) - quantity_on_hand
    Fallback with no sales history: product.reorder_quantity. Minimum 1.
    """
    lead_time_days: int = supplier_row["lead_time_days"]

    row = conn.execute(
        """
        -- Sum total units sold for this product in the last 30 days
        SELECT COALESCE(SUM(ABS(t.quantity)), 0) AS total_sold
        FROM stock_transaction t
        WHERE t.product_id = ?
          AND t.txn_type = 'SALE'
          AND t.created_at >= datetime('now', '-30 days');
        """,
        (product_id,),
    ).fetchone()

    total_sold_30d = float(row["total_sold"]) if row else 0.0
    avg_daily_30d = total_sold_30d / 30.0

    if avg_daily_30d > 0:
        lead_time_demand = math.ceil(avg_daily_30d * lead_time_days)
        safety_buffer = math.ceil(avg_daily_30d * 7)
        order_qty = lead_time_demand + safety_buffer - qty_on_hand
    else:
        order_qty = product["reorder_quantity"]

    return max(1, order_qty)


def _open_po_exists(product_id: int, conn: sqlite3.Connection) -> bool:
    """Return True if a PENDING or SENT purchase order already exists for this product."""
    row = conn.execute(
        """
        -- Check whether an open purchase order (PENDING or SENT) already exists for a product
        SELECT po.po_id
        FROM po_item pi
        INNER JOIN purchase_order po ON po.po_id = pi.po_id
        WHERE pi.product_id = ?
          AND po.status IN ('PENDING', 'SENT')
        LIMIT 1;
        """,
        (product_id,),
    ).fetchone()
    return row is not None


def _ensure_product_supplier(
    product_id: int,
    supplier_id: Optional[int],
    unit_price: float,
    conn: sqlite3.Connection,
) -> None:
    """Ensure product_supplier links the product's primary supplier for auto-reorder."""
    if supplier_id is None:
        return

    conn.execute(
        """
        -- Clear preferred flag on other supplier offers for this product
        UPDATE product_supplier
        SET is_preferred = 0
        WHERE product_id = ?;
        """,
        (product_id,),
    )

    existing = conn.execute(
        """
        -- Check if this product and supplier pair already has a cost row
        SELECT unit_cost
        FROM product_supplier
        WHERE product_id = ?
          AND supplier_id = ?;
        """,
        (product_id, supplier_id),
    ).fetchone()

    if existing is not None:
        conn.execute(
            """
            -- Mark the selected supplier as preferred for this product
            UPDATE product_supplier
            SET is_preferred = 1
            WHERE product_id = ?
              AND supplier_id = ?;
            """,
            (product_id, supplier_id),
        )
    else:
        default_cost = max(0.01, round(unit_price * 0.6, 2))
        conn.execute(
            """
            -- Insert a product_supplier link so auto-reorder can order from this supplier
            INSERT INTO product_supplier (product_id, supplier_id, unit_cost, is_preferred)
            VALUES (?, ?, ?, 1);
            """,
            (product_id, supplier_id, default_cost),
        )


def record_sale(
    product_id: int,
    qty: int,
    conn: sqlite3.Connection,
    strategy: SupplierStrategy = SupplierStrategy.CHEAPEST,
    changed_by: str = "system",
) -> dict:
    """Record a sale and run automated reorder check inside the same transaction."""
    if qty <= 0:
        raise ValueError("Sale quantity must be positive")

    since_log_id = get_max_audit_log_id(conn)
    product = _get_product(product_id, conn)

    # Atomic conditional update prevents stock from going negative under concurrent sales.
    update = conn.execute(
        """
        -- Deduct sold units only if sufficient stock is currently on hand
        UPDATE stock
        SET quantity_on_hand = quantity_on_hand - ?,
            last_updated = datetime('now')
        WHERE product_id = ?
          AND quantity_on_hand >= ?;
        """,
        (qty, product_id, qty),
    )
    if update.rowcount == 0:
        conn.rollback()
        raise ValueError("INSUFFICIENT_STOCK")

    conn.execute(
        """
        -- Record outgoing sale in stock_transaction history
        INSERT INTO stock_transaction (product_id, txn_type, quantity)
        VALUES (?, 'SALE', ?);
        """,
        (product_id, -qty),
    )

    new_qty = _get_stock(product_id, conn)

    po_id = None
    if new_qty <= product["reorder_level"]:
        po_id = check_and_reorder(product_id, conn, strategy)

    tag_audit_user(conn, since_log_id, changed_by)

    return {
        "product_id": product_id,
        "sku": product["sku"],
        "qty_sold": qty,
        "qty_remaining": new_qty,
        "po_created": po_id,
    }


def check_and_reorder(
    product_id: int,
    conn: sqlite3.Connection,
    strategy: SupplierStrategy = SupplierStrategy.CHEAPEST,
) -> Optional[int]:
    """Check duplicate PO guard, pick supplier, calculate qty, and raise a PENDING PO."""
    if _open_po_exists(product_id, conn):
        logger.info("Reorder skipped — open PO already exists for product %d", product_id)
        return None

    product = _get_product(product_id, conn)
    qty_on_hand = _get_stock(product_id, conn)
    supplier_row = _select_supplier(product_id, strategy, conn)

    if supplier_row is None:
        logger.warning("No supplier configured for product %d — cannot reorder", product_id)
        return None

    order_qty = _calc_order_qty(product_id, product, supplier_row, qty_on_hand, conn)
    unit_cost = supplier_row["unit_cost"]
    lead_days = supplier_row["lead_time_days"]
    expected = (datetime.now(timezone.utc) + timedelta(days=lead_days)).strftime("%Y-%m-%d")

    cur = conn.execute(
        """
        -- Create a new PENDING purchase order for the selected supplier
        INSERT INTO purchase_order (supplier_id, status, expected_date, is_auto_generated)
        VALUES (?, 'PENDING', ?, 1);
        """,
        (supplier_row["supplier_id"], expected),
    )
    po_id = cur.lastrowid

    conn.execute(
        """
        -- Add the product line item to the new purchase order
        INSERT INTO po_item (po_id, product_id, quantity, unit_cost)
        VALUES (?, ?, ?, ?);
        """,
        (po_id, product_id, order_qty, unit_cost),
    )

    logger.info(
        "[EMAIL] PO #%d sent to %s (%s) — %d x %s @ $%.2f ea. Expected delivery: %s",
        po_id,
        supplier_row["supplier_name"],
        supplier_row["contact_email"] or "no email",
        order_qty,
        product["name"],
        unit_cost,
        expected,
    )

    return po_id


def receive_po(
    po_id: int,
    conn: sqlite3.Connection,
    changed_by: str = "system",
) -> dict:
    """Receive an open purchase order, restore stock on hand, and log DELIVERY transactions."""
    since_log_id = get_max_audit_log_id(conn)

    po = conn.execute(
        """
        -- Load purchase order before marking it RECEIVED
        SELECT po_id, supplier_id, status
        FROM purchase_order
        WHERE po_id = ?;
        """,
        (po_id,),
    ).fetchone()

    if po is None:
        raise ValueError(f"PO {po_id} not found")
    if po["status"] not in ("PENDING", "SENT"):
        raise ValueError(
            f"Cannot receive PO {po_id}: status is '{po['status']}' "
            f"(must be PENDING or SENT)"
        )

    items = conn.execute(
        """
        -- Fetch line items belonging to this purchase order
        SELECT po_item_id, product_id, quantity, unit_cost
        FROM po_item
        WHERE po_id = ?;
        """,
        (po_id,),
    ).fetchall()

    received_lines = []
    for item in items:
        pid = item["product_id"]
        qty = item["quantity"]

        conn.execute(
            """
            -- Log incoming delivery in stock_transaction history
            INSERT INTO stock_transaction (product_id, txn_type, quantity, reference_id)
            VALUES (?, 'DELIVERY', ?, ?);
            """,
            (pid, qty, po_id),
        )

        conn.execute(
            """
            -- Add received units back into stock on hand
            UPDATE stock
            SET quantity_on_hand = quantity_on_hand + ?,
                last_updated = datetime('now')
            WHERE product_id = ?;
            """,
            (qty, pid),
        )

        received_lines.append({"product_id": pid, "quantity": qty})

    conn.execute(
        """
        -- Mark purchase order status as RECEIVED
        UPDATE purchase_order
        SET status = 'RECEIVED',
            received_at = datetime('now')
        WHERE po_id = ?;
        """,
        (po_id,),
    )

    tag_audit_user(conn, since_log_id, changed_by)
    return {"po_id": po_id, "lines_received": received_lines}


def update_po_status(
    po_id: int,
    new_status: str,
    conn: sqlite3.Connection,
    changed_by: str = "system",
) -> dict:
    """Validate and apply a purchase order lifecycle status change."""
    since_log_id = get_max_audit_log_id(conn)

    po = conn.execute(
        """
        -- Read current purchase order status
        SELECT po_id, status
        FROM purchase_order
        WHERE po_id = ?;
        """,
        (po_id,),
    ).fetchone()

    if po is None:
        raise ValueError(f"PO {po_id} not found")

    current = po["status"]
    allowed = VALID_TRANSITIONS.get(current, [])

    if new_status not in allowed:
        raise ValueError(
            f"Invalid transition: {current} -> {new_status}. "
            f"Allowed: {allowed or 'none (terminal state)'}"
        )

    if new_status == "RECEIVED":
        return receive_po(po_id, conn, changed_by=changed_by)

    conn.execute(
        """
        -- Update purchase order status to SENT or CANCELLED
        UPDATE purchase_order
        SET status = ?
        WHERE po_id = ?;
        """,
        (new_status, po_id),
    )
    tag_audit_user(conn, since_log_id, changed_by)
    return {"po_id": po_id, "status": new_status}


def _generate_sku(conn: sqlite3.Connection, name: str) -> str:
    """Generate a simple unique SKU from product name when SKU is omitted."""
    letters = "".join(ch for ch in name.upper() if ch.isalnum())[:4] or "ITEM"
    row = conn.execute(
        """
        -- Find highest product_id to build a unique SKU suffix
        SELECT COALESCE(MAX(product_id), 0) + 1 AS next_id
        FROM product;
        """
    ).fetchone()
    candidate = f"{letters}-{row['next_id']:03d}"
    while conn.execute(
        "-- Check if generated SKU already exists\nSELECT 1 FROM product WHERE sku = ?;",
        (candidate,),
    ).fetchone():
        candidate = f"{letters}-{int(candidate.split('-')[-1]) + 1:03d}"
    return candidate


def create_product_with_stock(
    conn: sqlite3.Connection,
    name: str,
    unit_price: float,
    opening_stock: int = 0,
    reorder_level: int = 20,
    reorder_quantity: int = 50,
    category_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    sku: Optional[str] = None,
    changed_by: str = "system",
) -> dict:
    """Create a product, initialize stock, link supplier, log audit, and check auto-reorder."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Product name is required.")
    if unit_price <= 0:
        raise ValueError("Price must be greater than 0.")
    if opening_stock < 0:
        raise ValueError("Opening stock cannot be negative.")
    if reorder_level < 0:
        raise ValueError("Reorder level cannot be negative.")
    if reorder_quantity <= 0:
        raise ValueError("Reorder quantity must be greater than 0.")

    dup_name = conn.execute(
        """
        -- Reject duplicate product names (case-insensitive)
        SELECT product_id
        FROM product
        WHERE LOWER(name) = LOWER(?)
          AND is_active = 1;
        """,
        (clean_name,),
    ).fetchone()
    if dup_name is not None:
        raise ValueError(f"A product named '{clean_name}' already exists.")

    clean_sku = sku.strip() if sku and sku.strip() else _generate_sku(conn, clean_name)
    since_log_id = get_max_audit_log_id(conn)

    cur = conn.execute(
        """
        -- Insert the new product record
        INSERT INTO product (sku, name, category_id, unit_price, reorder_level, reorder_quantity, supplier_id)
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (clean_sku, clean_name, category_id, unit_price, reorder_level, reorder_quantity, supplier_id),
    )
    product_id = cur.lastrowid

    conn.execute(
        """
        -- Initialize the product stock row with the opening stock quantity
        INSERT INTO stock (product_id, quantity_on_hand, last_updated)
        VALUES (?, ?, datetime('now'));
        """,
        (product_id, opening_stock),
    )

    if opening_stock > 0:
        conn.execute(
            """
            -- Record opening stock as an ADJUSTMENT transaction
            INSERT INTO stock_transaction (product_id, txn_type, quantity)
            VALUES (?, 'ADJUSTMENT', ?);
            """,
            (product_id, opening_stock),
        )

    _ensure_product_supplier(product_id, supplier_id, unit_price, conn)

    po_id = None
    if opening_stock <= reorder_level:
        po_id = check_and_reorder(product_id, conn)

    tag_audit_user(conn, since_log_id, changed_by)
    return {"product_id": product_id, "sku": clean_sku, "po_created": po_id}


def update_product_full(
    conn: sqlite3.Connection,
    product_id: int,
    name: str,
    unit_price: float,
    stock_quantity: int,
    reorder_level: int,
    reorder_quantity: int,
    category_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    changed_by: str = "system",
) -> dict:
    """Update all product fields and stock (ADMIN only), log audit, and run auto-reorder check."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Product name is required.")
    if unit_price <= 0:
        raise ValueError("Price must be greater than 0.")
    if stock_quantity < 0:
        raise ValueError("Stock cannot be negative.")
    if reorder_level < 0:
        raise ValueError("Reorder level cannot be negative.")
    if reorder_quantity <= 0:
        raise ValueError("Reorder quantity must be greater than 0.")

    _get_product(product_id, conn)
    old_stock = _get_stock(product_id, conn)

    dup_name = conn.execute(
        """
        -- Ensure no other active product shares the updated name
        SELECT product_id
        FROM product
        WHERE LOWER(name) = LOWER(?)
          AND product_id != ?
          AND is_active = 1;
        """,
        (clean_name, product_id),
    ).fetchone()
    if dup_name is not None:
        raise ValueError(f"Another product named '{clean_name}' already exists.")

    since_log_id = get_max_audit_log_id(conn)

    conn.execute(
        """
        -- Update product details (ADMIN only)
        UPDATE product
        SET name = ?,
            category_id = ?,
            unit_price = ?,
            reorder_level = ?,
            reorder_quantity = ?,
            supplier_id = ?
        WHERE product_id = ?;
        """,
        (clean_name, category_id, unit_price, reorder_level, reorder_quantity, supplier_id, product_id),
    )

    _ensure_product_supplier(product_id, supplier_id, unit_price, conn)

    conn.execute(
        """
        -- Update product stock quantity
        UPDATE stock
        SET quantity_on_hand = ?,
            last_updated = datetime('now')
        WHERE product_id = ?;
        """,
        (stock_quantity, product_id),
    )

    delta = stock_quantity - old_stock
    if delta != 0:
        conn.execute(
            """
            -- Log stock adjustment difference in stock_transaction
            INSERT INTO stock_transaction (product_id, txn_type, quantity)
            VALUES (?, 'ADJUSTMENT', ?);
            """,
            (product_id, delta),
        )

    po_id = None
    if stock_quantity <= reorder_level:
        po_id = check_and_reorder(product_id, conn)

    tag_audit_user(conn, since_log_id, changed_by)
    return {"product_id": product_id, "quantity_on_hand": stock_quantity, "po_created": po_id}


def update_product_stock(
    conn: sqlite3.Connection,
    product_id: int,
    stock_quantity: int,
    changed_by: str = "system",
) -> dict:
    """Update stock quantity only (allowed for USER and ADMIN), log audit, and run auto-reorder."""
    if stock_quantity < 0:
        raise ValueError("Stock cannot be negative.")

    product = _get_product(product_id, conn)
    old_stock = _get_stock(product_id, conn)
    since_log_id = get_max_audit_log_id(conn)

    conn.execute(
        """
        -- Update stock quantity for a single product
        UPDATE stock
        SET quantity_on_hand = ?,
            last_updated = datetime('now')
        WHERE product_id = ?;
        """,
        (stock_quantity, product_id),
    )

    delta = stock_quantity - old_stock
    if delta != 0:
        conn.execute(
            """
            -- Log stock adjustment difference in stock_transaction
            INSERT INTO stock_transaction (product_id, txn_type, quantity)
            VALUES (?, 'ADJUSTMENT', ?);
            """,
            (product_id, delta),
        )

    po_id = None
    if stock_quantity <= product["reorder_level"]:
        po_id = check_and_reorder(product_id, conn)

    tag_audit_user(conn, since_log_id, changed_by)
    return {"product_id": product_id, "quantity_on_hand": stock_quantity, "po_created": po_id}


def delete_product(
    conn: sqlite3.Connection,
    product_id: int,
    changed_by: str = "system",
) -> dict:
    """Delete a product (ADMIN only), blocking if it appears in any purchase orders."""
    product = _get_product(product_id, conn)

    po_ref = conn.execute(
        """
        -- Check whether this product is referenced by any purchase order items
        SELECT COUNT(*) AS cnt
        FROM po_item
        WHERE product_id = ?;
        """,
        (product_id,),
    ).fetchone()

    if po_ref["cnt"] > 0:
        raise ProductHasPurchaseOrdersError(
            "This product has purchase order history and cannot be deleted.",
            product_id=product_id,
            po_count=po_ref["cnt"],
        )

    since_log_id = get_max_audit_log_id(conn)
    conn.execute(
        """
        -- Remove stock row so no orphaned low-stock alerts remain for the deleted product
        DELETE FROM stock
        WHERE product_id = ?;
        """,
        (product_id,),
    )
    conn.execute(
        """
        -- Delete product record (cascades remaining product_supplier and stock_transaction rows)
        DELETE FROM product
        WHERE product_id = ?;
        """,
        (product_id,),
    )
    tag_audit_user(conn, since_log_id, changed_by)
    conn.execute(
        """
        -- Log PRODUCT_DELETED in audit_log with product name, acting username, and timestamp
        INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by, changed_at)
        VALUES ('product', ?, 'PRODUCT_DELETED', ?, NULL, ?, datetime('now'));
        """,
        (product_id, f"name={product['name']},sku={product['sku']}", changed_by),
    )
    return {
        "deleted_product_id": product_id,
        "name": product["name"],
        "message": "Product deleted",
    }


def deactivate_product(
    conn: sqlite3.Connection,
    product_id: int,
    changed_by: str = "system",
) -> dict:
    """Soft-deactivate a product (is_active = 0) to preserve purchase order history and reports."""
    product = _get_product(product_id, conn)
    since_log_id = get_max_audit_log_id(conn)

    conn.execute(
        """
        -- Deactivate product so it is hidden from Products & Stock and auto-reorder
        UPDATE product
        SET is_active = 0
        WHERE product_id = ?;
        """,
        (product_id,),
    )
    tag_audit_user(conn, since_log_id, changed_by)
    conn.execute(
        """
        -- Log PRODUCT_DEACTIVATED in audit_log with product name, acting username, and timestamp
        INSERT INTO audit_log (table_name, record_id, action, old_value, new_value, changed_by, changed_at)
        VALUES ('product', ?, 'PRODUCT_DEACTIVATED', ?, 'is_active=0', ?, datetime('now'));
        """,
        (product_id, f"name={product['name']},sku={product['sku']},is_active=1", changed_by),
    )
    return {
        "deactivated_product_id": product_id,
        "name": product["name"],
        "message": "Product deactivated",
    }
