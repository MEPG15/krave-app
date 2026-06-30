"""Panel del SuperAdministrador: datos maestros y cuentas de operadores.

Todas las rutas exigen rol SuperAdmin. La gestión de recetas vive aquí: el
Operador no tiene acceso a estas rutas (recetas inamovibles para él).
"""

from __future__ import annotations

import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import costos
from ..config import MIN_PASSWORD_LENGTH
from ..database import get_db
from ..dependencies import require_superadmin
from ..llm import extraer_compra
from ..models import (
    Compra,
    CompraItem,
    Insumo,
    LoteInmedible,
    Producto,
    Receta,
    RoleEnum,
    Usuario,
    VentaItem,
)
from ..security import hash_password
from ..utils import match_nombre, parse_decimal
from ..web import flash, render

router = APIRouter(prefix="/admin")


# --- Panel -------------------------------------------------------------------
@router.get("")
def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    return render(
        request,
        "admin_dashboard.html",
        user=user,
        n_insumos=db.query(Insumo).count(),
        n_productos=db.query(Producto).count(),
        n_operadores=db.query(Usuario).filter(Usuario.role == RoleEnum.OPERADOR).count(),
    )


# --- Insumos -----------------------------------------------------------------
@router.get("/insumos")
def insumos_view(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    insumos = db.query(Insumo).order_by(Insumo.nombre).all()
    return render(request, "insumos.html", user=user, insumos=insumos)


@router.post("/insumos")
def crear_insumo(
    request: Request,
    nombre: str = Form(...),
    unidad_medida: str = Form(...),
    stock_actual: str = Form("0"),
    stock_teorico: str = Form("0"),
    es_medible: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    nombre = nombre.strip()
    unidad_medida = unidad_medida.strip()
    if not nombre or not unidad_medida:
        flash(request, "Nombre y unidad de medida son obligatorios.", "error")
        return RedirectResponse("/admin/insumos", status_code=303)

    db.add(
        Insumo(
            nombre=nombre,
            unidad_medida=unidad_medida,
            stock_actual=max(0.0, parse_decimal(stock_actual)),
            stock_teorico=max(0.0, parse_decimal(stock_teorico)),
            # Checkbox: presente ("on") => medible; ausente => inmedible.
            es_medible=es_medible is not None,
        )
    )
    try:
        db.commit()
        flash(request, f"Insumo «{nombre}» agregado.", "success")
    except IntegrityError:
        db.rollback()
        flash(request, f"Ya existe un insumo llamado «{nombre}».", "error")
    return RedirectResponse("/admin/insumos", status_code=303)


# --- Productos ---------------------------------------------------------------
@router.get("/productos")
def productos_view(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    productos = db.query(Producto).order_by(Producto.nombre).all()
    return render(request, "productos.html", user=user, productos=productos)


@router.post("/productos")
def crear_producto(
    request: Request,
    nombre: str = Form(...),
    precio_venta: str = Form("0"),
    descripcion: str = Form(""),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    nombre = nombre.strip()
    if not nombre:
        flash(request, "El nombre del producto es obligatorio.", "error")
        return RedirectResponse("/admin/productos", status_code=303)

    db.add(
        Producto(
            nombre=nombre,
            precio_venta=max(0.0, parse_decimal(precio_venta)),
            descripcion=descripcion.strip() or None,
        )
    )
    try:
        db.commit()
        flash(request, f"Producto «{nombre}» creado. Ahora define su receta.", "success")
    except IntegrityError:
        db.rollback()
        flash(request, f"Ya existe un producto llamado «{nombre}».", "error")
    return RedirectResponse("/admin/productos", status_code=303)


@router.post("/productos/{producto_id}/eliminar")
def eliminar_producto(
    producto_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    """Elimina un producto.

    Si el producto está atado a una venta no se puede borrar físicamente (FK):
    en ese caso se hace borrado lógico (deshabilitar). Si no tiene ventas, se
    borra físicamente (sus líneas de receta se eliminan en cascada).
    """
    producto = db.get(Producto, producto_id)
    if producto is None:
        flash(request, "Producto no encontrado.", "error")
        return RedirectResponse("/admin/productos", status_code=303)

    tiene_ventas = (
        db.query(VentaItem).filter(VentaItem.producto_id == producto_id).first()
        is not None
    )
    if tiene_ventas:
        producto.activo = False
        db.commit()
        flash(
            request,
            f"«{producto.nombre}» tiene ventas asociadas: se deshabilitó "
            "(no aparecerá en nuevas ventas) en lugar de borrarse.",
            "info",
        )
    else:
        nombre = producto.nombre
        db.delete(producto)  # Las líneas de receta se borran en cascada.
        db.commit()
        flash(request, f"Producto «{nombre}» eliminado.", "success")
    return RedirectResponse("/admin/productos", status_code=303)


@router.post("/productos/{producto_id}/reactivar")
def reactivar_producto(
    producto_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    producto = db.get(Producto, producto_id)
    if producto is not None and not producto.activo:
        producto.activo = True
        db.commit()
        flash(request, f"«{producto.nombre}» reactivado.", "success")
    return RedirectResponse("/admin/productos", status_code=303)


# --- Recetas (N:M Producto-Insumo) ------------------------------------------
@router.get("/productos/{producto_id}/receta")
def receta_view(
    producto_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    producto = db.get(Producto, producto_id)
    if producto is None:
        flash(request, "Producto no encontrado.", "error")
        return RedirectResponse("/admin/productos", status_code=303)

    insumos = db.query(Insumo).order_by(Insumo.nombre).all()
    return render(
        request,
        "receta.html",
        user=user,
        producto=producto,
        insumos=insumos,
    )


@router.post("/productos/{producto_id}/receta")
def agregar_ingrediente(
    producto_id: int,
    request: Request,
    insumo_id: int = Form(...),
    cantidad: str = Form(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    producto = db.get(Producto, producto_id)
    insumo = db.get(Insumo, insumo_id)
    if producto is None or insumo is None:
        flash(request, "Producto o insumo inválido.", "error")
        return RedirectResponse("/admin/productos", status_code=303)
    cantidad_val = parse_decimal(cantidad)
    if cantidad_val <= 0:
        flash(request, "La cantidad debe ser mayor que cero.", "error")
        return RedirectResponse(f"/admin/productos/{producto_id}/receta", status_code=303)

    db.add(Receta(producto_id=producto_id, insumo_id=insumo_id, cantidad=cantidad_val))
    try:
        db.commit()
        flash(request, f"«{insumo.nombre}» añadido a la receta.", "success")
    except IntegrityError:
        db.rollback()
        flash(request, f"«{insumo.nombre}» ya está en esta receta.", "error")
    return RedirectResponse(f"/admin/productos/{producto_id}/receta", status_code=303)


@router.post("/productos/{producto_id}/receta/{receta_id}/eliminar")
def eliminar_ingrediente(
    producto_id: int,
    receta_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    item = db.get(Receta, receta_id)
    if item is not None and item.producto_id == producto_id:
        db.delete(item)
        db.commit()
        flash(request, "Ingrediente eliminado de la receta.", "success")
    return RedirectResponse(f"/admin/productos/{producto_id}/receta", status_code=303)


# --- Usuarios / Operadores ---------------------------------------------------
@router.get("/usuarios")
def usuarios_view(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    usuarios = db.query(Usuario).order_by(Usuario.role, Usuario.username).all()
    return render(request, "usuarios.html", user=user, usuarios=usuarios)


@router.post("/usuarios")
def crear_operador(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    username = username.strip().lower()
    errors = []
    if len(username) < 3:
        errors.append("El usuario debe tener al menos 3 caracteres.")
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if db.query(Usuario).filter(Usuario.username == username).first():
        errors.append("Ese nombre de usuario ya existe.")

    if errors:
        flash(request, " ".join(errors), "error")
        return RedirectResponse("/admin/usuarios", status_code=303)

    db.add(
        Usuario(
            username=username,
            password_hash=hash_password(password),
            role=RoleEnum.OPERADOR,
            is_active=True,
        )
    )
    db.commit()
    flash(request, f"Operador «{username}» creado.", "success")
    return RedirectResponse("/admin/usuarios", status_code=303)


# --- Compras (Sprint 3): NLP + validación humana + costos dinámicos ---------
@router.get("/compras")
def compras_list(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    compras = db.query(Compra).order_by(Compra.created_at.desc()).limit(50).all()
    return render(request, "compras_list.html", user=user, compras=compras)


@router.get("/compras/nueva")
def compra_nueva(
    request: Request,
    user: Usuario = Depends(require_superadmin),
):
    return render(request, "compra_nueva.html", user=user)


@router.post("/compras/extraer")
def compra_extraer(
    request: Request,
    texto: str = Form(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    texto = texto.strip()
    if not texto:
        flash(request, "Pega el texto de la compra para interpretarla.", "error")
        return RedirectResponse("/admin/compras/nueva", status_code=303)

    insumos = db.query(Insumo).order_by(Insumo.nombre).all()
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
    )


@router.post("/compras/confirmar")
def compra_confirmar(
    request: Request,
    texto_original: str = Form(""),
    insumo_id: List[str] = Form(default=[]),
    cantidad: List[str] = Form(default=[]),
    costo_total: List[str] = Form(default=[]),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    # Reconstruimos las líneas válidas (insumo + cantidad > 0).
    lineas = []
    for pid, qty, costo in zip(insumo_id, cantidad, costo_total):
        if not pid:
            continue
        cantidad_val = parse_decimal(qty)
        costo_val = parse_decimal(costo)
        if cantidad_val <= 0:
            continue
        insumo = db.get(Insumo, int(pid))
        if insumo is None:
            continue
        lineas.append((insumo, cantidad_val, costo_val))

    if not lineas:
        flash(request, "Agrega al menos un insumo válido a la compra.", "error")
        return RedirectResponse("/admin/compras/nueva", status_code=303)

    compra = Compra(
        texto_original=texto_original.strip() or None,
        usuario_id=user.id,
        total=0.0,
    )
    db.add(compra)
    db.flush()

    total = 0.0
    for insumo, cantidad_val, costo_val in lineas:
        costo_unit = costo_val / cantidad_val if cantidad_val else 0.0
        db.add(
            CompraItem(
                compra_id=compra.id,
                insumo_id=insumo.id,
                cantidad=cantidad_val,
                costo_total=costo_val,
                costo_unitario=costo_unit,
            )
        )
        total += costo_val

        if insumo.es_medible:
            # Recalcula el costo promedio ponderado e ingresa stock.
            costos.aplicar_compra_medible(insumo, cantidad_val, costo_val)
        else:
            # Inmedible: abre un nuevo lote para el cálculo de merma por plato.
            costos.registrar_lote_inmedible(db, insumo, costo_val)

    compra.total = total
    db.commit()

    flash(
        request,
        f"Compra registrada (total ${total:.2f}). Costos actualizados.",
        "success",
    )
    return RedirectResponse("/admin/compras", status_code=303)


@router.post("/insumos/{insumo_id}/agotar")
def agotar_inmedible(
    insumo_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    """Marca como agotado el lote abierto de un inmedible y calcula su merma."""
    insumo = db.get(Insumo, insumo_id)
    if insumo is None or insumo.es_medible:
        flash(request, "Solo aplica a insumos inmedibles.", "error")
        return RedirectResponse("/admin/costos", status_code=303)

    ahora = datetime.datetime.now(datetime.timezone.utc)
    abierto = (
        db.query(LoteInmedible)
        .filter(
            LoteInmedible.insumo_id == insumo_id,
            LoteInmedible.activo.is_(True),
        )
        .first()
    )
    if abierto is not None:
        costos.cerrar_lote(db, abierto, ahora)
        db.commit()
        flash(
            request,
            f"Lote de «{insumo.nombre}» cerrado. "
            f"Merma por plato: ${(abierto.costo_merma_por_plato or 0):.4f}.",
            "success",
        )
    else:
        flash(request, f"«{insumo.nombre}» no tiene un lote abierto.", "info")
    return RedirectResponse("/admin/costos", status_code=303)


# --- Costos / reportes (Sprint 3) -------------------------------------------
@router.get("/costos")
def costos_view(
    request: Request,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_superadmin),
):
    merma_total = costos.merma_total_por_plato(db)

    productos = db.query(Producto).order_by(Producto.nombre).all()
    filas_productos = []
    for p in productos:
        costo_recetas = costos.costo_receta(p)
        costo_total = costo_recetas + merma_total
        margen = p.precio_venta - costo_total
        filas_productos.append(
            {
                "producto": p,
                "costo_receta": costo_recetas,
                "costo_total": costo_total,
                "margen": margen,
            }
        )

    inmedibles = db.query(Insumo).filter(Insumo.es_medible.is_(False)).order_by(Insumo.nombre).all()
    filas_inmedibles = [
        {"insumo": i, "merma": costos.merma_por_plato_insumo(db, i)} for i in inmedibles
    ]

    return render(
        request,
        "costos.html",
        user=user,
        filas_productos=filas_productos,
        filas_inmedibles=filas_inmedibles,
        merma_total=merma_total,
    )
