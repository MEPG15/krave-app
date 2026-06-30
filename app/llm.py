"""Traductor NLP con Google Gemini (gratuito).

Convierte texto en lenguaje natural en datos estructurados (JSON):

- ``extraer_pedido``  (Sprint 2): pedidos de venta → canal, método de pago e ítems.
- ``extraer_compra``  (Sprint 3): compras → insumos, cantidades, unidad y costo.

Diseño:

- Usa ``google-generativeai`` con el modelo ``gemini-1.5-flash`` y fuerza salida
  JSON (``response_mime_type="application/json"``) para un parseo fiable.
- La clave ``GEMINI_API_KEY`` se lee del entorno (cargada desde ``.env`` por
  ``config``). Si no hay clave o la librería/red fallan, se degrada de forma
  segura: devuelve una estructura vacía con un ``aviso`` para que el humano
  complete los datos manualmente (la extracción siempre se valida a mano).
"""

from __future__ import annotations

import json
import os
from typing import List, Optional

# Modelo por defecto: Gemini Flash (gratuito), configurable por entorno.
# Nota: gemini-1.5-flash fue retirado de la API; usamos gemini-2.0-flash
# (estable, gratuito y rápido). Cambia con KRAVE_LLM_MODEL si lo necesitas.
MODEL = os.getenv("KRAVE_LLM_MODEL", "gemini-2.0-flash")


def _model():
    """Devuelve un modelo Gemini configurado, o ``None`` si no se puede usar."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None
    try:
        import google.generativeai as genai
    except ImportError:
        return None
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(MODEL)


def _generar_json(system_prompt: str, user_text: str):
    """Llama a Gemini pidiendo JSON. Devuelve ``(data, aviso)``.

    ``data`` es un dict si todo fue bien; en caso contrario es ``None`` y
    ``aviso`` explica por qué hay que completar manualmente.
    """
    model = _model()
    if model is None:
        return None, (
            "El traductor automático no está configurado "
            "(falta GEMINI_API_KEY en el archivo .env). Completa los datos manualmente."
        )
    try:
        response = model.generate_content(
            [system_prompt, user_text],
            generation_config={
                "response_mime_type": "application/json",
                "temperature": 0,
            },
        )
        return json.loads(response.text), None
    except Exception as exc:  # noqa: BLE001 — degradamos a entrada manual.
        return None, (
            f"No se pudo consultar el traductor automático ({exc}). "
            "Completa los datos manualmente."
        )


# --- Sprint 2: extracción de pedidos de venta -------------------------------
def extraer_pedido(texto: str, productos: Optional[List[str]] = None) -> dict:
    """Extrae canal, método de pago e ítems de un pedido en lenguaje natural."""
    vacio = {"canal": "", "metodo_pago": "", "items": []}
    if not texto or not texto.strip():
        return {**vacio, "aviso": "El texto del pedido está vacío."}

    catalogo = ", ".join(productos) if productos else "(sin productos cargados)"
    system = (
        "Eres un asistente de un local de comidas que interpreta pedidos escritos "
        "en lenguaje natural (copiados de WhatsApp). Devuelve EXCLUSIVAMENTE un JSON "
        "con esta forma:\n"
        '{"canal": str, "metodo_pago": str, '
        '"items": [{"producto": str, "cantidad": number}]}\n'
        "- canal: WhatsApp, Rappi, PedidosYa, Local u otro mencionado ('' si no se identifica).\n"
        "- metodo_pago: Efectivo, Tarjeta, Transferencia, Mercado Pago u otro ('' si no).\n"
        "- Mapea cada producto al nombre MÁS parecido del catálogo cuando exista.\n"
        f"Catálogo de productos disponibles: {catalogo}."
    )

    data, aviso = _generar_json(system, texto)
    if data is None:
        return {**vacio, "aviso": aviso}
    return {
        "canal": str(data.get("canal", "") or "").strip(),
        "metodo_pago": str(data.get("metodo_pago", "") or "").strip(),
        "items": data.get("items") or [],
    }


# --- Sprint 3: extracción de compras ----------------------------------------
def extraer_compra(texto: str, insumos: Optional[List[str]] = None) -> dict:
    """Extrae insumos, cantidades, unidad y costo de una compra en lenguaje natural.

    Ejemplo de entrada:
        "Bandejas J-1 x 200 unidades 86800", "Sal x 3000 gramos 7500"
    """
    vacio = {"items": []}
    if not texto or not texto.strip():
        return {**vacio, "aviso": "El texto de la compra está vacío."}

    catalogo = ", ".join(insumos) if insumos else "(sin insumos cargados)"
    system = (
        "Eres un asistente de un local de comidas que interpreta COMPRAS de insumos "
        "escritas en lenguaje natural. Devuelve EXCLUSIVAMENTE un JSON con esta forma:\n"
        '{"items": [{"insumo": str, "cantidad": number, "unidad": str, "costo_total": number}]}\n'
        "- insumo: mapea el término al nombre MÁS parecido del catálogo cuando exista "
        "(ej.: 'Bandejas J-1' puede corresponder a 'Empaque P-1').\n"
        "- cantidad: número de unidades/gramos/etc. comprados.\n"
        "- unidad: la unidad mencionada (unidad, gramos, kg, litros...).\n"
        "- costo_total: el costo TOTAL pagado por esa cantidad (no el unitario).\n"
        f"Catálogo de insumos disponibles: {catalogo}."
    )

    data, aviso = _generar_json(system, texto)
    if data is None:
        return {**vacio, "aviso": aviso}
    return {"items": data.get("items") or []}
