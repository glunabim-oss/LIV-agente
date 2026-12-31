"""Lo trabajado en cada proyecto: sus chats, los archivos que salieron en ellos y sus reuniones, sin adivinar."""
import unittest

from nucleo import cartera, encargos, herramientas, hilo, hoja, informes, manejo, monday_proyectos, obra_chats, procesa_reunion, proyectos, reunion, trabajos, vinculos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from unittest import mock

DE_MONDAY = {"id": "9001", "nombre": "Clínica Sur", "cliente": "Salud Sur", "codigo": "ID-031", "hecho": False, "suyo": None}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        proyectos.pon("Torre Norte", codigo="ID-014", cliente="Inmobiliaria Sur")
        proyectos.pon("Nave Hidrotec", codigo="ID-021")
        self.torre = proyectos.uno("Torre Norte")["id"]
        self.chat = trabajos.nuevo("agrupa los artefactos del plano")["id"]
        antes = hilo.en()
        hilo.entra(self.chat)
        self.addCleanup(hilo.entra, antes)

    def falla(self, codigo, f, *a):
        with self.assertRaises(Fallo) as c:
            f(*a)
        self.assertEqual(c.exception.code, codigo)
        return str(c.exception)

    def carpetas(self):
        return [c["nombre"] for c in trabajos._todo()["carpetas"]]

    def de(self, chat):
        todo = trabajos._todo()
        cual = trabajos.fila(chat).get("carpeta")
        return next((c["nombre"] for c in todo["carpetas"] if c["id"] == cual), "")

    def ficha(self):
        return cartera.viste(proyectos.panel(self.torre, "clic"))["ficha"]

    def obra(self, nombre):
        obras = vinculos.obras()
        return next(o for o in obras if o["nombre"] == nombre), obras


class OrdenarTests(Caso):
    def test_this_chat_goes_to_the_folder_of_its_project_with_id_and_name(self):
        dicho = obra_chats.usa({"proyecto": "ID-014"})
        self.assertEqual((self.carpetas(), self.de(self.chat)), (["ID-014 TORRE NORTE"], "ID-014 TORRE NORTE"))
        self.assertIn("ficha del proyecto", dicho)
        self.assertIn("ya estaba", obra_chats.usa({"proyecto": "torre norte"}))
        self.assertEqual(self.carpetas(), ["ID-014 TORRE NORTE"], "la misma, no otra")

    def test_it_costs_nothing_and_asks_no_permission(self):
        h = next(h for h in herramientas.CATALOGO if h.nombre == "ordenar_chats")
        self.assertFalse(h.permiso)
        self.assertEqual([h.recela(a) for a in ({"proyecto": "ID-014"}, {"carpeta": "Pruebas"})], [False, True])
        self.assertNotIn("ordenar_chats", encargos.PUEDE)

    def test_a_folder_made_by_hand_is_recognised_by_its_id(self):
        mano = trabajos.carpeta_nueva("ID-014 Torre N. (cálculo)")
        obra_chats.usa({"proyecto": "Torre Norte"})
        self.assertEqual((len(self.carpetas()), trabajos.fila(self.chat)["carpeta"]), (1, mano))

    def test_a_project_that_is_only_in_monday_works_too(self):
        with mock.patch.object(monday_proyectos, "lista", return_value=[DE_MONDAY]):
            obra_chats.usa({"proyecto": "clinica sur"})
            o, obras = self.obra("ID-031 CLÍNICA SUR")
            self.assertEqual([c["id"] for c in obra_chats.vista(o, obras)["chats"]], [self.chat])
        self.assertEqual(self.de(self.chat), "ID-031 CLÍNICA SUR")

    def test_nothing_is_guessed(self):
        proyectos.pon("Torre Norte, piso 2", codigo="ID-015")
        self.assertIn("ID-015", self.falla("CHATS_VARIOS", obra_chats.usa, {"proyecto": "torre"}))
        self.assertIn("apuntar_proyecto", self.falla("CHATS_SIN_PROYECTO", obra_chats.usa, {"proyecto": "ID-099 Loteo Norte"}))
        self.falla("CHATS_QUE", obra_chats.usa, {})
        self.assertEqual((self.carpetas(), self.de(self.chat)), ([], ""))

    def test_a_plain_folder_and_a_title(self):
        obra_chats.usa({"carpeta": "Pruebas", "titulo": "Artefactos en un bloque"})
        self.assertEqual((self.de(self.chat), trabajos.fila(self.chat)["titulo"]), ("Pruebas", "Artefactos en un bloque"))
        obra_chats.usa({"chat": "artefactos", "proyecto": "Nave Hidrotec"})
        self.assertEqual(self.de(self.chat), "ID-021 NAVE HIDROTEC")

    def test_outside_a_chat_it_says_so(self):
        hilo.entra("")
        self.assertIn("anotar_proyecto", self.falla("CHATS_NO_ES", obra_chats.usa, {"proyecto": "Torre Norte"}))

    def test_the_mouse_is_never_offered_for_livs_own_window(self):
        self.assertIn("ordenar_chats", self.falla("MANEJO_MIA", manejo.tarea_de, {"tarea": "En el panel de LIV, pulsa + Carpeta y mueve el chat"}))
        self.assertTrue(manejo.tarea_de({"tarea": "Exporta el plano a PDF desde el visor"}))


class FichaTests(Caso):
    def test_the_page_shows_the_chats_and_their_files_without_paths(self):
        obra_chats.usa({"proyecto": "Torre Norte"})
        informes.leido(r"C:\Users\alguien\OneDrive\Torre\caudales.xlsx")
        t = self.ficha()["trabajado"]
        self.assertEqual(([c["id"] for c in t["chats"]], t["total"]), ([self.chat], 1))
        self.assertEqual([(a["nombre"], a["hecho"], a["chat"]) for a in t["archivos"]], [("caudales.xlsx", False, self.chat)])
        self.assertNotIn("alguien", str(t))
        self.assertIn("agrupa", obra_chats.dice("Torre Norte").lower())

    def test_each_chat_says_how_it_was_left(self):
        obra_chats.usa({"proyecto": "Torre Norte"})
        o, obras = self.obra("ID-014 TORRE NORTE")
        self.assertEqual(obra_chats.vista(o, obras)["chats"][0]["avance"], "", "sin nada hecho, nada se dice")
        turnos = {"a": hoja.Turno("a", eventos=[{"t": "texto", "d": "**Hecho**: 12 bloques nuevos."}]), "b": hoja.Turno("b", eventos=[{"t": "nota", "d": "Parado."}])}
        with mock.patch.object(hoja, "lee", return_value=(turnos, None)):
            self.assertEqual(obra_chats.vista(o, obras)["chats"][0]["avance"], "Hecho: 12 bloques nuevos.")

    def test_other_projects_do_not_get_it(self):
        obra_chats.usa({"proyecto": "Torre Norte"})
        o, obras = self.obra("ID-021 NAVE HIDROTEC")
        self.assertEqual(obra_chats.vista(o, obras)["chats"], [])

    def test_the_window_offers_the_projects_without_a_folder(self):
        lo = {"carpetas": [], "chats": []}
        self.assertEqual([o["nombre"] for o in obra_chats.por_poner(lo)["obras"]], ["ID-014 TORRE NORTE", "ID-021 NAVE HIDROTEC"])
        x = obra_chats.a_proyecto(str(self.torre), self.chat)
        self.assertEqual((x["id"], self.de(self.chat)), (self.chat, "ID-014 TORRE NORTE"))
        self.assertEqual(obra_chats.a_proyecto(str(self.torre))["carpeta"], x["carpeta"])
        self.falla("PROYECTO_NADA", obra_chats.a_proyecto, "77", self.chat)


ACTA = {"resumen": "Se revisó la enfriadora.", "asistentes": ["Marta"], "temas": [], "acuerdos": [], "pendientes": [], "dudas": []}


class ReunionTests(Caso):
    def test_the_project_is_found_in_the_minutes_only_when_there_is_one(self):
        cual = lambda titulo, **a: procesa_reunion._de_cual(titulo, {**ACTA, **a})                      # noqa: E731
        self.assertEqual(cual("Coordinación de la Torre Norte"), self.torre)
        self.assertEqual(cual("Coordinación", resumen="Se revisó la Torre Norte con el cliente."), self.torre)
        self.assertEqual(cual("Coordinación", temas=[{"tema": "ID-014", "dicho": "Va bien."}]), self.torre)
        self.assertEqual(cual("Coordinación", resumen="Se vio la Torre Norte y la Nave Hidrotec."), 0)
        self.assertEqual(cual("Coordinación"), 0)

    def test_it_says_where_the_summary_went_or_asks(self):
        self.assertIn("ficha de «ID-014 TORRE NORTE»", procesa_reunion._donde({"proyecto": self.torre}))
        self.assertIn("elígelo", procesa_reunion._donde({"proyecto": 0}))

    def _reunion(self, n, proyecto):
        todo = reunion.lee()
        todo["reuniones"].append({"id": n, "titulo": "Visita", "cuando": 1_798_000_000.0, "proyecto": proyecto, "estado": "lista", "texto": True, "acta": ACTA})
        reunion.guarda(todo)

    def test_it_is_an_event_of_the_project_with_its_day_and_follows_it(self):
        proyectos.anota("Torre Norte", "El cliente aprobó el cambio.")
        self._reunion(3, self.torre)
        f = self.ficha()
        suya = [a for a in f["bitacora"] if a.get("reunion")]
        self.assertEqual((len(f["bitacora"]), f["notas"], suya[0]["reunion"], suya[0]["titulo"]), (2, 2, 3, "Visita"))
        self.assertTrue(suya[0]["cuando"])
        self.assertIn("Se revisó la enfriadora. Con Marta. Acta sin revisar", suya[0]["texto"])
        self.assertEqual(f["bitacora"], sorted(f["bitacora"], key=lambda a: a["t"], reverse=True))
        # A Claude, que lo pregunta en la ficha, no le llega lo dicho en ella: es de otros.
        self.assertIn("n.º 3", obra_chats.dice("Torre Norte"))
        self.assertNotIn("enfriadora", obra_chats.dice("Torre Norte"))
        todo = reunion.lee()
        todo["reuniones"].clear()
        reunion.guarda(todo)
        self.assertFalse([a for a in self.ficha()["bitacora"] if a.get("reunion")], "borrada, no queda nada suyo")


if __name__ == "__main__":
    unittest.main()
