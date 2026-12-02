"""Tests del parser de cartolas (CSV / Excel)."""
import io
from dataclasses import asdict
from datetime import date

import pytest
from openpyxl import Workbook

from app.parser import ParseError, _find_columns, parse_amount, parse_date, parse_file

CSV_CARGO_ABONO = (
    "Fecha;Descripción;Cargos;Abonos;Saldo\n"
    "01/09/2026;ABONO SUELDO;;1.450.000;2.250.000\n"
    "02/09/2026;COMPRA JUMBO;55.210;;2.194.790\n"
)


def rows_of(content, name="c.csv"):
    return [asdict(row) for row in parse_file(content, name).rows]


def test_csv_semicolon_cargo_abono():
    rows = rows_of(CSV_CARGO_ABONO.encode("utf-8"))
    assert rows == [
        {"date": date(2026, 9, 1), "description_raw": "ABONO SUELDO", "amount": 1450000, "kind": "income"},
        {"date": date(2026, 9, 2), "description_raw": "COMPRA JUMBO", "amount": 55210, "kind": "expense"},
    ]


def test_csv_comma_separator():
    text = "Fecha,Descripcion,Monto\n2026-09-01,CAFE,-3500\n2026-09-02,SUELDO,500000\n"
    rows = rows_of(text.encode())
    assert [(r["amount"], r["kind"]) for r in rows] == [(3500, "expense"), (500000, "income")]


def test_csv_comma_separator_with_quoted_amounts():
    text = 'Fecha,Descripcion,Cargo,Abono\n01/09/2026,"COMPRA, TIENDA","1.234,50",\n'
    rows = rows_of(text.encode())
    assert rows[0]["amount"] == 1235
    assert rows[0]["description_raw"] == "COMPRA, TIENDA"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "latin-1"])
def test_encodings_with_accents(encoding):
    text = "Fecha;Descripción;Cargos;Abonos\n01/09/2026;CAFÉ ÑANDÚ;1.000;\n"
    rows = rows_of(text.encode(encoding))
    assert len(rows) == 1
    assert rows[0]["description_raw"] == "CAFÉ ÑANDÚ"
    assert rows[0]["amount"] == 1000


def test_junk_rows_before_header():
    text = "Banco Ficticio\nCuenta N° 1\n\nTitular: Demo\n" + CSV_CARGO_ABONO
    assert len(rows_of(text.encode())) == 2


def test_signed_single_amount_column():
    text = "Fecha;Detalle;Monto\n01/09/2026;A;-15.990\n02/09/2026;B;20.000\n"
    rows = rows_of(text.encode())
    assert (rows[0]["amount"], rows[0]["kind"]) == (15990, "expense")
    assert (rows[1]["amount"], rows[1]["kind"]) == (20000, "income")


def test_amount_always_positive_int():
    rows = rows_of(CSV_CARGO_ABONO.encode())
    assert all(isinstance(r["amount"], int) and r["amount"] > 0 for r in rows)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("12.300", 12300),
        ("$4.590", 4590),
        ("-15.990", -15990),
        ("1.234,50", 1235),
        ("$1.000.000", 1000000),
        ("", 0),
        ("   ", 0),
        (None, 0),
        ("abc", 0),
        ("1,234.50", 1235),
        ("(5.000)", -5000),
        (4590, 4590),
        (12.5, 13),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["03/11/2026", "03-11-2026", "2026-11-03", "3/11/2026", "03/11/26"],
)
def test_parse_date_formats(raw):
    assert parse_date(raw) == date(2026, 11, 3)


@pytest.mark.parametrize("raw", ["", None, "Saldo final", "31/02/2026", "13/13/2026"])
def test_parse_date_invalid(raw):
    assert parse_date(raw) is None


def test_date_is_day_first():
    assert parse_date("04/05/2026") == date(2026, 5, 4)


def test_totals_and_saldo_rows_discarded():
    text = CSV_CARGO_ABONO + "Saldo final;;;;2.194.790\nTotales;;55.210;1.450.000;\n"
    assert len(rows_of(text.encode())) == 2


def test_empty_amount_rows_discarded():
    text = "Fecha;Descripción;Cargos;Abonos\n01/09/2026;SIN MONTO;;\n02/09/2026;OK;100;\n"
    rows = rows_of(text.encode())
    assert [r["description_raw"] for r in rows] == ["OK"]


def test_header_only_raises_no_valid_rows():
    with pytest.raises(ParseError, match="No se encontraron movimientos"):
        parse_file(b"Fecha;Descripcion;Cargos;Abonos\n", "c.csv")


def test_dates_without_year_raise_no_valid_rows():
    text = "Fecha;Descripcion;Cargos;Abonos\n01/09;JUMBO;1.000;\n02/09;SUELDO;;5.000\n"
    with pytest.raises(ParseError, match="No se encontraron movimientos"):
        parse_file(text.encode(), "c.csv")


def test_skipped_counts_bad_dates_and_empty_amounts_but_not_totals():
    text = (
        "Fecha;Descripcion;Cargos;Abonos\n"
        "01/09/2026;OK;100;\n"
        "01/09;SIN ANIO;200;\n"
        "02/09/2026;SIN MONTO;;\n"
        "Saldo final;;;300\n"
        ";;;\n"
    )
    result = parse_file(text.encode(), "c.csv")
    assert len(result.rows) == 1
    assert result.skipped == 2


@pytest.mark.parametrize(
    "header",
    [
        "Fecha;Descripcion;Monto Cargo;Monto Abono",
        "Fecha;Descripcion;Monto Cargos;Monto Abonos",
        "Fecha;Detalle;Cheques o Cargos;Depositos o Abonos",
        "FECHA;GLOSA;Débito;Crédito",
    ],
)
def test_header_variants_cargo_abono(header):
    text = header + "\n01/09/2026;SUELDO;;1.450.000\n02/09/2026;JUMBO;55.210;\n"
    rows = rows_of(text.encode())
    assert [(r["description_raw"], r["amount"], r["kind"]) for r in rows] == [
        ("SUELDO", 1450000, "income"),
        ("JUMBO", 55210, "expense"),
    ]


def test_cargo_abono_have_priority_over_monto_and_no_column_reused():
    columns = _find_columns(["Fecha", "Descripcion", "Monto Cargo", "Monto Abono", "Monto"])
    assert "amount" not in columns
    assert len(set(columns.values())) == len(columns)


def test_single_monto_column_flag():
    text = "Fecha;Detalle;Monto\n01/09/2026;A;-15.990\n"
    assert parse_file(text.encode(), "c.csv").single_amount_column is True
    assert parse_file(CSV_CARGO_ABONO.encode(), "c.csv").single_amount_column is False


def test_row_with_cargo_and_abono_yields_two_movements():
    text = "Fecha;Descripcion;Cargos;Abonos\n01/09/2026;AJUSTE;1.000;2.500\n"
    rows = rows_of(text.encode())
    assert [(r["amount"], r["kind"]) for r in rows] == [(1000, "expense"), (2500, "income")]


def _xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_xlsx_native_date_and_numbers():
    content = _xlsx(
        [
            ["Banco Ficticio"],
            ["Fecha", "Descripción", "Cargos", "Abonos"],
            [date(2026, 9, 2), "COMPRA JUMBO", 55210, None],
            [date(2026, 9, 3), "SUELDO", None, 1450000],
            ["Saldo final", None, None, None],
        ]
    )
    rows = rows_of(content, "c.xlsx")
    assert rows == [
        {"date": date(2026, 9, 2), "description_raw": "COMPRA JUMBO", "amount": 55210, "kind": "expense"},
        {"date": date(2026, 9, 3), "description_raw": "SUELDO", "amount": 1450000, "kind": "income"},
    ]


def test_xlsx_text_amounts_and_dates():
    content = _xlsx([["Fecha", "Descripción", "Monto"], ["02/09/2026", "X", "-$4.590"]])
    rows = rows_of(content, "c.xlsx")
    assert rows[0]["date"] == date(2026, 9, 2)
    assert (rows[0]["amount"], rows[0]["kind"]) == (4590, "expense")


def test_corrupt_xlsx_raises():
    with pytest.raises(ParseError):
        parse_file(b"esto no es un excel", "c.xlsx")


def test_no_recognizable_columns():
    with pytest.raises(ParseError):
        parse_file(b"a;b;c\n1;2;3\n", "c.csv")


@pytest.mark.parametrize("content", [b"", b"   \n\n  "])
def test_empty_file(content):
    with pytest.raises(ParseError):
        parse_file(content, "c.csv")


def test_unsupported_extension():
    with pytest.raises(ParseError):
        parse_file(b"Fecha;Descripcion;Monto\n", "c.txt")


def test_header_beyond_scan_limit_not_found():
    text = "x\n" * 25 + CSV_CARGO_ABONO
    with pytest.raises(ParseError):
        parse_file(text.encode(), "c.csv")
