import Link from "next/link";

// Barra de filtros con un formulario GET: funciona sin JavaScript y la URL se puede compartir.

export type Opcion = { valor: string; texto: string };
export type Campo =
  | { tipo: "busqueda"; nombre: string; placeholder: string }
  | { tipo: "lista"; nombre: string; etiqueta: string; opciones: Opcion[] };

const control =
  "h-9 rounded-md border border-linea bg-white px-2.5 text-[13px] text-tinta outline-none focus:border-turquesa-500 focus:ring-2 focus:ring-turquesa-100";

export function Filtros({ campos, valores, limpiar }: { campos: Campo[]; valores: Record<string, string>; limpiar: string }) {
  const hayFiltros = campos.some((c) => valores[c.nombre]);
  return (
    <form method="get" className="mb-6 flex flex-wrap items-end gap-3 border-b border-linea pb-5">
      {campos.map((c) =>
        c.tipo === "busqueda" ? (
          <label key={c.nombre} className="min-w-56 flex-1">
            <span className="sr-only">{c.placeholder}</span>
            <input type="search" name={c.nombre} defaultValue={valores[c.nombre]} placeholder={c.placeholder} maxLength={60} className={`${control} w-full`} />
          </label>
        ) : (
          <label key={c.nombre} className="flex flex-col gap-1">
            <span className="text-[11px] font-semibold tracking-wide text-tinta-3 uppercase">{c.etiqueta}</span>
            <select name={c.nombre} defaultValue={valores[c.nombre]} className={control}>
              {c.opciones.map((o) => (
                <option key={o.valor} value={o.valor}>
                  {o.texto}
                </option>
              ))}
            </select>
          </label>
        ),
      )}
      <button type="submit" className="h-9 rounded-md bg-turquesa-700 px-4 text-[13px] font-semibold text-white hover:bg-turquesa-800">
        Filtrar
      </button>
      {hayFiltros && (
        <Link href={limpiar} className="h-9 px-1 text-[13px] leading-9 font-semibold text-tinta-2 hover:text-tinta">
          Quitar filtros
        </Link>
      )}
    </form>
  );
}
