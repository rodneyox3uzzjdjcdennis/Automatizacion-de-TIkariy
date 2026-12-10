import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";

// Documentos fijos de la empresa y su vigencia. La vigencia es la que piden casi todos los pliegos;
// si un proceso pide otra, manda el pliego.

export type TipoDocumento = {
  nombre: string;
  /** Días desde la expedición. null: no vence. */
  vigencia: number | null;
  /** Aparece en la lista aunque no se haya subido (lo que casi siempre piden). */
  basico: boolean;
  nota: string;
};

export const TIPOS_DOCUMENTO: Record<string, TipoDocumento> = {
  camara_comercio: { nombre: "Cámara de Comercio", vigencia: 30, basico: true, nota: "Los pliegos lo piden con 30 días o menos. Se saca en la sede virtual de la CCB." },
  rut: { nombre: "RUT", vigencia: null, basico: true, nota: "No vence. Se actualiza solo si cambian los datos." },
  cedula_representante: { nombre: "Cédula del representante legal", vigencia: null, basico: true, nota: "No vence." },
  certificacion_bancaria: { nombre: "Certificación bancaria", vigencia: 30, basico: true, nota: "Casi siempre la piden con 30 días o menos." },
  parafiscales: { nombre: "Pago de seguridad social y parafiscales", vigencia: 30, basico: true, nota: "Sin revisor fiscal, la firma el representante legal (Ley 789, art. 50). Se rehace cada mes." },
  estados_financieros: { nombre: "Estados financieros", vigencia: null, basico: true, nota: "Los del último cierre, al 31 de diciembre." },
  experiencia: { nombre: "Certificación de experiencia", vigencia: null, basico: true, nota: "Contratos ya ejecutados. Se puede subir más de una." },
  rup: { nombre: "RUP", vigencia: 365, basico: false, nota: "Se renueva cada año." },
  otro: { nombre: "Otro documento", vigencia: null, basico: false, nota: "" },
};

export type DocumentoEmpresa = {
  id: number;
  tipo: string;
  descripcion: string | null;
  fecha_expedicion: string;
  nombre_original: string | null;
  tamano_bytes: number | null;
  subido: string;
};

export type Vigencia =
  | { estado: "no_vence" }
  | { estado: "vigente"; restantes: number }
  | { estado: "por_vencer"; restantes: number }
  | { estado: "vencido"; vencidoHace: number; edad: number };

/** Hoy en Colombia como "YYYY-MM-DD". */
export function hoyColombia() {
  return new Date(Date.now() - 5 * 3600 * 1000).toISOString().slice(0, 10);
}

export function diasDesde(fechaIso: string) {
  return Math.round((Date.parse(`${hoyColombia()}T00:00:00Z`) - Date.parse(`${fechaIso}T00:00:00Z`)) / 86_400_000);
}

export function vigencia(tipo: string, fechaExpedicion: string): Vigencia {
  const dias = TIPOS_DOCUMENTO[tipo]?.vigencia;
  if (dias == null) return { estado: "no_vence" };
  const edad = diasDesde(fechaExpedicion);
  const restantes = dias - edad;
  if (restantes < 0) return { estado: "vencido", vencidoHace: -restantes, edad };
  if (restantes <= 7) return { estado: "por_vencer", restantes };
  return { estado: "vigente", restantes };
}

export async function documentosEmpresa(db: SupabaseClient): Promise<DocumentoEmpresa[]> {
  const { data, error } = await db
    .from("documentos_empresa")
    .select("id,tipo,descripcion,fecha_expedicion,nombre_original,tamano_bytes,subido")
    .order("fecha_expedicion", { ascending: false })
    .order("subido", { ascending: false })
    .limit(500);
  if (error) throw new Error(`documentos_empresa: ${error.message}`);
  return (data ?? []) as DocumentoEmpresa[];
}

/** El más reciente de cada tipo (por fecha de expedición). */
export function vigentesPorTipo(docs: DocumentoEmpresa[]) {
  const mapa = new Map<string, DocumentoEmpresa>();
  for (const d of docs) if (!mapa.has(d.tipo)) mapa.set(d.tipo, d);
  return mapa;
}

/** Para avisos fuera de la página Empresa: básicos que faltan o que vencieron. */
export async function alertasDocumentos(db: SupabaseClient) {
  const vencidos: string[] = [];
  const faltan: string[] = [];
  // Un aviso no debe tumbar el Resumen (p. ej. si la migración aún no está aplicada).
  const docs = await documentosEmpresa(db).catch(() => null);
  if (!docs) return { vencidos, faltan };
  const ultimos = vigentesPorTipo(docs);
  for (const [tipo, t] of Object.entries(TIPOS_DOCUMENTO)) {
    if (!t.basico) continue;
    const d = ultimos.get(tipo);
    if (!d) faltan.push(t.nombre);
    else if (vigencia(tipo, d.fecha_expedicion).estado === "vencido") vencidos.push(t.nombre);
  }
  return { vencidos, faltan };
}
