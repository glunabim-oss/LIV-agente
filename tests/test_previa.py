"""Las tarjetas que salen por precaucion: lo que va a cambiar, en palabras, y la pagina como quedaria. Sin guardar nada antes del clic."""
from pathlib import Path
from unittest import mock

from nucleo import agente, edita, herramientas, hechura, lugar, miniatura, permiso, previa, redacta
from tests.apoyo import Red, respuesta
from tests.test_agente import usa
from tests import test_formatos

TEXTO = "Estado de pago\n\nObra uno.\n\n| Detalle | Monto |\n|---|---|\n| Total | $900.000 |\n"
CAMBIOS = [{"que": "aspecto", "tabla": 1, "fila": 1, "columna": 1, "fondo": "#00AEFF"}, {"que": "aspecto", "tabla": 1, "fila": -1, "fondo": "#E1F4FF"}, {"que": "cambiar", "busca": "Obra uno.", "pon": "Obra dos."}]


class Caso(test_formatos.Caso):
    def setUp(self):
        super().setUp()
        self.doc = self.casa / "Recibidos" / "EP-01 Torre.docx"
        self.doc.parent.mkdir()
        self.doc.write_bytes(redacta.word(TEXTO))
        previa._HAY.clear()

    def pide(self, herramienta="editar_word", args=None, sigue=()):
        """Lo que sale en la pantalla cuando LIV lo pide habiendo leido algo ajeno."""
        red, visto = Red(respuesta([{"type": "text", "text": "Hola."}]), respuesta([usa(herramienta, args if args is not None else {"archivo": str(self.doc), "cambios": CAMBIOS}, "u1")], "tool_use"), *sigue, respuesta([{"type": "text", "text": "Lo tienes para aprobar."}]), respuesta([{"type": "text", "text": "Cambiado."}])), []
        a = agente.Agente(cliente=red.cliente(), diario=False)
        a.turno("hola", lambda _ev: None)
        a.ajeno = True                            # como si acabara de leer un correo
        a.turno("hazlo", visto.append)
        return a, visto, red


class DocumentoTests(Caso):
    def test_the_card_says_what_changes_in_words_with_its_colours(self):
        a, visto, _red = self.pide()
        t = next(e for e in visto if e["t"] == "permiso")
        c = t["claro"]
        self.assertEqual((c["que"], c["donde"], c["si"]), ("cambiar «EP-01 Torre.docx»", "Word · carpeta «Recibidos» · 3 cambios", "Sí, cambiar"))
        self.assertIn("#00AEFF", c["puntos"][0])
        self.assertRegex(c["puntos"][0], r"^Fondo celeste #00AEFF .*tabla 1 \(1 celda\)$")
        self.assertEqual(c["puntos"][2], "«Obra uno.» → «Obra dos.»")
        self.assertNotIn("{", " ".join(c["puntos"]), "sin codigo")
        self.assertIn("«EP-01 Torre_Rev01.docx». Tu original no se toca.", c["vuelta"])
        self.assertIn("escribió otra persona", c["ojo"][0])
        self.assertNotIn(str(self.casa), str(c), "la ruta, solo en la orden exacta")
        self.assertIn(str(self.doc), t["detalle"])
        self.assertEqual([p.name for p in self.doc.parent.iterdir()], ["EP-01 Torre.docx"], "antes del clic no se ha escrito nada")
        a.decide(t["n"], True, visto.append)
        self.assertTrue((self.doc.parent / "EP-01 Torre_Rev01.docx").is_file())

    def test_what_cannot_be_done_is_not_asked(self):
        _a, visto, red = self.pide(args={"archivo": str(self.doc), "cambios": [{"que": "cambiar", "busca": "No está", "pon": "x"}]})
        self.assertFalse([e for e in visto if e["t"] == "permiso"])
        self.assertIn("no está «No está»", str(red.pedidos[-1]["messages"][-1]))

    def test_excel_and_the_copy_that_was_already_its_own(self):
        libro = self.doc.with_name("Cargas.xlsx")
        libro.write_bytes(redacta.excel("| Recinto | Carga |\n|---|---|\n| Sala | 10 |")[0])
        c = next(e for e in self.pide("editar_excel", {"archivo": str(libro), "cambios": [{"que": "celda", "celda": "B2", "pon": 12}]})[1] if e["t"] == "permiso")["claro"]
        self.assertTrue(c["donde"].startswith("Excel · "))
        edita.word(str(self.doc), [CAMBIOS[2]])
        copia = self.doc.with_name("EP-01 Torre_Rev01.docx")
        e = previa.ensaya("editar_word", {"archivo": str(copia), "cambios": [{"que": "cambiar", "busca": "Obra dos.", "pon": "Obra tres."}]})
        self.assertIn("Sigo en la copia que ya había hecho yo", previa.claro(e, {})["vuelta"])

    def test_something_inside_the_file_is_told_without_a_page(self):
        args = {"archivo": str(self.doc), "cambios": [{"que": "xml", "parte": "word/document.xml", "busca": "<a/>", "pon": "<b/>"}]}
        c = previa.claro(previa.ensaya("editar_word", args), args)
        self.assertEqual((c["previa"], len(c["puntos"])), ("", 1))
        self.assertIn("Cambiar por dentro word/document.xml", c["puntos"][0])

    def test_the_pages_that_change_and_nothing_left_beside_the_document(self):
        cual = previa.ensaya("editar_word", {"archivo": str(self.doc), "cambios": CAMBIOS})["id"]
        hechas = []

        def pdf(origen, carpeta, solo_suyo=False):
            sale = Path(carpeta) / "x.pdf"
            hechas.append(Path(origen).parent)
            sale.write_bytes(b"%PDF" + (b"A" if Path(origen).read_bytes() == self.doc.read_bytes() else b"B"))
            return sale
        paginas = lambda ruta, n=1: ((b"igual" if n != 2 else ruta.read_bytes()), 3)      # noqa: E731
        with mock.patch.object(edita, "_a_pdf", pdf), mock.patch.object(miniatura, "saca", paginas):
            self.assertEqual(previa.mira(cual), {"paginas": [2], "de": 3, "eran": 3, "iguales": False})
            self.assertEqual((previa.imagen(cual, 2), previa.imagen(cual, 2, True)), (b"%PDFB", b"%PDFA"))
            self.assertEqual(len(hechas), 2, "cada uno se convierte una vez")
            self.assertNotIn(self.doc.parent, hechas)
            for i in range(previa.CABEN):
                otra = previa.ensaya("editar_word", {"archivo": str(self.doc), "cambios": CAMBIOS})["id"]
            previa.mira(otra)
            self.assertFalse(list(lugar.PAPEL.glob(cual + "*")), "las que ya no se ensenan se quitan")
            with self.assertRaises(previa.Fallo):
                previa.mira(cual)
        self.assertEqual([p.name for p in self.doc.parent.iterdir()], ["EP-01 Torre.docx"])


class LasDemasTests(Caso):
    def test_every_other_card_names_its_data_and_hides_nothing(self):
        c = next(e for e in self.pide("apuntar_tarea", {"texto": "Pagar a <b>Luis</b>", "dia": "2027-01-04"})[1] if e["t"] == "permiso")["claro"]
        self.assertEqual(c["que"], "apuntar tarea «Pagar a <b>Luis</b>»")
        self.assertEqual(c["puntos"], ["Día: lunes 4 de enero de 2027"])
        for h in herramientas.CATALOGO:
            if h.recela and h.nombre not in ("repartir", "editar_word", "editar_excel"):
                claro = permiso.por_precaucion(h.nombre, h.nombre + " · algo", {"dato_raro": "valor-xyz", "lista": [{"numero": 3, "si": True}], "nada": None})
                self.assertEqual(claro["puntos"], ["Dato raro: valor-xyz", "Lista 1: número 3; si sí"], h.nombre)
        self.assertEqual(permiso.por_precaucion("repartir", "x", {}), {})

    def test_a_long_one_says_there_is_more_and_a_path_is_its_name(self):
        c = permiso.por_precaucion("anotar_proyecto", "anotar", {"texto": "a" * 5000, "archivo": r"C:\Users\x\OneDrive\LIV\Plano.pdf"})
        self.assertTrue(c["puntos"][0].endswith("(sigue en la orden exacta)"))
        self.assertEqual(c["puntos"][1], "Archivo: «Plano.pdf», en la carpeta «LIV»")

    def test_the_names_of_the_colours(self):
        for cifras, nombre in (("FFFFFF", "blanco"), ("102943", "azul marino oscuro"), ("F4B183", "naranjo"), ("FBE5D6", "naranjo claro"), ("C00000", "rojo"), ("BFBFBF", "gris")):
            self.assertEqual(hechura.nombra(cifras), nombre)
        self.assertEqual(hechura.en_palabras("fondo #F4B183 (antes FFFFFF, BFBFBF): tabla 1"), "fondo naranjo #F4B183 (antes blanco #FFFFFF, gris #BFBFBF): tabla 1")
        self.assertEqual(hechura.en_palabras("negrita sí, cursiva no: tabla 1"), "en negrita, sin cursiva: tabla 1")
        self.assertEqual(hechura.en_palabras("«ABCDEF» → «123456»"), "«ABCDEF» → «123456»", "lo que dice el documento no se toca")
