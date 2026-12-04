"""Correcciones de revisión: reglas por (comercio, tipo), categorías, meses, suscripciones activas,
presupuestos con ?month, limpieza de nombres y migración con `kind`."""
import sqlite3
from datetime import date

import pytest
from sqlalchemy import create_engine, inspect

from app.categories import InvalidCategory, validate_category
from app.cleaning import clean_description
from app.db import SessionLocal
from app.insights import build_monthly
from app.migrations import run_migrations
from app.models import MerchantRule, Transaction
from app.routers.transactions import _save_rule
from app.subscriptions import ACTIVE_WINDOW_DAYS, Charge, detect_subscriptions
from tests.test_api import HEADER, SAMPLE, upload
from tests.test_migrations import make_old_db


def rows(*lines):
    return HEADER + "".join(f"{line}\n" for line in lines)


def patch(client, tid, category):
    return client.patch(f"/api/transactions/{tid}", json={"category": category})


def txs(client):
    return client.get("/api/transactions").json()


@pytest.fixture()
def refund(client):
    """Un mismo comercio con un gasto y un abono (reembolso)."""
    upload(client, rows("05/11/2026;TIENDA X;10.000;", "06/11/2026;TIENDA X;;4.000",
                        "07/11/2026;TIENDA X;12.000;"))
    return client


# ---------- reglas por (merchant, kind) ----------
def test_patch_expense_does_not_touch_income_of_same_merchant(refund):
    expense = next(t for t in txs(refund) if t["kind"] == "expense")
    body = patch(refund, expense["id"], "Hogar").json()
    assert body["updated_count"] == 2
    by_kind = {}
    for t in txs(refund):
        by_kind.setdefault(t["kind"], []).append(t)
    assert {t["category"] for t in by_kind["expense"]} == {"Hogar"}
    assert [(t["category"], t["category_source"]) for t in by_kind["income"]] == [("Ingresos", "auto")]


def test_income_can_be_recategorized_independently(refund):
    income = next(t for t in txs(refund) if t["kind"] == "income")
    assert patch(refund, income["id"], "Reembolsos").json()["updated_count"] == 1
    assert {t["category"] for t in txs(refund) if t["kind"] == "expense"} == {"Sin categoría"}
    rules = refund.get("/api/merchant-rules").json()
    assert [(r["merchant"], r["kind"], r["category"], r["transaction_count"]) for r in rules] == [
        ("TIENDA X", "income", "Reembolsos", 1)]


def test_expense_to_ingresos_is_422_and_learns_nothing(refund):
    expense = next(t for t in txs(refund) if t["kind"] == "expense")
    resp = patch(refund, expense["id"], "ingresos")
    assert resp.status_code == 422
    assert resp.json() == {"detail": "La categoría Ingresos es solo para abonos"}
    assert refund.get("/api/merchant-rules").json() == []
    income = next(t for t in txs(refund) if t["kind"] == "income")
    assert patch(refund, income["id"], "Ingresos").status_code == 200


def test_rules_list_has_kind_and_per_kind_counts(refund):
    for t in txs(refund):
        patch(refund, t["id"], "Hogar" if t["kind"] == "expense" else "Reembolsos")
    rules = refund.get("/api/merchant-rules").json()
    assert [(r["kind"], r["transaction_count"]) for r in rules] == [("expense", 2), ("income", 1)]
    assert set(rules[0]) == {"merchant", "kind", "category", "transaction_count", "updated_at"}


def test_rule_without_transactions_counts_zero(client):
    with SessionLocal() as s:
        s.add(MerchantRule(merchant="FANTASMA", kind="income", category="X"))
        s.commit()
    assert client.get("/api/merchant-rules").json()[0]["transaction_count"] == 0


def test_delete_rule_by_kind_only_reclassifies_that_kind(refund):
    for t in txs(refund):
        patch(refund, t["id"], "Hogar" if t["kind"] == "expense" else "Reembolsos")
    resp = refund.delete("/api/merchant-rules/TIENDA%20X", params={"kind": "income"})
    assert resp.json() == {"deleted": True, "reclassified": 1}
    got = {t["kind"]: (t["category"], t["category_source"]) for t in txs(refund)}
    assert got == {"expense": ("Hogar", "user"), "income": ("Ingresos", "auto")}
    assert [r["kind"] for r in refund.get("/api/merchant-rules").json()] == ["expense"]


def test_delete_rule_default_kind_is_expense_and_404_for_other(refund):
    income = next(t for t in txs(refund) if t["kind"] == "income")
    patch(refund, income["id"], "Reembolsos")
    assert refund.delete("/api/merchant-rules/TIENDA%20X").status_code == 404
    assert refund.delete("/api/merchant-rules/TIENDA%20X", params={"kind": "income"}).status_code == 200


@pytest.mark.parametrize("kind", ["other", "", "EXPENSE"])
def test_delete_rule_invalid_kind_422(refund, kind):
    assert refund.delete("/api/merchant-rules/TIENDA%20X", params={"kind": kind}).status_code == 422


def test_upload_applies_rule_of_matching_kind(refund):
    for t in txs(refund):
        patch(refund, t["id"], "Hogar" if t["kind"] == "expense" else "Reembolsos")
    upload(refund, rows("10/11/2026;TIENDA X;3.000;", "11/11/2026;TIENDA X;;2.000"))
    new = {t["kind"]: (t["category"], t["category_source"]) for t in txs(refund) if t["date"] >= "2026-11-10"}
    assert new == {"expense": ("Hogar", "user"), "income": ("Reembolsos", "user")}


def test_upload_expense_rule_does_not_apply_to_new_income(refund):
    expense = next(t for t in txs(refund) if t["kind"] == "expense")
    patch(refund, expense["id"], "Hogar")
    upload(refund, rows("12/11/2026;TIENDA X;;2.000"))
    income = next(t for t in txs(refund) if t["date"] == "2026-11-12")
    assert (income["category"], income["category_source"]) == ("Ingresos", "auto")


def test_save_rule_retries_as_update_on_integrity_error(client):
    with SessionLocal() as other:
        other.add(MerchantRule(merchant="M", kind="expense", category="Vieja"))
        other.commit()
    with SessionLocal() as s:
        real, calls = s.scalar, {"n": 0}

        def stale_first(*args, **kwargs):  # simula que la regla aún no existía al hacer SELECT
            calls["n"] += 1
            return None if calls["n"] == 1 else real(*args, **kwargs)

        s.scalar = stale_first
        _save_rule(s, "M", "expense", "Nueva")
        s.commit()
    with SessionLocal() as s:
        rules = s.query(MerchantRule).all()
        assert [(r.merchant, r.kind, r.category) for r in rules] == [("M", "expense", "Nueva")]


def test_unique_constraint_per_merchant_kind(client):
    from sqlalchemy.exc import IntegrityError
    with SessionLocal() as s:
        s.add(MerchantRule(merchant="M", kind="expense", category="A"))
        s.add(MerchantRule(merchant="M", kind="income", category="B"))
        s.commit()
        s.add(MerchantRule(merchant="M", kind="income", category="C"))
        with pytest.raises(IntegrityError):
            s.commit()


# ---------- categorías ----------
@pytest.mark.parametrize("bad", ["A/B", "A\\B", "/", ".", "..", "....", " . "])
def test_validate_category_rejects_slashes_and_only_dots(bad):
    with pytest.raises(InvalidCategory):
        validate_category(bad, [])


@pytest.mark.parametrize("good", ["A.B", "v1.0", "...x", "x."])
def test_validate_category_accepts_dots_inside(good):
    assert validate_category(good, []) == good


def test_validate_category_nfc_and_collapses_spaces():
    assert validate_category("Educacio\u0301n", []) == "Educación"
    assert validate_category("  Mi   cat\u00a0 extra ", []) == "Mi cat extra"
    assert validate_category("mi  cat", ["Mi cat"]) == "Mi cat"


@pytest.mark.parametrize("bad", ["A/B", "A\\B", ".", ".."])
def test_patch_rejects_slash_and_dots_422(refund, bad):
    expense = next(t for t in txs(refund) if t["kind"] == "expense")
    assert patch(refund, expense["id"], bad).status_code == 422


@pytest.mark.parametrize("path", ["A%5CB", "..."])
def test_budget_routes_invalid_category_422(client, path):
    assert client.put(f"/api/budgets/{path}", json={"limit": 100}).status_code == 422
    assert client.delete(f"/api/budgets/{path}").status_code == 422


# ---------- /monthly ----------
def test_monthly_previous_month_without_any_movement_is_null(client):
    upload(client, rows("05/06/2026;RAPPI;10.000;", "05/09/2026;RAPPI;14.000;"))
    body = client.get("/api/monthly", params={"months": 1}).json()
    assert body["previous_month"] is None and body["changes"] == []
    assert body["series"][0]["total"] == 14000


def test_build_monthly_flag_default_keeps_previous():
    body = build_monthly([("2026-09", "A", 5)], ["2026-09"])
    assert body["previous_month"] == "2026-08"
    body = build_monthly([("2026-09", "A", 5)], ["2026-09"], previous_has_movements=False)
    assert body["previous_month"] is None and body["changes"] == []


def test_monthly_groups_in_sql_and_sums(client):
    upload(client, rows("05/09/2026;RAPPI;10.000;", "06/09/2026;RAPPI;5.000;", "07/09/2026;JUMBO;1.000;",
                        "08/09/2026;SUELDO;;900.000", "05/08/2026;RAPPI;2.000;"))
    body = client.get("/api/monthly", params={"months": 2}).json()
    assert body["series"][1]["by_category"] == {"Delivery": 15000, "Supermercado": 1000}
    assert body["changes"][0] == {"category": "Delivery", "current": 15000, "previous": 2000,
                                  "diff": 13000, "change_pct": 650.0}


# ---------- suscripciones ----------
def sub(merchant, *days, category="Sin categoría", amount=5000):
    return [Charge(merchant, category, date.fromisoformat(d), amount) for d in days]


def test_subscription_active_flag_and_totals():
    data = sub("VIVA", "2026-08-05", "2026-09-05", "2026-10-05", "2026-11-05")
    data += sub("VIEJA", "2026-05-03", "2026-06-03", "2026-07-03", amount=9000)
    data += [Charge("OTRO", "Compras", date(2026, 11, 20), 100)]  # fija el máximo: 2026-11-20
    result = detect_subscriptions(data)
    got = {s["merchant"]: s["active"] for s in result["subscriptions"]}
    assert got == {"VIVA": True, "VIEJA": False}
    assert result["monthly_total"] == 5000 and result["count"] == 1 and result["inactive_count"] == 1


def test_subscription_active_window_boundary():
    assert ACTIVE_WINDOW_DAYS == 45
    latest = date(2026, 11, 20)
    inside = sub("A", "2026-09-06", "2026-10-06")[:0] + sub("A", "2026-08-06", "2026-09-06")  # 75 dias
    edge = sub("B", "2026-09-05", "2026-10-05")  # 46 dias antes del maximo
    ok = sub("C", "2026-09-06", "2026-10-06")  # 45 dias exactos
    result = detect_subscriptions(inside + edge + ok + [Charge("Z", "Compras", latest, 1)])
    assert {s["merchant"]: s["active"] for s in result["subscriptions"]} == {
        "A": False, "B": False, "C": True}


def test_subscriptions_api_active_and_expense_only(client):
    upload(client, rows(
        "05/06/2026;GYM;30.000;", "05/07/2026;GYM;30.000;",
        "05/09/2026;NETFLIX;9.000;", "05/10/2026;NETFLIX;9.000;", "05/11/2026;NETFLIX;9.000;",
        "01/10/2026;SUELDO;;900.000", "01/11/2026;SUELDO;;900.000"))
    body = client.get("/api/subscriptions").json()
    got = {s["merchant"]: s["active"] for s in body["subscriptions"]}
    assert got == {"GYM": False, "NETFLIX": True}
    assert (body["count"], body["inactive_count"], body["monthly_total"]) == (1, 1, 9000)


# ---------- presupuestos ?month ----------
def test_put_budget_month_param(client):
    upload(client, rows("05/08/2026;RAPPI;10.000;", "05/09/2026;RAPPI;40.000;"))
    default = client.put("/api/budgets/Delivery", json={"limit": 100000}).json()
    assert default["spent"] == 40000
    august = client.put("/api/budgets/Delivery", params={"month": "2026-08"}, json={"limit": 100000}).json()
    assert august["spent"] == 10000 and august["percentage"] == 10.0
    assert client.put("/api/budgets/Delivery", params={"month": "2026-13"}, json={"limit": 1}).status_code == 422


# ---------- limpieza de nombres ----------
@pytest.mark.parametrize("raw,expected", [
    ("OPENAI CHATGPT SUBSCR", "OPENAI CHATGPT"),
    ("SPOTIFY P2A1B3C", "SPOTIFY"),
    ("DISNEY PLUS SUSCR", "DISNEY PLUS"),
    ("COMPRA INT DISNEY PLUS SUSCR", "DISNEY PLUS"),
    ("NETFLIX SUSCRIPCION", "NETFLIX"),
    ("HBO SUBSCRIPTION CL", "HBO"),
    ("SPOTIFY P2A1B3C SUBSCR", "SPOTIFY"),
    ("7 ELEVEN", "7 ELEVEN"),
    ("MCDONALD 24H", "MCDONALD 24H"),
    ("PLAYSTATION PS5", "PLAYSTATION PS5"),
    ("SUBSCR", "SUBSCR"),
    ("P2A1B3C", "P2A1B3C"),
    ("SUSCR NETFLIX", "SUSCR NETFLIX"),
])
def test_clean_trailing_noise(raw, expected):
    assert clean_description(raw) == expected
    assert clean_description(expected) == expected


def test_sample_still_classifies_and_detects_seven_subscriptions(client):
    upload(client, SAMPLE.read_bytes())
    merchants = {t["merchant"]: t["category"] for t in txs(client)}
    assert merchants["OPENAI CHATGPT"] == "Suscripciones" and merchants["SPOTIFY"] == "Suscripciones"
    assert merchants["DISNEY PLUS"] == "Suscripciones"
    body = client.get("/api/subscriptions").json()
    assert len(body["subscriptions"]) == 7, [s["merchant"] for s in body["subscriptions"]]
    assert body["inactive_count"] == 0 and body["count"] == 7


# ---------- migración crea merchant_rules con kind ----------
def test_migration_creates_merchant_rules_with_kind(tmp_path):
    db = tmp_path / "gastos.db"
    make_old_db(db)
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    assert "kind" in {c["name"] for c in inspect(engine).get_columns("merchant_rules")}
    con = sqlite3.connect(db)
    con.execute("INSERT INTO merchant_rules (merchant, kind, category, created_at, updated_at)"
                " VALUES ('M','expense','A','2026-01-01','2026-01-01')")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO merchant_rules (merchant, kind, category, created_at, updated_at)"
                    " VALUES ('M','expense','B','2026-01-01','2026-01-01')")
    con.close()
    engine.dispose()


def test_migration_restores_isolation_level_and_is_atomic_on_success(tmp_path):
    db = tmp_path / "gastos.db"
    make_old_db(db, rows=3)
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    with engine.connect() as conn:
        assert conn.connection.driver_connection.isolation_level == ""  # valor por defecto de pysqlite
    assert run_migrations(engine) == []
    engine.dispose()
