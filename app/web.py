"""Infraestructura de la capa web: plantillas y mensajes flash."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import Request

from fastapi.templating import Jinja2Templates

from .models import Usuario

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def flash(request: Request, message: str, category: str = "info") -> None:
    """Guarda un mensaje en la sesión para mostrarlo tras un redirect (PRG)."""
    request.session["flash"] = {"message": message, "type": category}


def render(
    request: Request,
    template_name: str,
    *,
    user: Optional[Usuario] = None,
    status_code: int = 200,
    **context,
):
    """Renderiza una plantilla inyectando el usuario y el flash pendiente."""
    ctx = {"user": user}
    pending = request.session.pop("flash", None)
    if pending:
        ctx["message"] = pending.get("message")
        ctx["message_type"] = pending.get("type")
    ctx.update(context)
    return templates.TemplateResponse(
        request, template_name, ctx, status_code=status_code
    )
