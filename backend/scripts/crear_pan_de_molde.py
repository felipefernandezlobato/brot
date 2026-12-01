"""One-off: crear el Pan de Molde 1kg, blanco e integral.

Felipe el 01/12: "se hace a partir de la masa de pan blanco o negro de masa
madre de 1kg (...) se hace con la misma masa, solo cambia el formato. precio
el mismo que el pan de un kilo de blanco y negro".

SON DOS PRODUCTOS, NO UNO
--------------------------
"La masa de pan blanco O negro" son dos masas distintas con costos distintos,
y sus panes de 1 kg valen $1.590 y $2.550. Un unico "Pan de Molde 1kg" habria
tenido que elegir uno de los dos precios. Confirmado con Felipe el 01/12.

MISMO COSTO QUE EL PAN REDONDO, Y ESO ES CORRECTO
---------------------------------------------------
Cada receta es 1 u de su masa repartida en 20 porciones, exactamente igual que
"Pan Blanco 1kg" (4) y "Pan Integral 1kg" (6): es el mismo kilo de la misma
masa, solo cambia el molde. Asi que el costo por unidad sale identico --
$524,75 el blanco y $844,75 el integral -- y los PVP son los mismos que ya
tienen sus hermanos. No hay nada que recalcular.

Este patron de "varios terminados colgando de una misma masa" ya existe y no
lo inventa este script: Masa Pan Blanco (congelado 26) ya alimenta al pan de
1 kg y al de 500 g, cada uno con su `cantidad_por_padre`. El molde es un
tercer hermano.

QUE SE CREA (x2, blanco e integral)
------------------------------------
    Receta      "Pan de Molde Blanco 1kg"   / "...Integral 1kg"
    Congelado   "Pan de Molde 1kg Blanco Cocinado" / "...Integral Cocinado"
    Catalogo    "Pan de Molde 1kg Blanco"   / "...Integral"

Los congelados y las entradas de catalogo se construyen con el modelo directo
porque sus schemas no exponen `receta_id` / `nivel` / `producto_padre_id` /
`cantidad_por_padre` (gotchas de CLAUDE.md). Las recetas si van por
`create_receta`, que es su endpoint real.

    DATABASE_URL=... python scripts/crear_pan_de_molde.py
    DATABASE_URL=... python scripts/crear_pan_de_molde.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import ProductoCatalogo, ProductoCongelado, Receta, User  # noqa: E402
from app.routers.recetas import create_receta  # noqa: E402
from app.schemas import LineaRecetaIn, RecetaCreate  # noqa: E402
from app.services.costes import costo_receta  # noqa: E402

CATEGORIA_PANES = 1
PORCIONES = 20          # 20 panes de 1 kg por lote, igual que su hermano redondo

# (clave, receta de la masa, congelado de la masa, receta hermana cuyo
#  costo y PVP tiene que replicar, nombres, PVP)
VARIANTES = [
    {
        "clave": "blanco",
        "receta_masa": 25,          # Masa Pan Blanco
        "nombre_masa": "Masa Pan Blanco",
        "pc_masa": 26,
        "hermana": 4,               # Pan Blanco 1kg
        "nombre_hermana": "Pan Blanco 1kg",
        "receta": "Pan de Molde Blanco 1kg",
        "congelado": "Pan de Molde 1kg Blanco Cocinado",
        "catalogo": "Pan de Molde 1kg Blanco",
        "pvp": 1590.0,
    },
    {
        "clave": "integral",
        "receta_masa": 26,          # Masa Pan Negro
        "nombre_masa": "Masa Pan Negro",
        "pc_masa": 27,
        "hermana": 6,               # Pan Integral 1kg
        "nombre_hermana": "Pan Integral 1kg",
        "receta": "Pan de Molde Integral 1kg",
        "congelado": "Pan de Molde 1kg Integral Cocinado",
        "catalogo": "Pan de Molde 1kg Integral",
        "pvp": 2550.0,
    },
]

DESCRIPCION = "Pan de molde de 1 kg, misma masa madre que el pan redondo."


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

        # Premisas: las masas y las hermanas son las que creemos, y el molde
        # no existe todavia en ninguna de las tres capas.
        for v in VARIANTES:
            masa = db.query(Receta).filter(Receta.id == v["receta_masa"]).first()
            if not masa or masa.nombre != v["nombre_masa"]:
                print(f"  ABORTADO: la receta {v['receta_masa']} no es '{v['nombre_masa']}'.")
                sys.exit(1)
            hermana = db.query(Receta).filter(Receta.id == v["hermana"]).first()
            if not hermana or hermana.nombre != v["nombre_hermana"]:
                print(f"  ABORTADO: la receta {v['hermana']} no es '{v['nombre_hermana']}'.")
                sys.exit(1)
            if abs((hermana.precio_venta or 0) - v["pvp"]) > 0.01:
                print(
                    f"  ABORTADO: '{v['nombre_hermana']}' vale {hermana.precio_venta} y se "
                    f"esperaba {v['pvp']}. El precio del molde sigue al suyo; revisar."
                )
                sys.exit(1)
            if abs(hermana.porciones_por_lote - PORCIONES) > 1e-9:
                print(f"  ABORTADO: '{v['nombre_hermana']}' tiene {hermana.porciones_por_lote} porciones, no {PORCIONES}.")
                sys.exit(1)
            pc_masa = db.query(ProductoCongelado).filter(ProductoCongelado.id == v["pc_masa"]).first()
            if not pc_masa or pc_masa.nivel != "masa" or pc_masa.receta_id != v["receta_masa"]:
                print(f"  ABORTADO: el congelado {v['pc_masa']} no es la masa de '{v['nombre_masa']}'.")
                sys.exit(1)
            if db.query(Receta).filter(Receta.nombre == v["receta"]).first():
                print(f"  ABORTADO: ya existe la receta '{v['receta']}'.")
                sys.exit(1)
            _, v["costo_u"] = costo_receta(hermana, db)

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        for v in VARIANTES:
            multi = v["pvp"] / v["costo_u"]
            print(f"  {v['receta']}")
            print(f"    masa        {v['nombre_masa']} (1 u, {PORCIONES} porciones)")
            print(f"    costo/u     ${v['costo_u']:,.2f}   (igual que '{v['nombre_hermana']}')")
            print(f"    PVP         ${v['pvp']:,.0f}   multi {multi:.2f}x")
            print(f"    congelado   '{v['congelado']}' padre={v['pc_masa']} x{PORCIONES}")
            print(f"    catalogo    '{v['catalogo']}' ${v['pvp']:,.0f}")
            print()

        if not args.apply:
            print("  dry run: no se escribio nada. Agregar --apply.")
            return

        creadas = []
        for v in VARIANTES:
            out = create_receta(
                RecetaCreate(
                    nombre=v["receta"],
                    categoria_id=CATEGORIA_PANES,
                    porciones_por_lote=float(PORCIONES),
                    precio_venta=v["pvp"],
                    es_subreceta=False,
                    lineas=[LineaRecetaIn(subreceta_id=v["receta_masa"], cantidad=1.0, unidad="u")],
                ),
                user=admin,
                db=db,
            )
            v["receta_id"] = out["id"] if isinstance(out, dict) else out.id

            pos = max((p.position or 0) for p in db.query(ProductoCongelado).all()) + 1
            pc = ProductoCongelado(
                nombre=v["congelado"],
                categoria="Panes",
                unidad="u",
                receta_id=v["receta_id"],
                nivel="terminado",
                producto_padre_id=v["pc_masa"],
                cantidad_por_padre=float(PORCIONES),
                is_active=True,
                position=pos,
            )
            db.add(pc)

            posicion = max((c.posicion or 0) for c in db.query(ProductoCatalogo).all()) + 1
            db.add(
                ProductoCatalogo(
                    nombre=v["catalogo"],
                    descripcion=DESCRIPCION,
                    precio=v["pvp"],
                    categoria="Panes",
                    receta_id=v["receta_id"],
                    disponible=True,
                    posicion=posicion,
                )
            )
            db.commit()
            creadas.append(v)

        db.expire_all()
        print("  escrito. verificacion:")
        for v in creadas:
            r = db.query(Receta).filter(Receta.id == v["receta_id"]).first()
            _, u = costo_receta(r, db)
            destino = (
                db.query(ProductoCongelado)
                .filter(
                    ProductoCongelado.receta_id == v["receta_id"],
                    ProductoCongelado.nivel == "terminado",
                    ProductoCongelado.is_active.is_(True),
                )
                .first()
            )
            cat = db.query(ProductoCatalogo).filter(ProductoCatalogo.receta_id == v["receta_id"]).first()
            print(f"    {r.id:3} '{r.nombre}' costo/u ${u:,.2f} PVP ${r.precio_venta:,.0f} multi {r.precio_venta / u:.2f}x")
            print(f"        congelado {destino.id} '{destino.nombre}' padre={destino.producto_padre_id} x{destino.cantidad_por_padre:.0f}")
            print(f"        catalogo  {cat.id} '{cat.nombre}' ${cat.precio:,.0f} -> congelado {destino.id}")
            if abs(u - v["costo_u"]) > 0.01:
                print(f"\n  ABORTADO tras escribir: el costo de '{r.nombre}' no coincide con su hermano.")
                sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
