"""Volumenes de venta de un cliente, por semana y por producto.

Solo lectura: no escribe nada en la base.

Cuenta lo mismo que `services/mensual.ventas()` -- unicamente lo que esta en
estado `entregado`, agrupado por `fecha_entrega` -- y suma los DOS canales,
porque Olula pide por los dos: entregas B2B cargadas por el obrador y pedidos
del portal (desde el 29/09/2026). Un conteo que mire un solo canal se deja
afuera la mitad del volumen.

Las semanas son lunes a domingo (`date.isocalendar()`), no semanas de
calendario del mes.

Uso:
    python scripts/volumen_cliente.py [--cliente NOMBRE] [--semanas N]
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def cargar_entorno() -> None:
    """Lee DATABASE_URL de .env.local si no esta ya en el entorno.

    El valor no se imprime nunca: el repo es publico y la credencial ya tuvo
    que rotarse una vez por haber quedado escrita en el historial de git.
    """
    if os.environ.get("DATABASE_URL"):
        return
    env = RAIZ / ".env.local"
    if not env.exists():
        return
    patron = re.compile(r'^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$')
    for linea in env.read_text(encoding="utf-8").splitlines():
        m = patron.match(linea)
        if not m:
            continue
        valor = m.group(2).strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        os.environ.setdefault(m.group(1), valor)


cargar_entorno()
sys.path.insert(0, str(RAIZ / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    ClienteB2B,
    EntregaB2B,
    LineaEntregaB2B,
    LineaPedidoCliente,
    PedidoCliente,
    ProductoCatalogo,
)

ENTREGADO = "entregado"


def lunes_de(f: date) -> date:
    return f - timedelta(days=f.weekday())


def escenario_diario(dias, prods, semanas, por_semana_prod, por_prod,
                     semanas_con_prod, nombres, n) -> None:
    """Reparto diario con los SKUs partidos en dos grupos que se alternan.

    Cada grupo sale la mitad de los dias, asi que lo que va en cada entrega es
    el consumo semanal dividido por `dias / 2`, no por `dias`: si un producto
    llega 3 veces por semana, cada entrega tiene que cubrir ~2,3 dias de venta.

    Los dos grupos se arman balanceando UNIDADES, no contando SKUs a ojo
    (algoritmo LPT: de mayor a menor, cada producto al grupo que va mas flojo).
    Medialunas y croissant son el 50% del volumen de Olula, asi que una
    particion que los deje juntos hace un dia el doble que el otro.

    OJO AL LEER LA SALIDA: balancear el TOTAL no balancea DENTRO de cada
    categoria, y eso no se ve en la linea de "Balance entre grupos". Medido
    con Olula el 2026-12-05: los totales quedan parejos, pero Panes sale
    56 u/semana en un grupo contra 142 en el otro -- 19 contra 47 por
    entrega. Para el obrador eso es un dia de hornada chica y otro de
    hornada grande, que es justo lo que un reparto diario deberia evitar.
    Si molesta, la correccion es correr el LPT por categoria en vez de sobre
    la lista entera; quedo sin hacer porque nadie lo pidio todavia.
    """
    import statistics

    por_grupo = dias / 2

    # Mediana para lo que se vende todas las semanas; para lo esporadico la
    # mediana es 0 y no sirve de nada, asi que va aparte como "a pedido".
    plan: dict[int, float] = {}
    esporadicos: list[tuple[int, float, int]] = []
    for p in prods:
        serie = [por_semana_prod[s].get(p, 0.0) for s in semanas]
        med = statistics.median(serie)
        if med > 0:
            plan[p] = med
        else:
            esporadicos.append((p, por_prod[p] / n, len(semanas_con_prod[p])))

    grupos: dict[str, list[int]] = {"A": [], "B": []}
    carga = {"A": 0.0, "B": 0.0}
    for p in sorted(plan, key=lambda x: -plan[x]):
        g = "A" if carga["A"] <= carga["B"] else "B"
        grupos[g].append(p)
        carga[g] += plan[p]

    print(f"\n\n=== REPARTO DIARIO: {dias} dias/semana, SKUs alternados ===")
    print(f"Cada grupo sale {por_grupo:g} dias por semana, asi que cada entrega "
          f"lleva el consumo semanal / {por_grupo:g}.\n")

    for g, etiqueta in (("A", "GRUPO A  (dias impares)"), ("B", "GRUPO B  (dias pares)")):
        print(f"--- {etiqueta} — {len(grupos[g])} SKUs ---")
        print(f"{'Producto':<34}{'u/semana':>10}{'por entrega':>13}")
        for p in sorted(grupos[g], key=lambda x: -plan[x]):
            print(f"{nombres.get(p, f'#{p}')[:33]:<34}{plan[p]:>10.0f}"
                  f"{plan[p] / por_grupo:>13.0f}")
        print(f"{'TOTAL':<34}{carga[g]:>10.0f}{carga[g] / por_grupo:>13.0f}")
        print()

    desvio = abs(carga["A"] - carga["B"]) / ((carga["A"] + carga["B"]) / 2) * 100
    print(f"Balance entre grupos: {carga['A']:.0f} vs {carga['B']:.0f} u/semana "
          f"({desvio:.1f}% de diferencia)")
    print(f"Volumen por entrega: ~{carga['A'] / por_grupo:.0f} u (impares), "
          f"~{carga['B'] / por_grupo:.0f} u (pares)")
    print(f"Contra el esquema actual Mi+Sa: ~{sum(plan.values()) / 2:.0f} u por entrega")

    if esporadicos:
        print(f"\n--- A PEDIDO ({len(esporadicos)} SKUs, fuera del plan fijo) ---")
        print("Mediana semanal 0: no se piden todas las semanas, no hay cantidad fija.")
        print(f"{'Producto':<34}{'media u/sem':>13}{'semanas con pedido':>21}")
        for p, media, activas in esporadicos:
            print(f"{nombres.get(p, f'#{p}')[:33]:<34}{media:>13.1f}"
                  f"{f'{activas} de {len(semanas)}':>21}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cliente", default="olula", help="subcadena del nombre")
    ap.add_argument("--semanas", type=int, default=0,
                    help="solo las ultimas N semanas (0 = todas)")
    ap.add_argument("--incluir-primera", action="store_true",
                    help="no descartar la primera semana aunque sea parcial")
    ap.add_argument("--dias", type=int, default=0,
                    help="escenario de reparto diario: N dias/semana con los "
                         "SKUs partidos en dos grupos alternos")
    args = ap.parse_args()

    db = SessionLocal()
    try:
        clientes = (
            db.query(ClienteB2B)
            .filter(ClienteB2B.nombre.ilike(f"%{args.cliente}%"))
            .all()
        )
        if not clientes:
            print(f"No hay ningun cliente que coincida con {args.cliente!r}.")
            return 1
        print("Clientes encontrados:")
        for c in clientes:
            print(f"  id={c.id}  {c.nombre!r}  dia={c.dia_entrega_preferido!r}"
                  f"  activo={c.is_active}")
        ids = [c.id for c in clientes]

        nombres = dict(db.query(ProductoCatalogo.id, ProductoCatalogo.nombre).all())

        # (fecha, producto_id, cantidad, canal)
        filas: list[tuple[date, int, float, str]] = []

        b2b = (
            db.query(EntregaB2B.fecha_entrega, LineaEntregaB2B.producto_id,
                     LineaEntregaB2B.cantidad)
            .join(LineaEntregaB2B, LineaEntregaB2B.entrega_id == EntregaB2B.id)
            .filter(EntregaB2B.cliente_b2b_id.in_(ids))
            .filter(EntregaB2B.estado == ENTREGADO)
            .all()
        )
        filas += [(f, p, float(c), "b2b") for f, p, c in b2b]

        portal = (
            db.query(PedidoCliente.fecha_entrega, LineaPedidoCliente.producto_id,
                     LineaPedidoCliente.cantidad)
            .join(LineaPedidoCliente,
                  LineaPedidoCliente.pedido_cliente_id == PedidoCliente.id)
            .filter(PedidoCliente.cliente_id.in_(ids))
            .filter(PedidoCliente.estado == ENTREGADO)
            .all()
        )
        filas += [(f, p, float(c), "portal") for f, p, c in portal]

        if not filas:
            print("\nSin ventas entregadas.")
            return 0

        # Pedidos distintos por canal, para saber cuanto pesa cada uno.
        n_b2b = (db.query(EntregaB2B).filter(EntregaB2B.cliente_b2b_id.in_(ids))
                 .filter(EntregaB2B.estado == ENTREGADO).count())
        n_portal = (db.query(PedidoCliente).filter(PedidoCliente.cliente_id.in_(ids))
                    .filter(PedidoCliente.estado == ENTREGADO).count())

        semanas = sorted({lunes_de(f) for f, _, _, _ in filas})

        # La primera semana del cliente casi siempre es parcial: la relacion
        # arranca un miercoles o un sabado cualquiera, no un lunes, asi que
        # tiene un reparto en vez de dos y hunde cualquier promedio. Se saca
        # por defecto; --incluir-primera la devuelve.
        if not args.incluir_primera and len(semanas) > 1:
            repartos_primera = len({f for f, _, _, _ in filas if lunes_de(f) == semanas[0]})
            if repartos_primera < 2:
                print(f"\n(Se excluye la semana del {semanas[0].strftime('%d/%m')}: "
                      f"solo {repartos_primera} reparto, la relacion arranco a media semana)")
                semanas = semanas[1:]
        if args.semanas:
            semanas = semanas[-args.semanas:]
        corte = semanas[0]
        filas = [r for r in filas if lunes_de(r[0]) >= corte]

        por_semana_prod: dict[date, dict[int, float]] = defaultdict(lambda: defaultdict(float))
        por_prod: dict[int, float] = defaultdict(float)
        semanas_con_prod: dict[int, set[date]] = defaultdict(set)
        # Reparto Mi/Sa. Un reparto en otro dia se cuenta como sabado: el unico
        # que hay (lunes 09/11) es la recuperacion del sabado 07/11 que falto.
        por_dia: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for f, p, c, _canal in filas:
            s = lunes_de(f)
            por_semana_prod[s][p] += c
            por_prod[p] += c
            semanas_con_prod[p].add(s)
            por_dia[p]["Mi" if f.weekday() == 2 else "Sa"] += c

        print(f"\nEntregas B2B entregadas: {n_b2b} | pedidos de portal entregados: {n_portal}")
        print(f"Rango: {min(f for f, _, _, _ in filas)} a {max(f for f, _, _, _ in filas)}"
              f"  ({len(semanas)} semanas con venta)")

        # --- Tabla por semana ---
        prods = sorted(por_prod, key=lambda p: -por_prod[p])
        print("\n=== UNIDADES POR SEMANA ===")
        cab = f"{'Producto':<34}" + "".join(f"{s.strftime('%d/%m'):>8}" for s in semanas) + f"{'TOTAL':>9}"
        print(cab)
        print("-" * len(cab))
        for p in prods:
            fila = f"{nombres.get(p, f'#{p}')[:33]:<34}"
            for s in semanas:
                v = por_semana_prod[s].get(p, 0.0)
                fila += f"{(f'{v:g}' if v else '-'):>8}"
            fila += f"{por_prod[p]:>9g}"
            print(fila)
        tot = f"{'TOTAL':<34}"
        for s in semanas:
            tot += f"{sum(por_semana_prod[s].values()):>8g}"
        tot += f"{sum(por_prod.values()):>9g}"
        print("-" * len(cab))
        print(tot)

        # --- Resumen por producto ---
        # La MEDIANA va primero y el promedio al lado a proposito: hay dos
        # semanas atipicas (la del 02/11 perdio su sabado y la del 09/11 cobro
        # ese reparto atrasado el lunes, asi que suma tres), y el promedio se
        # las come enteras mientras la mediana no. Para decidir cuanto amasar
        # una semana normal, la mediana es el numero.
        import statistics

        n = len(semanas)
        print(f"\n=== POR PRODUCTO  (n = {n} semanas completas) ===")
        print(f"{'Producto':<34}{'mediana':>9}{'media':>8}{'min':>6}{'max':>6}"
              f"{'  Mi':>7}{'  Sa':>7}{'% Mi':>6}")
        print("-" * 83)
        for p in prods:
            serie = [por_semana_prod[s].get(p, 0.0) for s in semanas]
            mi = por_dia[p]["Mi"] / n
            sa = por_dia[p]["Sa"] / n
            reparto = 100 * mi / (mi + sa) if (mi + sa) else 0
            print(f"{nombres.get(p, f'#{p}')[:33]:<34}"
                  f"{statistics.median(serie):>9.0f}{por_prod[p] / n:>8.1f}"
                  f"{min(serie):>6g}{max(serie):>6g}"
                  f"{mi:>7.1f}{sa:>7.1f}{reparto:>5.0f}%")
        print("-" * 83)
        totales = [sum(por_semana_prod[s].values()) for s in semanas]
        tmi = sum(d["Mi"] for d in por_dia.values()) / n
        tsa = sum(d["Sa"] for d in por_dia.values()) / n
        print(f"{'TOTAL':<34}{statistics.median(totales):>9.0f}"
              f"{sum(por_prod.values()) / n:>8.1f}{min(totales):>6g}{max(totales):>6g}"
              f"{tmi:>7.1f}{tsa:>7.1f}{100 * tmi / (tmi + tsa):>5.0f}%")

        # --- Tendencia: primera mitad vs segunda ---
        mitad = n // 2
        print(f"\n=== TENDENCIA  (primeras {mitad} semanas vs ultimas {n - mitad}) ===")
        print(f"{'Producto':<34}{'u/sem ini':>11}{'u/sem fin':>11}{'var':>8}")
        print("-" * 64)
        for p in prods:
            ini = sum(por_semana_prod[s].get(p, 0.0) for s in semanas[:mitad]) / mitad
            fin = sum(por_semana_prod[s].get(p, 0.0) for s in semanas[mitad:]) / (n - mitad)
            var = f"{100 * (fin - ini) / ini:+.0f}%" if ini else "nuevo"
            print(f"{nombres.get(p, f'#{p}')[:33]:<34}{ini:>11.1f}{fin:>11.1f}{var:>8}")
        ini = sum(totales[:mitad]) / mitad
        fin = sum(totales[mitad:]) / (n - mitad)
        print("-" * 64)
        print(f"{'TOTAL':<34}{ini:>11.1f}{fin:>11.1f}{100 * (fin - ini) / ini:>7.0f}%")

        if args.dias:
            escenario_diario(args.dias, prods, semanas, por_semana_prod, por_prod,
                             semanas_con_prod, nombres, n)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
