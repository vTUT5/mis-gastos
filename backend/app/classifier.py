"""Clasificador por reglas de palabras clave (datos en rules.json).

Cada keyword calza como palabra completa (con plural opcional). Cuando varias
keywords calzan, gana la más larga: es una HEURÍSTICA ("UBER EATS" gana a
"UBER"), no una garantía. Por eso las keywords ambiguas ("PARIS", "MAX",
"AHUMADA", "JUSTO", "CLARO") se reemplazaron por frases específicas
("TIENDAS PARIS", "HBO MAX", "FARMACIAS AHUMADA"...). Ante un falso positivo,
la solución es afinar rules.json, no el código.
"""
import json
import re
import unicodedata
from pathlib import Path

RULES_PATH = Path(__file__).with_name("rules.json")
UNCATEGORIZED = "Sin categoría"
INCOME = "Ingresos"


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.upper())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _load_rules() -> tuple[list[str], list[tuple[int, re.Pattern, str]]]:
    with RULES_PATH.open(encoding="utf-8") as f:
        raw: dict[str, list[str]] = json.load(f)
    categories = list(raw.keys())
    matchers: list[tuple[int, re.Pattern, str]] = []
    for category, keywords in raw.items():
        for keyword in dict.fromkeys(keywords):  # sin repetidos, conserva orden
            norm = _normalize(keyword).strip()
            if not norm:
                continue
            # Límites de palabra ("HBO" no debe calzar con "HBOX") y plural opcional
            # ("TRANSFERENCIAS", "DOMINOS").
            pattern = re.compile(rf"(?<![A-Z0-9]){re.escape(norm)}S?(?![A-Z0-9])")
            matchers.append((len(norm), pattern, category))
    # La keyword más larga (más específica) tiene prioridad; sort es estable.
    matchers.sort(key=lambda m: -m[0])
    return categories, matchers


_CATEGORIES, _MATCHERS = _load_rules()


def get_categories() -> list[str]:
    """Categorías de rules.json más 'Sin categoría' e 'Ingresos'."""
    return [*_CATEGORIES, UNCATEGORIZED, INCOME]


def classify(merchant: str, kind: str) -> str:
    if kind == "income":
        return INCOME
    text = _normalize(merchant or "")
    for _, pattern, category in _MATCHERS:
        if pattern.search(text):
            return category
    return UNCATEGORIZED
