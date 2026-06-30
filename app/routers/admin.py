"""Panel del SuperAdministrador: datos maestros y cuentas de operadores.

Todas las rutas exigen rol SuperAdmin. La gestión de recetas vive aquí: el
Operador no tiene acceso a estas rutas (recetas inamovibles para él).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import MIN_PASSWORD_LENGTH
from ..database import get_db
from ..dependencies import require_superadmin
from ..models import Insumo, Producto, Receta, RoleEnum, Usuario
from ..security import hash_password
from ..utils import parse_decimal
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
