"""Escritura en Supabase por su API REST (PostgREST), sin dependencias extra."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

import requests

log = logging.getLogger(__name__)
LOTE = 500


class Supabase:
    def __init__(self, url: str | None = None, key: str | None = None):
        self.url = (url or os.environ["SUPABASE_URL"]).rstrip("/") + "/rest/v1"
        key = key or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        self.s = requests.Session()
        self.s.headers.update({
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        })

    def _ok(self, r: requests.Response) -> requests.Response:
        if r.status_code >= 400:
            raise RuntimeError(f"Supabase {r.status_code}: {r.text[:500]}")
        return r

    def upsert(self, tabla: str, filas: list[dict], conflicto: str, devolver: str | None = None) -> list[dict]:
        """Upsert por lotes. Con `devolver` (columnas separadas por coma) retorna esas columnas de cada fila."""
        params = {"on_conflict": conflicto}
        if devolver:
            params["select"] = devolver
        prefer = "resolution=merge-duplicates," + ("return=representation" if devolver else "return=minimal")
        salida: list[dict] = []
        for i in range(0, len(filas), LOTE):
            r = self._ok(self.s.post(
                f"{self.url}/{tabla}",
                params=params,
                json=filas[i:i + LOTE],
                headers={"Prefer": prefer},
                timeout=120,
            ))
            if devolver:
                salida.extend(r.json())
        return salida

    def insertar(self, tabla: str, fila: dict) -> dict:
        r = self._ok(self.s.post(f"{self.url}/{tabla}", json=fila,
                                 headers={"Prefer": "return=representation"}, timeout=60))
        return r.json()[0]

    def actualizar(self, tabla: str, filtro: dict[str, str], cambios: dict) -> None:
        self._ok(self.s.patch(f"{self.url}/{tabla}", params=filtro, json=cambios,
                              headers={"Prefer": "return=minimal"}, timeout=60))

    def leer(self, tabla: str, params: dict[str, str]) -> list[dict]:
        """GET paginado (PostgREST devuelve máximo 1000 filas por llamada)."""
        filas: list[dict] = []
        while True:
            r = self._ok(self.s.get(f"{self.url}/{tabla}", params=params,
                                    headers={"Range": f"{len(filas)}-{len(filas) + 999}"}, timeout=60))
            pagina = r.json()
            filas.extend(pagina)
            if len(pagina) < 1000:
                return filas

    def rpc(self, funcion: str, args: dict | None = None) -> Any:
        """Llama una función de Postgres (p. ej. limpiar_datos_viejos)."""
        return self._ok(self.s.post(f"{self.url}/rpc/{funcion}", json=args or {}, timeout=120)).json()

    def claves_existentes(self) -> set[tuple[str, str]]:
        """(fuente, id_proceso) de todo lo que hay en `procesos` (solo relevantes: son pocos miles como mucho)."""
        return {(r["fuente"], r["id_proceso"]) for r in self.leer("procesos", {"select": "fuente,id_proceso"})}

    def ultima_corrida_ok(self, tipo: str = "radar") -> dict | None:
        r = self._ok(self.s.get(f"{self.url}/corridas", params={
            "estado": "eq.ok", "tipo": f"eq.{tipo}", "order": "iniciada.desc", "limit": 1,
            "select": "id,iniciada,terminada,desde,estadisticas"}, timeout=60))
        filas = r.json()
        return filas[0] if filas else None

    def marcar_notificados(self, ids: list[int], tabla: str = "procesos") -> None:
        """Pone la marca de envío a los procesos (o contratos) que salieron en el boletín."""
        marca = datetime.now(timezone.utc).isoformat()
        for i in range(0, len(ids), 200):
            lote = ",".join(str(x) for x in ids[i:i + 200])
            self.actualizar(tabla, {"id": f"in.({lote})", "notificado": "is.null"}, {"notificado": marca})

    # ------------------------------------------------------------------
    def guardar_perfil(self, version: str, contenido: dict) -> None:
        self.upsert("perfiles", [{"version": version, "contenido": contenido}], "version")

    def iniciar_corrida(self, desde: datetime, version: str, tipo: str = "radar") -> int:
        return self.insertar("corridas", {"desde": desde.isoformat(timespec="seconds"),
                                          "perfil_version": version, "tipo": tipo})["id"]

    def cerrar_corrida(self, id_: int, estado: str, estadisticas: dict[str, Any] | None = None,
                       error: str | None = None) -> None:
        self.actualizar("corridas", {"id": f"eq.{id_}"}, {
            "estado": estado,
            "terminada": datetime.now(timezone.utc).isoformat(),
            "estadisticas": estadisticas,
            "error": error,
        })
