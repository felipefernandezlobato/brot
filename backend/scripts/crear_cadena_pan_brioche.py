"""One-off: montar la cadena de produccion del Pan Brioche (2026-12-07).

La receta de la masa (54, "Masa de Pan Brioche") se cargo el mismo dia con
`cargar_receta_pan_brioche.py` y quedo sola: sin congelado, sin terminado y
sin catalogo, porque el rinde no se sabia. Felipe lo cerro:

    "saco 9 moldes de la receta. y vendo el molde completo. y si hago pan
     brioche burguer, que es otra posibilidad, salen 75 panes de burger de la
     masa. y en la produccion tenemos que meter consumicion de masa, como
     para los otros productos, porque para una masa podemos sacar varios
     moldes y varias burgers."

DOS TERMINADOS COLGANDO DE UNA MASA
------------------------------------
No es una estructura nueva: Masa Pan Blanco ya alimenta al pan de 1 kg y al
de 0,5 kg, cada uno con su `cantidad_por_padre`. Aqui son 9 moldes o 75
burgers del MISMO lote, y por eso hacia falta lo que pidio Felipe --
declarar a mano cuanta masa se llevo cada produccion, porque el derivado
(`cantidad_producida / cantidad_por_padre`) solo sabe contar una rama.

**La consumicion declarada no hay que programarla.**
`services/stock.py::admite_consumo_declarado` la habilita para cualquier
padre de `nivel` "semi" o "masa", asi que basta con que el congelado de la
masa nazca con `nivel="masa"`: el input aparece solo en las dos pantallas de
produccion, rotulado con el nombre del padre. Verificado en el codigo, no
supuesto.

TRES COSAS QUE SI SE HACEN MAL ROMPEN EN SILENCIO
---------------------------------------------------
1. **`porciones_por_lote` de cada receta == `cantidad_por_padre` de su
   congelado** (9 y 9, 75 y 75). Son dos numeros distintos en dos tablas que
   tienen que decir lo mismo: el primero divide el COSTO
   (`costo_por_unidad_congelado` usa la receta propia y nunca mira
   `cantidad_por_padre`), el segundo divide el STOCK. Si divergen, el costo
   por unidad y el consumo de masa dejan de corresponderse y nada avisa. Por
   eso aqui salen los dos de la misma constante y la verificacion final los
   compara.
2. **Cada `ProductoCatalogo.receta_id` apunta a la receta de SU terminado**,
   nunca a la de la masa. Apuntando a la masa hay dos terminados
   descendientes, `_unico_terminado_descendiente` devuelve None y marcar un
   pedido como entregado da 422 -- bloqueando el pedido ENTERO, no solo esa
   linea.
3. **Cada congelado terminado lleva `producto_padre_id` a la masa.** Es lo
   que hace que `_es_ancestro_congelado` (`stock.py:956`) NO descuente la
   masa por la linea de subreceta, porque ya la descuenta por la cadena de
   padre. Sin el padre, la masa se descuenta DOS VECES por produccion.

QUE SE CREA (6 filas)
----------------------
    Congelado   "Masa de Pan Brioche"            nivel=masa, receta 54
    Receta      "Pan Brioche Molde"              9 porciones,  PVP 11.850
    Congelado   "Pan Brioche Molde Cocinado"     x9  <- la masa
    Catalogo    "Pan Brioche Molde"              11.850, escondido
    Receta      "Pan Brioche Burger"             75 porciones, PVP 1.420
    Congelado   "Pan Brioche Burger Cocinado"    x75 <- la masa
    Catalogo    "Pan Brioche Burger"             1.420, escondido

Los dos nacen `disponible=False`, que es lo que eligio Felipe: Ema todavia
no sabe si se puede vender. Escondido y no inexistente -- se enciende con el
toggle de /admin/catalogo el dia que lo horneen, igual que el Pan Frances.

EL IVA NACE AL 21% Y HAY QUE REPASARLO
----------------------------------------
Es el `server_default` de la columna, y es el lado barato por el que
equivocarse. Un brioche podria ser "factura de panaderia" al 10,5%, pero eso
se afirma producto a producto desde /admin/catalogo y no lo decide un script
(CLAUDE.md: nunca una heuristica sobre el nombre).

    DATABASE_URL=... python scripts/crear_cadena_pan_brioche.py
    DATABASE_URL=... python scripts/crear_cadena_pan_brioche.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    ProductoCatalogo,
    ProductoCongelado,
    Receta,
    User,
)
from app.routers.recetas import create_receta  # noqa: E402
from app.schemas import LineaRecetaIn, RecetaCreate  # noqa: E402
from app.services.costes import costo_receta  # noqa: E402

CATEGORIA_PANES = 1
RECETA_MASA = 54
NOMBRE_MASA = "Masa de Pan Brioche"
CONGELADO_MASA = "Masa de Pan Brioche"  # mismo nombre que su receta, a proposito

# `porciones` es a la vez porciones_por_lote de la receta y cantidad_por_padre
# del congelado. UNA constante por producto para que no puedan divergir.
VARIANTES = [
    {
        "receta": "Pan Brioche Molde",
        "congelado": "Pan Brioche Molde Cocinado",
        "catalogo": "Pan Brioche Molde",
        "porciones": 9,
        "pvp": 11850.0,
        "descripcion": "",
    },
    {
        "receta": "Pan Brioche Burger",
        "congelado": "Pan Brioche Burger Cocinado",
        "catalogo": "Pan Brioche Burger",
        "porciones": 75,
        "pvp": 1420.0,
        "descripcion": "",
    },
]

MULTIPLICADOR = 3.0


def redondear10(x: float) -> float:
    return round(x / 10) * 10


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

        # --- comprobaciones previas ---
        masa = db.query(Receta).filter(Receta.id == RECETA_MASA).first()
        if not masa or masa.nombre != NOMBRE_MASA:
            print(f"  ABORTADO: la receta {RECETA_MASA} no es '{NOMBRE_MASA}'.")
            sys.exit(1)
        if abs(masa.porciones_por_lote - 1) > 1e-9:
            print(
                f"  ABORTADO: '{NOMBRE_MASA}' tiene {masa.porciones_por_lote} porciones "
                "y se esperaba 1. El costo por molde saldria mal."
            )
            sys.exit(1)

        lote_masa, _ = costo_receta(masa, db)

        if db.query(ProductoCongelado).filter(
            ProductoCongelado.receta_id == RECETA_MASA
        ).first():
            print(f"  ABORTADO: la receta {RECETA_MASA} ya tiene un congelado.")
            sys.exit(1)

        for v in VARIANTES:
            if db.query(Receta).filter(Receta.nombre == v["receta"]).first():
                print(f"  ABORTADO: ya existe la receta '{v['receta']}'.")
                sys.exit(1)
            if db.query(ProductoCongelado).filter(
                ProductoCongelado.nombre == v["congelado"]
            ).first():
                print(f"  ABORTADO: ya existe el congelado '{v['congelado']}'.")
                sys.exit(1)
            if db.query(ProductoCatalogo).filter(
                ProductoCatalogo.nombre == v["catalogo"]
            ).first():
                print(f"  ABORTADO: ya existe el catalogo '{v['catalogo']}'.")
                sys.exit(1)
            v["costo_u"] = lote_masa / v["porciones"]
            v["pvp_calculado"] = redondear10(v["costo_u"] * MULTIPLICADOR)

        # El PVP escrito a mano tiene que coincidir con costo x3 redondeado. Si
        # los precios se movieron desde que se calculo, mejor parar que cargar
        # un multiplicador que nadie decidio.
        for v in VARIANTES:
            if abs(v["pvp"] - v["pvp_calculado"]) > 0.01:
                print(
                    f"  ABORTADO: '{v['receta']}' tiene PVP {v['pvp']:,.0f} escrito a "
                    f"mano pero costo x{MULTIPLICADOR:.0f} redondeado da "
                    f"{v['pvp_calculado']:,.0f}. Se movio algun precio; revisar."
                )
                sys.exit(1)

        print("APLICANDO" if args.apply else "DRY RUN")
        print(f"\n  masa: receta {RECETA_MASA} '{NOMBRE_MASA}', lote ${lote_masa:,.2f}")
        print(f"  congelado nuevo '{CONGELADO_MASA}' (nivel=masa, unidad=u)")
        print("    -> habilita la consumicion declarada en las dos pantallas "
              "de produccion")
        for v in VARIANTES:
            print(f"\n  {v['receta']}")
            print(f"    receta      1 u de '{NOMBRE_MASA}', {v['porciones']} porciones")
            print(f"    costo/u     ${v['costo_u']:,.2f}")
            print(f"    PVP         ${v['pvp']:,.0f}   (x{v['pvp']/v['costo_u']:.2f})")
            print(f"    congelado   '{v['congelado']}' padre=la masa, x{v['porciones']}")
            print(f"    catalogo    '{v['catalogo']}' ${v['pvp']:,.0f}, ESCONDIDO")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        # --- escritura ---
        pos = max((p.position or 0) for p in db.query(ProductoCongelado).all()) + 1
        pc_masa = ProductoCongelado(
            nombre=CONGELADO_MASA,
            categoria="Panes",
            unidad="u",  # la masa se cuenta en LOTES, no en kilos
            receta_id=RECETA_MASA,
            nivel="masa",
            producto_padre_id=None,
            cantidad_por_padre=None,
            is_active=True,
            position=pos,
        )
        db.add(pc_masa)
        db.flush()

        for v in VARIANTES:
            out = create_receta(
                RecetaCreate(
                    nombre=v["receta"],
                    categoria_id=CATEGORIA_PANES,
                    porciones_por_lote=float(v["porciones"]),
                    precio_venta=v["pvp"],
                    es_subreceta=False,
                    lineas=[
                        LineaRecetaIn(subreceta_id=RECETA_MASA, cantidad=1.0, unidad="u")
                    ],
                ),
                user=admin, db=db,
            )
            v["receta_id"] = out["id"] if isinstance(out, dict) else out.id

            pos = max((p.position or 0) for p in db.query(ProductoCongelado).all()) + 1
            db.add(
                ProductoCongelado(
                    nombre=v["congelado"],
                    categoria="Panes",
                    unidad="u",
                    receta_id=v["receta_id"],
                    nivel="terminado",
                    producto_padre_id=pc_masa.id,
                    cantidad_por_padre=float(v["porciones"]),
                    is_active=True,
                    position=pos,
                )
            )

            posicion = max((c.posicion or 0) for c in db.query(ProductoCatalogo).all()) + 1
            db.add(
                ProductoCatalogo(
                    nombre=v["catalogo"],
                    descripcion=v["descripcion"],
                    precio=v["pvp"],
                    categoria="Panes",
                    receta_id=v["receta_id"],  # SU receta, nunca la de la masa
                    disponible=False,
                    posicion=posicion,
                )
            )
            db.commit()

        # --- verificacion ---
        db.expire_all()
        problemas = []

        masa_pc = db.query(ProductoCongelado).filter(
            ProductoCongelado.nombre == CONGELADO_MASA
        ).first()
        if not masa_pc or masa_pc.nivel != "masa":
            problemas.append("el congelado de la masa no quedo con nivel=masa")

        print("\n  escrito. verificacion:")
        for v in VARIANTES:
            r = db.query(Receta).filter(Receta.id == v["receta_id"]).first()
            _, costo_u = costo_receta(r, db)
            pc = db.query(ProductoCongelado).filter(
                ProductoCongelado.nombre == v["congelado"]
            ).first()
            cat = db.query(ProductoCatalogo).filter(
                ProductoCatalogo.nombre == v["catalogo"]
            ).first()

            if abs(costo_u - v["costo_u"]) > 0.01:
                problemas.append(
                    f"{v['receta']}: costo/u {costo_u:.2f}, esperado {v['costo_u']:.2f}"
                )
            if not pc:
                problemas.append(f"{v['congelado']}: no se creo")
            else:
                # LA invariante de este script.
                if abs(pc.cantidad_por_padre - r.porciones_por_lote) > 1e-9:
                    problemas.append(
                        f"{v['receta']}: porciones {r.porciones_por_lote} != "
                        f"cantidad_por_padre {pc.cantidad_por_padre}"
                    )
                if masa_pc and pc.producto_padre_id != masa_pc.id:
                    problemas.append(f"{v['congelado']}: no cuelga de la masa")
                if pc.receta_id != v["receta_id"]:
                    problemas.append(f"{v['congelado']}: receta_id equivocado")
            if not cat:
                problemas.append(f"{v['catalogo']}: no se creo")
            else:
                if cat.receta_id != v["receta_id"]:
                    problemas.append(
                        f"{v['catalogo']}: receta_id apunta a {cat.receta_id} y tiene "
                        f"que apuntar a su terminado ({v['receta_id']})"
                    )
                if cat.disponible:
                    problemas.append(f"{v['catalogo']}: quedo visible y tiene que estar escondido")

            print(f"    receta {v['receta_id']:>3} '{r.nombre}'  costo/u ${costo_u:,.2f}  "
                  f"PVP ${r.precio_venta:,.0f}  congelado {pc.id if pc else '?'} "
                  f"x{pc.cantidad_por_padre if pc else '?'}  catalogo "
                  f"{'escondido' if cat and not cat.disponible else 'VISIBLE'} "
                  f"IVA {cat.iva_pct if cat else '?'}%")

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
