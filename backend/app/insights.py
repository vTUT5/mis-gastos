"""Cálculos puros de análisis (sin HTTP ni BD): series mensuales, cambios y presupuestos."""
from collections import defaultdict

from .months import shift_month


def build_monthly(
    expenses: list[tuple[str, str, int]], months: list[str], previous_has_movements: bool = True
) -> dict:
    """Serie mensual de gastos.

    `expenses`: tuplas (mes 'YYYY-MM', categoría, monto) de solo gastos. Puede incluir
    meses fuera de `months` (el mes anterior al final se usa para los cambios).
    `previous_has_movements` indica si el mes anterior al final tiene algún movimiento
    (gasto o ingreso); si no, no hay con qué comparar: previous_month=None y changes=[].
    """
    if not months:
        return {"months": [], "categories": [], "series": [], "changes": [],
                "month": None, "previous_month": None}

    per_month: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for month, category, amount in expenses:
        per_month[month][category] += int(amount)

    series = [
        {
            "month": month,
            "total": sum(per_month[month].values()),
            "by_category": dict(
                sorted(per_month[month].items(), key=lambda kv: (-kv[1], kv[0]))
            ),
        }
        for month in months
    ]

    range_totals: dict[str, int] = defaultdict(int)
    for item in series:
        for category, amount in item["by_category"].items():
            range_totals[category] += amount
    categories = [c for c, _ in sorted(range_totals.items(), key=lambda kv: (-kv[1], kv[0]))]

    month = months[-1]
    previous_month = shift_month(month, -1) if previous_has_movements else None
    changes = build_changes(per_month[month], per_month[previous_month]) if previous_month else []
    return {
        "months": months,
        "categories": categories,
        "series": series,
        "changes": changes,
        "month": month,
        "previous_month": previous_month,
    }


def build_changes(current: dict[str, int], previous: dict[str, int]) -> list[dict]:
    """Cambio por categoría entre dos meses, ordenado por |diferencia| descendente."""
    changes = []
    for category in set(current) | set(previous):
        cur, prev = int(current.get(category, 0)), int(previous.get(category, 0))
        if cur <= 0 and prev <= 0:
            continue
        changes.append(
            {
                "category": category,
                "current": cur,
                "previous": prev,
                "diff": cur - prev,
                "change_pct": round((cur - prev) / prev * 100, 1) if prev else None,
            }
        )
    changes.sort(key=lambda c: (-abs(c["diff"]), c["category"]))
    return changes


def budget_status(limit: int, spent: int) -> str:
    """'over' si se pasó del límite, 'warning' desde el 80%, si no 'ok' (sin redondeos)."""
    if spent > limit:
        return "over"
    if spent * 100 >= limit * 80:
        return "warning"
    return "ok"


def build_budget(category: str, limit: int, spent: int) -> dict:
    return {
        "category": category,
        "limit": int(limit),
        "spent": int(spent),
        "remaining": int(limit) - int(spent),
        "percentage": round(spent / limit * 100, 1),
        "status": budget_status(int(limit), int(spent)),
    }
