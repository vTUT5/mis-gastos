"""Limpieza de descripciones bancarias para obtener el nombre del comercio."""
import re
import unicodedata

# Prefijos que los bancos/procesadores agregan al inicio de la glosa.
_PREFIX_RE = re.compile(
    r"^(?:"
    r"PAGO\s+EN\s+LINEA\b"  # las variantes largas van antes que "PAGO" a secas
    r"|PAGO\s+AUTOMATICO\b"
    r"|PAC\b"
    r"|COMPRA\s+(?:NAC|INT)\b"
    r"|COMPRA\b"
    r"|PAGO\b"
    r"|CARGO\b"
    r"|(?:PAYU|MERPAGO|MP|DL)\s*\*"
    r")\s*"
)
_DATE_RE = re.compile(r"(?<![A-Z0-9])\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?(?![A-Z0-9])")
_ISO_DATE_RE = re.compile(r"(?<![A-Z0-9])\d{4}-\d{2}-\d{2}(?![A-Z0-9])")
_NUMBER_RE = re.compile(r"(?<![A-Z0-9])\d{3,}(?![A-Z0-9])")
_SUFFIX_RE = re.compile(r"\s+(?:SANTIAGO\s+)?CL$|\s+SANTIAGO$")
_SPACES_RE = re.compile(r"\s+")


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _collapse(text: str) -> str:
    return _SPACES_RE.sub(" ", text).strip(" -_.,;:/")


def clean_description(raw: str) -> str:
    """Devuelve el nombre del comercio a partir de la glosa del banco.

    Es conservador: si la limpieza dejara el texto vacío, devuelve el original
    normalizado (mayúsculas, sin tildes, espacios colapsados).
    """
    text = _strip_accents(str(raw or "")).upper()
    fallback = _collapse(text.replace("*", " "))

    text = _ISO_DATE_RE.sub(" ", text)
    text = _DATE_RE.sub(" ", text)
    text = _NUMBER_RE.sub(" ", text)
    text = _collapse(text)

    previous = None
    while previous != text:  # los prefijos pueden venir encadenados
        previous = text
        text = _PREFIX_RE.sub("", text).strip()

    text = _SUFFIX_RE.sub("", text)
    text = _collapse(text.replace("*", " "))

    return text or fallback
