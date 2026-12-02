from pathlib import Path

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "cartola_ejemplo.csv"


def test_categories(client):
    categories = client.get("/api/categories").json()
    assert "Supermercado" in categories
    assert categories[-2:] == ["Sin categoría", "Ingresos"]


def test_upload_and_summary(client):
    content = SAMPLE.read_bytes()
    response = client.post("/api/upload", files={"file": ("cartola.csv", content)})
    assert response.status_code == 200
    body = response.json()
    assert body["imported"] > 0 and body["duplicates"] == 0

    again = client.post("/api/upload", files={"file": ("cartola.csv", content)}).json()
    assert again["imported"] == 0 and again["duplicates"] == body["total_rows"]

    summary = client.get("/api/summary").json()
    assert summary["total_expenses"] > 0
    assert summary["months_available"] == ["2026-11", "2026-10", "2026-09"]
