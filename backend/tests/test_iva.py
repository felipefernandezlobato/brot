"""La aritmetica de la factura, sin base de datos ni HTTP.

Es el modulo con mas riesgo de toda la feature: se equivoca en pesos, en un
papel que el obrador le manda a un cliente. Por eso se prueba aparte y antes
que el endpoint.
"""

import pytest

from app.services.iva import (
    ALICUOTA_POR_DEFECTO,
    LineaGravada,
    alicuota_valida,
    liquidar,
    prorratear,
    redondear,
)


def _linea(nombre, cantidad, precio, iva_pct):
    return LineaGravada(
        producto_nombre=nombre,
        cantidad=cantidad,
        precio_unitario=precio,
        neto=redondear(cantidad * precio),
        iva_pct=iva_pct,
    )


# ─── Redondeo ────────────────────────────────────────────────────────────────


def test_medio_centavo_redondea_hacia_arriba():
    """`round()` de Python es bancario y daria 0,12. En una factura, no."""
    assert redondear(0.125) == 0.13
    assert redondear(2.675) == 2.68
    assert round(0.125, 2) == 0.12, "si esto cambia, el motivo de redondear() se fue"


# ─── Prorrateo del recargo ───────────────────────────────────────────────────


def test_el_prorrateo_suma_exactamente_lo_repartido():
    """El invariante duro: ni se pierde ni se inventa un centavo."""
    for montos, recargo in [
        ([100.0, 100.0, 100.0], 0.03),
        ([100.0, 100.0, 100.0], 100.0),
        ([1.0, 2.0, 3.0, 4.0], 7.77),
        ([26640.0, 10000.0], 1832.0),
        ([0.0, 0.0, 0.0], 10.0),  # todo a cero: reparto en partes iguales
    ]:
        repartos = prorratear(montos, recargo)
        assert len(repartos) == len(montos)
        assert redondear(sum(repartos)) == recargo, f"{montos} / {recargo}"


def test_el_prorrateo_es_proporcional():
    """El doble de neto se lleva el doble de recargo."""
    a, b = prorratear([100.0, 200.0], 30.0)
    assert (a, b) == (10.0, 20.0)


def test_el_centavo_que_no_divide_va_al_de_mayor_resto():
    """3 centavos entre 2 lineas iguales: 0,02 y 0,01, nunca 0,015."""
    repartos = prorratear([50.0, 50.0], 0.03)
    assert sorted(repartos) == [0.01, 0.02]


def test_sin_lineas_no_estalla():
    assert prorratear([], 10.0) == []


# ─── Alicuotas ───────────────────────────────────────────────────────────────


def test_una_alicuota_desconocida_cae_en_la_general():
    """Equivocarse hacia el 21 es el lado barato: nunca se cobra IVA de menos."""
    assert alicuota_valida(None) == ALICUOTA_POR_DEFECTO == 21.0
    assert alicuota_valida(17.5) == 21.0
    assert alicuota_valida(10.5) == 10.5
    assert alicuota_valida(0.0) == 0.0


# ─── Liquidacion ─────────────────────────────────────────────────────────────


def test_el_iva_del_bucket_se_reproduce_con_una_calculadora():
    """La propiedad que justifica redondear por bucket y no por linea.

    Un contador divide el IVA por el neto y tiene que dar la tasa clavada.
    """
    liq = liquidar([
        _linea("Pan Blanco 1kg", 7, 1590.0, 10.5),
        _linea("Medialunas", 24, 1110.0, 21.0),
        _linea("Barra Blanca 350g", 13, 570.0, 10.5),
    ])

    assert [b.iva_pct for b in liq.buckets] == [10.5, 21.0]
    for b in liq.buckets:
        assert b.iva == redondear(b.neto_gravado * b.iva_pct / 100)

    assert liq.iva_total == redondear(sum(b.iva for b in liq.buckets))
    assert liq.total == redondear(liq.neto_gravado + liq.iva_total)


def test_una_sola_alicuota_no_genera_dos_buckets():
    liq = liquidar([
        _linea("Pan Blanco 1kg", 2, 1590.0, 10.5),
        _linea("Pan Integral 1kg", 1, 2550.0, 10.5),
    ])
    assert len(liq.buckets) == 1
    assert liq.buckets[0].neto_gravado == 5730.0
    assert liq.buckets[0].iva == 601.65


def test_el_neto_de_la_liquidacion_es_la_suma_de_las_lineas():
    """El ancla: la factura suma IVA encima, no reprecia nada."""
    lineas = [
        _linea("Medialunas", 24, 1110.0, 21.0),
        _linea("Pan Blanco 1kg", 7, 1590.0, 10.5),
    ]
    liq = liquidar(lineas)
    assert liq.neto_gravado == redondear(sum(l.neto for l in lineas))
    assert liq.recargo_monto == 0.0


def test_el_recargo_express_hereda_la_mezcla_de_alicuotas():
    """Art. 10 de la ley de IVA: lo cobrado por financiacion integra el precio
    neto gravado. O sea que la parte del recargo que cae sobre el pan tributa
    al 10,5 y la que cae sobre la bolleria al 21."""
    liq = liquidar(
        [
            _linea("Pan Blanco 1kg", 10, 1000.0, 10.5),  # 10.000 neto
            _linea("Medialunas", 10, 1000.0, 21.0),      # 10.000 neto
        ],
        recargo_monto=1000.0,
    )

    # Mitad y mitad, porque los netos son iguales.
    assert [l.recargo_prorrateado for l in liq.lineas] == [500.0, 500.0]
    assert redondear(sum(l.recargo_prorrateado for l in liq.lineas)) == 1000.0

    por_pct = {b.iva_pct: b for b in liq.buckets}
    assert por_pct[10.5].neto_gravado == 10500.0
    assert por_pct[21.0].neto_gravado == 10500.0
    assert por_pct[10.5].iva == 1102.5
    assert por_pct[21.0].iva == 2205.0

    # El neto incluye el recargo entero.
    assert liq.neto_gravado == 21000.0
    assert liq.total == redondear(21000.0 + liq.iva_total)


def test_el_recargo_se_reparte_en_proporcion_al_neto():
    liq = liquidar(
        [
            _linea("Pan", 1, 30000.0, 10.5),
            _linea("Medialunas", 1, 10000.0, 21.0),
        ],
        recargo_monto=400.0,
    )
    assert [l.recargo_prorrateado for l in liq.lineas] == [300.0, 100.0]


def test_la_linea_no_tiene_iva_propio():
    """Dos verdades que difieren en centavos es peor que una sola.

    Si alguien agrega `LineaGravada.iva`, este test se entera.
    """
    linea = _linea("Medialunas", 1, 100.0, 21.0)
    assert not hasattr(linea, "iva")


def test_un_pedido_vacio_liquida_en_cero():
    liq = liquidar([])
    assert liq.buckets == []
    assert (liq.neto_gravado, liq.iva_total, liq.total) == (0.0, 0.0, 0.0)
