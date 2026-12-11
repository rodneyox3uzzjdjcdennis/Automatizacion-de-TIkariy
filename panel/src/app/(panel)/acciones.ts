"use server";

import "server-only";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { exigirSesion } from "@/lib/auth";
import { ESTADO_INTERNO, ESTADO_PROVEEDOR } from "@/lib/formato";

export type EstadoGuardado = { ok?: boolean; error?: string; cuando?: number } | undefined;

const id = z.coerce.number().int().positive().max(Number.MAX_SAFE_INTEGER);
const texto = (max: number) =>
  z.string().trim().max(max).transform((t) => (t === "" ? null : t)).nullable();

const esquemaProceso = z.object({
  proceso_id: id,
  estado_interno: z.enum(Object.keys(ESTADO_INTERNO) as [string, ...string[]]),
  responsable: texto(120),
  notas: texto(4000),
  valor_ofertado: z
    .string()
    .trim()
    .transform((t) => t.replace(/[^\d]/g, ""))
    .transform((t) => (t === "" ? null : Number(t)))
    .refine((n) => n === null || (Number.isSafeInteger(n) && n >= 0), "Valor inválido"),
});

export async function guardarSeguimiento(_: EstadoGuardado, form: FormData): Promise<EstadoGuardado> {
  // Una Server Action es un POST directo: se verifica sesión, 2FA y equipo aquí también.
  const { supabase, user } = await exigirSesion();
  const datos = esquemaProceso.safeParse({
    proceso_id: form.get("proceso_id"),
    estado_interno: form.get("estado_interno"),
    responsable: form.get("responsable") ?? "",
    notas: form.get("notas") ?? "",
    valor_ofertado: form.get("valor_ofertado") ?? "",
  });
  if (!datos.success) return { error: "Revisa los datos: hay un campo con un valor no válido." };

  const { error } = await supabase
    .from("seguimiento")
    .upsert({ ...datos.data, actualizado: new Date().toISOString(), actualizado_por: user.id }, { onConflict: "proceso_id" });
  if (error) return { error: "No se pudo guardar. Intenta de nuevo." };

  revalidatePath(`/presentables/${datos.data.proceso_id}`);
  revalidatePath("/seguimiento");
  return { ok: true, cuando: Date.now() };
}

const esquemaProveedor = z.object({
  proveedor_id: id,
  estado: z.enum(Object.keys(ESTADO_PROVEEDOR) as [string, ...string[]]),
  notas: texto(4000),
});

export async function guardarContacto(_: EstadoGuardado, form: FormData): Promise<EstadoGuardado> {
  const { supabase, user } = await exigirSesion();
  const datos = esquemaProveedor.safeParse({
    proveedor_id: form.get("proveedor_id"),
    estado: form.get("estado"),
    notas: form.get("notas") ?? "",
  });
  if (!datos.success) return { error: "Revisa los datos: hay un campo con un valor no válido." };

  const { error } = await supabase
    .from("seguimiento_proveedores")
    .upsert({ ...datos.data, actualizado: new Date().toISOString(), actualizado_por: user.id }, { onConflict: "proveedor_id" });
  if (error) return { error: "No se pudo guardar. Intenta de nuevo." };

  const contrato = Number(form.get("contrato_id"));
  if (Number.isSafeInteger(contrato) && contrato > 0) revalidatePath(`/adjudicados/${contrato}`);
  revalidatePath("/seguimiento");
  revalidatePath("/competencia");
  return { ok: true, cuando: Date.now() };
}

// NIT de una entidad tal como lo trae SECOP II (solo dígitos).
const esquemaColegio = z.object({
  nit_entidad: z.string().trim().regex(/^\d{5,15}$/),
  estado: z.enum(Object.keys(ESTADO_PROVEEDOR) as [string, ...string[]]),
  notas: texto(4000),
});

export async function guardarContactoColegio(_: EstadoGuardado, form: FormData): Promise<EstadoGuardado> {
  const { supabase, user } = await exigirSesion();
  const datos = esquemaColegio.safeParse({
    nit_entidad: form.get("nit_entidad"),
    estado: form.get("estado"),
    notas: form.get("notas") ?? "",
  });
  if (!datos.success) return { error: "Revisa los datos: hay un campo con un valor no válido." };

  const { error } = await supabase
    .from("seguimiento_colegios")
    .upsert({ ...datos.data, actualizado: new Date().toISOString(), actualizado_por: user.id }, { onConflict: "nit_entidad" });
  if (error) return { error: "No se pudo guardar. Intenta de nuevo." };

  revalidatePath(`/colegios/${datos.data.nit_entidad}`);
  revalidatePath("/colegios");
  return { ok: true, cuando: Date.now() };
}
