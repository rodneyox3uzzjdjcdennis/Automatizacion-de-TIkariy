// <img> simple en vez de next/image: next/image pone un atributo style que la CSP estricta bloquea.
/* eslint-disable @next/next/no-img-element */

export default function LayoutIngreso({ children }: LayoutProps<"/ingresar">) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_minmax(420px,520px)]">
      <aside className="relative hidden overflow-hidden bg-turquesa-900 lg:flex lg:flex-col lg:justify-between lg:p-12">
        <img src="/marca/tk.png" alt="" width={48} height={48} />
        <div className="max-w-md">
          <p className="text-[13px] font-semibold uppercase tracking-[0.18em] text-turquesa-200">Panel interno</p>
          <p className="mt-3 text-4xl font-bold leading-tight text-white">
            Licitaciones, clientes y seguimiento en un solo lugar.
          </p>
        </div>
        <p className="text-[13px] text-turquesa-200">Tikariy · Tierra de niños.</p>
        <div aria-hidden className="absolute -right-24 -bottom-24 size-72 rounded-full bg-turquesa-700/40" />
        <div aria-hidden className="absolute right-24 bottom-40 size-6 rounded-full bg-mostaza" />
      </aside>
      <main className="flex items-center justify-center bg-white px-6 py-12">
        <div className="w-full max-w-sm">
          <img src="/marca/tikariy.png" alt="Tikariy" width={190} height={31} className="mb-10" />
          {children}
        </div>
      </main>
    </div>
  );
}
