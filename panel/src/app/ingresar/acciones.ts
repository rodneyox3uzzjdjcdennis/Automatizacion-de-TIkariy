"use server";

import "server-only";
import { redirect } from "next/navigation";
import { z } from "zod";
import { exigirUsuario } from "@/lib/auth";
import { crearCliente } from "@/lib/supabase/server";

export type Estado = { error?: string } | undefined;
export type EstadoRegistro =
  | { error?: string; factorId?: undefined; qr?: undefined; secreto?: undefined }
  | { error?: string; factorId: string; qr: string; secreto: string };

const credenciales = z.object({
  correo: z.email().max(254),
  clave: z.string().min(1).max(200),
});
const codigo = z.string().regex(/^\d{6}$/);

// Mensaje único: no revela si el correo existe.
const ERROR_INGRESO = "Correo o contraseña incorrectos.";
const ERROR_CODIGO = "Código incorrecto o vencido. Prueba con el siguiente.";

export async function ingresar(_: Estado, form: FormData): Promise<Estado> {
  const datos = credenciales.safeParse({ correo: form.get("correo"), clave: form.get("clave") });
  if (!datos.success) return { error: ERROR_INGRESO };

  const supabase = await crearCliente();
  const { error } = await supabase.auth.signInWithPassword({
    email: datos.data.correo,
    password: datos.data.clave,
  });
  if (error) return { error: error.status === 429 ? "Demasiados intentos. Espera unos minutos." : ERROR_INGRESO };

  redirect("/ingresar/verificar");
}

/** Segundo paso: código de la app de autenticación para un factor ya registrado. */
export async function verificarCodigo(_: Estado, form: FormData): Promise<Estado> {
  const { supabase } = await exigirUsuario();
  const c = codigo.safeParse(form.get("codigo"));
  if (!c.success) return { error: ERROR_CODIGO };

  // El factor sale del servidor, nunca del formulario.
  const { data } = await supabase.auth.mfa.listFactors();
  const factor = data?.totp?.[0];
  if (!factor) redirect("/ingresar/verificar");

  const { error } = await supabase.auth.mfa.challengeAndVerify({ factorId: factor.id, code: c.data });
  if (error) return { error: error.status === 429 ? "Demasiados intentos. Espera unos minutos." : ERROR_CODIGO };

  redirect("/");
}

/** Primer ingreso: crea el factor TOTP y devuelve el QR para escanearlo. */
export async function iniciarRegistro2FA(): Promise<EstadoRegistro> {
  const { supabase } = await exigirUsuario();

  const { data: factores } = await supabase.auth.mfa.listFactors();
  if (factores?.totp?.length) redirect("/ingresar/verificar"); // ya tiene uno verificado

  // Limpia intentos de registro que quedaron a medias.
  for (const f of factores?.all ?? []) {
    if (f.status === "unverified") await supabase.auth.mfa.unenroll({ factorId: f.id });
  }

  const { data, error } = await supabase.auth.mfa.enroll({
    factorType: "totp",
    friendlyName: "Panel Tikariy",
    issuer: "Tikariy",
  });
  if (error || !data) return { error: "No se pudo iniciar el registro. Intenta de nuevo." };

  return { factorId: data.id, qr: data.totp.qr_code, secreto: data.totp.secret };
}

export async function confirmarRegistro2FA(_: Estado, form: FormData): Promise<Estado> {
  const { supabase } = await exigirUsuario();
  const c = codigo.safeParse(form.get("codigo"));
  const factorId = String(form.get("factorId") ?? "");
  if (!c.success) return { error: ERROR_CODIGO };

  // El factor tiene que ser de este usuario y estar sin verificar.
  const { data } = await supabase.auth.mfa.listFactors();
  const factor = data?.all.find((f) => f.id === factorId && f.status === "unverified");
  if (!factor) return { error: "El registro venció. Vuelve a empezar." };

  const { error } = await supabase.auth.mfa.challengeAndVerify({ factorId: factor.id, code: c.data });
  if (error) return { error: ERROR_CODIGO };

  redirect("/");
}

export async function salir() {
  const supabase = await crearCliente();
  await supabase.auth.signOut({ scope: "local" });
  redirect("/ingresar");
}
