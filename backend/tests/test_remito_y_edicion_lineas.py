"""Remito imprimible y edicion de lineas de un pedido pendiente.

Lo que estos tests fijan, y por que cada cosa importa:

- El remito NO lleva importes. Es una decision de producto (Felipe,
  2026-12-05): el papel viaja con la mercaderia y vuelve firmado, el cliente
  controla lo que le llega y la plata va por otro lado. Sin un test, "completar"
  el payload con precios parece una mejora.
- El numero del remito sale de la lista unica de `Comprobante`, no del id del
  registro. `EntregaB2B` y `PedidoCliente` tienen secuencias de id
  independientes que se solapan, asi que derivarlo del id pondria a dos
  papeles firmados distintos en el mismo "Nº 0042".
- Editar un pedido del portal conserva el recargo express y el precio con el
  que el cliente compro, y rehace los dos importes guardados.
- Un pedido ya entregado no se edita por esta via: tiene movimientos de stock
  contra el (ver el incidente del 13/10/2026 en CLAUDE.md).
"""

from datetime import date, timedelta

from app.main import app
from app.routers.entregas_b2b import clientes_router, router as entregas_router

app.include_router(clientes_router)
app.include_router(entregas_router)

from app.auth import hash_pin  # noqa: E402
from app.models import (  # noqa: E402
    ClienteB2B,
    EntregaB2B,
    LineaEntregaB2B,
    LineaPedidoCliente,
    PedidoCliente,
    Permission,
    ProductoCatalogo,
    User,
)

MANANA = date.today() + timedelta(days=1)


def _login(client, db, *, role="admin", name="Admin"):
    db.add(User(name=name, pin_hash=hash_pin("0000"), role=role))
    db.commit()
    return client.post("/api/auth/login", json={"name": name, "pin": "0000"}).json()["token"]


def _catalogo(db, *pares):
    productos = []
    for i, (nombre, precio) in enumerate(pares):
        p = ProductoCatalogo(nombre=nombre, precio=precio, categoria="Panes", posicion=i)
        db.add(p)
        productos.append(p)
    db.commit()
    return productos


def _cliente(db, nombre="Creme"):
    c = ClienteB2B(nombre=nombre, is_active=True)
    db.add(c)
    db.commit()
    return c


def _entrega_b2b(db, cliente, productos, estado="pendiente"):
    e = EntregaB2B(
        cliente_b2b_id=cliente.id, fecha_entrega=MANANA, estado=estado, notas=None,
    )
    db.add(e)
    db.flush()
    for p in productos:
        db.add(LineaEntregaB2B(
            entrega_id=e.id, producto_id=p.id, cantidad=2, precio_unitario=p.precio,
        ))
    db.commit()
    return e


def _pedido_portal(db, cliente, productos, *, estado="pendiente", recargo_monto=0.0,
                   recargo_pct=0.0, cantidad=2):
    subtotal = sum(round(cantidad * p.precio, 2) for p in productos)
    pedido = PedidoCliente(
        cliente_id=cliente.id,
        fecha_entrega=MANANA,
        estado=estado,
        total=round(subtotal + recargo_monto, 2),
        recargo_pct=recargo_pct,
        recargo_monto=recargo_monto,
    )
    db.add(pedido)
    db.flush()
    for p in productos:
        db.add(LineaPedidoCliente(
            pedido_cliente_id=pedido.id,
            producto_id=p.id,
            cantidad=cantidad,
            precio_unitario_snapshot=p.precio,
            subtotal=round(cantidad * p.precio, 2),
        ))
    db.commit()
    return pedido


# ─── Remito ──────────────────────────────────────────────────────────────────


def test_remito_no_expone_ningun_importe(client, db):
    """Si alguien le agrega precios al remito, este test se entera."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0), ("Croissant", 1550.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    res = client.get(
        f"/api/entregas-b2b/remito/b2b/{entrega.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()

    assert set(data["lineas"][0]) == {"producto_nombre", "cantidad"}
    plano = str(data).lower()
    for palabra in ("precio", "total_ars", "importe", "subtotal"):
        assert palabra not in plano
    # total_unidades si: es el recuento de bultos, no plata.
    assert data["total_unidades"] == 4


def test_remito_numero_distingue_los_dos_canales(client, db):
    """Dos registros con el MISMO id dan numeros de remito distintos.

    Este es el caso que obligaba a la letra de canal y el que obliga ahora a
    la tabla: los ids se solapan de verdad (16 pares en produccion al medirlo
    el 2026-12-06), asi que un numero derivado del id duplicaria el papel.
    """
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0))
    cliente = _cliente(db)
    entrega = _entrega_b2b(db, cliente, productos)
    pedido = _pedido_portal(db, cliente, productos)
    assert entrega.id == pedido.id, "el test necesita ids solapados para valer"

    cab = {"Authorization": f"Bearer {token}"}
    b2b = client.get(f"/api/entregas-b2b/remito/b2b/{entrega.id}", headers=cab).json()
    portal = client.get(f"/api/entregas-b2b/remito/portal/{pedido.id}", headers=cab).json()

    # Reparte por orden de impresion, no por id: el primero que se pide es el
    # 0001 aunque los dos registros se llamen igual por dentro.
    assert b2b["numero"] == "0001R"
    assert portal["numero"] == "0002R"
    assert b2b["numero"] != portal["numero"]


def test_el_numero_no_se_mueve_al_reimprimir(client, db):
    """Un registro gasta UN numero, lo pidan una vez o tres.

    Es lo que hace que el papel que el cliente firmo se pueda volver a
    encontrar. Si cada impresion sacara numero nuevo, el duplicado que vuelve
    firmado dejaria de coincidir con nada.
    """
    token = _login(client, db)
    cab = {"Authorization": f"Bearer {token}"}
    productos = _catalogo(db, ("Medialunas", 1110.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    url = f"/api/entregas-b2b/remito/b2b/{entrega.id}"
    numeros = {client.get(url, headers=cab).json()["numero"] for _ in range(3)}
    assert numeros == {"0001R"}


def test_un_pedido_borrado_no_devuelve_su_numero_a_la_lista(client, db):
    """Un numero entregado no se reutiliza nunca.

    La fila de `Comprobante` no tiene FK al registro justamente para esto: si
    se borra el pedido, el hueco en la lista queda y el siguiente papel sigue
    adelante. Reutilizarlo pondria dos documentos distintos en el mismo
    numero, uno de ellos ya impreso.

    Las dos entregas se crean ANTES de borrar nada: SQLite reaprovecha el
    rowid mas alto en cuanto se borra la ultima fila, asi que creando la
    segunda despues heredaria el id -- y con el id, el numero -- de la que
    acaba de borrarse. Postgres no reutiliza los de una secuencia, o sea que
    seria un artefacto del motor de los tests enmascarando lo que se mide.
    """
    token = _login(client, db)
    cab = {"Authorization": f"Bearer {token}"}
    productos = _catalogo(db, ("Medialunas", 1110.0))
    cliente = _cliente(db)
    primera = _entrega_b2b(db, cliente, productos)
    segunda = _entrega_b2b(db, cliente, productos)
    assert primera.id != segunda.id

    assert client.get(
        f"/api/entregas-b2b/remito/b2b/{primera.id}", headers=cab
    ).json()["numero"] == "0001R"

    assert client.delete(f"/api/entregas-b2b/{primera.id}", headers=cab).status_code == 200

    assert client.get(
        f"/api/entregas-b2b/remito/b2b/{segunda.id}", headers=cab
    ).json()["numero"] == "0002R"


def test_remito_de_un_tipo_inventado_da_404(client, db):
    token = _login(client, db)
    res = client.get(
        "/api/entregas-b2b/remito/inventado/1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404


def test_todas_trae_producto_id_para_el_editor(client, db):
    """Sin `producto_id` el editor tendria que emparejar por nombre, y los
    nombres del catalogo no son clave unica."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0))
    cliente = _cliente(db)
    _entrega_b2b(db, cliente, productos)
    _pedido_portal(db, cliente, productos)

    res = client.get("/api/entregas-b2b/todas", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    filas = res.json()
    assert len(filas) == 2
    for fila in filas:
        assert fila["cliente_id"] == cliente.id
        assert fila["lineas"][0]["producto_id"] == productos[0].id


# ─── Edicion de lineas de un pedido del portal ───────────────────────────────


def test_editar_lineas_portal_rehace_los_importes_y_conserva_el_recargo(client, db):
    """`subtotal` y `total` son columnas guardadas: nada las recalcula solo.

    Y el recargo express se CONSERVA tal cual. Se evaluo una vez contra la
    distancia entre el dia del pedido y el de entrega; volver a calcularlo hoy
    le cobraria (o le devolveria) al cliente un recargo que nunca acordo.
    """
    token = _login(client, db)
    medialunas, croissant = _catalogo(db, ("Medialunas", 100.0), ("Croissant", 200.0))
    pedido = _pedido_portal(
        db, _cliente(db), [medialunas, croissant], recargo_monto=30.0, recargo_pct=5.0,
    )
    assert pedido.total == 630.0  # (2*100 + 2*200) + 30

    res = client.put(
        f"/api/entregas-b2b/pedido-portal/{pedido.id}/lineas",
        json={"lineas": [
            {"producto_id": medialunas.id, "cantidad": 5},
            {"producto_id": croissant.id, "cantidad": 1},
        ]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text

    db.refresh(pedido)
    assert pedido.recargo_monto == 30.0
    assert pedido.recargo_pct == 5.0
    assert pedido.total == 730.0  # (5*100 + 1*200) + 30
    por_producto = {l.producto_id: l for l in pedido.lineas}
    assert por_producto[medialunas.id].cantidad == 5
    assert por_producto[medialunas.id].subtotal == 500.0
    assert por_producto[croissant.id].subtotal == 200.0


def test_editar_lineas_portal_conserva_el_precio_con_el_que_se_compro(client, db):
    """Una linea que sobrevive a la edicion mantiene SU snapshot.

    El precio de catalogo puede haber subido entre que el cliente pidio y que
    el obrador corrige una cantidad; cobrarle el nuevo seria repreciarle el
    pedido por la espalda. Un producto que ANTES no estaba si entra al precio
    de catalogo, porque no tiene un precio pactado.
    """
    token = _login(client, db)
    medialunas, croissant = _catalogo(db, ("Medialunas", 100.0), ("Croissant", 200.0))
    pedido = _pedido_portal(db, _cliente(db), [medialunas])

    medialunas.precio = 999.0  # subida de precio posterior al pedido
    db.commit()

    res = client.put(
        f"/api/entregas-b2b/pedido-portal/{pedido.id}/lineas",
        json={"lineas": [
            {"producto_id": medialunas.id, "cantidad": 3},
            {"producto_id": croissant.id, "cantidad": 1},
        ]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text

    db.refresh(pedido)
    por_producto = {l.producto_id: l for l in pedido.lineas}
    assert por_producto[medialunas.id].precio_unitario_snapshot == 100.0
    assert por_producto[croissant.id].precio_unitario_snapshot == 200.0
    assert pedido.total == 500.0  # 3*100 + 1*200


def test_no_se_pueden_editar_las_lineas_de_un_pedido_entregado(client, db):
    """Un entregado tiene movimientos de stock contra el. Rehacerlos es el
    incidente del 13/10/2026; se corrige con un script, no desde la pantalla."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 100.0))
    pedido = _pedido_portal(db, _cliente(db), productos, estado="entregado")

    res = client.put(
        f"/api/entregas-b2b/pedido-portal/{pedido.id}/lineas",
        json={"lineas": [{"producto_id": productos[0].id, "cantidad": 9}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422
    db.refresh(pedido)
    assert pedido.lineas[0].cantidad == 2


def test_editar_lineas_portal_rechaza_dejar_el_pedido_vacio(client, db):
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 100.0))
    pedido = _pedido_portal(db, _cliente(db), productos)

    res = client.put(
        f"/api/entregas-b2b/pedido-portal/{pedido.id}/lineas",
        json={"lineas": []},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 422
    db.refresh(pedido)
    assert len(pedido.lineas) == 1


def test_editar_lineas_portal_exige_permiso_de_edicion(client, db):
    """Los otros dos endpoints de pedido-portal solo piden estar logueado.

    Este no: editar lo que lleva un pedido es la misma accion que editar una
    entrega B2B, y aquella esta detras de entregas_b2b/edit.
    """
    db.add(Permission(role="staff", module="entregas_b2b", action="edit", allowed=False))
    token = _login(client, db, role="staff", name="Repartidor")
    productos = _catalogo(db, ("Medialunas", 100.0))
    pedido = _pedido_portal(db, _cliente(db), productos)

    res = client.put(
        f"/api/entregas-b2b/pedido-portal/{pedido.id}/lineas",
        json={"lineas": [{"producto_id": productos[0].id, "cantidad": 9}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403
    db.refresh(pedido)
    assert pedido.lineas[0].cantidad == 2
