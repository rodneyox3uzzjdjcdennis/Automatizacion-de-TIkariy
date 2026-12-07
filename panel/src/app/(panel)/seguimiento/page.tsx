import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { ESTADO_INTERNO, ESTADO_PROVEEDOR, instante, num, pesos, pesosCorto, suavizar, textoCierre } from "@/lib/formato";
import { ChipContacto, ChipEstado, Cifra, Cifras, Encabezado, Seccion, Vacio } from "@/components/ui";

export const metadata: Metadata = { title: "Seguimiento" };

type FilaProceso = {
  proceso_id: number;
  estado_interno: string;
  responsable: string | null;
  notas: string | null;
  valor_ofertado: number | null;
  actualizado: string;
  procesos: { id: number; nombre: string; entidad: string | null; precio_base: number; fecha_cierre: string | null } | null;
};
type FilaProveedor = {
  proveedor_id: number;
  estado: string;
  notas: string | null;
  actualizado: string;
  proveedores: { id: number; nombre: string; correo: string | null; telefono: string | null } | null;
};

// Orden del embudo: lo que hay que mover primero arriba.
const ORDEN = ["aprobado", "en_revision", "presentado", "ganado", "perdido", "descartado", "nuevo"];
const ORDEN_CONTACTO = ["respondio", "contactado", "cliente", "pendiente", "descartado"];

export default async function Seguimiento() {
  const { supabase } = await exigirSesion();
  const [proc, prov] = await Promise.all([
    supabase
      .from("seguimiento")
      .select("proceso_id,estado_interno,responsable,notas,valor_ofertado,actualizado,procesos(id,nombre,entidad,precio_base,fecha_cierre)")
      .order("actualizado", { ascending: false })
      .limit(1000),
    supabase
      .from("seguimiento_proveedores")
      .select("proveedor_id,estado,notas,actualizado,proveedores(id,nombre,correo,telefono)")
      .order("actualizado", { ascending: false })
      .limit(1000),
  ]);
  const procesos = (proc.data ?? []) as unknown as FilaProceso[];
  const proveedores = (prov.data ?? []) as unknown as FilaProveedor[];

  const ganados = procesos.filter((s) => s.estado_interno === "ganado");
  const perdidos = procesos.filter((s) => s.estado_interno === "perdido");
  const presentados = procesos.filter((s) => ["presentado", "ganado", "perdido"].includes(s.estado_interno));
  const decididos = ganados.length + perdidos.length;
  const valorGanado = ganados.reduce((t, s) => t + (s.valor_ofertado ?? s.procesos?.precio_base ?? 0), 0);

  return (
    <>
      <Encabezado
        titulo="Seguimiento"
        descripcion="Los procesos a los que el equipo les está haciendo seguimiento y el contacto con las empresas ganadoras. Se actualiza desde el detalle de cada presentable o adjudicado."
      />

      <Cifras>
        <Cifra valor={num(procesos.filter((s) => s.estado_interno === "aprobado").length)} etiqueta="Vamos a presentarnos" tono="turquesa" />
        <Cifra valor={num(presentados.length)} etiqueta="Presentados" />
        <Cifra valor={num(ganados.length)} etiqueta="Ganados" detalle={valorGanado ? pesosCorto(valorGanado) : undefined} tono="verde" />
        <Cifra valor={decididos ? `${Math.round((ganados.length / decididos) * 100)} %` : "—"} etiqueta="Tasa de éxito" detalle={decididos ? `${ganados.length} de ${decididos} decididos` : "Sin resultados aún"} />
        <Cifra valor={num(proveedores.filter((p) => p.estado === "cliente").length)} etiqueta="Ganadores que son clientes" detalle={`${num(proveedores.length)} contactos registrados`} tono="naranja" />
      </Cifras>

      <div className="mt-10">
        <Seccion titulo="Procesos">
          {procesos.length === 0 ? (
            <Vacio>
              Aún no hay procesos en seguimiento. Abre un <Link href="/presentables" className="font-semibold text-turquesa-700">presentable</Link> y marca su estado.
            </Vacio>
          ) : (
            ORDEN.filter((e) => procesos.some((s) => s.estado_interno === e)).map((e) => (
              <div key={e} className="mb-6">
                <div className="mb-1 flex items-center gap-2">
                  <ChipEstado estado={e} />
                  <span className="text-[13px] text-tinta-3">{procesos.filter((s) => s.estado_interno === e).length}</span>
                </div>
                <ul className="divide-y divide-linea border-b border-linea">
                  {procesos
                    .filter((s) => s.estado_interno === e)
                    .map((s) => (
                      <li key={s.proceso_id}>
                        <Link href={`/presentables/${s.proceso_id}#seguimiento`} className="group grid gap-x-6 gap-y-1 py-3 md:grid-cols-[1fr_150px_180px]">
                          <span className="min-w-0">
                            <span className="line-clamp-1 text-[14px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(s.procesos?.nombre) || `Proceso ${s.proceso_id}`}</span>
                            <span className="block truncate text-[12.5px] text-tinta-2">
                              {suavizar(s.procesos?.entidad)}
                              {s.responsable && <> · {s.responsable}</>}
                            </span>
                            {s.notas && <span className="mt-0.5 line-clamp-1 block text-[12.5px] text-tinta-3">{s.notas}</span>}
                          </span>
                          <span className="text-[13px] md:text-right">
                            <span className="block font-bold text-tinta">{pesosCorto(s.procesos?.precio_base)}</span>
                            {s.valor_ofertado != null && <span className="block text-[12px] text-tinta-3">Ofertado {pesos(s.valor_ofertado)}</span>}
                          </span>
                          <span className="text-[12.5px] text-tinta-3 md:text-right">
                            {["aprobado", "en_revision"].includes(e) && s.procesos?.fecha_cierre && <span className="block font-semibold text-naranja-700">{textoCierre(s.procesos.fecha_cierre)}</span>}
                            Actualizado {instante(s.actualizado)}
                          </span>
                        </Link>
                      </li>
                    ))}
                </ul>
              </div>
            ))
          )}
        </Seccion>

        <Seccion titulo="Contacto con ganadores">
          {proveedores.length === 0 ? (
            <Vacio>
              Aún no hay contactos registrados. Desde el detalle de un <Link href="/adjudicados" className="font-semibold text-turquesa-700">adjudicado</Link> puedes marcar si ya escribiste a la empresa.
            </Vacio>
          ) : (
            <ul className="divide-y divide-linea border-y border-linea">
              {[...proveedores]
                .sort((a, b) => ORDEN_CONTACTO.indexOf(a.estado) - ORDEN_CONTACTO.indexOf(b.estado))
                .map((p) => (
                  <li key={p.proveedor_id}>
                    <Link href={`/adjudicados?proveedor=${p.proveedor_id}&periodo=todo&nivel=todas`} className="group grid gap-x-6 gap-y-1 py-3 md:grid-cols-[1fr_200px_170px]">
                      <span className="min-w-0">
                        <span className="block truncate text-[14px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(p.proveedores?.nombre)}</span>
                        {p.notas && <span className="line-clamp-1 block text-[12.5px] text-tinta-3">{p.notas}</span>}
                      </span>
                      <span className="truncate text-[13px] text-tinta-2">{p.proveedores?.correo ?? p.proveedores?.telefono ?? "—"}</span>
                      <span className="flex items-center gap-2 md:justify-end">
                        <ChipContacto estado={p.estado} />
                      </span>
                    </Link>
                  </li>
                ))}
            </ul>
          )}
          <p className="mt-2 text-[12px] text-tinta-3">Estados: {Object.values(ESTADO_PROVEEDOR).join(" → ")}. Procesos: {Object.values(ESTADO_INTERNO).join(", ")}.</p>
        </Seccion>
      </div>
    </>
  );
}
