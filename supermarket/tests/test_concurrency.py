"""Integration test for concurrent sales against a shared MySQL stock row."""

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pymysql
import pymysql.cursors

from app.services.inventory import record_sale


def _connect(database: str):
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


class _Connection:
    def __init__(self, raw_connection):
        self.raw_connection = raw_connection

    def execute(self, sql, params=None):
        cursor = self.raw_connection.cursor()
        cursor.execute(sql, params)
        return cursor

    def commit(self):
        self.raw_connection.commit()

    def rollback(self):
        self.raw_connection.rollback()


def test_concurrent_sales_do_not_oversell(test_database):
    setup = _connect(test_database)
    cursor = setup.cursor()
    sku = f"CONCURRENCY-{uuid.uuid4().hex}"
    cursor.execute(
        """
        INSERT INTO product(sku, name, unit_price, reorder_level, reorder_quantity)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (sku, "Concurrency Test Product", 1.00, 0, 1),
    )
    product_id = cursor.lastrowid
    cursor.execute(
        "INSERT INTO stock(product_id, quantity_on_hand) VALUES (%s, %s)",
        (product_id, 10),
    )
    setup.commit()
    setup.close()

    start = threading.Barrier(8)

    def sell_three():
        raw_connection = _connect(test_database)
        conn = _Connection(raw_connection)
        try:
            start.wait()
            record_sale(product_id, 3, conn)
            conn.commit()
            return True
        except ValueError as exc:
            conn.rollback()
            assert str(exc) == "INSUFFICIENT_STOCK"
            return False
        finally:
            raw_connection.close()

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: sell_three(), range(8)))

    check = _connect(test_database)
    try:
        row = check.cursor()
        row.execute(
            "SELECT quantity_on_hand FROM stock WHERE product_id = %s",
            (product_id,),
        )
        remaining = row.fetchone()["quantity_on_hand"]
        row.execute(
            """
            SELECT COUNT(*) AS sale_count
            FROM stock_transaction
            WHERE product_id = %s AND txn_type = 'SALE'
            """,
            (product_id,),
        )
        sale_count = row.fetchone()["sale_count"]
    finally:
        check.close()

    assert sum(results) == 3
    assert remaining == 1
    assert remaining >= 0
    assert sale_count == 3
