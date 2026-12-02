"""API FastAPI de control de gastos personales."""
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import delete, extract, func, select
from sqlalchemy.orm import Session

from .classifier import classify, get_categories
from .cleaning import clean_description
from .db import get_db, init_db
from .models import DESCRIPTION_MAX_LEN, Transaction
from .parser import ParseError, parse_file

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
# Margen sobre el límite para el overhead del multipart (boundaries, cabeceras).
CONTENT_LENGTH_MARGIN = 1024 * 1024
MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
UPLOAD_PATH = "/api/upload"
SINGLE_AMOUNT_WARNING = (
    "Todos los movimientos se interpretaron como ingresos porque la columna de monto "
    "no trae signo. Si son gastos, usa una cartola con columnas de cargos y abonos."
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Control de gastos", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def reject_oversized_upload(request: Request, call_next):
    """Rechaza temprano (por Content-Length) uploads claramente sobre el límite.

    Limitación: Content-Length lo declara el cliente y puede faltar (chunked);
    por eso el endpoint vuelve a validar el tamaño real tras recibir el multipart.
    """
    if request.method == "POST" and request.url.path == UPLOAD_PATH:
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES + CONTENT_LENGTH_MARGIN:
            return JSONResponse(
                status_code=413, content={"detail": "El archivo supera el límite de 5 MB."}
            )
    return await call_next(request)


def require_xhr_header(x_requested_with: str | None = Header(default=None)) -> None:
    """Defensa CSRF: un formulario/POST cross-site no puede fijar este header sin preflight CORS."""
    if (x_requested_with or "").lower() != "xmlhttprequest":
        raise HTTPException(status_code=403, detail="Solicitud no permitida")


MonthQuery = Query(default=None, pattern=MONTH_PATTERN, description="YYYY-MM")


def _month_bounds(month: str) -> tuple[date, date]:
    year, mon = int(month[:4]), int(month[5:7])
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start, end


def _filters(month: str | None, category: str | None = None) -> list:
    conditions = []
    if month:
        start, end = _month_bounds(month)
        conditions += [Transaction.date >= start, Transaction.date < end]
    if category:
        conditions.append(Transaction.category == category)
    return conditions


@app.post(UPLOAD_PATH, dependencies=[Depends(require_xhr_header)])
async def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    # Limitación: el límite de 5 MB se aplica DESPUÉS de que Starlette recibió y
    # parseó el multipart completo (queda en memoria/disco temporal). El middleware
    # solo corta los casos groseros declarados en Content-Length.
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 5 MB.")

    try:
        parsed = parse_file(content, file.filename or "")
    except ParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    records = [
        {
            "date": row.date,
            "description_raw": row.description_raw[:DESCRIPTION_MAX_LEN],
            "amount": row.amount,
            "kind": row.kind,
        }
        for row in parsed.rows
    ]

    # Deduplicación sensible a repeticiones: si el archivo trae 2 movimientos
    # idénticos legítimos (ej. dos cafés el mismo día), solo se omiten los que
    # ya existían en la BD, de modo que resubir el mismo archivo no inserta nada.
    in_file = Counter((r["date"], r["description_raw"], r["amount"], r["kind"]) for r in records)
    in_db: Counter = Counter()
    if records:
        dates = {r["date"] for r in records}
        existing = db.execute(
            select(
                Transaction.date, Transaction.description_raw, Transaction.amount, Transaction.kind
            ).where(Transaction.date.in_(dates))
        ).all()
        in_db = Counter(tuple(row) for row in existing)

    remaining_existing = {key: min(in_db[key], count) for key, count in in_file.items()}
    new_rows = []
    for record in records:
        key = (record["date"], record["description_raw"], record["amount"], record["kind"])
        if remaining_existing.get(key, 0) > 0:
            remaining_existing[key] -= 1
            continue
        merchant = clean_description(record["description_raw"])
        new_rows.append(
            Transaction(**record, merchant=merchant, category=classify(merchant, record["kind"]))
        )

    # Una sola transacción: la lectura de duplicados y el INSERT comparten la
    # sesión y el commit es único, así un fallo no deja un upload a medias.
    # Limitación conocida: no hay constraint único (las filas idénticas legítimas
    # son válidas), así que dos uploads CONCURRENTES del mismo archivo pueden
    # leer la BD antes de que el otro confirme y duplicar filas.
    try:
        db.add_all(new_rows)
        db.commit()
    except Exception:
        db.rollback()
        raise

    all_income_single_column = parsed.single_amount_column and all(
        r["kind"] == "income" for r in records
    )
    return {
        "imported": len(new_rows),
        "duplicates": len(records) - len(new_rows),
        "total_rows": len(records),
        "skipped": parsed.skipped,
        "warning": SINGLE_AMOUNT_WARNING if all_income_single_column else None,
    }


@app.get("/api/transactions")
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
    return [
        {
            "id": t.id,
            "date": t.date.isoformat(),
            "description_raw": t.description_raw,
            "merchant": t.merchant,
            "amount": t.amount,
            "kind": t.kind,
            "category": t.category,
        }
        for t in db.scalars(query)
    ]


@app.get("/api/summary")
def summary(month: str | None = MonthQuery, db: Session = Depends(get_db)):
    conditions = _filters(month)

    totals = dict(
        db.execute(
            select(Transaction.kind, func.sum(Transaction.amount))
            .where(*conditions)
            .group_by(Transaction.kind)
        ).all()
    )
    total_expenses = int(totals.get("expense") or 0)
    total_income = int(totals.get("income") or 0)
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
            .where(*conditions, Transaction.kind == "expense")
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


@app.get("/api/categories")
def categories() -> list[str]:
    return get_categories()


@app.delete("/api/transactions", dependencies=[Depends(require_xhr_header)])
def delete_transactions(db: Session = Depends(get_db)):
    result = db.execute(delete(Transaction))
    db.commit()
    return {"deleted": result.rowcount}
