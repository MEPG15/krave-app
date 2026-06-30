"""Punto de entrada de la aplicación Krave (FastAPI)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from . import config
from .database import SessionLocal, engine
from .dependencies import NotAuthenticated, NotAuthorized
from .models import Base, RoleEnum, Usuario
from .routers import admin, auth, caja, operador, setup, socio
from .web import flash

app = FastAPI(title="Krave", version="0.1.0")

# --- Sesión firmada (cookie httpOnly, SameSite=Lax) --------------------------
# En producción (DEBUG=0) las cookies se marcan "secure" => solo HTTPS.
app.add_middleware(
    SessionMiddleware,
    secret_key=config.SECRET_KEY,
    https_only=not config.DEBUG,
    same_site="lax",
)

# --- Archivos estáticos ------------------------------------------------------
STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Cabeceras de seguridad básicas (OWASP)."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )
    return response


@app.on_event("startup")
def on_startup() -> None:
    """Crea las tablas si no existen (desarrollo local con SQLite)."""
    Base.metadata.create_all(bind=engine)


@app.exception_handler(NotAuthenticated)
async def _handle_not_authenticated(request: Request, _exc: NotAuthenticated):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(NotAuthorized)
async def _handle_not_authorized(request: Request, _exc: NotAuthorized):
    flash(request, "No tienes permisos para acceder a esa sección.", "error")
    # La raíz reenvía a cada usuario al panel que le corresponde por su rol.
    return RedirectResponse("/", status_code=303)


def _home_para(role: RoleEnum) -> str:
    """Devuelve el panel de inicio según el rol."""
    if role == RoleEnum.SUPERADMIN:
        return "/admin"
    if role == RoleEnum.SOCIO:
        return "/socio"
    return "/operador"


def _superadmin_exists() -> bool:
    db = SessionLocal()
    try:
        return (
            db.query(Usuario).filter(Usuario.role == RoleEnum.SUPERADMIN).first()
            is not None
        )
    finally:
        db.close()


@app.get("/")
def root(request: Request):
    """Enruta según el estado de la app y el rol del usuario."""
    if not _superadmin_exists():
        return RedirectResponse("/setup", status_code=303)

    db = SessionLocal()
    try:
        user_id = request.session.get("user_id")
        user = db.get(Usuario, user_id) if user_id else None
        if user is None or not user.is_active:
            return RedirectResponse("/login", status_code=303)
        return RedirectResponse(_home_para(user.role), status_code=303)
    finally:
        db.close()


# --- Routers -----------------------------------------------------------------
app.include_router(auth.router)
app.include_router(setup.router)
app.include_router(admin.router)
app.include_router(operador.router)
app.include_router(socio.router)
app.include_router(caja.router)
