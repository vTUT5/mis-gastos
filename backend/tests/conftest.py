"""Fixtures compartidas. Usa una BD SQLite temporal, nunca gastos.db."""
import os
import sys
import tempfile
from pathlib import Path

# Debe fijarse ANTES de importar app.db (lee DATABASE_URL al importarse).
_TMP_DIR = tempfile.mkdtemp(prefix="gastos_tests_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR, 'test.db').as_posix()}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    """Cliente de pruebas con las tablas recién creadas y vacías."""
    Base.metadata.drop_all(engine)
    # Envía por defecto el header anti-CSRF que exige la API en POST/DELETE.
    headers = {"X-Requested-With": "XMLHttpRequest"}
    with TestClient(app, headers=headers) as test_client:  # el lifespan ejecuta init_db()
        yield test_client


@pytest.fixture()
def bare_client(client):
    """Cliente sin el header X-Requested-With (para probar el 403)."""
    with TestClient(app) as test_client:
        yield test_client
