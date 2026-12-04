"""Endpoints de análisis: evolución mensual y suscripciones."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import MonthQuery
from ..insights import build_monthly
from ..models import KIND_EXPENSE, Transaction
from ..months import month_bounds, month_range, shift_month
from ..services import latest_month
from ..subscriptions import Charge, detect_subscriptions

router = APIRouter(prefix="/api")


@router.get("/monthly")
def monthly(
    months: int = Query(default=6, ge=1, le=24),
    month: str | None = MonthQuery,
    db: Session = Depends(get_db),
):
    """Gastos por mes y categoría; `month` es el mes final (por defecto el último con datos)."""
    latest = latest_month(db)
    if latest is None:
        return build_monthly([], [])
    end_month = month or latest
    window = month_range(end_month, months)
    previous_month = shift_month(end_month, -1)
    # Se incluye el mes anterior al final solo para calcular los cambios: queda fuera de la
    # ventana salvo que months > 1.
    start, _ = month_bounds(min(window[0], previous_month))
    _, end = month_bounds(end_month)

    # GROUP BY (año, mes, categoría) en SQL; extract() es portable (SQLite/PostgreSQL).
    year, mon = extract("year", Transaction.date), extract("month", Transaction.date)
    rows = db.execute(
        select(year, mon, Transaction.category, func.sum(Transaction.amount))
        .where(Transaction.kind == KIND_EXPENSE, Transaction.date >= start, Transaction.date < end)
        .group_by(year, mon, Transaction.category)
    ).all()
    expenses = [(f"{int(y):04d}-{int(m):02d}", category, int(total)) for y, m, category, total in rows]

    # El mes anterior cuenta como "con datos" si tiene cualquier movimiento (gasto o abono).
    prev_start, prev_end = month_bounds(previous_month)
    previous_has_movements = bool(
        db.scalar(
            select(select(Transaction.id)
                   .where(Transaction.date >= prev_start, Transaction.date < prev_end)
                   .exists())
        )
    )
    return build_monthly(expenses, window, previous_has_movements)


@router.get("/subscriptions")
def subscriptions(db: Session = Depends(get_db)):
    rows = db.execute(
        select(
            Transaction.merchant, Transaction.category, Transaction.date, Transaction.amount,
            Transaction.kind,
        )
        .where(Transaction.kind == KIND_EXPENSE)
        .order_by(Transaction.date, Transaction.id)
    ).all()
    return detect_subscriptions([Charge(m, c, d, int(a), k) for m, c, d, a, k in rows])
