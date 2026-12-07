from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_user, require_admin
from app.database import get_db
from app.models import (
    ClienteB2B,
    EntregaB2B,
    LineaEntregaB2B,
    MovimientoStock,
    PedidoCliente,
    ProductoCatalogo,
    ProductoCongelado,
    Receta,
    User,
)
from app.services import datos_fiscales
from app.services.acceso_cliente import enviar_invitacion
from app.services.avisos_datos_fiscales import pedir_datos_fiscales
from app.services.comprobantes import (
    cargar_registro,
    numero_comprobante,
    productos_de_lineas,
)
from app.services.cuenta_cliente import cuenta_de_cliente
from app.services.factura import construir_factura
from app.services.dias_entrega import describir, dias_de
from app.services.importes import total_entrega
from app.services.email import app_url, enviar_email
from app.services.costes import costo_receta, receta_incompleta
from app.services.stock import deducir_congelado_por_catalogo, revertir_consumos
from app.permissions import require_permission
from app.schemas import (
    ClienteB2BCreate,
    ClienteB2BOut,
    ClienteB2BUpdate,
    EntregaB2BCreate,
    EntregaB2BOut,
    EntregaB2BUpdate,
)

# ─── B2B Clients ─────────────────────────────────────────────────────────────

clientes_router = APIRouter(prefix="/api/clientes-b2b", tags=["clientes-b2b"])


@clientes_router.get("", response_model=list[ClienteB2BOut])
def list_clientes_b2b(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [_cliente_out(c) for c in db.query(ClienteB2B).order_by(ClienteB2B.nombre).all()]


@clientes_router.get("/{cliente_id}", response_model=ClienteB2BOut)
def get_cliente_b2b(
    cliente_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    obj = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    return _cliente_out(obj)


@clientes_router.get("/{cliente_id}/cuenta")
def get_cuenta_cliente(
    cliente_id: int,
    desde: Optional[date] = Query(None),
    hasta: Optional[date] = Query(None),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """La cuenta del cliente: historial, totales y qué compra más.

    **`require_admin`, no `get_current_user` como el resto de este router.**
    Los listados de clientes y entregas los ve cualquier empleado porque son
    operativos, pero esto expone facturación por cliente y el ranking entre
    ellos — el mismo motivo por el que `GET /api/dashboard/mensual` es admin.
    Eagle y Wolf siguen viendo las entregas del día en `/entregas`, que es lo
    que necesitan para trabajar.
    """
    obj = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    return cuenta_de_cliente(db, obj, desde=desde, hasta=hasta)


def _cliente_out(c: ClienteB2B) -> dict:
    """`tiene_acceso` no es una columna: es "ya puso contrasena". Distingue al
    cliente de reparto del que ademas entra al portal, sin necesidad de un
    campo aparte que se pueda desincronizar del password_hash real."""
    return {
        "id": c.id,
        "nombre": c.nombre,
        "email": c.email,
        "tiene_acceso": bool(c.password_hash),
        "email_verificado": bool(c.email_verificado_at),
        "aprobado": bool(c.aprobado_at),
        "direccion": c.direccion,
        "telefono": c.telefono,
        "contacto": c.contacto,
        "notas": c.notas,
        "dia_entrega_preferido": c.dia_entrega_preferido,
        "is_active": c.is_active,
        "cuit": c.cuit,
        "condicion_iva": c.condicion_iva,
        "razon_social": c.razon_social,
        "domicilio_fiscal": c.domicilio_fiscal,
        "datos_fiscales_completos": datos_fiscales.estan_completos(c),
    }


def _email_libre(db: Session, email, excluir_id: int | None = None):
    """Normaliza el email y comprueba que no lo tenga ya otro cliente.

    Lo hacia el registro abierto, que se cerro el 2026-10-16; al pasar el alta
    por aca habia que traerselo o se perdia la garantia. Importa por dos
    motivos: el login compara en minusculas por los dos lados (el teclado del
    movil capitaliza la primera letra, ver normalizar_email), asi que
    "A@x.com" y "a@x.com" serian el MISMO login pero dos filas distintas, y
    `.first()` elegiria una al azar. La unicidad de la columna no lo evita:
    en Postgres distingue mayusculas.
    """
    if not email:
        return None
    normalizado = email.strip().lower()
    q = db.query(ClienteB2B).filter(func.lower(func.trim(ClienteB2B.email)) == normalizado)
    if excluir_id is not None:
        q = q.filter(ClienteB2B.id != excluir_id)
    if q.first():
        raise HTTPException(status_code=409, detail="Ese email ya lo tiene otro cliente")
    return normalizado


@clientes_router.post("", response_model=ClienteB2BOut, status_code=201)
def create_cliente_b2b(
    data: ClienteB2BCreate,
    user: User = require_permission("entregas_b2b", "create"),
    db: Session = Depends(get_db),
):
    campos = data.model_dump()
    campos["email"] = _email_libre(db, campos.get("email"))
    campos = datos_fiscales.normalizar(db, campos, revelar_nombre=True)
    obj = ClienteB2B(**campos)
    # Darlo de alta uno mismo ya es aprobarlo: no tiene sentido que Felipe
    # tenga que aprobar a alguien que acaba de escribir con sus propias manos.
    # El alta PROPIA del portal (auth_cliente.registrar) nace con las dos en
    # None, que es lo que la deja pendiente.
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    obj.aprobado_at = ahora
    obj.email_verificado_at = ahora
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _cliente_out(obj)


@clientes_router.put("/{cliente_id}", response_model=ClienteB2BOut)
def update_cliente_b2b(
    cliente_id: int,
    data: ClienteB2BUpdate,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    obj = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    campos = data.model_dump(exclude_unset=True)
    if "email" in campos:
        campos["email"] = _email_libre(db, campos["email"], excluir_id=cliente_id)
    # Mismo validador que usa el portal, para que un CUIT no se pueda guardar
    # bien por una puerta y mal por la otra. `revelar_nombre` solo aqui: quien
    # entra por esta puerta ya ve la lista entera de clientes en la pantalla
    # de al lado, asi que decirle con quien choca el CUIT no le enseña nada
    # nuevo y le ahorra buscarlo. Desde el portal seria un oraculo.
    campos = datos_fiscales.normalizar(
        db, campos, cliente_id=cliente_id, revelar_nombre=True
    )
    for key, val in campos.items():
        setattr(obj, key, val)
    db.commit()
    db.refresh(obj)
    return _cliente_out(obj)


@clientes_router.delete("/{cliente_id}")
def delete_cliente_b2b(
    cliente_id: int,
    user: User = require_permission("entregas_b2b", "delete"),
    db: Session = Depends(get_db),
):
    obj = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not obj:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    db.delete(obj)
    db.commit()
    return {"ok": True}


@clientes_router.post("/{cliente_id}/invitar")
def invitar_cliente_b2b(
    cliente_id: int,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    """Le manda al cliente un enlace para que ponga su contrasena del portal.

    Es el alta: desde el 2026-10-16 nadie puede registrarse solo. Vale tambien
    para reenviar la invitacion si se le vencio, y el token anterior queda
    muerto al crear el nuevo.

    Devuelve `enviado: false` cuando el SMTP no esta configurado o el envio
    fallo, en vez de fingir que salio. El cliente queda igualmente con su
    token creado, pero si el correo no sale nadie lo va a usar -- la pantalla
    tiene que decirlo.
    """
    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    if not cliente.email:
        raise HTTPException(
            status_code=422,
            detail="Este cliente no tiene email. Agregaselo antes de invitarlo.",
        )
    if not cliente.is_active:
        raise HTTPException(status_code=409, detail="El cliente esta desactivado.")

    enviado = enviar_invitacion(db, cliente)
    db.commit()
    return {"enviado": enviado, "email": cliente.email}


@clientes_router.post("/{cliente_id}/pedir-datos-fiscales")
def pedir_datos_fiscales_cliente(
    cliente_id: int,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    """Le pide al cliente por correo que cargue el, desde el portal, su razon
    social, CUIT, condicion frente al IVA y domicilio fiscal.

    El trabajo no es tipearlos -- son cuatro clientes -- sino que el obrador no
    tiene ese dato y el cliente si. Pedirselo por WhatsApp y transcribirlo es
    el mismo viaje con un paso mas donde equivocarse.

    **Sincrono, como `/invitar`, y a diferencia de `avisar_pedido_nuevo`.** Ese
    patron de `BackgroundTasks` existe para que un SMTP caido no se lleve por
    delante algo que habia que guardar; aqui no se guarda nada, es un envio
    puro que dispara una persona apretando un boton, y esa persona merece
    saber si salio.

    Exige acceso al portal ademas de correo: el enlace lleva a
    `/cliente/cuenta`, asi que mandarselo a quien no tiene contrasena lo deja
    frente a un login que no puede pasar. Para ese caso esta el boton de al
    lado, "Dar acceso".
    """
    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    if not cliente.email:
        raise HTTPException(
            status_code=422,
            detail="Este cliente no tiene email. Agregaselo antes de pedirle los datos.",
        )
    if not cliente.password_hash:
        raise HTTPException(
            status_code=422,
            detail=(
                "Este cliente todavia no tiene acceso al portal. "
                "Dale acceso primero y despues pedile los datos."
            ),
        )
    if not cliente.is_active:
        raise HTTPException(status_code=409, detail="El cliente esta desactivado.")

    enviado = pedir_datos_fiscales(cliente.email, cliente.nombre)
    return {"enviado": enviado, "email": cliente.email}


# ─── Entregas B2B ─────────────────────────────────────────────────────────────

router = APIRouter(prefix="/api/entregas-b2b", tags=["entregas-b2b"])


class EstadoUpdate(BaseModel):
    estado: str


def _entrega_out(entrega: EntregaB2B) -> dict:
    return {
        "id": entrega.id,
        "cliente_b2b_id": entrega.cliente_b2b_id,
        "fecha_entrega": entrega.fecha_entrega,
        "estado": entrega.estado,
        "notas": entrega.notas,
        "created_at": entrega.created_at,
        "lineas": [
            {
                "id": l.id,
                "entrega_id": l.entrega_id,
                "producto_id": l.producto_id,
                "cantidad": l.cantidad,
                "precio_unitario": l.precio_unitario,
            }
            for l in entrega.lineas
        ],
    }


PEDIDO_ESTADOS = ["pendiente", "confirmado", "en_preparacion", "listo", "entregado"]


@router.get("/todas")
def list_todas_entregas(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return B2B deliveries + portal orders in a unified format."""
    b2b = db.query(EntregaB2B).options(joinedload(EntregaB2B.lineas)).all()
    portal = (
        db.query(PedidoCliente)
        .options(joinedload(PedidoCliente.lineas), joinedload(PedidoCliente.cliente))
        .all()
    )

    clientes_map = {c.id: c.nombre for c in db.query(ClienteB2B).all()}
    productos_map = {p.id: p.nombre for p in db.query(ProductoCatalogo).all()}

    result = []
    for e in b2b:
        result.append({
            "id": e.id,
            "tipo": "b2b",
            "cliente_nombre": clientes_map.get(e.cliente_b2b_id, f"#{e.cliente_b2b_id}"),
            "fecha_entrega": str(e.fecha_entrega),
            "estado": e.estado,
            "notas": e.notas,
            # Via services/importes: este sumaba sin proteger el None, asi
            # que una linea sin precio (el formulario las permite, avisando)
            # reventaba el endpoint entero con un TypeError.
            "total": total_entrega(e),
            "cliente_id": e.cliente_b2b_id,
            # `producto_id` esta aca porque el editor de lineas de /entregas
            # necesita mandar de vuelta el id, no el nombre. Sin el habria que
            # resolverlo por nombre contra el catalogo, y los nombres no son
            # clave unica (ver la seccion de catalogo vs recetas en CLAUDE.md).
            "lineas": [
                {
                    "producto_id": l.producto_id,
                    "producto_nombre": productos_map.get(l.producto_id, f"#{l.producto_id}"),
                    "cantidad": l.cantidad,
                    "precio_unitario": l.precio_unitario,
                }
                for l in e.lineas
            ],
        })
    for p in portal:
        result.append({
            "id": p.id,
            "tipo": "portal",
            "cliente_nombre": p.cliente.nombre if p.cliente else f"#{p.cliente_id}",
            "fecha_entrega": str(p.fecha_entrega),
            "estado": p.estado,
            "notas": p.notas,
            "total": p.total,
            "cliente_id": p.cliente_id,
            "lineas": [
                {
                    "producto_id": l.producto_id,
                    "producto_nombre": productos_map.get(l.producto_id, f"#{l.producto_id}"),
                    "cantidad": l.cantidad,
                    "precio_unitario": l.precio_unitario_snapshot,
                }
                for l in p.lineas
            ],
        })
    return result


# NOTE: must be declared before /{entrega_id}, same reason as /todas and
# /volumen -- FastAPI matches in declaration order and would otherwise read
# "remito" as an entrega id.
@router.get("/remito/{tipo}/{registro_id}")
def get_remito(
    tipo: str,
    registro_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Exactly what the printed delivery note shows, and nothing else.

    Deliberately NOT built on /todas: that one loads every entrega and every
    portal order ever, with all their lines, to print one sheet.

    **No prices and no total.** A remito is the paper that travels with the
    goods and comes back signed -- the customer checks what arrived, not what
    it costs. Leaving money off it is a decision (Felipe, 2026-12-05), not an
    oversight, so don't "complete" this payload with importes later.

    The number comes out of the shared `Comprobante` list, not from the
    record's id -- `EntregaB2B` and `PedidoCliente` have separate id sequences
    that overlap, so a derived number would put two different signed papers at
    "Nº 0042". It lives in `services/comprobantes.py` because the factura must
    carry the SAME number; see that module's docstring.
    """
    registro, cliente = cargar_registro(db, tipo, registro_id)
    # Primero el numero: reservarlo hace commit, y un commit expira los
    # objetos ya cargados. Pedirlo aqui y no dentro del dict de abajo deja
    # esa recarga en un sitio y no repartida por el payload.
    numero = numero_comprobante(db, tipo, registro_id, "remito")
    productos = productos_de_lineas(db, registro.lineas)

    lineas = [
        {
            "producto_nombre": (
                productos[l.producto_id].nombre
                if l.producto_id in productos
                else f"#{l.producto_id}"
            ),
            "cantidad": l.cantidad,
        }
        for l in registro.lineas
    ]

    return {
        "numero": numero,
        "tipo": tipo,
        "cliente_nombre": cliente.nombre if cliente else "",
        "fecha_entrega": str(registro.fecha_entrega),
        "estado": registro.estado,
        "notas": registro.notas,
        "lineas": lineas,
        "total_unidades": sum(l["cantidad"] for l in lineas),
    }


# NOTE: before /{entrega_id}, same route-order reason as /remito above.
@router.get("/factura/{tipo}/{registro_id}")
def get_factura(
    tipo: str,
    registro_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """The same commercial event as the remito, with the money on it.

    Lives next to `get_remito` on purpose: both are papers for one event and
    they share their number through `services/comprobantes.py`. The whole
    computation is in `services/factura.py`; this is only the door.

    **`require_admin`, not `require_permission`** -- it exposes a client's
    billing, the same criterion as `GET /clientes-b2b/{id}/cuenta` and
    `/dashboard/mensual`. A bare `require_admin` so it can't be switched on
    by accident from the permissions screen.

    Note the asymmetry with the remito right above, which is `get_current_user`
    and carries no money at all: that is deliberate and there is a test
    pinning it. Don't "uniform" the two.

    **This is NOT a fiscal invoice.** No CAE from ARCA, no punto de venta, and
    the number shares one list with the remitos rather than being its own AFIP
    series. The printed sheet says so at the foot (Felipe, 2026-12-05). Making
    it fiscal means WSFEv1 plus columns on the `Comprobante` table that now
    exists -- see that model for what is already in place and what is missing.
    """
    return construir_factura(db, tipo, registro_id)


def _ref_pedido_portal(db: Session, pedido: PedidoCliente) -> str:
    """Distinct prefix from entrega_b2b on purpose.

    Reusing `entrega_b2b:{id}:` would collide: an EntregaB2B and a
    PedidoCliente can share an id, and _revertir_entrega matches by prefix,
    so reverting one would pick up the other's movements.
    """
    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == pedido.cliente_id).first()
    return f"pedido_portal:{pedido.id}:{cliente.nombre if cliente else ''}"


def _revertir_pedido_portal(db: Session, pedido: PedidoCliente, user_id: int) -> int:
    """Give back the stock this portal order took out. Mirror of _revertir_entrega."""
    stored = (
        db.query(MovimientoStock.referencia_origen)
        .filter(MovimientoStock.referencia_origen.like(f"pedido_portal:{pedido.id}:%"))
        .distinct()
        .all()
    )
    total = 0
    for (ref,) in stored:
        if ref.endswith(":rev"):
            continue
        total += revertir_consumos(db, ref, user_id, fecha=pedido.fecha_entrega)
    return total


def _aplicar_pedido_portal(db: Session, pedido: PedidoCliente, user_id: int) -> None:
    """Deduct stock for a portal order, exactly like a B2B delivery does.

    Portal orders went live 2026-09-29 and until 2026-09-30 never touched
    stock at all -- the estado handler was a bare assignment, so Olula's first
    order (14 products, $265.900) was marked entregado having deducted nothing.

    `tipo_movimiento` is "entrega_b2b" deliberately, not a new type: to the
    ledger and to every report that buckets by movement type this IS an
    outbound sale, and it's the same goods leaving the same freezer. Only the
    `referencia_origen` prefix distinguishes the two, which is what keeps
    their reversals apart.
    """
    ref = _ref_pedido_portal(db, pedido)
    _snapshot_costos(db, pedido.lineas, pedido.fecha_entrega)
    for l in pedido.lineas:
        mov = deducir_congelado_por_catalogo(
            db, l.producto_id, l.cantidad, ref, "entrega_b2b", user_id,
            fecha=pedido.fecha_entrega,
        )
        if mov is None:
            cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == l.producto_id).first()
            raise HTTPException(
                status_code=422,
                detail=f"No se pudo resolver el stock congelado para '{cat.nombre if cat else l.producto_id}'",
            )


def aplicar_cambio_estado_portal(
    db: Session, pedido: PedidoCliente, nuevo_estado: str, user_id: int
) -> None:
    """Move stock when a portal order crosses into or out of `entregado`.

    Shared by both estado endpoints (this router's and pedidos_clientes_admin's)
    so the two cannot drift -- either one alone would leave a way to mark an
    order delivered without deducting anything.
    """
    era_entregado = pedido.estado == "entregado"
    pedido.estado = nuevo_estado
    if nuevo_estado == "entregado" and not era_entregado:
        _aplicar_pedido_portal(db, pedido, user_id)
    elif era_entregado and nuevo_estado != "entregado":
        _revertir_pedido_portal(db, pedido, user_id)


@router.put("/pedido-portal/{pedido_id}/estado")
def update_estado_pedido_portal(
    pedido_id: int,
    body: EstadoUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.estado not in PEDIDO_ESTADOS:
        raise HTTPException(status_code=422, detail=f"Estado invalido: {body.estado}")
    pedido = db.query(PedidoCliente).filter(PedidoCliente.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    aplicar_cambio_estado_portal(db, pedido, body.estado, user.id)
    db.commit()
    return {"id": pedido.id, "estado": pedido.estado}


@router.delete("/pedido-portal/{pedido_id}")
def delete_pedido_portal(
    pedido_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models import LineaPedidoCliente
    pedido = db.query(PedidoCliente).filter(PedidoCliente.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    # Give the stock back first: deleting a delivered order without this would
    # leave its deduction orphaned in the ledger with nothing left to revert it.
    if pedido.estado == "entregado":
        _revertir_pedido_portal(db, pedido, user.id)
    db.query(LineaPedidoCliente).filter(LineaPedidoCliente.pedido_cliente_id == pedido_id).delete()
    db.delete(pedido)
    db.commit()
    return {"ok": True}


class LineaPedidoPortalIn(BaseModel):
    producto_id: int
    cantidad: float


class LineasPedidoPortalUpdate(BaseModel):
    lineas: list[LineaPedidoPortalIn]


@router.put("/pedido-portal/{pedido_id}/lineas")
def update_lineas_pedido_portal(
    pedido_id: int,
    body: LineasPedidoPortalUpdate,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    """Replace a PENDING portal order's lines.

    The portal side had no line editor at all: a `PedidoCliente` could only
    change estado or be deleted whole, so a customer who mistyped a quantity
    meant either living with it or losing the order. (`PedidoClienteUpdate`
    exists in schemas.py but nothing has ever imported it.)

    **Refuses anything already `entregado`, and that is the whole safety
    story.** A delivered order has `MovimientoStock` rows against it, so
    changing its lines means revert + re-apply -- and CLAUDE.md documents, from
    a real incident on 2026-10-13, that re-applying a record dated before a
    later physical count inflates the shelf with no way back. Correcting a
    delivered order stays a script with a snapshot and a rollback
    (`scripts/corregir_bandas_olula.py` is the worked example). While the order
    is pending nothing has moved, so swapping the lines touches no ledger.

    Unlike the two neighbouring portal endpoints, which only ask for a login,
    this one is behind `entregas_b2b/edit` -- the same permission that guards
    editing a B2B delivery, which is the equivalent action.
    """
    from app.models import LineaPedidoCliente

    pedido = (
        db.query(PedidoCliente)
        .options(joinedload(PedidoCliente.lineas))
        .filter(PedidoCliente.id == pedido_id)
        .first()
    )
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if pedido.estado == "entregado":
        raise HTTPException(
            status_code=422,
            detail="No se puede editar un pedido ya entregado: habria que mover stock.",
        )
    if not body.lineas:
        raise HTTPException(status_code=422, detail="El pedido debe tener al menos un producto")

    # Price comes from the catalog, never from the client: this is an employee
    # correcting what the customer asked for, not a renegotiation. Lines that
    # survive the edit keep the snapshot they were sold at, so a catalog price
    # change since the order was placed cannot silently reprice them.
    snapshot_previo = {l.producto_id: l.precio_unitario_snapshot for l in pedido.lineas}

    nuevas = []
    for entrada in body.lineas:
        cat = db.get(ProductoCatalogo, entrada.producto_id)
        if not cat:
            raise HTTPException(
                status_code=422, detail=f"Producto {entrada.producto_id} no encontrado",
            )
        precio = snapshot_previo.get(entrada.producto_id)
        if precio is None:
            precio = cat.precio or 0
        nuevas.append((entrada.producto_id, entrada.cantidad, precio))

    for vieja in list(pedido.lineas):
        db.delete(vieja)
    db.flush()

    subtotal_productos = 0.0
    for producto_id, cantidad, precio in nuevas:
        subtotal = round(cantidad * precio, 2)
        subtotal_productos += subtotal
        db.add(LineaPedidoCliente(
            pedido_cliente_id=pedido.id,
            producto_id=producto_id,
            cantidad=cantidad,
            precio_unitario_snapshot=precio,
            subtotal=subtotal,
        ))

    # `subtotal` and `total` are stored columns -- nothing recomputes them, so
    # skipping this leaves the order showing the old amount forever.
    #
    # `recargo_monto` is deliberately kept as stored, NOT recomputed. The
    # express surcharge is evaluated once against the gap between "today" and
    # the delivery date at the moment the customer ordered (services/
    # pedido_express.py). Re-deriving it now would charge, or refund, a
    # surcharge based on today's date -- a correction typed inside the 48h
    # window would invent one that the customer never agreed to.
    pedido.total = round(round(subtotal_productos, 2) + pedido.recargo_monto, 2)

    db.commit()
    db.refresh(pedido, ["lineas"])
    return {"id": pedido.id, "total": pedido.total, "lineas": len(pedido.lineas)}


# NOTE: /volumen must be declared before /{entrega_id} so FastAPI matches the
# literal segment first.
@router.get("/volumen")
def volumen_entregas(
    fecha_desde: Optional[date] = Query(None),
    fecha_hasta: Optional[date] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregate delivery volumes by product and client."""
    q = (
        db.query(
            ClienteB2B.nombre.label("cliente_nombre"),
            ProductoCatalogo.nombre.label("producto_nombre"),
            func.sum(LineaEntregaB2B.cantidad).label("total_cantidad"),
            func.sum(
                LineaEntregaB2B.cantidad * LineaEntregaB2B.precio_unitario
            ).label("total_valor"),
        )
        .join(EntregaB2B, EntregaB2B.id == LineaEntregaB2B.entrega_id)
        .join(ClienteB2B, ClienteB2B.id == EntregaB2B.cliente_b2b_id)
        .join(ProductoCatalogo, ProductoCatalogo.id == LineaEntregaB2B.producto_id)
    )
    if fecha_desde:
        q = q.filter(EntregaB2B.fecha_entrega >= fecha_desde)
    if fecha_hasta:
        q = q.filter(EntregaB2B.fecha_entrega <= fecha_hasta)
    rows = (
        q.group_by(ClienteB2B.id, ProductoCatalogo.id)
        .order_by(ClienteB2B.nombre, ProductoCatalogo.nombre)
        .all()
    )
    return [
        {
            "cliente_nombre": r.cliente_nombre,
            "producto_nombre": r.producto_nombre,
            "total_cantidad": r.total_cantidad,
            "total_valor": round(r.total_valor or 0, 2),
        }
        for r in rows
    ]


@router.get("", response_model=list[EntregaB2BOut])
def list_entregas_b2b(
    fecha: Optional[date] = Query(None),
    cliente_b2b_id: Optional[int] = Query(None),
    estado: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(EntregaB2B).options(joinedload(EntregaB2B.lineas))
    if fecha:
        q = q.filter(EntregaB2B.fecha_entrega == fecha)
    if cliente_b2b_id:
        q = q.filter(EntregaB2B.cliente_b2b_id == cliente_b2b_id)
    if estado:
        q = q.filter(EntregaB2B.estado == estado)
    entregas = q.order_by(EntregaB2B.fecha_entrega.desc()).all()
    return [_entrega_out(e) for e in entregas]


@router.post("", response_model=EntregaB2BOut, status_code=201)
def create_entrega_b2b(
    data: EntregaB2BCreate,
    user: User = require_permission("entregas_b2b", "create"),
    db: Session = Depends(get_db),
):
    # Una entrega sin lineas no es una entrega. El portal ya lo exigia al crear
    # un pedido y aca no, asi que por API se podia guardar una fila vacia:
    # contaba como pedido en la ficha del cliente, aportaba 0 al facturado y
    # diluia el ticket promedio. El formulario de /entregas nunca la manda
    # (corta en `validLineas.length === 0`), asi que esto no cambia ningun
    # flujo real, solo cierra la puerta.
    if not data.lineas:
        raise HTTPException(
            status_code=422, detail="La entrega debe tener al menos un producto",
        )

    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == data.cliente_b2b_id).first()
    cliente_nombre = cliente.nombre if cliente else ""
    entrega = EntregaB2B(
        cliente_b2b_id=data.cliente_b2b_id,
        fecha_entrega=data.fecha_entrega,
        estado=data.estado,
        notas=data.notas,
    )
    db.add(entrega)
    db.flush()
    ref = f"entrega_b2b:{entrega.id}:{cliente_nombre}"
    creadas = []
    for l in data.lineas:
        linea = LineaEntregaB2B(
            entrega_id=entrega.id,
            producto_id=l.producto_id,
            cantidad=l.cantidad,
            precio_unitario=l.precio_unitario,
        )
        db.add(linea)
        creadas.append(linea)
        if data.estado == "entregado":
            mov = deducir_congelado_por_catalogo(
                db, l.producto_id, l.cantidad,
                ref, "entrega_b2b", user.id,
                fecha=data.fecha_entrega,
            )
            if mov is None:
                cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == l.producto_id).first()
                raise HTTPException(
                    status_code=422,
                    detail=f"No se pudo resolver el stock congelado para '{cat.nombre if cat else l.producto_id}'",
                )
    # This endpoint deducts stock inline instead of going through
    # _aplicar_entrega, so it has to freeze the costs itself -- an entrega
    # created already "entregado" (which the API supports and
    # test_reversion_stock.py exercises) would otherwise never get a snapshot.
    if data.estado == "entregado":
        _snapshot_costos(db, creadas, data.fecha_entrega)
    db.commit()
    db.refresh(entrega, ["lineas"])
    return _entrega_out(entrega)


@router.get("/{entrega_id}", response_model=EntregaB2BOut)
def get_entrega_b2b(
    entrega_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    entrega = (
        db.query(EntregaB2B)
        .options(joinedload(EntregaB2B.lineas))
        .filter(EntregaB2B.id == entrega_id)
        .first()
    )
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega B2B no encontrada")
    return _entrega_out(entrega)


@router.put("/{entrega_id}", response_model=EntregaB2BOut)
def update_entrega_b2b(
    entrega_id: int,
    data: EntregaB2BUpdate,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    entrega = (
        db.query(EntregaB2B)
        .options(joinedload(EntregaB2B.lineas))
        .filter(EntregaB2B.id == entrega_id)
        .first()
    )
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega B2B no encontrada")

    updates = data.model_dump(exclude_unset=True)
    lineas_data = updates.pop("lineas", None)

    # Mismo motivo que al crear: mandar `lineas: []` borraba las que habia y
    # dejaba la entrega vacia. Ojo con la distincion -- `None` es "no toques
    # las lineas" (p.ej. un PUT que solo cambia la fecha) y hay que dejarlo
    # pasar; la lista vacia es "quitalas todas", que es lo que se rechaza.
    if lineas_data is not None and not lineas_data:
        raise HTTPException(
            status_code=422, detail="La entrega debe tener al menos un producto",
        )

    # Editing the lines or the date of a delivered order invalidates what it took
    # out of stock, so undo it and re-apply from the new values.
    era_entregado = entrega.estado == "entregado"
    recalcular = era_entregado and (lineas_data is not None or "fecha_entrega" in updates)
    if recalcular:
        _revertir_entrega(db, entrega, user.id)

    for key, val in updates.items():
        setattr(entrega, key, val)

    if recalcular and lineas_data is None:
        # Only the date moved, so the lines survive -- and _snapshot_costos
        # refuses to overwrite an existing snapshot. Clearing it here is what
        # lets the cost re-freeze at the CORRECTED date: the old one was taken
        # against the wrong day's ingredient prices. (Harina Integral moved
        # +92%, so this is not a rounding difference.)
        for l in entrega.lineas:
            l.costo_unitario_snapshot = None

    if lineas_data is not None:
        for old_line in list(entrega.lineas):
            db.delete(old_line)
        db.flush()
        for l in lineas_data:
            linea = LineaEntregaB2B(
                entrega_id=entrega.id,
                producto_id=l["producto_id"],
                cantidad=l["cantidad"],
                precio_unitario=l.get("precio_unitario", 0),
            )
            db.add(linea)
        db.flush()
        db.refresh(entrega, ["lineas"])

    if recalcular:
        _aplicar_entrega(db, entrega, user.id)

    db.commit()
    db.refresh(entrega, ["lineas"])
    return _entrega_out(entrega)


def _ref_entrega(db: Session, entrega: EntregaB2B) -> str:
    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == entrega.cliente_b2b_id).first()
    return f"entrega_b2b:{entrega.id}:{cliente.nombre if cliente else ''}"


def _revertir_entrega(db: Session, entrega: EntregaB2B, user_id: int) -> int:
    """Give back the stock this delivery took out.

    Looks the reference up by prefix rather than rebuilding it: the tag embeds the
    client name at delivery time, so a client renamed since then would make a
    recomputed tag miss its own movements.
    """
    stored = (
        db.query(MovimientoStock.referencia_origen)
        .filter(MovimientoStock.referencia_origen.like(f"entrega_b2b:{entrega.id}:%"))
        .distinct()
        .all()
    )
    total = 0
    for (ref,) in stored:
        if ref.endswith(":rev"):
            continue
        total += revertir_consumos(db, ref, user_id, fecha=entrega.fecha_entrega)
    return total


def _snapshot_costos(db: Session, lineas, fecha: date) -> None:
    """Freeze the cost of goods on each sale line, once.

    Mirrors what `precio_unitario_snapshot` already does for revenue on the
    portal side: without this, a closed month's margin drifts every time an
    ingredient price changes. Called from both channels' _aplicar_*.

    Only writes a line that has no snapshot yet, so toggling an entrega out of
    and back into "entregado" cannot re-stamp a past month at today's cost.

    Stores NULL, never a number it cannot stand behind. Freezing a wrong cost
    is worse than freezing none: it would be permanent. Skipped when the recipe
    tree is incomplete -- Cinnamon Roll's bastón has no lines two levels down,
    so its cost computes to 33.91 against a 1.000 price (96.6% margin) instead
    of the ~67% every properly costed product shows. The monthly endpoint
    counts these as gaps instead of hiding them.
    """
    for l in lineas:
        if l.costo_unitario_snapshot is not None:
            continue
        cat = db.get(ProductoCatalogo, l.producto_id)
        if not cat or not cat.receta_id:
            continue
        receta = db.get(Receta, cat.receta_id)
        if not receta or receta_incompleta(receta, db):
            continue
        _, por_porcion = costo_receta(receta, db, fecha=fecha)
        if por_porcion and por_porcion > 0:
            l.costo_unitario_snapshot = por_porcion


def _aplicar_entrega(db: Session, entrega: EntregaB2B, user_id: int) -> None:
    ref = _ref_entrega(db, entrega)
    _snapshot_costos(db, entrega.lineas, entrega.fecha_entrega)
    for l in entrega.lineas:
        mov = deducir_congelado_por_catalogo(
            db, l.producto_id, l.cantidad, ref, "entrega_b2b", user_id,
            fecha=entrega.fecha_entrega,
        )
        if mov is None:
            cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == l.producto_id).first()
            raise HTTPException(
                status_code=422,
                detail=f"No se pudo resolver el stock congelado para '{cat.nombre if cat else l.producto_id}'",
            )


@router.put("/{entrega_id}/estado")
def update_estado_entrega_b2b(
    entrega_id: int,
    body: EstadoUpdate,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    entrega = (
        db.query(EntregaB2B)
        .options(joinedload(EntregaB2B.lineas))
        .filter(EntregaB2B.id == entrega_id)
        .first()
    )
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega B2B no encontrada")
    was_entregado = entrega.estado == "entregado"
    entrega.estado = body.estado
    if body.estado == "entregado" and not was_entregado:
        _aplicar_entrega(db, entrega, user.id)
    elif was_entregado and body.estado != "entregado":
        # Moved back out of "entregado" — the goods did not leave after all.
        _revertir_entrega(db, entrega, user.id)
    db.commit()
    db.refresh(entrega)
    return {"id": entrega.id, "estado": entrega.estado}


@router.delete("/{entrega_id}")
def delete_entrega_b2b(
    entrega_id: int,
    user: User = require_permission("entregas_b2b", "delete"),
    db: Session = Depends(get_db),
):
    entrega = db.query(EntregaB2B).filter(EntregaB2B.id == entrega_id).first()
    if not entrega:
        raise HTTPException(status_code=404, detail="Entrega B2B no encontrada")

    revertidos = _revertir_entrega(db, entrega, user.id)

    db.delete(entrega)
    db.commit()
    return {"ok": True, "movimientos_revertidos": revertidos}


@router.post("/corregir-recetas-faltantes")
def corregir_recetas_faltantes(
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    """One-off fix for terminados/catalogo missing a receta_id link.

    Barra Blanca Cocinado (id=18), Barra Negra Cocinado (id=19) and the
    catalog entry "Sacramento" (id=10) had no receta_id set, so
    deducir_congelado_por_catalogo() could never resolve them -- before
    2026-08-20's fix (58b8ca0) that failed silently, so entregas #27
    (Sacramento, 15/08) and #30 (Barra Negra, 19/08) were marked
    "entregado" with that line's stock never deducted. This links the
    recetas and backfills exactly those two missing deductions via the
    real deducir_congelado_por_catalogo() path, dated to each entrega's
    own fecha_entrega. Idempotent: skips any link/deduction already applied.
    "Pan lomo" (entrega #27, same bug) is deliberately left alone -- no
    receta exists for it at all, nothing to link to yet.
    """
    resultado = {"links": [], "backfill": []}

    barra_blanca = db.query(ProductoCongelado).filter(ProductoCongelado.id == 18).first()
    if barra_blanca and barra_blanca.receta_id is None:
        barra_blanca.receta_id = 8
        resultado["links"].append("Barra Blanca Cocinado -> receta 8")

    barra_negra = db.query(ProductoCongelado).filter(ProductoCongelado.id == 19).first()
    if barra_negra and barra_negra.receta_id is None:
        barra_negra.receta_id = 9
        resultado["links"].append("Barra Negra Cocinado -> receta 9")

    sacramento_cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == 10).first()
    if sacramento_cat and sacramento_cat.receta_id is None:
        sacramento_cat.receta_id = 24
        resultado["links"].append("Catalogo Sacramento -> receta 24")

    db.flush()

    backfills = [
        ("entrega_b2b:30:Olula", 19, 19, 12.0, date(2026, 8, 19)),
        ("entrega_b2b:27:Olula", 10, 10, 10.0, date(2026, 8, 15)),
    ]
    for ref, producto_congelado_id, producto_catalogo_id, cantidad, fecha in backfills:
        ya_existe = (
            db.query(MovimientoStock)
            .filter(
                MovimientoStock.referencia_origen == ref,
                MovimientoStock.tipo_stock == "congelado",
                MovimientoStock.referencia_producto_id == producto_congelado_id,
            )
            .first()
        )
        if ya_existe:
            continue
        mov = deducir_congelado_por_catalogo(
            db, producto_catalogo_id, cantidad, ref, "entrega_b2b", user.id, fecha=fecha,
        )
        if mov is None:
            raise HTTPException(
                status_code=422,
                detail=f"No se pudo resolver el stock congelado para catalogo #{producto_catalogo_id} (ref {ref})",
            )
        resultado["backfill"].append({"referencia": ref, "movimiento_id": mov.id, "cantidad": mov.cantidad})

    db.commit()
    return resultado

@clientes_router.post("/{cliente_id}/aprobar")
def aprobar_cliente_b2b(
    cliente_id: int,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    """Le abre el portal a un cliente que se registro solo.

    Exige que haya verificado su correo primero. Aprobar a alguien con un
    correo que no existe le da acceso a una cuenta que no va a poder
    recuperar nunca si pierde la contrasena, y a la que no le podemos avisar
    de nada.
    """
    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    if not cliente.email_verificado_at:
        raise HTTPException(
            status_code=409,
            detail="Todavia no confirmo su correo. Esperá a que lo haga o reenviale el enlace.",
        )
    if cliente.aprobado_at:
        return {"aprobado": True, "avisado": False}

    cliente.aprobado_at = datetime.now(timezone.utc).replace(tzinfo=None)
    avisado = enviar_email(
        cliente.email,
        "Tu cuenta de BROT ya esta activa",
        f"""Hola {cliente.nombre},

Ya revisamos tu alta y tu cuenta esta activa. Podes entrar y hacer tu pedido:

{app_url()}/cliente

Los pedidos se entregan {describir(dias_de(cliente.id))}.

BROT La Panaderia
""",
    ) if cliente.email else False
    db.commit()
    return {"aprobado": True, "avisado": avisado}


@clientes_router.post("/{cliente_id}/rechazar")
def rechazar_cliente_b2b(
    cliente_id: int,
    user: User = require_permission("entregas_b2b", "edit"),
    db: Session = Depends(get_db),
):
    """Desactiva un alta que no se acepta.

    No borra la fila: si mañana resulta que si era un cliente de verdad,
    reactivarlo es un clic, y borrarlo dejaria el correo libre para que un
    tercero se registre con el. Tampoco le manda ningun aviso -- decirle
    "te rechazamos" por un correo automatico es peor que no decir nada;
    si hay algo que explicar, lo explica una persona.
    """
    cliente = db.query(ClienteB2B).filter(ClienteB2B.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente B2B no encontrado")
    cliente.is_active = False
    db.commit()
    return {"ok": True}
