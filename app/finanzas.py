"""Lógica financiera de líneas y caja menor (Sprint 4).

- Atribución de gastos de compra por propiedad del insumo (incluye el 50/50 de
  los insumos compartidos).
- Saldo y movimientos de la Caja Menor (fondo independiente del Socio).
"""

from __future__ import annotations

from typing import List

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import costos
from .config import CAJA_MENOR_SALDO_INICIAL, CAJA_MENOR_UMBRAL_ALERTA
from .models import (
    AtribucionEnum,
    Compra,
    CompraItem,
    Gasto,
    Insumo,
    MovimientoCaja,
    PropiedadEnum,
)


# --- Gastos de compra por línea (50/50 de compartidos) ----------------------
def registrar_gastos_compra(
    db: Session, insumo: Insumo, costo: float, compra_id: int
) -> None:
    """Crea los gastos atribuidos a las líneas según la propiedad del insumo.

    - SUPERADMIN  -> 100% a la línea SuperAdmin.
    - SOCIO       -> 100% a la línea 'Clásicos Urbanos'.
    - COMPARTIDO  -> 50% SuperAdmin / 50% 'Clásicos Urbanos'.
    """
    if insumo.propiedad == PropiedadEnum.COMPARTIDO:
        mitad = costo / 2.0
        db.add(
            Gasto(
                concepto=f"Compra {insumo.nombre} (compartido 50%)",
                monto=mitad,
                atribucion=AtribucionEnum.SUPERADMIN,
                origen="compra",
                referencia_id=compra_id,
            )
        )
        db.add(
            Gasto(
                concepto=f"Compra {insumo.nombre} (compartido 50%)",
                monto=mitad,
                atribucion=AtribucionEnum.CLASICOS_URBANOS,
                origen="compra",
                referencia_id=compra_id,
            )
        )
    else:
        atribucion = (
            AtribucionEnum.CLASICOS_URBANOS
            if insumo.propiedad == PropiedadEnum.SOCIO
            else AtribucionEnum.SUPERADMIN
        )
        db.add(
            Gasto(
                concepto=f"Compra {insumo.nombre}",
                monto=costo,
                atribucion=atribucion,
                origen="compra",
                referencia_id=compra_id,
            )
        )


def procesar_compra(db: Session, usuario_id, texto_original, lineas) -> Compra:
    """Registra una compra completa y actualiza costos y gastos.

    ``lineas`` es una lista de tuplas ``(insumo, cantidad, costo_total)``.
    Aplica el costo promedio ponderado (medibles), abre lotes (inmedibles) y
    atribuye los gastos a las líneas (50/50 para compartidos). Usada tanto por el
    SuperAdmin como por el Socio.
    """
    compra = Compra(
        texto_original=(texto_original or "").strip() or None,
        usuario_id=usuario_id,
        total=0.0,
    )
    db.add(compra)
    db.flush()

    total = 0.0
    for insumo, cantidad, costo in lineas:
        costo_unit = costo / cantidad if cantidad else 0.0
        db.add(
            CompraItem(
                compra_id=compra.id,
                insumo_id=insumo.id,
                cantidad=cantidad,
                costo_total=costo,
                costo_unitario=costo_unit,
            )
        )
        total += costo

        if insumo.es_medible:
            costos.aplicar_compra_medible(insumo, cantidad, costo)
        else:
            costos.registrar_lote_inmedible(db, insumo, costo)

        registrar_gastos_compra(db, insumo, costo, compra.id)

    compra.total = total
    db.commit()
    return compra


def gastos_por_linea(db: Session) -> dict:
    """Totales de gasto acumulado por línea (atribución)."""
    totales = {a: 0.0 for a in AtribucionEnum}
    filas = (
        db.query(Gasto.atribucion, func.coalesce(func.sum(Gasto.monto), 0.0))
        .group_by(Gasto.atribucion)
        .all()
    )
    for atribucion, total in filas:
        totales[atribucion] = float(total or 0.0)
    return totales


# --- Caja Menor --------------------------------------------------------------
def asegurar_apertura(db: Session) -> None:
    """Crea el movimiento de apertura del fondo si la caja está vacía."""
    existe = db.query(MovimientoCaja).first()
    if existe is None:
        db.add(
            MovimientoCaja(
                tipo="apertura",
                monto=CAJA_MENOR_SALDO_INICIAL,
                concepto="Apertura del fondo de caja menor",
            )
        )
        db.commit()


def saldo_caja(db: Session) -> float:
    """Saldo actual = aperturas + reposiciones - egresos."""
    entradas = (
        db.query(func.coalesce(func.sum(MovimientoCaja.monto), 0.0))
        .filter(MovimientoCaja.tipo.in_(("apertura", "reposicion")))
        .scalar()
    )
    egresos = (
        db.query(func.coalesce(func.sum(MovimientoCaja.monto), 0.0))
        .filter(MovimientoCaja.tipo == "egreso")
        .scalar()
    )
    return float(entradas or 0.0) - float(egresos or 0.0)


def caja_en_alerta(db: Session) -> bool:
    """True si el saldo de caja menor está en o por debajo del umbral."""
    return saldo_caja(db) <= CAJA_MENOR_UMBRAL_ALERTA


def movimientos_caja(db: Session, limite: int = 50) -> List[MovimientoCaja]:
    return (
        db.query(MovimientoCaja)
        .order_by(MovimientoCaja.created_at.desc(), MovimientoCaja.id.desc())
        .limit(limite)
        .all()
    )
