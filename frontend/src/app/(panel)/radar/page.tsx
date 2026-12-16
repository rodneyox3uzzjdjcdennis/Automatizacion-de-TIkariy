import type { Metadata } from "next";
import { exigirSesion } from "@/lib/auth";
import { ultimasCorridas, type Corrida } from "@/lib/datos";
import { fechaHora, hace, horasDesde, instante, num } from "@/lib/formato";
import { Aviso, Chip, Cifra, Cifras, Encabezado, Seccion, Vacio } from "@/components/ui";

export const metadata: Metadata = { title: "Estado del radar" };

const EXTERNAS = [{ id: "ungm", nombre: "UNGM" }, { id: "oei", nombre: "OEI" }];
const SECOP = [{ id: "secop2", nombre: "SECOP II" }, { id: "secop1", nombre: "SECOP I" }];
const TIPO: Record<string, string> = { radar: "Lectura de SECOP y otras fuentes", adjudicados: "Adjudicados", colegios: "Compras de colegios", boletin: "Boletín" };

function resumen(c: Corrida) {
  const e = (c.estadisticas ?? {}) as Record<string, number | string | undefined>;
  if (c.estado === "error") return c.error?.slice(0, 140) ?? "Error";
  if (c.tipo === "radar")
    return `${num(Number(e.total_leidos ?? 0))} leídos (SECOP II ${num(Number(e.secop2_leidos ?? 0))} · SECOP I ${num(Number(e.secop1_leidos ?? 0))} · UNGM ${num(Number(e.ungm_leidos ?? 0))} · OEI ${num(Number(e.oei_leidos ?? 0))}) · ${num(Number(e.relevantes ?? 0))} relevantes`;
  if (c.tipo === "adjudicados") return `${num(Number(e.leidos ?? e.total_leidos ?? 0))} leídos · ${num(Number(e.relevantes ?? e.guardados ?? 0))} relevantes`;
  if (c.tipo === "colegios") return `${num(Number(e.leidos ?? 0))} leídas · ${num(Number(e.del_tema ?? 0))} del tema · ${num(Number(e.colegios ?? 0))} colegios`;
  if (c.tipo === "boletin") return `${num(Number(e.presentables ?? 0))} presentables nuevos · ${num(Number(e.cierran_pronto ?? 0))} cierran pronto · ${num(Number(e.adjudicados ?? 0))} adjudicados`;
  return "";
}

export default async function EstadoRadar() {
  const { supabase } = await exigirSesion();
  const corridas = await ultimasCorridas(supabase, 60);

  const ultimo = (tipo: string) => corridas.find((c) => c.tipo === tipo && c.estado === "ok");
  const radar = ultimo("radar");
  const adj = ultimo("adjudicados");
  const bol = ultimo("boletin");
  const e = (radar?.estadisticas ?? {}) as Record<string, string | number | undefined>;
  const horas = horasDesde(radar?.terminada ?? radar?.iniciada);
  const atraso = Number(e.secop2_atraso_horas ?? 0);
  const errores = corridas.filter((c) => c.estado === "error" && (horasDesde(c.iniciada) ?? 999) < 48);

  return (
    <>
      <Encabezado
        titulo="Estado del radar"
        descripcion="Cuándo leyó el bot por última vez cada fuente y si algo falló. El radar lee SECOP, UNGM y OEI cada 3 horas, los adjudicados a las 5:00 y el boletín sale a las 7:30."
      />

      {horas != null && horas > 6 && <Aviso tono="rojo">El radar no ha leído SECOP en {Math.floor(horas)} horas. Revisa GitHub Actions y cron-job.org.</Aviso>}
      {atraso > 0 && (
        <Aviso>
          <strong>SECOP II no publica datos nuevos desde {fechaHora(String(e.secop2_hasta))}</strong> ({Math.round(atraso / 24)} días). Es un problema de
          datos.gov.co. El radar sigue releyendo desde ese punto para recuperar lo atrasado apenas vuelva.
        </Aviso>
      )}
      {SECOP.filter((f) => e[`${f.id}_error`]).map((f) => (
        <Aviso key={f.id}>
          <strong>No se pudo leer {f.nombre} en la última corrida.</strong> datos.gov.co no respondió; la próxima corrida vuelve a leer lo que faltó. Detalle:{" "}
          {String(e[`${f.id}_error`]).slice(0, 120)}
        </Aviso>
      ))}
      {EXTERNAS.filter((f) => e[`${f.id}_error`]).map((f) => (
        <Aviso key={f.id}>
          <strong>No se pudo leer {f.nombre} en la última corrida.</strong> SECOP y las demás fuentes sí se leyeron. Detalle: {String(e[`${f.id}_error`]).slice(0, 120)}
        </Aviso>
      ))}
      {errores.length > 0 && <Aviso tono="rojo">{errores.length} ejecuciones fallaron en las últimas 48 horas (ver la tabla).</Aviso>}

      <Cifras>
        <Cifra valor={hace(radar?.terminada ?? radar?.iniciada)} etiqueta="Última lectura de SECOP" tono={horas != null && horas > 6 ? "naranja" : "turquesa"} />
        <Cifra valor={e.secop2_hasta ? fechaHora(String(e.secop2_hasta)) : "—"} etiqueta="Último dato de SECOP II" tono={atraso ? "naranja" : "tinta"} detalle={atraso ? `${atraso} h de atraso` : "Al día"} />
        <Cifra
          valor={EXTERNAS.map((f) => (e[`${f.id}_error`] ? `${f.nombre} falló` : `${f.nombre} ${num(Number(e[`${f.id}_leidos`] ?? 0))}`)).join(" · ")}
          etiqueta="Avisos leídos fuera de SECOP"
          tono={EXTERNAS.some((f) => e[`${f.id}_error`]) ? "naranja" : "tinta"}
        />
        <Cifra valor={hace(adj?.terminada ?? adj?.iniciada)} etiqueta="Última lectura de adjudicados" />
        <Cifra valor={hace(bol?.iniciada)} etiqueta="Último boletín" />
        <Cifra valor={num(errores.length)} etiqueta="Fallas en 48 h" tono={errores.length ? "naranja" : "verde"} />
      </Cifras>

      <div className="mt-10">
        <Seccion titulo="Últimas ejecuciones">
          {corridas.length === 0 ? (
            <Vacio>No hay ejecuciones registradas.</Vacio>
          ) : (
            <table className="w-full text-left text-[13px]">
              <thead>
                <tr className="border-b border-linea text-[11px] font-semibold tracking-wider text-tinta-3 uppercase">
                  <th className="py-2 pr-4 font-semibold">Cuándo</th>
                  <th className="py-2 pr-4 font-semibold">Qué</th>
                  <th className="py-2 pr-4 font-semibold">Resultado</th>
                  <th className="py-2 font-semibold">Detalle</th>
                </tr>
              </thead>
              <tbody>
                {corridas.map((c) => (
                  <tr key={c.id} className="border-b border-linea align-top">
                    <td className="py-2.5 pr-4 whitespace-nowrap text-tinta">{instante(c.iniciada)}</td>
                    <td className="py-2.5 pr-4 text-tinta">{TIPO[c.tipo] ?? c.tipo}</td>
                    <td className="py-2.5 pr-4">
                      {c.estado === "ok" ? <Chip tono="verde">Bien</Chip> : c.estado === "error" ? <Chip tono="rojo">Falló</Chip> : <Chip tono="mostaza">Corriendo</Chip>}
                    </td>
                    <td className="py-2.5 text-tinta-2">{resumen(c)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Seccion>
      </div>
    </>
  );
}
