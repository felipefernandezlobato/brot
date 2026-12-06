"""El validador de CUIT, sin base de datos.

**Ningun CUIT de aqui es real.** Son todos sinteticos, construidos para que el
digito verificador cierre. El de BROT vive en `EMISOR_CUIT`, una variable de
entorno, justamente porque este repo es publico; meterlo en un fixture lo
meteria en el historial de git para siempre, que es lo que esa decision evita.
"""

import pytest

from app.services.cuit import es_valido, normalizar

def test_un_cuit_bien_formado_pasa():
    assert es_valido("20-12345678-6")


def test_cambiar_un_digito_lo_invalida():
    assert not es_valido("20-12345678-5")


def test_el_verificador_es_lo_que_se_comprueba_no_la_longitud():
    # Mismos 11 digitos, ultimo distinto: solo uno puede ser valido.
    validos = [d for d in "0123456789" if es_valido(f"20-12345678-{d}")]
    assert validos == ["6"]


@pytest.mark.parametrize(
    "escrito",
    ["20-12345678-6", "20123456786", "20 12345678 6", " 20.12345678.6 "],
)
def test_todos_los_formatos_normalizan_igual(escrito):
    """Se guarda una sola forma.

    Si no, la misma empresa queda escrita de tres maneras segun quien la tipeo
    y la factura sale distinta cada vez.
    """
    assert normalizar(escrito) == "20-12345678-6"
    assert es_valido(escrito)


def test_vacio_es_valido_porque_el_campo_es_opcional():
    """Lo que se rechaza es un CUIT tipeado y mal, no la ausencia."""
    for vacio in ["", "   ", None]:
        assert es_valido(vacio)
        assert normalizar(vacio) == ""


def test_menos_de_once_digitos_no_pasa():
    assert not es_valido("20-1234567-6")


def test_mas_de_once_digitos_no_pasa():
    assert not es_valido("20-123456789-6")


def test_letras_no_pasan():
    assert not es_valido("20-ABCDEFGH-6")


def test_texto_sin_ningun_digito_se_rechaza_no_se_trata_como_vacio():
    """Escribir "no tengo" NO es dejar el campo vacio.

    Si se tratara como ausencia se guardaria en blanco sin decir nada y el
    cliente se quedaria creyendo que lo cargo. La ausencia es que no haya
    escrito nada, no que lo escrito no tenga digitos.
    """
    assert not es_valido("hola")
    assert not es_valido("no tengo")
    assert not es_valido("-")


def test_resto_cero_da_verificador_cero():
    """Primera de las dos ramas raras del modulo 11.

    `11 - (suma % 11)` da 11 cuando el resto es 0, y 11 no es un digito. La
    convencion es 0. Casi todas las implementaciones de internet se comen este
    caso; el ejemplo esta sacado de un barrido real sobre el algoritmo.
    """
    assert es_valido("30-00000009-0") is True
    assert not es_valido("30-00000009-1")


def test_resto_uno_da_verificador_nueve():
    """Segunda rama rara: resto 1 daria 10, que tampoco es un digito -> 9."""
    assert es_valido("30-00000004-9") is True
    assert not es_valido("30-00000004-1")


def test_normalizar_no_inventa_guiones_en_algo_que_no_mide_once():
    """Un valor invalido se devuelve limpio pero sin formato: ponerle guiones
    de CUIT a algo que no lo es lo disfraza de valido en la pantalla."""
    assert normalizar("123") == "123"
