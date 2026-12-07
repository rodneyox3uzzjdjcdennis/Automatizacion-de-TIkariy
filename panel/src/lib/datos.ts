import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";

// Consultas del panel. Siempre con el cliente de la sesión (exigirSesion): RLS decide qué se ve.

export type Presentable = {
  id: number;
  fuente: string;
  id_proceso: string;
  referencia: string;
  entidad: string | null;
  departamento: string | null;
  ciudad: string | null;
  nombre: string;
  descripcion: string | null;
  modalidad: string;
  precio_base: number;
  fecha_publicacion: string;
  fecha_cierre: string | null;
  url: string;
  nivel: string | null;
  puntaje: number | null;
  motivo: string | null;
  urgente: boolean;
  estado_interno: string;
  primera_vez_visto: string;
  notificado: string | null;
  documentos: number;
  veredicto: string | null;
  cobertura: number | null;
  resumen_cotejo: string | null;
};

const COLUMNAS_PRESENTABLE =
  "id,fuente,id_proceso,referencia,entidad,departamento,ciudad,nombre,descripcion,modalidad,precio_base," +
  "fecha_publicacion,fecha_cierre,url,nivel,puntaje,motivo,urgente,estado_interno,primera_vez_visto,notificado," +
  "documentos,veredicto,cobertura,resumen_cotejo";

const RANGO_NIVEL: Record<string, number> = { alta: 0, media: 1, baja: 2 };
const RANGO_VEREDICTO: Record<string, number> = { alto: 0, parcial: 1, bajo: 2, sin_datos: 3 };

/** Mismo orden que el boletín: prioridad, luego catálogo, luego el que cierra primero. */
export function ordenarPresentables(filas: Presentable[]) {
  return [...filas].sort(
    (a, b) =>
      (RANGO_NIVEL[a.nivel ?? ""] ?? 9) - (RANGO_NIVEL[b.nivel ?? ""] ?? 9) ||
      (RANGO_VEREDICTO[a.veredicto ?? ""] ?? 9) - (RANGO_VEREDICTO[b.veredicto ?? ""] ?? 9) ||
      (a.fecha_cierre ?? "9999").localeCompare(b.fecha_cierre ?? "9999"),
  );
}

export async function presentables(db: SupabaseClient): Promise<Presentable[]> {
  const { data, error } = await db.from("v_presentables_cotejo").select(COLUMNAS_PRESENTABLE).limit(1000);
  if (error) throw new Error(`presentables: ${error.message}`);
  return ordenarPresentables((data ?? []) as unknown as Presentable[]);
}

export type Adjudicado = {
  id: number;
  fuente: string;
  id_contrato: string;
  entidad: string | null;
  departamento: string | null;
  ciudad: string | null;
  objeto: string;
  modalidad: string | null;
  valor: number | null;
  fecha_firma: string | null;
  url: string | null;
  nivel: string | null;
  proveedor_id: number | null;
  proveedor: string | null;
  tipo_empresa: string | null;
  correo: string | null;
  telefono: string | null;
  veredicto: string | null;
  cobertura: number | null;
  notificado: string | null;
};

export const COLUMNAS_ADJUDICADO =
  "id,fuente,id_contrato,entidad,departamento,ciudad,objeto,modalidad,valor,fecha_firma,url,nivel," +
  "proveedor_id,proveedor,tipo_empresa,correo,telefono,veredicto,cobertura,notificado";

/** Hora de Colombia como texto sin zona, para comparar con las fechas de SECOP. */
export function haceDias(dias: number) {
  const d = new Date(Date.now() - 5 * 3600 * 1000 - dias * 86_400_000);
  return d.toISOString().slice(0, 19);
}

/** Deja solo letras, números y espacios: el texto va dentro de un filtro de PostgREST. */
export function limpiarBusqueda(q: string | string[] | undefined) {
  const t = (Array.isArray(q) ? q[0] : q) ?? "";
  return t.normalize("NFC").replace(/[^\p{L}\p{N}\s]/gu, " ").replace(/\s+/g, " ").trim().slice(0, 60);
}

export function param(v: string | string[] | undefined) {
  return (Array.isArray(v) ? v[0] : v) ?? "";
}

export function esPersonaNatural(tipoEmpresa: string | null | undefined) {
  return !!tipoEmpresa && /persona natural/i.test(tipoEmpresa);
}

export type Corrida = {
  id: number;
  tipo: string;
  iniciada: string;
  terminada: string | null;
  estado: string;
  estadisticas: Record<string, unknown> | null;
  error: string | null;
};

export async function ultimasCorridas(db: SupabaseClient, limite = 40): Promise<Corrida[]> {
  const { data } = await db
    .from("corridas")
    .select("id,tipo,iniciada,terminada,estado,estadisticas,error")
    .order("iniciada", { ascending: false })
    .limit(limite);
  return (data ?? []) as Corrida[];
}
