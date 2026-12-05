"""datos para la factura: alicuota por producto y fiscales del cliente

Tres columnas que solo lee la factura imprimible (2026-12-05).

`productos_catalogo.iva_pct` -- NOT NULL con server_default 21 y no nullable:
el 21% es la alicuota GENERAL del IVA, asi que "no se dijo nada" y "va al 21"
son el mismo hecho, no un dato desconocido. El 10,5 (ley de IVA art. 28 inc. g:
pan, galletas, facturas de panaderia y/o pasteleria, galletitas y bizcochos
elaborados exclusivamente con harina de trigo y sin envasar previamente) es la
excepcion que alguien tiene que AFIRMAR producto a producto. Poner la excepcion
por defecto seria equivocarse del lado de cobrar IVA de menos.

Eso significa que al desplegar los 29 productos del catalogo quedan todos al
21%, y la mayoria son pan: hay que repasarlos desde /admin/catalogo antes de
mandarle una factura a nadie. Se deja asi a proposito en vez de adivinar aqui
cuales califican -- depende de con que harina estan hechos y de si van
envasados, y eso lo decide el contador, no una migracion.

`clientes_b2b.cuit` y `clientes_b2b.condicion_iva` -- nullable los dos, al
reves que el anterior: aqui "no lo sabemos todavia" SI es un estado real. Las
fichas existen desde antes y el obrador las ira completando; mientras falten,
la hoja lo dice en vez de imprimir un hueco mudo. `cuit` es texto y no entero:
lleva guiones y un cero a la izquierda no se puede perder.

Revision ID: d8f3a61c04b7
Revises: c71a4e9b02d5
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d8f3a61c04b7"
down_revision: Union[str, None] = "c71a4e9b02d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "productos_catalogo",
        sa.Column(
            "iva_pct", sa.Float(), nullable=False, server_default="21"
        ),
    )
    op.add_column("clientes_b2b", sa.Column("cuit", sa.String(20), nullable=True))
    op.add_column(
        "clientes_b2b", sa.Column("condicion_iva", sa.String(50), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("clientes_b2b", "condicion_iva")
    op.drop_column("clientes_b2b", "cuit")
    op.drop_column("productos_catalogo", "iva_pct")
