"""Servicios compartidos por los routers (consultas y serialización; sin HTTP)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .categories import merge_categories
from .classifier import get_categories
from .models import Budget, MerchantRule, Transaction
from .months import month_key


def latest_month(db: Session) -> str | None:
    """Último mes (YYYY-MM) con movimientos, o None si no hay datos."""
    last = db.scalar(select(func.max(Transaction.date)))
    return month_key(last) if last else None


def serialize_transaction(t: Transaction) -> dict:
    return {
        "id": t.id,
        "date": t.date.isoformat(),
        "description_raw": t.description_raw,
        "merchant": t.merchant,
        "amount": t.amount,
        "kind": t.kind,
        "category": t.category,
        "category_source": t.category_source,
    }


def known_categories(db: Session) -> list[str]:
    """rules.json + 'Sin categoría' + 'Ingresos' + las creadas por el usuario (sin duplicados)."""
    user_categories = [
        *db.scalars(select(MerchantRule.category).order_by(MerchantRule.category)),
        *db.scalars(select(Budget.category).order_by(Budget.category)),
    ]
    return merge_categories(get_categories(), user_categories)
