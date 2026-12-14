"""Pruebas de presentables (tope 70 M, documentos) y adjudicados (contratos + proveedores).
Los registros son reales de datos.gov.co (tomados el 2026-12-03), recortados."""
import unittest
from datetime import datetime
from pathlib import Path

from radar import adjudicados, documentos, secop
from radar.filtro import Filtro
from radar.main import cargar_perfil

PERFIL, VERSION = cargar_perfil(Path(__file__).resolve().parent.parent / "config" / "perfil.yaml")
AHORA = datetime(2026, 12, 3, 12, 0)

CONTRATO_REAL = {
    "nombre_entidad": "INSTITUTO DE DEPORTES Y RECREACION DE MEDELLIN", "nit_entidad": "800194096",
    "departamento": "Antioquia", "ciudad": "Medellín", "proceso_de_compra": "CO1.BDOS.6320235",
    "id_contrato": "CO1.PCCNTR.6479371", "estado_contrato": "Cerrado",
    "codigo_de_categoria_principal": "V1.49161500",
    "descripcion_del_proceso": "SUMINISTRO DE IMPLEMENTOS DEPORTIVOS PARA LAS ESCUELAS POPULARES DEL DEPORTE",
    "objeto_del_contrato": "SUMINISTRO DE IMPLEMENTOS DEPORTIVOS PARA LAS ESCUELAS POPULARES DEL DEPORTE",
    "tipo_de_contrato": "Suministros", "modalidad_de_contratacion": "Selección abreviada subasta inversa",
    "fecha_de_firma": "2026-07-03T19:58:29.385", "fecha_de_inicio_del_contrato": "2026-07-03T23:59:00.000",
    "fecha_de_fin_del_contrato": "2026-12-21T23:59:00.000", "documento_proveedor": "901361940",
    "proveedor_adjudicado": "GRUPO ROBAYO S.A.S.", "codigo_proveedor": "717207468",
    "valor_del_contrato": "622715264",
    "urlproceso": {"url": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.1"},
}

PROVEEDOR_REAL = {
    "codigo": "700757016", "nombre": "HECTOR GARCIA GONZALEZ", "nit": "5888679", "esta_activa": "Si",
    "telefono": "3208985125", "fax": "No Provisto", "correo": "proveedor@ejemplo.com",
    "direccion": "DIAGONAL 40 N 37 37", "departamento": "Boyacá", "municipio": "Sogamoso",
    "sitio_web": "No Provisto", "tipo_empresa": "Persona Natural colombiana", "espyme": "NO",
    "nombre_representante_legal": "HECTOR GARCIA GONZALEZ", "correo_representante_legal": "proveedor@ejemplo.com",
}


def doc(id_, nombre, tam=1000, proceso="CO1.BDOS.1"):
    return {"id_documento": str(id_), "proceso": proceso, "nombre_archivo": nombre, "tamanno_archivo": str(tam),
            "extensi_n": "pdf", "fecha_carga": "2026-09-30T00:00:00.000",
            "url_descarga_documento": {"url": f"https://community.secop.gov.co/x?DocumentId={id_}"}}


def proc(nombre, precio):
    return {"nombre": nombre, "descripcion": nombre, "modalidad": "Mínima cuantía", "precio_base": precio,
            "departamento": "Boyacá", "fecha_cierre": "2026-12-10T10:00:00", "unspsc_principal": None,
            "unspsc_adicionales": []}


class DBFalsa:
    def __init__(self):
        self.upserts = {}

    def upsert(self, tabla, filas, conflicto, devolver=None):
        self.upserts[tabla] = (filas, conflicto)
        if tabla == "proveedores":
            return [{"id": 7, "codigo": f["codigo"]} for f in filas]
        return []

    def leer(self, tabla, params):
        return [{"id": 55, "id_portafolio": "CO1.BDOS.6320235"}] if tabla == "procesos" else []


class TestPresentables(unittest.TestCase):
    def test_tope_por_modalidad(self):
        # Sin RUP (mínima cuantía, por defecto en proc): hasta 100 M. Con RUP: 70 M (ver test_radar.test_tope_sin_rup).
        f = Filtro(PERFIL)
        self.assertTrue(f.evaluar(proc("Dotación de material didáctico", 100_000_000), AHORA).relevante)
        r = f.evaluar(proc("Dotación de material didáctico", 100_000_001), AHORA)
        self.assertFalse(r.relevante)
        self.assertIn("Cuantía fuera de rango", r.motivo)
        self.assertTrue(f.evaluar(proc("Dotación de material didáctico", 0), AHORA).relevante)   # sin precio: revisar

    def test_portafolio_en_secop_ii(self):
        r = secop.normalizar_secop_ii({"id_del_proceso": "CO1.REQ.1", "id_del_portafolio": "CO1.BDOS.9"})
        self.assertEqual(r["id_portafolio"], "CO1.BDOS.9")
        self.assertIsNone(secop.normalizar_secop_i({"uid": "1"})["id_portafolio"])


class TestDocumentos(unittest.TestCase):
    def test_clasificar(self):
        casos = {
            "GCCON-F-046-Estudioprevio Definitivo.pdf": "estudio_previo",
            "GCCON-F-022AnexoalPliego Definitivo.pdf": "anexos_formatos",
            "GCCON-F-070Adendaalproceso_SAMC-RB-CM-003-2026.pdf": "adenda",
            "Invitación pública mínima cuantía.pdf": "pliego_invitacion",
            "7. Matriz 2 - Riesgos CCE-EICP-FM-118.pdf": "riesgos",
            "8. CDP 3226 MINERO MINA.pdf": "presupuestal",
            "6. ANALISIS DEL SECTOR (2).pdf": "analisis_sector",
            "Resolucion Apertura 15-02119.pdf": "acto_apertura",
            "9. Acta Comite de Contratación.pdf": "evaluacion",
            "6.1.1. COTIZACIÓN MINA DIDÁCTICA.pdf": "cotizacion",
            "FORMATOS.zip": "anexos_formatos",
            "Cartagena foto.jpg": "otro",
        }
        for nombre, tipo in casos.items():
            self.assertEqual(documentos.clasificar(nombre), tipo, nombre)

    def test_deduplica_y_enlaza(self):
        filas = [doc(1, "Estudio previo.pdf"), doc(3, "Estudio previo.pdf"), doc(2, "Estudio previo.pdf", tam=5),
                 doc(4, "Pliego.pdf", proceso="CO1.BDOS.2")]
        original = secop.consultar
        secop.consultar = lambda dataset, where, orden, **kw: iter(filas)
        db = DBFalsa()
        try:
            stats = documentos.actualizar(db, [{"id": 10, "id_portafolio": "CO1.BDOS.1"},
                                               {"id": 20, "id_portafolio": "CO1.BDOS.2"}, {"id": 30}])
        finally:
            secop.consultar = original
        guardadas, conflicto = db.upserts["documentos"]
        self.assertEqual(conflicto, "proceso_id,nombre,tamano")
        self.assertEqual(sorted((g["proceso_id"], g["id_documento"]) for g in guardadas),
                         [(10, "2"), (10, "3"), (20, "4")])          # el id 1 es copia del 3
        self.assertNotIn("id_portafolio", guardadas[0])
        self.assertEqual(stats, {"procesos": 2, "con_documentos": 2, "documentos": 3})


class TestAdjudicados(unittest.TestCase):
    def test_normalizar(self):
        c = secop.normalizar_contrato(CONTRATO_REAL)
        self.assertEqual(c["id_portafolio"], "CO1.BDOS.6320235")
        self.assertEqual(c["proveedor_codigo"], "717207468")
        self.assertEqual(c["valor"], 622_715_264)
        self.assertEqual(c["unspsc_principal"], "49161500")
        self.assertEqual(c["fecha_firma"], "2026-07-03T19:58:29")
        p = secop.normalizar_proveedor(PROVEEDOR_REAL)
        self.assertIsNone(p["sitio_web"])                           # "No Provisto"
        self.assertFalse(p["es_pyme"])
        self.assertTrue(p["activo"])

    def test_solo_tema_ignora_modalidad_y_monto(self):
        f = Filtro(PERFIL)
        relevantes = adjudicados.filtrar([secop.normalizar_contrato(CONTRATO_REAL)], f, VERSION)
        self.assertEqual(len(relevantes), 1)                       # 622 M y ya firmado: igual cuenta
        servicio = dict(CONTRATO_REAL, objeto_del_contrato="PRESTACIÓN DE SERVICIOS PROFESIONALES DE ABOGADO",
                        descripcion_del_proceso="PRESTACIÓN DE SERVICIOS PROFESIONALES DE ABOGADO",
                        codigo_de_categoria_principal="V1.80111600")
        self.assertEqual(adjudicados.filtrar([secop.normalizar_contrato(servicio)], f, VERSION), [])

    def test_guardar_enlaza_proveedor_y_proceso(self):
        original = secop.consultar
        secop.consultar = lambda dataset, where, orden, **kw: iter([dict(PROVEEDOR_REAL, codigo="717207468")])
        db = DBFalsa()
        try:
            rel = adjudicados.filtrar([secop.normalizar_contrato(CONTRATO_REAL)], Filtro(PERFIL), VERSION)
            stats = adjudicados.guardar(db, rel)
        finally:
            secop.consultar = original
        contratos, conflicto = db.upserts["contratos"]
        self.assertEqual(conflicto, "fuente,id_contrato")
        self.assertEqual((contratos[0]["proveedor_id"], contratos[0]["proceso_id"]), (7, 55))
        self.assertNotIn("proveedor_codigo", contratos[0])
        self.assertEqual(stats["sin_datos_de_contacto"], 0)


class TestSoloUtiles(unittest.TestCase):
    def test_guarda_relevantes_y_los_que_ya_estaban(self):
        from radar.main import solo_utiles
        procesos = [{"clave": f"secop2:{i}", "fuente": "secop2", "id_proceso": str(i)} for i in range(4)]
        analisis = [{"clave": f"secop2:{i}", "relevante": i == 0} for i in range(4)]
        p, a = solo_utiles(procesos, analisis, {("secop2", "2")})
        self.assertEqual([x["id_proceso"] for x in p], ["0", "2"])     # 0 relevante, 2 ya estaba (p. ej. cerró)
        self.assertEqual([x["clave"] for x in a], ["secop2:0", "secop2:2"])


if __name__ == "__main__":
    unittest.main()
