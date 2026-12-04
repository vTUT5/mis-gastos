"""Suscripciones: huecos adicionales (cartola de ejemplo, tolerancia 4%/6%, transferencias)."""
from datetime import date

import pytest

from app.subscriptions import Charge, _circular_day_spread, detect_subscriptions
from tests.test_api import HEADER, SAMPLE, upload
from tests.test_subscriptions import charges, merchants


def rows(*lines):
    return HEADER + "".join(f"{line}\n" for line in lines)


def test_sample_csv_exact_subscription_set_and_total(client):
    upload(client, SAMPLE.read_bytes())
    body = client.get("/api/subscriptions").json()
    names = {s["merchant"] for s in body["subscriptions"]}
    assert len(body["subscriptions"]) == 7, names
    expected_prefixes = ["GIMNASIO PACIFIC", "ENTEL PCS", "OPENAI CHATGPT", "NETFLIX.COM",
                         "DISNEY PLUS", "SPOTIFY", "YOUTUBE PREMIUM"]
    for prefix in expected_prefixes:
        assert any(n.startswith(prefix) for n in names), (prefix, names)
    assert body["count"] == 7
    assert body["monthly_total"] == 103430
    assert body["monthly_total"] == sum(s["monthly_amount"] for s in body["subscriptions"])
    amounts = [s["monthly_amount"] for s in body["subscriptions"]]
    assert amounts == sorted(amounts, reverse=True)


def test_sample_csv_no_transfers_or_income_among_subscriptions(client):
    upload(client, SAMPLE.read_bytes())
    cats = {s["category"] for s in client.get("/api/subscriptions").json()["subscriptions"]}
    assert not cats & {"Transferencias", "Ingresos"}


def test_sample_csv_subscriptions_idempotent_after_reupload(client):
    upload(client, SAMPLE.read_bytes())
    first = client.get("/api/subscriptions").json()
    upload(client, SAMPLE.read_bytes())
    assert client.get("/api/subscriptions").json() == first


def test_empty_db_subscriptions(client):
    assert client.get("/api/subscriptions").json() == {"subscriptions": [], "monthly_total": 0, "count": 0, "inactive_count": 0}


# ---------- tolerancia de precio ----------
def series(merchant, base, later, category="Otra"):
    return charges(merchant, category, [("2026-09-08", base), ("2026-10-08", base), ("2026-11-08", later)])


def test_price_rise_4_percent_still_follows():
    got = merchants(detect_subscriptions(series("A", 10000, 10400)))
    assert "A" in got and got["A"]["monthly_amount"] == 10400


def test_price_rise_6_percent_does_not_follow():
    assert detect_subscriptions(series("B", 10000, 10600))["subscriptions"] == []


@pytest.mark.parametrize("later,follows", [(10500, True), (10501, False), (9500, True), (9499, False)])
def test_tolerance_boundary_vs_median(later, follows):
    # mediana = 10000 (dos cobros iguales): limite exacto 5%
    result = detect_subscriptions(series("C", 10000, later))
    assert bool(result["subscriptions"]) is follows


def test_price_rise_4_and_6_percent_via_api(client):
    upload(client, rows(
        "08/09/2026;ZETA SERVICIO;10.000;", "08/10/2026;ZETA SERVICIO;10.000;", "08/11/2026;ZETA SERVICIO;10.400;",
        "08/09/2026;OMEGA SERVICIO;10.000;", "08/10/2026;OMEGA SERVICIO;10.000;", "08/11/2026;OMEGA SERVICIO;10.600;",
    ))
    names = {s["merchant"] for s in client.get("/api/subscriptions").json()["subscriptions"]}
    assert names == {"ZETA SERVICIO"}


# ---------- transferencias / ingresos ----------
def test_recurring_transfers_excluded_even_when_perfectly_regular():
    data = charges("ARRIENDO", "Transferencias", [("2026-08-05", 400000), ("2026-09-05", 400000),
                                                  ("2026-10-05", 400000), ("2026-11-05", 400000)])
    assert detect_subscriptions(data)["subscriptions"] == []


def test_transfer_exclusion_is_case_insensitive():
    data = charges("X", "TRANSFERENCIAS", [("2026-09-05", 1), ("2026-10-05", 1)])
    data += charges("Y", "ingresos", [("2026-09-05", 1), ("2026-10-05", 1)])
    assert detect_subscriptions(data)["subscriptions"] == []


def test_recurring_transfers_excluded_via_api(client):
    upload(client, rows(
        "03/09/2026;TRANSF A JUAN;100.000;", "03/10/2026;TRANSF A JUAN;100.000;", "03/11/2026;TRANSF A JUAN;100.000;",
        "01/09/2026;SUELDO;;900.000", "01/10/2026;SUELDO;;900.000",
    ))
    assert client.get("/api/subscriptions").json()["subscriptions"] == []


def test_latest_category_decides_exclusion():
    # el comercio fue Suscripciones, pero el cobro mas reciente quedo como Transferencias
    data = charges("M", "Suscripciones", [("2026-09-01", 100)]) + charges("M", "Transferencias", [("2026-10-01", 100)])
    assert detect_subscriptions(data)["subscriptions"] == []


def test_category_user_corrected_to_suscripciones_detected_single_month(client):
    upload(client, rows("05/11/2026;COMPRA NAC CLUB DEL LIBRO;5.000;"))
    tid = client.get("/api/transactions").json()[0]["id"]
    client.patch(f"/api/transactions/{tid}", json={"category": "Suscripciones"})
    subs = client.get("/api/subscriptions").json()["subscriptions"]
    assert [s["merchant"] for s in subs] == ["CLUB DEL LIBRO"] and subs[0]["source"] == "category"


def test_income_kind_never_counts_even_in_subscription_category():
    data = charges("S", "Suscripciones", [("2026-10-01", 100), ("2026-11-01", 100)], kind="income")
    assert detect_subscriptions(data) == {"subscriptions": [], "monthly_total": 0, "count": 0, "inactive_count": 0}


# ---------- otros bordes ----------
def test_circular_day_spread_values():
    assert _circular_day_spread([5]) == 0
    assert _circular_day_spread([5, 5, 5]) == 0
    assert _circular_day_spread([1, 8]) == 7
    assert _circular_day_spread([30, 2]) == 3
    assert _circular_day_spread([1, 15, 29]) == 17


def test_same_day_and_amount_across_years_counts_distinct_months():
    data = charges("AÑUAL", "Otra", [("2025-11-08", 5000), ("2026-11-08", 5000)])
    got = merchants(detect_subscriptions(data))
    assert got["AÑUAL"]["months_count"] == 2


def test_most_recent_charge_defines_monthly_amount_regardless_of_input_order():
    data = charges("A", "Otra", [("2026-11-08", 5100), ("2026-09-08", 5000), ("2026-10-08", 5000)])
    assert merchants(detect_subscriptions(data))["A"]["monthly_amount"] == 5100


def test_ties_in_amount_sorted_by_merchant():
    data = charges("B", "Suscripciones", [("2026-11-01", 100)]) + charges("A", "Suscripciones", [("2026-11-01", 100)])
    assert [s["merchant"] for s in detect_subscriptions(data)["subscriptions"]] == ["A", "B"]


def test_charge_dataclass_default_kind_is_expense():
    assert Charge("X", "Suscripciones", date(2026, 1, 1), 10).kind == "expense"
    assert detect_subscriptions([Charge("X", "Suscripciones", date(2026, 1, 1), 10)])["count"] == 1
