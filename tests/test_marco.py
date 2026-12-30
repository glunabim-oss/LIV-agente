"""El marco de los paneles: buscar en lo que hay en este PC, Monday por áreas y la semana de la agenda. Nada de esto gasta."""
import datetime as dt
import re
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agenda, busca, contactos, escenas, lugar, monday, monday_areas, monday_proyectos, monday_reglas, monday_sistema, proyectos, tareas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

LUNES = dt.date(2026, 12, 28)


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)


def tablero(n, nombre, carpeta="", espacio="Empresa"):
    return {"id": str(n), "nombre": nombre, "carpeta": carpeta, "espacio": espacio, "cuantas": 4, "url": f"https://estudio.monday.com/boards/{n}"}


def apartado(t, area, es=""):
    return {"t": t, "area": area, "es": es, "columnas": [], "enlaza": [], "sub": [], "con": [], "reglas": []}


class AreasTests(Caso):
    def monta(self, tableros, apartados):
        def suyos(t):
            return [a for a in apartados if a["t"] in (t["nombre"], t.get("carpeta"))]
        for sitio, nombre, da in ((monday, "_tableros", lambda: tableros), (monday_sistema, "_apartados", lambda: apartados), (monday_reglas, "apartados", suyos),
                                  (monday, "_estado", lambda: {"tableros": [{"id": "2", "atrasadas": 3}]})):
            parche = mock.patch.object(sitio, nombre, side_effect=da if nombre == "apartados" else None, **({} if nombre == "apartados" else {"return_value": da()}))
            parche.start()
            self.addCleanup(parche.stop)
        return monday_areas.areas()

    def test_each_board_goes_to_the_area_its_guide_says_in_the_order_of_the_guide(self):
        van = self.monta([tablero(2, "Pagos"), tablero(1, "Cartera"), tablero(3, "Torre Norte", "En desarrollo"), tablero(4, "Clínica Sur", "En desarrollo")],
                         [apartado("Cartera", "Comercial"), apartado("Panel comercial", "Comercial", "panel"), apartado("Pagos", "Finanzas"),
                          apartado("En desarrollo", "Operaciones", "carpeta")])
        self.assertEqual([a["n"] for a in van], ["Comercial", "Finanzas", "Operaciones"])
        self.assertEqual([(f["n"], f["es"]) for f in van[0]["filas"]], [("Cartera", ""), ("Panel comercial", "panel")])
        self.assertEqual(van[1]["filas"][0]["tableros"][0]["tarde"], 3)
        self.assertEqual([t["n"] for t in van[2]["filas"][0]["tableros"]], ["Torre Norte", "Clínica Sur"], "una carpeta es una fila")

    def test_without_a_guide_the_folder_or_the_space_decide_and_what_is_unknown_is_not_guessed(self):
        van = self.monta([tablero(1, "Cobros", "02 Finanzas"), tablero(2, "Obras", "", "Operaciones"), tablero(3, "Ideas para la web")], [])
        self.assertEqual({a["n"]: [f["n"] for f in a["filas"]] for a in van}, {"Finanzas": ["Cobros"], "Operaciones": ["Obras"], "Otros tableros": ["Ideas para la web"]})

    def test_automation_boards_are_hidden_and_the_person_decides(self):
        hay = [tablero(1, "Cartera", "Comercial"), tablero(2, "W1. Crea pago", "02 Finanzas"), tablero(3, "WF / De leads a CRM", "Comercial"), tablero(4, "W de Wolfram", "Comercial")]
        lee = lambda: [f["n"] for a in monday_areas.areas() for f in a["filas"]]          # noqa: E731
        self.monta(hay, [])
        self.assertEqual(sorted(lee()), ["Cartera", "W de Wolfram"])
        self.assertEqual(monday_areas.panel()["ocultos"], 2)
        self.assertEqual(monday_areas.donde()["2"], {"area": "Finanzas", "de": ""}, "de los ocultos tambien se sabe, para elegirlos")
        monday.desde_ventana({"hace": "oculta", "tablero": "2", "si": False})
        monday.desde_ventana({"hace": "oculta", "tablero": "1", "si": True})
        self.assertEqual(sorted(lee()), ["W de Wolfram", "W1. Crea pago"])
        with self.assertRaises(Fallo):
            monday.desde_ventana({"hace": "oculta", "tablero": "99", "si": True})

    def test_my_work_is_only_mine_most_urgent_first_and_says_when_it_does_not_know_who_i_am(self):
        base = {"t": "1", "tablero": "Obras", "estado": "", "url": ""}
        hay = [{**base, "id": "1", "nombre": "Luego", "quien": "Ana Ruiz", "dia": "2027-01-09", "tarde": 0}, {**base, "id": "2", "nombre": "De otro", "quien": "Mariana Ruiz", "dia": "", "tarde": 9},
               {**base, "id": "3", "nombre": "Ya", "quien": "Luis Ortega, ana ruiz", "dia": "2026-12-01", "tarde": 5}]
        with mock.patch.object(monday, "_con_dueno", return_value=hay), mock.patch.object(monday, "_mapa", return_value={"yo": "Ana Ruiz"}):
            self.assertEqual([t["nombre"] for t in monday_areas.mio()["tareas"]], ["Ya", "Luego"])
        with mock.patch.object(monday, "_con_dueno", return_value=hay), mock.patch.object(monday, "_mapa", return_value={}):
            self.assertEqual(monday_areas.mio(), {"yo": "", "total": 0, "tareas": []})

    def test_its_dashboards_open_only_on_its_own_monday(self):
        with mock.patch.object(monday, "_tableros", return_value=[tablero(1, "Obras")]):
            self.assertEqual(monday_areas.raiz(), "https://estudio.monday.com")
        with mock.patch.object(monday, "_tableros", return_value=[]):
            self.assertEqual(monday_areas.raiz(), "")


class BuscaTests(Caso):
    def test_it_finds_by_any_word_without_accents_and_the_name_weighs_more(self):
        proyectos.pon("Clínica Sur", cliente="Salud Sur")
        contactos.pon("Ángel Díaz", "angel@prueba.test", "Clínica Sur")
        tareas.pon("Llamar a la clinica")
        agenda.pon("Visita", "2099-01-05", "10:00", donde="Clínica Sur")
        self.assertEqual([(x["que"], x["t"]) for x in busca.busca("CLINICA")][:2], [("proyecto", "Clínica Sur"), ("tarea", "Llamar a la clinica")])
        self.assertIn("contacto", [x["que"] for x in busca.busca("clínica")])
        self.assertEqual([x["t"] for x in busca.busca("díaz clínica")], ["Ángel Díaz"])

    def test_nothing_or_one_letter_finds_nothing_and_a_part_that_fails_does_not_take_the_rest_down(self):
        proyectos.pon("Torre Norte")
        self.assertEqual((busca.busca(""), busca.busca("t"), busca.busca(None)), ([], [], []))
        with mock.patch.object(contactos, "_todo", side_effect=OSError):
            self.assertEqual([x["t"] for x in escenas.datos({"cual": "busca", "texto": "torre"})["hay"]], ["Torre Norte"])


class SemanaTests(Caso):
    def test_the_week_goes_from_monday_to_sunday_and_a_long_event_is_on_each_of_its_days(self):
        ahora = dt.datetime(2026, 12, 30, 9)
        agenda.pon("Feria", "2027-01-02", dias=3)
        agenda.pon("Coordinación", "2026-12-30", "10:00", 90)
        v = agenda.de_la_semana("2026-12-31", ahora)
        self.assertEqual((v["lunes"], v["hoy"], len(v["dias"])), ("2026-12-28", "2026-12-30", 7))
        self.assertEqual([(c["hora"], c["fin"]) for c in v["dias"]["2026-12-30"]], [("10:00", "11:30")])
        self.assertEqual([d for d, cs in v["dias"].items() if any(c["titulo"] == "Feria" for c in cs)], ["2027-01-02", "2027-01-03"])
        self.assertEqual(agenda.de_la_semana("lo que sea", ahora)["lunes"], LUNES.isoformat())

    def test_tasks_and_deadlines_of_those_days_and_no_others(self):
        tareas.pon("Dentro", "2026-12-29")
        tareas.pon("Fuera", "2027-01-04")
        proyectos.pon("Torre Norte", entrega="2027-01-03")
        proyectos.pon("Nave Hidrotec", entrega="2027-01-04")
        v = escenas.datos({"cual": "semana", "dia": "2026-12-28"})
        self.assertEqual({d: [t["texto"] for t in ts] for d, ts in v["tareas"].items()}, {"2026-12-29": ["Dentro"]})
        self.assertEqual([(e["dia"], e["nombre"]) for e in v["entregas"]], [("2027-01-03", "Torre Norte")])
        self.assertIsNone(v["mio"], "sin Monday conectado no se enseña")

    def test_a_project_that_is_also_in_monday_has_one_deadline_and_finished_ones_none(self):
        proyectos.pon("Torre Norte", entrega="2027-01-03")
        m = {"id": "9", "nombre": "Torre Norte", "codigo": "", "cliente": "", "estado": "", "grupo": "", "hecho": False, "dia": "2027-01-08", "datos": [], "url": "", "suyo": None}
        lugar.guarda(lugar.MONDAY_PROYECTOS, {"de": {"id": "77", "nombre": "Control"}, "proyectos": [m, {**m, "id": "10", "nombre": "Clínica Sur"}, {**m, "id": "11", "nombre": "Vieja", "hecho": True}]})
        self.assertEqual(len(monday_proyectos.lista()), 3)
        self.assertEqual([(e["dia"], e["nombre"], bool(e["n"]), e["tablero"]) for e in proyectos.entregas("2027-01-01")],
                         [("2027-01-03", "Torre Norte", True, "77"), ("2027-01-08", "Clínica Sur", False, "77")])


if __name__ == "__main__":
    unittest.main()


class EstilosTests(unittest.TestCase):
    def test_a_card_waiting_in_another_chat_does_not_blank_the_panels(self):
        """Una tarjeta de un chat de «Trabajar» se oculta en los demas paneles: los estilos no pueden contarla como visible."""
        for nombre in ("cara.css", "modulos.css"):
            texto = (Path(__file__).resolve().parent.parent / "ui" / nombre).read_text(encoding="utf-8")
            for selector in re.findall(r"[^{},]*:has\(#hablado [^{},]*(?:,[^{},]*\)[^{},]*)?(?=[{,])", re.sub(r"/\*.*?\*/", "", texto, flags=re.S)):
                if ".permiso" in selector and "[data-escena=\"charla\"]:has" not in selector.replace(":not([data-escena=\"charla\"])", ""):
                    self.assertIn('[data-hilo^="t_"]', selector, nombre)

    def test_her_lens_leaves_room_for_what_is_said(self):
        """Con ella arriba (el rostro o la tinta), la lente se encoge al hablar y al abrir la barra: el texto acababa detras del microfono."""
        css = (Path(__file__).parent.parent / "ui" / "cara.css").read_text(encoding="utf-8")
        for estado in ("body.hablando%s", "body.hablando%s[data-escribe]", "body.lee%s", "body.lee%s[data-escribe]", "body.mucha%s"):
            self.assertIn(estado % '[data-escena="ella"]' + ":not([data-lado]){--lente:", css)

    def test_every_class_of_the_page_has_a_style_so_cleaning_one_panel_does_not_break_another(self):
        ui = Path(__file__).parent.parent / "ui"
        css = re.sub(r"/\*.*?\*/", "", "".join((ui / f).read_text(encoding="utf-8") for f in ("cara.css", "modulos.css")), flags=re.S)
        hay = set(re.findall(r"\.([a-zA-Z][\w-]*)", css))
        usa = {c for grupo in re.findall(r'\bclass="([^"]+)"', (ui / "index.html").read_text(encoding="utf-8")) for c in grupo.split()}
        self.assertEqual(sorted(usa - hay - {"c-charla", "cx-sabe"}), [], "esas dos solo dan nombre a su sitio")
