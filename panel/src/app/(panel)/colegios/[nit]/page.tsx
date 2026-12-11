import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { exigirSesion } from "@/lib/auth";
import { nombreLinea, type Colegio } from "@/lib/colegios";
import { fecha, num, pesos, pesosCorto, suavizar } from "@/lib/formato";
import { Chip, ChipNivel, Cifra, Cifras, Encabezado, EnlaceSecop, Seccion, Vacio } from "@/components/ui";
import { FormContactoColegio } from "@/components/formularios-seguimiento";

export const metadata: Metadata = { title: "Colegio" };

type Compra = {
  id: number;
  nombre: string | null;
  descripcion: string | null;
  precio_base: number | null;
  fecha_publicacion: string | null;
  proveedor: string | null;
  nivel: string | null;
  motivo: string | null;
  url: string | null;
};

export default async function DetalleColegio({ params }: PageProps<"/colegios/[nit]">) {
  const { supabase } = await exigirSesion();
  const { nit } = await params;
  if (!/^\d{5,15}$/.test(nit)) notFound();

  const [col, compras] = await Promise.all([
    supabase.from("v_colegios").select("*").eq("nit_entidad", nit).maybeSingle(),
    supabase
      .from("compras_colegios")
      .select("id,nombre,descripcion,precio_base,fecha_publicacion,proveedor,nivel,motivo,url")
      .eq("nit_entidad", nit)
      .in("nivel", ["alta", "media"])
      .order("fecha_publicacion", { ascending: false, nullsFirst: false })
      .limit(100),
  ]);
  const c = col.data as Colegio | null;
  if (!c) notFound();
  const filas = (compras.data ?? []) as Compra[];
  const promedio = c.compras ? c.valor_total / c.compras : null;

  return (
    <>
      <Encabezado
        volver={{ href: "/colegios", texto: "Colegios" }}
        titulo={suavizar(c.entidad)}
        descripcion={<>NIT {c.nit_entidad} · {[c.ciudad, c.departamento].filter(Boolean).join(", ") || "Sin ubicación en SECOP"}</>}
      />

      <Cifras>
        <Cifra valor={pesosCorto(c.valor_total)} etiqueta="Compró del tema" detalle="Últimos 6 meses" tono="turquesa" />
        <Cifra valor={num(c.compras)} etiqueta={c.compras === 1 ? "Compra" : "Compras"} detalle={promedio ? `${pesosCorto(promedio)} en promedio` : undefined} />
        <Cifra valor={fecha(c.ultima_compra)} etiqueta="Última compra" detalle={c.primera_compra && c.primera_compra !== c.ultima_compra ? `Primera: ${fecha(c.primera_compra)}` : undefined} />
        <Cifra valor={num(c.proveedores?.length ?? 0)} etiqueta="Proveedores conocidos" detalle="Según SECOP" />
      </Cifras>

      <div className="mt-10">
        <Seccion titulo="Qué compra">
          {c.que_compra?.length ? (
            <div className="flex flex-wrap gap-1.5">
              {c.que_compra.slice(0, 12).map((t) => <Chip key={t} tono="turquesa">{nombreLinea(t)}</Chip>)}
            </div>
          ) : (
            <p className="text-[13.5px] text-tinta-2">El nombre de sus compras es vago: entran por el código UNSPSC (juguetes, didácticos, deportes o mobiliario).</p>
          )}
          {c.proveedores && c.proveedores.length > 0 && (
            <p className="mt-4 text-[13.5px] text-tinta-2">
              <strong className="text-tinta">Le han vendido:</strong> {c.proveedores.slice(0, 8).map((p) => suavizar(p)).join(" · ")}
            </p>
          )}
        </Seccion>

        <Seccion titulo="Contacto">
          <p className="mb-4 text-[13px] text-tinta-3">
            SECOP no trae el correo ni el teléfono del colegio. Se consiguen en la secretaría de educación o en el directorio de establecimientos del MEN.
            Quien decide es el rector (ordenador del gasto) y quien paga es el auxiliar administrativo o pagador.
          </p>
          <FormContactoColegio nit={c.nit_entidad} inicial={{ estado: c.estado_contacto, notas: c.notas }} />
        </Seccion>

        <Seccion titulo={`Compras del tema (${num(filas.length)})`}>
          {filas.length === 0 ? (
            <Vacio>No hay compras guardadas.</Vacio>
          ) : (
            <ul className="divide-y divide-linea border-y border-linea">
              {filas.map((x) => (
                <li key={x.id} className="grid gap-x-6 gap-y-1 py-3 md:grid-cols-[1fr_130px_150px]">
                  <div className="min-w-0">
                    <p className="text-[14px] font-medium text-tinta">{suavizar(x.nombre) || "Sin nombre"}</p>
                    {x.descripcion && x.descripcion !== x.nombre && <p className="mt-0.5 line-clamp-2 text-[12.5px] text-tinta-2">{suavizar(x.descripcion)}</p>}
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <ChipNivel nivel={x.nivel} />
                      {x.proveedor && <span className="text-[12px] text-tinta-3">Le vendió {suavizar(x.proveedor)}</span>}
                    </div>
                  </div>
                  <div className="md:text-right">
                    <p className="text-[15px] font-bold text-tinta">{x.precio_base ? pesos(x.precio_base) : "Sin valor"}</p>
                    <p className="text-[12px] text-tinta-3">{fecha(x.fecha_publicacion)}</p>
                  </div>
                  <div className="md:text-right"><EnlaceSecop url={x.url} texto="Ver en SECOP" /></div>
                </li>
              ))}
            </ul>
          )}
        </Seccion>
      </div>
    </>
  );
}
