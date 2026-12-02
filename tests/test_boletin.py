import csv
import io
import unittest
from datetime import datetime

from radar.boletin import _valor_corto, armar, consultar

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
        asunto, html, texto, _ = armar([proc(i) for i in range(5)], [], 24, 3, AHORA, maximo=2)
        self.assertIn("5 nuevos", asunto)
        self.assertNotIn("<b>\"", html)
        self.assertIn("Kits escolares &lt;b&gt;", html)
        self.assertIn("&amp;b=2", html)
        self.assertIn("+ 3 más en el archivo adjunto", html)
        self.assertIn("$12,5 M", texto)
        self.assertIn("+ 3 más", texto)
        self.assertIn("$62,5 M", html)          # total en juego: 5 × 12,5 M

    def test_valor_corto(self):
        self.assertEqual(_valor_corto(None), "—")
        self.assertEqual(_valor_corto(850000), "$850 mil")
        self.assertEqual(_valor_corto(5000000), "$5 M")
        self.assertEqual(_valor_corto(320000000), "$320 M")
        self.assertEqual(_valor_corto(4200000000), "$4.200 M")

    def test_cierre_urgente_en_rojo(self):
        _, html, _, _ = armar([], [proc(1, cierre="2026-12-01T18:00:00"),
                                   proc(2, cierre="2026-12-03T18:00:00")], 24, 3, AHORA)
        self.assertEqual(html.count("#cf222e;font-weight:bold"), 1)

    def test_csv_lleva_todo(self):
        p = proc(9)
        p["precio_base"] = None
        _, html, _, tabla = armar([proc(i) for i in range(5)] + [p], [proc(7)], 24, 3, AHORA, maximo=2)
        filas = list(csv.reader(io.StringIO(tabla), delimiter=";"))
        self.assertEqual(filas[0][0], "Sección")
        self.assertEqual(len(filas), 1 + 7)
        self.assertEqual(filas[1][0], "Cierra pronto")
        self.assertEqual(filas[1][7], "12500000")
        self.assertEqual(filas[-1][7], "")

    def test_sin_fecha_de_cierre(self):
        _, html, _, _ = armar([proc(1, cierre=None)], [], 24, 3, AHORA)
        self.assertIn("Sin fecha", html)


if __name__ == "__main__":
    unittest.main()
