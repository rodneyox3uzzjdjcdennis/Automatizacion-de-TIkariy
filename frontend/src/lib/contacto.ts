// Ayudas para contactar a los ganadores: correo prellenado, teléfono y WhatsApp.

const CORREO = /^[^\s@<>()"',;:]+@[^\s@<>()"',;:]+\.[a-z]{2,}$/i;

export function correoValido(c: string | null | undefined) {
  const t = (c ?? "").trim();
  return CORREO.test(t) ? t : null;
}

/** Teléfono para mostrar y copiar: tal cual viene, sin espacios repetidos. */
export function telefonoLimpio(t: string | null | undefined) {
  const s = (t ?? "").replace(/\s+/g, " ").trim();
  return /\d{7,}/.test(s.replace(/\D/g, "")) ? s : null;
}

/** Celular colombiano (10 dígitos que empiezan por 3) → enlace de WhatsApp. */
export function whatsapp(t: string | null | undefined) {
  const d = (t ?? "").replace(/\D/g, "");
  const cel = d.length === 12 && d.startsWith("573") ? d.slice(2) : d.length === 10 && d.startsWith("3") ? d : null;
  return cel ? `https://wa.me/57${cel}` : null;
}

export function mailto(correo: string, asunto: string, cuerpo: string) {
  return `mailto:${encodeURIComponent(correo).replace(/%40/g, "@")}?subject=${encodeURIComponent(asunto)}&body=${encodeURIComponent(cuerpo)}`;
}

export function correoParaGanador(o: {
  proveedor: string;
  objeto: string;
  entidad: string;
  ciudad?: string | null;
  categorias: string[];
}) {
  const objeto = o.objeto.length > 140 ? `${o.objeto.slice(0, 137)}…` : o.objeto;
  const lineas = o.categorias.length ? o.categorias.slice(0, 4).join(", ").toLowerCase() : "material didáctico y dotación institucional";
  const asunto = `Tikariy · Proveedor para su contrato con ${o.entidad}`;
  const cuerpo = [
    `Buenos días, equipo de ${o.proveedor}:`,
    "",
    `Vimos que les adjudicaron el contrato "${objeto}" con ${o.entidad}. ¡Felicitaciones!`,
    "",
    `En Tikariy somos proveedores de ${lineas} y podemos cotizarles lo que necesiten para cumplir este contrato${o.ciudad ? `, con entrega en ${o.ciudad}` : ""}.`,
    "",
    "¿Les podemos enviar una cotización?",
    "",
    "Saludos,",
  ].join("\n");
  return { asunto, cuerpo };
}
