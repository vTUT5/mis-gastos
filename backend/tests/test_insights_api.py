"""/api/monthly, /api/budgets y /api/subscriptions (API) con datos controlados."""
import pytest

from tests.test_api import HEADER, SAMPLE, upload


def rows(*lines):
    return HEADER + "".join(f"{line}\n" for line in lines)


def test_monthly_empty(client):
    assert client.get("/api/monthly").json() == {
        "months": [], "categories": [], "series": [], "changes": [], "month": None,
        "previous_month": None,
    }


def test_monthly_fills_empty_months_and_null_pct(client):
    upload(client, rows(
        "05/07/2026;JUMBO;10.000;", "06/09/2026;JUMBO;20.000;", "07/09/2026;RAPPI;5.000;",
        "08/09/2026;SUELDO;;900.000",
    ))
    body = client.get("/api/monthly", params={"months": 4}).json()
    assert body["months"] == ["2026-06", "2026-07", "2026-08", "2026-09"]
    totals = {s["month"]: s["total"] for s in body["series"]}
    assert totals == {"2026-06": 0, "2026-07": 10000, "2026-08": 0, "2026-09": 25000}
    assert body["series"][3]["by_category"] == {"Supermercado": 20000, "Delivery": 5000}
    assert body["categories"] == ["Supermercado", "Delivery"]  # sin Ingresos
    # agosto no tiene ningún movimiento: no hay con qué comparar
    assert body["month"] == "2026-09" and body["previous_month"] is None
    assert body["changes"] == []


def test_monthly_previous_with_only_income_counts_as_data(client):
    upload(client, rows("05/08/2026;SUELDO;;900.000", "05/09/2026;RAPPI;10.000;"))
    body = client.get("/api/monthly", params={"months": 1}).json()
    assert body["previous_month"] == "2026-08"
    assert body["changes"] == [{"category": "Delivery", "current": 10000, "previous": 0,
                                "diff": 10000, "change_pct": None}]


def test_monthly_change_pct_and_explicit_month(client):
    upload(client, rows("05/08/2026;RAPPI;10.000;", "05/09/2026;RAPPI;14.000;", "05/10/2026;RAPPI;1.000;"))
    body = client.get("/api/monthly", params={"months": 1, "month": "2026-09"}).json()
    assert body["months"] == ["2026-09"] and body["month"] == "2026-09"
    assert body["changes"] == [{"category": "Delivery", "current": 14000, "previous": 10000,
                                "diff": 4000, "change_pct": 40.0}]


def test_monthly_crosses_year_boundary(client):
    upload(client, rows("05/01/2027;RAPPI;1.000;"))
    assert client.get("/api/monthly", params={"months": 3}).json()["months"] == [
        "2026-11", "2026-12", "2027-01"]


@pytest.mark.parametrize("params", [{"months": 0}, {"months": 25}, {"month": "2026-13"}])
def test_monthly_invalid_params_422(client, params):
    assert client.get("/api/monthly", params=params).status_code == 422


def test_budget_states_and_order(client):
    upload(client, rows("05/09/2026;JUMBO;50.000;", "05/09/2026;RAPPI;85.000;", "06/09/2026;PIZZA;120.000;",
                        "06/09/2026;CINEMARK;10.000;"))
    client.put("/api/budgets/Supermercado", json={"limit": 100000})   # 50% ok
    client.put("/api/budgets/Delivery", json={"limit": 100000})       # 85% warning
    client.put("/api/budgets/Comida", json={"limit": 100000})         # 120% over
    client.put("/api/budgets/Entretención", json={"limit": 10000})    # 100% -> warning
    body = client.get("/api/budgets").json()
    assert body["month"] == "2026-09"
    got = [(b["category"], b["status"], b["percentage"], b["remaining"]) for b in body["budgets"]]
    assert got == [
        ("Comida", "over", 120.0, -20000),
        ("Entretención", "warning", 100.0, 0),
        ("Delivery", "warning", 85.0, 15000),
        ("Supermercado", "ok", 50.0, 50000),
    ]


def test_budget_other_month_and_defaults(client):
    assert client.get("/api/budgets").json()["budgets"] == []
    upload(client, rows("05/09/2026;JUMBO;50.000;"))
    client.put("/api/budgets/Supermercado", json={"limit": 100000})
    other = client.get("/api/budgets", params={"month": "2026-08"}).json()
    assert other["month"] == "2026-08" and other["budgets"][0]["spent"] == 0


def test_put_budget_returns_computed_and_normalizes(client):
    upload(client, rows("05/09/2026;JUMBO;50.000;"))
    resp = client.put("/api/budgets/supermercado", json={"limit": 80000})
    assert resp.status_code == 200
    assert resp.json() == {"category": "Supermercado", "limit": 80000, "spent": 50000,
                           "remaining": 30000, "percentage": 62.5, "status": "ok"}
    client.put("/api/budgets/Supermercado", json={"limit": 40000})  # actualiza, no duplica
    assert len(client.get("/api/budgets").json()["budgets"]) == 1


@pytest.mark.parametrize("limit", [0, -5, 1_000_000_001, "abc", 1.5, None, True])
def test_put_budget_invalid_limit_422(client, limit):
    assert client.put("/api/budgets/Comida", json={"limit": limit}).status_code == 422


def test_put_budget_invalid_category_422(client):
    assert client.put("/api/budgets/" + "x" * 41, json={"limit": 10}).status_code == 422


def test_delete_budget(client):
    client.put("/api/budgets/Comida", json={"limit": 10})
    assert client.delete("/api/budgets/comida").json() == {"deleted": True}
    assert client.delete("/api/budgets/Comida").status_code == 404


def test_subscriptions_api(client):
    upload(client, rows(
        "01/09/2026;GIMNASIO PACIFIC;30.000;", "01/10/2026;GIMNASIO PACIFIC;30.000;",
        "01/11/2026;GIMNASIO PACIFIC;31.000;",
        "05/11/2026;NETFLIX;8.000;",
        "03/09/2026;TRANSF A TERCEROS;100.000;", "03/10/2026;TRANSF A TERCEROS;100.000;",
        "04/09/2026;JUMBO;10.000;", "20/09/2026;JUMBO;10.000;", "04/10/2026;JUMBO;10.000;",
        "20/10/2026;JUMBO;10.000;",
    ))
    body = client.get("/api/subscriptions").json()
    got = {s["merchant"]: s for s in body["subscriptions"]}
    assert set(got) == {"GIMNASIO PACIFIC", "NETFLIX"}
    assert got["GIMNASIO PACIFIC"]["source"] == "pattern"
    assert got["GIMNASIO PACIFIC"]["monthly_amount"] == 31000
    assert got["GIMNASIO PACIFIC"]["last_charge"] == "2026-11-01"
    assert body["count"] == len(got)
    assert body["monthly_total"] == sum(s["monthly_amount"] for s in got.values())
    assert [s["monthly_amount"] for s in body["subscriptions"]] == sorted(
        (s["monthly_amount"] for s in body["subscriptions"]), reverse=True)


def test_sample_csv_insights(client):
    upload(client, SAMPLE.read_bytes())
    subs = {s["merchant"]: s for s in client.get("/api/subscriptions").json()["subscriptions"]}
    assert subs["GIMNASIO PACIFIC"]["source"] == "pattern"
    assert subs["NETFLIX.COM"]["source"] == "both"
    assert "TRANSF A TERCEROS" not in subs
    changes = {c["category"]: c for c in client.get("/api/monthly").json()["changes"]}
    assert changes["Delivery"]["change_pct"] > 30
