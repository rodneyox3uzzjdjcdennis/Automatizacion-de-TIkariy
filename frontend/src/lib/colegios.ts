// Colegios que compran por régimen especial (v_colegios, compras_colegios): ver backend/supabase/migrations/*_colegios.sql.

// Lo que compran, como lo nombra el perfil (coincidencias.producto): "papeleria", "material didactico"…
export const LINEAS_COLEGIO: Record<string, string> = {
  "material didactico": "Material didáctico",
  "material pedagogico": "Material pedagógico",
  "implementos deportivos": "Implementos deportivos",
  "instrumentos musicales": "Instrumentos musicales",
  "mobiliario escolar": "Mobiliario escolar",
  "ambientes de aprendizaje": "Ambientes de aprendizaje",
  "parque infantil": "Parque infantil",
  juguete: "Juguetes",
  menaje: "Menaje",
  papeleria: "Papelería",
};

export type Colegio = {
  nit_entidad: string;
  entidad: string;
  departamento: string | null;
  ciudad: string | null;
  compras: number;
  compras_alta: number;
  valor_total: number;
  ultima_compra: string | null;
  primera_compra: string | null;
  que_compra: string[] | null;
  proveedores: string[] | null;
  estado_contacto: string;
  notas: string | null;
};

export function nombreLinea(t: string) {
  return LINEAS_COLEGIO[t] ?? t.charAt(0).toUpperCase() + t.slice(1);
}
