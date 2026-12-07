"""La factura imprimible: permisos, numero, y que las cuentas cierren.

La aritmetica pura se prueba en `test_iva.py`, sin base de datos. Aqui va lo
que solo se puede comprobar con las dos tablas reales delante: que el neto de
la factura sea EXACTAMENTE lo que el resto del sistema ya decia, que el numero
coincida con el del remito del mismo registro, y que el papel con plata no lo
pueda abrir cualquiera.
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
from app.services.importes import total_entrega  # noqa: E402
from app.services.iva import redondear  # noqa: E402

MANANA = date.today() + timedelta(days=1)


def _login(client, db, *, role="admin", name="Admin"):
    db.add(User(name=name, pin_hash=hash_pin("0000"), role=role))
    db.commit()
    return client.post("/api/auth/login", json={"name": name, "pin": "0000"}).json()["token"]


def _catalogo(db, *tripletas):
    """(nombre, precio NETO, iva_pct)."""
    productos = []
    for i, (nombre, precio, iva_pct) in enumerate(tripletas):
        p = ProductoCatalogo(
            nombre=nombre, precio=precio, categoria="Panes", posicion=i, iva_pct=iva_pct
        )
        db.add(p)
        productos.append(p)
    db.commit()
    return productos


def _cliente(db, nombre="Creme", **extra):
    c = ClienteB2B(nombre=nombre, is_active=True, **extra)
    db.add(c)
    db.commit()
    return c


def _entrega_b2b(db, cliente, productos, *, estado="entregado", cantidad=2):
    e = EntregaB2B(
        cliente_b2b_id=cliente.id, fecha_entrega=MANANA, estado=estado, notas=None,
    )
    db.add(e)
    db.flush()
    for p in productos:
        db.add(LineaEntregaB2B(
            entrega_id=e.id, producto_id=p.id, cantidad=cantidad,
            precio_unitario=p.precio,
        ))
    db.commit()
    return e


def _pedido_portal(db, cliente, productos, *, estado="entregado", recargo_monto=0.0,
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


def _get(client, token, url):
    return client.get(url, headers={"Authorization": f"Bearer {token}"})


# ─── Permisos ────────────────────────────────────────────────────────────────


def test_la_factura_es_solo_admin_y_el_remito_no(client, db):
    """La asimetria es deliberada: el remito lo necesita el que reparte, la
    factura expone la facturacion de un cliente. Si alguien "uniforma" los dos
    endpoints en seis meses, este test se entera.

    El staff va con TODOS los permisos de entregas_b2b concedidos, para probar
    que el porton es el ROL y no la tabla de permisos.
    """
    for accion in ("view", "create", "edit", "delete"):
        db.add(Permission(role="staff", module="entregas_b2b", action=accion, allowed=True))
    token = _login(client, db, role="staff", name="Repartidor")
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    assert _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").status_code == 403
    assert _get(client, token, f"/api/entregas-b2b/remito/b2b/{entrega.id}").status_code == 200


# ─── Numero ──────────────────────────────────────────────────────────────────


def test_el_numero_de_la_factura_es_el_del_remito(client, db):
    """Lo que pidio Felipe, y el motivo de que `numero_comprobante` exista."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    cliente = _cliente(db)
    entrega = _entrega_b2b(db, cliente, productos)
    pedido = _pedido_portal(db, cliente, productos)
    assert entrega.id == pedido.id, "el test necesita ids solapados para valer"

    # Los dos papeles de un registro comparten el numero y solo cambia la
    # letra del final: "0001F" y "0001R". Felipe la quiso detras y no delante
    # para que, ordenados por nombre de archivo, salgan en pareja.
    for tipo, rid in (("b2b", entrega.id), ("portal", pedido.id)):
        factura = _get(client, token, f"/api/entregas-b2b/factura/{tipo}/{rid}").json()
        remito = _get(client, token, f"/api/entregas-b2b/remito/{tipo}/{rid}").json()
        numero_f = factura["comprobante"]["numero"]
        assert numero_f.endswith("F") and remito["numero"].endswith("R")
        assert numero_f[:-1] == remito["numero"][:-1]

    # Y los dos canales siguen sin poder colisionar, ahora porque cada uno
    # saco su numero de la lista unica en vez de derivarlo de un id que
    # comparten.
    b2b = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()
    portal = _get(client, token, f"/api/entregas-b2b/factura/portal/{pedido.id}").json()
    assert b2b["comprobante"]["numero"] == "0001F"
    assert portal["comprobante"]["numero"] == "0002F"


def test_tipo_inventado_y_registro_inexistente_dan_404(client, db):
    token = _login(client, db)
    assert _get(client, token, "/api/entregas-b2b/factura/inventado/1").status_code == 404
    assert _get(client, token, "/api/entregas-b2b/factura/b2b/999").status_code == 404
    assert _get(client, token, "/api/entregas-b2b/factura/portal/999").status_code == 404


# ─── El ancla: la factura no reprecia nada ───────────────────────────────────


def test_el_neto_b2b_es_exactamente_lo_que_ya_se_cobraba(client, db):
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0), ("Pan Blanco 1kg", 1590.0, 10.5))
    entrega = _entrega_b2b(db, _cliente(db), productos, cantidad=7)

    data = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()
    assert data["totales"]["neto_gravado"] == redondear(total_entrega(entrega))


def test_el_neto_del_portal_es_exactamente_el_total_guardado(client, db):
    """`PedidoCliente.total` YA incluye el recargo, y el neto de la factura
    tiene que darlo clavado: si la factura y la ficha del cliente discrepan en
    un peso, el sistema pierde credibilidad entero."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0), ("Pan Blanco 1kg", 1590.0, 10.5))

    for recargo in (0.0, 1832.0):
        pedido = _pedido_portal(
            db, _cliente(db, nombre=f"C{recargo}"), productos,
            recargo_monto=recargo, recargo_pct=5.0 if recargo else 0.0,
        )
        data = _get(client, token, f"/api/entregas-b2b/factura/portal/{pedido.id}").json()
        assert data["totales"]["neto_gravado"] == pedido.total, f"recargo {recargo}"


# ─── IVA ─────────────────────────────────────────────────────────────────────


def test_el_iva_sale_discriminado_por_alicuota(client, db):
    token = _login(client, db)
    productos = _catalogo(db, ("Pan Blanco 1kg", 1000.0, 10.5), ("Medialunas", 1000.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos, cantidad=10)  # 10.000 c/u

    data = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()

    assert [b["iva_pct"] for b in data["iva"]] == [10.5, 21.0]
    por_pct = {b["iva_pct"]: b for b in data["iva"]}
    assert por_pct[10.5] == {"iva_pct": 10.5, "neto_gravado": 10000.0, "iva": 1050.0}
    assert por_pct[21.0] == {"iva_pct": 21.0, "neto_gravado": 10000.0, "iva": 2100.0}

    t = data["totales"]
    assert t["neto_gravado"] == 20000.0
    assert t["iva_total"] == 3150.0
    assert t["total"] == 23150.0


def test_el_total_es_el_neto_mas_el_iva(client, db):
    token = _login(client, db)
    productos = _catalogo(db, ("Pan Blanco 1kg", 1590.0, 10.5), ("Medialunas", 1110.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos, cantidad=7)

    t = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()["totales"]
    assert t["total"] == redondear(t["neto_gravado"] + t["iva_total"])


def test_el_recargo_express_se_prorratea_y_hereda_las_alicuotas(client, db):
    """Art. 10 de la ley de IVA. Y sin perder ni inventar un centavo."""
    token = _login(client, db)
    productos = _catalogo(db, ("Pan Blanco 1kg", 1000.0, 10.5), ("Medialunas", 1000.0, 21.0))
    pedido = _pedido_portal(
        db, _cliente(db), productos, cantidad=10, recargo_monto=1000.0, recargo_pct=5.0,
    )

    data = _get(client, token, f"/api/entregas-b2b/factura/portal/{pedido.id}").json()

    repartos = [l["recargo_prorrateado"] for l in data["lineas"]]
    assert repartos == [500.0, 500.0]
    assert redondear(sum(repartos)) == data["recargo"]["monto"] == 1000.0
    assert data["recargo"]["pct"] == 5.0

    por_pct = {b["iva_pct"]: b["neto_gravado"] for b in data["iva"]}
    assert por_pct == {10.5: 10500.0, 21.0: 10500.0}


def test_un_producto_sin_alicuota_afirmada_va_al_21(client, db):
    """El default del modelo. Equivocarse hacia el 21 es el lado barato."""
    token = _login(client, db)
    p = ProductoCatalogo(nombre="Nuevo", precio=100.0, categoria="Panes", posicion=0)
    db.add(p)
    db.commit()
    assert p.iva_pct == 21.0

    entrega = _entrega_b2b(db, _cliente(db), [p], cantidad=1)
    data = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()
    assert data["lineas"][0]["iva_pct"] == 21.0
    assert data["iva"] == [{"iva_pct": 21.0, "neto_gravado": 100.0, "iva": 21.0}]


def test_el_catalogo_rechaza_una_alicuota_inventada(client, db):
    """Un "105" tipeado es una factura al 105%."""
    token = _login(client, db)
    p = _catalogo(db, ("Medialunas", 1110.0, 21.0))[0]
    cab = {"Authorization": f"Bearer {token}"}

    assert client.put(
        f"/api/admin/catalogo/{p.id}", json={"iva_pct": 105}, headers=cab
    ).status_code == 422
    assert client.post(
        "/api/admin/catalogo",
        json={"nombre": "X", "precio": 1.0, "categoria": "Panes", "iva_pct": 17.5},
        headers=cab,
    ).status_code == 422

    # Y acepta las dos reales.
    for valida in (10.5, 21.0):
        assert client.put(
            f"/api/admin/catalogo/{p.id}", json={"iva_pct": valida}, headers=cab
        ).status_code == 200


# ─── Emisor y receptor ───────────────────────────────────────────────────────


def test_el_emisor_sale_del_entorno(client, db, monkeypatch):
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    monkeypatch.setenv("EMISOR_RAZON_SOCIAL", "Panificados del Oeste SRL")
    monkeypatch.setenv("EMISOR_CUIT", "30-71234567-9")
    monkeypatch.setenv("EMISOR_DOMICILIO", "Calle Falsa 123")
    monkeypatch.setenv("EMISOR_CONDICION_IVA", "Responsable Inscripto")

    data = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()
    # La razon social es la LEGAL y puede no ser el nombre comercial; por eso
    # no tiene respaldo y hay que configurarla.
    assert data["emisor"]["razon_social"] == "Panificados del Oeste SRL"
    assert data["emisor"]["cuit"] == "30-71234567-9"
    assert data["emisor"]["condicion_iva"] == "Responsable Inscripto"
    assert data["advertencias"]["emisor_incompleto"] == []


def test_sin_emisor_configurado_responde_200_y_dice_que_falta(client, db, monkeypatch):
    """Misma filosofia que `services/email.py`: no revienta, avisa. Y avisa con
    el NOMBRE DE LA VARIABLE, que es lo que hay que ir a cargar en Render."""
    token = _login(client, db)
    for var in ("EMISOR_CUIT", "EMISOR_DOMICILIO", "EMISOR_CONDICION_IVA",
                "EMISOR_RAZON_SOCIAL"):
        monkeypatch.delenv(var, raising=False)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    res = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}")
    assert res.status_code == 200
    data = res.json()
    assert set(data["advertencias"]["emisor_incompleto"]) == {
        "EMISOR_RAZON_SOCIAL", "EMISOR_CUIT", "EMISOR_DOMICILIO",
        "EMISOR_CONDICION_IVA",
    }
    # Ningun campo se inventa, ni siquiera la razon social: en una factura es
    # la razon social LEGAL, que puede no ser el nombre comercial, y un dato
    # plausible pero equivocado es el que nadie revisa.
    assert data["emisor"]["cuit"] == ""
    assert data["emisor"]["razon_social"] == ""


def test_los_datos_fiscales_del_cliente_viajan_y_se_avisa_cuando_faltan(client, db):
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))

    con = _cliente(db, nombre="Con CUIT", cuit="30-11111111-1",
                   condicion_iva="Responsable Inscripto")
    sin = _cliente(db, nombre="Sin CUIT")

    e1 = _entrega_b2b(db, con, productos)
    e2 = _entrega_b2b(db, sin, productos)

    d1 = _get(client, token, f"/api/entregas-b2b/factura/b2b/{e1.id}").json()
    assert d1["receptor"]["cuit"] == "30-11111111-1"
    assert d1["receptor"]["condicion_iva"] == "Responsable Inscripto"
    assert d1["advertencias"]["receptor_sin_cuit"] is False

    d2 = _get(client, token, f"/api/entregas-b2b/factura/b2b/{e2.id}").json()
    assert d2["receptor"]["cuit"] == ""
    assert d2["advertencias"]["receptor_sin_cuit"] is True


def test_el_receptor_sale_con_sus_datos_legales_no_con_los_internos(client, db):
    """`nombre` y `direccion` son internos del obrador: el apodo con el que
    conoce al cliente y la direccion a la que le lleva el pan. En la factura
    van la razon social y el domicilio fiscal."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    cliente = _cliente(
        db,
        nombre="Creme",
        direccion="Dean funes 560",
        razon_social="Creme Heladeria SRL",
        domicilio_fiscal="San Martin 100",
    )
    e = _entrega_b2b(db, cliente, productos)

    r = _get(client, token, f"/api/entregas-b2b/factura/b2b/{e.id}").json()["receptor"]
    assert r["nombre"] == "Creme Heladeria SRL"
    assert r["domicilio"] == "San Martin 100"
    assert r["es_apodo"] is False


def test_sin_datos_legales_la_factura_cae_a_los_internos_y_lo_marca(client, db):
    """Las dos columnas nacieron vacias en las siete fichas, asi que caer no
    es el caso raro sino el estado inicial. Caer es mejor que imprimir un
    hueco, pero la hoja tiene que poder avisar de que es un apodo."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    cliente = _cliente(db, nombre="Olula", direccion="Dean funes 560")
    e = _entrega_b2b(db, cliente, productos)

    r = _get(client, token, f"/api/entregas-b2b/factura/b2b/{e.id}").json()["receptor"]
    assert r["nombre"] == "Olula"
    assert r["domicilio"] == "Dean funes 560"
    assert r["es_apodo"] is True


def test_el_remito_sigue_usando_el_apodo(client, db):
    """No es una divergencia por descuido: el remito viaja con la mercaderia
    y lo lee el que reparte, asi que ahi vale el nombre con el que el obrador
    conoce al cliente. Lo que los ata es el numero, no el nombre."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    cliente = _cliente(db, nombre="Creme", razon_social="Creme Heladeria SRL")
    e = _entrega_b2b(db, cliente, productos)

    remito = _get(client, token, f"/api/entregas-b2b/remito/b2b/{e.id}").json()
    factura = _get(client, token, f"/api/entregas-b2b/factura/b2b/{e.id}").json()
    assert remito["cliente_nombre"] == "Creme"
    assert factura["receptor"]["nombre"] == "Creme Heladeria SRL"
    # Mismo numero, distinta letra de papel: "0001R" y "0001F".
    assert remito["numero"][:-1] == factura["comprobante"]["numero"][:-1]


# ─── Proforma ────────────────────────────────────────────────────────────────


def test_un_pedido_sin_entregar_se_emite_rotulado_proforma(client, db):
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    cliente = _cliente(db)
    pendiente = _entrega_b2b(db, cliente, productos, estado="pendiente")
    entregada = _entrega_b2b(db, cliente, productos, estado="entregado")

    d1 = _get(client, token, f"/api/entregas-b2b/factura/b2b/{pendiente.id}").json()
    assert d1["comprobante"]["etiqueta"] == "Proforma"
    assert d1["advertencias"]["no_entregado"] is True
    assert d1["totales"]["total"] > 0  # se emite igual, con sus importes

    d2 = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entregada.id}").json()
    assert d2["comprobante"]["etiqueta"] == "Factura"
    assert d2["advertencias"]["no_entregado"] is False


def test_la_fecha_de_emision_es_la_de_entrega_y_no_hoy(client, db):
    """Reimprimir la misma factura otro dia tiene que dar el MISMO papel: el
    cliente ya tiene uno en la mano con ese numero."""
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    c = _get(client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}").json()["comprobante"]
    assert c["fecha_emision"] == c["fecha_entrega"] == str(MANANA)
    assert c["fecha_emision"] != str(date.today())


def test_el_pie_apunta_al_remito_y_no_a_la_propia_factura(client, db):
    """El pie dice de que entrega es esta factura, y eso es el REMITO.

    Con la letra al final, usar su propio numero deja el pie apuntandose a si
    mismo ("detalle comercial de la entrega N° 0001F"). `numero_remito` viene
    del backend en vez de derivarse quitandole la F en el navegador, que es
    como se acaban teniendo dos definiciones del numero.
    """
    token = _login(client, db)
    productos = _catalogo(db, ("Medialunas", 1110.0, 21.0))
    entrega = _entrega_b2b(db, _cliente(db), productos)

    comp = _get(
        client, token, f"/api/entregas-b2b/factura/b2b/{entrega.id}"
    ).json()["comprobante"]
    remito = _get(client, token, f"/api/entregas-b2b/remito/b2b/{entrega.id}").json()

    assert comp["numero_remito"] == remito["numero"]
    assert comp["numero_remito"] != comp["numero"]
