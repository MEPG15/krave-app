"""Flujo de inicialización: creación de la cuenta SuperAdministrador.

Esta pantalla solo está disponible mientras no exista ningún SuperAdmin. Tras
crear la cuenta, el usuario entra al panel de administración donde registra los
datos maestros (insumos, productos, recetas) y las cuentas de operadores.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..config import MIN_PASSWORD_LENGTH
from ..database import get_db
from ..models import RoleEnum, Usuario
from ..security import hash_password
from ..web import flash, render

router = APIRouter(prefix="/setup")


def _superadmin_exists(db: Session) -> bool:
    return db.query(Usuario).filter(Usuario.role == RoleEnum.SUPERADMIN).first() is not None


@router.get("")
def setup_form(request: Request, db: Session = Depends(get_db)):
    if _superadmin_exists(db):
        return RedirectResponse("/login", status_code=303)
    return render(request, "setup_admin.html")


@router.post("/admin")
def create_superadmin(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    password2: str = Form(...),
    db: Session = Depends(get_db),
):
    # La inicialización es única: nadie puede crear un segundo SuperAdmin aquí.
    if _superadmin_exists(db):
        return RedirectResponse("/login", status_code=303)

    username = username.strip().lower()

    errors = []
    if len(username) < 3:
        errors.append("El usuario debe tener al menos 3 caracteres.")
    if password != password2:
        errors.append("Las contraseñas no coinciden.")
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if db.query(Usuario).filter(Usuario.username == username).first():
        errors.append("Ese nombre de usuario ya existe.")

    if errors:
        flash(request, " ".join(errors), "error")
        return RedirectResponse("/setup", status_code=303)

    admin = Usuario(
        username=username,
        password_hash=hash_password(password),
        role=RoleEnum.SUPERADMIN,
        is_active=True,
    )
    db.add(admin)
    db.commit()

    # Inicia sesión automáticamente y entra al panel.
    request.session.clear()
    request.session["user_id"] = admin.id
    flash(request, "SuperAdministrador creado. ¡Bienvenido a Krave!", "success")
    return RedirectResponse("/admin", status_code=303)
