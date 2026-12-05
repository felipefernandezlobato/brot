"""Lo que el remito y la factura comparten, que NO es la plata.

**Este modulo no conoce precios y no debe conocerlos.** Lo importa el remito, y
`test_remito_no_expone_ningun_importe` solo vale mientras el remito no tenga
ningun camino de codigo que sepa de dinero. La aritmetica vive en
`services/iva.py` y el payload de la factura en `services/factura.py`; ninguno
de los dos se importa desde aqui.

Lo que si comparten los dos papeles es a quien se le emite, que lleva dentro y
—sobre todo— **con que numero**. Hasta el 2026-12-05 el numero estaba escrito
inline dentro de `get_remito`; en cuanto aparecio la factura, "el numero de la
factura tiene que ser el del remito" (Felipe) dejo de ser una coincidencia que
mantener a mano y paso a ser una sola definicion. Si se copiara el f-string, el
dia que cambie el prefijo habria dos papeles del mismo pedido con numeracion
distinta, y uno de ellos ya estaria firmado.
"""

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models import ClienteB2B, EntregaB2B, PedidoCliente, ProductoCatalogo

# Los dos canales de venta. Se llaman asi en la URL de los dos papeles.
TIPOS: tuple[str, ...] = ("b2b", "portal")

# `EntregaB2B` y `PedidoCliente` tienen secuencias de id INDEPENDIENTES que se
# solapan: sin prefijo, dos comprobantes distintos podrian llamarse los dos
# "Nº 0042". Hay un test que crea el caso a proposito.
PREFIJOS: dict[str, str] = {"b2b": "B", "portal": "P"}


def numero_comprobante(tipo: str, registro_id: int) -> str:
    """LA definicion del numero. "B-0042".

    El remito y la factura de un mismo registro llevan el MISMO numero a
    proposito: son el mismo hecho comercial en dos papeles distintos.

    No es un numero fiscal. No hay tabla de comprobantes, ni punto de venta, ni
    correlatividad propia: se deriva del id del registro, asi que un pedido
    borrado deja su numero sin usar. Si algun dia esto tiene que ser una
    factura electronica de verdad, el cambio es que esta funcion lea de una
    tabla; nada mas deberia moverse.
    """
    return f"{PREFIJOS[tipo]}-{registro_id:04d}"


def cargar_registro(
    db: Session, tipo: str, registro_id: int
) -> tuple[EntregaB2B | PedidoCliente, ClienteB2B | None]:
    """El registro de cualquiera de los dos canales, con su cliente.

    Deliberadamente NO se construye sobre `GET /entregas-b2b/todas`: esa carga
    todas las entregas y todos los pedidos del portal que existen, con sus
    lineas, para imprimir una hoja.

    Lanza 404 con el tipo invalido y con el registro inexistente.
    """
    if tipo not in TIPOS:
        raise HTTPException(status_code=404, detail="Tipo de comprobante invalido")

    if tipo == "b2b":
        registro = (
            db.query(EntregaB2B)
            .options(joinedload(EntregaB2B.lineas))
            .filter(EntregaB2B.id == registro_id)
            .first()
        )
        if not registro:
            raise HTTPException(status_code=404, detail="Entrega no encontrada")
        return registro, db.get(ClienteB2B, registro.cliente_b2b_id)

    registro = (
        db.query(PedidoCliente)
        .options(joinedload(PedidoCliente.lineas), joinedload(PedidoCliente.cliente))
        .filter(PedidoCliente.id == registro_id)
        .first()
    )
    if not registro:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return registro, registro.cliente


def productos_de_lineas(db: Session, lineas) -> dict[int, ProductoCatalogo]:
    """Los productos que aparecen en estas lineas, en una sola consulta.

    Filtrado por los ids que de verdad se usan y no el catalogo entero: una
    hoja tiene cinco lineas y el catalogo 29 filas y subiendo.

    Devuelve el objeto completo porque los dos consumidores leen campos
    distintos (el remito solo `nombre`; la factura `nombre` y `iva_pct`) y
    repetir la consulta por cada uno no compraria nada.
    """
    ids = {l.producto_id for l in lineas}
    if not ids:
        return {}
    return {
        p.id: p
        for p in db.query(ProductoCatalogo).filter(ProductoCatalogo.id.in_(ids)).all()
    }
