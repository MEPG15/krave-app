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
