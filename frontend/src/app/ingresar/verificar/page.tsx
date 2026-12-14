import type { Metadata } from "next";
import { exigirUsuario } from "@/lib/auth";
import { salir } from "../acciones";
import { FormCodigo, Registro2FA } from "../formularios";

export const metadata: Metadata = { title: "Verificación en dos pasos" };

export default async function PaginaVerificar() {
  const { supabase, user } = await exigirUsuario();
  const { data } = await supabase.auth.mfa.listFactors();
  const tieneFactor = (data?.totp?.length ?? 0) > 0;

  return (
    <>
      <h1 className="text-2xl font-bold text-tinta">Verificación en dos pasos</h1>
      <p className="mt-1.5 mb-8 text-[14px] text-tinta-2">
        {tieneFactor ? "Abre tu app de autenticación y escribe el código." : "Primer ingreso de"}{" "}
        {!tieneFactor && <span className="font-semibold text-tinta">{user.email}</span>}
      </p>
      {tieneFactor ? <FormCodigo /> : <Registro2FA />}
      <form action={salir} className="mt-6 text-center">
        <button type="submit" className="text-[13px] font-medium text-tinta-2 underline-offset-4 hover:underline">
          Usar otra cuenta
        </button>
      </form>
    </>
  );
}
