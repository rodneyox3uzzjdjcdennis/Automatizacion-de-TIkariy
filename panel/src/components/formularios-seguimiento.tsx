"use client";

import { useActionState } from "react";
import { guardarContacto, guardarContactoColegio, guardarSeguimiento } from "@/app/(panel)/acciones";
import { ESTADO_INTERNO, ESTADO_PROVEEDOR } from "@/lib/formato";

const control =
  "w-full rounded-md border border-linea bg-white px-3 py-2 text-[14px] text-tinta outline-none focus:border-turquesa-500 focus:ring-2 focus:ring-turquesa-100";
const etiqueta = "mb-1 block text-[12px] font-semibold text-tinta-3";
const boton =
  "rounded-md bg-turquesa-700 px-4 py-2 text-[14px] font-semibold text-white hover:bg-turquesa-800 disabled:cursor-wait disabled:opacity-60";

function Resultado({ estado }: { estado?: { ok?: boolean; error?: string } }) {
  if (estado?.error) return <p role="alert" className="text-[13px] font-medium text-rojo-700">{estado.error}</p>;
  if (estado?.ok) return <p role="status" className="text-[13px] font-medium text-verde-700">Guardado.</p>;
  return null;
}

export function FormSeguimiento({ procesoId, inicial }: {
  procesoId: number;
  inicial: { estado_interno?: string | null; responsable?: string | null; notas?: string | null; valor_ofertado?: number | null };
}) {
  const [estado, accion, guardando] = useActionState(guardarSeguimiento, undefined);
  return (
    <form action={accion} className="grid gap-4 md:grid-cols-3">
      <input type="hidden" name="proceso_id" value={procesoId} />
      <label>
        <span className={etiqueta}>Estado</span>
        <select name="estado_interno" defaultValue={inicial.estado_interno ?? "nuevo"} className={control}>
          {Object.entries(ESTADO_INTERNO).map(([v, t]) => (
            <option key={v} value={v}>{t}</option>
          ))}
        </select>
      </label>
      <label>
        <span className={etiqueta}>Responsable</span>
        <input name="responsable" defaultValue={inicial.responsable ?? ""} maxLength={120} placeholder="Quién lo lleva" className={control} />
      </label>
      <label>
        <span className={etiqueta}>Valor ofertado (COP)</span>
        <input
          name="valor_ofertado"
          inputMode="numeric"
          defaultValue={inicial.valor_ofertado != null ? String(inicial.valor_ofertado) : ""}
          placeholder="Ej. 38500000"
          className={control}
        />
      </label>
      <label className="md:col-span-3">
        <span className={etiqueta}>Notas</span>
        <textarea name="notas" defaultValue={inicial.notas ?? ""} rows={3} maxLength={4000} placeholder="Qué falta, con quién se habló, decisiones…" className={control} />
      </label>
      <div className="flex items-center gap-4 md:col-span-3">
        <button type="submit" disabled={guardando} className={boton}>{guardando ? "Guardando…" : "Guardar seguimiento"}</button>
        <Resultado estado={estado} />
      </div>
    </form>
  );
}

export function FormContacto({ proveedorId, contratoId, inicial }: {
  proveedorId: number;
  contratoId?: number;
  inicial: { estado?: string | null; notas?: string | null };
}) {
  const [estado, accion, guardando] = useActionState(guardarContacto, undefined);
  return (
    <form action={accion} className="grid gap-4 md:grid-cols-[220px_1fr]">
      <input type="hidden" name="proveedor_id" value={proveedorId} />
      {contratoId && <input type="hidden" name="contrato_id" value={contratoId} />}
      <label>
        <span className={etiqueta}>Contacto con la empresa</span>
        <select name="estado" defaultValue={inicial.estado ?? "pendiente"} className={control}>
          {Object.entries(ESTADO_PROVEEDOR).map(([v, t]) => (
            <option key={v} value={v}>{t}</option>
          ))}
        </select>
      </label>
      <label>
        <span className={etiqueta}>Notas</span>
        <textarea name="notas" defaultValue={inicial.notas ?? ""} rows={2} maxLength={4000} placeholder="Qué se le ofreció, qué respondió…" className={control} />
      </label>
      <div className="flex items-center gap-4 md:col-span-2">
        <button type="submit" disabled={guardando} className={boton}>{guardando ? "Guardando…" : "Guardar contacto"}</button>
        <Resultado estado={estado} />
      </div>
    </form>
  );
}

export function FormContactoColegio({ nit, inicial }: { nit: string; inicial: { estado?: string | null; notas?: string | null } }) {
  const [estado, accion, guardando] = useActionState(guardarContactoColegio, undefined);
  return (
    <form action={accion} className="grid gap-4 md:grid-cols-[220px_1fr]">
      <input type="hidden" name="nit_entidad" value={nit} />
      <label>
        <span className={etiqueta}>Contacto con el colegio</span>
        <select name="estado" defaultValue={inicial.estado ?? "pendiente"} className={control}>
          {Object.entries(ESTADO_PROVEEDOR).map(([v, t]) => (
            <option key={v} value={v}>{t}</option>
          ))}
        </select>
      </label>
      <label>
        <span className={etiqueta}>Notas</span>
        <textarea name="notas" defaultValue={inicial.notas ?? ""} rows={2} maxLength={4000} placeholder="Con quién se habló (rector, pagador), qué se le cotizó…" className={control} />
      </label>
      <div className="flex items-center gap-4 md:col-span-2">
        <button type="submit" disabled={guardando} className={boton}>{guardando ? "Guardando…" : "Guardar contacto"}</button>
        <Resultado estado={estado} />
      </div>
    </form>
  );
}
