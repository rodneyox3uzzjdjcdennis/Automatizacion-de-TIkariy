"""Pruebas con registros reales de datos.gov.co (tomados el 2026-12-01) y casos de texto."""
import unittest
from datetime import datetime
from pathlib import Path

from radar import secop
from radar.filtro import Filtro, normalizar_texto
from radar.main import cargar_perfil, guardar, procesar

PERFIL, VERSION = cargar_perfil(Path(__file__).resolve().parent.parent / "config" / "perfil.yaml")
AHORA = datetime(2026, 12, 1, 12, 0)

# --- Registros reales (recortados) -------------------------------------------
SECOP_II_REAL = {
    "entidad": "ALCALDÍA DISTRITAL DE SANTA MARTA", "nit_entidad": "891780009",
    "departamento_entidad": "Magdalena", "ciudad_entidad": "Santa Marta", "ordenentidad": "Territorial",
    "id_del_proceso": "CO1.REQ.11388782", "referencia_del_proceso": "PS-002693-2026",
    "nombre_del_procedimiento": "PRESTACIÓN DE SERVICIOS PROFESIONALES DE ABOGADO ESPECIALISTA",
    "descripci_n_del_procedimiento": "PRESTACIÓN DE SERVICIOS PROFESIONALES DE ABOGADO\nESPECIALISTA",
    "precio_base": "10000000", "modalidad_de_contratacion": "Contratación directa",
    "estado_del_procedimiento": "Borrador", "adjudicado": "No", "valor_total_adjudicacion": "0",
    "nombre_del_proveedor": "No Definido", "codigo_principal_de_categoria": "V1.80111600",
    "categorias_adicionales": "V180111600, V180111620",
    "urlproceso": {"url": "https://community.secop.gov.co/STS/Users/Login/Index"},
    "fecha_de_publicacion_del": "2026-11-27T16:51:43.801",
    "fecha_de_recepcion_de": "2026-12-01T04:30:00.000",
}

SECOP_I_REAL = {
    "uid": "26-13-14848871", "nombre_entidad": "HUILA - ALCALDÍA MUNICIPIO DE COLOMBIA",
    "nit_de_la_entidad": "899999466-8", "modalidad_de_contratacion": "Contratación Mínima Cuantía",
    "estado_del_proceso": "Convocado", "id_objeto_a_contratar": "81000000",
    "detalle_del_objeto_a_contratar": "INTERVENTORIA TECNICA, ADMINISTRATIVA Y FINANCIERA AL CONVENIO "
                                      "PARA LA CONSTRUCCION DE AULAS EN LA INSTITUCION EDUCATIVA PABLO VI",
    "fecha_de_cargue_en_el_secop": "2026-11-21T00:00:00.000", "ultima_actualizacion": "2026-11-28T00:00:00.000",
    "numero_de_proceso": "IPMC-025 DEL 2026", "cuantia_proceso": "49000000", "id_familia": "8110",
    "id_clase": "811015", "departamento_entidad": "Huila",
    "ruta_proceso_en_secop_i": "https://www.contratos.gov.co/consultas/detalleProceso.do?numConstancia=26-13-14848871",
}


def proc(nombre, modalidad="Mínima cuantía", precio=40_000_000, depto="Boyacá", cierre="2026-12-10T10:00:00",
         unspsc=None):
    return {"clave": "x", "nombre": nombre, "descripcion": nombre, "modalidad": modalidad, "precio_base": precio,
            "departamento": depto, "fecha_cierre": cierre, "unspsc_principal": unspsc, "unspsc_adicionales": []}


class TestNormalizacion(unittest.TestCase):
    def test_secop_ii(self):
        r = secop.normalizar_secop_ii(SECOP_II_REAL)
        self.assertEqual(r["clave"], "secop2:CO1.REQ.11388782")
        self.assertEqual(r["unspsc_principal"], "80111600")
        self.assertEqual(r["unspsc_adicionales"], ["80111600", "80111620"])
        self.assertEqual(r["precio_base"], 10_000_000)
        self.assertEqual(r["fecha_cierre"], "2026-12-01T04:30:00")
        self.assertIsNone(r["proveedor_adjudicado"])
        self.assertIsNone(r["valor_adjudicado"])
        self.assertFalse(r["adjudicado"])
        self.assertTrue(r["url"].startswith("https://community.secop.gov.co"))

    def test_secop_i(self):
        r = secop.normalizar_secop_i(SECOP_I_REAL)
        self.assertEqual(r["clave"], "secop1:26-13-14848871")
        self.assertEqual(r["unspsc_principal"], "81101500")
        self.assertEqual(r["precio_base"], 49_000_000)
        self.assertIsNone(r["fecha_cierre"])

    def test_texto(self):
        self.assertEqual(normalizar_texto("DOTACIÓN de Niños—ICBF!"), "dotacion de ninos icbf")


class TestFiltro(unittest.TestCase):
    f = Filtro(PERFIL)

    def assertRelevante(self, p, esperado=True):
        r = self.f.evaluar(p, AHORA)
        self.assertEqual(r.relevante, esperado, f"{p['nombre']} → {r.motivo} {r.coincidencias}")
        return r

    def test_registros_reales_descartados(self):
        for reg in (secop.normalizar_secop_ii(SECOP_II_REAL), secop.normalizar_secop_i(SECOP_I_REAL)):
            self.assertRelevante(reg, False)

    def test_producto_directo(self):
        r = self.assertRelevante(proc("SUMINISTRO DE MATERIAL DIDÁCTICO PARA LOS CDI DEL MUNICIPIO"))
        self.assertEqual(r.nivel, "alta")

    def test_juguetes_dia_del_nino(self):
        self.assertRelevante(proc("ADQUISICIÓN DE JUGUETES PARA LA CELEBRACIÓN DEL DÍA DEL NIÑO"))

    def test_plurales(self):
        self.assertRelevante(proc("compra de kits escolares y útiles para estudiantes"))
        self.assertRelevante(proc("Adquisición de materiales didácticos"))

    def test_contexto_mas_compra(self):
        r = self.assertRelevante(proc("DOTACIÓN PARA HOGARES INFANTILES DEL ICBF"))
        self.assertIn(r.nivel, ("alta", "media"))

    def test_contexto_sin_compra(self):
        self.assertRelevante(proc("PRESTACIÓN DE SERVICIOS PARA LA ATENCIÓN DE PRIMERA INFANCIA"), False)

    def test_obra_civil(self):
        self.assertRelevante(proc("MEJORAMIENTO DE INFRAESTRUCTURA Y DOTACIÓN DEL HOGAR INFANTIL"), False)
        self.assertRelevante(proc("ADECUACIÓN DE LA INFRAESTRUCTURA EDUCATIVA SEDE RURAL"), False)

    def test_dotacion_de_labor(self):
        self.assertRelevante(proc("SUMINISTRO DE DOTACIÓN DE VESTIDO Y CALZADO DE LABOR PARA FUNCIONARIOS"), False)

    def test_dotacion_sola_no_basta(self):
        self.assertRelevante(proc("SUMINISTRO DE COMBUSTIBLE PARA EL PARQUE AUTOMOTOR"), False)
        self.assertRelevante(proc("SUMINISTRO DE INSUMOS DE ASEO"), False)

    def test_producto_con_exclusion_penaliza(self):
        r = self.assertRelevante(proc("CONSTRUCCIÓN DE PARQUE INFANTIL CON MÓDULOS DE ESPUMA"))
        self.assertIn("exclusion", r.coincidencias)
        self.assertTrue(r.coincidencias["exclusion"])

    def test_singular_de_termino_en_plural(self):
        # El perfil dice "instrumentos musicales"; antes "instrumento musical" no entraba.
        self.assertRelevante(proc("COMPRA DE UN INSTRUMENTO MUSICAL PARA LA BANDA"))
        self.assertRelevante(proc("ADQUISICIÓN DE UN RINCÓN DE JUEGO"))

    def test_imprenta_se_descarta(self):
        r = self.assertRelevante(proc("SUMINISTRO DE MATERIAL PUBLICITARIO PARA LA PROTECCIÓN DE NIÑAS Y NIÑOS"), False)
        self.assertTrue(r.motivo.startswith("Imprenta o publicidad"))
        # Papelería o un código secundario (1411 papel) no la salvan…
        self.assertRelevante(proc("IMPRESIÓN DE PAPELERÍA INSTITUCIONAL", unspsc="14111500"), False)
        # …pero un producto principal sí, con penalización.
        r = self.assertRelevante(proc("IMPRESIÓN DE CARTILLAS Y SUMINISTRO DE MATERIAL DIDÁCTICO PARA LOS CDI"))
        self.assertTrue(r.coincidencias["exclusion"])
        # El tóner no es imprenta: la papelería con "consumibles de impresión" sigue entrando.
        self.assertRelevante(proc("SUMINISTRO DE PAPELERÍA Y CONSUMIBLES DE IMPRESIÓN"))
        # "niños" no encuentra "El Niño" (el singular solo aplica a productos).
        self.assertRelevante(proc("SUMINISTRO DE ALIMENTO PARA GANADO POR EL FENÓMENO DE EL NIÑO"), False)

    def test_unspsc_secundario_suma_menos(self):
        pri = self.assertRelevante(proc("ADQUISICIÓN DE ELEMENTOS SEGÚN ANEXO TÉCNICO", unspsc="60141000"))
        sec = self.assertRelevante(proc("ADQUISICIÓN DE ELEMENTOS SEGÚN ANEXO TÉCNICO", unspsc="44121600"))
        self.assertLess(sec.puntaje, pri.puntaje)
        self.assertIn("UNSPSC secundario", sec.motivo)

    def test_limites_de_palabra(self):
        self.assertRelevante(proc("SERVICIO DE AUDITORIA A LA CDIAN"), False)

    def test_unspsc(self):
        self.assertRelevante(proc("ADQUISICIÓN DE ELEMENTOS SEGÚN ANEXO TÉCNICO", unspsc="60141000"))

    def test_modalidades(self):
        self.assertRelevante(proc("material didáctico", modalidad="Contratación directa"), False)
        self.assertRelevante(proc("material didáctico", modalidad="Contratación régimen especial"), False)
        self.assertRelevante(proc("material didáctico", modalidad="Contratación régimen especial (con ofertas)"))
        self.assertRelevante(proc("material didáctico", modalidad="Selección abreviada subasta inversa"))
        self.assertRelevante(proc("material didáctico", modalidad="Contratación Directa (Ley 1150 de 2007)"), False)

    def test_rup(self):
        # Tikariy no tiene RUP: selección abreviada y licitación quedan visibles pero en baja, con motivo.
        base = self.f.evaluar(proc("material didáctico", modalidad="Mínima cuantía"), AHORA)
        self.assertNotEqual(base.nivel, "baja")
        self.assertNotIn("requiere_rup", base.coincidencias)
        for m in ("Selección abreviada subasta inversa", "Selección Abreviada de Menor Cuantía (Ley 1150 de 2007)",
                  "Subasta", "Licitación pública"):
            r = self.f.evaluar(proc("material didáctico", modalidad=m, cierre="2026-12-02T10:00:00"), AHORA)
            self.assertTrue(r.relevante, m)
            self.assertEqual(r.nivel, "baja", m)
            self.assertFalse(r.urgente, m)
            self.assertTrue(r.coincidencias.get("requiere_rup"), m)
            self.assertTrue(r.motivo.startswith("requiere RUP"), m)
        # Contratos ya adjudicados (solo_tema): no aplica.
        adj = self.f.evaluar(proc("material didáctico", modalidad="Licitación pública"), AHORA, solo_tema=True)
        self.assertNotIn("requiere_rup", adj.coincidencias)
        # Con RUP, nada cambia.
        con_rup = Filtro({**PERFIL, "rup": {**PERFIL["rup"], "tiene": True}})
        self.assertNotEqual(con_rup.evaluar(proc("material didáctico", modalidad="Licitación pública"), AHORA).nivel, "baja")

    def test_tope_sin_rup(self):
        # Hasta 100 M en las modalidades sin RUP; 70 M en las que lo exigen.
        self.assertRelevante(proc("material didáctico", precio=95_000_000))
        self.assertRelevante(proc("material didáctico", modalidad="Contratación régimen especial (con ofertas)", precio=95_000_000))
        self.assertRelevante(proc("material didáctico", precio=101_000_000), False)
        self.assertRelevante(proc("material didáctico", modalidad="Selección abreviada subasta inversa", precio=95_000_000), False)
        self.assertRelevante(proc("material didáctico", modalidad="Selección abreviada subasta inversa", precio=65_000_000))

    def test_cuantia_y_cierre(self):
        self.assertRelevante(proc("material didáctico", precio=2_000_000), False)
        self.assertRelevante(proc("material didáctico", precio=5_000_000_000), False)
        self.assertRelevante(proc("material didáctico", precio=None))
        self.assertRelevante(proc("material didáctico", cierre="2026-11-30T10:00:00"), False)
        self.assertTrue(self.f.evaluar(proc("material didáctico", cierre="2026-12-02T10:00:00"), AHORA).urgente)

    def test_region_suma(self):
        a = self.f.evaluar(proc("material didáctico", depto="Boyacá"), AHORA).puntaje
        b = self.f.evaluar(proc("material didáctico", depto="Nariño"), AHORA).puntaje
        self.assertGreater(a, b)


class TestProcesar(unittest.TestCase):
    def test_filas(self):
        reg = secop.normalizar_secop_ii(SECOP_II_REAL)
        reg["_raw"] = SECOP_II_REAL
        procesos, analisis = procesar([reg], Filtro(PERFIL), AHORA)
        self.assertIsNone(procesos[0]["raw"])           # no relevante → no guarda el original
        self.assertFalse(analisis[0]["relevante"])
        self.assertEqual(set(procesos[0]), set(secop.normalizar_secop_ii(SECOP_II_REAL)) | {"raw", "actualizado"})


class DBFalsa:
    def __init__(self):
        self.llamadas = {}

    def upsert(self, tabla, filas, conflicto, devolver=None):
        self.llamadas[tabla] = (filas, conflicto)
        if not devolver:
            return []
        return [{"id": 100 + i, "fuente": f["fuente"], "id_proceso": f["id_proceso"]} for i, f in enumerate(filas)]


class TestGuardar(unittest.TestCase):
    def test_enlaza_ids_y_omite_incompletos(self):
        reg = dict(secop.normalizar_secop_ii(SECOP_II_REAL), fecha_ultima_publicacion="2026-11-20T00:00:00")
        malo = dict(reg, clave="secop2:otro", id_proceso="otro", nombre=None)
        procesos, analisis = procesar([reg, malo], Filtro(PERFIL), AHORA)
        db = DBFalsa()
        self.assertEqual(guardar(db, procesos, analisis), 1)
        filas_p, conflicto_p = db.llamadas["procesos"]
        filas_a, conflicto_a = db.llamadas["analisis"]
        self.assertEqual(conflicto_p, "fuente,id_proceso")
        self.assertEqual(len(filas_p), 1)
        self.assertNotIn("clave", filas_p[0])
        self.assertEqual(conflicto_a, "proceso_id,perfil_version")
        self.assertEqual([a["proceso_id"] for a in filas_a], [100])
        self.assertNotIn("clave", filas_a[0])


class TestLeerPorId(unittest.TestCase):
    def test_consulta_por_lotes_sin_filtro_de_estado(self):
        llamadas = []
        original = secop.consultar
        secop.consultar = lambda dataset, where, orden, **kw: llamadas.append((dataset, where)) or iter([])
        try:
            list(secop.leer_por_id("secop2", [f"CO1.REQ.{i}" for i in range(150)]))
            list(secop.leer_por_id("secop1", ["26-1-1", "O'Brien"]))
        finally:
            secop.consultar = original
        self.assertEqual(len(llamadas), 3)                       # 100 + 50 + 2
        self.assertEqual(llamadas[0][0], secop.DATASET_SECOP_II)
        self.assertTrue(llamadas[0][1].startswith("id_del_proceso in ('CO1.REQ.0'"))
        self.assertEqual(llamadas[2], (secop.DATASET_SECOP_I, "uid in ('26-1-1', 'O''Brien')"))
        self.assertNotIn("estado", llamadas[0][1])


class TestRepararEnlaces(unittest.TestCase):
    LOGIN = "https://community.secop.gov.co/STS/Users/Login/Index"
    NTC = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC."

    def test_toma_el_enlace_de_otra_fase_del_mismo_portafolio(self):
        regs = [{"fuente": "secop2", "id_portafolio": "CO1.BDOS.1", "url": self.LOGIN},
                {"fuente": "secop2", "id_portafolio": "CO1.BDOS.1", "url": self.NTC + "1"},
                {"fuente": "secop2", "id_portafolio": "CO1.BDOS.2", "url": self.LOGIN},
                {"fuente": "secop2", "id_portafolio": "CO1.BDOS.3", "url": self.LOGIN}]
        llamadas = []
        original = secop.consultar
        secop.consultar = lambda dataset, where, orden, **kw: llamadas.append(where) or iter([
            {"id_del_portafolio": "CO1.BDOS.2", "urlproceso": {"url": self.LOGIN}},
            {"id_del_portafolio": "CO1.BDOS.2", "urlproceso": {"url": self.NTC + "2"}}])
        try:
            self.assertEqual(secop.reparar_enlaces(regs), 2)
        finally:
            secop.consultar = original
        self.assertEqual([r["url"] for r in regs],
                         [self.NTC + "1", self.NTC + "1", secop.enlace_secop_ii(self.NTC + "2"), self.LOGIN])
        self.assertEqual(llamadas, ["id_del_portafolio in ('CO1.BDOS.2', 'CO1.BDOS.3')"])   # el 1 no se consulta

    def test_enlace_limpio_sin_vista_emergente(self):
        sucio = self.NTC + "11175807&isFromPublicArea=True&isModal=true&asPopupView=true"
        self.assertEqual(secop.enlace_secop_ii(sucio),
                         "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index"
                         "?noticeUID=CO1.NTC.11175807&isFromPublicArea=True&isModal=False")
        self.assertEqual(secop.enlace_secop_ii(self.LOGIN), self.LOGIN)      # sin noticeUID queda igual
        self.assertIsNone(secop.enlace_secop_ii(None))


if __name__ == "__main__":
    unittest.main()
