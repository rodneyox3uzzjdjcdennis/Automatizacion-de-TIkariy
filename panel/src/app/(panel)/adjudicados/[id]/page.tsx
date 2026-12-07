import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { exigirSesion } from "@/lib/auth";
import { esPersonaNatural } from "@/lib/datos";
import { correoParaGanador, correoValido, mailto, telefonoLimpio, whatsapp } from "@/lib/contacto";
import { FUENTE, fecha, fechaHora, frase, instante, num, pesos, pesosCorto, suavizar } from "@/lib/formato";
import {
  Aviso, Chip, ChipContacto, ChipNivel, ChipVeredicto, Cifra, Cifras, Cobertura, Dato, Datos, EnlaceSecop, Encabezado, Seccion, Vacio,
} from "@/components/ui";
import { BotonCopiar } from "@/components/copiar";
import { FormContacto } from "@/components/formularios-seguimiento";

export const metadata: Metadata = { title: "Adjudicado" };

type Ficha = { nombre: string; catalogo?: string; pagina?: number };
type Item = { item: string; codigo?: string; estado: string; productos?: Ficha[] };

function dias(desde?: string | null, hasta?: string | null) {
  if (!desde || !hasta) return null;
  const d = Math.round((Date.parse(`${hasta}Z`) - Date.parse(`${desde}Z`)) / 86_400_000);
  return d > 0 ? d : null;
}

const botonCorreo =
  "rounded-md bg-turquesa-700 px-3 py-1.5 text-[13px] font-semibold text-white hover:bg-turquesa-800";
const botonSecundario =
  "rounded-md border border-linea bg-white px-3 py-1.5 text-[13px] font-semibold text-tinta hover:border-turquesa-500 hover:text-turquesa-800";

function FilaContacto({ etiqueta, valor, acciones }: { etiqueta: string; valor: ReactNode; acciones?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-b border-linea py-3 last:border-b-0">
      <div className="min-w-0">
        <p className="text-[12px] font-semibold text-tinta-3">{etiqueta}</p>
        <p className="text-[15px] font-semibold break-all text-tinta">{valor}</p>
      </div>
      {acciones && <div className="flex flex-wrap gap-2">{acciones}</div>}
    </div>
  );
}

export default async function DetalleAdjudicado({ params }: PageProps<"/adjudicados/[id]">) {
  const { id: crudo } = await params;
  if (!/^\d{1,15}$/.test(crudo)) notFound();
  const id = Number(crudo);
  const { supabase } = await exigirSesion();

  const { data: c } = await supabase
    .from("contratos")
    .select("id,fuente,id_contrato,id_portafolio,proceso_id,proveedor_id,proveedor_nombre,proveedor_documento,entidad,nit_entidad,departamento,ciudad,objeto,descripcion,modalidad,tipo_contrato,estado,valor,fecha_firma,fecha_inicio,fecha_fin,unspsc_principal,url,nivel,puntaje,motivo,primera_vez_visto")
    .eq("id", id)
    .maybeSingle();
  if (!c) notFound();

  const [prov, cot, dir, otros, proc, seg] = await Promise.all([
    c.proveedor_id
      ? supabase.from("proveedores").select("*").eq("id", c.proveedor_id).maybeSingle()
      : Promise.resolve({ data: null }),
    supabase.from("cotejos_contratos").select("veredicto,cobertura,items_total,items_tenemos,resumen,items,productos").eq("contrato_id", id).maybeSingle(),
    c.proveedor_id
      ? supabase.from("v_directorio_proveedores").select("contratos,valor_total,ultimo_contrato,entidades").eq("id", c.proveedor_id).maybeSingle()
      : Promise.resolve({ data: null }),
    c.proveedor_id
      ? supabase.from("contratos").select("id,objeto,entidad,valor,fecha_firma").eq("proveedor_id", c.proveedor_id).neq("id", id).order("fecha_firma", { ascending: false }).limit(8)
      : Promise.resolve({ data: [] }),
    c.proceso_id
      ? supabase.from("procesos").select("id,nombre,precio_base,url,raw->respuestas_al_procedimiento,raw->proveedores_que_manifestaron").eq("id", c.proceso_id).maybeSingle()
      : Promise.resolve({ data: null }),
    c.proveedor_id
      ? supabase.from("seguimiento_proveedores").select("estado,notas,actualizado").eq("proveedor_id", c.proveedor_id).maybeSingle()
      : Promise.resolve({ data: null }),
  ]);

  const p = prov.data as Record<string, string | boolean | null> | null;
  const k = cot.data;
  const d = dir.data;
  const proceso = proc.data as { id: number; nombre: string; precio_base: number; url: string; respuestas_al_procedimiento?: string; proveedores_que_manifestaron?: string } | null;
  const s = seg.data;

  const nombreProveedor = suavizar((p?.nombre as string) ?? c.proveedor_nombre) || "Proveedor sin nombre";
  const items = ((k?.items ?? []) as Item[]).slice().sort((x, y) => (x.estado === y.estado ? 0 : x.estado === "LO TENEMOS" ? -1 : 1));
  const tenemos = items.filter((i) => i.estado === "LO TENEMOS").map((i) => i.item);
  const fichas = ((k?.productos ?? []) as Ficha[]).filter((f, i, arr) => arr.findIndex((g) => g.nombre === f.nombre) === i).slice(0, 8);
  const natural = esPersonaNatural(p?.tipo_empresa as string | null);
  const plantilla = correoParaGanador({
    proveedor: nombreProveedor,
    objeto: frase(c.objeto),
    entidad: suavizar(c.entidad),
    ciudad: c.ciudad,
    categorias: tenemos,
  });

  const correo = correoValido(p?.correo as string);
  const tel = telefonoLimpio(p?.telefono as string);
  const correoRep = correoValido(p?.correo_representante as string);
  const telRep = telefonoLimpio(p?.telefono_representante as string);
  const plazo = dias(c.fecha_inicio ?? c.fecha_firma, c.fecha_fin);
  const valorMenos = proceso?.precio_base && c.valor ? 1 - c.valor / proceso.precio_base : null;

  const contactos = (valorCorreo: string | null, valorTel: string | null) => ({
    correo: valorCorreo && (
      <a href={mailto(valorCorreo, plantilla.asunto, plantilla.cuerpo)} className={botonCorreo}>Mandar correo</a>
    ),
    telefono: valorTel && (
      <>
        <BotonCopiar valor={valorTel} />
        {whatsapp(valorTel) && (
          <a href={whatsapp(valorTel)!} target="_blank" rel="noopener noreferrer" className={botonSecundario}>WhatsApp</a>
        )}
      </>
    ),
  });
  const empresa = contactos(correo, tel);
  const rep = contactos(correoRep, telRep);

  return (
    <>
      <Encabezado
        volver={{ href: "/adjudicados", texto: "Adjudicados" }}
        titulo={nombreProveedor}
        descripcion={<>Ganó: {frase(c.objeto)}</>}
      >
        <EnlaceSecop url={c.url} texto="Abrir el caso en SECOP" principal />
      </Encabezado>

      <div className="-mt-4 mb-6 flex flex-wrap gap-1.5">
        <ChipNivel nivel={c.nivel} />
        <ChipVeredicto veredicto={k?.veredicto} cobertura={k?.cobertura} />
        {c.proveedor_id && <ChipContacto estado={s?.estado} />}
        <Chip>{FUENTE[c.fuente] ?? c.fuente}</Chip>
        {natural && <Chip tono="morado">Persona natural</Chip>}
        {p?.es_pyme === true && <Chip>Pyme</Chip>}
      </div>

      <Cifras>
        <Cifra valor={pesos(c.valor)} etiqueta="Valor del contrato" tono="turquesa" />
        <Cifra valor={fecha(c.fecha_firma)} etiqueta="Firmado" detalle={c.fecha_fin ? `Termina ${fecha(c.fecha_fin)}` : undefined} />
        <Cifra valor={plazo ? `${num(plazo)} días` : "—"} etiqueta="Plazo de ejecución" detalle={c.fecha_inicio ? `Desde ${fecha(c.fecha_inicio)}` : undefined} />
        <Cifra
          valor={k?.items_total ? `${k.items_tenemos} de ${k.items_total}` : "—"}
          etiqueta="Categorías que tenemos"
          detalle={k?.cobertura != null ? `${Math.round(k.cobertura * 100)} % de lo que compró` : "Sin cotejo"}
          tono="verde"
        />
        <Cifra valor={d ? num(d.contratos) : "—"} etiqueta="Contratos que ha ganado" detalle={d ? `${pesosCorto(d.valor_total)} en total` : undefined} />
      </Cifras>

      <div className="mt-10">
        <Seccion titulo="Contacto del ganador">
          {natural && (
            <Aviso>
              Es una <strong>persona natural</strong>: su correo y su teléfono son datos personales (Ley 1581 de 2012). Úsalos solo para
              ofrecerle productos relacionados con este contrato, preséntate como Tikariy y no vuelvas a escribirle si pide que no lo contacten.
            </Aviso>
          )}
          {!p ? (
            <Vacio>SECOP no trae los datos de contacto de este proveedor.</Vacio>
          ) : (
            <div className="grid gap-x-12 lg:grid-cols-2">
              <div>
                <h3 className="mb-1 text-[14px] font-semibold text-tinta">Empresa</h3>
                <FilaContacto etiqueta="Correo" valor={correo ?? <span className="text-tinta-3">No registrado</span>} acciones={empresa.correo} />
                <FilaContacto etiqueta="Teléfono" valor={tel ?? <span className="text-tinta-3">No registrado</span>} acciones={empresa.telefono} />
                <FilaContacto etiqueta="Dirección" valor={[p.direccion, suavizar(p.municipio as string), suavizar(p.departamento as string)].filter(Boolean).join(", ") || "—"} />
                {p.sitio_web && <FilaContacto etiqueta="Sitio web" valor={p.sitio_web as string} />}
              </div>
              <div>
                <h3 className="mb-1 text-[14px] font-semibold text-tinta">Representante legal</h3>
                <FilaContacto etiqueta="Nombre" valor={suavizar(p.representante_legal as string) || "—"} />
                <FilaContacto etiqueta="Correo" valor={correoRep ?? <span className="text-tinta-3">No registrado</span>} acciones={rep.correo} />
                <FilaContacto etiqueta="Teléfono" valor={telRep ?? <span className="text-tinta-3">No registrado</span>} acciones={rep.telefono} />
              </div>
            </div>
          )}
          {(correo || correoRep) && (
            <p className="mt-3 text-[12.5px] text-tinta-3">
              &quot;Mandar correo&quot; abre tu programa de correo con un mensaje sugerido que puedes editar antes de enviarlo.
            </p>
          )}
          {c.proveedor_id && (
            <div className="mt-6 border-t border-linea pt-5">
              <FormContacto proveedorId={c.proveedor_id} contratoId={c.id} inicial={s ?? {}} />
              {s?.actualizado && <p className="mt-2 text-[12px] text-tinta-3">Actualizado {instante(s.actualizado)}</p>}
            </div>
          )}
        </Seccion>

        <Seccion titulo="El contrato">
          {c.descripcion && c.descripcion.trim() !== c.objeto.trim() && (
            <p className="mb-6 max-w-4xl text-[14.5px] leading-relaxed whitespace-pre-line text-tinta">{frase(c.descripcion)}</p>
          )}
          <Datos columnas={4}>
            <Dato etiqueta="Objeto">{frase(c.objeto)}</Dato>
            <Dato etiqueta="Entidad contratante">{suavizar(c.entidad)}{c.nit_entidad && <span className="block text-[12px] text-tinta-3">NIT {c.nit_entidad}</span>}</Dato>
            <Dato etiqueta="Lugar">{[c.ciudad, c.departamento].filter(Boolean).join(", ")}</Dato>
            <Dato etiqueta="Modalidad">{c.modalidad}</Dato>
            <Dato etiqueta="Tipo de contrato">{c.tipo_contrato}</Dato>
            <Dato etiqueta="Estado del contrato">{c.estado}</Dato>
            <Dato etiqueta="ID del contrato">{c.id_contrato}</Dato>
            <Dato etiqueta="Código UNSPSC">{c.unspsc_principal}</Dato>
            <Dato etiqueta="Fecha de firma">{fechaHora(c.fecha_firma)}</Dato>
            <Dato etiqueta="Inicio">{fecha(c.fecha_inicio)}</Dato>
            <Dato etiqueta="Fin">{fecha(c.fecha_fin)}</Dato>
            <Dato etiqueta="Visto por el radar">{instante(c.primera_vez_visto)}</Dato>
            <Dato etiqueta="Ganador">{nombreProveedor}{(p?.documento ?? c.proveedor_documento) && <span className="block text-[12px] text-tinta-3">NIT / documento {String(p?.documento ?? c.proveedor_documento)}</span>}</Dato>
            <Dato etiqueta="Tipo de empresa">{p?.tipo_empresa as string}</Dato>
          </Datos>
          {proceso && (
            <div className="mt-6 border-t border-linea pt-4 text-[13.5px] text-tinta-2">
              <strong className="text-tinta">Proceso de origen:</strong>{" "}
              <Link href={`/presentables/${proceso.id}`} className="font-semibold text-turquesa-700 hover:underline">{suavizar(proceso.nombre)}</Link>
              {" · "}presupuesto {pesos(proceso.precio_base)}
              {valorMenos != null && valorMenos > 0.005 && <> · se adjudicó un {Math.round(valorMenos * 100)} % por debajo</>}
              {proceso.respuestas_al_procedimiento != null && <> · {num(Number(proceso.respuestas_al_procedimiento))} ofertas recibidas</>}
            </div>
          )}
          {c.motivo && <p className="mt-3 text-[13px] text-tinta-2"><strong className="text-tinta">Por qué lo trajo el radar:</strong> {c.motivo}</p>}
        </Seccion>

        <Seccion titulo="Qué compraron y qué les podemos vender" extra={<Cobertura valor={k?.cobertura} />}>
          {!k ? (
            <Vacio>Este contrato todavía no tiene cotejo con el catálogo.</Vacio>
          ) : (
            <>
              {k.resumen && <p className="mb-4 text-[14px] text-tinta">{k.resumen}</p>}
              {items.length > 0 && (
                <ul className="divide-y divide-linea border-y border-linea">
                  {items.map((it, i) => (
                    <li key={i} className="grid gap-2 py-3 text-[13.5px] md:grid-cols-[1fr_90px_2fr]">
                      <span className="font-medium text-tinta">{it.item} <span className="font-normal text-tinta-3">· {it.codigo}</span></span>
                      <span>{it.estado === "LO TENEMOS" ? <Chip tono="verde">Lo tenemos</Chip> : <Chip>No</Chip>}</span>
                      <span className="text-tinta-2">{(it.productos ?? []).slice(0, 4).map((f) => suavizar(f.nombre)).filter((v, j, arr) => arr.indexOf(v) === j).join(" · ") || "—"}</span>
                    </li>
                  ))}
                </ul>
              )}
              {fichas.length > 0 && (
                <div className="mt-6">
                  <h3 className="mb-2 text-[13px] font-semibold text-tinta">Fichas para ofrecerle</h3>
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

        {c.proveedor_id && (
          <Seccion
            titulo="Otros contratos que ha ganado"
            extra={d && d.contratos > 1 ? <Link href={`/adjudicados?proveedor=${c.proveedor_id}&periodo=todo&nivel=todas`} className="text-[13px] font-semibold text-turquesa-700">Ver los {num(d.contratos)} →</Link> : undefined}
          >
            {(otros.data ?? []).length === 0 ? (
              <Vacio>No tiene otros contratos del perfil registrados.</Vacio>
            ) : (
              <ul className="divide-y divide-linea">
                {(otros.data ?? []).map((o) => (
                  <li key={o.id}>
                    <Link href={`/adjudicados/${o.id}`} className="group flex items-start justify-between gap-6 py-3">
                      <span className="min-w-0">
                        <span className="line-clamp-1 text-[13.5px] font-medium text-tinta group-hover:text-turquesa-800">{suavizar(o.objeto)}</span>
                        <span className="block text-[12px] text-tinta-3">{suavizar(o.entidad)} · {fecha(o.fecha_firma)}</span>
                      </span>
                      <span className="shrink-0 text-[14px] font-bold text-tinta">{pesosCorto(o.valor)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {d?.entidades && d.entidades.length > 0 && (
              <p className="mt-3 text-[12.5px] text-tinta-3">
                Le ha vendido a: {d.entidades.slice(0, 6).map((e: string) => suavizar(e)).join(" · ")}
                {d.entidades.length > 6 && ` y ${d.entidades.length - 6} más`}
              </p>
            )}
          </Seccion>
        )}
      </div>
    </>
  );
}
