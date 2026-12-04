"""/api/monthly, /api/budgets y funciones puras de insights: huecos adicionales."""
import pytest

from app.insights import budget_status, build_budget, build_changes, build_monthly
from app.months import month_range, shift_month
from tests.test_api import HEADER, SAMPLE, upload


def rows(*lines):
    return HEADER + "".join(f"{line}\n" for line in lines)


# ---------- funciones puras ----------
@pytest.mark.parametrize("month,delta,expected", [
    ("2026-12", 1, "2027-01"), ("2027-01", -1, "2026-12"), ("2026-01", -13, "2024-12"),
    ("2026-06", 0, "2026-06"), ("2026-11", 14, "2028-01"),
])
def test_shift_month(month, delta, expected):
    assert shift_month(month, delta) == expected


def test_month_range_crosses_years_and_counts():
    assert month_range("2027-02", 4) == ["2026-11", "2026-12", "2027-01", "2027-02"]
    assert month_range("2026-11", 1) == ["2026-11"]
    r = month_range("2026-11", 24)
    assert len(r) == 24 and r[0] == "2024-12" and r[-1] == "2026-11" and r == sorted(r)


@pytest.mark.parametrize("limit,spent,status", [
    (100, 0, "ok"), (100, 79, "ok"), (100, 80, "warning"), (100, 99, "warning"),
    (100, 100, "warning"), (100, 101, "over"), (1000, 799, "ok"), (1000, 800, "warning"),
    (3, 2, "ok"),  # 66.7% no cruza el 80% por redondeo
    (7, 5, "ok"), (7, 6, "warning"),  # 71.4% / 85.7%
    (10_000_000, 8_000_000, "warning"), (10_000_000, 7_999_999, "ok"),
])
def test_budget_status_thresholds(limit, spent, status):
    assert budget_status(limit, spent) == status


def test_budget_status_no_rounding_at_edge():
    # 79.96% se redondea a 80.0 en percentage pero NO debe ser warning
    b = build_budget("X", 10000, 7996)
    assert b["percentage"] == 80.0 and b["status"] == "ok"
    # 100.01% se redondea a 100.0 pero ya es over
    b = build_budget("X", 100000, 100010)
    assert b["percentage"] == 100.0 and b["status"] == "over"


def test_build_changes_sorted_by_abs_diff_with_negative_and_ties():
    changes = build_changes(
        {"A": 100, "B": 5000, "C": 0, "D": 300},
        {"A": 1100, "B": 4000, "C": 700, "D": 0, "E": 0},
    )
    assert [c["category"] for c in changes] == ["A", "B", "C", "D"]  # |diff|: 1000, 1000, 700, 300; empate A<B
    a = changes[0]
    assert a["diff"] == -1000 and a["change_pct"] == -90.9
    assert changes[2]["current"] == 0 and changes[2]["change_pct"] == -100.0
    assert changes[3]["change_pct"] is None
    assert all(c["category"] != "E" for c in changes)  # ambos 0 -> se omite


def test_build_monthly_without_months_is_empty():
    assert build_monthly([("2026-01", "A", 5)], [])["series"] == []


# ---------- API: rango y bordes ----------
def test_monthly_2026_11_months_6_includes_june_to_november(client):
    upload(client, rows("05/11/2026;RAPPI;1.000;", "05/06/2026;RAPPI;2.000;", "05/05/2026;RAPPI;9.999;"))
    body = client.get("/api/monthly", params={"month": "2026-11", "months": 6}).json()
    assert body["months"] == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    totals = {s["month"]: s["total"] for s in body["series"]}
    assert totals["2026-06"] == 2000 and totals["2026-11"] == 1000
    assert sum(totals.values()) == 3000  # mayo (9.999) queda fuera de la ventana


def test_monthly_2027_02_crosses_december_to_january(client):
    upload(client, rows("10/12/2026;RAPPI;4.000;", "10/01/2027;RAPPI;6.000;", "10/02/2027;RAPPI;3.000;"))
    body = client.get("/api/monthly", params={"month": "2027-02", "months": 4}).json()
    assert body["months"] == ["2026-11", "2026-12", "2027-01", "2027-02"]
    assert [s["total"] for s in body["series"]] == [0, 4000, 6000, 3000]
    assert body["previous_month"] == "2027-01"
    assert body["changes"] == [{"category": "Delivery", "current": 3000, "previous": 6000,
                                "diff": -3000, "change_pct": -50.0}]


def test_monthly_january_previous_month_is_december_prior_year(client):
    upload(client, rows("10/12/2026;RAPPI;4.000;", "10/01/2027;RAPPI;6.000;"))
    body = client.get("/api/monthly").json()
    assert body["month"] == "2027-01" and body["previous_month"] == "2026-12"
    assert body["changes"][0]["previous"] == 4000


def test_monthly_months_1_and_24(client):
    upload(client, rows("10/01/2025;RAPPI;1.000;", "10/11/2026;RAPPI;2.000;", "10/10/2026;RAPPI;1.500;"))
    one = client.get("/api/monthly", params={"months": 1}).json()
    assert one["months"] == ["2026-11"] and len(one["series"]) == 1
    assert one["changes"][0]["previous"] == 1500  # compara con el mes previo aunque months=1
    full = client.get("/api/monthly", params={"months": 24}).json()
    assert len(full["months"]) == 24 and full["months"][-1] == "2026-11"
    assert full["months"][0] == "2024-12"
    assert full["series"][1]["month"] == "2025-01" and full["series"][1]["total"] == 1000


@pytest.mark.parametrize("params", [
    {"months": 0}, {"months": 25}, {"months": -1}, {"months": "abc"}, {"months": 1.5},
    {"month": "2026-00"}, {"month": "2026-13"}, {"month": "26-11"}, {"month": "2026/11"},
    {"month": "2026-1"}, {"month": "abcd-ef"}, {"month": "2026-11-01"},
])
def test_monthly_invalid_params_422(client, params):
    upload(client, rows("10/11/2026;RAPPI;2.000;"))
    assert client.get("/api/monthly", params=params).status_code == 422


def test_monthly_month_without_data_returns_zero_series(client):
    upload(client, rows("10/11/2026;RAPPI;2.000;"))
    body = client.get("/api/monthly", params={"month": "2030-01", "months": 3}).json()
    assert body["months"] == ["2029-11", "2029-12", "2030-01"]
    assert [s["total"] for s in body["series"]] == [0, 0, 0]
    assert all(s["by_category"] == {} for s in body["series"])
    assert body["categories"] == [] and body["changes"] == []
    assert body["month"] == "2030-01" and body["previous_month"] is None


def test_monthly_only_income_data(client):
    upload(client, rows("08/09/2026;SUELDO;;900.000"))
    body = client.get("/api/monthly").json()
    assert body["months"][-1] == "2026-09"
    assert all(s["total"] == 0 for s in body["series"]) and body["changes"] == []


def test_monthly_series_totals_equal_transactions_sum_per_month(client):
    upload(client, SAMPLE.read_bytes())
    body = client.get("/api/monthly", params={"months": 12}).json()
    checked = 0
    for item in body["series"]:
        txs = client.get("/api/transactions", params={"month": item["month"]}).json()
        expected = sum(t["amount"] for t in txs if t["kind"] == "expense")
        assert item["total"] == expected, item["month"]
        assert sum(item["by_category"].values()) == item["total"]
        by_cat = {}
        for t in txs:
            if t["kind"] == "expense":
                by_cat[t["category"]] = by_cat.get(t["category"], 0) + t["amount"]
        assert item["by_category"] == by_cat
        checked += 1 if expected else 0
    assert checked >= 1


def test_monthly_categories_sorted_by_range_total_and_no_income(client):
    upload(client, rows("05/10/2026;RAPPI;1.000;", "05/11/2026;JUMBO;9.000;", "05/11/2026;PIZZA;500;",
                        "05/11/2026;SUELDO;;5.000"))
    body = client.get("/api/monthly", params={"months": 2}).json()
    assert body["categories"] == ["Supermercado", "Delivery", "Comida"]


def test_monthly_changes_sorted_by_abs_diff(client):
    upload(client, rows(
        "05/10/2026;JUMBO;50.000;", "05/11/2026;JUMBO;10.000;",       # -40.000
        "05/10/2026;RAPPI;1.000;", "05/11/2026;RAPPI;20.000;",        # +19.000
        "05/10/2026;PIZZA;5.000;", "05/11/2026;PIZZA;4.000;",         # -1.000
    ))
    changes = client.get("/api/monthly").json()["changes"]
    assert [c["category"] for c in changes] == ["Supermercado", "Delivery", "Comida"]
    assert [abs(c["diff"]) for c in changes] == sorted((abs(c["diff"]) for c in changes), reverse=True)
    assert changes[0]["change_pct"] == -80.0


def test_monthly_includes_user_corrected_category(client):
    upload(client, rows("05/11/2026;COMPRA NAC FERRETERIA X;10.000;"))
    tid = client.get("/api/transactions").json()[0]["id"]
    client.patch(f"/api/transactions/{tid}", json={"category": "Hogar"})
    assert client.get("/api/monthly").json()["series"][-1]["by_category"] == {"Hogar": 10000}


# ---------- presupuestos ----------
@pytest.mark.parametrize("limit", [0, -1, -1000, 1_000_000_001, 10**12, "abc", "1000", 1.5, 1e3, None, True, [], {}])
def test_put_budget_invalid_limits_422(client, limit):
    assert client.put("/api/budgets/Comida", json={"limit": limit}).status_code == 422
    assert client.get("/api/budgets").json()["budgets"] == []


@pytest.mark.parametrize("limit", [1, 1_000_000_000])
def test_put_budget_boundary_limits_ok(client, limit):
    resp = client.put("/api/budgets/Comida", json={"limit": limit})
    assert resp.status_code == 200 and resp.json()["limit"] == limit


def test_put_budget_missing_body_or_field_422(client):
    assert client.put("/api/budgets/Comida", json={}).status_code == 422
    assert client.put("/api/budgets/Comida").status_code == 422


def test_budget_thresholds_exact_via_api(client):
    upload(client, rows(
        "05/09/2026;JUMBO;80.000;",      # 80.0% exacto -> warning
        "05/09/2026;RAPPI;100.000;",     # 100% exacto -> warning
        "05/09/2026;PIZZA;100.001;",     # 100.001% -> over
        "05/09/2026;CINEMARK;79.999;",   # 79.999% -> ok
    ))
    for cat in ("Supermercado", "Delivery", "Comida", "Entretención"):
        client.put(f"/api/budgets/{cat}", json={"limit": 100000})
    got = {b["category"]: (b["status"], b["spent"]) for b in client.get("/api/budgets").json()["budgets"]}
    assert got == {"Supermercado": ("warning", 80000), "Delivery": ("warning", 100000),
                   "Comida": ("over", 100001), "Entretención": ("ok", 79999)}


def test_budget_over_by_a_hundredth_of_percent(client):
    upload(client, rows("05/09/2026;JUMBO;1.000.100;"))  # 100.01% de 1.000.000
    resp = client.put("/api/budgets/Supermercado", json={"limit": 1_000_000})
    assert resp.json()["status"] == "over" and resp.json()["percentage"] == 100.0
    assert resp.json()["remaining"] == -100


def test_budget_ignores_income_and_other_months(client):
    upload(client, rows("05/09/2026;JUMBO;10.000;", "05/08/2026;JUMBO;90.000;", "06/09/2026;SUELDO;;500.000"))
    client.put("/api/budgets/Supermercado", json={"limit": 100000})
    client.put("/api/budgets/Ingresos", json={"limit": 100000})
    by = {b["category"]: b for b in client.get("/api/budgets").json()["budgets"]}
    assert by["Supermercado"]["spent"] == 10000
    assert by["Ingresos"]["spent"] == 0  # solo cuentan gastos
    aug = {b["category"]: b for b in client.get("/api/budgets", params={"month": "2026-08"}).json()["budgets"]}
    assert aug["Supermercado"]["spent"] == 90000 and aug["Supermercado"]["status"] == "warning"


def test_budget_month_param_invalid_422(client):
    assert client.get("/api/budgets", params={"month": "2026-13"}).status_code == 422
    assert client.get("/api/budgets", params={"month": "x"}).status_code == 422


def test_budget_for_unknown_category_listed_in_categories_and_budgets(client):
    upload(client, rows("05/09/2026;JUMBO;10.000;"))
    resp = client.put("/api/budgets/Mascotas%20Exoticas", json={"limit": 20000})
    assert resp.status_code == 200 and resp.json()["spent"] == 0 and resp.json()["status"] == "ok"
    assert "Mascotas Exoticas" in client.get("/api/categories").json()
    assert [b["category"] for b in client.get("/api/budgets").json()["budgets"]] == ["Mascotas Exoticas"]
    client.delete("/api/budgets/mascotas exoticas")
    assert "Mascotas Exoticas" not in client.get("/api/categories").json()


def test_budget_default_month_without_transactions_is_current_month(client):
    from datetime import date
    client.put("/api/budgets/Comida", json={"limit": 10})
    body = client.get("/api/budgets").json()
    today = date.today()
    assert body["month"] == f"{today.year:04d}-{today.month:02d}"


def test_budget_sorted_by_percentage_then_name(client):
    client.put("/api/budgets/Beta", json={"limit": 100})
    client.put("/api/budgets/Alfa", json={"limit": 100})
    client.put("/api/budgets/Zeta", json={"limit": 100})
    names = [b["category"] for b in client.get("/api/budgets").json()["budgets"]]
    assert names == ["Alfa", "Beta", "Zeta"]


def test_put_budget_does_not_duplicate_with_different_case(client):
    client.put("/api/budgets/Comida", json={"limit": 10})
    client.put("/api/budgets/COMIDA", json={"limit": 20})
    budgets = client.get("/api/budgets").json()["budgets"]
    assert len(budgets) == 1 and budgets[0]["limit"] == 20


def test_delete_budget_missing_header_403_and_keeps_data(client, bare_client):
    client.put("/api/budgets/Comida", json={"limit": 10})
    assert bare_client.delete("/api/budgets/Comida").status_code == 403
    assert len(client.get("/api/budgets").json()["budgets"]) == 1
