"""Documentos de los procesos presentables (SECOP II · datos abiertos "Archivos Descarga").

Se guarda la lista con su enlace de descarga y un tipo deducido del nombre del archivo.
Los archivos no se descargan: SECOP rechaza las descargas automáticas (HTTP 403), pero los
enlaces abren bien desde el navegador.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from radar import secop
from radar.filtro import normalizar_texto

log = logging.getLogger(__name__)

# (tipo, fragmentos). Se comparan sin tildes ni espacios ("GCCON-F-046-Estudioprevio" → "gcconf046estudioprevio").
# El orden importa: gana el primero que coincide ("Anexo al pliego" es anexo, no pliego).
TIPOS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("adenda", ("adenda", "modificatorio", "modificacion")),
    ("estudio_previo", ("estudioprevio", "estudiosprevio", "documentoprevio", "documentosprevio",
                        "fichatecnica", "especificacionestecnica", "anexotecnico")),
    ("analisis_sector", ("analisisdelsector", "analisisdesector", "estudiodelsector", "estudiodemercado",
                         "estudiosdemercado", "analisisdemercado")),
    ("riesgos", ("matrizderiesgo", "matrizriesgo", "riesgo")),
    ("presupuestal", ("cdp", "disponibilidadpresupuestal", "certificadodedisponibilidad", "registropresupuestal")),
    ("anexos_formatos", ("anexo", "formato", "formulario", "minuta", "cartadepresentacion", "listadechequeo")),
    ("pliego_invitacion", ("pliego", "invitacion", "condicionesdecontratacion", "condicionesgenerales",
                           "terminosdereferencia", "terminosycondiciones")),
    ("evaluacion", ("evaluacion", "informe", "acta", "aceptacion", "adjudicacion", "observaciones",
                    "respuesta")),
    ("acto_apertura", ("resolucion", "actoadministrativo", "aviso", "convocatoria", "apertura")),
    ("cotizacion", ("cotizacion", "propuesta", "oferta")),
)

# Orden de lectura para presentarse (el de la ficha del proceso).
ORDEN = ("pliego_invitacion", "estudio_previo", "anexos_formatos", "adenda", "analisis_sector", "riesgos",
         "presupuestal", "acto_apertura", "evaluacion", "cotizacion", "otro")
NOMBRE_TIPO = {
    "pliego_invitacion": "Pliego / invitación",
    "estudio_previo": "Estudio previo y ficha técnica",
    "anexos_formatos": "Anexos y formatos a diligenciar",
    "adenda": "Adendas",
    "analisis_sector": "Análisis del sector",
    "riesgos": "Matriz de riesgos",
    "presupuestal": "Soporte presupuestal (CDP)",
    "acto_apertura": "Actos de apertura y avisos",
    "evaluacion": "Evaluación, actas y respuestas",
    "cotizacion": "Cotizaciones",
    "otro": "Otros",
}


def clasificar(nombre: str | None) -> str:
    compacto = normalizar_texto(nombre).replace(" ", "")
    for tipo, fragmentos in TIPOS:
        if any(f in compacto for f in fragmentos):
            return tipo
    return "otro"


def deduplicar(docs: list[dict]) -> list[dict]:
    """SECOP repite el mismo archivo con IDs distintos: queda uno por (proceso, nombre, tamaño), el de ID mayor."""
    unicos: dict[tuple, dict] = {}
    for d in docs:
        clave = (d["id_portafolio"], d["nombre"], d["tamano"])
        actual = unicos.get(clave)
        if actual is None or int(d["id_documento"]) > int(actual["id_documento"]):
            unicos[clave] = d
    return list(unicos.values())


def actualizar(db, procesos: list[dict]) -> dict:
    """Consulta y guarda los documentos de los procesos dados (cada uno con `id` e `id_portafolio`).
    Solo aplica a SECOP II: SECOP I no publica sus documentos en datos abiertos."""
    por_portafolio = {p["id_portafolio"]: p["id"] for p in procesos if p.get("id_portafolio")}
    if not por_portafolio:
        return {"procesos": 0, "documentos": 0}
    leidos = [secop.normalizar_documento(f) for f in secop.leer_documentos(sorted(por_portafolio))]
    marca = datetime.now(timezone.utc).isoformat()
    filas = []
    for d in deduplicar([d for d in leidos if d["url"]]):
        fila = {k: v for k, v in d.items() if k != "id_portafolio"}
        fila.update(proceso_id=por_portafolio[d["id_portafolio"]], tipo=clasificar(d["nombre"]), actualizado=marca)
        filas.append(fila)
    if filas:
        db.upsert("documentos", filas, "proceso_id,nombre,tamano")
    con_docs = len({f["proceso_id"] for f in filas})
    log.info("Documentos: %s archivos únicos de %s procesos (%s consultados)", len(filas), con_docs, len(por_portafolio))
    return {"procesos": len(por_portafolio), "con_documentos": con_docs, "documentos": len(filas)}
