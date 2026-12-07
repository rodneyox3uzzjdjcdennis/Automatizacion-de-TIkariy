import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { COLUMNAS_ADJUDICADO, esPersonaNatural, haceDias, limpiarBusqueda, param, type Adjudicado } from "@/lib/datos";
import { fecha, num, pesosCorto, suavizar } from "@/lib/formato";
import { Chip, ChipNivel, ChipVeredicto, Encabezado, Vacio } from "@/components/ui";
import { Filtros } from "@/components/filtros";

export const metadata: Metadata = { title: "Adjudicados" };

const POR_PAGINA = 50;

export default async function Adjudicados({ searchParams }: PageProps<"/adjudicados">) {
  const { supabase } = await exigirSesion();
  const sp = await searchParams;
  const f = {
    q: limpiarBusqueda(sp.q),
    nivel: param(sp.nivel),
    catalogo: param(sp.catalogo),
    periodo: param(sp.periodo),
    contacto: param(sp.contacto),
    orden: param(sp.orden),
    proveedor: param(sp.proveedor).replace(/\D/g, "").slice(0, 15),
  };
  const pagina = Math.max(1, Math.min(500, Number(param(sp.pagina)) || 1));

  let consulta = supabase.from("v_adjudicados").select(COLUMNAS_ADJUDICADO, { count: "exact" });
  consulta = f.nivel === "todas" ? consulta : consulta.in("nivel", f.nivel ? [f.nivel] : ["alta", "media"]);
  if (f.catalogo === "si") consulta = consulta.in("veredicto", ["alto", "parcial"]);
  else if (f.catalogo) consulta = consulta.eq("veredicto", f.catalogo);
  const dias = { "30": 30, "90": 90, "365": 365 }[f.periodo || "90"];
  if (dias) consulta = consulta.gte("fecha_firma", haceDias(dias));
  if (f.contacto === "correo") consulta = consulta.not("correo", "is", null);
  if (f.contacto === "telefono") consulta = consulta.not("telefono", "is", null);
  if (f.proveedor) consulta = consulta.eq("proveedor_id", Number(f.proveedor));
  for (const w of f.q ? f.q.split(" ") : []) {
    consulta = consulta.or(`objeto.ilike.*${w}*,entidad.ilike.*${w}*,proveedor.ilike.*${w}*,ciudad.ilike.*${w}*`);
  }
  consulta =
    f.orden === "valor"
      ? consulta.order("valor", { ascending: false, nullsFirst: false })
      : consulta.order("fecha_firma", { ascending: false, nullsFirst: false });

  const desde = (pagina - 1) * POR_PAGINA;
  const { data, count, error } = await consulta.range(desde, desde + POR_PAGINA - 1);
  const filas = (data ?? []) as unknown as Adjudicado[];
  const total = count ?? 0;
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA));

  const enlace = (n: number) => {
    const u = new URLSearchParams(Object.entries({ ...f, pagina: String(n) }).filter(([, v]) => v) as [string, string][]);
    return `/adjudicados?${u}`;
  };

  return (
    <>
      <Encabezado
        titulo="Adjudicados"
        descripcion="Contratos del perfil de Tikariy que ya se firmaron: quién los ganó, qué compraron y cómo contactarlos. Sirve para ofrecerles producto a los ganadores y para conocer a la competencia."
      />

      <Filtros
        limpiar="/adjudicados"
        valores={f}
        campos={[
          { tipo: "busqueda", nombre: "q", placeholder: "Buscar por objeto, entidad, empresa o ciudad" },
          { tipo: "lista", nombre: "periodo", etiqueta: "Firmados", opciones: [{ valor: "", texto: "Últimos 90 días" }, { valor: "30", texto: "Últimos 30 días" }, { valor: "365", texto: "Último año" }, { valor: "todo", texto: "Todos" }] },
          { tipo: "lista", nombre: "nivel", etiqueta: "Prioridad", opciones: [{ valor: "", texto: "Alta y media" }, { valor: "alta", texto: "Alta" }, { valor: "media", texto: "Media" }, { valor: "baja", texto: "Baja" }, { valor: "todas", texto: "Todas" }] },
          { tipo: "lista", nombre: "catalogo", etiqueta: "Catálogo", opciones: [{ valor: "", texto: "Todos" }, { valor: "si", texto: "Lo tenemos (todo o parte)" }, { valor: "alto", texto: "Lo tenemos" }, { valor: "parcial", texto: "Una parte" }, { valor: "bajo", texto: "Fuera de catálogo" }] },
          { tipo: "lista", nombre: "contacto", etiqueta: "Contacto", opciones: [{ valor: "", texto: "Cualquiera" }, { valor: "correo", texto: "Con correo" }, { valor: "telefono", texto: "Con teléfono" }] },
          { tipo: "lista", nombre: "orden", etiqueta: "Ordenar", opciones: [{ valor: "", texto: "Más recientes" }, { valor: "valor", texto: "Mayor valor" }] },
        ]}
      />

      {error ? (
        <Vacio>No se pudieron cargar los contratos. Intenta de nuevo.</Vacio>
      ) : (
        <>
          <p className="mb-3 text-[13px] text-tinta-2">
            <strong className="text-tinta">{num(total)}</strong> contratos
            {f.proveedor && filas[0] && <> de <strong className="text-tinta">{suavizar(filas[0].proveedor)}</strong></>}
            {paginas > 1 && <> · página {pagina} de {paginas}</>}
          </p>
          {filas.length === 0 ? (
            <Vacio>No hay contratos con estos filtros.</Vacio>
          ) : (
            <ul className="divide-y divide-linea border-y border-linea">
              {filas.map((c) => (
                <li key={c.id}>
                  <Link href={`/adjudicados/${c.id}`} className="group grid gap-x-6 gap-y-2 py-4 hover:bg-white md:grid-cols-[1fr_140px_230px] md:px-2">
                    <div className="min-w-0">
                      <p className="text-[14.5px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(c.proveedor) || "Proveedor sin nombre"}</p>
                      <p className="mt-0.5 line-clamp-2 text-[13px] text-tinta-2">{suavizar(c.objeto)}</p>
                      <p className="mt-0.5 truncate text-[12px] text-tinta-3">
                        {suavizar(c.entidad)} · {[c.ciudad, c.departamento].filter(Boolean).join(", ")}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        <ChipNivel nivel={c.nivel} />
                        <ChipVeredicto veredicto={c.veredicto} cobertura={c.cobertura} />
                        {esPersonaNatural(c.tipo_empresa) && <Chip tono="morado">Persona natural</Chip>}
                      </div>
                    </div>
                    <div className="md:text-right">
                      <p className="text-[16px] font-bold text-tinta">{pesosCorto(c.valor)}</p>
                      <p className="text-[12px] text-tinta-3">Firmado {fecha(c.fecha_firma)}</p>
                    </div>
                    <div className="min-w-0 text-[13px] md:text-right">
                      <p className="truncate font-medium text-turquesa-700">{c.correo ?? <span className="text-tinta-3">Sin correo</span>}</p>
                      <p className="text-tinta-2">{c.telefono ?? <span className="text-tinta-3">Sin teléfono</span>}</p>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {paginas > 1 && (
            <nav className="mt-6 flex items-center justify-between text-[13px] font-semibold" aria-label="Páginas">
              {pagina > 1 ? <Link href={enlace(pagina - 1)} className="text-turquesa-700">← Anteriores</Link> : <span />}
              {pagina < paginas ? <Link href={enlace(pagina + 1)} className="text-turquesa-700">Siguientes →</Link> : <span />}
            </nav>
          )}
        </>
      )}
    </>
  );
}
