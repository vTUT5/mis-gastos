"""Tests de clean_description."""
import pytest

from app.cleaning import clean_description


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("COMPRA NAC 4413 PAYU*RAPPI", "RAPPI"),
        ("UBER *TRIP", "UBER TRIP"),
        ("MERPAGO*LIDER EXPRESS 12/10", "LIDER EXPRESS"),
        ("compra nac jumbo maipu", "JUMBO MAIPU"),
        ("CAFÉ ÑANDÚ", "CAFE NANDU"),
        ("  STARBUCKS    COSTANERA  ", "STARBUCKS COSTANERA"),
        ("COMPRA NAC JUMBO MAIPU SANTIAGO CL", "JUMBO MAIPU"),
        ("PAGO NETFLIX.COM 2026-11-03", "NETFLIX.COM"),
        ("TRANSF A TERCEROS", "TRANSF A TERCEROS"),
        ("PAGO EN LINEA ENEL", "ENEL"),
        ("PAGO AUTOMATICO AGUAS ANDINAS", "AGUAS ANDINAS"),
        ("PAC ENTEL", "ENTEL"),
        ("PACIFIC PARK", "PACIFIC PARK"),
        ("PAGO NETFLIX", "NETFLIX"),
    ],
)
def test_clean_description(raw, expected):
    assert clean_description(raw) == expected


@pytest.mark.parametrize("raw", ["COMPRA", "COMPRA NAC 4413", "12/10", "PAGO"])
def test_empty_result_falls_back_to_nonempty(raw):
    assert clean_description(raw) != ""


@pytest.mark.parametrize("raw", ["", None])
def test_empty_input(raw):
    assert clean_description(raw) == ""


def test_idempotent():
    once = clean_description("COMPRA NAC 4413 PAYU*RAPPI")
    assert clean_description(once) == once
