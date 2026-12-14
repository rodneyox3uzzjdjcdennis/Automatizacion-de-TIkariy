import type { Metadata } from "next";
import { exigirSesion } from "@/lib/auth";
import { TIPOS_DOCUMENTO, documentosEmpresa, hoyColombia, vigencia, type DocumentoEmpresa, type Vigencia } from "@/lib/empresa";
import { fecha, instante } from "@/lib/formato";
import { Aviso, Chip, Cifra, Cifras, Encabezado, Seccion } from "@/components/ui";
import { BotonQuitar, FormEmpresa, FormSubirDocumento, type DatosEmpresa } from "@/components/formularios-empresa";

export const metadata: Metadata = { title: "Empresa" };

function ChipVigencia({ v }: { v: Vigencia }) {
  switch (v.estado) {
    case "no_vence":
      return <Chip tono="turquesa">No vence</Chip>;
    case "vigente":
      return <Chip tono="verde">Al día · quedan {v.restantes} días</Chip>;
    case "por_vencer":
      return <Chip tono="mostaza">{v.restantes === 0 ? "Vence hoy" : `Vence en ${v.restantes} ${v.restantes === 1 ? "día" : "días"}`}</Chip>;
    case "vencido":
      return <Chip tono="rojo">Vencido · tiene {v.edad} días</Chip>;
  }
}

function peso(b: number | null) {
  if (!b) return "";
  return b >= 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1).replace(".", ",")} MB` : `${Math.round(b / 1024)} KB`;
}

function Archivo({ d, principal }: { d: DocumentoEmpresa; principal: boolean }) {
  return (
    <div className={`flex flex-wrap items-center gap-x-4 gap-y-1 ${principal ? "" : "text-tinta-3"}`}>
      <span className={`text-[13px] ${principal ? "text-tinta" : ""}`}>
        Expedido el {fecha(d.fecha_expedicion)}
        {d.descripcion && <> · {d.descripcion}</>}
      </span>
      <span className="text-[12px] text-tinta-3">{peso(d.tamano_bytes)} · subido {instante(d.subido)}</span>
      {/* Navegación normal (no fetch): el servidor responde con una URL firmada de 60 s. */}
      <a href={`/empresa/documento/${d.id}`} target="_blank" rel="noopener noreferrer" className="text-[13px] font-semibold text-turquesa-700 hover:text-turquesa-900">
        Ver <span aria-hidden>↗</span>
      </a>
      <BotonQuitar id={d.id} />
    </div>
  );
}

export default async function Empresa() {
  const { supabase } = await exigirSesion();
  const [emp, docs] = await Promise.all([
    supabase.from("empresa").select("*").eq("id", 1).maybeSingle(),
    documentosEmpresa(supabase),
  ]);
  const datos = (emp.data ?? {}) as DatosEmpresa;

  const porTipo = new Map<string, DocumentoEmpresa[]>();
  for (const d of docs) porTipo.set(d.tipo, [...(porTipo.get(d.tipo) ?? []), d]);

  // Básicos siempre; los demás tipos solo si hay algo subido.
  const filas = Object.entries(TIPOS_DOCUMENTO).filter(([tipo, t]) => t.basico || porTipo.has(tipo));
  const basicos = filas.filter(([, t]) => t.basico);
  const estadoDe = (tipo: string) => {
    const ultimo = porTipo.get(tipo)?.[0];
    return ultimo ? vigencia(tipo, ultimo.fecha_expedicion) : null;
  };
  const faltan = basicos.filter(([tipo]) => !porTipo.has(tipo));
  const vencidos = basicos.filter(([tipo]) => estadoDe(tipo)?.estado === "vencido");
  const porVencer = basicos.filter(([tipo]) => estadoDe(tipo)?.estado === "por_vencer");
  const alDia = basicos.length - faltan.length - vencidos.length;
  const pctAlDia = basicos.length ? Math.round((alDia / basicos.length) * 100) : 0;

  const hoy = hoyColombia();
  const tiposSubida = Object.entries(TIPOS_DOCUMENTO)
    .filter(([tipo]) => tipo !== "rup" || datos.tiene_rup === true)
    .map(([valor, t]) => ({ valor, texto: t.nombre }));

  return (
    <>
      <Encabezado
        titulo="Empresa"
        descripcion="Los datos fijos de Tikariy y los documentos que se adjuntan a cada propuesta. El panel avisa cuando un documento pasa la vigencia que piden los pliegos."
      />

      {vencidos.length > 0 && (
        <Aviso tono="rojo">
          <strong>Vencido para la mayoría de procesos:</strong> {vencidos.map(([, t]) => t.nombre).join(", ")}. Hay que sacarlo de nuevo antes de la
          próxima presentación y subirlo aquí.
        </Aviso>
      )}
      {datos.tiene_rup !== true && (
        <Aviso tono="turquesa">
          <strong>Tikariy no tiene RUP.</strong> Puede presentarse a mínima cuantía, contratación directa y entidades de régimen especial (hospitales,
          universidades, empresas de servicios públicos), donde normalmente no se exige. En selección abreviada y licitación pública sí es obligatorio.
        </Aviso>
      )}

      <Cifras>
        <Cifra valor={`${pctAlDia} %`} etiqueta="Documentos al día" detalle={`De los ${basicos.length} que casi siempre piden`} tono={pctAlDia === 100 ? "verde" : "turquesa"} />
        <Cifra valor={String(vencidos.length)} etiqueta="Vencidos" detalle={vencidos.length ? "Sacarlos de nuevo" : "Ninguno"} tono={vencidos.length ? "naranja" : "verde"} />
        <Cifra valor={String(porVencer.length)} etiqueta="Vencen esta semana" />
        <Cifra valor={String(faltan.length)} etiqueta="Faltan por subir" detalle={faltan.length ? faltan.map(([, t]) => t.nombre).slice(0, 2).join(", ") + (faltan.length > 2 ? "…" : "") : undefined} />
      </Cifras>

      <div className="mt-10">
        <Seccion titulo="Documentos">
          <ul className="divide-y divide-linea">
            {filas.map(([tipo, t]) => {
              const lista = porTipo.get(tipo) ?? [];
              const [ultimo, ...anteriores] = lista;
              return (
                <li key={tipo} className="grid gap-3 py-4 md:grid-cols-[280px_1fr]">
                  <div>
                    <p className="text-[14px] font-semibold text-tinta">{t.nombre}</p>
                    {t.nota && <p className="mt-0.5 text-[12px] text-tinta-3">{t.nota}</p>}
                  </div>
                  <div className="space-y-2">
                    {ultimo ? (
                      <>
                        <ChipVigencia v={vigencia(tipo, ultimo.fecha_expedicion)} />
                        <Archivo d={ultimo} principal />
                        {anteriores.map((d) => (
                          <Archivo key={d.id} d={d} principal={tipo === "experiencia" || tipo === "otro"} />
                        ))}
                      </>
                    ) : (
                      <Chip tono="gris">Falta subirlo</Chip>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </Seccion>
      </div>

      <div className="mt-10">
        <Seccion titulo="Subir documento">
          <p className="mb-4 text-[13px] text-tinta-2">
            Pon la fecha que aparece en el documento: de ella sale la vigencia. Al subir uno nuevo, el anterior queda en el historial y se puede quitar.
          </p>
          <FormSubirDocumento tipos={tiposSubida} hoy={hoy} />
        </Seccion>
      </div>

      <div className="mt-10">
        <Seccion titulo="Datos de la empresa">
          <p className="mb-4 text-[13px] text-tinta-2">Llenan las cartas, declaraciones y propuestas que generará el panel. Tienen que coincidir con la Cámara de Comercio y el RUT.</p>
          <FormEmpresa datos={datos} />
        </Seccion>
      </div>
    </>
  );
}
