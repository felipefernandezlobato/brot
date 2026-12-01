"""One-off: corregir las Bandas de los dos pedidos de Olula del 14 y el 18/11.

Felipe el 01/12, pasando lo que le dijo Lisette: las bandas de esos dos
pedidos fueron error de tipeo. Del 14 pidieron 7 y no 19, y se llevaron 7 --
"que era lo unico que teniamos". Del 18 no pidieron ninguna.

    pedido 24 (entrega 14/11)  linea 178  Banda  19 -> 7
    pedido 28 (entrega 18/11)  linea 201  Banda   7 -> se borra

LOS DATOS LE DAN LA RAZON SOLOS
--------------------------------
El conteo fisico del 12/11 dice 7 bandas, y las dos entregas fallidas
quedaron enteras sobre lotes negativos sinteticos (2336 de -12 el 14/11, 2387
de -7 el 18/11): nunca hubo stock del que sacarlas. El saldo de hoy es -4.
Tras el arreglo quedan +15, que son exactamente las que se produjeron el
19/11 (registro 624).

POR QUE HACE FALTA UN SCRIPT
-----------------------------
No existe ningun endpoint que edite las lineas de un PedidoCliente: solo
cambiar estado y borrar el pedido entero. Y estos dos estan en `entregado`,
asi que su stock YA esta descontado -- editar la linea a secas dejaria el
descuento viejo en el ledger para siempre, porque la reversion trabaja desde
los movimientos y no desde las lineas.

El camino sancionado es el mismo que usa `update_entrega` para las B2B:
revertir -> editar -> reaplicar, pasando por `aplicar_cambio_estado_portal`
en las dos direcciones. `_aplicar_pedido_portal` lee `pedido.lineas` en el
momento de correr, asi que el reapply usa las cantidades nuevas.

EL RIESGO REAL ESTA EN LAS OTRAS 32 LINEAS, NO EN LA BANDA
------------------------------------------------------------
Revertir un pedido lo revierte ENTERO: las 19 lineas del 24 y las 15 del 28.
Si alguno de esos productos tuviera un conteo fisico POSTERIOR a su fecha de
entrega, `_restaurar_lotes` reactivaria un lote que el conteo ya habia
barrido y la estanteria se moveria sola -- es la familia del incidente del
13/10 que documenta CLAUDE.md. Verificado antes de escribir: de los 34
productos, ninguno tiene conteo posterior y todos resuelven a un terminado
(Ensaimadas y Sacramento lo hacen por `_unico_terminado_descendiente`, no por
`receta_id` directo). El script lo vuelve a comprobar en vivo y aborta si
cambio.

Ademas, antes de escribir snapshotea la tabla `stock_congelado` ENTERA (no
solo los saldos: esa fue la leccion del 13/10) y, al final, exige que:
  - la Banda haya subido exactamente +19,
  - y que NINGUN otro producto de los dos pedidos se haya movido ni un gramo.
Si algo no cuadra, hace rollback y no deja nada escrito.

    DATABASE_URL=... python scripts/corregir_bandas_olula.py
    DATABASE_URL=... python scripts/corregir_bandas_olula.py --apply
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    PedidoCliente,
    ProductoCatalogo,
    ProductoCongelado,
    StockCongelado,
    User,
)
from app.routers.entregas_b2b import aplicar_cambio_estado_portal  # noqa: E402
from app.services.stock import (  # noqa: E402
    _unico_terminado_descendiente,
    es_conteo_manual,
    get_saldos_congelado,
)

ESTADO_INTERMEDIO = "listo"
PC_BANDA = 12               # "Banda Cocinado"
DELTA_BANDA_ESPERADO = 19.0  # 12 que vuelven del 14 + 7 del 18

CAMBIOS = [
    {"pedido": 24, "linea": 178, "producto": "Banda", "de": 19.0, "a": 7.0},
    {"pedido": 28, "linea": 201, "producto": "Banda", "de": 7.0, "a": None},  # None = borrar
]


def resolver_terminado(db, cat: ProductoCatalogo):
    """Misma resolucion que deducir_congelado_por_catalogo."""
    if not cat or not cat.receta_id:
        return None
    cands = (
        db.query(ProductoCongelado)
        .filter(
            ProductoCongelado.receta_id == cat.receta_id,
            ProductoCongelado.is_active.is_(True),
        )
        .all()
    )
    term = next((p for p in cands if p.nivel == "terminado"), None)
    if not term and cands:
        term = _unico_terminado_descendiente(db, cands[0])
    return term


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.role == "admin").first()
        if not admin:
            print("  ABORTADO: no hay usuario admin.")
            sys.exit(1)

        # --- premisas -------------------------------------------------
        afectados: set[int] = set()
        for c in CAMBIOS:
            p = db.query(PedidoCliente).filter(PedidoCliente.id == c["pedido"]).first()
            if not p:
                print(f"  ABORTADO: no existe el pedido {c['pedido']}.")
                sys.exit(1)
            if p.estado != "entregado":
                print(f"  ABORTADO: el pedido {c['pedido']} esta en '{p.estado}', no en 'entregado'.")
                sys.exit(1)
            if (p.recargo_monto or 0) != 0:
                print(f"  ABORTADO: el pedido {c['pedido']} tiene recargo {p.recargo_monto}; revisar el total a mano.")
                sys.exit(1)
            linea = next((l for l in p.lineas if l.id == c["linea"]), None)
            if not linea:
                print(f"  ABORTADO: la linea {c['linea']} no esta en el pedido {c['pedido']}.")
                sys.exit(1)
            cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == linea.producto_id).first()
            if not cat or cat.nombre != c["producto"]:
                print(f"  ABORTADO: la linea {c['linea']} no es '{c['producto']}' (es {cat and cat.nombre!r}).")
                sys.exit(1)
            if abs(linea.cantidad - c["de"]) > 1e-9:
                print(f"  ABORTADO: la linea {c['linea']} tiene {linea.cantidad}, se esperaba {c['de']}.")
                sys.exit(1)
            c["_pedido"] = p
            c["_linea"] = linea
            # El id del producto se guarda aparte: la linea del pedido 28 se
            # borra, y tras el commit leerle un atributo al objeto eliminado
            # revienta.
            c["_producto_id"] = linea.producto_id
            c["_precio"] = linea.precio_unitario_snapshot

            # Todas las lineas tienen que resolver y no tener conteo posterior.
            for l in p.lineas:
                lcat = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == l.producto_id).first()
                term = resolver_terminado(db, lcat)
                if not term:
                    print(f"  ABORTADO: '{lcat and lcat.nombre}' del pedido {p.id} no resuelve a congelado; el reapply daria 422.")
                    sys.exit(1)
                afectados.add(term.id)
                posteriores = [
                    s
                    for s in db.query(StockCongelado)
                    .filter(
                        StockCongelado.producto_congelado_id == term.id,
                        StockCongelado.fecha_entrada > p.fecha_entrega,
                    )
                    .all()
                    if es_conteo_manual("congelado", s.notas)
                ]
                if posteriores:
                    print(
                        f"  ABORTADO: '{lcat.nombre}' tiene un conteo fisico posterior al "
                        f"{p.fecha_entrega} (lote {posteriores[0].id}, {posteriores[0].fecha_entrada}). "
                        "Revertir reactivaria lotes ya barridos -- parar y mirarlo a mano."
                    )
                    sys.exit(1)

        saldos_antes = get_saldos_congelado(db, ids=sorted(afectados))
        esperados = dict(saldos_antes)
        esperados[PC_BANDA] = saldos_antes.get(PC_BANDA, 0.0) + DELTA_BANDA_ESPERADO

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        for c in CAMBIOS:
            p, linea = c["_pedido"], c["_linea"]
            destino = "borrar la linea" if c["a"] is None else f"{c['de']:.0f} -> {c['a']:.0f}"
            nuevo_total = round(
                sum(l.subtotal for l in p.lineas if l.id != linea.id)
                + (0.0 if c["a"] is None else round(c["a"] * c["_precio"], 2))
                + (p.recargo_monto or 0),
                2,
            )
            c["_total_nuevo"] = nuevo_total
            print(f"  pedido {p.id} (entrega {p.fecha_entrega}, {len(p.lineas)} lineas)")
            print(f"    linea {linea.id} '{c['producto']}': {destino}")
            print(f"    total ${p.total:,.2f} -> ${nuevo_total:,.2f}")
        print(f"\n  saldo Banda Cocinado: {saldos_antes.get(PC_BANDA, 0.0):+.2f} -> {esperados[PC_BANDA]:+.2f}")
        print(f"  otros {len(afectados) - 1} productos de esos pedidos: no se deben mover")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        # --- snapshot de la TABLA, no solo de los saldos ---------------
        snap = {
            "generado": datetime.now().isoformat(timespec="seconds"),
            "stock_congelado": [
                {
                    "id": s.id,
                    "producto_congelado_id": s.producto_congelado_id,
                    "cantidad": s.cantidad,
                    "cantidad_original": s.cantidad_original,
                    "is_active": s.is_active,
                    "fecha_entrada": str(s.fecha_entrada),
                }
                for s in db.query(StockCongelado).all()
            ],
            "pedidos": [
                {
                    "id": c["_pedido"].id,
                    "total": c["_pedido"].total,
                    "lineas": [
                        {
                            "id": l.id,
                            "producto_id": l.producto_id,
                            "cantidad": l.cantidad,
                            "precio_unitario_snapshot": l.precio_unitario_snapshot,
                            "subtotal": l.subtotal,
                            "costo_unitario_snapshot": l.costo_unitario_snapshot,
                        }
                        for l in c["_pedido"].lineas
                    ],
                }
                for c in CAMBIOS
            ],
        }
        destino_snap = Path(__file__).resolve().parent / "snapshot_bandas_olula.json"
        destino_snap.write_text(json.dumps(snap, indent=1))
        print(f"\n  snapshot -> {destino_snap.name} ({len(snap['stock_congelado'])} lotes)")

        # --- revertir / editar / reaplicar -----------------------------
        for c in CAMBIOS:
            p, linea = c["_pedido"], c["_linea"]
            aplicar_cambio_estado_portal(db, p, ESTADO_INTERMEDIO, admin.id)
            db.flush()

            if c["a"] is None:
                p.lineas.remove(linea)       # cascade delete-orphan
            else:
                linea.cantidad = c["a"]
                linea.subtotal = round(c["a"] * c["_precio"], 2)
            db.flush()

            p.total = round(sum(l.subtotal for l in p.lineas) + (p.recargo_monto or 0), 2)
            aplicar_cambio_estado_portal(db, p, "entregado", admin.id)
            db.flush()

        # --- verificar ANTES de confirmar ------------------------------
        saldos_despues = get_saldos_congelado(db, ids=sorted(afectados))
        problemas = []
        for pid in sorted(afectados):
            real = saldos_despues.get(pid, 0.0)
            esp = esperados.get(pid, 0.0)
            if abs(real - esp) > 0.01:
                nombre = db.query(ProductoCongelado).filter(ProductoCongelado.id == pid).first().nombre
                problemas.append(f"{nombre}: esperado {esp:+.2f}, quedo {real:+.2f}")
        for c in CAMBIOS:
            p = c["_pedido"]
            if abs(p.total - c["_total_nuevo"]) > 0.01:
                problemas.append(f"pedido {p.id}: total {p.total} != {c['_total_nuevo']}")
            if p.estado != "entregado":
                problemas.append(f"pedido {p.id}: quedo en '{p.estado}'")

        if problemas:
            db.rollback()
            print("\n  ROLLBACK, no se escribio nada:")
            for x in problemas:
                print(f"    - {x}")
            sys.exit(1)

        db.commit()
        print("\n  escrito. verificacion:")
        print(f"    Banda Cocinado  {saldos_antes.get(PC_BANDA, 0.0):+.2f} -> {saldos_despues.get(PC_BANDA, 0.0):+.2f}")
        print(f"    otros {len(afectados) - 1} productos: sin movimiento, como se esperaba")
        for c in CAMBIOS:
            p = c["_pedido"]
            bandas = [l for l in p.lineas if l.producto_id == c["_producto_id"]]
            cuantas = bandas[0].cantidad if bandas else 0
            print(f"    pedido {p.id}: Banda x{cuantas:.0f}, total ${p.total:,.2f}, estado {p.estado}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
