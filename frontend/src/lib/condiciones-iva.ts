"use client";

import { useEffect, useState } from "react";
import { API_URL } from "./api";

/** Las categorias de ARCA que puede tener un cliente, servidas por el backend.
 *
 *  Es el mismo modulo (`services/iva.py`) que las VALIDA al guardar, asi que
 *  la pantalla no puede ofrecer una opcion que el guardado rechace. Escritas a
 *  mano en el navegador, las dos listas se separan en cuanto una cambie.
 *
 *  Va con `fetch` pelado y no con `apiFetch`/`apiClienteFetch` a proposito: el
 *  endpoint no pide token (es una constante publica, no un dato de nadie) y lo
 *  usan los DOS mundos -- la pantalla del obrador y la del cliente, que llevan
 *  tokens distintos. Cualquiera de los dos envoltorios ataria la lista a uno.
 *
 *  Si la peticion falla devuelve la lista vacia: el desplegable queda con solo
 *  "Sin especificar", que es visiblemente raro. Mejor eso que un respaldo
 *  escrito a mano, que es la duplicacion que este modulo viene a evitar y
 *  ademas se quedaria viejo en silencio.
 */
export function useCondicionesIva(): string[] {
  const [condiciones, setCondiciones] = useState<string[]>([]);

  useEffect(() => {
    let vivo = true;
    fetch(`${API_URL}/api/constantes/condiciones-iva`)
      .then((r) => (r.ok ? r.json() : []))
      .then((lista) => {
        if (vivo) setCondiciones(Array.isArray(lista) ? lista : []);
      })
      .catch(() => {});
    return () => {
      vivo = false;
    };
  }, []);

  return condiciones;
}
