"""Dependencias HTTP compartidas por main y los routers."""
from fastapi import Header, HTTPException, Query
from sqlalchemy.orm import Session

from .categories import InvalidCategory, validate_category
from .months import MONTH_PATTERN
from .services import known_categories

MonthQuery = Query(default=None, pattern=MONTH_PATTERN, description="YYYY-MM")


def require_xhr_header(x_requested_with: str | None = Header(default=None)) -> None:
    """Defensa CSRF: un formulario/POST cross-site no puede fijar este header sin preflight CORS."""
    if (x_requested_with or "").lower() != "xmlhttprequest":
        raise HTTPException(status_code=403, detail="Solicitud no permitida")


def checked_category(raw: str, db: Session) -> str:
    """Valida/normaliza una categoría del usuario o responde 422."""
    try:
        return validate_category(raw, known_categories(db))
    except InvalidCategory as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
