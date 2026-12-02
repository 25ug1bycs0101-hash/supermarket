<<<<<<< HEAD
"""Inventory, sales, and automated reorder service using simple parameterized SQL."""

import logging
import math
import sqlite3
from typing import Any, Optional

logger = logging.getLogger("inventory.reorder")

VALID_STRATEGIES = ("CHEAPEST", "FASTEST", "MOST_RELIABLE")

# Separate explicit queries for each supplier selection strategy (no dynamic SQL strings).
SUPPLIER_STRATEGY_QUERIES = {
    "CHEAPEST": """
        -- Choose the cheapest supplier for a product
        SELECT
            sup.supplier_id,
            sup.name AS supplier_name,
            sup.contact_email,
            sup.reliability_score,
            ps.unit_cost,
            ps.lead_time_days
        FROM product_supplier ps
        INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY ps.unit_cost ASC, ps.lead_time_days ASC, sup.reliability_score DESC
        LIMIT 1;
    """,
    "FASTEST": """
        -- Choose the fastest supplier for a product (shortest lead time)
        SELECT
            sup.supplier_id,
            sup.name AS supplier_name,
            sup.contact_email,
            sup.reliability_score,
            ps.unit_cost,
            ps.lead_time_days
        FROM product_supplier ps
        INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY ps.lead_time_days ASC, ps.unit_cost ASC, sup.reliability_score DESC
        LIMIT 1;
    """,
    "MOST_RELIABLE": """
        -- Choose the most reliable supplier for a product
        SELECT
            sup.supplier_id,
            sup.name AS supplier_name,
            sup.contact_email,
            sup.reliability_score,
            ps.unit_cost,
            ps.lead_time_days
        FROM product_supplier ps
        INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY sup.reliability_score DESC, ps.unit_cost ASC, ps.lead_time_days ASC
        LIMIT 1;
    """,
}


class InventoryError(Exception):
    """Base application error."""


class NotFoundError(InventoryError):
    """Raised when a requested record does not exist."""


class InsufficientStockError(InventoryError):
    """Raised when a sale exceeds available stock."""


class ValidationError(InventoryError):
    """Raised when business validation fails."""


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert sqlite3.Row objects to plain Python dicts."""
    return [dict(row) for row in rows]


def calculate_order_quantity(
    total_sold_30d: int,
    lead_time_days: int,
    quantity_on_hand: int,
    reorder_quantity: int,
) -> int:
    """Calculate reorder quantity from 30-day average daily demand and lead time.

    Formula:
      order_qty = ceil(avg_daily_30d * lead_time_days) + ceil(avg_daily_30d * 7) - quantity_on_hand
    Fallback with no sales history: product.reorder_quantity. Minimum 1.
    """
    if total_sold_30d > 0:
        avg_daily_30d = total_sold_30d / 30.0
        # Demand expected while waiting for delivery + 7-day safety buffer - stock left on hand
        lead_time_demand = math.ceil(avg_daily_30d * lead_time_days)
        safety_stock = math.ceil(avg_daily_30d * 7)
        order_qty = lead_time_demand + safety_stock - quantity_on_hand
    else:
        # Fallback when the product has no sales history in the last 30 days
        order_qty = reorder_quantity

    return max(1, order_qty)


def process_sale(
    conn: sqlite3.Connection,
    product_id: int,
    qty: int,
    strategy: str = "CHEAPEST",
    reference_note: Optional[str] = None,
) -> dict[str, Any]:
    """Execute the 5-step sale and automated reorder flow inside one atomic transaction."""
    if qty <= 0:
        raise ValidationError("Sale quantity must be greater than 0.")
    if strategy not in VALID_STRATEGIES:
        raise ValidationError(f"Strategy must be one of {VALID_STRATEGIES}.")

    try:
        # Step 1: Load the product and check that it exists and is active.
        product_row = conn.execute(
            """
            -- Find active product details and current stock level
            SELECT
                p.product_id,
                p.sku,
                p.name,
                p.unit_price,
                p.reorder_level,
                p.reorder_quantity,
                p.is_active,
                s.quantity_on_hand
            FROM product p
            INNER JOIN stock s ON s.product_id = p.product_id
            WHERE p.product_id = ?;
            """,
            (product_id,),
        ).fetchone()

        if product_row is None or product_row["is_active"] == 0:
            raise NotFoundError(f"Product with id {product_id} was not found.")

        # Step 2: Atomically deduct stock so two concurrent sales cannot make stock negative.
        deduct_cur = conn.execute(
            """
            -- Deduct stock only if enough quantity is currently available
            UPDATE stock
            SET quantity_on_hand = quantity_on_hand - ?,
                last_updated = datetime('now')
            WHERE product_id = ?
              AND quantity_on_hand >= ?;
            """,
            (qty, product_id, qty),
        )

        if deduct_cur.rowcount == 0:
            current = conn.execute(
                """
                -- Read current available stock for a clear oversell error message
                SELECT quantity_on_hand
                FROM stock
                WHERE product_id = ?;
                """,
                (product_id,),
            ).fetchone()
            available = current["quantity_on_hand"] if current else 0
            conn.rollback()
            raise InsufficientStockError(
                f"Insufficient stock for {product_row['name']}: "
                f"requested {qty}, only {available} available."
            )

        # Read the updated stock quantity after deduction.
        updated_stock = conn.execute(
            """
            -- Fetch updated stock quantity after deduction
            SELECT quantity_on_hand
            FROM stock
            WHERE product_id = ?;
            """,
            (product_id,),
        ).fetchone()
        new_qty = updated_stock["quantity_on_hand"]

        note = reference_note or f"POS sale of {qty} unit(s)"
        tx_cur = conn.execute(
            """
            -- Record the sale in stock_transaction history
            INSERT INTO stock_transaction (product_id, tx_type, quantity, reference_note)
            VALUES (?, 'SALE', ?, ?);
            """,
            (product_id, qty, note),
        )
        tx_id = tx_cur.lastrowid

        result: dict[str, Any] = {
            "tx_id": tx_id,
            "product_id": product_id,
            "product_name": product_row["name"],
            "sku": product_row["sku"],
            "qty_sold": qty,
            "remaining_stock": new_qty,
            "reorder_level": product_row["reorder_level"],
            "reorder_triggered": False,
            "duplicate_po_skipped": False,
            "purchase_order": None,
            "simulated_email": None,
            "message": f"Sold {qty} x {product_row['name']}. Remaining stock: {new_qty}.",
        }

        # Step 3: Check whether remaining stock is at or below reorder_level.
        if new_qty <= product_row["reorder_level"]:
            # Step 4: Duplicate guard - skip if an open PO (PENDING or SENT) already exists.
            existing_po = conn.execute(
                """
                -- Check if an open purchase order already exists for this product
                SELECT po.po_id, po.status
                FROM purchase_order po
                INNER JOIN po_item pi ON pi.po_id = po.po_id
                WHERE pi.product_id = ?
                  AND po.status IN ('PENDING', 'SENT')
                LIMIT 1;
                """,
                (product_id,),
            ).fetchone()

            if existing_po is not None:
                result["duplicate_po_skipped"] = True
                result["message"] = (
                    f"Sold {qty} x {product_row['name']}. Remaining stock: {new_qty}. "
                    f"Skipped reorder because PO #{existing_po['po_id']} "
                    f"({existing_po['status']}) is already open."
                )
            else:
                # Step 5: Pick supplier by strategy, calculate order qty, create PO + item, log email.
                supplier = conn.execute(
                    SUPPLIER_STRATEGY_QUERIES[strategy],
                    (product_id,),
                ).fetchone()

                if supplier is None:
                    result["message"] = (
                        f"Sold {qty} x {product_row['name']}. Remaining stock: {new_qty} "
                        f"(low stock, but no supplier is linked to this product)."
                    )
                else:
                    sales_row = conn.execute(
                        """
                        -- Find total units sold for this product in the last 30 days
                        SELECT COALESCE(SUM(st.quantity), 0) AS total_sold_30d
                        FROM stock_transaction st
                        WHERE st.product_id = ?
                          AND st.tx_type = 'SALE'
                          AND st.created_at >= datetime('now', '-30 days');
                        """,
                        (product_id,),
                    ).fetchone()
                    total_sold_30d = sales_row["total_sold_30d"]

                    order_qty = calculate_order_quantity(
                        total_sold_30d=total_sold_30d,
                        lead_time_days=supplier["lead_time_days"],
                        quantity_on_hand=new_qty,
                        reorder_quantity=product_row["reorder_quantity"],
                    )
                    unit_cost = float(supplier["unit_cost"])
                    line_total = round(order_qty * unit_cost, 2)

                    email_message = (
                        f"SIMULATED EMAIL TO {supplier['contact_email']}: "
                        f"Requesting {order_qty} x {product_row['name']} "
                        f"(SKU: {product_row['sku']}) at ${unit_cost:.2f}/unit "
                        f"(Total: ${line_total:.2f}, Lead time: {supplier['lead_time_days']}d, "
                        f"Strategy: {strategy})"
                    )
                    logger.info(email_message)

                    po_cur = conn.execute(
                        """
                        -- Create a new PENDING purchase order for the chosen supplier
                        INSERT INTO purchase_order
                            (supplier_id, status, strategy_used, total_cost, email_log)
                        VALUES (?, 'PENDING', ?, ?, ?);
                        """,
                        (supplier["supplier_id"], strategy, line_total, email_message),
                    )
                    po_id = po_cur.lastrowid

                    conn.execute(
                        """
                        -- Add the product line item to the newly created purchase order
                        INSERT INTO po_item (po_id, product_id, ordered_qty, unit_cost, line_total)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (po_id, product_id, order_qty, unit_cost, line_total),
                    )

                    result["reorder_triggered"] = True
                    result["simulated_email"] = email_message
                    result["purchase_order"] = {
                        "po_id": po_id,
                        "supplier_id": supplier["supplier_id"],
                        "supplier_name": supplier["supplier_name"],
                        "strategy_used": strategy,
                        "status": "PENDING",
                        "ordered_qty": order_qty,
                        "unit_cost": unit_cost,
                        "total_cost": line_total,
                    }
                    result["message"] = (
                        f"Sold {qty} x {product_row['name']}. Remaining stock: {new_qty}. "
                        f"Created PO #{po_id} for {order_qty} units from "
                        f"{supplier['supplier_name']} ({strategy})."
                    )

        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise


def receive_purchase_order(conn: sqlite3.Connection, po_id: int) -> dict[str, Any]:
    """Receive an open PO, restore stock quantities, and log RESTOCK transactions."""
    try:
        po = conn.execute(
            """
            -- Find purchase order details before receiving
            SELECT po.po_id, po.supplier_id, po.status, po.total_cost, sup.name AS supplier_name
            FROM purchase_order po
            INNER JOIN supplier sup ON sup.supplier_id = po.supplier_id
            WHERE po.po_id = ?;
            """,
            (po_id,),
        ).fetchone()

        if po is None:
            raise NotFoundError(f"Purchase order #{po_id} was not found.")
        if po["status"] not in ("PENDING", "SENT"):
            raise ValidationError(
                f"Purchase order #{po_id} cannot be received because status is {po['status']}."
            )

        items = conn.execute(
            """
            -- Fetch all line items for this purchase order
            SELECT pi.product_id, pi.ordered_qty, p.name AS product_name
            FROM po_item pi
            INNER JOIN product p ON p.product_id = pi.product_id
            WHERE pi.po_id = ?;
            """,
            (po_id,),
        ).fetchall()

        restocked_items: list[dict[str, Any]] = []
        for item in items:
            conn.execute(
                """
                -- Add received quantity back to stock on hand
                UPDATE stock
                SET quantity_on_hand = quantity_on_hand + ?,
                    last_updated = datetime('now')
                WHERE product_id = ?;
                """,
                (item["ordered_qty"], item["product_id"]),
            )
            conn.execute(
                """
                -- Log incoming restock in stock_transaction history
                INSERT INTO stock_transaction (product_id, tx_type, quantity, reference_note)
                VALUES (?, 'RESTOCK', ?, ?);
                """,
                (item["product_id"], item["ordered_qty"], f"Received PO #{po_id}"),
            )
            restocked_items.append(
                {
                    "product_id": item["product_id"],
                    "product_name": item["product_name"],
                    "added_qty": item["ordered_qty"],
                }
            )

        conn.execute(
            """
            -- Mark purchase order as RECEIVED
            UPDATE purchase_order
            SET status = 'RECEIVED',
                received_at = datetime('now')
            WHERE po_id = ?;
            """,
            (po_id,),
        )
        conn.commit()

        return {
            "po_id": po_id,
            "status": "RECEIVED",
            "supplier_name": po["supplier_name"],
            "restocked_items": restocked_items,
            "message": f"PO #{po_id} received and stock updated.",
        }
    except Exception:
        conn.rollback()
        raise


def update_po_status(conn: sqlite3.Connection, po_id: int, target_status: str) -> dict[str, Any]:
    """Transition an open purchase order to SENT or CANCELLED."""
    if target_status not in ("SENT", "CANCELLED"):
        raise ValidationError("Target status must be SENT or CANCELLED.")

    try:
        po = conn.execute(
            """
            -- Fetch current purchase order status
            SELECT po_id, status
            FROM purchase_order
            WHERE po_id = ?;
            """,
            (po_id,),
        ).fetchone()

        if po is None:
            raise NotFoundError(f"Purchase order #{po_id} was not found.")

        if target_status == "SENT" and po["status"] != "PENDING":
            raise ValidationError(
                f"Only PENDING purchase orders can be marked SENT (current: {po['status']})."
            )
        if target_status == "CANCELLED" and po["status"] not in ("PENDING", "SENT"):
            raise ValidationError(
                f"Purchase order #{po_id} cannot be cancelled because status is {po['status']}."
            )

        conn.execute(
            """
            -- Update purchase order status
            UPDATE purchase_order
            SET status = ?
            WHERE po_id = ?;
            """,
            (target_status, po_id),
        )
        conn.commit()
        return {
            "po_id": po_id,
            "status": target_status,
            "message": f"PO #{po_id} updated to {target_status}.",
        }
    except Exception:
        conn.rollback()
        raise


def list_categories(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all product categories sorted alphabetically."""
    rows = conn.execute(
        """
        -- List all product categories
        SELECT category_id, name, description
        FROM category
        ORDER BY name ASC;
        """
    ).fetchall()
    return _rows_to_dicts(rows)


def list_products(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all active products with category name and current stock."""
    rows = conn.execute(
        """
        -- List all active products along with category and current stock
        SELECT
            p.product_id,
            p.sku,
            p.name,
            p.category_id,
            c.name AS category_name,
            p.unit_price,
            p.reorder_level,
            p.reorder_quantity,
            p.is_active,
            s.quantity_on_hand,
            s.last_updated
        FROM product p
        INNER JOIN category c ON c.category_id = p.category_id
        INNER JOIN stock s    ON s.product_id = p.product_id
        WHERE p.is_active = 1
        ORDER BY p.product_id ASC;
        """
    ).fetchall()
    return _rows_to_dicts(rows)


def get_product(conn: sqlite3.Connection, product_id: int) -> dict[str, Any]:
    """Return a single product with category, stock, and linked suppliers."""
    row = conn.execute(
        """
        -- Fetch one product with its category and stock quantity
        SELECT
            p.product_id,
            p.sku,
            p.name,
            p.category_id,
            c.name AS category_name,
            p.unit_price,
            p.reorder_level,
            p.reorder_quantity,
            p.is_active,
            s.quantity_on_hand,
            s.last_updated
        FROM product p
        INNER JOIN category c ON c.category_id = p.category_id
        INNER JOIN stock s    ON s.product_id = p.product_id
        WHERE p.product_id = ?;
        """,
        (product_id,),
    ).fetchone()
    if row is None:
        raise NotFoundError(f"Product with id {product_id} was not found.")

    suppliers = conn.execute(
        """
        -- List suppliers linked to this product with unit cost and lead time
        SELECT
            sup.supplier_id,
            sup.name AS supplier_name,
            sup.contact_email,
            sup.reliability_score,
            ps.unit_cost,
            ps.lead_time_days,
            ps.is_preferred
        FROM product_supplier ps
        INNER JOIN supplier sup ON sup.supplier_id = ps.supplier_id
        WHERE ps.product_id = ?
        ORDER BY ps.unit_cost ASC;
        """,
        (product_id,),
    ).fetchall()

    product_dict = dict(row)
    product_dict["suppliers"] = _rows_to_dicts(suppliers)
    return product_dict


def create_product(
    conn: sqlite3.Connection,
    sku: str,
    name: str,
    category_id: int,
    unit_price: float,
    reorder_level: int = 10,
    reorder_quantity: int = 25,
    initial_stock: int = 0,
) -> dict[str, Any]:
    """Insert a new product and its initial stock row in one transaction."""
    try:
        cur = conn.execute(
            """
            -- Create a new product record
            INSERT INTO product (sku, name, category_id, unit_price, reorder_level, reorder_quantity)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (sku.strip(), name.strip(), category_id, unit_price, reorder_level, reorder_quantity),
        )
        product_id = cur.lastrowid

        conn.execute(
            """
            -- Create the initial stock record for the new product
            INSERT INTO stock (product_id, quantity_on_hand)
            VALUES (?, ?);
            """,
            (product_id, initial_stock),
        )

        if initial_stock > 0:
            conn.execute(
                """
                -- Record opening stock as an initial adjustment transaction
                INSERT INTO stock_transaction (product_id, tx_type, quantity, reference_note)
                VALUES (?, 'ADJUSTMENT', ?, 'Initial stock on product creation');
                """,
                (product_id, initial_stock),
            )

        conn.commit()
        return get_product(conn, product_id)
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ValidationError(f"Could not create product: {exc}") from exc
    except Exception:
        conn.rollback()
        raise


def update_stock_quantity(
    conn: sqlite3.Connection,
    product_id: int,
    new_quantity: int,
    reference_note: str = "Manual stock adjustment",
) -> dict[str, Any]:
    """Set a product's stock quantity directly and log the difference."""
    if new_quantity < 0:
        raise ValidationError("Stock quantity cannot be negative.")

    try:
        current = conn.execute(
            """
            -- Read current stock before adjustment
            SELECT quantity_on_hand
            FROM stock
            WHERE product_id = ?;
            """,
            (product_id,),
        ).fetchone()
        if current is None:
            raise NotFoundError(f"Product with id {product_id} was not found.")

        old_qty = current["quantity_on_hand"]
        diff = abs(new_quantity - old_qty)

        conn.execute(
            """
            -- Update stock quantity to the specified non-negative value
            UPDATE stock
            SET quantity_on_hand = ?,
                last_updated = datetime('now')
            WHERE product_id = ?;
            """,
            (new_quantity, product_id),
        )

        if diff > 0:
            conn.execute(
                """
                -- Record stock adjustment amount in stock_transaction
                INSERT INTO stock_transaction (product_id, tx_type, quantity, reference_note)
                VALUES (?, 'ADJUSTMENT', ?, ?);
                """,
                (product_id, diff, f"{reference_note} ({old_qty} -> {new_quantity})"),
            )

        conn.commit()
        return get_product(conn, product_id)
    except Exception:
        conn.rollback()
        raise


def list_suppliers(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return all suppliers with their supplied products."""
    suppliers = _rows_to_dicts(
        conn.execute(
            """
            -- List all suppliers ordered by name
            SELECT supplier_id, name, contact_email, phone, reliability_score, created_at
            FROM supplier
            ORDER BY name ASC;
            """
        ).fetchall()
    )

    links = _rows_to_dicts(
        conn.execute(
            """
            -- List product-supplier offers joined with product details
            SELECT
                ps.product_supplier_id,
                ps.supplier_id,
                ps.product_id,
                p.sku,
                p.name AS product_name,
                ps.unit_cost,
                ps.lead_time_days,
                ps.is_preferred
            FROM product_supplier ps
            INNER JOIN product p ON p.product_id = ps.product_id
            ORDER BY p.name ASC;
            """
        ).fetchall()
    )

    links_by_supplier: dict[int, list[dict[str, Any]]] = {}
    for link in links:
        links_by_supplier.setdefault(link["supplier_id"], []).append(link)

    for sup in suppliers:
        sup["products"] = links_by_supplier.get(sup["supplier_id"], [])

    return suppliers


def create_supplier(
    conn: sqlite3.Connection,
    name: str,
    contact_email: str,
    phone: Optional[str] = None,
    reliability_score: float = 0.90,
) -> dict[str, Any]:
    """Create a new supplier record."""
    try:
        cur = conn.execute(
            """
            -- Insert a new supplier
            INSERT INTO supplier (name, contact_email, phone, reliability_score)
            VALUES (?, ?, ?, ?);
            """,
            (name.strip(), contact_email.strip(), phone, reliability_score),
        )
        conn.commit()
        row = conn.execute(
            """
            -- Fetch newly created supplier
            SELECT supplier_id, name, contact_email, phone, reliability_score, created_at
            FROM supplier
            WHERE supplier_id = ?;
            """,
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ValidationError(f"Could not create supplier: {exc}") from exc


def link_product_supplier(
    conn: sqlite3.Connection,
    product_id: int,
    supplier_id: int,
    unit_cost: float,
    lead_time_days: int,
    is_preferred: int = 0,
) -> dict[str, Any]:
    """Create a product-supplier pricing and lead-time link."""
    try:
        cur = conn.execute(
            """
            -- Link a product to a supplier with wholesale cost and lead time
            INSERT INTO product_supplier
                (product_id, supplier_id, unit_cost, lead_time_days, is_preferred)
            VALUES (?, ?, ?, ?, ?);
            """,
            (product_id, supplier_id, unit_cost, lead_time_days, is_preferred),
        )
        conn.commit()
        row = conn.execute(
            """
            -- Fetch newly created product-supplier link
            SELECT product_supplier_id, product_id, supplier_id, unit_cost, lead_time_days, is_preferred
            FROM product_supplier
            WHERE product_supplier_id = ?;
            """,
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise ValidationError(f"Could not link product and supplier: {exc}") from exc


def list_purchase_orders(
    conn: sqlite3.Connection,
    status: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Return purchase orders (optionally filtered by status) with line items."""
    if status and status != "ALL":
        po_rows = conn.execute(
            """
            -- List purchase orders matching a specific status
            SELECT
                po.po_id,
                po.supplier_id,
                sup.name AS supplier_name,
                sup.contact_email,
                po.status,
                po.strategy_used,
                po.total_cost,
                po.email_log,
                po.created_at,
                po.received_at
            FROM purchase_order po
            INNER JOIN supplier sup ON sup.supplier_id = po.supplier_id
            WHERE po.status = ?
            ORDER BY po.po_id DESC;
            """,
            (status,),
        ).fetchall()
    else:
        po_rows = conn.execute(
            """
            -- List all purchase orders newest first
            SELECT
                po.po_id,
                po.supplier_id,
                sup.name AS supplier_name,
                sup.contact_email,
                po.status,
                po.strategy_used,
                po.total_cost,
                po.email_log,
                po.created_at,
                po.received_at
            FROM purchase_order po
            INNER JOIN supplier sup ON sup.supplier_id = po.supplier_id
            ORDER BY po.po_id DESC;
            """
        ).fetchall()

    orders = _rows_to_dicts(po_rows)
    if not orders:
        return []

    item_rows = _rows_to_dicts(
        conn.execute(
            """
            -- Fetch line items with product details for purchase orders
            SELECT
                pi.po_item_id,
                pi.po_id,
                pi.product_id,
                p.sku,
                p.name AS product_name,
                pi.ordered_qty,
                pi.unit_cost,
                pi.line_total
            FROM po_item pi
            INNER JOIN product p ON p.product_id = pi.product_id
            ORDER BY pi.po_item_id ASC;
            """
        ).fetchall()
    )

    items_by_po: dict[int, list[dict[str, Any]]] = {}
    for item in item_rows:
        items_by_po.setdefault(item["po_id"], []).append(item)

    for order in orders:
        order["items"] = items_by_po.get(order["po_id"], [])

    return orders


def list_recent_transactions(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent stock transactions with product details."""
    rows = conn.execute(
        """
        -- List recent stock transactions joined with product names
        SELECT
            st.tx_id,
            st.product_id,
            p.sku,
            p.name AS product_name,
            st.tx_type,
            st.quantity,
            st.reference_note,
            st.created_at
        FROM stock_transaction st
        INNER JOIN product p ON p.product_id = st.product_id
        ORDER BY st.tx_id DESC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()
    return _rows_to_dicts(rows)


def list_recent_sales(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent SALE transactions."""
    rows = conn.execute(
        """
        -- List recent sales transactions
        SELECT
            st.tx_id,
            st.product_id,
            p.sku,
            p.name AS product_name,
            st.quantity,
            ROUND(st.quantity * p.unit_price, 2) AS sale_amount,
            st.reference_note,
            st.created_at
        FROM stock_transaction st
        INNER JOIN product p ON p.product_id = st.product_id
        WHERE st.tx_type = 'SALE'
        ORDER BY st.tx_id DESC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()
    return _rows_to_dicts(rows)


def get_low_stock_report(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Query the v_low_stock SQL view."""
    rows = conn.execute(
        """
        -- Read low-stock products from the v_low_stock view
        SELECT * FROM v_low_stock;
        """
    ).fetchall()
    return _rows_to_dicts(rows)


def get_product_movement_report(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Query the v_product_movement SQL view."""
    rows = conn.execute(
        """
        -- Read 30-day fast/slow product movement from the v_product_movement view
        SELECT * FROM v_product_movement;
        """
    ).fetchall()
    return _rows_to_dicts(rows)


def get_supplier_performance_report(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Query the v_supplier_performance SQL view."""
    rows = conn.execute(
        """
        -- Read supplier KPIs from the v_supplier_performance view
        SELECT * FROM v_supplier_performance;
        """
    ).fetchall()
    return _rows_to_dicts(rows)


def get_monthly_summary_report(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Query the v_monthly_summary SQL view."""
    rows = conn.execute(
        """
        -- Read monthly sales and restock totals from the v_monthly_summary view
        SELECT * FROM v_monthly_summary;
        """
    ).fetchall()
    return _rows_to_dicts(rows)


def get_audit_logs(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    """Return latest trigger-generated entries from audit_log."""
    rows = conn.execute(
        """
        -- List most recent database trigger audit log entries
        SELECT log_id, table_name, record_id, action, old_value, new_value, created_at
        FROM audit_log
        ORDER BY log_id DESC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()
    return _rows_to_dicts(rows)


def get_dashboard_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return KPI counts and summary lists for the main dashboard."""
    kpis_row = conn.execute(
        """
        -- Count active products and compute total inventory retail value
        SELECT
            COUNT(p.product_id) AS total_products,
            COALESCE(SUM(s.quantity_on_hand), 0) AS total_units,
            ROUND(COALESCE(SUM(s.quantity_on_hand * p.unit_price), 0), 2) AS inventory_value
        FROM product p
        INNER JOIN stock s ON s.product_id = p.product_id
        WHERE p.is_active = 1;
        """
    ).fetchone()

    open_po_row = conn.execute(
        """
        -- Count open purchase orders (PENDING or SENT)
        SELECT COUNT(*) AS open_po_count
        FROM purchase_order
        WHERE status IN ('PENDING', 'SENT');
        """
    ).fetchone()

    low_stock = get_low_stock_report(conn)

    return {
        "total_products": kpis_row["total_products"],
        "total_units": kpis_row["total_units"],
        "inventory_value": kpis_row["inventory_value"],
        "low_stock_count": len(low_stock),
        "open_po_count": open_po_row["open_po_count"],
        "low_stock": low_stock,
        "products": list_products(conn),
        "recent_orders": list_purchase_orders(conn)[:6],
        "recent_transactions": list_recent_transactions(conn, limit=8),
    }
=======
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
        "SELECT quantity_on_hand FROM stock WHERE product_id = %s FOR UPDATE",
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

    product = _get_product(product_id, conn)

    # 1. Atomic conditional UPDATE (prevents race conditions / lost updates):
    #    InnoDB takes an exclusive row lock (X-lock) on this stock row and evaluates
    #    `quantity_on_hand >= qty` inside the same statement as the decrement.
    #    Concurrent cashiers serialize on the row lock instead of reading stale stock.
    #    Updating `stock` also fires the `trg_stock_no_negative` (BEFORE UPDATE) and
    #    `trg_audit_stock_update` (AFTER UPDATE) database triggers automatically.
    update = conn.execute(
        """
        UPDATE stock
        SET    quantity_on_hand = quantity_on_hand - %s,
               last_updated     = NOW()
        WHERE  product_id = %s
          AND  quantity_on_hand >= %s
        """,
        (qty, product_id, qty)
    )
    if update.rowcount == 0:
        conn.rollback()
        raise ValueError("INSUFFICIENT_STOCK")

    # 2. Insert immutable sale ledger row inside the same transaction
    conn.execute(
        """
        INSERT INTO stock_transaction(product_id, txn_type, quantity)
        VALUES (%s, 'SALE', %s)
        """,
        (product_id, -qty)
    )

    new_qty = _get_stock(product_id, conn)

    # 3. Check reorder inside the same transaction (all-or-nothing atomicity)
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
>>>>>>> 7286e07d5648b4b7394a94a167b91bfedd24de70
