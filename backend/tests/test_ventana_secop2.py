"""Ventana de lectura de SECOP II: no perder lo que datos.gov.co publica tarde."""
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from radar import main
from radar.main import cargar_perfil, leer_fuentes, ventana_secop_ii

PERFIL, _ = cargar_perfil(Path(__file__).resolve().parent.parent / "config" / "perfil.yaml")


def fila(id_, fecha):
    return {"id_del_proceso": id_, "referencia_del_proceso": id_, "nombre_del_procedimiento": "x",
            "modalidad_de_contratacion": "Mínima cuantía", "estado_del_procedimiento": "Publicado",
            "precio_base": "1", "fecha_de_publicacion_del": fecha, "fecha_de_ultima_publicaci": fecha,
            "urlproceso": {"url": "https://community.secop.gov.co/x"}}


class VentanaSecopII(unittest.TestCase):
    def test_sin_dato_previo_usa_la_ventana_normal(self):
        desde = datetime(2026, 12, 4, 13, 0)
        self.assertEqual(ventana_secop_ii(desde, None), desde)

    def test_dataset_atrasado_relee_desde_su_ultimo_dato(self):
        # El dataset se quedó en el 2 de diciembre: la ventana normal (4 dic) perdería lo que llegue tarde.
        desde = datetime(2026, 12, 4, 13, 0)
        self.assertEqual(ventana_secop_ii(desde, "2026-12-02T20:50:21"), datetime(2026, 12, 1, 20, 50, 21))

    def test_dataset_al_dia_no_cambia_la_ventana(self):
        desde = datetime(2026, 12, 4, 13, 0)
        self.assertEqual(ventana_secop_ii(desde, "2026-12-07T10:00:00"), desde)

    def test_sin_registros_hereda_el_ultimo_dato(self):
        with mock.patch.object(main.secop, "leer_secop_ii", return_value=iter([])):
            _, stats = leer_fuentes(["secop2"], datetime(2026, 12, 4), PERFIL, None,
                                    datetime(2026, 12, 1, 20, 50), "2026-12-02T20:50:21")
        self.assertEqual(stats["secop2_leidos"], 0)
        self.assertEqual(stats["secop2_hasta"], "2026-12-02T20:50:21")
        self.assertEqual(stats["secop2_desde"], "2026-12-01T20:50")

    def test_registros_nuevos_avanzan_el_ultimo_dato(self):
        filas = [fila("CO1.REQ.1", "2026-12-03T09:00:00.000"), fila("CO1.REQ.2", "2026-12-05T18:30:00.000")]
        with mock.patch.object(main.secop, "leer_secop_ii", return_value=iter(filas)) as leer:
            _, stats = leer_fuentes(["secop2"], datetime(2026, 12, 4), PERFIL, None,
                                    datetime(2026, 12, 1, 20, 50), "2026-12-02T20:50:21")
        self.assertEqual(leer.call_args.args[0], datetime(2026, 12, 1, 20, 50))
        self.assertEqual(stats["secop2_hasta"], "2026-12-05T18:30:00")


if __name__ == "__main__":
    unittest.main()
