"""Lectura de SECOP I y SECOP II desde datos abiertos (API Socrata de datos.gov.co).

Datasets (confirmados el 2026-12-01 y 2026-12-03):
  SECOP II – Procesos de Contratación: p6dx-8zbt (actualización diaria)
  SECOP I  – Procesos de Compra Pública: f789-7hwg (actualización diaria)
  SECOP II – Contratos Electrónicos: jbjy-vk9h (adjudicados; ~3 días de rezago)
  SECOP II – Proveedores Registrados: qmzu-gj57 (correo, teléfono, dirección del proveedor)
  SECOP II – Archivos Descarga Histórico 2026: dmgg-8hin (documentos de cada proceso)
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import datetime
from typing import Any, Iterator

import requests

log = logging.getLogger(__name__)

BASE = "https://www.datos.gov.co/resource"
DATASET_SECOP_II = "p6dx-8zbt"
DATASET_SECOP_I = "f789-7hwg"
DATASET_CONTRATOS = "jbjy-vk9h"
DATASET_PROVEEDORES = "qmzu-gj57"
DATASET_DOCUMENTOS = "dmgg-8hin"     # cambia cada año: "Archivos Descarga Historico 2027" tendrá otro id
PAGINA = 1000

# Estados de SECOP I en los que todavía se puede participar
ESTADOS_ABIERTOS_SECOP_I = (
    "Convocado",
    "Publicación para manifestaciones de interés",
    "Expresión de Interés",
    "Lista Corta",
)


# ---------------------------------------------------------------------------
# Cliente Socrata
# ---------------------------------------------------------------------------
# datos.gov.co a veces responde 500/503 por uno o dos minutos: se espera hasta unos 4 min.
INTENTOS = 6
ESPERAS = (5, 15, 30, 60, 90)


def _soql_lista(valores: list[str] | tuple[str, ...]) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in valores)


def _fecha_soql(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def consultar(dataset: str, where: str, orden: str, sesion: requests.Session | None = None,
              max_registros: int | None = None, pagina: int = PAGINA) -> Iterator[dict[str, Any]]:
    """Recorre todas las páginas de una consulta SoQL."""
    sesion = sesion or requests.Session()
    token = os.getenv("SOCRATA_APP_TOKEN")
    headers = {"X-App-Token": token} if token else {}
    offset = 0
    leidos = 0
    while True:
        params = {"$where": where, "$order": orden, "$limit": pagina, "$offset": offset}
        for intento in range(INTENTOS):
            try:
                r = sesion.get(f"{BASE}/{dataset}.json", params=params, headers=headers, timeout=90)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                filas = r.json()
                break
            except (requests.RequestException, ValueError) as e:
                espera = ESPERAS[min(intento, len(ESPERAS) - 1)]
                log.warning("Fallo consultando %s (offset %s): %s. Reintento en %ss", dataset, offset, e, espera)
                time.sleep(espera)
        else:
            raise RuntimeError(f"No se pudo consultar {dataset} tras {INTENTOS} intentos")

        for fila in filas:
            yield fila
            leidos += 1
            if max_registros and leidos >= max_registros:
                return
        if len(filas) < pagina:
            return
        offset += pagina


def leer_secop_ii(desde: datetime, excluir_modalidades: list[str], **kw) -> Iterator[dict]:
    where = f"fecha_de_ultima_publicaci >= '{_fecha_soql(desde)}'"
    if excluir_modalidades:
        where += f" AND modalidad_de_contratacion not in ({_soql_lista(excluir_modalidades)})"
    return consultar(DATASET_SECOP_II, where, "fecha_de_ultima_publicaci, id_del_proceso", **kw)


def ultima_publicacion_secop_ii(**kw) -> str | None:
    """Fecha del registro más reciente que tiene el dataset de SECOP II (ISO, hora Colombia).
    Sirve para notar cuando datos.gov.co deja de publicar y para no perder lo que publique tarde."""
    filas = list(consultar(DATASET_SECOP_II, "fecha_de_ultima_publicaci IS NOT NULL",
                           "fecha_de_ultima_publicaci DESC", max_registros=1, pagina=1, **kw))
    return _fecha(filas[0].get("fecha_de_ultima_publicaci")) if filas else None


def leer_secop_i(desde: datetime, **kw) -> Iterator[dict]:
    # SECOP I solo trae fechas por día: se consulta desde el inicio del día.
    dia = desde.strftime("%Y-%m-%dT00:00:00")
    where = (f"ultima_actualizacion >= '{dia}' "
             f"AND estado_del_proceso in ({_soql_lista(ESTADOS_ABIERTOS_SECOP_I)}) "
             f"AND modalidad_de_contratacion not like '%Directa%'")
    return consultar(DATASET_SECOP_I, where, "ultima_actualizacion, uid", **kw)


def leer_por_id(fuente: str, ids: list[str], lote: int = 100, **kw) -> Iterator[dict]:
    """Vuelve a consultar procesos puntuales por su ID, sin filtro de estado ni de fecha,
    para enterarse de cancelaciones, adendas o cambios de estado."""
    dataset, campo, orden = ((DATASET_SECOP_II, "id_del_proceso", "fecha_de_ultima_publicaci, id_del_proceso")
                             if fuente == "secop2" else (DATASET_SECOP_I, "uid", "ultima_actualizacion, uid"))
    for i in range(0, len(ids), lote):
        yield from consultar(dataset, f"{campo} in ({_soql_lista(ids[i:i + lote])})", orden, **kw)


def enlace_publico(url: str | None) -> bool:
    """El enlace lleva a la ficha pública del proceso (y no a la página de inicio de sesión de SECOP II)."""
    return bool(url) and "noticeUID=" in url


def enlace_secop_ii(url: str | None) -> str | None:
    """Deja el enlace de SECOP II en la forma que usa su buscador público. datos.gov.co trae muchos con
    isModal=true&asPopupView=true (la vista de ventana emergente), que abiertos sueltos terminan en la
    página de búsqueda."""
    m = re.search(r"noticeUID=(CO1\.NTC\.\d+)", url or "")
    if not m:
        return url
    return ("https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index"
            f"?noticeUID={m.group(1)}&isFromPublicArea=True&isModal=False")


def reparar_enlaces(registros: list[dict], **kw) -> int:
    """datos.gov.co trae en algunas filas de SECOP II el enlace de inicio de sesión
    (community.secop.gov.co/STS/Users/Login/Index) en vez del proceso: al darle clic se abre el portal
    y no el caso. Otra fila del mismo portafolio (otra fase) sí suele traer el enlace con noticeUID.
    Lo busca primero entre lo leído y luego en el dataset. Cambia los registros en el sitio; devuelve
    cuántos arregló."""
    malos = [r for r in registros if r.get("fuente") == "secop2" and not enlace_publico(r.get("url"))
             and r.get("id_portafolio")]
    if not malos:
        return 0
    buenos = {r["id_portafolio"]: r["url"] for r in registros
              if r.get("fuente") == "secop2" and r.get("id_portafolio") and enlace_publico(r.get("url"))}
    faltan = sorted({r["id_portafolio"] for r in malos} - buenos.keys())
    for i in range(0, len(faltan), 100):
        where = f"id_del_portafolio in ({_soql_lista(faltan[i:i + 100])})"
        try:
            for f in consultar(DATASET_SECOP_II, where, "id_del_portafolio", **kw):
                url = enlace_secop_ii(_txt(f.get("urlproceso")))
                if enlace_publico(url):
                    buenos.setdefault(f["id_del_portafolio"], url)
        except Exception as e:      # sin esto el radar sigue: el enlace queda como venía
            log.warning("No se pudieron reparar enlaces de SECOP II: %s", e)
            break
    arreglados = 0
    for r in malos:
        if r["id_portafolio"] in buenos:
            r["url"] = buenos[r["id_portafolio"]]
            arreglados += 1
    return arreglados


def leer_contratos(desde_actualizacion: datetime, desde_firma: datetime, tipos: list[str], **kw) -> Iterator[dict]:
    """Contratos de SECOP II firmados desde `desde_firma` que son nuevos o cambiaron desde `desde_actualizacion`.
    Ojo: ~93 % de los contratos no trae `ultima_actualizacion` (nunca se modificaron): para esos cuenta la firma.
    `tipos` limita el tipo de contrato (fuera prestación de servicios, obra, etc.) para bajar el volumen."""
    act = _fecha_soql(desde_actualizacion)
    where = (f"fecha_de_firma >= '{_fecha_soql(desde_firma)}' "
             f"AND (ultima_actualizacion >= '{act}' OR (ultima_actualizacion is null AND fecha_de_firma >= '{act}'))")
    if tipos:
        where += f" AND tipo_de_contrato in ({_soql_lista(tipos)})"
    return consultar(DATASET_CONTRATOS, where, "fecha_de_firma, id_contrato", **kw)


def leer_proveedores(codigos: list[str], lote: int = 100, **kw) -> Iterator[dict]:
    for i in range(0, len(codigos), lote):
        yield from consultar(DATASET_PROVEEDORES, f"codigo in ({_soql_lista(codigos[i:i + lote])})", "codigo", **kw)


def leer_documentos(portafolios: list[str], lote: int = 50, **kw) -> Iterator[dict]:
    """Documentos publicados de los procesos (por su CO1.BDOS)."""
    for i in range(0, len(portafolios), lote):
        yield from consultar(DATASET_DOCUMENTOS, f"proceso in ({_soql_lista(portafolios[i:i + lote])})",
                             "proceso, id_documento", **kw)


# ---------------------------------------------------------------------------
# Normalización a la tabla `procesos`
# ---------------------------------------------------------------------------
_NO_DEFINIDO = {"", "no definido", "no definida", "unspecified", "sin adjudicar", "no adjudicado", "n/a",
                "no provisto", "no aplica"}


def _txt(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, dict):
        v = v.get("url")
    s = str(v).strip()
    return None if s.lower() in _NO_DEFINIDO else s


def _num(v: Any) -> float | None:
    s = _txt(v)
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _int(v: Any) -> int | None:
    n = _num(v)
    return int(n) if n is not None else None


def _fecha(v: Any) -> str | None:
    s = _txt(v)
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "")).isoformat(timespec="seconds")
    except ValueError:
        return None


def unspsc(codigo: Any) -> str | None:
    """'V1.85101604' → '85101604'; '81000000' → '81000000'."""
    s = _txt(codigo)
    if not s:
        return None
    digitos = re.sub(r"^V1\.?", "", s.upper())
    digitos = re.sub(r"\D", "", digitos)
    return digitos[:8] if len(digitos) >= 4 else None


def unspsc_lista(valor: Any) -> list[str]:
    s = _txt(valor)
    if not s:
        return []
    codigos = (unspsc(p) for p in re.split(r"[,;\s]+", s))
    return sorted({c for c in codigos if c})


def normalizar_secop_ii(f: dict) -> dict:
    return {
        "clave": f"secop2:{f.get('id_del_proceso')}",
        "fuente": "secop2",
        "id_proceso": f.get("id_del_proceso"),
        "id_portafolio": _txt(f.get("id_del_portafolio")),
        "referencia": _txt(f.get("referencia_del_proceso")),
        "entidad": _txt(f.get("entidad")),
        "nit_entidad": _txt(f.get("nit_entidad")),
        "departamento": _txt(f.get("departamento_entidad")),
        "ciudad": _txt(f.get("ciudad_entidad")),
        "orden_entidad": _txt(f.get("ordenentidad")),
        "nombre": _txt(f.get("nombre_del_procedimiento")),
        "descripcion": _txt(f.get("descripci_n_del_procedimiento")),
        "modalidad": _txt(f.get("modalidad_de_contratacion")),
        "tipo_contrato": _txt(f.get("tipo_de_contrato")),
        "estado": _txt(f.get("estado_del_procedimiento")),
        "fase": _txt(f.get("fase")),
        "precio_base": _num(f.get("precio_base")),
        "fecha_publicacion": _fecha(f.get("fecha_de_publicacion_del")),
        "fecha_ultima_publicacion": _fecha(f.get("fecha_de_ultima_publicaci")),
        "fecha_cierre": _fecha(f.get("fecha_de_recepcion_de")),
        "unspsc_principal": unspsc(f.get("codigo_principal_de_categoria")),
        "unspsc_adicionales": unspsc_lista(f.get("categorias_adicionales")),
        "url": enlace_secop_ii(_txt(f.get("urlproceso"))),
        "proveedores_interesados": _int(f.get("proveedores_que_manifestaron")),
        "respuestas": _int(f.get("respuestas_al_procedimiento")),
        "adjudicado": str(f.get("adjudicado", "")).strip().lower() == "si",
        "proveedor_adjudicado": _txt(f.get("nombre_del_proveedor")),
        "valor_adjudicado": _num(f.get("valor_total_adjudicacion")) or None,
    }


def normalizar_secop_i(f: dict) -> dict:
    clase = _txt(f.get("id_clase"))
    principal = unspsc((clase + "00") if clase and len(clase) == 6 else f.get("id_objeto_a_contratar"))
    detalle = _txt(f.get("detalle_del_objeto_a_contratar"))
    return {
        "clave": f"secop1:{f.get('uid')}",
        "fuente": "secop1",
        "id_proceso": f.get("uid"),
        "id_portafolio": None,
        "referencia": _txt(f.get("numero_de_proceso")),
        "entidad": _txt(f.get("nombre_entidad")),
        "nit_entidad": _txt(f.get("nit_de_la_entidad")),
        "departamento": _txt(f.get("departamento_entidad")),
        "ciudad": _txt(f.get("municipio_entidad")),
        "orden_entidad": _txt(f.get("orden_entidad")),
        "nombre": detalle,
        "descripcion": detalle,
        "modalidad": _txt(f.get("modalidad_de_contratacion")),
        "tipo_contrato": _txt(f.get("tipo_de_contrato")),
        "estado": _txt(f.get("estado_del_proceso")),
        "fase": None,
        "precio_base": _num(f.get("cuantia_proceso")),
        "fecha_publicacion": _fecha(f.get("fecha_de_cargue_en_el_secop")),
        "fecha_ultima_publicacion": _fecha(f.get("ultima_actualizacion")),
        "fecha_cierre": None,  # SECOP I no publica la fecha de cierre en datos abiertos
        "unspsc_principal": principal,
        "unspsc_adicionales": [],
        "url": _txt(f.get("ruta_proceso_en_secop_i")),
        "proveedores_interesados": None,
        "respuestas": None,
        "adjudicado": False,
        "proveedor_adjudicado": None,
        "valor_adjudicado": None,
    }


# ---------------------------------------------------------------------------
# Normalización de contratos, proveedores y documentos (SECOP II)
# ---------------------------------------------------------------------------
def _si(v: Any) -> bool | None:
    s = _txt(v)
    return None if s is None else s.lower() in ("si", "sí")


def normalizar_contrato(f: dict) -> dict:
    objeto = _txt(f.get("objeto_del_contrato")) or _txt(f.get("descripcion_del_proceso"))
    return {
        "fuente": "secop2",
        "id_contrato": f.get("id_contrato"),
        "id_portafolio": _txt(f.get("proceso_de_compra")),
        "proveedor_codigo": _txt(f.get("codigo_proveedor")),     # no va a la tabla: sirve para enlazar
        "proveedor_nombre": _txt(f.get("proveedor_adjudicado")),
        "proveedor_documento": _txt(f.get("documento_proveedor")),
        "entidad": _txt(f.get("nombre_entidad")),
        "nit_entidad": _txt(f.get("nit_entidad")),
        "departamento": _txt(f.get("departamento")),
        "ciudad": _txt(f.get("ciudad")),
        "objeto": objeto,
        "descripcion": _txt(f.get("descripcion_del_proceso")),
        "modalidad": _txt(f.get("modalidad_de_contratacion")),
        "tipo_contrato": _txt(f.get("tipo_de_contrato")),
        "estado": _txt(f.get("estado_contrato")),
        "valor": _num(f.get("valor_del_contrato")),
        "fecha_firma": _fecha(f.get("fecha_de_firma")),
        "fecha_inicio": _fecha(f.get("fecha_de_inicio_del_contrato")),
        "fecha_fin": _fecha(f.get("fecha_de_fin_del_contrato")),
        "unspsc_principal": unspsc(f.get("codigo_de_categoria_principal")),
        "url": enlace_secop_ii(_txt(f.get("urlproceso"))),
    }


def normalizar_proveedor(f: dict) -> dict:
    return {
        "fuente": "secop2",
        "codigo": f.get("codigo"),
        "documento": _txt(f.get("nit")),
        "nombre": _txt(f.get("nombre")),
        "tipo_empresa": _txt(f.get("tipo_empresa")),
        "es_pyme": _si(f.get("espyme")),
        "correo": _txt(f.get("correo")),
        "telefono": _txt(f.get("telefono")),
        "direccion": _txt(f.get("direccion")),
        "municipio": _txt(f.get("municipio")),
        "departamento": _txt(f.get("departamento")),
        "sitio_web": _txt(f.get("sitio_web")),
        "representante_legal": _txt(f.get("nombre_representante_legal")),
        "correo_representante": _txt(f.get("correo_representante_legal")),
        "telefono_representante": _txt(f.get("telefono_representante_legal")),
        "activo": _si(f.get("esta_activa")),
    }


def normalizar_documento(f: dict) -> dict:
    return {
        "id_portafolio": f.get("proceso"),                    # no va a la tabla: sirve para enlazar
        "id_documento": str(f.get("id_documento")),
        "nombre": _txt(f.get("nombre_archivo")) or str(f.get("id_documento")),
        "tamano": _int(f.get("tamanno_archivo")) or 0,
        "extension": _txt(f.get("extensi_n")),
        "descripcion": _txt(f.get("descripci_n")),
        "fecha_carga": _fecha(f.get("fecha_carga")),
        "url": _txt(f.get("url_descarga_documento")),
    }
