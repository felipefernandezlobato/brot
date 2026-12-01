"""One-off: bajar el Aceite Girasol de los panes de 50 g a 15 g por lote.

Felipe el 01/12: "he cambiado el aceite de la masa de pan blanco de 50g a 15g,
haz lo mismo para todos los panes que lleven aceite de girasol, ya que estamos
usando menos de lo que ponia la receta".

Masa Pan Blanco (25) **ya la cambio el a mano**, esta en 0,015. Quedan tres.

QUE SE TOCA Y QUE NO
--------------------
Se tocan las tres masas de pan que siguen en 0,05 litro:

    26  Masa Pan Negro        12 kg de harina   0,05 -> 0,015
    47  Masa Barra Blanca      5 kg de harina   0,05 -> 0,015
    48  Masa Barra Integral    5 kg de harina   0,05 -> 0,015

NO se toca **50 Masa de Pan Frances** (0,02 litro), por tres razones: es la
formula que paso Felipe el 18/11 en porcentajes de panadero (2% sobre 1 kg de
harina), nunca se horneo -- asi que el "estamos usando menos de lo que ponia
la receta" no puede aplicarle --, y no esta en 0,05, asi que no hay un "lo
mismo" que hacerle. Ojo igual: con el cambio queda muy por encima del resto en
proporcion (2% contra 0,125% del pan blanco y 0,3% de las barras).

NO se toca **17 Ensaimada Amasada** (0,4 litro de girasol + 0,5 de oliva):
es bolleria, no pan, y a ese volumen el aceite cumple otra funcion.

EL FLAT DE 15 g NO DEPENDE DEL TAMANO DEL LOTE, Y ESO ES RARO PERO ES LO PEDIDO
-------------------------------------------------------------------------------
Pan Blanco y Pan Negro son lotes de 12 kg de harina; las barras, de 5 kg. Las
tres tenian los mismos 50 g, asi que bajar las tres a 15 g mantiene la
relacion que ya habia entre ellas -- no la inventa este script. Como las tres
parten del mismo 0,05, "poner 15" y "multiplicar por 0,3" dan el mismo numero.

LA HISTORIA NO SE TOCA, A PROPOSITO
------------------------------------
Cambiar una linea de receta solo afecta a las producciones FUTURAS: las
pasadas ya escribieron su `MovimientoStock` y se quedan como estan. O sea que
el ledger del aceite arrastra ~35 g de mas por cada lote de pan hecho desde
agosto (~1 L, unos $4.000). No se corrige: la materia prima se re-ancla sola
en el proximo conteo manual (ver "Two parallel ways to read materia prima
stock" en CLAUDE.md), y reescribir 30+ movimientos historicos para recuperar
un litro de aceite es justo el tipo de cirugia que este repo documenta como
destructiva.

    DATABASE_URL=... python scripts/bajar_aceite_girasol_panes.py
    DATABASE_URL=... python scripts/bajar_aceite_girasol_panes.py --apply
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

ACEITE_GIRASOL = 11
CANTIDAD_VIEJA = 0.05
CANTIDAD_NUEVA = 0.015

# id -> nombre esperado. Si alguno no coincide, o ya no esta en 0,05, se aborta:
# significa que alguien lo toco y hay que mirarlo a mano.
OBJETIVO = {
    26: "Masa Pan Negro",
    47: "Masa Barra Blanca",
    48: "Masa Barra Integral",
}

# Recetas que llevan girasol y se dejan como estan, con el motivo.
EXCLUIDAS = {
    25: "Masa Pan Blanco: ya esta en 0,015, la cambio Felipe a mano",
    50: "Masa de Pan Frances: formula propia del 18/11 (2%), nunca horneada",
    17: "Ensaimada Amasada: bolleria, no pan, y 0,4 L cumple otra funcion",
}


def lineas_de(receta: Receta) -> list[LineaRecetaIn]:
    """La receta entera tal cual esta, con el aceite ya bajado. update_receta
    reemplaza TODAS las lineas, asi que hay que reenviar las demas iguales."""
    out = []
    for l in receta.lineas:
        cantidad = l.cantidad
        if l.ingrediente_id == ACEITE_GIRASOL:
            cantidad = CANTIDAD_NUEVA
        out.append(
            LineaRecetaIn(
                ingrediente_id=l.ingrediente_id,
                subreceta_id=l.subreceta_id,
                cantidad=cantidad,
                unidad=l.unidad,
            )
        )
    return out


def costos_de_todo(db) -> dict[int, tuple[float, float]]:
    return {r.id: costo_receta(r, db) for r in db.query(Receta).all()}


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

        objetivos = []
        for rid, nombre in OBJETIVO.items():
            r = db.query(Receta).filter(Receta.id == rid).first()
            if not r or r.nombre != nombre:
                print(f"  ABORTADO: la receta {rid} no es '{nombre}'.")
                sys.exit(1)
            lineas_ac = [l for l in r.lineas if l.ingrediente_id == ACEITE_GIRASOL]
            if len(lineas_ac) != 1:
                print(f"  ABORTADO: '{nombre}' tiene {len(lineas_ac)} lineas de girasol, se esperaba 1.")
                sys.exit(1)
            if abs(lineas_ac[0].cantidad - CANTIDAD_VIEJA) > 1e-9:
                print(
                    f"  ABORTADO: '{nombre}' tiene {lineas_ac[0].cantidad} litro de girasol "
                    f"y se esperaba {CANTIDAD_VIEJA}. Alguien lo toco; revisar a mano."
                )
                sys.exit(1)
            if lineas_ac[0].unidad != "litro":
                print(f"  ABORTADO: '{nombre}' mide el girasol en {lineas_ac[0].unidad!r}, no en litro.")
                sys.exit(1)
            objetivos.append(r)

        antes = costos_de_todo(db)

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        print(f"  Aceite Girasol: {CANTIDAD_VIEJA} -> {CANTIDAD_NUEVA} litro por lote\n")
        for r in objetivos:
            print(f"    {r.id:3} {r.nombre}")
        print("\n  se dejan como estan:")
        for rid, motivo in EXCLUIDAS.items():
            print(f"    {rid:3} {motivo}")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        for r in objetivos:
            update_receta(r.id, RecetaUpdate(lineas=lineas_de(r)), user=admin, db=db)

        db.expire_all()

        # Verificacion: el girasol quedo en 0,015 y nada mas cambio de lineas.
        for rid, nombre in OBJETIVO.items():
            r = db.query(Receta).filter(Receta.id == rid).first()
            ac = [l for l in r.lineas if l.ingrediente_id == ACEITE_GIRASOL]
            if len(ac) != 1 or abs(ac[0].cantidad - CANTIDAD_NUEVA) > 1e-9:
                print(f"\n  ABORTADO tras escribir: '{nombre}' no quedo en {CANTIDAD_NUEVA}.")
                sys.exit(1)

        despues = costos_de_todo(db)
        print("\n  escrito. recetas cuyo costo cambio:")
        for rid in sorted(despues):
            a, a_u = antes.get(rid, (0.0, 0.0))
            d, d_u = despues[rid]
            if abs(a - d) < 0.005:
                continue
            r = db.query(Receta).filter(Receta.id == rid).first()
            linea = f"    {rid:3} {r.nombre:26} lote ${a:>10,.2f} -> ${d:>10,.2f}   u ${a_u:>8,.2f} -> ${d_u:>8,.2f}"
            if r.precio_venta:
                linea += f"   multi {r.precio_venta / a_u:.2f}x -> {r.precio_venta / d_u:.2f}x"
            print(linea)
    finally:
        db.close()


if __name__ == "__main__":
    main()
