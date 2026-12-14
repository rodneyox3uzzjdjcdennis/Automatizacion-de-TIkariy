"use client";

import { useActionState, useEffect, useRef, useState } from "react";
import { guardarEmpresa, quitarDocumento, subirDocumento } from "@/app/(panel)/empresa/acciones";

const control =
  "w-full rounded-md border border-linea bg-white px-3 py-2 text-[14px] text-tinta outline-none focus:border-turquesa-500 focus:ring-2 focus:ring-turquesa-100";
const etiqueta = "mb-1 block text-[12px] font-semibold text-tinta-3";
const boton =
  "rounded-md bg-turquesa-700 px-4 py-2 text-[14px] font-semibold text-white hover:bg-turquesa-800 disabled:cursor-wait disabled:opacity-60";
const subtitulo = "md:col-span-3 mt-4 text-[13px] font-bold text-tinta first:mt-0";

function Resultado({ estado, ok = "Guardado." }: { estado?: { ok?: boolean; error?: string }; ok?: string }) {
  if (estado?.error) return <p role="alert" className="text-[13px] font-medium text-rojo-700">{estado.error}</p>;
  if (estado?.ok) return <p role="status" className="text-[13px] font-medium text-verde-700">{ok}</p>;
  return null;
}

export type DatosEmpresa = Partial<Record<string, string | boolean | null>>;

function Campo({ nombre, texto, datos, ...resto }: { nombre: string; texto: string; datos: DatosEmpresa } & React.InputHTMLAttributes<HTMLInputElement>) {
  const v = datos[nombre];
  return (
    <label>
      <span className={etiqueta}>{texto}</span>
      <input name={nombre} defaultValue={typeof v === "string" ? v : ""} className={control} {...resto} />
    </label>
  );
}

export function FormEmpresa({ datos }: { datos: DatosEmpresa }) {
  const [estado, accion, guardando] = useActionState(guardarEmpresa, undefined);
  const c = (nombre: string, texto: string, extra: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Campo nombre={nombre} texto={texto} datos={datos} {...extra} />
  );
  return (
    <form action={accion} className="grid gap-4 md:grid-cols-3">
      <p className={subtitulo}>Empresa</p>
      <div className="md:col-span-2">{c("razon_social", "Razón social", { maxLength: 200 })}</div>
      <div className="grid grid-cols-[1fr_70px] gap-3">
        {c("nit", "NIT", { inputMode: "numeric", maxLength: 15, placeholder: "Sin DV" })}
        {c("dv", "DV", { inputMode: "numeric", maxLength: 1 })}
      </div>
      {c("direccion", "Dirección", { maxLength: 200 })}
      {c("ciudad", "Ciudad", { maxLength: 100 })}
      {c("matricula_mercantil", "Matrícula mercantil", { maxLength: 40 })}
      {c("telefono", "Teléfono", { maxLength: 40 })}
      {c("telefono_2", "Teléfono 2", { maxLength: 40 })}
      {c("correo", "Correo", { type: "email", maxLength: 200 })}
      <label>
        <span className={etiqueta}>Tamaño</span>
        <select name="tamano" defaultValue={(datos.tamano as string) ?? ""} className={control}>
          <option value="">Sin definir</option>
          <option value="micro">Microempresa</option>
          <option value="pequena">Pequeña</option>
          <option value="mediana">Mediana</option>
          <option value="grande">Grande</option>
        </select>
      </label>
      <label className="flex items-center gap-2 self-end pb-2 text-[14px] text-tinta">
        <input type="checkbox" name="tiene_rup" defaultChecked={datos.tiene_rup === true} className="size-4 accent-turquesa-700" />
        Tiene RUP vigente
      </label>

      <p className={subtitulo}>Representante legal</p>
      {c("rep_nombre", "Nombre completo", { maxLength: 200 })}
      {c("rep_cedula", "Cédula", { inputMode: "numeric", maxLength: 15 })}
      {c("rep_cedula_expedicion", "Expedida en", { maxLength: 100, placeholder: "Bogotá D.C." })}
      {c("rep_cargo", "Cargo", { maxLength: 100, placeholder: "Gerente General" })}
      {c("suplente_nombre", "Suplente", { maxLength: 200 })}
      {c("suplente_cedula", "Cédula del suplente", { inputMode: "numeric", maxLength: 15 })}

      <p className={subtitulo}>Contador</p>
      {c("contador_nombre", "Nombre completo", { maxLength: 200 })}
      {c("contador_cedula", "Cédula", { inputMode: "numeric", maxLength: 15 })}
      {c("contador_tarjeta", "Tarjeta profesional", { maxLength: 40 })}

      <p className={subtitulo}>Cuenta bancaria</p>
      {c("banco", "Banco", { maxLength: 100 })}
      <label>
        <span className={etiqueta}>Tipo de cuenta</span>
        <select name="cuenta_tipo" defaultValue={(datos.cuenta_tipo as string) ?? ""} className={control}>
          <option value="">Sin definir</option>
          <option value="ahorros">Ahorros</option>
          <option value="corriente">Corriente</option>
        </select>
      </label>
      {c("cuenta_numero", "Número", { inputMode: "numeric", maxLength: 30 })}

      <div className="mt-2 flex items-center gap-4 md:col-span-3">
        <button type="submit" disabled={guardando} className={boton}>{guardando ? "Guardando…" : "Guardar datos"}</button>
        <Resultado estado={estado} />
      </div>
    </form>
  );
}

export function FormSubirDocumento({ tipos, hoy }: { tipos: { valor: string; texto: string }[]; hoy: string }) {
  const [estado, accion, subiendo] = useActionState(subirDocumento, undefined);
  const formulario = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (estado?.ok) formulario.current?.reset();
  }, [estado]);

  return (
    <form ref={formulario} action={accion} className="grid gap-4 md:grid-cols-[1fr_170px_1fr]">
      <label>
        <span className={etiqueta}>Documento</span>
        <select name="tipo" required defaultValue="" className={control}>
          <option value="" disabled>Elige cuál es</option>
          {tipos.map((t) => (
            <option key={t.valor} value={t.valor}>{t.texto}</option>
          ))}
        </select>
      </label>
      <label>
        <span className={etiqueta}>Fecha de expedición</span>
        <input type="date" name="fecha_expedicion" required max={hoy} className={control} />
      </label>
      <label>
        <span className={etiqueta}>Archivo (PDF, PNG o JPG, hasta 8 MB)</span>
        <input
          type="file"
          name="archivo"
          required
          accept="application/pdf,image/png,image/jpeg"
          className="w-full text-[13px] text-tinta-2 file:mr-3 file:rounded-md file:border-0 file:bg-turquesa-50 file:px-3 file:py-2 file:text-[13px] file:font-semibold file:text-turquesa-800"
        />
      </label>
      <label className="md:col-span-2">
        <span className={etiqueta}>Descripción (opcional)</span>
        <input name="descripcion" maxLength={200} placeholder="Ej. Contrato con la Alcaldía de Chía, 2025" className={control} />
      </label>
      <div className="flex items-end gap-4">
        <button type="submit" disabled={subiendo} className={boton}>{subiendo ? "Subiendo…" : "Subir documento"}</button>
        <Resultado estado={estado} ok="Subido." />
      </div>
    </form>
  );
}

/** Quitar en dos pasos, sin diálogos del navegador. */
export function BotonQuitar({ id }: { id: number }) {
  const [estado, accion, quitando] = useActionState(quitarDocumento, undefined);
  const [confirmar, setConfirmar] = useState(false);
  if (!confirmar)
    return (
      <button type="button" onClick={() => setConfirmar(true)} className="text-[13px] font-semibold text-tinta-3 hover:text-rojo-700">
        Quitar
      </button>
    );
  return (
    <form action={accion} className="flex items-center gap-3">
      <input type="hidden" name="id" value={id} />
      <button type="submit" disabled={quitando} className="text-[13px] font-semibold text-rojo-700 hover:underline disabled:opacity-60">
        {quitando ? "Quitando…" : "Sí, quitar"}
      </button>
      <button type="button" onClick={() => setConfirmar(false)} className="text-[13px] font-medium text-tinta-3">Cancelar</button>
      {estado?.error && <span role="alert" className="text-[12px] text-rojo-700">{estado.error}</span>}
    </form>
  );
}
