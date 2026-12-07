"""One-off: cargar la masa del Pan Brioche (2026-12-07).

Felipe paso la tabla el 07/12 ("pan brioche") en la columna "Cantidad x4", y
Ema Falanga la encuadro: *"Es igual que el pan. Un dia se amasa y despues se
cocina al otro."* O sea, la misma cadena de dos etapas que los panes de molde
-- masa un dia, horneado al siguiente.

QUE SE ESCRIBE, Y QUE NO
------------------------
Se crea **una sola receta**: "Masa de Pan Brioche", subreceta, las 8 lineas
de la tabla, `porciones_por_lote=1`, categoria Panes.

**No se crea el producto terminado, y eso es lo pedido.** Ema, el mismo dia:
*"Lo vamos a dividir en kilo o en bollitos de 120 / 100 gr seguro. Hay que
ver si lo vamos a poder vender."* O sea que el rinde esta explicitamente sin
decidir, y el rinde ES el costo por unidad. Darle igual una receta terminada
con `porciones_por_lote=1` dejaria Escandallos diciendo "un Pan Brioche
cuesta 35.560", que es el precio del LOTE -- exactamente el motivo por el que
`cargar_receta_pan_frances.py` dejo la 49 sin linea en noviembre.

Lo que si contesta esto es lo que Ema pidio ("saca el costo total de la masa
porfa"): el lote queda costeado y visible en la app.

LAS UNIDADES NO SON LAS DEL PAPEL, Y ES OBLIGATORIO
----------------------------------------------------
`convertir()` revienta si la linea usa una familia distinta (peso vs volumen)
de la `unidad_uso` del ingrediente, y revienta recien al PRODUCIR, no al
guardar -- un error que aparece semanas despues y parece un bug de fechas.
La Leche se stockea en litros, asi que el "1 litro (1000 g)" de la tabla va
como 1.0 litro y no como 1000 g. Todo lo demas son solidos en g, igual que
las otras masas.

LA LEVADURA ES LA 17 Y YA ES FRESCA
------------------------------------
La tabla dice "Levadura fresca" y en la base hay una sola, `Levadura` (id
17). Que ya se usa como fresca se comprueba por la proporcion de las recetas
que la llevan: Croissant 2,46% sobre harina, Medialuna 2,14%, Ensaimada
4,17%. Con levadura seca esas masas no subirian. Asi que no hace falta un
ingrediente nuevo.

El 1% de esta receta (40 g sobre 4 kg) es bajo para una masa tan enriquecida
-- el croissant va al 2,5% -- pero coincide clavado con Masa de Pan Frances.
Queda anotado en `notas`, no corregido: es la receta que paso Felipe.

TODA LA MANTECA VA EN LA MASA
------------------------------
Son 1,6 kg sobre 4 kg de harina, el 40%, que es lo normal en un brioche
amasado. **Si algun dia resulta que esta masa se lamina**, parte de eso seria
manteca de empaste y tendria que moverse al baston, que es el fallo que
arrastraron Croissant, Medialuna y Hojaldre (ver CLAUDE.md,
`corregir_manteca_laminado*.py`). Hoy no hay baston ninguno, asi que no
aplica.

    DATABASE_URL=... python scripts/cargar_receta_pan_brioche.py
    DATABASE_URL=... python scripts/cargar_receta_pan_brioche.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import Ingrediente, Receta, User  # noqa: E402
from app.routers.recetas import create_receta  # noqa: E402
from app.schemas import LineaRecetaIn, RecetaCreate  # noqa: E402
from app.services.costes import costo_receta  # noqa: E402

CATEGORIA_PANES = 1
NOMBRE_MASA = "Masa de Pan Brioche"

# (nombre del ingrediente, cantidad, unidad de la linea) -- la columna
# "Cantidad x4" de la tabla, tal cual.
LINEAS = [
    ("Harina 000", 2000.0, "g"),
    ("Harina 0000", 2000.0, "g"),
    ("Sal", 40.0, "g"),
    ("Azúcar", 640.0, "g"),
    ("Levadura", 40.0, "g"),
    ("Huevos", 1000.0, "g"),
    ("Leche", 1.0, "litro"),  # "1 litro (1000 g)" -> la leche se stockea en litros
    ("Manteca", 1600.0, "g"),
]

# Calculado a mano con los precios del 07/12 antes de escribir nada:
#   Manteca 1,6 x 14.850 = 23.760,00   Huevos   1 x 5.340,00 =  5.340,00
#   H.0000  2   x    960 =  1.920,00   Leche    1 x 1.792,01 =  1.792,01
#   H.000   2   x    800 =  1.600,00   Azucar 0,64 x 1.273   =    814,72
#   Levadura 0,04 x 8.000 =   320,00   Sal    0,04 x   340   =     13,60
COSTO_ESPERADO = 35560.33
MASA_GRAMOS = 8320.0  # 2000+2000+40+640+40+1000+1000+1600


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

        ings = {i.nombre: i for i in db.query(Ingrediente).all()}
        faltan = [n for n, _, _ in LINEAS if n not in ings]
        if faltan:
            print(f"  ABORTADO: ingredientes que no existen: {faltan}")
            sys.exit(1)

        if db.query(Receta).filter(Receta.nombre == NOMBRE_MASA).first():
            print(f"  ABORTADO: ya existe una receta '{NOMBRE_MASA}'.")
            sys.exit(1)

        print("APLICANDO" if args.apply else "DRY RUN")
        print(f"\n  nueva receta '{NOMBRE_MASA}' (subreceta, 1 lote, categoria Panes):")
        for nombre, cant, unidad in LINEAS:
            print(f"    {nombre:14} {cant:>8} {unidad}")
        print(f"\n  lote = {MASA_GRAMOS/1000:.2f} kg de masa, costo esperado "
              f"${COSTO_ESPERADO:,.2f}")
        print("  NO se crea el producto terminado: el rinde esta sin decidir "
              "(kilo o bollitos de 120/100 g).")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        creada = create_receta(
            RecetaCreate(
                nombre=NOMBRE_MASA,
                categoria_id=CATEGORIA_PANES,
                porciones_por_lote=1,
                unidad_rendimiento="u",
                es_subreceta=True,
                precio_venta=None,
                notas=(
                    "Lote = la columna 'Cantidad x4' de la tabla que paso Felipe el "
                    "07/12/2026: 8,32 kg de masa. Sobre los 4 kg de harina son "
                    "manteca 40%, huevos 25%, leche 25%, azucar 16%, sal 1%, "
                    "levadura 1%. Se amasa un dia y se hornea al siguiente, igual "
                    "que los panes de molde (Ema, 07/12). "
                    "FALTA EL RINDE: todavia no se decidio si se vende por kilo o "
                    "en bollitos de 120/100 g, y de eso depende entero el costo por "
                    "unidad, asi que no hay receta de producto terminado todavia. "
                    "Tampoco se peso una hornada, o sea que la perdida en horno es "
                    "desconocida. "
                    "La levadura va al 1% sobre harina, bajo para una masa tan "
                    "enriquecida (el croissant va al 2,5%); es lo que decia la tabla."
                ),
                lineas=[
                    LineaRecetaIn(ingrediente_id=ings[n].id, cantidad=c, unidad=u)
                    for n, c, u in LINEAS
                ],
            ),
            user=admin, db=db,
        )
        rec = db.query(Receta).filter(Receta.id == creada["id"]).first()

        # --- verificacion ---
        db.refresh(rec, ["lineas"])
        total, _por_porcion = costo_receta(rec, db)

        problemas = []
        if len(rec.lineas) != len(LINEAS):
            problemas.append(f"quedo con {len(rec.lineas)} lineas y no {len(LINEAS)}")
        if abs(total - COSTO_ESPERADO) > 0.50:
            problemas.append(f"el lote costo {total:.2f} y se esperaba {COSTO_ESPERADO:.2f}")
        if not rec.es_subreceta:
            problemas.append("no quedo marcada como subreceta")
        if rec.precio_venta:
            problemas.append("le quedo un precio de venta, y una masa no se vende")

        print(f"\n  receta {rec.id} '{rec.nombre}' creada con {len(rec.lineas)} "
              f"lineas, lote = ${total:,.2f}")
        print(f"  = ${total / (MASA_GRAMOS/1000):,.2f} por kilo de masa cruda")
        if problemas:
            print("\n  OJO:")
            for p in problemas:
                print(f"    - {p}")
            sys.exit(1)
        print("\n  verificado.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
