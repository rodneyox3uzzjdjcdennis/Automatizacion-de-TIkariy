"""Boletín diario por correo: candidatos nuevos y los que cierran pronto.

Uso:
  python -m radar.boletin                              # consulta Supabase y envía el correo
  python -m radar.boletin --vista-previa boletin.html  # solo genera el HTML, no envía
  python -m radar.boletin --horas 72 --siempre         # ventana más larga; envía aunque no haya novedades

Variables de entorno para enviar (SMTP con STARTTLS, p. ej. Gmail con contraseña de aplicación):
  SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, BOLETIN_PARA (correos separados por coma),
  BOLETIN_DE (opcional; por defecto SMTP_USER)
"""
from __future__ import annotations

import argparse
import csv
import io
import logging
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import escape
from pathlib import Path

import yaml

from radar.main import RAIZ, ahora_colombia

log = logging.getLogger("radar.boletin")
CAMPOS = ("id,fuente,nivel,puntaje,entidad,departamento,ciudad,nombre,modalidad,precio_base,"
          "fecha_cierre,url,motivo,primera_vez_visto")
COLOR = {"alta": "#1a7f37", "media": "#9a6700", "baja": "#57606a"}


def consultar(db, horas: int, dias_urgente: int, niveles: list[str], ahora: datetime) -> tuple[list[dict], list[dict]]:
    """Devuelve (nuevos, cierran_pronto). `ahora` es hora de Colombia sin zona, como fecha_cierre."""
    filtro_nivel = f"in.({','.join(niveles)})"
    desde_utc = (datetime.now(timezone.utc) - timedelta(hours=horas)).isoformat(timespec="seconds")
    nuevos = db.leer("v_bandeja", {
        "select": CAMPOS, "nivel": filtro_nivel,
        "primera_vez_visto": f"gte.{desde_utc}", "order": "puntaje.desc,fecha_cierre.asc"})
    pronto = db.leer("v_bandeja", {
        "select": CAMPOS, "nivel": filtro_nivel,
        "and": f"(fecha_cierre.gte.{ahora.isoformat(timespec='seconds')},"
               f"fecha_cierre.lte.{(ahora + timedelta(days=dias_urgente)).isoformat(timespec='seconds')})",
        "order": "nivel.asc,fecha_cierre.asc,puntaje.desc"})   # alta antes que media
    en_pronto = {p["id"] for p in pronto}
    return [p for p in nuevos if p["id"] not in en_pronto], pronto


def _pesos(v) -> str:
    return "—" if v in (None, "") else "$" + f"{float(v):,.0f}".replace(",", ".")


def _num(v: float, decimales: int = 0) -> str:
    """Número con formato colombiano: punto de miles, coma decimal."""
    return f"{v:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _valor_corto(v) -> str:
    """Presupuesto abreviado: $850 mil, $12,5 M, $320 M, $4.200 M."""
    if v in (None, ""):
        return "—"
    v = float(v)
    if v < 1_000_000:
        return f"${_num(v / 1_000)} mil"
    m = v / 1_000_000
    return f"${_num(m, 1 if m < 100 and round(m, 1) != round(m) else 0)} M"


def _cierre(v: str | None) -> str:
    if not v:
        return "Sin fecha (verificar en SECOP)"
    return datetime.fromisoformat(v).strftime("%d/%m/%Y %H:%M")


def _recortar(t: str | None, n: int) -> str:
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _total(filas: list[dict]) -> float:
    return sum(float(p["precio_base"]) for p in filas if p.get("precio_base") not in (None, ""))


DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
TD = "padding:8px 6px;border-bottom:1px solid #eaeef2;vertical-align:top"


def _fecha_larga(ahora: datetime) -> str:
    hora12 = ahora.hour % 12 or 12
    return f"{DIAS[ahora.weekday()]} {ahora:%d/%m/%Y} · {hora12}:{ahora:%M} {'a. m.' if ahora.hour < 12 else 'p. m.'}"


def _fila(p: dict, ahora: datetime) -> str:
    nivel = p.get("nivel") or "baja"
    nombre = escape(_recortar(p.get("nombre"), 70))
    enlace = (f'<a href="{escape(p["url"])}" style="color:#0969da;text-decoration:none">{nombre}</a>'
              if p.get("url") else nombre)
    if p.get("fecha_cierre"):
        cierre_dt = datetime.fromisoformat(p["fecha_cierre"])
        cierre = cierre_dt.strftime("%d/%m")
        color_cierre = "#cf222e;font-weight:bold" if cierre_dt - ahora <= timedelta(days=1) else "#24292f"
    else:
        cierre, color_cierre = "Sin fecha", "#57606a"
    return f"""<tr>
<td style="{TD};width:14px"><span style="color:{COLOR.get(nivel, '#57606a')};font-size:16px" title="{escape(nivel)}">●</span></td>
<td style="{TD};font-size:14px">{enlace}<div style="font-size:12px;color:#57606a">{escape(_recortar(p.get('entidad'), 40))}</div></td>
<td style="{TD};font-size:13px;white-space:nowrap;color:{color_cierre}">{cierre}</td>
<td style="{TD};font-size:13px;white-space:nowrap;text-align:right">{_valor_corto(p.get('precio_base'))}</td>
</tr>"""


def _seccion(titulo: str, filas: list[dict], vacio: str, maximo: int, ahora: datetime) -> str:
    if not filas:
        cuerpo = f'<tr><td style="padding:8px 6px;color:#57606a;font-size:13px">{vacio}</td></tr>'
    else:
        cabecera = "".join(
            f'<th style="padding:4px 6px;font-size:11px;color:#57606a;font-weight:normal;'
            f'text-align:{alinear};border-bottom:1px solid #d0d7de">{t}</th>'
            for t, alinear in (("", "left"), ("Proceso", "left"), ("Cierre", "left"), ("Valor", "right")))
        cuerpo = f"<tr>{cabecera}</tr>" + "".join(_fila(p, ahora) for p in filas[:maximo])
    resto = len(filas) - maximo
    mas = (f'<div style="font-size:12px;color:#57606a;padding:6px">+ {resto} más en el archivo adjunto</div>'
           if resto > 0 else "")
    return (f'<h2 style="font-size:15px;margin:28px 0 6px">{titulo} '
            f'<span style="color:#57606a;font-weight:normal">({len(filas)})</span></h2>'
            f'<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">{cuerpo}</table>{mas}')


def _kpis(cifras: list[tuple[str, str, str]]) -> str:
    celdas = "".join(
        f'<td width="33%" style="padding:4px"><div style="background:#f6f8fa;border-radius:8px;padding:14px 8px;'
        f'text-align:center"><div style="font-size:26px;font-weight:bold;color:{color}">{valor}</div>'
        f'<div style="font-size:12px;color:#57606a;margin-top:2px">{etiqueta}</div></div></td>'
        for valor, etiqueta, color in cifras)
    return f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-top:16px"><tr>{celdas}</tr></table>'


def _csv(nuevos: list[dict], pronto: list[dict]) -> str:
    """Todos los procesos, separados por ';' para que Excel en español los abra en columnas."""
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    w.writerow(["Sección", "Nivel", "Proceso", "Entidad", "Departamento", "Ciudad", "Cierre",
                "Presupuesto", "Modalidad", "Enlace"])
    for seccion, filas in (("Cierra pronto", pronto), ("Nuevo", nuevos)):
        for p in filas:
            w.writerow([seccion, p.get("nivel") or "", " ".join((p.get("nombre") or "").split()),
                        p.get("entidad") or "", p.get("departamento") or "", p.get("ciudad") or "",
                        _cierre(p.get("fecha_cierre")),
                        "" if p.get("precio_base") in (None, "") else f"{float(p['precio_base']):.0f}",
                        p.get("modalidad") or "", p.get("url") or ""])
    return salida.getvalue()


def armar(nuevos: list[dict], pronto: list[dict], horas: int, dias_urgente: int, ahora: datetime,
          maximo: int = 10) -> tuple[str, str, str, str]:
    """Devuelve (asunto, html, texto plano, csv con todos los procesos)."""
    asunto = f"Radar Tikariy · {len(nuevos)} nuevos · {len(pronto)} cierran pronto · {ahora:%d/%m/%Y}"
    fecha = _fecha_larga(ahora)
    total = _total(nuevos) + _total(pronto)
    en_juego = _valor_corto(total) if total else "—"
    kpis = _kpis([(str(len(nuevos)), f"nuevos (últimas {horas} h)", "#0969da"),
                  (str(len(pronto)), f"cierran en ≤ {dias_urgente} días", "#cf222e"),
                  (en_juego, "en juego", "#1a7f37")])
    html = f"""<!doctype html><html><body style="margin:0;padding:16px;background:#ffffff;color:#24292f;
font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif"><div style="max-width:640px;margin:auto">
<div style="font-size:20px;font-weight:bold">Radar Tikariy</div>
<div style="font-size:13px;color:#57606a">{fecha}</div>
{kpis}
{_seccion("Cierran pronto", pronto, "Nada cierra pronto.", maximo, ahora)}
{_seccion("Nuevos", nuevos, "No hubo procesos nuevos.", maximo, ahora)}
<p style="font-size:11px;color:#8c959f;margin-top:24px;line-height:1.5">
<span style="color:{COLOR['alta']}">●</span> relevancia alta &nbsp;
<span style="color:{COLOR['media']}">●</span> media &nbsp;·&nbsp; Fecha en rojo: cierra en 24 h o menos.<br>
La lista completa va en el archivo adjunto (se abre en Excel). SECOP I no publica fecha de cierre: verifícala en el enlace.</p>
</div></body></html>"""

    def bloque(titulo: str, filas: list[dict]) -> list[str]:
        out = [f"{titulo} ({len(filas)})", "-" * 40]
        for p in filas[:maximo]:
            cierre = datetime.fromisoformat(p["fecha_cierre"]).strftime("%d/%m") if p.get("fecha_cierre") else "s/f"
            out.append(f"• {_recortar(p.get('nombre'), 70)} | {_recortar(p.get('entidad'), 30)} | "
                       f"{cierre} | {_valor_corto(p.get('precio_base'))}")
            out.append(f"  {p.get('url') or ''}")
        if len(filas) > maximo:
            out.append(f"+ {len(filas) - maximo} más en el archivo adjunto")
        return out

    texto = "\n".join([f"Radar Tikariy · {fecha}",
                       f"{len(nuevos)} nuevos · {len(pronto)} cierran pronto · {en_juego} en juego", ""]
                      + bloque("CIERRAN PRONTO", pronto) + [""] + bloque("NUEVOS", nuevos))
    return asunto, html, texto, _csv(nuevos, pronto)


def enviar(asunto: str, html: str, texto: str, adjunto: str | None = None,
           nombre_adjunto: str = "radar_tikariy.csv") -> None:
    usuario = os.environ["SMTP_USER"]
    para = [c.strip() for c in os.environ["BOLETIN_PARA"].split(",") if c.strip()]
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = os.getenv("BOLETIN_DE") or usuario
    msg["To"] = ", ".join(para)
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")
    if adjunto:
        msg.add_attachment(adjunto.encode("utf-8-sig"), maintype="text", subtype="csv", filename=nombre_adjunto)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT") or 587), timeout=60) as s:
        s.starttls()
        s.login(usuario, os.environ["SMTP_PASSWORD"])
        s.send_message(msg)
    log.info("Boletín enviado a %s destinatario(s)", len(para))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Boletín diario del Radar Tikariy")
    ap.add_argument("--horas", type=int, default=24, help="Ventana de 'nuevos' en horas")
    ap.add_argument("--niveles", default="alta,media", help="Niveles a incluir (alta,media,baja)")
    ap.add_argument("--max", type=int, default=10, help="Máximo de procesos por sección")
    ap.add_argument("--vista-previa", help="Escribir el HTML en esta ruta y no enviar")
    ap.add_argument("--siempre", action="store_true", help="Enviar aunque no haya novedades")
    ap.add_argument("--perfil", default=str(RAIZ / "config" / "perfil.yaml"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    from radar.supabase_db import Supabase
    perfil = yaml.safe_load(Path(args.perfil).read_text(encoding="utf-8"))
    dias = perfil["cierre"]["dias_urgente"]
    ahora = ahora_colombia()
    niveles = [n.strip() for n in args.niveles.split(",") if n.strip()]
    nuevos, pronto = consultar(Supabase(), args.horas, dias, niveles, ahora)
    asunto, html, texto, tabla = armar(nuevos, pronto, args.horas, dias, ahora, args.max)
    nombre_csv = f"radar_tikariy_{ahora:%Y-%m-%d}.csv"
    log.info(asunto)

    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"## Boletín\n{asunto}\n")
    if args.vista_previa:
        ruta = Path(args.vista_previa)
        ruta.write_text(html, encoding="utf-8")
        ruta.with_name(nombre_csv).write_text(tabla, encoding="utf-8-sig", newline="")
        log.info("Vista previa en %s (y %s)", ruta, nombre_csv)
        return 0
    if not (nuevos or pronto or args.siempre):
        log.info("Sin novedades: no se envía correo")
        return 0
    enviar(asunto, html, texto, tabla, nombre_csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
