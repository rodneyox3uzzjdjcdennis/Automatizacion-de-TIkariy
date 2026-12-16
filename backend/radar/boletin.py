"""Boletín diario por correo: candidatos nuevos y los que cierran pronto.

Uso:
  python -m radar.boletin                              # consulta Supabase y envía el correo
  python -m radar.boletin --vista-previa boletin.html  # solo genera el HTML, no envía
  python -m radar.boletin --vigilar                    # solo revisa la salud del bot y avisa si lleva > 6 h sin correr

"Nuevo" = relevante y todavía sin notificar (columna procesos.notificado). Al enviar, se marcan como notificados.
El boletín sale todos los días aunque no haya procesos, para que se note que el bot sigue vivo.

Variables de entorno para enviar (SMTP con STARTTLS, p. ej. Gmail con contraseña de aplicación):
  SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, BOLETIN_PARA (correos separados por coma),
  BOLETIN_DE (opcional; por defecto SMTP_USER)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import logging
import os
import re
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import escape
from pathlib import Path

import yaml

from radar.filtro import normalizar_texto
from radar.main import COLOMBIA, RAIZ, ahora_colombia
from radar.secop import enlace_secop_ii

log = logging.getLogger("radar.boletin")
CAMPOS = ("id,fuente,id_proceso,referencia,nivel,puntaje,entidad,departamento,ciudad,nombre,descripcion,modalidad,precio_base,"
          "fecha_publicacion,fecha_cierre,url,motivo,primera_vez_visto,notificado,documentos,documentos_por_tipo")
CAMPOS_ADJ = ("id,proveedor,documento_proveedor,tipo_empresa,es_pyme,correo,telefono,entidad,departamento,ciudad,"
              "objeto,modalidad,valor,fecha_firma,fecha_fin,url,nivel,puntaje,motivo,notificado")
# Cotejo contra el catálogo (v_presentables_cotejo / v_adjudicados con cotejos_contratos)
CAMPOS_COTEJO = ",veredicto,cobertura,items_total,items_tenemos,items_cotejo,productos_cotejo"
ALTO_TARJETA = 285        # px: cada presentable y el adjudicado de al lado comparten esta altura
ANCHO_MOVIL = 620         # px: por debajo, el correo pasa a una columna (presentables y luego adjudicados)
# Celular: Gmail y Apple Mail respetan esta media query; Outlook de escritorio la ignora y ve las dos columnas.
# En una columna se ocultan las celdas de adjudicados de la tabla emparejada (quedarían intercaladas) y se muestra
# la lista de adjudicados que va debajo, oculta en escritorio.
ESTILO_MOVIL = (f"@media only screen and (max-width:{ANCHO_MOVIL}px){{"
                ".tk-col{display:block!important;width:100%!important;height:auto!important;"
                "padding:0 0 12px 0!important;box-sizing:border-box}"
                ".tk-der{display:none!important}"
                ".tk-movil{display:block!important;max-height:none!important;overflow:visible!important}"
                ".tk-kpi{display:inline-block!important;width:50%!important;box-sizing:border-box}}")
COLOR = {"alta": "#1a7f37", "media": "#9a6700", "baja": "#57606a"}
HORAS_ALERTA = 6          # sin una corrida exitosa en este tiempo → alerta
REPETIR_ALERTA = 12       # mientras siga caído, recordar cada tantas horas


def consultar(db, dias_urgente: int, niveles: list[str], ahora: datetime,
              solo_nuevos: bool = True) -> tuple[list[dict], list[dict]]:
    """Presentables: devuelve (nuevos, cierran_pronto). `ahora` es hora de Colombia sin zona, como fecha_cierre.
    Con `solo_nuevos=False` (correo de prueba) trae toda la bandeja, aunque ya se haya notificado."""
    filtro_nivel = f"in.({','.join(niveles)})"
    params = {"select": CAMPOS, "nivel": filtro_nivel, "order": "puntaje.desc,fecha_cierre.asc"}
    if solo_nuevos:
        params["notificado"] = "is.null"
    params["select"] += CAMPOS_COTEJO
    nuevos = db.leer("v_presentables_cotejo", params)
    pronto = db.leer("v_presentables_cotejo", {
        "select": CAMPOS + CAMPOS_COTEJO, "nivel": filtro_nivel,
        "and": f"(fecha_cierre.gte.{ahora.isoformat(timespec='seconds')},"
               f"fecha_cierre.lte.{(ahora + timedelta(days=dias_urgente)).isoformat(timespec='seconds')})",
        "order": "fecha_cierre.asc,puntaje.desc"})   # el más urgente primero
    en_pronto = {p["id"] for p in pronto}
    return [p for p in nuevos if p["id"] not in en_pronto], pronto


def consultar_adjudicados(db, niveles: list[str], firmados_desde: datetime | None = None) -> list[dict]:
    """Contratos del perfil que todavía no salieron en un boletín, los de mejor puntaje y mayor valor primero.
    Con `firmados_desde` (correo de prueba) trae los firmados desde esa fecha, notificados o no."""
    params = {"select": CAMPOS_ADJ, "nivel": f"in.({','.join(niveles)})", "order": "puntaje.desc,valor.desc.nullslast"}
    if firmados_desde:
        params["fecha_firma"] = f"gte.{firmados_desde.isoformat(timespec='seconds')}"
    else:
        params["notificado"] = "is.null"
    try:
        return db.leer("v_adjudicados", {**params, "select": CAMPOS_ADJ + CAMPOS_COTEJO})
    except RuntimeError:  # base sin la migración del cotejo de contratos: el boletín sale igual, sin el chip
        log.warning("v_adjudicados todavía no trae el cotejo: los adjudicados salen sin catálogo")
        return db.leer("v_adjudicados", params)


def horas_desde(ultima: dict | None, ahora_utc: datetime) -> float | None:
    """Horas desde que terminó la última corrida exitosa (None si nunca hubo una)."""
    if not ultima:
        return None
    fin = datetime.fromisoformat(ultima.get("terminada") or ultima["iniciada"])
    return (ahora_utc - fin).total_seconds() / 3600


def perfil_version(ruta: str) -> str:
    return hashlib.sha1(Path(ruta).read_bytes()).hexdigest()[:10]


def ya_salio_hoy(ultimo: dict | None, hoy) -> bool:
    """True si ya se envió un boletín real en esta fecha de Colombia.

    El boletín se dispara dos veces al día: cron-job.org a las 7:30 en punto y el cron de GitHub
    como respaldo (que llega tarde o no llega). El segundo que llegue no debe mandar otro correo."""
    if not ultimo:
        return False
    inicio = datetime.fromisoformat(ultimo["iniciada"])
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=timezone.utc)
    return inicio.astimezone(COLOMBIA).date() == hoy


def _hace(horas: float | None) -> str:
    if horas is None:
        return "nunca"
    if horas < 1:
        return f"hace {max(1, round(horas * 60))} min"
    if horas < 48:
        return f"hace {round(horas)} h"
    return f"hace {round(horas / 24)} días"


def debe_alertar(horas: float | None, hora_utc: int) -> bool:
    """Primera alerta al pasar 6 h sin corrida exitosa; luego un recordatorio cada 12 h.
    La vigilancia corre cada hora, así que cada ventana de 1 h dispara un solo correo.
    Si no se sabe (Supabase no responde o no hay corridas), avisa cada 6 h por la hora del reloj."""
    if horas is None:
        return hora_utc % HORAS_ALERTA == 0
    return horas >= HORAS_ALERTA and (horas - HORAS_ALERTA) % REPETIR_ALERTA < 1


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
    if not v:                       # no lo publicaron (UNGM y OEI nunca lo publican)
        return "Sin precio"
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


def _fecha_larga(ahora: datetime) -> str:
    hora12 = ahora.hour % 12 or 12
    return f"{DIAS[ahora.weekday()]} {ahora:%d/%m/%Y} · {hora12}:{ahora:%M} {'a. m.' if ahora.hour < 12 else 'p. m.'}"


# ---------------------------------------------------------------------------
# Texto: SECOP publica casi todo en MAYÚSCULAS, que se lee como un ladrillo.
# ---------------------------------------------------------------------------
SIGLAS = {"icbf", "cdi", "pae", "secop", "sas", "s.a.s", "s.a.s.", "s.a", "s.a.", "ltda", "ltda.", "ese", "e.s.e",
          "e.s.e.", "ie", "i.e", "i.e.", "nit", "uds", "sena", "ips", "eps", "jac", "tic", "tics", "srpa", "samc",
          "pgn", "sgp", "cce", "rup", "bic", "ong", "inder", "idrd", "imder", "sed", "dane", "fonade", "findeter",
          "isvimed", "idu", "ugpp", "esap", "etb", "epm"}
MENORES = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "para", "a", "al", "con", "por", "o", "u"}


def _mayus_inicial(palabra: str) -> str:
    for i, c in enumerate(palabra):
        if c.isalpha():
            return palabra[:i] + c.upper() + palabra[i + 1:]
    return palabra


def _suavizar(t: str | None, titulo: bool = False) -> str:
    """'ADQUISICIÓN DE MATERIAL PARA EL ICBF' → 'Adquisición de material para el ICBF'.
    Con `titulo` (nombres de entidades y empresas): 'Alcaldía Municipal de Tunja'. Si ya viene en minúsculas, no lo toca."""
    t = " ".join((t or "").split())
    letras = [c for c in t if c.isalpha()]
    if not letras or sum(c.isupper() for c in letras) / len(letras) < 0.7:
        return t
    salida = []
    for i, palabra in enumerate(t.lower().split(" ")):
        nucleo = palabra.strip("()[],;:\"'")
        if nucleo in SIGLAS:
            palabra = palabra.replace(nucleo, nucleo.upper())
        elif i == 0 or (titulo and nucleo not in MENORES):
            palabra = _mayus_inicial(palabra)
        salida.append(palabra)
    return " ".join(salida)


# ---------------------------------------------------------------------------
# Piezas del correo (tablas y estilos en línea: es lo que respetan Gmail y Outlook)
# ---------------------------------------------------------------------------
GRIS = "#6b7280"


def _chip(texto: str, fondo: str = "#f3f4f6", color: str = "#374151", enlace: str | None = None) -> str:
    estilo = (f"display:inline-block;background:{fondo};color:{color};font-size:11px;line-height:1;"
              f"padding:5px 8px;border-radius:10px;margin:0 5px 5px 0;text-decoration:none;white-space:nowrap")
    if enlace:
        return f'<a href="{escape(enlace)}" style="{estilo}">{texto}</a>'
    return f'<span style="{estilo}">{texto}</span>'


PRIORIDAD = {"alta": ("Prioridad alta", "#dcfce7", "#166534"),
             "media": ("Prioridad media", "#fef3c7", "#92400e"),
             "baja": ("Prioridad baja", "#f3f4f6", "#4b5563")}
ORDEN_PRIORIDAD = {"alta": 0, "media": 1, "baja": 2}


def _chip_prioridad(nivel: str | None) -> str:
    texto, fondo, color = PRIORIDAD.get(nivel or "baja", PRIORIDAD["baja"])
    return _chip(f"<b>{texto}</b>", fondo, color)


def _tarjeta(color: str, monto: str, prioridad: str, titulo: str, resumen: list[str], pie: str,
             catalogo: str = "") -> str:
    """Monto grande y prioridad arriba, título, resumen en frases cortas, lo que hay en el catálogo
    y un pie (etiquetas o contacto)."""
    frases = "".join(f'<div style="font-size:12px;color:#374151;margin-top:3px;line-height:1.45">{f}</div>'
                     for f in resumen if f)
    if catalogo:
        frases += f'<div style="margin-top:8px;padding-top:7px;border-top:1px solid #f3f4f6">{catalogo}</div>'
    return (f'<table width="100%" height="100%" cellpadding="0" cellspacing="0" style="height:100%;'
            f'border-collapse:separate;border:1px solid #e5e7eb;border-left:4px solid {color};border-radius:8px">'
            f'<tr><td valign="top" style="padding:11px 12px">'
            f'<table width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="font-size:20px;font-weight:800;color:#111827;white-space:nowrap">{monto}</td>'
            f'<td align="right" valign="middle">{prioridad}</td></tr></table>'
            f'<div style="font-size:14px;line-height:1.35;font-weight:600;margin:6px 0 4px">{titulo}</div>'
            f'{frases}<div style="margin-top:8px;font-size:12px;word-break:break-word">{pie}</div>'
            f'</td></tr></table>')


VEREDICTO = {"alto": ("#dcfce7", "#166534"), "parcial": ("#fef3c7", "#92400e"), "bajo": ("#f3f4f6", "#4b5563")}
ORDEN_VEREDICTO = {"alto": 0, "parcial": 1, "bajo": 2}


def _veredicto_texto(f: dict, adjudicado: bool = False) -> str:
    """'Le vendemos el 67% de lo que piden' (o 'de lo que compró' en un adjudicado) / 'Fuera de catálogo'
    ('' si no hay cotejo). El porcentaje es la parte de las categorías pedidas (códigos UNSPSC) que maneja Tikariy."""
    v = f.get("veredicto")
    if v not in VEREDICTO:
        return ""
    if v == "bajo":
        return "Fuera de catálogo"
    que = "de lo que compró" if adjudicado else "de lo que piden"
    if f.get("cobertura") in (None, ""):        # sin códigos: el objeto nombra una línea del catálogo
        return f"Le vendemos parte {que}"
    return f"Le vendemos el {float(f['cobertura']):.0%} {que}"


def _fichas(f: dict) -> list[str]:
    from radar.cotejo import fichas_para_tarjeta
    return [_suavizar(n) for n in fichas_para_tarjeta({"items": f.get("items_cotejo") or [],
                                                       "productos": f.get("productos_cotejo") or []})]


def _bloque_catalogo(f: dict, adjudicado: bool = False) -> str:
    """Chip con el porcentaje que le vendemos y, debajo, un abrebocas de 3 fichas del catálogo que encajan."""
    texto = _veredicto_texto(f, adjudicado)
    if not texto:
        return ""
    fondo, color = VEREDICTO[f["veredicto"]]
    html = _chip(f"<b>{escape(texto)}</b>", fondo, color)
    fichas = _fichas(f) if f["veredicto"] != "bajo" else []
    if fichas:
        html += "".join(f'<div style="font-size:12px;color:#374151;line-height:1.45;white-space:nowrap;overflow:hidden;'
                        f'text-overflow:ellipsis">· {escape(_recortar(n, 48))}</div>' for n in fichas)
    return html


def _enlace(url: str | None, texto: str) -> str:
    return (f'<a href="{escape(url)}" style="color:#111827;text-decoration:none">{texto}</a>' if url else texto)


def _cuando_cierra(cierre: str | None, ahora: datetime) -> tuple[str, str, str]:
    """(texto, fondo, color) del chip de cierre."""
    if not cierre:
        return "Cierre: ver en el enlace", "#f3f4f6", GRIS
    dt = datetime.fromisoformat(cierre)
    hora = f"{dt.hour % 12 or 12}:{dt:%M} {'a. m.' if dt.hour < 12 else 'p. m.'}"
    dias = (dt.date() - ahora.date()).days
    if dias <= 0:
        return f"Cierra hoy {hora}", "#fee2e2", "#b91c1c"
    if dias == 1:
        return f"Cierra mañana {hora}", "#ffedd5", "#c2410c"
    return f"Cierra {DIAS[dt.weekday()]} {dt:%d/%m}", "#f3f4f6", "#374151"


def _docs(p: dict) -> str:
    """'14 documentos' (vacío si no hay documentos publicados en datos abiertos)."""
    total = int(p.get("documentos") or 0)
    return f"{total} documento{'s' if total != 1 else ''}" if total else ""


def _como_se_escribe(termino: str, texto: str) -> str:
    """El filtro compara sin tildes ('material didactico'). Busca el término en el texto original del proceso
    para devolverlo como está escrito ('material didáctico'); si no lo encuentra, lo deja como viene."""
    palabras = re.findall(r"\w+", texto or "")
    normales = [normalizar_texto(w) for w in palabras]
    buscadas = termino.split()
    for i in range(len(palabras) - len(buscadas) + 1):
        if all(normales[i + k] in (b, b + "s", b + "es") for k, b in enumerate(buscadas)):
            return " ".join(w.upper() if w.lower() in SIGLAS else w.lower() for w in palabras[i:i + len(buscadas)])
    return termino.upper() if termino in SIGLAS else termino


def _encaja(motivo: str | None, texto: str = "") -> str:
    """'producto: kit escolar, material didactico; UNSPSC 6010; ojo: obra' →
    'Encaja por: kit escolar, material didáctico, código UNSPSC 6010.' (con las tildes del texto original)."""
    partes = []
    for parte in (motivo or "").split(";"):
        parte = parte.strip()
        if parte.startswith("producto:"):
            partes.append(", ".join(_como_se_escribe(t.strip(), texto) for t in parte.split(":", 1)[1].split(",")))
        elif parte.startswith("contexto:"):
            partes.append(" y ".join(_como_se_escribe(t.strip(), texto) for t in parte.split(":", 1)[1].split("+")))
        elif parte.startswith("UNSPSC"):
            partes.append("código " + parte)
    return f"Encaja por: {_recortar(', '.join(partes), 70)}." if partes else ""


def _dia(v: str | None) -> str:
    return datetime.fromisoformat(v).strftime("%d/%m") if v else ""


def _lugar(entidad: str | None, *sitio: str | None) -> str:
    donde = ", ".join(dict.fromkeys(filter(None, (_suavizar(x, True) for x in sitio))))
    return _recortar(_suavizar(entidad, True), 45) + (f" ({donde})" if donde else "")


FUENTE = {"secop2": "SECOP II", "secop1": "SECOP I", "ungm": "UNGM (portal de compras de la ONU)", "oei": "OEI"}


def _fuente(p: dict) -> str:
    """De dónde sale el proceso. Las fuentes fuera de SECOP no publican el presupuesto."""
    nombre = FUENTE.get(p.get("fuente") or "", p.get("fuente") or "—")
    if p.get("fuente") in ("secop1", "secop2"):
        return f"Fuente: {nombre}."
    return f"Fuente: {nombre}. Organismo internacional: no aplica la Ley 80 ni el RUP, y no publica el presupuesto."


def _tarjeta_proceso(p: dict, ahora: datetime) -> str:
    resumen = [f"Lo contrata {escape(_lugar(p.get('entidad'), p.get('departamento')))}"
               + (f" por {escape(p['modalidad'].lower())}." if p.get("modalidad") else "."),
               escape(_fuente(p))]
    nombre, descripcion = _suavizar(p.get("nombre")), _suavizar(p.get("descripcion"))
    if descripcion and normalizar_texto(descripcion)[:60] != normalizar_texto(nombre)[:60]:
        resumen.append("Objeto: " + escape(_recortar(descripcion, 120)))
    if p.get("fecha_cierre"):
        dt = datetime.fromisoformat(p["fecha_cierre"])
        resumen.append(f"Recibe ofertas hasta el {DIAS[dt.weekday()]} {dt:%d/%m}, "
                       f"{dt.hour % 12 or 12}:{dt:%M} {'a. m.' if dt.hour < 12 else 'p. m.'}"
                       + (f" · publicado el {_dia(p.get('fecha_publicacion'))}." if p.get("fecha_publicacion") else "."))
    elif p.get("fuente") == "secop1":
        resumen.append("SECOP I no publica la fecha de cierre: revísala en el enlace.")
    else:
        resumen.append("No publica la fecha de cierre: revísala en el enlace.")
    resumen.append(escape(_encaja(p.get("motivo"), f"{p.get('nombre') or ''} {p.get('descripcion') or ''}")))
    if p.get("fuente") == "secop2" and p.get("referencia"):
        # SECOP II a veces abre su buscador en vez del proceso: con la referencia se encuentra en un paso.
        resumen.append(f"Referencia en SECOP II: <strong>{escape(p['referencia'])}</strong> "
                       "(si el enlace abre el buscador, pégala ahí).")
    p = {**p, "url": enlace_secop_ii(p.get("url"))}
    texto, fondo, color = _cuando_cierra(p.get("fecha_cierre"), ahora)
    pie = _chip(texto, fondo, color) + (_chip(_docs(p), enlace=p.get("url")) if _docs(p) else "")
    return _tarjeta(COLOR.get(p.get("nivel") or "baja", GRIS), _valor_corto(p.get("precio_base")),
                    _chip_prioridad(p.get("nivel")),
                    _enlace(p.get("url"), escape(_recortar(nombre, 85))), resumen, pie, _bloque_catalogo(p))


def _contacto(c: dict) -> str:
    """Correo (clic para escribir) y teléfono, en texto: un correo largo no cabe en una etiqueta."""
    partes = []
    if c.get("correo"):
        partes.append(f'<a href="mailto:{escape(c["correo"])}" style="color:#5b21b6;text-decoration:none;'
                      f'font-weight:600">{escape(c["correo"])}</a>')
    if c.get("telefono"):
        partes.append(f'<span style="color:#5b21b6;font-weight:600">Tel. {escape(c["telefono"])}</span>')
    if not partes:
        return f'<span style="color:{GRIS}">Sin datos de contacto en SECOP</span>'
    return " · ".join(partes)


def _tarjeta_adjudicado(c: dict, ahora: datetime) -> str:
    tipo = _suavizar(c.get("tipo_empresa"))
    perfil = ", ".join(filter(None, [tipo.lower() if tipo else "", "pyme" if c.get("es_pyme") else ""]))
    firma = f"Firmó el {_dia(c.get('fecha_firma'))} con " if c.get("fecha_firma") else "Contrato con "
    vigencia = f", vigente hasta el {_dia(c.get('fecha_fin'))}" if c.get("fecha_fin") else ""
    modalidad = f" por {c['modalidad'].lower()}" if c.get("modalidad") else ""
    resumen = [escape(perfil.capitalize()) + "." if perfil else "",
               escape(f"{firma}{_lugar(c.get('entidad'), c.get('ciudad'), c.get('departamento'))}{modalidad}{vigencia}."),
               "Objeto: " + escape(_recortar(_suavizar(c.get("objeto")), 120)),
               escape(_encaja(c.get("motivo"), c.get("objeto") or ""))]
    return _tarjeta(COLOR.get(c.get("nivel") or "baja", GRIS), _valor_corto(c.get("valor")),
                    _chip_prioridad(c.get("nivel")),
                    _enlace(enlace_secop_ii(c.get("url")), escape(_recortar(_suavizar(c.get("proveedor"), titulo=True), 55))),
                    resumen, _contacto(c), _bloque_catalogo(c, adjudicado=True))


def _tablero(presentables: list[dict], adjudicados: list[dict], maximo: int, ahora: datetime, tope_txt: str) -> str:
    """Presentables a la izquierda y adjudicados a la derecha, emparejados por fila: así la tarjeta de un lado
    y la del otro tienen siempre la misma altura (en Gmail y Outlook solo una fila de tabla lo garantiza)."""
    def cabeza(titulo: str, descripcion: str, n: int) -> str:
        extra = f"<br>Mostramos los {maximo} de mayor prioridad." if n > maximo else ""
        return (f'<div style="font-size:18px;font-weight:700">{titulo} '
                f'<span style="font-size:13px;font-weight:normal;color:{GRIS}">{n}</span></div>'
                f'<div style="font-size:12px;color:{GRIS};margin:2px 0 12px;line-height:1.4">{descripcion}{extra}</div>')

    def celda(contenido: str, izquierda: bool, alto: bool = False) -> str:
        relleno = "0 8px 12px 0" if izquierda else "0 0 12px 8px"
        altura = f' height="{ALTO_TARJETA}"' if alto else ""
        estilo = f"padding:{relleno};" + (f"height:{ALTO_TARJETA}px;" if alto else "")
        clase = "tk-col" if izquierda else "tk-col tk-der"
        return f'<td width="50%" valign="top" class="{clase}"{altura} style="{estilo}">{contenido}</td>'

    def vacio(texto: str) -> str:
        return f'<div style="font-size:14px;color:{GRIS};padding:4px 0 8px">{texto}</div>'

    cabeza_adj = cabeza("Adjudicados", "Empresas que acaban de ganar un contrato de lo que vende Tikariy: "
                        "posibles clientes.", len(adjudicados))
    filas = ["<tr>" + celda(cabeza("Presentables", f"Procesos abiertos{tope_txt} a los que Tikariy se puede presentar.",
                                   len(presentables)), True)
             + celda(cabeza_adj, False) + "</tr>"]
    izq = [_tarjeta_proceso(p, ahora) for p in presentables[:maximo]] or [vacio("No hay procesos nuevos ni por cerrar.")]
    der = [_tarjeta_adjudicado(c, ahora) for c in adjudicados[:maximo]] or [vacio("No hubo contratos adjudicados nuevos.")]
    for i in range(max(len(izq), len(der))):
        a, b = (izq[i] if i < len(izq) else ""), (der[i] if i < len(der) else "")
        filas.append("<tr>" + celda(a, True, alto=a.startswith("<table")) + celda(b, False, alto=b.startswith("<table"))
                     + "</tr>")
    mas = [f'<div style="font-size:12px;color:{GRIS}">+ {n - maximo} más en el Excel de {nombre}</div>'
           if n > maximo else "" for n, nombre in ((len(presentables), "presentables"), (len(adjudicados), "adjudicados"))]
    if any(mas):
        filas.append("<tr>" + celda(mas[0], True) + celda(mas[1], False) + "</tr>")
    # Solo celular: los adjudicados en su propia lista, debajo de los presentables (en escritorio no se ve)
    movil = "".join(f'<div style="margin-bottom:12px">{b}</div>' for b in der) + mas[1]
    return (f'<table width="100%" cellpadding="0" cellspacing="0" style="table-layout:fixed;margin-top:28px">'
            f'{"".join(filas)}</table>'
            f'<div class="tk-movil" style="display:none;max-height:0;overflow:hidden;mso-hide:all">'
            f'<div style="margin-top:16px">{cabeza_adj}</div>{movil}</div>')


def _kpis(cifras: list[tuple[str, str, str]]) -> str:
    ancho = f"{100 // len(cifras)}%"
    celdas = "".join(
        f'<td width="{ancho}" class="tk-kpi" style="padding:4px"><div style="background:#f9fafb;border-radius:10px;padding:14px 6px;'
        f'text-align:center"><div style="font-size:26px;font-weight:700;color:{color}">{valor}</div>'
        f'<div style="font-size:12px;color:{GRIS};margin-top:2px">{etiqueta}</div></div></td>'
        for valor, etiqueta, color in cifras)
    return f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-top:18px"><tr>{celdas}</tr></table>'


def ordenar_presentables(nuevos: list[dict], pronto: list[dict]) -> list[dict]:
    """Una sola lista: prioridad alta primero; dentro de cada prioridad, lo que tenemos en el catálogo
    (alto → parcial → fuera de catálogo) y luego el que cierra antes."""
    def clave(p):
        return (ORDEN_PRIORIDAD.get(p.get("nivel") or "baja", 3), ORDEN_VEREDICTO.get(p.get("veredicto"), 3),
                p.get("fecha_cierre") or "9999", -(p.get("puntaje") or 0))
    return sorted(pronto + nuevos, key=clave)


def ordenar_adjudicados(adjudicados: list[dict]) -> list[dict]:
    """Prioridad alta primero; dentro de cada prioridad, lo que le podemos vender y luego el contrato más grande."""
    return sorted(adjudicados, key=lambda c: (ORDEN_PRIORIDAD.get(c.get("nivel") or "baja", 3),
                                              ORDEN_VEREDICTO.get(c.get("veredicto"), 3),
                                              -float(c.get("valor") or 0)))


def _cobertura(f: dict) -> str:
    return "" if f.get("cobertura") in (None, "") else f"{float(f['cobertura']):.0%}"


def _csv(nuevos: list[dict], pronto: list[dict]) -> str:
    """Presentables, separados por ';' para que Excel en español los abra en columnas."""
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    w.writerow(["Sección", "Nivel", "Fuente", "Proceso", "Entidad", "Departamento", "Ciudad", "Cierre",
                "Presupuesto", "Modalidad", "Documentos", "Catálogo", "Cobertura", "Fichas sugeridas", "Enlace"])
    for seccion, filas in (("Cierra pronto", pronto), ("Nuevo", nuevos)):
        for p in filas:
            w.writerow([seccion, p.get("nivel") or "", FUENTE.get(p.get("fuente") or "", p.get("fuente") or ""),
                        _suavizar(p.get("nombre")),
                        _suavizar(p.get("entidad"), True), p.get("departamento") or "", p.get("ciudad") or "",
                        _cierre(p.get("fecha_cierre")),
                        "" if p.get("precio_base") in (None, "") else f"{float(p['precio_base']):.0f}",
                        p.get("modalidad") or "", p.get("documentos") or 0, _veredicto_texto(p), _cobertura(p),
                        ", ".join(_fichas(p)), enlace_secop_ii(p.get("url")) or ""])
    return salida.getvalue()


def _csv_adjudicados(adjudicados: list[dict]) -> str:
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    w.writerow(["Nivel", "Proveedor", "Documento", "Tipo", "Correo", "Teléfono", "Entidad", "Departamento",
                "Objeto", "Valor", "Firma", "Catálogo", "Fichas sugeridas", "Enlace"])
    for c in adjudicados:
        w.writerow([c.get("nivel") or "", _suavizar(c.get("proveedor"), True), c.get("documento_proveedor") or "",
                    c.get("tipo_empresa") or "", c.get("correo") or "", c.get("telefono") or "",
                    _suavizar(c.get("entidad"), True), c.get("departamento") or "", _suavizar(c.get("objeto")),
                    "" if c.get("valor") in (None, "") else f"{float(c['valor']):.0f}",
                    (c.get("fecha_firma") or "")[:10], _veredicto_texto(c, adjudicado=True), ", ".join(_fichas(c)),
                    c.get("url") or ""])
    return salida.getvalue()


def consultar_colegios(db, ahora: datetime, dias: int = 7) -> list[dict]:
    """Compras de colegios por régimen especial (prioridad alta y media) publicadas en los últimos `dias`."""
    desde = (ahora - timedelta(days=dias)).isoformat(timespec="seconds")
    return db.leer("compras_colegios", {"select": "nit_entidad,entidad,departamento,precio_base",
                                        "nivel": "in.(alta,media)", "fecha_publicacion": f"gte.{desde}"})


def resumen_colegios(compras: list[dict], top: int = 3) -> dict:
    """Colegios distintos, valor total y los que más compraron."""
    por: dict[str, dict] = {}
    for c in compras:
        d = por.setdefault(c["nit_entidad"], {"entidad": c.get("entidad"), "departamento": c.get("departamento"),
                                              "valor": 0.0, "compras": 0})
        d["valor"] += float(c.get("precio_base") or 0)
        d["compras"] += 1
    grandes = sorted(por.values(), key=lambda d: -d["valor"])[:top]
    return {"colegios": len(por), "valor": sum(d["valor"] for d in por.values()), "top": grandes}


def _colegios_html(r: dict | None) -> str:
    if not r or not r["colegios"]:
        return ""
    top = " · ".join(f"{escape(_recortar(_suavizar(d['entidad'], True), 40))}"
                     + (f" ({escape(_suavizar(d['departamento'], True))})" if d.get("departamento") else "")
                     + f" <b>{_valor_corto(d['valor'])}</b>" for d in r["top"])
    return (f'<div style="margin-top:22px;padding:12px 14px;background:#f0fbfc;border-radius:8px;font-size:13px;'
            f'line-height:1.5;color:#374151"><b style="color:#111827">{r["colegios"]} colegios</b> compraron lo que '
            f'vende Tikariy esta semana, por <b style="color:#111827">{_valor_corto(r["valor"])}</b>. Compran directo, '
            f'sin proceso abierto: son para ofrecerles antes de la próxima.<br>Los que más: {top}.<br>'
            f'<span style="color:{GRIS}">Lista completa en el panel, sección Colegios.</span></div>')


def _colegios_texto(r: dict | None) -> list[str]:
    if not r or not r["colegios"]:
        return []
    top = "; ".join(f"{_suavizar(d['entidad'], True)} {_valor_corto(d['valor'])}" for d in r["top"])
    return [f"COLEGIOS: {r['colegios']} compraron lo que vende Tikariy esta semana ({_valor_corto(r['valor'])}). "
            f"Los que más: {top}.", ""]


def armar(nuevos: list[dict], pronto: list[dict], dias_urgente: int, ahora: datetime,
          maximo: int = 10, horas_ultima_ok: float | None = None,
          adjudicados: list[dict] | None = None, tope: float | None = None,
          colegios: dict | None = None) -> tuple[str, str, str, str, str]:
    """Devuelve (asunto, html, texto plano, csv de presentables, csv de adjudicados)."""
    presentables = ordenar_presentables(nuevos, pronto)
    adjudicados = ordenar_adjudicados(adjudicados or [])
    caido = horas_ultima_ok is None or horas_ultima_ok > HORAS_ALERTA
    asunto = (("ALERTA · " if caido else "") +
              f"Radar Tikariy · {len(presentables)} presentables ({len(pronto)} cierran pronto) · "
              f"{len(adjudicados)} adjudicados · {ahora:%d/%m/%Y}")
    salud = f"Última corrida OK: {_hace(horas_ultima_ok)}"
    color_salud = "#b91c1c;font-weight:bold" if caido else "#15803d"
    if caido:
        salud += ". El radar no está corriendo: revisa GitHub Actions."
    fecha = _fecha_larga(ahora)
    kpis = _kpis([(str(len(presentables)), "presentables", "#1d4ed8"),
                  (str(sum(p.get("veredicto") == "alto" for p in presentables)), "los tenemos en catálogo",
                   "#15803d"),
                  (str(len(pronto)), f"cierran en {dias_urgente} días o menos", "#b91c1c"),
                  (str(len(adjudicados)), "adjudicados", "#6d28d9")])
    tope_txt = f" de hasta {_valor_corto(tope)}" if tope else ""
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{ESTILO_MOVIL}</style></head><body style="margin:0;padding:20px 12px;background:#ffffff;color:#111827;
font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif"><div style="max-width:760px;margin:auto">
<div style="font-size:22px;font-weight:700">Radar Tikariy</div>
<div style="font-size:13px;color:{GRIS};margin-top:2px">{fecha}</div>
{kpis}
{_tablero(presentables, adjudicados, maximo, ahora, tope_txt)}
{_colegios_html(colegios)}
<div style="font-size:12px;color:#9ca3af;margin-top:28px;line-height:1.6;border-top:1px solid #e5e7eb;padding-top:12px">
Orden: prioridad alta primero; dentro de cada prioridad, lo que tenemos en el catálogo y luego los presentables que cierran antes y los adjudicados de mayor valor.<br>
Catálogo: cruce automático de los códigos UNSPSC y el objeto con las fichas de Tikariy; confirmar contra el anexo técnico.<br>
Documentos: pliego, anexos y adendas publicados en SECOP; se descargan desde el enlace del proceso.<br>
Fuentes: SECOP I y II, UNGM (portal de compras de la ONU: OIM, UNICEF, PNUD, FAO…) y OEI.<br>
La lista completa va en los dos Excel adjuntos.
<div style="color:{color_salud};margin-top:6px">{escape(salud)}</div></div>
</div></body></html>"""

    def bloque_p(filas: list[dict]) -> list[str]:
        out = [f"PRESENTABLES ({len(filas)})"]
        for p in filas[:maximo]:
            out.append(f"- [{(p.get('nivel') or 'baja').upper()}] {_recortar(_suavizar(p.get('nombre')), 90)}")
            detalle = [_cuando_cierra(p.get("fecha_cierre"), ahora)[0], _valor_corto(p.get("precio_base")),
                       _suavizar(p.get("entidad"), True), FUENTE.get(p.get("fuente") or "", ""), _docs(p)]
            out.append("  " + " · ".join(filter(None, detalle)))
            if _veredicto_texto(p):
                out.append("  Catálogo: " + " · ".join(filter(None, [_veredicto_texto(p), ", ".join(_fichas(p))])))
            if p.get("fuente") == "secop2" and p.get("referencia"):
                out.append(f"  Referencia en SECOP II: {p['referencia']}")
            out.append(f"  {enlace_secop_ii(p.get('url')) or ''}")
        if len(filas) > maximo:
            out.append(f"+ {len(filas) - maximo} más en el Excel de presentables")
        return out + [""]

    def bloque_a(filas: list[dict]) -> list[str]:
        out = [f"ADJUDICADOS ({len(filas)})"]
        for c in filas[:maximo]:
            out.append(f"- [{(c.get('nivel') or 'baja').upper()}] {_recortar(_suavizar(c.get('proveedor'), True), 60)}"
                       f" · ganó {_valor_corto(c.get('valor'))} con {_recortar(_suavizar(c.get('entidad'), True), 40)}")
            out.append(f"  {_recortar(_suavizar(c.get('objeto')), 90)}")
            if _veredicto_texto(c, True):
                out.append("  Catálogo: " + " · ".join(filter(None, [_veredicto_texto(c, True), ", ".join(_fichas(c))])))
            out.append("  " + (" · ".join(filter(None, [c.get("correo"), c.get("telefono")])) or "sin datos de contacto"))
        if len(filas) > maximo:
            out.append(f"+ {len(filas) - maximo} más en el Excel de adjudicados")
        return out + [""]

    texto = "\n".join([f"Radar Tikariy · {fecha}",
                       f"{len(presentables)} presentables ({len(pronto)} cierran pronto) · {len(adjudicados)} adjudicados",
                       ""] + bloque_p(presentables) + bloque_a(adjudicados) + _colegios_texto(colegios) + [salud])
    return asunto, html, texto, _csv(nuevos, pronto), _csv_adjudicados(adjudicados)


def enviar(asunto: str, html: str, texto: str, adjuntos: list[tuple[str, str]] | None = None) -> None:
    """`adjuntos`: lista de (nombre de archivo, contenido CSV)."""
    usuario = os.environ["SMTP_USER"]
    para = [c.strip() for c in os.environ["BOLETIN_PARA"].split(",") if c.strip()]
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = os.getenv("BOLETIN_DE") or usuario
    msg["To"] = ", ".join(para)
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")
    for nombre, contenido in adjuntos or []:
        msg.add_attachment(contenido.encode("utf-8-sig"), maintype="text", subtype="csv", filename=nombre)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT") or 587), timeout=60) as s:
        s.starttls()
        s.login(usuario, os.environ["SMTP_PASSWORD"])
        s.send_message(msg)
    log.info("Boletín enviado a %s destinatario(s)", len(para))


def vigilar(db) -> int:
    """Revisa que el bot siga vivo y avisa por correo si lleva más de 6 h sin una corrida exitosa."""
    repo = os.getenv("GITHUB_REPOSITORY")
    acciones = f"{os.getenv('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions" if repo else ""
    ahora_utc = datetime.now(timezone.utc)
    try:
        horas = horas_desde(db.ultima_corrida_ok(), ahora_utc)
    except Exception as e:  # Supabase caído o pausado: también hay que avisar
        log.exception("No se pudo consultar Supabase")
        detalle = f"No se pudo consultar Supabase ({str(e)[:300]}). Puede que el proyecto esté pausado."
        horas = None
    else:
        detalle = (f"La última corrida exitosa del radar fue {_hace(horas)}." if horas is not None
                   else "No hay ninguna corrida exitosa registrada.")
    log.info("Vigilancia: %s", detalle)
    if not debe_alertar(horas, ahora_utc.hour):
        return 0
    pasos = ("Revisa la pestaña Actions del repositorio (corridas fallidas o que no arrancaron) "
             "y que el proyecto de Supabase no esté pausado.")
    html = (f'<div style="font-family:Segoe UI,Arial,sans-serif;max-width:560px">'
            f'<h2 style="color:#cf222e;margin:0 0 8px">El Radar Tikariy no está corriendo</h2>'
            f'<p>{escape(detalle)}</p><p>{escape(pasos)}</p>'
            + (f'<p><a href="{escape(acciones)}">Abrir GitHub Actions</a></p>' if acciones else "") + "</div>")
    enviar("ALERTA · Radar Tikariy sin corridas exitosas", html, f"{detalle}\n{pasos}\n{acciones}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Boletín diario del Radar Tikariy")
    ap.add_argument("--niveles", default="alta,media", help="Niveles a incluir (alta,media,baja)")
    ap.add_argument("--max", type=int, default=10, help="Tarjetas por sección (el resto va en los Excel)")
    ap.add_argument("--vista-previa", help="Escribir el HTML en esta ruta y no enviar")
    ap.add_argument("--vigilar", action="store_true", help="Solo revisar la salud del bot y alertar si hace falta")
    ap.add_argument("--prueba", action="store_true",
                    help="Correo de prueba: asunto con [PRUEBA], trae toda la bandeja y los adjudicados de los "
                         "últimos 7 días, y no marca nada como notificado")
    ap.add_argument("--forzar", action="store_true", help="Enviar aunque ya haya salido el boletín de hoy")
    ap.add_argument("--perfil", default=str(RAIZ / "config" / "perfil.yaml"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    from radar.supabase_db import Supabase
    db = Supabase()
    if args.vigilar:
        return vigilar(db)
    perfil = yaml.safe_load(Path(args.perfil).read_text(encoding="utf-8"))
    dias = perfil["cierre"]["dias_urgente"]
    ahora = ahora_colombia()
    real = not (args.prueba or args.vista_previa)
    if real and not args.forzar and ya_salio_hoy(db.ultima_corrida_ok("boletin"), ahora.date()):
        log.info("El boletín de hoy ya salió: no se envía otro (usa --forzar para mandarlo igual)")
        return 0
    niveles = [n.strip() for n in args.niveles.split(",") if n.strip()]
    nuevos, pronto = consultar(db, dias, niveles, ahora, solo_nuevos=not args.prueba)
    adjudicados = consultar_adjudicados(db, niveles, ahora - timedelta(days=7) if args.prueba else None)
    try:
        colegios = resumen_colegios(consultar_colegios(db, ahora))
    except Exception:            # sin esto el boletín igual sale
        log.exception("No se pudieron leer las compras de colegios")
        colegios = None
    horas = horas_desde(db.ultima_corrida_ok(), datetime.now(timezone.utc))
    asunto, html, texto, csv_p, csv_a = armar(nuevos, pronto, dias, ahora, args.max, horas, adjudicados,
                                              tope=max(perfil["cuantia"]["maximo"], perfil["cuantia"].get("maximo_sin_rup", 0)),
                                              colegios=colegios)
    adjuntos = [(f"presentables_{ahora:%Y-%m-%d}.csv", csv_p), (f"adjudicados_{ahora:%Y-%m-%d}.csv", csv_a)]
    if args.prueba:
        asunto = "[PRUEBA] " + asunto
    log.info(asunto)

    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"## Boletín\n{asunto}\n")
    if args.vista_previa:
        ruta = Path(args.vista_previa)
        ruta.write_text(html, encoding="utf-8")
        for nombre, contenido in adjuntos:
            ruta.with_name(nombre).write_text(contenido, encoding="utf-8-sig", newline="")
        log.info("Vista previa en %s (y los CSV junto a ella)", ruta)
        return 0
    if args.prueba:
        enviar(asunto, html, texto, adjuntos)
        log.info("Correo de prueba: no se marca nada como notificado")
        return 0
    corrida = db.iniciar_corrida(ahora, perfil_version(args.perfil), tipo="boletin")
    try:
        enviar(asunto, html, texto, adjuntos)
    except Exception as e:
        db.cerrar_corrida(corrida, "error", error=str(e)[:500])
        raise
    sin_notificar = [p["id"] for p in nuevos + pronto if not p.get("notificado")]
    db.marcar_notificados(sin_notificar)
    contratos = [c["id"] for c in adjudicados]
    db.marcar_notificados(contratos, tabla="contratos")
    log.info("Marcados como notificados: %s procesos, %s contratos", len(sin_notificar), len(contratos))
    db.cerrar_corrida(corrida, "ok", {"presentables": len(nuevos), "cierran_pronto": len(pronto),
                                      "adjudicados": len(adjudicados)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
