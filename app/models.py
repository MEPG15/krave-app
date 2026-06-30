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
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class RoleEnum(str, enum.Enum):
    """Roles del control de accesos (RBAC, 3 niveles)."""

    SUPERADMIN = "superadmin"  # Acceso total.
    SOCIO = "socio"            # Dashboard de su línea + compras de SUS insumos + caja menor.
    OPERADOR = "operador"      # Solo ventas por NLP y cierre de turno.


class PropiedadEnum(str, enum.Enum):
    """Propiedad financiera de un insumo (Sprint 4)."""

    SUPERADMIN = "superadmin"
    SOCIO = "socio"
    COMPARTIDO = "compartido"  # Gasto dividido 50/50 al comprarlo el SuperAdmin.


class AtribucionEnum(str, enum.Enum):
    """Línea / centro de costo al que se atribuye un gasto."""

    SUPERADMIN = "SuperAdmin"
    CLASICOS_URBANOS = "Clásicos Urbanos"  # Línea del Socio.
    BARRIL = "Barril"                      # Línea de egresos de caja menor.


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
    # Costo promedio ponderado por unidad de medida (Sprint 3).
    costo_unitario = Column(Float, nullable=False, default=0.0)
    # Medible (se descuenta por gramaje según receta) vs inmedible (sal, aderezos:
    # su costo se reparte como "merma por plato"). Sprint 3.
    es_medible = Column(Boolean, nullable=False, default=True)
    # Propiedad financiera del insumo (Sprint 4): define a qué línea se atribuye
    # su gasto al comprarlo (Compartido => 50/50).
    propiedad = Column(
        Enum(PropiedadEnum, values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=PropiedadEnum.SUPERADMIN,
    )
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


class Venta(Base):
    """Una venta registrada por un usuario (Sprint 2 — Módulo de Ventas).

    Guarda el canal, el método de pago, el texto original del pedido (tal como
    llegó por WhatsApp) y el total calculado. Sus líneas (``items``) descuentan
    el inventario teórico de los insumos según la receta de cada producto.
    """

    __tablename__ = "ventas"

    id = Column(Integer, primary_key=True)
    canal = Column(String(40), nullable=True)
    metodo_pago = Column(String(40), nullable=True)
    texto_original = Column(Text, nullable=True)  # Pedido en lenguaje natural.
    total = Column(Float, nullable=False, default=0.0)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    usuario = relationship("Usuario")
    items = relationship(
        "VentaItem",
        back_populates="venta",
        cascade="all, delete-orphan",
    )


class VentaItem(Base):
    """Línea de venta: un producto con su cantidad y precio unitario fijado."""

    __tablename__ = "venta_items"

    id = Column(Integer, primary_key=True)
    venta_id = Column(
        Integer, ForeignKey("ventas.id", ondelete="CASCADE"), nullable=False
    )
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=False)
    cantidad = Column(Float, nullable=False)
    precio_unitario = Column(Float, nullable=False, default=0.0)  # Snapshot al vender.

    venta = relationship("Venta", back_populates="items")
    producto = relationship("Producto")


class Compra(Base):
    """Compra de insumos registrada por el SuperAdmin (Sprint 3)."""

    __tablename__ = "compras"

    id = Column(Integer, primary_key=True)
    texto_original = Column(Text, nullable=True)  # Compra en lenguaje natural.
    total = Column(Float, nullable=False, default=0.0)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    usuario = relationship("Usuario")
    items = relationship(
        "CompraItem",
        back_populates="compra",
        cascade="all, delete-orphan",
    )


class CompraItem(Base):
    """Línea de compra: insumo, cantidad y costo total de esa cantidad."""

    __tablename__ = "compra_items"

    id = Column(Integer, primary_key=True)
    compra_id = Column(
        Integer, ForeignKey("compras.id", ondelete="CASCADE"), nullable=False
    )
    insumo_id = Column(Integer, ForeignKey("insumos.id"), nullable=False)
    cantidad = Column(Float, nullable=False)
    costo_total = Column(Float, nullable=False, default=0.0)
    # Costo unitario de ESTA compra (costo_total / cantidad), como snapshot.
    costo_unitario = Column(Float, nullable=False, default=0.0)

    compra = relationship("Compra", back_populates="items")
    insumo = relationship("Insumo")


class LoteInmedible(Base):
    """Lote de un insumo inmedible (sal, aderezos…) para el cálculo de merma.

    Cada vez que se compra un inmedible se abre un lote. Al agotarse o
    recomprarse, el lote se cierra y su costo se divide entre los platos
    vendidos durante el periodo, generando el ``costo_merma_por_plato``.
    """

    __tablename__ = "lotes_inmedibles"

    id = Column(Integer, primary_key=True)
    insumo_id = Column(Integer, ForeignKey("insumos.id"), nullable=False)
    costo = Column(Float, nullable=False, default=0.0)
    fecha_inicio = Column(DateTime(timezone=True), default=_utcnow)
    fecha_fin = Column(DateTime(timezone=True), nullable=True)
    platos_periodo = Column(Float, nullable=True)  # Platos vendidos en el periodo.
    costo_merma_por_plato = Column(Float, nullable=True)  # costo / platos_periodo.
    activo = Column(Boolean, nullable=False, default=True)

    insumo = relationship("Insumo")


class Gasto(Base):
    """Gasto atribuido a una línea / centro de costo (Sprint 4).

    Origen ``compra`` (con el 50/50 de insumos compartidos) o ``caja_menor``
    (egresos del fondo de Gilberto, siempre a la línea 'Barril').
    """

    __tablename__ = "gastos"

    id = Column(Integer, primary_key=True)
    concepto = Column(String(200), nullable=False)
    monto = Column(Float, nullable=False, default=0.0)
    atribucion = Column(
        Enum(AtribucionEnum, values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    origen = Column(String(30), nullable=False, default="compra")  # compra | caja_menor
    referencia_id = Column(Integer, nullable=True)  # id de compra o movimiento.
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class MovimientoCaja(Base):
    """Movimiento de la Caja Menor (Sprint 4).

    Tipos: ``apertura`` (fondo inicial), ``egreso`` (salida registrada por el
    Socio → gasto de la línea 'Barril') y ``reposicion`` (recarga del SuperAdmin,
    con comprobante opcional).
    """

    __tablename__ = "movimientos_caja"

    id = Column(Integer, primary_key=True)
    tipo = Column(String(20), nullable=False)  # apertura | egreso | reposicion
    monto = Column(Float, nullable=False, default=0.0)
    concepto = Column(String(200), nullable=True)
    comprobante_url = Column(String(500), nullable=True)      # Enlace externo.
    comprobante_archivo = Column(String(255), nullable=True)  # Archivo subido.
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    usuario = relationship("Usuario")
