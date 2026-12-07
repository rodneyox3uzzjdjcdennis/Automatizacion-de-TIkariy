import type { Metadata } from "next";
import { exigirSesion } from "@/lib/auth";

export const metadata: Metadata = { title: "Inicio" };

const formato = new Intl.NumberFormat("es-CO");

// Página provisional: confirma de punta a punta que sesión, 2FA y RLS dejan leer los datos.
// Las pantallas reales llegan con las funcionalidades.
export default async function Inicio() {
  const { supabase } = await exigirSesion();

  const [presentables, adjudicados, productos] = await Promise.all([
    supabase.from("v_presentables").select("*", { count: "exact", head: true }),
    supabase.from("contratos").select("*", { count: "exact", head: true }),
    supabase.from("productos").select("*", { count: "exact", head: true }),
  ]);

  const filas = [
    { nombre: "Procesos presentables", r: presentables },
    { nombre: "Contratos adjudicados", r: adjudicados },
    { nombre: "Fichas del catálogo", r: productos },
  ];

  return (
    <>
      <h1 className="text-2xl font-bold text-tinta">Inicio</h1>
      <p className="mt-1 text-[14px] text-tinta-2">Entorno listo. Las pantallas del panel se agregan sobre esta base.</p>

      <table className="mt-8 w-full max-w-lg text-[14px]">
        <thead>
          <tr className="border-b border-linea text-left text-[12px] font-semibold uppercase tracking-wider text-tinta-3">
            <th className="py-2 font-semibold">Datos</th>
            <th className="py-2 text-right font-semibold">Registros</th>
          </tr>
        </thead>
        <tbody>
          {filas.map(({ nombre, r }) => (
            <tr key={nombre} className="border-b border-linea">
              <td className="py-2.5">{nombre}</td>
              <td className="py-2.5 text-right font-semibold">
                {r.error ? <span className="text-rojo-700">sin acceso</span> : formato.format(r.count ?? 0)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
