"""El payload de la factura imprimible.

Compone tres piezas y no calcula ningun importe por su cuenta:
  `comprobantes`  a quien, que lleva, con que numero  (compartido con el remito)
  `iva`           cuanto, con el redondeo y el prorrateo
  `emisor`        de parte de quien

**Los precios guardados son NETOS** (decision de Felipe, 2026-12-05): la
factura les suma IVA encima. Eso hace que su total sea MAS ALTO que el que
muestra el resto de la app para el mismo pedido, que sigue siendo el neto.

Dos fuentes de plata distintas segun el canal, y la diferencia no es un
descuido que haya que uniformar:
  - `EntregaB2B` no guarda su total en ninguna columna: se suma linea a linea
    con `services/importes.py`, que es LA definicion de esa multiplicacion en
    todo el proyecto (hubo cinco copias a mano; no escribir una sexta).
  - `PedidoCliente` si lo guarda, y su `total` YA incluye `recargo_monto`. Sus
    lineas guardan `subtotal`, que se usa tal cual: recalcularlo seria
    desconfiar de un dato mas fiable que el calculo.

**La factura no reprecia nada.** El invariante que lo ata, con test propio:
`totales.neto_gravado` da EXACTAMENTE `PedidoCliente.total` para el portal y
`total_entrega(entrega)` para B2B. Si la factura y la ficha del cliente
discrepan en un peso, el sistema pierde credibilidad entero.
"""

from sqlalchemy.orm import Session

from app.models import EntregaB2B
from app.services import emisor as emisor_svc
from app.services.comprobantes import (
    cargar_registro,
    numero_comprobante,
    productos_de_lineas,
)
from app.services.importes import importe_linea
from app.services.iva import LineaGravada, alicuota_valida, liquidar, redondear


def alicuota_de_linea(linea, producto) -> float:
    """La alicuota que le corresponde a este renglon.

    Hoy es, simplemente, la del producto. Existe igual como funcion de una
    linea porque es el UNICO punto a tocar el dia que la alicuota se congele
    en la linea, como ya se congelan el precio (`precio_unitario_snapshot`),
    el costo (`costo_unitario_snapshot`) y el recargo (`recargo_pct`):
    entonces seria `linea.iva_pct_snapshot or producto.iva_pct` y nada mas se
    moveria. Hace falta el dia que ARCA cambie una tasa o que Felipe
    reclasifique un producto: sin snapshot, reimprimir una factura vieja
    produce un documento distinto del que el cliente tiene en la mano.
    """
    return alicuota_valida(getattr(producto, "iva_pct", None) if producto else None)


def _legal(cliente, campo_legal: str, campo_interno: str) -> str:
    """El dato legal del cliente, cayendo al interno cuando no lo dio.

    Las dos columnas legales (`razon_social`, `domicilio_fiscal`) nacieron
    vacias y se llenan solas segun el cliente entra al portal, asi que la
    caida no es un caso raro: es el estado inicial de todas las fichas. Caer
    al interno es mejor que imprimir un hueco, y para muchos clientes el
    interno ya es el dato correcto.
    """
    if not cliente:
        return ""
    return (getattr(cliente, campo_legal, None) or getattr(cliente, campo_interno, None) or "")


def construir_factura(db: Session, tipo: str, registro_id: int) -> dict:
    registro, cliente = cargar_registro(db, tipo, registro_id)
    # Antes que nada: reservar el numero hace commit, y un commit expira los
    # objetos ya cargados. Mismo orden que en `get_remito`, por lo mismo.
    numero = numero_comprobante(db, tipo, registro_id, "factura")
    productos = productos_de_lineas(db, registro.lineas)
    es_b2b = isinstance(registro, EntregaB2B)

    lineas: list[LineaGravada] = []
    for l in registro.lineas:
        producto = productos.get(l.producto_id)
        if es_b2b:
            precio = l.precio_unitario or 0
            neto = redondear(importe_linea(l))
        else:
            precio = l.precio_unitario_snapshot
            neto = redondear(l.subtotal)
        lineas.append(
            LineaGravada(
                producto_nombre=producto.nombre if producto else f"#{l.producto_id}",
                cantidad=l.cantidad,
                precio_unitario=precio,
                neto=neto,
                iva_pct=alicuota_de_linea(l, producto),
            )
        )

    recargo_monto = 0.0 if es_b2b else (registro.recargo_monto or 0.0)
    recargo_pct = 0.0 if es_b2b else (registro.recargo_pct or 0.0)
    liq = liquidar(lineas, recargo_monto)

    entregado = registro.estado == "entregado"

    return {
        "comprobante": {
            # El MISMO numero que el remito del mismo registro, por
            # construccion y no por coincidencia: los dos salen de la misma
            # fila de `Comprobante` y solo cambia la letra del final (F / R).
            # Ver services/comprobantes.py.
            "numero": numero,
            # El numero del OTRO papel del mismo hecho. Lo usa el pie para
            # decir a que entrega corresponde esta factura: con la letra al
            # final, "de la entrega N° 0001F" se apuntaria a si misma. Se
            # pide al servicio en vez de derivarlo quitandole la F en el
            # navegador, que es como se acaban teniendo dos definiciones del
            # numero.
            "numero_remito": numero_comprobante(db, tipo, registro_id, "remito"),
            "tipo": tipo,
            "registro_id": registro_id,
            # Un pedido que todavia no salio se emite igual, rotulado PROFORMA
            # (Felipe, 2026-12-05): a veces la factura viaja con la mercaderia,
            # igual que el remito.
            "etiqueta": "Factura" if entregado else "Proforma",
            "estado": registro.estado,
            # La fecha de ENTREGA, nunca `date.today()`. Con "hoy", reimprimir
            # la misma factura la semana que viene daria un documento distinto
            # con el mismo numero, y es un papel que el cliente ya tiene. Si
            # algun dia hace falta una fecha de emision propia y distinta,
            # tiene que ser una COLUMNA guardada, por el mismo razonamiento que
            # `precio_unitario_snapshot`. No lo "arregles" a today().
            "fecha_emision": str(registro.fecha_entrega),
            "fecha_entrega": str(registro.fecha_entrega),
        },
        "emisor": emisor_svc.datos(),
        # El receptor va con sus datos LEGALES, cayendo a los internos cuando
        # no los dio. `razon_social` antes que `nombre` porque este ultimo es
        # el apodo del obrador ("Creme"), y `domicilio_fiscal` antes que
        # `direccion` porque esa es la de ENTREGA.
        #
        # Se leen EN VIVO, no congelados en el comprobante: si el cliente
        # corrige su CUIT despues de recibir una factura, reimprimirla da un
        # papel distinto del que tiene en la mano. Decision tomada con el
        # coste a la vista (2026-12-06) porque todavia no se emitio ninguna
        # factura; el snapshot va junto con la integracion real de ARCA, que
        # necesita una tabla de comprobantes igual. Mismo razonamiento que el
        # docstring de `alicuota_de_linea`, ahi todavia pendiente.
        "receptor": {
            "nombre": _legal(cliente, "razon_social", "nombre"),
            "es_apodo": bool(cliente and not cliente.razon_social),
            "domicilio": _legal(cliente, "domicilio_fiscal", "direccion"),
            "telefono": (cliente.telefono if cliente else None) or "",
            "cuit": (cliente.cuit if cliente else None) or "",
            "condicion_iva": (cliente.condicion_iva if cliente else None) or "",
        },
        "lineas": [
            {
                "producto_nombre": l.producto_nombre,
                "cantidad": l.cantidad,
                "precio_unitario": l.precio_unitario,
                "neto": l.neto,
                "iva_pct": l.iva_pct,
                "recargo_prorrateado": l.recargo_prorrateado,
            }
            for l in liq.lineas
        ],
        "recargo": {
            "pct": recargo_pct,
            "monto": liq.recargo_monto,
            "etiqueta": f"Recargo por pedido express ({recargo_pct:g}%)",
        },
        # Una LISTA de buckets y no dos campos fijos: una tercera alicuota no
        # cambia la forma del payload ni del componente que lo pinta.
        "iva": [
            {"iva_pct": b.iva_pct, "neto_gravado": b.neto_gravado, "iva": b.iva}
            for b in liq.buckets
        ],
        "totales": {
            "neto_gravado": liq.neto_gravado,
            "iva_total": liq.iva_total,
            "total": liq.total,
        },
        "notas": registro.notas,
        # Mismo patron que `cuenta_de_cliente` y `resumen_mensual`: lo que el
        # papel no puede afirmar viaja dicho, para que la hoja lo muestre en
        # vez de imprimir un hueco mudo.
        "advertencias": {
            "emisor_incompleto": emisor_svc.faltantes(),
            "receptor_sin_cuit": not (cliente and cliente.cuit),
            "no_entregado": not entregado,
        },
    }
