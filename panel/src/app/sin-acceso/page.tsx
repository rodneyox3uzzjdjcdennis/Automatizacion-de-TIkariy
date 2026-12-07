import type { Metadata } from "next";
import { salir } from "@/app/ingresar/acciones";

export const metadata: Metadata = { title: "Sin acceso" };

// Cuenta válida (con 2FA) que no está en la tabla equipo.
export default function SinAcceso() {
  return (
    <main className="flex min-h-screen items-center justify-center px-6">
      <div className="max-w-sm text-center">
        <h1 className="text-xl font-bold text-tinta">Esta cuenta no tiene acceso al panel</h1>
        <p className="mt-2 text-[14px] text-tinta-2">Si crees que es un error, pide que te agreguen al equipo.</p>
        <form action={salir} className="mt-6">
          <button type="submit" className="rounded-lg bg-turquesa-700 px-4 py-2 text-[14px] font-semibold text-white hover:bg-turquesa-800">
            Cerrar sesión
          </button>
        </form>
      </div>
    </main>
  );
}
