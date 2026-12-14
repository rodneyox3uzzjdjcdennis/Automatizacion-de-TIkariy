// Formatos y etiquetas compartidos (servidor y cliente).

const ZONA = "America/Bogota";
const pesosLargo = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const numero = new Intl.NumberFormat("es-CO");
const decimal = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });

/** $40.000.000 */
export function pesos(v: number | null | undefined) {
  return v == null ? "—" : pesosLargo.format(v);
}

/** $40 M · $1.226 M · $850 mil */
export function pesosCorto(v: number | null | undefined) {
  if (v == null) return "—";
  if (Math.abs(v) >= 1e9) return `$${decimal.format(v / 1e9)} mil M`;
  if (Math.abs(v) >= 1e6) return `$${decimal.format(v / 1e6)} M`;
  if (Math.abs(v) >= 1e3) return `$${numero.format(Math.round(v / 1e3))} mil`;
  return `$${numero.format(v)}`;
}

export function num(v: number | null | undefined) {
  return v == null ? "—" : numero.format(v);
}

export function porcentaje(v: number | null | undefined) {
  return v == null ? "—" : `${Math.round(v * 100)} %`;
}

// Las fechas de SECOP llegan sin zona y están en hora de Colombia ("2026-12-09T17:00:00").
// Se leen como si fueran UTC y se comparan contra "ahora en Colombia" leído igual: así la cuenta
// de días no depende de la zona del servidor.
function msLocal(v: string) {
  return Date.parse(v.length <= 10 ? `${v}T00:00:00Z` : `${v.replace(/Z$/, "")}Z`);
}
function ahoraColombiaMs() {
  return Date.now() - 5 * 3600 * 1000; // Colombia: UTC-5 sin horario de verano
}

const fmtFecha = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const fmtFechaHora = new Intl.DateTimeFormat("es-CO", {
  day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: "UTC",
});
const fmtInstante = new Intl.DateTimeFormat("es-CO", {
  day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: ZONA,
});

/** Fecha de SECOP (hora Colombia sin zona): "9 dic 2026" */
export function fecha(v: string | null | undefined) {
  return v ? fmtFecha.format(msLocal(v)) : "—";
}
/** Fecha y hora de SECOP: "9 dic, 5:00 p. m." */
export function fechaHora(v: string | null | undefined) {
  return v ? fmtFechaHora.format(msLocal(v)) : "—";
}
/** Instante con zona (timestamptz de la base): "7 dic, 2:30 p. m." en hora Colombia */
export function instante(v: string | null | undefined) {
  return v ? fmtInstante.format(new Date(v)) : "—";
}

/** Días que faltan para una fecha de SECOP (negativo si ya pasó). */
export function diasHasta(v: string | null | undefined) {
  if (!v) return null;
  return (msLocal(v) - ahoraColombiaMs()) / 86_400_000;
}

/** "Cierra hoy", "Cierra mañana", "Cierra en 5 días", "Cerró" */
export function textoCierre(v: string | null | undefined) {
  const d = diasHasta(v);
  if (d == null) return "Sin fecha de cierre";
  if (d < 0) return "Cerró";
  const horas = d * 24;
  if (horas < 24) return horas < 1 ? "Cierra en menos de 1 hora" : `Cierra en ${Math.floor(horas)} h`;
  const dias = Math.floor(d);
  return dias === 1 ? "Cierra mañana" : `Cierra en ${dias} días`;
}

/** Horas desde un instante (timestamptz). */
export function horasDesde(v: string | null | undefined) {
  return v ? (Date.now() - new Date(v).getTime()) / 3_600_000 : null;
}

export function hace(v: string | null | undefined) {
  const h = horasDesde(v);
  if (h == null) return "—";
  if (h < 1) return "hace menos de 1 hora";
  if (h < 24) return `hace ${Math.floor(h)} h`;
  const d = Math.floor(h / 24);
  return d === 1 ? "hace 1 día" : `hace ${d} días`;
}

// Etiquetas ---------------------------------------------------------------

export const NIVEL: Record<string, string> = { alta: "Prioridad alta", media: "Prioridad media", baja: "Prioridad baja" };

export const VEREDICTO: Record<string, string> = {
  alto: "Lo tenemos",
  parcial: "Tenemos una parte",
  bajo: "Fuera de catálogo",
  sin_datos: "Sin datos",
};

export const FUENTE: Record<string, string> = { secop2: "SECOP II", secop1: "SECOP I", ungm: "UNGM (ONU)", oei: "OEI" };

/** Fuentes fuera de SECOP (ver backend/radar/externas.py): no aplica la Ley 80 ni publican precio. */
export function esExterna(fuente: string | null | undefined) {
  return !!fuente && fuente !== "secop1" && fuente !== "secop2";
}

export const ESTADO_INTERNO: Record<string, string> = {
  nuevo: "Sin revisar",
  en_revision: "En revisión",
  aprobado: "Vamos a presentarnos",
  presentado: "Presentado",
  ganado: "Ganado",
  perdido: "Perdido",
  descartado: "Descartado",
};

export const ESTADO_PROVEEDOR: Record<string, string> = {
  pendiente: "Sin contactar",
  contactado: "Contactado",
  respondio: "Respondió",
  cliente: "Cliente",
  descartado: "Descartado",
};

/** Texto en mayúsculas sostenidas de SECOP → "Alcaldía de Popayán". Respeta siglas cortas. */
export function suavizar(t: string | null | undefined) {
  if (!t) return "";
  const letras = t.replace(/[^A-Za-zÁÉÍÓÚÑáéíóúñ]/g, "");
  if (!letras || letras !== letras.toUpperCase()) return t.trim();
  const menores = new Set(["de", "del", "la", "las", "el", "los", "y", "e", "o", "u", "en", "a", "para", "por", "con", "al"]);
  return t
    .toLowerCase()
    .split(/(\s+)/)
    .map((p, i) => {
      if (/^\s+$/.test(p)) return p;
      if (i > 0 && menores.has(p)) return p;
      if (/^(s\.a\.?s?\.?|e\.s\.e\.?|i\.e\.?|ltda\.?|sas|sa|ese|ie|nit)$/i.test(p)) return p.toUpperCase();
      return p.charAt(0).toUpperCase() + p.slice(1);
    })
    .join("");
}

/** Primera letra en mayúscula y el resto como frase (para descripciones en mayúsculas). */
export function frase(t: string | null | undefined) {
  if (!t) return "";
  const s = t.replace(/\s+/g, " ").trim();
  const letras = s.replace(/[^A-Za-zÁÉÍÓÚÑáéíóúñ]/g, "");
  if (!letras || letras !== letras.toUpperCase()) return s;
  const bajo = s.toLowerCase();
  return bajo.charAt(0).toUpperCase() + bajo.slice(1);
}
