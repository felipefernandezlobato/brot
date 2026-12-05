"use client";

/* Factura — el mismo hecho comercial que el remito, con la plata encima.
 *
 * UNA sola hoja A4 y sin bloque de firma (Felipe, 2026-12-05): esto se le
 * manda al cliente, no se le hace firmar al recibir la mercaderia. Eso es lo
 * que la diferencia del remito, que son dos hojas justamente para que vuelva
 * una firmada.
 *
 * **Los precios del sistema son NETOS**, asi que el total de este papel es
 * MAS ALTO que el que muestra /entregas para el mismo pedido. No es un
 * descuadre: el resto de la app trabaja en neto y aqui se suma el IVA.
 *
 * **NO es una factura fiscal** y la hoja lo dice al pie: no hay CAE de ARCA,
 * ni punto de venta, ni numeracion de AFIP — el numero es el del remito. Ese
 * aviso no es decorativo: un papel que parece una factura autorizada sin
 * serlo es un problema peor que no tener el papel.
 *
 * El resto de criterios (papel blanco, logo a 50mm por el minimo impreso de
 * 5cm del manual, Gelica en mayusculas via .titulo, medidas en mm) estan
 * razonados en la cabecera de la pagina del remito; esta hoja los hereda.
 */

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { BrotLogo } from "@/components/BrotLogo";
import { fechaLarga, formatARS, formatCantidad } from "@/lib/format";

interface LineaFactura {
  producto_nombre: string;
  cantidad: number;
  precio_unitario: number;
  neto: number;
  iva_pct: number;
  recargo_prorrateado: number;
}

interface BucketIva {
  iva_pct: number;
  neto_gravado: number;
  iva: number;
}

interface Factura {
  comprobante: {
    numero: string;
    tipo: string;
    registro_id: number;
    etiqueta: string;
    estado: string;
    fecha_emision: string;
    fecha_entrega: string;
  };
  emisor: {
    razon_social: string;
    cuit: string;
    domicilio: string;
    telefono: string;
    condicion_iva: string;
    ingresos_brutos: string;
    inicio_actividades: string;
  };
  receptor: {
    nombre: string;
    domicilio: string;
    telefono: string;
    cuit: string;
    condicion_iva: string;
  };
  lineas: LineaFactura[];
  recargo: { pct: number; monto: number; etiqueta: string };
  iva: BucketIva[];
  totales: { neto_gravado: number; iva_total: number; total: number };
  notas: string | null;
  advertencias: {
    emisor_incompleto: string[];
    receptor_sin_cuit: boolean;
    no_entregado: boolean;
  };
}

/** 10.5 -> "10,5". Una alicuota no es plata ni una cantidad de producto, asi
 *  que no le sirve ni formatARS ni formatCantidad. */
function pct(n: number): string {
  return n.toLocaleString("es-AR", { maximumFractionDigits: 1 });
}

function Campo({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  if (!valor) return null;
  return (
    <p className="text-[9pt] leading-[1.35] text-text">
      <span className="text-warm-gray">{etiqueta} </span>
      {valor}
    </p>
  );
}

/** Una fila del bloque de totales. `fuerte` para el TOTAL final. */
function FilaTotal({
  etiqueta,
  valor,
  fuerte = false,
}: {
  etiqueta: string;
  valor: number;
  fuerte?: boolean;
}) {
  return (
    <div
      className={
        fuerte
          ? "mt-[2mm] flex items-baseline justify-between gap-6 border-t-2 border-brot pt-[2mm]"
          : "flex items-baseline justify-between gap-6"
      }
    >
      <span
        className={
          fuerte
            ? "titulo text-[11pt] text-brot"
            : "text-[9.5pt] text-warm-gray"
        }
      >
        {etiqueta}
      </span>
      <span
        className={
          fuerte
            ? "text-[13pt] font-semibold tabular-nums text-brot"
            : "text-[10pt] tabular-nums text-text"
        }
      >
        {formatARS(valor)}
      </span>
    </div>
  );
}

function Hoja({ f }: { f: Factura }) {
  const subtotalProductos = f.lineas.reduce((acc, l) => acc + l.neto, 0);
  const hayRecargo = f.recargo.monto > 0;

  return (
    <section className="hoja">
      {/* `items-start`: a diferencia del remito, aqui el bloque de la derecha
          es alto (tipo + numero + dos fechas), asi que apoyar ambos arriba es
          lo que equilibra la cabecera. */}
      <header className="flex items-start justify-between gap-8">
        <div>
          {/* Version SECUNDARIA (sin el pan) y no la principal, que es la que
              usa el remito. El manual la autoriza justo para esto (seccion
              3.1: "cuando el espacio de aplicacion no se adapte al del logo
              principal"): esta hoja lleva ademas el bloque del emisor y los
              totales, y con el principal el contenido se pasaba 12mm de la
              pagina. Los 50mm siguen por encima del minimo de 150px (3.4). */}
          <BrotLogo variante="secundario" color="verde" className="w-[50mm]" />
          <div className="mt-[3mm] space-y-[0.3mm]">
            {/* Solo si esta configurada: es la razon social LEGAL y no el
                nombre de marca, que el logo de arriba ya dice. */}
            {f.emisor.razon_social && (
              <p className="text-[10pt] font-medium text-text">
                {f.emisor.razon_social}
              </p>
            )}
            <Campo etiqueta="CUIT" valor={f.emisor.cuit} />
            <Campo etiqueta="" valor={f.emisor.domicilio} />
            <Campo etiqueta="Tel." valor={f.emisor.telefono} />
            <Campo etiqueta="" valor={f.emisor.condicion_iva} />
            <Campo etiqueta="IIBB" valor={f.emisor.ingresos_brutos} />
            <Campo
              etiqueta="Inicio de actividades"
              valor={f.emisor.inicio_actividades}
            />
          </div>
        </div>
        <div className="text-right">
          <p className="titulo text-[20pt] leading-none text-brot">
            {f.comprobante.etiqueta}
          </p>
          <p className="mt-[2mm] text-[11pt] tabular-nums text-text">
            N° {f.comprobante.numero}
          </p>
          <p className="mt-[3mm] text-[9pt] text-warm-gray">
            Fecha de emisión
          </p>
          <p className="text-[10pt] tabular-nums text-text first-letter:uppercase">
            {fechaLarga(f.comprobante.fecha_emision)}
          </p>
        </div>
      </header>

      {/* Si faltan datos del emisor, el papel lo GRITA en vez de salir con un
          hueco mudo que se lee como una factura completa. Se imprime a
          proposito (no lleva .no-print). */}
      {f.advertencias.emisor_incompleto.length > 0 && (
        <div className="mt-[5mm] border-2 border-red-600 px-[4mm] py-[2.5mm]">
          <p className="titulo text-[9pt] text-red-600">
            Faltan datos del emisor
          </p>
          <p className="mt-[1mm] text-[8.5pt] text-text">
            Sin cargar en el servidor:{" "}
            {f.advertencias.emisor_incompleto.join(", ")}. No envíes este
            comprobante hasta completarlos.
          </p>
        </div>
      )}

      <div className="mt-[5mm] h-[2pt] bg-brot" />

      <div className="mt-[5mm] grid grid-cols-2 gap-8">
        <div>
          <p className="titulo text-[8pt] text-warm-gray">Cliente</p>
          <p className="mt-[1mm] text-[13pt] font-medium text-text">
            {f.receptor.nombre || "—"}
          </p>
          <div className="mt-[1.5mm] space-y-[0.5mm]">
            <Campo etiqueta="" valor={f.receptor.domicilio} />
            <Campo etiqueta="CUIT" valor={f.receptor.cuit} />
            <Campo etiqueta="" valor={f.receptor.condicion_iva} />
            {f.advertencias.receptor_sin_cuit && (
              <p className="text-[8.5pt] text-red-600">Sin CUIT registrado</p>
            )}
          </div>
        </div>
        <div>
          <p className="titulo text-[8pt] text-warm-gray">Fecha de entrega</p>
          <p className="mt-[1mm] text-[13pt] font-medium text-text first-letter:uppercase">
            {fechaLarga(f.comprobante.fecha_entrega)}
          </p>
          {f.advertencias.no_entregado && (
            <p className="mt-[1.5mm] text-[8.5pt] text-warm-gray">
              Pedido aún no entregado ({f.comprobante.estado}).
            </p>
          )}
        </div>
      </div>

      <table className="mt-[7mm] w-full border-collapse">
        <thead>
          <tr className="border-b border-brot">
            <th className="titulo pb-[2mm] text-left text-[8pt] text-brot">
              Producto
            </th>
            <th className="titulo pb-[2mm] text-right text-[8pt] text-brot">
              Cant.
            </th>
            <th className="titulo pb-[2mm] text-right text-[8pt] text-brot">
              P. unit.
            </th>
            <th className="titulo pb-[2mm] text-right text-[8pt] text-brot">
              IVA
            </th>
            <th className="titulo pb-[2mm] text-right text-[8pt] text-brot">
              Importe
            </th>
          </tr>
        </thead>
        <tbody>
          {f.lineas.map((l, i) => (
            <tr key={i} className="border-b border-cream-dark">
              <td className="py-[2.2mm] text-[10.5pt] text-text">
                {l.producto_nombre}
              </td>
              <td className="py-[2.2mm] text-right text-[10.5pt] tabular-nums text-text">
                {formatCantidad(l.cantidad)}
              </td>
              <td className="py-[2.2mm] text-right text-[10.5pt] tabular-nums text-text">
                {formatARS(l.precio_unitario)}
              </td>
              <td className="py-[2.2mm] text-right text-[9.5pt] tabular-nums text-warm-gray">
                {pct(l.iva_pct)}%
              </td>
              <td className="py-[2.2mm] text-right text-[10.5pt] font-medium tabular-nums text-text">
                {formatARS(l.neto)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="mt-[2mm] text-[8.5pt] text-warm-gray">
        Importes netos, sin IVA.
      </p>

      {/* El recargo sale como una fila propia con su monto ENTERO, que es lo
          que el cliente reconoce. Repartido por renglon no significaria nada
          para el; su reparto entre alicuotas solo asoma abajo, en el bloque de
          IVA, que es donde tiene sentido. */}
      <div className="mt-[6mm] flex justify-end">
        <div className="w-[85mm] space-y-[1.2mm]">
          {/* Sin recargo, "Subtotal productos" y "Neto gravado" son el mismo
              numero dos veces: solo se separan cuando hay algo que sumarle. */}
          {hayRecargo && (
            <>
              <FilaTotal etiqueta="Subtotal productos" valor={subtotalProductos} />
              <FilaTotal etiqueta={f.recargo.etiqueta} valor={f.recargo.monto} />
            </>
          )}
          <FilaTotal etiqueta="Neto gravado" valor={f.totales.neto_gravado} />
          {f.iva.map((b) => (
            <FilaTotal
              key={b.iva_pct}
              etiqueta={`IVA ${pct(b.iva_pct)}% s/ ${formatARS(b.neto_gravado)}`}
              valor={b.iva}
            />
          ))}
          <FilaTotal etiqueta="Total" valor={f.totales.total} fuerte />
        </div>
      </div>

      {f.notas && (
        <div className="mt-[6mm]">
          <p className="titulo text-[8pt] text-warm-gray">Notas</p>
          <p className="mt-[1mm] text-[10pt] text-text">{f.notas}</p>
        </div>
      )}

      {/* Se come lo que sobre, asi que el pie cae siempre a la misma altura. */}
      <div className="flex-1" />

      <footer className="mt-[6mm] border-t border-cream-dark pt-[2.5mm]">
        <p className="text-[7.5pt] leading-[1.4] text-warm-gray">
          Documento no fiscal. No válido como factura electrónica: no posee CAE
          de ARCA ni numeración de punto de venta. Emitido como detalle
          comercial de la entrega N° {f.comprobante.numero}.
        </p>
      </footer>
    </section>
  );
}

export default function FacturaPage() {
  const params = useParams<{ tipo: string; id: string }>();
  const [factura, setFactura] = useState<Factura | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Factura>(`/api/entregas-b2b/factura/${params.tipo}/${params.id}`)
      .then(setFactura)
      .catch((e: unknown) =>
        setError(e instanceof Error ? e.message : "No se pudo cargar la factura"),
      );
  }, [params.tipo, params.id]);

  // Mismo criterio que el remito: se abre el dialogo de impresion solo, y de
  // ahi sale impresora o "Guardar como PDF". Dos `requestAnimationFrame`
  // porque el primero corre antes de que el navegador pinte y el preview
  // saldria vacio.
  useEffect(() => {
    if (!factura) return;
    const id = requestAnimationFrame(() => requestAnimationFrame(() => window.print()));
    return () => cancelAnimationFrame(id);
  }, [factura]);

  if (error) {
    return <div className="p-8 text-center text-red-600">{error}</div>;
  }

  if (!factura) {
    return <div className="p-8 text-center text-warm-gray">Cargando...</div>;
  }

  return (
    <div className="hoja-root">
      <div className="no-print sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-cream-dark bg-card px-4 py-3">
        <button
          type="button"
          onClick={() => window.close()}
          className="text-sm text-warm-gray transition-colors hover:text-text"
        >
          ← Cerrar
        </button>
        <p className="text-sm text-warm-gray">
          {factura.comprobante.etiqueta} {factura.comprobante.numero} ·{" "}
          {factura.receptor.nombre}
        </p>
        <button
          type="button"
          onClick={() => window.print()}
          className="min-h-[44px] rounded-xl bg-brot px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brot-dark"
        >
          Imprimir o guardar PDF
        </button>
      </div>

      <Hoja f={factura} />
    </div>
  );
}
