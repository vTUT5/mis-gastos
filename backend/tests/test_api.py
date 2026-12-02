"""Tests de la API."""
from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "cartola_ejemplo.csv"

HEADER = "Fecha;Descripción;Cargos;Abonos\n"


def upload(client, content, name="c.csv"):
    if isinstance(content, str):
        content = content.encode("utf-8")
    return client.post("/api/upload", files={"file": (name, content)})


@pytest.fixture()
def loaded(client):
    assert upload(client, SAMPLE.read_bytes()).status_code == 200
    return client


def test_upload_sample(client):
    body = upload(client, SAMPLE.read_bytes()).json()
    assert body["imported"] > 0
    assert body["duplicates"] == 0
    assert body["total_rows"] == body["imported"]


def test_reupload_all_duplicates(client):
    first = upload(client, SAMPLE.read_bytes()).json()
    second = upload(client, SAMPLE.read_bytes()).json()
    assert second["imported"] == 0
    assert second["duplicates"] == first["total_rows"]
    assert len(client.get("/api/transactions").json()) == first["imported"]


def test_identical_rows_in_one_file_both_imported(client):
    csv = HEADER + "05/11/2026;CAFE CENTRAL;2.500;\n05/11/2026;CAFE CENTRAL;2.500;\n"
    body = upload(client, csv).json()
    assert body["imported"] == 2
    assert len(client.get("/api/transactions").json()) == 2
    again = upload(client, csv).json()
    assert again["imported"] == 0 and again["duplicates"] == 2


def test_upload_extra_repeat_imports_only_new(client):
    one = HEADER + "05/11/2026;CAFE CENTRAL;2.500;\n"
    two = HEADER + "05/11/2026;CAFE CENTRAL;2.500;\n05/11/2026;CAFE CENTRAL;2.500;\n"
    upload(client, one)
    body = upload(client, two).json()
    assert body["imported"] == 1 and body["duplicates"] == 1


def test_upload_txt_rejected(client):
    assert upload(client, "hola", "c.txt").status_code == 400


def test_upload_empty_rejected(client):
    assert upload(client, b"", "c.csv").status_code == 400


def test_upload_unrecognized_columns(client):
    assert upload(client, "a;b\n1;2\n").status_code == 400


def test_upload_too_large(client):
    big = HEADER.encode() + b"x" * (5 * 1024 * 1024 + 10)
    assert upload(client, big).status_code == 413


def test_upload_response_contract(client):
    body = upload(client, SAMPLE.read_bytes()).json()
    assert set(body) == {"imported", "duplicates", "total_rows", "skipped", "warning"}
    assert body["skipped"] == 0 and body["warning"] is None


def test_upload_reports_skipped(client):
    csv = HEADER + "05/11/2026;OK;1.000;\n06/11;SIN ANIO;2.000;\n07/11/2026;SIN MONTO;;\n"
    body = upload(client, csv).json()
    assert body["imported"] == 1 and body["skipped"] == 2


def test_upload_dates_without_year_is_400(client):
    resp = upload(client, HEADER + "01/09;JUMBO;1.000;\n")
    assert resp.status_code == 400
    assert "No se encontraron movimientos" in resp.json()["detail"]


def test_upload_monto_cargo_abono_header(client):
    csv = "Fecha;Descripcion;Monto Cargo;Monto Abono\n01/09/2026;JUMBO;55.210;\n02/09/2026;SUELDO;;1.000.000\n"
    assert upload(client, csv).json()["imported"] == 2
    rows = {r["description_raw"]: r for r in client.get("/api/transactions").json()}
    assert rows["JUMBO"]["kind"] == "expense" and rows["JUMBO"]["category"] == "Supermercado"
    assert rows["SUELDO"]["kind"] == "income"


def test_upload_warning_when_unsigned_monto_all_income(client):
    csv = "Fecha;Descripcion;Monto\n01/09/2026;JUMBO;55.210\n02/09/2026;LIDER;1.000\n"
    assert "ingresos" in upload(client, csv).json()["warning"]
    signed = "Fecha;Descripcion;Monto\n01/09/2026;JUMBO;-55.210\n02/09/2026;SUELDO;1.000\n"
    assert upload(client, signed).json()["warning"] is None


def test_upload_cargo_and_abono_same_row_two_transactions(client):
    csv = HEADER + "01/09/2026;AJUSTE;1.000;2.500\n"
    assert upload(client, csv).json()["imported"] == 2


def test_upload_content_length_too_large_413_early(client):
    assert upload(client, b"x" * (7 * 1024 * 1024)).status_code == 413


def test_upload_and_delete_require_xhr_header(bare_client):
    resp = bare_client.post("/api/upload", files={"file": ("c.csv", HEADER.encode())})
    assert resp.status_code == 403 and resp.json() == {"detail": "Solicitud no permitida"}
    resp = bare_client.delete("/api/transactions")
    assert resp.status_code == 403 and resp.json() == {"detail": "Solicitud no permitida"}
    assert bare_client.get("/api/transactions").status_code == 200


def test_upload_classifies_and_cleans(client):
    csv = HEADER + "05/11/2026;COMPRA NAC 4413 PAYU*RAPPI;7.000;\n06/11/2026;SUELDO;;100.000\n"
    upload(client, csv)
    rows = {r["description_raw"]: r for r in client.get("/api/transactions").json()}
    assert rows["COMPRA NAC 4413 PAYU*RAPPI"]["merchant"] == "RAPPI"
    assert rows["COMPRA NAC 4413 PAYU*RAPPI"]["category"] == "Delivery"
    assert rows["SUELDO"]["category"] == "Ingresos"


def test_transactions_month_filter(loaded):
    everything = loaded.get("/api/transactions").json()
    nov = loaded.get("/api/transactions", params={"month": "2026-11"}).json()
    assert 0 < len(nov) < len(everything)
    assert all(t["date"].startswith("2026-11") for t in nov)
    assert loaded.get("/api/transactions", params={"month": "2020-01"}).json() == []


def test_transactions_category_filter(loaded):
    rows = loaded.get("/api/transactions", params={"category": "Supermercado"}).json()
    assert rows and all(t["category"] == "Supermercado" for t in rows)


def test_transactions_month_and_category(loaded):
    rows = loaded.get(
        "/api/transactions", params={"month": "2026-09", "category": "Supermercado"}
    ).json()
    assert all(t["date"].startswith("2026-09") and t["category"] == "Supermercado" for t in rows)


def test_transactions_ordered_by_date_desc(loaded):
    dates = [t["date"] for t in loaded.get("/api/transactions").json()]
    assert dates == sorted(dates, reverse=True)


def test_summary_matches_transactions(loaded):
    txs = loaded.get("/api/transactions").json()
    s = loaded.get("/api/summary").json()
    assert s["month"] is None
    assert s["total_expenses"] == sum(t["amount"] for t in txs if t["kind"] == "expense")
    assert s["total_income"] == sum(t["amount"] for t in txs if t["kind"] == "income")
    assert s["transaction_count"] == len(txs)
    assert sum(c["total"] for c in s["by_category"]) == s["total_expenses"]
    assert sum(c["count"] for c in s["by_category"]) == sum(1 for t in txs if t["kind"] == "expense")


def test_summary_percentages_and_order(loaded):
    s = loaded.get("/api/summary").json()
    assert abs(sum(c["percentage"] for c in s["by_category"]) - 100) < 1
    totals = [c["total"] for c in s["by_category"]]
    assert totals == sorted(totals, reverse=True)
    assert "Ingresos" not in [c["category"] for c in s["by_category"]]


def test_summary_months_available_desc(loaded):
    months = loaded.get("/api/summary").json()["months_available"]
    assert months == sorted(months, reverse=True)
    assert len(months) == len(set(months)) >= 2


def test_summary_with_month(loaded):
    month = loaded.get("/api/summary").json()["months_available"][0]
    s = loaded.get("/api/summary", params={"month": month}).json()
    txs = loaded.get("/api/transactions", params={"month": month}).json()
    assert s["month"] == month
    assert s["total_expenses"] == sum(t["amount"] for t in txs if t["kind"] == "expense")
    assert s["transaction_count"] == len(txs)
    assert len(s["months_available"]) >= 2  # no se filtra por mes


def test_summary_empty_db(client):
    s = client.get("/api/summary").json()
    assert s["total_expenses"] == 0 and s["by_category"] == [] and s["months_available"] == []


@pytest.mark.parametrize("bad", ["2026-13", "2026-00", "abc", "2026-1", "26-11"])
def test_invalid_month_422(client, bad):
    assert client.get("/api/summary", params={"month": bad}).status_code == 422
    assert client.get("/api/transactions", params={"month": bad}).status_code == 422


def test_categories(client):
    cats = client.get("/api/categories").json()
    assert "Delivery" in cats and cats[-2:] == ["Sin categoría", "Ingresos"]
    assert len(cats) == len(set(cats))


def test_delete_all(loaded):
    n = len(loaded.get("/api/transactions").json())
    assert loaded.delete("/api/transactions").json() == {"deleted": n}
    assert loaded.get("/api/transactions").json() == []
    assert loaded.delete("/api/transactions").json() == {"deleted": 0}
