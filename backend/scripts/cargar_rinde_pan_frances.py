"""One-off: cerrar la receta del Pan Frances (receta 49) ahora que se sabe
el rinde.

Felipe lo dijo el 01/12: "de ahi se hacen bollitos de 30g y se hornean".
Ese era el UNICO dato que faltaba -- la masa (receta 50) se cargo el 19/11 y
la 49 quedo deliberadamente sin linea porque sin el rinde el costo por pan no
existe. Ver el docstring de cargar_receta_pan_frances.py.

EL RINDE ES DERIVADO DEL PESO, NO CONTADO EN EL BANCO
------------------------------------------------------
El lote de masa pesa 1.565 g (1000 harina + 500 agua + 25 sal + 10 azucar +
10 levadura + 20 aceite). A 30 g por bollito: 1565 / 30 = 52,17, o sea
**52 bollitos** y ~5 g de recorte.

CLAUDE.md ya anota un caso donde derivar un rinde de un peso salio mal (el
"36" del pan, que alguien intento mover a 40 razonando sobre gramos). Ahi la
premisa era inventada; aca el peso de la pieza lo dio Felipe. Igual conviene
saber que 52 es aritmetica y no un conteo.

Lo tranquilizador: **el PVP no se mueve en el rango plausible.** Redondear a
la decena absorbe el error del conteo --

    48 bollitos -> 20,44/u -> x3 = 61,3 -> 60
    50 bollitos -> 19,63/u -> x3 = 58,9 -> 60
    52 bollitos -> 18,87/u -> x3 = 56,6 -> 60   <-- lo que se escribe
    54 bollitos -> 18,17/u -> x3 = 54,5 -> 50

Si el banco dice 50 en vez de 52, el precio sigue siendo 60 y solo cambia el
costo/u un 4%. Recien por debajo de 48 o por encima de 54 habria que repreciar.

QUE SE ESCRIBE (todo sobre la receta 49, via update_receta)
------------------------------------------------------------
    porciones_por_lote  1    -> 52
    lineas              []   -> [1 u de "Masa de Pan Frances"]
    precio_venta        None -> 60
    notas                    -> se reemplaza la que decia "falta el rinde"

La linea de "1 u de la masa" es el mismo patron que Pizza (sub 7), Pan Lomo
(sub 45) y Focaccia (sub 36): el terminado referencia UN lote de su masa y
reparte el costo entre sus porciones.

LO QUE ESTO NO HACE
-------------------
No crea `ProductoCongelado` ni entrada de catalogo, asi que el Pan Frances
sigue sin poder producirse ni venderse. Ninguno de los dos schemas expone
`receta_id` (gotcha documentado en CLAUDE.md), asi que son filas a mano y es
otra decision.

    DATABASE_URL=... python scripts/cargar_rinde_pan_frances.py
    DATABASE_URL=... python scripts/cargar_rinde_pan_frances.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import Receta, User  # noqa: E402
from app.routers.recetas import update_receta  # noqa: E402
from app.schemas import LineaRecetaIn, RecetaUpdate  # noqa: E402
from app.services.costes import costo_receta  # noqa: E402

RECETA_PRODUCTO = 49          # "Pan Francés"
RECETA_MASA = 50              # "Masa de Pan Francés"
NOMBRE_PRODUCTO = "Pan Francés"
NOMBRE_MASA = "Masa de Pan Francés"

GRAMOS_POR_BOLLITO = 30.0
PESO_LOTE_G = 1565.0          # suma de las seis lineas de la masa
BOLLITOS_POR_LOTE = 52        # floor(1565 / 30); los 5 g restantes son recorte

MULTIPLICADOR = 3.0
COSTO_LOTE_ESPERADO = 981.33  # tolerancia 0,50
PVP_ESPERADO = 60.0

NOTAS = (
    "Rinde: bollitos de 30 g. El lote de masa pesa 1.565 g, o sea 52 bollitos "
    "y ~5 g de recorte (52 es derivado del peso, no contado en el banco: si "
    "salen entre 48 y 54 el PVP de 60 no cambia, solo el costo/u). "
    "OJO: los precios de competencia guardados aca son POR KILO de masa, no "
    "por unidad -- a 60 el bollito son ~1.993/kg de masa."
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
        if not masa or masa.nombre != NOMBRE_MASA:
            print(f"  ABORTADO: la receta {RECETA_MASA} no es '{NOMBRE_MASA}'.")
            sys.exit(1)

        producto = db.query(Receta).filter(Receta.id == RECETA_PRODUCTO).first()
        if not producto or producto.nombre != NOMBRE_PRODUCTO:
            print(f"  ABORTADO: la receta {RECETA_PRODUCTO} no es '{NOMBRE_PRODUCTO}'.")
            sys.exit(1)
        if producto.lineas:
            print(
                f"  ABORTADO: la receta {RECETA_PRODUCTO} ya tiene lineas. "
                "Alguien la cerro antes; revisar a mano."
            )
            sys.exit(1)

        costo_lote, _ = costo_receta(masa, db)
        if abs(costo_lote - COSTO_LOTE_ESPERADO) > 0.50:
            print(
                f"  ABORTADO: el lote de masa cuesta {costo_lote:.2f} y se "
                f"esperaba {COSTO_LOTE_ESPERADO:.2f}. Cambio algun precio: "
                "recalcular el PVP a mano antes de correr esto."
            )
            sys.exit(1)

        costo_unitario = costo_lote / BOLLITOS_POR_LOTE
        pvp = redondear_a_diez(costo_unitario * MULTIPLICADOR)
        if pvp != PVP_ESPERADO:
            print(f"  ABORTADO: el PVP calculado dio {pvp} y se esperaba {PVP_ESPERADO}.")
            sys.exit(1)

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        print(f"  receta {RECETA_PRODUCTO} '{NOMBRE_PRODUCTO}':")
        print(f"    lote de masa        {PESO_LOTE_G:.0f} g  (${costo_lote:.2f})")
        print(f"    bollito             {GRAMOS_POR_BOLLITO:.0f} g")
        print(f"    porciones_por_lote  {producto.porciones_por_lote:.0f} -> {BOLLITOS_POR_LOTE}")
        print(f"    linea               [] -> 1 u de '{NOMBRE_MASA}'")
        print(f"    costo por bollito   ${costo_unitario:.2f}")
        print(f"    precio_venta        {producto.precio_venta} -> ${pvp:.0f}  (x{MULTIPLICADOR:.0f} redondeado a 10)")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        update_receta(
            RECETA_PRODUCTO,
            RecetaUpdate(
                porciones_por_lote=float(BOLLITOS_POR_LOTE),
                precio_venta=pvp,
                notas=NOTAS,
                lineas=[LineaRecetaIn(subreceta_id=RECETA_MASA, cantidad=1.0, unidad="u")],
            ),
            user=admin,
            db=db,
        )

        db.expire_all()
        final = db.query(Receta).filter(Receta.id == RECETA_PRODUCTO).first()
        total, por_porcion = costo_receta(final, db)
        print("\n  escrito. verificacion:")
        print(f"    lineas            {len(final.lineas)}")
        print(f"    porciones         {final.porciones_por_lote:.0f}")
        print(f"    costo lote        ${total:.2f}")
        print(f"    costo por bollito ${por_porcion:.2f}")
        print(f"    PVP               ${final.precio_venta:.0f}")
        print(f"    multi             {final.precio_venta / por_porcion:.2f}x")

        if abs(total - costo_lote) > 0.50:
            print("\n  OJO: el costo del terminado no coincide con el de la masa.")
            sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
