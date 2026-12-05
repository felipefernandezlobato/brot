"use client";

/* El andamiaje que comparten los papeles imprimibles: remito y factura.
 *
 * Lo que vive aqui es todo lo que NO es el papel — la carga del dato, los
 * estados de error y de espera, la barra de pantalla (que no se imprime) y
 * el truco para abrir el dialogo de impresion. Cada hoja aporta solo su
 * contenido via `children`.
 *
 * Estaba copiado literal en las dos paginas, ~45 lineas incluido el
 * comentario del doble `requestAnimationFrame`. Es el patron que este repo
 * ya documenta como fuente de deriva (`EstadoPedidoBadge`, `PieEntrega`,
 * `components/stats/common.tsx`): el dia que el truco de impresion haya que
 * cambiarlo, se arregla en una hoja y no en la otra. El backend ya tenia su
 * mitad compartida en `services/comprobantes.py`; esta es la del navegador.
 *
 * Es presentacional y generico a proposito: no sabe de remitos ni de
 * facturas, ni de roles. El porton de admin de la factura lo pone la pagina
 * que la abre, y el de verdad esta en el backend.
 */

import { useEffect, useState, type ReactNode } from "react";
import { apiFetch } from "@/lib/api";

interface Props<T> {
  /** Endpoint del que sale el comprobante. */
  url: string;
  /** Lo que se lee en la barra de pantalla una vez cargado. */
  titulo: (dato: T) => ReactNode;
  /** Que decir si la carga falla. */
  mensajeError: string;
  /** Las hojas. Una para la factura, dos para el remito. */
  children: (dato: T) => ReactNode;
}

export default function HojaImprimible<T>({
  url,
  titulo,
  mensajeError,
  children,
}: Props<T>) {
  const [dato, setDato] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<T>(url)
      .then(setDato)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : mensajeError));
  }, [url, mensajeError]);

  // Abre el dialogo de impresion solo, en cuanto la hoja esta dibujada: desde
  // ahi se elige impresora o "Guardar como PDF", que son las dos salidas que
  // hacen falta. Dos `requestAnimationFrame` porque el primero se dispara
  // antes de que el navegador haya pintado, y entonces el preview sale vacio.
  useEffect(() => {
    if (!dato) return;
    const id = requestAnimationFrame(() => requestAnimationFrame(() => window.print()));
    return () => cancelAnimationFrame(id);
  }, [dato]);

  if (error) {
    return <div className="p-8 text-center text-red-600">{error}</div>;
  }

  if (!dato) {
    return <div className="p-8 text-center text-warm-gray">Cargando...</div>;
  }

  return (
    <div className="hoja-root">
      {/* Barra de pantalla. `no-print` la quita del papel. */}
      <div className="no-print sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-cream-dark bg-card px-4 py-3">
        <button
          type="button"
          onClick={() => window.close()}
          className="min-h-[44px] px-2 text-sm text-warm-gray transition-colors hover:text-text"
        >
          ← Cerrar
        </button>
        <p className="text-sm text-warm-gray">{titulo(dato)}</p>
        <button
          type="button"
          onClick={() => window.print()}
          className="min-h-[44px] rounded-xl bg-brot px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brot-dark"
        >
          Imprimir o guardar PDF
        </button>
      </div>

      {children(dato)}
    </div>
  );
}
