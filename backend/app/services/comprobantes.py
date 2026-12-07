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
mantener a mano y paso a ser una sola definicion.
"""

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import ClienteB2B, Comprobante, EntregaB2B, PedidoCliente, ProductoCatalogo

# Los dos canales de venta. Se llaman asi en la URL de los dos papeles.
TIPOS: tuple[str, ...] = ("b2b", "portal")

# La letra NO distingue el canal, distingue el PAPEL. Felipe la queria asi,
# detras del numero y no delante: "0001F y 0001R, asi siempre salen en pareja"
# -- ordenados por nombre de archivo, los dos papeles del mismo pedido quedan
# juntos, que es como los va a buscar.
SUFIJOS: dict[str, str] = {"remito": "R", "factura": "F"}

# Cuantas veces reintentar si otra impresion simultanea se lleva el numero que
# acabamos de calcular. Dos personas imprimiendo a la vez en una panaderia de
# un local es ya improbable; tres a la vez, con el reintento fallando las dos
# veces, no pasa.
INTENTOS = 5


def _fila(db: Session, tipo: str, registro_id: int) -> Comprobante | None:
    return (
        db.query(Comprobante)
        .filter(Comprobante.tipo == tipo, Comprobante.registro_id == registro_id)
        .first()
    )


def numero_base(db: Session, tipo: str, registro_id: int) -> int:
    """El numero de este registro en la lista unica, pidiendolo si no tiene.

    **Lo busca y, si no existe, lo crea.** Un registro gasta numero la primera
    vez que se imprime un papel suyo, y conserva ese mismo numero para
    siempre: reimprimir el remito, o sacar despues la factura, devuelve el que
    ya tenia. Eso es lo que hace que los dos papeles coincidan por
    construccion, que es lo que pidio Felipe.

    Un GET que escribe no es bonito, pero es exactamente lo que es: reservar
    el numero en el momento de emitir el papel. La alternativa -- darle numero
    a cada pedido al crearlo -- gasta numeros en los pedidos que nunca se
    imprimen y obliga a tocar las cuatro puertas que crean entregas y pedidos,
    incluidos los scripts.

    `max(numero) + 1` y no una secuencia de la base porque la suite corre
    sobre SQLite. La carrera que eso abre la cierra el indice unico de
    `numero`: si alguien se lleva el numero entre el SELECT y el INSERT, el
    INSERT rebota y se vuelve a intentar. El SAVEPOINT (`begin_nested`) esta
    para que ese rebote no deje la transaccion entera inservible.

    **OJO: el `commit()` expira los objetos de la sesion** (`expire_on_commit`
    viene en True). Todo lo que se haya cargado antes y se lea despues se
    recarga solo -- correcto, pero son consultas de mas y no se ve. Por eso
    los dos llamadores piden el numero ANTES de armar el resto del payload, y
    no en medio del dict. Si esta funcion se usa en un sitio nuevo, misma
    regla.
    """
    existente = _fila(db, tipo, registro_id)
    if existente:
        return existente.numero

    for _ in range(INTENTOS):
        siguiente = (db.query(func.max(Comprobante.numero)).scalar() or 0) + 1
        try:
            with db.begin_nested():
                db.add(
                    Comprobante(numero=siguiente, tipo=tipo, registro_id=registro_id)
                )
            db.commit()
            return siguiente
        except IntegrityError:
            # O alguien se llevo el numero, o alguien le dio uno a ESTE mismo
            # registro mientras tanto. En el segundo caso el suyo es tan bueno
            # como el nuestro y nos quedamos con el.
            otro = _fila(db, tipo, registro_id)
            if otro:
                return otro.numero

    raise HTTPException(
        status_code=503,
        detail="No se pudo reservar el numero del comprobante. Proba de nuevo.",
    )


def numero_comprobante(db: Session, tipo: str, registro_id: int, papel: str) -> str:
    """LA definicion del numero impreso. "0042R" / "0042F".

    El remito y la factura de un mismo registro llevan el MISMO numero a
    proposito: son el mismo hecho comercial en dos papeles distintos. Lo unico
    que los diferencia es la letra del final.

    Hasta el 2026-12-06 esto devolvia `B-0042` / `P-0042`, derivado del id del
    registro, y la letra era el CANAL. Hacia falta porque `EntregaB2B` y
    `PedidoCliente` tienen secuencias de id independientes que se solapan (16
    ids en las dos tablas, medido en produccion). Felipe pidio quitarla, asi
    que el numero ya no sale del id: sale de la tabla `Comprobante`, que es
    una sola lista para los dos canales. Ver ese modelo.
    """
    return f"{numero_base(db, tipo, registro_id):04d}{SUFIJOS[papel]}"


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
