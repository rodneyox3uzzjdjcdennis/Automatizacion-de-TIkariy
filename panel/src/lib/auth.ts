import "server-only";
import { cache } from "react";
import { redirect } from "next/navigation";
import { crearCliente } from "@/lib/supabase/server";

// Capa de acceso: TODA página del panel y TODA Server Action pasa por aquí antes de tocar datos.
// No basta con el proxy (una Server Action es un POST directo que hay que verificar por su cuenta).

/** Usuario con sesión válida (solo clave). Para el paso de 2FA. */
export const exigirUsuario = cache(async () => {
  const supabase = await crearCliente();
  // getUser consulta al servidor de Auth: detecta sesiones revocadas, no solo JWT bien firmados.
  const { data, error } = await supabase.auth.getUser();
  if (error || !data.user) redirect("/ingresar");
  return { supabase, user: data.user };
});

/** Usuario con clave + 2FA y que pertenece al equipo. Para todo el panel. */
export const exigirSesion = cache(async () => {
  const { supabase, user } = await exigirUsuario();

  const { data: nivel } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
  if (nivel?.currentLevel !== "aal2") redirect("/ingresar/verificar");

  // RLS solo deja leer la propia fila de equipo, así que esto confirma la membresía.
  const { data: miembro } = await supabase
    .from("equipo")
    .select("nombre")
    .eq("user_id", user.id)
    .maybeSingle();
  if (!miembro) redirect("/sin-acceso");

  return { supabase, user, nombre: miembro.nombre as string };
});
