import type { NextConfig } from "next";

// Encabezados de seguridad para todas las respuestas, incluidos los archivos estáticos.
// La Content-Security-Policy va en src/proxy.ts porque lleva un nonce distinto por petición.
const encabezadosSeguridad = [
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains; preload" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()",
  },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
  { key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" },
];

const nextConfig: NextConfig = {
  // Panel privado: todo se renderiza por petición y detrás de sesión.
  // Cache Components prerenderiza un cascarón estático, que choca con la CSP por nonce y con datos por usuario.
  cacheComponents: false,
  poweredByHeader: false,
  experimental: {
    // Documentos de la empresa (hasta 8 MB, el límite del bucket) más el relleno del multipart.
    serverActions: { bodySizeLimit: "9mb" },
  },
  productionBrowserSourceMaps: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [{ source: "/:path*", headers: encabezadosSeguridad }];
  },
};

export default nextConfig;
