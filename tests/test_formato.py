"""Un correo con su formato (nucleo/formato.py): lo que escribio otra persona, deshecho en trozos conocidos.

Lo que se vigila: que de un HTML ajeno no pasa nada que la ventana pueda ejecutar o pedir por su
cuenta, que lo escondido no se ensena, que un enlace que engana lo dice, y que una firma de las
de verdad (tabla, logo, enlaces) llega entera.
"""
import json
import unittest

from nucleo import formato


def clases(trozos):
    for t in trozos:
        if not isinstance(t, str):
            yield t[0]
            yield from clases(t[1])


def dice(trozos):
    return formato._dice(trozos)


class FormatoTests(unittest.TestCase):
    def lee(self, fuente, metidas=None):
        return formato.lee(fuente, metidas)

    def test_a_signature_arrives_with_its_table_its_logo_and_its_links(self):
        visto = self.lee('<table border="0"><tr><td><img src="cid:Logo@X" width="130" height="52" alt="Hidrotec"></td><td>'
                         '<b><span style="color:#1F497D">Luis Ortega</span></b><br><span style="font-size:9pt">Jefe de obra</span>'
                         '<a href="mailto:luis@hidrotec.test?subject=x">luis@hidrotec.test</a></td></tr></table>', {"logo@x": 2})
        (tabla,) = visto["trozos"]
        logo, datos = tabla[1][0][1]
        self.assertEqual(logo[1], [["img", [], {"k": 2, "dice": "Hidrotec", "w": 130, "h": 52}]])
        self.assertEqual(datos[1], [["b", [["span", ["Luis Ortega"], {"color": "#1f497d"}]]], ["br", []],
                                    ["span", ["Jefe de obra"], {"talla": "chica"}], ["a", ["luis@hidrotec.test"], {"correo": "luis@hidrotec.test"}]])
        self.assertEqual(visto["usadas"], [2])

    def test_nothing_that_runs_or_that_the_window_does_not_know_gets_through(self):
        visto = self.lee('<style>*{}</style><script>alert(1)</script><p onclick="x()" class="y" id="z">Hola</p><form action="https://malo.test">'
                         '<input value="clave"><button>Enviar</button></form><iframe src="https://malo.test"></iframe><svg><text>s</text></svg>'
                         '<a href="javascript:alert(1)">pulsa</a><a href="data:text/html,x">y esto</a><img src="data:image/png;base64,AA">'
                         '<object data="x">o</object><marquee>corre</marquee><custom-x>raro</custom-x>')
        self.assertLessEqual(set(clases(visto["trozos"])), {"p", "br", "a", "span"})
        self.assertNotIn("a", set(clases(visto["trozos"])))
        texto = json.dumps(visto)
        for malo in ("alert", "script", "onclick", "malo.test", "clave", "data:", "Enviar"):
            self.assertNotIn(malo, texto)
        self.assertIn("corre", dice(visto["trozos"]))

    def test_what_is_hidden_from_sight_is_not_shown(self):
        visto = self.lee('<div style="display: none">uno</div><p style="font-size:0px">dos</p><span hidden>tres</span>'
                         '<div style="opacity:0"><b>cuatro</b></div><p>A la vista\u200b\u202e</p>')
        self.assertEqual(dice(visto["trozos"]), "A la vista")

    def test_letters_that_cannot_be_read_on_white_go_in_the_usual_colour(self):
        for color in ("white", "#fff", "#fefefe", "rgb(255,255,255)", "transparent", "url(x)", "expression(1)", "#0000", "var(--x)"):
            visto = self.lee(f'<span style="color:{color}">Pago a otra cuenta</span>')
            self.assertEqual(visto["trozos"], ["Pago a otra cuenta"], color)
        self.assertEqual(self.lee('<font color="red">Ojo</font>')["trozos"], [["span", ["Ojo"], {"color": "#ff0000"}]])

    def test_a_link_that_says_one_place_and_goes_to_another_says_so(self):
        visto = self.lee('<a href="https://malo.test/entra">www.banco.test</a><a href="https://www.banco.test/entra">banco.test</a>'
                         '<a href="https://x.test">Ver el plano</a>')
        malo, bueno, plano = visto["trozos"]
        self.assertEqual(malo[2]["ojo"], "malo.test")
        self.assertNotIn("ojo", bueno[2])
        self.assertNotIn("ojo", plano[2])
        self.assertEqual(visto["enlaces"], ["https://malo.test/entra", "https://www.banco.test/entra", "https://x.test"])

    def test_images_on_the_internet_are_counted_and_never_carry_their_address(self):
        visto = self.lee('<p>Hola</p><img src="https://acme.test/logo.png" width="200" alt="Acme"><img src="https://rastro.test/p.gif?ana" width="1" height="1">'
                         '<img src="//acme.test/x.png"><img src="file:///c:/x.png">')
        self.assertEqual(visto["remotas"], [{"va": "https://acme.test/logo.png", "w": 200, "h": 0}])
        self.assertNotIn("acme.test", json.dumps(visto["trozos"]))

    def test_the_metres_of_blank_paragraphs_are_folded(self):
        visto = self.lee("<p>Hola</p>" + "<p>&nbsp;</p>" * 12 + "<p>Adiós</p>" + "<p>&nbsp;</p>" * 12)
        self.assertEqual([t if isinstance(t, str) else t[0] for t in visto["trozos"]], ["p", "br", "p"])

    def test_broken_html_is_shown_as_far_as_it_goes(self):
        self.assertEqual(dice(self.lee("<p>Uno<p>Dos<ul><li>a<li>b</ul></b></table>Tres")["trozos"]), "UnoDosabTres")
        self.assertEqual(self.lee("<table><tr><td>a<td>b<tr><td>c</table>")["trozos"],
                         [["table", [["tr", [["td", ["a"]], ["td", ["b"]]]], ["tr", [["td", ["c"]]]]]]])
        self.assertIsNone(self.lee("<p>&nbsp;</p><style>x</style>"))
        self.assertIsNone(self.lee(""))

    def test_a_huge_one_is_cut_and_says_so(self):
        visto = self.lee("<p>x</p>" * 9000)
        self.assertTrue(visto["cortado"])
        self.assertLessEqual(len(visto["trozos"]), formato.TROZOS)
        self.assertTrue(self.lee("<p>" + "palabra " * 20000 + "</p>")["cortado"])
        hondo = self.lee("<div>" * 3000 + "fondo" + "</div>" * 3000)
        self.assertEqual(dice(hondo["trozos"]), "fondo")
        json.dumps(hondo)                          # y se puede mandar a la ventana


if __name__ == "__main__":
    unittest.main()
