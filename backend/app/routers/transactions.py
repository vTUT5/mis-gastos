"""Movimientos, resumen, correcciones de categoría que aprenden (reglas por comercio y tipo)
y catálogo de categorías."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import and_, delete, extract, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..classifier import INCOME, classify
from ..db import get_db
from ..deps import MonthQuery, checked_category, require_xhr_header
from ..models import (
    KIND_EXPENSE, KIND_INCOME, SOURCE_AUTO, SOURCE_USER, MerchantRule, Transaction,
)
from ..months import month_bounds
from ..services import known_categories, serialize_transaction

router = APIRouter(prefix="/api")

KindQuery = Query(default=KIND_EXPENSE, pattern=f"^({KIND_EXPENSE}|{KIND_INCOME})$")
INCOME_ONLY_DETAIL = "La categoría Ingresos es solo para abonos"


class CategoryBody(BaseModel):
    category: str


def _filters(month: str | None, category: str | None = None) -> list:
    conditions = []
    if month:
        start, end = month_bounds(month)
        conditions += [Transaction.date >= start, Transaction.date < end]
    if category:
        conditions.append(Transaction.category == category)
    return conditions


@router.get("/transactions")
def list_transactions(
    month: str | None = MonthQuery,
    category: str | None = None,
    db: Session = Depends(get_db),
):
    query = (
        select(Transaction)
        .where(*_filters(month, category))
        .order_by(Transaction.date.desc(), Transaction.id.desc())
    )
    return [serialize_transaction(t) for t in db.scalars(query)]


@router.delete("/transactions", dependencies=[Depends(require_xhr_header)])
def delete_transactions(db: Session = Depends(get_db)):
    """Borra SOLO los movimientos. Las reglas aprendidas (merchant_rules) y los
    presupuestos (budgets) son configuración del usuario y se conservan."""
    result = db.execute(delete(Transaction))
    db.commit()
    return {"deleted": result.rowcount}


@router.get("/summary")
def summary(month: str | None = MonthQuery, db: Session = Depends(get_db)):
    conditions = _filters(month)

    totals = dict(
        db.execute(
            select(Transaction.kind, func.sum(Transaction.amount))
            .where(*conditions)
            .group_by(Transaction.kind)
        ).all()
    )
    total_expenses = int(totals.get(KIND_EXPENSE) or 0)
    total_income = int(totals.get(KIND_INCOME) or 0)
    transaction_count = db.scalar(select(func.count(Transaction.id)).where(*conditions)) or 0

    category_total = func.sum(Transaction.amount)
    by_category = [
        {
            "category": category,
            "total": int(total),
            "count": int(count),
            "percentage": round(total / total_expenses * 100, 1) if total_expenses else 0.0,
        }
        for category, total, count in db.execute(
            select(Transaction.category, category_total, func.count(Transaction.id))
            .where(*conditions, Transaction.kind == KIND_EXPENSE)
            .group_by(Transaction.category)
            .order_by(category_total.desc(), Transaction.category)
        ).all()
    ]

    year, mon = extract("year", Transaction.date), extract("month", Transaction.date)
    months_available = [
        f"{int(y):04d}-{int(m):02d}"
        for y, m in db.execute(
            select(year, mon).distinct().order_by(year.desc(), mon.desc())
        ).all()
    ]

    return {
        "month": month,
        "total_expenses": total_expenses,
        "total_income": total_income,
        "transaction_count": int(transaction_count),
        "by_category": by_category,
        "months_available": months_available,
    }


def _save_rule(db: Session, merchant: str, kind: str, category: str) -> None:
    """Crea o actualiza la regla (merchant, kind). Tolera PATCH concurrentes: si otro
    request insertó la misma regla entre el SELECT y el INSERT (IntegrityError por el
    unique), se reintenta como UPDATE."""
    where = and_(MerchantRule.merchant == merchant, MerchantRule.kind == kind)
    rule = db.scalar(select(MerchantRule).where(where))
    if rule is None:
        try:
            db.add(MerchantRule(merchant=merchant, kind=kind, category=category))
            db.flush()
            return
        except IntegrityError:
            db.rollback()
            rule = db.scalar(select(MerchantRule).where(where))
            if rule is None:  # no era el unique: error real
                raise
    rule.category = category


@router.patch("/transactions/{transaction_id}", dependencies=[Depends(require_xhr_header)])
def correct_category(transaction_id: int, body: CategoryBody, db: Session = Depends(get_db)):
    """Fija la categoría de un movimiento y la aprende para su comercio y tipo.

    Crea/actualiza la MerchantRule (merchant, kind) y recategoriza TODOS los movimientos
    con ese merchant y ese kind (un gasto no cambia a los abonos del mismo comercio).
    Un gasto no puede pasar a "Ingresos".

    Limitación conocida: una carrera upload/PATCH puede dejar filas recién subidas con la
    categoría anterior a la regla; repetir la corrección las alinea.
    """
    transaction = db.get(Transaction, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado")
    category = checked_category(body.category, db)
    merchant, kind = transaction.merchant, transaction.kind
    if kind == KIND_EXPENSE and category == INCOME:
        raise HTTPException(status_code=422, detail=INCOME_ONLY_DETAIL)

    _save_rule(db, merchant, kind, category)
    result = db.execute(
        update(Transaction)
        .where(Transaction.merchant == merchant, Transaction.kind == kind)
        .values(category=category, category_source=SOURCE_USER)
    )
    db.commit()
    db.refresh(transaction)
    return {
        "transaction": serialize_transaction(transaction),
        "merchant": merchant,
        "category": category,
        "updated_count": result.rowcount,
    }


@router.get("/merchant-rules")
def list_merchant_rules(db: Session = Depends(get_db)):
    """Reglas aprendidas con la cantidad de movimientos de su comercio Y tipo (un solo query)."""
    rows = db.execute(
        select(MerchantRule, func.count(Transaction.id))
        .outerjoin(
            Transaction,
            and_(Transaction.merchant == MerchantRule.merchant, Transaction.kind == MerchantRule.kind),
        )
        .group_by(MerchantRule.id)
        .order_by(MerchantRule.merchant, MerchantRule.kind)
    ).all()
    return [
        {
            "merchant": rule.merchant,
            "kind": rule.kind,
            "category": rule.category,
            "transaction_count": int(count),
            "updated_at": rule.updated_at.isoformat(),
        }
        for rule, count in rows
    ]


@router.delete("/merchant-rules/{merchant:path}", dependencies=[Depends(require_xhr_header)])
def delete_merchant_rule(merchant: str, kind: str = KindQuery, db: Session = Depends(get_db)):
    """Borra la regla (merchant, kind) y vuelve a clasificar con rules.json los movimientos
    de ese comercio y tipo."""
    rule = db.scalar(
        select(MerchantRule).where(MerchantRule.merchant == merchant, MerchantRule.kind == kind)
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="Regla no encontrada")
    db.delete(rule)
    affected = db.scalars(
        select(Transaction).where(Transaction.merchant == merchant, Transaction.kind == kind)
    ).all()
    for t in affected:
        t.category = classify(t.merchant, t.kind)
        t.category_source = SOURCE_AUTO
    db.commit()
    return {"deleted": True, "reclassified": len(affected)}


@router.get("/categories")
def categories(db: Session = Depends(get_db)) -> list[str]:
    return known_categories(db)
