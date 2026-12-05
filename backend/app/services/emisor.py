"""Quien emite la factura, leido del entorno.

**Nada de esto va escrito en el codigo, y el motivo esta documentado en
CLAUDE.md:** este repo es publico en GitHub y lo que se escribe aqui queda en
el historial de git para siempre. Es el mismo criterio que `EMAIL_PANADERO`
(`services/avisos_pedido.py`) y `APP_URL` (`services/email.py`): un getter con
nombre propio, sin valores de negocio escritos a mano.

Se configuran en el panel de Render. Sin configurar, el servicio NO estalla
--igual que `email.py`, un fallo de configuracion no puede tumbar la peticion
que lo origino-- pero `faltantes()` dice cuales faltan y la hoja lo grita en
vez de imprimir una factura que parece completa con el CUIT en blanco. Una
factura que aparenta ser valida sin serlo es peor que una que no sale.

**Ningun campo tiene valor por defecto, ni siquiera la razon social.** Se
probo con "BROT La Panaderia" de respaldo y era peor por dos motivos: en la
hoja queda repetido justo debajo de un logo que ya dice BROT PANADERIA (lo que
el propio `BrotLogo` documenta que no hay que hacer), y sobre todo una factura
lleva la razon social LEGAL, que puede no ser el nombre comercial. Un respaldo
ahi imprime un dato plausible y probablemente equivocado, que es la forma mas
cara de equivocarse: nadie lo revisa. Y `EMISOR_CUIT` no cae a nada jamas por
la misma razon elevada al cuadrado -- un CUIT inventado en un papel que viaja
a un cliente es mucho peor que un hueco visible.
"""

import os

# campo interno -> nombre de la variable de entorno
CLAVES: dict[str, str] = {
    "razon_social": "EMISOR_RAZON_SOCIAL",
    "cuit": "EMISOR_CUIT",
    "domicilio": "EMISOR_DOMICILIO",
    "telefono": "EMISOR_TELEFONO",
    "condicion_iva": "EMISOR_CONDICION_IVA",
    "ingresos_brutos": "EMISOR_INGRESOS_BRUTOS",
    "inicio_actividades": "EMISOR_INICIO_ACTIVIDADES",
}

# Sin estas cuatro, el papel no deberia mandarse a nadie.
# `condicion_iva` esta entre las obligatorias por una razon legal y no
# cosmetica: solo un Responsable Inscripto discrimina IVA en un comprobante.
# Si BROT estuviera en Monotributo, esta factura no corresponderia tal como
# esta hecha, y el dato impreso es lo que deja eso a la vista.
OBLIGATORIAS: tuple[str, ...] = ("razon_social", "cuit", "domicilio", "condicion_iva")

def datos() -> dict[str, str]:
    """Los datos del emisor, ya limpios.

    Devuelve `""` y nunca `None` para que el frontend pueda hacer
    `{campo && ...}` sin comprobar nulos campo por campo.
    """
    return {campo: (os.getenv(var) or "").strip() for campo, var in CLAVES.items()}


def faltantes() -> list[str]:
    """Los NOMBRES DE VARIABLE que faltan, no los de campo.

    Devolver "EMISOR_CUIT" y no "cuit" es deliberado: el que lee esto lo lee
    para ir a cargarlo en Render, y ahi lo que ve son nombres de variable. Es
    el mismo motivo por el que existe `GET /api/diagnostico/correo`: desde
    fuera no se distingue un nombre mal tecleado de un servicio sin reiniciar.
    """
    actuales = datos()
    return [CLAVES[c] for c in OBLIGATORIAS if not actuales.get(c)]
