"""Filtro y puntaje preliminar de relevancia para Tikariy.

No usa IA: es rápido, explicable y gratis. La IA (fase 2) solo analiza
los procesos que este filtro marca como relevantes.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any


def normalizar_texto(s: str | None) -> str:
    """Minúsculas, sin tildes ni ñ, solo letras y números separados por un espacio."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def _formas(palabra: str) -> list[str]:
    """La palabra y su posible singular, para que "instrumentos musicales" encuentre también
    "instrumento musical" (antes un término en plural no reconocía el singular)."""
    formas = [palabra]
    if len(palabra) > 4 and palabra.endswith("es"):
        formas += [palabra[:-2], palabra[:-1]]        # musicales → musical; juguetes → juguete
    elif len(palabra) > 4 and palabra.endswith("s"):
        formas.append(palabra[:-1])                   # instrumentos → instrumento
    return formas


def _patron(termino: str, singular: bool = False) -> re.Pattern:
    t = normalizar_texto(termino)
    # Cada palabra admite plural (s/es); con `singular`, un término en plural también encuentra el singular.
    # Solo para productos: en contexto, "niños" encontraría "fenómeno de El Niño".
    formas = _formas if singular else (lambda p: [p])
    cuerpo = r"\s+".join("(?:" + "|".join(re.escape(f) for f in formas(p)) + r")(?:s|es)?" for p in t.split())
    return re.compile(r"\b" + cuerpo + r"\b")


class Terminos:
    def __init__(self, lista: list[str], singular: bool = False):
        vistos = {}
        for t in lista:
            n = normalizar_texto(t)
            if n and n not in vistos:
                vistos[n] = _patron(n, singular)
        self._patrones = vistos

    def buscar(self, texto_norm: str) -> list[str]:
        hallados = [t for t, p in self._patrones.items() if p.search(texto_norm)]
        # Quita los términos contenidos en otro más largo ("didactico" dentro de "material didactico")
        return [t for t in hallados
                if not any(t != o and f" {t} " in f" {o} " for o in hallados)]


@dataclass
class Resultado:
    relevante: bool
    puntaje: int
    nivel: str | None
    motivo: str
    urgente: bool
    coincidencias: dict[str, Any] = field(default_factory=dict)

    def a_fila(self) -> dict:
        return {
            "relevante": self.relevante,
            "puntaje": self.puntaje,
            "nivel": self.nivel,
            "motivo": self.motivo,
            "urgente": self.urgente,
            "coincidencias": self.coincidencias,
        }


class Filtro:
    def __init__(self, perfil: dict):
        self.p = perfil
        t = perfil["terminos"]
        self.producto = Terminos(t["producto"], singular=True)
        self.contexto = Terminos(t["contexto"])
        self.compra = Terminos(t["compra"])
        self.exclusion = Terminos(t["exclusion"])
        # Papelería y útiles: puntúan como producto, pero no salvan de la exclusión de imprenta.
        self.producto_sec = Terminos(t.get("producto_secundario", []), singular=True)
        # Imprenta y publicidad: Tikariy no imprime. Solo la salva un producto o UNSPSC principal.
        self.exclusion_imprenta = Terminos(t.get("exclusion_imprenta", []))
        mod = perfil["modalidades"]
        self.mod_excluir = [normalizar_texto(x) for x in mod["excluir_si_contiene"]]
        self.mod_salvo = [normalizar_texto(x) for x in mod.get("salvo_si_contiene", [])]
        rup = perfil.get("rup") or {}
        self.tiene_rup = bool(rup.get("tiene", True))
        self.mod_rup = [normalizar_texto(x) for x in rup.get("exigen_si_contiene", [])]
        self.familias = {str(k) for k in perfil["unspsc_familias"].keys()}
        self.familias_sec = {str(k) for k in (perfil.get("unspsc_secundarias") or {}).keys()} - self.familias
        self.regiones = {normalizar_texto(r) for r in perfil["regiones"]["prioritarias"]}
        self.region_dura = bool(perfil["regiones"].get("filtro_duro"))
        self.cmin = perfil["cuantia"]["minimo"]
        self.cmax = perfil["cuantia"]["maximo"]
        self.cmax_sin_rup = perfil["cuantia"].get("maximo_sin_rup", self.cmax)
        self.dias_urgente = perfil["cierre"]["dias_urgente"]
        self.pts = perfil["puntaje"]

    # ------------------------------------------------------------------
    def modalidad_excluida(self, modalidad: str | None) -> bool:
        m = normalizar_texto(modalidad)
        if not m:
            return False
        if any(x in m for x in self.mod_excluir):
            return not any(s in m for s in self.mod_salvo)
        return False

    def exige_rup(self, modalidad: str | None) -> bool:
        m = normalizar_texto(modalidad)
        return bool(m) and any(x in m for x in self.mod_rup)

    def tope(self, modalidad: str | None) -> int:
        """Monto máximo según la modalidad: más alto donde no se exige RUP."""
        return self.cmax if self.exige_rup(modalidad) else self.cmax_sin_rup

    def familias_coincidentes(self, proc: dict, secundarias: bool = False) -> list[str]:
        codigos = [proc.get("unspsc_principal")] + list(proc.get("unspsc_adicionales") or [])
        grupo = self.familias_sec if secundarias else self.familias
        return sorted({c[:4] for c in codigos if c and c[:4] in grupo})

    # ------------------------------------------------------------------
    def evaluar(self, proc: dict, ahora: datetime | None = None, solo_tema: bool = False) -> Resultado:
        """Con `solo_tema` (contratos ya adjudicados) no se miran modalidad, cierre, cuantía ni región:
        solo si el objeto tiene que ver con lo que vende Tikariy."""
        ahora = ahora or datetime.now()
        texto = normalizar_texto(" ".join(filter(None, [proc.get("nombre"), proc.get("descripcion")])))

        prod_pri = self.producto.buscar(texto)
        prod_sec = [t for t in self.producto_sec.buscar(texto) if t not in prod_pri]
        prod = prod_pri + prod_sec
        ctx = self.contexto.buscar(texto)
        cmp_ = self.compra.buscar(texto)
        exc_imp = self.exclusion_imprenta.buscar(texto)
        exc = self.exclusion.buscar(texto) + exc_imp
        fam = self.familias_coincidentes(proc)
        fam_sec = self.familias_coincidentes(proc, secundarias=True)
        region = normalizar_texto(proc.get("departamento")) in self.regiones
        precio = proc.get("precio_base") or 0
        cmax = self.tope(proc.get("modalidad"))

        cierre = proc.get("fecha_cierre")
        cierre_dt = datetime.fromisoformat(cierre) if cierre else None
        urgente = bool(cierre_dt and ahora <= cierre_dt <= ahora + timedelta(days=self.dias_urgente))

        coinc = {"producto": prod, "contexto": ctx, "compra": cmp_, "exclusion": exc,
                 "unspsc": fam + fam_sec, "region_prioritaria": region}

        def descartar(motivo: str) -> Resultado:
            return Resultado(False, 0, None, motivo, False, coinc)

        # 1. Filtros duros
        if not solo_tema:
            if self.modalidad_excluida(proc.get("modalidad")):
                return descartar(f"Modalidad excluida: {proc.get('modalidad')}")
            if cierre_dt and cierre_dt < ahora:
                return descartar("Proceso ya cerrado")
            if precio and not (self.cmin <= precio <= cmax):
                return descartar(f"Cuantía fuera de rango: ${precio:,.0f}".replace(",", "."))
            if self.region_dura and not region:
                return descartar("Fuera de las regiones prioritarias")

        # 2. Coincidencia temática
        principal = bool(prod_pri or fam)                 # líneas principales de Tikariy
        fuerte = principal or bool(prod_sec or fam_sec)   # o la secundaria (papelería, arte, oficina)
        contexto_compra = bool(ctx and cmp_)
        if not (fuerte or contexto_compra):
            return descartar("Sin coincidencia con el perfil")
        if exc_imp and not principal:
            return descartar(f"Imprenta o publicidad: {', '.join(exc_imp[:3])}")
        if exc and not fuerte:
            return descartar(f"Exclusión sin producto: {', '.join(exc[:3])}")

        # 3. Puntaje preliminar
        pts = 0
        razones = []
        if prod:
            pts += self.pts["producto"]
            if len(prod) >= 2:
                pts += self.pts["producto_extra"]
            razones.append("producto: " + ", ".join(prod[:3]))
            if ctx:
                pts += self.pts["contexto_bono"]
        elif contexto_compra:
            pts += self.pts["contexto_compra"]
            razones.append(f"contexto: {ctx[0]} + {cmp_[0]}")
        if fam:
            pts += self.pts["unspsc"]
            razones.append("UNSPSC " + ", ".join(fam))
        elif fam_sec:
            pts += self.pts.get("unspsc_secundaria", self.pts["unspsc"])
            razones.append("UNSPSC secundario " + ", ".join(fam_sec))
        if region:
            pts += self.pts["region_prioritaria"]
        if precio and self.cmin <= precio <= cmax and not solo_tema:
            pts += self.pts["cuantia_en_rango"]
        if exc:
            pts += self.pts["penalizacion_exclusion"]
            razones.append("ojo: " + ", ".join(exc[:2]))
        if not precio and not solo_tema:
            razones.append("sin precio publicado")
        pts = max(0, min(100, pts))

        nivel = ("alta" if pts >= self.pts["umbral_alta"]
                 else "media" if pts >= self.pts["umbral_media"] else "baja")
        # 4. Sin RUP no se puede presentar: queda visible, pero en baja (fuera del boletín) y sin urgencia.
        if not solo_tema and not self.tiene_rup and self.exige_rup(proc.get("modalidad")):
            coinc["requiere_rup"] = True
            razones.insert(0, "requiere RUP y Tikariy no lo tiene")
            nivel, urgente = "baja", False
        return Resultado(True, pts, nivel, "; ".join(razones), urgente, coinc)
