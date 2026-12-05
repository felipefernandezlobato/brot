"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { useToast } from "@/components/Toast";
import { PermissionGate } from "@/components/PermissionGate";
import { useEsAdmin } from "@/lib/permissions";
import { formatARS, formatDate, limpiarCantidad, parseCantidad } from "@/lib/format";

interface ClienteB2B {
  id: number;
  nombre: string;
}

interface EntregaB2B {
  id: number;
  cliente_b2b_id: number;
  fecha_entrega: string;
  estado: string;
  notas: string | null;
  created_at: string;
  lineas: { id: number; entrega_id: number; producto_id: number; cantidad: number; precio_unitario: number }[];
}

interface ProductoCatalogo {
  id: number;
  nombre: string;
  receta_id: number | null;
  precio: number | null;
}

interface EntregaUnificada {
  id: number;
  tipo: "b2b" | "portal";
  cliente_id: number;
  cliente_nombre: string;
  fecha_entrega: string;
  estado: string;
  notas: string | null;
  total: number;
  lineas: {
    producto_id: number;
    producto_nombre: string;
    cantidad: number;
    precio_unitario: number;
  }[];
}


// Una linea mientras se edita. Las cantidades viajan como texto hasta el
// submit: el usuario escribe "1," o "0." a mitad de tipear, y guardar eso con
// parseFloat da NaN -> null -> 422 de Pydantic sin decir en que producto.
// `parseCantidad` (lib/format) es el unico sitio donde un numero tecleado se
// interpreta.
interface LineaEditable {
  producto_id: number;
  cantidad: string;
  precio: string;
}

// Un pedido solo se puede editar mientras no haya salido. Una vez entregado
// tiene movimientos de stock contra el, y rehacerlos es el incidente del
// 13/10/2026 que CLAUDE.md documenta (reaplicar un registro anterior a un
// conteo infla la estanteria sin vuelta atras). El backend tambien lo rechaza
// para el portal; esconder el boton es la mitad amable, no la proteccion.
const sePuedeEditar = (e: EntregaUnificada) => e.estado !== "entregado";

type Tab = "calendario" | "entregas" | "historial";
const TABS: { key: Tab; label: string }[] = [
  { key: "calendario", label: "Calendario" },
  { key: "entregas", label: "Entregas" },
  { key: "historial", label: "Historial" },
];

const MONTH_NAMES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];
const DAY_LABELS = ["L", "M", "X", "J", "V", "S", "D"];

const ESTADOS_PEDIDO = ["pendiente", "confirmado", "en_preparacion", "listo", "entregado"];
const ESTADOS_B2B = ["pendiente", "entregado"];

function toLocalISO(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

// Shared by TabCalendario and TabEntregas, which render the same card footer.
function useAccionesEntrega(onReload: () => void) {
  const { toast } = useToast();
  const [saving, setSaving] = useState(false);

  // Returns whether it worked, so a caller holding edit state can keep the
  // editor (and what the user typed) open on failure instead of discarding it.
  const correr = async (fn: () => Promise<unknown>, ok: string, fallback: string): Promise<boolean> => {
    setSaving(true);
    try {
      await fn();
      toast(ok);
      onReload();
      return true;
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : fallback, "error");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const rutaBase = (e: EntregaUnificada) =>
    e.tipo === "b2b" ? `/api/entregas-b2b/${e.id}` : `/api/entregas-b2b/pedido-portal/${e.id}`;

  const updateEstado = (e: EntregaUnificada, nuevoEstado: string) =>
    correr(
      () => apiFetch(`${rutaBase(e)}/estado`, {
        method: "PUT",
        body: JSON.stringify({ estado: nuevoEstado }),
      }),
      "Estado actualizado",
      "Error al actualizar estado",
    );

  const deleteEntrega = (e: EntregaUnificada) =>
    correr(
      () => apiFetch(rutaBase(e), { method: "DELETE" }),
      "Entrega eliminada",
      "Error al eliminar",
    );

  // Hardcoded b2b, unlike the two above: portal orders have no date-edit
  // endpoint, which is why PieEntrega only renders the editor for b2b.
  // The backend reverts the stock at the old date and re-deducts at the new
  // one, so the movements follow the entrega; the re-deduction is date-bound
  // and can land on different lots, or go negative when the goods weren't in
  // stock yet -- wanted, it surfaces a production nobody logged.
  const updateFecha = (e: EntregaUnificada, fecha: string) =>
    correr(
      () => apiFetch(`/api/entregas-b2b/${e.id}`, {
        method: "PUT",
        body: JSON.stringify({ fecha_entrega: fecha }),
      }),
      // Only a delivered entrega has movements to recalculate -- the backend
      // skips the revert/re-apply entirely when it isn't `entregado`.
      e.estado === "entregado" ? "Fecha actualizada — stock recalculado" : "Fecha actualizada",
      "Error al cambiar la fecha",
    );

  // Reemplaza las lineas de un pedido PENDIENTE. Los dos canales van por
  // endpoints distintos y mandan cosas distintas a proposito:
  //
  //  - b2b:    el precio viaja en cada linea y es OBLIGATORIO mandarlo.
  //            `LineaEntregaB2BIn.precio_unitario` tiene default 0, asi que
  //            una linea sin precio se guarda a cero y esa entrega sale de
  //            las ventas sin avisar. Ya paso: 160 lineas facturadas a 0.
  //  - portal: el precio NO se manda. El backend conserva el snapshot con el
  //            que el cliente compro, y solo cae al precio de catalogo para
  //            un producto que antes no estaba en el pedido.
  const guardarLineas = (e: EntregaUnificada, lineas: LineaEditable[]) => {
    const ruta = e.tipo === "b2b"
      ? `/api/entregas-b2b/${e.id}`
      : `/api/entregas-b2b/pedido-portal/${e.id}/lineas`;
    const body = e.tipo === "b2b"
      ? {
          lineas: lineas.map((l) => ({
            producto_id: l.producto_id,
            cantidad: parseCantidad(l.cantidad),
            precio_unitario: parseCantidad(l.precio) ?? 0,
          })),
        }
      : {
          lineas: lineas.map((l) => ({
            producto_id: l.producto_id,
            cantidad: parseCantidad(l.cantidad),
          })),
        };
    return correr(
      () => apiFetch(ruta, { method: "PUT", body: JSON.stringify(body) }),
      "Pedido actualizado",
      "Error al guardar los productos",
    );
  };

  return { saving, updateEstado, deleteEntrega, updateFecha, guardarLineas };
}

function PieEntrega({
  e,
  saving,
  onEstado,
  onFecha,
  onDelete,
}: {
  e: EntregaUnificada;
  saving: boolean;
  onEstado: (e: EntregaUnificada, estado: string) => void;
  onFecha: (e: EntregaUnificada, fecha: string) => Promise<boolean>;
  onDelete: (e: EntregaUnificada) => void;
}) {
  const estados = e.tipo === "portal" ? ESTADOS_PEDIDO : ESTADOS_B2B;
  const esAdmin = useEsAdmin();
  const [editandoFecha, setEditandoFecha] = useState(false);
  const [fechaDraft, setFechaDraft] = useState("");
  // Local, not the hook's shared `saving`: this one has to be per-card so one
  // card's in-flight save doesn't disable another's editor.
  const [guardando, setGuardando] = useState(false);

  const iniciarEdicion = () => {
    setFechaDraft(e.fecha_entrega);
    setEditandoFecha(true);
  };
  const cancelarEdicion = () => setEditandoFecha(false);
  const guardarFecha = async () => {
    // A same-date save would still trigger a full revert/re-apply on the
    // backend (it keys on the field being present, not on the value changing)
    // and could redraw different lots, so treat it as a cancel.
    if (!fechaDraft || fechaDraft === e.fecha_entrega) {
      setEditandoFecha(false);
      return;
    }
    if (guardando) return;
    setGuardando(true);
    const ok = await onFecha(e, fechaDraft);
    setGuardando(false);
    // Stay open on failure so the typed date isn't lost.
    if (ok) setEditandoFecha(false);
  };

  return (
    <div className="px-4 py-3 border-t border-cream-dark flex items-center justify-between gap-3 flex-wrap">
      <div className="flex items-center gap-3 flex-wrap">
        <label className="text-xs text-warm-gray">Estado:</label>
        <select
          value={e.estado}
          disabled={saving}
          onChange={(ev) => onEstado(e, ev.target.value)}
          className="px-2 py-1.5 border border-cream-dark rounded-lg text-sm bg-card focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[36px]"
        >
          {estados.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>

        {e.tipo === "b2b" && (
          <div
            className="group flex items-center gap-2"
            onBlur={(ev) => {
              // Blur cancels, never saves -- a stray click outside must not
              // rewrite the ledger. Only ✓ (or Enter) commits.
              // Except mid-save: disabling the ✓ button steals focus and fires
              // a blur with a null relatedTarget, which would close the editor
              // and throw away the draft we deliberately keep on failure.
              if (guardando) return;
              if (!ev.currentTarget.contains(ev.relatedTarget as Node)) {
                cancelarEdicion();
              }
            }}
          >
            <label className="text-xs text-warm-gray">Fecha:</label>
            {editandoFecha ? (
              <>
                <input
                  type="date"
                  value={fechaDraft}
                  onChange={(ev) => setFechaDraft(ev.target.value)}
                  onKeyDown={(ev) => {
                    if (ev.key === "Enter") guardarFecha();
                    if (ev.key === "Escape") cancelarEdicion();
                  }}
                  autoFocus
                  disabled={guardando}
                  className="border border-cream-dark rounded-lg px-2 py-1 text-sm bg-card focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[36px]"
                />
                <button
                  type="button"
                  onClick={guardarFecha}
                  disabled={guardando}
                  className="text-green-600 hover:text-green-700 px-1 disabled:opacity-50"
                  title="Guardar"
                >
                  ✓
                </button>
                <button
                  type="button"
                  onClick={cancelarEdicion}
                  className="text-warm-gray hover:text-red-500 px-1"
                  title="Cancelar"
                >
                  ✕
                </button>
              </>
            ) : (
              <>
                <span className="text-sm text-text">{formatDate(e.fecha_entrega)}</span>
                <PermissionGate module="entregas_b2b" action="edit">
                  <button
                    type="button"
                    onClick={iniciarEdicion}
                    className="opacity-0 group-hover:opacity-100 focus:opacity-100 text-warm-gray hover:text-brot transition-opacity"
                    title="Editar fecha de entrega"
                  >
                    ✎
                  </button>
                </PermissionGate>
              </>
            )}
          </div>
        )}
      </div>
      <div className="flex items-center gap-1">
        {/* Pestana nueva y no navegacion: el papel se imprime y se vuelve a
            lo que estabas haciendo, sin perder la tarjeta abierta ni el dia
            seleccionado del calendario. */}
        <a
          href={`/entregas/remito/${e.tipo}/${e.id}`}
          target="_blank"
          rel="noopener noreferrer"
          className="px-3 py-1.5 text-brot text-xs font-medium hover:bg-brot/10 rounded-lg transition-colors min-h-[36px] flex items-center"
        >
          Remito
        </a>
        {/* Solo admin: la factura lleva importes y es lo que se le manda al
            cliente. El backend va con `require_admin`, asi que esconderlo
            aqui es cortesia -- evita ofrecer un boton que daria 403. */}
        {esAdmin && (
          <a
            href={`/entregas/factura/${e.tipo}/${e.id}`}
            target="_blank"
            rel="noopener noreferrer"
            className="px-3 py-1.5 text-brot text-xs font-medium hover:bg-brot/10 rounded-lg transition-colors min-h-[36px] flex items-center"
          >
            Factura
          </a>
        )}
        <button
          onClick={() => onDelete(e)}
          disabled={saving}
          className="px-3 py-1.5 text-red-600 text-xs hover:bg-red-50 rounded-lg transition-colors min-h-[36px]"
        >
          Eliminar
        </button>
      </div>
    </div>
  );
}

// Cuerpo de una tarjeta desplegada: la lista de productos (en lectura o en
// edicion) y la barra de acciones. Lo comparten TabCalendario y TabEntregas,
// que antes tenian la misma tabla copiada en los dos sitios.
function DetalleEntrega({
  e,
  productos,
  saving,
  onEstado,
  onFecha,
  onDelete,
  onGuardarLineas,
}: {
  e: EntregaUnificada;
  productos: ProductoCatalogo[];
  saving: boolean;
  onEstado: (e: EntregaUnificada, estado: string) => void;
  onFecha: (e: EntregaUnificada, fecha: string) => Promise<boolean>;
  onDelete: (e: EntregaUnificada) => void;
  onGuardarLineas: (e: EntregaUnificada, lineas: LineaEditable[]) => Promise<boolean>;
}) {
  const { toast } = useToast();
  const [editando, setEditando] = useState(false);
  const [borrador, setBorrador] = useState<LineaEditable[]>([]);
  const [guardando, setGuardando] = useState(false);

  const editable = sePuedeEditar(e);
  const prodMap = useMemo(() => new Map(productos.map((p) => [p.id, p])), [productos]);
  const nombreDe = (id: number) => prodMap.get(id)?.nombre ?? `#${id}`;

  const abrirEditor = () => {
    setBorrador(e.lineas.map((l) => ({
      producto_id: l.producto_id,
      cantidad: String(l.cantidad),
      precio: l.precio_unitario ? String(l.precio_unitario) : "",
    })));
    setEditando(true);
  };

  const cambiar = (idx: number, campo: keyof LineaEditable, valor: string | number) =>
    setBorrador((prev) => prev.map((l, i) => (i === idx ? { ...l, [campo]: valor } : l)));

  // Elegir producto arrastra su PVP del catalogo, igual que en el formulario
  // de Nueva Entrega y por el mismo motivo: una linea b2b sin precio se
  // guarda a 0 y desaparece de las ventas.
  const elegirProducto = (idx: number, productoId: number) => {
    const p = prodMap.get(productoId);
    setBorrador((prev) => prev.map((l, i) => (i === idx
      ? { ...l, producto_id: productoId, precio: p?.precio ? String(p.precio) : l.precio }
      : l)));
  };

  const quitar = (idx: number) => setBorrador((prev) => prev.filter((_, i) => i !== idx));

  const agregar = () => {
    const libre = productos.find((p) => !borrador.some((l) => l.producto_id === p.id));
    if (!libre) {
      toast("Ya están todos los productos del catálogo", "error");
      return;
    }
    setBorrador((prev) => [...prev, {
      producto_id: libre.id,
      cantidad: "",
      precio: libre.precio ? String(libre.precio) : "",
    }]);
  };

  const guardar = async () => {
    if (guardando) return;
    if (borrador.length === 0) {
      toast("El pedido tiene que llevar al menos un producto", "error");
      return;
    }
    // Nombrar al culpable: con diez lineas en pantalla, "cantidad invalida" a
    // secas obliga a buscarla a ojo.
    const malas = borrador.filter((l) => {
      const n = parseCantidad(l.cantidad);
      return n === null || n <= 0;
    });
    if (malas.length > 0) {
      toast(`Cantidad vacía o inválida en: ${malas.map((l) => nombreDe(l.producto_id)).join(", ")}`, "error");
      return;
    }
    const duplicados = borrador.length !== new Set(borrador.map((l) => l.producto_id)).size;
    if (duplicados) {
      toast("Hay un producto repetido en el pedido", "error");
      return;
    }
    setGuardando(true);
    const ok = await onGuardarLineas(e, borrador);
    setGuardando(false);
    // Si fallo, el editor queda abierto con lo tecleado dentro.
    if (ok) setEditando(false);
  };

  if (editando) {
    return (
      <div className="border-t border-cream-dark">
        <div className="p-4 space-y-2">
          {/* En un telefono (390px) los cuatro controles en una fila dejaban
              el nombre del producto en "Medi...", que no sirve para elegir
              nada. Con `flex-wrap` + `w-full` el select se lleva la primera
              linea entero y cantidad/precio/quitar bajan a la segunda; a
              partir de `sm` vuelven todos a la misma fila. */}
          {borrador.map((l, idx) => (
            <div
              key={idx}
              className="flex flex-wrap gap-2 items-center pb-2 border-b border-cream-dark/50 sm:pb-0 sm:border-0 sm:flex-nowrap"
            >
              <select
                value={l.producto_id}
                onChange={(ev) => elegirProducto(idx, parseInt(ev.target.value))}
                disabled={guardando}
                className="w-full sm:w-auto sm:flex-1 min-w-0 px-3 py-2.5 border border-cream-dark rounded-lg text-sm bg-card focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px]"
              >
                {productos.map((p) => (
                  <option
                    key={p.id}
                    value={p.id}
                    disabled={p.id !== l.producto_id && borrador.some((o) => o.producto_id === p.id)}
                  >
                    {p.nombre}
                  </option>
                ))}
              </select>
              <input
                type="text"
                inputMode="decimal"
                placeholder="Cant."
                value={l.cantidad}
                onChange={(ev) => cambiar(idx, "cantidad", limpiarCantidad(ev.target.value))}
                disabled={guardando}
                className="flex-1 min-w-0 sm:flex-none sm:w-20 px-3 py-2.5 border border-cream-dark rounded-lg text-sm text-right focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px] tabular-nums"
              />
              {/* El precio solo se toca en las entregas del obrador. En un
                  pedido del portal el importe es el que el cliente acepto al
                  comprar, y el backend lo conserva. */}
              {e.tipo === "b2b" && (
                <input
                  type="text"
                  inputMode="decimal"
                  placeholder="Precio"
                  value={l.precio}
                  onChange={(ev) => cambiar(idx, "precio", limpiarCantidad(ev.target.value))}
                  disabled={guardando}
                  title="Precio unitario. Se rellena solo con el PVP del catálogo."
                  className={`flex-1 min-w-0 sm:flex-none sm:w-24 px-3 py-2.5 border rounded-lg text-sm text-right focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px] tabular-nums ${
                    (parseCantidad(l.precio) ?? 0) <= 0 ? "border-amber-400 bg-amber-50" : "border-cream-dark"
                  }`}
                />
              )}
              <button
                type="button"
                onClick={() => quitar(idx)}
                disabled={guardando}
                className="p-2 text-warm-gray hover:text-red-500 transition-colors disabled:opacity-30 min-h-[44px] min-w-[44px] flex items-center justify-center"
                title="Quitar producto"
              >
                x
              </button>
            </div>
          ))}
          <button
            type="button"
            onClick={agregar}
            disabled={guardando}
            className="text-sm text-brot hover:text-brot-dark transition-colors disabled:opacity-50"
          >
            + Agregar producto
          </button>
        </div>
        <div className="px-4 py-3 border-t border-cream-dark flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={() => setEditando(false)}
            disabled={guardando}
            className="px-3 py-1.5 text-warm-gray text-xs hover:text-text rounded-lg transition-colors min-h-[36px]"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={guardar}
            disabled={guardando}
            className="px-4 py-1.5 bg-brot text-white text-xs font-medium rounded-lg hover:bg-brot-dark transition-colors disabled:opacity-50 min-h-[36px]"
          >
            {guardando ? "Guardando..." : "Guardar productos"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="border-t border-cream-dark">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-cream/30">
            <th className="text-left px-4 py-2 font-medium text-warm-gray">Producto</th>
            <th className="text-right px-4 py-2 font-medium text-warm-gray">Cantidad</th>
          </tr>
        </thead>
        <tbody>
          {e.lineas.map((l, idx) => (
            <tr key={idx} className={idx < e.lineas.length - 1 ? "border-b border-cream-dark" : ""}>
              <td className="px-4 py-2 text-text">{l.producto_nombre}</td>
              <td className="px-4 py-2 text-right font-medium text-text tabular-nums">{l.cantidad}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {editable && (
        <PermissionGate module="entregas_b2b" action="edit">
          <div className="px-4 pt-2">
            <button
              type="button"
              onClick={abrirEditor}
              className="text-sm text-brot hover:text-brot-dark transition-colors"
            >
              Editar productos
            </button>
          </div>
        </PermissionGate>
      )}

      <PieEntrega
        e={e}
        saving={saving}
        onEstado={onEstado}
        onFecha={onFecha}
        onDelete={onDelete}
      />
    </div>
  );
}

export default function EntregasPage() {
  const { toast } = useToast();
  const [tab, setTab] = useState<Tab>("calendario");
  const [entregas, setEntregas] = useState<EntregaB2B[]>([]);
  const [clientes, setClientes] = useState<ClienteB2B[]>([]);
  const [productos, setProductos] = useState<ProductoCatalogo[]>([]);
  const [todasEntregas, setTodasEntregas] = useState<EntregaUnificada[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([
      apiFetch<EntregaB2B[]>("/api/entregas-b2b"),
      apiFetch<ClienteB2B[]>("/api/clientes-b2b"),
      apiFetch<ProductoCatalogo[]>("/api/catalogo"),
      apiFetch<EntregaUnificada[]>("/api/entregas-b2b/todas"),
    ])
      .then(([e, c, p, t]) => { setEntregas(e); setClientes(c); setProductos(p); setTodasEntregas(t); })
      .catch(() => toast("Error al cargar entregas", "error"))
      .finally(() => setLoading(false));
    // Historial tab still uses entregas/clientes/productos
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const switchTab = (t: Tab) => {
    setTab(t);
    window.history.replaceState(null, "", `/entregas?tab=${t}`);
  };

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const t = params.get("tab") as Tab | null;
    if (t && TABS.some((x) => x.key === t)) setTab(t);
  }, []);

  return (
    <div>
      <div className="flex items-center justify-between mb-6 gap-4">
        <h1 className="titulo text-3xl text-brot">
          Entregas
        </h1>
        <Link href="/entregas/clientes" className="text-sm text-brot hover:text-brot-dark transition-colors">
          Clientes →
        </Link>
      </div>

      <div className="flex gap-1 bg-card rounded-xl border border-cream-dark p-1 mb-6 overflow-x-auto">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => switchTab(t.key)}
            className={`flex-1 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors min-h-[44px] whitespace-nowrap ${
              tab === t.key ? "bg-brot text-white" : "text-warm-gray hover:text-text hover:bg-cream/50"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="bg-card rounded-xl border border-cream-dark p-8 text-center text-warm-gray">Cargando...</div>
      ) : (
        <>
          {tab === "calendario" && (
            <TabCalendario entregas={todasEntregas} productos={productos} onReload={load} />
          )}
          {tab === "entregas" && (
            <TabEntregas entregas={todasEntregas} clientes={clientes} productos={productos} onReload={load} />
          )}
          {tab === "historial" && (
            <TabHistorial entregas={entregas} clientes={clientes} productos={productos} />
          )}
        </>
      )}
    </div>
  );
}

// ── Tab: Calendario ─────────────────────────────────────────────────────────

function TabCalendario({
  entregas,
  productos,
  onReload,
}: {
  entregas: EntregaUnificada[];
  productos: ProductoCatalogo[];
  onReload: () => void;
}) {
  const now = new Date();
  const [calYear, setCalYear] = useState(now.getFullYear());
  const [calMonth, setCalMonth] = useState(now.getMonth());
  const [selectedDate, setSelectedDate] = useState(toLocalISO(now));
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const entregasByDate = useMemo(() => {
    const map = new Map<string, EntregaUnificada[]>();
    for (const e of entregas) {
      const d = e.fecha_entrega;
      if (!map.has(d)) map.set(d, []);
      map.get(d)!.push(e);
    }
    return map;
  }, [entregas]);

  const calendarWeeks = useMemo(() => {
    const first = new Date(calYear, calMonth, 1);
    let startDay = first.getDay();
    if (startDay === 0) startDay = 7;
    const start = new Date(first);
    start.setDate(start.getDate() - (startDay - 1));

    const weeks: Date[][] = [];
    const cursor = new Date(start);
    for (let w = 0; w < 6; w++) {
      const week: Date[] = [];
      for (let d = 0; d < 7; d++) {
        week.push(new Date(cursor));
        cursor.setDate(cursor.getDate() + 1);
      }
      weeks.push(week);
      if (cursor.getMonth() !== calMonth && cursor.getDate() > 7) break;
    }
    return weeks;
  }, [calYear, calMonth]);

  const prevMonth = () => {
    if (calMonth === 0) { setCalYear((y) => y - 1); setCalMonth(11); }
    else setCalMonth((m) => m - 1);
  };
  const nextMonth = () => {
    if (calMonth === 11) { setCalYear((y) => y + 1); setCalMonth(0); }
    else setCalMonth((m) => m + 1);
  };
  const goToday = () => {
    const t = new Date();
    setCalYear(t.getFullYear());
    setCalMonth(t.getMonth());
    setSelectedDate(toLocalISO(t));
  };

  const selectedEntregas = useMemo(() => {
    return (entregasByDate.get(selectedDate) ?? []).sort((a, b) => a.cliente_nombre.localeCompare(b.cliente_nombre));
  }, [entregasByDate, selectedDate]);

  const pendientes = useMemo(() => {
    return entregas
      .filter((e) => e.estado !== "entregado")
      .sort((a, b) => a.fecha_entrega.localeCompare(b.fecha_entrega));
  }, [entregas]);

  const { saving, updateEstado, deleteEntrega, updateFecha, guardarLineas } =
    useAccionesEntrega(onReload);

  const entregaKey = (e: EntregaUnificada) => `${e.tipo}-${e.id}`;

  const todayISO = toLocalISO(new Date());

  return (
    <div className="space-y-6">
      {/* Calendar grid */}
      <div className="bg-card rounded-xl border border-cream-dark p-4">
        <div className="flex items-center justify-between mb-4">
          <button onClick={prevMonth} className="p-2 hover:bg-cream rounded-lg transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center text-warm-gray">
            &lt;
          </button>
          <div className="text-center">
            <button onClick={goToday} className="font-medium text-brot hover:underline">
              {MONTH_NAMES[calMonth]} {calYear}
            </button>
          </div>
          <button onClick={nextMonth} className="p-2 hover:bg-cream rounded-lg transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center text-warm-gray">
            &gt;
          </button>
        </div>

        <div className="grid grid-cols-7 gap-1 mb-1">
          {DAY_LABELS.map((label) => (
            <div key={label} className="text-center text-xs font-medium text-warm-gray py-1">{label}</div>
          ))}
        </div>

        {calendarWeeks.map((week, wi) => (
          <div key={wi} className="grid grid-cols-7 gap-1">
            {week.map((day) => {
              const iso = toLocalISO(day);
              const isCurrentMonth = day.getMonth() === calMonth;
              const isToday = iso === todayISO;
              const isSelected = iso === selectedDate;
              const count = entregasByDate.get(iso)?.length ?? 0;
              const hasEntregas = count > 0;

              return (
                <button
                  key={iso}
                  onClick={() => setSelectedDate(iso)}
                  className={`
                    py-1.5 rounded-lg text-sm transition-colors min-h-[44px] flex flex-col items-center justify-center gap-0.5
                    ${isSelected
                      ? "bg-brot text-white font-semibold"
                      : isCurrentMonth
                        ? "text-text hover:bg-cream"
                        : "text-warm-gray/30"
                    }
                    ${isToday && !isSelected ? "ring-1 ring-brot/40" : ""}
                  `}
                >
                  <span>{day.getDate()}</span>
                  {hasEntregas && (
                    <span className={`text-[10px] leading-none font-medium ${isSelected ? "text-white/80" : "text-brot"}`}>
                      {count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        ))}
      </div>

      {/* Selected day deliveries */}
      <div>
        <h2 className="text-sm font-semibold text-brot uppercase tracking-wider mb-3">
          {formatDate(selectedDate)} — {selectedEntregas.length} entrega{selectedEntregas.length !== 1 ? "s" : ""}
        </h2>

        {selectedEntregas.length === 0 ? (
          <div className="bg-card rounded-xl border border-cream-dark p-6 text-center text-warm-gray text-sm">
            No hay entregas para este dia.
          </div>
        ) : (
          <div className="space-y-2">
            {selectedEntregas.map((e) => {
              const key = entregaKey(e);
              const expanded = expandedId === key;

              return (
                <div key={key} className="bg-card rounded-xl border border-cream-dark overflow-hidden">
                  <button
                    onClick={() => setExpandedId(expanded ? null : key)}
                    className="w-full text-left px-4 py-3 hover:bg-cream/30 transition-colors"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-text truncate">{e.cliente_nombre}</p>
                        <p className="text-xs text-warm-gray">{e.lineas.length} producto{e.lineas.length !== 1 ? "s" : ""}</p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="text-sm font-medium text-text tabular-nums">{formatARS(e.total)}</span>
                        <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                          e.estado === "entregado" ? "bg-green-100 text-green-700" : "bg-amber-100 text-amber-700"
                        }`}>
                          {e.estado}
                        </span>
                        <span className="text-warm-gray text-sm">{expanded ? "−" : "+"}</span>
                      </div>
                    </div>
                  </button>

                  {expanded && (
                    <DetalleEntrega
                      e={e}
                      productos={productos}
                      saving={saving}
                      onEstado={updateEstado}
                      onFecha={updateFecha}
                      onDelete={deleteEntrega}
                      onGuardarLineas={guardarLineas}
                    />
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Pending deliveries */}
      {pendientes.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold text-brot uppercase tracking-wider mb-3">
            Pendientes ({pendientes.length})
          </h2>
          <div className="space-y-2">
            {pendientes.map((e) => (
              <button
                key={entregaKey(e)}
                onClick={() => {
                  const [y, m] = e.fecha_entrega.split("-").map(Number);
                  setCalYear(y);
                  setCalMonth(m - 1);
                  setSelectedDate(e.fecha_entrega);
                }}
                className="w-full bg-card rounded-xl border border-cream-dark px-4 py-3 text-left hover:bg-cream/30 transition-colors"
              >
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="font-medium text-text text-sm">{e.cliente_nombre}</p>
                    <p className="text-xs text-warm-gray">{formatDate(e.fecha_entrega)} · {e.lineas.length} productos</p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-sm font-medium text-text tabular-nums">{formatARS(e.total)}</span>
                    <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-amber-100 text-amber-700">
                      {e.estado}
                    </span>
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Tab: Entregas (unified list) ─────────────────────────────────────────────

interface LineaForm {
  producto_id: number | null;
  cantidad: string;
  precio: string;
}

function TabEntregas({
  entregas,
  clientes,
  productos,
  onReload,
}: {
  entregas: EntregaUnificada[];
  clientes: ClienteB2B[];
  productos: ProductoCatalogo[];
  onReload: () => void;
}) {
  const { toast } = useToast();
  const [creating, setCreating] = useState(false);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [clienteId, setClienteId] = useState("");
  const [fecha, setFecha] = useState(() => new Date().toISOString().split("T")[0]);
  const [notas, setNotas] = useState("");
  const [lineas, setLineas] = useState<LineaForm[]>([{ producto_id: null, cantidad: "", precio: "" }]);

  const addLinea = () => setLineas((prev) => [...prev, { producto_id: null, cantidad: "", precio: "" }]);
  const removeLinea = (idx: number) => setLineas((prev) => prev.length <= 1 ? prev : prev.filter((_, i) => i !== idx));
  const updateLinea = (idx: number, field: keyof LineaForm, value: string | number | null) => {
    setLineas((prev) => prev.map((l, i) => i === idx ? { ...l, [field]: value } : l));
  };

  // Picking a product fills in its catalog PVP. Until this existed the form sent
  // a hardcoded precio_unitario: 0 on every line, so 160 delivered lines (4.032
  // units, 15/08-20/09) were invoiced at zero and every sales report read about
  // a third of reality. The price stays editable for a genuine one-off, but it
  // is never silently absent. An explicitly cleared price is left cleared.
  const selectProducto = (idx: number, productoId: number | null) => {
    const producto = productoId ? productos.find((p) => p.id === productoId) : null;
    setLineas((prev) => prev.map((l, i) => i === idx
      ? { ...l, producto_id: productoId, precio: producto?.precio ? String(producto.precio) : "" }
      : l));
  };

  const usedProductIds = new Set(lineas.map((l) => l.producto_id).filter(Boolean));
  const validLineas = lineas.filter((l) => l.producto_id && parseFloat(l.cantidad) > 0);
  const precioDe = (l: LineaForm) => parseFloat(l.precio.replace(",", ".")) || 0;
  const lineasSinPrecio = validLineas.filter((l) => precioDe(l) <= 0);
  const totalEntrega = validLineas.reduce((acc, l) => acc + parseFloat(l.cantidad) * precioDe(l), 0);

  const submitEntrega = async () => {
    if (!clienteId || !fecha || validLineas.length === 0) return;

    if (lineasSinPrecio.length > 0) {
      const nombres = lineasSinPrecio
        .map((l) => productos.find((p) => p.id === l.producto_id)?.nombre ?? "?")
        .join(", ");
      const ok = window.confirm(
        `${lineasSinPrecio.length} producto${lineasSinPrecio.length !== 1 ? "s" : ""} sin precio (${nombres}).\n\n` +
        "Se registrarán como entregados sin facturar y no aparecerán en las ventas. " +
        "¿Es correcto?"
      );
      if (!ok) return;
    }

    setCreating(true);
    try {
      await apiFetch("/api/entregas-b2b", {
        method: "POST",
        body: JSON.stringify({
          cliente_b2b_id: parseInt(clienteId),
          fecha_entrega: fecha,
          estado: "pendiente",
          notas: notas || null,
          lineas: validLineas.map((l) => ({
            producto_id: l.producto_id,
            cantidad: parseCantidad(l.cantidad),
            precio_unitario: precioDe(l),
          })),
        }),
      });
      toast("Entrega creada");
      setShowForm(false);
      setClienteId("");
      setNotas("");
      setLineas([{ producto_id: null, cantidad: "", precio: "" }]);
      onReload();
    } catch {
      toast("Error al crear entrega", "error");
    } finally {
      setCreating(false);
    }
  };

  const sorted = useMemo(
    () => [...entregas].sort((a, b) => b.fecha_entrega.localeCompare(a.fecha_entrega)),
    [entregas]
  );

  const entregaKey = (e: EntregaUnificada) => `${e.tipo}-${e.id}`;

  const { saving, updateEstado, deleteEntrega, updateFecha, guardarLineas } =
    useAccionesEntrega(onReload);

  return (
    <div className="space-y-3">
      <button
        onClick={() => setShowForm((v) => !v)}
        className="w-full px-4 py-3 bg-brot text-white rounded-xl text-sm font-medium hover:bg-brot-dark transition-colors min-h-[44px]"
      >
        {showForm ? "Cancelar" : "+ Nueva Entrega"}
      </button>

      {showForm && (
        <div className="bg-card rounded-xl border border-cream-dark p-4 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-warm-gray mb-1">Cliente</label>
              <select value={clienteId} onChange={(e) => setClienteId(e.target.value)}
                className="w-full px-3 py-2.5 border border-cream-dark rounded-lg text-sm bg-card focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px]">
                <option value="">Seleccionar cliente...</option>
                {clientes.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-warm-gray mb-1">Fecha entrega</label>
              <input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)}
                className="w-full px-3 py-2.5 border border-cream-dark rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px]" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-warm-gray mb-2">Productos</label>
            <div className="space-y-2">
              {lineas.map((l, idx) => (
                <div key={idx} className="flex gap-2 items-center">
                  <select value={l.producto_id ?? ""} onChange={(e) => selectProducto(idx, e.target.value ? parseInt(e.target.value) : null)}
                    className="flex-1 px-3 py-2.5 border border-cream-dark rounded-lg text-sm bg-card focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px]">
                    <option value="">Producto...</option>
                    {productos.map((p) => <option key={p.id} value={p.id} disabled={usedProductIds.has(p.id) && l.producto_id !== p.id}>{p.nombre}</option>)}
                  </select>
                  <input type="text" inputMode="decimal" placeholder="Cant." value={l.cantidad}
                    onChange={(e) => updateLinea(idx, "cantidad", e.target.value.replace(",", "."))}
                    className="w-20 px-3 py-2.5 border border-cream-dark rounded-lg text-sm text-right focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px] tabular-nums" />
                  <input type="text" inputMode="decimal" placeholder="Precio" value={l.precio}
                    onChange={(e) => updateLinea(idx, "precio", e.target.value.replace(",", "."))}
                    title="Precio unitario. Se rellena solo con el PVP del catalogo."
                    className={`w-24 px-3 py-2.5 border rounded-lg text-sm text-right focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px] tabular-nums ${
                      l.producto_id && parseFloat(l.cantidad) > 0 && precioDe(l) <= 0
                        ? "border-amber-400 bg-amber-50"
                        : "border-cream-dark"
                    }`} />
                  <button onClick={() => removeLinea(idx)} disabled={lineas.length <= 1}
                    className="p-2 text-warm-gray hover:text-red-500 transition-colors disabled:opacity-30 min-h-[44px] min-w-[44px] flex items-center justify-center">x</button>
                </div>
              ))}
            </div>
            <div className="mt-2 flex items-center justify-between gap-3">
              <button onClick={addLinea} className="text-sm text-brot hover:text-brot-dark transition-colors">+ Agregar producto</button>
              {validLineas.length > 0 && (
                <span className="text-sm text-text tabular-nums">
                  Total: <span className="font-medium">{formatARS(totalEntrega)}</span>
                </span>
              )}
            </div>
            {lineasSinPrecio.length > 0 && (
              <p className="mt-2 text-xs text-amber-700">
                {lineasSinPrecio.length} producto{lineasSinPrecio.length !== 1 ? "s" : ""} sin precio: se entregan sin facturar y no cuentan en las ventas.
              </p>
            )}
          </div>
          <div>
            <label className="block text-xs font-medium text-warm-gray mb-1">Notas (opcional)</label>
            <input type="text" value={notas} onChange={(e) => setNotas(e.target.value)} placeholder="Notas..."
              className="w-full px-3 py-2.5 border border-cream-dark rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-brot/30 min-h-[44px]" />
          </div>
          <button onClick={submitEntrega} disabled={!clienteId || !fecha || validLineas.length === 0 || creating}
            className="w-full px-4 py-3 bg-brot text-white rounded-xl text-sm font-medium hover:bg-brot-dark transition-colors disabled:opacity-50 min-h-[44px]">
            {creating ? "Guardando..." : "Crear Entrega"}
          </button>
        </div>
      )}

      {sorted.length === 0 ? (
        <div className="bg-card rounded-xl border border-cream-dark p-8 text-center text-warm-gray">
          No hay entregas.
        </div>
      ) : (
        sorted.map((e) => {
          const key = entregaKey(e);
          const expanded = expandedKey === key;

          return (
            <div key={key} className="bg-card rounded-xl border border-cream-dark overflow-hidden">
              <button
                onClick={() => setExpandedKey(expanded ? null : key)}
                className="w-full text-left px-4 py-3 hover:bg-cream/30 transition-colors"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <p className="font-medium text-text truncate">{e.cliente_nombre}</p>
                    <p className="text-xs text-warm-gray">{formatDate(e.fecha_entrega)} · {e.lineas.length} productos</p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-sm font-medium text-text tabular-nums">{formatARS(e.total)}</span>
                    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                      e.estado === "entregado" ? "bg-green-100 text-green-700" : "bg-amber-100 text-amber-700"
                    }`}>
                      {e.estado}
                    </span>
                    <span className="text-warm-gray text-sm">{expanded ? "−" : "+"}</span>
                  </div>
                </div>
              </button>

              {expanded && (
                <DetalleEntrega
                  e={e}
                  productos={productos}
                  saving={saving}
                  onEstado={updateEstado}
                  onFecha={updateFecha}
                  onDelete={deleteEntrega}
                  onGuardarLineas={guardarLineas}
                />
              )}
            </div>
          );
        })
      )}
    </div>
  );
}

// ── Tab: Historial (pivot by client) ─────────────────────────────────────────

function TabHistorial({
  entregas,
  clientes,
  productos,
}: {
  entregas: EntregaB2B[];
  clientes: ClienteB2B[];
  productos: ProductoCatalogo[];
}) {
  const prodMap = useMemo(() => new Map(productos.map((p) => [p.id, p])), [productos]);
  const clienteMap = useMemo(() => new Map(clientes.map((c) => [c.id, c.nombre])), [clientes]);

  const byClient = useMemo(() => {
    const entregadas = entregas.filter((e) => e.estado === "entregado");
    const map = new Map<number, EntregaB2B[]>();
    for (const e of entregadas) {
      if (!map.has(e.cliente_b2b_id)) map.set(e.cliente_b2b_id, []);
      map.get(e.cliente_b2b_id)!.push(e);
    }
    return Array.from(map.entries())
      .map(([clienteId, ents]) => ({
        clienteId,
        clienteNombre: clienteMap.get(clienteId) ?? `#${clienteId}`,
        entregas: ents,
      }))
      .sort((a, b) => a.clienteNombre.localeCompare(b.clienteNombre));
  }, [entregas, clienteMap]);

  const shortDate = (d: string) => {
    const dt = new Date(d + "T00:00:00");
    return dt.toLocaleDateString("es-AR", { day: "2-digit", month: "2-digit" });
  };

  if (byClient.length === 0) {
    return (
      <div className="bg-card rounded-xl border border-cream-dark p-8 text-center text-warm-gray">
        No hay entregas completadas.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {byClient.map(({ clienteId, clienteNombre, entregas: clienteEntregas }) => {
        const dates = Array.from(new Set(clienteEntregas.map((e) => e.fecha_entrega.split("T")[0])))
          .sort((a, b) => b.localeCompare(a));

        const prodIds = new Set<number>();
        for (const e of clienteEntregas) {
          for (const l of e.lineas) prodIds.add(l.producto_id);
        }
        const clienteProducts = Array.from(prodIds)
          .map((id) => prodMap.get(id))
          .filter(Boolean) as ProductoCatalogo[];
        clienteProducts.sort((a, b) => a.nombre.localeCompare(b.nombre));

        const pivot = new Map<string, number>();
        for (const e of clienteEntregas) {
          const fecha = e.fecha_entrega.split("T")[0];
          for (const l of e.lineas) {
            const key = `${l.producto_id}:${fecha}`;
            pivot.set(key, (pivot.get(key) ?? 0) + l.cantidad);
          }
        }

        return (
          <div key={clienteId} className="bg-card rounded-xl border border-cream-dark overflow-hidden">
            <div className="px-4 py-3 bg-cream/50 border-b border-cream-dark">
              <p className="font-medium text-brot">{clienteNombre}</p>
              <p className="text-xs text-warm-gray">{dates.length} entregas · {clienteProducts.length} productos</p>
            </div>
            <div className="overflow-x-auto">
              <table className="text-xs w-full">
                <thead>
                  <tr className="border-b border-cream-dark">
                    <th className="text-left px-3 py-2 font-medium text-warm-gray sticky left-0 bg-card z-10 whitespace-nowrap">
                      Producto
                    </th>
                    {dates.map((d) => (
                      <th key={d} className="text-center px-2 py-2 font-medium text-warm-gray whitespace-nowrap">
                        {shortDate(d)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {clienteProducts.map((prod, idx) => (
                    <tr
                      key={prod.id}
                      className={idx < clienteProducts.length - 1 ? "border-b border-cream-dark" : ""}
                    >
                      <td className="px-3 py-1.5 font-medium text-text sticky left-0 bg-card z-10 whitespace-nowrap">
                        {prod.receta_id ? (
                          <Link href={`/escandallos/${prod.receta_id}`} className="hover:text-brot hover:underline">{prod.nombre}</Link>
                        ) : prod.nombre}
                      </td>
                      {dates.map((d) => {
                        const val = pivot.get(`${prod.id}:${d}`);
                        return (
                          <td key={d} className={`text-center px-2 py-1.5 tabular-nums ${
                            val ? "text-text font-medium" : "text-cream-dark"
                          }`}>
                            {val ?? "--"}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        );
      })}
    </div>
  );
}
