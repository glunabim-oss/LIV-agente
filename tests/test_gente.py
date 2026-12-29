"""Los contactos con lo suyo de otros sitios: proyectos, citas, reuniones, correos y notas. Sin red."""
import datetime as dt
import unittest

from nucleo import agenda, aprueba_acta, contactos, gente, lugar, proyectos, tareas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

AHORA = dt.datetime(2026, 12, 28, 9)


class GenteTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        contactos.pon("Luis Ortega", "luis@hidrotec.test", "Hidrotec")
        contactos.pon("Luis Pérez")
        contactos.pon("Ana")

    def ve(self, n=1):
        return next(c for c in gente.viste(contactos.panel(), AHORA)["contactos"] if c["n"] == n)

    def test_projects_where_the_person_is_and_those_of_the_company_are_told_apart(self):
        proyectos.pon("Hospital de Talca", "Salud Sur", gente=["Luis Ortega"])
        proyectos.pon("Nave", "HIDROTEC")
        proyectos.pon("Torre", "Otra")
        self.assertEqual([(p["nombre"], p["suyo"]) for p in self.ve()["proyectos"]], [("Hospital de Talca", True), ("Nave", False)])
        self.assertEqual(self.ve(2)["proyectos"], [], "sin empresa no se le cuelga nada")

    def test_only_the_whole_name_counts(self):
        hoy = dt.datetime.now()
        agenda.pon("Llamada con Luis Ortega", (hoy + dt.timedelta(days=1)).date().isoformat(), "10:00")
        agenda.pon("Comida con Luis y con Ana", (hoy + dt.timedelta(days=2)).date().isoformat(), "13:00")
        luis, otro, ana = gente.viste(contactos.panel(), hoy)["contactos"][-2], *(c for c in gente.viste(contactos.panel(), hoy)["contactos"] if c["n"] != 1)
        self.assertEqual([(c["titulo"], c["cuando"], c["hora"]) for c in luis["citas"]], [("Llamada con Luis Ortega", "mañana", "10:00")])
        self.assertEqual((otro["citas"], ana["citas"]), ([], []))

    def test_meetings_and_what_they_said_they_would_do(self):
        acta = {"resumen": "x", "asistentes": ["Luis Ortega (Hidrotec)", "Carmen"], "pendientes": [
            {"que": "Mandar las fichas", "quien": "Luis Ortega", "cuando": "2026-12-30"}, {"que": "Lo de antes", "quien": "Luis Ortega", "cuando": "2026-11-01"}, {"que": "Pagar", "quien": "Luis Pérez", "cuando": ""}]}
        lugar.guarda(lugar.REUNIONES, {"siguiente": 3, "reuniones": [{"id": 1, "titulo": "Obra", "cuando": 1798000000, "dura": 60, "audio": "", "estado": "lista", "acta": acta}, {"id": 2, "titulo": "Otra", "cuando": 1798000001, "dura": 1, "audio": ""}]})
        self.assertEqual(([r["titulo"] for r in self.ve()["reuniones"]], [q["que"] for q in self.ve()["quedo"]]), (["Obra"], ["Mandar las fichas"]), "lo que ya pasó de fecha no se da por pendiente")
        self.assertEqual([(q["que"], q["en"], q["reunion"], q["revisar"]) for q in self.ve(2)["quedo"]], [("Pagar", "Obra", 1, True)])
        aprueba_acta.aprueba(1)
        self.assertFalse(self.ve(2)["quedo"][0]["revisar"])
        tareas.cambia(busca="Pagar", hecha=True)
        self.assertEqual(self.ve(2)["quedo"], [], "lo que ya está hecho no se debe")

    def test_favourites_and_notes_are_kept_and_survive_an_edit(self):
        gente.desde_ventana({"n": 1, "favorito": True})
        gente.desde_ventana({"n": 1, "anota": "  Prefiere  que le llamen. "})
        d = gente.desde_ventana({"n": 1, "cambia": {"telefono": "600 111 222"}})
        luis = next(c for c in d["contactos"] if c["n"] == 1)
        self.assertEqual((luis["favorito"], luis["telefono"], [a["texto"] for a in luis["apuntes"]]), (True, "600 111 222", ["Prefiere que le llamen."]))
        gente.desde_ventana({"n": 1, "nota_quita": luis["apuntes"][0]["k"]})
        self.assertEqual((self.ve()["apuntes"], self.ve()["favorito"]), ([], True))
        for mal in ("   ", "a" * 601):
            with self.assertRaises(Fallo):
                gente.desde_ventana({"n": 1, "anota": mal})
        with self.assertRaises(Fallo):
            gente.desde_ventana({"n": 99, "favorito": True})

    def test_a_broken_file_does_not_break_the_panel(self):
        for malo in ("x", [1, {"id": 1}, {"id": 1, "cuando": True, "texto": "a"}, {"id": 2, "cuando": 1.0, "texto": ""}]):
            lugar.guarda(lugar.CONTACTOS, {"contactos": [{"id": 1, "nombre": "Ana Ruiz", "apuntes": malo, "favorito": "si"}]})
            self.assertEqual((self.ve()["apuntes"], self.ve()["favorito"]), ([], False))
