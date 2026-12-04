"""Presupuestos mensuales por categoría."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..categories import InvalidCategory, validate_category
from ..deps import MonthQuery, checked_category, require_xhr_header
from ..insights import build_budget
from ..models import KIND_EXPENSE, Budget, Transaction
from ..months import month_bounds, month_key
from ..services import latest_month

router = APIRouter(prefix="/api/budgets")
MAX_LIMIT = 1_000_000_000


class BudgetBody(BaseModel):
    limit: StrictInt = Field(ge=1, le=MAX_LIMIT)


def _default_month(db: Session) -> str:
    return latest_month(db) or month_key(date.today())


def _spent_by_category(db: Session, month: str) -> dict[str, int]:
    start, end = month_bounds(month)
    rows = db.execute(
        select(Transaction.category, func.sum(Transaction.amount))
        .where(Transaction.kind == KIND_EXPENSE, Transaction.date >= start, Transaction.date < end)
        .group_by(Transaction.category)
    ).all()
    return {category: int(total) for category, total in rows}


@router.get("")
def list_budgets(month: str | None = MonthQuery, db: Session = Depends(get_db)):
    month = month or _default_month(db)
    spent = _spent_by_category(db, month)
    budgets = [
        build_budget(b.category, b.monthly_limit, spent.get(b.category, 0))
        for b in db.scalars(select(Budget))
    ]
    budgets.sort(key=lambda b: (-b["percentage"], b["category"]))
    return {"month": month, "budgets": budgets}


@router.put("/{category}", dependencies=[Depends(require_xhr_header)])
def upsert_budget(
    category: str,
    body: BudgetBody,
    month: str | None = MonthQuery,
    db: Session = Depends(get_db),
):
    """Crea o actualiza el límite; responde el presupuesto calculado para `month`
    (por defecto el último mes con datos)."""
    category = checked_category(category, db)
    budget = db.scalar(select(Budget).where(Budget.category == category))
    if budget is None:
        budget = Budget(category=category, monthly_limit=body.limit)
        db.add(budget)
    else:
        budget.monthly_limit = body.limit
    db.commit()
    spent = _spent_by_category(db, month or _default_month(db)).get(category, 0)
    return build_budget(category, budget.monthly_limit, spent)


@router.delete("/{category}", dependencies=[Depends(require_xhr_header)])
def delete_budget(category: str, db: Session = Depends(get_db)):
    try:
        wanted = validate_category(category, []).casefold()
    except InvalidCategory as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    budget = next((b for b in db.scalars(select(Budget)) if b.category.casefold() == wanted), None)
    if budget is None:
        raise HTTPException(status_code=404, detail="Presupuesto no encontrado")
    db.delete(budget)
    db.commit()
    return {"deleted": True}
