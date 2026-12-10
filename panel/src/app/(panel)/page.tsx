import type { Metadata } from "next";
import Link from "next/link";
import { exigirSesion } from "@/lib/auth";
import { alertasDocumentos } from "@/lib/empresa";
import { COLUMNAS_ADJUDICADO, haceDias, presentables, ultimasCorridas, type Adjudicado } from "@/lib/datos";
import { ESTADO_INTERNO, diasHasta, fecha, hace, horasDesde, num, pesosCorto, suavizar, textoCierre } from "@/lib/formato";
import { Aviso, ChipEstado, ChipNivel, ChipVeredicto, Cifra, Cifras, Encabezado, Seccion, Vacio } from "@/components/ui";

export const metadata: Metadata = { title: "Resumen" };

const fmtHoy = new Intl.DateTimeFormat("es-CO", { weekday: "long", day: "numeric", month: "long", timeZone: "America/Bogota" });

export default async function Resumen() {
  const { supabase } = await exigirSesion();

  const [lista, adj, corridas, seg, docs] = await Promise.all([
    presentables(supabase),
    supabase
      .from("v_adjudicados")
      .select(COLUMNAS_ADJUDICADO)
      .in("nivel", ["alta", "media"])
      .gte("fecha_firma", haceDias(30))
      .order("fecha_firma", { ascending: false })
      .limit(1000),
    ultimasCorridas(supabase, 30),
    supabase.from("seguimiento").select("estado_interno"),
    alertasDocumentos(supabase),
  ]);

  const adjudicados = (adj.data ?? []) as unknown as Adjudicado[];
  const altas = lista.filter((p) => p.nivel === "alta");
  const pronto = lista.filter((p) => {
    const d = diasHasta(p.fecha_cierre);
    return d != null && d >= 0 && d <= 3;
  });
  const enCatalogo = lista.filter((p) => p.veredicto === "alto" || p.veredicto === "parcial");
  const valorAbierto = lista.reduce((s, p) => s + (p.precio_base || 0), 0);
  const valorAdj = adjudicados.reduce((s, c) => s + (c.valor || 0), 0);

  const radar = corridas.find((c) => c.tipo === "radar" && c.estado === "ok");
  const horasRadar = horasDesde(radar?.terminada ?? radar?.iniciada);
  const atrasoSecop2 = Number(radar?.estadisticas?.secop2_atraso_horas ?? 0);
  const boletin = corridas.find((c) => c.tipo === "boletin" && c.estado === "ok");

  const conteoSeg = new Map<string, number>();
  for (const s of seg.data ?? []) conteoSeg.set(s.estado_interno, (conteoSeg.get(s.estado_interno) ?? 0) + 1);

  const destacados = lista.filter((p) => p.nivel !== "baja").slice(0, 8);
  const recientes = [...adjudicados]
    .sort((a, b) => (a.nivel === b.nivel ? 0 : a.nivel === "alta" ? -1 : 1) || (b.fecha_firma ?? "").localeCompare(a.fecha_firma ?? ""))
    .slice(0, 8);

  return (
    <>
      <Encabezado
        titulo="Resumen"
        descripcion={
          <>
            <span className="capitalize">{fmtHoy.format(new Date())}</span>. Radar leído {hace(radar?.terminada ?? radar?.iniciada)}
            {boletin && <> · último boletín {hace(boletin.iniciada)}</>}.
          </>
        }
      />

      {horasRadar != null && horasRadar > 6 && (
        <Aviso tono="rojo">El radar no ha leído SECOP en {Math.floor(horasRadar)} horas. Revisa <Link href="/radar" className="font-semibold underline">Estado del radar</Link>.</Aviso>
      )}
      {docs.vencidos.length > 0 && (
        <Aviso tono="rojo">
          <strong>Documento vencido:</strong> {docs.vencidos.join(", ")}. Sácalo de nuevo antes de presentar una propuesta y súbelo en{" "}
          <Link href="/empresa" className="font-semibold underline">Empresa</Link>.
        </Aviso>
      )}
      {atrasoSecop2 > 0 && (
        <Aviso>
          <strong>SECOP II no publica datos nuevos hace {Math.round(atrasoSecop2 / 24)} días</strong> (problema de datos.gov.co). Mientras
          tanto solo llegan procesos de SECOP I. Cuando vuelva, el radar recupera lo atrasado.
        </Aviso>
      )}

      <Cifras>
        <Cifra valor={num(lista.length)} etiqueta="Procesos abiertos" detalle={`${pesosCorto(valorAbierto)} en juego`} tono="turquesa" />
        <Cifra valor={num(altas.length)} etiqueta="Prioridad alta" detalle="Encajan con el perfil" tono="naranja" />
        <Cifra valor={num(pronto.length)} etiqueta="Cierran en 3 días" detalle="Decidir ya" />
        <Cifra
          valor={num(enCatalogo.length)}
          etiqueta="Los tenemos en catálogo"
          detalle={lista.length ? `${Math.round((enCatalogo.length / lista.length) * 100)} % de los abiertos` : undefined}
          tono="verde"
        />
        <Cifra valor={num(adjudicados.length)} etiqueta="Adjudicados en 30 días" detalle={`${pesosCorto(valorAdj)} contratados`} />
      </Cifras>

      <div className="mt-10 grid gap-x-12 gap-y-10 xl:grid-cols-2">
        <Seccion titulo="Presentables para mirar primero" extra={<Link href="/presentables" className="text-[13px] font-semibold text-turquesa-700">Ver todos →</Link>}>
          {destacados.length === 0 ? (
            <Vacio>No hay procesos abiertos de prioridad alta o media.</Vacio>
          ) : (
            <ul className="divide-y divide-linea">
              {destacados.map((p) => (
                <li key={p.id}>
                  <Link href={`/presentables/${p.id}`} className="group block py-3.5">
                    <div className="flex items-start justify-between gap-4">
                      <p className="line-clamp-2 text-[14px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(p.nombre)}</p>
                      <p className="shrink-0 text-[15px] font-bold text-tinta">{pesosCorto(p.precio_base)}</p>
                    </div>
                    <p className="mt-0.5 truncate text-[13px] text-tinta-2">
                      {suavizar(p.entidad)} · {p.ciudad ?? p.departamento}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <ChipNivel nivel={p.nivel} />
                      <ChipVeredicto veredicto={p.veredicto} cobertura={p.cobertura} />
                      <span className={`ml-1 text-[12px] font-semibold ${(diasHasta(p.fecha_cierre) ?? 99) <= 3 ? "text-naranja-700" : "text-tinta-3"}`}>
                        {p.fecha_cierre ? textoCierre(p.fecha_cierre) : `Publicado ${fecha(p.fecha_publicacion)}`}
                      </span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Seccion>

        <Seccion titulo="Adjudicados recientes" extra={<Link href="/adjudicados" className="text-[13px] font-semibold text-turquesa-700">Ver todos →</Link>}>
          {recientes.length === 0 ? (
            <Vacio>No hay contratos adjudicados del perfil en los últimos 30 días.</Vacio>
          ) : (
            <ul className="divide-y divide-linea">
              {recientes.map((c) => (
                <li key={c.id}>
                  <Link href={`/adjudicados/${c.id}`} className="group block py-3.5">
                    <div className="flex items-start justify-between gap-4">
                      <p className="truncate text-[14px] font-semibold text-tinta group-hover:text-turquesa-800">{suavizar(c.proveedor) || "Proveedor sin nombre"}</p>
                      <p className="shrink-0 text-[15px] font-bold text-tinta">{pesosCorto(c.valor)}</p>
                    </div>
                    <p className="mt-0.5 line-clamp-1 text-[13px] text-tinta-2">{suavizar(c.objeto)}</p>
                    <p className="mt-0.5 truncate text-[12px] text-tinta-3">
                      {suavizar(c.entidad)} · firmado {fecha(c.fecha_firma)}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <ChipNivel nivel={c.nivel} />
                      <ChipVeredicto veredicto={c.veredicto} cobertura={c.cobertura} />
                      {c.correo && <span className="ml-1 truncate text-[12px] font-medium text-turquesa-700">{c.correo}</span>}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Seccion>
      </div>

      <Seccion titulo="Seguimiento" extra={<Link href="/seguimiento" className="text-[13px] font-semibold text-turquesa-700">Abrir →</Link>}>
        {conteoSeg.size === 0 ? (
          <p className="py-3 text-[14px] text-tinta-2">
            Todavía no hay procesos en seguimiento. Desde el detalle de cada presentable puedes marcar si se van a presentar,
            si ya se presentaron o si se descartan.
          </p>
        ) : (
          <div className="flex flex-wrap gap-x-8 gap-y-3 py-2">
            {Object.keys(ESTADO_INTERNO)
              .filter((e) => conteoSeg.get(e))
              .map((e) => (
                <div key={e} className="flex items-center gap-2">
                  <ChipEstado estado={e} />
                  <span className="text-[15px] font-bold text-tinta">{conteoSeg.get(e)}</span>
                </div>
              ))}
          </div>
        )}
      </Seccion>
    </>
  );
}
