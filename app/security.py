"""Utilidades de seguridad: hashing y verificación de contraseñas.

Nunca se almacena la contraseña en claro: solo su hash bcrypt (con sal
incorporada). bcrypt es resistente a fuerza bruta por su coste configurable.
"""

from __future__ import annotations

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    """Devuelve el hash bcrypt de la contraseña."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Compara de forma segura la contraseña con su hash almacenado."""
    try:
        return pwd_context.verify(plain_password, password_hash)
    except ValueError:
        # Hash con formato inválido o corrupto.
        return False
