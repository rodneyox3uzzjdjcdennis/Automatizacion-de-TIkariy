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


def _cierre(v: str | None) -> str:
    if not v:
        return "Sin fecha (verificar en SECOP)"
    return datetime.fromisoformat(v).strftime("%d/%m/%Y %H:%M")


def _tarjeta(p: dict) -> str:
    nivel = p.get("nivel") or "baja"
    lugar = ", ".join(filter(None, [p.get("ciudad"), p.get("departamento")]))
    titulo = escape((p.get("nombre") or "")[:220])
    enlace = f'<a href="{escape(p["url"])}" style="color:#0969da">{titulo}</a>' if p.get("url") else titulo
    return f"""
<tr><td style="padding:12px 0;border-bottom:1px solid #d0d7de">
  <div style="font-size:12px;color:#57606a">
    <b style="color:{COLOR.get(nivel, '#57606a')};text-transform:uppercase">{escape(nivel)} · {p.get('puntaje')}</b>
    &nbsp;·&nbsp;{escape(p.get('entidad') or '')}{' · ' + escape(lugar) if lugar else ''}
  </div>
  <div style="font-size:15px;margin:4px 0">{enlace}</div>
  <div style="font-size:13px;color:#24292f">
    <b>Cierre:</b> {_cierre(p.get('fecha_cierre'))} &nbsp;·&nbsp; <b>Presupuesto:</b> {_pesos(p.get('precio_base'))}
    &nbsp;·&nbsp; {escape(p.get('modalidad') or '')} &nbsp;·&nbsp; {escape((p.get('fuente') or '').upper())}
  </div>
  <div style="font-size:12px;color:#57606a;margin-top:2px">{escape(p.get('motivo') or '')}</div>
</td></tr>"""


def _seccion(titulo: str, filas: list[dict], vacio: str, maximo: int) -> str:
    cuerpo = "".join(_tarjeta(p) for p in filas[:maximo]) or         f'<tr><td style="padding:8px 0;color:#57606a">{vacio}</td></tr>'
    resto = len(filas) - maximo
    if resto > 0:
        cuerpo += f'<tr><td style="padding:8px 0;color:#57606a">… y {resto} más en Supabase → v_bandeja.</td></tr>'
    return f"""<h2 style="font-size:17px;margin:24px 0 4px">{titulo} ({len(filas)})</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">{cuerpo}</table>"""


def armar(nuevos: list[dict], pronto: list[dict], horas: int, dias_urgente: int, ahora: datetime,
          maximo: int = 30) -> tuple[str, str, str]:
    """Devuelve (asunto, html, texto plano)."""
    asunto = f"Radar Tikariy · {len(nuevos)} nuevos · {len(pronto)} cierran pronto · {ahora:%d/%m/%Y}"
    html = f"""<!doctype html><html><body style="margin:0;padding:16px;background:#ffffff;color:#24292f;
font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif"><div style="max-width:680px;margin:auto">
<h1 style="font-size:20px;margin:0">Radar Tikariy</h1>
<div style="font-size:13px;color:#57606a">{ahora:%d/%m/%Y %H:%M} (hora Colombia)</div>
{_seccion(f"Cierran en {dias_urgente} días o menos", pronto, "Nada cierra pronto.", maximo)}
{_seccion(f"Nuevos en las últimas {horas} horas", nuevos, "No hubo candidatos nuevos.", maximo)}
<p style="font-size:12px;color:#57606a;margin-top:24px">Lista completa en Supabase → v_bandeja.
SECOP I no publica fecha de cierre: verifícala en el enlace.</p>
</div></body></html>"""

    def bloque(titulo: str, filas: list[dict]) -> list[str]:
        out = [f"{titulo} ({len(filas)})", "-" * 40]
        for p in filas[:maximo]:
            out += [f"[{(p.get('nivel') or '').upper()} {p.get('puntaje')}] {p.get('entidad') or ''}",
                    f"  {(p.get('nombre') or '')[:200]}",
                    f"  Cierre: {_cierre(p.get('fecha_cierre'))} · Presupuesto: {_pesos(p.get('precio_base'))}",
                    f"  {p.get('url') or ''}", ""]
        if len(filas) > maximo:
            out.append(f"... y {len(filas) - maximo} más en Supabase → v_bandeja")
        return out

    texto = "\n".join([f"Radar Tikariy · {ahora:%d/%m/%Y %H:%M}", ""]
                      + bloque(f"CIERRAN EN {dias_urgente} DÍAS O MENOS", pronto) + [""]
                      + bloque(f"NUEVOS EN LAS ÚLTIMAS {horas} HORAS", nuevos))
    return asunto, html, texto


def enviar(asunto: str, html: str, texto: str) -> None:
    usuario = os.environ["SMTP_USER"]
    para = [c.strip() for c in os.environ["BOLETIN_PARA"].split(",") if c.strip()]
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = os.getenv("BOLETIN_DE") or usuario
    msg["To"] = ", ".join(para)
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT") or 587), timeout=60) as s:
        s.starttls()
        s.login(usuario, os.environ["SMTP_PASSWORD"])
        s.send_message(msg)
    log.info("Boletín enviado a %s destinatario(s)", len(para))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Boletín diario del Radar Tikariy")
    ap.add_argument("--horas", type=int, default=24, help="Ventana de 'nuevos' en horas")
    ap.add_argument("--niveles", default="alta,media", help="Niveles a incluir (alta,media,baja)")
    ap.add_argument("--max", type=int, default=30, help="Máximo de procesos por sección")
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
    asunto, html, texto = armar(nuevos, pronto, args.horas, dias, ahora, args.max)
    log.info(asunto)

    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"## Boletín\n{asunto}\n")
    if args.vista_previa:
        Path(args.vista_previa).write_text(html, encoding="utf-8")
        log.info("Vista previa en %s", args.vista_previa)
        return 0
    if not (nuevos or pronto or args.siempre):
        log.info("Sin novedades: no se envía correo")
        return 0
    enviar(asunto, html, texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
