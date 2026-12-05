from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth_cliente import get_cliente_aprobado, get_current_cliente
from app.database import get_db
from app.models import ClienteB2B, LineaPedidoRecurrente, PedidoRecurrente
from app.schemas import LineaPedidoRecurrenteIn, PedidoRecurrenteOut
from app.services.dias_entrega import describir, desde_nombre, dias_de, slug

router = APIRouter(prefix="/api/cliente/recurrentes", tags=["recurrentes"])


class _RecurrenteRequest(BaseModel):
    dia_entrega: str
    fecha_inicio: Optional[date] = None
    notas: Optional[str] = None
    lineas: list[LineaPedidoRecurrenteIn] = []


class _RecurrenteUpdate(BaseModel):
    dia_entrega: Optional[str] = None
    notas: Optional[str] = None
    lineas: Optional[list[LineaPedidoRecurrenteIn]] = None


def _validar_dia(nombre: str, cliente_id: int) -> str:
    """Comprueba que el dia pedido sea uno en los que ese cliente recibe.

    Antes esto no se validaba en absoluto: el endpoint aceptaba cualquier
    string, y solo se sostenia porque el desplegable del portal ofrecia dos
    opciones. Es la misma forma del fallo que CLAUDE.md anota en
    `EstadoPedidoBadge` -- la pantalla ofrecia estados que el backend no
    conocia -- y ahora que los dias dependen del cliente la lista deja de ser
    fija, asi que el servidor tiene que ser el que mande.
    """
    dia = desde_nombre(nombre)
    permitidos = dias_de(cliente_id)
    if dia is None or dia not in permitidos:
        raise HTTPException(
            status_code=422,
            detail=f"El día de entrega debe ser uno de reparto: {describir(permitidos)}",
        )
    # Se guarda normalizado, no como lo mando el cliente: la columna ya tiene
    # filas en minuscula y sin tildes, y dejar entrar "Miércoles" ademas de
    # "miercoles" obliga a normalizar en cada lectura (la pantalla agrupa las
    # plantillas por este valor).
    return slug(dia)


def _build_out(rec: PedidoRecurrente) -> PedidoRecurrenteOut:
    return PedidoRecurrenteOut(
        id=rec.id,
        cliente_id=rec.cliente_id,
        dia_entrega=rec.dia_entrega,
        activo=rec.activo,
        fecha_inicio=rec.fecha_inicio,
        notas=rec.notas,
        lineas=[
            {
                "id": l.id,
                "pedido_recurrente_id": l.pedido_recurrente_id,
                "producto_id": l.producto_id,
                "cantidad_default": l.cantidad_default,
            }
            for l in rec.lineas
        ],
    )


@router.post("", response_model=PedidoRecurrenteOut, status_code=201)
def create_recurrente(
    data: _RecurrenteRequest,
    cliente: ClienteB2B = Depends(get_cliente_aprobado),
    db: Session = Depends(get_db),
):
    rec = PedidoRecurrente(
        cliente_id=cliente.id,
        dia_entrega=_validar_dia(data.dia_entrega, cliente.id),
        activo=True,
        fecha_inicio=data.fecha_inicio or date.today(),
        notas=data.notas,
    )
    db.add(rec)
    db.flush()

    for linea in data.lineas:
        db.add(
            LineaPedidoRecurrente(
                pedido_recurrente_id=rec.id,
                producto_id=linea.producto_id,
                cantidad_default=linea.cantidad_default,
            )
        )

    db.commit()
    db.refresh(rec)
    return _build_out(rec)


@router.get("", response_model=list[PedidoRecurrenteOut])
def list_recurrentes(
    cliente: ClienteB2B = Depends(get_cliente_aprobado),
    db: Session = Depends(get_db),
):
    recs = (
        db.query(PedidoRecurrente)
        .filter(PedidoRecurrente.cliente_id == cliente.id)
        .all()
    )
    return [_build_out(r) for r in recs]


@router.put("/{rec_id}", response_model=PedidoRecurrenteOut)
def update_recurrente(
    rec_id: int,
    data: _RecurrenteUpdate,
    cliente: ClienteB2B = Depends(get_cliente_aprobado),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(PedidoRecurrente)
        .filter(PedidoRecurrente.id == rec_id, PedidoRecurrente.cliente_id == cliente.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Pedido recurrente no encontrado")

    if data.dia_entrega is not None:
        rec.dia_entrega = _validar_dia(data.dia_entrega, cliente.id)
    if data.notas is not None:
        rec.notas = data.notas

    if data.lineas is not None:
        # Replace all lines
        for linea in rec.lineas:
            db.delete(linea)
        db.flush()
        for linea in data.lineas:
            db.add(
                LineaPedidoRecurrente(
                    pedido_recurrente_id=rec.id,
                    producto_id=linea.producto_id,
                    cantidad_default=linea.cantidad_default,
                )
            )

    db.commit()
    db.refresh(rec)
    return _build_out(rec)


@router.delete("/{rec_id}")
def deactivate_recurrente(
    rec_id: int,
    cliente: ClienteB2B = Depends(get_cliente_aprobado),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(PedidoRecurrente)
        .filter(PedidoRecurrente.id == rec_id, PedidoRecurrente.cliente_id == cliente.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Pedido recurrente no encontrado")
    rec.activo = False
    db.commit()
    return {"ok": True, "activo": False}
