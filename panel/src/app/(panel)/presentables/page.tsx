import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { limpiarBusqueda, param, presentables } from "@/lib/datos";
import { ESTADO_INTERNO, FUENTE, diasHasta, fecha, num, pesos, pesosCorto, suavizar, textoCierre } from "@/lib/formato";
import { ChipEstado, ChipNivel, ChipRup, ChipVeredicto, Encabezado, Vacio } from "@/components/ui";
import { Filtros } from "@/components/filtros";

export const metadata: Metadata = { title: "Presentables" };

function sinTildes(t: string) {
  return t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

export default async function Presentables({ searchParams }: PageProps<"/presentables">) {
  const { supabase } = await exigirSesion();
  const sp = await searchParams;
  const f = {
    q: limpiarBusqueda(sp.q),
    prioridad: param(sp.prioridad),
    catalogo: param(sp.catalogo),
    cierre: param(sp.cierre),
    fuente: param(sp.fuente),
    estado: param(sp.estado),
    orden: param(sp.orden),
  };

  const todos = await presentables(supabase);
  const palabras = f.q ? sinTildes(f.q).split(" ") : [];

  let filas = todos.filter((p) => {
    if (f.prioridad && p.nivel !== f.prioridad) return false;
    if (f.catalogo === "si" && !(p.veredicto === "alto" || p.veredicto === "parcial")) return false;
    if (f.catalogo && f.catalogo !== "si" && p.veredicto !== f.catalogo) return false;
    if (f.fuente && p.fuente !== f.fuente) return false;
    if (f.estado && p.estado_interno !== f.estado) return false;
    if (f.cierre) {
      const d = diasHasta(p.fecha_cierre);
      if (d == null || d < 0 || d > Number(f.cierre)) return false;
    }
    if (palabras.length) {
      const texto = sinTildes(`${p.nombre} ${p.descripcion ?? ""} ${p.entidad ?? ""} ${p.ciudad ?? ""} ${p.departamento ?? ""} ${p.referencia}`);
      if (!palabras.every((w) => texto.includes(w))) return false;
    }
    return true;
  });
  if (f.orden === "valor") filas = [...filas].sort((a, b) => b.precio_base - a.precio_base);
  if (f.orden === "cierre") filas = [...filas].sort((a, b) => (a.fecha_cierre ?? "9999").localeCompare(b.fecha_cierre ?? "9999"));
  if (f.orden === "nuevos") filas = [...filas].sort((a, b) => b.primera_vez_visto.localeCompare(a.primera_vez_visto));

  const total = filas.reduce((s, p) => s + (p.precio_base || 0), 0);

  return (
    <>
      <Encabezado
        titulo="Presentables"
        descripcion="Procesos abiertos del perfil de Tikariy en los que todavía se puede participar. Ordenados por prioridad, luego por lo que tenemos en catálogo y luego por fecha de cierre."
      />

      <Filtros
        limpiar="/presentables"
        valores={f}
        campos={[
          { tipo: "busqueda", nombre: "q", placeholder: "Buscar por objeto, entidad o ciudad" },
          { tipo: "lista", nombre: "prioridad", etiqueta: "Prioridad", opciones: [{ valor: "", texto: "Todas" }, { valor: "alta", texto: "Alta" }, { valor: "media", texto: "Media" }, { valor: "baja", texto: "Baja" }] },
          { tipo: "lista", nombre: "catalogo", etiqueta: "Catálogo", opciones: [{ valor: "", texto: "Todos" }, { valor: "si", texto: "Lo tenemos (todo o parte)" }, { valor: "alto", texto: "Lo tenemos" }, { valor: "parcial", texto: "Una parte" }, { valor: "bajo", texto: "Fuera de catálogo" }] },
          { tipo: "lista", nombre: "cierre", etiqueta: "Cierra en", opciones: [{ valor: "", texto: "Cualquier fecha" }, { valor: "3", texto: "3 días o menos" }, { valor: "7", texto: "Una semana" }] },
          { tipo: "lista", nombre: "fuente", etiqueta: "Fuente", opciones: [{ valor: "", texto: "Todas" }, { valor: "secop2", texto: "SECOP II" }, { valor: "secop1", texto: "SECOP I" }, { valor: "ungm", texto: "UNGM (ONU)" }, { valor: "oei", texto: "OEI" }] },
          { tipo: "lista", nombre: "estado", etiqueta: "Seguimiento", opciones: [{ valor: "", texto: "Todos" }, ...Object.entries(ESTADO_INTERNO).map(([valor, texto]) => ({ valor, texto }))] },
          { tipo: "lista", nombre: "orden", etiqueta: "Ordenar", opciones: [{ valor: "", texto: "Recomendado" }, { valor: "cierre", texto: "Cierra primero" }, { valor: "valor", texto: "Mayor valor" }, { valor: "nuevos", texto: "Más nuevos" }] },
        ]}
      />

      <p className="mb-3 text-[13px] text-tinta-2">
        <strong className="text-tinta">{num(filas.length)}</strong> procesos · {pesos(total)} en total
      </p>

      {filas.length === 0 ? (
        <Vacio>No hay procesos con estos filtros.</Vacio>
      ) : (
        <ul className="divide-y divide-linea border-y border-linea">
          {filas.map((p) => {
            const d = diasHasta(p.fecha_cierre);
            return (
              <li key={p.id}>
                <Link href={`/presentables/${p.id}`} className="group grid gap-x-6 gap-y-2 py-4 hover:bg-white md:grid-cols-[1fr_150px_160px] md:px-2">
                  <div className="min-w-0">
                    <p className="text-[14.5px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(p.nombre)}</p>
                    <p className="mt-0.5 truncate text-[13px] text-tinta-2">
                      {suavizar(p.entidad)} · {[p.ciudad, p.departamento].filter(Boolean).join(", ")}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      <ChipNivel nivel={p.nivel} />
                      <ChipRup motivo={p.motivo} />
                      <ChipVeredicto veredicto={p.veredicto} cobertura={p.cobertura} />
                      {p.estado_interno !== "nuevo" && <ChipEstado estado={p.estado_interno} />}
                      {!p.notificado && <span className="rounded-full bg-morado px-2 py-0.5 text-[11px] font-bold text-white">Nuevo</span>}
                    </div>
                  </div>
                  <div className="md:text-right">
                    <p className="text-[16px] font-bold text-tinta">{p.precio_base ? pesosCorto(p.precio_base) : "Sin precio"}</p>
                    <p className="text-[12px] text-tinta-3">{p.modalidad}</p>
                  </div>
                  <div className="md:text-right">
                    <p className={`text-[13px] font-semibold ${d != null && d <= 3 ? "text-naranja-700" : "text-tinta"}`}>
                      {p.fecha_cierre ? textoCierre(p.fecha_cierre) : "Sin fecha de cierre"}
                    </p>
                    <p className="text-[12px] text-tinta-3">
                      {FUENTE[p.fuente] ?? p.fuente} · publicado {fecha(p.fecha_publicacion)}
                    </p>
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
