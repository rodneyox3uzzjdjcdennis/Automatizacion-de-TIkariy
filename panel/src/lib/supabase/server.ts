import "server-only";
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { env } from "@/lib/env";
import { ajustarCookie, opcionesCookie } from "./cookies";

// Cliente de Supabase con la sesión del usuario. Un cliente nuevo por petición.
export async function crearCliente() {
  const almacen = await cookies();
  const { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY } = env();

  return createServerClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
    cookieOptions: opcionesCookie,
    cookies: {
      getAll: () => almacen.getAll(),
      setAll: (lista) => {
        try {
          for (const { name, value, options } of lista) {
            almacen.set(name, value, ajustarCookie(options));
          }
        } catch {
          // Un Server Component no puede escribir cookies; ya lo hace el proxy en cada petición.
        }
      },
    },
  });
}
