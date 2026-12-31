"""Los documentos que LIV deja en un chat: se ven ahi, y el PDF, Word y la carpeta son un clic de la persona."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import archivos, edita, herramientas, hilo, hoja, lugar, miniatura, papel, pc, redacta
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, png, respuesta
from tests.test_agente import usa
from tests.test_servidor import Caso as ConServidor

PDF = b"%PDF-1.7 de prueba"


def finge(prueba, casa):
    """Word y Windows, fingidos: cuantas veces se convierte, que se dibuja y que se abre."""
    v = mock.Mock(hechos=[], abiertos=[], paginas=3)

    def convierte(real, carpeta):
        v.hechos.append(real.name)
        sale = carpeta / "revision.pdf"
        sale.write_bytes(PDF + str(len(v.hechos)).encode())
        return sale
    for p in (mock.patch.object(archivos, "casa", return_value=casa), mock.patch.object(pc, "carpeta", side_effect=lambda n: casa / "Documents"),
              mock.patch.object(edita, "_a_pdf", side_effect=convierte), mock.patch.object(pc, "_lanza", side_effect=lambda r, n: v.abiertos.append(Path(r).name)),
              mock.patch.object(miniatura, "saca", side_effect=lambda ruta, n=1: (png(), v.paginas))):
        p.start()
        prueba.addCleanup(p.stop)
    return v


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa = Path(d.name).resolve()
        (self.casa / "Documents").mkdir()
        self.v = finge(self, self.casa)
        self.addCleanup(papel._DEJADOS.clear)

    def deja(self, nombre="oferta.docx", datos=None, chat="t_1", turno="a"):
        ruta = self.casa / nombre
        ruta.write_bytes(datos or redacta.word("Hola"))
        with hilo.ejecuta(turno, None, chat):
            papel.dejado(ruta)
        return ruta

    def suya(self, *a, **k):
        self.deja(*a, **k)
        return papel.del_turno("a", "t_1")[0]["id"]

    def falla(self, codigo, dato):
        with self.assertRaises(Fallo) as visto:
            papel.desde_ventana(dato)
        self.assertEqual(visto.exception.code, codigo)
        return str(visto.exception)


class PapelTests(Caso):
    def test_what_a_turn_leaves_is_shown_once_and_never_says_where(self):
        self.deja()
        self.deja()
        self.deja("notas.txt", b"hola")
        self.deja("otro.docx", turno="b")
        d, = papel.del_turno("a", "t_1")
        self.assertEqual((d["nombre"], d["clase"]), ("oferta.docx", "Word"))
        self.assertNotIn(str(self.casa), str(d) + str(papel.mira(d["id"])))
        self.assertEqual(papel.del_turno("a", "t_1"), [])
        papel.dejado(self.casa / "oferta.docx")
        self.assertEqual(papel.del_turno("", ""), [], "fuera de un turno no se enseña nada")

    def test_the_document_and_its_pdf_are_one_card(self):
        self.deja()
        self.deja("oferta.pdf", PDF)
        self.assertEqual([d["nombre"] for d in papel.del_turno("a", "t_1")], ["oferta.docx"])
        self.deja("suelto.pdf", PDF)
        self.assertEqual([d["clase"] for d in papel.del_turno("a", "t_1")], ["PDF"])

    def test_the_view_is_made_once_until_the_document_changes(self):
        cual = self.suya()
        self.assertFalse(papel.lee(cual)["lista"])
        self.assertEqual((papel.mira(cual)["paginas"], papel.lee(cual)["lista"]), (3, True))
        papel.mira(cual)
        self.assertEqual(papel.imagen(cual, 2), png())
        self.assertEqual(self.v.hechos, ["oferta.docx"])
        self.assertEqual(sorted(r.name for r in self.casa.glob("*")), ["Documents", "oferta.docx"], "al lado del documento no deja nada")
        sello = papel.lee(cual)["sello"]
        (self.casa / "oferta.docx").write_bytes(redacta.word("Otra cosa, más larga"))
        self.assertNotEqual(papel.lee(cual)["sello"], sello)
        papel.mira(cual)
        self.assertEqual((len(self.v.hechos), len(list(lugar.PAPEL.glob("*.pdf")))), (2, 1), "la vista vieja se va")

    def test_one_click_makes_the_pdf_beside_it_with_what_was_already_made(self):
        cual = self.suya()
        papel.mira(cual)
        dicho = papel.desde_ventana({"id": cual, "hace": "pdf"})["dice"]
        self.assertIn("«oferta.pdf»", dicho)
        self.assertEqual(((self.casa / "oferta.pdf").read_bytes(), self.v.abiertos, len(self.v.hechos)), (PDF + b"1", ["oferta.pdf"], 1))
        (self.casa / "oferta.pdf").write_bytes(b"%PDF de la persona")
        self.assertIn("«oferta-2.pdf»", papel.desde_ventana({"id": cual, "hace": "pdf"})["dice"], "uno suyo no se pisa")

    def test_word_and_the_folder_open_with_a_click(self):
        cual = self.suya()
        for hace in ("abre", "carpeta"):
            papel.desde_ventana({"id": cual, "hace": hace})
        self.assertEqual(self.v.abiertos, ["oferta.docx", self.casa.name])

    def test_a_pdf_is_shown_as_it_is(self):
        cual = self.suya("plano.pdf", PDF)
        self.assertTrue(papel.mira(cual)["lista"])
        self.assertEqual(self.v.hechos, [])
        self.falla("PAPEL_YA_PDF", {"id": cual, "hace": "pdf"})

    def test_the_next_revision_takes_the_place_of_the_one_before(self):
        una = self.suya("oferta_Rev01.docx")
        otra = self.suya("oferta_Rev02.docx")
        suelta = self.suya("memoria.docx")
        self.assertEqual([papel.lee(x).get("cerrado", False) for x in (una, otra, suelta)], [True, False, False])

    def test_closing_it_moved_or_unknown(self):
        cual = self.suya()
        self.assertEqual(papel.desde_ventana({"id": cual, "hace": "cierra"}), {"id": cual, "cerrado": True})
        self.assertTrue((self.casa / "oferta.docx").is_file())
        self.assertFalse(papel.lee(self.suya()).get("cerrado"), "si lo vuelve a tocar, se vuelve a ver")
        (self.casa / "oferta.docx").unlink()
        self.assertIn("ya no está", self.falla("PAPEL_NADA", {"id": cual, "hace": "mira"}))
        self.falla("PAPEL_CUAL", {"id": "d_000000000000", "hace": "mira"})
        self.falla("PAPEL_CUAL", {"id": "../../x", "hace": "abre"})
        self.falla("PAPEL_HACE", {"id": cual, "hace": "borra"})

    def test_outside_the_persons_folder_it_is_not_opened(self):
        cual = self.suya()
        with mock.patch.object(archivos, "casa", return_value=self.casa / "Documents"), self.assertRaises(Fallo):
            papel.mira(cual)

    def test_with_the_chat_go_its_cards_and_not_the_documents(self):
        cual = self.suya()
        papel.mira(cual)
        papel.borra_chat("t_1")
        self.falla("PAPEL_CUAL", {"id": cual, "hace": "lee"})
        self.assertEqual((list(lugar.PAPEL.glob("*")), (self.casa / "oferta.docx").is_file()), ([], True))

    def test_when_word_does_not_answer_it_says_so_and_nothing_is_kept(self):
        cual = self.suya()
        with mock.patch.object(edita, "_a_pdf", side_effect=Fallo("No está Word.", "PDF_CON_QUE", 409)):
            self.falla("PDF_CON_QUE", {"id": cual, "hace": "mira"})
        self.assertEqual(papel.mira(cual)["paginas"], 3)

    def test_the_chat_keeps_which_one_it_was(self):
        self.assertEqual(hoja.resume([{"t": "papel", "papel": {"id": "d_1", "nombre": "a.docx", "clase": "Word", "ruta": "C:/x"}}]),
                         [{"t": "papel", "papel": {"id": "d_1", "nombre": "a.docx", "clase": "Word"}}])


class EnLaVentanaTests(ConServidor):
    def test_a_document_written_by_her_comes_after_her_answer(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        casa = Path(d.name).resolve()
        (casa / "Documents").mkdir()
        v = finge(self, casa)
        self.abre(respuesta([usa("escribir_archivo", {"nombre": "Oferta.docx", "contenido": "# Oferta\nHola"})], "tool_use"),
                  respuesta([{"type": "text", "text": "Listo."}]))
        eventos = self.turno(dato={"texto": "hazme la oferta en Word"})
        ev, = [e for e in eventos if e["t"] == "papel"]
        self.assertEqual([e["t"] for e in eventos][-2:], ["papel", "fin"])
        self.assertEqual(self.dice("papel", {"id": ev["papel"]["id"], "hace": "mira"})[1]["paginas"], 3)
        self.assertEqual(self.dice("papel", {"id": ev["papel"]["id"], "hace": "pdf"})[0], 200)
        self.assertEqual(v.abiertos, ["Oferta.pdf"])

    def test_the_tools_that_leave_documents_show_them(self):
        fuente = Path(herramientas.__file__).read_text(encoding="utf-8")
        for cual in ("archivos.escribir(", "edita.word(", "edita.excel(", "edita.pdf("):
            linea = next(x for x in fuente.splitlines() if cual in x)
            self.assertIn("_dejado", linea)


if __name__ == "__main__":
    unittest.main()
