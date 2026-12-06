"""Los datos fiscales de un cliente: validarlos, normalizarlos y saber si estan.

Un solo sitio para las dos puertas que los escriben -- el portal
(`PUT /api/auth/cliente/me`) y el obrador (`PUT /api/clientes-b2b/{id}`) --
para que un CUIT no se pueda guardar bien por una y mal por la otra.

**Por que esto y no un `field_validator` de Pydantic**, que seria lo natural:
el mensaje tiene que llegarle legible a un cliente de la panaderia, y ninguno
de los dos clientes de API lo consigue con un 422 de Pydantic.
`apiClienteFetch` junta los `msg` crudos, que salen en ingles y con el prefijo
"Value error, " pegado delante; `apiFetch` (el del obrador) ni siquiera parsea
la lista, asi que mostraria el JSON entero en un toast. Los dos SI muestran
tal cual un `detail` de tipo string, que es lo que hace `cambiar-password` y
por el mismo motivo. Asi que la validacion vive aqui y lanza su propio 422 en
castellano.

Levantar `HTTPException` desde un servicio no es nuevo en este proyecto:
`services/comprobantes.py::cargar_registro` ya lo hace.
"""

from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import ClienteB2B
from app.services import cuit as cuit_svc
from app.services.iva import CONDICIONES_RECEPTOR

# El largo de la columna, para dar un 422 en castellano en vez de dejar que
# Postgres tire un DataError (un 500 opaco que no dice ni que campo fue).
# SQLite no recorta ni se queja, asi que esto NO lo atrapan los tests sin el
# chequeo explicito: la diferencia aparece recien en produccion.
LARGOS: dict[str, int] = {
    "razon_social": 200,
    "telefono": 50,
    "domicilio_fiscal": 2000,  # columna Text, pero un campo libre sin tope invita a pegar un PDF
}


def _texto(valor: Any) -> Optional[str]:
    """Recorta, y convierte el vacio en None.

    Guardar `""` y guardar `NULL` significan lo mismo para quien lee, pero
    hacen que cualquier chequeo de "esta cargado" tenga que mirar las dos
    cosas. Se normaliza aqui, una vez.
    """
    if valor is None:
        return None
    limpio = str(valor).strip()
    return limpio or None


def _largo_ok(clave: str, valor: Optional[str]) -> Optional[str]:
    tope = LARGOS[clave]
    if valor is not None and len(valor) > tope:
        raise HTTPException(
            status_code=422,
            detail=f"El campo «{clave.replace('_', ' ')}» no puede pasar de {tope} caracteres.",
        )
    return valor


def _cuit_libre(
    db: Session, valor: str, excluir_id: Optional[int], revelar_nombre: bool
) -> None:
    """409 si otro cliente ya tiene ese CUIT.

    Las fichas duplicadas son un problema recurrente y documentado en este
    proyecto (Creme 2026-10-20, Kiosco Gabo 2026-11-12), y el CUIT es la unica
    clave de verdad que tienen: atrapar el choque al tipearlo cuesta una
    consulta y ahorra una fusion a mano semanas despues.

    Compara ya normalizado contra la columna, que tambien se guarda
    normalizada, asi que "20-12345678-6" y "20123456786" chocan entre si.

    **El nombre del otro cliente solo se dice cuando pregunta el obrador.**
    Esta funcion la alcanzan las dos puertas, y desde el portal el mensaje
    seria un oraculo: cualquier cliente podria ir probando CUIT y sacar la
    lista de a quien le vende BROT. Es el mismo criterio por el que
    `/recuperar` responde siempre igual exista o no la cuenta.
    """
    q = db.query(ClienteB2B).filter(ClienteB2B.cuit == valor)
    if excluir_id is not None:
        q = q.filter(ClienteB2B.id != excluir_id)
    otro = q.first()
    if not otro:
        return
    if revelar_nombre:
        raise HTTPException(
            status_code=409,
            detail=f"Ese CUIT ya lo tiene otro cliente ({otro.nombre}).",
        )
    raise HTTPException(
        status_code=409,
        detail="Ese CUIT ya está registrado. Escribinos y lo resolvemos.",
    )


def normalizar(
    db: Session,
    campos: dict,
    cliente_id: Optional[int] = None,
    revelar_nombre: bool = False,
) -> dict:
    """Valida y normaliza los campos fiscales que vengan en `campos`.

    Devuelve un dict nuevo listo para `setattr`. Solo toca las claves
    presentes: un campo que no viajo en el PUT no se modifica, que es el
    contrato de `exclude_unset` que ya usan los dos endpoints.

    `revelar_nombre` lo pone en True solo el obrador: ver `_cuit_libre`.
    """
    salida = dict(campos)

    for clave in ("razon_social", "domicilio_fiscal", "telefono"):
        if clave in salida:
            salida[clave] = _largo_ok(clave, _texto(salida[clave]))

    if "condicion_iva" in salida:
        valor = _texto(salida["condicion_iva"])
        if valor is not None and valor not in CONDICIONES_RECEPTOR:
            validas = ", ".join(CONDICIONES_RECEPTOR)
            raise HTTPException(
                status_code=422,
                detail=f"Condicion frente al IVA invalida. Las validas son: {validas}.",
            )
        salida["condicion_iva"] = valor

    if "cuit" in salida:
        crudo = salida["cuit"]
        if not cuit_svc.es_valido(crudo):
            raise HTTPException(
                status_code=422,
                detail=(
                    "El CUIT no es válido. Revisá que tenga 11 dígitos y que "
                    "esté bien copiado, por ejemplo 30-12345678-9."
                ),
            )
        valor = cuit_svc.normalizar(crudo) or None
        if valor is not None:
            _cuit_libre(db, valor, cliente_id, revelar_nombre)
        salida["cuit"] = valor

    return salida


def estan_completos(cliente: ClienteB2B) -> bool:
    """Si la factura de este cliente saldria con sus datos legales.

    **CUIT + condicion + algun domicilio, y nada mas.** `telefono` queda fuera
    porque casi nadie lo tiene cargado y dejaria el aviso encendido para
    siempre, que es como se le enseña a la gente a ignorarlo. `razon_social`
    tampoco: cae a `nombre`, y para "Salvador Market" eso puede ser
    exactamente lo correcto, asi que marcarlo como incompleto seria mentir.

    El domicilio vale tanto el fiscal como el de entrega, porque la factura
    tambien cae de uno al otro.
    """
    return bool(
        cliente.cuit
        and cliente.condicion_iva
        and (cliente.domicilio_fiscal or cliente.direccion)
    )
