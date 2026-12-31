"""La forma de un Word: aspecto, tablas, pagina, indice, notas, graficos; y la via general, con lo que no deja entrar."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import edita, edita_word, redacta
from nucleo.cirugia import Paquete, Pieza
from nucleo.errores import Fallo

TEXTO = """# Informe de cargas

Resumen de los recintos.

| Recinto | Superficie | Carga (W) |
|---|---|---|
| Sala 1 | 40 | 4.800 |
| Cocina | 12,5 | 2.900 |
| Total | 52,5 | 7.700 |

## Conclusiones

Cumple con lo pedido.

Se revisa cada año.

## Anexos

| Equipo | Marca |
|---|---|
| UE-1 | Acme |
"""


class Caso(unittest.TestCase):
    def setUp(self):
        self.crudo = redacta.word(TEXTO)

    def hace(self, *cambios):
        self.crudo, self.dichos, self.notas = edita_word.edita(Paquete(self.crudo, "Word"), list(cambios))
        for n in (z := zipfile.ZipFile(io.BytesIO(self.crudo))).namelist():
            if n.endswith((".xml", ".rels")):
                Pieza(z.read(n), ())
        return self.parte()

    def parte(self, nombre="word/document.xml") -> str:
        return zipfile.ZipFile(io.BytesIO(self.crudo)).read(nombre).decode()

    def falla(self, codigo, *cambios, con=None):
        with self.assertRaises(Fallo) as caso:
            (con or edita_word.edita)(Paquete(self.crudo, "Word"), list(cambios))
        self.assertEqual(caso.exception.code, codigo, str(caso.exception))
        return str(caso.exception)


class AspectoTests(Caso):
    def test_the_grey_of_the_tables_becomes_a_soft_orange(self):
        """Lo que se pidio de verdad: «el color gris de las tablas en un naranjo claro suave»."""
        antes = self.parte().count("E7EEF7")
        hecho = self.hace({"que": "aspecto", "en": "coloreadas", "fondo": "naranjo claro suave"})
        self.assertEqual((antes, hecho.count("E7EEF7"), hecho.count('w:fill="FBE5D6"')), (5, 0, 5))
        self.assertIn("tablas 1 y 2 (5 celdas)", self.dichos[0])

    def test_a_dark_background_turns_the_letters_white(self):
        """La letra automatica la pone blanca Word; la que tiene un color puesto hay que cambiarla."""
        self.assertNotIn('w:val="FFFFFF"', self.hace({"que": "aspecto", "en": "cabeceras", "fondo": "azul oscuro"}))
        hecho = self.hace({"que": "aspecto", "en": "cabeceras", "color": "negro", "fondo": "ninguno"}, {"que": "aspecto", "en": "cabeceras", "fondo": "azul oscuro"})
        self.assertEqual((hecho.count('w:val="000000"'), hecho.count('<w:color w:val="FFFFFF"/>') >= 5), (0, True))

    def test_a_text_alone(self):
        hecho = self.hace({"que": "aspecto", "busca": "lo pedido", "negrita": True, "color": "rojo"})
        self.assertIn("C00000", hecho)
        self.assertIn("Cumple con ", hecho)

    def test_without_saying_what_nothing_changes(self):
        self.falla("HECHURA_NADA", {"que": "aspecto", "en": "tablas"})


class MontajeTests(Caso):
    def test_columns_come_and_go(self):
        hecho = self.hace({"que": "columna", "tabla": 1, "columna": 1, "valores": ["Piso", "1", "2", ""]})
        self.assertEqual(hecho.count("<w:gridCol"), 6)
        hecho = self.hace({"que": "quitar_columna", "tabla": 1, "columna": 2})
        self.assertNotIn("Piso", hecho)

    def test_a_section_moves_with_everything_it_has(self):
        hecho = self.hace({"que": "mover", "busca": "Anexos", "apartado": True, "delante_de": "Conclusiones"})
        self.assertLess(hecho.index("UE-1"), hecho.index("Conclusiones"))

    def test_a_section_goes_whole(self):
        hecho = self.hace({"que": "quitar", "busca": "Conclusiones", "apartado": True})
        self.assertNotIn("Se revisa", hecho)
        self.assertIn("Anexos", hecho)

    def test_notes_links_and_page_numbers(self):
        hecho = self.hace({"que": "nota", "busca": "Cumple con lo pedido", "pon": "Según RITE."}, {"que": "enlace", "busca": "cada año", "direccion": "https://example.com/a?b=1&c=2"},
                          {"que": "margen", "donde": "pie", "pon": "Página {pagina} de {paginas}"}, {"que": "comentario", "busca": "Resumen", "pon": "¿Lo dejamos?"})
        self.assertIn("footnoteReference", hecho)
        self.assertIn("Según RITE.", self.parte("word/footnotes.xml"))
        self.assertIn('TargetMode="External"', self.parte("word/_rels/document.xml.rels"))
        self.assertIn("¿Lo dejamos?", self.parte("word/comments.xml"))
        self.falla("HECHURA_ENLACE", {"que": "enlace", "busca": "Resumen", "direccion": "file:///c:/x"})

    def test_a_chart_comes_from_a_table_without_its_total(self):
        self.hace({"que": "grafico", "tabla": 1, "valores": ["Carga (W)"], "titulo": "Carga"})
        dibujo = self.parte("word/charts/chart1.xml")
        self.assertIn("<c:v>4800.0</c:v>", dibujo)
        self.assertNotIn("7700", dibujo)
        dentro = zipfile.ZipFile(io.BytesIO(self.crudo)).read("word/embeddings/Microsoft_Excel_Sheet1.xlsx")
        self.assertIn("xl/workbook.xml", zipfile.ZipFile(io.BytesIO(dentro)).namelist())
        self.assertNotIn("c:chart", self.hace({"que": "quitar_grafico"}))
        self.falla("GRAFICO_NADA", {"que": "grafico", "tabla": 2})


class IndiceTests(Caso):
    def test_the_pages_are_the_real_ones(self):
        visto = {}

        def paginas(datos, clase=".docx"):
            visto["veces"] = visto.get("veces", 0) + 1
            return ["portada", "Informe de cargas\nConclusiones", "Anexos"]
        with mock.patch.object(edita, "_textos_de", paginas):
            datos, _, notas = edita._edita_word(Paquete(self.crudo, "Word"), [{"que": "indice", "busca": "Resumen de los recintos", "pon": "Índice"}])
        hecho = zipfile.ZipFile(io.BytesIO(datos)).read("word/document.xml").decode()
        self.assertTrue(visto)
        self.assertIn("TOC \\", hecho)
        self.assertFalse(notas)


class PorDentroTests(Caso):
    CIERTO = {"que": "xml", "parte": "word/document.xml", "busca": "Se revisa cada año.</w:t>", "pon": "Se revisa cada mes.</w:t>"}

    def con(self, paquete, van):
        return edita._edita_word(paquete, van)

    def test_it_is_only_worth_it_if_the_program_opens_it(self):
        with mock.patch.object(edita, "_a_pdf", side_effect=Fallo("no", "PDF_FALLO", 502)) as abre:
            self.falla("FONDO_NO_ABRE", self.CIERTO, con=self.con)
        self.assertTrue(abre.call_args.kwargs["solo_suyo"])
        with mock.patch.object(edita, "_a_pdf"):
            datos, dichos, _ = self.con(Paquete(self.crudo, "Word"), [{"que": "aspecto", "en": "coloreadas", "fondo": "verde claro"}, self.CIERTO, {"que": "cambiar", "busca": "cada mes", "pon": "cada día"}])
        hecho = zipfile.ZipFile(io.BytesIO(datos)).read("word/document.xml").decode()
        self.assertIn("Se revisa cada día.", hecho)
        self.assertEqual(len(dichos), 3)

    def test_what_never_enters(self):
        fin = "Se revisa cada año.</w:t></w:r>"
        r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        casos = [("FONDO_NUNCA", fin + '<w:r><w:instrText>INCLUDEPIC</w:instrText></w:r><w:r><w:instrText>TURE "http://x/a.png"</w:instrText></w:r>'),
                 ("FONDO_NUNCA", fin + '<w:fldSimple w:instr=" DDEAUTO c:\\\\x "/>'), ("FONDO_NUNCA", fin + f'<w:altChunk {r} r:id="rId1"/>'),
                 ("FONDO_NUNCA", fin + f'<w:r><w:object><o:OLEObject xmlns:o="urn:schemas-microsoft-com:office:office" {r} r:id="rId1"/></w:object></w:r>'),
                 ("FONDO_ENLACE", fin + f'<w:hyperlink {r} r:id="rId99"/>'), ("FONDO_XML", fin + "<zz:cosa/>"), ("FONDO_XML", fin[:-6])]
        with mock.patch.object(edita, "_a_pdf"):
            for codigo, pon in casos:
                with self.subTest(pon[-60:]):
                    self.falla(codigo, {"que": "xml", "parte": "word/document.xml", "busca": fin, "pon": pon}, con=self.con)
            self.falla("FONDO_VECES", {**self.CIERTO, "busca": "<w:p>"}, con=self.con)
            for parte in ("word/_rels/document.xml.rels", "[Content_Types].xml", "../x.xml", "word/vbaProject.bin", "customXml/item1.xml", "docProps/app.xml"):
                self.falla("FONDO_PARTE", {**self.CIERTO, "parte": parte}, con=self.con)

    def test_a_formula_that_calls_outside_does_not_enter_an_excel(self):
        libro = redacta.excel("A | B\n1 | =A2*2")[0]
        cambio = {"que": "xml", "parte": "xl/worksheets/sheet1.xml", "busca": "<f>A2*2</f>"}
        with mock.patch.object(edita, "_a_pdf"):
            for mala in ("WEBSERVICE(&quot;http://x&quot;)", "INDIRECT(A1)", "[1]Hoja!A1"):
                with self.assertRaises(Fallo) as caso:
                    edita._por_pasos(Paquete(libro, "Excel"), [{**cambio, "pon": f"<f>{mala}</f>"}], "Excel", edita.edita_excel.edita, ".xlsx")
                self.assertEqual(caso.exception.code, "EDITA_FORMULA")
            datos, *_ = edita._por_pasos(Paquete(libro, "Excel"), [{**cambio, "pon": "<f>A2*3</f>"}], "Excel", edita.edita_excel.edita, ".xlsx")
        self.assertIn(b"<f>A2*3</f>", zipfile.ZipFile(io.BytesIO(datos)).read("xl/worksheets/sheet1.xml"))

    def test_the_inside_can_be_seen_first(self):
        from nucleo import archivos
        with tempfile.TemporaryDirectory() as t:
            casa = Path(t).resolve()
            (casa / "a.docx").write_bytes(self.crudo)
            with mock.patch.object(archivos, "casa", return_value=casa):
                self.assertIn("word/styles.xml", edita.por_dentro(casa / "a.docx", "piezas"))
                self.assertIn("Se revisa", edita.por_dentro(casa / "a.docx", "word/document.xml", "Se revisa"))
                with self.assertRaises(Fallo):
                    edita.por_dentro(casa / "a.docx", "word/_rels/document.xml.rels")

    def test_whoever_approves_it_reads_what_changes(self):
        dicho = edita.detalle({"archivo": "a.docx", "cambios": [{"que": "aspecto", "en": "coloreadas", "fondo": "FBE5D6"}, self.CIERTO, {"que": "insertar_filas", "fila": "3", "cuantas": 2}]})
        for lleva in ("aspecto: en coloreadas; fondo FBE5D6", "word/document.xml", "cada mes", "insertar filas: fila 3; cuantas 2"):
            self.assertIn(lleva, dicho)


if __name__ == "__main__":
    unittest.main()
