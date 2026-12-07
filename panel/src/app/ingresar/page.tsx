import type { Metadata } from "next";
import { FormIngreso } from "./formularios";

export const metadata: Metadata = { title: "Ingresar" };

export default function PaginaIngreso() {
  return (
    <>
      <h1 className="text-2xl font-bold text-tinta">Ingresar</h1>
      <p className="mt-1.5 mb-8 text-[14px] text-tinta-2">Acceso solo para el equipo de Tikariy.</p>
      <FormIngreso />
    </>
  );
}
