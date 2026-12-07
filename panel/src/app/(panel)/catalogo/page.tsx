import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { limpiarBusqueda, param } from "@/lib/datos";
import { num, suavizar } from "@/lib/formato";
import { Encabezado, Seccion, Vacio } from "@/components/ui";
import { Filtros } from "@/components/filtros";

export const metadata: Metadata = { title: "Catálogo" };

type Ficha = { id: number; catalogo: string; codigo_ficha: string; nombre: string; pagina: number | null; categoria?: string | null; puntaje?: number };

export default async function Catalogo({ searchParams }: PageProps<"/catalogo">) {
  const { supabase } = await exigirSesion();
  const sp = await searchParams;
  const q = limpiarBusqueda(sp.q);
  const catalogo = param(sp.catalogo).slice(0, 120);

  const { data: todas } = await supabase.from("productos").select("id,catalogo,categoria").limit(2000);
  const porCatalogo = new Map<string, number>();
  for (const f of todas ?? []) porCatalogo.set(f.catalogo, (porCatalogo.get(f.catalogo) ?? 0) + 1);
  const catalogos = [...porCatalogo.entries()].sort((a, b) => b[1] - a[1]);

  let fichas: Ficha[] = [];
  if (q) {
    const { data } = await supabase.rpc("buscar_productos", { consulta: q, limite: 40 });
    fichas = (data ?? []) as Ficha[];
    if (catalogo) fichas = fichas.filter((f) => f.catalogo === catalogo);
  } else if (catalogo) {
    const { data } = await supabase
      .from("productos")
      .select("id,catalogo,codigo_ficha,nombre,pagina,categoria")
      .eq("catalogo", catalogo)
      .order("categoria")
      .order("nombre")
      .limit(500);
    fichas = (data ?? []) as Ficha[];
  }

  return (
    <>
      <Encabezado
        titulo="Catálogo"
        descripcion={`Las ${num((todas ?? []).length)} fichas técnicas de productos que maneja Tikariy. Es contra lo que el radar coteja cada proceso.`}
      />
      <Filtros
        limpiar="/catalogo"
        valores={{ q, catalogo }}
        campos={[
          { tipo: "busqueda", nombre: "q", placeholder: "¿Tenemos…? Ej: colchoneta, mesa infantil, balón" },
          { tipo: "lista", nombre: "catalogo", etiqueta: "Catálogo", opciones: [{ valor: "", texto: "Todos" }, ...catalogos.map(([c]) => ({ valor: c, texto: c }))] },
        ]}
      />

      {q || catalogo ? (
        fichas.length === 0 ? (
          <Vacio>No encontramos fichas para esa búsqueda.</Vacio>
        ) : (
          <table className="w-full text-left text-[13.5px]">
            <thead>
              <tr className="border-b border-linea text-[11px] font-semibold tracking-wider text-tinta-3 uppercase">
                <th className="py-2 pr-4 font-semibold">Producto</th>
                <th className="py-2 pr-4 font-semibold">Catálogo</th>
                <th className="py-2 pr-4 font-semibold">Ficha</th>
                <th className="py-2 font-semibold">Página</th>
              </tr>
            </thead>
            <tbody>
              {fichas.map((f) => (
                <tr key={f.id} className="border-b border-linea">
                  <td className="py-2.5 pr-4 font-medium text-tinta">
                    {suavizar(f.nombre)}
                    {f.categoria && <span className="block text-[12px] font-normal text-tinta-3">{suavizar(f.categoria)}</span>}
                  </td>
                  <td className="py-2.5 pr-4 text-tinta-2">{f.catalogo}</td>
                  <td className="py-2.5 pr-4 text-tinta-2">{f.codigo_ficha}</td>
                  <td className="py-2.5 text-tinta-2">{f.pagina ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      ) : (
        <Seccion titulo="Catálogos cargados">
          <ul className="divide-y divide-linea">
            {catalogos.map(([c, n]) => (
              <li key={c}>
                <Link href={`/catalogo?catalogo=${encodeURIComponent(c)}`} className="group flex items-center justify-between py-3">
                  <span className="text-[14px] font-medium text-tinta group-hover:text-turquesa-800">{c}</span>
                  <span className="text-[13px] text-tinta-2">{num(n)} fichas</span>
                </Link>
              </li>
            ))}
          </ul>
        </Seccion>
      )}
    </>
  );
}
