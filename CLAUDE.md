# BROT — App Obrador (Bakery Management System)

## Project Overview

**BROT La Panadería** is a comprehensive bakery workshop (obrador) management app for a single-location artisan bakery in Argentina. It covers the full operational cycle: ingredient procurement, recipe costing, production planning, stock management, waste tracking, customer ordering, supplier deliveries, and daily protocols.

- **Currency:** Argentine Pesos (ARS), formatted as `$1.234,56` (dot for thousands, comma for decimals)
- **Language:** Spanish (all UI, labels, domain terms)
- **Location:** Single bakery (one obrador) — no multi-location complexity
- **Users:** Two types — employees (staff/admin) and customers (B2C portal)

---

## Tech Stack

### Frontend
- Next.js (App Router) + TypeScript + Tailwind CSS 4
- React 19
- Recharts (line charts for stock evolution)
- Mobile-first, PWA-enabled
- Deploy to Vercel (free tier)
- Root directory: `frontend/`

### Backend
- FastAPI + SQLAlchemy 2.0 + Pydantic v2 + Alembic
- Python 3.12
- Deploy to Render (free tier)
- Root directory: `backend/`
- Start script: `start.sh` (runs `alembic upgrade head` + uvicorn)

### Database
- Neon PostgreSQL (free tier)
- `DATABASE_URL` env var controls connection
- Falls back to SQLite if `DATABASE_URL` not set
- Pool config: `pool_size=5, max_overflow=10, pool_pre_ping=True, pool_recycle=300`

### Project Structure
```
brot/
  frontend/         # Next.js app
  backend/          # FastAPI app
  design/           # Logo and branding assets
  CLAUDE.md         # This file
  render.yaml       # Render deploy config
```

---

## Branding

Applied from the studio's **Manual de Identidad BROT** on 2026-10-12, replacing
the earlier placeholder branding (`#004225` + EB Garamond/DM Sans). Source files
live in `design/identidad/` — read `design/identidad/README.md` before touching
any brand value.

- **Name:** BROT La Panadería
- **Logo:** three authorized versions in `frontend/public/logos/`, each in verde /
  negro / crema. Use via `<BrotLogo variante= color=>`; see that component and
  `frontend/public/logos/README.md` for which version goes where (manual §3.1)
  and the 150px minimum width (§3.4). `design/image (1).png` is the OLD logo,
  superseded — don't use it.
- **Palette (manual §2):** Verde Brot `#25422a`, Chocolate `#3a2a26`, Blanco
  harina `#eee3d2`, Negro `#000000`, Pistacho `#9ca57e`, Trigo Tostado `#7e655b`
  — these are the *rendered* values, not the written hex. Read trap 1 below
  before changing any of them.
- **Illustrations (manual §5):** character + product line drawings in
  `frontend/public/ilustraciones/`, wired through `src/lib/ilustraciones.ts`
  (`ilustracionProducto()` picks one per catalog product; `PERSONAJE.*` for
  empty states). Black line art — light backgrounds only.
- **Fonts (manual §4):** Gelica (títulos, uppercase) + New Reason (subtítulos
  Medium, cuerpo Regular). Self-hosted woff2 in `frontend/public/fonts/`, NOT
  Google Fonts.
- **Tone:** Artisan, warm, professional

### Two traps in the brand files

**1. The palette is NOT the hex the manual writes.** The manual writes Verde Brot
`#2c412c`, but its own PDF *renders* that swatch as `#25422a` — seven points less
red. That deck is ICC-managed (48 `/ICCBased` spaces, no `/DeviceRGB`), so every
colour goes through a profile conversion on screen and doesn't land on the sRGB
hex printed beside it. The same shift affects all six brand colours.

Felipe compared the app against page 8 twice and chose **how the manual looks**
over the written hex (2026-10-12, reaffirmed 2026-10-13), so the tokens in
`globals.css` are the measured values. The official logo SVGs ship in `#2c412c`
and were **recoloured to match** — otherwise the logo clashes with its own
background. If anyone re-downloads the logos from the Drive they must be
recoloured again, or the whole palette reverted to the written hex. Both
together, never one alone.

**2. The Gelica `.otf` files are mislabeled.** `Gelica-Medium.otf`,
`Gelica-Semi-Bold.otf` and `Gelica-Extra-Light.otf` are **italics** — ITALIC bit
set in `OS/2.fsSelection`/`head.macStyle`, ~190 units of real slant vs ~10 for the
upright faces. So the only upright Gelica weights are **300/400/700/900**; there
is no upright 500 or 600. Ask the studio rather than deriving one from those
files. New Reason has no such problem (all five weights upright).

---

## Authentication

### Employee Auth (Pattern B — PIN login con roles)
Grilla de nombres → PIN de 4 dígitos (bcrypt), JWT HS256 de 30 días en
`localStorage.brot_token`. Roles `admin` / `staff`. Admin sembrado al arrancar:
name="Admin", PIN="0000".

### RBAC
Tabla `Permission` (`role`, `module`, `action` ∈ view/create/edit/delete),
configurable desde `/admin` sin tocar código. Backend: dependencia
`require_permission(module, action)` → 403. Frontend: `usePermission(module, action)`
(`lib/permissions.ts`) y `<PermissionGate module= action=>`.

### Customer Auth (Email + Password)
Email + contraseña (bcrypt), JWT de 30 días en `localStorage.brot_customer_token`,
login aparte en `/cliente/login`. **Autentica contra `ClienteB2B`; no existe un modelo
`Cliente`** — el usuario del portal y el cliente de reparto son el mismo registro. La
migración `b1e4f5a2c890` (2026-08-13) unificó los dos conceptos y el modelo `Cliente`
quedó huérfano en `models.py` hasta que se borró el 2026-10-16.
`ClienteB2B.password_hash` es nullable y el login filtra `isnot(None)`, así que un
cliente de reparto sin contraseña simplemente no tiene acceso al portal. Ver "Un
cliente que ya existe y se registra solo..." más abajo.

`AuthGuard` mira el tipo de token y redirige al login que toca.

---

## Módulos

Once módulos sobre un único obrador. Esta tabla es solo el mapa; el detalle de cada uno
está en su código y en las notas de abajo.

| # | Módulo | Ruta | Núcleo |
|---|---|---|---|
| 1 | Stock Materia Prima | `/stock` | `Ingrediente` + `InventarioRegistro`. Doble unidad: compra (como se compra) vs uso (como la consume la receta) |
| 2 | Stock Congelado | `/congelados` | `ProductoCongelado` + lotes `StockCongelado`, FIFO y vencimiento |
| 3 | Mermas | `/mermas` | Por ingrediente o producto; motivo `caducado`/`dañado`/`produccion`/`otro`; costo congelado al registrar |
| 4 | Calendario Producción | `/produccion` | `TareaProduccion` (plan semanal, días 1-6) + `RegistroProduccion` (lo realmente hecho) |
| 5 | Escandallos | `/escandallos` | `Receta`/`LineaReceta`, costeo recursivo con detección de ciclos, PVP y multiplicador |
| 6 | Ingredientes y precios | `/ingredientes` | `HistorialPrecio` automático en cada cambio, `Proveedor`, `PrecioProveedor` |
| 7 | Pedidos a proveedores | `/pedidos` | `Pedido`/`LineaPedido`, ciclo `borrador` → `enviado` → `recibido`; al recibir mueve stock |
| 8 | Portal del cliente | `/cliente` | `PedidoCliente`/`LineaPedidoCliente`, `ProductoCatalogo`; entrega solo miércoles y sábado; se paga al recibir |
| 9 | Entregas de proveedor | — | **No construido** |
| 10 | Entregas B2B | `/entregas` | `ClienteB2B`, `EntregaB2B`, `LineaEntregaB2B` + volumen por período |
| 11 | Protocolos | `/protocolos` | Plantilla → completado, frecuencias `apertura`/`cierre`/`semanal`/`mensual`; temperaturas de cámaras |

Portal y B2B comparten los estados de un pedido:
`pendiente` → `confirmado` → `en_preparacion` → `listo` → `entregado`. **No hay
`cancelado`**: un pedido que no va se borra. Ver `EstadoPedidoBadge` más abajo.

### Lo que la spec original prometía y NO existe
Varias notas de abajo tropezaron con esto; no asumir que están.
- **Entregas de proveedor** (módulos 9 y 12 de la spec original): no hay modelo ni rutas.
- **Auto-generación de pedidos recurrentes.** `PedidoRecurrente`/`LineaPedidoRecurrente`
  existen como plantilla, pero **no hay scheduler**: nada crea un `PedidoCliente` a
  partir de ellas cada semana.
- **Tiempo de producción máquina/humano.** Lo único que existe es
  `RegistroProduccion.duracion_real` (minutos, un entero, sin separar máquina de
  persona). No hay `POST /api/produccion/tiempos`.
- **Importación masiva** (CSV/Excel, formularios multi-fila, facturas PDF). La carga
  histórica se hizo con `scripts/` y `load_historical.py`, no por pantalla.
- **Backup y export CSV.** `backup` figura como módulo de permisos, pero no hay endpoint.

---

## Key Patterns (replicated from existing apps)

### Backend Patterns
- **CRUD structure:** `_to_out()` helper → list/get/create/update/delete with existence checks and referential integrity guards
- **Price history:** Auto-record `HistorialPrecio` on every ingredient price change
- **Snapshot pricing:** Freeze prices on order lines at creation time — future price changes don't affect historical records
- **Import flow:** Three-step extract → preview → confirm for PDF invoice imports
- **Idempotent seed:** `seed_data()` called on startup, checks existence before inserting
- **Alembic migrations:** Run automatically on deploy via `start.sh`

### Frontend Patterns
- **AppShell:** `ToastProvider` → `AuthGuard` → `AppShellInner` (header + nav)
- **Navigation:** Sidebar on desktop, bottom tab bar on mobile
- **API client:** `apiFetch<T>()` wrapper with token injection + 401 redirect
- **Optimistic updates:** Fake completion → API call → replace with real data or revert
- **Draft persistence:** Save form state to `sessionStorage`, restore on page load
- **Window focus refresh:** Re-fetch data on `window.addEventListener("focus")`
- **Mobile-first:** 44px touch targets, `touch-manipulation`, `env(safe-area-inset-bottom)`, `inputMode="decimal"` for number fields, comma→dot conversion for decimal input
- **No `router.push()` for tabs:** Use `useState` + `window.history.replaceState()` for in-page navigation

### UI Conventions
- **Color palette** — all of it lives in `@theme` in `frontend/src/app/globals.css`,
  which carries the reasoning for every derived value. Use the tokens, never a raw
  hex: a hardcoded hex silently survives a palette change. (The 2026-10-12 rebrand
  found ~70 of them — Producción and every Recharts chart were still drawing the
  old green after the tokens had moved, because Recharts takes colour strings and
  `produccion/page.tsx` used `bg-[#004225]` arbitrary values instead of `bg-brot`.)
  - Primary: `bg-brot` `#2c412c` (Verde Brot), hover `brot-dark`
  - Page background: `bg-cream` `#e2d7c5`
  - Cards: `bg-card` `#ece3d4` (Blanco harina) + `border-cream-dark`
  - Input focus: green ring
  - Text: `text-text` near-black; muted: `text-warm-gray` (5.50:1)
  - **No pure white.** It isn't in the palette; 339 white cards on the warm
    background read as boxes stuck on top (Felipe, 2026-10-12). `bg-white/10..20`
    overlays on Verde Brot are intentional and stay.
  - `pistacho` is 2.02:1 on the background — fill/background only, never text
- **A class sweep is not enough when changing the palette.** Tokens only reach
  Tailwind classes. Three things sit outside them and were each missed once:
  Recharts props (raw colour strings), `bg-[#hex]` arbitrary values, and
  **inline `style={{ backgroundColor: ... }}`** — the pivot's sticky "Ud."
  column had a literal `"white"` there and showed as white boxes on the beige
  for a day. Grep for `backgroundColor:`/`rgb(` too, not just the hex.
- **Numbers in columns use `tabular-nums`, not `font-mono`.** `font-mono`
  resolves to the system monospace, which is neither brand face — it was on 14
  cells, 86 rendered elements on Escandallos alone. New Reason ships the `tnum`
  feature in all five weights, so `tabular-nums` keeps digits fixed-width in the
  brand font. The only legitimate `font-mono` left is in two admin screens
  showing literal DB table and CSV column names.
- **Headings:** the `.titulo` utility (Gelica + uppercase + tracking), defined once
  in `globals.css`. Don't re-spell the font on each page.
- **Inline editing:** Click value → replace with input → save on Enter/blur. **Exception: any edit that writes to a shared/production data store (e.g. correcting a stock count) must NOT save on blur** — a stray click or a mouse-wheel scroll over a focused `<input type="number">` (which Chrome/Firefox treat as increment/decrement) can silently trigger a real write otherwise. Use the safer pattern instead: a pencil icon visible only on hover to enter edit mode (plain click on the value does nothing), explicit ✓/✕ buttons to confirm/cancel (Enter still works, blur/Escape/✕ all cancel without saving — implemented by checking `e.relatedTarget` against the edit group's container in `onBlur`, not a naive always-cancel), and `onWheel`/`ArrowUp`/`ArrowDown` blocked on the input. See `frontend/src/app/stock/page.tsx` and `congelados/page.tsx`'s `TabHistorial` for the reference implementation (added 2026-08-21 after two accidental production edits with the naive version).
- **Toast notifications:** Auto-dismiss 3s, stacked, bottom-right, green for success, red for error
- **Loading state:** Simple `Cargando...` centered text
- **Filters:** Client-side `.filter()` on fetched data, with search + category chips
- **Stock/inventory input pattern (card grid):**
  - Category filter chips at top, search bar + counter ("0 / 23") on same row
  - Items grouped by category (header in green uppercase)
  - Grid of cards: 1 col mobile, 2 tablet, 3 desktop
  - Each card: product name (green), "hace Xd" subtitle, number input + unit
  - Filled cards get highlighted border/bg (`border-brot/40 bg-brot/5`)
  - Sticky submit bar at bottom with count + "Registrar Stock" button
  - Draft persistence via sessionStorage
- **History/historial pattern (pivot table + chart):**
  - Two-level chart selector: category chips → expand to show individual items
  - "Todos" button to select all items across categories
  - Recharts LineChart for evolution over time
  - Pivot table below: items as rows (sticky left), dates as columns (most recent left), horizontal scroll
  - Compact text (`text-xs`), unit in own column, zebra striping, zero values in red
  - Default date range: 90 days
- **Tab navigation within pages:** Use `useState` + `window.history.replaceState()` for in-page tabs (e.g., Registrar | Historial)

### Multi-level Production Chain
Products have 4 levels tracked in `ProductoCongelado.nivel`:
- `masa` → Masas base (consume ingredientes from Stock MP)
- `semi` → Bastones, congelados (consume masas from Stock Congelado)
- `crudo` → Productos armados sin cocinar (consume bastones)
- `terminado` → Producto final listo para venta (consume crudos 1:1)

Each product has `producto_padre_id` (FK to parent) and `cantidad_por_padre` (how many from 1 parent).
Production via `POST /api/produccion/producir` with `producto_id`, `cantidad_producida`, `fecha`, optional `consumo_padre_declarado`.
Stock service: `services/stock.py` → `producir_producto()`.
Calendar tasks have `producto_congelado_id`; `GET /api/produccion/dia` adds `consumo_padre_label` per task (see below).
Stock effects ONLY via `/produccion/producir` (removed old `_aplicar_efectos_stock`).

**Consumption of the parent can be declared by hand (generalised 2026-10-13).**
`RegistroProduccion.consumo_padre_declarado` (was `bastones_consumidos`) holds
how much of the PARENT product was consumed. Empty = derive it as
`cantidad_real / cantidad_por_padre`, which is what every record before that
date did. **`services/stock.py::admite_consumo_declarado(padre)` is THE one
definition** of which parents allow it: any `nivel` of `semi` or `masa`. Until
2026-10-13 that rule was written out four times — twice in the backend, once in
each of the two production screens — and depended on the product's *name*
(`"baston" in nombre.lower()`), so only bastones qualified.

Why masas needed it: one lote of Masa Pan Blanco nominally yields 20 panes de
1 kg or 36 de medio, so the standard bake (24 + 30) derives
`24/20 + 30/36 = 2,0333` lotes against the 2 actually mixed — 724 g short every
cycle, booked as a negative adjustment lot. Over Aug–Oct that accounted for
~0,47 of a +6,97-lote gap on Masa Pan Blanco; the other ~6,5 lotes is bread
baked without being logged, which this does not fix.

**The 36 is correct — do not "fix" it.** An earlier attempt moved it to 40
reasoning "same masa, so medio kilo = half a bollo = 547 g"; the bench
contradicted the premise (the bollos are cut at 600 g = 21.865/36, and the
product name is a commercial label, not the bollo's weight). See
`scripts/restaurar_rendimiento_pan_36.py`. Same file notes the real open issue:
the medio kilo carries 55,6% of the 1 kg's dough but sells at exactly half, so
it returns 2,24× against 2,49×.

`cantidad_por_padre` still drives COSTING (`costo_por_unidad_congelado` divides
the parent's cost by it and never reads production history), so a declared
consumption moves stock only — no product cost changes. The input in both
production screens is labelled with the parent's actual name
(`consumo_padre_label` from `GET /dia`), not a fixed "bast." that said nothing
when logging bread. It used to carry an `auto` placeholder (empty means
derived); Felipe asked for it blank on 2026-10-15, so the box is empty — the
label next to it already says which masa/bastón it is.
Input schemas accept `bastones_consumidos` as an alias — Vercel and Render
deploy separately, so an old frontend talks to a new backend during the window,
and without it Pydantic drops the unknown key and silently reverts to derived.
`ProduccionRequest` in `routers/produccion.py` is a FOURTH input schema that is
easy to miss when touching this (it was, once).

**Masa stock is counted in lotes, not portions.** For a masa recipe with `porciones_por_lote > 1` (Masa Croissant=9, Medialuna=6, Hojaldre=3), `u` of physical STOCK means "1 lote", not "1 portion" — entering "1.5" for an "u receta" task means 1.5u on the shelf, not 13.5. The ×9/×6/×3 only converts lotes → downstream bastones, it never scales the masa's own stock count. `producir_producto(db, producto_congelado_id, cantidad_producida, lotes, ...)` takes `lotes` (for ingredient/subreceta scaling) as an explicit parameter separate from `cantidad_producida` (physical qty added to stock) — they used to be derived from each other via multiplication, which quietly inflated the masa's own stock by the same factor used to fix ingredient deduction. `lotes_de_receta()` in `produccion_registro.py` computes `lotes`: "u receta" tasks already measure batches directly (`lotes = cantidad`), everything else measures finished pieces and divides by `porciones_por_lote`.

**Stock is allowed to go negative, on purpose (reworked 2026-08-19).** Both `deducir_materia_prima()` and `deducir_congelado_fifo()` used to clamp at zero when a request exceeded what was on hand — that silently hid the exact bug they exist to surface: e.g. yesterday's Croissant production never got logged, so today's real B2B delivery of Croissants should leave Croissant stock visibly negative, not "0". `deducir_materia_prima()` just subtracts unclamped now (`InventarioRegistro` is a single running snapshot, nothing else to touch). `deducir_congelado_fifo()` is a FIFO over `StockCongelado` lots, so once real lots run out it books the remainder on a synthetic negative-quantity lot via `crear_lote_ajuste()` (`services/stock.py`) — `is_active=True` so it counts in `get_saldo_congelado()`'s sum, and it gets its own `ConsumoFifoDetalle` row so a later reversal (`_restaurar_lotes`) puts the exact amount back on it like any real lot, landing it back at 0. `crear_lote_ajuste()` is shared with `produccion_registro._revertir_salida_congelado()`, which already created an ad-hoc negative lot for a different scenario (a produced batch already consumed downstream by the time it's reversed) — same "debit stock we can't source from a real lot" shape, now one implementation. The movement recorded in `MovimientoStock` is always the *full* theoretical demand (never the old clamped `consumo_real`), which is what keeps `get_saldo_congelado()`/ledger sums and `scripts/reconciliar_ledger_*.py`'s "physical minus ledger" diff meaningful — see the NOTE added to both reconciliation scripts' docstrings: a live negative balance from this now moves in lockstep with the ledger and won't show up as a diff there, only a genuine missing historical baseline will. Also flushes after each `StockCongelado` mutation for the same `autoflush=False` reason as materia_prima (see below). `get_saldo_congelado()` now delegates to a batched `get_saldos_congelado(db, ids=None)` (same `ids=None`-means-everything convention as `historial_movimientos_acumulado()`), which `GET /api/dashboard/flujo` also uses directly — its old "most-recently-dated lot per product" query under-/over-counted any product with more than one active lot and is gone.

### Subrecetas without their own stock (e.g. Masa Madre)
Most subrecetas (bastones, Masa Croissant/Medialuna/Hojaldre) have their own `ProductoCongelado` and are produced/stocked separately — their ingredients are deducted once, when THEY are produced, and the parent-chain consumption above just draws down that existing stock. Masa Madre is different: it's never produced/stocked on its own (no `ProductoCongelado` points at its `Receta`), it's fed daily and used inline wherever a recipe calls for it.
- `producir_producto()` only auto-deducts direct `ingrediente_id` lines by default. For a `subreceta_id` line, it checks `_tiene_stock_propio()` (does a `ProductoCongelado` reference that sub-recipe?) — if not, it recurses into that sub-recipe's own lines via `_consumir_ingredientes_subreceta()` and deducts the real ingredients right then. If the subreceta DOES have its own stock, the line is left alone (already handled by the parent-stock path) to avoid double-consuming.
- Gotcha: `SessionLocal` is `autoflush=False`. Deducting the same ingredient twice within one production (direct line + via a stockless subreceta) needs an explicit `db.flush()` after each `InventarioRegistro` write in `deducir_materia_prima()`, or the second deduction reads a stale balance.
- Masa Madre: Receta id=38, `es_subreceta=True`, `porciones_por_lote=1`, `unidad_rendimiento="kg"` = 0.5kg Harina 00 Pizza + 0.5L Agua. Used by Masa Pan Blanco/Negro, Amasar Focaccia (1600g), Barra Blanca/Integral 350g.
- Pure: Receta id=39, same pattern, `porciones_por_lote=825`, `unidad_rendimiento="g"` = 125g Papa Deshidratada + 0.7L Agua → 825g. Used only by Amasar Focaccia.
- Movement labeling: ingredients consumed via a stockless subreceta get their own movement labeled with the SUBRECETA's name, not the parent recipe's — see Movement Descriptions below.
- Gotcha: a `LineaReceta` for an ingredient must use a unit in the SAME family (peso vs volumen) as that ingredient's own `unidad_uso`. Agua's `unidad_uso` is "litro" (volumen); a line stored as "700g" (peso) makes `convertir()` throw the moment the recipe is actually produced — regardless of date, easy to mistake for a backdating bug.

### Focaccia (reworked 2026-08-17/18)
Two-stage chain, Viernes/Sabado: "Amasar Focaccia" (id=36, subreceta, `porciones_por_lote=1`, "u receta") produces "Masa de Focaccia" (renamed from "Focaccia Cruda"); "Cocinar Focaccia" (id=37, `porciones_por_lote=3` — cost per bandeja) consumes it via a subreceta line and produces "Focaccia" (renamed from "Focaccia 1kg"), `cantidad_por_padre=3` (1 masa → 3 bandejas 70x40). Batch: 4kg Harina 000, 2.2L Agua, 1.6kg Masa Madre, 110g Sal, 3g Levadura, 0.41L Aceite Oliva, 825g Pure.
A new `TareaProduccion` MUST have `cantidad_planificada` set or the day-view quantity input never renders (`frontend/src/app/produccion/page.tsx` gates the whole input block on `!== null`, not just uses it as a hint).

### Pizza / Pan Lomo (extra-only, no fixed day; Pan Lomo added 2026-09-03)
Same two-stage masa→terminado chain as Focaccia, but produced as-needed rather than on a fixed weekly day, so there is deliberately no `TareaProduccion` row for either — production is logged directly as an "extra" `RegistroProduccion` (`tarea_id=None`, `titulo_extra` set to the product name, `receta_id`/`producto_congelado_id` set to the masa or terminado stage being logged).
- **Renamed 2026-09-29** (see "Recipe names follow the product" below): Receta 7 "Pizza 350g" → **"Masa de Pizza"**, Receta 44 "Formar y Cocinar Pizza" → **"Pizza"**, Receta 46 "Formar y Cocinar Pan Lomo" → **"Pan Lomo"**. Ids unchanged; the old names appear below and in `seed.py`/`scripts/` for historical reference.
- Pizza: Receta 7 "Pizza 350g" (masa, `porciones_por_lote=1`) → Receta 44 "Formar y Cocinar Pizza" (terminado, `porciones_por_lote=20`, references Receta 7 as a `subreceta_id` line). ProductoCongelado 46 "Masa de Pizza" (`nivel="masa"`, `receta_id=7`) → ProductoCongelado 20 "Pizza Cocinado" (`nivel="terminado"`, `receta_id=44`, `producto_padre_id=46`, `cantidad_por_padre=20`). Batch: 300g Semolín, 3700g Harina 00 Pizza, 20g Levadura, 110g Sal, 2.6L Agua, 0.15L Aceite Oliva, 0.05L Tomate.
  - **Desde el 2026-12-01 hay DOS tamaños** y los nombres de arriba cambiaron: la 44 es "Pizza Chica 350g" y el congelado 20 "Pizza Chica Cocinado". Ver la sección "La Pizza se partió en dos tamaños" más abajo.
- Pan Lomo: identical batch minus the Tomate line. Receta 45 "Masa de Pan Lomo" (masa) → Receta 46 "Formar y Cocinar Pan Lomo" (terminado, `porciones_por_lote=27`, `precio_venta=875`). ProductoCongelado 47 "Masa de Pan Lomo" (masa) → ProductoCongelado 48 "Pan Lomo Cocinado" (terminado, `producto_padre_id=47`, `cantidad_por_padre=27` — yield differs from Pizza's 20).
- Pan Lomo was set up with no production history logged yet (Felipe: "fue antes de que tuviéramos el sistema") — only a 1u `dañado` merma (2026-09-03) and two manual counts (9u @ 2026-08-13, 8u @ 2026-09-03) exist. Calculado will show as a discrepancy against both counts until real production gets logged; this is expected, not a bug.
- **Gotcha: `ProductoCongeladoCreate`/`ProductoCongeladoUpdate` (`schemas.py`) do not expose `receta_id`/`nivel`/`producto_padre_id`/`cantidad_por_padre` at all** — `POST`/`PUT /api/congelados/productos` cannot set up a new masa→terminado chain. There is no dedicated endpoint for it either. Setting these fields means constructing `ProductoCongelado` rows directly via the SQLAlchemy model (a plain `db.add()`/`commit()`, mirroring the shape of existing rows) rather than through the API. This is catalog/config data, not the append-only ledger — it does NOT fall under the "never hand-edit `MovimientoStock`/`StockCongelado`" rule above, which is specifically about stock *movements*, not product/recipe catalog rows.
- **Same gotcha exists one layer up, on `ProductoCatalogo.receta_id`** (found 2026-09-10 on Pan Lomo): `ProductoCatalogoCreate`/`Update` don't expose `receta_id` either, so a catalog item created for B2B/customer-portal sale can end up with `receta_id=NULL` even though its `ProductoCongelado`/`Receta` chain is fully set up. `deducir_congelado_por_catalogo()` (`services/stock.py`) returns `None` immediately when `cat.receta_id` is falsy, which surfaces as a 422 ("No se pudo resolver el stock congelado para 'X'") the moment anyone tries to mark a B2B entrega containing that product as `entregado` — blocking the WHOLE entrega, not just that product's line. Fix is the same as above: a plain `UPDATE productos_catalogo SET receta_id=...` directly on the row, not through any endpoint.

### Recipe names follow the product, not the process (renamed 2026-09-29)
A terminado's `Receta` is named after the **product** everywhere: Croissant, Medialuna, Palmerita, Pan Blanco 1kg, Barra Blanca 350g. Three chains — the ones built later — broke that and were named after the process instead. Pizza had it outright backwards: the *masa* recipe was called "Pizza 350g" (a product name) while the *product* recipe was "Formar y Cocinar Pizza", so searching "Pizza" in Escandallos surfaced the dough. Renamed:

| Was | Now | Stage |
|---|---|---|
| Formar y Cocinar Pizza | Pizza | terminado |
| Pizza 350g | Masa de Pizza | masa |
| Formar y Cocinar Pan Lomo | Pan Lomo | terminado |
| Cocinar Focaccia | Focaccia | terminado |
| Amasar Focaccia | Masa de Focaccia | masa |

The new names match their `ProductoCongelado` rows, which were already correct. **`TareaProduccion` titles were deliberately NOT renamed** — "Amasar Focaccia"/"Cocinar Focaccia" are right in the production calendar, because there they describe the day's work. That mismatch is most likely how the recipes got their names in the first place.
Renaming is safe: no live code looks recipes up by name (`seed.py` mentions "Pizza 350g" but bails on `if db.query(Receta).count() > 0`, so it only ever runs against an empty table), and `RegistroProduccion.titulo_extra` history already stores product names. This extends the same rule CLAUDE.md already records for `ProductoCongelado` names (the "Napolitana Cruda" → "Pan de Choco Crudo" rename, 2026-09-10).

### PVP is set from a cost multiplier, rounded to the nearest 10 (applied 2026-09-29)
Felipe prices off `costo/u × multiplicador`, then rounds to the nearest ten — "que quede 1550 o 1540, no 1541".

**Estado medido el 2026-10-20: TODO está a ×3,0, y los 22 productos del catálogo coinciden al peso con el PVP de su receta.** Los cuatro panes de molde (Pan Blanco 0.5/1kg, Pan Integral 0.5/1kg) estaban a ×2,5 el 2026-09-29 y ahora están a 2,99-3,01 — o sea que la subida del pan se aplicó, incluido el mayor costo de la harina integral del 2026-10-15 (Pan Integral 1kg: PVP 2.550 sobre costo 851,76). La nota anterior decía ×2,5 para esos cuatro y ya no era cierta; si hace falta repreciar, el multiplicador vigente es ×3,0 para todo.
- **La única excepción es Cinnamon Roll**, a 1.000 manual (multi 29×) por el motivo de la sección siguiente. No aplicarle el multiplicador.
- Verificar el catálogo contra las recetas **hay que hacerlo por NOMBRE, y no coinciden**: `ProductoCatalogoOut` no expone `receta_id` (ver el gotcha más arriba), así que no se puede emparejar por id a través de la API. Y los nombres difieren en 12 de 22 — "Medialunas"/"Medialuna", "Pan 1kg Blanco"/"Pan Blanco 1kg", "Barra Negra"/"Barra Integral 350g", "Pan NY"/"NY Roll", "Banda"/"Banda de Manzana", "Cremadet"/"Cremadets", "Pan de Chocolate"/"Pan de Chocolate Cocinado", "Focaccia 1 bandeja 3kg"/"Focaccia". Un emparejado ingenuo por nombre reporta 12 falsos "sin receta".
- ~~"Focaccia 1kg"~~ → **renombrada a "Focaccia 1 bandeja 3kg" el 2026-10-20.** El catálogo la llamaba "1kg" y cobraba 14.160, que es el precio por BANDEJA de 70×40 (la receta son 3 bandejas por lote a 4.720 cada una). Como un kilo de Pan Blanco son 1.590, el nombre hacía parecer que una focaccia valía nueve kilos de pan — y no: la bandeja pesa unos 3 kg, así que por kilo sale ~4.640, unas 3 veces el pan, que es lo razonable para una focaccia. **El precio siempre estuvo bien; el que mentía era el nombre.** El riesgo real era de pedido: en el pedido de prueba del 2026-10-19 salió "10 x Focaccia 1kg = 141.600", que son 10 bandejas (~30 kg) y no 10 kg.
  - **Los 3 kg son de MASA**, calculados sumando el lote de la receta (9.148 g ÷ 3 bandejas = 3.049 g). Cocida pesa algo menos, porque pierde agua. Nadie ha pesado una bandeja horneada; si se pesa y difiere, es un `PUT /api/admin/catalogo/27` y ya.
  - El peso va en el NOMBRE y no solo en la descripción porque la pantalla interna de `/entregas` muestra únicamente el nombre; la descripción la ve solo el cliente en el portal (`cliente/page.tsx` la renderiza, `entregas/page.tsx` no).

**Both `Receta.precio_venta` and the matching `ProductoCatalogo.precio` must be written** — nothing syncs them, and the catalog price is what B2B entregas and the customer portal quote. Apply through the real endpoints (`update_receta` / `update_producto` in `routers/recetas.py` / `routers/catalogo_admin.py`), not raw SQL; note `update_producto`'s user kwarg is `admin`, not `user`. Existing `LineaEntregaB2B` rows snapshot their own price, so past deliveries are unaffected.
Recipes with `precio_venta = 0` are masa stages (Masa Barra Blanca/Integral, Masa de Pan Lomo, Masa de Pizza) — they are not sold and must be skipped. They are not flagged `es_subreceta`, so they show up in the Escandallos list looking sellable; "Masa de Focaccia" and "Pure" *are* flagged correctly.

**`Baston Cinnamon Roll` (Receta 27) has zero lines ON PURPOSE. It is NOT a bug — stop reporting it as one (settled 2026-10-16).** Felipe: *"si hablas del costo reducido, ESTA BIEN, sale barato porque usamos un producto que si no se tiraría, así que está bien que el costo de eso sea bajísimo, no lo vamos a computar dos veces."* The Cinnamon Roll is made from dough offcuts already paid for in their own recipe, so giving the bastón lines would count that masa twice — worse than the low cost. Its siblings have two lines each (Baston Croissant 19,691.64; Baston Medialuna 22,109.40) and this one costs 0.00, so Cinnamon Roll comes out at 33.91 with a multi of 29× — that is the correct result of a free input, not a half-loaded recipe. **Do not load lines onto it, and do not apply a multiplier**: ×3 would price it at 100 instead of 1000. Its 1.000 is a manual price and was deliberately left alone in the 2026-09-29 repricing. This was wrongly carried in this file as "the highest-value cleanup pending" from the 2026-08-19 audit onwards; the one real consequence to remember is that `receta_incompleta()` still treats it as incomplete, so `_snapshot_costos` won't freeze a cost for Cinnamon Roll sales and `/dashboard/mensual` counts them as a coverage gap rather than margin — that is a caveat when reading the stats, not something to fix in the recipe. **"Roll de Canela" (Receta 21, 32.30, multi 31×) is a separate, still-unresolved case** — only canela + azúcar over 42 portions, looks like the *filling* entered as if it were a product; Felipe answered "¿qué?" when deleting it was offered, so do not touch it without a clear answer.

### Recipe Cost Chain (3 levels)
Cost flows through: Masa (ingredients) → Baston (sub-recipe = masa) → Terminado (sub-recipe = baston).
- Bastones have their own recipes (id=29,30,31) with `porciones_por_lote=1` and `cantidad=1u` of masa.
- Motor calculates: `BastonCost = MasaTotalCost / MasaPorciones * 1`.
- Terminado recipes reference bastones (NOT masas directly).
- Pan products share masa proportionally by weight (0.6154 for 1kg, 0.3846 for 0.5kg).
- Barras (Blanca/Integral) have direct ingredient lines plus one subreceta line (Masa Madre).
- **Product names should match across every stage of a chain** (renamed 2026-09-10): the `crudo` stage of the Pan de Choco chain was named "Napolitana Cruda" while its `terminado` was "Pan de Choco Cocinado" — same product, inconsistent name at each step made the chain (`/escandallos/[id]`'s "Cadena de produccion completa") harder to read. Renamed the crudo `ProductoCongelado` to "Pan de Choco Crudo" (plain `nombre` update, no chain/receta_id change). The underlying `Receta`/`ProductoCongelado` ids and the recipe's own name ("Napolitana", the terminado's recipe) were deliberately left alone — only the crudo *product* name changed.
  - **"Choco" → "Chocolate" en toda la cadena el 2026-12-01** (Felipe: "más profesional"). Pidió el cambio solo para lo que ve el cliente, pero se renombraron las cuatro filas — Receta 12, congelados 37 y 8, catálogo 8 — justamente por esta regla: dejar al cliente viendo "Pan de Chocolate" mientras `/entregas` dice "Pan de Choco Cocinado" es la misma deriva que motivó el rename de 2026-09-10. Comprobado antes de tocar que ningún código busca ese nombre (`grep` sobre `backend/app` y `frontend/src` sin resultados). `scripts/ajustes_catalogo_cliente_0112.py`.

### Movement Descriptions
All movement tables show context via `referencia_origen`, resolved by `describir_referencia()` (`services/produccion_registro.py`):
- `produccion_consumo` → "Consumido para Masa Croissant"
- `produccion_salida` → "Producido" (no "para X")
- `entrega_b2b` → "Entrega B2B Creme" (client name from ref format `entrega_b2b:{id}:{name}`)
Ingredient detail pages have movements via `GET /api/ingredientes/{id}/movimientos`.

Ingredients consumed via a stockless subreceta (Masa Madre) need a DIFFERENT label than the parent recipe, but must keep the SAME `referencia_origen` as the rest of that production event — `revertir_consumos()` matches on it exactly, so splitting it would break edit/delete reversal. The subreceta's name rides in `MovimientoStock.notas` instead (`"subreceta:{nombre}"`, set via `deducir_materia_prima(..., origen_subreceta=...)`), and `nombre_origen_movimiento()` (not `describir_referencia()`) reads that tag first before falling back to the recipe name. `GET /api/ingredientes/{id}/movimientos` uses `nombre_origen_movimiento()`; the congelado-facing endpoints (recetas.py, congelados.py) still use `describir_referencia()` directly since `tipo_stock="congelado"` movements never carry this tag.

**Reversed movement pairs are hidden from "recent activity" lists, kept in sums.** Editing a production/merma/entrega leaves the original movement AND its compensating give-back both tagged `{referencia}:rev` — nets to zero (correct for any sum/reconciliation), but reads as nonsense in an activity feed ("-13.5 Producido"). `movimiento_no_revertido()` in `produccion_registro.py` is one shared filter clause used by every recent-activity list (escandallos/[id], congelados/[id], ingredientes/[id], dashboard `/flujo`). Never apply it to a sum/chart — a reversed pair already contributes net zero there, filtering it out changes nothing but adds a needless join condition.

**Never hand-edit `MovimientoStock`/`StockCongelado` rows with raw SQL to fix a diagnostic finding.** A movement that looks like stale pre-existing noise may point at a still-live record (`EntregaB2B.estado == "entregado"`, an active `RegistroProduccion`) — check the actual table before deleting anything, a low `id` only means "inserted earlier in wall-clock time", not "business-obsolete". To regenerate a movement, use the model's own revert/reapply path if one exists (e.g. `PUT /api/entregas-b2b/{id}/estado` toggled away from and back to `entregado` calls `_aplicar_entrega`/`_revertir_entrega` for real) rather than reconstructing rows by hand — those functions already know every side effect a manual edit might miss. Manual `INSERT` is still the right tool for a genuinely missing baseline no endpoint would ever regenerate (see `carga_inicial` reconciliation above).

### Unified Product Pages
- `/escandallos/[id]` — single page with recipe + costs + stock + chart + chain + movements
- `/congelados/[id]` — redirects to escandallos for terminados, shows full detail for crudos/semis/masas
- Endpoint: `GET /api/recetas/{id}/completo` returns everything in one call (handles recipes with or without ProductoCongelado)

### Stock Charts (FIXED)
Charts built from MovimientoStock (not StockCongelado). Shows cumulative running balance:
goes UP on production (+produccion_salida), DOWN on consumption (-produccion_consumo).
`historial_movimientos_acumulado(db, tipo_stock, ids=None, fecha_hasta=None)` in `services/stock.py` is the ONE shared implementation (`tipo_stock` is `"congelado"` or `"materia_prima"`) — both `/api/recetas/{id}/completo` and `/api/congelados/productos/{id}/detalle` call it with a single id; `GET /api/congelados/calculado` and `GET /api/inventario/calculado` call it with `ids=None` to batch every item for their pivot tables (see below).
`stock_actual` also calculated from MovimientoStock sum (fallback to StockCongelado for legacy data).

### Calculated (ledger) vs manual stock — pivot tables (added 2026-08-17/18)
`StockCongelado`/`InventarioRegistro` rows can be mutated in place (FIFO consumption) or are periodic snapshots — neither reconstructs "what was the stock on date X" reliably. `MovimientoStock` is the only true append-only ledger. On both `/congelados` and `/stock`'s Historial tab, each pivot cell now shows `calculado (manual)`: the ledger's cumulative balance as of that date is primary, the physical count goes in parens when one exists that day, flagged red past a 0.5 discrepancy tolerance.
- Only genuine manual counts are compared — a row auto-written by production/consumption/pedidos (recognizable `notas` prefix — see `esConteoManual`/`NOTAS_AUTOMATICAS` in each page's `TabHistorial`) is excluded from the "manual" side. Comparing calculated against a row it was itself derived from would flag a fake discrepancy.
- The "Evolucion de stock" line chart on both `/congelados` and `/stock` plots `calculado` (raw count only as fallback when an item has zero ledger activity) — most items have exactly ONE manual count in the whole date range, so Recharts could only ever draw a lone dot, never a line. Chart parity between the two pages shipped 2026-08-18/19.
- `GET .../calculado` ignores `fecha_desde` as a query filter (a running balance needs full history to be correct) but trims the response, keeping one pre-range "opening balance" point per item. The frontend must exclude that point's date from its own visible date-column set or it leaks as a phantom out-of-range column.

### Historical stock reconciliation (`carga_inicial`)
`load_historical.py` and the manual "Registrar" screens insert `StockCongelado`/`InventarioRegistro` rows directly, with no matching `MovimientoStock` row (by design — see the calculated-column section above, this is what lets the discrepancy check mean something). Once real transactions get logged against that un-ledgered baseline, summing `MovimientoStock` reads deeply negative even though the real count is fine. `scripts/reconciliar_ledger_congelado.py` / `reconciliar_ledger_materia_prima.py` each insert one `tipo_movimiento="carga_inicial"` movement per affected item (`real - ledger`, dated to the item's earliest count on record) to fix this. Both dry-run by default. Already run once each in production; re-run if more historically-loaded items surface a gap.

### NUNCA reaplicar producción histórica si ya existe un conteo posterior (2026-10-13)

`revertir_efectos` + `aplicar_efectos` es el camino sancionado para corregir un
registro de producción, y funciona bien para uno reciente. **Pero reaplicar un
registro fechado ANTES de un conteo físico posterior infla el saldo físico y no
hay forma de deshacerlo por esa vía.** Hacerlo en lote es destructivo.

Por qué: `reconciliar_lotes_tras_conteo` barre los lotes previos al conteo
filtrando por `id <`. El reapply crea un lote NUEVO (id alto) fechado en el
pasado, que el conteo ya no puede barrer porque ya ocurrió. El saldo queda
sumando el conteo MÁS la producción que ese conteo ya reflejaba.

Pasó de verdad el 13/10/2026, intentando redondear el consumo de masa de los 58
horneados históricos para que el historial no mostrara `0,xx`: `Pan 1kg Integral`
23 → 187, `Barra Blanca` 24 → 118, seis productos inflados. Es la misma falla que
este archivo ya tenía anotada como abierta ("logging production dated BEFORE an
existing count inflates the saldo... Found 2026-10-01 on Barra Blanca Cocinado")
y se entró igual.

**Los dos intentos de arreglarlo lo empeoraron**, y las razones no son obvias:
- *Desactivar a mano los lotes nuevos no alcanza.* El reapply además consume por
  FIFO de lotes PREEXISTENTES, bajándoles `cantidad` en el lugar, y eso es
  invisible para un barrido por `is_active`. Dejó las masas en 3,04 y 0,53 en vez
  de 0.
- *Revertir sin reaplicar es peor.* Saca la salida de producción que el conteo ya
  había absorbido, así que resta dos veces. Dejó los terminados en −97 y −185.

Lo único que recupera es reaplicar con los valores originales
(`consumo_padre_declarado = None`), que restaura el **ledger** exacto al decimal.
El **saldo físico** no se recupera así: se re-ancla con un conteo nuevo desde la
pantalla Registrar, que es el mecanismo hecho para eso.

Reglas que salen de esto:
1. **Antes de mutar `StockCongelado` en lote, snapshot de la TABLA**, no sólo de
   los saldos. No tenerlo fue el error de fondo, más que el redondeo en sí.
2. Para "limpiar" números históricos, no reaplicar. Declarar el consumo en las
   producciones NUEVAS, donde `consumo_padre_declarado` funciona bien.
3. Ledger y saldo físico son dos cosas distintas: el primero es recuperable, el
   segundo se re-ancla contando. No confundirlas.
4. El clasificador de permisos bloquea estas escrituras directas a producción.
   Eso es una protección, no un obstáculo a sortear.

### Ajustar SOLO el consumo del padre, sin reaplicar el registro (2026-10-14)

`services/stock.py::ajustar_consumo_padre(db, producto_congelado_id, referencia,
nuevo_consumo, user_id)` cambia cuánta masa/bastón consumió un registro de
producción **sin tocar nada más de ese registro**. Es la respuesta a la sección
de arriba: `revertir_efectos` + `aplicar_efectos` reconstruye TODO, incluido el
lote de salida, y para un registro anterior a un conteo ese lote nuevo ya no se
puede barrer. Esta función nunca llama a `producir_producto`/`aplicar_efectos`,
nunca lee un `StockCongelado` con `registro_produccion_id` (el output), y nunca
toca `InventarioRegistro` (los ingredientes).

**Dos regímenes, y el segundo es la parte no obvia** (`_conteo_posterior`):
- **Sin conteo posterior** → camino completo: `_restaurar_lotes` devuelve a los
  lotes exactos vía `ConsumoFifoDetalle`, y se vuelve a deducir con
  `deducir_congelado_fifo`.
- **Con un conteo posterior** → **solo ledger, los lotes no se tocan**. El
  conteo ya re-ancló la estantería, así que la producción vieja no tiene efecto
  físico que corregir. Hacerlo igual falla en las dos direcciones:
  `_restaurar_lotes` hace `is_active = True` en cualquier lote que acredita, así
  que devolverle 0,08 a un lote que el conteo había barrido **con 2 unidades
  adentro resucita las 2**; y volver a deducir cobra un consumo que el conteo ya
  había absorbido. Medido en vivo: Masa Barra Blanca dio −1,88 contra una
  predicción de −3,00. La verificación del script lo atajó y no se escribió nada.

**El movimiento solo-ledger DEBE llevar `NOTA_SIN_LOTES` en `notas`.** Sin el
tag no hay filas `ConsumoFifoDetalle`, y un revert completo posterior del
registro (cualquier edición que no sea solo el consumo, o un borrado) llega a
`_restaurar_lotes` sin detalle y **fabrica un lote nuevo, activo y backdateado
por el monto completo** — id alto y fecha vieja, o sea que ningún conteo lo
barre nunca: el mismo inflado irreversible, por la puerta de atrás.
`movimiento_sin_lotes()` es el discriminador y `_restaurar_lotes` no devuelve
nada cuando da true. Encontrado en revisión el mismo día, era latente (solo se
disparaba al editar uno de esos registros) y hay un test que lo pinea.
Las 56 filas escritas antes del tag llevan la nota anterior, así que
`NOTA_SIN_LOTES_LEGACY` reconoce ese texto en vez de reescribir filas reales.

`PUT /api/produccion/registro/{id}` **hacía `revertir_efectos` + `aplicar_efectos`
incondicionalmente**, así que corregir el consumo de masa de un registro viejo
desde la propia app volvía a inflar la estantería: el bug del 13/10 era
alcanzable desde la UI, no solo desde un script. Ahora, cuando lo ÚNICO que
cambia es `consumo_padre_declarado`, va por la primitiva. Cualquier otro cambio
(sobre todo `cantidad_real`) sigue por el camino de siempre, porque ahí el
output sí tiene que reconstruirse.

**Redondeo histórico aplicado el 2026-10-14** (`scripts/redondear_consumo_masa_dias.py`,
56 registros). Dos reglas elegidas por Felipe:
1. **Por masa y día, no por registro.** Se suman las líneas del día, se redondea
   el total y se reparte (resto mayor). Un día normal de pan da 1 + 1 = 2, lo que
   realmente se amasó. Redondear por línea con piso de 1 es lo que dejaba Masa
   Pan Negro en 26 lotes en vez de 23.
2. **Solo días ya a menos de `TOLERANCIA` (0,25) de un entero** — 51 de 58. Los
   otros 7 son fracciones reales (1 bastón de un lote de 3 de Masa Hojaldre ES un
   tercio de lote) y redondearlos inventaría masa. Quedan 9 movimientos
   fraccionados vivos, todos de esos 7 días, casi todos del 22/08.

La estantería no se movió en absoluto (todos los días afectados estaban detrás
de un conteo). El script snapshotea la tabla `StockCongelado` completa antes de
escribir y **hace rollback si algún saldo no coincide con lo predicho** — que es
exactamente lo que pasó en el primer intento.

### La manteca de laminado del hojaldre estaba en la masa, no en el bastón (2026-10-29)

`Masa de Hojaldre` (receta 3) llevaba Manteca **dos veces**: 900 g (la de la
masa, correcta) y 3.000 g que en realidad son **3 kg de Manteca Laminada** y se
usan al laminar el bastón. Es literalmente el mismo fallo que
`scripts/corregir_manteca_laminado.py` arregló en su día en Masa de Croissant
(9.000 g) y Masa de Medialuna (6.000 g); **Hojaldre se quedó fuera de aquel
arreglo** y sobrevivió un año. Los números encajan con sus hermanas: 3.000 g ÷ 3
bastones por lote = **1 kg de Manteca Laminado por bastón**, igual que
Croissant y Medialuna. Corregido con `scripts/corregir_manteca_laminado_hojaldre.py`.

**Cómo se detectó, que es lo reutilizable:** Felipe vio en `/ingredientes/10`
dos movimientos del mismo día con la etiqueta idéntica "Consumido para Masa de
Hojaldre", −0,9 y −3 kg, y preguntó de dónde salía el de 3. Los dos eran del
MISMO `RegistroProduccion` (463): cuando una receta tiene el mismo ingrediente
en dos líneas, el feed de movimientos las muestra como dos entradas
indistinguibles. Tras este arreglo **ninguna receta tiene ya un ingrediente
repetido en dos líneas** (comprobado sobre las 49), así que el síntoma no
debería reaparecer — pero si reaparece, ese es su significado.

**El histórico se corrigió SOLO LEDGER, y la razón importa más que el arreglo.**
Había que tocar dos registros, el 463 (24/10, la masa) y el 471 (26/10, los 3
bastones). `revertir_efectos` + `aplicar_efectos` habría sido destructivo y aquí
está medido, no supuesto: **los cuatro productos implicados tienen conteo físico
del 29/10**, posterior a ambos registros — Masa Hojaldre (lote 2174), Baston
Hojaldre (2182), Manteca Laminado (2179) y Manteca (IR 1959). Reaplicar crea
lotes de salida con id alto y fecha vieja que `reconciliar_lotes_tras_conteo` ya
no puede barrer: habría inflado Masa Hojaldre +1 y Baston Hojaldre +3. Es el
incidente del 13/10 otra vez.

Así que se usó el mismo régimen que `ajustar_consumo_padre` aplica cuando
`_conteo_posterior` da true: se anuló el movimiento de −3 kg de Manteca con el
retag `:rev` + compensación de `revertir_consumos` (sobre **un** movimiento, no
sobre todo el registro — el resto de efectos del 463 son correctos), y se añadió
el consumo de −3 u de Manteca Laminado del 471 **con `NOTA_SIN_LOTES`**, sin
tocar ningún lote. Ningún saldo físico se movió, que es lo esperado: el conteo
del 29/10 ya mandaba sobre todo lo anterior. Lo que cambia es la historia entre
el 22 y el 29, no el estante.

**El costo apenas se mueve y eso es correcto**, no una señal de que el cambio no
hizo nada: el bastón pasa de 21.277,38 a 21.357,38 (**+80, +0,38%**), porque 1 kg
de Manteca Laminado (14.930) es casi lo mismo que 1 kg de manteca cruda (14.850)
— la diferencia es la harina del empaste. Banda, Cremadets y Palmerita suben ese
mismo 0,4%. Los tres quedan a multi ×2,80 y no ×3,0, pero **eso es anterior a
este cambio**: la manteca subió un 7,5% el 23/10 (13.814 → 14.850) y los PVP no
se han repreciado desde entonces.

### El aceite de girasol de los panes bajó de 50 g a 15 g por lote (2026-12-01)

Felipe: *"he cambiado el aceite de la masa de pan blanco de 50g a 15g, haz lo
mismo para todos los panes que lleven aceite de girasol, ya que estamos usando
menos de lo que ponía la receta"*. Masa Pan Blanco (25) **la cambió él a mano**;
`scripts/bajar_aceite_girasol_panes.py` hizo las otras tres que seguían en
0,05 litro: Masa Pan Negro (26), Masa Barra Blanca (47), Masa Barra Integral (48).

Dos recetas con girasol se dejaron fuera a propósito:
- **Masa de Pan Francés (50), 0,02 litro.** Es la fórmula que dio Felipe el
  18/11 en porcentajes de panadero (2% sobre 1 kg de harina), nunca se horneó
  — así que "estamos usando menos de lo que ponía la receta" no puede aplicarle
  — y no estaba en 0,05, o sea que no había un "lo mismo" que hacerle. Queda
  muy por encima del resto en proporción: **2% contra 0,125% del pan blanco y
  0,3% de las barras**. Si algún día se hornea y se ve que lleva menos, ahí se
  corrige.
- **Ensaimada Amasada (17), 0,4 litro de girasol + 0,5 de oliva.** Bollería, no
  pan, y a ese volumen el aceite cumple otra función.

**El flat de 15 g no escala con el lote, y es lo pedido.** Pan Blanco y Pan
Negro son lotes de 12 kg de harina; las barras, de 5 kg. Las cuatro tenían los
mismos 50 g, así que bajarlas todas a 15 mantiene la relación que ya había — no
la inventa el script. Como las tres partían de 0,05, "poner 15" y "multiplicar
por 0,3" dan el mismo número.

**La historia no se tocó, a propósito.** Cambiar una línea de receta solo afecta
a las producciones FUTURAS: las pasadas ya escribieron su `MovimientoStock`. O
sea que el ledger del aceite arrastra ~35 g de más por cada lote de pan hecho
desde agosto (~1 L, unos $4.000). No se corrige: la materia prima se re-ancla
sola en el próximo conteo manual, y reescribir 30+ movimientos históricos para
recuperar un litro de aceite es justo la cirugía que este archivo documenta como
destructiva.

Efecto en costos (~$140 por lote): Pan Integral 1kg 851,76 → 844,75; Barra
Blanca 350g 189,80 → 183,96; Barra Integral 350g 289,80 → 283,96; Pan Integral
0.5kg 473,20 → 469,31. **Los multi se van ligeramente por encima de ×3** (3,02
a 3,10; Barra Blanca es el que más se mueve) y **no se reprecia** — nadie lo
pidió, y el error va del lado seguro.

### Correcting a past manual stock count (added 2026-08-21)
`PUT /api/inventario/{id}` (new) and `PUT /api/congelados/{id}` (existed, was ledger-blind before) let a person fix a mistyped quantity, a kg/g mix-up, or a wrong date on an existing manual count row.

**Editing a count is a plain record correction — it does NOT touch `MovimientoStock`.** This was NOT the original design: the first version called `ajustar_correccion_conteo()` (see below) on every edit, auto-syncing the ledger. Felipe explicitly rejected that after seeing it in action — correcting the parenthesized (contado) number in a pivot cell was also silently moving the calculado number right next to it in the same cell, which isn't what "fix a count" should mean even though it's what an earlier request ("que se ajuste todo acorde") sounded like it wanted. Editing is now symmetric with `POST` (which already never touched the ledger) — if a correction reveals or changes a gap against calculado, that's a visible discrepancy for a person to look at, not something that silently resolves.

Both endpoints reject editing a row written automatically by production/mermas/pedidos (`es_conteo_manual()` in `services/stock.py` — now the ONE backend implementation, `dashboard.py` delegates to it; the two frontend pages still keep their own separate `NOTAS_AUTOMATICAS` copies for display purposes, a known duplication). `congelados` additionally rejects editing a lot created by a real production run (`registro_produccion_id` set) — correct the production record instead, since its own revert/reapply cycle owns that lot's stock effect.

**`ajustar_correccion_conteo()`/`_revertir_correccion_conteo()` in `services/stock.py`** is the sanctioned primitive for the rarer case that DOES need the ledger to move — a genuinely wrong `carga_inicial` baseline (a `carga_inicial` was never a real event, just a best guess at setup time, so editing it isn't erasing evidence of anything). Wired into `POST /api/congelados/{id}/sincronizar-ledger` and its materia_prima twin in `inventario.py` (both one-off, permission-gated, re-anchor `carga_inicial` to "this row's current corrected value"). Exception to "never mutate a MovimientoStock row": if the only prior ledger movement is a lone `carga_inicial` dated the SAME day as the row being corrected, it's edited in place instead of leaving a correction parked next to it — but only same-day; correcting a LATER date's count must never overwrite an EARLIER carga_inicial (a real bug found and fixed the same day). Covered by direct unit tests (`tests/test_ajustar_correccion_conteo.py`), not through the routers.

**Gotcha (found and fixed 2026-08-21, same day the congelado endpoint shipped):** `sincronizar-ledger` for congelado passed the lot's `cantidad` as "the corrected value" — wrong once any of that lot has been drawn down by FIFO, since `cantidad` then means "what's left", not "what was counted". Calling it against an already-consumed lot silently rewrote a correct `carga_inicial` down to the post-consumption remainder. Must pass `cantidad_original` instead (see below) — materia_prima's `InventarioRegistro.cantidad` has no such split, so its twin never had this bug.

### Calculado re-anchors to the physical count (added 2026-08-21, refined same day)
`historial_movimientos_acumulado()` used to sum every `MovimientoStock` from day one forever, so an untracked discrepancy from weeks ago stayed baked into today's calculado even after being physically recounted since. Now: on a manual count's own date, calculado still shows the OLD pre-reset trajectory (so the gap against that day's physical count is visible — the whole point of counting); starting the NEXT date, it resets to that count's value and only accumulates real movements until the next manual count repeats the cycle. Purely per-item, triggered by any genuine manual count — no "designated inventory day" concept, an item counted less often just keeps accumulating from whichever count it last got. `_conteos_manuales_por_fecha()` supplies the anchors (`InventarioRegistro` for materia_prima, keeping the latest same-day entry; `StockCongelado` for congelado, summing same-day lots). No caller changes needed — the `{fecha, cantidad}` output shape is unchanged, the reset is internal to the shared function. `GET /api/dashboard/reconciliacion` deliberately was NOT migrated to this — it already has its own independent "anchor to last physical count + real movements since" implementation for its custom date-range comparison, kept separate on purpose.

**`cantidad_original` on `StockCongelado` (added 2026-08-21, migration `4dac5d6d7328` + `6084d95ab102`).** `_conteos_manuales_por_fecha()` used to read a congelado lot's `cantidad` directly for the anchor — wrong the moment any of that lot gets drawn down by FIFO, since `cantidad` mutates in place (`deducir_congelado_fifo`) while the anchor needs the fixed original count. A same-day live fix that tried reconstructing it as `cantidad + still-live ConsumoFifoDetalle draws` broke calculado for most of the catalog within the hour and was reverted: `historial_movimientos_acumulado`'s own per-movement loop *also* re-applies every one of those same draws via the ledger, so any lot with more than one subsequent draw got its consumption subtracted twice. `cantidad_original` is the real fix — set once at lot creation (`add_stock_congelado`, `crear_lote_ajuste`, `producir_producto`'s output lot, `_restaurar_lotes`' reconstructed lot, `load_historical.py`) and never touched again by consumption, a true immutable snapshot instead of a value re-derived from time-varying joins. The migration backfilled existing rows once with that same `cantidad + draws` formula, but ONLY for lots sitting at exactly 0 (`deducir_congelado_fifo`'s unambiguous full-depletion signature) — a lot with a subtler pre-existing inconsistency (found on Croissant Cocinado's 2026-08-13 lot, still at its full un-reduced value despite live draws recorded against it — an unrelated older edit/reversal edge case) got the formula applied wrong too, so the second migration narrowed it back to "only touch lots at exactly 0, leave everything else as `cantidad_original = cantidad`". **`PUT /api/congelados/{id}` must set `cantidad_original = cantidad` whenever `cantidad` is in the edit** — otherwise correcting a mistyped count doesn't propagate to calculado for any date after it, silently reintroducing the exact bug this field exists to fix.

**Reflecting a count with nothing moved since (added 2026-08-21, generalized 2026-09-10).** The reset above only fired while iterating a movement dated AFTER the count — if nothing (no production/sale/merma) happened since, that line of the loop never runs, so calculado for "today" kept showing the stale pre-count trajectory forever, effectively ignoring the count. This was the common case, not the exception (confirmed live against 8 materia_prima ingredients). The original fix only emitted a trailing point for an anchor with NO movement at all before `fecha_hasta`/today — it missed the equally common case of an anchor with a LATER movement that just isn't the very next day (Felipe: counted Croissant Cocinado at 173 on 9/3, next movement wasn't until 9/5, so 9/4 kept showing the stale pre-count 199 — the reset was correctly applied on 9/5, just never surfaced for the gap day). Fixed by folding "the day after every anchor" into the same set of checkpoint dates as real movements (not a separate trailing-only special case), so a reset checkpoint always exists immediately after a count regardless of when the next real movement happens to land. Relies on the frontend's own pivot lookup (`valorCalculadoEnFecha`, duplicated identically in `congelados/page.tsx` and `stock/page.tsx`: latest point with `fecha <= column`) to carry that value forward through every later date column — no frontend change needed.

**`deducir_congelado_fifo` is now date-bound, and `cantidad_original` finally reaches the UI (fixed 2026-09-03).** `cantidad_original` (above) protected the backend's OWN reset math since 2026-08-21, but `StockCongeladoOut` never actually exposed the field — the frontend historial pivot's "contado" (parenthesized) figure and its chart (`congelados/page.tsx`, `pivotData`/`rawByDate`) were still built from `.cantidad`, the live FIFO-mutated remaining balance. Separately, `deducir_congelado_fifo` had no date bound at all — it drew from whichever `is_active=True` lot was oldest, with no check that the lot's `fecha_entrada` was on-or-before the movement's own `fecha`. Combined, these let a backdated delivery (entered days after the fact) reach into a lot dated LATER than itself — e.g. eating a fresh physical count from today — whenever every correctly-dated lot for that product had already cycled through to `is_active=False`. Surfaced as a manual count's displayed number visibly changing on its own with no one touching it, purely from reprocessing unrelated backdated entregas.
- Fix: `deducir_congelado_fifo` filters `StockCongelado.fecha_entrada <= (fecha or date.today())` before drawing — a genuine historical shortfall still surfaces correctly as a visible negative balance via the existing `crear_lote_ajuste` path, it just can no longer borrow from the future to hide it. `cantidad_original` added to `StockCongeladoOut`/`_stock_out`, and every frontend read of "what was physically counted" (`pivotData`, `rawByDate`, `iniciarEdicion`'s starting value) switched from `.cantidad` to `.cantidad_original`. Lot-list views that legitimately show live remaining stock (Registrar/current-stock tabs) were left reading `.cantidad` — different, correct use of the mutable field.
- **Invariant going forward: "lo contado" must never move except by an explicit edit to that specific count** — not from reversals, backdated entregas, FIFO consumption, or any other unrelated action. Any new code that could mutate `StockCongelado.cantidad` must leave `cantidad_original` untouched; any new UI surface showing "the count" must read `cantidad_original`, never `cantidad`.
- **Why Stock Materia Prima never needed any of this:** `deducir_materia_prima()` never updates an existing `InventarioRegistro` row — every consumption `INSERT`s a brand-new row carrying the resulting running total, tagged `"Consumo automatico: ..."`. A manual count's row is therefore immutable by construction from the moment it's written; there's no lot being drawn down in place, so no `cantidad`/`cantidad_original` split was ever needed there. This is a deliberate architecture difference, not an inconsistency to fix: materia prima is one running total per ingredient (no per-batch expiry), while congelado needs discrete, FIFO-orderable lots specifically for shelf-life/expiry tracking (see Stock Producto Congelado module) — that requirement is exactly what makes a congelado "count" row do double duty as both a historical record and a real consumable lot, which is the root of why only congelado needed a `cantidad_original` split.

### Manual counts now show up in "Movimientos recientes" (added 2026-09-10)
A manual stock count (`StockCongelado`/`InventarioRegistro` row with no automatic-notas prefix, see `es_conteo_manual()`) never gets its own `MovimientoStock` row — that's what lets the discrepancy check above mean something — but it's also exactly what `historial_movimientos_acumulado`'s re-anchoring reads, so a sudden jump/drop in calculado with NO visible cause in the activity feed was a recurring support question (Pan de Choco Cocinado jumping ~15u on a delivery day; a materia_prima ingredient's calculado going deeply negative). `conteos_manuales_movimientos(db, tipo_stock, producto_id, limit)` (`services/stock.py`) formats these as fake movement entries (`tipo_movimiento="conteo_fisico"`, `cantidad=None`, `saldo_despues=` the count) and gets spliced into the real `MovimientoStock`-based list in all three feeds: `GET /recetas/{id}/completo`, `GET /congelados/productos/{id}/detalle`, `GET /ingredientes/{id}/movimientos`.

**Same-day ordering matters and isn't just insertion order.** A conteo represents the LAST event of its day (counted at closing, after that day's mermas/entregas — confirmed with Felipe: "el inventario es lo que tiene que prevalecer al final de dia"), so within a tied date it must render above everything else that day. A `carga_inicial` is the opposite: it's a historical BASELINE that predates that date's real activity, even though the reconciliation script that inserts it runs (and gets an id) days or weeks after the fact. Both raw `id`-based tie-breaking (display order) and the `saldo_despues_por_movimiento()` replay (actual per-movement running-balance math) got this backwards for `carga_inicial` — found on Papa Deshidratada: a same-day `carga_inicial` displayed `saldo_despues≈0` and its consumo showed strongly negative, when it should've been the reverse ("había 125g" *then* consumed down to ~0). `orden_visual_dia(tipo_movimiento)` (`services/stock.py`) is the one shared rank used both by the SQL replay order in `saldo_despues_por_movimiento()` and by the Python-side merge-sort in all three feed endpoints: `conteo_fisico` sorts first (top), `carga_inicial` sorts last (bottom), everything else lands in between.

### Papa Deshidratada converted g → kg (2026-09-11)
Was the only ingredient tracked in grams while every other flour-family ingredient (Harina 000, Harina 00 Pizza, etc.) tracks in kg — small-magnitude gram values (125g of Papa Deshidratada per Pure batch) kept getting mistyped as if they were kg (typed "0.125" meaning 0.125kg, landed as 0.125g). `scripts/convertir_papa_deshidratada_a_kg.py` (dry-run by default, `--apply` to write) rescales every existing `InventarioRegistro`/`MovimientoStock` row for the ingredient (÷1000) and flips `unidad_compra`/`unidad_uso`/`cantidad_compra` in one transaction — `LineaReceta` needed no change, since a recipe line's own unit (still "125 g" on Receta 39/Pure) gets converted into whatever the ingredient's `unidad_uso` is at production time regardless. If another ingredient shows the same kg/g typo pattern, this script is the template (adjust `INGREDIENTE_ID`, everything else generalizes).

### Correcting a pedido's reception date (added 2026-09-03)
`PUT /api/pedidos/{id}` (generic field update) previously only wrote `Pedido.fecha_recepcion` — a real reception logged under the wrong date (e.g. entered today for a delivery that actually happened over a week ago) left the pedido saying the right date while its `InventarioRegistro`/`MovimientoStock` rows stayed dated with the original mistake, splitting the pedido from its own stock effect. Fixed: when `fecha_recepcion` changes on a pedido whose `estado == "recibido"`, the same request now also re-dates every `InventarioRegistro` row matched by `notas LIKE 'Pedido #{id} recibido%'` and every `MovimientoStock` row matched by `referencia_origen == 'pedido:{id}'` and `tipo_movimiento == 'recepcion'`. Quantities are untouched, only the date moves — this is a metadata correction, not a ledger balance adjustment, so it doesn't need the revert/reapply dance `entregas_b2b` uses.
`frontend/src/app/pedidos/[id]/page.tsx` didn't show `fecha_recepcion` anywhere before this either — added to the summary card with the standard safe inline-edit pattern (pencil on hover, explicit ✓/✕, no save-on-blur), gated behind `pedidos_proveedores`/`edit` like the page's other actions.

### Query counts are the latency budget, and `tests/test_consultas_n1.py` guards them (2026-10-17)
Backend on Render, database on Neon: every query is a network round trip, so what costs is the NUMBER of queries, not their work (all of these run in under 2ms). `GET /api/produccion/dia` was issuing 5-6 queries **per task** — the frozen product, its parent, the recipe, the recipe's lines, the heaviest ingredient — so 63 for 12 tasks; `GET /api/recetas?buscar=` was 40 for 12 recipes. Both are ~6 now. The test file counts statements via a `before_cursor_execute` listener and asserts a ceiling; both tests fail against the pre-fix code with exactly 40 and 63.
- **The counter calls `db.expunge_all()` before measuring, and that is what makes the number real.** Tests share one session with the fixture that created the data, so everything sits in the identity map and lazy loads cost nothing. Without the expunge the day view measured 3 queries where the app did 63. Any new query-count test must start cold.
- `_contexto_dia()` (`routers/produccion.py`) batches the day view's lookups; `_padre_declarable`/`_consumo_padre_campos`/`_preview_consumo` now read from those dicts instead of taking a `Session`. They are used only by `get_dia`.
- `precargar_arbol(db, recetas)` (`services/costes.py`) walks `subreceta_id` downward, **one query per LEVEL** (masa → bastón → terminado = 3), not per recipe. Deliberately not "load the whole catalog": that is one query today with 42 recipes but ties opening a single recipe to catalog size. Unfiltered `GET /api/recetas` never needed it (every sub-recipe is already in the result) and goes 2 → 4; it preloads anyway so the filtered path doesn't depend on whether a filter is present.

**Two SQLAlchemy behaviours this depends on, each of which silently made the first attempts useless:**
1. **Eager loading does not apply to objects already in the session.** The sub-recipes were already there (pulled in by the main query's `subreceta_rel` joinedload), so `joinedload(Receta.lineas)` fetched the rows and left `lineas` unloaded — 40 queries only dropped to 31. Needs `.populate_existing()`. That refreshes already-loaded attributes, so `precargar_arbol` is for read endpoints only — never call it with pending uncommitted changes.
2. **The identity map holds WEAK references.** With `populate_existing` alone it got *worse* (56): each level's preloaded recipes were garbage-collected as soon as the loop's local `lote` went out of scope, and the costing re-fetched them one by one. The fix is loading `LineaReceta.subreceta_rel` in the same query — then each line strongly references its sub-recipe and the whole tree hangs off the list the endpoint is holding. Preloading without a strong reference to what you preloaded is a no-op.

Costing itself was not touched: `test_el_costo_es_el_mismo_con_y_sin_precarga` compares the preloaded result against the same costing run cold and unpreloaded. `GET /recetas/{id}/completo` sits at ~17 queries and that is fine — they are all distinct work, no loop.

### End-to-End Traceability
All stock movements recorded in `MovimientoStock` table with tipo_movimiento and referencia_origen.
ALL functions in `services/stock.py` accept and propagate `fecha` — movements always get the correct date (production date from calendar, entrega date from delivery), never `date.today()` by default.
Dashboard at `/api/dashboard/flujo` and `/api/dashboard/reconciliacion`.
Reconciliation compares physical count vs calculated (anterior + recibido - consumido - merma).

### Entregas B2B
Nueva Entrega form on `/entregas` page (tab "Nueva") with client dropdown, date picker, product lines.
`referencia_origen` format: `entrega_b2b:{id}:{client_name}` — includes client name for display in movements.
Stock deduction uses `fecha_entrega` (not today) so backdated deliveries get correct movement dates.

### Correcting an entrega B2B's delivery date (wired up 2026-09-28)
Deliveries are routinely entered late — 23 of the first 38 were saved one or more days after the fact — so a wrong `fecha_entrega` is common. `PUT /api/entregas-b2b/{id}` accepting `fecha_entrega` **already existed and already did the full revert/re-apply** (`_revertir_entrega` at the OLD date → `setattr` → `_aplicar_entrega` at the new one), but had zero frontend callers: `/entregas` only ever hit `/estado`, `DELETE` and `POST`. The 2026-09-28 change is purely the UI wiring.
- Unlike the pedido `fecha_recepcion` case above (a pure metadata re-date), this one genuinely recomputes: `deducir_congelado_fifo` is date-bound (`fecha_entrada <= fecha`), so a re-dated delivery can legitimately draw from **different lots**. Moving a delivery EARLIER than the lots that supplied it books the shortfall on a synthetic negative lot via `crear_lote_ajuste` — deliberate and confirmed with Felipe ("si sale negativo está bien porque veremos que faltó producción"). The total balance stays correct either way; only the lot picture changes.
- A same-date save is short-circuited client-side to a cancel: `recalcular` keys on `"fecha_entrega" in updates` (field *presence*, not value change), so re-saving an unchanged date would run a pointless revert/re-apply and could redraw different lots.
- `useAccionesEntrega` + `PieEntrega` (`frontend/src/app/entregas/page.tsx`) are shared by TabCalendario and TabEntregas, which previously copy-pasted `updateEstado`/`deleteEntrega` and the whole card footer verbatim. `correr()` returns a boolean so the editor stays open (keeping the typed draft) when a save fails, and the blur-cancel guard is skipped while a save is in flight — disabling the ✓ button steals focus and fires a blur with a null `relatedTarget`, which would otherwise close the editor exactly when it must not.
- **Known gap, deliberate:** portal orders (`PedidoCliente`, `tipo: "portal"` in the unified list) have **no date-edit endpoint** — only `PUT /pedido-portal/{id}/estado` and `DELETE`. The pencil is hidden for them, and correcting a date means updating `PedidoCliente.fecha_entrega` on the row. Offered to build the endpoint 2026-09-29 after the first real portal order needed exactly this; Felipe declined ("no se hará a menudo"). **Note this is now only about the DATE** — as of 2026-09-30 portal orders DO move stock, see the next section; a date correction on a delivered one will not re-date its movements the way the B2B path does.

### Estadísticas mensuales en inicio, y el costo histórico (added 2026-10-13)

`GET /api/dashboard/mensual?meses=N` → `services/mensual.py`. **Admin only**
(`require_admin`), unlike `/flujo` and `/reconciliacion`, because it exposes
revenue, margin and client concentration. `frontend/src/components/EstadisticasMensuales.tsx`
renders nothing at all when the role isn't admin. One flat payload with every
month pre-computed — 9 queries regardless of `meses`, and month-switching is
client-side with no refetch.

**Ventas = B2B + portal, both `estado == "entregado"`, bucketed by `fecha_entrega`.**
Counter sales do not exist anywhere in the system, so every sales total
understates reality — the payload says so in `advertencias.sin_ventas_mostrador`
and the UI prints it. Compras use `fecha_recepcion` (not `fecha`) and
`cantidad_recibida` (not `cantidad_pedida`), via `monto_compras_recibidas()`,
which `/flujo` now also calls so there is **one** definition of "what we spent".

**Cost of goods is historical, never today's price.** Two sources, in order:
1. `costo_unitario_snapshot` on `LineaEntregaB2B`/`LineaPedidoCliente` — frozen
   at delivery by `_snapshot_costos()` (`routers/entregas_b2b.py`). Written once,
   so toggling an entrega out of and back into `entregado` can't re-stamp a
   closed month. **Exception: a `fecha_entrega` correction clears it on purpose**,
   so it re-freezes at the corrected date — if the date was wrong the cost was too.
   Called from `_aplicar_entrega`, `_aplicar_pedido_portal` **and**
   `create_entrega_b2b`, which deducts stock with its own inline loop and would
   otherwise never snapshot.
2. `precio_compra_en(db, ing, fecha)` (`services/costes.py`) reconstructs an
   ingredient's price from `HistorialPrecio` for sales that predate the column.
   `costo_receta`/`costo_linea`/`costo_por_unidad_uso` take an optional `fecha`;
   **with `fecha=None` they behave exactly as before**, so Escandallos and every
   other existing caller is untouched.

Why it matters: prices moved hard. Harina Integral 1.250 → 2.400 (+92%), Miel
13.814 → 7.500 (−46%). Costing August at October's prices invents a margin. The
reconstruction was validated against `LineaPedido.precio_unitario` (what was
actually paid, frozen at reception) — two independent sources that agree, pinned
by `test_precio_reconstruido_coincide_con_lo_pagado`.

**`receta_incompleta()` — an empty sub-recipe is worse than a zero cost.** Cost 0
is easy to catch; a *nested* empty sub-recipe yields a non-zero cost that's just
too low. Real case: Cinnamon Roll → Cinnamon Roll Crudo → **Baston Cinnamon Roll
(0 lines)** costs 33,91 against a 1.000 price = 96,6% margin, while everything
correctly costed sits at ~67% (which is just the ×3 multiplier). It would read as
the most profitable product in the bakery. The guard walks the whole tree, so
uncosted lines are reported as gaps instead of trusted.
*Caveat on that example:* this bastón's emptiness is deliberate (see the PVP
section above), so here the guard is doing the right thing for the wrong reason —
it correctly refuses to trust the number, but there is nothing to go fix. The
mechanism is still what matters: a nested empty sub-recipe anywhere else WOULD be
a half-loaded recipe.

**The margin % is computed over costable sales only, and reports its coverage.**
Dropping an uncosted line's cost while keeping its revenue *inflates* the margin
— the opposite of flagging a gap. `margen.bruto_pct` divides by
`ventas_costeadas_ars`, and `cobertura_pct` says what slice of the month that is.
Live: 65,5–67,0% over 97% of sales. If `cobertura_pct` is null there was nothing
costable and the card shows "—", never a number.

### Compras del mes en /pedidos, y la mitad de compras compartida (2026-10-16)

`services/mensual.py::resumen_compras_mensual()` es **el único lugar** que le da
forma a `compras_total_ars` / `top_ingredientes` / `por_proveedor` /
`cambios_precio` por mes. `resumen_mensual()` la **compone** en vez de quedarse
con una copia, así que el gasto de un mes no puede dar distinto entre
`/pedidos` y inicio por construcción, no por coincidencia. El monto por línea
sigue saliendo de `_compras()` sin tocarse. Pinchado por
`test_compras_mensual_coincide_con_mensual`.

`GET /api/dashboard/compras-mensual?meses=N` → **`get_current_user`, NO
`require_admin`** (a diferencia de `/mensual`): no expone facturación, margen ni
clientes, y el que carga los pedidos necesita ver en qué se gasta. La propia
pantalla ya le muestra a cualquiera el total en pesos de cada pedido, así que
esconder el acumulado no protegía nada. Es un `get_current_user` pelado y no
`require_permission` a propósito, para que no se apague sin querer desde la
pantalla de permisos. `test_compras_mensual_no_expone_ventas_ni_margen` falla si
alguien le agrega ventas: ahí deja de poder ser visible para el staff.

Lo renderiza `components/EstadisticasCompras.tsx` al pie de la pestaña
**Activos** de `/pedidos`, y se muestra **también cuando no hay pedidos activos**
— es justo cuando uno mira en qué viene gastando antes de armar el próximo.

**Ojo con las dos fórmulas de plata de esta pantalla, que discrepan a
propósito.** `calcTotal()` (`pedidos/page.tsx`) es
`cantidad_pedida × (precio_unitario ?? 0)`; `_compras()` es
`cantidad_recibida × precio_unitario` salteando los nulos. La tarjeta
**"Pendiente de recibir"** es el ÚNICO uso legítimo de `calcTotal` para un
número de plata acá: un pedido sin recibir no tiene cantidad recibida ni precio
final, así que es un estimado, está etiquetado como tal, y es una foto de HOY —
no cambia al cambiar de mes. Para el gasto del mes nunca usar `calcTotal`.

Asimetría deliberada y fácil de uniformar sin querer al mover este código:
`top_ingredientes` se corta en `TOP_N`, `por_proveedor` **no** (son pocos
proveedores y se quieren todos). Hay test.

`Tarjeta` / `Panel` / `Fila` / `SelectorMes` / `etiquetaMes` viven en
`components/stats/common.tsx`, compartidas con `EstadisticasMensuales`. Son
presentacionales puras: ninguna sabe de roles ni pide datos — el gate de admin
lo hace la pantalla que las usa, no ellas.

### Los estados de un pedido salen de `EstadoPedidoBadge`, y dos copias los tenían mal (2026-10-20)
`frontend/src/components/EstadoPedidoBadge.tsx` es el único sitio donde se pintan los estados de un `PedidoCliente`/`EntregaB2B`, y `ESTADOS_PEDIDO` la única lista. Antes estaba copiado en tres pantallas con tres paletas distintas, y **dos de las copias tenían la lista equivocada**: ofrecían `en_proceso` y `cancelado`, que **no existen** en el backend (`VALID_ESTADOS` es `pendiente → confirmado → en_preparacion → listo → entregado`, en `routers/entregas_b2b.py` y `pedidos_clientes.py`), y les faltaban `en_preparacion` y `listo`, que sí.

No era cosmético, estaba roto en vivo por los dos lados:
- En `/admin/pedidos-clientes`, elegir "En proceso" o "Cancelado" mandaba un estado inválido que el backend rechazaba, y **no había forma de pasar un pedido a "Listo"** desde esa pantalla.
- En `/cliente/pedidos`, que lo ve **el cliente**, un pedido en preparación salía como una etiqueta gris con el texto crudo `en_preparacion`.

`cancelado` no existe a propósito: un pedido que no va **se borra**, no se marca cancelado. Si algún día hace falta cancelar sin borrar, se agrega en el componente *y* en `VALID_ESTADOS`; cambiar solo uno de los dos es exactamente lo que produjo este fallo. `claseEstado()` está exportada aparte para los chips de filtro del panel, que pintan con el mismo color sin ser un badge.

### La cuenta de un cliente: `/entregas/clientes/[id]` (2026-10-20)
`GET /api/clientes-b2b/{id}/cuenta` → `services/cuenta_cliente.py`. **Admin only** (`require_admin`, a diferencia del resto de `clientes_router`, que es `get_current_user`): expone facturación por cliente y el ranking entre ellos, el mismo motivo por el que `/dashboard/mensual` es admin. El staff sigue viendo las entregas del día en `/entregas`, que es lo que necesita para trabajar. La pantalla comprueba el rol además del backend, para no pedir datos que van a devolver 403.

Antes esto no se podía ver desde ningún sitio, y el dato ya existía repartido en cuatro pantallas que no respondían "¿qué me compró Creme?": la lista de clientes son datos de contacto, el Historial de `/entregas` apila a todos los clientes juntos y solo cuenta B2B sin importes, Volumen da una fila agregada, y las ventas por cliente del inicio son un porcentaje del mes sin drill-down.

**Dos funciones dejaron de ser privadas porque aparecio un segundo consumidor, y eso es deliberado:**
- **`mensual.ventas()`** (era `_ventas`) es LA definicion de que cuenta como venta: solo `estado == "entregado"`, agrupado por `fecha_entrega`, y el importe sale distinto por canal (b2b multiplica `cantidad * precio_unitario` porque `EntregaB2B` **no guarda su total en ninguna columna**; el portal lee `subtotal`, ya calculado e inmutable). La alternativa era escribir una **sexta** version de la multiplicacion del importe — ya hay cinco a mano repartidas por los routers — y que la ficha acabara contradiciendo al resumen mensual sin que nadie lo notara. Hay un test que ancla la ficha a esta funcion.
  - **Trampa al renombrar:** `resumen_mensual` tenia un local `ventas = _ventas(...)`. Al hacer publica la funcion, ese local la tapaba y 21 tests murieron con `UnboundLocalError`. El local se llama `lineas_venta`.
- **`services/pedidos_vista.py`** recoge `construir_pedido_out`/`construir_entrega_out`, que vivian en `routers/pedidos_clientes.py`. Son las unicas funciones que mezclan `EntregaB2B` + `PedidoCliente` en una sola forma con `origen`, y la ficha necesitaba exactamente eso. Un servicio importando privadas de un router es la dependencia al revés, y copiarlas habria dejado dos definiciones del total. `historial_de_cliente()` es ahora la unica definicion del historial, compartida por el portal del cliente y la ficha del admin: si se bifurcaran, el admin y el cliente verian historiales distintos del mismo cliente.

**Dos cosas que se midieron contra produccion y salieron al reves de lo supuesto:**
1. **El conteo de pedidos NO se puede sacar de `ventas()`.** `LineaVenta` no arrastra el id del pedido, asi que el primer intento los distinguio por `(canal, fecha)` — y **Creme tiene dos entregas el 2026-08-15**, de modo que su ficha habria dicho 18 pedidos donde hay 19. Se cuenta sobre el historial, que trae `origen` + `id`, la unica clave unica cuando se mezclan dos tablas con secuencias de id distintas.
2. **El rango por defecto llega hasta `date(2100,1,1)`, no hasta hoy.** Las entregas y los pedidos del portal se cargan con la fecha de entrega PROXIMA, asi que uno marcado entregado por adelantado tiene `fecha_entrega` en el futuro: con el tope en hoy quedaba fuera del facturado del cliente mientras si aparecia en las estadisticas del mes. Latente, no vivo (hoy no hay ninguna asi), con test propio.

`resumen` y `top_productos` cuentan solo lo entregado; **`historial` trae TODO, lo pendiente incluido** — si no, un pedido que entro ayer y no salio todavia no se veria en ningun sitio, que es justo cuando uno abre la ficha. `top_productos` ordena **por importe y no por unidades**: 400 medialunas de 1.110 parecen mas que 30 focaccias de 14.160 y es al revés; la cantidad va igual en cada fila, que es el dato que sirve para producir. **No expone costo ni margen** por decision de alcance, y porque `costo_unitario_snapshot` viene `NULL` en lineas viejas y en recetas incompletas: un margen por cliente honesto exige arrastrar la cobertura como hace `resumen_mensual`.

**De paso, `/admin/pedidos-clientes` mostraba "Cliente #23" y "10 x null"** — tenia su propia copia del armado y no resolvia ni el cliente ni los productos. Ahora delega en `construir_pedido_out` y solo añade `cliente_nombre`, que es lo que ahi hace falta y en el portal no (el cliente ya sabe quien es).

### Un cliente que ya existe y se registra solo crea una ficha DUPLICADA, y pierde su historial (2026-10-20)
El alta propia del portal (`POST /api/auth/cliente/registro`) **siempre crea un `ClienteB2B` nuevo**. No puede hacer otra cosa: nadie sabe que "Cremé heladeria y pasteleria" escrito por el cliente es la ficha que el obrador llama "Creme". Así que si un cliente de reparto que ya tiene entregas se registra, acaban existiendo dos fichas: la vieja con todo el historial y la nueva vacía. **Aprobar la nueva tal cual deja al cliente mirando un historial en blanco**, porque `_build_entrega_out` mezcla las `EntregaB2B` por `cliente_b2b_id` y las suyas apuntan a la ficha vieja.
Pasó con Creme el 2026-10-20: ficha 6 ("Creme", sin email, **19 entregas** del 15/08 al 17/10) y ficha 24 ("Cremé heladeria y pasteleria", con email y contraseña, **0 entregas**).

**La dirección correcta de la fusión es mover las CREDENCIALES a la ficha vieja, nunca el historial a la nueva.** Son 2 columnas en 1 fila contra re-apuntar N `EntregaB2B` — y esas filas son la fuente de todas las estadísticas mensuales de facturación. Receta aplicada, toda por endpoints reales:
1. `DELETE /api/clientes-b2b/{nueva}` — **primero**, porque `_email_libre` rechaza el email mientras otra fila lo tenga. Sus `TokenAccesoCliente` se van en cascada (`ondelete="CASCADE"`), así que no hay violación de FK. Verificar antes que la nueva no tenga entregas ni `PedidoCliente`.
2. `PUT /api/clientes-b2b/{vieja}` con el email — `update_cliente_b2b` llama a `_email_libre(..., excluir_id=cliente_id)`, así que funciona una vez liberado. Aprovechar para traerse dirección y teléfono: las fichas viejas del obrador suelen tenerlos vacíos, así que lo que el cliente escribió es información nueva.
3. `POST /api/clientes-b2b/{vieja}/invitar` — el cliente pone la contraseña en la ficha correcta. **Tiene que ponerla otra vez**, porque su hash estaba en la fila borrada; no se copian hashes a mano entre filas.
- **El `nombre` se deja como estaba.** "Creme" es el que llevan las 19 entregas, los informes y los `referencia_origen` ya escritos (`entrega_b2b:{id}:{nombre}`); renombrar deja el histórico diciendo una cosa y lo nuevo otra. El nombre comercial va en `notas`.
- **Esto va a repetirse**: Frambuesa (id 5, 14 entregas) y Bodega Iaccarini (id 12, 3 entregas) siguen sin email. Lo que lo evita es **invitarlos desde su ficha** (`PUT` email + `invitar`) antes de que se registren solos.

**Se repitió el 2026-11-12 con Salvador Market, y ahí la fusión fue al revés — la regla de arriba no es "siempre la ficha vieja", es "la que tenga más que perder".** El panadero había creado "Kiosco gabo" (id 25) el 05/11 como placeholder para cargarle **una** entrega; el cliente se registró solo como "Salvador Market" (id 26) el 12/11. Contra el caso Creme la proporción se invierte: 1 `EntregaB2B` contra una contraseña que el cliente acababa de poner, un correo verificado y un alta aprobada, las tres de ese mismo día. Borrar la ficha nueva para ahorrarse mover una fila le habría hecho rehacer todo eso. Así que se movió la entrega y se conservó la cuenta del portal: `scripts/unificar_kiosco_gabo_en_salvador_market.py` (dry-run por defecto, verifica dentro de la transacción que el facturado no cambie y hace rollback si no cuadra). **El nombre sí se cambió**, que es la otra diferencia con Creme: "Kiosco gabo" era un placeholder que nadie quería conservar, no el nombre con el que el obrador conoce al cliente.
- **`EntregaB2BUpdate` no expone `cliente_b2b_id`**, así que re-apuntar una entrega a otro cliente no tiene endpoint — misma laguna que `ProductoCongelado.receta_id`. No toca cantidades ni el ledger, solo a quién se le atribuye.
- **Los `MovimientoStock` de esa entrega siguen diciendo "Kiosco gabo" y se dejan así.** El `referencia_origen` congela el nombre del momento, y `_revertir_entrega` busca por **prefijo** `entrega_b2b:{id}:%` justamente para que un cliente renombrado no pierda sus propios movimientos (lo dice su docstring). O sea que revertir o editar esa entrega sigue funcionando; el único efecto es que el feed la lee con el nombre viejo, que es lo que la ficha decía ese día. Reescribirlos sería editar el ledger a mano para nada.
- Lo que el panadero había puesto y el cliente no (acá `dia_entrega_preferido = "Busca"`) se **rescata** a la ficha que sobrevive, solo donde esté vacía: el cliente no sabe que pasa a buscar el pedido, eso lo sabe el obrador.

### Los días de entrega son POR CLIENTE, y van en ISO (2026-12-05)

`services/dias_entrega.py` es la única definición. Antes la regla estaba escrita
dos veces — `VALID_DELIVERY_DAYS = {2, 5}` en `routers/pedidos_clientes.py` y
`dow === 3 || dow === 6` en `cliente/page.tsx` — y se sostenía solo porque eran
constantes que nadie tocaba. Desde que dependen del cliente, el navegador no
puede adivinarlas: viajan por `GET /api/cliente/pedidos/config`, igual que el
porcentaje del express y el `hoy`, y por el motivo que ese endpoint ya
documenta.

**Los días son ISO (lunes=1 … domingo=7), y esto es una trampa real, no
estilo.** Python `weekday()` da lunes=0 y JS `getDay()` da domingo=0, así que
el miércoles es el 2 en una mitad y el 3 en la otra. Mientras cada una tenía su
constante a mano daba igual; en cuanto el conjunto viaja por la API hay que
elegir una sola o el cliente recibe los jueves. Se eligió ISO porque es la que
`routers/produccion.py` ya usa. `getDay()` coincide con ISO de lunes a sábado y
**solo difiere en el domingo** (0 contra 7), de ahí el `|| 7` de `isoDow()`.
`test_los_dias_son_iso_y_no_el_weekday_de_python` lo pinea.

#### TEMPORAL-OLULA-WEST — reparto diario, vence el 2027-02-28

Olula West (id 27) abre con reparto diario y pide de lunes a sábado; los otros
tres clientes del portal siguen con miércoles y sábado. **Para terminarlo hay
un solo cambio funcional:**

```
CLIENTES_ENTREGA_DIARIA = frozenset()      # en services/dias_entrega.py
grep -rn TEMPORAL-OLULA-WEST .             # y borrá lo que marque
```

No hay migración que revertir ni datos que tocar: la excepción nunca estuvo en
la base, y ése es justamente el motivo de haberla hecho así. Felipe la acotó a
dos meses (2026-12-05: *"es una cosa que vamos a hacer solo 2 meses hasta que
arreglemos el resto"*), y una columna habría dejado residuo que alguien tiene
que acordarse de limpiar.

**No hace falta acordarse:** pasada `FIN_PRUEBA`,
`test_la_prueba_temporal_no_se_quedo_para_siempre` se pone en rojo y el mensaje
del fallo trae las tres salidas (terminarla / convertirla en columna / mover la
fecha). Se apaga solo al vaciar la constante, así que cerrar la prueba no deja
un test roto detrás, y `test_el_recordatorio_de_caducidad_suena_de_verdad`
comprueba que la alarma dispara — un recordatorio que nadie verifica es un
comentario con más pasos.

**El id va escrito a mano a propósito**: buscar por nombre haría que renombrar
el cliente le apagara el reparto sin que nadie relacione las dos cosas. **Si se
queda, no agregues un segundo id** — ahí toca la columna `dias_entrega` en
`clientes_b2b` (NULL = `DIAS_POR_DEFECTO`, sin migrar datos de nadie) más un
control en el panel; el resto del módulo vale sin cambios.

**La antelación no se tocó y es independiente.** Poder pedir cualquier día no
es poder pedir para mañana: siguen siendo 2 días sin recargo, 1 día con el 5%
express y mismo día imposible (`services/pedido_express.py`). Hay un test que
lo fija, porque es lo primero que alguien va a asumir que cambió.

**De paso, `POST /api/cliente/recurrentes` no validaba `dia_entrega` en
absoluto** — aceptaba cualquier string y se sostenía solo porque el desplegable
ofrecía dos opciones. Misma forma que el fallo de `EstadoPedidoBadge`. Ahora
valida contra los días del cliente y **normaliza** a minúscula sin tildes, que
es como la columna ya tenía las filas y como la pantalla las agrupa.

El texto de los días lo redacta el backend (`describir()`) y viaja en
`dias_entrega_texto`: el mismo string se usa en el error de `create_pedido`, en
el calendario del portal y en el mail de aprobación, que antes decía "miercoles
y sabado" a mano.

### El panadero recibe un correo por cada pedido del portal (2026-10-18)
Un pedido del portal no avisaba a nadie: quedaba en la base esperando que alguien abriera la pantalla. Daba igual mientras el portal no se usaba, pero desde que Olula pide por ahí, un pedido cargado un viernes a la noche para el sábado podía no verlo nadie hasta después de amasar. `services/avisos_pedido.py` → `avisar_pedido_nuevo()`, enganchado en `create_pedido` (`routers/pedidos_clientes.py`).
- **El destino sale de `EMAIL_PANADERO`, nunca escrito en el código** — este repo es público y una dirección personal escrita acá queda para siempre en el historial de git y a mano de los recolectores de spam. Admite varias separadas por coma, y manda **un correo por destino** en vez de un `To:` compartido, para que un rebote de uno no se lleve el aviso del otro. Sin configurar no manda nada y lo deja dicho en el log, igual que `services/email.py`.
- `BackgroundTasks` **después** del `commit()`, las dos cosas a propósito: el pedido ya está guardado cuando se intenta el correo, así que un SMTP caído no puede perderlo ni dejar al cliente mirando una pantalla colgada (que es lo que pasó en el alta de clientes el 2026-10-16, con dos envíos síncronos dentro de la petición). Hay un test que mata el envío con una excepción y comprueba que el pedido queda igual.
- Recibe **datos planos, no objetos del ORM**: corre después de que la petición cerró su sesión, así que cualquier atributo no cargado explotaría al leerlo. `create_pedido` arma la lista de `(nombre, cantidad)` mientras la sesión sigue viva.
- Las cantidades van primero en el cuerpo, que es lo que el panadero necesita para preparar. El asunto lleva cliente y día de entrega para que se lea de un pantallazo sin abrirlo.
- **Solo cubre los pedidos del portal**, que son los únicos que *llegan*: las entregas B2B las carga el propio obrador a mano, y los pedidos recurrentes son solo plantillas — no hay scheduler ni nada que genere un `PedidoCliente` a partir de ellas (lo que CLAUDE.md describe sobre auto-generación semanal no está construido). Tampoco avisa de cancelaciones ni cambios de estado; nadie lo pidió.

### El domingo no tiene plan, pero se le puede cargar producción (2026-10-18)
`GET /produccion/dia` colapsaba el domingo al sábado (`if dow > 6: dow = 6`), así que un domingo la pantalla mostraba **las 11 tareas del sábado**: nadie trabajaba y el plan decía que había 11 cosas pendientes. Era un accidente, no una decisión — el frontend ya tenía el estado vacío escrito, con el comentario literal `{/* No tasks for Sunday */}`. Ahora el domingo se consulta tal cual y sale vacío, y la producción de un domingo excepcional se carga como **extra** (`tarea_id=None`, por fecha, no por día de la semana — nunca dependió del clamp).
- **`DIAS` hacía doble trabajo y por eso no se podía tener una cosa sin la otra.** Era a la vez el nombre del día en `/dia` y las columnas del editor del plan semanal (`/calendario`). Partido en **`DIAS_PLAN`** (1-6, lo planificable) y **`NOMBRE_DIA`** (1-7, solo para mostrar). El domingo tiene nombre sin ser planificable; añadirlo al diccionario único habría creado una columna de domingo en el editor del plan, que es lo contrario de lo pedido.
- **`TareaProduccionCreate`/`Update.dia_semana` ahora están acotados a `ge=1, le=6`.** Mientras el domingo se colapsaba, una tarea con `dia_semana=7` era invisible y daba igual; ahora el 7 se consulta de verdad, así que sin el tope se podría poblar el plan del domingo sin querer. Verificado antes de aplicarlo: las 55 tareas de producción están todas en 1-6, ninguna en 7, así que el tope no rechaza nada que ya exista.
- **El filtro de domingos de `analytics` había quedado redundante** desde el arreglo del 2026-09-11: la guarda `if day_planned > 0 or dia_registros` ya evita listar días vacíos, así que saltear el domingo en `all_dates` solo servía para que un domingo CON producción cargada no apareciera en ningún total ni gráfico — el mismo agujero que ese arreglo venía a tapar para los días sin plan. Quitado. Un domingo trabajado sale con `planificadas: 0` y `porcentaje: null` (0/0 no es 0%); un domingo vacío sigue sin aparecer.
- **Las flechas ‹ › ya no se saltan el domingo** (`changeDay`). Lo hacían, pero el botón "Hoy" y el selector de fecha nunca lo saltaron, así que el domingo se alcanzaba igual — y saltarlo era el camino más corto para no poder registrar lo que se hizo: el lunes apretabas ‹ y te ibas derecho al sábado. Cuesta una flecha más entre semana y a cambio los tres modos de navegar dicen lo mismo. `isDomingo()` quedó sin uso y se borró.
- Con el plan vacío ya no se escribe "0/0 completadas" (el recuadro de abajo ya avisa que el día está vacío), pero **sí se siguen mostrando los minutos**: si cargaron producción extra un domingo, ese rato trabajado es justo el dato que importa.
- Los tests que crean una tarea del plan y la leen en `/dia` usan `HOY_LABORAL`/`DOW_LABORAL`, no `date.today()` pelado — si no, los domingos la suite se pone roja por el calendario. **Ojo al mover fechas en esos tests:** `test_registro_requires_cantidad_when_tarea_has_producto` tiene que fechar la producción el MISMO día que el conteo base del ingrediente, porque `get_saldo_materia_prima` se queda con la fila de `fecha_registro` más alta y deducir en una fecha anterior no mueve el saldo (ver "Two parallel ways to read materia prima stock").

### `GET /api/diagnostico/correo` — qué configuración de correo ve el servidor (2026-10-18)
Admin only, solo lectura, no manda nada. Existe por una pregunta repetible: "puse la variable en Render, ¿quedó bien?". Desde fuera no se distingue entre un nombre de variable mal tecleado, una dirección pegada con un espacio al final y un servicio que no reinició — el síntoma de los tres es el mismo, no llega ningún correo y no pasa nada visible. Una captura del panel de Render tampoco lo aclara, porque muestra lo escrito ahí y no lo que el proceso tiene cargado. Devuelve los destinos **ya parseados por el mismo `destinos_panadero()`** que manda el aviso, así que si ahí aparece bien, el correo sale. Nunca devuelve la contraseña de SMTP, ni enmascarada: solo si está puesta o no. Deliberadamente **no** tiene un botón de "probar envío": le mandaría un correo real a una persona cada vez que alguien con dudas lo aprieta.

### Portal orders deduct stock on `entregado`, same as a B2B delivery (added 2026-09-30)
Portal orders never touched stock: the estado handler was a bare `pedido.estado = ...; commit()`. That was invisible while the customer portal was unused, but Olula started ordering through it on 2026-09-29 and its first order — 14 products, $265.900 — sat marked `entregado` having deducted nothing at all. Felipe's instruction was "igual que los que se hacen en la pagina de brot interna", so the B2B machinery is mirrored exactly.
- `_aplicar_pedido_portal` / `_revertir_pedido_portal` (`routers/entregas_b2b.py`) mirror `_aplicar_entrega`/`_revertir_entrega`. `aplicar_cambio_estado_portal` is the shared entry point used by **both** estado endpoints (this router's and `pedidos_clientes_admin`'s) — either one alone left a way to mark an order delivered without deducting. `delete_pedido_portal` reverts first, or deleting a delivered order would orphan its deduction with nothing able to undo it.
- `tipo_movimiento` is **`"entrega_b2b"`** on purpose, not a new type: to the ledger and to any report bucketing by type this IS an outbound sale of the same goods from the same freezer. What distinguishes them is `referencia_origen = "pedido_portal:{id}:{cliente}"`, which **must** differ from the B2B prefix because `EntregaB2B` and `PedidoCliente` have separate id sequences and can collide — `_revertir_*` matches by prefix, so a shared prefix would make one revert eat the other's movements. There is a test pinning exactly that.
- Frontend: `escandallos/[id]` and `congelados/[id]` parse the ref prefix to label movements, so both learned `pedido_portal` → "Pedido portal {cliente}".
- **New failure mode:** marking a portal order delivered now 422s if any line's `ProductoCatalogo` can't resolve to a congelado product — same guard B2B entregas already had. `POST /api/admin/catalogo` cannot set `receta_id` (the documented gotcha above), so **a catalog item created through the UI starts unresolvable and will block the first order containing it.** All 22 available catalog items had `receta_id` when this shipped. `test_order_lifecycle` caught this immediately and its fixture now wires a real chain.
- The 2026-09-30 Olula order was fixed by toggling its estado out of and back into `entregado` — the sanctioned revert/reapply cycle — rather than deleting it or creating a duplicate EntregaB2B.

### Two parallel ways to read materia prima stock — only one recalculates (fixed 2026-09-28)
`MovimientoStock` (the ledger) sums deltas and re-anchors on manual counts, so inserting something in the past propagates forward correctly. `InventarioRegistro` is a chain of stored absolute totals: each consumption reads the row with the highest `fecha_registro`, subtracts, and writes a NEW row dated with the *production's* date. A backdated production saved after a later-dated row already exists therefore never becomes the chain's tip — and every subsequent backdated deduction re-reads that same later row, so they don't chain with each other either. Found live: four registros dated 25/09 loaded on 28/09 (after the 28/09 rows) left six ingredients reading 0.1–47.6 units high; Levadura's order suggestion showed 0 when it should have been 0.7 kg.
- `get_saldos_materia_prima(db, ids)` (`services/stock.py`) is the ledger-backed read, the materia_prima twin of `get_saldos_congelado`. `ids` is **required** — unlike its sibling there is no meaningful "everything", because the count-only fallback needs a caller-supplied universe. Ids with neither ledger movements nor an `InventarioRegistro` are left out entirely, which is how `/alertas` still tells `sin_registro` from `sin_stock`.
- **A count taken TODAY overrides the ledger.** `historial_movimientos_acumulado` only re-anchors from the day AFTER a count (on the count's own date it keeps the pre-count trajectory, which is what makes the gap visible in the historial pivot). Reading its last point raw made a count entered today invisible until tomorrow — and count-then-order is the normal workflow, so every suggestion on count day would be computed against the numbers the count just replaced. `get_saldos_materia_prima` therefore overlays today's manual count on top. Caught in review before shipping; there is a test for it.
  - **Corolario, medido el 2026-11-06: si ese mismo día se produce DESPUÉS del conteo, el overlay tapa el consumo del día.** El conteo se carga, la producción se registra encima (sus filas automáticas ya descuentan y dejan la cadena de `InventarioRegistro` en el número correcto), pero el overlay sigue devolviendo el conteo crudo: Harina 000 leía 980 con la cadena diciendo 957. Se corrige solo al día siguiente. **Es el síntoma de un conteo mal fechado más que un fallo del overlay** — cuando el conteo se re-fecha al día real, la lectura cae sola al valor de la cadena. Si hace falta validar un cambio así, la punta de `InventarioRegistro` es la fuente independiente contra la que comparar; el ledger y ella difieren en centésimas por redondeo de floats (Sal 2,03 contra 2,04), así que la tolerancia va en 0,05 y no en 0.
  - **Agua arrastra un descuadre viejo entre las dos lecturas**: ledger −923,84 contra cadena −860,87 (medido el 2026-11-06). No tiene conteo manual nunca —es de canilla— así que nada la re-ancla y las dos fuentes divergen libremente. Sin diagnosticar; lo que importa acá es que **un chequeo ledger-vs-cadena que barra TODOS los ingredientes se topa con esto** y aborta por algo ajeno al cambio que esté validando. Acotar el chequeo a lo que el script toca.
- `get_saldo_materia_prima` (singular) is **deliberately left as-is** — it is the write-path base every consumption/reception chains off. Its `(fecha_registro, id)` ordering is load-bearing there as a hazard to work around, not a protection: because a later `fecha_registro` always wins, `revertir_consumos()` has to date its give-back with the record's own date or it would outrank a backdated re-apply.
- `/inventario/alertas` and `/inventario/recomendacion` read the ledger now; `/inventario/actual` deliberately still returns the stored rows (it exists to hand the historial/edit UI the actual `InventarioRegistro` records). `/alertas` fires on `<= 0`, not just exactly zero — negative stock is allowed on purpose here and is a stronger signal than empty.
- ~~**Still on the snapshot chain and still wrong:** `/recomendacion`'s par-level estimate~~ — **arreglado el 2026-10-29**, ver la sección siguiente. Aquel "left alone on purpose" (un par inflado pide de más, que es el lado seguro por el que equivocarse) dejó de valer cuando se midió el tamaño real del error: no era 2-6× sino hasta 109×, y proponía pedir 128 kg de manteca para un gasto de 19.

### El consumo semanal sale del ledger, y con él la propuesta de pedido (2026-10-29)

`services/stock.py::consumo_semanal_materia_prima(db, ids, semanas=8)` es **la
única definición** de cuánto se gasta de un ingrediente por semana, compartida
por `/inventario/recomendacion` y por el gráfico de la ficha del ingrediente.
`TIPOS_CONSUMO_MATERIA_PRIMA = ("produccion_consumo", "merma")` es la única
definición de qué cuenta como gasto. Tests en `tests/test_consumo_semanal.py`.

**Eran DOS fallos superpuestos, y el segundo no tiene nada que ver con la
fuente de datos.** El numerador recorría filas consecutivas de
`InventarioRegistro`; el denominador (`if consumo > 0: dias_total += dias`)
**solo sumaba los días en que el stock había bajado**, así que una semana
tranquila no dividía y la tasa subía sola. Arreglar solo la fuente habría
dejado la mitad del error en pie.

Medido en producción el 29/10: sobreestimaba entre **1,8× y 109×** — Harina 000
547,9 kg/semana contra 96,4 reales, Harina 00 Pizza 234,5 contra 24,6, Manteca
67,9 contra 19,0. La propuesta pasó de 9 ingredientes a 4, y la manteca de
pedir 128,5 kg a 30,8.

Tres decisiones de Felipe (29/10), que son las que hay que respetar si esto se
toca otra vez:
1. **La merma cuenta como consumo** — hay que reponerla. En Harina 000 son 100
   kg en 8 semanas, un +10%.
2. **Se divide por las semanas que el ingrediente lleva existiendo, con tope en
   8.** Dividir siempre por 8 le da la mitad de su consumo real a un
   ingrediente nuevo (los de Limpieza y Descartables llevan semanas), justo
   cuando más falta hace acertar con el primer pedido. Dividir solo por las
   semanas CON movimiento es el extremo contrario: multiplicaría por 4 el
   consumo de la canela, que se usa 2 semanas de 8.
3. **El par sigue siendo ese número ×2** para todos. Lo de hacerlo configurable
   por ingrediente quedó sin hacer: la harina se compra en palés de 750-1.025
   kg cada ~6 semanas, así que un par de 2 semanas (193 kg) no describe cómo se
   compra de verdad. Usar `lead_time`/`ciclo_pedido` del proveedor tampoco
   serviría hoy — los 10 proveedores tienen `lead_time` 2 y ninguno tiene
   `ciclo_pedido`.

**Se NETEA por ingrediente en vez de sumar las cantidades negativas.**
`revertir_consumos` deja el movimiento original y su devolución con el MISMO
`tipo_movimiento`, así que sumar negativos contaría como gasto real un consumo
ya anulado. Y el resultado se corta en 0, porque una reversión cuya original
cayó fuera de la ventana deja el neto en positivo — eso no es stock creado.

**`GET /api/ingredientes/{id}/evolucion`** (nuevo) devuelve el saldo del ledger
por fecha más el consumo de los 7 días previos a cada punto. El gráfico de
`/ingredientes/[id]` lo construía en el navegador restando filas de
`/api/inventario`: dibujaba **Manteca a −25,3 kg el 19/10 donde el ledger dice
5,10**, y Harina 000 a 1.022,8 kg el 21/10, tres días antes de que llegasen los
1.025 — contradiciendo a la tabla de movimientos de la misma pantalla, que sí
replica el ledger vía `saldo_despues_por_movimiento`. La ventana es móvil de 7
días y no semanas de calendario para que las barras compartan eje con la línea.

**El gráfico pinta DOS series, y hace falta que sean dos.** En la fecha de un
conteo, `historial_movimientos_acumulado` mantiene a propósito la trayectoria
PRE-conteo (solo re-ancla al día siguiente), mientras que la tarjeta "Stock
actual" aplica el conteo de hoy. Con una sola serie eso deja dos números
distintos en la misma pantalla sin forma de saber por qué: medido al montarlo,
Harina 000 daba tarjeta 1.046,8 contra un último punto de 1.049,0. Esos 2,2 kg
son una discrepancia real. Así que el payload lleva `contado` además de
`cantidad`, y se dibuja como puntos sueltos (sin unir: son conteos, no una
serie continua) — la misma convención "calculado (contado)" de los pivots de
`/stock` y `/congelados`. El eje son las fechas del ledger **unidas** a las de
los conteos, en un solo bucle: calcular los días de conteo aparte dejaba su
ventana de consumo en 0 aunque hubiera habido gasto esos 7 días.
`conteos_manuales_por_fecha` dejó de ser privada por esto (segundo consumidor).

**`GET /api/ingredientes/{id}/stock` también se pasó al ledger**, en la misma
tanda y por el mismo motivo: era la última fila de `InventarioRegistro`, así que
arreglar solo el gráfico habría puesto la tarjeta "Stock actual" de arriba a
discrepar con el gráfico de abajo en la misma pantalla. Discrepaba en 1 de 28
ingredientes al medirlo (Leche, 23,00 contra 23,50). `unidad` y
`fecha_ultimo_conteo` siguen saliendo de la fila, que es donde viven.

**Lo que esto NO arregla:** Papa Deshidratada sale con consumo ~0 porque tiene
**un solo consumo en 8 semanas** (125 g el 10/10), cuando la Focaccia que lo usa
debería hacerse cada viernes/sábado. Eso es producción sin registrar, no un
fallo del cálculo, y es el mismo agujero que CLAUDE.md ya anota para el pan.

### Pedidos historial pivots by reception date, not order date (fixed 2026-09-28)
`TabHistorial` in `frontend/src/app/pedidos/page.tsx` grouped received orders by `Pedido.fecha` (when the order was *loaded*) instead of `fecha_recepcion`. Orders are routinely loaded days after the delivery arrives, so most recent entries sat in the wrong column — the 750 kg Forzani flour delivery showed under 05/09 when it arrived 22/09. Uses `fecha_recepcion ?? fecha` now, the same date the `InventarioRegistro`/`MovimientoStock` rows already carry.
**Note:** a received pedido has no link anywhere in the UI — the only routes to `/pedidos/{id}` are the `PedidoCard` "Ver detalle" button and "Registrar Recepcion", both rendered only for `borrador`/`enviado`. So the `fecha_recepcion` editor is reachable only during the same visit in which the reception was registered; afterwards you need the URL directly. A fix was built 2026-09-28 (render the same `PedidoCard` list for `recibidos` in the Historial tab) and **reverted at Felipe's request** — he judged the existing behaviour fine.

### Customer Portal
Exists at `/cliente/login` (email+password auth). Features: registration, product catalog with prices, order placement (Wed/Sat delivery), recurring orders. Token stored in `brot_customer_token`.
Catalog prices from `ProductoCatalogo.precio` — must be kept in sync with recipe PVPs.

### Producción Analytics — extras and hours worked per day (added 2026-09-11/12)
`GET /api/produccion/analytics`'s "Por dia" breakdown only ever counted `TareaProduccion`-linked completions (`tipo="produccion"`, the fixed weekly plan), so a day where only off-calendar work happened — Pizza/Pan Lomo (see above: no `TareaProduccion` at all by design), or any weekday where the scheduled tasks just weren't done — either didn't appear in `por_dia` at all, or showed a misleading `0/N` with the real work invisible outside the disconnected "Producción no programada" list. Fixed in two passes:
- `por_dia` now includes `extra_count` (genuine production extras that day, same filter as `no_programada`: `tarea_id IS NULL` and `producto_congelado_id`/`receta_id` set) and `minutos_totales` (total `duracion_real` logged that day). A day is included if it has ANY registro at all, not just a scheduled production task.
- **Gotcha (found the next day, 2026-09-11):** the first version summed `minutos_totales` only from inside the `day_tareas` loop (i.e. only `tipo="produccion"` completions) plus extras — silently dropping any OTHER `TareaProduccion` `tipo` (e.g. `"admin"`, like "Guardar + Armar Pedido"). A day with 170 real minutes logged showed 50. Fixed by summing `duracion_real` across every `completada=True` `RegistroProduccion` for that date regardless of `tarea_id`/`tipo`, via a `registros_by_day` dict built once from the same range query already run for everything else on this endpoint.
`duracion_real` (an integer minutes field on `RegistroProduccion`, optional, no machine/human split) is the only production time-tracking that actually exists — the "tiempo de producción (maquinaria, humana)" sub-module and `POST /api/produccion/tiempos` described elsewhere in this file are aspirational/never built; don't assume they exist when working in this area.

**Extras bar rendering, went through three iterations (2026-09-11/12).** First: extras called out as separate blue text next to the bar ("+N extra"). Second: folded into the bar as inline text on top of it. Both read as disconnected from what they represented, or hid whether the extra work actually filled out the rest of the day. Current (final) version, `produccion/analytics/page.tsx`'s "Por dia": the bar itself is split into a green segment (`completadas/planificadas`, width capped at 100%) and, immediately after it, a blue segment sized by `extra_count/planificadas` (capped so the two together never exceed 100% width) — so a day like 4/5 planned + 1 extra visibly fills the ENTIRE bar instead of looking like an 80%-done day. The blue segment carries its own `+N` label in amber for legibility against blue; the `completadas/planificadas` text is always white with a `text-shadow` (previously it switched to gray when the green fill was small, e.g. Sábado's low-completion days, making it unreadable against the light track). Exact numbers (`X/Y planificadas + N extra`) are still available via the bar's `title` tooltip on hover.

### A repeated same-day frozen count supersedes, it does not add (fixed 2026-10-01)
`_conteos_manuales_por_fecha` summed every same-day `StockCongelado` manual count for a product. The Registrar screen got submitted 7 times on 2026-10-01, so the calculado anchor for Medialunas became 3.885 against a real count of 555 (Croissant 1.596 vs 228, Cinnamon Roll 259 vs 37, Pan Suizo 231 vs 33). **The saldo was right the whole time** — `reconciliar_lotes_tras_conteo` deactivates the earlier lots — only the anchor disagreed with it, which is what made the Historial show numbers unlike anything entered.
Fixed by mirroring the endpoint's own discriminator: `POST /api/congelados` calls `reconciliar_lotes_tras_conteo` **exactly when `fecha_vencimiento is None`**, so a headcount with no expiry now SUPERSEDES earlier same-day counts (rows ordered by id, last wins) while lots WITH an expiry still sum, because those are distinct batches meant to coexist and reconciliar deliberately never fires for them.
`test_congelado_suma_lotes_del_mismo_dia_como_una_sola_ancla` failed on this change and its premise was unreachable: it inserted two no-expiry lots directly, bypassing the endpoint, a state the app cannot produce. Rewritten to use expiry dates — the only real way two same-day lots of one product coexist — so it still covers what it meant to.
The 24 duplicate rows were removed through `DELETE /api/congelados/{id}` (all inactive; the saldo never moved).

**Open, not fixed:** logging production dated BEFORE an existing count inflates the saldo. `reconciliar_lotes_tras_conteo` only sweeps lots with `id < nuevo_lote.id`, so a backdated production entered *after* a count is never swept even though its `fecha_entrada` precedes the count — the count already reflected that stock. Found 2026-10-01 on Barra Blanca Cocinado: counted 17 on 01/10, then 27 units dated 29/09 logged at 16:53, leaving saldo 44 against a correct calculado of 17.

### Un conteo de congelado que llega DÍAS tarde se carga como registro, no como lote (2026-11-18)

El conteo semanal del 12/11 llegó el 17. Cargarlo por `add_stock_congelado`
fechado el 12 **infla la estantería en 874 unidades** — Medialunas 254 → 524,
Croissant 193 → 383, Ensaimada Amasada 91 → 159. Medido con una simulación con
rollback (`db.commit = db.flush` para neutralizar el commit del endpoint),
no deducido.

**El mecanismo, con el Croissant, porque la explicación obvia es la
equivocada.** El lote del 10/11 entró con 225 y le quedan 39: las 186 que
salieron del 14 al 18 están restadas *adentro* de ese lote. Entra el conteo del
12 y `reconciliar_lotes_tras_conteo` apaga el lote del 10 — y eso **está bien**,
el conteo del 12 ya incluía esos 225. Lo que se pierde no es la producción del
10, es **la salida del 14**: su resta se va con el lote apagado y nadie la
vuelve a aplicar sobre los 229 nuevos. Queda `229 + 79 + 75 = 383`.

O sea: **el calculado sí recalcula desde la base nueva** (re-ancla al día
siguiente del conteo y re-aplica cada movimiento), **la pila de lotes no
recalcula nunca** — apaga lo viejo, apila lo nuevo y sigue. Nunca mordió antes
porque todos los conteos se cargaron el mismo día o al siguiente, cuando no
había nada después que re-aplicar. Es la misma familia que el incidente del
13/10 y se arregla igual de mal: solo contando otra vez.

**La forma que sí sirve** (`scripts/cargar_conteo_1211.py`): la fila se escribe
con `cantidad=0`, `cantidad_original=lo contado`, `is_active=False`. No es una
forma nueva — es exactamente la que tienen hoy las 47 filas del conteo del
05/11, porque un lote de conteo termina en 0 e inactivo en cuanto el FIFO se lo
come; la única diferencia es que este nace así, que es la verdad (su stock lleva
seis días consumido). Con eso:
- queda en el historial, con su `(contado)` en el pivot de ese día;
- **`conteos_manuales_por_fecha` NO filtra por `is_active`**, así que el
  calculado re-ancla igual — esa es la pieza que hace que esto funcione;
- `get_saldos_congelado` **sí** filtra por `is_active`, así que la estantería no
  se mueve ni un gramo.
Re-anclar la estantería es trabajo del próximo conteo físico, que es el
mecanismo que existe para eso.

**La materia prima no tiene nada de esto y se carga normal, fechada al día
real.** No hay lotes: `get_saldo_materia_prima` (escritura) se queda con la fila
de `fecha_registro` más alta, y como ya hay filas posteriores el conteo
backdateado no pasa a ser la punta; `get_saldos_materia_prima` (lectura) va por
el ledger y re-ancla sola. El stock de hoy queda en "lo contado + lo que se
movió desde el día siguiente", que es lo correcto.

**Lo que el conteo del 12/11 reveló, de paso:** el calculado coincidía con lo
contado en 44 de 47 congelados y en 22 de 22 ingredientes salvo centésimas. Las
diferencias reales eran Cinnamon Roll Cocinado 18 contra 44 (**faltan 26**),
Medialunas −1, Pan de Choco −1, Harina Salvado −2,2 kg, Harina Integral +1 kg y
Sal −0,49 kg. Tras la carga esas tres quedan como discrepancia visible entre
calculado y estantería, que es exactamente para lo que sirve contar.

### Typed quantities go through `parseCantidad`, never a bare `parseFloat` (fixed 2026-10-01)
Saving a stock count failed with a raw Pydantic dump (`"Input should be a valid number", input: null`) that never said WHICH ingredient — brutal with ~29 boxes in a long grid. The submit filter only dropped empty strings, so any non-numeric text passed, `parseFloat` returned `NaN`, and `JSON.stringify` turned it into `null`.
`parseCantidad` / `limpiarCantidad` in `lib/format.ts` are now the single place a typed quantity is interpreted. The input accepts only digits and one dot (still taking the Argentine comma and intermediate states like `"0."`), and every submit validates first and names the offending rows.
Applied to all four screens that send quantities. **`/congelados` was the worst**: it used `Number(v)`, and `Number(" ")` is `0` — a stray space would have silently recorded a count of zero instead of failing, which then feeds calculado and the alerts with nobody noticing.

### Historial discrepancy colours: three bands, percentage-based (0.5 absolute → % on 2026-09-10, green band added 2026-10-01)
The `calculado`/`contado` pivot cells on `/congelados` and `/stock` used to flag red past a flat `DISCREPANCIA_TOLERANCIA = 0.5` absolute-unit gap — a 2-unit gap on a count of 500 (0.4%) got flagged exactly the same as a 2-unit gap on a count of 3 (67%). Now `discrepanciaPct(calc, val)` (relative to whichever of `calc`/`val` is nonzero, `val` preferred as the physical ground truth) drives three bands: **≤5% green** (`text-green-700 bg-green-50`), **5–10% orange** (`text-orange-600 bg-orange-50`), **>10% red** (`text-red-600 bg-red-50`). Differences under 0.005 absolute are floored to 0% so float/rounding noise invisible at `formatCantidad`'s 2-decimal display doesn't paint a cell.
**The green band is gated on `hayComparacion`** (`calc !== null && val !== undefined`) — without a count there is no discrepancy to measure, and letting `discrepaPct === 0` fall through would paint the whole table green by default and say nothing. Cells with no count keep plain styling; truly empty cells stay `text-cream-dark`. The hover tooltip now shows on every compared cell, green included, not just on the flagged ones.
Duplicated identically in both page files (same pattern as `valorCalculadoEnFecha`/`esConteoManual`) — a threshold change must be applied in both `congelados/page.tsx` and `stock/page.tsx`.

### `/produccion` day picker (added 2026-09-10)
A native `<input type="date">` sits next to the existing ‹ / Hoy / › day-nav arrows (kept, this is additive) so a specific date can be jumped to directly instead of paging one day at a time. Same `setFecha` + `window.history.replaceState` pattern as `changeDay`/`goToday` — no dedicated handler needed.

### Non-food consumables live in their own ingredient category (added 2026-09-29)
Cleaning and packaging supplies are bought and stocked through the same Ingredientes/Compras machinery as flour, but sit in their own `Categoria` **"Limpieza y Descartables"** (id 12, `tipo="ingrediente"`) rather than "Otros". They would otherwise show up next to Sal and Agua in the recipe ingredient picker and in the stock-count screens, which group by category. Initial seven: Cloro (5 litros / $3.500 → $700 per litro), Bolsa consorcio (10 u / $2.180 → $218 each), Esponja fibra, Rejilla, Mopa algodón, Film, Rollo papel.
- **These are the first ingredients in the system to use `"u"` as a unit** — everything else is kg or litro. `"u"`/`"unidad"` are in `FAMILIAS` (`services/conversiones.py`) but had never been exercised.
- Pack sizes go in `cantidad_compra`, not in the name: "Cloro", not "Cloro 5 lt", or the stock screen reads "Cloro 5 lt — 3,5 litros".
- They have no `proveedor` yet, and they surface in `/stock/alertas` as `sin_registro` until someone counts them for the first time. Both expected.
- Nothing consumes them in a recipe, so `/recomendacion`'s consumption estimate produces nothing useful for them.

### Sidebar / BottomNav order follows the workshop flow (2026-09-29)
`NAV_ITEMS` in `components/Sidebar.tsx` and `components/BottomNav.tsx` are two separate lists that must stay in the same order. Compras Ingredientes comes before Stock Materia Prima (you buy first, then it enters stock) and Mermas before Stock Congelado.

**The two lists DID drift (found 2026-10-15): Competencia was in the Sidebar and
missing from the BottomNav**, so on a phone there was no way to navigate to
`/competencia` at all. Worse, `BottomNav` used `flex justify-around` with no
overflow handling: 12 items at a 64px minimum need 768px and a phone is 390, so
the last six (Produccion onwards) rendered off-screen and were simply
unreachable — nothing scrolled them into view. The row is `flex overflow-x-auto`
now, and **`justify-around` must not come back**: on an overflowing flex row it
also pushes the first item past the left edge, where scrolling can't reach it.
Adding a nav item costs ~64px of a budget that is already over; check it on a
390px viewport.

### Competencia: `receta_id` is a required FK, so a competitor-only product needs a placeholder recipe (2026-09-30)
`PrecioCompetencia.receta_id` is `ForeignKey("recetas.id")` and **not nullable**, and `create_competencia` 404s on an unknown id. There is no free-text product field, so a price for something the bakery does not make yet cannot be stored at all. Worked around by creating **Receta 49 "Pan Bollito"** in Panes with no lines and `precio_venta = None` — deliberately no PVP so `/competencia/comparar` shows the market prices with `pvp: null` and Escandallos shows "—" for multi instead of a fabricated one.
- **This is the same empty-recipe SHAPE as Baston Cinnamon Roll under the PVP section, but not the same case**: that one is empty on purpose (free offcuts), this one is empty only because the product does not exist yet. It is safe *only* while it has no `precio_venta`: give it a price without filling in the lines and the multiplier starts lying. When the product goes into production, load its real lines.
- Cleaner fix if this recurs: make `receta_id` nullable and add a free-text product name, so competitor-only products stop polluting Escandallos. Offered 2026-09-30, not yet requested.
- **Dejó de ser un marcador el 2026-11-19: la 49 ahora se llama "Pan Francés"** y tiene su masa cargada (ver la sección siguiente). Los dos precios de competencia siguen colgando de ella, así que ojo con lo de abajo.

### Pan Francés: la cadena está completa, el rinde es DERIVADO del peso (2026-11-19 / 2026-12-01)
Felipe pasó la fórmula en porcentajes de panadero sobre 1 kg de harina — agua 50%, sal 2,5%, azúcar 1%, levadura 1%, aceite 2% — y pidió llamarlo "Pan Francés". Es el mismo producto que el "Pan Bollito" marcador de la sección anterior, así que se renombró la 49 en vez de crear otra. `scripts/cargar_receta_pan_frances.py`; el rinde se cerró el 01/12 con `scripts/cargar_rinde_pan_frances.py`.
- **Receta 50 "Masa de Pan Francés"**: subreceta, `porciones_por_lote=1`, `unidad_rendimiento="u"`, categoría Panes. Lote = 1.565 g de masa y **$981,33** (la harina es el 82%; el agua $0 porque es de canilla). No lleva Masa Madre, a diferencia de los otros panes — es pan francés, no de masa madre.
- Nace marcada `es_subreceta=True`, que es lo que este archivo ya anota como defecto en Masa Barra Blanca/Integral, Masa de Pan Lomo y Masa de Pizza: sin la marca aparecen en Escandallos como si fueran vendibles.
- **El lote guardado es la fórmula, no el amasado.** Amasar 8 kg de harina son 8 lotes. El costo por pan sale idéntico.
- **Receta 49 "Pan Francés"**: una línea de 1 u de la receta 50 (mismo patrón que Pizza/Pan Lomo/Focaccia), `porciones_por_lote=1.4085`, **costo $696,72/kg y PVP $2.090/kg** a ×3. La cadena se montó el 01/12 con `scripts/cargar_rinde_pan_frances.py` (el rinde) y `scripts/montar_cadena_pan_frances.py` (congelados 51/52 + catálogo 28 "Pan Francés 1 kg").

**SE CUENTA EN KILOS, NO EN BOLLITOS, Y ESO NO ES UNA PREFERENCIA SINO UNA RESTRICCIÓN.** `deducir_congelado_por_catalogo` pasa la cantidad del pedido tal cual a `deducir_congelado_fifo`: **no convierte unidades en ningún punto**. Un catálogo que venda "1 kg" contra un congelado contado en bollitos descuenta 3 bollitos por un pedido de 3 kg — 37× de menos, en silencio. Así que receta, `ProductoCongelado` y `ProductoCatalogo` **comparten unidad obligatoriamente**, y Felipe eligió el kilo porque es como se vende el pan francés (01/12).
- Esto generaliza más allá del Pan Francés: **cualquier producto nuevo que se venda por peso tiene el mismo problema**. El precedente de la Focaccia (peso en el nombre, unidad = la bandeja física) funciona porque allí la unidad vendida SÍ es un objeto discreto; cuando no lo es, hay que contar el stock en la unidad de venta.
- `unidad="kg"` en el congelado 52 es el primer producto que no está en `"u"`. Es seguro: `ProductoCongelado.unidad` solo se estampa como etiqueta en `MovimientoStock.unidad`, no entra en ninguna conversión.
- Los bollitos siguen existiendo en el banco — 52 de 30 g por lote, 27 g cocidos, ~37 por kilo — pero el sistema ya no los cuenta. Quedan anotados en las notas de la receta y en la descripción del catálogo.

**El 10% de pérdida en horno es PROVISIONAL y está en el camino crítico del precio.** Felipe lo dio el 01/12 ("por ahora, ya lo mediremos bien"); nadie pesó una hornada. 10% es típico de un pan grande, pero un bollito de 30 g tiene mucha más corteza por gramo y suele irse a 18-20% — a 20% el costo sería $783,81/kg y el PVP $2.350. Cuando se pese, **`porciones_por_lote`, el PVP y el `cantidad_por_padre` del congelado 52 se mueven JUNTOS**: son el mismo número.

- **Trampa al leer `/competencia`: los dos precios de la 49 son por kilo de MASA** (BRUTO 1.800, Granadino 4.000) y el nuestro es por kilo de **pan horneado**, así que la tabla los muestra lado a lado sin ser la misma base. Además el bollito de La Granadina es más grande — su menú dice "1kg de pan rinde aproximadamente 24 bollitos", unos 42 g contra nuestros 30.
- **Está `disponible=False`, o sea escondido del portal** — Felipe lo pidió el 01/12, "todavía no lo tenemos". Escondido y no borrado: receta, congelado y catálogo quedan montados y se enciende con el toggle el día que lo horneen. Hasta entonces no puede entrar en un pedido, así que su stock tampoco se va a ir a negativo.

### Pan Brioche: DOS terminados colgando de una sola masa (2026-12-07)

`scripts/cargar_receta_pan_brioche.py` creó la **receta 54 "Masa de Pan
Brioche"** (subreceta, `porciones_por_lote=1`, categoría Panes) con las 8
líneas de la tabla que pasó Felipe: lote de **8,32 kg de masa y $35.560,33**.
Unas horas después, con el rinde ya decidido, `crear_cadena_pan_brioche.py`
montó la cadena entera:

| | Receta | Porciones | Masa c/u | Costo/u | PVP | Congelado | Catálogo |
|---|---|---:|---:|---:|---:|---|---|
| Molde | 55 "Pan Brioche Molde" | 9 | 924 g | $3.951,15 | $11.850 | 57 | 32 |
| Burger | 56 "Pan Brioche Burger" | 75 | 111 g | $474,14 | $1.420 | 58 | 33 |

Ambos cuelgan del congelado **56 "Masa de Pan Brioche"** (`nivel="masa"`,
`unidad="u"` = lotes). Los dos nacen **`disponible=False`**, escondidos del
portal: Ema todavía no sabe si se vende. Se encienden con el toggle de
`/admin/catalogo`, igual que el Pan Francés.

**Los dos rindes son ALTERNATIVAS del mismo lote, y eso es justo lo que hacía
falta resolver.** 9 × 924 g y 75 × 111 g son los dos 8,32 kg: de un lote salen
9 moldes **o** 75 burgers **o** una mezcla. El consumo derivado
(`cantidad_producida / cantidad_por_padre`) solo acierta cuando el lote entero
se fue por una rama; un día mixto hay que declararlo. Felipe lo pidió
explícitamente: *"en la producción tenemos que meter consumición de masa, como
para los otros productos, porque para una masa podemos sacar varios moldes y
varias burgers."*

**No hizo falta escribir código para eso.** `admite_consumo_declarado` lo
habilita para cualquier padre de `nivel` `"semi"` o `"masa"`, así que basta con
que el congelado de la masa naciera con `nivel="masa"`: el input aparece solo
en las dos pantallas de producción, rotulado "Masa de Pan Brioche". Este es el
primer producto de la casa que lo necesita **por su forma** y no para redondear
decimales.

**Tres cosas que, mal puestas, rompen en silencio** — las tres verificadas por
el script después de escribir:
1. **`porciones_por_lote` de cada receta == `cantidad_por_padre` de su
   congelado** (9 y 9, 75 y 75). Son dos números en dos tablas que tienen que
   decir lo mismo: el primero divide el COSTO (`costo_por_unidad_congelado`
   usa la receta propia y nunca mira `cantidad_por_padre`), el segundo divide
   el STOCK. Si divergen, nada avisa.
2. **Cada `ProductoCatalogo.receta_id` apunta a la receta de SU terminado**,
   nunca a la de la masa. Apuntando a la masa hay dos descendientes,
   `_unico_terminado_descendiente` devuelve `None` y marcar un pedido como
   entregado da 422 — bloqueando el pedido ENTERO, no solo esa línea.
3. **Cada congelado terminado lleva `producto_padre_id` a la masa.** Es lo que
   hace que `_es_ancestro_congelado` NO descuente la masa otra vez por la línea
   de subreceta, que ya se descuenta por la cadena de padre. Sin el padre, la
   masa se descuenta DOS veces por producción.

**Sin tareas de calendario**, por pedido de Felipe ("no lo pongas por ahora").
La producción se carga como extra, igual que Pizza y Pan Lomo.

**El IVA de los dos nace al 21%** (el `server_default` de la columna) y hay que
repasarlo antes de facturar: un brioche podría ser "factura de panadería" al
10,5%, pero eso se afirma producto a producto desde `/admin/catalogo` y no lo
decide un script.

De paso, al verificar la resolución del catálogo entero salieron tres entradas
que **no resuelven a ningún terminado**: "Masa Croissant" (22), "Masa Hojaldre"
(23) y "Masa Medialunas" (24), que venden la masa cruda y solo tienen un
congelado de `nivel="masa"`. Las tres están `disponible=False` y nunca se
vendieron, así que es latente, no vivo — pero si alguien las enciende, el
primer pedido que las lleve da 422.

#### Por qué se vende por unidad y no por kilo

**Es el producto más caro de la casa por kilo de masa, con diferencia**, y es
el dato que contestaba la pregunta de Ema (*"hay que ver si lo vamos a poder
vender"*):

| Masa | $/kg de masa |
|---|---:|
| Masa Pan Blanco | ≤507 |
| Masa de Pan Francés | 627 |
| Masa de Croissant | 1.644 |
| Masa de Medialuna | 2.063 |
| **Masa de Pan Brioche** | **4.274** |

(El peso de Masa Pan Blanco no cuenta su línea de Masa Madre, así que su
número real es algo más bajo y la distancia aún mayor.) La causa es una sola:
**la manteca es el 67% del costo** — 1,6 kg sobre 4 kg de harina, el 40%, que
es lo normal en un brioche pero no tiene nada que ver con un pan.

De ahí salió que **por unidad se vende y por kilo no**:

| Rinde | u/lote | Costo/u | PVP ×3 |
|---|---:|---:|---:|
| Burger 111 g crudo | 75 | 474,14 | **1.420** |
| Molde 924 g crudo | 9 | 3.951,15 | **11.850** |
| ~~Por kilo horneado (10% pérdida)~~ | 7,49 kg | 4.748,98 | ~~14.250/kg~~ |

El burger cae entre Medialuna (1.110) y Croissant (1.550), que es donde tiene
que estar. En cambio 14.250/kg sería **9× el Pan Blanco 1kg** (1.590) y 6× el
Pan Suizo: por kilo compite contra el pan y pierde, porque no es pan. Esa
opción se descartó y por eso **no hay ningún producto de brioche vendido por
peso** — a diferencia del Pan Francés, cuyo kilo sí era la unidad natural.

Lo que sigue sin medir:
- **La pérdida en horno.** Nadie pesó una hornada. Ya no está en el camino
  crítico del precio, a diferencia del Pan Francés: las dos unidades se pesan
  **crudas** (924 g y 111 g, la masa boleada), así que su costo no depende de
  cuánta agua pierda. Solo haría falta el día que alguien quiera vender por
  kilo.
- **Que los 9 moldes y los 75 burgers sean exactos.** Son los números que dio
  Felipe y cuadran con el lote al gramo (9 × 924 y 75 × 111 dan los 8,32 kg),
  pero nadie ha contado una producción real. Si el rinde se mueve,
  `porciones_por_lote` y `cantidad_por_padre` se mueven **juntos** (ver arriba)
  y el PVP detrás.

La levadura va al **1% sobre harina**, bajo para una masa tan enriquecida (el
croissant va al 2,5%) y clavado al de Masa de Pan Francés. Es lo que decía la
tabla y se cargó así, anotado en `notas` y no corregido.

**Toda la manteca va en la masa**, que es correcto para un brioche amasado. Si
algún día resulta que se lamina, parte sería manteca de empaste y va al bastón
— el fallo que arrastraron Croissant, Medialuna y Hojaldre.

### La Pizza se partió en dos tamaños (2026-12-01)

Las pizzas que van a Salvador Market **desde el 18/11** son de **500 g**, no de
350 (Felipe acotó el corte el 07/12: *"las de antes del 18 eran chicas, y
después son grandes"*; este archivo decía 29/11, que no cuadraba con ningún
pedido). `scripts/crear_pizza_grande.py` dejó las dos como productos separados:

| | Receta | Porciones | Costo/u | PVP | Congelado | Catálogo |
|---|---|---|---|---|---|---|
| Chica | 44 "Pizza Chica 350g" | 20 (344 g) | $335,46 | $1.010 | 20 | 20 |
| Grande | 51 "Pizza Grande 500g" | 13 (529 g) | $516,09 | $1.550 | 53 | 29 "Pizza Grande 30cm 500g" |

**El rinde de 13 no es un redondeo, es el número que produce el precio que dio
Felipe.** El lote son 6.880 g de masa (todo menos el litro de Tomate, que es
salsa por encima y no va en el bollo). 6.880 ÷ 500 = 13,76; con **14** el costo
da $479,23 y ×3 sale **$1.440**, que no es lo que él pasó. Con **13** da
$516,09 y ×3 redondeado sale **$1.550 clavado**. O sea que su cuenta es 13
pizzas de 529 g — los 500 nominales más el recorte. Confirmado antes de
escribir; si alguien "corrige" el 13 a 14, el precio deja de cuadrar con el
costo.

Se renombraron las tres capas a la vez (receta, congelado y catálogo) porque la
"Pizza" que existía ES la chica. Renombrar el catálogo cambia cómo se ven los
pedidos VIEJOS, pero no lo que cobraron: `precio_unitario_snapshot` y `subtotal`
están congelados por línea. Mismo movimiento y mismo motivo que "Focaccia 1kg" →
"Focaccia 1 bandeja 3kg" el 20/10: `/entregas` muestra ÚNICAMENTE el nombre, así
que "Pizza" a secas no le dice al que arma el pedido cuál de las dos es.

**`ProductoCatalogo.descripcion` es texto para el CLIENTE y para nadie más.** Lo
renderiza solo `cliente/page.tsx`; `entregas/page.tsx` muestra únicamente el
nombre, así que nadie del obrador lo lee nunca. La descripción de la Pizza
Grande nació diciendo "Pizza de 30 cm, 500 g de masa. 13 por lote." y Felipe la
señaló el mismo día: el rinde por lote es dato de producción y el resto ya está
en el nombre del producto. Vaciada. **Al escribir una descripción, la pregunta
es "¿esto le sirve a quien compra?"** — si es rendimiento, merma, peso de masa
cruda o cualquier cosa que solo importa adentro, no va. 24 de las 29 entradas
del catálogo no tienen descripción: tenerla es la excepción, no la norma.

**Las dos quedan en categoría "Masas", que está mal y se dejó así a propósito.**
El congelado 20 y el catálogo 20 ya estaban ahí (el portal las agrupa junto a
Masa Croissant); parece un error viejo, pero moverlas cambia de sitio un producto
en el portal del cliente y Felipe no lo pidió. La grande se creó en "Masas"
también: tenerlas las dos en el grupo equivocado es mejor que tenerlas separadas.

### Reclasificar una venta NO ajusta la masa (2026-12-07)

Las 10 pizzas que Salvador Market pidió del 18/11 en adelante se habían cargado
como chicas. `scripts/reclasificar_pizzas_salvador_market.py` las pasó a Pizza
Grande en los tres pedidos del portal (29 y 30 del 21/11, 33 del 25/11): precio
1.010 → 1.550, costo congelado 335,46 → 516,09, **+$5.400** de facturación de
noviembre. Saldos: Pizza Chica −13 → −3, Pizza Grande 0 → −10.

**Lo reutilizable, y es contraintuitivo: cambiarle el producto a una LÍNEA DE
VENTA no mueve ni un gramo de masa.** El consumo de masa lo escribe
`producir_producto` desde el registro de PRODUCCIÓN; la entrega solo descuenta
producto terminado del congelador. O sea que "ajustar la producción acorde"
—que es lo que uno pide cuando descubre esto— **no se consigue editando los
pedidos**: hay que registrar la producción que falta, que es otra operación con
otro riesgo. Aquí además las pizzas nunca se registraron como producidas, así
que nunca descontaron masa y seguir sin descontarla es el estado correcto.

**El −10 de la grande es la respuesta, no un error**: se vendieron 10 pizzas
grandes que nadie registró haber horneado. Y el −13 previo de la chica viene de
lo mismo: desde el 01/11 hay **una sola** producción de pizza terminada (15 u el
16/11) contra **tres lotes de masa** amasados (15, 20 y 27/11). Produccion sin
registrar, el mismo agujero que este archivo ya anota para el pan.

**Por qué no se usó revertir → editar → reaplicar**, que es el camino sancionado
para editar un pedido entregado: revertir un pedido lo revierte ENTERO, y los
pedidos 30 y 33 llevan además Barra Blanca, Pan Lomo, Medialunas, Ensaimadas,
Palmerita y Pan 500g Integral, **los seis con conteo físico del 06/12**. Habría
reactivado lotes que ese conteo ya barrió — el incidente del 13/10. Se tocó **un
solo movimiento por pedido**, con el retag `:rev` + compensación de
`corregir_manteca_laminado_hojaldre.py`.

**Pero aquí los lotes SÍ se tocan, y es la diferencia con aquel caso.** La
decisión lotes-vs-solo-ledger es **por producto y medida, no una regla fija**:
Pizza Chica no tiene ningún conteo manual posterior a las entregas (el último es
del 12/11) y Pizza Grande no se contó nunca, así que ningún conteo absorbió esa
salida y devolverla a sus lotes es exacto. Usar `NOTA_SIN_LOTES` aquí habría
dejado la estantería mintiendo. El script verifica esa condición antes de
escribir y aborta si falla.

El script snapshotea `stock_congelado` entera a `snapshot_pizzas_salvador_market.json`
y hace rollback si algún saldo no coincide con lo predicho. La comprobación
independiente contra el snapshot confirmó que se tocaron **5 lotes y 2
productos**, ninguno más.

### Editar lo que lleva un pedido PENDIENTE, y el remito imprimible (2026-12-05)

Dos cosas que llegaron juntas a `/entregas`: poder corregir cantidades y añadir
productos a un pedido que todavía no salió, y un botón **Remito** que imprime el
papel que viaja con la mercadería.

**La frontera es `estado != "entregado"`, y es lo único que hace esto seguro.**
Mientras un pedido está pendiente no tiene ni un `MovimientoStock` contra él
(verificado en el código: `_aplicar_entrega`/`_aplicar_pedido_portal` solo
corren al cruzar a `entregado`), así que reemplazar sus líneas no toca el
ledger. En cuanto está entregado, la corrección vuelve a ser un script con
snapshot y rollback — ver la sección siguiente, que es el caso que sí mueve
stock. El editor esconde el botón y **el backend lo rechaza aparte**; lo
primero es cortesía, lo segundo es la protección.

- **B2B**: no hizo falta endpoint. `PUT /api/entregas-b2b/{id}` ya aceptaba
  `lineas` desde siempre y nadie lo llamaba desde la pantalla.
  **`LineaEntregaB2BIn.precio_unitario` tiene default 0**, así que el editor
  manda el precio SIEMPRE y explícito: una línea sin precio se guarda a cero y
  esa entrega desaparece de las ventas sin avisar (ya pasó con 160 líneas).
- **Portal**: `PUT /api/entregas-b2b/pedido-portal/{id}/lineas`, nuevo. A
  diferencia de los otros dos endpoints de `pedido-portal/*`, que solo piden
  estar logueado, este va detrás de `entregas_b2b/edit` — editar lo que lleva
  un pedido es la misma acción que editar una entrega B2B. El precio **no**
  viaja desde el navegador: una línea que sobrevive conserva su
  `precio_unitario_snapshot` (el catálogo pudo subir desde que el cliente
  compró) y solo un producto nuevo entra al precio de catálogo.
  `subtotal` y `total` son columnas guardadas y se rehacen a mano; el
  **`recargo_monto` se conserva tal cual, nunca se recalcula** — se evaluó una
  vez contra la distancia entre el día del pedido y el de entrega, y
  re-derivarlo hoy le inventaría al cliente un recargo que no aceptó.
- `GET /api/entregas-b2b/todas` ahora devuelve `producto_id` por línea y
  `cliente_id` por fila. Sin el id, el editor tendría que emparejar por nombre
  contra el catálogo, y los nombres no son clave única.

**El remito: `/entregas/remito/{tipo}/{id}` + `GET /api/entregas-b2b/remito/...`**

- **No lleva precios ni total, y es una decisión** (Felipe, 2026-12-05): el
  cliente lo firma, se queda una copia y la otra vuelve firmada al obrador. El
  papel sirve para controlar lo que llegó; la plata va por otro lado. Hay un
  test que falla si alguien le mete importes. Tampoco lleva dirección, teléfono
  ni CUIT — se preguntó y la respuesta fue "solo el logo, es un remito".
- **Dos páginas A4 enteras**, ORIGINAL y DUPLICADO, no dos mitades de una hoja.
- **El número sale de la lista única de `Comprobante`**, no del id del registro
  — ver "Una sola lista de números" más abajo. Hasta el 2026-12-06 llevaba
  prefijo de canal (`B-0042` / `P-0042`) y se derivaba del id.
- `AppShell` tiene una **tercera rama** para `/entregas/remito`: sin barra
  lateral ni nav inferior (lo que se ve es lo que sale por la impresora) pero
  **sí con `AuthGuard`**, porque pide datos a un endpoint autenticado.
- El papel se imprime **blanco, sin fondo**. La regla de "nada de blanco puro"
  de más arriba es sobre las tarjetas de la app contra el fondo cálido; un
  Blanco harina a sangre en A4 es un baño de tóner que en láser sale moteado, y
  los navegadores ni imprimen fondos por defecto. La marca entra por la tinta.
- El CSS vive en `globals.css` (`.hoja`, `@page`, `.no-print`). `@page { margin: 0 }`
  es necesario: sumado al padding de `.hoja` el contenido se salía de página.
  Y el salto va en `.hoja { break-after: page }` **con `:last-child` exento**, o
  la última hoja genera una tercera página en blanco.

**Por qué no se generó el PDF en el servidor, que es lo que se pidió primero.**
Los `.woff2` de `frontend/public/fonts/` son de tipo **`OTTO` (curvas CFF)**, y
las librerías de PDF de Python (reportlab) y de JS (jsPDF) **no saben incrustar
eso**: habría que convertir los contornos a TrueType, que los deforma. El
navegador las incrusta tal cual porque ya las tiene cargadas. Así que el botón
abre la hoja y lanza `window.print()`, donde el diálogo ofrece impresora **o**
"Guardar como PDF" — las dos salidas que se querían, y la más fiel al manual.
Comprobado generando el PDF: 2 páginas exactas y las tipografías de marca
dentro. Si alguien retoma la idea del PDF de servidor, el problema a resolver
es ese, no la librería.

### La factura: mismo hecho que el remito, con el IVA encima (2026-12-05)

Botón **Factura** en la barra de cada pedido de `/entregas`, al lado de Remito,
**solo visible para admin**. Misma hoja imprimible y mismo flujo (abre
`window.print()`, de ahí sale impresora o PDF), pero con importes, para
mandársela al cliente.

**El número es LITERALMENTE el del remito** (hoy `0042F` contra `0042R`; hasta
el 2026-12-06 era el mismo string, `B-0042`), que es lo que
pidió Felipe. Estaba escrito inline dentro de `get_remito`; ahora
`services/comprobantes.py::numero_comprobante()` es la única definición y la
importan los dos. Ese módulo recoge además `cargar_registro()` y
`productos_de_lineas()`, que los dos papeles necesitan igual. **No conoce
precios y no debe conocerlos**: lo importa el remito, y
`test_remito_no_expone_ningun_importe` solo vale mientras el remito no tenga
ningún camino de código que sepa de dinero. La extracción se hizo primero, con
el payload del remito idéntico y sus 9 tests verdes sin tocarlos.

**Los precios del catálogo son NETOS** (Felipe, 2026-12-05), así que el total de
la factura es MÁS ALTO que el que muestra el resto de la app para el mismo
pedido. No es un descuadre. **El portal le sigue mostrando al cliente precios
sin IVA sin decirlo en ningún lado**; está señalado y nadie pidió cambiarlo.

**La alícuota es por producto, en una COLUMNA**: `ProductoCatalogo.iva_pct`,
NOT NULL con `server_default="21"` (migración `d8f3a61c04b7`). El 21% es la
general; el 10,5% de la ley de IVA (art. 28 inc. g — pan, galletas, facturas de
panadería y/o pastelería, galletitas y bizcochos elaborados **exclusivamente con
harina de trigo** y **sin envasar previamente**) es la excepción que hay que
afirmar producto a producto, desde el selector de `/admin/catalogo`. Nace en 21
a propósito: equivocarse hacia la general es el lado barato.
- **Nunca una heurística sobre el nombre.** `"pan" in nombre` clasificaría "Pan
  de Chocolate" —bollería al 21%— como panificado. Es el mismo error que este
  archivo ya documenta en `admite_consumo_declarado`.
- **Al desplegar, los 29 productos quedan al 21% y la mayoría son pan.** Hay que
  repasarlos antes de mandarle una factura a nadie.
- Es un desplegable y no un campo numérico: un "105" tipeado sería una factura
  al 105%. El backend valida aparte contra `iva.ALICUOTAS_VALIDAS`, porque
  esconder una opción en la pantalla no impide mandarla por la API.

**`services/iva.py` es toda la aritmética, pura y sin ORM** (`tests/test_iva.py`,
13 tests sin base de datos). Tres cosas que no son de estilo:
1. **El IVA se calcula por BUCKET de alícuota, nunca por línea**, y por eso
   `LineaGravada` no tiene campo `iva`. Lo primero que hace un contador con una
   factura es dividir el IVA por el neto; por bucket da exacto siempre, por
   línea deriva varios centavos en un pedido largo. Tener las dos sumas crearía
   dos verdades que difieren, y alguien sumaría la equivocada.
2. **`ROUND_HALF_UP` con `Decimal`, no `round()`**, que es bancario:
   `round(0.125, 2)` da 0,12. Contenido a ese módulo; pasar todo el sistema de
   `sa.Float` a `Numeric` es mucho más trabajo que esta feature.
3. **El recargo express se prorratea por resto mayor** y cada parte entra en el
   bucket de SU línea — art. 10 de la ley de IVA: lo cobrado por financiación
   integra el precio neto gravado. `sum(prorratear(...))` da el recargo exacto,
   con test.

**El ancla, con test propio:** `totales.neto_gravado` da EXACTAMENTE
`PedidoCliente.total` (que ya incluye el recargo) o `total_entrega(entrega)`. La
factura suma IVA encima, no reprecia nada. Por eso el portal usa su `subtotal`
guardado en vez de recalcularlo.

**`fecha_emision` es la fecha de ENTREGA, nunca `date.today()`.** Con "hoy",
reimprimir la misma factura otro día daría un documento distinto con el mismo
número, y es un papel que el cliente ya tiene. Si hiciera falta una fecha de
emisión propia, tiene que ser una columna guardada. No lo "arregles" a `today()`.

**Emisor por variables de entorno**, patrón `EMAIL_PANADERO` (repo público):
`EMISOR_RAZON_SOCIAL`, `EMISOR_CUIT`, `EMISOR_DOMICILIO`, `EMISOR_TELEFONO`,
`EMISOR_CONDICION_IVA`, `EMISOR_INGRESOS_BRUTOS`, `EMISOR_INICIO_ACTIVIDADES`.
**Ningún campo tiene valor por defecto, ni la razón social**: en una factura es
la razón social LEGAL, que puede no ser el nombre comercial, y bajo un logo que
ya dice BROT PANADERÍA un respaldo imprime un dato plausible y probablemente
equivocado — el que nadie revisa. Si faltan las obligatorias, la hoja lo grita
en una banda roja con el nombre de cada variable (no lleva `.no-print`: se
imprime, porque una factura que parece completa sin serlo es peor que una que
avisa). `EMISOR_CONDICION_IVA` está entre las obligatorias por motivo legal:
**solo un Responsable Inscripto discrimina IVA**; si BROT estuviera en
Monotributo, esta factura no correspondería tal como está hecha.

**`ClienteB2B.cuit` y `.condicion_iva`** (nullable, misma migración) son los
datos fiscales del receptor, editables en `/entregas/clientes`. La condición es
un desplegable para que "RI" / "resp. inscripto" / "Responsable Inscripto" no
acaben siendo el mismo estado con tres caras.

**Un pedido sin entregar se emite igual, rotulado PROFORMA** (Felipe): a veces
la factura viaja con la mercadería. **Y NO ES UNA FACTURA FISCAL** — sin CAE de
ARCA, sin punto de venta, y compartiendo una sola serie con los remitos cuando
AFIP las quiere separadas. La hoja lo dice al pie en letra chica. La salida
hacia una factura de verdad es WSFEv1 + columnas sobre la tabla `Comprobante`,
que desde el 2026-12-06 ya existe (ver la sección siguiente).

**La hoja usa el logo SECUNDARIO (sin el pan) y el remito el principal.** No es
inconsistencia: el manual lo autoriza justo para esto (§3.1, "cuando el espacio
de aplicación no se adapte al del logo principal"). Con el principal el
contenido medía 308,88 mm y se iba 12 mm de la página; con el secundario entra
en 297 clavados. Los 50 mm siguen por encima del mínimo de 150 px (§3.4).
Verificado generando el PDF: 1 página y las tipografías de marca incrustadas.
`.remito-root` pasó a llamarse `.hoja-root`, que es lo que es.

**Todo lo que NO es el papel vive en `components/HojaImprimible.tsx`**: la
carga del dato, los estados, la barra `no-print` y el doble
`requestAnimationFrame` (el primero corre antes de que el navegador pinte y el
preview saldría vacío). Cada página aporta solo sus hojas — dos el remito, una
la factura. Es la mitad de navegador de lo que `services/comprobantes.py` hace
en el backend; estuvo copiado literal unas horas y se unificó el mismo día.
`.hoja-root` lleva **`align-items: safe center` y no `center`**: el folio mide
210 mm fijos, así que en un móvil de 390 px el centrado normal deja el borde
izquierdo en −202 px, **fuera de la zona desplazable** — no se llega ni al
logo. Es la misma trampa que el `justify-around` del `BottomNav`.

**`alicuota_de_linea()` (`services/factura.py`) devuelve hoy `producto.iva_pct`
a secas, y existe igual**: es el único punto a tocar el día que la alícuota se
congele en la línea, como ya se congelan el precio, el costo y el recargo. Hace
falta el día que ARCA mueva una tasa o que se reclasifique un producto — sin
snapshot, reimprimir una factura vieja da un documento distinto del que el
cliente tiene en la mano.

### Una sola lista de números para remitos y facturas (2026-12-06)

El número de un papel ya **no se deriva del id de su registro**. Sale de la
tabla `Comprobante`: una fila por número entregado, una sola lista para los
dos canales. `services/comprobantes.py::numero_base()` lo pide y
`numero_comprobante()` le pega la letra del papel.

Antes era `B-0042` / `P-0042`, con la letra delante marcando el CANAL.
Felipe pidió quitarla (*"pronto se hará todo en portal así que nos da igual"*)
y **medido antes de tocar, eso no se podía hacer tal cual**: `EntregaB2B` y
`PedidoCliente` tienen secuencias de id independientes y había **16 ids
presentes en las dos tablas** (26-37 y 41-44, sobre 61 entregas y 34 pedidos).
Sin la letra, la entrega 26 y el pedido 26 habrían dado los dos `0026`, y como
el número es además el nombre del PDF, al descargarlos uno pisaba al otro. La
única forma de quitar la letra es que el número deje de salir del id.

**Ahora la letra marca el PAPEL y va detrás**: `0042R` el remito, `0042F` la
factura del mismo pedido. Felipe la quiso ahí (*"0001F y 0001R así siempre
salen en pareja"*) porque **el número es el nombre del archivo** y así los dos
papeles de un pedido quedan pegados al ordenar la carpeta.

**Un número se gasta al IMPRIMIR, no al vender.** `numero_base` busca la fila
y la crea si no está, así que un pedido que nunca se imprime no gasta número,
y reimprimir —o sacar después la factura— devuelve el mismo. Eso es lo que
hace que los dos papeles coincidan por construcción. Sí: es un GET que
escribe, y es lo que es, reservar el número al emitir.

**No se rellenó nada hacia atrás.** La lista arranca en 0001 con el primer
papel posterior al deploy. No hay backfill de las 95 entregas y pedidos que ya
existían porque todavía no se emitió ninguna factura (no hay número que un
cliente tenga en la mano) y porque una serie que empieza en 0096 por pedidos
que nadie imprimió es ruido. O sea: **los números de los remitos impresos el
05/12 cambian**, y Felipe lo pidió así ("cambia los números").

Tres detalles que no son estilo:
- **`max(numero) + 1` y no una secuencia**, porque la suite corre en SQLite.
  La ventana entre el SELECT y el INSERT la cierra el índice único: el segundo
  rebota con `IntegrityError` y se reintenta dentro de un SAVEPOINT
  (`begin_nested`, para que el rebote no inutilice la transacción). Si la
  carrera no cede en 5 intentos **da 503 en vez de repetir número** — un 503
  se reintenta a mano, dos papeles firmados con el mismo número no se
  arreglan. Hay test de las dos ramas.
- **La fila no tiene FK al registro**, y no es un olvido: apunta a una de DOS
  tablas según `tipo`, que es justo lo que una FK no sabe decir. El efecto es
  el correcto — borrar un pedido deja su número gastado para siempre.
- **El id de un registro borrado se puede reutilizar en SQLite** (reaprovecha
  el rowid más alto), y entonces el registro nuevo heredaría el comprobante
  del viejo. Postgres no recicla los de una secuencia, así que en producción
  no pasa; el test que toca esto crea las dos entregas antes de borrar nada,
  o estaría midiendo el motor y no el código.

**Lo que falta para que esto sea fiscal** es punto de venta, CAE de ARCA y
series separadas por tipo de comprobante (esta lista mezcla remitos con
facturas). Pero la pieza estructural que faltaba era la tabla: el día de
WSFEv1 se le agregan columnas, no se rehace el modelo.

### El cliente carga sus propios datos fiscales (2026-12-06)

La factura necesita razón social, CUIT, condición frente al IVA y domicilio
fiscal, y **BROT no los tiene**: al montarla, las 7 fichas de producción
estaban sin CUIT y sin condición. Pedirlos por WhatsApp y transcribirlos es el
mismo viaje con un paso más donde equivocarse, así que los carga el cliente
desde `/cliente/cuenta` (`PUT /api/auth/cliente/me`) y el obrador se los pide
con el botón **Pedir datos** de `/entregas/clientes`
(`POST /api/clientes-b2b/{id}/pedir-datos-fiscales`).

**`razon_social` ≠ `nombre`, y `domicilio_fiscal` ≠ `direccion`. Son dos
columnas nuevas justamente para que no se pisen.** `nombre` es el apodo con el
que el obrador conoce al cliente ("Creme") y está congelado dentro de los
`referencia_origen` de sus entregas, así que ni se reutiliza ni lo toca el
cliente; `direccion` es a dónde va el pan, y que el cliente escriba ahí su
domicilio legal le cambiaría el reparto al obrador sin que nadie se entere. La
factura imprime `razon_social or nombre` y `domicilio_fiscal or direccion`
(`_legal()` en `services/factura.py`), y cuando cae al apodo **la hoja lo dice
impreso** vía `receptor.es_apodo`, igual que ya avisaba de un CUIT ausente.
**El remito sigue usando `nombre` a propósito** (ver la sección del remito): lo
lee el que reparte.

**Toda la validación vive en `services/datos_fiscales.py` y lanza
`HTTPException` con un `detail` que es un string en castellano, nunca un
`field_validator`.** No es estilo: `apiClienteFetch` junta los `msg` crudos de
Pydantic, que salen en inglés y con "Value error, " pegado delante, y
`apiFetch` ni siquiera parsea la lista — volcaría el JSON entero en un toast.
Los dos sí muestran tal cual un `detail` string. **Este es el patrón para
cualquier campo nuevo que tipee un cliente.** Las dos puertas de escritura (el
portal y `PUT /api/clientes-b2b/{id}`) llaman a la misma `normalizar()`, para
que un CUIT no se pueda guardar bien por una y mal por la otra.

**El 409 de CUIT repetido NO nombra al otro cliente cuando pregunta el
portal.** Con el nombre, cualquier cliente logueado podría ir probando CUIT y
sacar la lista de a quién le vende BROT — el mismo criterio por el que
`/recuperar` responde igual exista o no la cuenta. El obrador sí lo recibe
(`revelar_nombre=True`), porque ya ve la lista entera en la pantalla de al
lado. Hay un test por cada lado; nació filtrando y lo cazó la revisión.

**Los largos se validan a mano (`LARGOS`) aunque la columna ya tenga tope.**
`razon_social` es `String(200)`: pasarse da un `DataError` de Postgres, o sea
un 500 opaco que no dice ni qué campo fue. **SQLite no recorta ni se queja**,
así que sin el chequeo explícito los tests pasan y el fallo aparece recién en
producción.

**`CONDICIONES_RECEPTOR` (`services/iva.py`) es la única lista**, servida por
`GET /api/constantes/condiciones-iva` (sin auth: es una constante de dominio, y
la piden los dos mundos de token) y consumida por el hook
`lib/condiciones-iva.ts`. Mismo caso que `EstadoPedidoBadge`: escrita a mano en
el navegador, la pantalla acabaría ofreciendo una opción que el guardado
rechaza.

**El correo va SÍNCRONO, sin `BackgroundTasks`, y es la excepción correcta.**
Ese patrón existe para que un SMTP caído no se lleve por delante algo que había
que guardar; aquí no se guarda nada, es un envío puro disparado a mano, y el
panadero necesita ver si salió (devuelve `{enviado, email}`, como `/invitar`).
No lleva token de un solo uso: el enlace va a `/cliente/cuenta` y el cliente
entra con su contraseña — por eso el endpoint exige que ya tenga acceso al
portal, o el correo lo dejaría frente a un login que no puede pasar.

**Un campo nuevo en `ClienteB2B` toca siete sitios** y se olvida cualquiera de
ellos sin que nada falle: el modelo, `ClienteB2BCreate`/`Update`/`Out`,
`_cliente_out` y `_me_out` (que se arman campo a campo), el formulario de
`/entregas/clientes` (interface + `EMPTY_FORM` + `startEdit` + los dos
`JSON.stringify`) y la migración.

**Los datos del receptor se leen EN VIVO, no se congelan en el comprobante.**
Decisión de Felipe (2026-12-06) con el coste a la vista: si el cliente corrige
su CUIT después de recibir una factura, reimprimirla da un papel distinto del
que tiene en la mano. Se acepta porque **todavía no se emitió ninguna factura**,
así que hoy no hay nada que proteger. **El disparador para congelarlos es
mandar la primera factura de verdad**, y va junto con el snapshot de
`alicuota_de_linea` y la tabla de comprobantes que pide ARCA.

**El CUIT de BROT no se escribe en el código ni en un test ni en un
docstring** — vive en `EMISOR_CUIT`. Estuvo tres veces en docstrings de
ejemplo y lo cazó la revisión: este repo es público y lo que entra una vez en
git se queda para siempre, que es exactamente lo que ya costó rotar el rol de
Neon el 2026-10-16. Los CUIT de los ejemplos y de los tests son sintéticos con
el verificador calculado (`20-12345678-6`, `30-00000009-0`).

### Editar las líneas de un pedido del portal ya entregado (2026-12-01)

**No hay endpoint para esto.** Un `PedidoCliente` solo admite cambiar estado y
borrarse entero; `PedidoClienteUpdate` existe en `schemas.py` pero **no lo
importa nadie, es código muerto**. Así que corregir una cantidad mal tipeada en
un pedido ya entregado es un script, y tiene una trampa de orden: editar la
línea a secas deja el descuento viejo en el ledger **para siempre**, porque la
reversión trabaja desde los movimientos, no desde las líneas. Si se borra la
línea primero, ya no hay forma de devolver su stock.

El camino sancionado es el que usa `update_entrega` para las B2B: **revertir →
editar → reaplicar**, pasando por `aplicar_cambio_estado_portal` en las dos
direcciones (a un estado intermedio como `listo` y de vuelta a `entregado`).
`_aplicar_pedido_portal` lee `pedido.lineas` en el momento de correr, así que el
reapply usa las cantidades nuevas. Hay que recalcular a mano `linea.subtotal` y
`pedido.total` — son columnas guardadas y nada las recomputa — y `total`
**incluye el recargo express**, así que es `suma(subtotales) + recargo_monto`.
`costo_unitario_snapshot` se conserva y está bien que así sea: es costo por
unidad, no depende de la cantidad.

**El riesgo no está en la línea que se corrige, está en todas las demás.**
Revertir un pedido lo revierte ENTERO. Antes de tocar nada hay que comprobar,
para CADA producto del pedido, que no tenga un conteo físico posterior a su
`fecha_entrega`: si lo tiene, `_restaurar_lotes` reactiva un lote que el conteo
ya había barrido y la estantería se mueve sola — la familia del incidente del
13/10. Y que todas las líneas resuelvan a un terminado, o el reapply corta con
un 422 a mitad de camino. Ojo al escribir ese chequeo: **Ensaimadas y Sacramento
no resuelven por `receta_id` directo** sino por `_unico_terminado_descendiente`,
así que un chequeo ingenuo los reporta como rotos cuando están bien.

**Verificar por saldo no alcanza, pero es la verificación correcta igual.**
`scripts/corregir_bandas_olula.py` (14 y 18/11, Bandas de Olula: 19 → 7 y 7 → 0)
snapshotea la tabla `stock_congelado` entera y exige, dentro de la transacción,
que el producto corregido se mueva lo predicho y que ningún otro se mueva —
rollback si no. Pasó, y la comprobación independiente contra el snapshot
confirmó que **de toda la base solo cambió un producto**. Pero se tocaron 12
lotes: los lotes negativos sintéticos previos volvieron a 0 y se crearon otros
equivalentes, y en Cinnamon Roll y Sacramento el faltante **se movió de un lote
negativo a un lote de producción real** fechado el mismo día de la entrega, que
el primer pase no podía ver porque se cargó después. Saldo idéntico, lotes
distintos: es el "only the lot picture changes, the total stays correct" que
este archivo ya anota para las entregas re-fechadas. Si hace falta que los lotes
tampoco se muevan, el saldo no lo detecta.

### Pan de Molde 1kg, blanco e integral (2026-12-01)

Mismo pan, distinto formato: `scripts/crear_pan_de_molde.py` creó dos cadenas
completas que cuelgan de las masas que ya existían.

| | Receta | Masa | Costo/u | PVP | Congelado | Catálogo |
|---|---|---|---|---|---|---|
| Blanco | 52 | Masa Pan Blanco (25) | $524,75 | $1.590 | 54 | 30 |
| Integral | 53 | Masa Pan Negro (26) | $844,75 | $2.550 | 55 | 31 |

**Son dos productos y no uno** porque "la masa de pan blanco o negro" son dos
masas con costos distintos, y sus panes de 1 kg valen $1.590 y $2.550: un único
"Pan de Molde 1kg" habría tenido que elegir uno de los dos precios.

**El costo sale idéntico al del pan redondo y eso es correcto**, no un error de
copia: cada receta es 1 u de su masa repartida en 20 porciones, exactamente
igual que "Pan Blanco 1kg" (4) y "Pan Integral 1kg" (6). Es el mismo kilo de la
misma masa; solo cambia el molde.

El patrón de **varios terminados colgando de una misma masa** ya existía — Masa
Pan Blanco alimenta al de 1 kg y al de 500 g, cada uno con su
`cantidad_por_padre` — así que el molde es un tercer hermano, no una estructura
nueva. `deducir_congelado_por_catalogo` resuelve por `receta_id`, y cada
terminado tiene el suyo, así que la rama no lo confunde.

### Las notas de competencia eran INVISIBLES, y ahora son notas al pie numeradas (2026-10-21)
`PrecioCompetencia.notas` se podía escribir al cargar un precio y `/competencia` **no lo mostraba en ningún sitio**. O sea que todas las salvedades de comparabilidad —que son la mitad del valor de esa tabla— vivían en un campo que nadie leía: que el Pan Bollito se vende por kilo de masa y no por unidad, que el medio kilo de BRUTO es mostrador mientras el resto es mayorista, que el "integral" de LE MAISON es pan de salvado. Dos números en la misma fila parecían equivalentes sin serlo, y la conclusión que saca uno de eso es "puedo triplicar el precio".

Ahora cada precio con nota lleva un número en superíndice y la explicación va al pie en letra pequeña (`numerarNotas()` + `LeyendaNotas` en `competencia/page.tsx`). Tres decisiones que no son obvias:
- **Se numera por TEXTO de la nota, no por celda.** Un mismo aviso se repite en varias celdas (los cinco mayoristas de BRUTO comparten nota), así que numerar por celda daba 13 llamadas para 6 avisos. **Corolario al escribir una nota: si el aviso es el mismo, el texto tiene que ser IDÉNTICO**, o se duplica en la leyenda. El primer intento puso un preámbulo largo común con una cola distinta por producto y salieron 10 notas de las que 5 eran casi iguales.
- **La leyenda va FUERA del `overflow-x-auto` de la tabla.** Dentro heredaba el ancho de la tabla y en un móvil había que desplazarse a la derecha para leer la nota al pie.
- Primero fue un asterisco con `title`; obligaba a pasar el ratón por 13 celdas, y en un móvil no hay ratón.

### Competidores: quién está cargado y qué es comparable

Seis competidores en `PrecioCompetencia`. El detalle de cada precio vive en la tabla de
`/competencia`; acá va solo lo que hace falta para no cargar mal el próximo.

**Lo que dice hoy la comparación** (mayoristas salvo donde se indica): BROT es **el más
caro en bollería** y **el más barato en pan**, consistentemente. La medialuna a 1.110 es
la más cara de seis (Belén 500, Le Boulanger 583, Granadino 625, La Granadina 792, BRUTO
1.000) y es el segundo volumen de la casa. En pan, los demás están entre un 46% y un
183% por encima. De fondo: **los competidores cobran según el producto y BROT aplica
×3,0 a todo** — el precio de BRUTO implica 6,0× en el pan blanco y 3,7× en el croissant.

**Antes de cargar un precio, verificar la base.** Es el error que más veces se repitió:
- **Mostrador vs mayorista.** El mayorista de BRUTO está un 24% por debajo de su
  mostrador; comparar su mostrador contra nuestro PVP B2B hacía parecer a BROT a un
  tercio de precio. De La Granadina ("Venta Mayorista / Minorista") y de LE MAISON **no
  sabemos cuál es** — va en la nota al pie.
- **El mismo nombre no es el mismo producto.** El "integral" de LE MAISON es pan de
  salvado (750/kg contra 2.400 de nuestra harina integral, y el salvado salió de
  nuestras recetas el 2026-10-15 a propósito). El pan de chocolate y el cinnamon roll de
  Le Boulanger son tamaño medialuna. El croissant de 8.000 del menú viejo de La Granadina
  era una bandeja de 2 rellenos de jamón y queso.
- **Masa madre.** La nuestra sí lo es (Pan Blanco/Integral → Masa Pan Blanco/Negro →
  subreceta Masa Madre). De Belén, Le Boulanger y La Granadina no está confirmado.
- **Unidad.** Varios cotizan por docena (de ahí el 583,33) y el pan suele ir por kilo,
  por eso el pan solo se carga contra los de 1 kg: partir a la mitad es un número
  derivado, y además nuestro medio kilo lleva el 55,6% de la masa del kilo pero se vende
  a mitad exacta.
- **Le Boulanger incluye el reparto en el precio**, trabaja domingos y feriados y pide
  24 h de antelación. Un precio con envío no compara igual.

**"Granadino" y "La Granadina" son dos negocios distintos** (confirmado 2026-09-30). El
parecido es casualidad: no fusionarlos.

**Un precio nuevo del mismo competidor y receta PISA al viejo sin avisar.**
`comparar_competencia` devuelve todas las filas y `competencia/page.tsx` las mete en un
`new Map()` por nombre de competidor, así que de dos filas solo se ve una. No hay vista
histórica: el precio viejo queda en git, no en la tabla.

Los scripts de carga (`scripts/cargar_competencia_*.py`) son dry-run por defecto y
validan que cada `receta_id` escrito a mano corresponda al nombre esperado antes de
escribir nada. Seguir ese patrón.

---

## API

Todo cuelga de `/api/`. **No hay una lista de rutas en este archivo a propósito**: hubo
una, documentaba ~50 de las 159 reales y seis de ellas no existían. La fuente son los 25
routers de `backend/app/routers/`, cada uno con su `prefix=` explícito:

```bash
grep -rhoE 'prefix="[^"]*"' backend/app/routers/            # todos los prefijos
grep -rnE '@router\.(get|post|put|delete)' backend/app/routers/pedidos.py   # uno
```

Auth: `POST /api/auth/login` (PIN de empleado), `POST /api/auth/cliente/login` (email +
contraseña). Casi todo lo demás pide token de empleado y pasa por
`require_permission(module, action)`.

---

## Deploy

**Production URLs:**
- Frontend: https://brot-bruteam.vercel.app
- Backend: https://brot-api.onrender.com

**Database:** Neon PostgreSQL (project: `BROT`, region: `aws-eu-central-1`)
- **La cadena de conexión NO va en este archivo.** Este repo es público en
  GitHub, y la contraseña estuvo escrita acá en texto plano desde el commit
  `a25c39c` hasta el 2026-10-16, cuando hubo que rotar el rol `neondb_owner`
  de urgencia. Git conserva el historial para siempre, así que publicar una
  credencial una vez es publicarla definitivamente: lo único que cerró el
  agujero fue cambiarla, no borrarla de acá.
- Vive en **`DATABASE_URL`**: en el panel de Render para producción, y en
  `.env.local` (cubierto por el comodín `.env*` del `.gitignore`) para trabajar
  en local. Ningún script debería llevarla escrita; que la lea del entorno.

**Deploy Checklist:**
1. `git push` — triggers Vercel auto-deploy for frontend
2. Render auto-deploys backend on push to `main`
3. Wait ~2-3 min, then verify: `curl -s -o /dev/null -w "%{http_code}" https://brot-api.onrender.com/api/auth/users` (expect 200)

**IMPORTANT:** Always `git push` immediately after committing any change. Felipe only tests on production — if you don't push, he can't see the change. Never wait for him to ask you to push.

**Environment variables (already configured):**
- Render: `DATABASE_URL` (Neon URL), `SECRET_KEY`, `CORS_ORIGINS` (https://brot-bruteam.vercel.app)
- Vercel: `NEXT_PUBLIC_API_URL` = `https://brot-api.onrender.com`

**Render config:** Root directory `backend`, build `pip install -r requirements.txt`, start `bash start.sh`

Render start command runs `alembic upgrade head` + uvicorn — migrations auto-apply on every deploy.

---

## Local Development

Two options for local dev:
1. **Connect to Neon (recommended)** — same data as production. La cadena sale
   de `.env.local`, nunca escrita en el comando ni en este archivo:
   ```bash
   set -a && . ../.env.local && set +a
   uvicorn app.main:app --reload --port 8003
   ```
2. **Use local SQLite** — no env var needed, isolated dev database (data lost on restart if in-memory)

```bash
# Backend
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
set -a && . ../.env.local && set +a   # carga DATABASE_URL; omitir para usar SQLite
uvicorn app.main:app --reload --port 8003

# Frontend
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8003 npm run dev -- -p 3003
```

- Backend port: 8003
- Frontend port: 3003
- Employee token key: `brot_token`
- Customer token key: `brot_customer_token`

