"""Lo que un documento nuevo arrastra del anterior: se marca, no se corrige solo, y lo propio de la persona no se marca nunca."""
import datetime as dt
import json
import time
from unittest import mock

from nucleo import copia, coteja, edita, en_nube, encargos, formatos, herramientas, hilo, lugar, papel, proyectos, redacta
from tests import test_formatos

EP = """# Estado de pago N° 02

Cliente: Inmobiliaria Sur
Obra: Torre Norte
Fecha: 15 de noviembre de 2026

Por el proyecto se cobra $4.350.000 más IVA. Contacto: ana@acme.cl, RUT 76.123.456-7.

| Partida | Avance | Monto |
|---|---|---|
| Proyecto | 40% | 1.200.000 |
| Planos | 100% | 3.150.000 |"""


class Caso(test_formatos.Caso):
    def nace(self, texto=EP, nombre="EP-03", **mas):
        formatos.guarda(self.deja(texto=texto), nombre="Estado de pago")
        dicho = formatos.nuevo("Estado de pago", nombre=nombre, **mas)
        return str(self.casa / "LIV" / f"{nombre}.docx"), dicho

    def marcados(self, ruta):
        return [d["dice"] for d in coteja.mira(ruta)["datos"]]


class MarcarTests(Caso):
    def test_what_still_belongs_to_the_last_one_is_named_and_what_changed_is_not(self):
        ruta, dicho = self.nace()
        self.assertNotIn("SIGUEN IGUAL", dicho, "recien hecho, todo es del anterior: ya se le dice que lo cambie")
        self.assertTrue(coteja.mira(ruta)["sin_tocar"])
        hecho = edita.word(ruta, [{"que": "cambiar", "busca": "Inmobiliaria Sur", "pon": "Salud Sur"}, {"que": "cambiar", "busca": "N° 02", "pon": "N° 03"},
                                  {"que": "celda", "tabla": 1, "fila": 2, "columna": 3, "pon": "2.000.000"}])
        self.assertIn("SIGUEN IGUAL", hecho)
        self.assertEqual(self.marcados(ruta), ["Obra: Torre Norte", "Fecha: 15 de noviembre de 2026", "ana@acme.cl", "76.123.456-7", "«proyecto se cobra $4.350.000 más IVA»", "Planos: 3.150.000"])
        for no in ("Inmobiliaria", "N° 02", "1.200.000", "100%", "Avance"):
            self.assertNotIn(no, " ".join(self.marcados(ruta)))
        self.assertEqual([d["alto"] for d in coteja.mira(ruta)["datos"]], [True, True, False, False, False, False])

    def test_with_all_of_it_changed_it_says_so_and_counts_what_is_missing(self):
        ruta, _ = self.nace("Cliente: Inmobiliaria Sur\n\nObra: Torre Norte")
        hecho = edita.word(ruta, [{"que": "cambiar", "busca": "Inmobiliaria Sur", "pon": "Salud Sur"}, {"que": "cambiar", "busca": "Torre Norte", "pon": "[Por confirmar]"}])
        self.assertIn("no veo que le quede ningún dato suyo", hecho)
        v = coteja.mira(ruta)
        self.assertEqual((v["datos"], v["faltan"], v["sin_tocar"]), ([], 1, False))

    def test_the_same_date_or_amount_written_another_way_is_still_the_same(self):
        ruta, _ = self.nace("Entrega el 15/11/2026 por $4.350.000.")
        edita.word(ruta, [{"que": "cambiar", "busca": "15/11/2026", "pon": "15 de noviembre de 2026"}, {"que": "cambiar", "busca": "$4.350.000", "pon": "4.350.000 pesos"}])
        self.assertEqual(self.marcados(ruta), ["15 de noviembre de 2026", "«de 2026 por 4.350.000 pesos»"])

    def test_her_own_data_the_project_of_this_one_and_today_are_never_marked(self):
        hoy = dt.date.today()
        ruta, _ = self.nace(f"Cliente: Salud Sur\n\nObra: Hospital de Curicó\n\nFecha: {hoy:%d/%m/%Y}\n\nEscribe a hola@acme.cl por el N° 02.")
        with mock.patch.object(coteja, "_propios", return_value="acme hola@acme.cl rut 76.123.456-7"):
            todos = coteja._todos()
            todos[ruta]["suyo"] = {"nombre": "ID-0201 HOSPITAL DE CURICÓ", "codigo": "ID-0201", "cliente": "Salud Sur"}
            coteja._guarda(todos)
            edita.word(ruta, [{"que": "poner_al_final", "pon": "Algo nuevo."}])
            self.assertEqual([d["dice"] for d in coteja.mira(ruta)["datos"] if "Fecha" not in d["dice"]], ["N° 02"])

    def test_another_project_she_has_is_noticed_even_without_a_label(self):
        proyectos.pon("Edificio Mirador", "", "ID-0202")
        proyectos.pon("Loteo Norte", "", "ID-0203")
        ruta, _ = self.nace("Se revisó el Edificio Mirador completo.\n\nQueda lista.", proyecto="Loteo Norte")
        edita.word(ruta, [{"que": "cambiar", "busca": "Queda lista.", "pon": "Loteo Norte queda lista."}])
        self.assertEqual(self.marcados(ruta), ["Nombra otro proyecto: ID-0202 EDIFICIO MIRADOR"])
        con, _ = self.nace("Obra: Edificio Mirador\n\nQueda lista.", nombre="Otra", proyecto="Loteo Norte")
        edita.word(con, [{"que": "cambiar", "busca": "Queda lista.", "pon": "Queda muy bien."}])
        self.assertEqual(self.marcados(con), ["Obra: Edificio Mirador"], "una vez, y no dos")
        coteja.bien(con, coteja.mira(con)["datos"][0]["id"])
        self.assertEqual(self.marcados(con), [], "dado por bueno, no vuelve con otro nombre")
        edita.word(ruta, [{"que": "cambiar", "busca": "el Edificio Mirador", "pon": "Loteo Norte"}])
        self.assertEqual(self.marcados(ruta), [])

    def test_headers_and_two_column_sheets_count_too(self):
        ruta, _ = self.nace("| Cliente | Inmobiliaria Sur |\n|---|---|\n| Contrato | 4471 |\n| Superficie | 320 m2 |")
        edita.word(ruta, [{"que": "poner_al_final", "pon": "Fin."}])
        self.assertEqual(self.marcados(ruta), ["Cliente: Inmobiliaria Sur", "Contrato: 4471"])

    def test_a_row_of_headings_is_not_data(self):
        ruta, _ = self.nace("| Fecha | Cliente | Monto |\n|---|---|---|\n| 02/10/2026 | Andes | 900 |")
        edita.word(ruta, [{"que": "celda", "tabla": 1, "fila": 2, "columna": 1, "pon": "05/12/2026"}])
        self.assertEqual(self.marcados(ruta), ["Cliente: Andes", "Andes: 900"])

    def test_an_excel_by_its_cells_and_never_its_sums(self):
        ruta = self.casa / "Cotizacion.xlsx"
        ruta.write_bytes(redacta.excel("Cliente | Andes\nFecha | 03/10/2026\nPartida | Monto\nProyecto | 1500000\nPlanos | 800000\nTotal | =SUMA(B4:B5)")[0])
        formatos.guarda(str(ruta))
        formatos.nuevo("Cotizacion", nombre="C-02")
        nueva = str(self.casa / "LIV" / "C-02.xlsx")
        dicho = edita.excel(nueva, [{"celda": "B4", "pon": "2000000"}])
        self.assertIn("SIGUEN IGUAL", dicho)
        dichos = {d["donde"]: d["dice"] for d in coteja.mira(nueva)["datos"]}
        self.assertEqual(dichos["B1"], "Cliente: Andes")
        self.assertIn("B2", dichos)
        self.assertIn("B5", dichos)
        self.assertNotIn("B4", dichos)
        self.assertNotIn("B6", dichos)


    def test_a_long_sheet_does_not_make_the_window_wait(self):
        filas = "\n".join(f"{i} | Recinto {i} | {i * 7} | {1000 + i}" for i in range(1, 3000))
        ruta = self.casa / "Largo.xlsx"
        ruta.write_bytes(redacta.excel("N | Recinto | Caudal | Monto\n" + filas)[0])
        t = time.perf_counter()
        lista = coteja.trozos(ruta, ".xlsx")
        self.assertEqual(lista[-1]["arriba"], "Monto")
        self.assertLess(time.perf_counter() - t, 20)
        with mock.patch.object(coteja, "CELDAS", 100):
            with self.assertRaises(coteja.Fallo):
                coteja.trozos(ruta, ".xlsx")


class SeguirTests(Caso):
    def test_the_next_revision_is_still_compared_with_where_it_came_from(self):
        ruta, _ = self.nace()
        edita.word(ruta, [{"que": "cambiar", "busca": "N° 02", "pon": "N° 03"}])
        with open(ruta, "rb") as f:
            datos = f.read()
        otra = self.casa / "LIV" / "EP-03_Rev01.docx"
        otra.write_bytes(datos)
        coteja.sigue(self.casa / "LIV" / "EP-03.docx", otra)
        self.assertIn("Obra: Torre Norte", self.marcados(otra))

    def test_one_that_came_from_nowhere_says_nothing(self):
        suelto = self.deja()
        self.assertIsNone(coteja.mira(suelto))
        self.assertEqual(coteja.nota(suelto), "")

    def test_a_file_it_cannot_read_does_not_stop_the_work(self):
        ruta, _ = self.nace()
        with open(ruta, "wb") as f:
            f.write(b"a medias")
        self.assertIsNone(coteja.mira(ruta))
        with mock.patch.object(coteja, "trozos", side_effect=coteja.Fallo("no", "COTEJA_TIPO", 415)):
            self.assertIn("Hecho en", formatos.nuevo("Estado de pago", nombre="Otro"))

    def test_a_broken_record_is_ignored(self):
        lugar.COTEJOS.write_text(json.dumps({"x": 3, "y": {"datos": "no"}}), encoding="utf-8")
        self.assertEqual(coteja._todos(), {})


class DarPorBuenoTests(Caso):
    def suya(self):
        ruta, _ = self.nace()
        with hilo.ejecuta("t1", None, "liv"):
            papel.dejado(ruta)
        papel.del_turno("t1", "liv")
        edita.word(ruta, [{"que": "cambiar", "busca": "N° 02", "pon": "N° 03"}])
        cual = next(iter(json.loads(lugar.PAPELES.read_text(encoding="utf-8"))))
        return ruta, cual

    def test_it_is_right_as_it_is(self):
        ruta, cual = self.suya()
        v = papel.desde_ventana({"id": cual, "hace": "lee"})
        self.assertEqual((v["coteja"]["con"], v["coteja"]["fijo"]), ("Estado de pago", True))
        obra = next(d for d in v["coteja"]["datos"] if d["dice"].startswith("Obra"))
        despues = papel.desde_ventana({"id": cual, "hace": "bien", "dato": obra["id"]})
        self.assertNotIn("Obra: Torre Norte", [d["dice"] for d in despues["coteja"]["datos"]])
        self.cae("COTEJA_CUAL", papel.desde_ventana, {"id": cual, "hace": "bien", "dato": obra["id"]})
        otra, _ = self.nace(nombre="EP-04")
        edita.word(otra, [{"que": "cambiar", "busca": "N° 02", "pon": "N° 04"}])
        self.assertIn("Obra: Torre Norte", self.marcados(otra), "solo valia para aquel")

    def test_or_always_goes_like_that_in_this_format(self):
        ruta, cual = self.suya()
        obra = next(d for d in coteja.mira(ruta)["datos"] if d["dice"].startswith("Obra"))
        papel.desde_ventana({"id": cual, "hace": "bien", "dato": obra["id"], "siempre": True})
        otra, _ = self.nace(nombre="EP-04")                                   # guardar otra vez el formato no lo olvida
        edita.word(otra, [{"que": "cambiar", "busca": "N° 02", "pon": "N° 04"}])
        self.assertNotIn("Obra: Torre Norte", self.marcados(otra))
        self.assertIn("Cliente: Inmobiliaria Sur", self.marcados(otra))


class CompararTests(Caso):
    def test_two_files_side_by_side(self):
        a = self.deja("Oferta_Rev01.docx", "Cliente: Andes\n\nSe instalan 3 equipos.\n\nPlazo de 30 días.")
        b = self.deja("Oferta_Rev02.docx", "Cliente: Andes\n\nSe instalan 5 equipos.\n\nPlazo de 30 días.\n\nIncluye puesta en marcha.")
        visto = []
        dicho = coteja.compara(b, a, lambda r, q: visto.append(q))
        self.assertIn("«Se instalan 3 equipos.» → «Se instalan 5 equipos.»", dicho)
        self.assertIn("Nuevo (1):\n- «Incluye puesta en marcha.»", dicho)
        self.assertIn("Cliente: Andes", dicho)
        self.assertEqual(visto, ["leído", "leído"])
        self.assertEqual(coteja.compara(b), dicho, "sin decir cual, la revision anterior")
        self.assertIn("Dicen lo mismo", coteja.compara(a, self.deja("Copia.docx", "Cliente: Andes\n\nSe instalan 3 equipos.\n\nPlazo de 30 días.")))

    def test_what_it_needs_to_know(self):
        suelto = self.deja("Suelto.docx", "Hola")
        self.cae("COTEJA_CON", coteja.compara, suelto)
        self.cae("COTEJA_CON", coteja.compara, suelto, suelto)
        self.cae("COTEJA_NADA", coteja.compara, str(self.casa / "nada.docx"))
        (self.casa / "x.txt").write_text("hola", encoding="utf-8")
        self.cae("COTEJA_TIPO", coteja.compara, str(self.casa / "x.txt"))

    def test_the_tool_only_looks(self):
        h = next(h for h in herramientas.CATALOGO if h.nombre == "comparar_documentos")
        self.assertFalse(h.cambia() or h.permiso)
        self.assertTrue(h.sale)
        self.assertNotIn(h.nombre, en_nube.HERRAMIENTAS)
        self.assertNotIn(h.nombre, encargos.PUEDE)
        self.assertIn("COTEJOS", copia.NO_ENTRAN)

