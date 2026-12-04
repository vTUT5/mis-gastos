import datetime as dt

from sqlalchemy import BigInteger, Date, DateTime, Index, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

DESCRIPTION_MAX_LEN = 500  # largo máximo de description_raw y merchant
CATEGORY_MAX_LEN = 40  # largo máximo de una categoría elegida por el usuario
SOURCE_AUTO = "auto"  # categoría asignada por rules.json
SOURCE_USER = "user"  # categoría fijada por una corrección del usuario
KIND_EXPENSE = "expense"
KIND_INCOME = "income"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Transaction(Base):
    __tablename__ = "transactions"
    # Este índice compuesto ya cubre las búsquedas por fecha (prefijo "date").
    __table_args__ = (
        Index("ix_transactions_dedupe", "date", "description_raw", "amount", "kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date)
    description_raw: Mapped[str] = mapped_column(String(DESCRIPTION_MAX_LEN))
    merchant: Mapped[str] = mapped_column(String(DESCRIPTION_MAX_LEN))
    amount: Mapped[int] = mapped_column(BigInteger)  # CLP, siempre positivo
    kind: Mapped[str] = mapped_column(String(10))  # "expense" | "income"
    category: Mapped[str] = mapped_column(String(100), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    # "auto" (rules.json) | "user" (corrección del usuario / regla aprendida)
    category_source: Mapped[str] = mapped_column(
        String(10), default=SOURCE_AUTO, server_default=text("'auto'")
    )


class MerchantRule(Base):
    """Regla aprendida: todo movimiento de este comercio y tipo (gasto/abono) recibe esta categoría."""

    __tablename__ = "merchant_rules"
    __table_args__ = (UniqueConstraint("merchant", "kind", name="uq_merchant_rules_merchant_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    merchant: Mapped[str] = mapped_column(String(DESCRIPTION_MAX_LEN))
    kind: Mapped[str] = mapped_column(String(10), default=KIND_EXPENSE)  # "expense" | "income"
    category: Mapped[str] = mapped_column(String(CATEGORY_MAX_LEN))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class Budget(Base):
    """Límite mensual de gasto para una categoría."""

    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(CATEGORY_MAX_LEN), unique=True)
    monthly_limit: Mapped[int] = mapped_column(BigInteger)  # CLP, > 0
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )