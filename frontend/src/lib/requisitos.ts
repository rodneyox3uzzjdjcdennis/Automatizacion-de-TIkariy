// Documentos que normalmente se piden para presentarse, según la modalidad (Ley 80 de 1993,
// Ley 1150 de 2007 y Decreto 1082 de 2015). Es una guía: cada entidad agrega o quita requisitos
// en su pliego o invitación, y eso es lo que manda. SECOP no deja descargar los pliegos
// automáticamente, así que no se pueden leer los requisitos exactos de cada proceso.

export type Requisito = { texto: string; detalle?: string };

const BASICOS: Requisito[] = [
  { texto: "Carta de presentación de la oferta", detalle: "En el formato del proceso, firmada por el representante legal." },
  { texto: "Certificado de existencia y representación legal", detalle: "Cámara de Comercio, normalmente con menos de 30 días de expedido." },
  { texto: "RUT actualizado" },
  { texto: "Cédula del representante legal" },
  { texto: "Certificado de pago de seguridad social y parafiscales", detalle: "Últimos 6 meses, firmado por el revisor fiscal o el representante legal." },
  { texto: "Propuesta económica", detalle: "En el formato del proceso, con IVA discriminado si aplica." },
  { texto: "Fichas técnicas de los productos ofrecidos", detalle: "Cuando se compran bienes: marca, referencia y especificaciones." },
];

const ANTECEDENTES: Requisito = {
  texto: "Antecedentes fiscales, disciplinarios, judiciales y de medidas correctivas",
  detalle: "Del representante legal y de la empresa. Muchas entidades los consultan por su cuenta.",
};

const RUP: Requisito = {
  texto: "RUP vigente y en firme",
  detalle: "Registro Único de Proponentes: ahí se verifican experiencia (por códigos UNSPSC) y capacidad financiera y organizacional.",
};
const POLIZA: Requisito = {
  texto: "Garantía de seriedad de la oferta",
  detalle: "Póliza, normalmente por el 10 % del presupuesto oficial.",
};
const EXPERIENCIA: Requisito = {
  texto: "Experiencia en contratos similares",
  detalle: "Certificaciones o copias de contratos con objeto parecido, si la invitación la pide.",
};

export function requisitosHabituales(modalidad: string | null | undefined, fuente?: string | null): { nota: string; lista: Requisito[] } {
  const m = (modalidad ?? "").toLowerCase();

  if (fuente && fuente !== "secop1" && fuente !== "secop2") {
    return {
      nota: "Es de un organismo internacional: no aplica la Ley 80 ni el RUP. Cada organismo tiene sus reglas y sus formatos.",
      lista: [
        { texto: "Registro como proveedor en el portal del organismo", detalle: "UNGM para las agencias de la ONU; algunas piden además su propio portal (OIM, PNUD)." },
        { texto: "Cotización u oferta en el formato de la invitación", detalle: "Atención a la moneda, la validez y la hora de cierre (a veces viene en hora de Ginebra o Nueva York)." },
        { texto: "Certificado de existencia y representación legal" },
        { texto: "RUT actualizado" },
        { texto: "Fichas técnicas de los productos ofrecidos" },
        EXPERIENCIA,
      ],
    };
  }

  if (m.includes("mínima") || m.includes("minima")) {
    return {
      nota: "En mínima cuantía no se suele exigir RUP y gana la oferta más barata que cumpla.",
      lista: [...BASICOS, EXPERIENCIA, ANTECEDENTES],
    };
  }
  if (m.includes("selección abreviada") || m.includes("seleccion abreviada") || m.includes("subasta")) {
    return {
      nota: "En selección abreviada (incluida la subasta inversa) se exige RUP y casi siempre póliza de seriedad.",
      lista: [...BASICOS, RUP, POLIZA, EXPERIENCIA, ANTECEDENTES],
    };
  }
  if (m.includes("licitación") || m.includes("licitacion") || m.includes("concurso")) {
    return {
      nota: "En licitación pública se exige RUP, póliza de seriedad y suele haber audiencia de riesgos y de adjudicación.",
      lista: [...BASICOS, RUP, POLIZA, EXPERIENCIA, ANTECEDENTES],
    };
  }
  if (m.includes("directa") || m.includes("régimen especial") || m.includes("regimen especial") || m.includes("especial")) {
    return {
      nota: "En régimen especial y contratación directa los requisitos dependen del manual de contratación de la entidad.",
      lista: [...BASICOS, EXPERIENCIA, ANTECEDENTES],
    };
  }
  return { nota: "Modalidad sin requisitos típicos definidos: revisa la invitación.", lista: [...BASICOS, ANTECEDENTES] };
}

// Tipos de documento que publica SECOP II (los clasifica el bot por nombre: backend/radar/documentos.py).
export const ORDEN_DOCUMENTOS = [
  "pliego_invitacion", "estudio_previo", "anexos_formatos", "adenda", "analisis_sector", "riesgos",
  "presupuestal", "acto_apertura", "evaluacion", "cotizacion", "otro",
];
export const NOMBRE_DOCUMENTO: Record<string, string> = {
  pliego_invitacion: "Pliego o invitación",
  estudio_previo: "Estudio previo y ficha técnica",
  anexos_formatos: "Anexos y formatos a diligenciar",
  adenda: "Adendas",
  analisis_sector: "Análisis del sector",
  riesgos: "Matriz de riesgos",
  presupuestal: "Soporte presupuestal (CDP)",
  acto_apertura: "Actos de apertura y avisos",
  evaluacion: "Evaluación, actas y respuestas",
  cotizacion: "Cotizaciones",
  otro: "Otros documentos",
};
