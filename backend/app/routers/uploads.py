"""Carga de cartolas (CSV/XLSX)."""
from collections import Counter

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..classifier import classify
from ..cleaning import clean_description
from ..db import get_db
from ..deps import require_xhr_header
from ..models import (
    DESCRIPTION_MAX_LEN, KIND_INCOME, SOURCE_AUTO, SOURCE_USER, MerchantRule, Transaction,
)
from ..parser import ParseError, parse_file

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
UPLOAD_PATH = "/api/upload"
SINGLE_AMOUNT_WARNING = (
    "Todos los movimientos se interpretaron como ingresos porque la columna de monto "
    "no trae signo. Si son gastos, usa una cartola con columnas de cargos y abonos."
)

router = APIRouter()


@router.post(UPLOAD_PATH, dependencies=[Depends(require_xhr_header)])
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
    # Reglas aprendidas por (comercio, tipo): un gasto y un abono del mismo comercio
    # (p. ej. compra y reembolso) tienen reglas independientes.
    learned_rules = {
        (merchant, kind): category
        for merchant, kind, category in db.execute(
            select(MerchantRule.merchant, MerchantRule.kind, MerchantRule.category)
        ).all()
    }
    new_rows = []
    for record in records:
        key = (record["date"], record["description_raw"], record["amount"], record["kind"])
        if remaining_existing.get(key, 0) > 0:
            remaining_existing[key] -= 1
            continue
        merchant = clean_description(record["description_raw"])
        # la corrección del usuario manda sobre rules.json
        learned = learned_rules.get((merchant, record["kind"]))
        new_rows.append(
            Transaction(
                **record,
                merchant=merchant,
                category=learned or classify(merchant, record["kind"]),
                category_source=SOURCE_USER if learned else SOURCE_AUTO,
            )
        )

    # Una sola transacción: la lectura de duplicados y el INSERT comparten la
    # sesión y el commit es único, así un fallo no deja un upload a medias.
    # Limitaciones conocidas (no hay constraint único en movimientos: las filas
    # idénticas legítimas son válidas):
    #  - dos uploads CONCURRENTES del mismo archivo pueden leer la BD antes de que el
    #    otro confirme y duplicar filas;
    #  - carrera upload/PATCH: si el usuario corrige una categoría (crea una regla)
    #    mientras un upload está en curso, las filas nuevas pueden insertarse con la
    #    categoría anterior a la regla (se corrigen al repetir la corrección).
    try:
        db.add_all(new_rows)
        db.commit()
    except Exception:
        db.rollback()
        raise

    all_income_single_column = parsed.single_amount_column and all(
        r["kind"] == KIND_INCOME for r in records
    )
    return {
        "imported": len(new_rows),
        "duplicates": len(records) - len(new_rows),
        "total_rows": len(records),
        "skipped": parsed.skipped,
        "warning": SINGLE_AMOUNT_WARNING if all_income_single_column else None,
    }
