import csv
import io
import unittest
from datetime import datetime, timezone

from radar.boletin import _valor_corto, armar, consultar, debe_alertar, horas_desde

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
        nuevos, pronto = consultar(db, 3, ["alta", "media"], AHORA)
        self.assertEqual([p["id"] for p in nuevos], [1])
        self.assertEqual(db.params[0]["nivel"], "in.(alta,media)")
        self.assertEqual(db.params[0]["notificado"], "is.null")
        self.assertIn("fecha_cierre.lte.2026-12-04T09:00:00", db.params[1]["and"])

    def test_html_escapa_y_limita(self):
        asunto, html, texto, _ = armar([proc(i) for i in range(5)], [], 3, AHORA, maximo=2, horas_ultima_ok=2)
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
                                   proc(2, cierre="2026-12-03T18:00:00")], 3, AHORA, horas_ultima_ok=2)
        self.assertEqual(html.count("#cf222e;font-weight:bold"), 1)

    def test_csv_lleva_todo(self):
        p = proc(9)
        p["precio_base"] = None
        _, html, _, tabla = armar([proc(i) for i in range(5)] + [p], [proc(7)], 3, AHORA, maximo=2)
        filas = list(csv.reader(io.StringIO(tabla), delimiter=";"))
        self.assertEqual(filas[0][0], "Sección")
        self.assertEqual(len(filas), 1 + 7)
        self.assertEqual(filas[1][0], "Cierra pronto")
        self.assertEqual(filas[1][7], "12500000")
        self.assertEqual(filas[-1][7], "")

    def test_sale_aunque_no_haya_procesos_y_muestra_salud(self):
        asunto, html, texto, _ = armar([], [], 3, AHORA, horas_ultima_ok=2.2)
        self.assertTrue(asunto.startswith("Radar Tikariy · 0 nuevos"))
        self.assertIn("Última corrida OK: hace 2 h", html)
        self.assertIn("Última corrida OK: hace 2 h", texto)

    def test_bot_caido_se_marca(self):
        asunto, html, _, _ = armar([], [], 3, AHORA, horas_ultima_ok=9)
        self.assertTrue(asunto.startswith("⚠️"))
        self.assertIn("El radar no está corriendo", html)

    def test_horas_desde(self):
        ahora = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
        self.assertIsNone(horas_desde(None, ahora))
        self.assertAlmostEqual(horas_desde({"iniciada": "2026-12-02T11:55:00+00:00",
                                            "terminada": "2026-12-02T12:00:00+00:00"}, ahora), 3)

    def test_alerta_una_vez_y_recordatorio_cada_12_h(self):
        self.assertFalse(debe_alertar(5.9, 10))
        self.assertTrue(debe_alertar(6.3, 10))
        self.assertFalse(debe_alertar(7.3, 10))
        self.assertTrue(debe_alertar(18.5, 10))
        self.assertTrue(debe_alertar(None, 12))     # Supabase no responde: cada 6 h por reloj
        self.assertFalse(debe_alertar(None, 13))

    def test_sin_fecha_de_cierre(self):
        _, html, _, _ = armar([proc(1, cierre=None)], [], 3, AHORA)
        self.assertIn("Sin fecha", html)


if __name__ == "__main__":
    unittest.main()
