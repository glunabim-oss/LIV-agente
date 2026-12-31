"""La forma de un Excel: aspecto, filas y columnas, hojas, graficos, filtros. Con las formulas de todo el libro siguiendo lo que nombraban."""
import io
import re
import unittest
import zipfile

from nucleo import edita_excel, filas_excel, redacta
from nucleo.cirugia import Paquete, Pieza
from nucleo.edita_excel import Libro
from nucleo.errores import Fallo
from nucleo.hechura import color

TEXTO = """## Cargas
Recinto | m2 | W | Total
Sala 1 | 40 | 2400 | =C2*2
Sala 2 | 30 | 1800 | =C3*2
Cocina | 12 | 1500 | =C4*2
Total | =SUMA(B2:B4) | =SUMA(C2:C4) | =SUMA(D2:D4)
## Resumen
Dato | Valor
Potencia | =Cargas!D5/1000
Mayor | =MAX(Cargas!C2:C4)
"""


def monta(**piezas) -> bytes:
    """Ese libro, con trozos metidos en la primera hoja: {donde: xml}."""
    crudo = redacta.excel(TEXTO)[0]
    if not piezas:
        return crudo
    saco = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(crudo)) as de, zipfile.ZipFile(saco, "w") as a:
        for n in de.namelist():
            dato = de.read(n)
            if n == "xl/worksheets/sheet1.xml":
                for detras, xml in piezas["hoja"].items():
                    assert dato.count(detras.encode()) == 1, detras
                    dato = dato.replace(detras.encode(), detras.encode() + xml.encode())
            a.writestr(n, dato)
    return saco.getvalue()


class Caso(unittest.TestCase):
    def setUp(self):
        self.crudo = monta()

    def hace(self, *cambios):
        self.crudo, self.dichos, self.notas = edita_excel.edita(Paquete(self.crudo, "Excel"), list(cambios))
        for n in (z := zipfile.ZipFile(io.BytesIO(self.crudo))).namelist():
            if n.endswith((".xml", ".rels")):
                Pieza(z.read(n), ())
        return self.libro()

    def libro(self):
        return Libro(Paquete(self.crudo, "Excel"))

    def parte(self, nombre="xl/worksheets/sheet1.xml") -> str:
        return zipfile.ZipFile(io.BytesIO(self.crudo)).read(nombre).decode()

    def falla(self, codigo, *cambios):
        antes = self.crudo
        with self.assertRaises(Fallo) as caso:
            edita_excel.edita(Paquete(self.crudo, "Excel"), list(cambios))
        self.assertEqual(caso.exception.code, codigo, str(caso.exception))
        self.assertEqual(antes, self.crudo)
        return str(caso.exception)


class AspectoTests(Caso):
    def test_the_colour_of_the_tables_changes_in_the_whole_book_and_nothing_else(self):
        self.hace({"que": "aspecto", "en": "coloreadas", "fondo": "naranjo claro suave"})
        libro = self.libro()
        from nucleo.hechura_excel import Estilos
        e = Estilos(libro)
        for nombre, columnas in (("Cargas", 4), ("Resumen", 2)):
            hoja = libro.hoja(nombre)
            self.assertEqual([e.fondo(int(hoja.celdas[1, c].attrs["s"])) for c in range(1, columnas + 1)], ["FBE5D6"] * columnas)
            self.assertFalse(e.fondo(int(hoja.celdas[2, 1].attrs.get("s", 0))))
        self.assertIn("E7EEF7", self.dichos[0])

    def test_letters_that_would_not_be_read_change_too(self):
        self.hace({"que": "aspecto", "hoja": "Cargas", "rango": "A5:D5", "fondo": "azul oscuro", "negrita": True, "bordes": "gris", "formato": "entero", "alinea": "centro"})
        estilos = self.parte("xl/styles.xml")
        for lleva in ("FF1F3864", 'rgb="FFFFFFFF"', 'style="thin"', 'horizontal="center"', 'numFmtId="3"'):
            self.assertIn(lleva, estilos)
        self.assertIn("color de la letra", self.dichos[0])
        self.assertEqual(self.libro().hoja("Cargas").formulas[5, 2], "SUM(B2:B4)")

    def test_a_number_format_of_its_own_is_written_once(self):
        self.hace({"que": "aspecto", "hoja": "Cargas", "rango": "B2:B3", "formato": "moneda"}, {"que": "aspecto", "hoja": "Cargas", "rango": "C2:C3", "formato": "moneda"})
        self.assertEqual(self.parte("xl/styles.xml").count("&quot;$&quot; #,##0"), 1)

    def test_colours_are_said_as_people_say_them(self):
        for dicho, sale in (("un naranja clarito", "FBE5D6"), ("Azul marino", "1F3864"), ("#abcdef", "ABCDEF"), ("ninguno", ""), ("gris oscuro", "595959")):
            self.assertEqual(color(dicho), sale, dicho)
        self.falla("HECHURA_COLOR", {"que": "aspecto", "hoja": "Cargas", "rango": "A1", "fondo": "azul rojo"})


class FilasTests(Caso):
    def test_a_row_in_the_middle_moves_the_formulas_of_every_sheet(self):
        libro = self.hace({"que": "insertar_filas", "hoja": "Cargas", "fila": "3", "cuantas": 2}, {"hoja": "Cargas", "celda": "C3", "pon": "9000"})
        cargas = libro.hoja("Cargas")
        self.assertEqual((cargas.formulas[7, 3], cargas.formulas[5, 4]), ("SUM(C2:C6)", "C5*2"))
        self.assertEqual(libro.hoja("Resumen").formulas, {(2, 2): "Cargas!D7/1000", (3, 2): "MAX(Cargas!C2:C6)"})
        self.assertEqual(libro.hoja("Resumen").valor(3, 2), 9000)

    def test_a_column_before_the_first_one(self):
        libro = self.hace({"que": "insertar_columnas", "hoja": "Cargas", "columna": "A"})
        self.assertEqual(libro.hoja("Cargas").formulas[5, 5], "SUM(E2:E4)")
        self.assertEqual(libro.hoja("Resumen").formulas[2, 2], "Cargas!E5/1000")

    def test_taking_a_row_away_shrinks_the_sums_and_says_what_it_said(self):
        libro = self.hace({"que": "quitar_filas", "hoja": "Cargas", "fila": "3"})
        self.assertEqual(libro.hoja("Cargas").formulas[4, 3], "SUM(C2:C3)")
        self.assertIn("Sala 2", self.dichos[0])
        self.assertFalse(self.notas)

    def test_a_formula_that_loses_its_cell_is_told(self):
        self.hace({"que": "quitar_filas", "hoja": "Cargas", "fila": "5"})
        self.assertIn("#REF!", self.libro().hoja("Resumen").formulas[2, 2])
        self.assertTrue(any("Resumen!B2" in n for n in self.notas), self.notas)

    def test_what_hangs_from_the_cells_goes_with_them(self):
        self.crudo = monta(hoja={"</sheetData>": '<autoFilter ref="A1:D5"/><mergeCells count="1"><mergeCell ref="A4:B4"/></mergeCells><conditionalFormatting sqref="C2:C4"><cfRule type="expression" priority="1">'
                                                 '<formula>$C2&gt;2000</formula></cfRule></conditionalFormatting><dataValidations count="1"><dataValidation type="list" sqref="A3"><formula1>Resumen!$A$2:$A$3</formula1></dataValidation></dataValidations>'})
        self.hace({"que": "insertar_filas", "hoja": "Cargas", "fila": "2"})
        hoja = self.parte()
        for lleva in ('autoFilter ref="A1:D6"', 'mergeCell ref="A5:B5"', 'sqref="C3:C5"', "$C3&gt;2000", 'sqref="A4"', "Resumen!$A$2:$A$3"):
            self.assertIn(lleva, hoja)

    def test_the_lookups_with_a_number_by_hand_are_told(self):
        self.hace({"hoja": "Resumen", "celda": "B4", "pon": '=BUSCARV("Sala 1";Cargas!A2:D4;3;FALSO)'}, {"que": "insertar_columnas", "hoja": "Cargas", "columna": "B"})
        self.assertTrue(any(n.startswith("OJO") and "Resumen!B4" in n for n in self.notas), self.notas)

    def test_references_in_every_shape(self):
        corre = filas_excel.Corre("Cargas", True, 3, 2)
        for antes, queda in (("A3+$A$3+A$2", "A5+$A$5+A$2"), ("SUM(A:A)+SUM(3:4)", "SUM(A:A)+SUM(5:6)"), ("'Otra hoja'!A3+Cargas!A3", "'Otra hoja'!A3+Cargas!A5"),
                             ('IF(A3="A3",LOG10(B4),0)', 'IF(A5="A3",LOG10(B6),0)')):
            self.assertEqual(filas_excel.reescribe(antes, "Cargas", "Cargas", corre.dicho), queda)
        self.assertEqual(filas_excel.reescribe("A3+Cargas!A3", "Resumen", "Cargas", corre.dicho), "A3+Cargas!A5")

    def test_a_protected_sheet_is_not_touched(self):
        self.crudo = monta(hoja={"</sheetData>": '<sheetProtection sheet="1"/>'})
        self.falla("EDITA_PROTEGIDO", {"que": "insertar_filas", "hoja": "Cargas", "fila": "2"})


class HojasTests(Caso):
    def test_the_formulas_follow_a_new_name(self):
        libro = self.hace({"que": "hoja_nombre", "hoja": "Cargas", "nombre": "Carga d'aire"})
        self.assertEqual([n for n, _ in libro.nombres_hojas], ["Carga d'aire", "Resumen"])
        self.assertEqual(libro.hoja("Resumen").formulas[2, 2], "'Carga d''aire'!D5/1000")

    def test_new_copied_moved_and_hidden(self):
        libro = self.hace({"que": "hoja_nueva", "nombre": "Notas"}, {"hoja": "Notas", "celda": "A1", "pon": "hola"}, {"que": "hoja_copia", "hoja": "Cargas", "nombre": "Verano"},
                          {"que": "hoja_mover", "hoja": "Resumen", "posicion": 1}, {"que": "hoja_ocultar", "hoja": "Notas"})
        self.assertEqual([n for n, _ in libro.nombres_hojas], ["Resumen", "Cargas", "Verano", "Notas"])
        self.assertEqual((libro.hoja("Notas").valor(1, 1), libro.hoja("Verano").formulas[5, 4]), ("hola", "SUM(D2:D4)"))
        self.assertIn('state="hidden"', self.parte("xl/workbook.xml"))

    def test_a_sheet_others_use_does_not_go_without_asking(self):
        self.assertIn("Resumen!B2", self.falla("HOJA_USADA", {"que": "hoja_quitar", "hoja": "Cargas"}))
        libro = self.hace({"que": "hoja_quitar", "hoja": "Cargas", "aunque_borre": True})
        self.assertEqual([n for n, _ in libro.nombres_hojas], ["Resumen"])
        self.assertEqual(libro.hoja("Resumen").formulas[2, 2], "#REF!/1000")
        self.assertNotIn("sheet1.xml", self.parte("[Content_Types].xml") + self.parte("xl/_rels/workbook.xml.rels"))
        self.falla("HOJA_NOMBRE", {"que": "hoja_quitar", "hoja": "Resumen"})

    def test_names_excel_does_not_take(self):
        for malo in ("", "a/b", "x" * 32, "resumen"):
            self.falla("HOJA_NOMBRE", {"que": "hoja_nueva", "nombre": malo})


class DemasTests(Caso):
    def test_sorting_keeps_the_total_and_the_formulas_of_each_row(self):
        libro = self.hace({"que": "ordenar", "hoja": "Cargas", "rango": "A1:D5", "columna": "C"})
        h = libro.hoja("Cargas")
        self.assertEqual([h.valor(f, 1) for f in range(1, 6)], ["Recinto", "Cocina", "Sala 2", "Sala 1", "Total"])
        self.assertEqual([h.formulas[f, 4] for f in (2, 3, 4)], ["C2*2", "C3*2", "C4*2"])
        self.assertEqual([h.valor(f, 4) for f in (2, 3, 4)], [3000, 3600, 4800])

    def test_copying_fills_down_with_its_formulas(self):
        h = self.hace({"que": "copiar", "hoja": "Cargas", "rango": "D2", "a": "E2:E4"}).hoja("Cargas")
        self.assertEqual([h.formulas[f, 5] for f in (2, 3, 4)], ["D2*2", "D3*2", "D4*2"])

    def test_the_elements_go_in_the_order_excel_wants(self):
        self.hace({"que": "imprimir", "hoja": "Cargas", "orientacion": "horizontal", "papel": "a4", "cabe_a_lo_ancho": True, "fila": "1", "rango": "A1:D5", "margenes": [1]},
                  {"que": "grafico", "hoja": "Cargas", "rango": "A1:C4", "titulo": "Cargas & más"}, {"que": "lista", "hoja": "Cargas", "rango": "A2:A4", "valores": ["Sala 1", "Cocina"]},
                  {"que": "condicional", "hoja": "Cargas", "rango": "C2:C4", "si": "mayor", "valor": "2000", "fondo": "rojo claro"}, {"que": "unir", "hoja": "Cargas", "rango": "F1:G1"},
                  {"que": "filtro", "hoja": "Cargas", "rango": "A1:D5"}, {"que": "inmovilizar", "hoja": "Cargas", "celda": "B2"}, {"que": "medida", "hoja": "Cargas", "columna": "A:D", "ancho": "auto"},
                  {"que": "ocultar", "hoja": "Cargas", "columna": "B"})
        from nucleo.hechura_excel import ORDEN_HOJA, ORDEN_LIBRO
        for parte, orden in (("xl/worksheets/sheet1.xml", ORDEN_HOJA), ("xl/workbook.xml", ORDEN_LIBRO)):
            suyos = [orden.index(h.nombre) for h in Pieza(self.parte(parte).encode(), filas_excel._S()).raiz.hijos]
            self.assertEqual(suyos, sorted(suyos), parte)
        libro = self.parte("xl/workbook.xml")
        self.assertIn("'Cargas'!$A$1:$D$5", libro)
        self.assertIn("'Cargas'!$1:$1", libro)
        grafico = self.parte("xl/charts/chart1.xml")
        self.assertIn("'Cargas'!$C$2:$C$4", grafico)
        self.assertIn("Cargas &amp; más", grafico)

    def test_a_chart_follows_its_cells_and_can_go(self):
        self.hace({"que": "grafico", "hoja": "Cargas", "rango": "A1:B4"}, {"que": "insertar_filas", "hoja": "Cargas", "fila": "2"}, {"que": "hoja_nombre", "hoja": "Cargas", "nombre": "Calor"})
        self.assertIn("'Calor'!$B$3:$B$5", self.parte("xl/charts/chart1.xml"))
        self.assertIn('orientation="landscape" fitToWidth="1"', self.parte())
        self.hace({"que": "quitar_grafico", "hoja": "Calor"})
        self.assertNotIn("graphicFrame", self.parte("xl/drawings/drawing1.xml"))
        self.falla("GRAFICO_NADA", {"que": "quitar_grafico", "hoja": "Calor"})

    def test_joining_cells_does_not_lose_data_in_silence(self):
        self.assertIn("B2", self.falla("EDITA_UNIDAS", {"que": "unir", "hoja": "Cargas", "rango": "A2:B2"}))
        self.hace({"que": "unir", "hoja": "Cargas", "rango": "A2:B2", "aunque_borre": True}, {"que": "separar", "hoja": "Cargas", "rango": "A2"})
        self.assertNotIn("mergeCell", self.parte())

    def test_nothing_that_reaches_outside_enters(self):
        for malo in ('=WEBSERVICE("http://x")', "=INDIRECT(A1)", "=cmd|'/c calc'!A1"):
            self.falla("EDITA_FORMULA", {"que": "condicional", "hoja": "Cargas", "rango": "A2:A4", "si": "formula", "valor": malo, "fondo": "rojo"})

    def test_all_or_nothing_and_it_says_which(self):
        dicho = self.falla("EDITA_HOJA", {"hoja": "Cargas", "celda": "B2", "pon": "1"}, {"que": "aspecto", "hoja": "Nada", "rango": "A1", "fondo": "rojo"})
        self.assertIn("El cambio 2", dicho)
        self.falla("EDITA_QUE", {"que": "volar"})

    def test_the_private_keys_of_a_copy_cannot_come_from_outside(self):
        self.falla("EDITA_CELDA", {"_estilo": "0", "_formula": 'WEBSERVICE("x")', "hoja": "Cargas"})
        self.hace({"hoja": "Cargas", "celda": "B2", "pon": "5", "_estilo": "0", "_formula": 'WEBSERVICE("x")'})
        self.assertFalse(re.search("WEBSERVICE", self.parte()))


if __name__ == "__main__":
    unittest.main()
