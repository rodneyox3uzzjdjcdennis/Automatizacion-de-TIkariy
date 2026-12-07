import type { CookieOptions, CookieOptionsWithName } from "@supabase/ssr";

// La sesión vive en cookies que el JavaScript del navegador no puede leer (httpOnly), así que un XSS
// no puede robar los tokens. Funciona porque toda llamada a Supabase sale del servidor.
export const opcionesCookie: CookieOptionsWithName = {
  name: "tk-sesion",
  path: "/",
  httpOnly: true,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax",
};

// Tras 12 horas sin uso, la cookie caduca en el navegador y hay que volver a entrar con clave y 2FA.
const MAX_EDAD = 60 * 60 * 12;

// La librería fija 400 días al escribir la cookie; aquí se recorta a 12 h.
// Un maxAge 0 se deja tal cual, porque así se borra la cookie al salir.
export function ajustarCookie(opciones: CookieOptions): CookieOptions {
  const o = { ...opciones, ...opcionesCookie };
  delete (o as CookieOptionsWithName).name;
  if (opciones.maxAge === 0) return { ...o, maxAge: 0 };
  return { ...o, maxAge: Math.min(opciones.maxAge ?? MAX_EDAD, MAX_EDAD) };
}
