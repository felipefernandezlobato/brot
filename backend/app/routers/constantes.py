"""Listas cerradas que el navegador necesita para armar un desplegable.

**Sin autenticar, a proposito.** Son constantes del dominio, no datos de
nadie: no dicen quien es cliente, cuanto se vende ni cuanto cuesta nada. Y las
dos pantallas que las piden llevan tokens distintos -- `/entregas/clientes` el
del empleado, `/cliente/cuenta` el del cliente -- asi que gatearlo obligaria a
duplicar el endpoint o a elegir una de las dos.

Existe para que la lista viva una sola vez. Antes `CONDICIONES_IVA` era una
constante de JavaScript dentro de `entregas/clientes/page.tsx`, y el portal
habria necesitado una segunda copia: exactamente el fallo de
`EstadoPedidoBadge` (ver CLAUDE.md, 2026-10-20), donde dos copias de la lista
de estados tenian la lista equivocada y estuvo roto en vivo por los dos lados.
Mismo motivo por el que los dias de entrega viajan en
`GET /api/cliente/pedidos/config`.
"""

from fastapi import APIRouter

from app.services.iva import CONDICIONES_RECEPTOR

router = APIRouter(prefix="/api/constantes", tags=["constantes"])


@router.get("/condiciones-iva", response_model=list[str])
def condiciones_iva() -> list[str]:
    """Las condiciones frente al IVA que puede tener un RECEPTOR de factura.

    El backend las valida contra esta misma tupla
    (`services/datos_fiscales.py`), asi que esconder una opcion en la pantalla
    y mandarla por API no sirve de nada.
    """
    return list(CONDICIONES_RECEPTOR)
