import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface PermissionsMap {
  role: string;
  all_allowed?: boolean;
  permissions?: Record<string, boolean>;
}

let cachedPermissions: PermissionsMap | null = null;

export async function loadPermissions(): Promise<PermissionsMap> {
  if (cachedPermissions) return cachedPermissions;
  const perms = await apiFetch<PermissionsMap>("/api/permisos/mi-rol");
  cachedPermissions = perms;
  return perms;
}

export function clearPermissionsCache() {
  cachedPermissions = null;
}

/** Si el usuario es admin. `null` mientras se resuelve.
 *
 *  Distinto de `usePermission`: hay cosas cuyo porton es el ROL y no la tabla
 *  de permisos, para que no se puedan encender sin querer desde la pantalla
 *  de permisos. Es el caso de todo lo que expone facturacion de un cliente
 *  (la ficha de cliente, las estadisticas mensuales, la factura), que en el
 *  backend van con `require_admin` pelado.
 *
 *  Esconder el boton es solo cortesia: el porton de verdad es el backend.
 *
 *  Nacio con la factura (2026-12-05) y las otras tres pantallas se migraron
 *  en el mismo cambio. Un helper nuevo conviviendo con las copias que venia
 *  a sustituir es justo lo que produce la deriva que este repo documenta.
 */
export function useEsAdmin(): boolean | null {
  const [esAdmin, setEsAdmin] = useState<boolean | null>(null);

  useEffect(() => {
    loadPermissions()
      .then((p) => setEsAdmin(p.role === "admin"))
      // Si la peticion falla, NO admin: esconder un boton de mas es gratis y
      // el porton de verdad esta en el backend. Sin el catch queda una
      // promesa rechazada sin manejar y `esAdmin` en null para siempre.
      .catch(() => setEsAdmin(false));
  }, []);

  return esAdmin;
}

export function usePermission(module: string, action: string): boolean | null {
  const [allowed, setAllowed] = useState<boolean | null>(null);

  useEffect(() => {
    loadPermissions().then((perms) => {
      if (perms.all_allowed) {
        setAllowed(true);
      } else {
        setAllowed(perms.permissions?.[`${module}.${action}`] ?? false);
      }
    });
  }, [module, action]);

  return allowed;
}
