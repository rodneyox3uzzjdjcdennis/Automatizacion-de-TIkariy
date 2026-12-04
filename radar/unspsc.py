"""Diccionario UNSPSC en español (clase de 6 dígitos → nombre), armado con los datos abiertos de SECOP I.

Uso:
  python -m radar.unspsc --actualizar      # una consulta a f789-7hwg → config/unspsc_clases.json (se versiona)
  python -m radar.unspsc 56101519 52161520 # ver el nombre de unos códigos

SECOP II solo trae los códigos (8 dígitos); SECOP I publica id_clase/nombre_clase y id_familia/nombre_familia.
"""
from __future__ import annotations

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO = RAIZ / "config" / "unspsc_clases.json"


def actualizar() -> dict:
    import os

    import requests

    from radar import secop
    token = os.getenv("SOCRATA_APP_TOKEN")

    def agrupar(codigo: str, nombre: str, largo: int) -> dict[str, str]:
        # Agrupar de a dos columnas responde en segundos; con más columnas o filtros datos.gov.co se agota.
        r = requests.get(f"{secop.BASE}/{secop.DATASET_SECOP_I}.json", timeout=300,
                         headers={"X-App-Token": token} if token else {},
                         params={"$select": f"{codigo}, {nombre}, count(*)", "$group": f"{codigo}, {nombre}",
                                 "$order": "count(*) desc", "$limit": 50000})
        r.raise_for_status()
        salida: dict[str, str] = {}
        for f in r.json():  # el más usado primero: si un código tiene dos nombres, gana el más frecuente
            c = (f.get(codigo) or "").strip()
            if len(c) == largo and c.isdigit() and f.get(nombre):
                salida.setdefault(c, f[nombre].strip())
        return salida

    clases = agrupar("id_clase", "nombre_clase", 6)
    familias = agrupar("id_familia", "nombre_familia", 4)
    datos = {"clases": dict(sorted(clases.items())), "familias": dict(sorted(familias.items()))}
    ARCHIVO.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return datos


@lru_cache(maxsize=1)
def diccionario() -> dict:
    if not ARCHIVO.exists():
        return {"clases": {}, "familias": {}}
    return json.loads(ARCHIVO.read_text(encoding="utf-8"))


def limpiar(codigo: str | None) -> str | None:
    """'V1.56101519' / 'V156101519' / '56101519' → '56101519'."""
    if not codigo:
        return None
    dig = "".join(c for c in str(codigo) if c.isdigit())
    if dig.startswith("1") and len(dig) == 9:  # 'V1' pegado
        dig = dig[1:]
    return dig if len(dig) >= 6 else None


def nombre(codigo: str | None) -> str | None:
    """Nombre de la clase (o de la familia si la clase no está)."""
    c = limpiar(codigo)
    if not c:
        return None
    d = diccionario()
    return d["clases"].get(c[:6]) or d["familias"].get(c[:4])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Diccionario UNSPSC (clases de SECOP I)")
    ap.add_argument("codigos", nargs="*")
    ap.add_argument("--actualizar", action="store_true")
    args = ap.parse_args(argv)
    if args.actualizar:
        d = actualizar()
        print(f"{len(d['clases'])} clases y {len(d['familias'])} familias → {ARCHIVO}")
    for c in args.codigos:
        print(c, "→", nombre(c))
    return 0


if __name__ == "__main__":
    sys.exit(main())
