"""Dependencias de autenticación y control de accesos (RBAC).

Las funciones ``require_*`` se usan con ``Depends`` en las rutas. Cuando el
acceso no es válido lanzan excepciones que ``main.py`` convierte en
redirecciones (login o panel correspondiente).
"""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .database import get_db
from .models import RoleEnum, Usuario


class NotAuthenticated(Exception):
    """No hay sesión válida: redirigir a /login."""


class NotAuthorized(Exception):
    """Sesión válida pero sin permisos para el recurso."""


def get_current_user(
    request: Request, db: Session = Depends(get_db)
) -> Optional[Usuario]:
    """Devuelve el usuario de la sesión actual o ``None``."""
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    user = db.get(Usuario, user_id)
    if user is None or not user.is_active:
        return None
    return user


def require_user(user: Optional[Usuario] = Depends(get_current_user)) -> Usuario:
    """Exige cualquier usuario autenticado y activo."""
    if user is None:
        raise NotAuthenticated()
    return user


def require_superadmin(user: Usuario = Depends(require_user)) -> Usuario:
    """Exige rol SuperAdministrador (acceso total)."""
    if user.role != RoleEnum.SUPERADMIN:
        raise NotAuthorized()
    return user


def require_roles(*roles: RoleEnum):
    """Crea una dependencia que exige uno de los roles indicados."""

    def dependency(user: Usuario = Depends(require_user)) -> Usuario:
        if user.role not in roles:
            raise NotAuthorized()
        return user

    return dependency


# Atajos legibles para combinaciones frecuentes.
def require_socio(user: Usuario = Depends(require_user)) -> Usuario:
    """Socio o SuperAdmin (el SuperAdmin tiene acceso total)."""
    if user.role not in (RoleEnum.SOCIO, RoleEnum.SUPERADMIN):
        raise NotAuthorized()
    return user


def require_ventas(user: Usuario = Depends(require_user)) -> Usuario:
    """Operador o SuperAdmin (registro de ventas). El Socio no vende."""
    if user.role not in (RoleEnum.OPERADOR, RoleEnum.SUPERADMIN):
        raise NotAuthorized()
    return user
