"""Ficha de un proceso presentable: datos completos + documentos ordenados para preparar la oferta.

Uso:
  python -m radar.ficha CO1.REQ.11136804            # por ID del proceso (o referencia, o CO1.BDOS)
  python -m radar.ficha CO1.REQ.11136804 --abrir    # y la abre en el navegador

Genera salida/fichas/<id>.html. Si el proceso todavía no tiene documentos guardados, los consulta en ese momento.
"""
from __future__ import annotations

import argparse
import logging
import sys
import webbrowser
from html import escape
from pathlib import Path

from radar import documentos
from radar.main import RAIZ, ahora_colombia

log = logging.getLogger("radar.ficha")

# Campos del registro original de SECOP II que sirven para preparar la oferta (etiqueta, campo).
CAMPOS_SECOP_II = (
    ("Unidad de contratación", "nombre_de_la_unidad_de"),
    ("Duración", "duracion"),
    ("Unidad de duración", "unidad_de_duracion"),
    ("Justificación de la modalidad", "justificaci_n_modalidad_de"),
    ("Subtipo de contrato", "subtipo_de_contrato"),
    ("Número de lotes", "numero_de_lotes"),
    ("Apertura de respuestas", "fecha_de_apertura_de_respuesta"),
    ("Proveedores invitados", "proveedores_invitados"),
    ("Proveedores que manifestaron interés", "proveedores_que_manifestaron"),
    ("Respuestas recibidas", "respuestas_al_procedimiento"),
    ("Visualizaciones", "visualizaciones_del"),
)


def _pesos(v) -> str:
    return "—" if v in (None, "", 0) else "$" + f"{float(v):,.0f}".replace(",", ".")


def _kb(bytes_: int | None) -> str:
    return f"{round((bytes_ or 0) / 1024):,} KB".replace(",", ".")


def _fecha(v: str | None) -> str:
    if not v:
        return "—"
    return v.replace("T", " ")[:16]


def buscar(db, ident: str) -> dict | None:
    for campo in ("id_proceso", "id_portafolio", "referencia"):
        filas = db.leer("procesos", {"select": "*", campo: f"eq.{ident}", "limit": 1})
        if filas:
            return filas[0]
    return None


def armar_html(p: dict, analisis: dict | None, docs: list[dict]) -> str:
    raw = p.get("raw") or {}
    datos = [
        ("Entidad", f"{p.get('entidad') or '—'} (NIT {p.get('nit_entidad') or '—'})"),
        ("Ubicación", f"{p.get('ciudad') or '—'}, {p.get('departamento') or '—'}"),
        ("Referencia", p.get("referencia")),
        ("ID del proceso", f"{p.get('id_proceso')}" + (f" · {p['id_portafolio']}" if p.get("id_portafolio") else "")),
        ("Modalidad", p.get("modalidad")),
        ("Tipo de contrato", p.get("tipo_contrato")),
        ("Estado / fase", f"{p.get('estado') or '—'} / {p.get('fase') or '—'}"),
        ("Presupuesto oficial", _pesos(p.get("precio_base"))),
        ("Publicado", _fecha(p.get("fecha_publicacion"))),
        ("Cierre (recepción de ofertas)", _fecha(p.get("fecha_cierre")) if p.get("fecha_cierre")
         else "No publicado en datos abiertos: verificar en SECOP"),
        ("UNSPSC", ", ".join(filter(None, [p.get("unspsc_principal")] + list(p.get("unspsc_adicionales") or [])))),
    ]
    datos += [(etq, raw.get(c)) for etq, c in CAMPOS_SECOP_II if raw.get(c) not in (None, "", "No Definido")]
    if analisis:
        datos.append(("Relevancia", f"{analisis.get('nivel')} · {analisis.get('puntaje')} pts · {analisis.get('motivo')}"))
    filas = "".join(f'<tr><th>{escape(str(k))}</th><td>{escape(str(v or "—"))}</td></tr>' for k, v in datos)

    por_tipo: dict[str, list[dict]] = {}
    for d in docs:
        por_tipo.setdefault(d["tipo"], []).append(d)
    bloques = []
    for tipo in documentos.ORDEN:
        lista = sorted(por_tipo.get(tipo, []), key=lambda d: (d.get("fecha_carga") or "", d["nombre"]))
        if not lista:
            continue
        items = "".join(
            f'<li><a href="{escape(d["url"])}">{escape(d["nombre"])}</a> '
            f'<span class="m">{_fecha(d.get("fecha_carga"))[:10]} · {_kb(d.get("tamano"))}</span></li>'
            for d in lista)
        bloques.append(f'<h3>{escape(documentos.NOMBRE_TIPO[tipo])} <span class="m">({len(lista)})</span></h3><ul>{items}</ul>')
    if not bloques:
        bloques.append('<p class="m">No hay documentos en datos abiertos'
                       + (" (SECOP I no los publica)" if p.get("fuente") == "secop1" else "")
                       + ": revísalos en el enlace del proceso.</p>")

    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>{escape((p.get('nombre') or '')[:80])}</title>
<style>
body{{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#24292f;max-width:860px;margin:24px auto;padding:0 16px;line-height:1.45}}
h1{{font-size:20px;margin-bottom:4px}} h2{{font-size:16px;margin-top:28px;border-bottom:1px solid #d0d7de;padding-bottom:4px}}
h3{{font-size:14px;margin:18px 0 4px}} table{{border-collapse:collapse;width:100%;font-size:14px}}
th{{text-align:left;color:#57606a;font-weight:normal;width:240px;vertical-align:top;padding:4px 8px 4px 0}}
td{{padding:4px 0}} ul{{margin:0;padding-left:20px;font-size:14px}} li{{margin:2px 0}}
a{{color:#0969da}} .m{{color:#57606a;font-size:12px}} .d{{white-space:pre-wrap;font-size:14px;background:#f6f8fa;padding:12px;border-radius:6px}}
</style></head><body>
<div class="m">Ficha generada {ahora_colombia():%d/%m/%Y %H:%M} · Radar Tikariy</div>
<h1>{escape(p.get('nombre') or '')}</h1>
<p><a href="{escape(p.get('url') or '#')}">Abrir el proceso en SECOP</a></p>
<h2>Datos del proceso</h2><table>{filas}</table>
<h2>Objeto / descripción</h2><div class="d">{escape(p.get('descripcion') or p.get('nombre') or '')}</div>
<h2>Documentos <span class="m">({len(docs)})</span></h2>
<p class="m">Orden sugerido para preparar la oferta: pliego o invitación, estudio previo (requisitos y ficha técnica),
anexos y formatos a diligenciar y adendas (cambian el pliego). Los enlaces descargan desde SECOP en tu navegador.</p>
{''.join(bloques)}
</body></html>"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ficha de un proceso presentable")
    ap.add_argument("proceso", help="ID del proceso (CO1.REQ…), portafolio (CO1.BDOS…) o referencia")
    ap.add_argument("--abrir", action="store_true", help="Abrir la ficha en el navegador")
    ap.add_argument("--salida", default=str(RAIZ / "salida" / "fichas"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    from radar.supabase_db import Supabase
    db = Supabase()
    p = buscar(db, args.proceso)
    if not p:
        log.error("No encontré el proceso %s en la base", args.proceso)
        return 1
    docs = db.leer("documentos", {"select": "*", "proceso_id": f"eq.{p['id']}"})
    if not docs and p.get("id_portafolio"):
        documentos.actualizar(db, [p])
        docs = db.leer("documentos", {"select": "*", "proceso_id": f"eq.{p['id']}"})
    analisis = db.leer("analisis", {"select": "nivel,puntaje,motivo", "proceso_id": f"eq.{p['id']}",
                                    "order": "creado.desc", "limit": 1})
    carpeta = Path(args.salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{p['id_proceso'].replace('/', '_')}.html"
    ruta.write_text(armar_html(p, analisis[0] if analisis else None, docs), encoding="utf-8")
    log.info("Ficha: %s (%s documentos)", ruta, len(docs))
    if args.abrir:
        webbrowser.open(ruta.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
