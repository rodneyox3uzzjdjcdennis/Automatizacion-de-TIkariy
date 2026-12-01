import unittest
from datetime import datetime

from radar.boletin import armar, consultar

AHORA = datetime(2026, 12, 1, 9, 0)


def proc(id_, nivel="alta", cierre="2026-12-02T10:00:00", nombre="Kits escolares <b>"):
    return {"id": id_, "fuente": "secop2", "nivel": nivel, "puntaje": 90, "entidad": "Municipio X",
            "departamento": "Boyacá", "ciudad": None, "nombre": nombre, "modalidad": "Mínima cuantía",
            "precio_base": 12500000, "fecha_cierre": cierre, "url": "https://x.co/p?a=1&b=2", "motivo": "producto"}


class DBFalsa:
    def __init__(self, nuevos, pronto):
        self.respuestas = [nuevos, pronto]
        self.params = []

    def leer(self, tabla, params):
        self.params.append(params)
        return self.respuestas.pop(0)


class TestBoletin(unittest.TestCase):
    def test_no_repite_en_nuevos_lo_que_cierra_pronto(self):
        db = DBFalsa([proc(1), proc(2)], [proc(2)])
        nuevos, pronto = consultar(db, 24, 3, ["alta", "media"], AHORA)
        self.assertEqual([p["id"] for p in nuevos], [1])
        self.assertEqual(db.params[0]["nivel"], "in.(alta,media)")
        self.assertIn("fecha_cierre.lte.2026-12-04T09:00:00", db.params[1]["and"])

    def test_html_escapa_y_limita(self):
        asunto, html, texto = armar([proc(i) for i in range(5)], [], 24, 3, AHORA, maximo=2)
        self.assertIn("5 nuevos", asunto)
        self.assertNotIn("<b>\"", html)
        self.assertIn("Kits escolares &lt;b&gt;", html)
        self.assertIn("&amp;b=2", html)
        self.assertIn("y 3 más", html)
        self.assertIn("$12.500.000", texto)
        self.assertIn("y 3 más", texto)

    def test_sin_fecha_de_cierre(self):
        _, html, _ = armar([proc(1, cierre=None)], [], 24, 3, AHORA)
        self.assertIn("Sin fecha", html)


if __name__ == "__main__":
    unittest.main()
