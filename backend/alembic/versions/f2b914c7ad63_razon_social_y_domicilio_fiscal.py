"""Razon social y domicilio fiscal del cliente

Dos columnas en `clientes_b2b` para que la factura imprima datos LEGALES y no
los internos del obrador.

**`razon_social`.** Hoy la factura imprime `nombre`, que es el apodo con el que
el obrador conoce al cliente -- "Creme", "Olula". En una factura va la razon
social legal, que casi nunca es eso ("Creme" es "Creme heladeria y
pasteleria"). Y `nombre` no se puede reutilizar: esta congelado dentro de los
`referencia_origen` de las entregas (`entrega_b2b:{id}:{nombre}`), en los
informes y en la ficha de cuenta, que es por lo que en la fusion de Creme
(2026-10-20) se decidio dejarlo quieto.

**`domicilio_fiscal`.** `direccion` ya tiene dueno: es la direccion de ENTREGA
("Dean funes 560", "Mitre 1653"), la que el obrador usa para repartir, y la
factura la venia reusando como domicilio del receptor. Desde que el cliente
puede editar sus datos desde el portal eso es peligroso: escribir el domicilio
legal en un formulario rotulado "datos fiscales" pisaria la direccion de
reparto en silencio. Son dos cosas distintas y ahora son dos columnas; el
cliente solo toca la fiscal.

Las dos nullable y SIN respaldo. Vacio significa "no lo dieron" y la factura
cae a `nombre` / `direccion`. Rellenarlas aqui dejaria siete valores plausibles
y probablemente equivocados, que es la forma cara de equivocarse -- la misma
razon por la que `EMISOR_RAZON_SOCIAL` tampoco tiene valor por defecto.

Revision ID: f2b914c7ad63
Revises: d8f3a61c04b7
Create Date: 2026-12-06

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f2b914c7ad63"
down_revision: Union[str, None] = "d8f3a61c04b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("clientes_b2b", sa.Column("razon_social", sa.String(200), nullable=True))
    op.add_column("clientes_b2b", sa.Column("domicilio_fiscal", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("clientes_b2b", "domicilio_fiscal")
    op.drop_column("clientes_b2b", "razon_social")
