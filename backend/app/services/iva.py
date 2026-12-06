"""La aritmetica de la factura: alicuotas, prorrateo del recargo y redondeo.

Puro. Sin `Session`, sin HTTP, sin ORM: recibe numeros y devuelve numeros, asi
que se prueba entero sin base de datos (`tests/test_iva.py`). Es tambien lo
unico que una futura nota de credito reutilizaria tal cual.

Tres decisiones que NO son de estilo y hay que respetar si alguien toca esto:

**1. El IVA se calcula por BUCKET de alicuota, nunca por linea.**
Lo que la hoja imprime es "Neto gravado 10,5% / IVA 10,5% / Neto gravado 21% /
IVA 21% / Total": el IVA por renglon no aparece en el papel. Redondear por
linea calcularia y arrastraria un numero que nadie ve, y que ademas no cuadra:
en un pedido de 14 renglones la deriva contra `neto x tasa` llega a varios
centavos. Lo primero que hace cualquiera con una factura es dividir el IVA por
el neto a mano; con buckets eso da exacto siempre.
Por eso `LineaGravada` NO tiene campo `iva`: tenerlo crearia dos verdades
(`sum(lineas.iva)` contra `sum(buckets.iva)`) que difieren en centavos, y la
primera que alguien sume seria la equivocada.

**2. Se redondea con ROUND_HALF_UP, no con `round()`.**
`round()` de Python es bancario (half-to-even): `round(0.125, 2)` da 0,12 y no
0,13. En un documento con plata eso es un defecto, no una curiosidad. Se usa
`Decimal` de puertas adentro y se devuelve `float`; migrar todo el sistema de
`sa.Float` a `Numeric` es mucho mas trabajo que esta feature, pero el papel
impreso es justo donde medio centavo mal se ve.

**3. El prorrateo reparte CENTAVOS ENTEROS por resto mayor.**
`sum(prorratear(...)) == a_repartir` exacto, siempre; es un invariante con
test propio. Mismo algoritmo que `scripts/redondear_consumo_masa_dias.py`, que
ya resolvio este problema en esta casa.
"""

from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal

# Las unicas alicuotas que la factura sabe imprimir. `schemas.py` valida la
# entrada contra esta tupla, asi que ampliarla aqui la habilita en la API.
#   0     exento / no gravado
#   10.5  ley de IVA art. 28 inc. g -- pan, galletas, facturas de panaderia
#         y/o pasteleria, galletitas y bizcochos elaborados EXCLUSIVAMENTE con
#         harina de trigo y SIN ENVASAR previamente
#   21    la general
#   27    agravada (servicios); no la usa nada hoy, esta por completitud
ALICUOTAS_VALIDAS: tuple[float, ...] = (0.0, 10.5, 21.0, 27.0)

# La general. Un producto sin alicuota afirmada va aqui, nunca al 10,5: ese es
# el lado barato de equivocarse (cobrar IVA de menos).
ALICUOTA_POR_DEFECTO: float = 21.0

# La condicion del RECEPTOR frente al IVA: quien recibe la factura, no quien la
# emite. Es LA definicion -- la validan los schemas del portal y los del
# obrador, y `GET /api/constantes/condiciones-iva` se la sirve a las dos
# pantallas. Hasta el 2026-12-06 vivia solo como una constante de JavaScript en
# `entregas/clientes/page.tsx`; una segunda copia para el portal habria sido
# literalmente el fallo de `EstadoPedidoBadge` otra vez.
#
# Son estas cuatro y no la tabla entera de ARCA (que tiene ademas Sujeto No
# Categorizado, IVA Liberado, Proveedor del Exterior y alguna mas): ninguna de
# esas le aplica a los clientes de una panaderia, y una vez validado en el
# schema lo que no este aqui es inguardable desde las dos pantallas. Mejor
# cuatro ciertas que ocho por si acaso; agregar una es esta linea.
#
# **No valida `EMISOR_CONDICION_IVA`**, aunque sea el mismo dominio: eso es una
# variable de entorno y, si no validara, la factura dejaria de salir entera en
# vez de salir con un campo raro. Ver `services/emisor.py`.
CONDICIONES_RECEPTOR: tuple[str, ...] = (
    "Responsable Inscripto",
    "Monotributista",
    "Exento",
    "Consumidor Final",
)

_CENTAVO = Decimal("0.01")


def redondear(valor: float) -> float:
    """A dos decimales, medio centavo SIEMPRE hacia arriba."""
    return float(Decimal(str(valor)).quantize(_CENTAVO, rounding=ROUND_HALF_UP))


def _centavos(valor: float) -> int:
    """El importe en centavos enteros. Trabajar en enteros es lo que hace que
    las sumas de esta hoja no arrastren error de coma flotante."""
    return int(Decimal(str(valor)).quantize(_CENTAVO, rounding=ROUND_HALF_UP) * 100)


def alicuota_valida(pct: float | None) -> float:
    """Normaliza lo que venga del catalogo. Un producto borrado, o una fila
    anterior a la columna, cae en la general."""
    if pct is None or float(pct) not in ALICUOTAS_VALIDAS:
        return ALICUOTA_POR_DEFECTO
    return float(pct)


@dataclass(frozen=True)
class LineaGravada:
    """Un renglon de la factura. `neto` llega YA redondeado por quien llama.

    Para el portal eso es la columna `subtotal` guardada, que no se recalcula
    (es mas fiable que el calculo, ver el docstring de `services/importes.py`);
    para B2B, `importe_linea()` redondeado.
    """

    producto_nombre: str
    cantidad: float
    precio_unitario: float  # NETO unitario, tal como esta guardado
    neto: float
    iva_pct: float
    # Parte del recargo express que le toca a esta linea. Viaja para que un
    # test pueda pinearlo y para que el bucket sume bien; en el papel NO se
    # imprime por renglon -- el recargo sale como una fila propia con su
    # monto entero, que es lo que el cliente reconoce.
    recargo_prorrateado: float = 0.0

    @property
    def neto_gravado(self) -> float:
        return redondear(self.neto + self.recargo_prorrateado)


@dataclass(frozen=True)
class BucketIva:
    iva_pct: float
    neto_gravado: float
    iva: float


@dataclass(frozen=True)
class Liquidacion:
    lineas: list[LineaGravada]
    buckets: list[BucketIva]  # ordenados por alicuota
    neto_gravado: float  # YA incluye el recargo
    recargo_monto: float
    iva_total: float
    total: float


def prorratear(montos: list[float], a_repartir: float) -> list[float]:
    """Reparte `a_repartir` entre `montos`, en proporcion a cada uno.

    Devuelve centavos enteros cuya suma es EXACTAMENTE `a_repartir`. El sobrante
    que no divide se le da a los de mayor resto fraccionario (resto mayor), que
    es el reparto que menos se aleja de la proporcion exacta.

    Con todos los montos en cero reparte en partes iguales en vez de dividir
    por cero: un pedido entero a precio cero con recargo es raro, pero el
    formulario permite lineas a cero (ver `services/importes.py`).
    """
    n = len(montos)
    if n == 0:
        return []

    objetivo = _centavos(a_repartir)
    if objetivo == 0:
        return [0.0] * n

    pesos = [_centavos(m) for m in montos]
    total = sum(pesos)
    if total == 0:
        pesos = [1] * n
        total = n

    crudo = [objetivo * p / total for p in pesos]
    # floor (no trunc) deja el resto siempre en [0, n), tambien con objetivo
    # negativo, asi que el reparto de abajo cierra la cuenta en los dos signos.
    piso = [int(c // 1) for c in crudo]
    sobrante = objetivo - sum(piso)

    orden = sorted(range(n), key=lambda i: (crudo[i] - piso[i], pesos[i]), reverse=True)
    for k in range(sobrante):
        piso[orden[k % n]] += 1

    return [c / 100 for c in piso]


def liquidar(lineas: list[LineaGravada], recargo_monto: float = 0.0) -> Liquidacion:
    """De los renglones netos a la liquidacion completa del comprobante.

    El recargo express se reparte sobre las lineas y cada parte entra en el
    bucket de la alicuota de SU linea. No es una licencia: el art. 10 de la ley
    de IVA dice que lo que se cobra por financiacion integra el precio neto
    gravado de la operacion, asi que el recargo hereda la mezcla de alicuotas
    del pedido en vez de tener una propia.
    """
    repartos = prorratear([l.neto for l in lineas], recargo_monto)
    lineas = [
        replace(l, recargo_prorrateado=r) for l, r in zip(lineas, repartos)
    ]

    # Agrupado en centavos enteros: sumar floats de dos decimales ya deriva.
    por_alicuota: dict[float, int] = {}
    for l in lineas:
        pct = alicuota_valida(l.iva_pct)
        por_alicuota[pct] = por_alicuota.get(pct, 0) + _centavos(l.neto_gravado)

    buckets = [
        BucketIva(
            iva_pct=pct,
            neto_gravado=cent / 100,
            iva=redondear(cent / 100 * pct / 100),
        )
        for pct, cent in sorted(por_alicuota.items())
    ]

    neto_gravado = sum(c for c in por_alicuota.values()) / 100
    iva_total = redondear(sum(b.iva for b in buckets))

    return Liquidacion(
        lineas=lineas,
        buckets=buckets,
        neto_gravado=neto_gravado,
        recargo_monto=redondear(recargo_monto),
        iva_total=iva_total,
        total=redondear(neto_gravado + iva_total),
    )
