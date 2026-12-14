"""Lectores de fuentes fuera de SECOP, con fragmentos reales (recortados) de UNGM y OEI del 2026-12-11."""
import unittest
from datetime import datetime
from pathlib import Path

from radar import externas
from radar.filtro import Filtro
from radar.main import OBLIGATORIOS, cargar_perfil, leer_fuentes

PERFIL, _ = cargar_perfil(Path(__file__).resolve().parent.parent / "config" / "perfil.yaml")

FILA_UNGM = """
<div role="row" tabindex="0" data-noticeid="321503" class="tableRow dataRow notice-table">
    <div role="cell" class="tableCell editable intendbuttonsHeader resultOptions">
        <span class='info-tooltip'>Subscribe to UNGM Pro</span>
        <input type="button" value='Express Interest' class=btnEOI data-noticeid="321503" />
    </div>
    <div role="cell" class="tableCell resultTitle">
        <div class="ungm-flex-row"><span class="ungm-title ungm-title--small">
            COL Mini RRQ CO42000007740 - Material Pedagogico
        </span></div>
        <a target='_blank' href='/Public/Notice/321503'><svg><title>Open in a new window</title></svg></a>
    </div>
    <div role="cell" class="tableCell resultInfo1 deadline" data-description="Deadline">
        <span>22-Dec-2026 23:29 (GMT 0.00)</span>
        <span class="remainingDaysToDeadline" style="display:none">11.1016367992708</span>
    </div>
    <div role="cell" class="tableCell"><span>11-Dec-2026</span></div>
    <div role="cell" class="tableCell resultAgency"><span>IOM</span></div>
    <div role="cell" class="tableCell"><span>Request for quotation</span></div>
    <div role="cell" class="tableCell resultInfo1" data-description="Reference"><span>30000038966</span></div>
    <div role="cell" class="tableCell"><span>Colombia</span></div>
</div>
"""

DETALLE_UNGM = """
<div class="ungm-list-item ungm-background">
    <div class="title">Description</div>
    <div> INVITACION A COTIZAR Mini RFQ N&deg; CO42000007740
La OIM solicita su cotizaci&oacute;n para el DISE&Ntilde;O E IMPRESI&Oacute;N DE MATERIAL PEDAG&Oacute;GICO PEAS.</div>
</div>
"""
UNSPSC_UNGM = ("Collapse all J &nbsp;-&nbsp; Services 82000000 &nbsp;-&nbsp; Editorial 82120000 &nbsp;-&nbsp; "
               "Reproduction 82121500 &nbsp;-&nbsp; Printing 82121501 &nbsp;-&nbsp; Planning")

LISTA_OEI = """
<a href="https://oei.int/oficinas/colombia/contrataciones/invitacion-no-009-2026-profesional/" class="contracting__lite" data-id="82618" data-title="Invitación No 009-2026 para la contratación de un (1) profesional" data-template="contracting" data-ajax-modal>
  <div class="__col"><div class="g__headquarter_plain"><span>Colombia</span></div></div>
  <div class="__col __date"> 14 Dic. 2026 · 23:59<br> (Hora COL) </div>
  <div class="__col __title"><div class="__status"> Ref. Prestación servicios · En presentación </div>
  <div class="text-l-regular">Invitación No 009-2026</div></div>
</a>
<a href="https://oei.int/oficinas/colombia/contrataciones/invitacion-no-007-2026/" class="contracting__lite" data-id="82407" data-title="Invitación No 007-2026" data-ajax-modal>
  <div class="__col"><span>Colombia</span></div>
  <div class="__col __date"> 7 Dic. 2026 · 23:59<br> (Hora COL) </div>
  <div class="__col __title"><div class="__status"> Ref. Prestación servicios · Adjudicada </div></div>
</a>
<a href="https://oei.int/oficinas/brasil/contrataciones/contratacao-de-consultor/" class="contracting__lite" data-id="82674" data-title="Contratação de consultor" data-ajax-modal>
  <div class="__col"><span>Brasil</span></div>
  <div class="__col __date"> 15 Dic. 2026 · 23:59<br> (Hora BRA) </div>
  <div class="__col __title"><div class="__status"> Ref. 154/2026 · En fase de apresentação </div></div>
</a>
"""


class TestFechas(unittest.TestCase):
    def test_ungm_pasa_a_hora_colombia(self):
        self.assertEqual(externas.fecha_ungm("22-Dec-2026 23:29 (GMT 0.00)"), "2026-12-22T18:29:00")
        self.assertEqual(externas.fecha_ungm("10-Jan-2027 12:00 (GMT -5.00)"), "2027-01-10T12:00:00")
        self.assertEqual(externas.fecha_ungm("11-Dec-2026"), "2026-12-11T00:00:00")
        self.assertIsNone(externas.fecha_ungm(""))

    def test_oei_meses_en_espanol(self):
        self.assertEqual(externas.fecha_oei("14 Dic. 2026 · 23:59 (Hora COL)"), "2026-12-14T23:59:00")
        self.assertEqual(externas.fecha_oei("3 Ene. 2027"), "2027-01-03T00:00:00")


class TestUngm(unittest.TestCase):
    def test_filas(self):
        f, = externas.filas_ungm(FILA_UNGM)
        self.assertEqual(f["id"], "321503")
        self.assertEqual(f["titulo"], "COL Mini RRQ CO42000007740 - Material Pedagogico")
        self.assertEqual(f["cierre"], "22-Dec-2026 23:29 (GMT 0.00)")
        self.assertEqual((f["publicado"], f["agencia"], f["tipo"], f["referencia"], f["pais"]),
                         ("11-Dec-2026", "IOM", "Request for quotation", "30000038966", "Colombia"))

    def test_tipo_en_espanol(self):
        self.assertEqual(externas.tipo_ungm("Request for quotation"), "Solicitud de cotización")
        self.assertEqual(externas.tipo_ungm("Not set"), "Convocatoria")
        self.assertEqual(externas.tipo_ungm("Otro tipo"), "Otro tipo")

    def test_detalle_y_unspsc_sin_segmentos_ni_familias(self):
        d = externas.detalle_ungm(DETALLE_UNGM, UNSPSC_UNGM)
        self.assertIn("MATERIAL PEDAGÓGICO", d["descripcion"])
        self.assertEqual(d["unspsc"], ["82121500", "82121501"])


class TestOei(unittest.TestCase):
    def test_solo_colombia_y_abiertas(self):
        filas = externas.filas_oei(LISTA_OEI)
        self.assertEqual([f["id"] for f in filas], ["82618"])
        self.assertEqual(filas[0]["referencia"], "Prestación servicios")
        self.assertEqual(externas.fecha_oei(filas[0]["cierre"]), "2026-12-14T23:59:00")


class TestRegistros(unittest.TestCase):
    def test_tienen_lo_que_exige_la_base_y_pasan_por_el_filtro(self):
        r = externas._registro("ungm", "321503", entidad="IOM", nombre="Compra de material didáctico",
                               modalidad="Request for quotation", fecha_cierre="2026-12-22T18:29:00",
                               url="https://www.ungm.org/Public/Notice/321503")
        for campo in OBLIGATORIOS:
            self.assertNotIn(r[campo], (None, ""), campo)
        self.assertEqual(r["clave"], "ungm:321503")
        self.assertEqual(r["precio_base"], 0)
        res = Filtro(PERFIL).evaluar(r, datetime(2026, 12, 11))
        self.assertTrue(res.relevante, res.motivo)
        self.assertIn("sin precio publicado", res.motivo)
        self.assertNotIn("RUP", res.motivo)


class TestLeerFuentes(unittest.TestCase):
    def test_una_fuente_caida_no_tumba_la_corrida(self):
        originales = dict(externas.LECTORES)

        def cae(*a):
            raise RuntimeError("429 Too Many Requests")

        externas.LECTORES["ungm"] = cae
        externas.LECTORES["oei"] = lambda *a: [externas._registro("oei", "1", nombre="x", url="https://oei.int/x",
                                                                  raw={"id": "1"})]
        try:
            regs, stats = leer_fuentes(["ungm", "oei"], datetime(2026, 12, 11), PERFIL, None)
        finally:
            externas.LECTORES.clear()
            externas.LECTORES.update(originales)
        self.assertIn("429", stats["ungm_error"])
        self.assertEqual(stats["oei_leidos"], 1)
        self.assertEqual([r["clave"] for r in regs], ["oei:1"])
        self.assertEqual(regs[0]["_raw"], {"id": "1"})
        self.assertNotIn("raw", regs[0])


if __name__ == "__main__":
    unittest.main()
