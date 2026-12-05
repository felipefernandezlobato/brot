"use client";

/* Remito — la hoja que viaja con el pedido y vuelve firmada.
 *
 * Dos paginas A4 identicas salvo la etiqueta del pie: ORIGINAL se la queda el
 * cliente, DUPLICADO vuelve al obrador firmado por el (Felipe, 2026-12-05).
 *
 * NO LLEVA PRECIOS, y eso es una decision, no un olvido. El remito sirve para
 * que el cliente controle lo que le llega y firme que lo recibio; la plata va
 * por otro lado. Si alguien le anade importes mas adelante, que sea porque
 * Felipe lo pidio.
 *
 * **El papel se imprime blanco, sin fondo.** La regla de CLAUDE.md de "nada de
 * blanco puro" es sobre las tarjetas de la app sobre fondo calido, no sobre
 * esto: un fondo Blanco harina a sangre en A4 es un bano de toner que en laser
 * sale moteado, y los navegadores ni siquiera imprimen fondos por defecto. La
 * marca entra por la tinta (logo, filete y titulos en Verde Brot), que es
 * justo lo que el manual llama color protagonista.
 *
 * Medidas del manual: logo principal a 50mm, por encima del minimo impreso de
 * 5cm (seccion 3.4). Gelica en mayusculas para titulos via .titulo, New Reason
 * para el cuerpo (seccion 4.3). El logo va tal cual, sin recolorear ni
 * deformar (seccion 3.5).
 */

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { BrotLogo } from "@/components/BrotLogo";
import { formatCantidad } from "@/lib/format";

interface LineaRemito {
  producto_nombre: string;
  cantidad: number;
}

interface Remito {
  numero: string;
  tipo: string;
  cliente_nombre: string;
  fecha_entrega: string;
  estado: string;
  notas: string | null;
  lineas: LineaRemito[];
  total_unidades: number;
}

// Fecha larga y en castellano: el remito lo lee una persona con el pedido
// delante, no una tabla. "sabado 6 de diciembre de 2026" no se puede
// confundir, "06/12/26" sí.
function fechaLarga(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("es-AR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

function Hoja({ remito, copia }: { remito: Remito; copia: "ORIGINAL" | "DUPLICADO" }) {
  return (
    <section className="hoja">
      {/* `items-end` y no `items-start`: el logo principal es alto (lleva el
          pan encima de la palabra) y con los dos bloques arrancando arriba el
          "REMITO" quedaba flotando solo en una esquina. Apoyados en la misma
          linea de base, la cabecera se lee como una pieza. */}
      <header className="flex items-end justify-between gap-8">
        <BrotLogo variante="principal" color="verde" className="w-[50mm]" />
        <div className="text-right">
          <p className="titulo text-[20pt] leading-none text-brot">Remito</p>
          <p className="mt-[2mm] text-[11pt] tabular-nums text-text">
            N° {remito.numero}
          </p>
        </div>
      </header>

      <div className="mt-[6mm] h-[2pt] bg-brot" />

      <div className="mt-[7mm] grid grid-cols-2 gap-8">
        <div>
          <p className="titulo text-[8pt] text-warm-gray">Cliente</p>
          <p className="mt-[1mm] text-[13pt] font-medium text-text">
            {remito.cliente_nombre || "—"}
          </p>
        </div>
        <div>
          <p className="titulo text-[8pt] text-warm-gray">Fecha de entrega</p>
          <p className="mt-[1mm] text-[13pt] font-medium text-text first-letter:uppercase">
            {fechaLarga(remito.fecha_entrega)}
          </p>
        </div>
      </div>

      <table className="mt-[9mm] w-full border-collapse">
        <thead>
          <tr className="border-b border-brot">
            <th className="titulo pb-[2mm] text-left text-[8pt] text-brot">Producto</th>
            <th className="titulo pb-[2mm] text-right text-[8pt] text-brot">Cantidad</th>
          </tr>
        </thead>
        <tbody>
          {remito.lineas.map((l, i) => (
            <tr key={i} className="border-b border-cream-dark">
              <td className="py-[2.6mm] text-[11pt] text-text">{l.producto_nombre}</td>
              <td className="py-[2.6mm] text-right text-[11pt] font-medium tabular-nums text-text">
                {formatCantidad(l.cantidad)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="mt-[2mm] text-right text-[9pt] tabular-nums text-warm-gray">
        {remito.lineas.length} producto{remito.lineas.length !== 1 ? "s" : ""}
        {" · "}
        {formatCantidad(remito.total_unidades)} unidades
      </p>

      {remito.notas && (
        <div className="mt-[7mm]">
          <p className="titulo text-[8pt] text-warm-gray">Notas</p>
          <p className="mt-[1mm] text-[10pt] text-text">{remito.notas}</p>
        </div>
      )}

      {/* Empuja la firma al pie: la hoja es flex y esto se come lo que sobre,
          asi que el bloque de firma cae siempre a la misma altura tenga el
          pedido tres lineas o veinte. */}
      <div className="flex-1" />

      <div className="mt-[10mm]">
        <p className="titulo text-[9pt] text-brot">Recibí conforme</p>
        <div className="mt-[11mm] grid grid-cols-2 gap-10">
          <div className="border-t border-text pt-[1.5mm] text-[8pt] text-warm-gray">
            Firma
          </div>
          <div className="border-t border-text pt-[1.5mm] text-[8pt] text-warm-gray">
            Aclaración
          </div>
        </div>
      </div>

      <footer className="mt-[8mm] flex items-end justify-between">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/ilustraciones/personaje-reparto.svg"
          alt=""
          className="h-[24mm] w-auto"
          draggable={false}
        />
        <p className="titulo text-[9pt] tracking-[0.2em] text-warm-gray">{copia}</p>
      </footer>
    </section>
  );
}

export default function RemitoPage() {
  const params = useParams<{ tipo: string; id: string }>();
  const [remito, setRemito] = useState<Remito | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Remito>(`/api/entregas-b2b/remito/${params.tipo}/${params.id}`)
      .then(setRemito)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "No se pudo cargar el remito"),
      );
  }, [params.tipo, params.id]);

  // Abre el dialogo de impresion solo, en cuanto la hoja esta dibujada: desde
  // ahi se elige impresora o "Guardar como PDF", que son las dos salidas que
  // hacen falta. Dos `requestAnimationFrame` porque el primero se dispara
  // antes de que el navegador haya pintado, y entonces el preview sale vacio.
  useEffect(() => {
    if (!remito) return;
    const id = requestAnimationFrame(() => requestAnimationFrame(() => window.print()));
    return () => cancelAnimationFrame(id);
  }, [remito]);

  if (error) {
    return (
      <div className="p-8 text-center text-red-600">
        {error}
      </div>
    );
  }

  if (!remito) {
    return <div className="p-8 text-center text-warm-gray">Cargando...</div>;
  }

  return (
    <div className="remito-root">
      {/* Barra de pantalla. `no-print` la quita del papel. */}
      <div className="no-print sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-cream-dark bg-card px-4 py-3">
        <button
          type="button"
          onClick={() => window.close()}
          className="text-sm text-warm-gray transition-colors hover:text-text"
        >
          ← Cerrar
        </button>
        <p className="text-sm text-warm-gray">
          Remito {remito.numero} · {remito.cliente_nombre}
        </p>
        <button
          type="button"
          onClick={() => window.print()}
          className="min-h-[44px] rounded-xl bg-brot px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brot-dark"
        >
          Imprimir o guardar PDF
        </button>
      </div>

      <Hoja remito={remito} copia="ORIGINAL" />
      <Hoja remito={remito} copia="DUPLICADO" />
    </div>
  );
}
