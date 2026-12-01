"""One-off: tres ajustes al catalogo que ve el cliente (2026-12-01).

Felipe, repasando el portal despues de los productos nuevos de hoy:

1. **Esconder el Pan Frances** -- "todavia no lo tenemos". `disponible=False`
   en vez de borrarlo: la receta, el congelado y la cadena quedan montados y
   se enciende con un toggle el dia que lo horneen.

2. **"Pan de Choco" -> "Pan de Chocolate"**, "mas profesional". Pidio el
   cambio para el pedido del cliente, pero se renombra **la cadena entera**
   (receta + los dos congelados + catalogo), porque dejar al cliente viendo
   "Pan de Chocolate" mientras /entregas dice "Pan de Choco Cocinado" es
   exactamente la deriva que CLAUDE.md ya tiene anotada como regla ("Product
   names should match across every stage of a chain", que es lo que motivo el
   rename de "Napolitana Cruda" el 10/09). Verificado que ningun codigo busca
   recetas ni productos por ese nombre.

3. **Vaciar la descripcion de la Pizza Grande.** Felipe: "Pizza de 30 cm, 500
   g de masa. 13 por lote. esto no hace falta para el cliente no?" -- y tiene
   razon por partida doble: "13 por lote" es rendimiento de obrador y no le
   dice nada a quien compra, y el resto ya esta en el nombre del producto
   ("Pizza Grande 30cm 500g"). `descripcion` se renderiza SOLO en el portal
   del cliente (`cliente/page.tsx`); `entregas/page.tsx` muestra unicamente el
   nombre. O sea que ese texto no lo lee nadie del obrador: su unico lector es
   el cliente, y para el sobra. 24 de las 29 entradas del catalogo no tienen
   descripcion, asi que vaciarla es lo normal aca, no una excepcion.

   Se aprovecha para limpiar la del Pan Frances por el mismo motivo ("27 g
   cocidos", "unos 37 por kilo" son datos de produccion). Esta escondido, pero
   asi queda bien escrito para cuando se encienda.

    DATABASE_URL=... python scripts/ajustes_catalogo_cliente_0112.py
    DATABASE_URL=... python scripts/ajustes_catalogo_cliente_0112.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import ProductoCatalogo, ProductoCongelado, Receta, User  # noqa: E402
from app.routers.catalogo_admin import update_producto  # noqa: E402
from app.routers.congelados import update_producto_congelado  # noqa: E402
from app.routers.recetas import update_receta  # noqa: E402
from app.schemas import (  # noqa: E402
    ProductoCatalogoUpdate,
    ProductoCongeladoUpdate,
    RecetaUpdate,
)

CAT_PAN_FRANCES = 28
CAT_PIZZA_GRANDE = 29

# (tipo, id, nombre viejo, nombre nuevo)
RENOMBRES = [
    ("receta", 12, "Pan de Choco Cocinado", "Pan de Chocolate Cocinado"),
    ("congelado", 37, "Pan de Choco Crudo", "Pan de Chocolate Crudo"),
    ("congelado", 8, "Pan de Choco Cocinado", "Pan de Chocolate Cocinado"),
    ("catalogo", 8, "Pan de Choco", "Pan de Chocolate"),
]

DESC_PAN_FRANCES_NUEVA = "Pan francés en bollitos. Se vende por kilo."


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

        modelos = {"receta": Receta, "congelado": ProductoCongelado, "catalogo": ProductoCatalogo}
        for tipo, oid, viejo, _nuevo in RENOMBRES:
            obj = db.query(modelos[tipo]).filter(modelos[tipo].id == oid).first()
            if not obj or obj.nombre != viejo:
                print(f"  ABORTADO: {tipo} {oid} no se llama {viejo!r} (es {obj and obj.nombre!r}).")
                sys.exit(1)

        frances = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == CAT_PAN_FRANCES).first()
        pizza = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == CAT_PIZZA_GRANDE).first()
        if not frances or "Pan Francés" not in frances.nombre:
            print(f"  ABORTADO: el catalogo {CAT_PAN_FRANCES} no es el Pan Francés.")
            sys.exit(1)
        if not pizza or "Pizza Grande" not in pizza.nombre:
            print(f"  ABORTADO: el catalogo {CAT_PIZZA_GRANDE} no es la Pizza Grande.")
            sys.exit(1)

        print(f"{'APLICANDO' if args.apply else 'DRY RUN'}\n")
        print(f"  esconder del portal: {frances.id} '{frances.nombre}' disponible {frances.disponible} -> False")
        print("\n  renombrar la cadena del Pan de Choco:")
        for tipo, oid, viejo, nuevo in RENOMBRES:
            print(f"    {tipo:9} {oid:3} {viejo!r} -> {nuevo!r}")
        print("\n  descripciones (solo las ve el cliente en el portal):")
        print(f"    {pizza.id} {pizza.nombre}")
        print(f"        {pizza.descripcion!r} -> '' (ya esta todo en el nombre)")
        print(f"    {frances.id} {frances.nombre}")
        print(f"        {frances.descripcion!r}")
        print(f"        -> {DESC_PAN_FRANCES_NUEVA!r}")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        for tipo, oid, _viejo, nuevo in RENOMBRES:
            if tipo == "receta":
                update_receta(oid, RecetaUpdate(nombre=nuevo), user=admin, db=db)
            elif tipo == "congelado":
                update_producto_congelado(oid, ProductoCongeladoUpdate(nombre=nuevo), user=admin, db=db)
            else:
                update_producto(oid, ProductoCatalogoUpdate(nombre=nuevo), db=db, admin=admin)

        update_producto(
            CAT_PAN_FRANCES,
            ProductoCatalogoUpdate(disponible=False, descripcion=DESC_PAN_FRANCES_NUEVA),
            db=db,
            admin=admin,
        )
        update_producto(CAT_PIZZA_GRANDE, ProductoCatalogoUpdate(descripcion=""), db=db, admin=admin)

        db.expire_all()
        print("\n  escrito. verificacion:")
        for tipo, oid, _viejo, nuevo in RENOMBRES:
            obj = db.query(modelos[tipo]).filter(modelos[tipo].id == oid).first()
            marca = "ok" if obj.nombre == nuevo else "MAL"
            print(f"    {marca:3} {tipo:9} {oid:3} {obj.nombre!r}")
        f = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == CAT_PAN_FRANCES).first()
        p = db.query(ProductoCatalogo).filter(ProductoCatalogo.id == CAT_PIZZA_GRANDE).first()
        print(f"    {'ok' if not f.disponible else 'MAL':3} catalogo  {f.id:3} '{f.nombre}' disponible={f.disponible} desc={f.descripcion!r}")
        print(f"    {'ok' if not p.descripcion else 'MAL':3} catalogo  {p.id:3} '{p.nombre}' desc={p.descripcion!r}")

        print("\n  lo que ve el cliente ahora:")
        for c in (
            db.query(ProductoCatalogo)
            .filter(ProductoCatalogo.disponible.is_(True))
            .order_by(ProductoCatalogo.posicion, ProductoCatalogo.id)
            .all()
        ):
            if c.id in (8, CAT_PIZZA_GRANDE, 30, 31):
                print(f"    {c.nombre:28} ${c.precio:>9,.2f}  {c.descripcion or ''}")
        if f.disponible:
            print("\n  ABORTADO tras escribir: el Pan Francés sigue visible.")
            sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
