"""Cotejo: lo que pide un proceso contra lo que maneja Tikariy (productos/catalogo.json).

Uso:
  python -m radar.cotejo CO1.REQ.123                         # lectura rápida con el objeto/descripción del proceso
  python -m radar.cotejo CO1.REQ.123 --requerimientos anexo.pdf   # ítem por ítem con el anexo técnico (pdf/xlsx/csv/txt)
  python -m radar.cotejo --requerimientos lista.txt          # sin proceso: solo la lista
  python -m radar.cotejo --buscar "silla apilable plástica"  # buscar en el catálogo

No usa IA ni lee PDF del catálogo: compara palabras contra productos/catalogo.json (≈700 fichas, instantáneo).
Estados por ítem: LO TENEMOS (puntaje ≥ 0,70) · PARECIDO (≥ 0,45, revisar especificaciones) · NO LO MANEJAMOS.
Genera salida/cotejos/<id>.csv.
"""
from __future__ import annotations

import argparse
import csv
import logging
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from radar.productos import CATALOGO, cargar_catalogo, leer_pdf, normalizar

log = logging.getLogger("radar.cotejo")
RAIZ = Path(__file__).resolve().parent.parent

UMBRAL_TENEMOS = 0.70
UMBRAL_PARECIDO = 0.45

STOP = set("""
a al ante bajo con contra de del desde durante e en entre hacia hasta mediante para por segun sin so sobre tras y o u
el la los las un una unos unas lo le les su sus se que como cual cuales este esta estos estas ese esa esos esas
mas menos muy tipo clase marca unidad unidades und un. cada otro otra otros otras etc incluye incluido incluida
minimo maximo aprox aproximado aproximada referencia similar segun debe deben ser cual tal entre
cm mm mt mts m kg gr g lt lts litros litro x n/a no si
suministro adquisicion compra dotacion elemento elementos producto productos articulo articulos item items bien bienes
""".split())


def raiz(palabra: str) -> str:
    """Raíz muy simple en español: sin plural y sin vocal final (sillas→sill, plástico/plástica→plastic)."""
    w = palabra
    if len(w) > 4 and w.endswith("es") and not w.endswith("ues"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s"):
        w = w[:-1]
    if len(w) > 4 and w[-1] in "aeo":
        w = w[:-1]
    return w


def fichas(texto: str) -> list[str]:
    """Palabras significativas, ya reducidas a su raíz, en orden de aparición."""
    salida = []
    t = re.sub(r"\btipo ([a-z0-9])\b", r"tipo\1", normalizar(texto))  # "botiquín tipo B" → "tipob" (la letra importa)
    t = re.sub(r"\baudio\s*-?\s*visual", "audiovisual", t)
    for w in re.findall(r"[a-zñ0-9]+", t):
        if w in STOP or (len(w) < 3 and not w.isdigit()):
            continue
        salida.append(raiz(w))
    return salida


def coincide(a: str, b: str) -> bool:
    """Igual, o una es prefijo de la otra y casi del mismo largo (escolar/escolares sí; espuma/espumadera no)."""
    if a == b:
        return True
    corta, larga = (a, b) if len(a) <= len(b) else (b, a)
    return len(corta) >= 5 and larga.startswith(corta) and len(larga) - len(corta) <= 3


def palabras(texto: str) -> set[str]:
    """Palabras enteras, sin tildes ni mayúsculas. Para comparar sin el falso parecido de las raíces
    ("papelería" no es "papelera"; "secretaría" no es "secretos")."""
    return set(re.findall(r"[a-zñ0-9]+", normalizar(texto)))


def encaja(palabra: str, en: set[str]) -> bool:
    """`palabra` (o su plural) está en `en`. Con * al final vale como comienzo ("acuarel*").
    Con espacios es una frase y `en` debe traer la clave "_texto" (ver Indice.palabras)."""
    if " " in palabra:
        return f" {palabra} " in next((w for w in en if w.startswith(" ")), "")
    if palabra.endswith("*"):
        return any(w.startswith(palabra[:-1]) for w in en)
    formas = {palabra, f"{palabra}s", f"{palabra}es"}
    if palabra.endswith("z"):
        formas.add(f"{palabra[:-1]}ces")  # lápiz → lápices
    return bool(formas & en)


# Primeras palabras que no dicen qué es el producto ("SET DE…", "JUEGO DE…") y se saltan.
_PREFIJOS = {"set", "juego", "juegos", "kit", "caja", "par", "pack", "paquete", "libro"}
# Núcleos que en el texto de un proceso casi siempre significan otra cosa ("banco de proyectos",
# "en el marco de", "bajo la modalidad"): no bastan para sugerir la ficha.
NUCLEO_AMBIGUO = {"equipo", "equipos", "escritorio", "marco", "marcos", "bajo", "banco", "cambio", "cambios", "primera",
                  "modulo", "mueble", "muebles", "material", "materiales", "elemento", "elementos", "tabla",
                  "punto", "cuentas", "torre", "figuras", "uno", "tubos", "palo", "soporte", "contenedor",
                  # nombres de la tienda de tikariy.co que empiezan por una palabra genérica
                  "accesorios", "accesorio", "caja", "cajas", "bolsa", "plataforma", "recipiente", "bandeja",
                  "juego", "juegos", "set", "kit", "cubo", "mesa", "aros", "aro", "formacion", "fiesta"}


def nucleo_nombre(nombre: str) -> str:
    ws = [w for w in re.findall(r"[a-zñ0-9]+", normalizar(nombre)) if not w.isdigit()]
    ws = [w for w in ws if w not in STOP or w == "bajo"]  # "bajo" eléctrico: la palabra sí es el producto
    while len(ws) > 1 and ws[0] in _PREFIJOS:
        ws = ws[1:]
    return ws[0] if ws else ""


def es_libro(p: dict) -> bool:
    n = normalizar(f"{p.get('nombre') or ''}")
    return (n.startswith("libro") or "libros" in normalizar(p.get("catalogo") or "")
            or normalizar(p.get("categoria") or "").strip() == "libros")


# Para quién es: productos de primera infancia y procesos dirigidos a niños.
_INFANTIL = re.compile(r"\b(infantil(es)?|bebes?|kinder|cunas?|lactancia|lactantes?|primera infancia|"
                       r"\d+ meses|grupo de edad|parvulos?|preescolar)\b")
_CONTEXTO_NINOS = re.compile(r"\b(infantil(es)?|ninos?|ninas?|ninez|infancia|jardin(es)?|preescolar|transicion|"
                             r"cdi|hcb|fami|hogar(es)? comunitarios?|bebes?|lactantes?|kinder|guarderias?|"
                             r"parvulos?|ludotecas? infantil(es)?|aguinaldos?)\b")


def es_para_ninos(texto: str) -> bool:
    return bool(_CONTEXTO_NINOS.search(normalizar(texto)))


# Tallas, números y tamaños: "PETOS TALLA L/M/S" o "OLLA # 20/24/32" son la misma ficha para sugerir.
_VARIANTE = re.compile(r"\b(talla\s+\w+|n[o°º]?\s*\d+|#\s*\d+|\d+([.,]\d+)?\s*(\"|pulgadas?|cm|mm|m|l|lt|litros?|"
                       r"libras?|kg|gr|oz)?|grande|mediano|mediana|pequeno|pequena|tipo\s+[a-z])\b")


def base_nombre(nombre: str) -> str:
    return re.sub(r"\s+", " ", _VARIANTE.sub(" ", normalizar(re.sub(r'["”]', " ", nombre or "")))).strip()


# ---------------------------------------------------------------------------------------------
# Índice del catálogo
# ---------------------------------------------------------------------------------------------
@dataclass
class Indice:
    productos: list[dict]
    variantes: list[list[list[str]]] = field(default_factory=list)  # por producto: [fichas nombre, fichas análogo…]
    contexto: list[set[str]] = field(default_factory=list)  # por producto: categoría, material, color…
    idf: dict[str, float] = field(default_factory=dict)
    palabras: list[set[str]] = field(default_factory=list)  # por producto: palabras enteras del nombre y el análogo
    nucleo: list[str] = field(default_factory=list)         # por producto: primera palabra del nombre ("olla", "silla")
    libro: list[bool] = field(default_factory=list)         # libros y cuentos: no se sugieren para otra cosa
    infantil: list[bool] = field(default_factory=list)      # pensado para niños pequeños (silla infantil, cuna…)
    por_regla: dict[str, list[int]] = field(default_factory=dict)  # caché de candidatos_clase por clase/familia
    lineas: dict | None = None                                     # caché de lineas_catalogo

    @classmethod
    def construir(cls, productos: list[dict]) -> "Indice":
        ind = cls(productos)
        df: Counter = Counter()
        for p in productos:
            nombre = re.sub(r"^Libro:\s*", "", p["nombre"] or "")
            vs = [fichas(nombre)]
            for alt in re.split(r"[,;/]| O ", p.get("elemento_analogo") or ""):
                f = fichas(alt)
                if f and alt.strip().upper() not in ("NINGUNO", "N/A") and f != vs[0]:
                    vs.append(f)
            vs = [v for v in vs if v]
            ind.variantes.append(vs)
            specs = p.get("especificaciones") or {}
            ind.contexto.append(set(fichas(" ".join(filter(None, [
                p.get("categoria"), p.get("clasificacion"), p.get("categoria_general"),
                specs.get("Material"), specs.get("Color"), specs.get("Colores")])))))
            df.update({t for v in vs for t in v})
            texto_ficha = f"{nombre} {p.get('elemento_analogo') or ''}"
            # el texto completo va como un elemento más (empieza con espacio) para las frases de varias palabras
            ind.palabras.append(palabras(texto_ficha) | {" " + " ".join(re.findall(r"[a-zñ0-9]+", normalizar(texto_ficha))) + " "})
            # Las cartillas Mini Arco se llaman por su tema ("Física 1 - Cartilla Mini Arco"): su producto es la cartilla.
            ind.nucleo.append("cartilla" if re.search(r"\bcartilla", normalizar(nombre)) else nucleo_nombre(nombre))
            ind.libro.append(es_libro(p))
            ind.infantil.append(bool(_INFANTIL.search(normalizar(" ".join(filter(None, [
                p["nombre"], p.get("clasificacion"), p.get("categoria"), p.get("catalogo")]))))))
        n = len(productos)
        ind.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        return ind

    def peso(self, t: str) -> float:
        if t.isdigit():
            return 0.3  # medidas/tallas: ayudan a desempatar pero no definen el producto
        return self.idf.get(t, math.log(1 + len(self.productos)))  # palabra que no está en el catálogo: pesa mucho

    def puntaje(self, item: list[str], variante: list[str], contexto: set[str] = frozenset()) -> float:
        if not item or not variante:
            return 0.0
        cabeza = item[:6]  # el sustantivo y sus calificativos suelen ir al comienzo
        en_item = sum(self.peso(t) for t in set(variante) if any(coincide(t, u) for u in item))
        cob_producto = en_item / sum(self.peso(t) for t in set(variante))
        en_var = sum(self.peso(t) if any(coincide(t, v) for v in variante)
                     else 0.6 * self.peso(t) if any(coincide(t, c) for c in contexto) else 0.0
                     for t in set(cabeza))
        cob_item = en_var / sum(self.peso(t) for t in set(cabeza))
        primera = 0.1 if coincide(item[0], variante[0]) else 0.0  # misma palabra núcleo ("olla…" con "olla…")
        s = 0.55 * cob_producto + 0.35 * cob_item + primera
        # "Lo tenemos" exige que lo importante del ítem esté en el producto: "mesa trapezoidal" ≠ "mesa cubo".
        if cob_item < 0.6:
            s = min(s, UMBRAL_TENEMOS - 0.01)
        # Mismo sustantivo núcleo y poco común en el catálogo (extintor, botiquín…): al menos "parecido".
        if primera and self.peso(item[0]) >= 3.0:
            s = max(s, UMBRAL_PARECIDO)
        return max(0.0, min(1.0, s))

    def cobertura_en(self, texto: set[str], variante: list[str]) -> float:
        """Qué parte (ponderada) del nombre de un producto aparece en un texto ya convertido a fichas."""
        if not variante:
            return 0.0
        total = sum(self.peso(t) for t in set(variante))
        return sum(self.peso(t) for t in set(variante) if any(coincide(t, u) for u in texto)) / total

    def buscar(self, texto: str, limite: int = 5, unspsc: set[str] | None = None) -> list[tuple[float, dict]]:
        item = fichas(texto)
        num_item = {t for t in item if t.isdigit()}
        res = []
        for p, vs, ctx in zip(self.productos, self.variantes, self.contexto):
            s = max((self.puntaje(item, v, ctx) for v in vs), default=0.0)
            # Medidas/tallas: si ambos traen números y ninguno coincide (olla 10 L vs olla 25 L), baja.
            num_prod = {t for t in vs[0] if t.isdigit()} if vs else set()
            if num_item and num_prod and not (num_item & num_prod):
                s -= 0.1
            if unspsc and p.get("unspsc"):
                if p["unspsc"] in unspsc:
                    s += 0.10
                elif p["unspsc"][:6] in {u[:6] for u in unspsc}:
                    s += 0.05
            if s > 0:
                res.append((round(min(s, 1.0), 3), p))
        res.sort(key=lambda x: -x[0])
        return res[:limite]


def estado(puntaje: float) -> str:
    if puntaje >= UMBRAL_TENEMOS:
        return "LO TENEMOS"
    if puntaje >= UMBRAL_PARECIDO:
        return "PARECIDO"
    return "NO LO MANEJAMOS"


# ---------------------------------------------------------------------------------------------
# Lectura de la lista de requerimientos
# ---------------------------------------------------------------------------------------------
_COL_DESC = re.compile(r"descrip|elemento|[ií]tem|producto|bien|nombre|art[ií]culo|detalle|especificaci", re.I)
_COL_CANT = re.compile(r"cant", re.I)


def _limpiar_item(txt: str) -> tuple[str, str | None]:
    """Quita viñetas/numeración y separa una cantidad inicial ("12 sillas", "1. Silla", "- silla x 12")."""
    t = re.sub(r"\s+", " ", txt or "").strip(" -•*·\t")
    cant = None
    m = re.match(r"^(\d+(?:[.,]\d+)?)\s*(?:[-.)]\s+|\s+(?=[A-Za-zÁÉÍÓÚÑáéíóúñ]))", t)
    if m:
        t, cant = t[m.end():], m.group(1)
    m = re.search(r"\s+[xX]\s*(\d+)\s*$", t)
    if m:
        t, cant = t[: m.start()], m.group(1)
    return t.strip(), cant


def _desde_tabla(filas: list[list[str]]) -> list[dict]:
    """Busca la fila de encabezado con una columna de descripción y devuelve los ítems."""
    for i, fila in enumerate(filas[:15]):
        celdas = [(c or "").strip() for c in fila]
        candidatas = [k for k, c in enumerate(celdas) if _COL_DESC.search(c) and len(c) < 60]
        if not candidatas:
            continue
        # "DESCRIPCIÓN" antes que "ÍTEM" (que suele ser el número de fila)
        desc = next((k for k in candidatas if re.search(r"descrip|elemento|producto|nombre|bien", celdas[k], re.I)),
                    candidatas[0])
        cant = next((k for k, c in enumerate(celdas) if _COL_CANT.search(c) and len(c) < 30), None)
        items = []
        for f in filas[i + 1:]:
            if desc >= len(f) or not (f[desc] or "").strip():
                continue
            texto = re.sub(r"\s+", " ", f[desc]).strip()
            if len(texto) < 3 or not re.search(r"[A-Za-z]", texto):
                continue
            items.append({"item": texto, "cantidad": (f[cant] or "").strip() if cant is not None and cant < len(f) else None})
        if items:
            return items
    return []


def leer_requerimientos(ruta: Path) -> list[dict]:
    ext = ruta.suffix.lower()
    if ext == ".pdf":
        doc = leer_pdf(ruta)
        items: list[dict] = []
        for pg in doc:
            for t in pg.find_tables().tables:
                items += _desde_tabla(t.extract())
        if items:
            return items
        log.warning("No encontré tablas con columna de descripción en %s: uso cada línea del texto", ruta.name)
        lineas = [ln for pg in doc for ln in pg.get_text().splitlines()]
        return [{"item": t, "cantidad": c} for t, c in map(_limpiar_item, lineas) if len(t) >= 4 and re.search(r"[a-zA-Z]{3}", t)]
    if ext in (".csv", ".tsv"):
        texto = ruta.read_text(encoding="utf-8-sig", errors="replace")
        dialecto = csv.Sniffer().sniff(texto[:4000], delimiters=",;\t|")
        filas = list(csv.reader(texto.splitlines(), dialecto))
        return _desde_tabla(filas) or [{"item": t, "cantidad": c} for t, c in (_limpiar_item(f[0]) for f in filas if f) if t]
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError:
            raise SystemExit("Para leer Excel instale openpyxl (pip install openpyxl) o guarde la hoja como CSV.")
        libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        items = []
        for hoja in libro.worksheets:
            items += _desde_tabla([[("" if v is None else str(v)) for v in fila] for fila in hoja.iter_rows(values_only=True)])
        return items
    # Texto plano: un ítem por línea
    return [{"item": t, "cantidad": c}
            for t, c in map(_limpiar_item, ruta.read_text(encoding="utf-8", errors="replace").splitlines()) if t]


# ---------------------------------------------------------------------------------------------
# Cotejo
# ---------------------------------------------------------------------------------------------
def cotejar(items: list[dict], indice: Indice, unspsc: set[str] | None = None) -> list[dict]:
    salida = []
    for it in items:
        mejores = indice.buscar(it["item"], limite=3, unspsc=unspsc)
        s, p = mejores[0] if mejores else (0.0, None)
        salida.append({
            "item": it["item"],
            "cantidad": it.get("cantidad"),
            "estado": estado(s),
            "puntaje": s,
            "producto": p["nombre"] if p else None,
            "catalogo": p["catalogo"] if p else None,
            "ficha": f"{p['fuente']} #{p['codigo_ficha']} (pág. {p['pagina']})" if p else None,
            "alternativas": " | ".join(f"{q['nombre']} ({v:.2f})" for v, q in mejores[1:] if v >= UMBRAL_PARECIDO),
        })
    return salida


# El objeto de un proceso nombra líneas ("mobiliario escolar", "menaje", "instrumentos musicales"), no ítems:
# la lectura rápida compara contra los rótulos de línea del catálogo (segmento, categoría, clasificación).
# Claves ya en raíz (ver raiz()): "muebles" → "muebl", "asientos" → "asient".
SINONIMOS = {"didactic": "pedagogic", "ludic": "pedagogic", "muebl": "mobiliari", "deportiv": "deport",
             "asient": "sill"}
_ROTULOS_VACIOS = {"educativ", "consum", "devolutiv", "multiedad", "basic", "medi", "general", "otro", "nacional"}
# Primeras palabras demasiado generales para bastar solas ("material" pedagógico, "equipo" de apoyo…)
_NUCLEO_GENERICO = {"material", "element", "equip", "apoy", "jueg", "dotacion", "recurs", "articul", "implement",
                    "servici", "espaci", "zona", "area", "sala", "aula"}


def _con_sinonimos(tokens: list[str]) -> set[str]:
    return set(tokens) | {SINONIMOS[t] for t in tokens if t in SINONIMOS}


def lineas_catalogo(indice: Indice) -> dict[str, tuple[list[str], list[int]]]:
    """rótulo de línea → (palabras del rótulo en orden, índices de los productos que la componen).
    Se arma una vez por índice: no cambia entre procesos."""
    if indice.lineas is not None:
        return indice.lineas
    lineas: dict[str, tuple[list[str], list[int]]] = {}
    for i, p in enumerate(indice.productos):
        for campo in ("segmento", "categoria", "clasificacion", "categoria_general"):
            rotulo = re.sub(r"^[IVX]+[-.]?\s+", "", (p.get(campo) or "").strip(" -–·.")).strip()  # "VIII MATERIAL…"
            if not rotulo or re.search(r"edad|años|meses|\d", rotulo, re.I):
                continue
            toks = [t for t in dict.fromkeys(fichas(rotulo)) if t not in _ROTULOS_VACIOS]
            if not toks:
                continue
            clave = rotulo.capitalize()
            lineas.setdefault(clave, (toks, []))[1].append(i)
    indice.lineas = lineas
    return lineas


def lectura_rapida(proceso: dict, indice: Indice) -> list[dict]:
    """Sin anexo técnico: qué líneas del catálogo nombra el objeto del proceso, qué productos menciona por nombre
    y cuáles comparten la clase UNSPSC (6 dígitos)."""
    unspsc = {u for u in [proceso.get("unspsc_principal"), *(proceso.get("unspsc_adicionales") or [])] if u}
    texto = _con_sinonimos(fichas(f"{proceso.get('nombre') or ''}. {proceso.get('descripcion') or ''}"))
    esta = lambda t: any(coincide(t, u) for u in texto)  # noqa: E731
    salida, usados = [], set()

    def fila(tipo: str, linea: str, idx: list[int]) -> dict:
        ps = [indice.productos[i] for i in idx]
        cats = Counter(p["catalogo"] for p in ps)
        return {"tipo": tipo, "linea": linea, "fichas": len(ps), "_idx": idx,
                "catalogos": "; ".join(f"{c} ({n})" for c, n in cats.most_common()),
                "ejemplos": "; ".join(dict.fromkeys(p["nombre"] for p in ps))[:300]}

    # 1. Líneas del catálogo cuyo rótulo aparece completo en el objeto (se agrupan las que traen los mismos productos)
    por_conjunto: dict[frozenset, list[str]] = {}
    for rotulo, (toks, idx) in lineas_catalogo(indice).items():
        # Todo el rótulo, o su palabra núcleo si es específica ("menaje" basta para "Menaje de cocina")
        if all(esta(t) for t in toks) or (toks[0] not in _NUCLEO_GENERICO and len(toks[0]) >= 5 and esta(toks[0])):
            por_conjunto.setdefault(frozenset(idx), []).append(rotulo)
    for idx, rotulos in sorted(por_conjunto.items(), key=lambda x: -len(x[0])):
        if idx <= usados:  # ya cubierta por una línea más amplia (p. ej. "Mobiliario educativo" dentro de "Mobiliario")
            continue
        salida.append(fila("LÍNEA", " / ".join(sorted(rotulos)), sorted(idx)))
        usados |= idx
    # 2. Productos nombrados tal cual en el objeto ("televisor", "colchonetas") que no estén ya en una línea
    nombrados = [i for i, vs in enumerate(indice.variantes)
                 if i not in usados and vs and all(esta(t) for t in vs[0] if not t.isdigit())]
    if nombrados:
        salida.append(fila("NOMBRADO", "Productos mencionados por nombre", nombrados))
    # 3. Misma clase UNSPSC (solo el Anexo 1 del MEN trae código)
    clases = {u[:6] for u in unspsc}
    por_unspsc = [i for i, p in enumerate(indice.productos) if p.get("unspsc") and p["unspsc"][:6] in clases]
    if por_unspsc:
        salida.append(fila("UNSPSC", "Misma clase UNSPSC " + ", ".join(sorted(clases)), por_unspsc))
    return salida


def imprimir_lectura(filas: list[dict]) -> None:
    if not filas:
        print("Ninguna línea del catálogo aparece en el objeto del proceso: probablemente no es de Tikariy.")
        return
    for f in filas:
        print(f"[{f['tipo']}] {f['linea']} — {f['fichas']} fichas · {f['catalogos']}")
        print(f"      p. ej.: {f['ejemplos'][:160]}")


# ---------------------------------------------------------------------------------------------
# Cotejo automático (lo corre el bot por cada proceso; sin anexo técnico)
# ---------------------------------------------------------------------------------------------
MAPA_UNSPSC = RAIZ / "config" / "catalogo_unspsc.yaml"
MAPA_FICHAS = RAIZ / "config" / "fichas_por_clase.yaml"


def fichas_por_clase(ruta: Path = MAPA_FICHAS) -> dict[str, list[str]]:
    """Clase (6) o familia (4) UNSPSC → palabras que debe tener una ficha para servirle (ver el yaml)."""
    import yaml
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    return {str(k): [str(w) for w in (v or [])] for k, v in (datos.get("clases") or {}).items()}


def regla_clase(codigo: str, reglas: dict[str, list[str]]) -> list[str] | None:
    """Palabras de la clase del código; si no está, las de su familia; None si ninguna está en el mapa."""
    return reglas.get(codigo[:6], reglas.get(codigo[:4]))


def candidatos_clase(indice: "Indice", codigo: str, familias: list[set[str]],
                     reglas: dict[str, list[str]]) -> list[int]:
    """Fichas que le sirven a una categoría pedida. Con regla en fichas_por_clase.yaml: las que nombran ese tipo
    de producto (los libros, solo si la regla habla de libros). Sin regla: toda la familia, como antes.
    Siempre cuentan las fichas con el mismo código UNSPSC exacto (Anexo 1 del MEN)."""
    regla = regla_clase(codigo, reglas)
    exactos = {i for i, p in enumerate(indice.productos) if p.get("unspsc") and p["unspsc"] == codigo}
    if regla is None:
        return [i for i in range(len(indice.productos)) if i in exactos or any(codigo.startswith(f) for f in familias[i])]
    clave = codigo[:6] if codigo[:6] in reglas else codigo[:4]
    if clave not in indice.por_regla:  # se calcula una vez por clase y corrida, no por proceso
        # Un libro solo encaja con las palabras de libros; lo demás, con las otras ("estante para libros"
        # es un mueble, no una publicación).
        de_libros = [w for w in regla if w.startswith(("libro", "cuento"))]
        otras = [w for w in regla if w not in de_libros]
        indice.por_regla[clave] = [i for i in range(len(indice.productos))
                                   if any(encaja(w, indice.palabras[i]) for w in (de_libros if indice.libro[i] else otras))]
    # Los productos de la tienda tienen nombres más genéricos ("Tijeras para cocina", "Accesorios para vestuario"):
    # además de la palabra, su línea tiene que cubrir el código pedido.
    return sorted(exactos | {i for i in indice.por_regla[clave]
                             if not es_tienda(indice.productos[i]) or any(codigo.startswith(f) for f in familias[i])})


def familias_por_producto(productos: list[dict], ruta: Path = MAPA_UNSPSC) -> list[set[str]]:
    """Familias UNSPSC (4 dígitos) de cada ficha según config/catalogo_unspsc.yaml."""
    import yaml
    reglas = yaml.safe_load(ruta.read_text(encoding="utf-8"))["lineas"]
    salida = []
    for p in productos:
        fams: set[str] = set()
        for r in reglas:
            if r["catalogo"] != p["catalogo"]:
                continue
            if r.get("segmento") and normalizar(r["segmento"]) not in normalizar(p.get("segmento") or ""):
                continue
            if r.get("categoria") and normalizar(r["categoria"]) not in normalizar(p.get("categoria") or ""):
                continue
            fams |= set(map(str, r["familias"]))
        salida.append(fams)
    return salida


def huella_catalogo() -> str:
    import hashlib
    h = hashlib.sha1()
    for f in (CATALOGO, MAPA_UNSPSC, MAPA_FICHAS):
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


# Productos propios de la tienda de tikariy.co: van primero entre fichas parecidas (lo que Tikariy vende
# de verdad, con su referencia), sin pasar por encima de una ficha que encaja claramente mejor.
FUENTE_TIENDA = "TIKARIY-TIENDA"
BONO_TIENDA = 0.05


def es_tienda(p: dict) -> bool:
    return p.get("fuente") == FUENTE_TIENDA


def _ficha(p: dict, puntaje: float | None = None) -> dict:
    d = {"fuente": p["fuente"], "codigo_ficha": p["codigo_ficha"], "nombre": p["nombre"],
         "catalogo": p["catalogo"], "pagina": p["pagina"]}
    if puntaje is not None:
        d["puntaje"] = round(puntaje, 2)
    return d


def codigos_proceso(proceso: dict) -> list[str]:
    from radar import unspsc
    vistos = []
    for c in [proceso.get("unspsc_principal"), *(proceso.get("unspsc_adicionales") or [])]:
        c = unspsc.limpiar(c)
        if c and c not in vistos:
            vistos.append(c)
    return vistos


# Accesorios y repuestos: no deben encabezar las sugerencias cuando se pide el producto principal.
ACCESORIOS = {raiz(w) for w in ("cable", "cables", "atril", "soporte", "estuche", "funda", "repuesto", "accesorio",
                                "accesorios", "correa", "parche", "cuerdas", "baquetas", "boquilla", "adaptador",
                                "base", "tapa", "bolsa", "maleta")}


def ordenar_candidatos(indice: Indice, candidatos: list[int], codigo: str, nombre_clase: str,
                       texto_proc: set[str], para_ninos: bool | None = None) -> list[tuple[float, int]]:
    """Ordena las fichas de una categoría pedida de la más a la menos representativa:
    1. la categoría de la ficha coincide con la pedida ("Batería de cocina" → ollas, calderos, sartenes);
    2. lo que el objeto nombra, sin premiar las palabras comunes a toda la línea ("instrumentos musicales");
    3. mismo código o clase UNSPSC que la ficha (Anexo 1 del MEN);
    4. los accesorios y repuestos van al final, salvo que se pidan accesorios;
    5. si el proceso no es para niños (para_ninos=False), lo de primera infancia va al final: una junta de
       acción comunal no compra sillas infantiles."""
    if not candidatos:
        return []
    n = len(candidatos)

    def cat_tokens(p: dict) -> set[str]:
        return set(fichas(" ".join(filter(None, [p.get("categoria"), p.get("clasificacion"), p.get("segmento")]))))
    categorias = {i: cat_tokens(indice.productos[i]) for i in candidatos}
    df: Counter = Counter()
    for i in candidatos:
        df.update({t for v in indice.variantes[i] for t in v} | categorias[i])

    def local(t: str) -> float:  # peso dentro de la línea: lo que comparten casi todas las fichas no desempata
        return 0.3 if t.isdigit() else math.log(1 + n / df[t]) if df.get(t) else math.log(1 + n)

    def cobertura(palabras: set[str] | list[str], en: set[str] | list[str], peso) -> float:
        palabras = set(palabras)
        total = sum(peso(t) for t in palabras)
        return sum(peso(t) for t in palabras if any(coincide(t, u) for u in en)) / total if total else 0.0

    clase = [SINONIMOS.get(t, t) for t in fichas(nombre_clase) if t not in ("domestic", "uso", "general")]
    # Tipo de producto más común de la línea (sillas, mesas, ollas…): desempata cuando lo pedido es genérico
    nucleos = Counter(indice.variantes[i][0][0] for i in candidatos if indice.variantes[i] and indice.variantes[i][0])
    max_nucleo = max(nucleos.values(), default=1)
    pide_accesorios = bool(re.search(r"accesorio|pieza|repuesto|suministro", nombre_clase, re.I))
    salida = []
    for i in candidatos:
        p, vs = indice.productos[i], indice.variantes[i]
        nombre_tok = vs[0] if vs else []
        # 1. categoría: el peso general mantiene lo esencial ("instrumentos musicales"), el de la línea desempata ("aula")
        donde = categorias[i] | set(nombre_tok)
        s = 0.35 * cobertura(clase, donde, indice.peso) + 0.15 * cobertura(clase, donde, local)
        if (clase and nombre_tok and clase[0] not in _NUCLEO_GENERICO | {"set", "kit"}
                and coincide(clase[0], nombre_tok[0])):  # "Impresoras…" → IMPRESORA (no "Sets…" → SET DE …)
            s += 0.3
        if nombre_tok:
            s += 0.1 * nucleos[nombre_tok[0]] / max_nucleo
        s += 0.6 * max((cobertura(v, texto_proc, local) for v in vs), default=0)      # 2
        if p.get("unspsc"):                                                           # 3
            s += 0.5 if p["unspsc"] == codigo else 0.3 if p["unspsc"][:6] == codigo[:6] else 0
        if nombre_tok and nombre_tok[0] in ACCESORIOS and not pide_accesorios:       # 4
            s -= 0.4
        if para_ninos is False and indice.infantil[i]:                                # 5
            s -= 0.6
        if es_tienda(p):                                                              # 6
            s += BONO_TIENDA
        salida.append((round(s, 3), i))
    salida.sort(key=lambda x: (-x[0], not es_tienda(indice.productos[x[1]]), indice.productos[x[1]]["nombre"]))
    return salida


def elegir_distintas(indice: Indice, ranking: list[tuple[float, int]], maximo: int = 3) -> list[tuple[float, int]]:
    """Las primeras `maximo` fichas sin repetir producto: tallas y tamaños cuentan como uno
    (PETOS TALLA L, M y S → solo el primero)."""
    salida, vistos = [], set()
    for s, i in ranking:
        b = base_nombre(indice.productos[i]["nombre"])
        if b in vistos:
            continue
        vistos.add(b)
        salida.append((s, i))
        if len(salida) == maximo:
            break
    return salida


def cotejar_proceso(proceso: dict, indice: Indice, familias: list[set[str]],
                    reglas: dict[str, list[str]] | None = None) -> dict:
    """Cruce automático de un proceso contra el catálogo.
    · Cada código UNSPSC del proceso es un ítem pedido: LO TENEMOS si su familia está en una línea de Tikariy
      (o coincide exacto con una ficha), NO LO MANEJAMOS si no. Se listan las fichas que mejor encajan.
    · Además, las líneas y productos que el objeto nombra en texto (lectura_rapida)."""
    from radar import unspsc
    reglas = fichas_por_clase() if reglas is None else reglas
    items, sugeridos = [], {}
    texto = f"{proceso.get('nombre') or ''} {proceso.get('descripcion') or ''}"
    texto_proc = set(fichas(texto))
    palabras_proc = palabras(texto)
    para_ninos = es_para_ninos(texto)
    menciona_libros = any(encaja(w, palabras_proc) for w in ("libro", "cuento", "lectura", "literatura", "biblioteca"))
    for c in codigos_proceso(proceso):
        nombre = unspsc.nombre(c) or "(código sin nombre en el clasificador)"
        candidatos = candidatos_clase(indice, c, familias, reglas)
        ranking = elegir_distintas(indice, ordenar_candidatos(indice, candidatos, c, nombre, texto_proc, para_ninos))
        prods = [_ficha(indice.productos[i], s) for s, i in ranking]
        items.append({"item": nombre, "codigo": c, "estado": "LO TENEMOS" if candidatos else "NO LO MANEJAMOS",
                      "fichas_en_linea": len(candidatos), "productos": prods})
        for s, i in ranking:
            sugeridos.setdefault(i, s)
    lineas = [f for f in lectura_rapida(proceso, indice) if f["tipo"] != "UNSPSC"]  # los códigos ya van en items
    def sugerible(i: int) -> bool:  # un libro solo si el objeto habla de libros; lo infantil, solo si es para niños
        return (menciona_libros or not indice.libro[i]) and (para_ninos or not indice.infantil[i])

    for f in lineas:  # productos nombrados tal cual en el objeto: los más seguros
        if f["tipo"] == "NOMBRADO":
            for i in f["_idx"]:
                # y con su palabra núcleo entera en el texto: "parque infantil" no nombra el juego "parqués"
                if sugerible(i) and indice.nucleo[i] not in NUCLEO_AMBIGUO and encaja(indice.nucleo[i], palabras_proc):
                    sugeridos[i] = 1.0
    # Productos cuyo sustantivo núcleo (poco común) aparece entero en el objeto: "colchonetas" → colchoneta.
    # Palabra entera, no raíz: "secretaría" no trae "Secretos de dinosaurios" ni "papelería" la "Papelera".
    for i, vs in enumerate(indice.variantes):
        nucleo = indice.nucleo[i]
        if (vs and vs[0] and nucleo and nucleo not in NUCLEO_AMBIGUO and sugerible(i)
                and indice.peso(vs[0][0]) >= 3.0 and encaja(nucleo, palabras_proc)):
            sugeridos[i] = max(sugeridos.get(i, 0), 0.5 + 0.5 * indice.cobertura_en(texto_proc, vs[0]))
    total = len(items)
    tenemos = sum(it["estado"] == "LO TENEMOS" for it in items)
    cobertura = round(tenemos / total, 3) if total else None
    nombra = [f["linea"] for f in lineas if f["tipo"] in ("LÍNEA", "NOMBRADO")]
    if total:
        # Si trae códigos y no tenemos ninguno, nombrar una línea en el objeto no basta ("elementos de aseo"
        # con código de detergentes): bajo. Nombrarla solo sube a parcial cuando ya hay algo de cobertura.
        veredicto = ("alto" if cobertura >= 0.6 else
                     "parcial" if (cobertura >= 0.25 or (cobertura > 0 and nombra)) else "bajo")
    else:
        veredicto = "parcial" if nombra else "sin_datos"
    # Resumen de una línea para el boletín/dashboard
    si = list(dict.fromkeys(it["item"] for it in items if it["estado"] == "LO TENEMOS"))
    no = list(dict.fromkeys(it["item"] for it in items if it["estado"] != "LO TENEMOS"))
    partes = []
    if total:
        partes.append(f"Tenemos {tenemos} de {total} categorías pedidas" + (f": {', '.join(si[:4])}" if si else ""))
        if no:
            partes.append(f"no manejamos: {', '.join(no[:4])}" + ("…" if len(no) > 4 else ""))
    elif nombra:
        partes.append("Sin códigos UNSPSC; el objeto nombra: " + ", ".join(nombra[:4]))
    else:
        partes.append("Sin códigos UNSPSC ni líneas del catálogo en el objeto")
    orden = [(i, s) for s, i in elegir_distintas(indice, sorted(((s, i) for i, s in sugeridos.items()),
                                                                 key=lambda x: (-x[0], not es_tienda(indice.productos[x[1]]))),
                                                 maximo=12)]
    return {
        "proceso_id": proceso.get("id"),
        "veredicto": veredicto,
        "cobertura": cobertura,
        "items_total": total,
        "items_tenemos": tenemos,
        "resumen": "; ".join(partes),
        "items": items,
        "lineas": [{k: f[k] for k in ("tipo", "linea", "fichas", "catalogos", "ejemplos")} for f in lineas],
        "productos": [_ficha(indice.productos[i], s) for i, s in orden],
        "fuente_cotejo": "automatico",
    }


def fichas_para_tarjeta(cotejo: dict, maximo: int = 3) -> list[str]:
    """Nombres de las fichas a mostrar en una tarjeta del boletín: primero lo representativo de cada categoría
    pedida (items[].productos, ya ordenado por ordenar_candidatos), luego las sugeridas por el objeto.
    Sin repetidos: varias fichas del catálogo comparten nombre ("Papelera Administrativa")."""
    nombres: list[str] = []
    vistos: set[str] = set()
    grupos = [it.get("productos") or [] for it in cotejo.get("items") or []] + [cotejo.get("productos") or []]
    # una ficha por categoría en la primera vuelta, para que un proceso de 3 categorías muestre las 3
    for ronda in range(max((len(g) for g in grupos), default=0)):
        for g in grupos:
            if ronda < len(g):
                nombre = " ".join(str(g[ronda].get("nombre") or "").split())
                clave = normalizar(nombre)
                if g[ronda].get("fuente") == FUENTE_TIENDA and g[ronda].get("codigo_ficha"):
                    nombre = f"{nombre} ({g[ronda]['codigo_ficha']})"     # con la referencia de Tikariy
                if nombre and clave not in vistos:
                    vistos.add(clave)
                    nombres.append(nombre)
                    if len(nombres) == maximo:
                        return nombres
    return nombres


# Qué se coteja: procesos de la bandeja (→ cotejos) o contratos adjudicados del perfil (→ cotejos_contratos).
FUENTES = {
    "procesos": {"destino": "cotejos", "clave": "proceso_id",
                 "columnas": "id,id_proceso,nombre,descripcion,unspsc_principal,unspsc_adicionales"},
    "contratos": {"destino": "cotejos_contratos", "clave": "contrato_id",
                  "columnas": "id,objeto,descripcion,unspsc_principal"},
}


def ids_a_cotejar(db, tabla: str) -> list[int]:
    if tabla == "procesos":
        return [r["id"] for r in db.leer("v_bandeja", {"select": "id"})]
    return [r["id"] for r in db.leer("contratos", {"select": "id", "nivel": "in.(alta,media)"})]


def actualizar(db, ids: list[int] | None = None, forzar: bool = False, tabla: str = "procesos") -> dict:
    """Coteja los procesos de la bandeja (o los contratos alta/media con `tabla="contratos"`, o los `ids` dados)
    y guarda el resultado en `cotejos` (o `cotejos_contratos`). No toca los cotejos hechos con el anexo técnico
    (fuente_cotejo = 'anexo'). Sin `forzar`, solo recalcula los que no tienen cotejo o se calcularon con otra
    versión del catálogo."""
    conf = FUENTES[tabla]
    destino, clave = conf["destino"], conf["clave"]
    productos = cargar_catalogo()
    indice = Indice.construir(productos)
    familias = familias_por_producto(productos)
    reglas = fichas_por_clase()
    version = huella_catalogo()
    if ids is None:
        ids = ids_a_cotejar(db, tabla)
    previos = {}
    for k in range(0, len(ids), 200):
        lote = ",".join(map(str, ids[k:k + 200]))
        for r in db.leer(destino, {"select": f"{clave},fuente_cotejo,catalogo_version", clave: f"in.({lote})"}):
            previos[r[clave]] = r
    pendientes = [i for i in ids if not (previos.get(i, {}).get("fuente_cotejo") == "anexo"
                                         or (not forzar and previos.get(i, {}).get("catalogo_version") == version))]
    filas = []
    for k in range(0, len(pendientes), 200):
        lote = ",".join(map(str, pendientes[k:k + 200]))
        for p in db.leer(tabla, {"select": conf["columnas"], "id": f"in.({lote})"}):
            if tabla == "contratos":  # el objeto del contrato hace las veces del nombre del proceso
                p = {**p, "nombre": p.get("objeto")}
            r = cotejar_proceso(p, indice, familias, reglas)
            r[clave] = r.pop("proceso_id")
            filas.append({**r, "catalogo_version": version, "actualizado": datetime.now(timezone.utc).isoformat()})
    if filas:
        db.upsert(destino, filas, clave)
    c = Counter(f["veredicto"] for f in filas)
    return {"cotejados": len(filas), "sin_cambios": len(ids) - len(pendientes), **dict(c)}


def imprimir_automatico(r: dict) -> None:
    print(f"Veredicto: {r['veredicto'].upper()}  ·  {r['resumen']}\n")
    for it in r["items"]:
        prods = ", ".join(p["nombre"] for p in it["productos"]) if it["productos"] else ""
        print(f"  {it['codigo']}  {it['item'][:46]:<46}  {it['estado']:<15} {prods[:90]}")
    if r["lineas"]:
        print()
        imprimir_lectura(r["lineas"])
    if r["productos"]:
        print("\nFichas sugeridas para la oferta:")
        for p in r["productos"]:
            print(f"  - {p['nombre']}  [{p['catalogo']} · {p['fuente']} #{p['codigo_ficha']}, pág. {p['pagina']}]")


def resumen(filas: list[dict]) -> str:
    c = Counter(f["estado"] for f in filas)
    total = sum(c[e] for e in ("LO TENEMOS", "PARECIDO", "NO LO MANEJAMOS"))
    if not total:
        return ", ".join(f"{k}: {v}" for k, v in c.items())
    cob = (c["LO TENEMOS"] + 0.5 * c["PARECIDO"]) / total
    return (f"{total} ítems · lo tenemos {c['LO TENEMOS']} · parecido {c['PARECIDO']} · "
            f"no lo manejamos {c['NO LO MANEJAMOS']} · cobertura {cob:.0%}")


def imprimir(filas: list[dict]) -> None:
    ancho = 48
    for f in filas:
        item = (f["item"][: ancho - 1] + "…") if len(f["item"]) > ancho else f["item"]
        cant = f"{f['cantidad']:>5} " if f.get("cantidad") else "      "
        pts = f"{f['puntaje']:.2f}" if f["puntaje"] is not None else "  — "
        prod = f"{f['producto']}  [{f['ficha']}]" if f["producto"] and f["estado"] != "NO LO MANEJAMOS" else ""
        print(f"{cant}{item:<{ancho}}  {f['estado']:<15} {pts}  {prod}")


def guardar_csv(filas: list[dict], nombre: str) -> Path:
    carpeta = RAIZ / "salida" / "cotejos"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{re.sub(r'[^A-Za-z0-9._-]+', '_', nombre)}.csv"
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()) if filas else ["item"])
        w.writeheader()
        w.writerows(filas)
    return ruta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cotejo de procesos contra el catálogo de Tikariy")
    ap.add_argument("proceso", nargs="?", help="ID del proceso (CO1.REQ…), portafolio o referencia")
    ap.add_argument("--requerimientos", "-r", help="Anexo técnico o lista de ítems (pdf, xlsx, csv o txt)")
    ap.add_argument("--guardar", action="store_true", help="Guardar el resultado en la tabla cotejos")
    ap.add_argument("--todos", action="store_true", help="Cotejar toda la bandeja y guardar (lo que hace el bot)")
    ap.add_argument("--forzar", action="store_true", help="Con --todos: recalcular aunque el catálogo no haya cambiado")
    ap.add_argument("--adjudicados", action="store_true",
                    help="Con --todos: cotejar los contratos adjudicados (alta/media) en vez de la bandeja")
    ap.add_argument("--buscar", "-b", help="Buscar un texto en el catálogo y mostrar los 5 más parecidos")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not CATALOGO.exists():
        log.error("Falta %s: corra primero  python -m radar.productos --extraer", CATALOGO)
        return 1
    productos = cargar_catalogo()
    indice = Indice.construir(productos)

    if args.buscar:
        for s, p in indice.buscar(args.buscar, limite=5):
            print(f"{s:.2f}  {estado(s):<15} {p['nombre']}  [{p['catalogo']} · {p['fuente']} #{p['codigo_ficha']}, pág. {p['pagina']}]")
        return 0

    from radar.supabase_db import Supabase
    if args.todos:
        print(actualizar(Supabase(), forzar=args.forzar, tabla="contratos" if args.adjudicados else "procesos"))
        return 0

    proceso = None
    if args.proceso:
        from radar.ficha import buscar
        db = Supabase()
        proceso = buscar(db, args.proceso)
        if not proceso:
            log.error("No encontré el proceso %s en la base", args.proceso)
            return 1
        print(f"\n{proceso['id_proceso']} · {proceso.get('entidad')}\n{proceso['nombre']}\n")
    if not (proceso or args.requerimientos):
        ap.print_help()
        return 1

    nombre = proceso["id_proceso"] if proceso else Path(args.requerimientos).stem
    if not args.requerimientos:
        r = cotejar_proceso(proceso, indice, familias_por_producto(productos))
        imprimir_automatico(r)
        if args.guardar:
            db.upsert("cotejos", [{**{k: v for k, v in r.items()}, "catalogo_version": huella_catalogo(),
                                   "actualizado": datetime.now(timezone.utc).isoformat()}], "proceso_id")
            print("\nGuardado en cotejos.")
        print("\nPara ítem por ítem con especificaciones, pase el anexo técnico con --requerimientos.")
        return 0

    items = leer_requerimientos(Path(args.requerimientos))
    if not items:
        log.error("No pude sacar ítems de %s", args.requerimientos)
        return 1
    unspsc = set(codigos_proceso(proceso)) if proceso else None
    filas = cotejar(items, indice, unspsc)
    imprimir(filas)
    ruta = guardar_csv(filas, nombre)
    print(f"\n{resumen(filas)}\nCSV: {ruta}")
    if args.guardar and proceso:
        total = sum(f["estado"] != "MISMO UNSPSC" for f in filas)
        tenemos = sum(f["estado"] == "LO TENEMOS" for f in filas)
        parecido = sum(f["estado"] == "PARECIDO" for f in filas)
        cob = (tenemos + 0.5 * parecido) / total if total else None
        db.upsert("cotejos", [{
            "proceso_id": proceso["id"], "fuente_cotejo": "anexo", "cobertura": round(cob, 3) if cob is not None else None,
            "veredicto": "sin_datos" if cob is None else "alto" if cob >= 0.6 else "parcial" if cob >= 0.25 else "bajo",
            "items_total": total, "items_tenemos": tenemos, "resumen": "Con anexo técnico: " + resumen(filas),
            "items": [{"item": f["item"], "cantidad": f["cantidad"], "estado": f["estado"], "puntaje": f["puntaje"],
                       "productos": [{"nombre": f["producto"], "catalogo": f["catalogo"], "ficha": f["ficha"]}]
                       if f["producto"] and f["estado"] != "NO LO MANEJAMOS" else []} for f in filas],
            "catalogo_version": huella_catalogo(), "actualizado": datetime.now(timezone.utc).isoformat()}], "proceso_id")
        print("Guardado en cotejos (fuente: anexo; el bot ya no lo sobrescribe).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
