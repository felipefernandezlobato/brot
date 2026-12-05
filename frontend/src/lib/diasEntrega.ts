/**
 * Los dias de entrega, en el lado del navegador.
 *
 * Que dias puede recibir cada cliente lo decide el backend
 * (`services/dias_entrega.py`) y llega por `GET /api/cliente/pedidos/config`.
 * Aca NO hay ninguna regla: solo la aritmetica para pintar un calendario y
 * los nombres para mostrar. Es a proposito -- hasta ahora los dias estaban
 * escritos en las dos mitades (`{2, 5}` en el router y `dow === 3 || dow === 6`
 * en el portal) y funcionaba solo porque eran constantes que nadie tocaba.
 */

/** Dias ISO: lunes=1 ... domingo=7. */
export const NOMBRE_DIA_ISO: Record<number, string> = {
  1: "Lunes",
  2: "Martes",
  3: "Miércoles",
  4: "Jueves",
  5: "Viernes",
  6: "Sábado",
  7: "Domingo",
};

/**
 * El identificador con el que el backend guarda el dia de un pedido
 * recurrente (`PedidoRecurrente.dia_entrega`): minuscula y sin tildes.
 * Tiene que coincidir EXACTAMENTE con lo que devuelve `_validar_dia()` en
 * `routers/recurrentes.py`, porque la pantalla agrupa las plantillas
 * comparando este valor.
 */
export function slugDia(iso: number): string {
  return (NOMBRE_DIA_ISO[iso] ?? "")
    .toLowerCase()
    .replace("é", "e")
    .replace("á", "a");
}

/**
 * El dia de la semana de `d` en ISO, que es como los manda el backend.
 *
 * `getDay()` coincide con ISO de lunes a sabado y solo difiere en el domingo:
 * 0 para JavaScript, 7 para ISO. De ahi el `|| 7`. Sin el, un domingo daria 0,
 * que no esta en ninguna lista -- hoy acertaria por casualidad, porque el
 * domingo no se reparte, pero por el motivo equivocado.
 */
export function isoDow(d: Date): number {
  return d.getDay() || 7;
}

/**
 * Los dias por defecto mientras no llegue `/config`: los miercoles y sabados
 * de siempre. Un `/config` caido (Render free tier duerme y el primer request
 * tarda) deja el portal comportandose como antes, no sin fechas elegibles.
 */
export const DIAS_ENTREGA_FALLBACK = [3, 6];
export const DIAS_ENTREGA_TEXTO_FALLBACK = "miércoles y sábado";
