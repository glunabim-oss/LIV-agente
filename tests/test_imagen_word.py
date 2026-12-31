"""Imagenes y logos en un Word: en el cuerpo, en una celda y arriba de cada pagina, sin estropear lo demas."""
import io
import re
import unittest
import zipfile
from unittest import mock
from xml.etree import ElementTree as ET

from nucleo import archivos, documentos, edita, edita_word, figuras, herramientas, redacta
from nucleo.cirugia import Paquete
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, png

W, R = redacta.W, redacta.OFICINA
SECCION = '<w:sectPr>{}<w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/>{}</w:sectPr>'


def foto(nombre="logo.png", ancho=900, alto=300):
    datos = png(ancho, alto)
    return {"datos": datos, "tipo": "image/png", "ancho": ancho, "alto": alto, "nombre": nombre, "huella": f"{nombre}{ancho}{alto}"}


def crudo(cuerpo, mas=None, rels=()):
    """Un .docx con ese cuerpo, y las piezas y los enlaces que se digan."""
    con = {"[Content_Types].xml": redacta._tipos({"word/document.xml": "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"}),
           "_rels/.rels": redacta._enlaces([("officeDocument", "word/document.xml")]),
           "word/document.xml": f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{cuerpo}</w:body></w:document>',
           "word/_rels/document.xml.rels": redacta._enlaces(list(rels)), **(mas or {})}
    return redacta._zip(con)


P = lambda t: f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"                                                 # noqa: E731


class Caso(unittest.TestCase):
    def hace(self, datos, *cambios, fotos=None):
        fotos = fotos or {}
        sale, hechos, self.notas = edita_word.edita(Paquete(datos, "Word"), list(cambios), lambda o: fotos.get(o) or foto(o))
        self.sana(sale)
        self.hechos = hechos
        return sale

    def sana(self, datos):
        """Lo que Word exige para no decir que esta danado."""
        z = zipfile.ZipFile(io.BytesIO(datos))
        nombres = z.namelist()
        self.assertEqual(len(nombres), len(set(nombres)))
        tipos = z.read("[Content_Types].xml").decode()
        for n in nombres:
            if n.endswith((".xml", ".rels")):
                ET.fromstring(z.read(n))
            self.assertTrue(f'Extension="{n.rsplit(".", 1)[-1]}"' in tipos or f'PartName="/{n}"' in tipos, n)
        for n in (n for n in nombres if n.endswith(".rels") and n != "_rels/.rels"):
            suya = n.replace("_rels/", "").removesuffix(".rels")
            hay = {x.get("Id"): x.get("Target") for x in ET.fromstring(z.read(n))}
            self.assertEqual(set(re.findall(r'r:(?:embed|id)="([^"]+)"', z.read(suya).decode())) - set(hay), set(), suya)
            for destino in hay.values():
                self.assertIn("word/" + destino, nombres)
        ids = [i for n in nombres if n.startswith("word/") and n.endswith(".xml") for i in re.findall(r'<wp:docPr id="(\d+)"', z.read(n).decode())]
        self.assertEqual(len(ids), len(set(ids)))
        for n in nombres:                                                      # cada propiedad, en su orden
            for pr in re.findall(r"<w:pPr>(.*?)</w:pPr>", z.read(n).decode("utf-8", "ignore") if n.endswith(".xml") else ""):
                van = [x for x in re.findall(r"<w:(pStyle|keepNext|spacing|jc|rPr)\b", pr)]
                self.assertEqual(van, sorted(van, key=("pStyle", "keepNext", "spacing", "jc", "rPr").index))

    def lee(self, datos, parte="word/document.xml"):
        return zipfile.ZipFile(io.BytesIO(datos)).read(parte).decode()

    def imagenes(self, datos):
        return [(i["donde"], round(i["ancho"], 1), round(i["alto"], 1)) for i in edita_word.Word(Paquete(datos, "Word")).imagenes.lista()]

    def falla(self, codigo, *a, **k):
        with self.assertRaises(Fallo) as c:
            self.hace(*a, **k)
        self.assertEqual(c.exception.code, codigo)
        return str(c.exception)


class PonerTests(Caso):
    def test_after_a_paragraph_at_the_start_and_at_the_end(self):
        doc = crudo(P("Uno") + P("Dos") + SECCION.format("", ""))
        s = self.lee(self.hace(doc, {"que": "imagen", "imagen": "a.png", "busca": "Uno", "pie": "Vista & corte", "alinea": "derecha"},
                               {"que": "imagen", "imagen": "b.png", "donde": "principio"}, {"que": "imagen", "imagen": "a.png"}))
        orden = [m[0] for m in re.finditer(r"Uno|Dos|Vista &amp; corte</w:t>|<w:drawing>|<w:sectPr", s)]
        self.assertEqual(orden, ["<w:drawing>", "Uno", "<w:drawing>", "Vista &amp; corte</w:t>", "Dos", "<w:drawing>", "<w:sectPr"])
        self.assertIn('<w:jc w:val="right"/>', s)

    def test_the_same_picture_twice_weighs_once(self):
        sale = self.hace(crudo(P("Uno")), *[{"que": "imagen", "imagen": "a.png"}] * 3)
        self.assertEqual([n for n in zipfile.ZipFile(io.BytesIO(sale)).namelist() if "media" in n], ["word/media/liv1.png"])

    def test_it_takes_the_width_that_is_asked_and_never_more_than_the_page(self):
        doc = crudo(P("Uno") + SECCION.format("", ""))
        ancha = {"x": foto("x", 4000, 1000)}
        for pide, sale in ((None, (16.5, 4.1)), (5, (5.0, 1.2)), ("4,5", (4.5, 1.1)), (50, (16.5, 4.1))):
            self.assertEqual(self.imagenes(self.hace(doc, {"que": "imagen", "imagen": "x", "ancho": pide}, fotos=ancha)), [("cuerpo", *sale)])
        self.assertEqual(self.imagenes(self.hace(doc, {"que": "imagen", "imagen": "x"}, fotos={"x": foto("x", 40, 40)})), [("cuerpo", 1.0, 1.0)], "una pequeña no se estira")

    def test_in_a_cell(self):
        tabla = redacta._tabla([["Partida", "Foto"], ["Ducto", ""], ["Rejilla", "ver"]])
        sale = self.hace(crudo(tabla + P("")), {"que": "imagen", "imagen": "a.png", "fila": 2, "columna": 2}, {"que": "imagen", "imagen": "a.png", "tabla": 1, "fila": 3, "columna": 2, "ancho": 1})
        celdas = re.findall(r"<w:tc>.*?</w:tc>", self.lee(sale))
        self.assertEqual([c.count("<w:drawing>") for c in celdas], [0, 0, 0, 1, 0, 1])
        self.assertEqual([celdas[3].count("<w:p>"), celdas[5].count("<w:p>")], [1, 2], "en la vacía ocupa su sitio; en la otra, debajo del texto")
        self.assertIn("ver", celdas[5])
        self.falla("EDITA_COLUMNA", crudo(tabla), {"que": "imagen", "imagen": "a.png", "fila": 2, "columna": 5})

    def test_a_line_of_picture_among_new_paragraphs(self):
        s = self.lee(self.hace(crudo(P("Uno")), {"que": "poner_al_final", "pon": "Antes\n![El equipo](foto (1).jpg)\nDespués"}))
        self.assertEqual([m[0] for m in re.finditer(r"Antes|<w:drawing>|El equipo</w:t>|Después", s)], ["Antes", "<w:drawing>", "El equipo</w:t>", "Después"])

    def test_what_cannot_be_is_said_and_nothing_changes(self):
        doc = crudo(P("Uno"))
        self.falla("IMAGEN_CUAL", doc, {"que": "imagen"})
        self.falla("IMAGEN_DONDE", doc, {"que": "imagen", "imagen": "a", "donde": "arriba"})
        self.falla("IMAGEN_ALINEA", doc, {"que": "imagen", "imagen": "a", "alinea": "justo"})
        self.falla("IMAGEN_ANCHO", doc, {"que": "imagen", "imagen": "a", "ancho": 400})
        self.falla("EDITA_NADA", doc, {"que": "imagen", "imagen": "a", "busca": "Tres"})
        estricto = redacta._zip({**{n: zipfile.ZipFile(io.BytesIO(doc)).read(n) for n in zipfile.ZipFile(io.BytesIO(doc)).namelist()},
                                 "word/document.xml": '<w:document xmlns:w="http://purl.oclc.org/ooxml/wordprocessingml/main"><w:body>' + P("Uno") + "</w:body></w:document>"})
        self.falla("EDITA_RARO", estricto, {"que": "imagen", "imagen": "a"})


class MargenTests(Caso):
    def test_a_document_without_header_gets_one_on_every_page(self):
        for cuerpo in (P("Uno"), P("Uno") + "<w:sectPr/>", P("Uno") + SECCION.format("", "")):
            sale = self.hace(crudo(cuerpo), {"que": "imagen", "imagen": "logo.png", "donde": "encabezado"})
            self.assertEqual(self.imagenes(sale), [("encabezado", 4.5, 1.5)])
            self.assertEqual(self.lee(sale).count("headerReference"), 1)
            self.assertNotIn("<w:jc", self.lee(sale, "word/header_liv1.xml"), "a la izquierda, sin decirlo")

    def test_the_first_page_too_when_it_goes_apart_and_every_section(self):
        cuerpo = "<w:p><w:pPr>" + SECCION.format("", "<w:titlePg/>") + "</w:pPr></w:p>" + P("Dos") + SECCION.format("", "")
        sale = self.hace(crudo(cuerpo), {"que": "imagen", "imagen": "logo.png", "donde": "encabezado"}, {"que": "imagen", "imagen": "logo.png", "donde": "pie", "alinea": "centro"})
        s = self.lee(sale)
        self.assertEqual(sorted(re.findall(r'<w:(header|footer)Reference[^>]*w:type="(\w+)"', s)), [("footer", "default"), ("footer", "first"), ("header", "default"), ("header", "first")])
        self.assertLess(s.rindex("headerReference"), s.index("Dos"), "van en la primera sección: las demás las heredan")
        self.assertEqual([i[0] for i in self.imagenes(sale)], ["encabezado", "encabezado", "pie", "pie"])

    def test_a_header_with_text_keeps_it_and_an_empty_one_is_used(self):
        rels = [("header", "header1.xml")]
        for dentro, parrafos in ((P("Memoria de cálculo"), 2), ("<w:p/>", 1)):
            doc = crudo(P("Uno") + SECCION.format('<w:headerReference w:type="default" r:id="rId1"/>', ""), {"word/header1.xml": f'<w:hdr xmlns:w="{W}">{dentro}</w:hdr>'}, rels)
            sale = self.hace_con(doc, {"que": "imagen", "imagen": "logo.png", "donde": "encabezado"})
            s = self.lee(sale, "word/header1.xml")
            self.assertEqual((s.count("<w:p>") + s.count("<w:p/>"), "Memoria" in s, self.lee(sale).count("headerReference")), (parrafos, parrafos == 2, 1))

    def hace_con(self, doc, *c):
        with mock.patch.object(self, "sana", lambda datos: None):              # su encabezado de prueba no va declarado
            return self.hace(doc, *c)

    def test_one_logo_for_another_in_the_same_place(self):
        doc = self.hace(crudo(P("Uno") + SECCION.format("", "")), {"que": "imagen", "imagen": "logo.png", "donde": "encabezado"})
        otra = self.hace(doc, {"que": "imagen", "imagen": "nuevo.png", "donde": "encabezado"})
        self.assertIn("cambiar_imagen", " ".join(self.notas))
        self.assertEqual(len(self.imagenes(otra)), 2)
        sale = self.hace(doc, {"que": "cambiar_imagen", "imagen": "alto.png"}, fotos={"alto.png": foto("alto.png", 300, 600)})
        self.assertEqual(self.imagenes(sale), [("encabezado", 0.8, 1.5)], "cabe donde estaba la otra, sin deformarse")
        self.assertNotIn("logo.png", self.lee(sale, "word/header_liv1.xml"))

    def test_a_floating_picture_and_one_with_a_drawing_behind(self):
        doc = self.hace(crudo(P("Uno")), {"que": "imagen", "imagen": "logo.png"})
        flota = self.lee(doc).replace("<wp:inline ", "<wp:anchor ").replace("</wp:inline>", "</wp:anchor>").replace(
            "<a:stretch>", '<a:srcRect l="10000"/><a:stretch>').replace("/><a:srcRect", '><a:extLst><a:ext uri="svg"/></a:extLst></a:blip><a:srcRect')
        z = zipfile.ZipFile(io.BytesIO(doc))
        doc = redacta._zip({n: flota.encode() if n == "word/document.xml" else z.read(n) for n in z.namelist()})
        s = self.lee(self.hace(doc, {"que": "cambiar_imagen", "numero": 1, "imagen": "b.png", "ancho": 6}))
        self.assertEqual((s.count("srcRect"), s.count("extLst"), s.count("wp:anchor")), (0, 0, 2), "ni el recorte ni el dibujo de la otra")
        self.assertEqual(re.findall(r'cx="(\d+)" cy="(\d+)"', s), [("2160000", "720000")] * 2)
        self.assertNotIn("<w:drawing>", self.lee(self.hace(doc, {"que": "quitar_imagen"})))

    def test_which_one_is_asked_when_there_are_several(self):
        doc = self.hace(crudo(P("Uno")), {"que": "imagen", "imagen": "a.png"}, {"que": "imagen", "imagen": "b.png"})
        self.assertIn("2, cuerpo", self.falla("IMAGEN_CUAL", doc, {"que": "quitar_imagen"}))
        self.falla("IMAGEN_NADA", crudo(P("Uno")), {"que": "quitar_imagen"})
        self.assertEqual(len(self.imagenes(self.hace(doc, {"que": "quitar_imagen", "numero": 2}))), 1)


class LineasTests(Caso):
    def test_what_comes_below_is_a_paragraph_of_its_own(self):
        doc = crudo('<w:p><w:pPr><w:spacing w:after="200"/></w:pPr><w:r><w:rPr><w:b/></w:rPr><w:t>Forma de pago: 50 %</w:t></w:r></w:p>' + P("Fin"))
        s = self.lee(self.hace(doc, {"que": "cambiar", "busca": "Forma de pago: 50 %", "pon": "Forma de pago: 50 %\nBoleta de honorarios"}))
        self.assertNotIn("<w:br/>", s)
        self.assertEqual(s.count('<w:spacing w:after="200"/>'), 2, "con el mismo aspecto")
        self.assertLess(s.index("Boleta"), s.index("Fin"))
        s = self.lee(self.hace(doc, {"que": "cambiar", "busca": "Forma", "pon": "Una\nForma"}))
        self.assertIn("<w:br/>", s, "a mitad de un párrafo no se parte")

    def test_a_row_said_as_a_line(self):
        doc = crudo(redacta._tabla([["A", "B"], ["1", "2"]]) + P(""))
        self.assertIn(">4<", self.lee(self.hace(doc, {"que": "fila", "tabla": 1, "pon": "| 3 | 4 |"})))
        self.falla("EDITA_VALORES", doc, {"que": "fila", "tabla": 1})


class DeVerdadTests(Caso):
    def setUp(self):
        self.casa = casa_de_prueba(self).resolve()
        parche = mock.patch.object(archivos, "casa", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)
        self.logo = self.casa / "Logo Acme.png"
        self.logo.write_bytes(png(900, 300))

    def test_a_new_word_with_its_logo_and_its_pictures(self):
        ruta, _ = archivos.deja("carta.docx", f"# Carta\n\nHola\n\n![El equipo]({self.logo})\n", None, str(self.logo))
        self.sana(ruta.read_bytes())
        self.assertEqual([i[0] for i in self.imagenes(ruta.read_bytes())], ["encabezado", "cuerpo"])
        self.assertIn("[Imágenes] 1, encabezado, 4,5 × 1,5 cm «Logo Acme.png»; 2, cuerpo", documentos._docx(ruta))
        self.assertEqual(redacta.word("Hola"), redacta.word("Hola", {}), "sin imágenes, como siempre")

    def test_the_logo_of_gela_is_inside_liv(self):
        for dicho in ("logo GELA", "GELA", "el logo de GELA", "logo:gela", "«logo GELA»"):
            self.assertEqual(figuras.para_word("", dicho)["nombre"], "Logo GELA")
        ruta, _ = archivos.deja("carta.docx", "Hola", None, "logo GELA")
        self.assertEqual(self.imagenes(ruta.read_bytes()), [("encabezado", 3.4, 1.0)])

    def test_a_picture_that_is_not_there_leaves_no_file(self):
        with self.assertRaises(Fallo) as c:
            archivos.deja("carta.docx", "![x](" + str(self.casa / "no.png") + ")")
        self.assertIn("«no.png»", str(c.exception))
        with self.assertRaises(Fallo) as c:
            archivos.deja("carta.docx", "Hola", None, "https://x.test/logo.png")
        self.assertEqual(c.exception.code, "FIGURA_WEB")
        self.assertEqual(list(self.casa.rglob("carta*.docx")), [])

    def test_the_tool_edits_a_copy_and_the_card_says_which_picture(self):
        ruta = self.casa / "carta.docx"
        ruta.write_bytes(redacta.word("Hola"))
        h = next(h for h in herramientas.CATALOGO if h.nombre == "editar_word")
        args = {"archivo": str(ruta), "cambios": [{"que": "imagen", "imagen": str(self.logo), "donde": "encabezado", "ancho": 4}]}
        self.assertIn("poner la imagen «Logo Acme.png»: encabezado, 4 cm de ancho", edita.detalle(args))
        antes = ruta.read_bytes()
        self.assertIn("en el encabezado de todas las páginas", h.hace(args))
        self.assertEqual(ruta.read_bytes(), antes)


if __name__ == "__main__":
    unittest.main()
