export interface User {
  id: number;
  name: string;
  role: "admin" | "staff";
}

export interface Cliente {
  id: number;
  email: string;
  nombre: string;
  telefono?: string;
  direccion?: string;
  // Dos puertas distintas: verificar el correo es cosa del cliente, aprobar
  // el alta es cosa de BROT. `puede_pedir` es que las dos esten abiertas.
  email_verificado: boolean;
  aprobado: boolean;
  puede_pedir: boolean;
  // Datos fiscales, que el cliente carga el mismo en /cliente/cuenta.
  // `direccion` (arriba) es la de ENTREGA y para el es de solo lectura;
  // `domicilio_fiscal` es el legal. Son dos cosas distintas a proposito: ver
  // el modelo ClienteB2B en el backend.
  razon_social?: string | null;
  cuit?: string | null;
  condicion_iva?: string | null;
  domicilio_fiscal?: string | null;
  datos_fiscales_completos: boolean;
}

export interface Categoria {
  id: number;
  nombre: string;
  tipo: "ingrediente" | "receta";
  margen_objetivo?: number;
  orden?: number;
}

export interface Permission {
  id: number;
  role: string;
  module: string;
  action: string;
  allowed: boolean;
}

export interface SubrecetaOpt {
  id: number;
  nombre: string;
  unidad_rendimiento: string | null;
  porciones_por_lote: number;
  costo_por_porcion: number;
}
