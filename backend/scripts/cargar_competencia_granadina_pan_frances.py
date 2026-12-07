"""One-off: el Pan Frances de La Granadina, y arreglar dos notas caducadas (2026-12-07).

Felipe, 07/12: *"la granadina pan frances 5000 el kilo venta al publico"*.
La Granadina no tenia precio de Pan Frances (receta 49); si lo tenian BRUTO
(1.800) y Granadino (4.000), que **son otro negocio** -- el parecido de nombre
es casualidad y este repo ya anota que no hay que fusionarlos.

LAS TRES FILAS DE ESA RECETA NO COMPARAN ENTRE SI, Y ESO VA EN LAS NOTAS
-------------------------------------------------------------------------
Es justo el fallo que la seccion de competencia describe: dos numeros en la
misma fila parecen equivalentes sin serlo.
- BRUTO y Granadino cotizan **por kilo de MASA**.
- La Granadina cotiza por kilo de **pan horneado**, como nosotros.
- Y encima el suyo es **venta al publico** mientras nuestro PVP (2.090) es
  mayorista. El mostrador de BRUTO esta un 24% por encima de su propio
  mayorista, asi que el equivalente mayorista de estos 5.000 rondaria 3.800.

**Las notas de BRUTO y Granadino se reescriben con el MISMO texto**, a
proposito: `numerarNotas()` agrupa por texto, asi que dos avisos identicos
comparten una sola llamada al pie en vez de duplicarla.

Y de paso se les quita *"Producto que todavia no hacemos"*, que **dejo de ser
cierto el 01/12**: la receta 49 pasó de marcador a Pan Frances con su masa,
su cadena de congelados y su entrada de catalogo. Sigue escondido del portal,
que es otra cosa y tambien se dice.

    DATABASE_URL=... python scripts/cargar_competencia_granadina_pan_frances.py
    DATABASE_URL=... python scripts/cargar_competencia_granadina_pan_frances.py --apply
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import date  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import PrecioCompetencia, Receta, User  # noqa: E402
from app.routers.competencia import create_competencia  # noqa: E402
from app.schemas import PrecioCompetenciaCreate  # noqa: E402

RECETA = 49
NOMBRE_ESPERADO = "Pan Francés"
COMPETIDOR = "La Granadina"
PRECIO = 5000.0
FECHA = date(2026, 12, 7)

NOTA_NUEVA = (
    "Precio por kilo de pan horneado y de VENTA AL PUBLICO; nuestro PVP es "
    "mayorista, asi que no comparan directo. El mostrador de BRUTO esta un 24% "
    "por encima de su propio mayorista: a ese ritmo el equivalente mayorista de "
    "estos 5.000 rondaria los 3.800. Ademas su bollito es mas grande -- su menu "
    "dice que 1 kg rinde unos 24 bollitos (~42 g) contra los ~30 g de los nuestros."
)

# Identica en las dos para que compartan una sola llamada al pie.
NOTA_MASA = (
    "Precio por kilo de MASA, no de pan horneado: no compara con nuestro PVP "
    "ni con el de La Granadina, que si son por kilo de pan. Nuestro Pan Frances "
    "existe desde el 01/12 pero sigue escondido del portal."
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        r = db.query(Receta).filter(Receta.id == RECETA).first()
        if not r or r.nombre != NOMBRE_ESPERADO:
            print(f"  ABORTADO: la receta {RECETA} no es '{NOMBRE_ESPERADO}' "
                  f"(es {r.nombre if r else 'inexistente'!r}).")
            sys.exit(1)

        ya = db.query(PrecioCompetencia).filter(
            PrecioCompetencia.receta_id == RECETA,
            PrecioCompetencia.competidor_nombre == COMPETIDOR).first()
        if ya:
            # Una fila nueva del mismo competidor+receta PISA a la vieja en la
            # pantalla (se mapea por nombre), asi que nunca se duplica a ciegas.
            print(f"  ABORTADO: {COMPETIDOR} ya tiene un precio en la receta "
                  f"{RECETA} (id {ya.id}, ${ya.precio:,.0f}). Editar ese, no crear otro.")
            sys.exit(1)

        admin = db.query(User).filter(User.role == "admin").first()
        viejas = db.query(PrecioCompetencia).filter(
            PrecioCompetencia.receta_id == RECETA,
            PrecioCompetencia.competidor_nombre.in_(("BRUTO", "Granadino"))).all()

        print("APLICANDO" if args.apply else "DRY RUN")
        print(f"\n  receta {RECETA} '{r.nombre}', nuestro PVP ${r.precio_venta:,.0f}/kg "
              "(mayorista, por kilo de pan horneado)\n")
        print(f"  NUEVO  {COMPETIDOR}: ${PRECIO:,.0f}/kg  ({FECHA})")
        print(f"         nota: {NOTA_NUEVA[:70]}...")
        for p in viejas:
            print(f"\n  NOTA   {p.competidor_nombre} (${p.precio:,.0f}) se reescribe")
            print(f"         antes: {p.notas!r}")
        print(f"\n         ahora: {NOTA_MASA[:70]}...")

        if not args.apply:
            print("\n  dry run: no se escribio nada. Agregar --apply.")
            return

        create_competencia(
            PrecioCompetenciaCreate(
                receta_id=RECETA,
                competidor_nombre=COMPETIDOR,
                precio=PRECIO,
                fecha_registro=FECHA,
                notas=NOTA_NUEVA,
            ),
            user=admin, db=db,
        )
        for p in viejas:
            p.notas = NOTA_MASA
        db.commit()

        print("\n  escrito. la receta 49 queda con:")
        for p in db.query(PrecioCompetencia).filter(
                PrecioCompetencia.receta_id == RECETA).order_by(
                PrecioCompetencia.precio).all():
            print(f"    {p.competidor_nombre:16} ${p.precio:>9,.0f}  {p.fecha_registro}")
        print(f"    {'(BROT)':16} ${r.precio_venta:>9,.0f}")
        textos = {p.notas for p in db.query(PrecioCompetencia).filter(
            PrecioCompetencia.receta_id == RECETA).all() if p.notas}
        print(f"  {len(textos)} notas al pie distintas para 3 precios "
              "(BRUTO y Granadino comparten).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
