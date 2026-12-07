"use client";

import { useActionState, useState, useTransition } from "react";
import {
  confirmarRegistro2FA,
  iniciarRegistro2FA,
  ingresar,
  verificarCodigo,
  type EstadoRegistro,
} from "./acciones";

const campo =
  "w-full rounded-lg border border-linea bg-white px-3.5 py-2.5 text-[15px] text-tinta outline-none transition placeholder:text-tinta-3 focus:border-turquesa-500 focus:ring-2 focus:ring-turquesa-100";
const etiqueta = "mb-1.5 block text-[13px] font-semibold text-tinta-2";
const boton =
  "w-full rounded-lg bg-turquesa-700 px-4 py-2.5 text-[15px] font-semibold text-white transition hover:bg-turquesa-800 disabled:cursor-wait disabled:opacity-60";

function Error({ texto }: { texto?: string }) {
  if (!texto) return null;
  return (
    <p role="alert" className="rounded-lg bg-naranja-50 px-3.5 py-2.5 text-[13px] font-medium text-naranja-700">
      {texto}
    </p>
  );
}

export function FormIngreso() {
  const [estado, accion, enviando] = useActionState(ingresar, undefined);
  return (
    <form action={accion} className="space-y-4" noValidate>
      <div>
        <label htmlFor="correo" className={etiqueta}>Correo</label>
        <input id="correo" name="correo" type="email" autoComplete="username" required className={campo} />
      </div>
      <div>
        <label htmlFor="clave" className={etiqueta}>Contraseña</label>
        <input id="clave" name="clave" type="password" autoComplete="current-password" required className={campo} />
      </div>
      <Error texto={estado?.error} />
      <button type="submit" disabled={enviando} className={boton}>
        {enviando ? "Entrando…" : "Entrar"}
      </button>
    </form>
  );
}

function CampoCodigo() {
  return (
    <div>
      <label htmlFor="codigo" className={etiqueta}>Código de 6 dígitos</label>
      <input
        id="codigo"
        name="codigo"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="\d{6}"
        maxLength={6}
        required
        autoFocus
        className={`${campo} text-center text-xl font-semibold tracking-[0.4em]`}
      />
    </div>
  );
}

export function FormCodigo() {
  const [estado, accion, enviando] = useActionState(verificarCodigo, undefined);
  return (
    <form action={accion} className="space-y-4">
      <CampoCodigo />
      <Error texto={estado?.error} />
      <button type="submit" disabled={enviando} className={boton}>
        {enviando ? "Verificando…" : "Verificar"}
      </button>
    </form>
  );
}

export function Registro2FA() {
  const [registro, setRegistro] = useState<EstadoRegistro>();
  const [iniciando, iniciar] = useTransition();
  const [estado, accion, enviando] = useActionState(confirmarRegistro2FA, undefined);

  if (!registro?.factorId) {
    return (
      <div className="space-y-4">
        <p className="text-[14px] leading-relaxed text-tinta-2">
          Para entrar al panel se necesita un segundo factor. Ten a mano Google Authenticator, Microsoft
          Authenticator o 1Password para escanear un código QR.
        </p>
        <Error texto={registro?.error} />
        <button
          type="button"
          disabled={iniciando}
          className={boton}
          onClick={() => iniciar(async () => setRegistro(await iniciarRegistro2FA()))}
        >
          {iniciando ? "Preparando…" : "Configurar verificación en dos pasos"}
        </button>
      </div>
    );
  }

  return (
    <form action={accion} className="space-y-5">
      <ol className="list-decimal space-y-1 pl-5 text-[14px] leading-relaxed text-tinta-2">
        <li>Escanea el código con tu app de autenticación.</li>
        <li>Escribe el código de 6 dígitos que te muestra.</li>
      </ol>
      <div className="flex justify-center rounded-lg border border-linea bg-white p-4">
        {/* El QR llega como data:image/svg+xml desde Supabase; next/image no aplica. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={registro.qr} alt="Código QR para la app de autenticación" width={180} height={180} />
      </div>
      <details className="text-[13px] text-tinta-2">
        <summary className="cursor-pointer font-medium">¿No puedes escanear? Usa la clave</summary>
        <code className="mt-2 block break-all rounded bg-crema px-2 py-1.5 font-mono text-[12px] text-tinta">
          {registro.secreto}
        </code>
      </details>
      <input type="hidden" name="factorId" value={registro.factorId} />
      <CampoCodigo />
      <Error texto={estado?.error} />
      <button type="submit" disabled={enviando} className={boton}>
        {enviando ? "Verificando…" : "Activar y entrar"}
      </button>
    </form>
  );
}
