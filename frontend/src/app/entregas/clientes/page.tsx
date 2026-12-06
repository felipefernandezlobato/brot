"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { useCondicionesIva } from "@/lib/condiciones-iva";
import { useEsAdmin } from "@/lib/permissions";
import { useToast } from "@/components/Toast";

interface ClienteB2B {
  id: number;
  nombre: string;
  email: string | null;
  // Calculado en el backend a partir de password_hash: distingue al cliente
  // de reparto del que ademas entra al portal.
  tiene_acceso: boolean;
  email_verificado: boolean;
  aprobado: boolean;
  // La de ENTREGA. El domicilio fiscal es otro campo: ver abajo.
  direccion: string | null;
  telefono: string | null;
  contacto: string | null;
  notas: string | null;
  dia_entrega_preferido: string | null;
  is_active: boolean;
  // Solo los usa la factura imprimible, y el propio cliente los carga desde
  // /cliente/cuenta. Nullables todos: la mayoria de las fichas existen desde
  // antes y se van completando.
  razon_social: string | null;
  cuit: string | null;
  condicion_iva: string | null;
  domicilio_fiscal: string | null;
  // Lo calcula el backend (`datos_fiscales.estan_completos`): es la respuesta
  // a "¿a este le puedo facturar ya?", que es lo que se mira aqui.
  datos_fiscales_completos: boolean;
}

const EMPTY_FORM = {
  nombre: "",
  email: "",
  contacto: "",
  telefono: "",
  direccion: "",
  notas: "",
  dia_entrega_preferido: "",
  razon_social: "",
  cuit: "",
  condicion_iva: "",
  domicilio_fiscal: "",
};

type FormState = typeof EMPTY_FORM;

function ClienteForm({
  form,
  onChange,
  onSubmit,
  saving,
  submitLabel,
  onCancel,
  condiciones,
}: {
  form: FormState;
  onChange: (f: FormState) => void;
  onSubmit: (e: React.FormEvent) => void;
  saving: boolean;
  submitLabel: string;
  onCancel?: () => void;
  condiciones: string[];
}) {
  return (
    <form onSubmit={onSubmit}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">
            Nombre <span className="text-red-500">*</span>
          </label>
          <input
            type="text"
            value={form.nombre}
            onChange={(e) => onChange({ ...form, nombre: e.target.value })}
            placeholder="Nombre del cliente"
            required
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">Contacto</label>
          <input
            type="text"
            value={form.contacto}
            onChange={(e) => onChange({ ...form, contacto: e.target.value })}
            placeholder="Persona de contacto"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">
            Correo electrónico
          </label>
          <input
            type="email"
            value={form.email}
            onChange={(e) => onChange({ ...form, email: e.target.value })}
            placeholder="cliente@email.com"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
          <p className="text-[11px] text-warm-gray mt-1">
            Hace falta para darle acceso al portal de pedidos.
          </p>
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">Teléfono</label>
          <input
            type="tel"
            value={form.telefono}
            onChange={(e) => onChange({ ...form, telefono: e.target.value })}
            placeholder="+34 600 000 000"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">Día entrega preferido</label>
          <input
            type="text"
            value={form.dia_entrega_preferido}
            onChange={(e) => onChange({ ...form, dia_entrega_preferido: e.target.value })}
            placeholder="Ej: Lunes, Miércoles"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
        </div>

        <div className="sm:col-span-2">
          <label className="block text-xs font-medium text-warm-gray mb-1">
            Dirección de entrega
          </label>
          <input
            type="text"
            value={form.direccion}
            onChange={(e) => onChange({ ...form, direccion: e.target.value })}
            placeholder="A dónde le llevamos el pedido"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
        </div>

        {/* Los cuatro de abajo salen en la factura y el propio cliente los
            carga desde el portal (boton "Pedir datos"). Aqui se pueden
            escribir igual: hay clientes de reparto sin acceso al portal, y
            alguno manda su constancia por WhatsApp. */}
        <div className="sm:col-span-2 pt-2 border-t border-cream-dark">
          <p className="text-xs font-medium text-brot">Datos para la factura</p>
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">
            Razón social
          </label>
          <input
            type="text"
            value={form.razon_social}
            onChange={(e) => onChange({ ...form, razon_social: e.target.value })}
            placeholder="El nombre legal, si difiere"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
          <p className="text-[11px] text-warm-gray mt-1">
            Vacío = la factura sale a nombre del de arriba.
          </p>
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">CUIT</label>
          <input
            type="text"
            value={form.cuit}
            onChange={(e) => onChange({ ...form, cuit: e.target.value })}
            placeholder="30-71234567-9"
            inputMode="numeric"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm tabular-nums focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
          <p className="text-[11px] text-warm-gray mt-1">
            Sin él, el papel sale avisando que falta.
          </p>
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">
            Condición frente al IVA
          </label>
          {/* Un desplegable y no texto libre: es un dato que se imprime, y
              "resp. inscripto" / "RI" / "Responsable Inscripto" escritos a
              mano en fichas distintas serian el mismo estado con tres caras. */}
          <select
            value={form.condicion_iva}
            onChange={(e) => onChange({ ...form, condicion_iva: e.target.value })}
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          >
            <option value="">Sin especificar</option>
            {condiciones.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-warm-gray mb-1">
            Domicilio fiscal
          </label>
          <input
            type="text"
            value={form.domicilio_fiscal}
            onChange={(e) => onChange({ ...form, domicilio_fiscal: e.target.value })}
            placeholder="El de la constancia de AFIP"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
          <p className="text-[11px] text-warm-gray mt-1">
            Vacío = usamos la dirección de entrega.
          </p>
        </div>

        <div className="sm:col-span-2">
          <label className="block text-xs font-medium text-warm-gray mb-1">Notas</label>
          <input
            type="text"
            value={form.notas}
            onChange={(e) => onChange({ ...form, notas: e.target.value })}
            placeholder="Notas adicionales"
            className="w-full px-3 py-2 border border-cream-dark rounded-lg bg-cream text-sm focus:outline-none focus:ring-2 focus:ring-brot/30"
          />
        </div>
      </div>

      <div className="flex gap-3 mt-4">
        <button
          type="submit"
          disabled={saving}
          className="px-4 py-2 bg-brot text-white rounded-lg text-sm font-medium min-h-[44px] hover:bg-brot-dark transition-colors disabled:opacity-50"
        >
          {saving ? "Guardando..." : submitLabel}
        </button>
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 border border-cream-dark rounded-lg text-sm min-h-[44px] hover:bg-cream-dark transition-colors"
          >
            Cancelar
          </button>
        )}
      </div>
    </form>
  );
}

export default function ClientesB2BPage() {
  const { toast } = useToast();
  const [clientes, setClientes] = useState<ClienteB2B[]>([]);
  // Para decidir si se ofrece el enlace a la ficha de cuenta, que es admin.
  const esAdmin = useEsAdmin();
  const condiciones = useCondicionesIva();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [editId, setEditId] = useState<number | null>(null);
  const [editForm, setEditForm] = useState<FormState>({ ...EMPTY_FORM });

  const [deleteConfirm, setDeleteConfirm] = useState<number | null>(null);

  const [newForm, setNewForm] = useState<FormState>({ ...EMPTY_FORM });

  const load = useCallback(() => {
    setLoading(true);
    apiFetch<ClienteB2B[]>("/api/clientes-b2b")
      .then(setClientes)
      .catch(() => toast("Error al cargar clientes", "error"))
      .finally(() => setLoading(false));
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newForm.nombre.trim()) return;
    setSaving(true);
    try {
      await apiFetch<ClienteB2B>("/api/clientes-b2b", {
        method: "POST",
        body: JSON.stringify({
          nombre: newForm.nombre.trim(),
          email: newForm.email.trim() || null,
          contacto: newForm.contacto || null,
          telefono: newForm.telefono || null,
          direccion: newForm.direccion || null,
          razon_social: newForm.razon_social || null,
          cuit: newForm.cuit || null,
          condicion_iva: newForm.condicion_iva || null,
          domicilio_fiscal: newForm.domicilio_fiscal || null,
          notas: newForm.notas || null,
          dia_entrega_preferido: newForm.dia_entrega_preferido || null,
          is_active: true,
        }),
      });
      toast("Cliente creado");
      setNewForm({ ...EMPTY_FORM });
      load();
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "Error al crear cliente", "error");
    } finally {
      setSaving(false);
    }
  };

  const [invitando, setInvitando] = useState<number | null>(null);

  const invitar = async (c: ClienteB2B) => {
    const reenvio = c.tiene_acceso;
    if (reenvio && !confirm(
      `${c.nombre} ya tiene acceso. Enviarle un enlace nuevo no le borra la contraseña actual, ` +
      `pero el enlace anterior deja de servir. ¿Seguimos?`
    )) return;
    setInvitando(c.id);
    try {
      const r = await apiFetch<{ enviado: boolean; email: string }>(
        `/api/clientes-b2b/${c.id}/invitar`, { method: "POST" }
      );
      // El backend crea el token aunque el correo falle, asi que decirlo
      // importa: si no sale, nadie va a usar ese enlace y el cliente se queda
      // esperando sin que nos enteremos.
      if (r.enviado) toast(`Enlace enviado a ${r.email}`);
      else toast("No se pudo enviar el correo. Revisá la configuración de envío.", "error");
      load();
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "No se pudo invitar", "error");
    } finally {
      setInvitando(null);
    }
  };

  const [pidiendo, setPidiendo] = useState<number | null>(null);

  /** Le manda un correo al cliente pidiendole que cargue el CUIT y lo demas.
   *
   *  No hay token ni enlace magico: el correo lo lleva a /cliente/cuenta y
   *  entra con su contraseña de siempre. Por eso el boton solo aparece si ya
   *  tiene acceso al portal -- sin acceso, el correo lo mandaria a una puerta
   *  que no puede abrir. */
  const pedirDatos = async (c: ClienteB2B) => {
    setPidiendo(c.id);
    try {
      const r = await apiFetch<{ enviado: boolean; email: string }>(
        `/api/clientes-b2b/${c.id}/pedir-datos-fiscales`, { method: "POST" }
      );
      if (r.enviado) toast(`Se lo pedimos a ${r.email}`);
      else toast("No se pudo enviar el correo. Revisá la configuración de envío.", "error");
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "No se pudo enviar", "error");
    } finally {
      setPidiendo(null);
    }
  };

  const [decidiendo, setDecidiendo] = useState<number | null>(null);

  // Pendiente = se registro solo y todavia no se aprobo. Los que crea Felipe
  // nacen aprobados, asi que nunca caen aqui.
  const pendientes = clientes.filter((c) => !c.aprobado && c.is_active);

  const aprobar = async (c: ClienteB2B) => {
    setDecidiendo(c.id);
    try {
      const r = await apiFetch<{ aprobado: boolean; avisado: boolean }>(
        `/api/clientes-b2b/${c.id}/aprobar`, { method: "POST" }
      );
      toast(r.avisado ? `${c.nombre} ya puede pedir, le avisamos por correo`
                      : `${c.nombre} ya puede pedir (no se pudo enviar el aviso)`);
      load();
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "No se pudo aprobar", "error");
    } finally {
      setDecidiendo(null);
    }
  };

  const rechazar = async (c: ClienteB2B) => {
    if (!confirm(
      `¿Rechazar el alta de ${c.nombre}?\n\n` +
      `Queda desactivado y no podrá entrar. No se le avisa por correo, y la ` +
      `cuenta no se borra: podés reactivarla más adelante.`
    )) return;
    setDecidiendo(c.id);
    try {
      await apiFetch(`/api/clientes-b2b/${c.id}/rechazar`, { method: "POST" });
      toast(`Alta de ${c.nombre} rechazada`);
      load();
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "No se pudo rechazar", "error");
    } finally {
      setDecidiendo(null);
    }
  };

  const startEdit = (c: ClienteB2B) => {
    setEditId(c.id);
    setEditForm({
      nombre: c.nombre,
      email: c.email ?? "",
      contacto: c.contacto ?? "",
      telefono: c.telefono ?? "",
      direccion: c.direccion ?? "",
      razon_social: c.razon_social ?? "",
      cuit: c.cuit ?? "",
      condicion_iva: c.condicion_iva ?? "",
      domicilio_fiscal: c.domicilio_fiscal ?? "",
      notas: c.notas ?? "",
      dia_entrega_preferido: c.dia_entrega_preferido ?? "",
    });
    setDeleteConfirm(null);
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editId || !editForm.nombre.trim()) return;
    setSaving(true);
    try {
      await apiFetch<ClienteB2B>(`/api/clientes-b2b/${editId}`, {
        method: "PUT",
        body: JSON.stringify({
          nombre: editForm.nombre.trim(),
          email: editForm.email.trim() || null,
          contacto: editForm.contacto || null,
          telefono: editForm.telefono || null,
          direccion: editForm.direccion || null,
          razon_social: editForm.razon_social || null,
          cuit: editForm.cuit || null,
          condicion_iva: editForm.condicion_iva || null,
          domicilio_fiscal: editForm.domicilio_fiscal || null,
          notas: editForm.notas || null,
          dia_entrega_preferido: editForm.dia_entrega_preferido || null,
        }),
      });
      toast("Cliente actualizado");
      setEditId(null);
      load();
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "Error al actualizar", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    setSaving(true);
    try {
      await apiFetch(`/api/clientes-b2b/${id}`, { method: "DELETE" });
      toast("Cliente eliminado");
      setDeleteConfirm(null);
      load();
    } catch (err: unknown) {
      toast(err instanceof Error ? err.message : "Error al eliminar", "error");
      setDeleteConfirm(null);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-6 gap-4">
        <div>
          <h2 className="titulo text-2xl text-brot">
            Clientes B2B
          </h2>
          <p className="text-sm text-warm-gray mt-1">
            Gestiona los clientes para entregas B2B.
          </p>
        </div>
        <Link
          href="/entregas"
          className="text-sm text-brot hover:text-brot-dark transition-colors min-h-[44px] flex items-center"
        >
          ← Entregas B2B
        </Link>
      </div>

      {/* Altas pendientes: arriba y aparte, porque es lo unico de esta
          pantalla que pide una decision. Mezclados en la lista general se
          pasarian por alto, y un cliente esperando no puede pedir. */}
      {pendientes.length > 0 && (
        <div className="mb-6 rounded-xl border border-brot/40 bg-brot/5 p-4">
          <h2 className="titulo text-sm text-brot mb-3">
            {pendientes.length === 1
              ? "1 alta esperando tu aprobación"
              : `${pendientes.length} altas esperando tu aprobación`}
          </h2>
          <div className="space-y-3">
            {pendientes.map((c) => (
              <div key={c.id} className="bg-card rounded-lg border border-cream-dark p-4">
                <p className="font-medium text-text">{c.nombre}</p>
                <div className="mt-1 space-y-0.5 text-xs text-warm-gray">
                  <p className="break-all">{c.email}</p>
                  {c.telefono && <p>{c.telefono}</p>}
                  {c.direccion && <p>{c.direccion}</p>}
                </div>
                {c.email_verificado ? (
                  <p className="text-xs text-brot mt-2">Correo confirmado</p>
                ) : (
                  <p className="text-xs text-orange-600 mt-2">
                    Todavía no confirmó su correo. No se puede aprobar hasta
                    que lo haga.
                  </p>
                )}
                <div className="flex gap-2 mt-3">
                  <button
                    onClick={() => aprobar(c)}
                    disabled={!c.email_verificado || decidiendo === c.id}
                    className="px-4 py-2 bg-brot text-white rounded-lg text-sm min-h-[44px] hover:bg-brot-dark disabled:opacity-40"
                  >
                    {decidiendo === c.id ? "..." : "Aprobar"}
                  </button>
                  <button
                    onClick={() => rechazar(c)}
                    disabled={decidiendo === c.id}
                    className="px-4 py-2 border border-cream-dark rounded-lg text-sm min-h-[44px] hover:bg-cream-dark disabled:opacity-40"
                  >
                    Rechazar
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Client list */}
      <div className="space-y-3 mb-6">
        {loading ? (
          <div className="bg-card rounded-xl border border-cream-dark p-8 text-center text-warm-gray">
            Cargando...
          </div>
        ) : clientes.length === 0 ? (
          <div className="bg-card rounded-xl border border-cream-dark p-8 text-center text-warm-gray">
            Sin clientes registrados.
          </div>
        ) : (
          clientes.filter((c) => c.aprobado || !c.is_active).map((c) => {
            if (editId === c.id) {
              return (
                <div key={c.id} className="bg-card rounded-xl border border-brot/30 p-5">
                  <h3 className="font-medium mb-4 text-sm">Editando: {c.nombre}</h3>
                  <ClienteForm
                    form={editForm}
                    onChange={setEditForm}
                    onSubmit={handleSaveEdit}
                    saving={saving}
                    submitLabel="Guardar cambios"
                    onCancel={() => setEditId(null)}
                    condiciones={condiciones}
                  />
                </div>
              );
            }

            if (deleteConfirm === c.id) {
              return (
                <div key={c.id} className="bg-red-50 rounded-xl border border-red-200 p-4 flex items-center gap-3 flex-wrap">
                  <span className="text-sm flex-1">
                    ¿Eliminar cliente <strong>{c.nombre}</strong>?
                  </span>
                  <button
                    onClick={() => handleDelete(c.id)}
                    disabled={saving}
                    className="px-3 py-2 bg-red-600 text-white rounded-lg text-sm min-h-[44px] hover:bg-red-700 disabled:opacity-50"
                  >
                    {saving ? "..." : "Sí, eliminar"}
                  </button>
                  <button
                    onClick={() => setDeleteConfirm(null)}
                    className="px-3 py-2 border border-cream-dark rounded-lg text-sm min-h-[44px] hover:bg-cream-dark"
                  >
                    Cancelar
                  </button>
                </div>
              );
            }

            return (
              <div key={c.id} className="bg-card rounded-xl border border-cream-dark p-4">
                {/* flex-wrap: con "Ver cuenta" ya son cuatro botones a la
                    derecha, y en 375px no entran junto al nombre. Es el mismo
                    patron que desbordo tres pantallas el 17/10. */}
                <div className="flex items-start justify-between flex-wrap gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="font-medium text-text">{c.nombre}</p>
                      {!c.is_active && (
                        <span className="text-xs text-warm-gray bg-cream px-1.5 py-0.5 rounded">
                          Inactivo
                        </span>
                      )}
                      {c.tiene_acceso && (
                        <span className="text-xs text-brot bg-brot/10 px-1.5 py-0.5 rounded">
                          Portal
                        </span>
                      )}
                      {/* Solo se avisa de lo que falta, nunca de lo que esta.
                          Una etiqueta verde en las siete fichas no dice nada
                          y esconde a la que si la necesita. */}
                      {c.is_active && !c.datos_fiscales_completos && (
                        <span
                          className="text-xs text-orange-700 bg-orange-50 px-1.5 py-0.5 rounded"
                          title="Falta el CUIT, la condición frente al IVA o el domicilio"
                        >
                          Sin datos de factura
                        </span>
                      )}
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-xs text-warm-gray">
                      {c.contacto && <span>{c.contacto}</span>}
                      {c.email && <span>{c.email}</span>}
                      {c.telefono && <span>{c.telefono}</span>}
                      {c.dia_entrega_preferido && <span>Entrega: {c.dia_entrega_preferido}</span>}
                    </div>
                    {c.direccion && (
                      <p className="text-xs text-warm-gray mt-0.5">{c.direccion}</p>
                    )}
                    {c.notas && (
                      <p className="text-xs text-warm-gray italic mt-0.5">{c.notas}</p>
                    )}
                  </div>
                  {/* Sin `shrink-0`, y eso es justo el arreglo: los cuatro
                      botones miden 359px y el ancho util de un movil de 390 son
                      358. Con shrink-0 el grupo se queda en su ancho maximo y el
                      flex-wrap de aqui NUNCA se dispara, porque solo envuelve
                      cuando el contenedor se le queda estrecho -- y shrink-0
                      impedia justamente eso. Se paso dos pixeles hasta quitarlo. */}
                  <div className="flex flex-wrap gap-2">
                    {/* Solo admin: la ficha enseña facturación por cliente,
                        igual que las estadísticas del inicio. El backend lo
                        bloquea de todos modos; esto evita ofrecer un enlace
                        que va a dar 403. */}
                    {esAdmin && (
                      <Link
                        href={`/entregas/clientes/${c.id}`}
                        className="px-3 py-2 text-sm text-brot hover:text-brot-dark transition-colors min-h-[44px] flex items-center"
                        title="Ver sus pedidos y cuánto lleva facturado"
                      >
                        Ver cuenta
                      </Link>
                    )}
                    {/* Aparece solo si FALTAN datos, pero entonces aparece
                        aunque no se pueda enviar: deshabilitado y diciendo
                        por que. Esconderlo dejaria al que mira la ficha sin
                        saber si el boton no esta o si el cliente ya los tiene.
                        El quinto boton envuelve a una segunda linea, que es lo
                        que el flex-wrap de arriba existe para hacer. */}
                    {c.is_active && !c.datos_fiscales_completos && (
                      <button
                        onClick={() => pedirDatos(c)}
                        disabled={!c.email || !c.tiene_acceso || pidiendo === c.id}
                        title={
                          !c.email
                            ? "Sin correo no se le puede pedir. Cargáselo en Editar."
                            : !c.tiene_acceso
                            ? "El correo lo manda a su cuenta del portal: dale acceso primero."
                            : "Mandarle un correo pidiéndole el CUIT y su condición frente al IVA"
                        }
                        className="px-3 py-2 text-sm text-brot hover:text-brot-dark transition-colors min-h-[44px] disabled:opacity-40"
                      >
                        {pidiendo === c.id ? "Enviando..." : "Pedir datos"}
                      </button>
                    )}
                    {c.email && c.is_active && (
                      <button
                        onClick={() => invitar(c)}
                        disabled={invitando === c.id}
                        title={c.tiene_acceso
                          ? "Reenviar el enlace para cambiar la contraseña"
                          : "Darle acceso al portal de pedidos"}
                        className="px-3 py-2 text-sm text-brot hover:text-brot-dark transition-colors min-h-[44px] disabled:opacity-50"
                      >
                        {invitando === c.id ? "Enviando..." : c.tiene_acceso ? "Reenviar" : "Dar acceso"}
                      </button>
                    )}
                    <button
                      onClick={() => startEdit(c)}
                      className="px-3 py-2 text-sm text-brot hover:text-brot-dark transition-colors min-h-[44px]"
                    >
                      Editar
                    </button>
                    <button
                      onClick={() => { setDeleteConfirm(c.id); setEditId(null); }}
                      className="px-3 py-2 text-sm text-red-600 hover:text-red-700 transition-colors min-h-[44px]"
                    >
                      Eliminar
                    </button>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Create form */}
      <div className="bg-card rounded-xl border border-cream-dark p-5">
        <h3 className="font-medium mb-4">Nuevo cliente</h3>
        <ClienteForm
          form={newForm}
          onChange={setNewForm}
          onSubmit={handleCreate}
          saving={saving}
          submitLabel="Crear cliente"
          condiciones={condiciones}
        />
      </div>
    </div>
  );
}
