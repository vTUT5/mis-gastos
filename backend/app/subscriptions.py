"""Detección de suscripciones / gastos recurrentes (módulo puro, sin BD).

Un comercio es suscripción si cumple al menos una de dos vías:

- "category": su categoría es "Suscripciones" (aunque tenga un solo mes).
- "pattern": se comporta como un cobro recurrente. Se exigen TODAS estas condiciones,
  pensadas para que un gasto habitual (supermercado, café, farmacia) no se confunda con
  una suscripción:
    1. Monto estable: cada cobro dentro de +-5% de la mediana (las suscripciones cobran
       casi siempre lo mismo).
    2. Fecha regular: el día del mes varía como máximo 7 días. Se mide con distancia
       circular sobre 31 días, así 30 y 2 son cercanos (cobro de fin/inicio de mes).
    3. Un solo cobro por mes calendario: si algún mes hay 2+ cobros, es compra frecuente.
    4. Meses distintos mínimos: 2 en general, pero 3 en categorías de gasto variable
       (supermercado, comida, etc.), donde dos coincidencias son fácil casualidad.

Se excluyen "Transferencias" e "Ingresos" y todo lo que no sea gasto. monthly_amount es
el monto del cobro más reciente. Una suscripción está activa ("active") si su último cobro
cae dentro de ACTIVE_WINDOW_DAYS días antes del gasto más reciente de los datos; el total
mensual y `count` suman solo las activas (`inactive_count` cuenta el resto). Limitación: es una heurística, no una garantía.
"""
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

SUBSCRIPTION_CATEGORY = "Suscripciones"
EXCLUDED_CATEGORIES = {"transferencias", "ingresos"}
VARIABLE_SPEND_CATEGORIES = {
    "Supermercado", "Comida", "Delivery", "Transporte", "Salud", "Compras", "Entretención",
}
AMOUNT_TOLERANCE = 0.05  # +-5% respecto de la mediana
MAX_DAY_SPREAD = 7  # días de diferencia máxima entre cobros (circular)
DAYS_IN_CYCLE = 31  # ciclo para la distancia circular del día del mes
MAX_CHARGES_PER_MONTH = 1
MIN_MONTHS = 2
MIN_MONTHS_VARIABLE = 3
ACTIVE_WINDOW_DAYS = 45  # último cobro a lo más este tiempo antes del gasto más reciente


@dataclass(frozen=True)
class Charge:
    merchant: str
    category: str
    day: date
    amount: int
    kind: str = "expense"


def _circular_day_spread(days: list[int]) -> int:
    """Menor arco del ciclo de 31 días que contiene todos los días dados."""
    ordered = sorted(set(days))
    if len(ordered) == 1:
        return 0
    gaps = [b - a for a, b in zip(ordered, ordered[1:])]
    gaps.append(ordered[0] + DAYS_IN_CYCLE - ordered[-1])  # salto de fin a inicio de mes
    return DAYS_IN_CYCLE - max(gaps)


def _matches_pattern(charges: list[Charge], category: str) -> bool:
    per_month = Counter((c.day.year, c.day.month) for c in charges)
    min_months = MIN_MONTHS_VARIABLE if category in VARIABLE_SPEND_CATEGORIES else MIN_MONTHS
    if len(per_month) < min_months or max(per_month.values()) > MAX_CHARGES_PER_MONTH:
        return False
    median = statistics.median(c.amount for c in charges)
    if any(abs(c.amount - median) > median * AMOUNT_TOLERANCE for c in charges):
        return False
    return _circular_day_spread([c.day.day for c in charges]) <= MAX_DAY_SPREAD


def detect_subscriptions(charges: list[Charge]) -> dict:
    by_merchant: dict[str, list[Charge]] = defaultdict(list)
    for charge in charges:
        if charge.kind == "expense":
            by_merchant[charge.merchant].append(charge)

    expense_days = [c.day for c in charges if c.kind == "expense"]
    active_since = max(expense_days) - timedelta(days=ACTIVE_WINDOW_DAYS) if expense_days else None

    found = []
    for merchant, items in by_merchant.items():
        latest = max(enumerate(items), key=lambda pair: (pair[1].day, pair[0]))[1]
        if latest.category.casefold() in EXCLUDED_CATEGORIES:
            continue
        by_pattern = _matches_pattern(items, latest.category)
        by_category = latest.category == SUBSCRIPTION_CATEGORY
        if not (by_pattern or by_category):
            continue
        found.append(
            {
                "merchant": merchant,
                "category": latest.category,
                "monthly_amount": int(latest.amount),
                "months_count": len({(c.day.year, c.day.month) for c in items}),
                "last_charge": latest.day.isoformat(),
                "active": latest.day >= active_since,
                "source": "both" if by_pattern and by_category
                else "pattern" if by_pattern else "category",
            }
        )

    found.sort(key=lambda s: (-s["monthly_amount"], s["merchant"]))
    active = [s for s in found if s["active"]]
    return {
        "subscriptions": found,
        "monthly_total": sum(s["monthly_amount"] for s in active),
        "count": len(active),
        "inactive_count": len(found) - len(active),
    }
