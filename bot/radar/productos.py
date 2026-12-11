"""Catálogo de productos de Tikariy: extrae las fichas técnicas de los PDF de `productos/` una sola vez.

Uso:
  python -m radar.productos --extraer     # lee productos/*.pdf y escribe productos/catalogo.json
  python -m radar.productos --cargar      # sube productos/catalogo.json a la tabla `productos` de Supabase
  python -m radar.productos --tienda      # relee la tienda de tikariy.co y la suma al catálogo (a mano, cuando cambie)

Formatos reconocidos (por contenido, no por nombre de archivo):
  · Fichas ICBF A*.G10.PP ("FICHA TÉCNICA No. N" + campos con etiqueta)
  · Anexo 1 fichas MEN básica y media ("Ficha técnica No. PA-PR-002", con UNSPSC)
  · Manual de Dotaciones MEN 2015 (título + "DESCRIPCIÓN Y USO" + tabla de partes)
  · Kits HCB FAMI BienVenir (cantidad + ELEMENTO + especificación)
  · Libros especializados primera infancia (No. / Título / Autor / Editorial por edad)
Un PDF que no encaja (p. ej. un pliego) queda registrado en `documentos_sin_catalogo`.

Además de los PDF, el catálogo lleva los productos propios de la tienda de tikariy.co ("Tikariy · Tienda"):
se leen de los datos estructurados (schema.org Product) de cada página del sitemap y se guardan en
productos/tienda_tikariy.json, para que --extraer los vuelva a sumar sin pedir el sitio otra vez.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
import unicodedata
from pathlib import Path

log = logging.getLogger("radar.productos")

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "productos"
CATALOGO = CARPETA / "catalogo.json"
TIENDA = CARPETA / "tienda_tikariy.json"     # copia de la tienda de tikariy.co (la escribe --tienda)
INDICE_CSV = CARPETA / "catalogo_indice.csv"  # una línea por producto, sin texto largo: para mirar o buscar rápido
COLUMNAS_INDICE = ("catalogo", "fuente", "codigo_ficha", "nombre", "elemento_analogo", "categoria", "clasificacion",
                   "unspsc", "vida_util", "archivo", "pagina")

# Líneas de encabezado/pie que se repiten en cada página de los anexos ICBF.
_RUIDO = re.compile(
    r"^(PROCESO|PROMOCIÓN Y PREVENCIÓN|Versión \d+|Página \d+ de \d+|\d{2}/\d{2}/\d{4}|"
    r"A\d+\.G[O0\d]+\.(MT\d+\.)?PP|¡Antes de imprimir.*|Cualquier copia impresa.*|.*COPIA NO CONTROLADA\.?|"
    r"ANEXO (FICHAS TÉCNICAS|SELECCIÓN Y COMPRA|CONFORMACIÓN Y ORIENTACIÓN).*|PEDAGÓGICO|PARA PRIMERA INFANCIA|"
    r"EL SERVICIO HCB FAMI BIENVENIR)$"
)


# ---------------------------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------------------------
def normalizar(texto: str | None) -> str:
    """minúsculas, sin tildes, solo letras/números/espacios (para buscar y comparar)."""
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ñ#/.,\- ]", " ", t)).strip()


def unir(lineas: list[str]) -> str:
    """Une líneas partidas (a veces una palabra por línea) en un párrafo."""
    return re.sub(r"\s+", " ", " ".join(lineas)).strip()


def es_mayuscula(linea: str) -> bool:
    letras = [c for c in linea if c.isalpha()]
    return len(letras) >= 2 and all(c.isupper() for c in letras)


def lineas_limpias(texto: str) -> list[str]:
    salida = []
    for ln in texto.splitlines():
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln and not _RUIDO.match(ln):
            salida.append(ln)
    return salida


def ruta_larga(p: Path) -> str:
    """Windows no abre rutas de más de 260 caracteres sin el prefijo \\\\?\\ (la carpeta está en OneDrive)."""
    s = str(p.resolve())
    if os.name == "nt" and not s.startswith("\\\\?\\"):
        s = "\\\\?\\" + s
    return s


def leer_pdf(p: Path):
    import pymupdf  # dependencia solo para extraer; el resto del radar no la necesita
    with open(ruta_larga(p), "rb") as fh:
        return pymupdf.open(stream=fh.read(), filetype="pdf")


def _producto(**campos) -> dict:
    base = dict.fromkeys((
        "fuente", "catalogo", "archivo", "pagina", "codigo_ficha", "nombre", "elemento_analogo", "segmento",
        "categoria_general", "categoria", "clasificacion", "clase_bien", "unspsc", "descripcion",
        "especificaciones", "requerimientos", "unidad_medida", "vida_util", "texto"))
    base.update(campos)
    if base["especificaciones"] is None:
        base["especificaciones"] = {}
    return base


# ---------------------------------------------------------------------------------------------
# 1. Fichas ICBF A*.G10.PP
# ---------------------------------------------------------------------------------------------
ETIQUETAS_ICBF = {
    "ELEMENTO ANÁLOGO": "elemento_analogo",
    "SEGMENTO": "segmento",
    "CATEGORÍA GENERAL": "categoria_general",
    "CLASIFICACIÓN": "clasificacion",
    "CATEGORÍA": "categoria",
    "CLASE DEL BIEN": "clase_bien",
    "IMAGEN DE REFERENCIA": None,
    "IMAGEN": None,
    "DESCRIPCIÓN Y USO": "descripcion",
    "ESPECIFICACIONES TÉCNICAS": "_specs",
    "UNIDAD DE MEDIDA": "unidad_medida",
    "REQUERIMIENTOS TÉCNICOS": "_req",
    "REQUERIMIENTOS DE SEGURIDAD": "_req",
    "REQUERIMIENTOS DE SALUBRIDAD": "_req",
    "CARACTERÍSTICAS PARTICULARES": "_req",
    "CARACTERÍSTICA PARTICULARES": "_req",
    "NORMATIVA": "_req",
    # Rótulos recortados en algunas fichas (la caja del PDF corta la palabra)
    "SEGMENT": "segmento",
    "CATEGOR": "categoria",
    "CLASIFIC": "clasificacion",
    "CLASE": "clase_bien",
}
_ETIQ_ORDEN = sorted(ETIQUETAS_ICBF, key=len, reverse=True)


def _etiqueta(linea: str) -> tuple[str, str] | None:
    """Si la línea empieza con una etiqueta ICBF devuelve (etiqueta, resto de la línea)."""
    for et in _ETIQ_ORDEN:
        if linea == et or linea.startswith(et + " "):
            return et, linea[len(et):].strip()
    return None


_PEGADAS = ("ELEMENTO ANÁLOGO", "ESPECIFICACIONES TÉCNICAS", "UNIDAD DE MEDIDA", "REQUERIMIENTOS TÉCNICOS",
            "REQUERIMIENTOS DE SEGURIDAD", "REQUERIMIENTOS DE SALUBRIDAD", "NORMATIVA")


def partir_etiquetas(lineas: list[str]) -> list[str]:
    """A veces el PDF pega una etiqueta al texto anterior ("TELEVISOR ELEMENTO ANÁLOGO TELEVISOR LCD")."""
    salida: list[str] = []
    for ln in lineas:
        if salida and salida[-1] == "ELEMENTO" and ln.startswith("ANÁLOGO"):  # etiqueta partida en dos líneas
            salida.pop()
            ln = "ELEMENTO " + ln
        for et in _PEGADAS:
            k = ln.find(" " + et)
            if k > 0:
                salida.append(ln[:k].strip())
                ln = ln[k + 1:]
                break
        # Cajas recortadas en el PDF: "MOVIL DE CUNA SEGMENT VIII MATERIAL PEDAGÓGICO CATEGOR …"
        ln = re.sub(r" SEGMENT .*$", "", ln)
        salida.append(ln)
    return salida


def vida_util(valor: str | None) -> str | None:
    """Solo la vida útil ("7 años", "3 a 5 años", "Material fungible"), sin el texto que se desborda detrás."""
    if not valor:
        return None
    m = re.match(r"\s*(\d+(?:[.,]\d+)?(?:\s*(?:a|-)\s*\d+)?\s*(?:años?|meses|horas)?)", valor, re.I)
    if m and m.group(1).strip():
        v = m.group(1).strip()
        return v if re.search(r"[a-zñ]", v, re.I) else f"{v} años"
    m = re.match(r"(Material fungible|Ilimitada|Indefinida)", valor, re.I)
    return m.group(1).capitalize() if m else None


_EDAD = re.compile(r"((?:Extra)?[Ee]dad de .*?años(?: en adelante)?|Todas las edades|\d+ años en adelante|"
                   r"(?:Educación )?[Bb][aá]sica y [Mm]edia|[Mm]ultiedad)")


def pares_especificaciones(lineas: list[str]) -> dict[str, str]:
    """ESPECIFICACIONES TÉCNICAS viene como CLAVE (mayúsculas, a veces en varias líneas) y luego su valor.
    Un valor corto en mayúsculas justo tras la clave (p. ej. "PVC") se toma como valor, no como clave."""
    specs: dict[str, list[str]] = {}
    clave: str | None = None
    partes: list[str] = []
    en_clave = False
    for ln in lineas:
        # "ALTO (Aprox.)", "ANCHO (Min.)": el paréntesis en minúsculas no impide que sea clave
        sin_nota = re.sub(r"\s*\((aprox|min|máx|max)\.?\)\s*", " ", ln, flags=re.I).strip()
        if sin_nota and es_mayuscula(sin_nota) and not (en_clave and len(sin_nota) <= 5):
            partes = partes + [sin_nota] if en_clave else [sin_nota]
            en_clave = True
            continue
        if en_clave:
            clave = unir(partes)
            specs.setdefault(clave, [])
            en_clave = False
        if clave:
            specs[clave].append(ln)
    return {k.capitalize(): unir(v) for k, v in specs.items() if v}


def parse_icbf(texto_paginas: list[str], archivo: str) -> list[dict]:
    todo = "\n".join(f"\x00{i + 1}\n{t}" for i, t in enumerate(texto_paginas))
    codigo = re.search(r"\b(A\d+\.G10\.PP)\b", todo)
    fuente = codigo.group(1) if codigo else "ICBF"
    titulo = re.search(r"ANEXO FICHAS TÉCNICAS CATEGORÍA ([^\n]+?)\s*\n(?:([A-ZÁÉÍÓÚÑ ]+)\s*\n)?A\d", todo)
    catalogo = "ICBF · " + (unir([titulo.group(1), titulo.group(2) or ""]).title() if titulo else fuente)
    productos = []
    trozos = re.split(r"FICHA TÉCNICA No\.\s*", todo)
    for trozo in trozos[1:]:
        pagina = len(re.findall(r"\x00", todo[: todo.find(trozo)]))
        m = re.match(r"(\d+)\s*\n", trozo)
        if not m:
            continue
        lineas = partir_etiquetas([ln for ln in lineas_limpias(trozo[m.end():]) if not ln.startswith("\x00")])
        nombre, i = [], 0
        while i < len(lineas) and not _etiqueta(lineas[i]):
            nombre.append(lineas[i])
            i += 1
        secciones: dict[str, list[str]] = {}
        actual = None
        for ln in lineas[i:]:
            et = _etiqueta(ln)
            if et:
                actual = ETIQUETAS_ICBF[et[0]]
                if actual == "_req":
                    secciones.setdefault("_req", []).append(et[0].capitalize() + ":")
                if et[1] and actual:
                    secciones.setdefault(actual, []).append(et[1])
                continue
            if actual:
                secciones.setdefault(actual, []).append(ln)
        specs = pares_especificaciones(secciones.get("_specs", []))
        vida = vida_util(next((v for k, v in specs.items() if "VIDA" in k.upper()), None))
        productos.append(_producto(
            fuente=fuente, catalogo=catalogo, archivo=archivo, pagina=pagina, codigo_ficha=m.group(1),
            nombre=unir(nombre).rstrip(" .") or None,
            elemento_analogo=unir(secciones.get("elemento_analogo", [])) or None,
            segmento=unir(secciones.get("segmento", [])) or None,
            categoria_general=unir(secciones.get("categoria_general", [])) or None,
            categoria=unir(secciones.get("categoria", [])) or None,
            clasificacion=unir(secciones.get("clasificacion", [])) or None,
            clase_bien=unir(secciones.get("clase_bien", [])) or None,
            descripcion=unir(secciones.get("descripcion", [])) or None,
            especificaciones=specs,
            requerimientos="\n".join(secciones.get("_req", [])) or None,
            unidad_medida=unir(secciones.get("unidad_medida", [])) or None,
            vida_util=vida,
            texto=unir(lineas),
        ))
    return productos


# ---------------------------------------------------------------------------------------------
# 2. Anexo 1 fichas técnicas MEN básica y media (con UNSPSC)
# ---------------------------------------------------------------------------------------------
_A1_ETIQUETAS = re.compile(
    r"^(Fecha|Clasificación|CLASIFICACIÓN|Imagen|Especificaciones Técnicas|DESCRIPCI[OÓ]N T[EÉ]CNICA|"
    r"DESCRIPCI[OÓ]N Y USO|DIMENSIONES|DESCRIPCI[OÓ]N|DIMENSI[OÓ]N \(mm\)|TOLERANCIA|REQUERIMIENTOS T[EÉ]CNICOS|"
    r"Categoría general\.?.*|Segmento|Ficha técnica No\.|Código UNSPSC\.?|Material:|Colores:|Contenido mínimo:|"
    r"Vida útil mínima:|Nota:.*|características similares.*|especificaciones técnicas\.)$"
)
_A1_GENERICAS = re.compile(
    r"^(El color de los elementos|El material de los elementos|Debe ser de material no t[oó]xico|Si aplica,? debe incluir|"
    r"Debe incluir un manual|aprovechar su vida útil|Se debe poder limpiar|para aprovechar su vida)", re.I)


def _valor_tras(lineas: list[str], etiqueta: str) -> list[str]:
    """Líneas que siguen a `etiqueta` hasta la próxima etiqueta."""
    for i, ln in enumerate(lineas):
        if ln == etiqueta:
            vals = []
            for sig in lineas[i + 1:]:
                if _A1_ETIQUETAS.match(sig) or sig.endswith(":"):
                    break
                vals.append(sig)
            return vals
    return []


def parse_men_anexo1(texto_paginas: list[str], archivo: str) -> list[dict]:
    # Una ficha empieza en la página que dice "Ficha técnica No."; las páginas siguientes sin ese rótulo la continúan.
    fichas: list[tuple[int, list[str]]] = []
    for i, t in enumerate(texto_paginas):
        lineas = [ln.strip() for ln in t.splitlines() if ln.strip()]
        if "Ficha técnica No." in lineas:
            fichas.append((i + 1, lineas))
        elif fichas:
            fichas[-1][1].extend(lineas)
    productos = []
    for pagina, lineas in fichas:
        texto = "\n".join(lineas)
        codigo = re.search(r"\b([A-Z]{2,3}-PR-\d{2,4})\b", texto)
        unspsc = re.search(r"Código UNSPSC\.?\s*\n(\d{8})\b", texto) or re.search(r"^(\d{8})$", texto, re.M)
        nombre = next((m.group(2) for ln in lineas
                       if (m := re.match(r"^([A-Z]{2,3})-(?!PR-\d)(.+)$", ln))), None)
        cat = re.search(r"Categoría general\.?\s*\n?(.*?)\s*(?:Segmento)?\s*$", texto, re.M)
        cat_val = (cat.group(1) if cat else "").strip()
        if not cat_val:
            m = re.search(r"Categoría general\.?\s*\n(.+)", texto)
            cat_val = re.sub(r"\s*Segmento$", "", m.group(1)).strip() if m else ""
        seg = re.search(r"(?:^|\s)Segmento\s*\n(.+)", texto)
        # Descripción: si "DESCRIPCIÓN Y USO" trae texto debajo, ese; si no, el párrafo justo antes de "Imagen".
        desc = [ln for ln in _valor_tras(lineas, next((ln for ln in lineas if re.match(r"DESCRIPCI[OÓ]N Y USO$", ln)), ""))
                if not re.match(r"^[A-Z]{2,3}-", ln) and not _A1_GENERICAS.match(ln)]
        if not desc and "Imagen" in lineas:
            j = lineas.index("Imagen") - 1
            while j >= 0 and not _A1_ETIQUETAS.match(lineas[j]) and not _A1_GENERICAS.match(lineas[j]) \
                    and not re.match(r"^([A-Z]{2,3}-|\d{8}$|\d+/\d+/\d{4}$)", lineas[j]) and len(lineas[j]) > 3:
                desc.insert(0, lineas[j])
                j -= 1
        specs = {}
        for et in ("Material:", "Colores:", "Contenido mínimo:", "Vida útil mínima:"):
            v = unir(_valor_tras(lineas, et))
            if v:
                specs[et.rstrip(":")] = v
        req = [ln for ln in _valor_tras(lineas, next((ln for ln in lineas if re.match(r"REQUERIMIENTOS T[EÉ]CNICOS$", ln)), ""))
               if not _A1_GENERICAS.match(ln)]
        clasif = _EDAD.search(unir(_valor_tras(lineas, "CLASIFICACIÓN"))) or _EDAD.search(texto)
        clasif = clasif.group(1) if clasif else None
        productos.append(_producto(
            fuente="MEN-ANEXO1", catalogo="MEN · Fichas técnicas básica y media", archivo=archivo, pagina=pagina,
            codigo_ficha=codigo.group(1) if codigo else None,
            nombre=nombre.strip() if nombre else None,
            segmento=seg.group(1).strip() if seg else None,
            categoria_general=re.sub(r"^Materia[l]? [Pp]edag[oó]gico$", "Material Pedagógico", cat_val) or None,
            categoria=seg.group(1).strip() if seg else None,
            clasificacion=clasif,
            unspsc=unspsc.group(1) if unspsc else None,
            descripcion=unir(desc) or None,
            especificaciones=specs,
            requerimientos="\n".join(req) or None,
            vida_util=vida_util(specs.get("Vida útil mínima")),
            texto=unir(lineas),
        ))
    return productos


# ---------------------------------------------------------------------------------------------
# 3. Manual de Dotaciones MEN 2015
# ---------------------------------------------------------------------------------------------
def parse_men_manual(texto_paginas: list[str], archivo: str) -> list[dict]:
    lineas: list[tuple[int, str]] = []
    for i, t in enumerate(texto_paginas):
        lineas.extend((i + 1, ln.strip()) for ln in t.splitlines() if ln.strip())
    inicios = [k for k, (_, ln) in enumerate(lineas) if ln == "DESCRIPCIÓN Y USO"]
    productos = []
    titulos: list[tuple[int, int, str, str | None]] = []  # (inicio_titulo, idx_desc, nombre, seccion)
    seccion_actual = None
    for k in inicios:
        j, nombre = k - 1, []
        while j >= 0 and es_mayuscula(lineas[j][1]) and not lineas[j][1].startswith("Ministerio"):
            nombre.insert(0, lineas[j][1])
            j -= 1
        previa = lineas[j][1] if j >= 0 else ""
        if previa and not re.match(r"^\d+$", previa) and not previa.startswith("Ministerio") and len(previa) < 60:
            seccion_actual = previa
        titulos.append((j + 1, k, unir(nombre), seccion_actual))
    for n, (ini, k, nombre, seccion) in enumerate(titulos):
        fin = titulos[n + 1][0] if n + 1 < len(titulos) else len(lineas)
        cuerpo = [ln for _, ln in lineas[k + 1: fin]
                  if not re.match(r"^(Ministerio de Educación Nacional|\d+)$", ln)]
        desc, req, actual = [], [], "desc"
        for ln in cuerpo:
            if ln == "DESCRIPCIÓN TÉCNICA":
                actual = "tabla"
            elif ln.startswith("REQUERIMIENTOS"):
                actual = "req"
            elif actual == "desc":
                desc.append(ln)
            elif actual == "req":
                req.append(ln)
        productos.append(_producto(
            fuente="MEN-MANUAL-2015", catalogo="MEN · Manual de Dotaciones 2015", archivo=archivo,
            pagina=lineas[k][0], codigo_ficha=str(n + 1), nombre=nombre.title() if nombre else None,
            categoria=seccion, categoria_general="Dotación escolar",
            descripcion=unir(desc) or None, requerimientos=unir(req) or None,
            texto=unir(["DESCRIPCIÓN Y USO"] + cuerpo),
        ))
    return productos


# ---------------------------------------------------------------------------------------------
# 4. Kits HCB FAMI BienVenir
# ---------------------------------------------------------------------------------------------
def parse_kits_fami(texto_paginas: list[str], archivo: str) -> list[dict]:
    lineas: list[tuple[int, str]] = []
    for i, t in enumerate(texto_paginas):
        lineas.extend((i + 1, ln) for ln in lineas_limpias(t))
    productos, kit = [], "Kit de bienvenida"
    k = 0
    actual: dict | None = None
    cuerpo: list[str] = []

    def cerrar():
        if actual:
            actual["descripcion"] = unir(cuerpo)[:600] or None
            actual["texto"] = unir([actual["nombre"]] + cuerpo)
            productos.append(actual)

    while k < len(lineas):
        pag, ln = lineas[k]
        if ln.startswith("Kit de materiales"):
            kit = "Kit de materiales para encuentros grupales"
        if ln.startswith("Listado libros"):
            break
        sig = lineas[k + 1][1] if k + 1 < len(lineas) else ""
        if re.fullmatch(r"\d{1,3}", ln) and es_mayuscula(sig) and sig != "N/A":
            cerrar()
            nombre, k = [], k + 1
            while k < len(lineas) and es_mayuscula(lineas[k][1]) and lineas[k][1] != "N/A":
                nombre.append(lineas[k][1])
                k += 1
            actual = _producto(fuente="FAMI-KITS", catalogo="ICBF · Kits HCB FAMI BienVenir", archivo=archivo,
                               pagina=pag, codigo_ficha=str(len(productos) + 1), nombre=unir(nombre).title(),
                               categoria=kit, categoria_general="Kits FAMI",
                               especificaciones={"Cantidad por kit": ln})
            cuerpo = []
            continue
        if actual and ln not in ("N/A", "Opción 1", "Opción 2"):
            cuerpo.append(ln)
        k += 1
    cerrar()
    # Libros opcionales del kit (Título / Autores / Editorial)
    texto = "\n".join(ln for _, ln in lineas)
    for m in re.finditer(r"Título:\s*(.+?)\s*\nAutores?:\s*(.+?)\s*\nEditorial:\s*(.+?)\s*$", texto, re.M):
        pag = next((p for p, ln in lineas if ln.startswith("Título:") and m.group(1) in ln), None)
        productos.append(_producto(
            fuente="FAMI-KITS", catalogo="ICBF · Kits HCB FAMI BienVenir", archivo=archivo, pagina=pag,
            codigo_ficha=f"L{len(productos) + 1}", nombre=f"Libro: {m.group(1)}", categoria="Libros",
            categoria_general="Literatura infantil", especificaciones={"Autor": m.group(2), "Editorial": m.group(3)},
            descripcion=f"{m.group(1)} — {m.group(2)} ({m.group(3)})", texto=m.group(0).replace("\n", " ")))
    return productos


# ---------------------------------------------------------------------------------------------
# 5. Libros especializados para primera infancia (tabla por columnas)
# ---------------------------------------------------------------------------------------------
def parse_libros(doc, archivo: str) -> list[dict]:
    productos, columnas, edad = [], None, None
    for np_, pagina in enumerate(doc):
        palabras = pagina.get_text("words")  # x0, y0, x1, y1, texto, bloque, línea, n
        cab = {w[4]: w[0] for w in palabras if w[4] in ("Título", "Autor/ilustrador", "Editorial", "Carátula")}
        if len(cab) == 4:
            columnas = (cab["Título"] - 5, cab["Autor/ilustrador"] - 5, cab["Editorial"] - 5, cab["Carátula"] - 5)
        if not columnas:
            continue
        # Rangos de edad ("• De 0 a 2 años") con su altura, para asignar cada fila al rango que la precede.
        edades = sorted((b[1], re.search(r"De \d+ a \d+ años", b[4]).group(0)) for b in pagina.get_text("blocks")
                        if re.search(r"De \d+ a \d+ años", b[4]))
        filas = sorted({round(w[1]) for w in palabras if w[0] < columnas[0] and re.fullmatch(r"\d{1,3}", w[4])
                        and 60 < w[1] < 720})
        for n, y in enumerate(filas):
            y_fin = filas[n + 1] if n + 1 < len(filas) else 720
            en_fila = [w for w in palabras if y - 2 <= w[1] < y_fin - 2]
            celdas = ["", "", ""]
            for w in sorted(en_fila, key=lambda w: (round(w[1]), w[0])):
                for c in range(3):
                    if columnas[c] <= w[0] < columnas[c + 1]:
                        celdas[c] += " " + w[4]
            titulo, autor, editorial = (unir([c]) for c in celdas)
            # "• De 0 a 2 años" + encabezado de la tabla: el número del rango no es una fila de libro
            if not titulo or "Título" in titulo.split():
                continue
            edad = next((e for ye, e in reversed(edades) if ye < y), edad)
            num = next(w[4] for w in palabras if round(w[1]) == y and w[0] < columnas[0])
            productos.append(_producto(
                fuente="ICBF-LIBROS", catalogo="ICBF · Libros primera infancia", archivo=archivo, pagina=np_ + 1,
                codigo_ficha=f"{edad or ''} #{num}".strip(), nombre=f"Libro: {titulo}", categoria="Libros",
                categoria_general="Literatura infantil", clasificacion=edad,
                especificaciones={"Autor/ilustrador": autor, "Editorial": editorial},
                descripcion=f"{titulo} — {autor} ({editorial})", texto=f"{titulo} {autor} {editorial} {edad or ''}"))
    return productos


# ---------------------------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------------------------
def detectar_formato(texto: str) -> str | None:
    if "FICHA TÉCNICA No." in texto:
        return "icbf"
    if "Código UNSPSC" in texto and "Ficha técnica No." in texto:
        return "men_anexo1"
    if "DESCRIPCIÓN Y USO" in texto and "DESCRIPCIÓN TÉCNICA" in texto and "Ministerio de Educación Nacional" in texto:
        return "men_manual"
    if "HCB FAMI BIENVENIR" in texto and "KITS" in texto:
        return "kits_fami"
    if "LIBROS ESPECIALIZADOS" in texto:
        return "libros"
    return None


def quitar_repetidas(productos: list[dict]) -> list[dict]:
    """Fichas idénticas dentro de un mismo documento (el Anexo 1 del MEN repite los instrumentos musicales en
    dos secciones): misma fuente, nombre y texto. Se deja la primera. Lo que solo comparte el nombre (el Manual
    de Dotaciones pone "Tablero" en el aula, la sala docente y la biblioteca, con otra descripción) se conserva."""
    vistos, salida = set(), []
    for p in productos:
        clave = (p["fuente"], normalizar(p["nombre"]), normalizar(p.get("texto")))
        if clave not in vistos:
            vistos.add(clave)
            salida.append(p)
    return salida


def deduplicar_codigos(productos: list[dict]) -> list[dict]:
    """(fuente, codigo_ficha) debe ser único para el upsert: repetidos reciben sufijo -2, -3…"""
    vistos: dict[tuple, int] = {}
    for p in productos:
        clave = (p["fuente"], p["codigo_ficha"])
        if clave in vistos:
            vistos[clave] += 1
            p["codigo_ficha"] = f"{p['codigo_ficha']}-{vistos[clave]}"
        else:
            vistos[clave] = 1
    return productos


# ---------------------------------------------------------------------------------------------
# Tienda de tikariy.co
# ---------------------------------------------------------------------------------------------
SITEMAP_TIENDA = "https://tikariy.co/sitemap.xml"
FUENTE_TIENDA, CATALOGO_TIENDA = "TIKARIY-TIENDA", "Tikariy · Tienda"

# Línea de cada producto de la tienda (el sitio no publica la categoría). Gana la primera que encaja,
# sobre el nombre sin tildes; los MIN… son Mini Arco. Las líneas dan las familias UNSPSC
# (config/catalogo_unspsc.yaml) y salen en el panel.
LINEAS_TIENDA = [
    ("Emergencia", r"extintor|botiquin|camilla|tabla espinal|megafono|linterna|cuerda de evacuacion"),
    ("Musicales", r"tambor|maraca|claves|caja china|palo de lluvia|guiro|pander|xilofono|triangulo|sonajero|"
                  r"campanas|flauta|maracatan|oceano|gallina|\brana\b|pajaro carpintero"),
    ("Juego simbólico y ludoteca", r"disfra|titere|teatrino|juego de cocina|set de cocina|mercado|medico|"
                                   r"herramienta|vestuario|de vestir|muneca|peluche|traje|\bbata\b|antifaz|corona|"
                                   r"gafas|peluca|maquillaje|tutu|fiesta|collar|diadema|explorador|granja|caballito|"
                                   r"frutas|juguete"),
    ("Juegos de mesa", r"domino|ajedrez|cartas|bingo|jenga|genius|cranium|rummy|twister|astucia|tangram|soma"),
    ("Psicomotor y deportivos", r"espuma|psicomot|polimotor|\baros?\b|balon|pelota|saltarin|tunel|paracaidas|"
                                r"coordinacion|colchoneta de texturas|tapete|pimpon|correpasillo|empuje|arrastre|"
                                r"punteria|hula|bomba para inflar"),
    ("Didácticos", r"rompecabeza|bloque|encaj|enhebrar|ensarte|encadenable|prisma|cubo|construccion|armable|"
                   r"logico|habilidad|pesos|percepcion|movil|espejo|experimento|tablero|guante|telas|plataforma|"
                   r"armatodo|agua y arena|mesa de luz"),
    ("Mobiliario y descanso", r"cama|cuna|nido|silla|mesa|mueble|estante|perchero|casillero|archivador|escritorio|"
                              r"cambiador|hamaca|colchoneta|sabana|cobija|borde|puff|grada|levantapies|carpa|"
                              r"caja plastica|canasta|estiba|bacinilla|cojin"),
    ("Cocina y menaje", r"olla|caldero|paila|sarten|cuchar|cubierto|estufa|nevera|congelador|refrigeracion|"
                        r"licuadora|procesador|balanza de alimento|gramera|termometro|jarra|platero|ponchera cocina|"
                        r"recipiente|bandeja|espumadera|colador|taza|cuchillo|tablas? para picar|tazon|macerador|"
                        r"molde|molinillo|pala para torta|pinza|rallador|tenedor|tijeras para cocina|vajilla|"
                        r"plato|vaso|babero|tarros|olleta"),
    ("Aseo", r"caneca|balde|papelera|ponchera|punto ecologico|toalla"),
    ("Equipos y salud", r"reproductor|\btv\b|televisor|ventilador|lavadora|balanza|infantometro|tallimetro|soporte"),
]


def linea_tienda(sku: str, nombre: str) -> str:
    if (sku or "").upper().startswith("MIN"):
        return "Mini Arco"
    n = normalizar(nombre)
    return next((linea for linea, patron in LINEAS_TIENDA if re.search(patron, n)), "Otros")


def ficha_tienda(producto: dict, url: str) -> dict:
    """Un producto schema.org de tikariy.co con la forma de las fichas del catálogo."""
    oferta = producto.get("offers") or {}
    if isinstance(oferta, list):
        oferta = oferta[0] if oferta else {}
    sku = str(producto.get("sku") or "").strip() or url.rstrip("/").rsplit("/", 1)[-1]
    nombre = " ".join(str(producto.get("name") or "").split())
    descripcion = " ".join(str(producto.get("description") or "").split()) or None
    linea = linea_tienda(sku, nombre)
    disponible = str(oferta.get("availability") or "").rsplit("/", 1)[-1] or None
    especificaciones = {"Referencia": sku, "Enlace": url,
                        "Precio público": oferta.get("price"), "Disponibilidad": disponible}
    return {
        "fuente": FUENTE_TIENDA, "catalogo": CATALOGO_TIENDA, "archivo": "tikariy.co", "pagina": None,
        "codigo_ficha": sku, "nombre": nombre, "elemento_analogo": None, "segmento": linea,
        "categoria_general": None, "categoria": linea, "clasificacion": None, "clase_bien": None, "unspsc": None,
        "descripcion": descripcion, "especificaciones": {k: v for k, v in especificaciones.items() if v not in (None, "")},
        "requerimientos": None, "unidad_medida": None, "vida_util": None,
        "texto": " ".join(filter(None, [nombre, descripcion])),
    }


def productos_de_pagina(pagina: str) -> list[dict]:
    """Bloques schema.org de tipo Product de una página."""
    salida = []
    for bloque in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', pagina, re.S):
        try:
            datos = json.loads(bloque)
        except ValueError:
            continue
        for d in datos if isinstance(datos, list) else [datos]:
            if isinstance(d, dict) and d.get("@type") == "Product" and d.get("name"):
                salida.append(d)
    return salida


def leer_tienda(pausa: float = 0.4) -> list[dict]:
    """Recorre las páginas de producto del sitemap de tikariy.co (sitio público, sin la /api/ que robots.txt
    excluye) y devuelve sus fichas."""
    import time
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (compatible; RadarTikariy/1.0)"
    r = s.get(SITEMAP_TIENDA, timeout=60)
    r.raise_for_status()
    urls = list(dict.fromkeys(re.findall(r"<loc>(https://tikariy\.co/store/product/[^<]+)</loc>", r.text)))
    fichas_tienda, fallidas = [], []
    for url in urls:
        try:
            pagina = s.get(url, timeout=60)
            pagina.raise_for_status()
            fichas_tienda += [ficha_tienda(p, url) for p in productos_de_pagina(pagina.text)[:1]]
        except Exception as e:  # una página caída no frena el resto
            fallidas.append(url)
            log.warning("No se pudo leer %s: %s", url, e)
        time.sleep(pausa)
    log.info("Tienda: %s productos de %s páginas (%s fallidas)", len(fichas_tienda), len(urls), len(fallidas))
    if len(fallidas) > len(urls) / 4:
        raise RuntimeError(f"Fallaron {len(fallidas)} de {len(urls)} páginas de la tienda: no se actualiza")
    return fichas_tienda


def cargar_tienda(ruta: Path = TIENDA) -> list[dict]:
    return json.loads(ruta.read_text(encoding="utf-8"))["productos"] if ruta.exists() else []


def con_tienda(productos: list[dict], tienda: list[dict]) -> list[dict]:
    """Catálogo con la tienda al final, reemplazando la versión anterior de la tienda."""
    return deduplicar_codigos([p for p in productos if p["fuente"] != FUENTE_TIENDA] + tienda)


def extraer(carpeta: Path = CARPETA) -> dict:
    productos, sin_catalogo, hashes = [], [], {}
    for pdf in sorted(carpeta.glob("*.pdf"), key=lambda p: p.name.lower()):
        doc = leer_pdf(pdf)
        paginas = [pg.get_text() for pg in doc]
        texto = "\n".join(paginas)
        h = hashlib.sha1(texto.encode("utf-8")).hexdigest()
        if h in hashes:
            log.info("%s es copia de %s: se omite", pdf.name, hashes[h])
            continue
        hashes[h] = pdf.name
        formato = detectar_formato(texto)
        if formato == "icbf":
            nuevos = parse_icbf(paginas, pdf.name)
        elif formato == "men_anexo1":
            nuevos = parse_men_anexo1(paginas, pdf.name)
        elif formato == "men_manual":
            nuevos = parse_men_manual(paginas, pdf.name)
        elif formato == "kits_fami":
            nuevos = parse_kits_fami(paginas, pdf.name)
        elif formato == "libros":
            nuevos = parse_libros(doc, pdf.name)
        else:
            sin_catalogo.append({"archivo": pdf.name, "paginas": len(paginas), "motivo": "no es un catálogo de fichas"})
            log.info("%s: sin fichas de producto (se registra como documento de referencia)", pdf.name)
            continue
        nuevos = [p for p in nuevos if p["nombre"]]
        log.info("%s → %s (%s productos)", pdf.name, formato, len(nuevos))
        productos.extend(nuevos)
    productos = deduplicar_codigos(quitar_repetidas(productos))
    return {"productos": con_tienda(productos, cargar_tienda()), "documentos_sin_catalogo": sin_catalogo}


def resumen(catalogo: dict) -> str:
    from collections import Counter
    c = Counter(p["catalogo"] for p in catalogo["productos"])
    filas = [f"  {n:>4}  {k}" for k, n in c.most_common()]
    return "\n".join(filas + [f"  {sum(c.values()):>4}  TOTAL"])


def escribir_indice(productos: list[dict], ruta: Path = INDICE_CSV) -> None:
    import csv
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNAS_INDICE, extrasaction="ignore")
        w.writeheader()
        w.writerows(productos)


def cargar_catalogo(ruta: Path = CATALOGO) -> list[dict]:
    return json.loads(ruta.read_text(encoding="utf-8"))["productos"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Catálogo de productos de Tikariy")
    ap.add_argument("--extraer", action="store_true", help="Leer productos/*.pdf y escribir productos/catalogo.json")
    ap.add_argument("--cargar", action="store_true", help="Subir productos/catalogo.json a Supabase")
    ap.add_argument("--tienda", action="store_true",
                    help="Releer la tienda de tikariy.co y sumarla a productos/catalogo.json (sin releer los PDF)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not (args.extraer or args.cargar or args.tienda):
        ap.print_help()
        return 1
    if args.extraer:
        cat = extraer()
        CATALOGO.write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
        escribir_indice(cat["productos"])
        print(f"Catálogo escrito en {CATALOGO}\nÍndice: {INDICE_CSV}\n{resumen(cat)}")
    if args.tienda:
        tienda = leer_tienda()
        TIENDA.write_text(json.dumps({"fuente": SITEMAP_TIENDA, "productos": tienda}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
        cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
        cat["productos"] = con_tienda(cat["productos"], tienda)
        CATALOGO.write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
        escribir_indice(cat["productos"])
        print(f"Tienda: {len(tienda)} productos en {TIENDA}\n{resumen(cat)}")
    if args.cargar:
        from radar.supabase_db import Supabase
        db = Supabase()
        filas = cargar_catalogo()
        db.upsert("productos", filas, conflicto="fuente,codigo_ficha")
        # Fichas que ya no están en el catálogo (se quitó un PDF o cambió un código): se borran de la tabla.
        vigentes = {(p["fuente"], p["codigo_ficha"]) for p in filas}
        sobran = [r["id"] for r in db.leer("productos", {"select": "id,fuente,codigo_ficha"})
                  if (r["fuente"], r["codigo_ficha"]) not in vigentes]
        for i in range(0, len(sobran), 200):
            db._ok(db.s.delete(f"{db.url}/productos", params={"id": f"in.({','.join(map(str, sobran[i:i + 200]))})"},
                               timeout=60))
        print(f"{len(filas)} productos cargados en Supabase" + (f" ({len(sobran)} viejos borrados)" if sobran else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
