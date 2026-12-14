import Link from "next/link";
import type { ReactNode } from "react";
import { ESTADO_INTERNO, ESTADO_PROVEEDOR, NIVEL, VEREDICTO } from "@/lib/formato";

// Piezas de interfaz del panel. Sin tarjetas: secciones con título, listas con divisores y
// datos en columnas. Los colores 500 de la marca van en rellenos; el texto, en los 700/800.

export function Encabezado({ titulo, descripcion, volver, children }: {
  titulo: ReactNode;
  descripcion?: ReactNode;
  volver?: { href: string; texto: string };
  children?: ReactNode;
}) {
  return (
    <header className="mb-8">
      {volver && (
        <Link href={volver.href} className="mb-3 inline-block text-[13px] font-semibold text-turquesa-700 hover:text-turquesa-900">
          ← {volver.texto}
        </Link>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[26px] leading-tight font-bold text-tinta">{titulo}</h1>
          {descripcion && <p className="mt-1.5 max-w-3xl text-[14px] text-tinta-2">{descripcion}</p>}
        </div>
        {children}
      </div>
    </header>
  );
}

export function Seccion({ titulo, extra, children, id }: { titulo: string; extra?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section id={id} className="mt-10 first:mt-0">
      <div className="mb-3 flex items-baseline justify-between gap-4 border-b border-linea pb-2">
        <h2 className="text-[13px] font-bold tracking-[0.08em] text-tinta-2 uppercase">{titulo}</h2>
        {extra}
      </div>
      {children}
    </section>
  );
}

type Tono = "turquesa" | "naranja" | "mostaza" | "verde" | "gris" | "rojo" | "morado";
const TONOS: Record<Tono, string> = {
  turquesa: "bg-turquesa-50 text-turquesa-800",
  naranja: "bg-naranja-50 text-naranja-700",
  mostaza: "bg-mostaza-50 text-mostaza-800",
  verde: "bg-verde-50 text-verde-700",
  gris: "bg-crema text-tinta-2",
  rojo: "bg-rojo-50 text-rojo-700",
  morado: "bg-[#f3e8f8] text-morado",
};

export function Chip({ tono = "gris", children }: { tono?: Tono; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[12px] font-semibold whitespace-nowrap ${TONOS[tono]}`}>
      {children}
    </span>
  );
}

export function ChipNivel({ nivel }: { nivel?: string | null }) {
  if (!nivel) return null;
  const tono: Tono = nivel === "alta" ? "naranja" : nivel === "media" ? "mostaza" : "gris";
  return <Chip tono={tono}>{NIVEL[nivel] ?? nivel}</Chip>;
}

export function ChipVeredicto({ veredicto, cobertura }: { veredicto?: string | null; cobertura?: number | null }) {
  if (!veredicto) return <Chip>Sin cotejar</Chip>;
  const tono: Tono = veredicto === "alto" ? "verde" : veredicto === "parcial" ? "mostaza" : "gris";
  const pct = cobertura != null && veredicto !== "bajo" ? ` · ${Math.round(cobertura * 100)} %` : "";
  return <Chip tono={tono}>{(VEREDICTO[veredicto] ?? veredicto) + pct}</Chip>;
}

export function ChipEstado({ estado }: { estado?: string | null }) {
  const e = estado ?? "nuevo";
  const tono: Tono =
    e === "ganado" ? "verde"
    : e === "presentado" || e === "aprobado" ? "turquesa"
    : e === "en_revision" ? "mostaza"
    : e === "perdido" ? "rojo"
    : "gris";
  return <Chip tono={tono}>{ESTADO_INTERNO[e] ?? e}</Chip>;
}

export function ChipContacto({ estado }: { estado?: string | null }) {
  const e = estado ?? "pendiente";
  const tono: Tono = e === "cliente" ? "verde" : e === "respondio" ? "turquesa" : e === "contactado" ? "mostaza" : "gris";
  return <Chip tono={tono}>{ESTADO_PROVEEDOR[e] ?? e}</Chip>;
}

/** El bot marca en el motivo los procesos que exigen RUP cuando Tikariy no lo tiene (backend/config/perfil.yaml). */
export function requiereRup(motivo: string | null | undefined) {
  return !!motivo && motivo.startsWith("requiere RUP");
}

export function ChipRup({ motivo }: { motivo?: string | null }) {
  return requiereRup(motivo) ? <Chip tono="rojo">Requiere RUP</Chip> : null;
}

/** Pares etiqueta / valor en columnas. */
export function Datos({ children, columnas = 3 }: { children: ReactNode; columnas?: 2 | 3 | 4 }) {
  const cols = columnas === 4 ? "sm:grid-cols-2 lg:grid-cols-4" : columnas === 2 ? "sm:grid-cols-2" : "sm:grid-cols-2 lg:grid-cols-3";
  return <dl className={`grid grid-cols-1 gap-x-10 gap-y-4 ${cols}`}>{children}</dl>;
}

export function Dato({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-[12px] font-semibold text-tinta-3">{etiqueta}</dt>
      <dd className="mt-0.5 text-[14px] break-words text-tinta">{children || "—"}</dd>
    </div>
  );
}

/** Cifras grandes en una franja, separadas por líneas (no tarjetas). */
export function Cifras({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-2 divide-linea border-y border-linea sm:grid-cols-3 lg:grid-cols-5 lg:divide-x">{children}</div>;
}

export function Cifra({ valor, etiqueta, detalle, tono = "tinta" }: {
  valor: ReactNode;
  etiqueta: string;
  detalle?: ReactNode;
  tono?: "tinta" | "turquesa" | "naranja" | "verde";
}) {
  const color = { tinta: "text-tinta", turquesa: "text-turquesa-700", naranja: "text-naranja-700", verde: "text-verde-700" }[tono];
  return (
    <div className="px-5 py-4 first:pl-0">
      <p className={`text-[28px] leading-none font-bold ${color}`}>{valor}</p>
      <p className="mt-2 text-[13px] font-semibold text-tinta">{etiqueta}</p>
      {detalle && <p className="mt-0.5 text-[12px] text-tinta-3">{detalle}</p>}
    </div>
  );
}

/** Solo enlaces https a dominios conocidos; lo demás no se vuelve enlace. */
const DOMINIOS = ["secop.gov.co", "contratos.gov.co", "colombiacompra.gov.co", "datos.gov.co", "ungm.org", "oei.int"];
export function urlSegura(u: string | null | undefined): string | null {
  if (!u) return null;
  try {
    const url = new URL(u);
    if (url.protocol !== "https:") return null;
    return DOMINIOS.some((d) => url.hostname === d || url.hostname.endsWith(`.${d}`)) ? url.toString() : null;
  } catch {
    return null;
  }
}

export function esLoginSecop(u: string | null | undefined) {
  return !!u && /\/STS\/Users\/Login/i.test(u);
}

export function EnlaceSecop({ url, texto = "Abrir en SECOP", principal = false }: { url?: string | null; texto?: string; principal?: boolean }) {
  const seguro = urlSegura(url);
  if (!seguro) return <span className="text-[13px] text-tinta-3">Sin enlace en SECOP</span>;
  const clase = principal
    ? "inline-flex items-center gap-1.5 rounded-lg bg-turquesa-700 px-4 py-2 text-[14px] font-semibold text-white hover:bg-turquesa-800"
    : "inline-flex items-center gap-1 text-[13px] font-semibold text-turquesa-700 hover:text-turquesa-900";
  return (
    <a href={seguro} target="_blank" rel="noopener noreferrer" className={clase}>
      {esLoginSecop(seguro) ? `${texto} (pide iniciar sesión)` : texto} <span aria-hidden>↗</span>
    </a>
  );
}

export function Vacio({ children }: { children: ReactNode }) {
  return <p className="py-8 text-center text-[14px] text-tinta-3">{children}</p>;
}

export function Aviso({ tono = "mostaza", children }: { tono?: "mostaza" | "rojo" | "turquesa"; children: ReactNode }) {
  const c = { mostaza: "border-mostaza bg-mostaza-50 text-mostaza-800", rojo: "border-rojo-700 bg-rojo-50 text-rojo-700", turquesa: "border-turquesa-500 bg-turquesa-50 text-turquesa-900" }[tono];
  return <div className={`mb-6 border-l-4 px-4 py-3 text-[13px] leading-relaxed ${c}`}>{children}</div>;
}

/** Barra de cobertura del catálogo (parte de lo pedido que Tikariy maneja). */
export function Cobertura({ valor }: { valor?: number | null }) {
  if (valor == null) return null;
  const pct = Math.max(0, Math.min(100, Math.round(valor * 100)));
  return (
    <div className="flex items-center gap-3">
      <progress value={pct} max={100} className="cobertura h-2 w-40 overflow-hidden rounded-full" aria-label={`Cobertura ${pct} %`} />
      <span className="text-[13px] font-semibold text-tinta">{pct} %</span>
    </div>
  );
}
