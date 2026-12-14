import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { exigirSesion } from "@/lib/auth";
import { FUENTE, diasHasta, esExterna, fecha, fechaHora, frase, instante, num, pesos, suavizar, textoCierre } from "@/lib/formato";
import { NOMBRE_DOCUMENTO, ORDEN_DOCUMENTOS, requisitosHabituales } from "@/lib/requisitos";
import {
  Aviso, Chip, ChipEstado, ChipNivel, ChipRup, ChipVeredicto, Cifra, Cifras, Cobertura, Dato, Datos, EnlaceSecop, Encabezado, Seccion, Vacio, requiereRup, urlSegura,
} from "@/components/ui";
import { FormSeguimiento } from "@/components/formularios-seguimiento";

export const metadata: Metadata = { title: "Presentable" };

type Ficha = { nombre: string; catalogo?: string; pagina?: number; codigo_ficha?: string };
type Item = { item: string; codigo?: string; estado: string; productos?: Ficha[]; fichas_en_linea?: number };
type Linea = { tipo: string; linea: string; fichas?: number; ejemplos?: string };

export default async function DetallePresentable({ params }: PageProps<"/presentables/[id]">) {
  const { id: crudo } = await params;
  if (!/^\d{1,15}$/.test(crudo)) notFound();
  const id = Number(crudo);
  const { supabase } = await exigirSesion();

  const [proc, anal, cot, seg, docs] = await Promise.all([
    supabase
      .from("procesos")
      .select("id,fuente,id_proceso,referencia,entidad,nit_entidad,departamento,ciudad,nombre,descripcion,modalidad,tipo_contrato,estado,precio_base,fecha_publicacion,fecha_ultima_publicacion,fecha_cierre,unspsc_principal,unspsc_adicionales,url,adjudicado,proveedor_adjudicado,valor_adjudicado,raw,primera_vez_visto")
      .eq("id", id)
      .maybeSingle(),
    supabase.from("analisis").select("nivel,puntaje,motivo,coincidencias,urgente").eq("proceso_id", id).order("creado", { ascending: false }).limit(1).maybeSingle(),
    supabase.from("cotejos").select("veredicto,cobertura,items_total,items_tenemos,resumen,items,lineas,productos,actualizado").eq("proceso_id", id).maybeSingle(),
    supabase.from("seguimiento").select("estado_interno,responsable,notas,valor_ofertado,actualizado").eq("proceso_id", id).maybeSingle(),
    supabase.from("documentos").select("id,nombre,tipo,extension,tamano,fecha_carga,url").eq("proceso_id", id).order("nombre"),
  ]);

  const p = proc.data;
  if (!p) notFound();
  const a = anal.data;
  const c = cot.data;
  const s = seg.data;
  const documentos = docs.data ?? [];

  const raw = (p.raw ?? {}) as Record<string, unknown>;
  const r = (k: string) => {
    const v = raw[k];
    return v == null || v === "" ? null : String(v);
  };
  const secop2 = p.fuente === "secop2";
  const secop1 = p.fuente === "secop1";
  const externa = esExterna(p.fuente);
  const portal = externa ? (FUENTE[p.fuente] ?? p.fuente) : "SECOP";
  const d = diasHasta(p.fecha_cierre);
  const items = ((c?.items ?? []) as Item[]).slice().sort((x, y) => (x.estado === y.estado ? 0 : x.estado === "LO TENEMOS" ? -1 : 1));
  const lineas = (c?.lineas ?? []) as Linea[];
  const fichas = ((c?.productos ?? []) as Ficha[]).filter((f, i, arr) => arr.findIndex((g) => g.nombre === f.nombre) === i).slice(0, 8);
  const coinc = (a?.coincidencias ?? {}) as Record<string, unknown>;
  const req = requisitosHabituales(p.modalidad, p.fuente);

  const porTipo = new Map<string, typeof documentos>();
  for (const doc of documentos) porTipo.set(doc.tipo, [...(porTipo.get(doc.tipo) ?? []), doc]);

  const duracion = secop2
    ? r("duracion") && `${r("duracion")} ${r("unidad_de_duracion") ?? ""}`.trim()
    : r("plazo_de_ejec_del_contrato") && `${r("plazo_de_ejec_del_contrato")} ${(r("rango_de_ejec_del_contrato") ?? "").replace(/^D$/, "días").replace(/^M$/, "meses")}`.trim();

  return (
    <>
      <Encabezado
        volver={{ href: "/presentables", texto: "Presentables" }}
        titulo={suavizar(p.nombre)}
        descripcion={<>{suavizar(p.entidad)} · {[p.ciudad, p.departamento].filter(Boolean).join(", ")}</>}
      >
        <EnlaceSecop url={p.url} texto={`Abrir el caso en ${portal}`} principal />
      </Encabezado>

      <div className="-mt-4 mb-6 flex flex-wrap gap-1.5">
        <ChipNivel nivel={a?.nivel} />
        <ChipRup motivo={a?.motivo} />
        <ChipVeredicto veredicto={c?.veredicto} cobertura={c?.cobertura} />
        <ChipEstado estado={s?.estado_interno} />
        <Chip>{FUENTE[p.fuente] ?? p.fuente}</Chip>
        {a?.urgente && <Chip tono="naranja">Urgente</Chip>}
      </div>

      {requiereRup(a?.motivo) && (
        <Aviso tono="rojo">
          <strong>Este proceso exige RUP y Tikariy no lo tiene.</strong> Es {p.modalidad?.toLowerCase()}: sin RUP la oferta se rechaza. Sirve para
          ver precios y quién gana, no para presentarse.
        </Aviso>
      )}
      {(p.adjudicado || ["Cancelado", "Seleccionado"].includes(p.estado) || (d != null && d < 0)) && (
        <Aviso tono="rojo">
          Este proceso ya no está abierto ({p.adjudicado ? `adjudicado${p.proveedor_adjudicado ? ` a ${suavizar(p.proveedor_adjudicado)}` : ""}` : d != null && d < 0 ? "cerró" : p.estado.toLowerCase()}).
        </Aviso>
      )}

      <Cifras>
        <Cifra valor={p.precio_base ? pesos(p.precio_base) : "No publicado"} etiqueta="Presupuesto oficial" detalle={!p.precio_base && externa ? `${portal} no publica el presupuesto` : undefined} tono="turquesa" />
        <Cifra
          valor={p.fecha_cierre ? fechaHora(p.fecha_cierre) : "—"}
          etiqueta={p.fecha_cierre ? textoCierre(p.fecha_cierre) : "Sin fecha de cierre"}
          detalle={secop1 ? "SECOP I no publica el cierre: revisar el cronograma" : "Cierre para recibir ofertas"}
          tono={d != null && d <= 3 ? "naranja" : "tinta"}
        />
        <Cifra valor={<span className="text-[18px] leading-tight">{p.modalidad}</span>} etiqueta="Modalidad" />
        <Cifra
          valor={c?.items_total ? `${c.items_tenemos} de ${c.items_total}` : "—"}
          etiqueta="Categorías que tenemos"
          detalle={c?.cobertura != null ? `${Math.round(c.cobertura * 100)} % de lo que piden` : "Sin cotejo"}
          tono="verde"
        />
        <Cifra valor={a?.puntaje ?? "—"} etiqueta="Puntaje del perfil" detalle={a?.nivel ? `Prioridad ${a.nivel}` : undefined} />
      </Cifras>

      <div className="mt-10">
        <Seccion titulo="Resumen del proceso">
          {p.descripcion && <p className="mb-6 max-w-4xl text-[14.5px] leading-relaxed whitespace-pre-line text-tinta">{frase(p.descripcion)}</p>}
          <Datos columnas={4}>
            <Dato etiqueta="Referencia">{p.referencia}</Dato>
            <Dato etiqueta="ID del proceso">{p.id_proceso}</Dato>
            <Dato etiqueta={`Estado en ${portal}`}>{p.estado}</Dato>
            <Dato etiqueta="Tipo de contrato">{p.tipo_contrato ?? r("tipo_de_contrato")}</Dato>
            <Dato etiqueta="Duración">{duracion}</Dato>
            <Dato etiqueta="Entidad">{suavizar(p.entidad)}{p.nit_entidad && <span className="block text-[12px] text-tinta-3">NIT {p.nit_entidad}</span>}</Dato>
            <Dato etiqueta="Dependencia">{suavizar(r("nombre_de_la_unidad_de") ?? r("nombre_sub_unidad_ejecutora"))}</Dato>
            <Dato etiqueta="Lugar de entrega">{suavizar(r("municipio_de_entrega")) || [p.ciudad, p.departamento].filter(Boolean).join(", ")}</Dato>
            <Dato etiqueta="Publicado">{fechaHora(p.fecha_publicacion)}</Dato>
            <Dato etiqueta={`Última actualización en ${portal}`}>{fechaHora(p.fecha_ultima_publicacion)}</Dato>
            {secop2 && <Dato etiqueta="Apertura de ofertas">{fechaHora(r("fecha_de_apertura_de_respuesta"))}</Dato>}
            <Dato etiqueta="Visto por el radar">{instante(p.primera_vez_visto)}</Dato>
            {secop2 && <Dato etiqueta="Interesados / ofertas">{`${num(Number(r("proveedores_que_manifestaron") ?? 0))} interesados · ${num(Number(r("respuestas_al_procedimiento") ?? 0))} ofertas`}</Dato>}
            {secop2 && <Dato etiqueta="Visitas al proceso">{num(Number(r("visualizaciones_del") ?? 0))}</Dato>}
            <Dato etiqueta="Código UNSPSC principal">{p.unspsc_principal}</Dato>
            {secop1 && <Dato etiqueta="Clase">{r("nombre_clase")}</Dato>}
          </Datos>
          {r("justificaci_n_modalidad_de") && (
            <p className="mt-5 text-[13px] text-tinta-2"><strong className="text-tinta">Justificación de la modalidad:</strong> {r("justificaci_n_modalidad_de")}</p>
          )}
          {a?.motivo && (
            <p className="mt-2 text-[13px] text-tinta-2">
              <strong className="text-tinta">Por qué lo trajo el radar:</strong> {a.motivo}
              {Array.isArray(coinc.producto) && coinc.producto.length > 0 && <> (palabras: {(coinc.producto as string[]).join(", ")})</>}
            </p>
          )}
        </Seccion>

        <Seccion titulo="Qué están pidiendo" extra={<Cobertura valor={c?.cobertura} />}>
          {!c ? (
            <Vacio>Este proceso todavía no tiene cotejo con el catálogo.</Vacio>
          ) : (
            <>
              {c.resumen && <p className="mb-4 text-[14px] text-tinta">{c.resumen}</p>}
              {items.length > 0 && (
                <table className="w-full text-left text-[13.5px]">
                  <thead>
                    <tr className="border-b border-linea text-[11px] font-semibold tracking-wider text-tinta-3 uppercase">
                      <th className="py-2 pr-4 font-semibold">Categoría pedida</th>
                      <th className="py-2 pr-4 font-semibold">UNSPSC</th>
                      <th className="py-2 pr-4 font-semibold">¿La tenemos?</th>
                      <th className="py-2 font-semibold">Fichas de nuestro catálogo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((it, i) => (
                      <tr key={`${it.codigo}-${i}`} className="border-b border-linea align-top">
                        <td className="py-2.5 pr-4 font-medium text-tinta">{it.item}</td>
                        <td className="py-2.5 pr-4 text-tinta-2">{it.codigo}</td>
                        <td className="py-2.5 pr-4">
                          {it.estado === "LO TENEMOS" ? <Chip tono="verde">Sí</Chip> : <Chip>No</Chip>}
                        </td>
                        <td className="py-2.5 text-tinta-2">
                          {(it.productos ?? []).slice(0, 3).map((f) => suavizar(f.nombre)).filter((v, j, arr) => arr.indexOf(v) === j).join(" · ") || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {lineas.length > 0 && (
                <div className="mt-6">
                  <h3 className="mb-2 text-[13px] font-semibold text-tinta">Líneas del catálogo que nombra el objeto</h3>
                  <ul className="space-y-1.5 text-[13.5px]">
                    {lineas.map((l, i) => (
                      <li key={i} className="text-tinta-2">
                        <strong className="text-tinta">{l.linea}</strong>
                        {l.fichas != null && <> · {l.fichas} fichas</>}
                        {l.ejemplos && <span className="text-tinta-3"> · {suavizar(l.ejemplos.split(";").slice(0, 5).join(", "))}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {fichas.length > 0 && (
                <div className="mt-6">
                  <h3 className="mb-2 text-[13px] font-semibold text-tinta">Fichas sugeridas para la oferta</h3>
                  <ul className="grid gap-x-8 gap-y-1 text-[13.5px] sm:grid-cols-2">
                    {fichas.map((f, i) => (
                      <li key={i} className="text-tinta">
                        {suavizar(f.nombre)}
                        <span className="text-tinta-3"> · {f.catalogo}{f.pagina ? `, pág. ${f.pagina}` : ""}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </Seccion>

        <Seccion titulo="Documentos para presentarse">
          <div className="grid gap-10 lg:grid-cols-2">
            <div>
              <h3 className="mb-1 text-[14px] font-semibold text-tinta">Publicados en {portal} {documentos.length > 0 && <span className="font-normal text-tinta-3">({documentos.length})</span>}</h3>
              <p className="mb-3 text-[12.5px] text-tinta-3">Se abren en {portal}. Empieza por el pliego o invitación y el estudio previo.</p>
              {!secop2 ? (
                <p className="text-[13.5px] text-tinta-2">{secop1 ? "SECOP I" : portal} no publica los documentos en datos abiertos: revísalos en el enlace del caso.</p>
              ) : documentos.length === 0 ? (
                <p className="text-[13.5px] text-tinta-2">La entidad todavía no ha publicado documentos, o datos abiertos aún no los trae.</p>
              ) : (
                <div className="space-y-4">
                  {ORDEN_DOCUMENTOS.filter((t) => porTipo.has(t)).map((t) => (
                    <div key={t}>
                      <p className="text-[12px] font-bold tracking-wide text-tinta-2 uppercase">{NOMBRE_DOCUMENTO[t] ?? t}</p>
                      <ul className="mt-1 space-y-1">
                        {porTipo.get(t)!.map((doc) => {
                          const u = urlSegura(doc.url);
                          return (
                            <li key={doc.id} className="text-[13.5px]">
                              {u ? (
                                <a href={u} target="_blank" rel="noopener noreferrer" className="text-turquesa-700 hover:text-turquesa-900 hover:underline">
                                  {doc.nombre}
                                </a>
                              ) : (
                                doc.nombre
                              )}
                              {doc.fecha_carga && <span className="text-tinta-3"> · {fecha(doc.fecha_carga)}</span>}
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <h3 className="mb-1 text-[14px] font-semibold text-tinta">Lo que normalmente piden en {p.modalidad.toLowerCase()}</h3>
              <p className="mb-3 text-[12.5px] text-tinta-3">{req.nota} Confírmalo en el pliego: cada entidad agrega o quita requisitos.</p>
              <ol className="space-y-2">
                {req.lista.map((q, i) => (
                  <li key={i} className="flex gap-3 text-[13.5px]">
                    <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-turquesa-50 text-[11px] font-bold text-turquesa-800">{i + 1}</span>
                    <span>
                      <span className="font-medium text-tinta">{q.texto}</span>
                      {q.detalle && <span className="block text-[12.5px] text-tinta-3">{q.detalle}</span>}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </Seccion>

        <Seccion titulo="Seguimiento" id="seguimiento" extra={s?.actualizado ? <span className="text-[12px] text-tinta-3">Actualizado {instante(s.actualizado)}</span> : undefined}>
          <FormSeguimiento procesoId={p.id} inicial={s ?? {}} />
        </Seccion>
      </div>
    </>
  );
}
