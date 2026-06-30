"""Utilidades varias."""

from __future__ import annotations

import difflib
from typing import Dict, Optional


def match_nombre(nombre: str, candidatos: Dict[str, int]) -> Optional[int]:
    """Empareja un nombre (p. ej. detectado por la IA) con una entidad del maestro.

    ``candidatos`` es un dict ``{nombre_en_minusculas: id}``. Estrategia:
    coincidencia exacta → subcadena → similitud aproximada. Devuelve el id o
    ``None`` si no hay buena coincidencia.
    """
    if not nombre:
        return None
    objetivo = nombre.strip().lower()
    if objetivo in candidatos:
        return candidatos[objetivo]
    for nombre_cand, oid in candidatos.items():
        if objetivo in nombre_cand or nombre_cand in objetivo:
            return oid
    cercanos = difflib.get_close_matches(objetivo, list(candidatos), n=1, cutoff=0.6)
    return candidatos[cercanos[0]] if cercanos else None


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
