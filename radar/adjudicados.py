"""Contratos adjudicados del perfil y directorio de proveedores ganadores (con contacto).

Uso:
  python -m radar.adjudicados                 # incremental desde la última corrida de adjudicados
  python -m radar.adjudicados --dias 180      # carga inicial: contratos firmados en los últimos 180 días
  python -m radar.adjudicados --dias 30 --sin-db --salida salida   # prueba: solo CSV

El filtro es el mismo del radar, pero solo por tema (objeto del contrato y UNSPSC): no importan
la modalidad, el monto ni la región, porque el contrato ya está firmado.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from radar import secop
from radar.filtro import Filtro
from radar.main import COLOMBIA, RAIZ, ahora_colombia, cargar_perfil

log = logging.getLogger("radar.adjudicados")


def filtrar(contratos: list[dict], filtro: Filtro, version: str) -> list[dict]:
    """Deja los contratos del perfil, con su puntaje. Recibe contratos normalizados."""
    relevantes = []
    for c in contratos:
        if not c.get("id_contrato") or not c.get("objeto"):
            continue
        res = filtro.evaluar({"nombre": c["objeto"], "descripcion": c.get("descripcion"),
                              "departamento": c.get("departamento"), "unspsc_principal": c.get("unspsc_principal"),
                              "unspsc_adicionales": []}, solo_tema=True)
        if res.relevante:
            relevantes.append({**c, "perfil_version": version, "nivel": res.nivel, "puntaje": res.puntaje,
                               "motivo": res.motivo, "coincidencias": res.coincidencias})
    return relevantes


def leer(perfil: dict, desde_actualizacion: datetime, desde_firma: datetime, max_reg: int | None = None) -> list[dict]:
    tipos = perfil["adjudicados"]["tipos_contrato"]
    por_id: dict[str, dict] = {}
    for f in secop.leer_contratos(desde_actualizacion, desde_firma, tipos, max_registros=max_reg):
        c = secop.normalizar_contrato(f)
        por_id[c["id_contrato"]] = c       # gana la última versión
    return list(por_id.values())


def guardar(db, contratos: list[dict]) -> dict:
    """Upsert de proveedores (con su contacto) y de contratos, enlazados entre sí y con `procesos`."""
    marca = datetime.now(timezone.utc).isoformat()
    codigos = sorted({c["proveedor_codigo"] for c in contratos if c.get("proveedor_codigo")})
    proveedores = [dict(secop.normalizar_proveedor(f), actualizado=marca) for f in secop.leer_proveedores(codigos)]
    proveedores = [p for p in {p["codigo"]: p for p in proveedores if p["nombre"]}.values()]
    id_proveedor = {}
    if proveedores:
        id_proveedor = {r["codigo"]: r["id"] for r in db.upsert(
            "proveedores", proveedores, "fuente,codigo", devolver="id,codigo")}

    portafolios = sorted({c["id_portafolio"] for c in contratos if c.get("id_portafolio")})
    id_proceso = {}
    for i in range(0, len(portafolios), 100):
        lote = ",".join(f'"{p}"' for p in portafolios[i:i + 100])
        for r in db.leer("procesos", {"select": "id,id_portafolio", "id_portafolio": f"in.({lote})"}):
            id_proceso[r["id_portafolio"]] = r["id"]

    filas = []
    for c in contratos:
        fila = {k: v for k, v in c.items() if k != "proveedor_codigo"}
        fila.update(proveedor_id=id_proveedor.get(c.get("proveedor_codigo")),
                    proceso_id=id_proceso.get(c.get("id_portafolio")), actualizado=marca)
        filas.append(fila)
    if filas:
        db.upsert("contratos", filas, "fuente,id_contrato")
    return {"contratos": len(filas), "proveedores": len(proveedores),
            "sin_datos_de_contacto": sum(1 for f in filas if not f["proveedor_id"]),
            "enlazados_a_procesos": sum(1 for f in filas if f["proceso_id"])}


def escribir_csv(contratos: list[dict], carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"adjudicados_{ahora_colombia():%Y%m%d_%H%M}.csv"
    with ruta.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["nivel", "puntaje", "proveedor", "documento", "entidad", "departamento", "objeto",
                    "valor", "fecha_firma", "motivo", "url"])
        for c in sorted(contratos, key=lambda c: -c["puntaje"]):
            w.writerow([c["nivel"], c["puntaje"], c.get("proveedor_nombre"), c.get("proveedor_documento"),
                        c.get("entidad"), c.get("departamento"), " ".join((c.get("objeto") or "").split())[:300],
                        c.get("valor"), c.get("fecha_firma"), c["motivo"], c.get("url")])
    return ruta


def cotejar(db) -> dict | str:
    """Cruza los contratos alta/media con el catálogo de Tikariy (tabla cotejos_contratos): qué se le puede
    vender a cada ganador. Solo calcula los nuevos; si falla, la corrida sigue."""
    try:
        from radar import cotejo
        return cotejo.actualizar(db, tabla="contratos")
    except Exception as e:
        log.exception("No se pudo cotejar los contratos contra el catálogo")
        return f"error: {str(e)[:200]}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Contratos adjudicados del perfil Tikariy")
    ap.add_argument("--dias", type=int, help="Releer los contratos firmados en los últimos N días")
    ap.add_argument("--sin-db", action="store_true", help="No escribir en Supabase; solo CSV")
    ap.add_argument("--max", type=int, help="Máximo de contratos a leer (para pruebas)")
    ap.add_argument("--perfil", default=str(RAIZ / "config" / "perfil.yaml"))
    ap.add_argument("--salida", default=str(RAIZ / "salida"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    perfil, version = cargar_perfil(Path(args.perfil))
    conf = perfil["adjudicados"]
    filtro = Filtro(perfil)
    ahora = ahora_colombia()
    db = None
    if not args.sin_db:
        from radar.supabase_db import Supabase
        db = Supabase()

    # Ventana: contratos firmados en el histórico configurado y actualizados desde la última corrida.
    desde_firma = ahora - timedelta(days=args.dias or conf["dias_historico"])
    ultima = db.ultima_corrida_ok("adjudicados") if db and not args.dias else None
    if args.dias:
        desde_act = desde_firma
    elif ultima:
        iniciada = datetime.fromisoformat(ultima["iniciada"]).astimezone(COLOMBIA).replace(tzinfo=None)
        desde_act = iniciada - timedelta(days=conf["margen_dias"])
    else:
        desde_act = ahora - timedelta(days=conf["margen_dias"])
    log.info("Perfil %s · contratos firmados desde %s, actualizados desde %s", version, desde_firma.date(), desde_act)

    corrida = None
    if db:
        db.guardar_perfil(version, perfil)
        corrida = db.iniciar_corrida(desde_act, version, tipo="adjudicados")
    try:
        leidos = leer(perfil, desde_act, desde_firma, args.max)
        relevantes = filtrar(leidos, filtro, version)
        stats = {"modo": "adjudicados", "desde_firma": desde_firma.date().isoformat(),
                 "desde_actualizacion": desde_act.isoformat(timespec="minutes"),
                 "leidos": len(leidos), "relevantes": len(relevantes)}
        log.info("Contratos: %s leídos, %s del perfil", len(leidos), len(relevantes))
        if db:
            stats.update(guardar(db, relevantes))
            stats["cotejo"] = cotejar(db)
            db.cerrar_corrida(corrida, "ok", stats)
        ruta = escribir_csv(relevantes, Path(args.salida))
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
                fh.write(f"## Adjudicados\n```\n{json.dumps(stats, ensure_ascii=False, indent=1)}\n```\n")
        log.info("Listo: %s · CSV: %s", json.dumps(stats, ensure_ascii=False), ruta)
        return 0
    except Exception as e:
        log.exception("La corrida de adjudicados falló")
        if db and corrida:
            db.cerrar_corrida(corrida, "error", error=str(e)[:2000])
        return 1


if __name__ == "__main__":
    sys.exit(main())
