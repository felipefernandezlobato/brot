"""La lista unica de numeros de comprobante.

Los tests que pasan por los endpoints (remito y factura) fijan lo que se ve:
que el numero empieza en 0001, que los dos papeles de un pedido lo comparten
y que reimprimir no lo mueve. Estos de aqui van directos al servicio porque
cubren lo que por HTTP no se puede provocar: la carrera entre dos impresiones
simultaneas.

**Por que hay carrera.** El numero se calcula con `max(numero) + 1` y no con
una secuencia de la base, porque la suite corre sobre SQLite y las secuencias
no son portables. Eso deja una ventana entre el SELECT y el INSERT. La ventana
no se cierra, se absorbe: el indice unico hace rebotar al segundo y
`numero_base` reintenta. Lo que estos tests fijan es que el rebote se absorbe
de verdad y no sale a la cara del usuario -- y, sobre todo, que **nunca** se
devuelve dos veces el mismo numero, que es el unico desenlace inaceptable
(dos papeles firmados llamandose igual, que es el fallo que toda esta tabla
viene a evitar).
"""

import pytest
from sqlalchemy import func

from app.models import Comprobante
from app.services import comprobantes as svc


def test_la_lista_es_una_sola_para_los_dos_canales(db):
    """Un b2b y un portal con el MISMO id sacan numeros distintos.

    Es el caso que hacia falta resolver: las dos tablas tienen secuencias de
    id independientes y se solapan (16 pares en produccion al medirlo el
    2026-12-06), asi que derivar el numero del id duplicaba el papel.
    """
    assert svc.numero_base(db, "b2b", 42) == 1
    assert svc.numero_base(db, "portal", 42) == 2


def test_el_mismo_registro_siempre_devuelve_su_numero(db):
    primero = svc.numero_base(db, "b2b", 7)
    svc.numero_base(db, "portal", 9)  # alguien mas imprime en el medio
    assert svc.numero_base(db, "b2b", 7) == primero


def test_el_remito_y_la_factura_solo_difieren_en_la_letra(db):
    remito = svc.numero_comprobante(db, "b2b", 3, "remito")
    factura = svc.numero_comprobante(db, "b2b", 3, "factura")
    assert (remito, factura) == ("0001R", "0001F")
    # La letra va DETRAS a proposito: ordenados por nombre de archivo, los dos
    # papeles del mismo pedido quedan pegados. Lo pidio asi Felipe.
    assert remito[:-1] == factura[:-1]
    # Y pedir la factura primero da el mismo par: el numero no depende de
    # cual de los dos papeles se imprima antes.
    otra = svc.numero_comprobante(db, "portal", 3, "factura")
    assert otra == "0002F"
    assert svc.numero_comprobante(db, "portal", 3, "remito") == "0002R"


# Que borrar un PEDIDO no libere su numero se prueba donde se puede borrar un
# pedido de verdad: `test_un_pedido_borrado_no_devuelve_su_numero_a_la_lista`,
# en tests/test_remito_y_edicion_lineas.py. Aqui no hay pedidos, solo numeros.


def test_dos_impresiones_a_la_vez_no_sacan_el_mismo_numero(db, monkeypatch):
    """La carrera: otra impresion se lleva el numero entre el SELECT y el INSERT.

    Se simula dejando el `max(numero)` rancio una sola vez. El primer INSERT
    choca contra el indice unico, y lo que se mide es que el reintento sale
    adelante con el SIGUIENTE numero en vez de reventar o repetir.
    """
    svc.numero_base(db, "b2b", 1)  # ocupa el 0001

    real = db.query
    rancio = {"pendiente": True}

    def query_con_max_rancio(*args, **kwargs):
        # Solo la consulta del maximo, y solo la primera vez.
        es_max = len(args) == 1 and str(args[0]) == str(func.max(Comprobante.numero))
        if es_max and rancio["pendiente"]:
            rancio["pendiente"] = False
            return real(func.min(Comprobante.numero) - 1)  # devuelve 0: rancio
        return real(*args, **kwargs)

    monkeypatch.setattr(db, "query", query_con_max_rancio)
    segundo = svc.numero_base(db, "b2b", 2)
    monkeypatch.undo()

    assert rancio["pendiente"] is False, "el test no llego a provocar la carrera"
    assert segundo == 2
    numeros = [c.numero for c in db.query(Comprobante).all()]
    assert sorted(numeros) == [1, 2]


def test_si_la_carrera_no_cede_nunca_se_avisa_en_vez_de_duplicar(db, monkeypatch):
    """Con el maximo rancio para siempre, prefiere fallar a repetir numero.

    Es el desenlace que hay que elegir bien: un 503 molesta y se reintenta a
    mano; dos papeles con el mismo numero no se arreglan despues.
    """
    svc.numero_base(db, "b2b", 1)

    real = db.query
    monkeypatch.setattr(
        db,
        "query",
        lambda *a, **k: (
            real(func.min(Comprobante.numero) - 1)
            if len(a) == 1 and str(a[0]) == str(func.max(Comprobante.numero))
            else real(*a, **k)
        ),
    )

    with pytest.raises(Exception) as exc:
        svc.numero_base(db, "b2b", 2)
    monkeypatch.undo()

    assert getattr(exc.value, "status_code", None) == 503
    assert db.query(Comprobante).count() == 1
