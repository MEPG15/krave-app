"""Traductor NLP de pedidos (Sprint 2).

Usa Claude (SDK de Anthropic) para extraer datos estructurados de un pedido
escrito en lenguaje natural —tal como llega por WhatsApp— hacia un JSON con
canal, método de pago y la lista de productos con sus cantidades.

La extracción es *asistida*, no autónoma: el resultado siempre pasa por la
validación humana del operador (puede corregir cada fila). Por eso, si el LLM
no está configurado o falla, devolvemos una estructura vacía con un aviso para
que el operador complete manualmente, en lugar de romper la pantalla.
"""

from __future__ import annotations

import os
from typing import List, Optional

# Modelo por defecto: el más capaz de Anthropic (configurable por entorno).
MODEL = os.getenv("KRAVE_LLM_MODEL", "claude-opus-4-8")

# Herramienta de extracción: forzamos a Claude a devolver exactamente este
# esquema, de modo que el resultado sea JSON válido y parseable.
EXTRACTION_TOOL = {
    "name": "registrar_pedido",
    "description": (
        "Registra los datos estructurados de un pedido de un local de comidas "
        "extraídos de un mensaje en lenguaje natural."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "canal": {
                "type": "string",
                "description": (
                    "Canal de venta detectado: WhatsApp, Rappi, PedidosYa, Local "
                    "u otro mencionado en el texto. Vacío si no se identifica."
                ),
            },
            "metodo_pago": {
                "type": "string",
                "description": (
                    "Método de pago: Efectivo, Tarjeta, Transferencia, Mercado Pago "
                    "u otro mencionado. Vacío si no se identifica."
                ),
            },
            "items": {
                "type": "array",
                "description": "Productos pedidos con su cantidad.",
                "items": {
                    "type": "object",
                    "properties": {
                        "producto": {
                            "type": "string",
                            "description": (
                                "Nombre del producto. Si se parece a uno del "
                                "catálogo disponible, usa ese nombre exacto."
                            ),
                        },
                        "cantidad": {
                            "type": "number",
                            "description": "Cantidad pedida (por defecto 1).",
                        },
                    },
                    "required": ["producto", "cantidad"],
                },
            },
        },
        "required": ["canal", "metodo_pago", "items"],
    },
}


def _client():
    """Crea el cliente Anthropic si hay credenciales; si no, ``None``."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    try:
        from anthropic import Anthropic
    except ImportError:
        return None
    return Anthropic()


def extraer_pedido(texto: str, productos: Optional[List[str]] = None) -> dict:
    """Extrae canal, método de pago e items de un pedido en lenguaje natural.

    Devuelve siempre un dict con las claves ``canal``, ``metodo_pago``,
    ``items`` y, opcionalmente, ``aviso`` (cuando hubo que omitir la IA).
    """
    vacio = {"canal": "", "metodo_pago": "", "items": []}

    if not texto or not texto.strip():
        return {**vacio, "aviso": "El texto del pedido está vacío."}

    client = _client()
    if client is None:
        return {
            **vacio,
            "aviso": (
                "El traductor automático no está configurado "
                "(falta ANTHROPIC_API_KEY). Completa el pedido manualmente."
            ),
        }

    catalogo = ", ".join(productos) if productos else "(sin productos cargados)"
    system = (
        "Eres un asistente de un local de comidas que interpreta pedidos "
        "escritos en lenguaje natural (copiados de WhatsApp). Extrae el canal, "
        "el método de pago y cada producto con su cantidad. Mapea cada producto "
        "al nombre MÁS parecido del catálogo disponible cuando exista.\n"
        f"Catálogo de productos disponibles: {catalogo}."
    )

    try:
        message = client.messages.create(
            model=MODEL,
            max_tokens=1024,
            system=system,
            tools=[EXTRACTION_TOOL],
            tool_choice={"type": "tool", "name": "registrar_pedido"},
            messages=[{"role": "user", "content": texto}],
        )
    except Exception as exc:  # noqa: BLE001 — degradamos a entrada manual.
        return {
            **vacio,
            "aviso": f"No se pudo consultar el traductor automático ({exc}). "
            "Completa el pedido manualmente.",
        }

    for block in message.content:
        if block.type == "tool_use" and block.name == "registrar_pedido":
            data = block.input or {}
            return {
                "canal": (data.get("canal") or "").strip(),
                "metodo_pago": (data.get("metodo_pago") or "").strip(),
                "items": data.get("items") or [],
            }

    return {**vacio, "aviso": "No se pudo interpretar el pedido. Compléta lo manualmente."}
