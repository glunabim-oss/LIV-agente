"""python -m unittest tests.test_monday_guia

La guia que da la persona: que se parte bien, que a cada tablero le llega lo suyo, y que manda menos que el tablero."""
import unittest

from nucleo import lugar, monday, monday_guia as mg, vista
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_documentos import CON_LECTOR
from tests.test_monday_tablero import ConTablero, mt

GUIA = """# Todo junto
Un trabajo empieza en Compras.

## Obras en curso
Rellena el pago antes de cambiar el estado.
## Compras
Pide tres cotizaciones.
""".encode()


def pdf(*lineas) -> bytes:
    """Una pagina con esas lineas."""
    dibujo = b"BT /F1 12 Tf 14 TL 40 700 Td " + b" ".join(b"(" + x.encode() + b") Tj T*" for x in lineas) + b" ET"
    cosas = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Contents 4 0 R/Resources<</Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>",
             b"<</Length %d>>stream\n%s\nendstream" % (len(dibujo), dibujo)]
    out, sitios = b"%PDF-1.4\n", []
    for i, x in enumerate(cosas, 1):
        sitios.append(len(out))
        out += b"%d 0 obj%s endobj\n" % (i, x)
    fin = len(out)
    return out + b"xref\n0 5\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % n for n in sitios) + b"trailer<</Size 5/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % fin


class GuiaTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def cae(self, codigo, que, *a):
        with self.assertRaises(Fallo) as fallo:
            que(*a)
        self.assertEqual(fallo.exception.code, codigo)
        return str(fallo.exception)

    def test_each_board_gets_its_part(self):
        self.assertEqual((mg.panel(), mg.de_un_tablero("Compras")), (None, ""))
        mg.pon("guia.md", GUIA)
        self.assertEqual(mg.panel()["partes"], 3)
        suyo = mg.de_un_tablero("Compra")
        self.assertIn("tres cotizaciones", suyo)
        self.assertNotIn("Rellena el pago", suyo)
        self.assertIn("manda el tablero", suyo)
        self.assertIn("Rellena el pago", mg.de_un_tablero("101 Hospital", "Obras en curso"), "un tablero de proyecto, por su carpeta")
        self.assertIn("No habla de este tablero", mg.de_un_tablero("Vacaciones"))

    def test_the_whole_guide_or_its_index_if_it_is_long(self):
        self.cae("GUIA_NO_HAY", mg.dice)
        mg.pon("guia.md", GUIA)
        self.assertIn("Un trabajo empieza en Compras", mg.dice())
        self.assertNotIn("Un trabajo empieza", mg.dice("obras en curso"))
        self.assertIn("Obras en curso", self.cae("GUIA_NO_DICE", mg.dice, "vacaciones"))
        mg.pon("larga.txt", GUIA + b"\n## Eterna\n" + b"palabra " * 4000)
        dicho = mg.dice()
        self.assertIn("APARTADOS", dicho)
        self.assertIn("- Eterna (sigue 2)", dicho)
        self.assertLess(len(dicho), 2000)
        self.assertIn("Hay más sobre esto", mg.de_un_tablero("Eterna"))

    @CON_LECTOR
    def test_a_pdf_made_of_slides_with_the_words_stuck_together(self):
        mg.pon("guia.PDF", pdf("Las cuotas se controlan aqui PAGOS", "PAGOS CLIENTESPASO"))
        self.assertIn("PAGOS CLIENTESPASO", mg.de_un_tablero("Pagos Clientes"))

    def test_what_cannot_be_a_guide(self):
        self.cae("GUIA_TIPO", mg.pon, "guia.exe", b"MZ")
        self.cae("GUIA_VACIA", mg.pon, "guia.txt", b"  \n ")
        self.cae("GUIA_LARGA", mg.pon, "guia.txt", b"a" * (mg.CABEN + 1))
        self.assertIsNone(mg.panel())
        mg.pon("vieja.txt", "Cotización".encode("cp1252"))
        self.assertIn("Cotización", mg.dice())
        mg.quita()
        self.assertIsNone(mg.panel())


class ConElTableroTests(ConTablero):
    def test_it_comes_with_the_board_and_the_map_says_there_is_one(self):
        mg.pon("guia.md", GUIA)
        dicho = monday.dice(tablero="Obras en curso")
        self.assertIn("boardId 101", dicho)
        self.assertIn("Rellena el pago antes", dicho)
        self.assertIn("HAY UNA GUÍA", monday.dice("mapa"))
        self.assertIn("tres cotizaciones", monday.dice("guia", "compras"))
        self.assertEqual(monday.panel()["guia"]["nombre"], "guia.md")
        monday.olvida()
        self.assertTrue(mg.panel(), "la escribio la persona: no se va al desconectar")
        self.assertIsNone(monday.desde_ventana({"hace": "guia_fuera"}).get("guia"))
        self.assertTrue(lugar.MONDAY_GUIA.exists())
        vista.limpia()

    def test_two_instalments_with_the_same_name_are_told_apart(self):
        filas = self.api.enteros["101"]["items"]
        filas.append({"id": "10009", "name": "Hospital de Talca", "group": "g1", "celdas": {"pago": "Pendiente", "monto": "900000"}})
        dicho = self.cae("MONDAY_VARIAS", mt._la_tarea, monday._busca("101"), "Hospital de Talca")
        self.assertIn("[10001] (Estado: En curso, Pago: Facturado, Entrega: 2027-01-15, Monto: 4500000)", dicho)
        self.assertIn("[10009] (Pago: Pendiente, Monto: 900000)", dicho)


if __name__ == "__main__":
    unittest.main()
