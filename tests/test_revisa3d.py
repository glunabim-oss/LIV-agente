"""Lo que un modelo tiene mal como conjunto: piezas en el aire, enterradas, repetidas, en el mismo plano, y las medidas de la ficha."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from nucleo import habilidades, revisa3d, sketchup_mcp as su
from nucleo.errores import Fallo


def caja(nombre, medidas, en, color="#888888", **mas):
    return {"nombre": nombre, "forma": "caja", "medidas": medidas, "en": en, "color": color, **mas}


CUERPO = caja("cuerpo", [400, 300, 700], [0, 0, 0], "#ffffff")


def mira(*piezas, cotas=None):
    return revisa3d.mira(su._colores(su.equipo("Equipo", list(piezas))["piezas"]), cotas)


def ve(*piezas):
    return [(a["que"], a["pieza"]) for a in mira(*piezas)["avisos"]]


class ConjuntoTests(unittest.TestCase):
    def test_a_piece_in_the_air_says_how_far_from_what_and_where(self):
        a, = mira(CUERPO, caja("rejilla", [100, 10, 50], [100, -30, 100]))["avisos"]
        self.assertEqual((a["que"], a["dice"]), ("suelta", "«rejilla» no toca el resto: queda a 20 mm de «cuerpo», por delante."))
        for en, donde in (([410, 0, 0], "a la derecha"), ([-20, 0, 0], "a la izquierda"), ([0, 0, 710], "por encima"), ([0, 0, -20], "por debajo"), ([0, 310, 0], "por detrás")):
            self.assertIn(f"a 10 mm de «cuerpo», {donde}.", mira(CUERPO, caja("taco", [10, 10, 10], en))["avisos"][0]["dice"])

    def test_what_touches_in_any_way_is_not_in_the_air(self):
        for pieza in (caja("apoyada", [50, 50, 50], [0, 0, 700]), caja("de canto", [50, 50, 50], [400, 300, 0]),
                      caja("que cruza", [900, 10, 10], [-100, 100, 100]), {"nombre": "bola", "forma": "esfera", "diametro": 50, "en": [200, 150, 725]},
                      {"nombre": "tubo", "forma": "tuberia", "diametro": 20, "recorrido": [[200, 150, 600], [200, 150, 900], [500, 150, 900]]}):
            self.assertEqual(ve(CUERPO, pieza), [], pieza["nombre"])
        # Dos barras cruzadas, que solo se tocan arista con arista.
        self.assertEqual(ve(caja("una", [500, 10, 10], [0, 0, 0]), {**caja("otra", [10, 500, 10], [250, -200, 10])}), [])

    def test_pieces_that_reach_the_body_through_others_are_held(self):
        self.assertEqual(ve(CUERPO, caja("brazo", [200, 20, 20], [400, 100, 100]), caja("mando", [20, 60, 60], [600, 80, 80])), [])
        a, = mira(CUERPO, caja("brazo", [200, 20, 20], [430, 100, 100]), caja("mando", [20, 60, 60], [630, 80, 80]))["avisos"][:1]
        self.assertIn("junto con «mando»", a["dice"])

    def test_copies_are_counted_together(self):
        a, = mira(CUERPO, caja("pata", [30, 30, 100], [0, 0, -120], repite=[{"veces": 2, "paso": [370, 0, 0]}, {"veces": 2, "paso": [0, 270, 0]}]))["avisos"]
        self.assertTrue(a["dice"].startswith("4 de «pata» no tocan el resto: queda a 20 mm"), a["dice"])

    def test_a_buried_piece_says_which_way_is_shortest(self):
        a, = mira(CUERPO, caja("pantalla", [80, 5, 40], [100, 4, 300], "#111111"))["avisos"]
        self.assertEqual((a["que"], a["dice"]), ("enterrada", "«pantalla» está entera dentro de «cuerpo» y no se ve."))
        self.assertIn("por delante: 4 mm", a["haz"])

    def test_what_is_inside_but_can_be_seen_is_not_buried(self):
        self.assertEqual(ve({**CUERPO, "opacidad": 0.3}, caja("llama", [80, 5, 40], [100, 4, 300])), [], "por un vidrio se ve")
        marco = caja("marco", [1200, 40, 600], [0, 0, 0], "#dddddd", eje="y", grosor=30)
        lama = {"nombre": "lama", "forma": "prisma", "eje": "x", "largo": 1144, "perfil": [[5, 0], [35, 4], [35, 5], [5, 1]], "en": [28, 0, 40], "repite": {"veces": 80, "paso": [0, 0, 6]}}
        self.assertEqual(ve(marco, lama), [], "las puntas van metidas en el marco y el resto se ve")

    def test_two_faces_in_the_same_plane_flicker_only_if_seen_and_of_another_colour(self):
        rojo = caja("placa", [60, 20, 60], [200, 0, 500], "#ff0000")
        a, = mira(CUERPO, rojo)["avisos"]
        self.assertEqual((a["que"], a["dice"]), ("mismo plano", "«cuerpo» y «placa» comparten cara en el mismo plano (36 cm²): en SketchUp parpadean."))
        self.assertEqual(ve(CUERPO, {**rojo, "en": [200, -1, 500]}), [])
        self.assertEqual(ve(CUERPO, caja("zócalo", [60, 20, 60], [200, 100, 0], "#ff0000")), [("enterrada", "zócalo")], "apoyadas en el suelo no se ven")
        self.assertEqual(ve(CUERPO, caja("al lado", [100, 300, 700], [400, 0, 0], "#ff0000")), [], "en el mismo plano, pero una junto a otra")

    def test_the_same_piece_twice(self):
        self.assertIn(("repetida", "copia"), ve(CUERPO, caja("asa", [50, 20, 20], [0, -20, 0]), caja("copia", [50, 20, 20], [0, -20, 0])))

    def test_a_text_rests_on_what_it_is_written_on(self):
        texto = {"nombre": "marca", "forma": "texto", "texto": "MARCA", "alto": 20, "relieve": 3, "cara": "frente", "color": "#000000"}
        self.assertEqual(ve(CUERPO, {**texto, "en": [200, 0, 300]}), [])
        self.assertEqual(ve(CUERPO, {**texto, "en": [200, -8, 300]}), [("suelta", "marca")])
        self.assertEqual(ve(CUERPO, {**texto, "en": [200, 5, 300]}), [("enterrada", "marca")])
        self.assertEqual(ve(CUERPO, {**texto, "cara": "arriba", "en": [200, 150, 700]}), [])

    def test_the_example_of_the_guide_is_clean(self):
        self.assertEqual(ve(*json.loads(re.search(r"```json\n(.*?)```", habilidades.carga("modelar-equipo"), re.S)[1])), [])

    def test_too_much_detail_is_said_and_does_not_hang(self):
        visto = mira(*[{"nombre": f"t{k}", "forma": "torno", "perfil": [[20 + k * 3 + (j % 2), j * 5] for j in range(60)], "en": [0, 0, 0]} for k in range(12)])
        self.assertFalse(visto["entera"])
        self.assertIn("demasiado detalle", su.revisado(visto)["ojo"])


class CotasTests(unittest.TestCase):
    def setUp(self):
        casa = tempfile.TemporaryDirectory()
        self.addCleanup(casa.cleanup)
        self.buzon = Path(casa.name)

    def boceto(self, piezas, base=None, **mas):
        return su.boceto("Caldera", piezas, base, buzon=self.buzon, **mas)[0]

    def falla(self, cotas, dice):
        with self.assertRaises(Fallo) as fallo:
            self.boceto([CUERPO], cotas=cotas)
        self.assertEqual(fallo.exception.code, "SKETCHUP_COTA")
        self.assertIn(dice, str(fallo.exception))

    def test_the_datasheet_is_checked_against_the_model(self):
        tubo = {"nombre": "ida", "forma": "cilindro", "diametro": 28, "largo": 40, "en": [65, 150, -40]}
        cotas = [{"que": "Ancho", "mm": 400, "eje": "x", "de": "manual, p. 12"}, {"que": "Alto del cuerpo", "mm": 720, "eje": "z", "piezas": ["cuerpo"]},
                 {"que": "Ida desde la izquierda", "mm": 65, "eje": "x", "centro": "ida", "desde": ["cuerpo"]},
                 {"que": "Ida desde la derecha", "mm": 335, "eje": "x", "centro": "ida", "desde": "cuerpo", "lado": "fin"}]
        d = self.boceto([CUERPO, tubo], cotas=cotas)
        self.assertEqual(d["revision"]["cotas"], ["Alto del cuerpo: la ficha dice 720 mm y el modelo mide 700 mm"])
        r = su.resumen(d["boceto"], self.buzon)
        self.assertEqual([(c["hay"], c["bien"]) for c in r["cotas"]], [(400, True), (700, False), (65, True), (335, True)])
        # Al corregir siguen las de antes, sin repetirlas.
        e = self.boceto([{"nombre": "cuerpo", "medidas": [400, 300, 720]}], d["boceto"])
        self.assertEqual(e["revision"]["cotas"], "cuadran las 4 de la ficha")
        self.assertEqual(len(su.resumen(self.boceto([], e["boceto"], quita=["ida"])["boceto"], self.buzon)["cotas"]), 2, "las de una pieza que ya no está se van con ella")

    def test_a_hair_is_not_an_error_and_a_real_difference_is(self):
        for mm, bien in ((400.9, True), (402.5, False)):
            self.assertEqual(mira(CUERPO, cotas=[{"que": "a", "mm": mm, "eje": "x"}])["cotas"][0]["bien"], bien)

    def test_without_any_it_asks_for_them(self):
        self.assertIn("pon en `cotas`", self.boceto([CUERPO])["revision"]["cotas"])

    def test_a_badly_said_one_is_refused(self):
        self.falla("ancho 400", "`cotas` son hasta")
        self.falla([{"mm": 400, "eje": "x"}], "dice en `que`")
        self.falla([{"que": "ancho", "mm": 400, "eje": "ancho"}], "necesita su `eje`")
        self.falla([{"que": "ancho", "mm": 400, "eje": "x", "piezas": ["carcasa"]}], "no hay ninguna pieza que se llame así")
        self.falla([{"que": "ida", "mm": 40, "eje": "x", "centro": "ida"}], "«ida»")


if __name__ == "__main__":
    unittest.main()
