"use client";

import { usePathname } from "next/navigation";
import { AuthGuard } from "@/components/AuthGuard";
import { Sidebar } from "@/components/Sidebar";
import { BottomNav } from "@/components/BottomNav";
import { ToastProvider } from "@/components/Toast";
import { User } from "@/lib/types";

export function AppShell({
  children,
}: {
  children: ((user: User) => React.ReactNode) | React.ReactNode;
}) {
  const pathname = usePathname();
  const isLogin = pathname === "/login";
  const isCliente = pathname.startsWith("/cliente");
  // El remito y la factura son hojas A4 para imprimir, no pantallas de la
  // app: van sin barra lateral, sin nav inferior y sin el ancho maximo del
  // contenido, para que lo que se ve sea exactamente lo que sale por la
  // impresora. Pero SI pasan por AuthGuard -- piden los datos del pedido a un
  // endpoint autenticado (y el de la factura ademas exige rol admin).
  const esHojaImpresa =
    pathname.startsWith("/entregas/remito") ||
    pathname.startsWith("/entregas/factura");

  if (isLogin || isCliente) {
    return <ToastProvider>{children as React.ReactNode}</ToastProvider>;
  }

  if (esHojaImpresa) {
    return (
      <ToastProvider>
        <AuthGuard>{() => <>{children as React.ReactNode}</>}</AuthGuard>
      </ToastProvider>
    );
  }

  return (
    <ToastProvider>
      <AuthGuard>
        {(user) => (
          <>
            <Sidebar role={user.role} />
            <BottomNav role={user.role} />
            <main className="flex-1 md:ml-56 pb-24 md:pb-0">
              <div className="max-w-6xl mx-auto px-4 py-6">
                {typeof children === "function" ? children(user) : children}
              </div>
            </main>
          </>
        )}
      </AuthGuard>
    </ToastProvider>
  );
}
