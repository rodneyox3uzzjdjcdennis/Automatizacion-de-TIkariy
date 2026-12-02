"""Lectura de SECOP I y SECOP II desde datos abiertos (API Socrata de datos.gov.co).

Datasets (confirmados el 2026-12-01):
  SECOP II – Procesos de Contratación: p6dx-8zbt (actualización diaria)
  SECOP I  – Procesos de Compra Pública: f789-7hwg (actualización diaria)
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
def _soql_lista(valores: list[str] | tuple[str, ...]) -> str:
    return ", ".join("'" + v.replace("'", "''") + "'" for v in valores)


def _fecha_soql(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def consultar(dataset: str, where: str, orden: str, sesion: requests.Session | None = None,
              max_registros: int | None = None) -> Iterator[dict[str, Any]]:
    """Recorre todas las páginas de una consulta SoQL."""
    sesion = sesion or requests.Session()
    token = os.getenv("SOCRATA_APP_TOKEN")
    headers = {"X-App-Token": token} if token else {}
    offset = 0
    leidos = 0
    while True:
        params = {"$where": where, "$order": orden, "$limit": PAGINA, "$offset": offset}
        for intento in range(4):
            try:
                r = sesion.get(f"{BASE}/{dataset}.json", params=params, headers=headers, timeout=90)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                filas = r.json()
                break
            except (requests.RequestException, ValueError) as e:
                espera = 5 * (intento + 1)
                log.warning("Fallo consultando %s (offset %s): %s. Reintento en %ss", dataset, offset, e, espera)
                time.sleep(espera)
        else:
            raise RuntimeError(f"No se pudo consultar {dataset} tras 4 intentos")

        for fila in filas:
            yield fila
            leidos += 1
            if max_registros and leidos >= max_registros:
                return
        if len(filas) < PAGINA:
            return
        offset += PAGINA


def leer_secop_ii(desde: datetime, excluir_modalidades: list[str], **kw) -> Iterator[dict]:
    where = f"fecha_de_ultima_publicaci >= '{_fecha_soql(desde)}'"
    if excluir_modalidades:
        where += f" AND modalidad_de_contratacion not in ({_soql_lista(excluir_modalidades)})"
    return consultar(DATASET_SECOP_II, where, "fecha_de_ultima_publicaci, id_del_proceso", **kw)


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


# ---------------------------------------------------------------------------
# Normalización a la tabla `procesos`
# ---------------------------------------------------------------------------
_NO_DEFINIDO = {"", "no definido", "no definida", "unspecified", "sin adjudicar", "no adjudicado", "n/a"}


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
        "url": _txt(f.get("urlproceso")),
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
