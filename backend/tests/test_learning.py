"""Correcciones que aprenden (PATCH, reglas por comercio, categorías)."""
import pytest

from tests.test_api import HEADER, upload

CSV = (
    HEADER
    + "01/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;10.000;\n"
    + "05/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;20.000;\n"
    + "06/11/2026;COMPRA NAC RAPPI;7.000;\n"
    + "07/11/2026;SUELDO;;100.000\n"
)


def by_desc(client):
    out = {}
    for t in client.get("/api/transactions").json():
        out.setdefault(t["description_raw"], []).append(t)
    return out


def ferreteria_id(client):
    return by_desc(client)["COMPRA NAC FERRETERIA EL MARTILLO"][0]["id"]


@pytest.fixture()
def data(client):
    upload(client, CSV)
    return client


def test_transactions_expose_category_source_auto(data):
    assert all(t["category_source"] == "auto" for t in data.get("/api/transactions").json())


def test_patch_learns_and_recategorizes_all_same_merchant(data):
    tid = ferreteria_id(data)
    resp = data.patch(f"/api/transactions/{tid}", json={"category": "Hogar"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["merchant"] == "FERRETERIA EL MARTILLO" and body["category"] == "Hogar"
    assert body["updated_count"] == 2
    assert body["transaction"]["category_source"] == "user"
    rows = by_desc(data)
    assert all(t["category"] == "Hogar" and t["category_source"] == "user"
               for t in rows["COMPRA NAC FERRETERIA EL MARTILLO"])
    assert rows["COMPRA NAC RAPPI"][0]["category_source"] == "auto"


def test_rule_applies_to_new_upload(data):
    data.patch(f"/api/transactions/{ferreteria_id(data)}", json={"category": "Hogar"})
    upload(data, HEADER + "20/11/2026;COMPRA NAC FERRETERIA EL MARTILLO;5.000;\n")
    new = [t for t in data.get("/api/transactions").json() if t["date"] == "2026-11-20"][0]
    assert new["category"] == "Hogar" and new["category_source"] == "user"


def test_patch_normalizes_existing_capitalization(data):
    resp = data.patch(f"/api/transactions/{ferreteria_id(data)}", json={"category": "  delivery "})
    assert resp.json()["category"] == "Delivery"


def test_patch_updates_existing_rule(data):
    tid = ferreteria_id(data)
    data.patch(f"/api/transactions/{tid}", json={"category": "Hogar"})
    data.patch(f"/api/transactions/{tid}", json={"category": "Compras"})
    rules = data.get("/api/merchant-rules").json()
    assert len(rules) == 1 and rules[0]["category"] == "Compras"
    assert rules[0]["transaction_count"] == 2 and "T" in rules[0]["updated_at"]


@pytest.mark.parametrize("bad", ["", "   ", "x" * 41, "a\x00b", "a\nb"])
def test_patch_invalid_category_422(data, bad):
    assert data.patch(f"/api/transactions/{ferreteria_id(data)}", json={"category": bad}).status_code == 422


def test_patch_missing_or_wrong_type_422(data):
    tid = ferreteria_id(data)
    assert data.patch(f"/api/transactions/{tid}", json={}).status_code == 422
    assert data.patch(f"/api/transactions/{tid}", json={"category": 5}).status_code == 422


def test_patch_404(data):
    resp = data.patch("/api/transactions/99999", json={"category": "Hogar"})
    assert resp.status_code == 404 and resp.json() == {"detail": "Movimiento no encontrado"}


def test_rule_on_income_merchant(data):
    tid = by_desc(data)["SUELDO"][0]["id"]
    data.patch(f"/api/transactions/{tid}", json={"category": "Trabajo"})
    upload(data, HEADER + "08/11/2026;SUELDO;;5.000\n")
    assert all(t["category"] == "Trabajo" for t in by_desc(data)["SUELDO"])


def test_delete_rule_reclassifies_auto(data):
    tid = ferreteria_id(data)
    data.patch(f"/api/transactions/{tid}", json={"category": "Hogar"})
    resp = data.delete("/api/merchant-rules/FERRETERIA%20EL%20MARTILLO")
    assert resp.json() == {"deleted": True, "reclassified": 2}
    assert all(t["category"] == "Sin categoría" and t["category_source"] == "auto"
               for t in by_desc(data)["COMPRA NAC FERRETERIA EL MARTILLO"])
    assert data.get("/api/merchant-rules").json() == []
    assert data.delete("/api/merchant-rules/FERRETERIA%20EL%20MARTILLO").status_code == 404


def test_delete_rule_restores_rules_json_category(data):
    rid = by_desc(data)["COMPRA NAC RAPPI"][0]["id"]
    data.patch(f"/api/transactions/{rid}", json={"category": "Comida"})
    data.delete("/api/merchant-rules/RAPPI")
    assert by_desc(data)["COMPRA NAC RAPPI"][0]["category"] == "Delivery"


def test_new_category_in_categories_list(data):
    data.patch(f"/api/transactions/{ferreteria_id(data)}", json={"category": "Hogar"})
    data.put("/api/budgets/Mascotas", json={"limit": 1000})
    cats = data.get("/api/categories").json()
    assert cats.index("Ingresos") < cats.index("Hogar")
    assert "Mascotas" in cats and len(cats) == len({c.casefold() for c in cats})
    assert cats[cats.index("Sin categoría") + 1] == "Ingresos"


def test_merchant_rules_sorted_by_merchant(data):
    data.patch(f"/api/transactions/{ferreteria_id(data)}", json={"category": "Hogar"})
    data.patch(f"/api/transactions/{by_desc(data)['COMPRA NAC RAPPI'][0]['id']}", json={"category": "Comida"})
    merchants = [r["merchant"] for r in data.get("/api/merchant-rules").json()]
    assert merchants == sorted(merchants) and len(merchants) == 2


def test_delete_transactions_keeps_rules_and_budgets(data):
    data.patch(f"/api/transactions/{ferreteria_id(data)}", json={"category": "Hogar"})
    data.put("/api/budgets/Hogar", json={"limit": 50000})
    data.delete("/api/transactions")
    assert len(data.get("/api/merchant-rules").json()) == 1
    assert len(data.get("/api/budgets").json()["budgets"]) == 1


def test_new_mutating_routes_require_xhr_header(data, bare_client):
    tid = ferreteria_id(data)
    calls = [
        bare_client.patch(f"/api/transactions/{tid}", json={"category": "Hogar"}),
        bare_client.delete("/api/merchant-rules/RAPPI"),
        bare_client.put("/api/budgets/Hogar", json={"limit": 10}),
        bare_client.delete("/api/budgets/Hogar"),
    ]
    assert all(r.status_code == 403 for r in calls)
