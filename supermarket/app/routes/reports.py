"""
app/routes/reports.py
GET /reports/low-stock
GET /reports/fast-slow
GET /reports/supplier-performance
GET /reports/monthly-summary
GET /audit-log

Migrated from SQLite → MySQL:  ? → %s placeholders
"""

from fastapi import APIRouter, Query
from app.db import get_db

router = APIRouter(tags=["Reports"])


@router.get("/reports/low-stock")
def report_low_stock():
    """Products at or below their reorder level."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM v_low_stock").fetchall()
    return list(rows)


@router.get("/reports/fast-slow")
def report_fast_slow_movers():
    """Units sold in last 30 days, ranked fastest → slowest."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM v_fast_slow_movers").fetchall()
    return list(rows)


@router.get("/reports/supplier-performance")
def report_supplier_performance():
    """Per-supplier PO count, on-time %, avg lead time."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM v_supplier_performance").fetchall()
    return list(rows)


@router.get("/reports/monthly-summary")
def report_monthly_summary():
    """Total PO value and count per calendar month."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM v_monthly_purchase_summary").fetchall()
    return list(rows)


@router.get("/audit-log")
def get_audit_log(
    table_name: str = Query(None, description="Filter by table name"),
    limit:      int = Query(100, ge=1, le=1000),
):
    """Recent audit log entries, newest first."""
    with get_db() as conn:
        if table_name:
            rows = conn.execute(
                """
                SELECT * FROM audit_log
                WHERE  table_name = %s
                ORDER  BY changed_at DESC
                LIMIT  %s
                """,
                (table_name, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM audit_log
                ORDER  BY changed_at DESC
                LIMIT  %s
                """,
                (limit,)
            ).fetchall()
    return list(rows)
