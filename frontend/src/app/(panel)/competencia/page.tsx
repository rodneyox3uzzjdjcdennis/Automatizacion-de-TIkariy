import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { esPersonaNatural, limpiarBusqueda, param } from "@/lib/datos";
import { fecha, num, pesosCorto, suavizar } from "@/lib/formato";
import { Chip, ChipContacto, Encabezado, Vacio } from "@/components/ui";
import { Filtros } from "@/components/filtros";

export const metadata: Metadata = { title: "Competencia" };

type Proveedor = {
  id: number;
  nombre: string;
  tipo_empresa: string | null;
  departamento: string | null;
  municipio: string | null;
  correo: string | null;
  telefono: string | null;
  contratos: number;
  valor_total: number | null;
  ultimo_contrato: string | null;
  entidades: string[] | null;
};

export default async function Competencia({ searchParams }: PageProps<"/competencia">) {
  const { supabase } = await exigirSesion();
  const sp = await searchParams;
  const f = { q: limpiarBusqueda(sp.q), orden: param(sp.orden), tipo: param(sp.tipo) };

  let consulta = supabase
    .from("v_directorio_proveedores")
    .select("id,nombre,tipo_empresa,departamento,municipio,correo,telefono,contratos,valor_total,ultimo_contrato,entidades");
  for (const w of f.q ? f.q.split(" ") : []) consulta = consulta.ilike("nombre", `%${w}%`);
  if (f.tipo === "empresa") consulta = consulta.not("tipo_empresa", "ilike", "%persona natural%");
  if (f.tipo === "natural") consulta = consulta.ilike("tipo_empresa", "%persona natural%");
  consulta =
    f.orden === "valor" ? consulta.order("valor_total", { ascending: false, nullsFirst: false })
    : f.orden === "reciente" ? consulta.order("ultimo_contrato", { ascending: false, nullsFirst: false })
    : consulta.order("contratos", { ascending: false });

  const [{ data }, seg] = await Promise.all([consulta.limit(100), supabase.from("seguimiento_proveedores").select("proveedor_id,estado")]);
  const filas = (data ?? []) as Proveedor[];
  const contacto = new Map((seg.data ?? []).map((s) => [s.proveedor_id as number, s.estado as string]));

  return (
    <>
      <Encabezado
        titulo="Competencia"
        descripcion="Las empresas que más contratos del perfil de Tikariy han ganado. Son competencia cuando nos presentamos y posibles clientes cuando ganan algo que nosotros fabricamos."
      />
      <Filtros
        limpiar="/competencia"
        valores={f}
        campos={[
          { tipo: "busqueda", nombre: "q", placeholder: "Buscar empresa" },
          { tipo: "lista", nombre: "tipo", etiqueta: "Tipo", opciones: [{ valor: "", texto: "Todos" }, { valor: "empresa", texto: "Empresas" }, { valor: "natural", texto: "Personas naturales" }] },
          { tipo: "lista", nombre: "orden", etiqueta: "Ordenar", opciones: [{ valor: "", texto: "Más contratos" }, { valor: "valor", texto: "Mayor valor" }, { valor: "reciente", texto: "Ganó hace poco" }] },
        ]}
      />
      {filas.length === 0 ? (
        <Vacio>No hay proveedores con estos filtros.</Vacio>
      ) : (
        <table className="w-full text-left text-[13.5px]">
          <thead>
            <tr className="border-b border-linea text-[11px] font-semibold tracking-wider text-tinta-3 uppercase">
              <th className="py-2 pr-4 font-semibold">#</th>
              <th className="py-2 pr-4 font-semibold">Empresa</th>
              <th className="py-2 pr-4 text-right font-semibold">Contratos</th>
              <th className="py-2 pr-4 text-right font-semibold">Valor ganado</th>
              <th className="hidden py-2 pr-4 font-semibold lg:table-cell">Último</th>
              <th className="hidden py-2 pr-4 font-semibold md:table-cell">Contacto</th>
              <th className="py-2 font-semibold">Estado</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((p, i) => (
              <tr key={p.id} className="border-b border-linea align-top hover:bg-white">
                <td className="py-3 pr-4 text-tinta-3">{i + 1}</td>
                <td className="py-3 pr-4">
                  <Link href={`/adjudicados?proveedor=${p.id}&periodo=todo&nivel=todas`} className="font-semibold text-tinta hover:text-turquesa-800">
                    {suavizar(p.nombre)}
                  </Link>
                  <span className="block text-[12px] text-tinta-3">
                    {[suavizar(p.municipio), suavizar(p.departamento)].filter(Boolean).join(", ")}
                    {p.entidades?.length ? ` · ${p.entidades.length} entidades` : ""}
                  </span>
                  {esPersonaNatural(p.tipo_empresa) && <span className="mt-1 inline-block"><Chip tono="morado">Persona natural</Chip></span>}
                </td>
                <td className="py-3 pr-4 text-right font-bold text-tinta">{num(p.contratos)}</td>
                <td className="py-3 pr-4 text-right font-semibold text-tinta">{pesosCorto(p.valor_total)}</td>
                <td className="hidden py-3 pr-4 text-tinta-2 lg:table-cell">{fecha(p.ultimo_contrato)}</td>
                <td className="hidden max-w-56 py-3 pr-4 md:table-cell">
                  <span className="block truncate text-turquesa-700">{p.correo ?? "—"}</span>
                  <span className="block text-tinta-2">{p.telefono ?? ""}</span>
                </td>
                <td className="py-3"><ChipContacto estado={contacto.get(p.id)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
