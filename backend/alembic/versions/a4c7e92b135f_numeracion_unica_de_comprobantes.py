"""Una sola lista de numeros para remitos y facturas

Hasta ahora el numero de un papel se derivaba del id de su registro con una
letra de canal delante: `B-0042` para una `EntregaB2B`, `P-0042` para un
`PedidoCliente`. La letra no era decorativa -- las dos tablas tienen
secuencias de id independientes y al medirlo en produccion habia **16 ids
presentes en las dos**, asi que sin ella dos papeles firmados distintos se
habrian llamado los dos "Nº 0026", y al guardarlos como PDF uno habria
pisado al otro en la carpeta.

Felipe pidio quitar la letra (2026-12-06) y, visto el choque, la unica forma
de quitarla sin romper nada es dejar de derivar el numero del id: **una lista
propia, compartida por los dos canales**. Es ademas la pieza que hace falta
igual el dia que esto tenga que ser una factura electronica de verdad, porque
ARCA exige correlatividad propia y no el id de una tabla interna.

**No se rellena nada.** La numeracion empieza en 0001 con el primer papel que
se imprima despues del deploy. No se hace backfill de las 95 entregas y
pedidos que ya existen por dos motivos: todavia no se emitio ninguna factura
(o sea que no hay ningun numero que un cliente tenga en la mano y haya que
respetar), y una serie que arranca en 0096 porque existen 95 pedidos que nadie
imprimio es ruido. Un numero se gasta al imprimir, no al vender.

Revision ID: a4c7e92b135f
Revises: f2b914c7ad63
Create Date: 2026-12-06

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a4c7e92b135f"
down_revision: Union[str, None] = "f2b914c7ad63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "comprobantes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("registro_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        # Dos papeles no pueden llevar el mismo numero: es lo que la letra de
        # canal garantizaba antes y ahora garantiza la base. Tambien es lo que
        # convierte una carrera entre dos impresiones simultaneas en un
        # IntegrityError que se reintenta, en vez de en dos papeles iguales.
        sa.UniqueConstraint("numero", name="uq_comprobante_numero"),
        # Y un registro no puede gastar dos: reimprimir un remito, o sacar la
        # factura de un pedido cuyo remito ya se imprimio, devuelve el mismo.
        sa.UniqueConstraint("tipo", "registro_id", name="uq_comprobante_registro"),
    )


def downgrade() -> None:
    op.drop_table("comprobantes")
