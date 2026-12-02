"""Lectura de cartolas bancarias (CSV / Excel) a una lista de movimientos normalizados."""
import csv
import io
import math
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import pandas as pd  # solo para leer Excel y detectar fechas/NaN nativas

MAX_HEADER_SCAN_ROWS = 20

DATE_NAMES = ("fecha",)  # cubre "fecha operacion", "fecha transaccion", etc.
DESCRIPTION_NAMES = ("descripcion", "detalle", "glosa", "movimiento")
EXPENSE_NAMES = ("cargo", "debito", "giro")
INCOME_NAMES = ("abono", "credito", "deposito")
AMOUNT_NAMES = ("monto", "importe")

# Orden de resolucion de roles: los especificos (cargo/abono) antes que el
# generico (monto), para que "Monto Cargo" sea un cargo y no un monto con signo.
_ROLE_ORDER = (
    ("date", DATE_NAMES),
    ("description", DESCRIPTION_NAMES),
    ("expense", EXPENSE_NAMES),
    ("income", INCOME_NAMES),
    ("amount", AMOUNT_NAMES),
)


class ParseError(Exception):
    """El archivo no se pudo interpretar como cartola. El mensaje va en español."""


@dataclass(frozen=True)
class ParsedRow:
    date: date
    description_raw: str
    amount: int  # CLP, siempre positivo
    kind: str  # "expense" | "income"


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    skipped: int = 0  # filas con fecha ilegible o monto vacio/0 (no cuenta totales/basura)
    single_amount_column: bool = False  # el monto vino en una sola columna con signo


def _normalize(text) -> str:
    """Minúsculas, sin tildes ni símbolos; espacios colapsados."""
    if text is None:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(text).lower())
    no_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", no_accents).strip()


def _is_empty(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and not value.strip()


# --------------------------------------------------------------------------
# Lectura de la grilla cruda
# --------------------------------------------------------------------------
def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("latin-1")  # latin-1 decodifica cualquier byte


def _csv_grids(content: bytes) -> list[list[list]]:
    """Grillas candidatas, primero con el separador más frecuente."""
    text = _decode(content)
    delimiters = sorted(";,", key=lambda d: -text.count(d))
    return [list(csv.reader(io.StringIO(text), delimiter=d)) for d in delimiters]


def _excel_grid(content: bytes) -> list[list]:
    try:
        frame = pd.read_excel(io.BytesIO(content), header=None, dtype=object)
    except Exception as exc:
        raise ParseError("No se pudo leer el archivo Excel; puede estar dañado.") from exc
    return [[None if _is_empty(v) else v for v in row] for row in frame.values.tolist()]


# --------------------------------------------------------------------------
# Detección de encabezado y columnas
# --------------------------------------------------------------------------
def _has_word(name: str, keyword: str) -> bool:
    """La keyword (con plural opcional) aparece como palabra dentro del encabezado."""
    return re.search(rf"\b{keyword}s?\b", name) is not None


def _find_columns(row: list) -> dict | None:
    """Mapea roles -> índice de columna si la fila parece un encabezado real.

    Cada columna toma a lo sumo un rol. Si hay columnas de cargo/abono, tienen
    prioridad y se ignora la columna genérica de monto.
    """
    names = [_normalize(cell) for cell in row]
    found: dict[str, int] = {}
    used: set[int] = set()
    for role, keywords in _ROLE_ORDER:
        for index, name in enumerate(names):
            if index in used or not name:
                continue
            if any(_has_word(name, keyword) for keyword in keywords):
                found[role] = index
                used.add(index)
                break

    if "expense" in found or "income" in found:
        found.pop("amount", None)
    if "date" in found and "description" in found and (
        "amount" in found or "expense" in found or "income" in found
    ):
        return found
    return None


def _locate_header(grid: list[list]) -> tuple[int, dict] | None:
    for index, row in enumerate(grid[:MAX_HEADER_SCAN_ROWS]):
        columns = _find_columns(row)
        if columns:
            return index, columns
    return None


# --------------------------------------------------------------------------
# Conversión de valores
# --------------------------------------------------------------------------
def parse_date(value) -> date | None:
    if _is_empty(value):
        return None
    if isinstance(value, datetime):  # incluye pd.Timestamp
        return None if pd.isna(value) else value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 20000 <= value <= 80000:  # serial de Excel
            return (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
        return None
    text = str(value).strip()
    try:
        if m := re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:\D.*)?$", text):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})(?:\D.*)?$", text):
            year = int(m[3])
            year += 2000 if year < 100 else 0
            return date(year, int(m[2]), int(m[1]))  # dayfirst
    except ValueError:
        return None
    return None


def parse_amount(value) -> int:
    """Convierte montos en formato chileno (o numéricos) a CLP entero. Vacío/ilegible = 0."""
    if _is_empty(value):
        return 0
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return _round_clp(Decimal(str(value)))

    text = str(value).strip().replace("\xa0", "").replace(" ", "")
    text = re.sub(r"(?i)clp|\$", "", text)
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1]
    if text.endswith("-"):
        negative, text = True, text[:-1]
    if text.startswith("-"):
        negative, text = True, text[1:]
    elif text.startswith("+"):
        text = text[1:]
    if not re.fullmatch(r"\d[\d.,]*", text):
        return 0

    number = Decimal(_to_plain_number(text))
    return _round_clp(-number if negative else number)


def _to_plain_number(text: str) -> str:
    """Normaliza '1.234,50' / '12.300' / '1,234.50' a un número con punto decimal."""
    last_dot, last_comma = text.rfind("."), text.rfind(",")
    if last_dot >= 0 and last_comma >= 0:  # el último separador es el decimal
        decimal_sep = "." if last_dot > last_comma else ","
    elif last_dot >= 0 or last_comma >= 0:
        sep = "." if last_dot >= 0 else ","
        digits_after = len(text) - text.rfind(sep) - 1
        # varios separadores o grupo de 3 dígitos -> miles; si no, decimal
        decimal_sep = None if text.count(sep) > 1 or digits_after == 3 else sep
    else:
        return text
    if decimal_sep is None:
        return re.sub(r"[.,]", "", text)
    thousands_sep = "," if decimal_sep == "." else "."
    return text.replace(thousands_sep, "").replace(decimal_sep, ".")


def _round_clp(number: Decimal) -> int:
    try:
        return int(number.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    except InvalidOperation:
        return 0


# --------------------------------------------------------------------------
# Construcción de filas
# --------------------------------------------------------------------------
def _cell(row: list, columns: dict, role: str):
    index = columns.get(role)
    if index is None or index >= len(row):
        return None
    return row[index]


def _is_junk_date_cell(value) -> bool:
    """Celda de fecha vacía o sin dígitos ('Totales', 'Saldo final'): no es un movimiento."""
    if _is_empty(value):
        return True
    return not re.search(r"\d", str(value))


def _amounts_of(row: list, columns: dict) -> list[tuple[int, str]]:
    """Montos (positivos) y tipo de la fila. Cargo y abono juntos dan DOS movimientos."""
    if "amount" in columns:
        signed = parse_amount(_cell(row, columns, "amount"))
        return [(abs(signed), "expense" if signed < 0 else "income")] if signed else []
    amounts = []
    expense = abs(parse_amount(_cell(row, columns, "expense")))
    income = abs(parse_amount(_cell(row, columns, "income")))
    if expense:
        amounts.append((expense, "expense"))
    if income:
        amounts.append((income, "income"))
    return amounts


def _extract_rows(grid: list[list], header_index: int, columns: dict) -> ParseResult:
    result = ParseResult(single_amount_column="amount" in columns)
    for row in grid[header_index + 1 :]:
        date_cell = _cell(row, columns, "date")
        day = parse_date(date_cell)
        if day is None:
            if not _is_junk_date_cell(date_cell):
                result.skipped += 1  # parece fecha pero no se pudo leer (ej. '01/09')
            continue  # totales, saldos, filas vacías

        amounts = _amounts_of(row, columns)
        if not amounts:
            result.skipped += 1
            continue

        description = _cell(row, columns, "description")
        text = "" if _is_empty(description) else str(description).strip()
        for amount, kind in amounts:
            result.rows.append(ParsedRow(day, text, amount, kind))
    return result


# --------------------------------------------------------------------------
# API pública
# --------------------------------------------------------------------------
def parse_file(content: bytes, filename: str) -> ParseResult:
    """Lee una cartola (.csv, .xlsx, .xls) y devuelve los movimientos válidos y las filas omitidas."""
    if not content or not content.strip():
        raise ParseError("El archivo está vacío.")

    extension = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    if extension == "csv":
        grids = _csv_grids(content)
    elif extension in ("xlsx", "xls"):
        grids = [_excel_grid(content)]
    else:
        raise ParseError("Formato no soportado. Sube un archivo .csv, .xlsx o .xls.")

    header_found = False
    for grid in grids:
        located = _locate_header(grid)
        if not located:
            continue
        header_found = True
        result = _extract_rows(grid, *located)
        if result.rows:
            return result

    if header_found:
        raise ParseError("No se encontraron movimientos con fecha y monto válidos en el archivo")
    raise ParseError(
        "No se reconocieron las columnas de la cartola. "
        "Se esperan columnas de fecha, descripción y monto (o cargos/abonos)."
    )
