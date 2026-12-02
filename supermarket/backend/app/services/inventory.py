"""
app/services/inventory.py
=========================
All business logic for the Automated Inventory Reorder System.

Migrated from SQLite → MySQL (PyMySQL).
  • Placeholders : %s   (PyMySQL / DB-API 2.0 style)
  • Datetime     : NOW(), NOW() - INTERVAL n DAY
  • Row type     : plain dict  (PyMySQL DictCursor)

Key functions
-------------
record_sale(product_id, qty, conn)
    Insert a SALE transaction, decrement stock, then trigger
    reorder-check — all inside ONE transaction.

check_and_reorder(product_id, conn, strategy)
    If stock <= reorder_level AND no open PO exists → create PO.

receive_po(po_id, conn)
    Mark PO RECEIVED, insert DELIVERY transactions, update stock.

update_po_status(po_id, new_status, conn)
    Lifecycle guard: PENDING→SENT→RECEIVED, or *→CANCELLED.

Supplier-selection strategies
------------------------------
CHEAPEST       lowest unit_cost          (default)
FASTEST        lowest lead_time_days
MOST_RELIABLE  highest reliability_score
"""

import math
import logging
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class SupplierStrategy(str, Enum):
    CHEAPEST       = "CHEAPEST"
    FASTEST        = "FASTEST"
    MOST_RELIABLE  = "MOST_RELIABLE"


# Valid status transitions
_VALID_TRANSITIONS: dict[str, list[str]] = {
    "PENDING":   ["SENT", "CANCELLED"],
    "SENT":      ["RECEIVED", "CANCELLED"],
    "RECEIVED":  [],          # terminal
    "CANCELLED": [],          # terminal
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_stock(product_id: int, conn: Any) -> int:
    row = conn.execute(
        "SELECT quantity_on_hand FROM stock WHERE product_id = %s",
        (product_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"No stock row for product_id={product_id}")
    return row["quantity_on_hand"]


def _get_product(product_id: int, conn: Any) -> dict:
    row = conn.execute(
        "SELECT * FROM product WHERE product_id = %s AND is_active = 1",
        (product_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Product {product_id} not found or inactive")
    return row


def _select_supplier(
    product_id: int,
    strategy: SupplierStrategy,
    conn: Any,
) -> Optional[dict]:
    """
    Return the best product_supplier + supplier row for the given strategy.
    Returns None if no supplier is configured for this product.
    """
    order_clause = {
        SupplierStrategy.CHEAPEST:      "ps.unit_cost ASC",
        SupplierStrategy.FASTEST:       "su.lead_time_days ASC",
        SupplierStrategy.MOST_RELIABLE: "su.reliability_score DESC",
    }[strategy]

    return conn.execute(
        f"""
        SELECT ps.supplier_id,
               ps.unit_cost,
               su.name          AS supplier_name,
               su.lead_time_days,
               su.reliability_score,
               su.contact_email
        FROM   product_supplier ps
        JOIN   supplier su ON su.supplier_id = ps.supplier_id
        WHERE  ps.product_id = %s
        ORDER  BY {order_clause}
        LIMIT  1
        """,
        (product_id,)
    ).fetchone()


def _calc_order_qty(
    product_id:   int,
    product:      dict,
    supplier_row: dict,
    qty_on_hand:  int,
    conn:         Any,
) -> int:
    """
    Smart quantity formula:
        order_qty = CEIL(avg_daily_sales_30d * lead_time_days)
                    + safety_buffer
                    - qty_on_hand

    safety_buffer = CEIL(avg_daily_sales_30d * 7)   (one-week buffer)

    Falls back to product.reorder_quantity if no 30-day sales history.
    Always returns >= 1.
    """
    lead_time: int = supplier_row["lead_time_days"]

    row = conn.execute(
        """
        SELECT COALESCE(SUM(ABS(quantity)), 0) AS total_sold
        FROM   stock_transaction
        WHERE  product_id = %s
          AND  txn_type   = 'SALE'
          AND  created_at >= NOW() - INTERVAL 30 DAY
        """,
        (product_id,)
    ).fetchone()

    total_sold_30d: float = float(row["total_sold"]) if row else 0.0
    avg_daily: float = total_sold_30d / 30.0

    if avg_daily > 0:
        safety_buffer = math.ceil(avg_daily * 7)
        qty = math.ceil(avg_daily * lead_time) + safety_buffer - qty_on_hand
    else:
        # No history — fall back to catalogue default
        qty = product["reorder_quantity"]

    return max(1, qty)


def _open_po_exists(product_id: int, conn: Any) -> bool:
    """
    Return True if there is already a PENDING or SENT PO that
    contains this product. This is the duplicate-order guard.
    """
    row = conn.execute(
        """
        SELECT 1
        FROM   po_item  pi
        JOIN   purchase_order po ON po.po_id = pi.po_id
        WHERE  pi.product_id = %s
          AND  po.status IN ('PENDING', 'SENT')
        LIMIT  1
        """,
        (product_id,)
    ).fetchone()
    return row is not None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def record_sale(
    product_id: int,
    qty: int,
    conn: Any,
    strategy: SupplierStrategy = SupplierStrategy.CHEAPEST,
) -> dict:
    """
    Record a sale and trigger the reorder flow if needed.
    All work runs inside the SAME connection/transaction — the
    caller is responsible for commit/rollback.

    Returns a dict with sale info and whether a PO was created.
    """
    if qty <= 0:
        raise ValueError("Sale quantity must be positive")

    product     = _get_product(product_id, conn)
    qty_on_hand = _get_stock(product_id, conn)

    if qty > qty_on_hand:
        raise ValueError(
            f"INSUFFICIENT_STOCK: only {qty_on_hand} units available "
            f"for product_id={product_id}, requested {qty}"
        )

    # 1. Insert sale transaction (negative = outgoing)
    conn.execute(
        """
        INSERT INTO stock_transaction(product_id, txn_type, quantity)
        VALUES (%s, 'SALE', %s)
        """,
        (product_id, -qty)
    )

    # 2. Decrement stock (the DB trigger will reject negative via SIGNAL)
    new_qty = qty_on_hand - qty
    conn.execute(
        """
        UPDATE stock
        SET    quantity_on_hand = %s,
               last_updated     = NOW()
        WHERE  product_id = %s
        """,
        (new_qty, product_id)
    )

    # 3. Check reorder
    po_id = None
    if new_qty <= product["reorder_level"]:
        po_id = check_and_reorder(product_id, conn, strategy)

    return {
        "product_id":    product_id,
        "sku":           product["sku"],
        "qty_sold":      qty,
        "qty_remaining": new_qty,
        "po_created":    po_id,
    }


def check_and_reorder(
    product_id: int,
    conn: Any,
    strategy: SupplierStrategy = SupplierStrategy.CHEAPEST,
) -> Optional[int]:
    """
    Core reorder logic:
    1. Guard: if open PO already exists → skip (no duplicate orders).
    2. Select best supplier by strategy.
    3. Calculate smart quantity.
    4. Create purchase_order + po_item.
    5. Log (simulated) email notification.

    Returns po_id if a PO was created, else None.
    """
    if _open_po_exists(product_id, conn):
        logger.info("Reorder skipped — open PO already exists for product %d", product_id)
        return None

    product      = _get_product(product_id, conn)
    qty_on_hand  = _get_stock(product_id, conn)
    supplier_row = _select_supplier(product_id, strategy, conn)

    if supplier_row is None:
        logger.warning("No supplier configured for product %d — cannot reorder", product_id)
        return None

    order_qty = _calc_order_qty(product_id, product, supplier_row, qty_on_hand, conn)
    unit_cost = supplier_row["unit_cost"]
    lead_days = supplier_row["lead_time_days"]
    expected  = (datetime.now(timezone.utc) + timedelta(days=lead_days)).strftime("%Y-%m-%d")

    # Create PO
    cur = conn.execute(
        """
        INSERT INTO purchase_order(supplier_id, status, expected_date, is_auto_generated)
        VALUES (%s, 'PENDING', %s, 1)
        """,
        (supplier_row["supplier_id"], expected)
    )
    po_id = cur.lastrowid

    # Create PO line item
    conn.execute(
        """
        INSERT INTO po_item(po_id, product_id, quantity, unit_cost)
        VALUES (%s, %s, %s, %s)
        """,
        (po_id, product_id, order_qty, unit_cost)
    )

    # Simulated email notification
    logger.info(
        "[EMAIL] PO #%d sent to %s (%s) — %d × %s @ $%.2f ea. "
        "Expected delivery: %s",
        po_id,
        supplier_row["supplier_name"],
        supplier_row["contact_email"] or "no email",
        order_qty,
        product["name"],
        unit_cost,
        expected,
    )

    return po_id


def receive_po(po_id: int, conn: Any) -> dict:
    """
    Mark PO as RECEIVED:
    1. Validate status transition.
    2. For each po_item, insert a DELIVERY transaction and update stock.
    3. Set received_at = NOW() on the PO.

    Returns summary of what was received.
    """
    po = conn.execute(
        "SELECT * FROM purchase_order WHERE po_id = %s", (po_id,)
    ).fetchone()

    if po is None:
        raise ValueError(f"PO {po_id} not found")
    if po["status"] not in ("PENDING", "SENT"):
        raise ValueError(
            f"Cannot receive PO {po_id}: status is '{po['status']}' "
            f"(must be PENDING or SENT)"
        )

    items = conn.execute(
        "SELECT * FROM po_item WHERE po_id = %s", (po_id,)
    ).fetchall()

    received_lines = []
    for item in items:
        pid = item["product_id"]
        qty = item["quantity"]

        # Insert DELIVERY transaction
        conn.execute(
            """
            INSERT INTO stock_transaction(product_id, txn_type, quantity, reference_id)
            VALUES (%s, 'DELIVERY', %s, %s)
            """,
            (pid, qty, po_id)
        )

        # Increase stock
        conn.execute(
            """
            UPDATE stock
            SET    quantity_on_hand = quantity_on_hand + %s,
                   last_updated     = NOW()
            WHERE  product_id = %s
            """,
            (qty, pid)
        )

        received_lines.append({"product_id": pid, "quantity": qty})

    # Mark PO received
    conn.execute(
        """
        UPDATE purchase_order
        SET    status      = 'RECEIVED',
               received_at = NOW()
        WHERE  po_id = %s
        """,
        (po_id,)
    )

    return {"po_id": po_id, "lines_received": received_lines}


def update_po_status(
    po_id: int,
    new_status: str,
    conn: Any,
) -> dict:
    """
    Advance the PO lifecycle with validation.
    Valid transitions:
        PENDING  → SENT | CANCELLED
        SENT     → RECEIVED | CANCELLED
        RECEIVED → (terminal)
        CANCELLED → (terminal)

    'RECEIVED' uses receive_po() internally so stock is updated.
    """
    po = conn.execute(
        "SELECT * FROM purchase_order WHERE po_id = %s", (po_id,)
    ).fetchone()

    if po is None:
        raise ValueError(f"PO {po_id} not found")

    current = po["status"]
    allowed = _VALID_TRANSITIONS.get(current, [])

    if new_status not in allowed:
        raise ValueError(
            f"Invalid transition: {current} → {new_status}. "
            f"Allowed: {allowed or 'none (terminal state)'}"
        )

    if new_status == "RECEIVED":
        return receive_po(po_id, conn)

    conn.execute(
        "UPDATE purchase_order SET status = %s WHERE po_id = %s",
        (new_status, po_id)
    )
    return {"po_id": po_id, "status": new_status}
