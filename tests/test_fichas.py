"""Las fichas de «Conexiones»: que ningun programa se quede sin tipo, ni una herramienta sin su sitio."""
import re
import unittest
from pathlib import Path

from nucleo import fichas, llaves, programas, servidor
from tests.apoyo import casa_de_prueba

UI = Path(servidor.__file__).resolve().parent.parent / "ui"


class FichasTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_every_program_has_a_type_and_a_maker(self):
        ids = {p["id"] for p in programas.panel()["programas"]}
        self.assertEqual(set(fichas.TIPO), ids)
        self.assertEqual(set(fichas.CASA), ids)

    def test_every_tool_liv_knows_is_explained_in_spanish_or_shown_as_it_is(self):
        for p in programas.CONECTA:
            for h in fichas.herramientas(p, None, programas.clase):
                self.assertTrue(h["d"], h)
                self.assertIn(h["como"], ("lee", "cambia", "script", "nunca", "segun"))

    def test_once_connected_the_list_is_the_whole_one_and_the_unknown_waits_for_a_click(self):
        p = programas.POR_ID["monday"]
        visto = {h["n"]: h for h in fichas.herramientas(p, [["get_board_info", "Get a board."], ["cosa_nueva", "Does a new thing. And more."]], programas.clase)}
        self.assertEqual(visto["get_board_info"]["como"], "lee")
        self.assertEqual((visto["cosa_nueva"]["como"], visto["cosa_nueva"]["d"]), ("cambia", "Does a new thing"))

    def test_the_panel_never_carries_a_key(self):
        llaves.guarda("monday", token="secreto-de-prueba", puesta=True)
        self.assertNotIn("secreto-de-prueba", repr(programas.panel()))

    def test_the_logos_the_window_asks_for_are_served(self):
        guion = (UI / "conexiones.js").read_text(encoding="utf-8")
        logos = re.findall(r"(\w+):'(svg|png)'", guion[guion.index("const LOGOS"):guion.index("const SIGLAS")])
        self.assertGreaterEqual(len(logos), 13)
        for cual, tipo in logos:
            self.assertIn(f"/logo-{cual}.{tipo}", servidor.ARCHIVOS)
            self.assertTrue((UI / f"logo-{cual}.{tipo}").is_file())


if __name__ == "__main__":
    unittest.main()
