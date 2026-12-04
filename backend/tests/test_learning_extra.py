"""Aprendizaje: huecos adicionales (capitalizacion, reglas repetidas, re-subidas, validacion, URLs)."""
import datetime as dt
from urllib.parse import quote

import pytest

from app.db import SessionLocal
from app.models import MerchantRule, Transaction
from tests.test_api import HEADER, upload
from tests.test_learning import by_desc


def rows(*lines):
    return HEADER + "".join(f"{line}\n" for line in lines)


def tx_id(client, desc):
    return by_desc(client)[desc][0]["id"]


@pytest.fixture()
def data(client):
    upload(client, rows(
        "01/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;10.000;",
        "05/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;20.000;",
        "06/11/2026;COMPRA NAC RAPPI;7.000;",
        "07/11/2026;COMPRA NAC LIBRERIA ÑANDU;3.000;",
        "08/11/2026;NETFLIX;9.000;",
    ))
    return client


def patch(client, tid, category):
    return client.patch(f"/api/transactions/{tid}", json={"category": category})


# ---------- capitalizacion ----------
def test_lowercase_reuses_existing_user_category(data):
    assert patch(data, tx_id(data, "COMPRA NAC FERRETERIA EL MARTILLO"), "Hogar").json()["category"] == "Hogar"
    resp = patch(data, tx_id(data, "COMPRA NAC LIBRERIA ÑANDU"), "hogar")
    assert resp.json()["category"] == "Hogar"
    rules = {r["merchant"]: r["category"] for r in data.get("/api/merchant-rules").json()}
    assert set(rules.values()) == {"Hogar"}
    cats = data.get("/api/categories").json()
    assert cats.count("Hogar") == 1 and "hogar" not in cats


def test_uppercase_variants_reuse_category_from_budget(data):
    data.put("/api/budgets/Mascotas", json={"limit": 5000})
    for variant in ("MASCOTAS", "mascotas", "MaScOtAs", "  mascotas  "):
        assert patch(data, tx_id(data, "COMPRA NAC RAPPI"), variant).json()["category"] == "Mascotas"


def test_rules_json_category_capitalization_wins(data):
    assert patch(data, tx_id(data, "COMPRA NAC RAPPI"), "SUSCRIPCIONES").json()["category"] == "Suscripciones"


def test_new_category_keeps_first_capitalization_then_reused(data):
    assert patch(data, tx_id(data, "COMPRA NAC RAPPI"), "ViAjEs").json()["category"] == "ViAjEs"
    assert patch(data, tx_id(data, "NETFLIX"), "viajes").json()["category"] == "ViAjEs"


def test_category_with_accents_is_case_insensitive(data):
    assert patch(data, tx_id(data, "NETFLIX"), "ENTRETENCIÓN").json()["category"] == "Entretención"


# ---------- corregir dos veces ----------
def test_correct_same_merchant_twice_single_rule_and_latest_wins(data):
    tid = tx_id(data, "COMPRA NAC FERRETERIA EL MARTILLO")
    first = patch(data, tid, "Hogar").json()
    other = by_desc(data)["COMPRA NAC FERRETERIA EL MARTILLO"][1]["id"]
    second = patch(data, other, "Compras").json()  # otro movimiento del mismo comercio
    assert first["updated_count"] == 2 and second["updated_count"] == 2
    rules = data.get("/api/merchant-rules").json()
    assert len(rules) == 1 and rules[0]["category"] == "Compras"
    assert all(t["category"] == "Compras" for t in by_desc(data)["COMPRA NAC FERRETERIA EL MARTILLO"])
    # 'Hogar' ya no esta en uso: no debe seguir listada como categoria
    assert "Hogar" not in data.get("/api/categories").json()


def test_correct_to_same_category_is_idempotent(data):
    tid = tx_id(data, "COMPRA NAC RAPPI")
    patch(data, tid, "Comida")
    resp = patch(data, tid, "Comida")
    assert resp.status_code == 200 and len(data.get("/api/merchant-rules").json()) == 1


def test_updated_at_changes_when_rule_updated(data):
    tid = tx_id(data, "COMPRA NAC RAPPI")
    patch(data, tid, "Comida")
    first = data.get("/api/merchant-rules").json()[0]["updated_at"]
    patch(data, tid, "Salud")
    second = data.get("/api/merchant-rules").json()[0]["updated_at"]
    assert second >= first


# ---------- re-subida con duplicados + filas nuevas ----------
def test_reupload_with_duplicates_and_new_rows_applies_rule_only_to_new(data):
    patch(data, tx_id(data, "COMPRA NAC FERRETERIA EL MARTILLO"), "Hogar")
    body = upload(data, rows(
        "01/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;10.000;",   # duplicado
        "06/11/2026;COMPRA NAC RAPPI;7.000;",                      # duplicado
        "20/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;4.000;",     # nueva, comercio con regla
        "21/11/2026;COMPRA NAC RAPPI;5.000;",                      # nueva, sin regla -> rules.json
    )).json()
    assert body["imported"] == 2 and body["duplicates"] == 2 and body["total_rows"] == 4
    txs = data.get("/api/transactions").json()
    assert len(txs) == 7
    new_f = next(t for t in txs if t["date"] == "2026-11-20")
    new_r = next(t for t in txs if t["date"] == "2026-11-21")
    assert (new_f["category"], new_f["category_source"]) == ("Hogar", "user")
    assert (new_r["category"], new_r["category_source"]) == ("Delivery", "auto")
    # los existentes conservan su estado
    old_r = next(t for t in txs if t["date"] == "2026-11-06")
    assert (old_r["category"], old_r["category_source"]) == ("Delivery", "auto")


def test_rule_survives_delete_all_transactions_and_applies_on_reload(data):
    patch(data, tx_id(data, "COMPRA NAC FERRETERIA EL MARTILLO"), "Hogar")
    data.delete("/api/transactions")
    upload(data, rows("02/12/2026;COMPRA NAC FERRETERIA EL MARTILLO;1.000;"))
    t = data.get("/api/transactions").json()[0]
    assert (t["category"], t["category_source"]) == ("Hogar", "user")


def test_rule_matches_merchant_with_different_raw_description(data):
    patch(data, tx_id(data, "COMPRA NAC FERRETERIA EL MARTILLO"), "Hogar")
    upload(data, rows("22/11/2026;PAGO FERRETERIA EL MARTILLO 12/11;2.500;"))
    t = next(t for t in data.get("/api/transactions").json() if t["date"] == "2026-11-22")
    assert t["merchant"] == "FERRETERIA EL MARTILLO" and t["category"] == "Hogar"


# ---------- olvidar regla ----------
def test_forget_rule_returns_to_rules_json_category(data):
    tid = tx_id(data, "NETFLIX")
    patch(data, tid, "Entretención")
    assert by_desc(data)["NETFLIX"][0]["category"] == "Entretención"
    resp = data.delete("/api/merchant-rules/NETFLIX")
    assert resp.json() == {"deleted": True, "reclassified": 1}
    t = by_desc(data)["NETFLIX"][0]
    assert (t["category"], t["category_source"]) == ("Suscripciones", "auto")


def test_forget_rule_on_income_merchant_returns_ingresos(client):
    upload(client, rows("07/11/2026;SUELDO;;100.000"))
    tid = client.get("/api/transactions").json()[0]["id"]
    patch(client, tid, "Trabajo")
    client.delete("/api/merchant-rules/SUELDO", params={"kind": "income"})
    assert client.get("/api/transactions").json()[0]["category"] == "Ingresos"


def test_forget_rule_reclassifies_only_that_merchant(data):
    patch(data, tx_id(data, "NETFLIX"), "Hogar")
    patch(data, tx_id(data, "COMPRA NAC RAPPI"), "Comida")
    data.delete("/api/merchant-rules/NETFLIX")
    assert by_desc(data)["COMPRA NAC RAPPI"][0]["category"] == "Comida"
    assert by_desc(data)["COMPRA NAC RAPPI"][0]["category_source"] == "user"


def test_forgotten_rule_no_longer_applies_to_new_upload(data):
    tid = tx_id(data, "COMPRA NAC FERRETERIA EL MARTILLO")
    patch(data, tid, "Hogar")
    data.delete("/api/merchant-rules/FERRETERIA%20EL%20MARTILLO")
    upload(data, rows("25/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;9.000;"))
    t = next(t for t in data.get("/api/transactions").json() if t["date"] == "2026-11-25")
    assert (t["category"], t["category_source"]) == ("Sin categoría", "auto")


# ---------- validacion de categoria ----------
@pytest.mark.parametrize("bad", [
    "", "   ", "\t", "x" * 41, " " + "x" * 41 + " ".strip() + "y",
    "a\x00b", "a\nb", "a\tb", "a\x7fb", "a\x1bb", "a​b", "a‮b", "a\r\nb",
])
def test_patch_rejects_bad_categories(data, bad):
    tid = tx_id(data, "COMPRA NAC RAPPI")
    assert patch(data, tid, bad).status_code == 422
    assert data.get("/api/merchant-rules").json() == []  # no se aprendio nada
    assert by_desc(data)["COMPRA NAC RAPPI"][0]["category_source"] == "auto"


@pytest.mark.parametrize("good", ["x", "x" * 40, "  " + "x" * 40 + "  ", "Ñandú ñ", "Cat con espacios", "日本語"])
def test_patch_accepts_valid_categories(data, good):
    resp = patch(data, tx_id(data, "COMPRA NAC RAPPI"), good)
    assert resp.status_code == 200
    assert resp.json()["category"] == good.strip()


def test_patch_41_chars_after_strip_is_422_but_40_with_padding_ok(data):
    tid = tx_id(data, "COMPRA NAC RAPPI")
    assert patch(data, tid, " " + "y" * 41 + " ").status_code == 422
    assert patch(data, tid, " " + "y" * 40 + " ").status_code == 200


def test_patch_null_and_list_category_422(data):
    tid = tx_id(data, "COMPRA NAC RAPPI")
    assert data.patch(f"/api/transactions/{tid}", json={"category": None}).status_code == 422
    assert data.patch(f"/api/transactions/{tid}", json={"category": ["a"]}).status_code == 422


def test_patch_bad_id_type_422(data):
    assert patch(data, "abc", "Hogar").status_code == 422


@pytest.mark.parametrize("bad", ["x" * 41, "a%00b", "a%0Ab", "%20%20", "a%7Fb"])
def test_put_budget_rejects_bad_category_names(client, bad):
    assert client.put(f"/api/budgets/{bad}", json={"limit": 10}).status_code == 422


# ---------- DELETE /merchant-rules con caracteres especiales ----------
def _insert_rule_with_tx(merchant, category="Hogar"):
    with SessionLocal() as s:
        s.add(MerchantRule(merchant=merchant, category=category))
        s.add(Transaction(date=dt.date(2026, 11, 1), description_raw=merchant, merchant=merchant,
                          amount=1000, kind="expense", category=category, category_source="user"))
        s.commit()


@pytest.mark.parametrize("merchant", ["A/B", "TIENDA */X", "A*B", "50% OFF", "A?B#C", "ÑANDÚ & CIA", "A B  C"])
def test_delete_rule_with_special_chars_url_encoded(client, merchant):
    _insert_rule_with_tx(merchant)
    url = "/api/merchant-rules/" + quote(merchant, safe="")
    resp = client.delete(url)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted": True, "reclassified": 1}
    assert client.get("/api/merchant-rules").json() == []
    assert client.get("/api/transactions").json()[0]["category_source"] == "auto"


def test_delete_rule_with_slash_unencoded_path(client):
    _insert_rule_with_tx("A/B")
    assert client.delete("/api/merchant-rules/A/B").status_code == 200


def test_delete_unknown_rule_with_special_chars_404(client):
    assert client.delete("/api/merchant-rules/" + quote("NO/EXISTE*", safe="")).status_code == 404


def test_merchant_rule_listing_shows_slash_merchant(client):
    _insert_rule_with_tx("A/B")
    assert client.get("/api/merchant-rules").json()[0]["merchant"] == "A/B"


def test_new_mutating_routes_403_without_header_and_no_side_effect(data, bare_client):
    tid = tx_id(data, "COMPRA NAC RAPPI")
    assert bare_client.patch(f"/api/transactions/{tid}", json={"category": "Hogar"}).status_code == 403
    assert bare_client.put("/api/budgets/Hogar", json={"limit": 10}).status_code == 403
    assert bare_client.delete("/api/budgets/Hogar").status_code == 403
    assert bare_client.delete("/api/merchant-rules/A%2FB").status_code == 403
    assert bare_client.delete("/api/transactions").status_code == 403
    assert data.get("/api/merchant-rules").json() == []
    assert data.get("/api/budgets").json()["budgets"] == []
    assert len(data.get("/api/transactions").json()) == 5


@pytest.mark.parametrize("value", ["", "fetch", "XMLHTTPREQUEST", "xmlhttprequest"])
def test_xhr_header_value_check(data, value):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, headers={"X-Requested-With": value}) as c:
        status = c.put("/api/budgets/Hogar", json={"limit": 10}).status_code
    assert status == (200 if value.lower() == "xmlhttprequest" else 403)
