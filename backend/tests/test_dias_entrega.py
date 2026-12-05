"""Los dias de entrega por cliente.

Olula West abre con reparto diario y pide de lunes a sabado; el resto de los
clientes sigue con miercoles y sabado. Lo que estos tests fijan no es tanto la
excepcion (que es temporal) como las dos propiedades que tienen que
sobrevivirla: que la regla la decide el SERVIDOR y que los dias viajan en ISO.
"""

from datetime import date, datetime, timezone

import pytest

from app.auth_cliente import hash_password
from app.main import app
from app.models import ClienteB2B
from app.routers import pedidos_clientes
from app.services import dias_entrega as mod
from app.services.dias_entrega import (
    DIAS_POR_DEFECTO,
    DIAS_SIN_DOMINGO,
    describir,
    desde_nombre,
    dias_de,
)
from tests.test_customer_portal import _admin_token, _create_catalog_product

# Fechas reales de 2026, elegidas a mano para no depender de date.today().
LUNES = date(2026, 1, 5)
MIERCOLES = date(2026, 1, 7)
JUEVES = date(2026, 1, 8)
SABADO = date(2026, 1, 10)
DOMINGO = date(2026, 1, 11)


@pytest.fixture
def fijar_hoy():
    def _set(d: date):
        app.dependency_overrides[pedidos_clientes._hoy] = lambda: d

    return _set


def _cliente(db, email="dias@test.com", nombre="Cliente Dias"):
    """Un cliente del portal, devolviendo su id ademas del token.

    El id hace falta porque la excepcion de reparto diario va por id: el test
    tiene que poder meter a SU cliente en esa lista.
    """
    obj = ClienteB2B(
        nombre=nombre,
        email=email,
        password_hash=hash_password("secret123"),
        is_active=True,
        email_verificado_at=datetime.now(timezone.utc),
        aprobado_at=datetime.now(timezone.utc),
    )
    db.add(obj)
    db.commit()
    return obj.id


def _login(client, email="dias@test.com"):
    res = client.post(
        "/api/auth/cliente/login", json={"email": email, "password": "secret123"}
    )
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _hacer_diario(monkeypatch, cliente_id):
    monkeypatch.setattr(mod, "CLIENTES_ENTREGA_DIARIA", frozenset({cliente_id}))


def _pedir(client, token, producto_id, fecha):
    return client.post(
        "/api/cliente/pedidos",
        json={
            "fecha_entrega": str(fecha),
            "lineas": [{"producto_id": producto_id, "cantidad": 1}],
        },
        headers={"Authorization": f"Bearer {token}"},
    )


# ── la convencion de numeracion ─────────────────────────────────────────────


def test_los_dias_son_iso_y_no_el_weekday_de_python():
    """Miercoles es 3 y sabado es 6, no 2 y 5.

    Es el test mas aburrido del archivo y el que mas falta hace. Python
    `weekday()` da lunes=0, asi que alli el miercoles es 2; ISO da lunes=1 y
    el miercoles es 3. El backend usaba `weekday()` con `{2, 5}` y el portal
    `getDay()` con `{3, 6}`, cada uno con su constante escrita a mano. Al
    pasar a mandar el conjunto por la API hubo que elegir una sola: si alguien
    vuelve a `weekday()` sin cambiar las constantes, el cliente recibe los
    jueves y nada mas avisa.
    """
    assert MIERCOLES.isoweekday() == 3
    assert SABADO.isoweekday() == 6
    assert DOMINGO.isoweekday() == 7
    assert DIAS_POR_DEFECTO == {3, 6}
    assert 7 not in DIAS_SIN_DOMINGO


def test_describir_redacta_los_tres_casos():
    assert describir(DIAS_POR_DEFECTO) == "miércoles y sábado"
    assert describir(DIAS_SIN_DOMINGO) == "de lunes a sábado"
    assert describir({1, 3, 5}) == "lunes, miércoles y viernes"
    assert describir({6}) == "sábado"


def test_desde_nombre_aguanta_las_tildes():
    """La columna guarda "miercoles" sin tilde (es el value de un <option>),
    pero NOMBRES la lleva. Comparar sin normalizar no encuentra nada."""
    assert desde_nombre("miercoles") == 3
    assert desde_nombre("Miércoles") == 3
    assert desde_nombre("SABADO") == 6
    assert desde_nombre("cualquier cosa") is None


# ── quien puede pedir que dia ───────────────────────────────────────────────


def test_un_cliente_normal_no_puede_pedir_un_jueves(client, db, fijar_hoy):
    fijar_hoy(LUNES)
    admin = _admin_token(client, db)
    producto = _create_catalog_product(client, admin, nombre="Pan Dias", precio=1000.0)
    _cliente(db)
    token = _login(client)

    res = _pedir(client, token, producto["id"], JUEVES)

    assert res.status_code == 422
    assert "miércoles y sábado" in res.json()["detail"]


def test_un_cliente_de_reparto_diario_si_puede(client, db, fijar_hoy, monkeypatch):
    fijar_hoy(LUNES)
    admin = _admin_token(client, db)
    producto = _create_catalog_product(client, admin, nombre="Pan Dias", precio=1000.0)
    cliente_id = _cliente(db)
    _hacer_diario(monkeypatch, cliente_id)
    token = _login(client)

    res = _pedir(client, token, producto["id"], JUEVES)

    assert res.status_code == 201, res.text


def test_el_domingo_no_lo_puede_pedir_nadie(client, db, fijar_hoy, monkeypatch):
    """"Cualquier dia menos el domingo" es el limite del reparto diario, no
    una consecuencia de que el domingo caiga lejos en el calendario."""
    fijar_hoy(LUNES)
    admin = _admin_token(client, db)
    producto = _create_catalog_product(client, admin, nombre="Pan Dias", precio=1000.0)
    cliente_id = _cliente(db)
    _hacer_diario(monkeypatch, cliente_id)
    token = _login(client)

    res = _pedir(client, token, producto["id"], DOMINGO)

    assert res.status_code == 422


def test_el_reparto_diario_no_regala_la_antelacion(client, db, fijar_hoy, monkeypatch):
    """Poder pedir cualquier dia no es poder pedir para manana sin recargo.

    Las dos reglas son independientes y la de antelacion no se toco: un jueves
    pedido el miercoles sigue siendo express y paga su 5%.
    """
    fijar_hoy(MIERCOLES)
    admin = _admin_token(client, db)
    producto = _create_catalog_product(client, admin, nombre="Pan Dias", precio=1000.0)
    cliente_id = _cliente(db)
    _hacer_diario(monkeypatch, cliente_id)
    token = _login(client)

    res = _pedir(client, token, producto["id"], JUEVES)

    assert res.status_code == 201, res.text
    assert res.json()["recargo_pct"] == 5.0


def test_config_le_dice_al_portal_los_dias_de_ese_cliente(
    client, db, fijar_hoy, monkeypatch
):
    """Es la pieza que evita que el calendario los tenga escritos."""
    fijar_hoy(LUNES)
    cliente_id = _cliente(db)
    token = _login(client)

    res = client.get(
        "/api/cliente/pedidos/config", headers={"Authorization": f"Bearer {token}"}
    )
    assert res.json()["dias_entrega"] == [3, 6]
    assert res.json()["dias_entrega_texto"] == "miércoles y sábado"

    _hacer_diario(monkeypatch, cliente_id)
    res = client.get(
        "/api/cliente/pedidos/config", headers={"Authorization": f"Bearer {token}"}
    )
    assert res.json()["dias_entrega"] == [1, 2, 3, 4, 5, 6]
    assert res.json()["dias_entrega_texto"] == "de lunes a sábado"


def test_la_prueba_temporal_no_se_quedo_para_siempre():
    """TEMPORAL-OLULA-WEST: se pone en rojo pasada `FIN_PRUEBA`.

    No prueba nada del negocio. Es un recordatorio puesto donde no se puede
    ignorar: un comentario en el codigo solo recuerda algo a quien abre ese
    archivo, y nadie abre `services/dias_entrega.py` en febrero porque si.

    Se apaga solo en cuanto alguien vacia `CLIENTES_ENTREGA_DIARIA`, asi que
    terminar la prueba no deja un test roto detras.
    """
    _comprobar_vigencia(mod.CLIENTES_ENTREGA_DIARIA, mod.FIN_PRUEBA, date.today())


def _comprobar_vigencia(clientes, fin, hoy):
    """El cuerpo del recordatorio, aparte para poder comprobar que suena.

    Un recordatorio que nadie verifica es un comentario con mas pasos: si la
    condicion estuviera al reves, el dia que venza no pasaria nada y nos
    enterariamos en 2028.
    """
    if not clientes:
        pytest.skip("La prueba de reparto diario ya se termino. Este test se puede borrar.")

    assert hoy <= fin, (
        "\n"
        "══════════════════════════════════════════════════════════════════\n"
        "  Se acabo la prueba de reparto diario de Olula West.\n"
        "══════════════════════════════════════════════════════════════════\n"
        f"  Empezo el 2026-12-05 y vencio el {fin}.\n"
        f"  Clientes todavia con reparto diario: {sorted(clientes)}\n"
        "\n"
        "  PREGUNTALE A FELIPE cual de las tres:\n"
        "\n"
        "  a) Se termina -> en app/services/dias_entrega.py:\n"
        "         CLIENTES_ENTREGA_DIARIA = frozenset()\n"
        "     Olula West vuelve sola a miercoles y sabado. Despues\n"
        "     `grep -rn TEMPORAL-OLULA-WEST .` y borra lo que marque,\n"
        "     este test incluido. No hay migracion que revertir.\n"
        "\n"
        "  b) Se queda -> no agregues mas ids a la constante. Toca cambiarla\n"
        "     por una columna `dias_entrega` en `clientes_b2b`\n"
        "     (NULL = DIAS_POR_DEFECTO) y un control en el panel de admin.\n"
        "\n"
        "  c) Sigue en el aire -> move FIN_PRUEBA y volve a preguntar.\n"
        "══════════════════════════════════════════════════════════════════\n"
    )


def test_el_recordatorio_de_caducidad_suena_de_verdad():
    """Que el aviso de arriba salte el dia que tenga que saltar, y no antes."""
    # Vencido y con la prueba viva: tiene que fallar, y el mensaje tiene que
    # servirle a quien se lo encuentre.
    with pytest.raises(AssertionError) as e:
        _comprobar_vigencia(frozenset({27}), date(2027, 2, 28), date(2027, 3, 1))
    assert "CLIENTES_ENTREGA_DIARIA = frozenset()" in str(e.value)
    assert "TEMPORAL-OLULA-WEST" in str(e.value)

    # El ultimo dia todavia no vence.
    _comprobar_vigencia(frozenset({27}), date(2027, 2, 28), date(2027, 2, 28))

    # Y una vez terminada la prueba no molesta aunque la fecha quede vieja.
    with pytest.raises(pytest.skip.Exception):
        _comprobar_vigencia(frozenset(), date(2027, 2, 28), date(2030, 1, 1))


def test_la_excepcion_va_por_id_y_no_alcanza_a_los_demas(db, monkeypatch):
    otro = _cliente(db, email="otro@test.com", nombre="Otro")
    _hacer_diario(monkeypatch, 99999)

    assert dias_de(otro) == DIAS_POR_DEFECTO
    assert dias_de(99999) == DIAS_SIN_DOMINGO
    assert dias_de(None) == DIAS_POR_DEFECTO


# ── pedidos recurrentes ─────────────────────────────────────────────────────


def test_recurrente_rechaza_un_dia_que_el_cliente_no_tiene(client, db):
    """Antes el endpoint aceptaba CUALQUIER string y se sostenia solo porque
    el desplegable ofrecia dos opciones. Misma forma que el fallo de
    EstadoPedidoBadge que CLAUDE.md documenta."""
    admin = _admin_token(client, db)
    producto = _create_catalog_product(client, admin, nombre="Pan Dias", precio=1000.0)
    _cliente(db)
    token = _login(client)

    for dia in ("jueves", "pepe", "domingo"):
        res = client.post(
            "/api/cliente/recurrentes",
            json={
                "dia_entrega": dia,
                "lineas": [{"producto_id": producto["id"], "cantidad_default": 2}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 422, f"{dia}: {res.text}"


def test_recurrente_acepta_un_dia_del_cliente_y_lo_guarda_normalizado(
    client, db, monkeypatch
):
    admin = _admin_token(client, db)
    producto = _create_catalog_product(client, admin, nombre="Pan Dias", precio=1000.0)
    cliente_id = _cliente(db)
    _hacer_diario(monkeypatch, cliente_id)
    token = _login(client)

    res = client.post(
        "/api/cliente/recurrentes",
        json={
            # Con tilde y en mayuscula: se guarda igual que lo manda el
            # desplegable, para que la pantalla pueda agrupar comparando.
            "dia_entrega": "Jueves",
            "lineas": [{"producto_id": producto["id"], "cantidad_default": 2}],
        },
        headers={"Authorization": f"Bearer {token}"},
    )

    assert res.status_code == 201, res.text
    assert res.json()["dia_entrega"] == "jueves"
