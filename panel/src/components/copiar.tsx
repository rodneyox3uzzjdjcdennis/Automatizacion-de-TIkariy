"use client";

import { useState } from "react";

export function BotonCopiar({ valor, texto = "Copiar número" }: { valor: string; texto?: string }) {
  const [copiado, setCopiado] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(valor);
          setCopiado(true);
          setTimeout(() => setCopiado(false), 2000);
        } catch {
          // Sin permiso de portapapeles: el número sigue visible para copiarlo a mano.
        }
      }}
      className="rounded-md border border-linea bg-white px-3 py-1.5 text-[13px] font-semibold text-tinta hover:border-turquesa-500 hover:text-turquesa-800"
    >
      {copiado ? "¡Copiado!" : texto}
    </button>
  );
}
