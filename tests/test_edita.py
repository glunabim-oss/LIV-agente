"""Cambiar un Word o un Excel que ya existe (nucleo/edita.py, edita_word.py, edita_excel.py y cuentas.py).

Lo que se vigila: que el original no se toca nunca, que fuera de lo pedido no cambia ni un byte, que
lo nuevo copia el aspecto de lo de al lado, que ante lo que no se puede tocar se dice y no se hace
nada, y que los totales que dice LIV son los que daria Excel.
"""
import math
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import archivos, cuentas, documentos, edita, edita_excel, edita_word, herramientas, proyectos
from nucleo.cirugia import Paquete, Pieza
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="%s"' % R
CABEZA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _zip(ruta: Path, piezas: dict) -> Path:
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, dato in piezas.items():
            z.writestr(nombre, dato)
    return ruta


def _rels(*pares) -> str:
    return (CABEZA + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
            "".join(f'<Relationship Id="rId{i}" Type="{R}/{clase}" Target="{destino}"/>' for i, (clase, destino) in enumerate(pares, 1)) +
            "</Relationships>")


ESTILOS = (CABEZA + f"<w:styles {W}>" + "".join(
    f'<w:style w:type="paragraph" w:styleId="{ident}"><w:name w:val="{nombre}"/></w:style>' for ident, nombre in
    (("Normal", "Normal"), ("Ttulo1", "heading 1"), ("Ttulo2", "heading 2"))) + "</w:styles>")
NUMEROS = (CABEZA + f'<w:numbering {W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/></w:lvl></w:abstractNum>'
           '<w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/></w:lvl></w:abstractNum>'
           '<w:num w:numId="7"><w:abstractNumId w:val="0"/></w:num><w:num w:numId="8"><w:abstractNumId w:val="1"/></w:num></w:numbering>')
CUERPO = (
    '<w:p w14:paraId="0A"><w:pPr><w:pStyle w:val="Ttulo1"/></w:pPr><w:r><w:t>1. Objeto</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:jc w:val="both"/><w:rPr><w:b/></w:rPr></w:pPr><w:r><w:rPr><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve">El caudal total es de </w:t></w:r>'
    '<w:r><w:rPr><w:b/><w:sz w:val="22"/></w:rPr><w:t>4.2</w:t></w:r><w:r><w:rPr><w:b/><w:sz w:val="22"/></w:rPr><w:t>00 m³/h</w:t></w:r>'
    '<w:r><w:rPr><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve"> en la «planta 2», según el proyecto.</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="7"/></w:numPr></w:pPr><w:r><w:t>Enfriadora EN-01</w:t></w:r></w:p>'
    '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="7"/></w:numPr></w:pPr><w:bookmarkStart w:id="3" w:name="uta"/><w:r><w:t>Unidad UTA-01</w:t></w:r></w:p>'
    '<w:tbl><w:tblPr><w:tblStyle w:val="Rejilla"/></w:tblPr><w:tblGrid><w:gridCol w:w="3000"/><w:gridCol w:w="3000"/></w:tblGrid>'
    '<w:tr><w:trPr><w:tblHeader/></w:trPr><w:tc><w:tcPr><w:tcW w:w="3000"/></w:tcPr><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Equipo</w:t></w:r></w:p></w:tc>'
    '<w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Precio</w:t></w:r></w:p></w:tc></w:tr>'
    '<w:tr w14:paraId="0B"><w:tc><w:tcPr><w:tcW w:w="3000"/></w:tcPr><w:p><w:r><w:rPr><w:i/></w:rPr><w:t>UTA-01</w:t></w:r></w:p></w:tc>'
    '<w:tc><w:p><w:pPr><w:jc w:val="right"/></w:pPr><w:r><w:t>12.000</w:t></w:r></w:p></w:tc></w:tr>'
    '<w:tr><w:tc><w:p><w:r><w:t>TOTAL</w:t></w:r></w:p></w:tc><w:tc><w:p/></w:tc></w:tr></w:tbl>'
    '<w:p><w:bookmarkEnd w:id="3"/><w:r><w:t>La instalación cumple la normativa vigente del país.</w:t></w:r></w:p>'
    '<w:p><w:r><w:t>Lleva una imagen</w:t></w:r><w:r><w:drawing/></w:r></w:p>'
    '<w:sdt><w:sdtPr><w:lock w:val="sdtContentLocked"/></w:sdtPr><w:sdtContent><w:p><w:r><w:t>Texto bloqueado de la plantilla</w:t></w:r></w:p></w:sdtContent></w:sdt>'
    '<w:p><w:del><w:r><w:delText>borrado antes</w:delText></w:r></w:del><w:r><w:t>Queda pendiente.</w:t></w:r></w:p>')


def word(ruta: Path, cuerpo: str = CUERPO, ajustes: str = "", mas: dict | None = None) -> Path:
    enlaces = [("styles", "styles.xml"), ("numbering", "numbering.xml"), ("settings", "settings.xml"), ("header", "header1.xml")]
    return _zip(ruta, {
        "[Content_Types].xml": CABEZA + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>',
        "_rels/.rels": _rels(("officeDocument", "word/document.xml")),
        "word/document.xml": CABEZA + f'<w:document {W} xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" xmlns:raro="urn:raro"><w:body>{cuerpo}'
                                      '<w:sectPr><w:headerReference r:id="rId4" xmlns:r="' + R + '"/></w:sectPr></w:body></w:document>',
        "word/_rels/document.xml.rels": _rels(*enlaces), "word/styles.xml": ESTILOS, "word/numbering.xml": NUMEROS,
        "word/settings.xml": CABEZA + f"<w:settings {W}>{ajustes}</w:settings>",
        "word/header1.xml": CABEZA + f"<w:hdr {W}><w:p><w:r><w:t>Memoria · Rev01</w:t></w:r></w:p></w:hdr>",
        "word/media/logo.bin": bytes(range(256)), **(mas or {})})


# ───── Un Excel con todo lo que complica: compartidas, combinadas, protegida, tabla, lista, fechas ─────

ESTILOS_X = (CABEZA + f'<styleSheet {S}><numFmts count="1"><numFmt numFmtId="170" formatCode="dd/mm/yyyy"/></numFmts><cellXfs count="4"><xf numFmtId="0"/>'
             '<xf numFmtId="9" applyNumberFormat="1"/><xf numFmtId="170" applyNumberFormat="1"/>'
             '<xf numFmtId="0" applyProtection="1"><protection locked="0"/></xf></cellXfs></styleSheet>')
CARGAS = (
    '<dimension ref="A1:E8"/><cols><col min="3" max="3" width="12" style="1"/></cols><sheetData>'
    '<row r="1" spans="1:5"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="D1" t="inlineStr"><is><t>W</t></is></c></row>'
    '<row r="2" spans="1:5"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>40</v></c><c r="C2" s="1"><v>0.1</v></c><c r="D2"><f t="shared" ref="D2:D4" si="0">B2*100</f><v>4000</v></c><c r="E2" s="2"><v>46357</v></c></row>'
    '<row r="3" spans="1:5"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>30</v></c><c r="D3"><f t="shared" si="0"/><v>3000</v></c></row>'
    '<row r="4" spans="1:5"><c r="B4"><v>20</v></c><c r="D4"><f t="shared" si="0"/><v>2000</v></c></row>'
    '<row r="6"><c r="A6" t="s"><v>4</v></c><c r="D6"><f>SUM(D2:D4)</f><v>9000</v></c></row>'
    '<row r="7"/><row r="8"><c r="D8" t="str"><f>IF(D6&gt;9500,"grande","normal")</f><v>normal</v></c><c r="E8"><f>OFFSET(D6,0,0)</f><v>9000</v></c></row>'
    '</sheetData><mergeCells count="1"><mergeCell ref="A10:C10"/></mergeCells>'
    '<dataValidations count="1"><dataValidation type="list" sqref="A3:A4"><formula1>"Sala,Oficina"</formula1></dataValidation></dataValidations>')


def excel(ruta: Path, mas: dict | None = None, cargas: str = CARGAS) -> Path:
    hoja = lambda dentro: CABEZA + f"<worksheet {S}>{dentro}</worksheet>"
    textos = ("Local", "m2", "Sala 1", "Oficina", "Total")
    return _zip(ruta, {
        "[Content_Types].xml": CABEZA + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/>'
                                        '<Override PartName="/xl/calcChain.xml" ContentType="application/x-calc"/></Types>',
        "_rels/.rels": _rels(("officeDocument", "xl/workbook.xml")),
        "xl/workbook.xml": CABEZA + f'<workbook {S}><sheets><sheet name="Cargas" sheetId="1" r:id="rId1"/><sheet name="Resumen 1" sheetId="2" r:id="rId2"/>'
                                    '<sheet name="Precios" sheetId="3" r:id="rId3"/></sheets><definedNames><definedName name="Tarifa">\'Resumen 1\'!$B$1</definedName></definedNames><calcPr calcId="1"/></workbook>',
        "xl/_rels/workbook.xml.rels": _rels(("worksheet", "worksheets/sheet1.xml"), ("worksheet", "worksheets/sheet2.xml"), ("worksheet", "worksheets/sheet3.xml"),
                                            ("styles", "styles.xml"), ("sharedStrings", "sharedStrings.xml"), ("calcChain", "calcChain.xml")),
        "xl/worksheets/sheet1.xml": hoja(cargas),
        "xl/worksheets/sheet2.xml": hoja('<sheetData><row r="1"><c r="A1"><f>Cargas!D6/1000</f><v>9</v></c><c r="B1" s="3"><v>350</v></c><c r="C1"><f>A1*Tarifa</f><v>3150</v></c></row></sheetData>'
                                         '<sheetProtection sheet="1"/>'),
        "xl/worksheets/sheet3.xml": hoja('<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Equipo</t></is></c></row></sheetData><tableParts count="1"><tablePart r:id="rId1"/></tableParts>'),
        "xl/worksheets/_rels/sheet3.xml.rels": _rels(("table", "../tables/table1.xml")),
        "xl/tables/table1.xml": CABEZA + f'<table {S} id="1" name="T" ref="A1:A3"><tableColumns count="1"><tableColumn id="1" name="Equipo"/></tableColumns></table>',
        "xl/styles.xml": ESTILOS_X, "xl/calcChain.xml": CABEZA + f"<calcChain {S}/>",
        "xl/sharedStrings.xml": CABEZA + f"<sst {S}>" + "".join(f"<si><t>{t}</t></si>" for t in textos) + "</sst>", **(mas or {})})


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        carpeta = tempfile.TemporaryDirectory(prefix="liv-edita-")
        self.addCleanup(carpeta.cleanup)
        self.casa = Path(carpeta.name).resolve()
        parche = mock.patch.object(archivos, "casa", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)

    def falla(self, codigo, que, *a, **k):
        with self.assertRaises(Fallo) as visto:
            que(*a, **k)
        self.assertEqual(visto.exception.code, codigo, str(visto.exception))
        return str(visto.exception)


class WordTests(Caso):
    def setUp(self):
        super().setUp()
        self.doc = word(self.casa / "Memoria_Rev01.docx")

    def cambia(self, *cambios, doc=None):
        datos, hechos, self.notas = edita_word.edita(Paquete(doc or self.doc, "Word"), list(cambios))
        sale = self.casa / "sale.docx"
        sale.write_bytes(datos)
        self.xml = zipfile.ZipFile(sale).read("word/document.xml").decode()
        self.hechos = hechos
        return documentos.lee(sale)

    def test_a_text_split_in_pieces_is_changed_and_keeps_its_letters(self):
        texto = self.cambia({"que": "cambiar", "busca": 'es de 4.200 m³/h en la "planta 2"', "pon": 'es de 4.650 m³/h en la "planta 2"'})
        self.assertIn("El caudal total es de 4.650 m³/h en la «planta 2», según el proyecto.", texto)
        # Solo cambian las cifras: la negrita de alrededor y las comillas del documento siguen.
        self.assertIn('<w:r><w:rPr><w:b/><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve">4.650</w:t></w:r>', self.xml)
        self.assertEqual(self.hechos, ['«es de 4.200 m³/h en la "planta 2"» → «es de 4.650 m³/h en la "planta 2"»'])

    def test_outside_what_was_asked_not_a_byte_changes(self):
        self.cambia({"que": "cambiar", "busca": "normativa vigente", "pon": "norma"})
        antes = zipfile.ZipFile(self.doc).read("word/document.xml").decode()
        self.assertEqual(self.xml, antes.replace("<w:t>La instalación cumple la normativa vigente del país.</w:t>",
                                                 '<w:t xml:space="preserve">La instalación cumple la norma del país.</w:t>'))
        a, b = zipfile.ZipFile(self.doc), zipfile.ZipFile(self.casa / "sale.docx")
        self.assertEqual(a.namelist(), b.namelist())
        for nombre in a.namelist():
            if nombre != "word/document.xml":
                self.assertEqual(a.read(nombre), b.read(nombre), nombre)

    def test_a_text_that_appears_more_than_once_is_asked_about(self):
        dicho = self.falla("EDITA_VARIOS", self.cambia, {"que": "cambiar", "busca": "UTA-01", "pon": "UTA-02"})
        self.assertIn("sale 2 veces", dicho)
        self.assertIn("UTA-02", self.cambia({"que": "cambiar", "busca": "UTA-01", "pon": "UTA-02", "todas": True}))
        self.assertNotIn("UTA-01", self.xml)

    def test_the_header_is_changed_too(self):
        texto = self.cambia({"que": "cambiar", "busca": "Rev01", "pon": "Rev02"})
        self.assertIn("[Encabezado] Memoria · Rev02", texto)
        self.assertIn("en el encabezado o el pie", self.hechos[0])

    def test_new_paragraphs_look_like_the_ones_around(self):
        self.cambia({"que": "poner_detras", "busca": "El caudal total", "pon": "## Pérdidas\nSon **180 Pa** <aprox> & más.\n- Rejilla"})
        self.assertIn('<w:p><w:pPr><w:pStyle w:val="Ttulo2"/></w:pPr><w:r><w:t xml:space="preserve">Pérdidas</w:t></w:r></w:p>'
                      '<w:p><w:pPr><w:jc w:val="both"/></w:pPr><w:r><w:rPr><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve">Son </w:t></w:r>'
                      '<w:r><w:rPr><w:b/><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve">180 Pa</w:t></w:r>'
                      '<w:r><w:rPr><w:sz w:val="22"/></w:rPr><w:t xml:space="preserve"> &lt;aprox&gt; &amp; más.</w:t></w:r></w:p>'
                      '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="7"/></w:numPr></w:pPr>', self.xml)

    def test_the_end_is_before_the_last_section(self):
        self.cambia({"que": "poner_al_final", "pon": "Fin."})
        self.assertRegex(self.xml, r"Fin\.</w:t></w:r></w:p><w:sectPr>")

    def test_a_cell_keeps_its_border_its_place_and_its_letters(self):
        texto = self.cambia({"que": "celda", "tabla": 1, "fila": 2, "columna": 1, "pon": "UTA-09"}, {"que": "celda", "fila": 3, "columna": 2, "pon": "12.000"})
        self.assertIn("[Tabla 1]\nEquipo | Precio\nUTA-09 | 12.000\nTOTAL | 12.000", texto)
        self.assertIn('<w:tc><w:tcPr><w:tcW w:w="3000"/></w:tcPr><w:p><w:r><w:rPr><w:i/></w:rPr><w:t xml:space="preserve">UTA-09</w:t></w:r></w:p></w:tc>', self.xml)
        self.assertEqual(self.hechos[1], "tabla 1, fila 3, columna 2: «» → «12.000»")

    def test_a_new_row_goes_above_the_total_and_copies_the_one_before(self):
        texto = self.cambia({"que": "fila", "valores": ["EN-01", "38.000"]})
        self.assertIn("UTA-01 | 12.000\nEN-01 | 38.000\nTOTAL | ", texto)
        self.assertIn('<w:pPr><w:jc w:val="right"/></w:pPr><w:r><w:t xml:space="preserve">38.000</w:t></w:r>', self.xml)
        self.assertEqual(self.xml.count("w14:paraId"), 2, "un identificador no se repite")
        self.assertEqual(self.xml.count("<w:tblHeader/>"), 1)
        self.assertIn("no se recalcula solo", self.hechos[0])

    def test_a_paragraph_or_a_row_goes_away_and_the_marks_of_others_stay(self):
        texto = self.cambia({"que": "quitar", "busca": "Unidad UTA-01"}, {"que": "quitar", "tabla": 1, "fila": 2})
        self.assertNotIn("UTA-01", texto)
        self.assertIn('<w:bookmarkStart w:id="3" w:name="uta"/>', self.xml)

    def test_what_cannot_be_touched_is_said_and_nothing_is_done(self):
        self.falla("EDITA_CAMPO", self.cambia, {"que": "cambiar", "busca": "Texto bloqueado", "pon": "x"})
        self.falla("EDITA_DIBUJO", self.cambia, {"que": "quitar", "busca": "Lleva una imagen"})
        self.falla("EDITA_NADA", self.cambia, {"que": "cambiar", "busca": "borrado antes", "pon": "x"})
        self.falla("EDITA_FILA", self.cambia, {"que": "celda", "fila": 9, "columna": 1, "pon": "x"})
        self.falla("EDITA_VALORES", self.cambia, {"que": "fila", "valores": ["a", "b", "c"]})
        self.falla("EDITA_QUE", self.cambia, {"que": "ejecutar"})
        self.falla("EDITA_BUSCA", self.cambia, {"que": "cambiar", "busca": " ", "pon": "x"})
        dicho = self.falla("EDITA_NADA", self.cambia, {"que": "cambiar", "busca": "vigente", "pon": "x"}, {"que": "cambiar", "busca": "no está", "pon": "x"})
        self.assertIn("No he cambiado nada. El cambio 2", dicho)

    def test_a_protected_one_is_not_touched_and_a_signature_is_not_copied(self):
        protegido = word(self.casa / "p.docx", ajustes='<w:documentProtection w:edit="readOnly" w:enforcement="1"/>')
        self.falla("EDITA_PROTEGIDO", self.cambia, {"que": "cambiar", "busca": "vigente", "pon": "x"}, doc=protegido)
        firmado = word(self.casa / "f.docx", ajustes="<w:trackRevisions/>", mas={"_xmlsignatures/sig1.xml": "<Signature/>"})
        self.cambia({"que": "cambiar", "busca": "vigente", "pon": "actual"}, doc=firmado)
        self.assertEqual(len(self.notas), 2)
        self.assertNotIn("_xmlsignatures/sig1.xml", zipfile.ZipFile(self.casa / "sale.docx").namelist())

    def test_strange_files_are_refused_before_touching_them(self):
        self.falla("EDITA_RARO", self.cambia, {"que": "poner_al_final", "pon": "x"}, doc=word(
            self.casa / "x.docx", mas={"word/document.xml": '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY b "c">]><w:document %s/>' % W}))
        (self.casa / "clave.docx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(500))
        self.falla("EDITA_ABRIR", Paquete, self.casa / "clave.docx", "Word")


class ExcelTests(Caso):
    def setUp(self):
        super().setUp()
        self.libro = excel(self.casa / "Cargas.xlsx")

    def cambia(self, *cambios, libro=None):
        datos, self.hechos, self.notas = edita_excel.edita(Paquete(libro or self.libro, "Excel"), [
            {"celda": c, "pon": p, **(m[0] if m else {})} for c, p, *m in cambios])
        self.sale = self.casa / "sale.xlsx"
        self.sale.write_bytes(datos)
        self.zip = zipfile.ZipFile(self.sale)
        self.addCleanup(self.zip.close)           # abierto, Windows no deja borrar la carpeta
        self.hoja = self.zip.read("xl/worksheets/sheet1.xml").decode()
        for nombre in self.zip.namelist():        # todo lo escrito se deja leer
            if nombre.endswith(".xml"):
                Pieza(self.zip.read(nombre), ())
        return documentos.lee(self.sale)

    def test_a_value_changes_and_the_totals_follow_across_sheets(self):
        self.cambia(("Cargas!B2", "50"))
        self.assertEqual(self.hechos, ["Cargas!B2: 40 → 50", "Cuentas que cambian: Cargas!D2: 4000 → 5000; Cargas!D6: 9000 → 10000; "
                                       "Cargas!D8: «normal» → «grande»; Resumen 1!A1: 9 → 10; Resumen 1!C1: 3150 → 3500"])
        self.assertEqual(self.notas, ["Estas las calcula Excel al abrirlo, aquí no sé su resultado: Cargas!E8."])
        self.assertIn('<c r="E8"><f>OFFSET(D6,0,0)</f></c>', self.hoja, "un numero viejo no se queda a la vista")
        self.assertIn('<c r="D2"><f t="shared" ref="D2:D4" si="0">B2*100</f><v>5000</v></c>', self.hoja)

    def test_excel_redoes_everything_when_opened(self):
        self.cambia(("Cargas!B2", "50"))
        self.assertIn('<calcPr calcId="1" fullCalcOnLoad="1"/>', self.zip.read("xl/workbook.xml").decode())
        self.assertNotIn("xl/calcChain.xml", self.zip.namelist())
        self.assertNotIn("calcChain", self.zip.read("[Content_Types].xml").decode() + self.zip.read("xl/_rels/workbook.xml.rels").decode())
        self.assertEqual(self.zip.read("xl/tables/table1.xml"), zipfile.ZipFile(self.libro).read("xl/tables/table1.xml"))

    def test_every_kind_of_value_goes_in_as_what_it_is(self):
        self.cambia(("Cargas!C3", "15"), ("Cargas!B7", "12,5"), ("Cargas!A5", "Pasillo & <aseo>"), ("Cargas!E3", "2027-01-15"), ("Cargas!E5", "1/2/2027"),
                    ("Cargas!B5", "20%"), ("Cargas!F2", "'0012"), ("Cargas!C2", ""), ("Cargas!G1", "verdadero"))
        self.assertIn('<c r="C3" s="1"><v>0.15</v></c>', self.hoja, "en una celda de porcentaje, 15 es 15 %")
        self.assertIn('<row r="7"><c r="B7"><v>12.5</v></c></row>', self.hoja)
        self.assertIn('<row r="5"><c r="A5" t="inlineStr"><is><t xml:space="preserve">Pasillo &amp; &lt;aseo&gt;</t></is></c><c r="B5" s="5">'
                      '<v>0.2</v></c><c r="E5" s="4"><v>46419</v></c></row><row r="6">', self.hoja)
        self.assertIn('<c r="E3" s="2"><v>46402</v></c>', self.hoja, "ya era una columna de fechas")
        self.assertIn('t="inlineStr"><is><t xml:space="preserve">0012</t>', self.hoja)
        self.assertIn('<c r="C2" s="1"/>', self.hoja)
        self.assertIn('t="b"><v>1</v>', self.hoja)
        self.assertIn('<dimension ref="A1:G8"/>', self.hoja)
        estilos = self.zip.read("xl/styles.xml").decode()
        self.assertIn('<cellXfs count="6">', estilos)
        self.assertIn('<xf numFmtId="14" applyNumberFormat="1"/><xf numFmtId="9" applyNumberFormat="1"/></cellXfs>', estilos)

    def test_a_formula_goes_in_calculated_and_only_the_safe_ones(self):
        self.cambia(("Cargas!B6", "=SUMA(B2:B4)"), ("Cargas!C6", "=SI(B6>50;\"sí\";\"no\")"))
        self.assertIn('<c r="B6"><f>SUM(B2:B4)</f><v>90</v></c>', self.hoja)
        self.assertIn('<c r="C6" s="1" t="str"><f>IF(B6&gt;50,&quot;sí&quot;,&quot;no&quot;)</f><v>sí</v></c>', self.hoja)
        self.assertEqual(self.hechos[0], "Cargas!B6: vacía → =SUM(B2:B4) (90)")
        for mala in ('=WEBSERVICE("https://malo.test")', "=cmd|'/c calc'!A1", "=[otro.xlsx]Hoja!A1", "=SUMA(B2:B4"):
            self.falla("EDITA_FORMULA", self.cambia, ("Cargas!B6", mala))
        self.falla("EDITA_HOJA", self.cambia, ("Cargas!B6", "=Nada!A1"))
        self.falla("EDITA_CIRCULO", self.cambia, ("Cargas!B2", "=D6"))

    def test_a_formula_is_not_lost_by_accident(self):
        dicho = self.falla("EDITA_FORMULA", self.cambia, ("Cargas!D3", "1"))
        self.assertIn("=B3*100", dicho, "tambien se sabe la de una formula compartida")
        # Y al quitar la que lleva el texto de una compartida, las demas conservan la suya.
        self.cambia(("Cargas!D2", "1", {"sobre_formula": True}))
        self.assertIn('<c r="D2"><v>1</v></c>', self.hoja)
        self.assertIn('<c r="D3"><f>B3*100</f><v>3000</v></c>', self.hoja)
        self.assertIn('<c r="D4"><f>B4*100</f><v>2000</v></c>', self.hoja)
        self.assertIn("Cargas!D6: 9000 → 5001", self.hechos[1])

    def test_what_should_not_be_touched_says_why(self):
        self.falla("EDITA_PROTEGIDO", self.cambia, ("Resumen 1!D4", "1"))
        self.assertIn("«Resumen 1»", self.falla("EDITA_HOJA", self.cambia, ("A2", "1")))
        self.cambia(("Resumen 1!B1", "400"))      # esa celda la hoja la deja escribir
        self.assertIn("Resumen 1!C1: 3150 → 3600", self.hechos[1])
        self.assertIn("A10", self.falla("EDITA_UNIDAS", self.cambia, ("Cargas!B10", "1")))
        self.falla("EDITA_CABECERA", self.cambia, ("Precios!A1", "x"))
        self.assertIn("Sala, Oficina", self.falla("EDITA_LISTA", self.cambia, ("Cargas!A4", "Garaje")))
        self.falla("EDITA_CELDA", self.cambia, ("Cargas!4B", "x"))
        self.falla("EDITA_CHOCAN", self.cambia, ("Cargas!B2", "1"), ("Cargas!B2", "2"))
        dicho = self.falla("EDITA_DUDOSO", self.cambia, ("Cargas!B2", "4.650"))
        self.assertIn("4650", dicho)
        self.assertIn("4.65", dicho)
        self.falla("EDITA_DUDOSO", self.cambia, ("Cargas!B2", "1.204.650"))

    def test_a_number_below_a_sum_that_does_not_reach_it_is_said(self):
        self.cambia(("Cargas!D5", "500"))
        self.assertIn("Ojo: D6 (=SUM(D2:D4)) llega hasta la fila 4 y no cuenta lo que he puesto en Cargas!D5.", self.notas)
        self.cambia(("Cargas!B2", "cuarenta"))
        self.assertTrue(any("había un número" in n for n in self.notas))

    def test_a_matrix_is_not_broken(self):
        cargas = CARGAS.replace("<f>SUM(D2:D4)</f>", '<f t="array" ref="D6:D7">SUM(D2:D4)</f>')
        libro = excel(self.casa / "m.xlsx", cargas=cargas)
        self.falla("EDITA_MATRIZ", self.cambia, ("Cargas!D7", "1"), libro=libro)

    def test_when_the_numbers_do_not_match_what_excel_saved_it_does_not_guess(self):
        libro = excel(self.casa / "raro.xlsx", cargas=CARGAS.replace("<f>SUM(D2:D4)</f><v>9000</v>", "<f>SUM(D2:D4)</f><v>8999</v>"))
        self.cambia(("Cargas!B2", "50"), libro=libro)
        self.assertIn('<f>SUM(D2:D4)</f></c>', self.hoja)
        self.assertIn("Cargas!D6", self.notas[0])
        self.assertNotIn("D6", self.hechos[1])


class CuentasTests(unittest.TestCase):
    DATOS = {(1, 1): 10.0, (2, 1): 20.0, (4, 1): "x", (1, 2): 3.0, (2, 2): 4.0, (3, 2): 5.0, (4, 2): 6.0, (1, 3): "EN-01", (2, 3): "UTA-01"}

    def da(self, formula):
        mira = lambda r: [[self.DATOS.get((f, c)) for c in range(r.c1, min(r.c2, 3) + 1)] for f in range(r.f1, min(r.f2, 4) + 1)]
        return cuentas._una(cuentas.calcula(cuentas.arbol(formula, "H"), mira))

    def test_it_counts_like_excel(self):
        for formula, sale in (("1+2*3^2", 19), ("-2^2", 4), ("2^3^2", 64), ("10%*A1", 1), ("(A1+A2)/2", 15), ("SUM(A1:A4,5)", 35), ("AVERAGE(A:A)", 15),
                              ("ROUND(2.675,2)", 2.68), ("ROUND(-2.5,0)", -3), ("ROUNDUP(2.1,0)", 3), ("INT(-1.5)", -2), ("MOD(-7,3)", 2), ("SUMIF(B1:B4,\">3\")", 15),
                              ("SUMIF(C1:C2,\"EN*\",A1:A2)", 10), ("COUNTIFS(B1:B4,\">3\",B1:B4,\"<6\")", 2), ("SUMPRODUCT(A1:A2,B1:B2)", 110), ("COUNTA(A1:A4)", 3),
                              ("COUNTBLANK(A1:A4)", 1), ("VLOOKUP(20,A1:B4,2,FALSE)", 4), ("INDEX(A1:B2,2,1)", 20), ("MATCH(5,B1:B4)", 3), ("IFERROR(A1/A3,7)", 7),
                              ("MAX(A1:B4)-MIN(B1:B4)", 17), ("SQRT(16)", 4), ("CEILING(12.1,0.5)", 12.5), ("PI()", math.pi), ("IF(A1>=10,1,0)", 1), ("1.5e2", 150)):
            self.assertAlmostEqual(self.da(formula), sale, 12, formula)
        self.assertEqual(self.da('C1&"/"&A1'), "EN-01/10")
        self.assertIs(self.da('AND(A1>5,"a"="A")'), True)

    def test_what_it_does_not_know_it_says(self):
        for formula in ("OFFSET(A1,1,1)", "INDIRECT(\"A1\")", "TODAY()", "A1+C1", "SUBTOTAL(9,A1:A2)", "Tabla1[Precio]", "{1,2}", "A1:A2+1", "SUM(A1", "TEXT(A1,\"0\")"):
            with self.assertRaises(cuentas.NoSe, msg=formula):
                self.da(formula)
        with self.assertRaises(cuentas.Mal):
            self.da("1/0")

    def test_a_shared_formula_moves_what_has_no_dollar(self):
        self.assertEqual(cuentas.desplaza('SUM($A1:B$2)*C3+\'Hoja 1\'!D4&"A1"', 2, 1), 'SUM($A3:C$2)*D5+\'Hoja 1\'!E6&"A1"')
        with self.assertRaises(cuentas.NoSe):
            cuentas.desplaza("A1", -1, 0)


class CopiaTests(Caso):
    def mano(self, nombre):
        return herramientas.por_nombre()[nombre]

    def test_the_original_is_never_written_and_the_copy_carries_the_next_revision(self):
        doc = word(self.casa / "Memoria_Rev02.docx")
        antes = doc.read_bytes()
        dicho = self.mano("editar_word").hace({"archivo": str(doc), "cambios": [{"que": "cambiar", "busca": "vigente", "pon": "actual"}]})
        self.assertIn("Memoria_Rev03.docx. El original queda como estaba.", dicho)
        self.assertEqual(doc.read_bytes(), antes)
        # Los retoques siguen en esa copia; en cuanto la toca la persona, se hace otra.
        copia = self.casa / "Memoria_Rev03.docx"
        dicho = edita.word(str(copia), [{"que": "cambiar", "busca": "norma", "pon": "Norma"}])
        self.assertIn("la copia que ya había hecho yo", dicho)
        self.assertFalse((self.casa / "Memoria_Rev04.docx").exists())
        copia.write_bytes(word(self.casa / "otra.docx").read_bytes())
        self.assertIn("Memoria_Rev04.docx", edita.word(str(copia), [{"que": "cambiar", "busca": "vigente", "pon": "actual"}]))
        self.assertEqual([p.name for p in self.casa.glob("~liv-*")], [])

    def test_the_names_of_the_revisions(self):
        for de, a in (("Memoria_Rev02", "Memoria_Rev03"), ("Plano-RevB", "Plano-RevC"), ("Cargas", "Cargas_Rev01"), ("Acta rev. 9", "Acta rev. 10"),
                      ("Informe_Rev099", "Informe_Rev100"), ("Rev02", "Rev02_Rev01"), ("Prevision", "Prevision_Rev01"), ("Memoria Revisión 3", "Memoria Revisión 4")):
            self.assertEqual(edita.siguiente(de), a)

    def test_an_existing_revision_is_never_overwritten(self):
        doc = word(self.casa / "Memoria.docx")
        (self.casa / "Memoria_Rev01.docx").write_bytes(b"lo de otra persona")
        self.assertIn("Memoria_Rev02.docx", edita.word(str(doc), [{"que": "poner_al_final", "pon": "Fin"}]))
        self.assertEqual((self.casa / "Memoria_Rev01.docx").read_bytes(), b"lo de otra persona")

    def test_what_is_open_is_said(self):
        doc = word(self.casa / "Memoria.docx")
        (self.casa / "~$moria.docx").write_bytes(b"x")
        self.assertIn("Tienes el original abierto en Word", edita.word(str(doc), [{"que": "poner_al_final", "pon": "Fin"}]))
        (self.casa / "~$moria_Rev01.docx").write_bytes(b"x")
        self.falla("EDITA_ABIERTO", edita.word, str(self.casa / "Memoria_Rev01.docx"), [{"que": "poner_al_final", "pon": "Otra"}])

    def test_only_the_files_it_should(self):
        self.falla("RUTA_FUERA", edita.word, "/etc/passwd", [{"que": "poner_al_final", "pon": "x"}])
        self.falla("EDITA_NADA", edita.word, str(self.casa / "nada.docx"), [{"que": "poner_al_final", "pon": "x"}])
        for nombre, codigo in (("viejo.doc", "EDITA_VIEJO"), ("foto.png", "EDITA_TIPO")):
            (self.casa / nombre).write_bytes(b"x")
            self.falla(codigo, edita.word, str(self.casa / nombre), [{"que": "poner_al_final", "pon": "x"}])
        self.falla("EDITA_CAMBIOS", edita.word, str(word(self.casa / "a.docx")), [])
        self.falla("EDITA_CAMBIOS", edita.word, str(self.casa / "a.docx"), "cambia todo")
        self.falla("EDITA_QUE", edita.word, str(self.casa / "a.docx"), ["x"])
        self.assertEqual(sorted(p.name for p in self.casa.iterdir()), ["a.docx", "foto.png", "viejo.doc"], "si no se puede, no queda nada")

    def test_after_reading_something_from_others_it_waits_for_a_click_with_everything_in_sight(self):
        mano = self.mano("editar_excel")
        self.assertFalse(mano.espera({}))
        self.assertTrue(mano.recela({}))
        dicho = mano.detalle({"archivo": "C:/x/Cargas.xlsx", "cambios": [{"hoja": "Cargas", "celda": "B2", "pon": "50"}]})
        self.assertIn("Cargas!B2 = 50", dicho)
        self.assertIn("tabla 1, fila 2 → a | b", edita.detalle({"cambios": [{"que": "fila", "tabla": 1, "fila": 2, "valores": ["a", "b"]}]}))

    def test_a_pdf_next_to_it_and_never_over_another(self):
        doc = excel(self.casa / "Cargas.xlsx")

        def hace(real, carpeta):
            sale = carpeta / "x.pdf"
            sale.write_bytes(b"%PDF-1.7 " + real.name.encode())
            return sale
        with mock.patch.object(edita, "_a_pdf", side_effect=hace):
            self.assertIn("Cargas.pdf", edita.pdf(str(doc)))
            edita.pdf(str(doc))                   # el que hizo LIV si se rehace
            self.assertFalse((self.casa / "Cargas-2.pdf").exists())
            (self.casa / "Cargas.pdf").write_bytes(b"%PDF de la persona")
            self.assertIn("Cargas-2.pdf", edita.pdf(str(doc)))
        self.assertEqual((self.casa / "Cargas.pdf").read_bytes(), b"%PDF de la persona")

    def test_without_word_or_libreoffice_it_says_what_is_missing(self):
        with mock.patch.object(edita, "_libreoffice", return_value=""), mock.patch.object(edita.subprocess, "run", side_effect=OSError):
            self.falla("PDF_CON_QUE", edita.pdf, str(word(self.casa / "a.docx")))

    def test_the_names_travel_outside_the_order(self):
        for guion in (edita.CON_WORD, edita.CON_EXCEL):
            self.assertIn("$env:LIV_ENTRA", guion)
            self.assertIn("AutomationSecurity = 3", guion)      # sin macros
            self.assertIsNone(re.search(r"\{(?:real|sale|ruta)\}", guion))


class EntregablesTests(Caso):
    def setUp(self):
        super().setUp()
        self.obra = self.casa / "Hospital"
        self.obra.mkdir()
        proyectos.pon("Hospital de Talca", carpeta=str(self.obra))
        self.doc = word(self.casa / "Memoria.docx")

    def archiva(self, archivo=None, **k):
        return edita.archiva("hospital", str(archivo or self.doc), **k)

    def test_a_copy_goes_to_the_project_with_its_revision_and_its_note(self):
        dicho = self.archiva(nota="para licitación")
        sitio = self.obra / "Entregables"
        self.assertEqual((sitio / "Memoria_Rev01.docx").read_bytes(), self.doc.read_bytes())
        self.assertIn("bitácora de «Hospital de Talca»", dicho)
        self.assertIn("Entregable archivado: Memoria_Rev01.docx. para licitación", proyectos.ficha("hospital"))
        self.assertTrue(self.doc.exists())
        self.falla("ARCHIVA_YA", self.archiva)
        word(self.doc, cuerpo=CUERPO.replace("vigente", "actual"))
        self.archiva()
        self.assertEqual(sorted(p.name for p in sitio.iterdir()), ["Memoria_Rev01.docx", "Memoria_Rev02.docx"])

    def test_the_same_revision_with_other_content_is_not_overwritten(self):
        uno = word(self.casa / "Memoria_Rev05.docx")
        (self.obra / "04 ENTREGABLES").mkdir()
        self.archiva(uno)
        self.assertTrue((self.obra / "04 ENTREGABLES" / "Memoria_Rev05.docx").exists(), "usa la carpeta que ya hay")
        word(uno, cuerpo=CUERPO.replace("vigente", "actual"))
        self.assertIn("Memoria_Rev06.docx", self.falla("ARCHIVA_DISTINTO", self.archiva, uno))

    def test_it_waits_for_a_click_and_says_from_where_to_where(self):
        mano = herramientas.por_nombre()["archivar_entregable"]
        self.assertTrue(mano.permiso)
        dicho = mano.detalle({"proyecto": "hospital", "archivo": str(self.doc)})
        self.assertIn(str(self.obra / "Entregables" / "Memoria_Rev01.docx"), dicho)
        self.assertIn("no se crea ningún enlace", dicho)
        self.assertFalse((self.obra / "Entregables").exists(), "mirar no crea nada")

    def test_a_project_without_folder_says_so(self):
        proyectos.pon("Nave Hidrotec")
        self.falla("ARCHIVA_CARPETA", edita.archiva, "nave", str(self.doc))


if __name__ == "__main__":
    unittest.main()
