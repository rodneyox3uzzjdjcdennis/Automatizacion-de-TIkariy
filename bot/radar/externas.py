"""Fuentes de contratación fuera de SECOP (ver config/fuentes_externas.yaml).

Cada lector devuelve registros con la misma forma que secop.normalizar_secop_ii, así entran por el
mismo camino (filtro, cotejo, procesos/analisis, panel y boletín) y solo cambia `fuente`:
  · ungm: portal de compras de la ONU, avisos activos con Colombia como país beneficiario
          (OIM, UNICEF, PNUD, FAO…). Cubre también lo que UNICEF y PNUD publican.
  · oei:  licitaciones y convocatorias de la OEI, oficina de Colombia.
No publican el precio: va en 0 y el filtro lo marca "sin precio publicado".
Solo se usan páginas públicas, como las ve un navegador; no se salta ningún bloqueo.
"""
from __future__ import annotations

import html
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any

import requests

log = logging.getLogger(__name__)

AGENTE = "Mozilla/5.0 (compatible; RadarTikariy/1.0)"
PAUSA = 1.0                               # segundos entre peticiones a un mismo sitio
COLOMBIA_UTC = -5

UNGM = "https://www.ungm.org"
UNGM_COLOMBIA = "2336"                    # id de Colombia en el selector de países de UNGM
OEI_LISTA = "https://oei.int/licitaciones-y-convocatorias/"

# Agencias de UNGM con su nombre en español (en minúsculas y mayúsculas: el boletín no las "suaviza").
AGENCIAS_UNGM = {
    "UNDP": "PNUD (Programa de la ONU para el Desarrollo)",
    "IOM": "OIM (Organización Internacional para las Migraciones)",
    "UNICEF": "UNICEF (Fondo de la ONU para la Infancia)",
    "FAO": "FAO (Organización de la ONU para la Alimentación)",
    "UN Secretariat": "Secretaría de la ONU",
    "ILO": "OIT (Organización Internacional del Trabajo)",
    "UNOPS": "UNOPS (Oficina de la ONU de Servicios para Proyectos)",
    "WFP": "PMA (Programa Mundial de Alimentos)",
    "UNFPA": "UNFPA (Fondo de Población de la ONU)",
    "UN-Women": "ONU Mujeres",
    "UN Women": "ONU Mujeres",
    "UNHCR": "ACNUR (Agencia de la ONU para los Refugiados)",
    "PAHO": "OPS (Organización Panamericana de la Salud)",
    "WHO": "OMS (Organización Mundial de la Salud)",
    "UNESCO": "UNESCO (Organización de la ONU para la Educación)",
    "UPU": "UPU (Unión Postal Universal)",
}

# Tipos de aviso de UNGM, en español para el boletín y el panel.
TIPOS_UNGM = {
    "request for quotation": "Solicitud de cotización",
    "invitation to bid": "Invitación a licitar",
    "request for proposal": "Solicitud de propuestas",
    "request for eoi": "Manifestación de interés",
    "request for information": "Solicitud de información",
    "call for individual consultants": "Convocatoria de consultores",
    "grant support-call for proposal": "Convocatoria de subvenciones",
    "pre-bid notice": "Aviso previo",
}

MESES_EN = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MESES_ES = {m: i for i, m in enumerate(
    ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"], 1)}


def _sesion() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = AGENTE
    return s


def _pedir(s: requests.Session, metodo: str, url: str, intentos: int = 3, **kw) -> requests.Response:
    """Petición con reintento si el sitio pide calma (429) o falla un momento (5xx)."""
    for intento in range(intentos):
        r = s.request(metodo, url, timeout=60, **kw)
        if r.status_code not in (429, 500, 502, 503, 504) or intento == intentos - 1:
            r.raise_for_status()
            return r
        espera = min(int(r.headers.get("Retry-After", "0") or 0) or 20 * (intento + 1), 120)
        log.warning("%s respondió %s; reintento en %s s", url, r.status_code, espera)
        time.sleep(espera)
    raise RuntimeError("inalcanzable")


def _texto(fragmento: str) -> str:
    """HTML a texto plano de una línea."""
    sin = re.sub(r"<script.*?</script>|<style.*?</style>", " ", fragmento, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", sin))).strip()


def _registro(fuente: str, id_aviso: str, **campos: Any) -> dict:
    """Registro con la forma de los de SECOP y los campos NOT NULL de `procesos` llenos."""
    hoy = datetime.now().replace(microsecond=0).isoformat()
    base = {
        "clave": f"{fuente}:{id_aviso}", "fuente": fuente, "id_proceso": id_aviso, "id_portafolio": None,
        "referencia": id_aviso, "entidad": None, "nit_entidad": None, "departamento": None, "ciudad": None,
        "orden_entidad": None, "nombre": None, "descripcion": None, "modalidad": "Convocatoria",
        "tipo_contrato": None, "estado": "Publicado", "fase": None, "precio_base": 0,
        "fecha_publicacion": hoy, "fecha_ultima_publicacion": hoy, "fecha_cierre": None,
        "unspsc_principal": None, "unspsc_adicionales": [], "url": None,
        "proveedores_interesados": None, "respuestas": None, "adjudicado": False,
        "proveedor_adjudicado": None, "valor_adjudicado": None,
    }
    base.update({k: v for k, v in campos.items() if v not in (None, "")})
    base["fecha_ultima_publicacion"] = base["fecha_publicacion"]
    return base


# ---------------------------------------------------------------------------------------------
# UNGM
# ---------------------------------------------------------------------------------------------
def fecha_ungm(texto: str | None) -> str | None:
    """'22-Dec-2026 23:29 (GMT 0.00)' o '11-Dec-2026' → ISO en hora Colombia."""
    if not texto:
        return None
    m = re.search(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})(?:\s+(\d{1,2}):(\d{2}))?(?:\s*\(GMT\s*([+-]?\d+(?:\.\d+)?)\))?", texto)
    if not m or m.group(2).lower() not in MESES_EN:
        return None
    dia, mes, anio = int(m.group(1)), MESES_EN[m.group(2).lower()], int(m.group(3))
    if not m.group(4):
        return datetime(anio, mes, dia).isoformat()
    dt = datetime(anio, mes, dia, int(m.group(4)), int(m.group(5)))
    gmt = float(m.group(6) or 0)
    return (dt - timedelta(hours=gmt) + timedelta(hours=COLOMBIA_UTC)).isoformat()


def tipo_ungm(tipo: str | None) -> str:
    t = (tipo or "").strip()
    if not t or t.lower() == "not set":
        return "Convocatoria"
    return TIPOS_UNGM.get(t.lower(), t)


def filas_ungm(respuesta: str) -> list[dict]:
    """Lee las filas de la respuesta de /Public/Notice/Search. Celdas, en orden: opciones, título,
    cierre, publicación, agencia, tipo, referencia y país."""
    filas = []
    for bloque in re.split(r'(?=<div role="row"[^>]*data-noticeid=")', respuesta)[1:]:
        id_aviso = re.search(r'data-noticeid="(\d+)"', bloque).group(1)
        celdas = [_texto(c) for c in re.split(r'<div role="cell"', bloque)[1:]]
        celdas = [re.sub(r"^[^>]*>\s*", "", c) for c in celdas]        # quita el resto de la etiqueta
        if len(celdas) < 8:
            continue
        titulo = celdas[1].replace("Open in a new window", "").strip()
        cierre = re.sub(r"\s+\d+\.\d+$", "", celdas[2])                  # quita los días restantes
        filas.append({"id": id_aviso, "titulo": titulo, "cierre": cierre, "publicado": celdas[3],
                      "agencia": celdas[4], "tipo": celdas[5], "referencia": celdas[6], "pais": celdas[7]})
    return filas


def detalle_ungm(pagina: str, unspsc: str = "") -> dict:
    """Descripción de /Public/Notice/{id} y códigos de /Public/Notice/Unspscs/{id}."""
    m = re.search(r'<div class="title">Description</div>\s*<div>(.*?)</div>', pagina, re.S)
    descripcion = _texto(m.group(1)) if m else None
    # El árbol trae también los niveles de arriba (segmento y familia): se dejan clases y productos.
    codigos = [c for c in dict.fromkeys(re.findall(r"\b(\d{8})\b", unspsc)) if not c.endswith("0000")]
    return {"descripcion": descripcion, "unspsc": codigos}


def leer_ungm(existentes: set[tuple[str, str]] | None = None, desde: datetime | None = None,
              max_paginas: int = 30) -> list[dict]:
    """Avisos activos de UNGM con Colombia como país beneficiario. El detalle (descripción y UNSPSC)
    cuesta dos peticiones por aviso: solo se pide para los publicados desde `desde` (menos un día) que
    aún no están en la base. Los demás se evalúan con el título, como en la lista de UNGM."""
    s = _sesion()
    portada = _pedir(s, "GET", f"{UNGM}/Public/Notice")
    token = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', portada.text)
    cabeceras = {"RequestVerificationToken": token.group(1)} if token else {}
    filas: list[dict] = []
    for pagina in range(max_paginas):
        opciones = {"PageIndex": pagina, "PageSize": 15, "Title": "", "Description": "", "Reference": "",
                    "PublishedFrom": "", "PublishedTo": "", "DeadlineFrom": "", "DeadlineTo": "",
                    "Countries": [UNGM_COLOMBIA], "Agencies": [], "UNSPSCs": [], "NoticeTypes": [],
                    "SortField": "DatePublished", "SortAscending": False, "isPicker": False,
                    "IsSustainable": False, "IsActive": True, "NoticeDisplayType": None,
                    "NoticeSearchTotalLabelId": "noticeSearchTotal", "TypeOfCompetitions": []}
        r = _pedir(s, "POST", f"{UNGM}/Public/Notice/Search", json=opciones, headers=cabeceras)
        nuevas = filas_ungm(r.text)
        if not nuevas:
            break
        filas.extend(nuevas)
        time.sleep(PAUSA)
    existentes = existentes or set()
    corte = (desde - timedelta(days=1)).isoformat() if desde else ""
    registros = []
    for f in {f["id"]: f for f in filas}.values():
        extra = {"descripcion": None, "unspsc": []}
        if ("ungm", f["id"]) not in existentes and (fecha_ungm(f["publicado"]) or "9") >= corte:
            try:
                det = _pedir(s, "GET", f"{UNGM}/Public/Notice/{f['id']}").text
                cod = _pedir(s, "GET", f"{UNGM}/Public/Notice/Unspscs/{f['id']}").text
                extra = detalle_ungm(det, cod)
            except requests.RequestException as e:      # sin detalle igual sirve el título
                log.warning("UNGM: no se pudo leer el detalle de %s: %s", f["id"], e)
            time.sleep(PAUSA)
        registros.append(_registro(
            "ungm", f["id"], referencia=f["referencia"] or f["id"], entidad=AGENCIAS_UNGM.get(f["agencia"], f["agencia"]),
            nombre=f["titulo"],
            descripcion=extra["descripcion"], modalidad=tipo_ungm(f["tipo"]),
            fecha_publicacion=fecha_ungm(f["publicado"]), fecha_cierre=fecha_ungm(f["cierre"]),
            unspsc_principal=(extra["unspsc"] or [None])[0], unspsc_adicionales=extra["unspsc"][1:20],
            url=f"{UNGM}/Public/Notice/{f['id']}", raw=f | {"descripcion": extra["descripcion"]}))
    return registros


# ---------------------------------------------------------------------------------------------
# OEI
# ---------------------------------------------------------------------------------------------
def fecha_oei(texto: str | None) -> str | None:
    """'14 Dic. 2026 · 23:59 (Hora COL)' → ISO (ya viene en hora Colombia)."""
    m = re.search(r"(\d{1,2})\s+([A-Za-zé]{3})\.?\s+(\d{4})(?:\s*·\s*(\d{1,2}):(\d{2}))?", texto or "")
    if not m or m.group(2).lower() not in MESES_ES:
        return None
    return datetime(int(m.group(3)), MESES_ES[m.group(2).lower()], int(m.group(1)),
                    int(m.group(4) or 0), int(m.group(5) or 0)).isoformat()


def filas_oei(pagina: str) -> list[dict]:
    """Convocatorias de la oficina de Colombia que siguen recibiendo propuestas."""
    filas = []
    patron = (r'<a href="(https://oei\.int/oficinas/colombia/contrataciones/[^"]+)"[^>]*data-id="(\d+)"'
              r'[^>]*data-title="([^"]*)"[^>]*>(.*?)</a>')
    for url, id_aviso, titulo, cuerpo in re.findall(patron, pagina, re.S):
        texto = _texto(cuerpo)
        m = re.search(r"Ref\.\s*(.*?)\s*·\s*(.+)$", texto)
        referencia, estado = (m.group(1), m.group(2)) if m else (None, "")
        if "presenta" not in estado.lower():         # adjudicadas, desiertas o en evaluación: ya no
            continue
        filas.append({"id": id_aviso, "url": url, "titulo": html.unescape(titulo).strip("“” "),
                      "cierre": texto, "referencia": referencia, "estado": estado})
    return filas


def leer_oei(existentes: set[tuple[str, str]] | None = None, desde: datetime | None = None) -> list[dict]:
    r = _pedir(_sesion(), "GET", OEI_LISTA)
    return [_registro("oei", f["id"], referencia=f["referencia"] or f["id"], entidad="OEI Colombia",
                      nombre=f["titulo"], modalidad="Convocatoria OEI", fecha_cierre=fecha_oei(f["cierre"]),
                      url=f["url"], raw=f)
            for f in filas_oei(r.text)]


LECTORES = {"ungm": leer_ungm, "oei": leer_oei}
