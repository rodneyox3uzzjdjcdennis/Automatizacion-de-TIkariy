import "server-only";
import { z } from "zod";

// Variables de entorno del servidor. Ninguna lleva el prefijo NEXT_PUBLIC_, así que nunca
// llegan al navegador: el navegador no habla con Supabase, solo con este servidor.
// La service_role key NO va aquí: el panel trabaja con la sesión del usuario y RLS.
const esquema = z.object({
  SUPABASE_URL: z.url().startsWith("https://"),
  SUPABASE_PUBLISHABLE_KEY: z.string().min(20),
});

function leer() {
  const r = esquema.safeParse({
    SUPABASE_URL: process.env.SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY: process.env.SUPABASE_PUBLISHABLE_KEY,
  });
  if (!r.success) {
    // Solo los nombres de las variables, nunca sus valores.
    const faltan = r.error.issues.map((i) => i.path.join(".")).join(", ");
    throw new Error(`Variables de entorno inválidas o ausentes: ${faltan}`);
  }
  if (esClaveSecreta(r.data.SUPABASE_PUBLISHABLE_KEY)) {
    throw new Error("SUPABASE_PUBLISHABLE_KEY tiene una clave secreta; usa la publishable/anon.");
  }
  return r.data;
}

// Evita que por error se configure la service_role (salta RLS) en lugar de la clave pública.
function esClaveSecreta(clave: string) {
  if (clave.startsWith("sb_secret_")) return true;
  if (clave.startsWith("eyJ")) {
    try {
      const carga = JSON.parse(Buffer.from(clave.split(".")[1], "base64url").toString("utf8"));
      return carga?.role !== "anon";
    } catch {
      return true;
    }
  }
  return false;
}

let cache: z.infer<typeof esquema> | undefined;
export function env() {
  cache ??= leer();
  return cache;
}
