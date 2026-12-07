"""Fichas sugeridas por el cotejo: que cada categoría pedida reciba productos de su tipo (con el catálogo real)."""
import unittest

from radar import cotejo


class FichasPorClase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.productos = cotejo.cargar_catalogo()
        cls.ind = cotejo.Indice.construir(cls.productos)
        cls.fam = cotejo.familias_por_producto(cls.productos)
        cls.reglas = cotejo.fichas_por_clase()

    def cotejar(self, nombre, *codigos, descripcion=""):
        p = {"id": 1, "nombre": nombre, "descripcion": descripcion,
             "unspsc_principal": codigos[0], "unspsc_adicionales": list(codigos[1:])}
        return cotejo.cotejar_proceso(p, self.ind, self.fam, self.reglas)

    def item(self, r, codigo):
        return next(i for i in r["items"] if i["codigo"] == codigo)

    def test_uniformes_no_son_blocks_de_papel(self):
        # Antes: la familia Ropa (kits FAMI) traía "Block Papel Iris" como ficha de uniformes.
        it = self.item(self.cotejar("SUMINISTRO DE UNIFORMES DEPORTIVOS", "53102700"), "53102700")
        self.assertEqual(it["estado"], "NO LO MANEJAMOS")
        self.assertEqual(it["productos"], [])

    def test_diplomas_no_cuentan_como_material_didactico(self):
        r = self.cotejar("IMPRESIÓN DE DIPLOMAS PARA GRADOS", "60101600")
        self.assertEqual(r["veredicto"], "bajo")

    def test_instrumentos_de_metal_son_vientos(self):
        it = self.item(self.cotejar("INSTRUMENTOS PARA LA BANDA MARCIAL", "60131100"), "60131100")
        nombres = " ".join(p["nombre"] for p in it["productos"]).upper()
        self.assertNotIn("GUIRO", nombres)
        self.assertTrue(any(w in nombres for w in ("TROMPETA", "TROMBON", "EUFONIO", "MELOFONO", "CORNO")))

    def test_tallas_no_ocupan_todas_las_sugerencias(self):
        it = self.item(self.cotejar("IMPLEMENTOS DEPORTIVOS PARA ESCUELAS DE FORMACIÓN", "49221500"), "49221500")
        petos = [p for p in it["productos"] if p["nombre"].upper().startswith("PETOS")]
        self.assertLessEqual(len(petos), 1)

    def test_sin_ninos_no_sugiere_muebles_infantiles_primero(self):
        it = self.item(self.cotejar("MOBILIARIO PARA LAS JUNTAS DE ACCIÓN COMUNAL", "56101500"), "56101500")
        self.assertNotIn("INFANTIL", it["productos"][0]["nombre"].upper())

    def test_con_ninos_si_sugiere_muebles_infantiles(self):
        it = self.item(self.cotejar("MOBILIARIO PARA EL CENTRO DE DESARROLLO INFANTIL CDI", "56101500"), "56101500")
        self.assertTrue(any("INFANTIL" in p["nombre"].upper() for p in it["productos"]))

    def test_papeleria_no_trae_la_papelera(self):
        r = self.cotejar("SUMINISTRO DE PAPELERÍA PARA LA ALCALDÍA", "14111500")
        self.assertNotIn("Papelera Administrativa", cotejo.fichas_para_tarjeta(r))

    def test_secretaria_no_trae_libros(self):
        r = self.cotejar("ELEMENTOS DE OFICINA PARA LA SECRETARÍA DE GOBIERNO", "44121600")
        self.assertFalse(any(n.lower().startswith("libro") for n in cotejo.fichas_para_tarjeta(r)))

    def test_parque_infantil_no_es_el_juego_parques(self):
        r = self.cotejar("SUMINISTRO E INSTALACIÓN DE PARQUE INFANTIL", "49241500")
        self.assertNotIn("PARQUÉS", [n.upper() for n in cotejo.fichas_para_tarjeta(r)])
        self.assertEqual(self.item(r, "49241500")["estado"], "LO TENEMOS")

    def test_electrodomesticos_de_cocina_vienen_del_catalogo_de_cocina(self):
        it = self.item(self.cotejar("DOTACIÓN DEL RESTAURANTE ESCOLAR", "52141500"), "52141500")
        self.assertEqual(it["estado"], "LO TENEMOS")
        self.assertFalse(any("REPRODUCTOR" in p["nombre"].upper() for p in it["productos"]))


if __name__ == "__main__":
    unittest.main()
