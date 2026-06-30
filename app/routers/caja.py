"""Caja Menor (Sprint 4).

Fondo físico rotatorio independiente (NO toca las ventas de la registradora),
operado por el Socio. Los egresos se catalogan como gasto de la línea 'Barril'.
El SuperAdmin lo repone (con comprobante opcional) y ve la alerta de saldo bajo.
"""

from __future__ import annotations

import os
import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from .. import finanzas
from ..config import (
    CAJA_MENOR_UMBRAL_ALERTA,
    COMPROBANTES_DIR,
    COMPROBANTES_EXT,
)
from ..database import get_db
from ..dependencies import require_socio, require_superadmin
from ..models import AtribucionEnum, Gasto, MovimientoCaja, Usuario
from ..utils import parse_decimal
from ..web import flash, render

router = APIRouter(prefix="/caja")

_MAX_COMPROBANTE_BYTES = 5 * 1024 * 1024  # 5 MB


# --- Vista de la caja (Socio + SuperAdmin) ----------------------------------
@router.get("")
def caja_view(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    finanzas.asegurar_apertura(db)
    saldo = finanzas.saldo_caja(db)
    return render(
        request,
        "caja.html",
        user=user,
        saldo=saldo,
        alerta=saldo <= CAJA_MENOR_UMBRAL_ALERTA,
        umbral=CAJA_MENOR_UMBRAL_ALERTA,
        movimientos=finanzas.movimientos_caja(db),
    )


# --- Egreso (lo registra el Socio) ------------------------------------------
@router.post("/egreso")
def caja_egreso(
    request: Request,
    monto: str = Form(...),
    concepto: str = Form(""),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    finanzas.asegurar_apertura(db)
    monto_val = parse_decimal(monto)
    if monto_val <= 0:
        flash(request, "El monto del egreso debe ser mayor que cero.", "error")
        return RedirectResponse("/caja", status_code=303)

    saldo = finanzas.saldo_caja(db)
    if monto_val > saldo:
        flash(
            request,
            f"El egreso (${monto_val:.2f}) supera el saldo disponible (${saldo:.2f}).",
            "error",
        )
        return RedirectResponse("/caja", status_code=303)

    movimiento = MovimientoCaja(
        tipo="egreso",
        monto=monto_val,
        concepto=concepto.strip() or "Egreso de caja menor",
        usuario_id=user.id,
    )
    db.add(movimiento)
    db.flush()

    # Todo egreso de caja menor es un gasto operativo de la línea 'Barril'.
    db.add(
        Gasto(
            concepto=movimiento.concepto,
            monto=monto_val,
            atribucion=AtribucionEnum.BARRIL,
            origen="caja_menor",
            referencia_id=movimiento.id,
        )
    )
    db.commit()
    flash(request, f"Egreso de ${monto_val:.2f} registrado (línea Barril).", "success")
    return RedirectResponse("/caja", status_code=303)


# --- Reposición (solo SuperAdmin) -------------------------------------------
@router.post("/reponer")
def caja_reponer(
    request: Request,
    monto: str = Form(...),
    concepto: str = Form(""),
    comprobante_url: str = Form(""),
    comprobante: UploadFile = File(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    finanzas.asegurar_apertura(db)
    monto_val = parse_decimal(monto)
    if monto_val <= 0:
        flash(request, "El monto de la reposición debe ser mayor que cero.", "error")
        return RedirectResponse("/caja", status_code=303)

    archivo_guardado = None
    if comprobante is not None and comprobante.filename:
        ext = os.path.splitext(comprobante.filename)[1].lower()
        if ext not in COMPROBANTES_EXT:
            flash(
                request,
                "Comprobante no válido. Usa imagen (jpg, png, webp) o PDF.",
                "error",
            )
            return RedirectResponse("/caja", status_code=303)
        contenido = comprobante.file.read()
        if len(contenido) > _MAX_COMPROBANTE_BYTES:
            flash(request, "El comprobante supera el límite de 5 MB.", "error")
            return RedirectResponse("/caja", status_code=303)
        archivo_guardado = f"{uuid.uuid4().hex}{ext}"
        (COMPROBANTES_DIR / archivo_guardado).write_bytes(contenido)

    db.add(
        MovimientoCaja(
            tipo="reposicion",
            monto=monto_val,
            concepto=concepto.strip() or "Reposición de caja menor",
            comprobante_url=comprobante_url.strip() or None,
            comprobante_archivo=archivo_guardado,
            usuario_id=user.id,
        )
    )
    db.commit()
    flash(request, f"Caja menor repuesta con ${monto_val:.2f}.", "success")
    return RedirectResponse("/caja", status_code=303)


# --- Servir un comprobante subido (Socio + SuperAdmin) ----------------------
@router.get("/comprobante/{movimiento_id}")
def caja_comprobante(
    movimiento_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_socio),
):
    movimiento = db.get(MovimientoCaja, movimiento_id)
    if movimiento is None or not movimiento.comprobante_archivo:
        return RedirectResponse("/caja", status_code=303)
    # Solo nombre de archivo (sin rutas): evita path traversal.
    nombre = os.path.basename(movimiento.comprobante_archivo)
    ruta = COMPROBANTES_DIR / nombre
    if not ruta.exists():
        return RedirectResponse("/caja", status_code=303)
    return FileResponse(str(ruta))
