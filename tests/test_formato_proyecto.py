"""Un proyecto con ID se escribe siempre igual: «ID-0201 EDIFICIO LOS AROMOS», venga de donde venga."""
import unittest

from nucleo import cartera, cuaderno, lugar, obra_chats, proyectos, tareas, trabajos, vinculos
from tests.apoyo import casa_de_prueba


class FormatoTests(unittest.TestCase):
    def setUp(self):
        self.casa = casa_de_prueba(self)

    def viejo(self, nombre, codigo="", **mas):
        """Uno apuntado antes de que existiera el formato."""
        todo = proyectos._todo()
        p = {"id": todo["siguiente"], "nombre": nombre, "codigo": codigo, "cliente": "", "nota": "", "estado": "activo", "entrega": "", "carpeta": "",
             "gente": [], "bitacora": [], "creado": 1000.0 + todo["siguiente"], **mas}
        lugar.guarda(lugar.PROYECTOS, {"siguiente": p["id"] + 1, "proyectos": [*todo["proyectos"], p]})
        return p["id"]

    def nombres(self):
        return [p["nombre"] for p in proyectos._todo()["proyectos"]]

    def test_the_id_goes_first_and_the_name_in_capitals(self):
        for nombre, codigo, queda in (
                ("Edificio Los Aromos", "ID-0201", "ID-0201 EDIFICIO LOS AROMOS"),
                ("ID-0202 Ampliación bodega", "", "ID-0202 AMPLIACIÓN BODEGA"),
                ("id 0202: Torre Ñuñoa", "ID-0202", "ID-0202 TORRE ÑUÑOA"),
                ("ID_0203_Mercado", "", "ID-0203 MERCADO"),
                ('ID-0203 "Mercado del Lago"', "", "ID-0203 MERCADO DEL LAGO"),
                ("ID-0203 MERCADO", "ID-0203", "ID-0203 MERCADO")):
            self.assertEqual(proyectos.formato(nombre, codigo), queda)
            self.assertEqual(proyectos.formato(queda, codigo), queda)
        for nombre, codigo in (("Torre Norte", ""), ("Torre Norte", "P-014"), ("Ideal 3", ""), ("ID-0203", ""), ("ID-0203", "ID-0203")):
            self.assertEqual(proyectos.formato(nombre, codigo), nombre)

    def test_a_new_one_and_a_changed_one_take_it(self):
        proyectos.pon("Torre Norte", codigo="ID-0014")
        proyectos.cambia(1, nombre="Torre Norte 2")
        self.assertEqual(self.nombres(), ["ID-0014 TORRE NORTE 2"])
        proyectos.cambia(1, codigo="ID-0015")
        self.assertEqual(self.nombres(), ["ID-0015 TORRE NORTE 2"])
        self.assertNotIn("(ID-0015)", proyectos.ficha(1))

    def test_the_ones_already_there_change_with_their_tasks_and_dates(self):
        n = self.viejo("Edificio Los Aromos", "ID-0201")
        self.viejo("Torre Norte")
        tareas.pon("Revisar ductos", proyecto="Edificio Los Aromos")
        antes = dict(proyectos._ULTIMO)
        self.assertEqual(proyectos.da_formato(), 1)
        self.assertEqual(self.nombres(), ["ID-0201 EDIFICIO LOS AROMOS", "Torre Norte"])
        self.assertEqual(tareas._todo()["tareas"][0]["proyecto"], "ID-0201 EDIFICIO LOS AROMOS")
        self.assertEqual(len(proyectos._reparto(proyectos._todo()["proyectos"])[n]), 1)
        self.assertEqual((proyectos.da_formato(), proyectos._ULTIMO), (0, antes))

    def test_it_is_still_found_by_its_name_alone(self):
        proyectos.pon("Edificio Los Aromos", codigo="ID-0201")
        proyectos.pon("Edificio Los Aromos etapa 2", codigo="ID-0169")
        for dicho in ("Edificio Los Aromos", "el proyecto edificio los aromos", "ID-0201", "id-0201 edificio los aromos"):
            self.assertEqual(proyectos._halla(proyectos._todo(), dicho)["id"], 1, dicho)
        self.assertEqual(proyectos.de_texto("RE: Edificio Los Aromos - plano"), 1)
        self.assertEqual(proyectos.con_id("Edificio Los Aromos"), ("ID-0201 EDIFICIO LOS AROMOS", "ID-0201"))
        self.assertIn("cuaderno", cuaderno.avisa("qué sabemos de Edificio Los Aromos", set()) or "cuaderno")

    def test_the_folder_of_a_chat_that_was_already_there_is_still_the_same(self):
        n = self.viejo("Edificio Los Aromos", "ID-0201")
        carpeta = trabajos.carpeta_nueva("ID-0201 Edificio Los Aromos", 0)
        proyectos.da_formato()
        lo = obra_chats.por_poner({"carpetas": [{"id": carpeta, "nombre": "ID-0201 Edificio Los Aromos"}]})
        self.assertEqual([(c["nombre"], c["de"]) for c in lo["carpetas"]], [("ID-0201 EDIFICIO LOS AROMOS", str(n))])
        self.assertEqual(lo["obras"], [])

    def test_monday_ones_look_the_same_and_match_with_or_without_the_id(self):
        from unittest import mock
        m = lambda i, nombre, codigo="": {"id": i, "nombre": nombre, "codigo": codigo, "cliente": "", "hecho": False, "estado": "", "grupo": "", "dia": "", "url": ""}  # noqa: E731
        proyectos.pon("Torre Norte", codigo="ID-0014")
        with mock.patch.object(vinculos.monday_proyectos, "lista", lambda: [m("1", "Torre Norte"), m("2", "Nave Hidrotec", "ID-0021")]):
            self.assertEqual([(o["nombre"], o["como"], bool(o["p"]), bool(o["m"])) for o in vinculos.obras()],
                             [("ID-0014 TORRE NORTE", "nombre", True, True), ("ID-0021 NAVE HIDROTEC", "", False, True)])
            self.assertEqual(cartera._como_uno(vinculos.obras()[0])["nombre"], "ID-0014 TORRE NORTE")

    def test_the_id_of_a_confirmed_one_comes_from_monday(self):
        from unittest import mock
        self.viejo("Torre Norte")
        o = {"p": proyectos._todo()["proyectos"][0], "m": {}, "como": "confirmado", "codigo": "ID-0014"}
        with mock.patch.object(vinculos, "obras", lambda: [o]):
            proyectos.da_formato()
        self.assertEqual([(p["nombre"], p["codigo"]) for p in proyectos._todo()["proyectos"]], [("ID-0014 TORRE NORTE", "ID-0014")])


if __name__ == "__main__":
    unittest.main()
