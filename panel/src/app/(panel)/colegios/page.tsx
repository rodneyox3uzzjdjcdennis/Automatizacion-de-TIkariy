import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { limpiarBusqueda, param } from "@/lib/datos";
import { LINEAS_COLEGIO, nombreLinea, type Colegio } from "@/lib/colegios";
import { ESTADO_PROVEEDOR, fecha, num, pesosCorto, suavizar } from "@/lib/formato";
import { Chip, Encabezado, Vacio } from "@/components/ui";
import { Filtros } from "@/components/filtros";

export const metadata: Metadata = { title: "Colegios" };

const POR_PAGINA = 50;

export default async function Colegios({ searchParams }: PageProps<"/colegios">) {
  const { supabase } = await exigirSesion();
  const sp = await searchParams;
  const f = {
    q: limpiarBusqueda(sp.q),
    linea: param(sp.linea),
    contacto: param(sp.contacto),
    orden: param(sp.orden),
  };
  const pagina = Math.max(1, Math.min(500, Number(param(sp.pagina)) || 1));

  let consulta = supabase
    .from("v_colegios")
    .select("nit_entidad,entidad,departamento,ciudad,compras,compras_alta,valor_total,ultima_compra,que_compra,proveedores,estado_contacto", { count: "exact" });
  if (f.linea && LINEAS_COLEGIO[f.linea]) consulta = consulta.contains("que_compra", [f.linea]);
  if (f.contacto && ESTADO_PROVEEDOR[f.contacto]) consulta = consulta.eq("estado_contacto", f.contacto);
  for (const w of f.q ? f.q.split(" ") : []) {
    consulta = consulta.or(`entidad.ilike.*${w}*,ciudad.ilike.*${w}*,departamento.ilike.*${w}*`);
  }
  consulta =
    f.orden === "compras"
      ? consulta.order("compras", { ascending: false })
      : f.orden === "recientes"
        ? consulta.order("ultima_compra", { ascending: false, nullsFirst: false })
        : consulta.order("valor_total", { ascending: false });

  const desde = (pagina - 1) * POR_PAGINA;
  const { data, count, error } = await consulta.range(desde, desde + POR_PAGINA - 1);
  const filas = (data ?? []) as unknown as Colegio[];
  const total = count ?? 0;
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA));

  const enlace = (n: number) => {
    const u = new URLSearchParams(Object.entries({ ...f, pagina: String(n) }).filter(([, v]) => v) as [string, string][]);
    return `/colegios?${u}`;
  };

  return (
    <>
      <Encabezado
        titulo="Colegios"
        descripcion="Colegios oficiales que compraron lo que vende Tikariy en los últimos 6 meses. Compran con sus fondos de servicios educativos: piden cotizaciones directamente y publican en SECOP cuando el contrato ya está hecho. Sirve para ofrecerles antes de su próxima compra."
      />

      <Filtros
        limpiar="/colegios"
        valores={f}
        campos={[
          { tipo: "busqueda", nombre: "q", placeholder: "Buscar por colegio, ciudad o departamento" },
          { tipo: "lista", nombre: "linea", etiqueta: "Compró", opciones: [{ valor: "", texto: "Cualquier línea" }, ...Object.entries(LINEAS_COLEGIO).map(([valor, texto]) => ({ valor, texto }))] },
          { tipo: "lista", nombre: "contacto", etiqueta: "Contacto", opciones: [{ valor: "", texto: "Todos" }, ...Object.entries(ESTADO_PROVEEDOR).map(([valor, texto]) => ({ valor, texto }))] },
          { tipo: "lista", nombre: "orden", etiqueta: "Ordenar", opciones: [{ valor: "", texto: "Más compran (valor)" }, { valor: "compras", texto: "Más compras" }, { valor: "recientes", texto: "Compra más reciente" }] },
        ]}
      />

      {error ? (
        <Vacio>No se pudieron cargar los colegios. Intenta de nuevo.</Vacio>
      ) : (
        <>
          <p className="mb-3 text-[13px] text-tinta-2">
            <strong className="text-tinta">{num(total)}</strong> colegios
            {paginas > 1 && <> · página {pagina} de {paginas}</>}
          </p>
          {filas.length === 0 ? (
            <Vacio>No hay colegios con estos filtros.</Vacio>
          ) : (
            <ul className="divide-y divide-linea border-y border-linea">
              {filas.map((c) => (
                <li key={c.nit_entidad}>
                  <Link href={`/colegios/${c.nit_entidad}`} className="group grid gap-x-6 gap-y-2 py-4 hover:bg-white md:grid-cols-[1fr_150px_170px] md:px-2">
                    <div className="min-w-0">
                      <p className="text-[14.5px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(c.entidad)}</p>
                      <p className="mt-0.5 truncate text-[12px] text-tinta-3">{[c.ciudad, c.departamento].filter(Boolean).join(", ") || "Sin ubicación en SECOP"}</p>
                      <p className="mt-1 line-clamp-1 text-[13px] text-tinta-2">
                        Compra {(c.que_compra ?? []).slice(0, 4).map(nombreLinea).join(", ").toLowerCase() || "lo del perfil (por código UNSPSC)"}
                      </p>
                      {c.estado_contacto !== "pendiente" && (
                        <div className="mt-2"><Chip tono={c.estado_contacto === "cliente" ? "verde" : "turquesa"}>{ESTADO_PROVEEDOR[c.estado_contacto]}</Chip></div>
                      )}
                    </div>
                    <div className="md:text-right">
                      <p className="text-[16px] font-bold text-tinta">{pesosCorto(c.valor_total)}</p>
                      <p className="text-[12px] text-tinta-3">{num(c.compras)} {c.compras === 1 ? "compra" : "compras"} del tema</p>
                    </div>
                    <div className="text-[13px] md:text-right">
                      <p className="font-medium text-tinta">Última {fecha(c.ultima_compra)}</p>
                      <p className="truncate text-[12px] text-tinta-3">{c.proveedores?.length ? `Le vende ${suavizar(c.proveedores[0])}` : "Proveedor sin dato"}</p>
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
