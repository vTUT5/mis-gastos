"""Validación y normalización de nombres de categoría (funciones puras)."""
import unicodedata

from .models import CATEGORY_MAX_LEN


class InvalidCategory(ValueError):
    """El nombre de categoría no cumple las reglas."""


def validate_category(raw: str, known: list[str]) -> str:
    """Devuelve la categoría limpia, usando la capitalización de `known` si ya existe.

    Reglas: se normaliza a NFC y se colapsan los espacios (también internos); de 1 a 40
    caracteres, sin caracteres de control, sin "/" ni "\\" y no puede ser solo puntos.
    Ej.: "delivery" -> "Delivery" si "Delivery" ya existe en `known`.
    """
    if not isinstance(raw, str):
        raise InvalidCategory("La categoría debe ser texto.")
    normalized = unicodedata.normalize("NFC", raw).strip()
    name = " ".join(normalized.split())
    if not 1 <= len(name) <= CATEGORY_MAX_LEN:
        raise InvalidCategory(f"La categoría debe tener entre 1 y {CATEGORY_MAX_LEN} caracteres.")
    if any(unicodedata.category(ch).startswith("C") for ch in normalized):
        raise InvalidCategory("La categoría no puede tener caracteres de control.")
    if "/" in name or "\\" in name:
        raise InvalidCategory('La categoría no puede contener "/" ni "\\".')
    if not name.strip("."):
        raise InvalidCategory("La categoría no puede ser solo puntos.")
    wanted = name.casefold()
    for existing in known:
        if existing.casefold() == wanted:
            return existing
    return name


def merge_categories(*groups: list[str]) -> list[str]:
    """Une listas conservando el orden y sin duplicados (insensible a mayúsculas)."""
    seen: set[str] = set()
    merged: list[str] = []
    for group in groups:
        for name in group:
            key = name.casefold()
            if key not in seen:
                seen.add(key)
                merged.append(name)
    return merged
