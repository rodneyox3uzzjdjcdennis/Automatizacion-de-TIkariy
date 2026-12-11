"""Compras de colegios por régimen especial: filtro, nivel y resumen del boletín."""
import unittest
from datetime import datetime
from pathlib import Path

from radar.boletin import _colegios_html, _colegios_texto, armar, resumen_colegios
from radar.colegios import filtrar
from radar.filtro import Filtro
from radar.main import cargar_perfil

PERFIL, VERSION = cargar_perfil(Path(__file__).resolve().parent.parent / "config" / "perfil.yaml")
F = Filtro(PERFIL)


def compra(nombre, unspsc=None, estado="Publicado", nit="800107833", id_="CO1.REQ.1", precio=6335441):
    return {"id_proceso": id_, "id_portafolio": "CO1.BDOS.1", "nit_entidad": nit, "entidad": "IE SANTA RITA DE CASIA",
            "departamento": "Boyacá", "ciudad": "Betéitiva", "nombre": nombre, "descripcion": nombre, "estado": estado,
            "precio_base": precio, "fecha_publicacion": "2026-12-01T10:00:00", "unspsc_principal": unspsc,
            "unspsc_adicionales": [], "url": "https://community.secop.gov.co/x", "proveedor_adjudicado": "TIKARIY SAS"}


class TestFiltrar(unittest.TestCase):
    def test_compra_del_tema(self):
        f, = filtrar([compra("gimnasio y piscina pelotas primera infancia", "60141000")], F, VERSION)
        self.assertIn(f["nivel"], ("alta", "media"))
        self.assertEqual(f["proveedor"], "TIKARIY SAS")
        self.assertNotIn("proveedor_adjudicado", f)

    def test_nombre_vago_con_codigo_de_juguetes_cuenta(self):
        f, = filtrar([compra("COMPRA", "60141000")], F, VERSION)
        self.assertEqual(f["nivel"], "media")

    def test_diplomas_con_codigo_didactico_no_sube(self):
        f, = filtrar([compra("DIPLOMAS Y MENCIONES PARA GRADOS", "60101700")], F, VERSION)
        self.assertEqual(f["nivel"], "baja")

    def test_fuera_canceladas_sin_nit_y_ajenas(self):
        self.assertEqual(filtrar([compra("material didactico", estado="Cancelado"),
                                  compra("material didactico", nit=None),
                                  compra("servicio de vigilancia")], F, VERSION), [])


class TestBoletin(unittest.TestCase):
    def test_resumen_y_linea(self):
        r = resumen_colegios([{"nit_entidad": "1", "entidad": "IE UNO", "departamento": "Boyacá", "precio_base": 5e6},
                              {"nit_entidad": "1", "entidad": "IE UNO", "departamento": "Boyacá", "precio_base": 3e6},
                              {"nit_entidad": "2", "entidad": "IE DOS", "departamento": None, "precio_base": 12e6}])
        self.assertEqual((r["colegios"], r["valor"]), (2, 20e6))
        self.assertEqual([d["entidad"] for d in r["top"]], ["IE DOS", "IE UNO"])
        self.assertIn("2 colegios", _colegios_html(r))
        self.assertTrue(_colegios_texto(r)[0].startswith("COLEGIOS: 2"))
        self.assertEqual(_colegios_html({"colegios": 0, "valor": 0, "top": []}), "")
        _, html, texto, _, _ = armar([], [], 3, datetime(2026, 12, 11), horas_ultima_ok=1, colegios=r)
        self.assertIn("compraron lo que vende Tikariy", html)
        self.assertIn("COLEGIOS:", texto)


if __name__ == "__main__":
    unittest.main()
