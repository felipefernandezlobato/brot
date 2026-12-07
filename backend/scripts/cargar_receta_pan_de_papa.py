"""One-off: cargar el Pan de Papa (2026-12-07).

Felipe paso la formula el 07/12 y la corrigio dos veces en la misma
conversacion; esto carga la version final:

    500 agua / 1000 harina / 30 levadura / 50 leche en polvo / 25 sal
    60 azucar / 400 papa / 100 manteca
    ...y los "400 papa" son **75 g de Papa Deshidratada + 325 g de agua**.

Sale **1 receta vendible**, no una cadena masa->terminado: es un escandallo,
todavia no se produce. Con `precio_venta > 0` y sin `es_subreceta` aparece
sola en Escandallos **y en Precios Competencia** (`comparar_competencia`
filtra por "tiene PVP", no por nivel del congelado), que es lo que pidio
Felipe. El dia que se hornee se le monta la cadena como al Pan Frances.

LA LECHE EN POLVO NO EXISTE Y SE SUSTITUYO POR LECHE, RECONSTITUIDA
--------------------------------------------------------------------
No hay ingrediente "leche en polvo" en la base. Felipe: *"leche en vez de
leche en polvo"*. Se eligio la lectura de panadero: **los 50 g de polvo
equivalen a ~0,5 L de leche** (se reconstituye ~1:10), y esa leche **entra
reemplazando agua, no sumandose** -- de ahi que el agua baje de 825 a 375 g.
El peso del lote no cambia (2.165 g) porque 50 g de polvo + 450 g de agua son
los 500 g de leche.

La alternativa literal -- 50 g de leche liquida, agua intacta -- da un lote de
$3.863,48 y $183,98 el bollito. Se descarto porque 50 g de liquido en una masa
con 825 g de agua no hacen nada: lo que aporta el polvo son solidos lacteos, y
para igualar 50 g de polvo hacen falta los 0,5 L.

**La leche va en LITROS y es obligatorio.** Su `unidad_uso` es litro (volumen);
una linea en gramos (peso) hace reventar `convertir()` **al producir, no al
guardar** -- un fallo que aparece semanas despues y parece un bug de fechas.
Mismo cuidado que ya documenta `cargar_receta_pan_brioche.py`.

EL RINDE: 21 BOLLITOS DE 100 g
-------------------------------
2.165 g / 100 = 21,65, o sea **21 bollitos y sobran 65 g**. Se carga 21 (no
21,65): `porciones_por_lote` es cuantas piezas salen de verdad, y el resto es
recorte. Los 100 g se asumen **crudos**, que es como se bolea -- si fueran el
peso horneado serian ~19 piezas y el costo por unidad subiria a ~246.

LA PAPA BAJO UN 45% HOY Y POR ESO MANDA LA MANTECA
----------------------------------------------------
Papa Deshidratada paso de 28.000 a **15.520 $/kg** el 07/12 (0,125 kg de 3.500
a 1.940). Con el precio viejo la papa era el 45% del costo; ahora el renglon
mas caro son **los 100 g de manteca (32%)**, por encima de la papa (25%) y del
kilo entero de harina (17%). Si hay que mover el costo de este pan, la palanca
es la manteca.

En kilo de masa son $2.157, entre el Croissant (1.644) y la Medialuna (2.063):
es un precio de bolleria, no de pan.

    DATABASE_URL=... python scripts/cargar_receta_pan_de_papa.py
    DATABASE_URL=... python scripts/cargar_receta_pan_de_papa.py --apply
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
NOMBRE = "Pan de Papa"
PORCIONES = 21
PVP = 670.0

# (ingrediente, cantidad, unidad). La leche y el agua en LITRO: su unidad_uso
# es volumen y una linea en gramos revienta al producir.
LINEAS = [
    ("Harina 000", 1000.0, "g"),
    ("Leche", 0.5, "litro"),        # los 50 g de leche en polvo, reconstituidos
    ("Agua", 0.375, "litro"),       # 500 de la masa + 325 de la papa - 450 de la leche
    ("Papa Deshidratada", 75.0, "g"),
    ("Manteca", 100.0, "g"),
    ("Azúcar", 60.0, "g"),
    ("Levadura", 30.0, "g"),
    ("Sal", 25.0, "g"),
]

# Calculado a mano con los precios del 07/12 antes de escribir nada:
#   Leche    0,5  x 1.792,01 = 896,01    Papa    0,075 x 15.520 = 1.164,00
#   Manteca  0,1  x 14.850   = 1.485,00  Levadura 0,03 x  8.000 =   240,00
#   Harina   1    x    800   =   800,00  Azucar   0,06 x  1.273 =    76,38
#   Sal      0,025 x   340   =     8,50  Agua     0,375 x    0  =     0,00
COSTO_ESPERADO = 4669.89
MASA_GRAMOS = 2165.0  # 1000+500+375+75+100+60+30+25
MULTIPLICADOR = 3.0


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

        # La trampa de las familias: una linea en gramos sobre un ingrediente
        # que se usa en litros no falla aqui, falla al producir.
        for n, _, u in LINEAS:
            peso = u in ("g", "kg")
            if peso != (ings[n].unidad_uso in ("g", "kg")):
                print(f"  ABORTADO: '{n}' se usa en {ings[n].unidad_uso} y la linea "
                      f"va en {u}: familias distintas, revienta al producir.")
                sys.exit(1)

        if db.query(Receta).filter(Receta.nombre == NOMBRE).first():
            print(f"  ABORTADO: ya existe una receta '{NOMBRE}'.")
            sys.exit(1)

        print("APLICANDO" if args.apply else "DRY RUN")
        print(f"\n  nueva receta '{NOMBRE}' (vendible, {PORCIONES} bollitos, Panes):")
        for nombre, cant, unidad in LINEAS:
            print(f"    {nombre:20} {cant:>8} {unidad}")
        print(f"\n  lote = {MASA_GRAMOS:,.0f} g  ->  {PORCIONES} bollitos de 100 g "
              f"(sobran {MASA_GRAMOS - PORCIONES*100:.0f} g)")
        print(f"  costo esperado ${COSTO_ESPERADO:,.2f}  = "
              f"${COSTO_ESPERADO/PORCIONES:,.2f}/bollito   PVP ${PVP:,.0f} "
              f"(x{PVP/(COSTO_ESPERADO/PORCIONES):.2f})")
        print("  aparece en Escandallos y en Precios Competencia (tiene PVP).")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        creada = create_receta(
            RecetaCreate(
                nombre=NOMBRE,
                categoria_id=CATEGORIA_PANES,
                porciones_por_lote=float(PORCIONES),
                unidad_rendimiento="u",
                es_subreceta=False,
                precio_venta=PVP,
                notas=(
                    "Formula que paso Felipe el 07/12/2026, en bollitos de 100 g "
                    "CRUDOS (2.165 g de masa = 21 piezas y 65 g de recorte). "
                    "Los '400 g de papa' del papel son 75 g de Papa Deshidratada "
                    "+ 325 g de agua, o sea papa ya hidratada. "
                    "Los 50 g de LECHE EN POLVO de la formula se cargaron como "
                    "0,5 L de leche liquida (se reconstituye ~1:10) y esa leche "
                    "reemplaza agua en vez de sumarse: por eso el agua queda en "
                    "375 g y no en 825. Si se consigue leche en polvo, hay que "
                    "darla de alta y volver a las dos lineas originales. "
                    "SIN PRODUCIR TODAVIA: no hay cadena de congelados ni entrada "
                    "de catalogo, y nadie peso una hornada, asi que la perdida en "
                    "horno es desconocida (solo importa si algun dia se vende por "
                    "peso en vez de por bollito). "
                    "La manteca es el 32% del costo, mas que la papa (25%) y mas "
                    "que el kilo entero de harina (17%)."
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
        total, por_u = costo_receta(rec, db)

        problemas = []
        if len(rec.lineas) != len(LINEAS):
            problemas.append(f"quedo con {len(rec.lineas)} lineas y no {len(LINEAS)}")
        if abs(total - COSTO_ESPERADO) > 0.50:
            problemas.append(f"el lote costo {total:,.2f} y se esperaba {COSTO_ESPERADO:,.2f}")
        if abs(por_u - COSTO_ESPERADO / PORCIONES) > 0.05:
            problemas.append(f"el bollito costo {por_u:,.2f}")
        if rec.es_subreceta:
            problemas.append("quedo marcada como subreceta: no saldria en Competencia")
        if not (rec.precio_venta or 0) > 0:
            problemas.append("sin PVP: no saldria en Competencia")

        print(f"\n  receta {rec.id} '{rec.nombre}' creada con {len(rec.lineas)} lineas")
        print(f"    lote      ${total:,.2f}   ({total/(MASA_GRAMOS/1000):,.2f} por kg de masa)")
        print(f"    bollito   ${por_u:,.2f}   PVP ${rec.precio_venta:,.0f}  "
              f"x{rec.precio_venta/por_u:.2f}")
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
