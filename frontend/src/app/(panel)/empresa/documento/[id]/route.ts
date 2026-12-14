import { NextResponse } from "next/server";
import { exigirSesion } from "@/lib/auth";

// Abre un documento de la empresa: verifica la sesión y redirige a una URL firmada de 60 segundos.
// El bucket es privado: sin pasar por aquí no hay forma de leer el archivo.
export async function GET(_: Request, { params }: RouteContext<"/empresa/documento/[id]">) {
  const { id } = await params;
  if (!/^\d{1,15}$/.test(id)) return new NextResponse("No encontrado", { status: 404 });

  const { supabase } = await exigirSesion();
  const { data: doc } = await supabase.from("documentos_empresa").select("ruta").eq("id", Number(id)).maybeSingle();
  if (!doc) return new NextResponse("No encontrado", { status: 404 });

  const { data, error } = await supabase.storage.from("empresa").createSignedUrl(doc.ruta, 60);
  if (error || !data) return new NextResponse("No se pudo abrir el documento", { status: 502 });

  return NextResponse.redirect(data.signedUrl, { status: 303 });
}
