"""Utilidades varias."""

from __future__ import annotations


def parse_decimal(value, default: float = 0.0) -> float:
    """Convierte texto a float de forma tolerante.

    Acepta tanto punto como coma decimal (uso local: «1,5» == 1.5) y espacios.
    Devuelve ``default`` si el valor está vacío o no es numérico.
    """
    if value is None:
        return default
    text = str(value).strip().replace(" ", "")
    if not text:
        return default
    text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return default
