import csv
import io
import unittest
from datetime import datetime, timezone

from radar.boletin import ALTO_TARJETA, ordenar_adjudicados, ordenar_presentables, _docs, _encaja, _suavizar, _valor_corto, armar, consultar, consultar_adjudicados, debe_alertar, horas_desde, ya_salio_hoy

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
        asunto, html, texto, _, _ = armar([proc(i) for i in range(5)], [], 3, AHORA, maximo=2, horas_ultima_ok=2)
        self.assertIn("5 presentables (0 cierran pronto)", asunto)
        self.assertNotIn("<b>\"", html)
        self.assertIn("Kits escolares &lt;b&gt;", html)
        self.assertIn("&amp;b=2", html)
        self.assertIn("+ 3 más en el Excel de presentables", html)
        self.assertIn("Mostramos los 2 de mayor prioridad.", html)
        self.assertIn("$12,5 M", texto)
        self.assertIn("+ 3 más", texto)
    def test_valor_corto(self):
        self.assertEqual(_valor_corto(None), "—")
        self.assertEqual(_valor_corto(850000), "$850 mil")
        self.assertEqual(_valor_corto(5000000), "$5 M")
        self.assertEqual(_valor_corto(320000000), "$320 M")
        self.assertEqual(_valor_corto(4200000000), "$4.200 M")

    def test_cierre_urgente_en_rojo(self):
        _, html, texto, _, _ = armar([], [proc(1, cierre="2026-12-01T18:00:00"), proc(2, cierre="2026-12-02T10:00:00"),
                                          proc(3, cierre="2026-12-03T18:00:00")], 3, AHORA, horas_ultima_ok=2)
        self.assertIn("Cierra hoy 6:00 p. m.", html)
        self.assertIn("Cierra mañana 10:00 a. m.", html)
        self.assertIn("Cierra jue 03/12", html)
        self.assertEqual(html.count("#fee2e2"), 1)                     # solo el de hoy va en rojo
        self.assertIn("Cierra hoy 6:00 p. m.", texto)
    def test_csv_lleva_todo(self):
        p = proc(9)
        p["precio_base"] = None
        _, html, _, tabla, _ = armar([proc(i) for i in range(5)] + [p], [proc(7)], 3, AHORA, maximo=2)
        filas = list(csv.reader(io.StringIO(tabla), delimiter=";"))
        self.assertEqual(filas[0][0], "Sección")
        self.assertEqual(len(filas), 1 + 7)
        self.assertEqual(filas[1][0], "Cierra pronto")
        self.assertEqual(filas[0][2], "Fuente")
        self.assertEqual(filas[1][8], "12500000")
        self.assertEqual(filas[-1][8], "")

    def test_sale_aunque_no_haya_procesos_y_muestra_salud(self):
        asunto, html, texto, _, _ = armar([], [], 3, AHORA, horas_ultima_ok=2.2)
        self.assertTrue(asunto.startswith("Radar Tikariy · 0 presentables (0 cierran pronto) · 0 adjudicados"))
        self.assertIn("No hay procesos nuevos ni por cerrar.", html)
        self.assertIn("Última corrida OK: hace 2 h", html)
        self.assertIn("Última corrida OK: hace 2 h", texto)
    def test_bot_caido_se_marca(self):
        asunto, html, _, _, _ = armar([], [], 3, AHORA, horas_ultima_ok=9)
        self.assertTrue(asunto.startswith("ALERTA · "))
        self.assertIn("El radar no está corriendo", html)

    def test_prioridad_dos_columnas_y_sin_emojis(self):
        import re
        media_urgente = proc(1, nivel="media", cierre="2026-12-01T18:00:00", nombre="Media urgente")
        alta_tarde = proc(2, nivel="alta", cierre="2026-12-03T18:00:00", nombre="Alta tarde")
        alta_pronto = proc(3, nivel="alta", cierre="2026-12-02T10:00:00", nombre="Alta pronto")
        adj = [{"id": i, "proveedor": f"Empresa {v}", "valor": v, "nivel": n, "objeto": "x", "entidad": "y"}
               for i, (v, n) in enumerate([(5, "media"), (10, "alta"), (900, "alta")])]
        asunto, html, texto, _, _ = armar([alta_tarde], [media_urgente, alta_pronto], 3, AHORA, adjudicados=adj)
        orden = [html.index(t) for t in ("Alta pronto", "Alta tarde", "Media urgente")]
        self.assertEqual(orden, sorted(orden))                          # alta primero; dentro, el que cierra antes
        orden = [html.index(f"Empresa {v}<") for v in (900, 10, 5)]
        self.assertEqual(orden, sorted(orden))                          # alta primero; dentro, el de mayor valor
        self.assertIn("Prioridad alta", html)
        self.assertIn("Prioridad media", html)
        # Lado a lado y emparejados por fila: presentable 1 | adjudicado 1, presentable 2 | adjudicado 2…
        self.assertLess(html.index("Alta pronto"), html.index("Empresa 900<"))
        self.assertLess(html.index("Empresa 900<"), html.index("Alta tarde"))
        self.assertEqual(html.count(f'height="{ALTO_TARJETA}"'), 6)    # 3 presentables + 3 adjudicados, misma altura
        self.assertLess(html.index(">Presentables <"), html.index(">Adjudicados <"))
        self.assertIn(">Presentables <", html)
        self.assertIn(">Adjudicados <", html)
        emojis = re.compile("[🌀-🫿☀-➿⏰-⏿]")
        self.assertIsNone(emojis.search(html + texto + asunto))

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

    def test_documentos_de_cada_presentable(self):
        p = dict(proc(1), documentos=14, documentos_por_tipo={"pliego_invitacion": 1, "otro": 13})
        self.assertEqual(_docs(p), "14 documentos")
        self.assertEqual(_docs(dict(proc(3), documentos=1)), "1 documento")
        self.assertEqual(_docs(proc(2)), "")                          # sin documentos: no se muestra nada
        _, html, texto, tabla, _ = armar([p], [], 3, AHORA)
        self.assertIn("14 documentos", html)
        self.assertIn("14 documentos", texto)
        self.assertEqual(list(csv.reader(io.StringIO(tabla), delimiter=";"))[1][10], "14")

    def test_resumen_de_cada_tarjeta(self):
        self.assertEqual(_encaja("producto: kit escolar, material didactico; UNSPSC 6010; ojo: obra"),
                         "Encaja por: kit escolar, material didactico, código UNSPSC 6010.")
        self.assertEqual(_encaja("contexto: primera infancia + dotacion"), "Encaja por: primera infancia y dotacion.")
        self.assertEqual(_encaja(None), "")
        # Las tildes salen del texto original del proceso; el plural también.
        self.assertEqual(_encaja("producto: material didactico, papeleria, juguete",
                                 "COMPRA DE MATERIAL DIDÁCTICO, PAPELERÍA Y JUGUETES PARA EL CDI"),
                         "Encaja por: material didáctico, papelería, juguetes.")
        self.assertEqual(_encaja("contexto: ninos + dotacion", "Dotación para niños del ICBF"),
                         "Encaja por: niños y dotación.")
        self.assertEqual(_encaja("contexto: icbf + kit", "kits"), "Encaja por: ICBF y kits.")
        p = dict(proc(1), modalidad="Mínima cuantía", fecha_publicacion="2026-11-28T08:00:00",
                 motivo="producto: kit escolar", descripcion="Kits escolares <b>")
        adj = [{"id": 1, "proveedor": "GRUPO ROBAYO SAS", "tipo_empresa": "Persona Jurídica", "es_pyme": True,
                "entidad": "INDER", "ciudad": "Medellín", "departamento": "Antioquia", "modalidad": "Mínima cuantía",
                "fecha_firma": "2026-11-28T10:00:00", "fecha_fin": "2026-12-21T00:00:00", "valor": 5e6,
                "objeto": "SUMINISTRO DE BALONES", "motivo": "producto: implementos deportivos", "nivel": "alta"}]
        _, html, _, _, _ = armar([p], [], 3, AHORA, adjudicados=adj)
        self.assertIn("Lo contrata Municipio X (Boyacá) por mínima cuantía.", html)
        self.assertIn("Recibe ofertas hasta el mié 02/12, 10:00 a. m. · publicado el 28/11.", html)
        self.assertNotIn("Objeto: Kits escolares", html)                 # la descripción repite el título: no se pone
        self.assertIn("Encaja por: kits escolares.", html)          # como está escrito en el título
        self.assertIn("Persona jurídica, pyme.", html)
        self.assertIn("Firmó el 28/11 con INDER (Medellín, Antioquia) por mínima cuantía, vigente hasta el 21/12.", html)
        self.assertIn("Objeto: Suministro de balones", html)

    def test_suavizar_mayusculas(self):
        self.assertEqual(_suavizar("ADQUISICIÓN DE MATERIAL DIDÁCTICO PARA LOS CDI DEL ICBF"),
                         "Adquisición de material didáctico para los CDI del ICBF")
        self.assertEqual(_suavizar("ALCALDÍA MUNICIPAL DE TUNJA", titulo=True), "Alcaldía Municipal de Tunja")
        self.assertEqual(_suavizar("GRUPO ROBAYO S.A.S.", titulo=True), "Grupo Robayo S.A.S.")
        self.assertEqual(_suavizar("Dotación para el Hogar Infantil"), "Dotación para el Hogar Infantil")  # ya venía bien
        self.assertEqual(_suavizar(None), "")
    def test_seccion_de_adjudicados(self):
        adj = [{"id": i, "proveedor": "GRUPO <ROBAYO> SAS", "objeto": "SUMINISTRO DE IMPLEMENTOS DEPORTIVOS",
                "entidad": "INDER MEDELLIN", "departamento": "Antioquia", "valor": 622_715_264,
                "fecha_firma": "2026-11-28T10:00:00", "url": "https://x.co", "nivel": "alta",
                "correo": "ventas@robayo.co", "telefono": "3001234567", "documento_proveedor": "901361940"}
               for i in range(3)]
        adj[2].update(correo=None, telefono=None)
        asunto, html, texto, _, tabla_a = armar([], [], 3, AHORA, maximo=2, horas_ultima_ok=1, adjudicados=adj,
                                                tope=70_000_000)
        self.assertIn("3 adjudicados", asunto)
        self.assertIn("de hasta $70 M", html)
        self.assertIn("Grupo &lt;Robayo&gt; SAS", html)
        self.assertIn('href="mailto:ventas@robayo.co"', html)
        self.assertIn(">ventas@robayo.co</a>", html)                # el correo se ve escrito
        self.assertIn("Tel. 3001234567", html)
        self.assertIn("font-size:20px;font-weight:800;color:#111827;white-space:nowrap\">$623 M", html)  # monto resaltado
        self.assertIn("Suministro de implementos deportivos", html)
        self.assertIn("$623 M", html)
        self.assertIn("+ 1 más en el Excel de adjudicados", html)
        self.assertIn("ventas@robayo.co · 3001234567", texto)
        filas = list(csv.reader(io.StringIO(tabla_a), delimiter=";"))
        self.assertEqual(len(filas), 1 + 3)                            # el Excel lleva todos, no solo los 2 del correo
        self.assertEqual(filas[1][4], "ventas@robayo.co")
        self.assertEqual(filas[3][4], "")
    def test_modo_prueba_no_filtra_por_notificado(self):
        db = DBFalsa([proc(1)], [])
        consultar(db, 3, ["alta"], AHORA, solo_nuevos=False)
        self.assertNotIn("notificado", db.params[0])
        db = DBFalsa([], [])
        db.respuestas = [[]]
        consultar_adjudicados(db, ["alta"], firmados_desde=datetime(2026, 11, 24))
        self.assertNotIn("notificado", db.params[0])
        self.assertEqual(db.params[0]["fecha_firma"], "gte.2026-11-24T00:00:00")

    def test_consulta_adjudicados_no_notificados(self):
        db = DBFalsa([], [])
        db.respuestas = [[{"id": 1}]]
        self.assertEqual(consultar_adjudicados(db, ["alta", "media"]), [{"id": 1}])
        self.assertEqual(db.params[0]["notificado"], "is.null")
        self.assertEqual(db.params[0]["nivel"], "in.(alta,media)")

    def test_sin_fecha_de_cierre(self):
        _, html, _, _, _ = armar([proc(1, cierre=None)], [], 3, AHORA)
        self.assertIn("Cierre: ver en el enlace", html)

    def test_tarjeta_dice_la_fuente(self):
        externo = proc(1) | {"fuente": "ungm", "precio_base": 0, "entidad": "IOM"}
        _, html, texto, tabla, _ = armar([proc(2), externo], [], 3, AHORA)
        self.assertIn("Fuente: SECOP II.", html)
        self.assertIn("Fuente: UNGM (portal de compras de la ONU).", html)
        self.assertIn("Sin precio", html)                       # 0 no es "$0 mil"
        self.assertIn("UNGM", texto)
        self.assertIn("UNGM (portal de compras de la ONU)", tabla)


def fichas(*nombres):
    return [{"nombre": n} for n in nombres]


class TestCatalogoEnBoletin(unittest.TestCase):
    """Cada tarjeta dice si Tikariy maneja lo pedido y qué fichas ofrecer (tablas cotejos / cotejos_contratos)."""

    def test_orden_desempata_por_veredicto(self):
        a = dict(proc(1, cierre="2026-12-02T10:00:00"), veredicto="bajo")
        b = dict(proc(2, cierre="2026-12-05T10:00:00"), veredicto="alto")
        c = dict(proc(3, nivel="media", cierre="2026-12-02T10:00:00"), veredicto="alto")
        d = dict(proc(4, cierre="2026-12-01T12:00:00"))                      # sin cotejo: al final de su prioridad
        self.assertEqual([p["id"] for p in ordenar_presentables([a, b, c, d], [])], [2, 1, 4, 3])
        adj = [{"id": 1, "nivel": "alta", "valor": 900, "veredicto": "bajo"},
               {"id": 2, "nivel": "alta", "valor": 100, "veredicto": "alto"},
               {"id": 3, "nivel": "alta", "valor": 500, "veredicto": "parcial"}]
        self.assertEqual([c["id"] for c in ordenar_adjudicados(adj)], [2, 3, 1])

    def test_chip_y_fichas_sin_repetir(self):
        p = dict(proc(1), veredicto="alto", items_total=3, items_tenemos=2, cobertura=0.667,
                 items_cotejo=[{"productos": fichas("OLLA # 20 EN ALUMINIO", "OLLA # 24 EN ALUMINIO")},
                               {"productos": fichas("PAPELERA ADMINISTRATIVA", "PAPELERA ADMINISTRATIVA")}],
                 productos_cotejo=fichas("Papelera Administrativa", "CALDERO"))
        _, html, texto, tabla, _ = armar([p], [], 3, AHORA)
        self.assertIn("Le vendemos el 67% de lo que piden", html)
        for n in ("Olla # 20 en aluminio", "Papelera administrativa", "Olla # 24 en aluminio"):
            self.assertIn(f"· {n}</div>", html)
        self.assertEqual(html.count("apelera"), 1)
        self.assertIn("Catálogo: Le vendemos el 67% de lo que piden", texto)
        self.assertIn("los tenemos en catálogo", html)
        filas = list(csv.reader(io.StringIO(tabla), delimiter=";"))
        self.assertEqual(filas[1][filas[0].index("Catálogo")], "Le vendemos el 67% de lo que piden")

    def test_fuera_de_catalogo_sin_fichas(self):
        p = dict(proc(1), veredicto="bajo", items_total=1, items_tenemos=0,
                 productos_cotejo=fichas("PAPELERA ADMINISTRATIVA"))
        _, html, _, _, _ = armar([p], [], 3, AHORA)
        self.assertIn("Fuera de catálogo", html)
        self.assertNotIn("· Papelera", html)

    def test_adjudicado_y_sin_cotejo(self):
        adj = {"id": 1, "proveedor": "GRUPO SAS", "objeto": "MENAJE", "nivel": "alta", "valor": 1,
               "veredicto": "alto", "cobertura": 1, "items_cotejo": [{"productos": fichas("CALDERO")}]}
        _, html, _, _, tabla_a = armar([proc(2)], [], 3, AHORA, adjudicados=[adj])
        self.assertIn("Le vendemos el 100% de lo que compró", html)
        self.assertIn("Caldero", html)
        self.assertNotIn("de lo que piden", html)            # el presentable sin cotejo sale como antes, sin chip
        self.assertIn("Le vendemos el 100% de lo que compró", tabla_a)

    def test_adjudicados_sin_migracion(self):
        class DBVieja(DBFalsa):
            def leer(self, tabla, params):
                if "veredicto" in params["select"]:
                    raise RuntimeError("Supabase 400: column v_adjudicados.veredicto does not exist")
                return super().leer(tabla, params)
        db = DBVieja([], [])
        db.respuestas = [[{"id": 1}]]
        self.assertEqual(consultar_adjudicados(db, ["alta"]), [{"id": 1}])


class TestCelular(unittest.TestCase):
    def test_una_columna_en_celular(self):
        adj = [{"id": i, "proveedor": f"EMPRESA {i}", "objeto": "MENAJE", "nivel": "alta", "valor": 1} for i in range(3)]
        _, html, _, _, _ = armar([proc(1)], [], 3, AHORA, maximo=2, adjudicados=adj)
        self.assertIn("@media only screen and (max-width:620px)", html)
        self.assertIn('name="viewport"', html)
        # en la tabla emparejada, la columna de adjudicados se oculta en celular…
        self.assertIn('class="tk-col tk-der"', html)
        # …y aparece debajo como lista propia, oculta en escritorio (y en Outlook)
        movil = html.split('class="tk-movil"', 1)[1]
        self.assertTrue(movil.startswith(' style="display:none;max-height:0;overflow:hidden;mso-hide:all"'))
        self.assertIn("Empresa 0", movil)
        self.assertIn("Empresa 1", movil)
        self.assertNotIn("Empresa 2", movil)                 # respeta el máximo
        self.assertIn("+ 1 más en el Excel de adjudicados", movil)
        self.assertNotIn("Kits escolares", movil)           # los presentables no se repiten


class TestUnaVezAlDia(unittest.TestCase):
    """cron-job.org dispara a las 7:30 y el cron de GitHub llega horas después: solo el primero envía."""

    def test_ya_salio_hoy(self):
        from datetime import date
        hoy = date(2026, 12, 4)
        self.assertFalse(ya_salio_hoy(None, hoy))
        self.assertTrue(ya_salio_hoy({"iniciada": "2026-12-04T12:30:05+00:00"}, hoy))     # 7:30 Colombia
        self.assertFalse(ya_salio_hoy({"iniciada": "2026-12-03T15:15:00+00:00"}, hoy))    # ayer
        # 01:00 UTC del 04/12 todavía es 03/12 en Colombia
        self.assertFalse(ya_salio_hoy({"iniciada": "2026-12-04T01:00:00+00:00"}, hoy))
        self.assertTrue(ya_salio_hoy({"iniciada": "2026-12-05T01:00:00+00:00"}, hoy))


if __name__ == "__main__":
    unittest.main()
