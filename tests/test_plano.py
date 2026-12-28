"""Lo de siempre en un plano de AutoCAD: entero o nada, solo lo aprobado y sin gastar cabeza."""
import json
import unittest
from unittest import mock

from nucleo import agente, encargos, enlaces, herramientas, llaves, lugar, nube, permiso, plano, programas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta


class Acad:
    """Un AutoCAD de mentira que contesta como el conector, por paginas, y aplica lo que se le manda."""

    def __init__(self, objetos, cerradas=(), pagina=3):
        self.o = {h: dict(capa=c, x=x, y=y, w=1.0) for h, c, x, y in objetos}
        self.cerradas, self.pagina, self.pedido, self.mandado, self.a_medias = set(cerradas), pagina, [], [], False

    def __call__(self, _p, h, datos, plazo=0):
        self.pedido.append(h)
        return json.dumps({"ok": True, "result": getattr(self, h)(datos)})

    def dwg_get_drawing_info(self, _d):
        return {"drawing_name": "Planta.dwg", "insunits": "Meters"}

    def dwg_list_layers(self, _d):
        return {"layers": [{"name": c, "is_locked": c in self.cerradas, "is_frozen": False, "is_off": False} for c in {o["capa"] for o in self.o.values()} | {"VACIA"}]}

    def dwg_query_entities(self, d):
        desde, todos = int(d.get("cursor") or 0), sorted(self.o)
        van, sigue = todos[desde:desde + self.pagina], desde + self.pagina
        filas = [{"handle": h, "layer": self.o[h]["capa"], "extents": {"min": {"x": self.o[h]["x"], "y": self.o[h]["y"], "z": 0},
                                                                     "max": {"x": self.o[h]["x"] + self.o[h]["w"], "y": self.o[h]["y"] + self.o[h]["w"], "z": 0}}} for h in van]
        mas = sigue < len(todos) and not self.a_medias
        return {"entities": filas, "output": {"complete": sigue >= len(todos), "next_calls": [{"tool": "dwg_query_entities", "arguments": {**d, "cursor": str(sigue)}}] if mas else []}}

    def dwg_batch_execute(self, d):
        assert d["atomic"] is True
        ordenes = json.loads(d["commands"])
        assert len(ordenes) <= 20
        self.mandado.append(ordenes)
        for o in ordenes:
            p = o["params"]
            for h in p["handles"]:
                e = self.o[h]
                if o["cmd"] == "erase_entities":
                    del self.o[h]
                elif o["cmd"] == "change_layer":
                    e["capa"] = p["layer"]
                elif o["cmd"] == "scale_entities":
                    f, b = p["scale"], p["basePoint"]
                    e.update(x=b["x"] + (e["x"] - b["x"]) * f, y=b["y"] + (e["y"] - b["y"]) * f, w=e["w"] * f)
                else:
                    e.update(x=e["x"] + p["vector"]["x"], y=e["y"] + p["vector"]["y"])
        return {}

    def dwg_zoom_extents(self, _d):
        return {}


PLANTA = [("A1", "MURO", 100, 50), ("A2", "MURO", 109, 50), ("A3", "PUERTA", 100, 59), ("A4", "PUERTA", 109, 59),
          ("B1", "M-DUCTO", 103, 53), ("B2", "M-DUCTO", 104, 53), ("B3", "GAS", 105, 55)]


class ConPlano(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        llaves.guarda("autocad", puesta=True)
        self.acad = Acad(PLANTA)
        self.dibujo = {"id": "d1", "titulo": "Planta.dwg"}
        for parche in (mock.patch.object(programas, "_mira"), mock.patch.object(programas, "_confirma_dibujo", side_effect=lambda *_a: self.dibujo),
                       mock.patch.object(enlaces.ACTIVOS, "llama", side_effect=lambda *a, **k: self.acad(*a, **k)),
                       mock.patch.object(programas._mcp(), "_resultado", side_effect=lambda dicho, cabe: dicho), mock.patch.dict(plano._PLAN, clear=True)):
            parche.start()
            self.addCleanup(parche.stop)

    def aprueba(self, **args):
        plano.detalle(args)
        return plano.hace(args)


class PlanoTests(ConPlano):
    TODO = {"pasos": [{"que": "centrar"}, {"que": "escalar", "de": "m", "a": "mm"}, {"que": "limpiar", "quitar": ["m-ducto", "GAS"]}]}

    def test_looking_reads_every_page_and_changes_nothing(self):
        dice = plano.hace({})
        self.assertIn("7 objetos en el espacio modelo", dice)
        self.assertIn("Unidad que dice el dibujo: m", dice)
        self.assertIn("Ocupa 10 × 10 unidades", dice)
        self.assertIn("- M-DUCTO: 2", dice)
        self.assertIn("Capas sin nada: VACIA", dice)
        self.assertEqual(self.acad.mandado, [])

    def test_clean_scale_and_centre_go_in_one_operation_with_one_yes(self):
        self.assertIn("en una sola operación", self.aprueba(**self.TODO))
        self.assertEqual(len(self.acad.mandado), 1)
        self.assertEqual({o["capa"] for o in self.acad.o.values()}, {"MURO", "PUERTA"})
        xs = [v for o in self.acad.o.values() for v in (o["x"], o["x"] + o["w"])]
        self.assertAlmostEqual(min(xs), -5000)
        self.assertAlmostEqual(max(xs), 5000)

    def test_the_card_says_it_in_words(self):
        plano.detalle(self.TODO)
        c = permiso.claro("plano_autocad", {**self.TODO, "para_que": "dejo solo la arquitectura"})
        self.assertEqual((c["que"], c["donde"], c["para"]), ("Limpiar, escalar y centrar el plano", "AutoCAD · Planta.dwg", "dejo solo la arquitectura"))
        self.assertEqual(c["puntos"], ["Borra 3 objetos de 2 capas: GAS, M-DUCTO", "Se quedan 4 objetos de: MURO, PUERTA",
                                       "Escala todo ×1 000 (de m a mm): pasa de 10 × 10 a 10 000 × 10 000 unidades", "Lleva el centro del plano al punto 0,0"])

    def test_layers_can_be_joined_into_one(self):
        self.aprueba(pasos=[{"que": "capas", "cambios": [{"de": ["M-DUCTO", "GAS"], "a": "INSTALACIONES", "color": 3}]}])
        self.assertEqual(sorted(o["capa"] for o in self.acad.o.values()), ["INSTALACIONES"] * 3 + ["MURO"] * 2 + ["PUERTA"] * 2)
        self.assertEqual(self.acad.mandado[0][0]["params"]["color_index"], 3)

    def test_what_changed_after_the_yes_is_not_touched(self):
        plano.detalle(self.TODO)
        self.acad.o["C1"] = dict(capa="GAS", x=100, y=50, w=1.0)
        with self.assertRaisesRegex(Fallo, "ha cambiado desde que lo aprobaste"):
            plano.hace(self.TODO)
        plano.detalle(self.TODO)
        self.dibujo = {"id": "d2", "titulo": "Otra.dwg"}
        with self.assertRaisesRegex(Fallo, "ha cambiado"):
            plano.hace(self.TODO)
        self.assertEqual(self.acad.mandado, [])

    def test_it_refuses_instead_of_leaving_a_plan_half_done(self):
        casos = (({"quitar": ["NO-ESTA"]}, "no hay estas capas"), ({"dejar": []}, "di qué capas"), ({"quitar": ["MURO", "PUERTA", "GAS", "M-DUCTO"]}, "plano entero"))
        for datos, dice in casos:
            with self.assertRaisesRegex(Fallo, dice):
                plano.detalle({"pasos": [{"que": "limpiar", **datos}]})
        for paso in ({"que": "escalar"}, {"que": "escalar", "factor": 1}, {"que": "escalar", "factor": float("inf")}, {"que": "escalar", "de": "m", "a": "m"}):
            with self.assertRaises(Fallo):
                plano.detalle({"pasos": [paso]})
        self.acad.cerradas = {"MURO"}
        with self.assertRaisesRegex(Fallo, "bloqueadas.*MURO"):
            plano.detalle({"pasos": [{"que": "centrar"}]})
        self.acad.cerradas, self.acad.a_medias = set(), True
        with self.assertRaisesRegex(Fallo, "leer el dibujo entero"):
            plano.detalle({"pasos": [{"que": "centrar"}]})
        self.assertEqual(self.acad.mandado, [])

    def test_something_lost_far_away_does_not_move_the_centre(self):
        self.acad = Acad(PLANTA + [("Z9", "MURO", 9e6, 9e6)])
        plano.detalle({"pasos": [{"que": "centrar"}]})
        self.assertIn("Hay un objeto suelto muy lejos", plano._PLAN["ojo"][0])
        plano.hace({"pasos": [{"que": "centrar"}]})
        self.assertEqual((self.acad.o["A1"]["x"], self.acad.o["A1"]["y"]), (-5, -5))

    def test_a_big_plan_still_fits_in_the_twenty_orders(self):
        self.acad = Acad([(f"{i:X}", "MURO" if i % 3 else "GAS", i % 50, i // 50) for i in range(3000)], pagina=1000)
        self.aprueba(pasos=[{"que": "limpiar", "quitar": ["GAS"]}, {"que": "escalar", "factor": 2}, {"que": "centrar"}])
        self.assertLessEqual(len(self.acad.mandado[0]), 20)
        self.assertEqual(len(self.acad.o), 2000)


class CabezaTests(ConPlano):
    """Opus solo para modelar o cuando el barato se atasca."""

    def agente(self, *respuestas):
        self.red = Red(*respuestas)
        lugar.ajusta(trabajo="autocad", modelo="auto")
        return agente.Agente(cliente=self.red.cliente())

    def usa(self, nombre, entrada, ident="t1"):
        return respuesta([{"type": "tool_use", "id": ident, "name": nombre, "input": entrada}], "tool_use")

    fin = staticmethod(lambda: respuesta([{"type": "text", "text": "Hecho."}]))

    def test_a_plan_is_looked_at_and_cleaned_with_the_cheap_model(self):
        a, visto = self.agente(self.usa("plano_autocad", {}), self.usa("plano_autocad", PlanoTests.TODO, "t2"), self.fin()), []
        a.turno("limpia el plano, escálalo y céntralo", visto.append)
        self.assertEqual({p["model"] for p in self.red.pedidos}, {nube.RAPIDO})
        pide = [e for e in visto if e["t"] == "permiso"]
        self.assertEqual((len(pide), pide[0]["claro"]["que"], pide[0]["trabaja"]), (1, "Limpiar, escalar y centrar el plano", True))
        self.assertEqual(self.acad.mandado, [], "sin el clic no se toca")

    def test_modelling_or_getting_stuck_calls_the_capable_one(self):
        a = self.agente(self.usa("habilidad", {"nombre": "modelar-equipo"}), self.fin())
        a.turno("modela este equipo", lambda e: None)
        self.assertEqual([p["model"] for p in self.red.pedidos], [nube.RAPIDO, nube.CAPAZ])
        mal = {"pasos": [{"que": "limpiar", "quitar": ["NO-ESTA"]}]}
        a, visto = self.agente(self.usa("plano_autocad", mal), self.usa("plano_autocad", mal, "t2"), self.fin()), []
        a.turno("limpia el plano", visto.append)
        self.assertEqual([p["model"] for p in self.red.pedidos], [nube.RAPIDO, nube.RAPIDO, nube.CAPAZ])
        self.assertIn("esto se resiste: sigo con Opus", [e.get("ve") for e in visto])

    def test_looking_at_revit_is_cheap_and_changing_it_is_not(self):
        a = self.agente(self.usa("usar_programa", {"programa": "revit", "herramienta": "query_sql", "datos": {}}), self.fin())
        programas._mira.side_effect = lambda args: (programas.POR_ID["revit"], args["herramienta"], {}, programas.clase(programas.POR_ID["revit"], args["herramienta"], {}), {"herramientas": []})
        a.turno("qué proyecto está abierto en Revit", lambda e: None)
        self.assertEqual({p["model"] for p in self.red.pedidos}, {nube.RAPIDO})
        a = self.agente(self.usa("usar_programa", {"programa": "revit", "herramienta": "create_wall", "datos": {}}), self.fin())
        visto = []
        a.turno("levanta un muro en Revit", visto.append)
        self.assertTrue(any(e["t"] == "permiso" for e in visto), visto)
        self.assertEqual([p["model"] for p in self.red.pedidos], [nube.RAPIDO, nube.CAPAZ])

    def test_what_it_costs_is_kept_under_its_program(self):
        a = self.agente(self.usa("plano_autocad", {}), self.fin())
        a.turno("mira el plano", lambda e: None)
        self.assertEqual({k for dia in nube.gasto()["dias"].values() for k in dia}, {"autocad"})

    def test_it_never_runs_alone_in_the_background(self):
        self.assertNotIn("plano_autocad", encargos.PUEDE)
        mano = herramientas.por_nombre()["plano_autocad"]
        self.assertEqual((mano.espera({}), mano.espera(PlanoTests.TODO)), (False, True))


if __name__ == "__main__":
    unittest.main()
