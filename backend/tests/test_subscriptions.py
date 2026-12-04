"""Lógica pura de suscripciones (sin BD)."""
from datetime import date

from app.subscriptions import Charge, detect_subscriptions


def charges(merchant, category, amounts_by_date, kind="expense"):
    return [Charge(merchant, category, date.fromisoformat(d), a, kind) for d, a in amounts_by_date]


def merchants(result):
    return {s["merchant"]: s for s in result["subscriptions"]}


def test_pattern_detected_across_categories():
    data = charges("GYM", "Sin categoría", [("2026-09-08", 30000), ("2026-10-08", 30500), ("2026-11-08", 29500)])
    s = merchants(detect_subscriptions(data))["GYM"]
    assert s["source"] == "pattern" and s["months_count"] == 3
    assert s["monthly_amount"] == 29500 and s["last_charge"] == "2026-11-08"


def test_category_single_month_and_both():
    data = charges("HBO", "Suscripciones", [("2026-11-01", 5000)]) + charges(
        "NETFLIX", "Suscripciones", [("2026-10-05", 9000), ("2026-11-05", 9000)])
    got = merchants(detect_subscriptions(data))
    assert got["HBO"]["source"] == "category" and got["HBO"]["months_count"] == 1
    assert got["NETFLIX"]["source"] == "both"


def test_transfers_and_income_excluded():
    data = charges("TRANSF A TERCEROS", "Transferencias", [("2026-09-03", 100), ("2026-10-03", 100)])
    data += charges("SUELDO", "Ingresos", [("2026-09-01", 900), ("2026-10-01", 900)], kind="income")
    assert detect_subscriptions(data)["subscriptions"] == []


def test_amount_outside_tolerance_does_not_count():
    data = charges("ENEL", "Servicios básicos", [("2026-09-15", 30000), ("2026-10-15", 38000), ("2026-11-15", 29000)])
    assert detect_subscriptions(data)["subscriptions"] == []


def test_two_charges_same_month_supermarket_not_counted():
    data = charges("JUMBO", "Supermercado", [("2026-09-01", 10000), ("2026-09-20", 10000)])
    assert detect_subscriptions(data)["subscriptions"] == []  # un solo mes
    data = charges("JUMBO", "Supermercado", [("2026-09-01", 10000), ("2026-09-20", 10000),
                                             ("2026-10-01", 10000), ("2026-10-20", 10000)])
    assert detect_subscriptions(data)["subscriptions"] == []  # 2 cobros/mes > 1.5


def test_single_month_non_subscription_category_ignored():
    assert detect_subscriptions(charges("X", "Compras", [("2026-09-01", 100)]))["subscriptions"] == []


def test_totals_and_order():
    data = charges("A", "Suscripciones", [("2026-11-01", 100)]) + charges("B", "Suscripciones", [("2026-11-02", 900)])
    result = detect_subscriptions(data)
    assert [s["merchant"] for s in result["subscriptions"]] == ["B", "A"]
    assert result["monthly_total"] == 1000 and result["count"] == 2


def test_empty():
    assert detect_subscriptions([]) == {"subscriptions": [], "monthly_total": 0, "count": 0, "inactive_count": 0}


def test_amount_tolerance_is_5_percent():
    inside = charges("A", "Otra", [("2026-09-08", 10000), ("2026-10-08", 10400), ("2026-11-08", 9600)])
    outside = charges("B", "Otra", [("2026-09-08", 10000), ("2026-10-08", 10000), ("2026-11-08", 11000)])
    got = merchants(detect_subscriptions(inside + outside))
    assert "A" in got and "B" not in got


def test_irregular_day_is_not_pattern():
    irregular = charges("A", "Otra", [("2026-09-02", 5000), ("2026-10-20", 5000)])
    regular = charges("B", "Otra", [("2026-09-02", 5000), ("2026-10-09", 5000)])  # 7 días
    got = merchants(detect_subscriptions(irregular + regular))
    assert "A" not in got and "B" in got


def test_two_charges_in_a_month_is_not_pattern():
    data = charges("A", "Otra", [("2026-09-08", 5000), ("2026-09-09", 5000), ("2026-10-08", 5000)])
    assert detect_subscriptions(data)["subscriptions"] == []


def test_variable_category_needs_three_months():
    two = charges("SUPER", "Supermercado", [("2026-09-08", 5000), ("2026-10-08", 5000)])
    three = charges("SUPER2", "Supermercado", [("2026-09-08", 5000), ("2026-10-08", 5000), ("2026-11-08", 5000)])
    other_two = charges("GYM", "Sin categoría", [("2026-09-08", 5000), ("2026-10-08", 5000)])
    got = merchants(detect_subscriptions(two + three + other_two))
    assert set(got) == {"SUPER2", "GYM"}


def test_day_wraps_around_month_end():
    near = charges("A", "Otra", [("2026-09-30", 5000), ("2026-10-02", 5000), ("2026-11-01", 5000)])
    far = charges("B", "Otra", [("2026-09-10", 5000), ("2026-10-20", 5000)])
    got = merchants(detect_subscriptions(near + far))
    assert "A" in got and "B" not in got
