"""
app/routes/reports.py
GET /reports/low-stock
GET /reports/fast-slow
GET /reports/supplier-performance
GET /reports/monthly-summary
GET /audit-log
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.auth import require_user
from app.db import get_db

router = APIRouter(tags=["Reports"])


@router.get("/reports/low-stock")
def report_low_stock(current_user: dict = Depends(require_user)):
    """Products at or below their reorder level."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- Read low-stock alerts from the v_low_stock view
            SELECT * FROM v_low_stock;
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/reports/fast-slow")
def report_fast_slow_movers(current_user: dict = Depends(require_user)):
    """Units sold in the last 30 days, ranked fastest to slowest."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- Read fast and slow moving products from the v_fast_slow_movers view
            SELECT * FROM v_fast_slow_movers;
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/reports/supplier-performance")
def report_supplier_performance(current_user: dict = Depends(require_user)):
    """Per-supplier order counts, on-time %, and average actual lead time."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- Read supplier KPIs from the v_supplier_performance view
            SELECT * FROM v_supplier_performance;
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/reports/monthly-summary")
def report_monthly_summary(current_user: dict = Depends(require_user)):
    """Total purchase order value and count per calendar month."""
    with get_db() as conn:
        rows = conn.execute(
            """
            -- Read monthly PO summary from the v_monthly_purchase_summary view
            SELECT * FROM v_monthly_purchase_summary;
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/audit-log")
def get_audit_log(
    table_name: Optional[str] = Query(None, description="Filter by table name"),
    limit: int = Query(100, ge=1, le=1000),
    current_user: dict = Depends(require_user),
):
    """Recent trigger-generated audit log entries, newest first."""
    with get_db() as conn:
        if table_name:
            rows = conn.execute(
                """
                -- Fetch recent audit log entries for a specific table
                SELECT log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at
                FROM audit_log
                WHERE table_name = ?
                ORDER BY changed_at DESC, log_id DESC
                LIMIT ?;
                """,
                (table_name, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                -- Fetch the most recent audit log entries across all tables
                SELECT log_id, table_name, record_id, action, old_value, new_value, changed_by, changed_at
                FROM audit_log
                ORDER BY changed_at DESC, log_id DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]
