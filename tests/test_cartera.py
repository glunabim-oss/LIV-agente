"""La cartera: los proyectos de este PC y los de Monday en una lista, y uno con todo lo suyo. Contra la API de mentira."""
import datetime as dt
import json
from unittest import mock

from nucleo import cartera, escenas, lugar, monday_areas, monday_proyectos as mp, proyectos, reuniones
from nucleo.errores import Fallo
from tests.monday_api_falsa import un_tablero
from tests.test_monday_proyectos import E, G, ConProyectos

AHORA = dt.datetime(2026, 12, 28, 9)
PAGOS = un_tablero("Pagos", [("cobro", "Estado", "status", E), ("bruto", "Monto Bruto", "numbers"), ("obs", "Notas", "text")], G,
    [("71", "P-014 Hospital de Talca · Anticipo", "g1", {"cobro": "Listo", "bruto": "4500000", "obs": "privado"}), ("72", "P-014 Hospital de Talca · Saldo", "g1", {"cobro": "En curso", "bruto": "4500000"}),
     ("73", "P-015 Nave · Anticipo", "g1", {"cobro": "Listo"})])


class CarteraTests(ConProyectos):
    def ve(self, n=None, visto=None):
        return cartera.panel(n, visto if visto is not None else proyectos._ULTIMO["vez"], AHORA)

    def test_one_list_with_what_is_here_and_what_is_in_monday_and_what_is_in_both_once(self):
        proyectos.pon("Torre Norte", "Constructora Andes", entrega="2027-01-05")
        proyectos.pon("El hospital", codigo="P-014")
        mp.trae()
        d = self.ve(1)
        self.assertEqual([(p["n"], p["nombre"], p["donde"], p["fase"]) for p in d["proyectos"]],
                         [(1, "Torre Norte", "desarrollo", ""), (2, "El hospital", "desarrollo", "Diseño"), ("m2", "Nave Hidrotec", "desarrollo", "Detenido"), ("m3", "Clínica Sur", "terminado", "Listo")])
        hospital = d["proyectos"][1]
        self.assertEqual((hospital["avance"], hospital["entrega"], hospital["cliente"]), ({"pct": 50, "de": "1 de 2 tareas terminadas"}, "2027-03-01", "Salud Sur"))
        self.assertIsNone(d["proyectos"][0]["avance"], "de lo que no se sabe no se inventa un avance")
        self.assertEqual((d["origen"], d["total"]), ("Master Proyectos", 4))

    def test_one_that_is_only_in_monday_is_seen_whole_and_can_be_brought_here(self):
        mp.trae()
        f = self.ve("m1")["ficha"]
        self.assertEqual((f["n"], f["solo_monday"], f["nombre"], f["entrega_larga"][:5]), ("m1", True, "Hospital de Talca", "lunes"))
        self.assertEqual([(t["id"], t["nombre"], t["quien"]) for t in f["alli"]["tareas"]], [("61", "Cálculo de cargas", "Ana Ruiz")])
        self.assertEqual((f["alli"]["suyo"], f["alli"]["tablero"], f["alli"]["etapas"]), ("203", "201", []), "con un solo grupo no hay etapas")
        d = cartera.desde_ventana({"trae": "m1"})
        self.assertEqual((d["ficha"]["n"], d["ficha"]["solo_monday"], d["ficha"]["codigo"], d["total"]), (1, False, "P-014", 3))
        self.assertEqual(proyectos.uno(1)["entrega"], "", "la fecha sigue siendo la de Monday: si allí cambia, aquí también")
        with self.assertRaises(Fallo):
            cartera.desde_ventana({"trae": "m1"})

    def test_a_very_long_name_is_cut_to_bring_it(self):
        self.api.enteros["201"]["items"][0]["name"] = "Hospital " + "muy " * 30 + "largo"
        mp.trae()
        cartera.desde_ventana({"trae": "m1"})
        self.assertEqual((self.ve(1)["ficha"]["alli"]["id"], len(proyectos.uno(1)["nombre"]) <= proyectos.NOMBRE), ("1", True), "sigue siendo el mismo, por su código")

    def test_the_stages_are_the_groups_of_its_board_and_the_phase_is_the_first_unfinished(self):
        b = self.api.enteros["203"]
        b["groups"] = [{"id": g, "title": n, "color": "#579bfc"} for g, n in (("a", "Análisis"), ("b", "Cálculo"), ("c", "Entrega"), ("d", "Vacío"))]
        b["items"] = [{**b["items"][1], "group": "a"}, {**b["items"][0], "group": "b"}, {**b["items"][0], "id": "63", "group": "c"}]
        self.api.enteros["201"]["items"][0]["celdas"].pop("fase")
        mp.trae()
        f = self.ve("m1")["ficha"]
        self.assertEqual([(e["n"], e["hechas"], e["total"]) for e in f["alli"]["etapas"]], [("Análisis", 1, 1), ("Cálculo", 0, 1), ("Entrega", 0, 1)])
        self.assertEqual((f["fase"], f["alli"]["actual"], f["avance"]["pct"]), ("Cálculo", "Cálculo", 33))

    def test_the_progress_column_wins_and_what_is_not_a_percentage_is_not_used(self):
        for dicho, sale in (("75 %", 75), ("60", 60), ("150", None), ("casi", None), ("0,75", 0)):
            m = {"datos": [["Avance", dicho]], "suyo": None}
            self.assertEqual((cartera._avance(m) or {}).get("pct"), sale, dicho)

    def test_what_the_person_stopped_here_goes_first_and_frozen_in_monday_is_frozen(self):
        m = {"hecho": False, "estado": "", "grupo": "Proyectos Congelados"}
        self.assertEqual([cartera._donde(None, m), cartera._donde({"estado": "activo"}, m), cartera._donde({"estado": "cerrado"}, m), cartera._donde({"estado": "activo"}, None)],
                         ["congelado", "congelado", "terminado", "desarrollo"])

    def test_two_different_dates_are_said_and_its_meetings_are_there(self):
        proyectos.pon("Hospital de Talca", codigo="P-014", entrega="2027-02-20")
        mp.trae()
        lugar.guarda(lugar.REUNIONES, {"siguiente": 3, "reuniones": [{"id": i, "titulo": t, "cuando": 1798000000 + i, "dura": 60, "proyecto": p, "audio": "", "estado": "lista"} for i, t, p in ((1, "Suya", 1), (2, "De otro", 0))]})
        f = self.ve(1)["ficha"]
        self.assertEqual((f["entrega"], f["entrega_alli"]), ("2027-02-20", "lunes 1 de marzo de 2027"))
        self.assertEqual([r["titulo"] for r in f["reuniones"]], ["Suya"])
        self.assertEqual(len(reuniones._todo()["reuniones"]), 2)

    def test_what_liv_has_just_touched_is_shown_over_one_of_monday(self):
        proyectos.pon("Torre Norte")
        mp.trae()
        vez = self.ve("m1")["vez"]
        self.assertEqual(self.ve("m1")["ficha"]["n"], "m1")
        proyectos.anota("Torre Norte", "Visita hecha.")
        self.assertEqual(self.ve("m1", vez)["ficha"]["n"], 1)
        self.assertIsNone(self.ve(0)["ficha"], "0 es la ficha en blanco")
        self.assertEqual(self.ve("m999")["ficha"], None)

    def test_with_nothing_here_the_first_of_monday_is_shown(self):
        mp.trae()
        self.assertEqual(self.ve()["ficha"]["nombre"], "Hospital de Talca")


class FinanzasTests(ConProyectos):
    def setUp(self):
        super().setUp()
        self.api.enteros["205"] = json.loads(json.dumps(PAGOS))
        self.mapa()
        mp.trae()

    def areas(self, *tableros):
        parche = mock.patch.object(monday_areas, "areas", return_value=[{"n": "Finanzas", "filas": [{"n": n, "es": "", "tableros": [{"id": i, "n": n}]} for i, n in tableros]}] if tableros else [])
        parche.start()
        self.addCleanup(parche.stop)

    def test_only_its_rows_as_they_are_in_monday(self):
        self.areas(("205", "Pagos"), ("202", "CRM"), ("999", "Borrado"))
        d = escenas.datos({"cual": "proyectos", "finanzas": "m1"})
        self.assertEqual([(t["n"], [f["nombre"] for f in t["filas"]]) for t in d["tableros"]], [("Pagos", ["P-014 Hospital de Talca · Anticipo", "P-014 Hospital de Talca · Saldo"])])
        self.assertEqual((d["tableros"][0]["filas"][0]["estados"][0]["t"], d["tableros"][0]["filas"][0]["cifras"]), ("Listo", [["Monto Bruto", "4500000"]]))
        self.assertEqual(d["sin_nada"], ["CRM", "Borrado"])
        q = next(v["q"] for n, v in self.api.pedido if n == "Tablero" and v["t"] == ["205"])
        self.assertEqual((q["operator"], [r["compare_value"] for r in q["rules"]]), ("or", [["P-014"], ["Hospital de Talca"]]))

    def test_without_a_guide_it_says_what_is_missing_and_asks_monday_nothing(self):
        self.areas()
        antes = len(self.api.pedido)
        self.assertIn("Área: Finanzas", cartera.finanzas("m1")["falta"])
        self.assertEqual(len(self.api.pedido), antes)
        with self.assertRaises(Fallo):
            cartera.finanzas("m77")
