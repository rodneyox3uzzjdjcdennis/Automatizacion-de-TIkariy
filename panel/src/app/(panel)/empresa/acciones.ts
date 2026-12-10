"use server";

import "server-only";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { exigirSesion } from "@/lib/auth";
import { TIPOS_DOCUMENTO, hoyColombia } from "@/lib/empresa";
import type { EstadoGuardado } from "@/app/(panel)/acciones";

const MAX_BYTES = 8 * 1024 * 1024; // igual que el límite del bucket

const texto = (max: number) =>
  z.string().trim().max(max).transform((t) => (t === "" ? null : t)).nullable();
const digitos = (min: number, max: number) =>
  z
    .string()
    .transform((t) => t.replace(/[^\d]/g, ""))
    .refine((t) => t === "" || (t.length >= min && t.length <= max), "Número inválido")
    .transform((t) => (t === "" ? null : t));
const opcion = <T extends string>(valores: [T, ...T[]]) =>
  z.union([z.enum(valores), z.literal("")]).transform((v) => (v === "" ? null : v));

const esquemaEmpresa = z.object({
  razon_social: texto(200),
  nit: digitos(6, 12),
  dv: digitos(1, 1),
  direccion: texto(200),
  ciudad: texto(100),
  telefono: texto(40),
  telefono_2: texto(40),
  correo: z.union([z.literal(""), z.email().max(200)]).transform((v) => (v === "" ? null : v.toLowerCase())),
  matricula_mercantil: texto(40),
  tamano: opcion(["micro", "pequena", "mediana", "grande"]),
  tiene_rup: z.boolean(),
  rep_nombre: texto(200),
  rep_cedula: digitos(5, 12),
  rep_cedula_expedicion: texto(100),
  rep_cargo: texto(100),
  suplente_nombre: texto(200),
  suplente_cedula: digitos(5, 12),
  contador_nombre: texto(200),
  contador_cedula: digitos(5, 12),
  contador_tarjeta: texto(40),
  banco: texto(100),
  cuenta_tipo: opcion(["ahorros", "corriente"]),
  cuenta_numero: z
    .string()
    .trim()
    .refine((t) => t === "" || /^[0-9-]{4,30}$/.test(t), "Número de cuenta inválido")
    .transform((t) => (t === "" ? null : t)),
});

const CAMPOS = Object.keys(esquemaEmpresa.shape).filter((k) => k !== "tiene_rup");

export async function guardarEmpresa(_: EstadoGuardado, form: FormData): Promise<EstadoGuardado> {
  const { supabase, user } = await exigirSesion();
  const crudo: Record<string, unknown> = Object.fromEntries(CAMPOS.map((k) => [k, String(form.get(k) ?? "")]));
  crudo.tiene_rup = form.get("tiene_rup") === "on";

  const datos = esquemaEmpresa.safeParse(crudo);
  if (!datos.success) {
    const campo = datos.error.issues[0]?.path[0];
    return { error: `Revisa el campo "${ETIQUETAS[String(campo)] ?? campo}": tiene un valor no válido.` };
  }

  const { error } = await supabase
    .from("empresa")
    .upsert({ id: 1, ...datos.data, actualizado: new Date().toISOString(), actualizado_por: user.id }, { onConflict: "id" });
  if (error) return { error: "No se pudo guardar. Intenta de nuevo." };

  revalidatePath("/empresa");
  return { ok: true, cuando: Date.now() };
}

const ETIQUETAS: Record<string, string> = {
  razon_social: "Razón social", nit: "NIT", dv: "DV", correo: "Correo", rep_cedula: "Cédula del representante",
  suplente_cedula: "Cédula del suplente", contador_cedula: "Cédula del contador", cuenta_numero: "Número de cuenta",
};

// Archivos -------------------------------------------------------------------

/** Tipo real por los primeros bytes; no se confía en la extensión ni en lo que diga el navegador. */
function tipoArchivo(b: Uint8Array): { ext: "pdf" | "png" | "jpg"; mime: string } | null {
  if (b[0] === 0x25 && b[1] === 0x50 && b[2] === 0x44 && b[3] === 0x46 && b[4] === 0x2d) return { ext: "pdf", mime: "application/pdf" };
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return { ext: "png", mime: "image/png" };
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return { ext: "jpg", mime: "image/jpeg" };
  return null;
}

const esquemaDocumento = z.object({
  tipo: z.enum(Object.keys(TIPOS_DOCUMENTO) as [string, ...string[]]),
  fecha_expedicion: z.iso.date(),
  descripcion: texto(200),
});

export async function subirDocumento(_: EstadoGuardado, form: FormData): Promise<EstadoGuardado> {
  const { supabase, user } = await exigirSesion();

  const datos = esquemaDocumento.safeParse({
    tipo: form.get("tipo"),
    fecha_expedicion: form.get("fecha_expedicion"),
    descripcion: String(form.get("descripcion") ?? ""),
  });
  if (!datos.success) return { error: "Elige el tipo de documento y su fecha de expedición." };
  if (datos.data.fecha_expedicion > hoyColombia() || datos.data.fecha_expedicion < "1950-01-02")
    return { error: "La fecha de expedición no puede ser futura." };

  const archivo = form.get("archivo");
  if (!(archivo instanceof File) || archivo.size === 0) return { error: "Elige el archivo." };
  if (archivo.size > MAX_BYTES) return { error: "El archivo pesa más de 8 MB." };

  const bytes = new Uint8Array(await archivo.arrayBuffer());
  const tipo = tipoArchivo(bytes);
  if (!tipo) return { error: "Solo se aceptan PDF, PNG o JPG." };

  // La ruta la arma el servidor: nada del nombre original entra en ella.
  const ruta = `${datos.data.tipo}/${crypto.randomUUID()}.${tipo.ext}`;
  const subida = await supabase.storage.from("empresa").upload(ruta, bytes, { contentType: tipo.mime, upsert: false });
  if (subida.error) return { error: "No se pudo subir el archivo. Intenta de nuevo." };

  const { error } = await supabase.from("documentos_empresa").insert({
    ...datos.data,
    ruta,
    nombre_original: archivo.name.slice(0, 200) || null,
    tamano_bytes: archivo.size,
    subido_por: user.id,
  });
  if (error) {
    await supabase.storage.from("empresa").remove([ruta]);
    return { error: "No se pudo registrar el documento. Intenta de nuevo." };
  }

  revalidatePath("/empresa");
  revalidatePath("/");
  return { ok: true, cuando: Date.now() };
}

export async function quitarDocumento(_: EstadoGuardado, form: FormData): Promise<EstadoGuardado> {
  const { supabase } = await exigirSesion();
  const id = z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER).safeParse(form.get("id"));
  if (!id.success) return { error: "Documento inválido." };

  const { data: doc } = await supabase.from("documentos_empresa").select("ruta").eq("id", id.data).maybeSingle();
  if (!doc) return { error: "Ese documento ya no existe." };

  const borrado = await supabase.storage.from("empresa").remove([doc.ruta]);
  if (borrado.error) return { error: "No se pudo borrar el archivo. Intenta de nuevo." };
  const { error } = await supabase.from("documentos_empresa").delete().eq("id", id.data);
  if (error) return { error: "No se pudo quitar el documento. Intenta de nuevo." };

  revalidatePath("/empresa");
  revalidatePath("/");
  return { ok: true, cuando: Date.now() };
}
