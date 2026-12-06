"use client";

import { useState } from "react";
import { CustomerAuthGuard } from "@/components/CustomerAuthGuard";
import { CustomerNav } from "@/components/CustomerNav";
import { useToast } from "@/components/Toast";
import { apiClienteFetch } from "@/lib/api-cliente";
import { useCondicionesIva } from "@/lib/condiciones-iva";
import { Cliente } from "@/lib/types";

const MINIMO = 8;

const INPUT =
  "w-full px-3 py-2.5 border border-cream-dark rounded-lg bg-cream focus:outline-none focus:ring-2 focus:ring-brot/30 text-text";

/** Los datos que la factura necesita y que solo el cliente sabe.
 *
 *  Lo que NO esta aqui es tan deliberado como lo que esta: el nombre y el
 *  correo siguen siendo de solo lectura (el nombre es el que el obrador tiene
 *  congelado en el historial de las entregas, el correo es el login), y la
 *  direccion de ENTREGA tampoco se toca -- para eso esta el domicilio fiscal.
 */
function DatosFiscales({ cliente }: { cliente: Cliente }) {
  const { toast } = useToast();
  const condiciones = useCondicionesIva();
  const [guardando, setGuardando] = useState(false);
  const [completos, setCompletos] = useState(cliente.datos_fiscales_completos);

  const [razonSocial, setRazonSocial] = useState(cliente.razon_social ?? "");
  const [cuit, setCuit] = useState(cliente.cuit ?? "");
  const [condicion, setCondicion] = useState(cliente.condicion_iva ?? "");
  const [telefono, setTelefono] = useState(cliente.telefono ?? "");
  const [domicilio, setDomicilio] = useState(cliente.domicilio_fiscal ?? "");
  // Marcada cuando todavia no cargo un domicilio fiscal y si tiene uno de
  // entrega, que es el caso normal: para la mayoria son el mismo sitio y asi
  // no tiene que escribir nada.
  const [mismaDireccion, setMismaDireccion] = useState(
    !cliente.domicilio_fiscal && !!cliente.direccion,
  );

  const guardar = async (e: React.FormEvent) => {
    e.preventDefault();
    setGuardando(true);
    try {
      const actualizado = await apiClienteFetch<Cliente>("/api/auth/cliente/me", {
        method: "PUT",
        body: JSON.stringify({
          razon_social: razonSocial.trim() || null,
          cuit: cuit.trim() || null,
          condicion_iva: condicion || null,
          telefono: telefono.trim() || null,
          domicilio_fiscal: mismaDireccion ? null : domicilio.trim() || null,
        }),
      });
      // El backend devuelve lo que de verdad quedo guardado (el CUIT ya
      // normalizado, por ejemplo), asi que la pantalla se queda con eso y no
      // con lo que se tecleo.
      setCuit(actualizado.cuit ?? "");
      setRazonSocial(actualizado.razon_social ?? "");
      setDomicilio(actualizado.domicilio_fiscal ?? "");
      setCompletos(actualizado.datos_fiscales_completos);
      toast("Datos guardados", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "No se pudo guardar", "error");
    } finally {
      setGuardando(false);
    }
  };

  return (
    // Cuando faltan, el recuadro se señala solo: un formulario mas, igual a
    // los de al lado, es justo el que nadie rellena.
    <section
      className={`bg-card rounded-xl p-5 border ${
        completos ? "border-cream-dark" : "border-brot/40"
      }`}
    >
      <h2 className="text-sm font-medium text-warm-gray mb-1">Datos para la factura</h2>
      {completos ? (
        <p className="text-xs text-warm-gray mb-4">
          Ya tenemos todo lo que hace falta. Si algo cambió, corregilo acá.
        </p>
      ) : (
        <p className="text-xs text-text mb-4 leading-relaxed">
          Nos faltan datos para poder facturarte. Son los de tu constancia de
          AFIP y los cargás una sola vez.
        </p>
      )}

      <form onSubmit={guardar} className="space-y-4">
        <div>
          <label htmlFor="razon" className="block text-sm text-warm-gray mb-1">
            Razón social
          </label>
          <input
            id="razon"
            value={razonSocial}
            onChange={(e) => setRazonSocial(e.target.value)}
            className={INPUT}
          />
          <p className="text-xs text-warm-gray mt-1">
            El nombre legal, si es distinto del comercial. Si lo dejás vacío
            usamos «{cliente.nombre}».
          </p>
        </div>

        <div>
          <label htmlFor="cuit" className="block text-sm text-warm-gray mb-1">
            CUIT
          </label>
          <input
            id="cuit"
            value={cuit}
            onChange={(e) => setCuit(e.target.value)}
            inputMode="numeric"
            placeholder="30-12345678-9"
            className={INPUT}
          />
        </div>

        <div>
          <label htmlFor="condicion" className="block text-sm text-warm-gray mb-1">
            Condición frente al IVA
          </label>
          <select
            id="condicion"
            value={condicion}
            onChange={(e) => setCondicion(e.target.value)}
            className={INPUT}
          >
            <option value="">Sin especificar</option>
            {condiciones.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="telefono" className="block text-sm text-warm-gray mb-1">
            Teléfono
          </label>
          <input
            id="telefono"
            type="tel"
            value={telefono}
            onChange={(e) => setTelefono(e.target.value)}
            className={INPUT}
          />
        </div>

        <div>
          <span className="block text-sm text-warm-gray mb-1">Domicilio fiscal</span>
          {cliente.direccion && (
            <label className="flex items-center gap-2 text-sm text-text mb-2">
              <input
                type="checkbox"
                checked={mismaDireccion}
                onChange={(e) => setMismaDireccion(e.target.checked)}
                className="w-4 h-4 accent-brot"
              />
              Es el mismo al que nos pedís el pedido ({cliente.direccion})
            </label>
          )}
          {!mismaDireccion && (
            <input
              aria-label="Domicilio fiscal"
              value={domicilio}
              onChange={(e) => setDomicilio(e.target.value)}
              className={INPUT}
            />
          )}
        </div>

        <button
          type="submit"
          disabled={guardando}
          className="w-full py-3 bg-brot text-white rounded-lg font-medium hover:bg-brot-dark transition-colors disabled:opacity-50 min-h-[44px]"
        >
          {guardando ? "Guardando..." : "Guardar datos"}
        </button>
      </form>
    </section>
  );
}

/** El cliente llega del guard, que ya pidio /me para dejarnos pasar. Pedirlo
 *  otra vez aqui serian dos llamadas identicas en la misma carga. */
function Cuenta({ cliente }: { cliente: Cliente }) {
  const { toast } = useToast();
  const [actual, setActual] = useState("");
  const [nueva, setNueva] = useState("");
  const [repetir, setRepetir] = useState("");
  const [guardando, setGuardando] = useState(false);

  const corta = nueva.length > 0 && nueva.length < MINIMO;
  const noCoinciden = repetir.length > 0 && nueva !== repetir;
  const puede = actual.length > 0 && nueva.length >= MINIMO && nueva === repetir && !guardando;

  const guardar = async (e: React.FormEvent) => {
    e.preventDefault();
    setGuardando(true);
    try {
      await apiClienteFetch("/api/auth/cliente/cambiar-password", {
        method: "POST",
        body: JSON.stringify({ actual, nueva }),
      });
      toast("Contraseña actualizada", "success");
      setActual("");
      setNueva("");
      setRepetir("");
    } catch (e) {
      // "La contraseña actual no es correcta" llega como 422, no 401: el
      // backend lo devuelve asi justamente porque apiClienteFetch echa al
      // login ante cualquier 401, y teclear mal la contraseña no puede
      // cerrarte la sesion.
      toast(e instanceof Error ? e.message : "No se pudo cambiar", "error");
    } finally {
      setGuardando(false);
    }
  };

  const input =
    "w-full px-3 py-2.5 border border-cream-dark rounded-lg bg-cream focus:outline-none focus:ring-2 focus:ring-brot/30 text-text";

  return (
    <div className="max-w-xl mx-auto px-4 py-6 space-y-6">
      <h1 className="titulo text-2xl text-text">Mi cuenta</h1>

      {/* Lo que el cliente NO puede cambiar solo. El telefono salio de aqui
          porque ahora se edita abajo, y tenerlo en los dos sitios dejaba el
          mismo dato una vez editable y otra no. */}
      <section className="bg-card rounded-xl border border-cream-dark p-5">
        <h2 className="text-sm font-medium text-warm-gray mb-3">Tus datos</h2>
        <dl className="space-y-2 text-sm">
            <div className="flex justify-between gap-4">
              <dt className="text-warm-gray">Nombre</dt>
              <dd className="text-text text-right">{cliente.nombre}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-warm-gray">Correo</dt>
              <dd className="text-text text-right break-all">{cliente.email}</dd>
            </div>
            {cliente.direccion && (
              <div className="flex justify-between gap-4">
                <dt className="text-warm-gray">Dirección de entrega</dt>
                <dd className="text-text text-right">{cliente.direccion}</dd>
              </div>
            )}
        </dl>
        <p className="text-xs text-warm-gray mt-4 leading-relaxed">
          Para cambiar tu nombre, tu correo o la dirección a la que te
          llevamos el pedido, escribinos y lo actualizamos.
        </p>
      </section>

      <DatosFiscales cliente={cliente} />

      <section className="bg-card rounded-xl border border-cream-dark p-5">
        <h2 className="text-sm font-medium text-warm-gray mb-4">Cambiar contraseña</h2>
        <form onSubmit={guardar} className="space-y-4">
          <div>
            <label htmlFor="actual" className="block text-sm text-warm-gray mb-1">
              Contraseña actual
            </label>
            <input
              id="actual"
              type="password"
              autoComplete="current-password"
              required
              value={actual}
              onChange={(e) => setActual(e.target.value)}
              className={input}
            />
          </div>

          <div>
            <label htmlFor="nueva" className="block text-sm text-warm-gray mb-1">
              Contraseña nueva
            </label>
            <input
              id="nueva"
              type="password"
              autoComplete="new-password"
              required
              value={nueva}
              onChange={(e) => setNueva(e.target.value)}
              className={input}
            />
            <p className={`text-xs mt-1 ${corta ? "text-red-600" : "text-warm-gray"}`}>
              Mínimo {MINIMO} caracteres.
            </p>
          </div>

          <div>
            <label htmlFor="repetir" className="block text-sm text-warm-gray mb-1">
              Repetila
            </label>
            <input
              id="repetir"
              type="password"
              autoComplete="new-password"
              required
              value={repetir}
              onChange={(e) => setRepetir(e.target.value)}
              className={input}
            />
            {noCoinciden && <p className="text-xs mt-1 text-red-600">No coinciden.</p>}
          </div>

          <button
            type="submit"
            disabled={!puede}
            className="w-full py-3 bg-brot text-white rounded-lg font-medium hover:bg-brot-dark transition-colors disabled:opacity-50 min-h-[44px]"
          >
            {guardando ? "Guardando..." : "Cambiar contraseña"}
          </button>
        </form>
      </section>
    </div>
  );
}

export default function CuentaPage() {
  return (
    <CustomerAuthGuard>
      {(cliente) => (
        <div className="min-h-screen bg-cream">
          <CustomerNav nombre={cliente.nombre} />
          <Cuenta cliente={cliente} />
        </div>
      )}
    </CustomerAuthGuard>
  );
}
