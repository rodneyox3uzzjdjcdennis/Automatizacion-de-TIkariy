/* eslint-disable @next/next/no-img-element */
import { exigirSesion } from "@/lib/auth";
import { salir } from "@/app/ingresar/acciones";
import { Navegacion } from "@/components/navegacion";

// Todo lo que cuelga de (panel) exige clave + 2FA + pertenecer al equipo.
export default async function LayoutPanel({ children }: LayoutProps<"/">) {
  const { nombre } = await exigirSesion();

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-56 shrink-0 flex-col border-r border-linea bg-white px-4 py-6">
        <div className="flex items-center gap-2.5 px-2">
          <img src="/marca/tk.png" alt="" width={28} height={28} />
          <span className="text-[15px] font-bold text-tinta">Panel Tikariy</span>
        </div>
        <Navegacion />
        <div className="border-t border-linea px-2 pt-4">
          <p className="truncate text-[13px] font-semibold text-tinta">{nombre}</p>
          <form action={salir}>
            <button type="submit" className="mt-1 text-[13px] font-medium text-tinta-2 hover:text-tinta">
              Cerrar sesión
            </button>
          </form>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-10 py-8">
        <div className="mx-auto max-w-6xl">{children}</div>
      </main>
    </div>
  );
}
