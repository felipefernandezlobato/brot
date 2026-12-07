"""One-off: las pizzas de Salvador Market del 18/11 en adelante eran GRANDES (2026-12-07).

Felipe, 07/12: *"las pizzas de Salvador Market del 18 de nov para delante son
todo pizzas grandes"*, y confirmando el corte: *"las de antes del 18 eran
chicas, y despues son grandes"*. Son **10 unidades en 3 pedidos del portal**:
29 y 30 (21/11, 1 + 3 u) y 33 (25/11, 6 u). Despues del 25/11 no volvio a
pedir pizza, asi que no hay mas.

Se ajustan **stock y precio** (lo eligio Felipe): la linea pasa a Pizza Grande
30cm 500g, el precio de 1.010 a 1.550 y el costo congelado de 335,46 a 516,09.
Facturacion de noviembre: **+$5.400**.

POR QUE NO SE USA EL CAMINO NORMAL (revertir -> editar -> reaplicar)
--------------------------------------------------------------------
Es el camino sancionado para editar un pedido entregado, y aqui es
DESTRUCTIVO. Revertir un pedido lo revierte ENTERO, y los pedidos 30 y 33
llevan ademas Barra Blanca, Pan Lomo, Medialunas, Ensaimadas, Palmerita y Pan
500g Integral -- **los seis con conteo fisico del 06/12**, posterior a la
entrega. `_restaurar_lotes` reactivaria lotes que ese conteo ya barrio y la
estanteria se mueve sola: es el incidente del 13/10 otra vez.

Asi que se toca **un solo movimiento por pedido**, igual que
`corregir_manteca_laminado_hojaldre.py`: retag a `:rev` + compensacion sobre
el movimiento de la pizza, y nada mas. El resto de cada pedido no se entera.

...PERO AQUI LOS LOTES SI SE TOCAN, Y ESO ES LO CORRECTO
---------------------------------------------------------
Es la diferencia con el caso de la manteca, que fue solo-ledger. **Pizza Chica
no tiene ningun conteo manual posterior** (el ultimo es del 12/11, y las
entregas son del 21 y 25), asi que no hay ningun conteo que haya absorbido
esta salida: devolverla a sus lotes es exacto, no inventa nada. Pizza Grande
tampoco se conto nunca. Por eso NO se usa `NOTA_SIN_LOTES`: aqui si hay efecto
fisico que corregir, y marcarlo como solo-ledger dejaria la estanteria mintiendo.

Los tres movimientos vivos tienen sus filas `ConsumoFifoDetalle`, comprobado
antes de escribir, asi que `_restaurar_lotes` devuelve a los lotes exactos y
nunca entra en su rama de "fabricar un lote nuevo" -- que es la que crea un
lote activo y backdateado que ningun conteo puede barrer.

QUE PASA CON LOS SALDOS, Y POR QUE LOS NEGATIVOS ESTAN BIEN
-------------------------------------------------------------
    Pizza Chica Cocinado    -13  ->   -3   (+10, vuelven a sus lotes)
    Pizza Grande Cocinado     0  ->  -10   (lote de ajuste sintetico)

El -10 de la grande **es la respuesta correcta, no un error**: se vendieron 10
pizzas grandes que nunca se registraron como producidas. Y el -13 de la chica
venia de antes: desde el 01/11 hay UNA sola produccion de pizza terminada (15
u el 16/11) contra tres lotes de masa amasados (15, 20 y 27/11). Eso es
produccion sin registrar, el mismo agujero que este repo ya anota para el pan,
y **este script no lo arregla ni pretende**: mueve 10 unidades de una fila a
otra, no inventa produccion.

LO QUE ESTE SCRIPT NO HACE: LA MASA
-------------------------------------
Reclasificar la VENTA no cambia el consumo de masa, y es lo primero que uno
asume que si. El consumo de masa lo escribe el registro de PRODUCCION
(`producir_producto`), no la entrega -- la entrega solo descuenta producto
terminado del congelador. Como estas pizzas nunca se registraron como
producidas, nunca descontaron masa, y cambiarles la etiqueta sigue sin
descontarla. Ajustar la masa es registrar la produccion que falta, que es otra
operacion y con otro riesgo.

    DATABASE_URL=... python scripts/reclasificar_pizzas_salvador_market.py
    DATABASE_URL=... python scripts/reclasificar_pizzas_salvador_market.py --apply
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    ConsumoFifoDetalle,
    MovimientoStock,
    PedidoCliente,
    ProductoCatalogo,
    ProductoCongelado,
    StockCongelado,
)
from app.routers.entregas_b2b import _snapshot_costos  # noqa: E402
from app.services.stock import (  # noqa: E402
    _restaurar_lotes,
    deducir_congelado_por_catalogo,
    es_conteo_manual,
    get_saldo_congelado,
    get_saldos_congelado,
    registrar_movimiento,
)

PEDIDOS = (29, 30, 33)
CAT_CHICA, CAT_GRANDE = 20, 29
PC_CHICA, PC_GRANDE = 20, 53
PRECIO_GRANDE = 1550.0
UNIDADES_ESPERADAS = 10
SNAPSHOT = Path(__file__).resolve().parent / "snapshot_pizzas_salvador_market.json"


def tabla_stock(db) -> dict[str, list]:
    return {
        str(s.id): [s.cantidad, s.cantidad_original, s.is_active,
                    s.producto_congelado_id, str(s.fecha_entrada)]
        for s in db.query(StockCongelado).all()
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        grande_cat = db.get(ProductoCatalogo, CAT_GRANDE)
        if not grande_cat or "Grande" not in grande_cat.nombre:
            print(f"  ABORTADO: el catalogo {CAT_GRANDE} no es la Pizza Grande.")
            sys.exit(1)
        if abs(grande_cat.precio - PRECIO_GRANDE) > 0.01:
            print(f"  ABORTADO: la Pizza Grande vale {grande_cat.precio} en el "
                  f"catalogo y el script asume {PRECIO_GRANDE}.")
            sys.exit(1)

        # Ningun conteo manual posterior a la entrega: es la condicion que
        # permite devolver a los lotes en vez de hacerlo solo-ledger.
        plan = []
        for pid in PEDIDOS:
            p = db.get(PedidoCliente, pid)
            if not p or p.estado != "entregado":
                print(f"  ABORTADO: el pedido {pid} no existe o no esta entregado.")
                sys.exit(1)
            lineas = [l for l in p.lineas if l.producto_id == CAT_CHICA]
            if len(lineas) != 1:
                print(f"  ABORTADO: el pedido {pid} tiene {len(lineas)} lineas de "
                      "Pizza Chica y se esperaba 1.")
                sys.exit(1)
            movs = [m for m in db.query(MovimientoStock).filter(
                        MovimientoStock.referencia_origen.like(f"pedido_portal:{pid}:%"),
                        MovimientoStock.referencia_producto_id == PC_CHICA).all()
                    if not m.referencia_origen.endswith(":rev")]
            if len(movs) != 1:
                print(f"  ABORTADO: el pedido {pid} tiene {len(movs)} movimientos "
                      "vivos de Pizza Chica y se esperaba 1.")
                sys.exit(1)
            mov = movs[0]
            if abs(-mov.cantidad - lineas[0].cantidad) > 1e-9:
                print(f"  ABORTADO: pedido {pid}: el movimiento descuenta "
                      f"{-mov.cantidad} y la linea dice {lineas[0].cantidad}.")
                sys.exit(1)
            if not db.query(ConsumoFifoDetalle).filter(
                    ConsumoFifoDetalle.movimiento_stock_id == mov.id).count():
                print(f"  ABORTADO: el movimiento {mov.id} no tiene detalle FIFO; "
                      "_restaurar_lotes fabricaria un lote nuevo backdateado.")
                sys.exit(1)
            plan.append((p, lineas[0], mov))

        for pc_id, etq in ((PC_CHICA, "Pizza Chica"), (PC_GRANDE, "Pizza Grande")):
            conteos = [s.fecha_entrada for s in db.query(StockCongelado).filter(
                StockCongelado.producto_congelado_id == pc_id).all()
                if es_conteo_manual("congelado", s.notas)]
            for p, _, _ in plan:
                posteriores = [c for c in conteos if c > p.fecha_entrega]
                if posteriores:
                    print(f"  ABORTADO: {etq} tiene un conteo del {min(posteriores)}, "
                          f"posterior al pedido {p.id} ({p.fecha_entrega}). Tocar los "
                          "lotes inflaria la estanteria; haria falta la via solo-ledger.")
                    sys.exit(1)

        unidades = sum(l.cantidad for _, l, _ in plan)
        if abs(unidades - UNIDADES_ESPERADAS) > 1e-9:
            print(f"  ABORTADO: son {unidades} unidades y se esperaban "
                  f"{UNIDADES_ESPERADAS}.")
            sys.exit(1)

        antes = get_saldos_congelado(db)
        delta_facturacion = sum(
            l.cantidad * (PRECIO_GRANDE - l.precio_unitario_snapshot) for _, l, _ in plan)

        print("APLICANDO" if args.apply else "DRY RUN")
        for p, l, mov in plan:
            nuevo_sub = l.cantidad * PRECIO_GRANDE
            print(f"\n  pedido {p.id} ({p.fecha_entrega})")
            print(f"    linea {l.id}: {l.cantidad:.0f} u  "
                  f"{l.precio_unitario_snapshot:,.0f} -> {PRECIO_GRANDE:,.0f}   "
                  f"subtotal {l.subtotal:,.0f} -> {nuevo_sub:,.0f}")
            print(f"    total pedido: {p.total:,.0f} -> "
                  f"{p.total - l.subtotal + nuevo_sub:,.0f}")
            print(f"    movimiento {mov.id} ({mov.cantidad:+.0f} Pizza Chica) se anula "
                  "y devuelve a sus lotes; se descuenta la grande")
        print(f"\n  {unidades:.0f} unidades.  facturacion {delta_facturacion:+,.0f}")
        print(f"  saldos: Pizza Chica {antes.get(PC_CHICA, 0):+.0f} -> "
              f"{antes.get(PC_CHICA, 0) + unidades:+.0f}   "
              f"Pizza Grande {antes.get(PC_GRANDE, 0):+.0f} -> "
              f"{antes.get(PC_GRANDE, 0) - unidades:+.0f}")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        SNAPSHOT.write_text(json.dumps(tabla_stock(db), indent=1))
        print(f"\n  snapshot de stock_congelado -> {SNAPSHOT.name}")

        for p, linea, mov in plan:
            ref = mov.referencia_origen
            rev_ref = f"{ref}:rev"
            devuelto = -mov.cantidad

            # --- 1. anular SOLO el movimiento de la pizza chica ---
            _restaurar_lotes(db, mov, devuelto, p.fecha_entrega)
            db.flush()  # autoflush=False: el saldo de abajo debe ver los lotes
            registrar_movimiento(
                db, mov.tipo_stock, PC_CHICA, devuelto, mov.unidad,
                mov.tipo_movimiento, rev_ref, get_saldo_congelado(db, PC_CHICA), None,
                notas=f"Reversion de {ref} (eran pizzas grandes, no chicas)",
                fecha=p.fecha_entrega,
            )
            mov.referencia_origen = rev_ref
            db.flush()

            # --- 2. la linea pasa a Pizza Grande ---
            linea.producto_id = CAT_GRANDE
            linea.precio_unitario_snapshot = PRECIO_GRANDE
            linea.subtotal = linea.cantidad * PRECIO_GRANDE
            # Si el producto estaba mal, el costo congelado tambien. Se vacia
            # para que _snapshot_costos lo vuelva a congelar -- a la fecha de
            # la entrega, no a la de hoy.
            linea.costo_unitario_snapshot = None
            _snapshot_costos(db, [linea], p.fecha_entrega)
            p.total = sum(l.subtotal for l in p.lineas) + (p.recargo_monto or 0)
            db.flush()

            # --- 3. descontar la grande, bajo la referencia VIVA ---
            nuevo = deducir_congelado_por_catalogo(
                db, CAT_GRANDE, linea.cantidad, ref, "entrega_b2b", None,
                fecha=p.fecha_entrega,
            )
            if nuevo is None or nuevo.referencia_producto_id != PC_GRANDE:
                db.rollback()
                print(f"  ROLLBACK: el catalogo {CAT_GRANDE} no resolvio al "
                      f"congelado {PC_GRANDE}.")
                sys.exit(1)
            db.flush()

        # ---------- verificacion dentro de la transaccion ----------
        despues = get_saldos_congelado(db)
        esperado = dict(antes)
        esperado[PC_CHICA] = antes.get(PC_CHICA, 0) + unidades
        esperado[PC_GRANDE] = antes.get(PC_GRANDE, 0) - unidades

        malos = []
        for pid in set(esperado) | set(despues):
            e, d = esperado.get(pid, 0), despues.get(pid, 0)
            if abs(e - d) > 1e-6:
                nom = db.get(ProductoCongelado, pid)
                malos.append(f"{pid} {nom.nombre if nom else '?'}: "
                             f"esperado {e:.2f}, quedo {d:.2f}")
        for p, linea, _ in plan:
            if abs(p.total - sum(l.subtotal for l in p.lineas)
                   - (p.recargo_monto or 0)) > 0.01:
                malos.append(f"pedido {p.id}: el total no cuadra con sus lineas")
            if linea.producto_id != CAT_GRANDE:
                malos.append(f"linea {linea.id}: no quedo apuntando a la grande")

        if malos:
            db.rollback()
            print("\n  ROLLBACK, nada escrito:")
            for m in malos:
                print(f"    - {m}")
            sys.exit(1)

        db.commit()
        print("\n  escrito y verificado:")
        for p, linea, _ in plan:
            print(f"    pedido {p.id}: {linea.cantidad:.0f} x Pizza Grande "
                  f"@ {linea.precio_unitario_snapshot:,.0f}  "
                  f"costo {linea.costo_unitario_snapshot:,.2f}  "
                  f"total {p.total:,.0f}")
        fin = get_saldos_congelado(db, [PC_CHICA, PC_GRANDE])
        print(f"    Pizza Chica {fin.get(PC_CHICA, 0):+.0f}   "
              f"Pizza Grande {fin.get(PC_GRANDE, 0):+.0f}")
        print(f"    facturacion de noviembre {delta_facturacion:+,.0f}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
