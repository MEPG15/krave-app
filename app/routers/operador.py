"""Panel del Operador (acceso restringido).

En el Sprint 1 es una pantalla de inicio. Las operaciones diarias —ingreso de
ventas, inventario final y egresos— se habilitarán en los próximos sprints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ..dependencies import require_user
from ..models import Usuario
from ..web import render

router = APIRouter(prefix="/operador")


@router.get("")
def operador_dashboard(
    request: Request,
    user: Usuario = Depends(require_user),
):
    return render(request, "operador_dashboard.html", user=user)
