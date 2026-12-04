"""Helpers puros de meses 'YYYY-MM' (sin HTTP ni BD)."""
from datetime import date

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


def month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def month_bounds(month: str) -> tuple[date, date]:
    """Rango [inicio, fin) del mes: primer día del mes y primer día del siguiente."""
    year, mon = int(month[:4]), int(month[5:7])
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start, end


def shift_month(month: str, delta: int) -> str:
    """Desplaza un 'YYYY-MM' en `delta` meses (puede ser negativo)."""
    index = int(month[:4]) * 12 + (int(month[5:7]) - 1) + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def month_range(end_month: str, count: int) -> list[str]:
    """`count` meses consecutivos ascendentes que terminan en `end_month`."""
    return [shift_month(end_month, -offset) for offset in range(count - 1, -1, -1)]
