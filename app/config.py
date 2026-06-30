"""Configuración central de la aplicación Krave.

La clave secreta de sesión y la base de datos viven en ``instance/`` (fuera de
git) para no exponer secretos ni datos locales en el repositorio.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Carga variables del archivo .env local (GEMINI_API_KEY, etc.) si existe.
load_dotenv(BASE_DIR / ".env")

INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)

# --- Base de datos -----------------------------------------------------------
DATABASE_URL = os.getenv("KRAVE_DATABASE_URL", f"sqlite:///{INSTANCE_DIR / 'krave.db'}")

# --- Modo desarrollo ---------------------------------------------------------
# En producción establece KRAVE_DEBUG=0 para forzar cookies "secure" (HTTPS).
DEBUG = os.getenv("KRAVE_DEBUG", "1") == "1"


def _load_secret_key() -> str:
    """Obtiene la clave de firma de sesión.

    Prioridad: variable de entorno > archivo persistido > nueva generada.
    Persistir la clave evita invalidar las sesiones en cada reinicio en dev.
    """
    env_key = os.getenv("KRAVE_SECRET_KEY")
    if env_key:
        return env_key

    key_file = INSTANCE_DIR / ".secret_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()

    new_key = secrets.token_hex(32)
    key_file.write_text(new_key, encoding="utf-8")
    return new_key


SECRET_KEY = _load_secret_key()

# Reglas mínimas de seguridad de credenciales.
MIN_PASSWORD_LENGTH = 8

# --- Caja Menor (Sprint 4) ---------------------------------------------------
# Fondo físico rotatorio independiente operado por el Socio.
CAJA_MENOR_SALDO_INICIAL = 100_000.0  # COP
CAJA_MENOR_UMBRAL_ALERTA = 10_000.0   # COP: por debajo o igual dispara alerta.

# Carpeta para comprobantes subidos (fuera de git, dentro de instance/).
COMPROBANTES_DIR = INSTANCE_DIR / "comprobantes"
COMPROBANTES_DIR.mkdir(exist_ok=True)
# Extensiones permitidas para comprobantes (foto o PDF).
COMPROBANTES_EXT = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
