"""Radar Tikariy · ingesta de SECOP I y II, filtro y carga a Supabase.

Uso:
  python -m radar.main                      # incremental desde la última corrida exitosa
  python -m radar.main --dias 30            # recarga los últimos 30 días
  python -m radar.main --dias 2 --sin-db    # prueba sin Supabase: solo genera el CSV
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from radar import documentos, externas, secop
from radar.filtro import Filtro

log = logging.getLogger("radar")
COLOMBIA = timezone(timedelta(hours=-5))   # Colombia no tiene horario de verano
RAIZ = Path(__file__).resolve().parent.parent
# Datos abiertos se cargan con ~1 día de rezago: un proceso publicado hoy aparece mañana
# con su fecha original. Por eso cada corrida relee 3 días hacia atrás (el upsert es idempotente).
MARGEN = timedelta(days=3)
# SECOP II a veces deja de publicar varios días y luego carga todo junto, con las fechas originales.
# Por eso su ventana arranca en el último dato que ya tenía el dataset (menos este margen), no en la
# fecha de la corrida: así no se pierde lo que llegue tarde, aunque el atraso sea de más de 3 días.
MARGEN_SECOP_II = timedelta(days=1)
# Más de este atraso en SECOP II se anota en la corrida (lo muestra el panel).
ATRASO_ALERTA = timedelta(hours=36)


def ahora_colombia() -> datetime:
    return datetime.now(COLOMBIA).replace(tzinfo=None)


def cargar_perfil(ruta: Path) -> tuple[dict, str]:
    datos = ruta.read_bytes()
    return yaml.safe_load(datos), hashlib.sha1(datos).hexdigest()[:10]


def procesar(registros: list[dict], filtro: Filtro, ahora: datetime) -> tuple[list[dict], list[dict]]:
    """Recibe registros normalizados (con clave '_raw') y devuelve filas para procesos y analisis."""
    procesos, analisis = [], []
    marca = datetime.now(timezone.utc).isoformat()
    for reg in registros:
        raw = reg.pop("_raw", None)
        res = filtro.evaluar(reg, ahora)
        fila = dict(reg)
        fila["raw"] = raw if res.relevante else None
        fila["actualizado"] = marca
        procesos.append(fila)
        analisis.append({"clave": reg["clave"], **res.a_fila()})
    return procesos, analisis


# Columnas NOT NULL de public.procesos (ver backend/supabase/migrations). Un registro sin ellas tumbaría el lote entero.
OBLIGATORIOS = ("id_proceso", "referencia", "nombre", "modalidad", "estado", "precio_base",
                "fecha_publicacion", "fecha_ultima_publicacion", "url")


def guardar(db, procesos: list[dict], analisis: list[dict]) -> int:
    """Upsert de procesos por (fuente, id_proceso); con el id que asigna Postgres se enlaza analisis.
    Devuelve cuántos procesos se omitieron por venir sin campos obligatorios."""
    validos = []
    for p in procesos:
        faltan = [c for c in OBLIGATORIOS if p.get(c) in (None, "")]
        if faltan:
            log.warning("Omitido %s: faltan %s", p["clave"], faltan)
        else:
            validos.append(p)
    omitidos = len(procesos) - len(validos)
    procesos = validos
    claves = {p["clave"] for p in procesos}
    analisis = [a for a in analisis if a["clave"] in claves]
    filas = [{k: v for k, v in p.items() if k != "clave"} for p in procesos]
    ids = {(r["fuente"], r["id_proceso"]): r["id"]
           for r in db.upsert("procesos", filas, "fuente,id_proceso", devolver="id,fuente,id_proceso")}
    clave_a_id = {p["clave"]: ids[(p["fuente"], p["id_proceso"])] for p in procesos}
    db.upsert("analisis", [{**{k: v for k, v in a.items() if k != "clave"}, "proceso_id": clave_a_id[a["clave"]]}
                           for a in analisis], "proceso_id,perfil_version")
    return omitidos


def solo_utiles(procesos: list[dict], analisis: list[dict], existentes: set[tuple[str, str]]) -> tuple[list[dict], list[dict]]:
    """Deja los relevantes y los que ya están en la base (para enterarse de que cerraron o se cancelaron).
    Lo demás no se guarda: es el ~97 % de lo leído y solo ocuparía espacio."""
    relevantes = {a["clave"] for a in analisis if a["relevante"]}
    claves = {p["clave"] for p in procesos if p["clave"] in relevantes or (p["fuente"], p["id_proceso"]) in existentes}
    return [p for p in procesos if p["clave"] in claves], [a for a in analisis if a["clave"] in claves]


def ventana_secop_ii(desde: datetime, hasta_previo: str | None) -> datetime:
    """Inicio de lectura de SECOP II: el más temprano entre la ventana normal y el último dato
    que ya tenía el dataset menos MARGEN_SECOP_II."""
    if not hasta_previo:
        return desde
    return min(desde, datetime.fromisoformat(hasta_previo) - MARGEN_SECOP_II)


def leer_fuentes(fuentes: list[str], desde: datetime, perfil: dict, max_reg: int | None,
                 desde_secop2: datetime | None = None, hasta_secop2: str | None = None,
                 existentes: set[tuple[str, str]] | None = None) -> tuple[list[dict], dict]:
    por_id: dict[str, dict] = {}
    stats = {}
    if "secop2" in fuentes:
        n = 0
        inicio = desde_secop2 or desde
        hasta = hasta_secop2
        excl = perfil["modalidades"].get("excluir_en_consulta_secop_ii", [])
        # Si datos.gov.co sigue caído tras los reintentos, se anota y la corrida sigue: la próxima
        # vuelve a leer desde secop2_hasta (heredado) y el atraso lo muestra el panel.
        try:
            for f in secop.leer_secop_ii(inicio, excl, max_registros=max_reg):
                reg = secop.normalizar_secop_ii(f)
                reg["_raw"] = f
                por_id[reg["clave"]] = reg            # si hay duplicados, gana la última versión
                n += 1
                fecha = reg.get("fecha_ultima_publicacion")
                if fecha and (not hasta or fecha > hasta):
                    hasta = fecha
        except Exception as e:
            log.exception("No se pudo leer SECOP II")
            stats["secop2_error"] = str(e)[:200]
        stats["secop2_leidos"] = n
        stats["secop2_desde"] = inicio.isoformat(timespec="minutes")
        if hasta:
            stats["secop2_hasta"] = hasta         # se hereda a la próxima corrida aunque hoy no llegue nada
        log.info("SECOP II: %s registros leídos desde %s (último dato del dataset: %s)", n, inicio, hasta or "—")
    if "secop1" in fuentes:
        n = 0
        try:
            for f in secop.leer_secop_i(desde, max_registros=max_reg):
                reg = secop.normalizar_secop_i(f)
                reg["_raw"] = f
                por_id[reg["clave"]] = reg
                n += 1
        except Exception as e:
            log.exception("No se pudo leer SECOP I")
            stats["secop1_error"] = str(e)[:200]
        stats["secop1_leidos"] = n
        log.info("SECOP I: %s registros leídos", n)
    # Fuentes fuera de SECOP (UNGM, OEI): se leen completas en cada corrida (son pocas decenas).
    # Si una falla, se anota y la corrida sigue con lo demás.
    for fuente in fuentes:
        if fuente not in externas.LECTORES:
            continue
        try:
            leidos = externas.LECTORES[fuente](existentes, desde)
        except Exception as e:
            log.exception("No se pudo leer %s", fuente)
            stats[f"{fuente}_error"] = str(e)[:200]
            continue
        for reg in leidos:
            reg["_raw"] = reg.pop("raw", None)
            por_id[reg["clave"]] = reg
        stats[f"{fuente}_leidos"] = len(leidos)
        log.info("%s: %s avisos leídos", fuente.upper(), len(leidos))
    registros = list(por_id.values())
    stats["enlaces_reparados"] = secop.reparar_enlaces(registros)
    return registros, stats


NORMALIZAR = {"secop2": secop.normalizar_secop_ii, "secop1": secop.normalizar_secop_i}


def revalidar(db, filtro: Filtro, version: str, ahora: datetime) -> dict:
    """Vuelve a consultar por ID los candidatos que siguen en la bandeja. La lectura normal solo
    mira 3 días atrás; así se detectan cancelaciones, adendas y cambios de fecha de cierre o de estado."""
    abiertos = db.leer("v_bandeja", {"select": "fuente,id_proceso"})
    stats = {"modo": "revalidar", "abiertos": len(abiertos)}
    registros = []
    for fuente, normalizar in NORMALIZAR.items():
        ids = sorted({a["id_proceso"] for a in abiertos if a["fuente"] == fuente})
        por_clave = {}
        for f in secop.leer_por_id(fuente, ids):
            reg = normalizar(f)
            reg["_raw"] = f
            por_clave[reg["clave"]] = reg
        stats[f"{fuente}_consultados"] = len(ids)
        stats[f"{fuente}_encontrados"] = len(por_clave)
        registros.extend(por_clave.values())
    stats["enlaces_reparados"] = secop.reparar_enlaces(registros)
    procesos, analisis = procesar(registros, filtro, ahora)
    for a in analisis:
        a["perfil_version"] = version
    stats["siguen_relevantes"] = sum(a["relevante"] for a in analisis)
    stats["dejan_de_serlo"] = len(analisis) - stats["siguen_relevantes"]
    stats["omitidos_db"] = guardar(db, procesos, analisis)
    # Documentos de los presentables (pliego, anexos, adendas…): se refrescan a diario antes del boletín.
    try:
        presentables = db.leer("v_presentables", {"select": "id,id_portafolio", "fuente": "eq.secop2"})
        stats["documentos"] = documentos.actualizar(db, presentables)
    except Exception as e:  # sin documentos el boletín igual sirve
        log.exception("No se pudieron actualizar los documentos")
        stats["documentos"] = f"error: {str(e)[:200]}"
    stats["cotejo"] = cotejar(db)
    # Limpieza: procesos que dejaron de ser relevantes o cerraron hace más de 30 días, corridas viejas.
    try:
        stats["limpieza"] = db.rpc("limpiar_datos_viejos")
    except Exception as e:
        log.exception("No se pudo limpiar la base")
        stats["limpieza"] = f"error: {str(e)[:200]}"
    return stats


def cotejar(db) -> dict | str:
    """Cruza cada proceso de la bandeja con el catálogo de Tikariy (tabla cotejos). Solo calcula los nuevos
    o los que se cotejaron con otra versión del catálogo; si falla, la corrida sigue."""
    try:
        from radar import cotejo
        return cotejo.actualizar(db)
    except Exception as e:
        log.exception("No se pudo cotejar contra el catálogo")
        return f"error: {str(e)[:200]}"


def escribir_csv(procesos: list[dict], analisis: list[dict], carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"candidatos_{ahora_colombia():%Y%m%d_%H%M}.csv"
    por_id = {p["clave"]: p for p in procesos}
    filas = sorted((a for a in analisis if a["relevante"]), key=lambda a: -a["puntaje"])
    with ruta.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["nivel", "puntaje", "urgente", "fuente", "entidad", "departamento", "nombre",
                    "modalidad", "precio_base", "fecha_cierre", "motivo", "url"])
        for a in filas:
            p = por_id[a["clave"]]
            w.writerow([a["nivel"], a["puntaje"], "sí" if a["urgente"] else "", p["fuente"], p["entidad"],
                        p["departamento"], (p["nombre"] or "")[:300], p["modalidad"], p["precio_base"],
                        p["fecha_cierre"], a["motivo"], p["url"]])
    return ruta


def resumen_markdown(stats: dict, analisis: list[dict], procesos: list[dict]) -> str:
    por_id = {p["clave"]: p for p in procesos}
    rel = sorted((a for a in analisis if a["relevante"]), key=lambda a: -a["puntaje"])
    lineas = [
        "## Radar Tikariy",
        f"- Ventana desde: {stats.get('desde')}",
        f"- Leídos: {stats.get('total_leidos', 0)} · Relevantes: {len(rel)} "
        f"(alta {sum(a['nivel'] == 'alta' for a in rel)}, media {sum(a['nivel'] == 'media' for a in rel)}, "
        f"baja {sum(a['nivel'] == 'baja' for a in rel)}) · Urgentes: {sum(a['urgente'] for a in rel)}",
        "",
        "| Nivel | Pts | Entidad | Proceso | Cierre |",
        "|---|---|---|---|---|",
    ]
    for a in rel[:25]:
        p = por_id[a["clave"]]
        nombre = (p["nombre"] or "").replace("|", " ")[:90]
        enlace = f"[{nombre}]({p['url']})" if p["url"] else nombre
        lineas.append(f"| {a['nivel']} | {a['puntaje']} | {(p['entidad'] or '')[:40]} | {enlace} | {p['fecha_cierre'] or '—'} |")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Radar de licitaciones Tikariy")
    ap.add_argument("--dias", type=int, help="Leer los últimos N días (ignora la última corrida)")
    ap.add_argument("--desde", help="Fecha inicial YYYY-MM-DD (hora Colombia)")
    ap.add_argument("--fuentes", default="secop2,secop1,ungm,oei", help="secop2,secop1,ungm,oei")
    ap.add_argument("--sin-db", action="store_true", help="No escribir en Supabase; solo CSV")
    ap.add_argument("--max", type=int, help="Máximo de registros por fuente (para pruebas)")
    ap.add_argument("--revalidar", action="store_true",
                    help="Solo volver a consultar por ID los candidatos abiertos (paso diario)")
    ap.add_argument("--perfil", default=str(RAIZ / "config" / "perfil.yaml"))
    ap.add_argument("--salida", default=str(RAIZ / "salida"))
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    perfil, version = cargar_perfil(Path(args.perfil))
    filtro = Filtro(perfil)
    ahora = ahora_colombia()

    db = None
    if not args.sin_db:
        from radar.supabase_db import Supabase
        db = Supabase()

    if args.revalidar:
        if not db:
            ap.error("--revalidar necesita Supabase (no se puede con --sin-db)")
        # No se registra en `corridas`: esa tabla mide la salud de la lectura normal (alerta de 6 h).
        # Pero sí el perfil: analisis.perfil_version apunta a perfiles, y si perfil.yaml cambió y la
        # revalidación corre antes que el radar, la versión nueva aún no existe (error 23503).
        db.guardar_perfil(version, perfil)
        stats = revalidar(db, filtro, version, ahora)
        log.info("Revalidación: %s", json.dumps(stats, ensure_ascii=False))
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(f"## Revalidación de candidatos abiertos\n```\n{json.dumps(stats, ensure_ascii=False, indent=1)}\n```\n")
        return 0

    # Ventana de lectura
    if args.desde:
        desde = datetime.fromisoformat(args.desde)
    elif args.dias:
        desde = ahora - timedelta(days=args.dias)
    else:
        ultima = db.ultima_corrida_ok() if db else None
        if ultima:
            iniciada = datetime.fromisoformat(ultima["iniciada"]).astimezone(COLOMBIA).replace(tzinfo=None)
            desde = iniciada - MARGEN
        else:
            desde = ahora - timedelta(days=2)
    log.info("Perfil %s · leyendo desde %s (hora Colombia)", version, desde)

    # Ventana propia de SECOP II (ver MARGEN_SECOP_II). El último dato conocido se hereda de la
    # corrida anterior; si no hay, se le pregunta al dataset.
    fuentes = [f.strip() for f in args.fuentes.split(",") if f.strip()]
    hasta_secop2 = desde_secop2 = None
    if "secop2" in fuentes:
        previa = db.ultima_corrida_ok() if db else None
        hasta_secop2 = ((previa or {}).get("estadisticas") or {}).get("secop2_hasta")
        if not hasta_secop2:
            try:
                hasta_secop2 = secop.ultima_publicacion_secop_ii()
            except Exception as e:                # no frena la corrida: queda la ventana normal
                log.warning("No se pudo consultar el último dato de SECOP II: %s", e)
        explicita = bool(args.desde or args.dias)
        desde_secop2 = desde if explicita else ventana_secop_ii(desde, hasta_secop2)

    corrida = None
    if db:
        db.guardar_perfil(version, perfil)
        corrida = db.iniciar_corrida(desde, version)

    try:
        existentes = db.claves_existentes() if db else set()
        registros, stats = leer_fuentes(fuentes, desde, perfil, args.max, desde_secop2, hasta_secop2, existentes)
        if stats.get("secop2_hasta"):
            atraso = ahora - datetime.fromisoformat(stats["secop2_hasta"])
            if atraso > ATRASO_ALERTA:
                stats["secop2_atraso_horas"] = round(atraso.total_seconds() / 3600)
                log.warning("SECOP II no publica datos nuevos desde %s (%s h). Se seguirá releyendo desde ahí.",
                            stats["secop2_hasta"], stats["secop2_atraso_horas"])
        procesos, analisis = procesar(registros, filtro, ahora)
        for a in analisis:
            a["perfil_version"] = version

        stats.update({
            "desde": desde.isoformat(timespec="minutes"),
            "total_leidos": len(procesos),
            "relevantes": sum(a["relevante"] for a in analisis),
            "alta": sum(a["nivel"] == "alta" for a in analisis),
            "media": sum(a["nivel"] == "media" for a in analisis),
            "urgentes": sum(a["urgente"] for a in analisis),
        })

        if db:
            utiles_p, utiles_a = solo_utiles(procesos, analisis, db.claves_existentes())
            stats["guardados"] = len(utiles_p)
            stats["omitidos_db"] = guardar(db, utiles_p, utiles_a)
            stats["cotejo"] = cotejar(db)
            db.cerrar_corrida(corrida, "ok", stats)

        ruta = escribir_csv(procesos, analisis, Path(args.salida))
        md = resumen_markdown(stats, analisis, procesos)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(md + "\n")
        log.info("Listo: %s", json.dumps(stats, ensure_ascii=False))
        log.info("CSV de candidatos: %s", ruta)
        return 0
    except Exception as e:
        log.exception("La corrida falló")
        if db and corrida:
            db.cerrar_corrida(corrida, "error", error=str(e)[:2000])
        return 1


if __name__ == "__main__":
    sys.exit(main())
