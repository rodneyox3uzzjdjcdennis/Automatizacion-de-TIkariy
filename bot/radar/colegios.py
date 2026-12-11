"""Colegios que compran lo que vende Tikariy (prospección).

Los colegios oficiales compran con sus fondos de servicios educativos por "Contratación régimen especial":
piden cotizaciones directamente y publican en SECOP II cuando el contrato ya está hecho. El radar de
presentables excluye esa modalidad (no hay a qué presentarse); aquí se leen como prospectos: qué colegio
compra qué, cuánto y a quién. Mismo filtro del perfil (solo el tema, sin cuantía ni modalidad).

Uso:
  python -m radar.colegios                 # incremental desde la última corrida (carga 180 días la primera vez)
  python -m radar.colegios --dias 180      # recarga la ventana completa
  python -m radar.colegios --dias 7 --sin-db
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from radar import secop
from radar.filtro import Filtro, normalizar_texto
from radar.main import COLOMBIA, RAIZ, ahora_colombia, cargar_perfil

log = logging.getLogger("radar.colegios")

DIAS_VENTANA = 180          # lo que se guarda y lo que se carga la primera vez
MARGEN = timedelta(days=3)  # datos abiertos publica con rezago: se relee un poco hacia atrás
MODALIDAD = "Contratación régimen especial"
# Entidades que son colegios oficiales (instituciones y centros educativos, normales, IED…).
ES_COLEGIO = ("(upper(entidad) like '%INSTITUC%EDUCATIV%' OR upper(entidad) like '%COLEGIO%' "
              "OR upper(entidad) like '%ESCUELA%' OR upper(entidad) like '%CENTRO EDUCATIVO%' "
              "OR upper(entidad) like 'I.E%' OR upper(entidad) like 'IE %' OR upper(entidad) like '%NORMAL SUPERIOR%')")
# Familias UNSPSC que bastan solas para contar una compra del tema aunque el nombre sea vago. El 6010
# (material didáctico) no: los colegios lo usan también para diplomas, grados y hasta ferretería.
FAMILIAS_SEGURAS = {"6014", "6013", "4916", "4917", "4920", "4922", "4924", "5612"}
RUIDO = re.compile(r"\b(diplomas?|graduacion|grados?|mencion(es)?|ferreteria|toner|impresoras?|computador(es)?)\b")
COLUMNAS = ("id_proceso", "id_portafolio", "nit_entidad", "entidad", "departamento", "ciudad", "nombre",
            "descripcion", "estado", "precio_base", "fecha_publicacion", "unspsc_principal", "unspsc_adicionales",
            "url", "proveedor", "nivel", "puntaje", "motivo", "coincidencias", "perfil_version", "actualizado")


def leer(desde: datetime, max_reg: int | None = None) -> list[dict]:
    """Compras de colegios por régimen especial publicadas o actualizadas desde `desde`."""
    where = (f"modalidad_de_contratacion = '{MODALIDAD}' "
             f"AND fecha_de_ultima_publicaci >= '{desde:%Y-%m-%dT%H:%M:%S}' AND {ES_COLEGIO}")
    por_id = {}
    for f in secop.consultar(secop.DATASET_SECOP_II, where, "fecha_de_ultima_publicaci, id_del_proceso",
                             max_registros=max_reg, pagina=2000):
        r = secop.normalizar_secop_ii(f)
        por_id[r["id_proceso"]] = r            # gana la última versión
    return list(por_id.values())


def filtrar(registros: list[dict], filtro: Filtro, version: str) -> list[dict]:
    """Las compras del tema, con su nivel. Sin NIT o entidad no se puede agrupar por colegio: se omiten.
    Las canceladas no son compras."""
    salida = []
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for r in registros:
        if not (r.get("id_proceso") and r.get("nit_entidad") and r.get("entidad")) or r.get("estado") == "Cancelado":
            continue
        res = filtro.evaluar(r, solo_tema=True)
        if not res.relevante:
            continue
        nivel = res.nivel
        # Los colegios suelen poner nombres vagos ("COMPRA", "202606"): si el código UNSPSC es de una línea
        # principal de Tikariy (juguetes, didácticos, mobiliario…) y no hay exclusión, cuenta como compra del tema.
        if (nivel == "baja" and set(filtro.familias_coincidentes(r)) & FAMILIAS_SEGURAS
                and not res.coincidencias.get("exclusion") and not RUIDO.search(normalizar_texto(r.get("nombre")))):
            nivel = "media"
        # Diplomas, grados, ferretería o tóner con un código "didáctico" no son compras del tema si el nombre
        # no nombra un producto de Tikariy.
        if RUIDO.search(normalizar_texto(r.get("nombre"))) and not res.coincidencias.get("producto"):
            nivel = "baja"
        fila = {**{k: r.get(k) for k in COLUMNAS if k in r}, "proveedor": r.get("proveedor_adjudicado"),
                "nivel": nivel, "puntaje": res.puntaje, "motivo": res.motivo,
                "coincidencias": res.coincidencias, "perfil_version": version, "actualizado": ahora}
        salida.append({k: fila.get(k) for k in COLUMNAS})
    return salida


def guardar(db, filas: list[dict], ahora: datetime) -> dict:
    for i in range(0, len(filas), 500):
        db.upsert("compras_colegios", filas[i:i + 500], "id_proceso")
    # Fuera de la ventana: se borran (el seguimiento de cada colegio se conserva aparte, por NIT).
    corte = (ahora - timedelta(days=DIAS_VENTANA + 10)).isoformat(timespec="seconds")
    db._ok(db.s.delete(f"{db.url}/compras_colegios", params={"fecha_publicacion": f"lt.{corte}"}, timeout=120))
    return {"guardadas": len(filas)}


def escribir_csv(filas: list[dict], carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"colegios_{ahora_colombia():%Y-%m-%d}.csv"
    with ruta.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["nivel", "entidad", "departamento", "nombre", "precio_base", "fecha_publicacion", "proveedor", "motivo", "url"])
        for f in sorted(filas, key=lambda f: f.get("fecha_publicacion") or "", reverse=True):
            w.writerow([f["nivel"], f["entidad"], f.get("departamento") or "", (f.get("nombre") or "")[:200],
                        f.get("precio_base") or "", f.get("fecha_publicacion") or "", f.get("proveedor") or "",
                        f["motivo"], f.get("url") or ""])
    return ruta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Colegios que compran lo que vende Tikariy (régimen especial)")
    ap.add_argument("--dias", type=int, help="Releer los últimos N días (vacío = incremental)")
    ap.add_argument("--sin-db", action="store_true", help="No escribir en Supabase; solo CSV")
    ap.add_argument("--max", type=int, help="Máximo de registros a leer (para pruebas)")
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

    ultima = db.ultima_corrida_ok("colegios") if db and not args.dias else None
    if args.dias:
        desde = ahora - timedelta(days=args.dias)
    elif ultima:
        desde = datetime.fromisoformat(ultima["iniciada"]).astimezone(COLOMBIA).replace(tzinfo=None) - MARGEN
    else:
        desde = ahora - timedelta(days=DIAS_VENTANA)       # primera vez: la ventana completa
    log.info("Perfil %s · compras de colegios actualizadas desde %s", version, desde)

    corrida = None
    if db:
        db.guardar_perfil(version, perfil)
        corrida = db.iniciar_corrida(desde, version, tipo="colegios")
    try:
        leidos = leer(desde, args.max)
        filas = filtrar(leidos, filtro, version)
        stats = {"modo": "colegios", "desde": desde.isoformat(timespec="minutes"), "leidos": len(leidos),
                 "del_tema": len(filas), "alta": sum(f["nivel"] == "alta" for f in filas),
                 "media": sum(f["nivel"] == "media" for f in filas),
                 "colegios": len({f["nit_entidad"] for f in filas if f["nivel"] in ("alta", "media")})}
        log.info("Colegios: %s leídos, %s del tema", len(leidos), len(filas))
        if db:
            stats.update(guardar(db, filas, ahora))
            db.cerrar_corrida(corrida, "ok", stats)
        ruta = escribir_csv(filas, Path(args.salida))
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(f"## Colegios (régimen especial)\n```\n{json.dumps(stats, ensure_ascii=False, indent=1)}\n```\n")
        log.info("Listo: %s · CSV: %s", json.dumps(stats, ensure_ascii=False), ruta)
        return 0
    except Exception as e:
        log.exception("La corrida de colegios falló")
        if db and corrida:
            db.cerrar_corrida(corrida, "error", error=str(e)[:2000])
        return 1


if __name__ == "__main__":
    sys.exit(main())
