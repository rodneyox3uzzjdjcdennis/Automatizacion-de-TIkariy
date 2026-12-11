"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const SECCIONES = [
  { href: "/", texto: "Resumen" },
  { href: "/presentables", texto: "Presentables" },
  { href: "/adjudicados", texto: "Adjudicados" },
  { href: "/colegios", texto: "Colegios" },
  { href: "/seguimiento", texto: "Seguimiento" },
  { href: "/competencia", texto: "Competencia" },
  { href: "/catalogo", texto: "Catálogo" },
  { href: "/empresa", texto: "Empresa" },
  { href: "/radar", texto: "Estado del radar" },
];

export function Navegacion() {
  const ruta = usePathname();
  return (
    <nav className="mt-8 flex-1 space-y-0.5 text-[14px]">
      {SECCIONES.map(({ href, texto }) => {
        const activo = href === "/" ? ruta === "/" : ruta === href || ruta.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            aria-current={activo ? "page" : undefined}
            className={`block rounded-md px-2.5 py-2 transition ${
              activo ? "bg-turquesa-50 font-semibold text-turquesa-800" : "font-medium text-tinta-2 hover:bg-fondo hover:text-tinta"
            }`}
          >
            {texto}
          </Link>
        );
      })}
    </nav>
  );
}
