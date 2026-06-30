"""Rutas de autenticación: inicio y cierre de sesión."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import RoleEnum, Usuario
from ..security import verify_password
from ..web import flash, render

router = APIRouter()


@router.get("/login")
def login_form(request: Request, db: Session = Depends(get_db)):
    # Si la app aún no está inicializada, llevar al setup.
    if not db.query(Usuario).filter(Usuario.role == RoleEnum.SUPERADMIN).first():
        return RedirectResponse("/setup", status_code=303)
    return render(request, "login.html")


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    username = username.strip().lower()
    user = db.query(Usuario).filter(Usuario.username == username).first()

    # Mensaje genérico para no revelar si el usuario existe.
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        flash(request, "Usuario o contraseña incorrectos.", "error")
        return RedirectResponse("/login", status_code=303)

    request.session.clear()
    request.session["user_id"] = user.id
    if user.role == RoleEnum.SUPERADMIN:
        target = "/admin"
    elif user.role == RoleEnum.SOCIO:
        target = "/socio"
    else:
        target = "/operador"
    return RedirectResponse(target, status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
