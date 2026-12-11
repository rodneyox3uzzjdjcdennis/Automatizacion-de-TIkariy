"""Productos propios de la tienda de tikariy.co en el catálogo y en el cotejo."""
import unittest

from radar import cotejo as C
from radar import productos as P

PAGINA = """<html><head>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Gimnasio de espuma polimotor 18 piezas",
"description":"Conjunto de 18 piezas de formas geométricas para la estimulación física de niños.","sku":"TKP146",
"offers":{"@type":"Offer","price":4849600,"priceCurrency":"COP","availability":"https://schema.org/InStock"}}</script>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[]}</script>
</head></html>"""


class TestTienda(unittest.TestCase):
    def test_ficha_desde_schema_org(self):
        prod, = P.productos_de_pagina(PAGINA)
        f = P.ficha_tienda(prod, "https://tikariy.co/store/product/gimanisio-polimotor-1")
        self.assertEqual((f["fuente"], f["catalogo"], f["codigo_ficha"]), ("TIKARIY-TIENDA", "Tikariy · Tienda", "TKP146"))
        self.assertEqual(f["categoria"], "Psicomotor y deportivos")
        self.assertEqual(f["especificaciones"]["Precio público"], 4849600)
        self.assertEqual(f["especificaciones"]["Disponibilidad"], "InStock")
        self.assertEqual(f["archivo"], "tikariy.co")              # NOT NULL en la tabla productos

    def test_lineas(self):
        casos = {("MIN001", "Ya Puedo Hacerlo 1 - Cartilla Mini Arco"): "Mini Arco",
                 ("TKP144", "Equipo Psicomotor"): "Psicomotor y deportivos",
                 ("TKP092", "Cama Apilable Ciclo Inicial"): "Mobiliario y descanso",
                 ("TKP212", "Juego de cocina (estufa, lavaplatos y nevera)"): "Juego simbólico y ludoteca",
                 ("TKP067", "Tijeras para Cocina"): "Cocina y menaje",
                 ("TKP190", "Tambor"): "Musicales",
                 ("TKP134", "Bandeja de prismas rectangulares para encajar"): "Didácticos",
                 ("TKP120", "Extintor De Polvo Químico Seco"): "Emergencia"}
        for (sku, nombre), linea in casos.items():
            self.assertEqual(P.linea_tienda(sku, nombre), linea, nombre)

    def test_con_tienda_reemplaza_la_version_anterior(self):
        icbf = {"fuente": "A1.G10.PP", "codigo_ficha": "1", "nombre": "Olla"}
        vieja = {"fuente": "TIKARIY-TIENDA", "codigo_ficha": "TKP001", "nombre": "vieja"}
        nueva = {"fuente": "TIKARIY-TIENDA", "codigo_ficha": "TKP001", "nombre": "nueva"}
        self.assertEqual([p["nombre"] for p in P.con_tienda([icbf, vieja], [nueva])], ["Olla", "nueva"])


class TestRepetidas(unittest.TestCase):
    def test_quita_identicas_y_deja_las_del_mismo_nombre_con_otro_texto(self):
        fichas = [{"fuente": "MEN-ANEXO1", "nombre": "PANDERO", "texto": "Pandero de 10 pulgadas"},
                  {"fuente": "MEN-ANEXO1", "nombre": "PANDERO", "texto": "Pandero de 10 pulgadas"},
                  {"fuente": "MEN-MANUAL-2015", "nombre": "Tablero", "texto": "Aula: tablero acrílico"},
                  {"fuente": "MEN-MANUAL-2015", "nombre": "Tablero", "texto": "Sala docente: tablero de corcho"}]
        self.assertEqual([f["texto"] for f in P.quitar_repetidas(fichas)],
                         ["Pandero de 10 pulgadas", "Aula: tablero acrílico", "Sala docente: tablero de corcho"])


class TestCotejoConTienda(unittest.TestCase):
    """La tienda tiene nombres genéricos: su línea tiene que cubrir lo que se pide."""
    productos = [
        {"fuente": "MEN-ANEXO1", "catalogo": "MEN · Fichas técnicas básica y media", "codigo_ficha": "1",
         "nombre": "TIJERAS PUNTA ROMA", "segmento": "Papelería", "pagina": 1},
        {"fuente": "TIKARIY-TIENDA", "catalogo": "Tikariy · Tienda", "codigo_ficha": "TKP067",
         "nombre": "Tijeras para Cocina", "categoria": "Cocina y menaje", "segmento": "Cocina y menaje", "pagina": None},
    ]

    def test_tijeras_de_cocina_no_son_papeleria(self):
        ind = C.Indice.construir(self.productos)
        familias = C.familias_por_producto(self.productos)
        reglas = {"441216": ["tijera*"], "5215": ["tijera*"]}
        self.assertEqual(C.candidatos_clase(ind, "44121618", familias, reglas), [0])
        self.assertEqual(C.candidatos_clase(ind, "52151600", familias, reglas), [0, 1])

    def test_tarjeta_muestra_la_referencia(self):
        cotejo = {"items": [{"productos": [{"nombre": "Tijeras para Cocina", "fuente": "TIKARIY-TIENDA",
                                             "codigo_ficha": "TKP067"}]}], "productos": []}
        self.assertEqual(C.fichas_para_tarjeta(cotejo), ["Tijeras para Cocina (TKP067)"])


if __name__ == "__main__":
    unittest.main()
