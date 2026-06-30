"""Esquema relacional de Krave (SQLAlchemy ORM).

Modelo de datos del Sprint 1:

- ``Usuario``    : cuentas con rol (RBAC) y contraseña *hasheada*.
- ``Insumo``     : materia prima medible, con stock real y teórico.
- ``Producto``   : plato/producto final que se vende.
- ``Receta``     : tabla puente N:M entre Producto e Insumo, con la cantidad
                   de cada insumo por unidad de producto. **Inamovible para el
                   rol Operador** (solo el SuperAdministrador puede editarla).
"""

from __future__ import annotations

import datetime
import enum

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class RoleEnum(str, enum.Enum):
    """Roles del control de accesos (RBAC)."""

    SUPERADMIN = "superadmin"  # Acceso total.
    OPERADOR = "operador"      # Ventas, inventario final y egresos diarios.


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(
        Enum(RoleEnum, values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=RoleEnum.OPERADOR,
    )
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Insumo(Base):
    __tablename__ = "insumos"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(120), unique=True, nullable=False, index=True)
    unidad_medida = Column(String(20), nullable=False)  # kg, g, L, ml, unidad...
    stock_actual = Column(Float, nullable=False, default=0.0)
    stock_teorico = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    # Una eliminación de insumo está bloqueada si forma parte de alguna receta
    # (la FK en Receta es RESTRICT por defecto en SQLite con PRAGMA activado).
    recetas = relationship("Receta", back_populates="insumo")


class Producto(Base):
    __tablename__ = "productos"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(120), unique=True, nullable=False, index=True)
    precio_venta = Column(Float, nullable=False, default=0.0)
    descripcion = Column(String(255), nullable=True)
    activo = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    # Al borrar un producto se borran sus líneas de receta (no los insumos).
    receta_items = relationship(
        "Receta",
        back_populates="producto",
        cascade="all, delete-orphan",
    )


class Receta(Base):
    """Línea de receta: cantidad de un Insumo dentro de un Producto.

    El conjunto de líneas con el mismo ``producto_id`` define el desglose de
    ingredientes medibles del plato. Un mismo insumo no puede repetirse dentro
    de la misma receta (restricción única).
    """

    __tablename__ = "recetas"
    __table_args__ = (
        UniqueConstraint("producto_id", "insumo_id", name="uq_receta_producto_insumo"),
    )

    id = Column(Integer, primary_key=True)
    producto_id = Column(
        Integer, ForeignKey("productos.id", ondelete="CASCADE"), nullable=False
    )
    insumo_id = Column(Integer, ForeignKey("insumos.id"), nullable=False)
    cantidad = Column(Float, nullable=False)  # En la unidad de medida del insumo.

    producto = relationship("Producto", back_populates="receta_items")
    insumo = relationship("Insumo", back_populates="recetas")
