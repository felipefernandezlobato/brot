"""One-off: dejar el Pan Frances listo para producir y vender, contado EN KILOS.

Felipe el 01/12: "este tipo de pan se vende por kilo", perdida en horno 10%
("por ahora, ya lo mediremos bien").

POR QUE TODO EN KILOS Y NO EN BOLLITOS
---------------------------------------
`deducir_congelado_por_catalogo` pasa la cantidad del pedido TAL CUAL a
`deducir_congelado_fifo`: no convierte unidades en ningun punto. Asi que si el
catalogo vendiera "1 kg" mientras el congelado cuenta bollitos, un pedido de
3 kg descontaria 3 bollitos en vez de 111. La unidad del catalogo, la del
stock congelado y la de la produccion tienen que ser la misma, y Felipe
eligio el kilo (es como se vende).

Consecuencia: la receta 49 pasa de contar bollitos a contar kilos. Es el
mismo pan y el mismo costo por lote; cambia la unidad en la que se reparte.

    porciones_por_lote   52 bollitos  ->  1,4085 kg
    costo por unidad     $18,87/bollito -> $696,72/kg
    precio_venta         $60/bollito    -> $2.090/kg   (x3 redondeado a 10)

1,4085 kg = 1.565 g de masa menos el 10% de perdida en horno. Los bollitos de
30 g siguen existiendo en el banco (quedan 52 por lote, de 27 g cocidos), solo
que el sistema ya no los cuenta: quedan anotados en las notas de la receta.

EL 10% ES PROVISIONAL Y ESTA EN EL CAMINO CRITICO
--------------------------------------------------
Nadie peso una hornada. El 10% es tipico de un pan grande; un bollito de 30 g
tiene mucha mas corteza por gramo y suele irse a 18-20%. Si resulta mas alto,
el kilo sale mas caro y el PVP sube: a 20% serian $783,81/kg de costo y $2.350
de PVP. Cuando se pese, es un PUT a `porciones_por_lote` y otro al PVP, mas el
`cantidad_por_padre` del congelado, que tienen que moverse JUNTOS -- los tres
son el mismo numero.

QUE SE CREA
-----------
1. `ProductoCongelado` "Masa de Pan Frances" (nivel masa, receta 50).
2. `ProductoCongelado` "Pan Frances" (nivel terminado, receta 49, unidad kg,
   padre = el anterior, cantidad_por_padre = 1,4085).
3. `ProductoCatalogo` "Pan Frances 1 kg" a $2.090, receta 49.

Las tres filas se construyen con el modelo directo y no por endpoint: ni
`ProductoCongeladoCreate` ni `ProductoCatalogoCreate` exponen `receta_id`,
`nivel`, `producto_padre_id` ni `cantidad_por_padre` (gotchas documentados en
CLAUDE.md). Es catalogo/config, no el ledger, asi que no cae bajo la regla de
"nunca tocar MovimientoStock/StockCongelado a mano". El PVP de la receta si va
por `update_receta`, que es su endpoint real.

`unidad="kg"` en el terminado es el primer congelado que no esta en "u". Es
seguro: `ProductoCongelado.unidad` solo se estampa como etiqueta en
`MovimientoStock.unidad`, no entra en ninguna conversion.

    DATABASE_URL=... python scripts/montar_cadena_pan_frances.py
    DATABASE_URL=... python scripts/montar_cadena_pan_frances.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import ProductoCatalogo, ProductoCongelado, Receta, User  # noqa: E402
from app.routers.recetas import update_receta  # noqa: E402
from app.schemas import RecetaUpdate  # noqa: E402
from app.services.costes import costo_receta  # noqa: E402

RECETA_PRODUCTO = 49
RECETA_MASA = 50
NOMBRE_PRODUCTO = "Pan Francés"
NOMBRE_MASA = "Masa de Pan Francés"
NOMBRE_CATALOGO = "Pan Francés 1 kg"

PESO_LOTE_MASA_G = 1565.0
PERDIDA_HORNO = 0.10
KG_POR_LOTE = round(PESO_LOTE_MASA_G * (1 - PERDIDA_HORNO) / 1000.0, 4)  # 1.4085

MULTIPLICADOR = 3.0
COSTO_LOTE_ESPERADO = 981.33
PVP_ESPERADO = 2090.0

DESCRIPCION_CATALOGO = (
    "Pan francés en bollitos de 30 g (27 g cocidos), unos 37 por kilo. "
    "Se vende por kilo."
)

NOTAS_RECETA = (
    "Se cuenta y se vende POR KILO de pan horneado, no por bollito: el "
    "descuento de stock del catálogo no convierte unidades, así que receta, "
    "congelado y catálogo tienen que compartir la unidad. "
    "El lote son 1.565 g de masa menos 10% de pérdida en horno = 1,4085 kg, "
    "repartidos en 52 bollitos de 30 g (27 g cocidos). "
    "OJO: el 10% es provisional, nadie pesó una hornada todavía -- un bollito "
    "chico suele perder 18-20%, y si sube, `porciones_por_lote`, el PVP y el "
    "`cantidad_por_padre` del congelado se mueven JUNTOS. "
    "Los precios de competencia guardados acá son por kilo de MASA (BRUTO "
    "1.800, Granadino 4.000); el nuestro es por kilo de pan horneado."
)


def redondear_a_diez(valor: float) -> float:
    return round(valor / 10.0) * 10.0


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

        masa = db.query(Receta).filter(Receta.id == RECETA_MASA).first()
        producto = db.query(Receta).filter(Receta.id == RECETA_PRODUCTO).first()
        if not masa or masa.nombre != NOMBRE_MASA:
            print(f"  ABORTADO: la receta {RECETA_MASA} no es '{NOMBRE_MASA}'.")
            sys.exit(1)
        if not producto or producto.nombre != NOMBRE_PRODUCTO:
            print(f"  ABORTADO: la receta {RECETA_PRODUCTO} no es '{NOMBRE_PRODUCTO}'.")
            sys.exit(1)
        if len(producto.lineas) != 1 or producto.lineas[0].subreceta_id != RECETA_MASA:
            print(f"  ABORTADO: '{NOMBRE_PRODUCTO}' no tiene su unica linea de masa.")
            sys.exit(1)

        for receta_id in (RECETA_MASA, RECETA_PRODUCTO):
            ya = db.query(ProductoCongelado).filter(
                ProductoCongelado.receta_id == receta_id
            ).first()
            if ya:
                print(f"  ABORTADO: la receta {receta_id} ya tiene congelado ({ya.id} '{ya.nombre}').")
                sys.exit(1)
        if db.query(ProductoCatalogo).filter(ProductoCatalogo.receta_id == RECETA_PRODUCTO).first():
            print(f"  ABORTADO: la receta {RECETA_PRODUCTO} ya esta en el catalogo.")
            sys.exit(1)

        costo_lote, _ = costo_receta(masa, db)
        if abs(costo_lote - COSTO_LOTE_ESPERADO) > 0.50:
            print(
                f"  ABORTADO: el lote de masa cuesta {costo_lote:.2f} y se esperaba "
                f"{COSTO_LOTE_ESPERADO:.2f}. Recalcular el PVP a mano."
            )
            sys.exit(1)

        costo_kg = costo_lote / KG_POR_LOTE
        pvp = redondear_a_diez(costo_kg * MULTIPLICADOR)
        if pvp != PVP_ESPERADO:
            print(f"  ABORTADO: el PVP calculado dio {pvp} y se esperaba {PVP_ESPERADO}.")
            sys.exit(1)

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        print(f"  lote: {PESO_LOTE_MASA_G:.0f} g de masa - {PERDIDA_HORNO:.0%} = {KG_POR_LOTE} kg de pan\n")
        print(f"  receta {RECETA_PRODUCTO} '{NOMBRE_PRODUCTO}':")
        print(f"    porciones_por_lote  {producto.porciones_por_lote} -> {KG_POR_LOTE}  (kg)")
        print(f"    costo por kilo      ${costo_kg:.2f}")
        print(f"    precio_venta        {producto.precio_venta} -> ${pvp:.0f}")
        print(f"\n  congelado: '{NOMBRE_MASA}' (masa, u) -> '{NOMBRE_PRODUCTO}' (terminado, kg)")
        print(f"    cantidad_por_padre  {KG_POR_LOTE} kg por lote de masa")
        print(f"\n  catalogo: '{NOMBRE_CATALOGO}' a ${pvp:.0f}, disponible")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        update_receta(
            RECETA_PRODUCTO,
            RecetaUpdate(
                porciones_por_lote=KG_POR_LOTE,
                precio_venta=pvp,
                notas=NOTAS_RECETA,
            ),
            user=admin,
            db=db,
        )

        pos = max((p.position or 0) for p in db.query(ProductoCongelado).all()) + 1
        pc_masa = ProductoCongelado(
            nombre=NOMBRE_MASA,
            categoria="Masas",
            unidad="u",
            receta_id=RECETA_MASA,
            nivel="masa",
            producto_padre_id=None,
            cantidad_por_padre=None,
            is_active=True,
            position=pos,
        )
        db.add(pc_masa)
        db.flush()

        pc_pan = ProductoCongelado(
            nombre=NOMBRE_PRODUCTO,
            categoria="Panes",
            unidad="kg",
            receta_id=RECETA_PRODUCTO,
            nivel="terminado",
            producto_padre_id=pc_masa.id,
            cantidad_por_padre=KG_POR_LOTE,
            is_active=True,
            position=pos + 1,
        )
        db.add(pc_pan)

        posicion_cat = max((c.posicion or 0) for c in db.query(ProductoCatalogo).all()) + 1
        cat = ProductoCatalogo(
            nombre=NOMBRE_CATALOGO,
            descripcion=DESCRIPCION_CATALOGO,
            precio=pvp,
            categoria="Panes",
            receta_id=RECETA_PRODUCTO,
            disponible=True,
            posicion=posicion_cat,
        )
        db.add(cat)
        db.commit()

        # Verificacion: la cadena resuelve de punta a punta como lo hara una venta.
        db.expire_all()
        final = db.query(Receta).filter(Receta.id == RECETA_PRODUCTO).first()
        total, por_kg = costo_receta(final, db)
        cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.receta_id == RECETA_PRODUCTO).first()
        destino = (
            db.query(ProductoCongelado)
            .filter(
                ProductoCongelado.receta_id == cat.receta_id,
                ProductoCongelado.nivel == "terminado",
                ProductoCongelado.is_active.is_(True),
            )
            .first()
        )
        print("\n  escrito. verificacion:")
        print(f"    receta       porciones {final.porciones_por_lote} kg | costo/kg ${por_kg:.2f} | PVP ${final.precio_venta:.0f} | multi {final.precio_venta / por_kg:.2f}x")
        print(f"    congelado    {pc_masa.id} '{pc_masa.nombre}' -> {destino.id} '{destino.nombre}' ({destino.unidad}, x{destino.cantidad_por_padre})")
        print(f"    catalogo     {cat.id} '{cat.nombre}' ${cat.precio:.0f} -> descuenta de congelado {destino.id}")

        if destino.id != pc_pan.id:
            print("\n  ABORTADO tras escribir: el catalogo no resuelve al terminado esperado.")
            sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
