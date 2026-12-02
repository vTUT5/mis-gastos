"""Tests del clasificador por reglas."""
import pytest

from app.classifier import classify


@pytest.mark.parametrize(
    "merchant,category",
    [
        ("JUMBO MAIPU", "Supermercado"),
        ("LIDER EXPRESS", "Supermercado"),
        ("SANTA ISABEL", "Supermercado"),
        ("COPEC PROVIDENCIA", "Transporte"),
        ("METRO", "Transporte"),
        ("UBER TRIP", "Transporte"),
        ("RAPPI", "Delivery"),
        ("PEDIDOSYA", "Delivery"),
        ("STARBUCKS", "Comida"),
        ("MCDONALDS", "Comida"),
        ("NETFLIX.COM", "Suscripciones"),
        ("SPOTIFY", "Suscripciones"),
        ("ENEL DISTRIBUCION", "Servicios básicos"),
        ("AGUAS ANDINAS", "Servicios básicos"),
        ("CRUZ VERDE", "Salud"),
        ("FARMACIAS AHUMADA", "Salud"),
        ("CINEMARK", "Entretención"),
        ("FALABELLA", "Compras"),
        ("MERCADOLIBRE", "Compras"),
        ("TRANSF A TERCEROS", "Transferencias"),
    ],
)
def test_known_merchants(merchant, category):
    assert classify(merchant, "expense") == category


def test_uber_eats_is_delivery_not_transport():
    assert classify("UBER EATS", "expense") == "Delivery"
    assert classify("UBER TRIP", "expense") == "Transporte"


def test_word_boundary_maximo_not_subscription():
    assert classify("MAXIMO", "expense") != "Suscripciones"
    assert classify("HBO MAX", "expense") == "Suscripciones"


@pytest.mark.parametrize(
    "merchant,category",
    [
        ("CAFE PARIS", "Comida"),
        ("CAFE PASEO AHUMADA", "Comida"),
        ("PANADERIA SAN JUSTO", "Comida"),
        ("PIZZERIA MAX", "Comida"),
        ("TRANSFERENCIAS ENTRE CUENTAS", "Transferencias"),
        ("DOMINOS", "Comida"),
        ("TIENDAS PARIS", "Compras"),
        ("PARIS.CL", "Compras"),
        ("FARMACIAS AHUMADA", "Salud"),
        ("JUSTO APP", "Delivery"),
        ("CLARO CHILE", "Servicios básicos"),
        ("HBO MAX", "Suscripciones"),
    ],
)
def test_ambiguous_keywords_no_false_positives(merchant, category):
    assert classify(merchant, "expense") == category


@pytest.mark.parametrize("merchant", ["TIENDA DESCONOCIDA XYZ", "", None])
def test_unknown_is_uncategorized(merchant):
    assert classify(merchant, "expense") == "Sin categoría"


def test_income_always_ingresos():
    assert classify("JUMBO", "income") == "Ingresos"
    assert classify("", "income") == "Ingresos"


def test_case_and_accent_insensitive():
    assert classify("jumbo maipu", "expense") == "Supermercado"
    assert classify("Cinemark", "expense") == "Entretención"
    assert classify("clínica alemana", "expense") == "Salud"
