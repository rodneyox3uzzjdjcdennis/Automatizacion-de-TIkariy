import type { Metadata, Viewport } from "next";
import { Montserrat } from "next/font/google";
import { connection } from "next/server";
import "./globals.css";

// next/font descarga Montserrat en el build y la sirve desde el propio dominio:
// el navegador no llama a Google (y la CSP lo permite con font-src 'self').
const montserrat = Montserrat({
  variable: "--font-montserrat",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "Panel Tikariy", template: "%s · Panel Tikariy" },
  description: "Panel interno de Tikariy.",
  robots: { index: false, follow: false, nocache: true, googleBot: { index: false, follow: false } },
  referrer: "no-referrer",
};

export const viewport: Viewport = { themeColor: "#3eb0be" };

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // Todas las páginas se renderizan por petición: así cada una recibe el nonce de la CSP.
  // Una página estática saldría sin nonce y la CSP bloquearía sus scripts.
  await connection();
  return (
    <html lang="es-CO" className={`${montserrat.variable} h-full antialiased`}>
      <body className="min-h-full">{children}</body>
    </html>
  );
}
