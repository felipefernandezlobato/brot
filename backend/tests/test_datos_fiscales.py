"""El cliente carga sus propios datos fiscales desde el portal.

Ningun CUIT de aqui es real: son sinteticos con el verificador calculado. El
de BROT vive en `EMISOR_CUIT` porque este repo es publico.
"""

from app.auth import hash_pin
from app.auth_cliente import hash_password
from app.main import app
from app.models import ClienteB2B, User
from app.routers import auth_cliente, constantes, entregas_b2b

app.include_router(auth_cliente.router)
app.include_router(entregas_b2b.clientes_router)
app.include_router(constantes.router)

CUIT_OK = "20-12345678-6"
CUIT_OTRO = "30-00000009-0"


def _admin(client, db):
    if not db.query(User).filter(User.name == "Admin").first():
        db.add(User(name="Admin", pin_hash=hash_pin("0000"), role="admin"))
        db.commit()
    return client.post("/api/auth/login", json={"name": "Admin", "pin": "0000"}).json()["token"]


def _cab(client, db):
    return {"Authorization": f"Bearer {_admin(client, db)}"}


def _cliente(client, db, email="cliente@example.com", nombre="Creme", **extra):
    """Crea el cliente por el endpoint real y le pone contrasena, que es lo
    que hace el enlace del correo de invitacion."""
    res = client.post(
        "/api/clientes-b2b",
        json={"nombre": nombre, "email": email, **extra},
        headers=_cab(client, db),
    )
    assert res.status_code == 201, res.text
    obj = db.query(ClienteB2B).filter(ClienteB2B.id == res.json()["id"]).first()
    obj.password_hash = hash_password("secreto123")
    db.commit()
    return obj


def _token(client, email="cliente@example.com"):
    res = client.post(
        "/api/auth/cliente/login", json={"email": email, "password": "secreto123"}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


# ─── El cliente edita lo suyo ────────────────────────────────────────────────


def test_el_cliente_carga_sus_datos_fiscales(client, db):
    _cliente(client, db)
    res = client.put(
        "/api/auth/cliente/me",
        json={
            "razon_social": "Creme Heladeria SRL",
            "cuit": CUIT_OK,
            "condicion_iva": "Responsable Inscripto",
            "domicilio_fiscal": "San Martin 100",
        },
        headers=_token(client),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["razon_social"] == "Creme Heladeria SRL"
    assert body["cuit"] == CUIT_OK
    assert body["datos_fiscales_completos"] is True


def test_el_cuit_se_guarda_normalizado_venga_como_venga(client, db):
    """Lo que vuelve es lo guardado, no lo tecleado: la pantalla se queda con
    la forma canonica y el cliente ve que se limpio."""
    _cliente(client, db)
    res = client.put(
        "/api/auth/cliente/me", json={"cuit": "20 12345678 6"}, headers=_token(client)
    )
    assert res.status_code == 200, res.text
    assert res.json()["cuit"] == CUIT_OK


def test_un_cuit_mal_tipeado_se_rechaza_con_mensaje_legible(client, db):
    """422 con `detail` STRING, no la lista de Pydantic.

    Es el motivo de que la validacion no sea un `field_validator`: los dos
    clientes de API del proyecto saben mostrar un detail string, y ninguno
    muestra bien la lista de Pydantic -- `apiClienteFetch` la saca en ingles
    y `apiFetch` directamente como JSON crudo.
    """
    _cliente(client, db)
    res = client.put(
        "/api/auth/cliente/me", json={"cuit": "20-12345678-5"}, headers=_token(client)
    )
    assert res.status_code == 422
    detalle = res.json()["detail"]
    assert isinstance(detalle, str)
    assert "CUIT" in detalle


def test_escribir_cualquier_cosa_no_es_dejarlo_vacio(client, db):
    _cliente(client, db)
    res = client.put(
        "/api/auth/cliente/me", json={"cuit": "no tengo"}, headers=_token(client)
    )
    assert res.status_code == 422


def test_una_condicion_inventada_se_rechaza(client, db):
    _cliente(client, db)
    res = client.put(
        "/api/auth/cliente/me",
        json={"condicion_iva": "Responsable Inscripto S.A."},
        headers=_token(client),
    )
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], str)


def test_un_cuit_que_ya_tiene_otro_cliente_da_409(client, db):
    """Las fichas duplicadas son un problema recurrente de este proyecto y el
    CUIT es la unica clave de verdad que tienen."""
    _cliente(client, db, email="uno@example.com", nombre="Uno")
    otro = _cliente(client, db, email="dos@example.com", nombre="Dos")
    client.put("/api/auth/cliente/me", json={"cuit": CUIT_OK}, headers=_token(client, "uno@example.com"))

    res = client.put(
        "/api/auth/cliente/me", json={"cuit": CUIT_OK}, headers=_token(client, "dos@example.com")
    )
    assert res.status_code == 409
    # Que el mensaje NO nombre a "Uno" lo cubre el test de mas abajo; lo que
    # importa aqui es que el choque corte la escritura y no deje dos fichas
    # con el mismo CUIT.
    db.refresh(otro)
    assert otro.cuit is None


def test_el_mismo_cliente_puede_reguardar_su_propio_cuit(client, db):
    """La comprobacion de unicidad se excluye a si misma; si no, el cliente no
    podria volver a guardar el formulario sin cambiar el CUIT."""
    _cliente(client, db)
    for _ in range(2):
        res = client.put(
            "/api/auth/cliente/me", json={"cuit": CUIT_OK}, headers=_token(client)
        )
        assert res.status_code == 200, res.text


# ─── Lo que el cliente NO puede tocar ────────────────────────────────────────


def test_el_cliente_no_puede_cambiar_su_nombre_ni_su_email(client, db):
    """El `nombre` esta congelado dentro de los `referencia_origen` de sus
    entregas y es el que el obrador conoce; el email es su login. El schema no
    los declara, asi que mandarlos no llega al modelo."""
    obj = _cliente(client, db, nombre="Creme")
    res = client.put(
        "/api/auth/cliente/me",
        json={"nombre": "OTRO NOMBRE", "email": "otro@example.com", "cuit": CUIT_OK},
        headers=_token(client),
    )
    assert res.status_code == 200, res.text
    db.refresh(obj)
    assert obj.nombre == "Creme"
    assert obj.email == "cliente@example.com"


def test_el_cliente_no_puede_pisar_la_direccion_de_entrega(client, db):
    """La razon de ser de `domicilio_fiscal`.

    Con un solo campo, un cliente que escribiera su domicilio legal en un
    formulario rotulado "datos fiscales" le cambiaria al obrador la direccion
    de reparto sin que nadie se entere.
    """
    obj = _cliente(client, db, direccion="Dean funes 560")
    res = client.put(
        "/api/auth/cliente/me",
        json={"direccion": "Otra calle 999", "domicilio_fiscal": "Legal 1"},
        headers=_token(client),
    )
    assert res.status_code == 200, res.text
    db.refresh(obj)
    assert obj.direccion == "Dean funes 560"
    assert obj.domicilio_fiscal == "Legal 1"


def test_el_schema_del_portal_no_crece_sin_que_nadie_lo_note():
    """El schema ES la lista blanca, y es la unica barrera: un campo añadido
    aqui por descuido abre esa escritura al cliente en silencio. Los tres que
    importan, `nombre`, `email` y `direccion`, tienen cada uno su propio test
    de comportamiento; esto ademas atrapa al cuarto que todavia no existe."""
    from app.schemas import ClienteDatosFiscales

    assert set(ClienteDatosFiscales.model_fields) == {
        "razon_social",
        "cuit",
        "condicion_iva",
        "domicilio_fiscal",
        "telefono",
    }


def test_al_cliente_no_se_le_dice_con_quien_choca_el_cuit(client, db):
    """Un 409 con el nombre del otro cliente convierte este endpoint en un
    oraculo: probando CUIT se saca la lista de a quien le vende BROT. Es el
    mismo criterio por el que `/recuperar` responde siempre igual."""
    otro = _cliente(client, db, email="otro@example.com", nombre="Frambuesa")
    otro.cuit = CUIT_OTRO
    db.commit()
    _cliente(client, db)

    res = client.put(
        "/api/auth/cliente/me", json={"cuit": CUIT_OTRO}, headers=_token(client)
    )
    assert res.status_code == 409
    assert "Frambuesa" not in res.json()["detail"]


def test_al_obrador_si_se_le_dice(client, db):
    """La otra cara: quien entra por aqui ya ve la lista entera de clientes en
    la pantalla de al lado, asi que el nombre le ahorra buscarlo."""
    otro = _cliente(client, db, email="otro@example.com", nombre="Frambuesa")
    otro.cuit = CUIT_OTRO
    db.commit()
    yo = _cliente(client, db)

    res = client.put(
        f"/api/clientes-b2b/{yo.id}",
        json={"nombre": yo.nombre, "cuit": CUIT_OTRO},
        headers=_cab(client, db),
    )
    assert res.status_code == 409
    assert "Frambuesa" in res.json()["detail"]


def test_un_texto_larguisimo_da_422_y_no_un_500(client, db):
    """`razon_social` es String(200) en Postgres: sin este chequeo se va en un
    DataError, o sea un 500 que no dice ni que campo fue. SQLite no recorta ni
    se queja, asi que sin el chequeo explicito el test pasaria igual y el
    fallo aparecia recien en produccion."""
    _cliente(client, db)
    res = client.put(
        "/api/auth/cliente/me",
        json={"razon_social": "A" * 201},
        headers=_token(client),
    )
    assert res.status_code == 422
    assert "200" in res.json()["detail"]


def test_las_condiciones_de_iva_las_sirve_el_backend(client):
    """La pantalla del obrador y la del cliente sacan el desplegable de aqui,
    y es el mismo modulo que valida al guardar."""
    res = client.get("/api/constantes/condiciones-iva")
    assert res.status_code == 200
    assert "Responsable Inscripto" in res.json()


def test_un_cliente_sin_aprobar_puede_cargar_sus_datos(client, db):
    """`get_current_cliente`, no `get_cliente_aprobado`: es justo quien mas
    probable es que tenga la ficha a medias."""
    obj = _cliente(client, db)
    obj.aprobado_at = None
    db.commit()
    res = client.put(
        "/api/auth/cliente/me", json={"cuit": CUIT_OK}, headers=_token(client)
    )
    assert res.status_code == 200, res.text


def test_sin_token_no_se_puede(client, db):
    _cliente(client, db)
    assert client.put("/api/auth/cliente/me", json={"cuit": CUIT_OK}).status_code == 401


# ─── Completitud ─────────────────────────────────────────────────────────────


def test_faltando_el_cuit_no_esta_completo(client, db):
    _cliente(client, db, direccion="Dean funes 560")
    res = client.put(
        "/api/auth/cliente/me",
        json={"condicion_iva": "Exento"},
        headers=_token(client),
    )
    assert res.json()["datos_fiscales_completos"] is False


def test_el_telefono_no_cuenta_para_la_completitud(client, db):
    """Si contara, casi todos quedarian marcados para siempre y el aviso se
    volveria ruido."""
    _cliente(client, db, direccion="Dean funes 560")
    res = client.put(
        "/api/auth/cliente/me",
        json={"cuit": CUIT_OK, "condicion_iva": "Exento"},
        headers=_token(client),
    )
    assert res.json()["telefono"] is None
    assert res.json()["datos_fiscales_completos"] is True


def test_la_direccion_de_entrega_vale_como_domicilio(client, db):
    """La factura cae de `domicilio_fiscal` a `direccion`, asi que la
    completitud tiene que contar igual o marcaria un hueco que no existe."""
    _cliente(client, db, direccion="Dean funes 560")
    res = client.put(
        "/api/auth/cliente/me",
        json={"cuit": CUIT_OK, "condicion_iva": "Exento"},
        headers=_token(client),
    )
    assert res.json()["domicilio_fiscal"] is None
    assert res.json()["datos_fiscales_completos"] is True


# ─── El obrador ──────────────────────────────────────────────────────────────


def test_el_obrador_valida_el_cuit_igual_que_el_portal(client, db):
    """Una sola definicion: si no, el CUIT se podria guardar mal por una
    puerta y bien por la otra."""
    obj = _cliente(client, db)
    res = client.put(
        f"/api/clientes-b2b/{obj.id}", json={"cuit": "20-12345678-5"}, headers=_cab(client, db)
    )
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], str)


def test_el_obrador_puede_cargar_razon_social_y_domicilio_fiscal(client, db):
    """Sin esto, los dos clientes sin correo (Frambuesa, Bodega Iaccarini) no
    tendrian ninguna via para tener razon social en una factura."""
    obj = _cliente(client, db, email=None, nombre="Frambuesa")
    res = client.put(
        f"/api/clientes-b2b/{obj.id}",
        json={"razon_social": "Frambuesa SA", "domicilio_fiscal": "Legal 1"},
        headers=_cab(client, db),
    )
    assert res.status_code == 200, res.text
    assert res.json()["razon_social"] == "Frambuesa SA"
    assert res.json()["domicilio_fiscal"] == "Legal 1"


def test_el_alta_tambien_valida_el_cuit(client, db):
    res = client.post(
        "/api/clientes-b2b",
        json={"nombre": "Nuevo", "cuit": "20-12345678-5"},
        headers=_cab(client, db),
    )
    assert res.status_code == 422


# ─── El correo ───────────────────────────────────────────────────────────────


def test_pedir_datos_a_un_cliente_sin_correo_da_422(client, db):
    obj = _cliente(client, db, email=None, nombre="Frambuesa")
    res = client.post(
        f"/api/clientes-b2b/{obj.id}/pedir-datos-fiscales", headers=_cab(client, db)
    )
    assert res.status_code == 422
    assert "email" in res.json()["detail"].lower()


def test_pedir_datos_a_quien_no_entra_al_portal_da_422(client, db):
    """El enlace lleva a /cliente/cuenta: mandarselo a quien no tiene
    contrasena lo deja frente a un login que no puede pasar."""
    res = client.post(
        "/api/clientes-b2b",
        json={"nombre": "Sin acceso", "email": "sinacceso@example.com"},
        headers=_cab(client, db),
    )
    nuevo_id = res.json()["id"]
    res = client.post(
        f"/api/clientes-b2b/{nuevo_id}/pedir-datos-fiscales", headers=_cab(client, db)
    )
    assert res.status_code == 422
    assert "acceso" in res.json()["detail"].lower()


def test_sin_smtp_configurado_dice_que_no_salio_en_vez_de_fingir(client, db):
    obj = _cliente(client, db)
    res = client.post(
        f"/api/clientes-b2b/{obj.id}/pedir-datos-fiscales", headers=_cab(client, db)
    )
    assert res.status_code == 200, res.text
    assert res.json() == {"enviado": False, "email": obj.email}


def test_el_correo_lleva_el_enlace_a_la_cuenta_y_no_un_token(client, db, monkeypatch):
    """Un token de un solo uso es para PONER una contrasena. Aqui el cliente
    ya tiene la suya -- lo garantiza la guarda de arriba."""
    from app.services import avisos_datos_fiscales

    enviados = []
    monkeypatch.setattr(
        avisos_datos_fiscales,
        "enviar_email",
        lambda destino, asunto, cuerpo: enviados.append((destino, asunto, cuerpo)) or True,
    )
    obj = _cliente(client, db)
    res = client.post(
        f"/api/clientes-b2b/{obj.id}/pedir-datos-fiscales", headers=_cab(client, db)
    )
    assert res.json()["enviado"] is True
    destino, asunto, cuerpo = enviados[0]
    assert destino == obj.email
    assert "/cliente/cuenta" in cuerpo
    assert "token=" not in cuerpo
    assert "CUIT" in cuerpo


# ─── Las condiciones ─────────────────────────────────────────────────────────


def test_las_condiciones_se_sirven_sin_autenticar(client, db):
    """Las piden dos pantallas con tokens distintos, y son constantes del
    dominio: no dicen quien es cliente ni cuanto se vende."""
    res = client.get("/api/constantes/condiciones-iva")
    assert res.status_code == 200
    assert "Responsable Inscripto" in res.json()


def test_la_lista_servida_es_la_que_valida_el_backend(client, db):
    """Si se separaran, la pantalla ofreceria una opcion que el guardado
    rechaza -- el fallo de EstadoPedidoBadge otra vez."""
    for condicion in client.get("/api/constantes/condiciones-iva").json():
        _cliente(client, db, email=f"{condicion[:3].lower()}@example.com", nombre=condicion)
        res = client.put(
            "/api/auth/cliente/me",
            json={"condicion_iva": condicion},
            headers=_token(client, f"{condicion[:3].lower()}@example.com"),
        )
        assert res.status_code == 200, f"{condicion}: {res.text}"
