import datetime as dt

from sqlalchemy import BigInteger, Date, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

DESCRIPTION_MAX_LEN = 500  # largo máximo de description_raw y merchant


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
