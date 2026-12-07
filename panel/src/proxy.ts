import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { env } from "@/lib/env";
import { ajustarCookie, opcionesCookie } from "@/lib/supabase/cookies";

// Primera barrera de cada petición:
//   1. CSP con nonce por petición (solo corren los scripts que firma el servidor).
//   2. Refresca la sesión de Supabase.
//   3. Sin sesión, manda a /ingresar; con sesión pero sin 2FA, a /ingresar/verificar.
// No es la única barrera: cada página y cada Server Action vuelve a verificar (src/lib/auth.ts),
// y la base exige usuario del equipo con 2FA en RLS.

const RUTA_INGRESO = "/ingresar";
const RUTA_2FA = "/ingresar/verificar";

function politica(nonce: string) {
  const dev = process.env.NODE_ENV === "development";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' ${dev ? "'unsafe-inline'" : `'nonce-${nonce}'`}`,
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "manifest-src 'self'",
    "worker-src 'self'",
    ...(dev ? [] : ["upgrade-insecure-requests"]),
  ].join("; ");
}

export async function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const csp = politica(nonce);

  const cabeceras = new Headers(request.headers);
  cabeceras.set("x-nonce", nonce);
  cabeceras.set("Content-Security-Policy", csp);

  let respuesta = NextResponse.next({ request: { headers: cabeceras } });
  let cabecerasCache: Record<string, string> = {};

  const { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY } = env();
  const supabase = createServerClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
    cookieOptions: opcionesCookie,
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (lista, cache) => {
        for (const { name, value } of lista) request.cookies.set(name, value);
        cabeceras.set("cookie", request.cookies.toString());
        respuesta = NextResponse.next({ request: { headers: cabeceras } });
        for (const { name, value, options } of lista) {
          respuesta.cookies.set(name, value, ajustarCookie(options));
        }
        cabecerasCache = { ...cabecerasCache, ...(cache ?? {}) };
      },
    },
  });

  // getClaims valida la firma del JWT y refresca la sesión si hace falta.
  const { data } = await supabase.auth.getClaims();
  const claims = data?.claims;
  const ruta = request.nextUrl.pathname;

  let destino: string | null = null;
  if (!claims) {
    if (ruta !== RUTA_INGRESO) destino = RUTA_INGRESO;
  } else if (claims.aal !== "aal2") {
    if (ruta !== RUTA_2FA && ruta !== RUTA_INGRESO) destino = RUTA_2FA;
  } else if (ruta === RUTA_INGRESO || ruta === RUTA_2FA) {
    destino = "/";
  }

  if (destino) {
    const redir = NextResponse.redirect(new URL(destino, request.url));
    for (const c of respuesta.cookies.getAll()) redir.cookies.set(c);
    respuesta = redir;
  }

  respuesta.headers.set("Content-Security-Policy", csp);
  // Nada de lo que sale de aquí se guarda en cachés compartidas.
  respuesta.headers.set("Cache-Control", "private, no-store, max-age=0");
  for (const [k, v] of Object.entries(cabecerasCache)) respuesta.headers.set(k, v);
  return respuesta;
}

export const config = {
  matcher: [
    // Todo menos los archivos estáticos: build, logos de la marca (públicos), ícono y robots.txt.
    "/((?!_next/static|_next/image|marca/|favicon.ico|icon.png|robots.txt).*)",
  ],
};
