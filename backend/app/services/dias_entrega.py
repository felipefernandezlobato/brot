"""Que dias de la semana puede recibir un cliente del portal.

LA definicion, y por eso vive aca y no en el router: hasta ahora la regla
estaba escrita dos veces -- `VALID_DELIVERY_DAYS = {2, 5}` en
`routers/pedidos_clientes.py` y `dow === 3 || dow === 6` en
`cliente/page.tsx` -- y funcionaba solo porque las dos eran constantes que
nadie tocaba. En cuanto los dias dependen del cliente eso deja de poder ser:
el navegador no puede adivinarlos, asi que viajan por
`GET /api/cliente/pedidos/config`, igual que ya viajan el porcentaje del
recargo express y el `hoy`, y por el mismo motivo escrito alli ("para que las
dos mitades no puedan discrepar"). CLAUDE.md lleva la cuenta de los incidentes
causados por una regla duplicada; esta no suma uno mas.

**Los dias son ISO: lunes=1 ... domingo=7.** No es un detalle de estilo. Las
dos mitades del sistema numeran los dias distinto -- Python `weekday()` es
lunes=0..domingo=6 y JavaScript `getDay()` es domingo=0..sabado=6 -- asi que
el miercoles es el 2 en una y el 3 en la otra. Mientras cada una tenia su
constante escrita a mano daba igual; en cuanto el conjunto viaja por la API
hay que elegir una sola, o el cliente recibe los jueves. Se elige ISO porque
es la que `routers/produccion.py` ya usa (`DIAS_PLAN`, `isoweekday()`), y la
conversion se hace en los bordes: `.isoweekday()` en el backend y
`getDay() || 7` en el navegador.
"""

from __future__ import annotations

from datetime import date

# Lo que recibe cualquier cliente mientras nadie diga otra cosa.
DIAS_POR_DEFECTO: frozenset[int] = frozenset({3, 6})  # miercoles y sabado

# Toda la semana menos el domingo.
DIAS_SIN_DOMINGO: frozenset[int] = frozenset({1, 2, 3, 4, 5, 6})

# ═══════════════════════════════════════════════════════════════════════════
# TEMPORAL-OLULA-WEST  ·  prueba de reparto diario  ·  desde 2026-12-05
# ═══════════════════════════════════════════════════════════════════════════
#
# PARA TERMINARLA, UN SOLO CAMBIO FUNCIONAL:
#
#     CLIENTES_ENTREGA_DIARIA = frozenset()
#
# Con eso Olula West vuelve sola a miercoles y sabado y todo lo demas de este
# modulo sigue sirviendo igual. Despues, para dejarlo limpio:
#
#     grep -rn TEMPORAL-OLULA-WEST .
#
# borra lo que marque (este bloque, el test de caducidad y la seccion de
# CLAUDE.md) y avisale a Olula West, que es lo unico que no esta en el repo.
# NO hay migracion que revertir ni datos que tocar: la excepcion nunca estuvo
# en la base. Eso es justamente por que se hizo asi.
#
# ---------------------------------------------------------------------------
# El contexto, por si hay que decidir en vez de borrar:
#
# Olula West (id 27) abrio con reparto diario y pide de lunes a sabado; el
# resto de los clientes sigue con miercoles y sabado. Felipe lo acoto a unos
# dos meses (2026-12-05: "es una cosa que vamos a hacer solo 2 meses hasta que
# arreglemos el resto"), y por eso va como constante y no como columna en
# `clientes_b2b`: una migracion deja residuo que hay que acordarse de limpiar,
# y aqui el final del experimento es una linea.
#
# El id va escrito a mano a proposito. Buscar por nombre haria que renombrar
# el cliente le apagara el reparto diario sin que nadie relacione las dos
# cosas.
#
# SI RESULTA QUE SE QUEDA, o si un segundo cliente necesita una combinacion
# distinta de estas dos, no agregues otro id aqui: el reemplazo correcto es
# una columna `dias_entrega` en `clientes_b2b` (NULL = DIAS_POR_DEFECTO, asi
# no hay que migrar los datos de nadie) y un control en el panel de admin.
# Todo el resto de este modulo vale sin cambios.
# ═══════════════════════════════════════════════════════════════════════════

# Pasada esta fecha, `test_la_prueba_temporal_no_se_quedo_para_siempre` se
# pone en rojo y explica que hacer. No es un test del negocio: es este
# comentario puesto donde no se puede pasar por alto, porque un comentario que
# solo se lee si abris el archivo no recuerda nada.
FIN_PRUEBA = date(2027, 2, 28)

CLIENTES_ENTREGA_DIARIA: frozenset[int] = frozenset({27})  # 27 = Olula West

NOMBRES: dict[int, str] = {
    1: "lunes",
    2: "martes",
    3: "miércoles",
    4: "jueves",
    5: "viernes",
    6: "sábado",
    7: "domingo",
}


def _sin_tildes(s: str) -> str:
    for con, sin in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        s = s.replace(con, sin)
    return s


def slug(iso: int) -> str:
    """El nombre del dia tal como se guarda y se compara: minuscula, sin tilde.

    Es lo que lleva `PedidoRecurrente.dia_entrega`, porque es el `value` de un
    `<option>` del portal. `lib/diasEntrega.ts::slugDia()` tiene que producir
    exactamente el mismo string: la pantalla agrupa las plantillas comparando
    este valor, asi que si las dos se separan los grupos salen vacios.
    """
    return _sin_tildes(NOMBRES[iso].lower())


def desde_nombre(nombre: str) -> int | None:
    """"miercoles" / "Miércoles" / "MIERCOLES" -> 3. Desconocido -> None."""
    plano = _sin_tildes(nombre.strip().lower())
    for numero in NOMBRES:
        if slug(numero) == plano:
            return numero
    return None


def dias_de(cliente_id: int | None) -> frozenset[int]:
    """Los dias ISO en que este cliente puede recibir."""
    if cliente_id is not None and cliente_id in CLIENTES_ENTREGA_DIARIA:
        return DIAS_SIN_DOMINGO
    return DIAS_POR_DEFECTO


def admite(fecha: date, cliente_id: int | None) -> bool:
    """Si `fecha` cae en un dia de entrega de ese cliente."""
    return fecha.isoweekday() in dias_de(cliente_id)


def describir(dias: frozenset[int] | set[int]) -> str:
    """"miércoles y sábado", "de lunes a sábado", "lunes, miércoles y viernes".

    Se usa en el mensaje de error del portal y en el mail de aprobacion, que
    antes decian "miercoles y sabado" a mano. Un texto escrito a mano al lado
    de una regla que ya no es fija es la forma mas barata de mentirle al
    cliente.
    """
    orden = sorted(dias)
    if not orden:
        return "ningún día"
    # Un rango corrido de tres o mas dias se lee mejor como rango.
    if len(orden) >= 3 and orden == list(range(orden[0], orden[-1] + 1)):
        return f"de {NOMBRES[orden[0]]} a {NOMBRES[orden[-1]]}"
    nombres = [NOMBRES[d] for d in orden]
    if len(nombres) == 1:
        return nombres[0]
    return f"{', '.join(nombres[:-1])} y {nombres[-1]}"
