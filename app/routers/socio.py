"""Panel del Socio (Sprint 4).

El Socio (Gilberto) solo ve el dashboard de su línea ('Clásicos Urbanos') y
puede registrar exclusivamente compras de SUS insumos (propiedad = socio).
También opera la caja menor (ver router ``caja``).
"""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import finanzas
from ..database import get_db
from ..dependencies import require_socio
from ..llm import extraer_compra
from ..models import AtribucionEnum, Compra, CompraItem, Insumo, PropiedadEnum, Usuario
from ..utils import match_nombre, parse_decimal
from ..web import flash, render

router = APIRouter(prefix="/socio")


def _insumos_socio(db: Session) -> List[Insumo]:
    """Insumos que el Socio puede comprar: solo los de su propiedad."""
    return (
        db.query(Insumo)
        .filter(Insumo.propiedad == PropiedadEnum.SOCIO)
        .order_by(Insumo.nombre)
        .all()
    )


# --- Dashboard de la línea del Socio ----------------------------------------
@router.get("")
def socio_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    gastos = finanzas.gastos_por_linea(db)
    finanzas.asegurar_apertura(db)
    return render(
        request,
        "socio_dashboard.html",
        user=user,
        gasto_linea=gastos.get(AtribucionEnum.CLASICOS_URBANOS, 0.0),
        saldo_caja=finanzas.saldo_caja(db),
    )


# --- Compras del Socio (solo sus insumos) -----------------------------------
@router.get("/compras")
def compras_list(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    # Compras que incluyen al menos un insumo del Socio.
    compras = (
        db.query(Compra)
        .join(CompraItem, CompraItem.compra_id == Compra.id)
        .join(Insumo, Insumo.id == CompraItem.insumo_id)
        .filter(Insumo.propiedad == PropiedadEnum.SOCIO)
        .order_by(Compra.created_at.desc())
        .distinct()
        .limit(50)
        .all()
    )
    return render(request, "compras_list.html", user=user, compras=compras, socio=True)


@router.get("/compras/nueva")
def compra_nueva(
    request: Request,
    user: Usuario = Depends(require_socio),
):
    return render(
        request,
        "compra_nueva.html",
        user=user,
        titulo="Registrar compra de mis insumos",
        accion_extraer="/socio/compras/extraer",
    )


@router.post("/compras/extraer")
def compra_extraer(
    request: Request,
    texto: str = Form(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    texto = texto.strip()
    if not texto:
        flash(request, "Pega el texto de la compra para interpretarla.", "error")
        return RedirectResponse("/socio/compras/nueva", status_code=303)

    insumos = _insumos_socio(db)
    extraccion = extraer_compra(texto, [i.nombre for i in insumos])
    if extraccion.get("aviso"):
        flash(request, extraccion["aviso"], "info")

    candidatos = {i.nombre.lower(): i.id for i in insumos}
    filas = []
    for item in extraccion.get("items", []):
        detectado = str(item.get("insumo", "")).strip()
        filas.append(
            {
                "detectado": detectado,
                "insumo_id": match_nombre(detectado, candidatos),
                "cantidad": parse_decimal(item.get("cantidad", 0)),
                "unidad": str(item.get("unidad", "")).strip(),
                "costo_total": parse_decimal(item.get("costo_total", 0)),
            }
        )
    if not filas:
        filas.append(
            {"detectado": "", "insumo_id": None, "cantidad": 0, "unidad": "", "costo_total": 0}
        )

    return render(
        request,
        "compra_extraccion.html",
        user=user,
        insumos=insumos,
        filas=filas,
        texto=texto,
        accion_nueva="/socio/compras/nueva",
        accion_confirmar="/socio/compras/confirmar",
    )


@router.post("/compras/confirmar")
def compra_confirmar(
    request: Request,
    texto_original: str = Form(""),
    insumo_id: List[str] = Form(default=[]),
    cantidad: List[str] = Form(default=[]),
    costo_total: List[str] = Form(default=[]),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    lineas = []
    for pid, qty, costo in zip(insumo_id, cantidad, costo_total):
        if not pid:
            continue
        cantidad_val = parse_decimal(qty)
        costo_val = parse_decimal(costo)
        if cantidad_val <= 0:
            continue
        insumo = db.get(Insumo, int(pid))
        # Refuerzo de seguridad: el Socio solo puede comprar SUS insumos.
        if insumo is None or insumo.propiedad != PropiedadEnum.SOCIO:
            continue
        lineas.append((insumo, cantidad_val, costo_val))

    if not lineas:
        flash(request, "Agrega al menos un insumo válido (de tu línea).", "error")
        return RedirectResponse("/socio/compras/nueva", status_code=303)

    compra = finanzas.procesar_compra(db, user.id, texto_original, lineas)
    flash(
        request,
        f"Compra registrada (total ${compra.total:.2f}). Gasto atribuido a tu línea.",
        "success",
    )
    return RedirectResponse("/socio/compras", status_code=303)
