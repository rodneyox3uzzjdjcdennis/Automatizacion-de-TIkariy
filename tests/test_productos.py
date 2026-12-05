"""Pruebas del catálogo de productos (radar/productos.py) y del cotejo (radar/cotejo.py).
Los fragmentos son texto real de los PDF de productos/ (tomado el 2026-12-04), recortado."""
import tempfile
import unittest
from pathlib import Path

from radar import cotejo, productos

PAGINA_ICBF = """
PROCESO
PROMOCIÓN Y PREVENCIÓN
ANEXO FICHAS TÉCNICAS CATEGORÍA ASEO
A1.G10.PP
08/07/2025
Versión 1
Página 3 de 10
¡Antes de imprimir este documento… piense en el medio ambiente!
Cualquier copia impresa de este documento se considera como COPIA NO CONTROLADA.
FICHA TÉCNICA No. 2
PONCHERA DE LAVANDERÍA
ELEMENTO ANÁLOGO
CANASTA, CESTO
SEGMENTO
I ASEO
CATEGORÍA GENERAL
ASEO
CLASIFICACIÓN
LAVADO
CATEGORÍA
PLÁSTICOS
CLASE DEL BIEN
CONSUMO
IMAGEN
DESCRIPCIÓN Y USO
Recipiente de plástico, de base redonda o rectangular, para
almacenar, remojar y lavar la ropa sucia.
ESPECIFICACIONES TÉCNICAS
ALTO (Aprox.)
24
cm
MATERIAL
Polipropileno (PP)
COLOR
Variado
VIDA ÚTIL MÍNIMA
7
años
IMAGEN DE REFERENCIA
UNIDAD DE MEDIDA
Unidad
REQUERIMIENTOS TÉCNICOS
Liviana y resistente con manijas integradas.
NORMATIVA
Nota: O la normatividad que se encuentre vigente por parte de la Entidad Competente.
"""

# Ficha con la etiqueta partida en dos líneas y pegada al nombre (pasa en equipos de apoyo).
PAGINA_ICBF_PARTIDA = """
FICHA TÉCNICA No. 83
TELEVISOR
ELEMENTO
ANÁLOGO
TELEVISOR LCD O
SUPERIOR
SEGMENTO
V EQUIPOS DE APOYO
DESCRIPCIÓN Y USO
Televisor de 40” pulgadas, con tecnología LED o superior.
ESPECIFICACIONES  TÉCNICAS
MATERIAL
PVC
VIDA ÚTIL MÍNIMA
10 años Baja lenguas 2 En madera
"""

PAGINA_MEN_ANEXO1 = """Fecha
Clasificación
Nota: Las imágenes son de referencia, el elemento puede tener unas
características similares, siempre y cuando cumpla o mejore las
especificaciones técnicas.
DESCRIPCIÓN TECNICA
DESCRIPCIÓN Y USO
PA-ACUARELAS
Ficha técnica No.
PA-PR-002
Código UNSPSC.
60121221
27/03/2025
Categoría general.
Material Pedagógico Segmento
Papelería
Basica y media
El color de los elementos debe ser uniforme y continuo, no presentar manchas o zonas decoloradas
Set de acuarelas no tóxicas diseñado para uso escolar, ideal para niños y jóvenes en actividades artísticas.
Imagen
Especificaciones Técnicas
Material:
Pigmentos no tóxicos, aglutinantes naturales y glicerina
Colores:
12 colores diferentes incluyendo el negro
Vida útil mínima:
2 años
CLASIFICACIÓN
3 años en adelante
REQUERIMIENTOS TÉCNICOS
Deben ser solubles al agua
"""

PAGINA_KITS = """Kit de bienvenida para las niñas, los niños, las mujeres y personas en estado de gestación
Cantidad
Elemento
1
MALETA
Maleta en tela impermeable 40X50X15 cm mínimo;
N/A
La maleta tiene la función principal de contener el Kit.
2
PAÑALES DE
TELA
ECOLÓGICOS
Cada unidad debe ser de tela de algodón antialérgica de 50 x 70 cm.
"""


def mini_catalogo() -> list[dict]:
    base = dict.fromkeys(("elemento_analogo", "segmento", "categoria_general", "categoria", "clasificacion",
                          "unspsc", "descripcion", "requerimientos", "unidad_medida", "vida_util", "texto"))
    datos = [
        ("A2.G10.PP", "ICBF · Cocina", "12", "OLLA A PRESIÓN DE 10 LITROS", "OLLA", "BATERÍA DE COCINA", "MENAJE DE COCINA"),
        ("A2.G10.PP", "ICBF · Cocina", "13", "OLLA A PRESIÓN DE 25 LITROS", "OLLA", "BATERÍA DE COCINA", "MENAJE DE COCINA"),
        ("A6.G10.PP", "ICBF · Mobiliario", "124", "SILLA INFANTIL PLÁSTICO", "SILLA", "EDUCATIVO", "MOBILIARIO EDUCATIVO"),
        ("A6.G10.PP", "ICBF · Mobiliario", "103", "CUNA DE MADERA", "CUNA DE MADERA", "EDUCATIVO", "MOBILIARIO EDUCATIVO"),
        ("A7.G10.PP", "ICBF · Emergencia", "143", "BOTIQUÍN TIPO B DOTADO CON GABINETE", None, "BOTIQUÍN", "PRIMEROS AUXILIOS"),
        ("A7.G10.PP", "ICBF · Emergencia", "144", "BOTIQUÍN PORTÁTIL", None, "BOTIQUÍN", "PRIMEROS AUXILIOS"),
        ("A2.G10.PP", "ICBF · Cocina", "55", "ESPUMADERA TIPO HOGAR", None, "UTENSILIOS", "MENAJE DE COCINA"),
    ]
    salida = []
    for fuente, cat, cod, nombre, analogo, categoria, clasif in datos:
        p = dict(base, fuente=fuente, catalogo=cat, archivo="x.pdf", pagina=1, codigo_ficha=cod, nombre=nombre,
                 elemento_analogo=analogo, categoria=categoria, clasificacion=clasif, especificaciones={})
        salida.append(p)
    return salida


class TestExtraccion(unittest.TestCase):
    def test_ficha_icbf(self):
        [p] = productos.parse_icbf([PAGINA_ICBF], "aseo.pdf")
        self.assertEqual(p["fuente"], "A1.G10.PP")
        self.assertEqual(p["codigo_ficha"], "2")
        self.assertEqual(p["nombre"], "PONCHERA DE LAVANDERÍA")
        self.assertEqual(p["elemento_analogo"], "CANASTA, CESTO")
        self.assertEqual(p["segmento"], "I ASEO")
        self.assertEqual(p["categoria"], "PLÁSTICOS")
        self.assertEqual(p["clasificacion"], "LAVADO")
        self.assertEqual(p["clase_bien"], "CONSUMO")
        self.assertEqual(p["unidad_medida"], "Unidad")
        self.assertEqual(p["vida_util"], "7 años")
        self.assertEqual(p["especificaciones"]["Material"], "Polipropileno (PP)")
        self.assertEqual(p["especificaciones"]["Alto"], "24 cm")
        self.assertTrue(p["descripcion"].startswith("Recipiente de plástico"))
        self.assertIn("Liviana y resistente", p["requerimientos"])
        self.assertEqual(p["catalogo"], "ICBF · Aseo")

    def test_ficha_icbf_con_etiquetas_partidas(self):
        [p] = productos.parse_icbf([PAGINA_ICBF_PARTIDA], "equipos.pdf")
        self.assertEqual(p["nombre"], "TELEVISOR")
        self.assertEqual(p["elemento_analogo"], "TELEVISOR LCD O SUPERIOR")
        self.assertEqual(p["especificaciones"]["Material"], "PVC")  # valor corto en mayúsculas no es clave
        self.assertEqual(p["vida_util"], "10 años")  # sin el texto que se desborda

    def test_ficha_men_anexo1(self):
        [p] = productos.parse_men_anexo1([PAGINA_MEN_ANEXO1], "anexo1.pdf")
        self.assertEqual(p["codigo_ficha"], "PA-PR-002")
        self.assertEqual(p["nombre"], "ACUARELAS")
        self.assertEqual(p["unspsc"], "60121221")
        self.assertEqual(p["categoria_general"], "Material Pedagógico")
        self.assertEqual(p["segmento"], "Papelería")
        self.assertEqual(p["clasificacion"], "3 años en adelante")
        self.assertEqual(p["vida_util"], "2 años")
        self.assertEqual(p["especificaciones"]["Colores"], "12 colores diferentes incluyendo el negro")
        self.assertTrue(p["descripcion"].startswith("Set de acuarelas"))
        self.assertEqual(p["requerimientos"], "Deben ser solubles al agua")  # sin las frases genéricas

    def test_kits_fami(self):
        ps = productos.parse_kits_fami([PAGINA_KITS], "kits.pdf")
        self.assertEqual([p["nombre"] for p in ps], ["Maleta", "Pañales De Tela Ecológicos"])
        self.assertEqual(ps[1]["especificaciones"]["Cantidad por kit"], "2")
        self.assertIn("algodón antialérgica", ps[1]["descripcion"])

    def test_detectar_formato(self):
        self.assertEqual(productos.detectar_formato(PAGINA_ICBF), "icbf")
        self.assertEqual(productos.detectar_formato(PAGINA_MEN_ANEXO1), "men_anexo1")
        self.assertIsNone(productos.detectar_formato("ANEXO 1 ESPECIFICACIONES TÉCNICAS OBJETO: EJECUTAR EL PROYECTO"))

    def test_codigos_repetidos_reciben_sufijo(self):
        ps = [{"fuente": "MEN-ANEXO1", "codigo_ficha": "IM-PR-025"}, {"fuente": "MEN-ANEXO1", "codigo_ficha": "IM-PR-025"}]
        self.assertEqual([p["codigo_ficha"] for p in productos.deduplicar_codigos(ps)], ["IM-PR-025", "IM-PR-025-2"])

    def test_vida_util(self):
        self.assertEqual(productos.vida_util("3 a 5 Años"), "3 a 5 Años")
        self.assertEqual(productos.vida_util("7"), "7 años")
        self.assertEqual(productos.vida_util("Material fungible"), "Material fungible")
        self.assertIsNone(productos.vida_util("USB"))


class TestCotejo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ind = cotejo.Indice.construir(mini_catalogo())

    def test_raiz_y_coincidencia(self):
        self.assertEqual(cotejo.raiz("plástica".replace("á", "a")), cotejo.raiz("plastico"))
        self.assertTrue(cotejo.coincide(cotejo.raiz("escolares"), cotejo.raiz("escolar")))
        self.assertFalse(cotejo.coincide("espum", "espumader"))

    def test_mismo_producto_lo_tenemos(self):
        s, p = self.ind.buscar("Olla a presión 10 litros")[0]
        self.assertEqual(p["codigo_ficha"], "12")
        self.assertEqual(cotejo.estado(s), "LO TENEMOS")

    def test_talla_distinta_pesa_menos(self):
        res = {p["codigo_ficha"]: s for s, p in self.ind.buscar("olla a presión 10 litros")}
        self.assertGreater(res["12"], res["13"])

    def test_tipo_con_letra(self):
        s, p = self.ind.buscar("Botiquín tipo B")[0]
        self.assertEqual(p["codigo_ficha"], "143")

    def test_calificativo_desconocido_queda_en_parecido(self):
        s, p = self.ind.buscar("Cuna metálica plegable con ruedas")[0]
        self.assertEqual(p["codigo_ficha"], "103")
        self.assertEqual(cotejo.estado(s), "PARECIDO")

    def test_sin_relacion(self):
        res = self.ind.buscar("vehículo tipo camioneta 4x4")
        self.assertTrue(not res or cotejo.estado(res[0][0]) == "NO LO MANEJAMOS")

    def test_limpiar_item(self):
        self.assertEqual(cotejo._limpiar_item("12. Silla infantil x 40"), ("Silla infantil", "40"))
        self.assertEqual(cotejo._limpiar_item("- 3 ollas de aluminio"), ("ollas de aluminio", "3"))

    def test_leer_requerimientos_txt_y_csv(self):
        with tempfile.TemporaryDirectory() as d:
            txt = Path(d) / "lista.txt"
            txt.write_text("1. Olla a presión 10 litros x 2\n\nCuna de madera\n", encoding="utf-8")
            self.assertEqual([i["item"] for i in cotejo.leer_requerimientos(txt)],
                             ["Olla a presión 10 litros", "Cuna de madera"])
            csv_ = Path(d) / "anexo.csv"
            csv_.write_text("ÍTEM;DESCRIPCIÓN DEL ELEMENTO;CANTIDAD\n1;Silla infantil plástica;40\n2;Botiquín tipo B;1\n",
                            encoding="utf-8")
            items = cotejo.leer_requerimientos(csv_)
            self.assertEqual([(i["item"], i["cantidad"]) for i in items],
                             [("Silla infantil plástica", "40"), ("Botiquín tipo B", "1")])

    def test_lectura_rapida_por_lineas(self):
        proceso = {"nombre": "SUMINISTRO DE MENAJE PARA LOS RESTAURANTES ESCOLARES", "descripcion": None}
        filas = cotejo.lectura_rapida(proceso, self.ind)
        self.assertEqual(filas[0]["tipo"], "LÍNEA")
        self.assertIn("Menaje de cocina", filas[0]["linea"])
        self.assertEqual(filas[0]["fichas"], 3)
        self.assertEqual(cotejo.lectura_rapida({"nombre": "ARRENDAMIENTO DE VEHÍCULOS"}, self.ind), [])


class TestCotejoAutomatico(unittest.TestCase):
    """Cruce automático por proceso: códigos UNSPSC (registro real de SECOP II, Guamal-Meta, 2026-12-02)."""

    @classmethod
    def setUpClass(cls):
        cls.productos = mini_catalogo()
        cls.ind = cotejo.Indice.construir(cls.productos)
        # Cocina → 5215; mobiliario → 5610/5612; emergencia → 4217
        mapa = {"ICBF · Cocina": {"5215"}, "ICBF · Mobiliario": {"5610", "5612"}, "ICBF · Emergencia": {"4217"}}
        cls.familias = [mapa.get(p["catalogo"], set()) for p in cls.productos]

    def test_limpiar_codigos(self):
        from radar import unspsc
        self.assertEqual(unspsc.limpiar("V1.56101519"), "56101519")
        self.assertEqual(unspsc.limpiar("V156101519"), "56101519")
        self.assertIsNone(unspsc.limpiar("No definido"))
        p = {"unspsc_principal": "50221303", "unspsc_adicionales": ["56101519", "50221303", "V1.52151800"]}
        self.assertEqual(cotejo.codigos_proceso(p), ["50221303", "56101519", "52151800"])

    def test_proceso_mixto_sale_parcial(self):
        p = {"id": 7, "nombre": "ADQUISICION DE ELEMENTOS PARA EL CONSEJO DE JUVENTUDES",
             "unspsc_principal": "50221303",
             "unspsc_adicionales": ["50112023", "50181903", "56101519"]}
        r = cotejo.cotejar_proceso(p, self.ind, self.familias)
        self.assertEqual((r["items_total"], r["items_tenemos"]), (4, 1))
        self.assertEqual(r["cobertura"], 0.25)
        self.assertEqual(r["veredicto"], "parcial")
        muebles = next(it for it in r["items"] if it["codigo"] == "56101519")
        self.assertEqual(muebles["estado"], "LO TENEMOS")
        self.assertTrue(muebles["productos"])
        self.assertTrue(r["resumen"].startswith("Tenemos 1 de 4"))

    def test_menaje_sale_alto_y_sugiere_por_objeto(self):
        p = {"id": 8, "nombre": "SUMINISTRO DE MENAJE Y OLLAS A PRESIÓN PARA RESTAURANTES ESCOLARES",
             "unspsc_principal": "52151800", "unspsc_adicionales": []}
        r = cotejo.cotejar_proceso(p, self.ind, self.familias)
        self.assertEqual(r["veredicto"], "alto")
        self.assertIn("Menaje de cocina", " ".join(f["linea"] for f in r["lineas"]))
        self.assertIn("OLLA A PRESIÓN", r["productos"][0]["nombre"])

    def test_sin_codigos_ni_lineas(self):
        r = cotejo.cotejar_proceso({"id": 9, "nombre": "ARRENDAMIENTO DE VEHÍCULOS"}, self.ind, self.familias)
        self.assertEqual(r["veredicto"], "sin_datos")
        self.assertIsNone(r["cobertura"])

    def test_orden_prefiere_categoria_y_baja_accesorios(self):
        base = mini_catalogo()[0]
        prods = [
            dict(base, codigo_ficha="1", nombre="CABLES INSTRUMENTOS MUSICALES", elemento_analogo=None,
                 categoria="Instrumentos Musicales", clasificacion=None),
            dict(base, codigo_ficha="2", nombre="BOMBO HEMBRA", elemento_analogo=None,
                 categoria="Instrumentos Musicales", clasificacion=None, unspsc="60131400"),
            dict(base, codigo_ficha="3", nombre="ESTUFA ELÉCTRICA DE 1 PUESTO", elemento_analogo=None,
                 categoria="EQUIPOS DE COCINA", clasificacion="MENAJE DE COCINA"),
            dict(base, codigo_ficha="4", nombre="OLLA # 20 EN ALUMINIO", elemento_analogo="OLLA",
                 categoria="BATERÍA DE COCINA", clasificacion="MENAJE DE COCINA"),
        ]
        ind = cotejo.Indice.construir(prods)
        musica = cotejo.ordenar_candidatos(ind, [0, 1], "60131400", "Instrumentos de percusión",
                                           set(cotejo.fichas("dotación de instrumentos musicales")))
        self.assertEqual(prods[musica[0][1]]["nombre"], "BOMBO HEMBRA")
        cocina = cotejo.ordenar_candidatos(ind, [2, 3], "52151800", "Batería de cocina doméstica",
                                           set(cotejo.fichas("suministro de menaje para restaurantes escolares")))
        self.assertEqual(prods[cocina[0][1]]["nombre"], "OLLA # 20 EN ALUMINIO")

    def test_actualizar_contratos(self):
        """Los adjudicados se cotejan con su objeto y su único código, y van a cotejos_contratos."""
        from unittest import mock

        class DB:
            def __init__(self):
                self.guardado = None

            def leer(self, tabla, params):
                if tabla == "contratos" and params["select"] == "id":
                    self.filtro = params
                    return [{"id": 7}, {"id": 8}]
                if tabla == "cotejos_contratos":
                    return [{"contrato_id": 8, "fuente_cotejo": "automatico", "catalogo_version": "v1"}]
                return [{"id": 7, "objeto": "SUMINISTRO DE COLCHONETAS", "descripcion": None,
                         "unspsc_principal": "56101500"}]

            def upsert(self, tabla, filas, clave):
                self.guardado = (tabla, filas, clave)

        db = DB()
        with mock.patch.object(cotejo, "cargar_catalogo", mini_catalogo),                 mock.patch.object(cotejo, "huella_catalogo", lambda: "v1"):
            r = cotejo.actualizar(db, tabla="contratos")
        self.assertEqual(db.filtro["nivel"], "in.(alta,media)")
        tabla, filas, clave = db.guardado
        self.assertEqual((tabla, clave), ("cotejos_contratos", "contrato_id"))
        self.assertEqual([f["contrato_id"] for f in filas], [7])          # el 8 ya estaba con este catálogo
        self.assertNotIn("proceso_id", filas[0])
        self.assertEqual(r["sin_cambios"], 1)

    def test_fichas_para_tarjeta(self):
        c = {"items": [{"productos": [{"nombre": "OLLA"}, {"nombre": "CALDERO"}]},
                       {"productos": [{"nombre": "Silla"}]}],
             "productos": [{"nombre": "olla"}, {"nombre": "MESA"}]}
        self.assertEqual(cotejo.fichas_para_tarjeta(c), ["OLLA", "Silla", "CALDERO"])
        self.assertEqual(cotejo.fichas_para_tarjeta({"items": [], "productos": []}), [])

    def test_mapa_real_cubre_todo_el_catalogo(self):
        """Cada ficha del catálogo real debe quedar al menos en una familia UNSPSC (si no, nunca se cotejaría)."""
        if not productos.CATALOGO.exists():
            self.skipTest("sin productos/catalogo.json")
        prods = productos.cargar_catalogo()
        fams = cotejo.familias_por_producto(prods)
        sin = [p["nombre"] for p, f in zip(prods, fams) if not f]
        self.assertEqual(sin, [])


if __name__ == "__main__":
    unittest.main()
