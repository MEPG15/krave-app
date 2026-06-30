"""Panel del Operador y Módulo de Ventas (Sprint 2).

El operador pega un pedido en lenguaje natural; el traductor NLP propone una
extracción y el operador la valida/corrige en una tabla antes de confirmar. Al
confirmar, se guarda la venta y se descuentan los insumos de la receta del
inventario teórico.

Accesible para Operador y SuperAdministrador (este último tiene acceso total).
"""

from __future__ import annotations

import difflib
from typing import List, Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import require_ventas
from ..llm import extraer_pedido
from ..models import Producto, Usuario, Venta, VentaItem
from ..utils import parse_decimal
from ..web import flash, render

router = APIRouter(prefix="/operador")


# --- Dashboard ---------------------------------------------------------------
@router.get("")
def operador_dashboard(
    request: Request,
    user: Usuario = Depends(require_ventas),
):
    return render(request, "operador_dashboard.html", user=user)


# --- Ventas: utilidades ------------------------------------------------------
def _match_producto_id(nombre: str, productos: List[Producto]) -> Optional[int]:
    """Empareja un nombre detectado por la IA con un producto del maestro.

    Estrategia: coincidencia exacta (insensible a mayúsculas) → subcadena →
    similitud aproximada. Devuelve el id o ``None`` si no hay buena coincidencia.
    """
    if not nombre:
        return None
    objetivo = nombre.strip().lower()
    por_nombre = {p.nombre.lower(): p.id for p in productos}

    if objetivo in por_nombre:
        return por_nombre[objetivo]

    for nombre_prod, pid in por_nombre.items():
        if objetivo in nombre_prod or nombre_prod in objetivo:
            return pid

    cercanos = difflib.get_close_matches(objetivo, list(por_nombre), n=1, cutoff=0.6)
    if cercanos:
        return por_nombre[cercanos[0]]
    return None


# --- Ventas: listado ---------------------------------------------------------
@router.get("/ventas")
def ventas_list(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_ventas),
):
    ventas = db.query(Venta).order_by(Venta.created_at.desc()).limit(50).all()
    return render(request, "ventas_list.html", user=user, ventas=ventas)


# --- Ventas: nueva (pegar pedido) -------------------------------------------
@router.get("/ventas/nueva")
def venta_nueva(
    request: Request,
    user: Usuario = Depends(require_ventas),
):
    return render(request, "venta_nueva.html", user=user)


# --- Ventas: extracción NLP + validación humana -----------------------------
@router.post("/ventas/extraer")
def venta_extraer(
    request: Request,
    texto: str = Form(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_ventas),
):
    texto = texto.strip()
    if not texto:
        flash(request, "Pega el texto del pedido para interpretarlo.", "error")
        return RedirectResponse("/operador/ventas/nueva", status_code=303)

    productos = db.query(Producto).filter(Producto.activo).order_by(Producto.nombre).all()
    extraccion = extraer_pedido(texto, [p.nombre for p in productos])

    if extraccion.get("aviso"):
        flash(request, extraccion["aviso"], "info")

    # Construimos las filas pre-rellenadas para la tabla de validación.
    filas = []
    for item in extraccion.get("items", []):
        detectado = str(item.get("producto", "")).strip()
        filas.append(
            {
                "detectado": detectado,
                "producto_id": _match_producto_id(detectado, productos),
                "cantidad": parse_decimal(item.get("cantidad", 1), 1) or 1,
            }
        )
    if not filas:
        filas.append({"detectado": "", "producto_id": None, "cantidad": 1})

    return render(
        request,
        "venta_extraccion.html",
        user=user,
        productos=productos,
        filas=filas,
        extraccion=extraccion,
        texto=texto,
    )


# --- Ventas: confirmar y guardar (descuenta inventario teórico) -------------
@router.post("/ventas/confirmar")
def venta_confirmar(
    request: Request,
    canal: str = Form(""),
    metodo_pago: str = Form(""),
    texto_original: str = Form(""),
    producto_id: List[str] = Form(default=[]),
    cantidad: List[str] = Form(default=[]),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_ventas),
):
    # Reconstruimos las líneas válidas (producto seleccionado + cantidad > 0).
    lineas = []
    for pid, qty in zip(producto_id, cantidad):
        if not pid:
            continue
        cantidad_val = parse_decimal(qty)
        if cantidad_val <= 0:
            continue
        producto = db.get(Producto, int(pid))
        if producto is None:
            continue
        lineas.append((producto, cantidad_val))

    if not lineas:
        flash(request, "Agrega al menos un producto válido a la venta.", "error")
        return RedirectResponse("/operador/ventas/nueva", status_code=303)

    venta = Venta(
        canal=canal.strip() or None,
        metodo_pago=metodo_pago.strip() or None,
        texto_original=texto_original.strip() or None,
        usuario_id=user.id,
        total=0.0,
    )
    db.add(venta)
    db.flush()  # Asigna venta.id para las líneas.

    total = 0.0
    for producto, cantidad_val in lineas:
        db.add(
            VentaItem(
                venta_id=venta.id,
                producto_id=producto.id,
                cantidad=cantidad_val,
                precio_unitario=producto.precio_venta,
            )
        )
        total += producto.precio_venta * cantidad_val

        # Descuento automático del inventario teórico según la receta.
        for receta in producto.receta_items:
            receta.insumo.stock_teorico = (
                receta.insumo.stock_teorico - receta.cantidad * cantidad_val
            )

    venta.total = total
    db.commit()

    flash(
        request,
        f"Venta registrada (total ${total:.2f}). Inventario teórico actualizado.",
        "success",
    )
    return RedirectResponse("/operador/ventas", status_code=303)
