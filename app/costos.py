"""Lógica de costos dinámicos (Sprint 3).

Reúne el cálculo de:

- **Costo Promedio Ponderado (CPP)** de insumos medibles al recibir una compra.
- **Costo de Merma por Plato** de insumos inmedibles (sal, aderezos…), repartiendo
  el costo de cada lote entre los platos vendidos durante su periodo.
- **Costo de producción real** de un producto a partir de su receta + la merma.
"""

from __future__ import annotations

import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import Insumo, LoteInmedible, Producto, Venta, VentaItem


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


# --- Costo Promedio Ponderado (insumos medibles) ----------------------------
def aplicar_compra_medible(insumo: Insumo, cantidad: float, costo_total: float) -> None:
    """Actualiza el costo promedio ponderado y el stock del insumo medible.

    nuevo_promedio = (stock_previo * costo_previo + cantidad * costo_compra)
                     / (stock_previo + cantidad)
    """
    if cantidad <= 0:
        return
    costo_unitario_compra = costo_total / cantidad
    stock_previo = max(0.0, insumo.stock_actual)
    base = stock_previo + cantidad
    if base > 0:
        insumo.costo_unitario = (
            stock_previo * insumo.costo_unitario + cantidad * costo_unitario_compra
        ) / base
    else:
        insumo.costo_unitario = costo_unitario_compra

    # Una compra ingresa stock real y teórico.
    insumo.stock_actual = insumo.stock_actual + cantidad
    insumo.stock_teorico = insumo.stock_teorico + cantidad


# --- Merma por plato (insumos inmedibles) -----------------------------------
def platos_vendidos(
    db: Session, desde: datetime.datetime, hasta: Optional[datetime.datetime] = None
) -> float:
    """Suma de platos (cantidades de venta) en el periodo [desde, hasta]."""
    query = (
        db.query(func.coalesce(func.sum(VentaItem.cantidad), 0.0))
        .join(Venta, VentaItem.venta_id == Venta.id)
        .filter(Venta.created_at >= desde)
    )
    if hasta is not None:
        query = query.filter(Venta.created_at <= hasta)
    return float(query.scalar() or 0.0)


def cerrar_lote(db: Session, lote: LoteInmedible, hasta: datetime.datetime) -> None:
    """Cierra un lote inmedible y calcula su costo de merma por plato."""
    lote.fecha_fin = hasta
    platos = platos_vendidos(db, lote.fecha_inicio, hasta)
    lote.platos_periodo = platos
    lote.costo_merma_por_plato = (lote.costo / platos) if platos > 0 else 0.0
    lote.activo = False


def registrar_lote_inmedible(
    db: Session, insumo: Insumo, costo: float, ahora: Optional[datetime.datetime] = None
) -> None:
    """Abre un nuevo lote para un inmedible, cerrando el anterior si seguía abierto."""
    ahora = ahora or _utcnow()
    abierto = (
        db.query(LoteInmedible)
        .filter(LoteInmedible.insumo_id == insumo.id, LoteInmedible.activo.is_(True))
        .first()
    )
    if abierto is not None:
        cerrar_lote(db, abierto, ahora)
    db.add(LoteInmedible(insumo_id=insumo.id, costo=costo, fecha_inicio=ahora, activo=True))


def merma_por_plato_insumo(
    db: Session, insumo: Insumo, ahora: Optional[datetime.datetime] = None
) -> float:
    """Merma/plato efectiva de un inmedible.

    Si tiene un lote abierto, calcula un valor provisional con los platos
    vendidos hasta ahora; si no, usa el último lote cerrado.
    """
    ahora = ahora or _utcnow()
    abierto = (
        db.query(LoteInmedible)
        .filter(LoteInmedible.insumo_id == insumo.id, LoteInmedible.activo.is_(True))
        .first()
    )
    if abierto is not None:
        platos = platos_vendidos(db, abierto.fecha_inicio, ahora)
        return (abierto.costo / platos) if platos > 0 else 0.0

    ultimo = (
        db.query(LoteInmedible)
        .filter(LoteInmedible.insumo_id == insumo.id)
        .order_by(LoteInmedible.fecha_fin.desc())
        .first()
    )
    if ultimo is not None and ultimo.costo_merma_por_plato:
        return float(ultimo.costo_merma_por_plato)
    return 0.0


def merma_total_por_plato(db: Session, ahora: Optional[datetime.datetime] = None) -> float:
    """Suma de la merma/plato de todos los insumos inmedibles."""
    ahora = ahora or _utcnow()
    total = 0.0
    for insumo in db.query(Insumo).filter(Insumo.es_medible.is_(False)).all():
        total += merma_por_plato_insumo(db, insumo, ahora)
    return total


# --- Costo de producción real de un producto --------------------------------
def costo_receta(producto: Producto) -> float:
    """Costo de los insumos medibles de la receta (CPP * cantidad)."""
    return sum(
        (r.insumo.costo_unitario or 0.0) * r.cantidad
        for r in producto.receta_items
        if r.insumo.es_medible
    )


def costo_produccion(
    db: Session, producto: Producto, ahora: Optional[datetime.datetime] = None
) -> float:
    """Costo real de un plato: insumos medibles de la receta + merma de inmedibles."""
    return costo_receta(producto) + merma_total_por_plato(db, ahora)
