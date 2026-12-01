"""One-off: partir la Pizza en dos tamanos -- chica de 350 g y grande de 500 g.

Felipe el 01/12: las pizzas que van a Salvador Market desde el sabado pasado
son de 500 g, y quiere los dos tamanos como items separados con su precio.
Grande $1.550, chica $1.010 (el que ya tenia).

EL RINDE DE 13 NO ES REDONDEO, ES EL NUMERO QUE DA SU PRECIO
--------------------------------------------------------------
El lote de Masa de Pizza son 6.880 g de masa (todo menos el litro de Tomate,
que es salsa por encima y no va en el bollo) y cuesta $6.709,20. La chica son
20 de 344 g, que es el "350 g" de siempre.

Para la grande, dividir 6.880 entre 500 da 13,76. Con 14 el costo queda en
$479,23 y x3 da $1.440, que NO es el precio que paso Felipe. Con **13** queda
$516,09 y x3 redondeado a 10 da **$1.550 clavado**. O sea que su numero sale
de 13 pizzas por lote, de 529 g cada una -- 500 g nominales mas el recorte.
Confirmado con el 01/12 antes de escribir.

QUE SE RENOMBRA Y POR QUE
--------------------------
La "Pizza" que ya existe ES la chica, asi que se renombra en vez de crear una
tercera. Las tres capas se renombran juntas para que no queden diciendo cosas
distintas:

    receta 44     Pizza           -> Pizza Chica 350g
    congelado 20  Pizza Cocinado  -> Pizza Chica Cocinado
    catalogo 20   Pizza           -> Pizza Chica 350g

Renombrar el catalogo cambia como se ven los pedidos VIEJOS (el nombre se
resuelve en vivo), pero no lo que cobraron: `precio_unitario_snapshot` y
`subtotal` estan congelados en cada linea. Es el mismo movimiento que se hizo
con "Focaccia 1kg" -> "Focaccia 1 bandeja 3kg" el 20/10, y por el mismo
motivo: la pantalla de /entregas muestra UNICAMENTE el nombre, asi que un
"Pizza" a secas no le dice al que arma el pedido cual de las dos es.

LA CATEGORIA "Masas" ESTA MAL Y NO SE TOCA ACA
------------------------------------------------
Tanto el congelado 20 como el catalogo 20 estan en categoria "Masas", que es
donde el portal las agrupa junto a Masa Croissant. Parece un error viejo, pero
cambiarlo mueve de sitio un producto en el portal del cliente y Felipe no lo
pidio. La grande se crea en "Masas" tambien, para que las dos queden juntas:
dejarlas separadas seria peor que tenerlas las dos en el grupo equivocado.

    DATABASE_URL=... python scripts/crear_pizza_grande.py
    DATABASE_URL=... python scripts/crear_pizza_grande.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import ProductoCatalogo, ProductoCongelado, Receta, User  # noqa: E402
from app.routers.catalogo_admin import update_producto  # noqa: E402
from app.routers.congelados import update_producto_congelado  # noqa: E402
from app.routers.recetas import create_receta, update_receta  # noqa: E402
from app.schemas import (  # noqa: E402
    LineaRecetaIn,
    ProductoCatalogoUpdate,
    ProductoCongeladoUpdate,
    RecetaCreate,
    RecetaUpdate,
)
from app.services.costes import costo_receta  # noqa: E402

CATEGORIA_PANES = 1
RECETA_MASA = 7            # "Masa de Pizza"
PC_MASA = 46               # congelado "Masa de Pizza"

RECETA_CHICA = 44
PC_CHICA = 20
CAT_CHICA = 20

NOMBRE_VIEJO_RECETA = "Pizza"
NOMBRE_VIEJO_PC = "Pizza Cocinado"
NOMBRE_VIEJO_CAT = "Pizza"

NOMBRE_CHICA = "Pizza Chica 350g"
NOMBRE_CHICA_PC = "Pizza Chica Cocinado"

NOMBRE_GRANDE = "Pizza Grande 500g"
NOMBRE_GRANDE_PC = "Pizza Grande Cocinado"
NOMBRE_GRANDE_CAT = "Pizza Grande 30cm 500g"
DESCRIPCION_GRANDE = "Pizza de 30 cm, 500 g de masa. 13 por lote."

PORCIONES_GRANDE = 13
PVP_GRANDE = 1550.0
MULTIPLICADOR = 3.0
COSTO_LOTE_ESPERADO = 6709.20   # tolerancia 0,50
CATEGORIA_CONGELADO = "Masas"   # igual que su hermana, ver docstring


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
        chica = db.query(Receta).filter(Receta.id == RECETA_CHICA).first()
        pc_chica = db.query(ProductoCongelado).filter(ProductoCongelado.id == PC_CHICA).first()
        cat_chica = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == CAT_CHICA).first()

        if not masa or masa.nombre != "Masa de Pizza":
            print(f"  ABORTADO: la receta {RECETA_MASA} no es 'Masa de Pizza'.")
            sys.exit(1)
        for obj, esperado, que in (
            (chica, NOMBRE_VIEJO_RECETA, f"receta {RECETA_CHICA}"),
            (pc_chica, NOMBRE_VIEJO_PC, f"congelado {PC_CHICA}"),
            (cat_chica, NOMBRE_VIEJO_CAT, f"catalogo {CAT_CHICA}"),
        ):
            if not obj or obj.nombre != esperado:
                print(f"  ABORTADO: {que} no se llama '{esperado}' (es {obj and obj.nombre!r}).")
                sys.exit(1)
        if db.query(Receta).filter(Receta.nombre == NOMBRE_GRANDE).first():
            print(f"  ABORTADO: ya existe la receta '{NOMBRE_GRANDE}'.")
            sys.exit(1)

        costo_lote, costo_chica = costo_receta(masa, db)
        if abs(costo_lote - COSTO_LOTE_ESPERADO) > 0.50:
            print(
                f"  ABORTADO: el lote de masa cuesta {costo_lote:.2f} y se esperaba "
                f"{COSTO_LOTE_ESPERADO:.2f}. Cambio algun precio: recalcular el PVP."
            )
            sys.exit(1)

        costo_grande = costo_lote / PORCIONES_GRANDE
        pvp_calculado = redondear_a_diez(costo_grande * MULTIPLICADOR)
        if pvp_calculado != PVP_GRANDE:
            print(f"  ABORTADO: x3 sobre {costo_grande:.2f} da {pvp_calculado}, no {PVP_GRANDE}.")
            sys.exit(1)

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        print(f"  lote de Masa de Pizza: 6.880 g de masa, ${costo_lote:,.2f}\n")
        print("  renombrar:")
        print(f"    receta    {RECETA_CHICA:3} '{chica.nombre}' -> '{NOMBRE_CHICA}'")
        print(f"    congelado {PC_CHICA:3} '{pc_chica.nombre}' -> '{NOMBRE_CHICA_PC}'")
        print(f"    catalogo  {CAT_CHICA:3} '{cat_chica.nombre}' -> '{NOMBRE_CHICA}'")
        print(f"\n  crear '{NOMBRE_GRANDE}': {PORCIONES_GRANDE} por lote (529 g c/u)")
        print(f"    costo/u  ${costo_grande:,.2f}")
        print(f"    PVP      ${PVP_GRANDE:,.0f}  (x{MULTIPLICADOR:.0f} redondeado a 10)")
        print(f"    congelado nuevo, padre = {PC_MASA} 'Masa de Pizza', x{PORCIONES_GRANDE}")
        print(f"    catalogo  '{NOMBRE_GRANDE_CAT}' ${PVP_GRANDE:,.0f}")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        update_receta(RECETA_CHICA, RecetaUpdate(nombre=NOMBRE_CHICA), user=admin, db=db)
        update_producto_congelado(
            PC_CHICA, ProductoCongeladoUpdate(nombre=NOMBRE_CHICA_PC), user=admin, db=db
        )
        update_producto(CAT_CHICA, ProductoCatalogoUpdate(nombre=NOMBRE_CHICA), db=db, admin=admin)

        grande = create_receta(
            RecetaCreate(
                nombre=NOMBRE_GRANDE,
                categoria_id=CATEGORIA_PANES,
                porciones_por_lote=float(PORCIONES_GRANDE),
                precio_venta=PVP_GRANDE,
                es_subreceta=False,
                lineas=[LineaRecetaIn(subreceta_id=RECETA_MASA, cantidad=1.0, unidad="u")],
            ),
            user=admin,
            db=db,
        )
        grande_id = grande["id"] if isinstance(grande, dict) else grande.id

        pos = max((p.position or 0) for p in db.query(ProductoCongelado).all()) + 1
        pc_grande = ProductoCongelado(
            nombre=NOMBRE_GRANDE_PC,
            categoria=CATEGORIA_CONGELADO,
            unidad="u",
            receta_id=grande_id,
            nivel="terminado",
            producto_padre_id=PC_MASA,
            cantidad_por_padre=float(PORCIONES_GRANDE),
            is_active=True,
            position=pos,
        )
        db.add(pc_grande)

        posicion = max((c.posicion or 0) for c in db.query(ProductoCatalogo).all()) + 1
        db.add(
            ProductoCatalogo(
                nombre=NOMBRE_GRANDE_CAT,
                descripcion=DESCRIPCION_GRANDE,
                precio=PVP_GRANDE,
                categoria=CATEGORIA_CONGELADO,
                receta_id=grande_id,
                disponible=True,
                posicion=posicion,
            )
        )
        db.commit()

        db.expire_all()
        r = db.query(Receta).filter(Receta.id == grande_id).first()
        _, u = costo_receta(r, db)
        cat_nueva = db.query(ProductoCatalogo).filter(ProductoCatalogo.receta_id == grande_id).first()
        destino = (
            db.query(ProductoCongelado)
            .filter(
                ProductoCongelado.receta_id == grande_id,
                ProductoCongelado.nivel == "terminado",
                ProductoCongelado.is_active.is_(True),
            )
            .first()
        )
        print("\n  escrito. verificacion:")
        print(f"    receta    {r.id} '{r.nombre}' costo/u ${u:,.2f} PVP ${r.precio_venta:,.0f} multi {r.precio_venta / u:.2f}x")
        print(f"    congelado {destino.id} '{destino.nombre}' padre={destino.producto_padre_id} x{destino.cantidad_por_padre:.0f}")
        print(f"    catalogo  {cat_nueva.id} '{cat_nueva.nombre}' ${cat_nueva.precio:,.0f} -> congelado {destino.id}")
        chica_r = db.query(Receta).filter(Receta.id == RECETA_CHICA).first()
        _, u_chica = costo_receta(chica_r, db)
        print(f"    chica     {chica_r.id} '{chica_r.nombre}' costo/u ${u_chica:,.2f} PVP ${chica_r.precio_venta:,.0f} (sin cambios)")

        if destino.id != pc_grande.id or abs(u - costo_grande) > 0.01:
            print("\n  ABORTADO tras escribir: la verificacion no cuadra.")
            sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
