from datetime import date, datetime, timezone
from typing import Optional

import sqlalchemy as sa
from sqlalchemy import ForeignKey, UniqueConstraint, text as sa_text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(sa.String(100))
    pin_hash: Mapped[str] = mapped_column(sa.String(200))
    role: Mapped[str] = mapped_column(sa.String(20), default="staff")
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


# `Cliente` (tabla `clientes`) vivio aca hasta el 2026-10-16. Era el usuario
# del portal, separado del cliente de reparto. La migracion b1e4f5a2c890
# (2026-08-13) unifico los dos: movio `email`/`password_hash` a `clientes_b2b`
# y reapunto las FK de `pedidos_clientes` y `pedidos_recurrentes` alla. Desde
# entonces el portal autentica contra ClienteB2B -- ver auth_cliente.py -- y
# este modelo no lo importaba nadie. **El cliente del portal y el cliente B2B
# son el mismo registro**, que es lo que hace natural el alta por invitacion:
# Felipe ya crea el ClienteB2B para repartirle, darle acceso es ponerle email
# y contrasena al mismo.


class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(sa.String(20))
    module: Mapped[str] = mapped_column(sa.String(50))
    action: Mapped[str] = mapped_column(sa.String(20))
    allowed: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))

    __table_args__ = (
        UniqueConstraint("role", "module", "action", name="uq_permission"),
    )


class Categoria(Base):
    __tablename__ = "categorias"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(100), unique=True)
    tipo: Mapped[str] = mapped_column(sa.String(20))
    margen_objetivo: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    orden: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True, default=0)

    ingredientes: Mapped[list["Ingrediente"]] = relationship(back_populates="categoria_rel")
    recetas: Mapped[list["Receta"]] = relationship(back_populates="categoria_rel")


class Ingrediente(Base):
    __tablename__ = "ingredientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(200))
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categorias.id"))
    unidad_compra: Mapped[str] = mapped_column(sa.String(20))
    cantidad_compra: Mapped[float] = mapped_column(sa.Float)
    precio_compra: Mapped[float] = mapped_column(sa.Float)
    unidad_uso: Mapped[str] = mapped_column(sa.String(20))
    merma_porcentaje: Mapped[float] = mapped_column(sa.Float, default=0.0)
    proveedor: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    activo: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    fecha_actualizacion: Mapped[date] = mapped_column(sa.Date, default=date.today)

    categoria_rel: Mapped["Categoria"] = relationship(back_populates="ingredientes")
    historial_precios: Mapped[list["HistorialPrecio"]] = relationship(
        back_populates="ingrediente_rel", cascade="all, delete-orphan"
    )
    lineas_receta: Mapped[list["LineaReceta"]] = relationship(
        back_populates="ingrediente_rel", foreign_keys="LineaReceta.ingrediente_id"
    )


class HistorialPrecio(Base):
    __tablename__ = "historial_precios"

    id: Mapped[int] = mapped_column(primary_key=True)
    ingrediente_id: Mapped[int] = mapped_column(ForeignKey("ingredientes.id"))
    precio_anterior: Mapped[float] = mapped_column(sa.Float)
    precio_nuevo: Mapped[float] = mapped_column(sa.Float)
    fecha_cambio: Mapped[date] = mapped_column(sa.Date, default=date.today)

    ingrediente_rel: Mapped["Ingrediente"] = relationship(back_populates="historial_precios")


class Receta(Base):
    __tablename__ = "recetas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(200))
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categorias.id"))
    porciones_por_lote: Mapped[float] = mapped_column(sa.Float, default=1)
    precio_venta: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    es_subreceta: Mapped[bool] = mapped_column(default=False)
    unidad_rendimiento: Mapped[Optional[str]] = mapped_column(sa.String(20), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    fecha_creacion: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    fecha_modificacion: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    categoria_rel: Mapped["Categoria"] = relationship(back_populates="recetas")
    lineas: Mapped[list["LineaReceta"]] = relationship(
        back_populates="receta_rel", cascade="all, delete-orphan", foreign_keys="LineaReceta.receta_id"
    )
    lineas_como_subreceta: Mapped[list["LineaReceta"]] = relationship(
        back_populates="subreceta_rel", foreign_keys="LineaReceta.subreceta_id"
    )


class LineaReceta(Base):
    __tablename__ = "lineas_receta"

    id: Mapped[int] = mapped_column(primary_key=True)
    receta_id: Mapped[int] = mapped_column(ForeignKey("recetas.id"))
    ingrediente_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ingredientes.id"), nullable=True)
    subreceta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recetas.id"), nullable=True)
    cantidad: Mapped[float] = mapped_column(sa.Float)
    unidad: Mapped[str] = mapped_column(sa.String(20))

    receta_rel: Mapped["Receta"] = relationship(back_populates="lineas", foreign_keys=[receta_id])
    ingrediente_rel: Mapped[Optional["Ingrediente"]] = relationship(
        back_populates="lineas_receta", foreign_keys=[ingrediente_id]
    )
    subreceta_rel: Mapped[Optional["Receta"]] = relationship(
        back_populates="lineas_como_subreceta", foreign_keys=[subreceta_id]
    )


class PrecioCompetencia(Base):
    __tablename__ = "precios_competencia"

    id: Mapped[int] = mapped_column(primary_key=True)
    receta_id: Mapped[int] = mapped_column(ForeignKey("recetas.id"))
    competidor_nombre: Mapped[str] = mapped_column(sa.String(200))
    precio: Mapped[float] = mapped_column(sa.Float)
    fecha_registro: Mapped[date] = mapped_column(sa.Date, default=date.today)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)

    receta_rel: Mapped["Receta"] = relationship()


# ============================================================
# Module 3 — Stock / Inventory
# ============================================================


class InventarioRegistro(Base):
    __tablename__ = "inventario_registros"

    id: Mapped[int] = mapped_column(primary_key=True)
    ingrediente_id: Mapped[int] = mapped_column(ForeignKey("ingredientes.id"))
    cantidad: Mapped[float] = mapped_column(sa.Float)
    unidad: Mapped[str] = mapped_column(sa.String(20))
    fecha_registro: Mapped[date] = mapped_column(sa.Date, default=date.today)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    ubicacion: Mapped[Optional[str]] = mapped_column(sa.String(10), nullable=True)

    ingrediente_rel: Mapped["Ingrediente"] = relationship()


# ============================================================
# Module 4 — Purchasing / Suppliers
# ============================================================


class Proveedor(Base):
    __tablename__ = "proveedores"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(200), unique=True)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    lead_time_dias: Mapped[int] = mapped_column(sa.Integer, default=2)
    ciclo_pedido_dias: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    telefono: Mapped[Optional[str]] = mapped_column(sa.String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)

    precios: Mapped[list["PrecioProveedor"]] = relationship(
        back_populates="proveedor_rel", cascade="all, delete-orphan"
    )


class PrecioProveedor(Base):
    __tablename__ = "precios_proveedor"

    id: Mapped[int] = mapped_column(primary_key=True)
    ingrediente_id: Mapped[int] = mapped_column(ForeignKey("ingredientes.id"))
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"))
    precio: Mapped[float] = mapped_column(sa.Float)
    unidad: Mapped[str] = mapped_column(sa.String(20))
    cantidad: Mapped[float] = mapped_column(sa.Float, default=1)
    precio_por_unidad: Mapped[float] = mapped_column(sa.Float)
    fecha: Mapped[date] = mapped_column(sa.Date, default=date.today)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)

    ingrediente_rel: Mapped["Ingrediente"] = relationship()
    proveedor_rel: Mapped["Proveedor"] = relationship(back_populates="precios")


class Pedido(Base):
    __tablename__ = "pedidos"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(sa.Date, default=date.today)
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"))
    estado: Mapped[str] = mapped_column(sa.String(20), default="borrador")
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    fecha_recepcion: Mapped[Optional[date]] = mapped_column(sa.Date, nullable=True)

    lineas: Mapped[list["LineaPedido"]] = relationship(
        back_populates="pedido_rel", cascade="all, delete-orphan"
    )
    proveedor_rel: Mapped["Proveedor"] = relationship()


class LineaPedido(Base):
    __tablename__ = "lineas_pedido"

    id: Mapped[int] = mapped_column(primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"))
    ingrediente_id: Mapped[int] = mapped_column(ForeignKey("ingredientes.id"))
    cantidad_pedida: Mapped[float] = mapped_column(sa.Float)
    unidad: Mapped[str] = mapped_column(sa.String(20))
    cantidad_recibida: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    precio_unitario: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)

    pedido_rel: Mapped["Pedido"] = relationship(back_populates="lineas")
    ingrediente_rel: Mapped["Ingrediente"] = relationship()


# ============================================================
# Module 5 — Production
# ============================================================


# ProductoProduccion / PlanProduccion / LogProduccion vivieron aca hasta el
# 2026-10-16. Eran el sistema de produccion original (catalogo propio de
# productos + plan rotativo de 4 semanas + log diario), reemplazado hace
# tiempo por TareaProduccion/RegistroProduccion. Sus rutas se borraron
# entonces; los modelos se quedaron sin que nadie los importara, y sus tablas
# (`productos_produccion`, `planes_produccion`, `logs_produccion`) estan en 0
# filas. Si aparece una referencia en un script viejo, es de esa epoca.


class TareaProduccion(Base):
    __tablename__ = "tareas_produccion"

    id: Mapped[int] = mapped_column(primary_key=True)
    dia_semana: Mapped[int] = mapped_column(sa.Integer)
    hora: Mapped[Optional[str]] = mapped_column(sa.String(5), nullable=True)
    titulo: Mapped[str] = mapped_column(sa.String(200))
    descripcion: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    duracion_minutos: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    cantidad_planificada: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    unidad_cantidad: Mapped[Optional[str]] = mapped_column(sa.String(20), nullable=True)
    receta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recetas.id"), nullable=True)
    producto_congelado_id: Mapped[Optional[int]] = mapped_column(ForeignKey("productos_congelados.id"), nullable=True)
    tipo: Mapped[str] = mapped_column(sa.String(20), default="produccion")
    posicion: Mapped[int] = mapped_column(sa.Integer, default=0)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))

    receta: Mapped[Optional["Receta"]] = relationship(foreign_keys=[receta_id])


class RegistroProduccion(Base):
    __tablename__ = "registros_produccion"

    id: Mapped[int] = mapped_column(primary_key=True)
    tarea_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tareas_produccion.id"), nullable=True)
    fecha: Mapped[date] = mapped_column(sa.Date)
    completada: Mapped[bool] = mapped_column(default=False, server_default=sa_text("false"))
    cantidad_real: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    duracion_real: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    titulo_extra: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)
    unidad_extra: Mapped[Optional[str]] = mapped_column(sa.String(20), nullable=True)
    receta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recetas.id"), nullable=True)
    producto_congelado_id: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    # Cuanto del producto PADRE se consumio, declarado a mano. Vacio = se
    # deriva como cantidad_real / cantidad_por_padre. Se llamaba
    # bastones_consumidos y solo valia para bastones; desde el 13/10/2026 vale
    # para cualquier padre semi o masa (ver stock.admite_consumo_declarado).
    consumo_padre_declarado: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    registrado_por: Mapped[int] = mapped_column(ForeignKey("users.id"))
    registrado_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    tarea: Mapped[Optional["TareaProduccion"]] = relationship()
    receta: Mapped[Optional["Receta"]] = relationship(foreign_keys=[receta_id])
    user: Mapped["User"] = relationship(foreign_keys=[registrado_por])


# ============================================================
# Module 6 — Frozen Stock
# ============================================================


class ProductoCongelado(Base):
    __tablename__ = "productos_congelados"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(200))
    categoria: Mapped[str] = mapped_column(sa.String(50))
    unidad: Mapped[str] = mapped_column(sa.String(20))
    receta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recetas.id"), nullable=True)
    nivel: Mapped[str] = mapped_column(sa.String(20), default="terminado")
    producto_padre_id: Mapped[Optional[int]] = mapped_column(ForeignKey("productos_congelados.id"), nullable=True)
    cantidad_por_padre: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    position: Mapped[int] = mapped_column(sa.Integer, default=0)

    receta: Mapped[Optional["Receta"]] = relationship(foreign_keys=[receta_id])
    padre: Mapped[Optional["ProductoCongelado"]] = relationship(remote_side=[id])


class StockCongelado(Base):
    __tablename__ = "stock_congelado"

    id: Mapped[int] = mapped_column(primary_key=True)
    producto_congelado_id: Mapped[int] = mapped_column(ForeignKey("productos_congelados.id"))
    cantidad: Mapped[float] = mapped_column(sa.Float)
    # Set once at creation, never touched again by deducir_congelado_fifo/
    # _restaurar_lotes (which only mutate `cantidad`) -- the historial pivot's
    # manual-count anchor reads this instead of `cantidad` so an old lot's
    # anchor doesn't drift down as FIFO consumes it. Nullable only for rows
    # from before this column existed; migration 4dac5d6d7328 backfills those.
    cantidad_original: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    fecha_entrada: Mapped[date] = mapped_column(sa.Date, default=date.today)
    fecha_vencimiento: Mapped[Optional[date]] = mapped_column(sa.Date, nullable=True)
    lote: Mapped[Optional[str]] = mapped_column(sa.String(100), nullable=True)
    ubicacion: Mapped[Optional[str]] = mapped_column(sa.String(50), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    # Plain int, not an FK: deleting a registro must never be blocked by leftover
    # lot rows, and revertir_efectos clears these pointers explicitly.
    registro_produccion_id: Mapped[Optional[int]] = mapped_column(
        sa.Integer, nullable=True, index=True
    )

    producto: Mapped["ProductoCongelado"] = relationship()


class ConsumoFifoDetalle(Base):
    """Per-lot breakdown of a FIFO consumption.

    deducir_congelado_fifo() mutates StockCongelado rows in place and only records
    one aggregate MovimientoStock. This table remembers which lots were drawn and by
    how much, so a reversal can restore each lot exactly instead of inventing a new
    one (which would reset fecha_entrada and corrupt FIFO/expiry order).
    """

    __tablename__ = "consumo_fifo_detalle"

    id: Mapped[int] = mapped_column(primary_key=True)
    movimiento_stock_id: Mapped[int] = mapped_column(
        ForeignKey("movimientos_stock.id", ondelete="CASCADE"), index=True
    )
    stock_congelado_id: Mapped[int] = mapped_column(ForeignKey("stock_congelado.id"))
    cantidad: Mapped[float] = mapped_column(sa.Float)


# ============================================================
# Module 7 — Waste
# ============================================================


class MermaRegistro(Base):
    __tablename__ = "mermas"

    id: Mapped[int] = mapped_column(primary_key=True)
    ingrediente_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ingredientes.id"), nullable=True)
    receta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recetas.id"), nullable=True)
    # Direct link to a frozen-stock item at ANY level (masa/semi/crudo/terminado).
    # Preferred over receta_id going forward: a crudo/semi stage often has no
    # Receta of its own (e.g. Medialuna Cruda), so it could never be targeted by
    # a merma before this existed. receta_id is kept for pre-existing rows.
    producto_congelado_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("productos_congelados.id"), nullable=True
    )
    nombre_libre: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)
    cantidad: Mapped[float] = mapped_column(sa.Float)
    unidad: Mapped[str] = mapped_column(sa.String(20))
    motivo: Mapped[str] = mapped_column(sa.String(20))
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    fecha: Mapped[date] = mapped_column(sa.Date, default=date.today)
    ubicacion: Mapped[Optional[str]] = mapped_column(sa.String(10), nullable=True)
    coste_unitario: Mapped[float] = mapped_column(sa.Float, default=0)
    coste_total: Mapped[float] = mapped_column(sa.Float, default=0)
    registered_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    registered_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    ingrediente_rel: Mapped[Optional["Ingrediente"]] = relationship(foreign_keys=[ingrediente_id])
    receta_rel: Mapped[Optional["Receta"]] = relationship(foreign_keys=[receta_id])
    producto_congelado_rel: Mapped[Optional["ProductoCongelado"]] = relationship(
        foreign_keys=[producto_congelado_id]
    )


# ============================================================
# Module 8 — Protocols & Temperature
# ============================================================


class ProtocoloTemplate(Base):
    __tablename__ = "protocolo_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    checklist_type: Mapped[str] = mapped_column(sa.String(20))
    section: Mapped[str] = mapped_column(sa.String(100))
    task_name: Mapped[str] = mapped_column(sa.String(500))
    position: Mapped[int] = mapped_column(sa.Integer, default=0)
    day_of_week: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    day_of_month: Mapped[Optional[int]] = mapped_column(sa.Integer, nullable=True)
    shift: Mapped[Optional[str]] = mapped_column(sa.String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))

    completions: Mapped[list["ProtocoloCompletion"]] = relationship(
        back_populates="template", cascade="all, delete-orphan"
    )


class ProtocoloCompletion(Base):
    __tablename__ = "protocolo_completions"

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("protocolo_templates.id"))
    completed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    completed_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    target_date: Mapped[str] = mapped_column(sa.String(10))
    target_period: Mapped[Optional[str]] = mapped_column(sa.String(10), nullable=True)
    is_satisfactory: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    review_note: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    reviewed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("template_id", "target_date", name="uq_protocolo_completion"),
    )

    template: Mapped["ProtocoloTemplate"] = relationship(back_populates="completions")
    user: Mapped["User"] = relationship(foreign_keys=[completed_by])
    reviewer: Mapped[Optional["User"]] = relationship(foreign_keys=[reviewed_by])


class Frigorifico(Base):
    __tablename__ = "frigorificos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(100))
    tipo: Mapped[str] = mapped_column(sa.String(20), default="frigorifico")
    max_temp: Mapped[float] = mapped_column(sa.Float, default=5.0)
    position: Mapped[int] = mapped_column(sa.Integer, default=0)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))

    readings: Mapped[list["LecturaTemperatura"]] = relationship(
        back_populates="frigorifico", cascade="all, delete-orphan"
    )


class LecturaTemperatura(Base):
    __tablename__ = "lecturas_temperatura"

    id: Mapped[int] = mapped_column(primary_key=True)
    frigorifico_id: Mapped[int] = mapped_column(ForeignKey("frigorificos.id"))
    recorded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    target_date: Mapped[str] = mapped_column(sa.String(10))
    shift: Mapped[str] = mapped_column(sa.String(20))
    value: Mapped[float] = mapped_column(sa.Float)
    is_alert: Mapped[bool] = mapped_column(default=False, server_default=sa_text("false"))

    __table_args__ = (
        UniqueConstraint("frigorifico_id", "target_date", "shift", name="uq_lectura_temperatura"),
    )

    frigorifico: Mapped["Frigorifico"] = relationship(back_populates="readings")
    user: Mapped["User"] = relationship(foreign_keys=[recorded_by])


# ============================================================
# Module 9 — Customer Portal
# ============================================================


class ProductoCatalogo(Base):
    __tablename__ = "productos_catalogo"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(200))
    descripcion: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    precio: Mapped[float] = mapped_column(sa.Float)
    categoria: Mapped[str] = mapped_column(sa.String(50))
    imagen_url: Mapped[Optional[str]] = mapped_column(sa.String(500), nullable=True)
    receta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("recetas.id"), nullable=True)
    disponible: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    posicion: Mapped[int] = mapped_column(sa.Integer, default=0)
    # Alicuota de IVA de ESTE producto, en por ciento. Solo la lee la factura
    # (services/iva.py); `precio` es NETO y el IVA se suma encima.
    #
    # Nace en 21 para todos, que es la alicuota general. El 10,5 de la ley de
    # IVA (art. 28 inc. g: pan, galletas, facturas de panaderia y/o pasteleria,
    # galletitas y bizcochos elaborados EXCLUSIVAMENTE con harina de trigo y
    # SIN ENVASAR previamente) es la excepcion que hay que afirmar producto a
    # producto. Poner la excepcion por defecto es equivocarse del lado de
    # cobrar IVA de menos, que es el lado caro.
    #
    # Es una COLUMNA y nunca una heuristica sobre el nombre: `"pan" in nombre`
    # clasificaria "Pan de Chocolate" --bolleria al 21%-- como panificado. Es
    # el mismo error que este repo ya documenta en `admite_consumo_declarado`.
    iva_pct: Mapped[float] = mapped_column(
        sa.Float, nullable=False, default=21.0, server_default="21"
    )

    receta: Mapped[Optional["Receta"]] = relationship(foreign_keys=[receta_id])


class PedidoRecurrente(Base):
    __tablename__ = "pedidos_recurrentes"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes_b2b.id"))
    dia_entrega: Mapped[str] = mapped_column(sa.String(10))
    activo: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    fecha_inicio: Mapped[date] = mapped_column(sa.Date, default=date.today)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)

    cliente: Mapped["ClienteB2B"] = relationship()
    lineas: Mapped[list["LineaPedidoRecurrente"]] = relationship(
        back_populates="pedido_recurrente", cascade="all, delete-orphan"
    )


class LineaPedidoRecurrente(Base):
    __tablename__ = "lineas_pedido_recurrente"

    id: Mapped[int] = mapped_column(primary_key=True)
    pedido_recurrente_id: Mapped[int] = mapped_column(ForeignKey("pedidos_recurrentes.id"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos_catalogo.id"))
    cantidad_default: Mapped[float] = mapped_column(sa.Float)

    pedido_recurrente: Mapped["PedidoRecurrente"] = relationship(back_populates="lineas")
    producto: Mapped["ProductoCatalogo"] = relationship()


class PedidoCliente(Base):
    __tablename__ = "pedidos_clientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes_b2b.id"))
    fecha_pedido: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    fecha_entrega: Mapped[date] = mapped_column(sa.Date)
    estado: Mapped[str] = mapped_column(sa.String(20), default="pendiente")
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    # OJO: `total` YA INCLUYE el recargo express -- es lo que el cliente paga.
    # Lo leen /entregas-b2b/todas, la ficha de cliente, el portal y el mail al
    # panadero, y los cuatro quieren el cobrado, no la suma de lineas. El
    # subtotal de productos se deriva como `total - recargo_monto`.
    total: Mapped[float] = mapped_column(sa.Float, default=0)
    # Congelados al crear el pedido, igual que precio_unitario_snapshot: si
    # manana el recargo sube al 7%, un pedido viejo tiene que seguir diciendo
    # lo que de verdad se le cobro. Ver services/pedido_express.py.
    recargo_pct: Mapped[float] = mapped_column(sa.Float, default=0, server_default="0")
    recargo_monto: Mapped[float] = mapped_column(sa.Float, default=0, server_default="0")
    pedido_recurrente_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("pedidos_recurrentes.id"), nullable=True
    )

    cliente: Mapped["ClienteB2B"] = relationship()
    lineas: Mapped[list["LineaPedidoCliente"]] = relationship(
        back_populates="pedido", cascade="all, delete-orphan"
    )
    pedido_recurrente: Mapped[Optional["PedidoRecurrente"]] = relationship()


class LineaPedidoCliente(Base):
    __tablename__ = "lineas_pedido_cliente"

    id: Mapped[int] = mapped_column(primary_key=True)
    pedido_cliente_id: Mapped[int] = mapped_column(ForeignKey("pedidos_clientes.id"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos_catalogo.id"))
    cantidad: Mapped[float] = mapped_column(sa.Float)
    precio_unitario_snapshot: Mapped[float] = mapped_column(sa.Float)
    subtotal: Mapped[float] = mapped_column(sa.Float)
    # Mismo criterio que en LineaEntregaB2B: el costo se congela al entregar.
    costo_unitario_snapshot: Mapped[float | None] = mapped_column(sa.Float, nullable=True)

    pedido: Mapped["PedidoCliente"] = relationship(back_populates="lineas")
    producto: Mapped["ProductoCatalogo"] = relationship()


# ============================================================
# Module 11 — B2B
# ============================================================


class ClienteB2B(Base):
    __tablename__ = "clientes_b2b"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(sa.String(200))
    email: Mapped[Optional[str]] = mapped_column(sa.String(200), unique=True, nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)
    # La direccion de ENTREGA: donde va el pan. El formulario del obrador la
    # etiqueta asi y es la que usa el reparto. NO es el domicilio fiscal, que
    # vive aparte abajo -- ver el comentario de `domicilio_fiscal`.
    direccion: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    telefono: Mapped[Optional[str]] = mapped_column(sa.String(50), nullable=True)
    contacto: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    dia_entrega_preferido: Mapped[Optional[str]] = mapped_column(sa.String(10), nullable=True)
    # Datos fiscales del RECEPTOR, solo para la factura. Nullable los dos: la
    # mayoria de las fichas vienen de antes y el obrador los va completando.
    # Cuando faltan, la hoja lo dice en vez de imprimir un hueco mudo.
    # `cuit` se guarda como texto y no como numero: lleva guiones y un cero a
    # la izquierda no se puede perder.
    cuit: Mapped[Optional[str]] = mapped_column(sa.String(20), nullable=True)
    condicion_iva: Mapped[Optional[str]] = mapped_column(sa.String(50), nullable=True)
    # El nombre LEGAL, que casi nunca es `nombre`: ese es el apodo del obrador
    # ("Creme") y esta congelado dentro de los `referencia_origen` de sus
    # entregas, asi que no se puede reutilizar ni dejar que el cliente lo
    # cambie. Vacio = no lo dieron, y la factura cae a `nombre`.
    razon_social: Mapped[Optional[str]] = mapped_column(sa.String(200), nullable=True)
    # El domicilio LEGAL, distinto de `direccion` (la de entrega). Existe
    # porque desde que el cliente edita sus propios datos, un solo campo
    # significaria que escribir el domicilio legal le pisa al obrador la
    # direccion de reparto sin que nadie se entere. Vacio = cae a `direccion`.
    domicilio_fiscal: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=sa_text("true"))
    created_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime, nullable=True)

    # Alta propia con aprobacion (2026-10-16). Son dos puertas distintas y
    # deliberadamente separadas:
    #   email_verificado_at  el cliente demostro que el correo es suyo
    #   aprobado_at          Felipe acepto a este cliente
    # Null en cualquiera de las dos = no puede pedir ni ver el catalogo.
    # Un cliente que crea Felipe a mano nace con las dos puestas: darlo de
    # alta el mismo ya es aprobarlo. La migracion rellena las dos en todas
    # las filas que existian, que son clientes suyos de siempre.
    email_verificado_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime, nullable=True)
    aprobado_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime, nullable=True)

    @property
    def puede_pedir(self) -> bool:
        return bool(self.is_active and self.aprobado_at and self.email_verificado_at)


class EntregaB2B(Base):
    __tablename__ = "entregas_b2b"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_b2b_id: Mapped[int] = mapped_column(ForeignKey("clientes_b2b.id"))
    fecha_entrega: Mapped[date] = mapped_column(sa.Date)
    estado: Mapped[str] = mapped_column(sa.String(20), default="pendiente")
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    cliente: Mapped["ClienteB2B"] = relationship()
    lineas: Mapped[list["LineaEntregaB2B"]] = relationship(
        back_populates="entrega", cascade="all, delete-orphan"
    )


class LineaEntregaB2B(Base):
    __tablename__ = "lineas_entrega_b2b"

    id: Mapped[int] = mapped_column(primary_key=True)
    entrega_id: Mapped[int] = mapped_column(ForeignKey("entregas_b2b.id"))
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos_catalogo.id"))
    cantidad: Mapped[float] = mapped_column(sa.Float)
    precio_unitario: Mapped[float] = mapped_column(sa.Float, default=0)
    # Costo por unidad congelado al momento de entregar, para que el margen de
    # un mes cerrado no se mueva despues. Nullable a proposito: si la receta no
    # permite calcular un costo real (p.ej. Baston Cinnamon Roll no tiene
    # lineas), se guarda NULL y se cuenta como hueco, en vez de congelar un 0
    # que se leeria como "margen del 100%". Ver _snapshot_costos().
    costo_unitario_snapshot: Mapped[float | None] = mapped_column(sa.Float, nullable=True)

    entrega: Mapped["EntregaB2B"] = relationship(back_populates="lineas")
    producto: Mapped["ProductoCatalogo"] = relationship()


# ============================================================
# Stock Movement Ledger
# ============================================================


class MovimientoStock(Base):
    __tablename__ = "movimientos_stock"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo_stock: Mapped[str] = mapped_column(sa.String(20))
    referencia_producto_id: Mapped[int] = mapped_column(sa.Integer)
    cantidad: Mapped[float] = mapped_column(sa.Float)
    unidad: Mapped[str] = mapped_column(sa.String(20))
    tipo_movimiento: Mapped[str] = mapped_column(sa.String(30))
    referencia_origen: Mapped[Optional[str]] = mapped_column(sa.String(100), nullable=True)
    saldo_despues: Mapped[Optional[float]] = mapped_column(sa.Float, nullable=True)
    fecha: Mapped[date] = mapped_column(sa.Date, default=date.today)
    notas: Mapped[Optional[str]] = mapped_column(sa.Text, nullable=True)
    registrado_por: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    registrado_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


# ============================================================
# Acceso de clientes al portal
# ============================================================


class TokenAccesoCliente(Base):
    """Token de un solo uso para que un cliente ponga su contrasena.

    Sirve para las dos cosas con el mismo mecanismo: el alta por invitacion
    (`tipo="alta"`) y el "olvide mi contrasena" (`tipo="reset"`). Lo unico que
    cambia entre ambas es el texto del correo y cuanto dura.

    Se guarda el HASH del token, no el token. Si alguien llegara a leer esta
    tabla no puede usar nada de lo que hay dentro para entrar en una cuenta --
    mismo motivo por el que no se guardan contrasenas en claro. El token va
    solo en el enlace del correo.
    """

    __tablename__ = "tokens_acceso_cliente"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_b2b_id: Mapped[int] = mapped_column(ForeignKey("clientes_b2b.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True, index=True)
    # 20 y no 10: "verificacion" son 12 caracteres y reventaba en Postgres
    # con StringDataRightTruncation. SQLite ignora el limite de los VARCHAR,
    # asi que la suite entera pasaba y el fallo solo salio en produccion.
    tipo: Mapped[str] = mapped_column(sa.String(20))  # "alta" | "reset" | "verificacion"
    expira_at: Mapped[datetime] = mapped_column(sa.DateTime)
    usado_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    cliente: Mapped["ClienteB2B"] = relationship()


class Comprobante(Base):
    """El numero que lleva un papel impreso. UNA lista para los dos canales.

    Hasta el 2026-12-06 el numero se derivaba del id del registro con una
    letra de canal delante (`B-0042` / `P-0042`). Hacia falta esa letra porque
    `EntregaB2B` y `PedidoCliente` tienen secuencias de id INDEPENDIENTES que
    se solapan: al medirlo habia 16 ids presentes en las dos tablas. Felipe
    pidio quitar la letra ("pronto se hara todo en portal") y, con los numeros
    chocando de verdad, la unica forma de quitarla sin que dos papeles
    firmados se llamen igual es que el numero deje de derivarse del id y pase
    a salir de una lista propia. Esta.

    **Una fila = un numero entregado**, apuntando al registro que lo gasto.
    No hay FK: la fila apunta a una de DOS tablas segun `tipo`, que es
    justamente lo que una FK no sabe expresar. El efecto secundario es el
    correcto: borrar un pedido no borra su numero, y un numero entregado no
    se reutiliza nunca.

    El numero se pide la primera vez que se imprime un papel de ese registro,
    no al crearlo: un pedido que nunca se imprime no gasta numero. Y el remito
    y la factura del mismo registro comparten fila, que es lo que hace que
    lleven el mismo numero por construccion (Felipe lo pidio asi el 05/12).

    **No es una numeracion fiscal todavia.** Le falta el punto de venta y el
    CAE de ARCA, y esta lista mezcla remitos con facturas, que ARCA quiere en
    series separadas. Pero la pieza estructural que faltaba era esta tabla:
    el dia de WSFEv1 se le agregan columnas, no se rehace el modelo.
    """

    __tablename__ = "comprobantes"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[int] = mapped_column()
    tipo: Mapped[str] = mapped_column(sa.String(10))  # "b2b" | "portal"
    registro_id: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        # Lo que hace imposible que dos papeles distintos salgan con el mismo
        # numero, incluso si dos personas imprimen a la vez: el segundo
        # INSERT rebota y `numero_base` lo reintenta con el siguiente.
        UniqueConstraint("numero", name="uq_comprobante_numero"),
        # Y un registro tiene UN numero, se imprima una vez o veinte, y lo
        # comparten el remito y la factura. Sin esto, reimprimir gastaria un
        # numero nuevo y el papel que el cliente firmo no se encontraria.
        UniqueConstraint("tipo", "registro_id", name="uq_comprobante_registro"),
    )
