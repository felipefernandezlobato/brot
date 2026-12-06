"""Validacion y normalizacion de CUIT. Puro, sin ORM.

Mismo criterio que `services/iva.py`: aritmetica sola, testeable sin base de
datos (`tests/test_cuit.py`).

**El dato lo tipea el cliente, no el obrador.** Un CUIT mal escrito en una
factura es un problema de verdad y el digito verificador lo atrapa gratis.
Solo atrapa errores de tipeo: que el numero sea del cliente que dice ser no lo
puede saber nadie sin consultar a ARCA, que es otra cosa y no esta hecha.

**No se valida el prefijo** (20, 23, 24, 27, 30, 33, 34...). Esa tabla cambia
con el tiempo y rechazar un CUIT real por tenerla vieja es peor que aceptar uno
con prefijo raro: el verificador ya filtra el 90% de los errores de tipeo, y
ese 10% restante lo ve una persona al leer la factura.
"""

# Pesos del modulo 11, en el orden de los diez primeros digitos.
PESOS: tuple[int, ...] = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)

LARGO = 11


def _digitos(texto: str | None) -> str:
    return "".join(c for c in (texto or "") if c.isdigit())


def normalizar(texto: str | None) -> str:
    """Devuelve el CUIT como `XX-XXXXXXXX-X`, o el vacio si no hay nada.

    Se guarda una sola forma para que "20123456786", "20-12345678-6" y
    "20 12345678 6" no acaben siendo tres filas distintas de la misma empresa
    ni tres facturas con formatos distintos.

    El CUIT de los ejemplos de este modulo es inventado (pasa el verificador,
    como cualquier ejemplo util). **El de BROT no se escribe en el codigo**:
    vive en `EMISOR_CUIT`, y este repo es publico -- lo que entra una vez en
    git se queda ahi para siempre.

    Lo que no mide 11 digitos se devuelve limpio pero **sin guiones**: ponerle
    formato de CUIT a algo que no lo es lo disfraza de valido en la pantalla.
    """
    d = _digitos(texto)
    if len(d) != LARGO:
        return d
    return f"{d[:2]}-{d[2:10]}-{d[10]}"


def verificador(diez: str) -> int:
    """El digito verificador que le corresponde a los diez primeros.

    Las dos ramas raras: `11 - resto` da 11 cuando el resto es 0 y 10 cuando es
    1, y ninguno de los dos es un digito. La convencion es 0 y 9. Son los casos
    que casi todas las implementaciones sueltas por internet se comen, y los dos
    ocurren de verdad -- hay un test con un ejemplo de cada uno.
    """
    resto = sum(int(c) * p for c, p in zip(diez, PESOS)) % 11
    if resto == 0:
        return 0
    if resto == 1:
        return 9
    return 11 - resto


def es_valido(texto: str | None) -> bool:
    """Vacio es valido: el campo es opcional.

    Lo que se rechaza es un CUIT *tipeado y mal*, no la ausencia. La factura ya
    avisa aparte cuando falta (`advertencias.receptor_sin_cuit`), que es un
    aviso distinto de "esto que escribiste no es un CUIT".

    **Ausencia es que no haya escrito nada**, no que lo escrito no tenga
    digitos. Un "no tengo" en la casilla tiene que dar error: si se tratara
    como vacio se guardaria en blanco y el cliente se quedaria pensando que lo
    cargo. Por eso se mira el texto pelado antes que los digitos.
    """
    if not (texto or "").strip():
        return True
    d = _digitos(texto)
    if len(d) != LARGO:
        return False
    return verificador(d[:10]) == int(d[10])
