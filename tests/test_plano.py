"""Lo de siempre en un plano de AutoCAD: entero o nada, solo lo aprobado y sin gastar cabeza."""
import json
import threading
import unittest
from unittest import mock

from nucleo import agente, encargos, enlaces, herramientas, llaves, lugar, nube, permiso, plano, programas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta


class Acad:
    """Un AutoCAD de mentira que contesta como el conector, por paginas, y aplica lo que se le manda.

    Con varios dibujos, como el de verdad: se lee el que esta delante, y se escribe solo si es el que el conector tiene
    fijado. Si no, DOCUMENT_CHANGED y no empieza."""
    LEEN = {"dwg_get_drawing_info", "dwg_list_layers", "dwg_query_entities", "dwg_zoom_extents", "dwg_get_current_target",
            "dwg_list_available_targets", "dwg_switch_target", "dwg_list_open_documents", "dwg_get_entity_properties"}

    def __init__(self, objetos, cerradas=(), pagina=3):
        self.dibujos, self.fijado, self.escrito, self.entre = {}, None, [], lambda h: None
        self.abre("d1", "Planta.dwg", objetos)
        self.cerradas, self.pagina, self.pedido, self.mandado, self.a_medias = set(cerradas), pagina, [], [], False
        self.vista = {"current_space": "model", "current_layout": "Model"}

    def abre(self, cual, titulo="", objetos=()):
        """Poner un dibujo delante, como hace la persona con la pestana."""
        self.dibujos.setdefault(cual, (titulo, {h: dict(capa=c, x=x, y=y, w=1.0) for h, c, x, y in objetos}))
        self.delante = cual

    @property
    def o(self):
        return self.dibujos[self.delante][1]

    def __call__(self, _p, h, datos, plazo=0):
        self.pedido.append(h)
        self.entre(h)
        if h not in self.LEEN:
            if self.fijado is None:
                raise Fallo("TARGET_UNCONFIRMED: the instance and active drawing must be verified before writes.", "MCP_FALLO", 502)
            if self.fijado != self.delante:
                raise Fallo("DOCUMENT_CHANGED: the active drawing changed; command was not started.", "MCP_FALLO", 502)
            self.escrito.append((self.dibujos[self.delante][0], h))
        return json.dumps({"ok": True, "result": getattr(self, h)(datos)})

    def dwg_get_current_target(self, _d):
        return {"state": "bound" if self.fijado else "none", "pid": 7 if self.fijado else None}

    def dwg_list_available_targets(self, _d):
        return {"targets": [{"pid": 7}]}

    def dwg_switch_target(self, d):
        espera = d.get("expected_document_id") or (None if d.get("rebind") else self.fijado)
        if espera and espera != self.delante:
            raise Fallo("DOCUMENT_CHANGED: verification expected another document_id. Previous binding was preserved.", "MCP_FALLO", 502)
        self.fijado = self.delante
        return {"document_id": self.delante, "document_title": self.dibujos[self.delante][0]}

    def dwg_list_open_documents(self, _d):
        return {"documents": [{"name": t, "document_id": c, "active": c == self.delante} for c, (t, _o) in self.dibujos.items()]}

    def dwg_get_entity_properties(self, d):
        ids = d.get("handles") or []
        return {"entities": [{"handle": h, "ok": h in self.o, "entity": {"type": "Line", "layer": self.o[h]["capa"]} if h in self.o else None}
                             for h in (json.loads(ids) if isinstance(ids, str) else ids)]}

    def dwg_erase_entities(self, d):
        for h in d["handles"]:
            del self.o[h]
        return {}

    def dwg_get_drawing_info(self, _d):
        return {"drawing_name": "Planta.dwg", "insunits": "Meters", **self.vista}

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
        for parche in (mock.patch.object(programas, "_mira"), mock.patch.object(enlaces.ACTIVOS, "llama", side_effect=lambda *a, **k: self.acad(*a, **k)),
                       mock.patch.object(programas._mcp(), "_resultado", side_effect=lambda dicho, cabe: dicho)):
            parche.start()
            self.addCleanup(parche.stop)

    def aprueba(self, **args):
        return plano.hace(args, plano.propone(args))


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

    def test_from_a_layout_the_card_says_the_change_goes_in_the_model(self):
        self.assertNotIn("presentación", plano.propone(self.TODO).detalle)
        self.acad.vista = {"current_space": "paper", "current_layout": "Layout1"}
        self.assertIn("Estás viendo la presentación «Layout1» y el cambio se hace en Modelo", plano.claro(plano.propone(self.TODO))["ojo"][0])

    def test_clean_scale_and_centre_go_in_one_operation_with_one_yes(self):
        self.assertIn("en una sola operación", self.aprueba(**self.TODO))
        self.assertEqual(len(self.acad.mandado), 1)
        self.assertEqual({o["capa"] for o in self.acad.o.values()}, {"MURO", "PUERTA"})
        xs = [v for o in self.acad.o.values() for v in (o["x"], o["x"] + o["w"])]
        self.assertAlmostEqual(min(xs), -5000)
        self.assertAlmostEqual(max(xs), 5000)

    def test_the_card_says_it_in_words(self):
        c = permiso.claro("plano_autocad", {**self.TODO, "para_que": "dejo solo la arquitectura"}, plano.propone(self.TODO))
        self.assertIn("Ctrl+Z puede no deshacerlo", c["vuelta"])     # en su AutoCAD no lo deshizo
        self.assertEqual((c["que"], c["donde"], c["para"]), ("Limpiar, escalar y centrar el plano", "AutoCAD · Planta.dwg", "dejo solo la arquitectura"))
        self.assertEqual(c["puntos"], ["Borra 3 objetos de 2 capas: GAS, M-DUCTO", "Se quedan 4 objetos de: MURO, PUERTA",
                                       "Escala todo ×1 000 (de m a mm): pasa de 10 × 10 a 10 000 × 10 000 unidades", "Lleva el centro del plano al punto 0,0"])

    def test_layers_can_be_joined_into_one(self):
        self.aprueba(pasos=[{"que": "capas", "cambios": [{"de": ["M-DUCTO", "GAS"], "a": "INSTALACIONES", "color": 3}]}])
        self.assertEqual(sorted(o["capa"] for o in self.acad.o.values()), ["INSTALACIONES"] * 3 + ["MURO"] * 2 + ["PUERTA"] * 2)
        self.assertEqual(self.acad.mandado[0][0]["params"]["color_index"], 3)

    def test_what_changed_after_the_yes_is_not_touched(self):
        suya = plano.propone(self.TODO)
        self.acad.o["C1"] = dict(capa="GAS", x=100, y=50, w=1.0)
        with self.assertRaisesRegex(Fallo, "ha cambiado desde que lo aprobaste"):
            plano.hace(self.TODO, suya)
        suya = plano.propone(self.TODO)
        self.acad.abre("d2", "Otra.dwg", PLANTA)
        with self.assertRaisesRegex(Fallo, "es para «Planta.dwg», y en AutoCAD está delante «Otra.dwg»"):
            plano.hace(self.TODO, suya)
        with self.assertRaisesRegex(Fallo, "permiso"):
            plano.hace(self.TODO)
        self.assertEqual(self.acad.mandado, [])

    def test_it_refuses_instead_of_leaving_a_plan_half_done(self):
        casos = (({"quitar": ["NO-ESTA"]}, "no hay estas capas"), ({"dejar": []}, "di qué capas"), ({"quitar": ["MURO", "PUERTA", "GAS", "M-DUCTO"]}, "plano entero"))
        for datos, dice in casos:
            with self.assertRaisesRegex(Fallo, dice):
                plano.propone({"pasos": [{"que": "limpiar", **datos}]})
        for paso in ({"que": "escalar"}, {"que": "escalar", "factor": 1}, {"que": "escalar", "factor": float("inf")}, {"que": "escalar", "de": "m", "a": "m"}):
            with self.assertRaises(Fallo):
                plano.propone({"pasos": [paso]})
        self.acad.cerradas = {"MURO"}
        with self.assertRaisesRegex(Fallo, "bloqueadas.*MURO"):
            plano.propone({"pasos": [{"que": "centrar"}]})
        self.acad.cerradas, self.acad.a_medias = set(), True
        with self.assertRaisesRegex(Fallo, "leer el dibujo entero"):
            plano.propone({"pasos": [{"que": "centrar"}]})
        self.assertEqual(self.acad.mandado, [])

    def test_something_lost_far_away_does_not_move_the_centre(self):
        self.acad = Acad(PLANTA + [("Z9", "MURO", 9e6, 9e6)])
        suya = plano.propone({"pasos": [{"que": "centrar"}]})
        self.assertIn("Hay un objeto suelto muy lejos", suya.datos["ojo"][0])
        plano.hace({"pasos": [{"que": "centrar"}]}, suya)
        self.assertEqual((self.acad.o["A1"]["x"], self.acad.o["A1"]["y"]), (-5, -5))

    def test_a_big_plan_still_fits_in_the_twenty_orders(self):
        self.acad = Acad([(f"{i:X}", "MURO" if i % 3 else "GAS", i % 50, i // 50) for i in range(3000)], pagina=1000)
        self.aprueba(pasos=[{"que": "limpiar", "quitar": ["GAS"]}, {"que": "escalar", "factor": 2}, {"que": "centrar"}])
        self.assertLessEqual(len(self.acad.mandado[0]), 20)
        self.assertEqual(len(self.acad.o), 2000)


class DosTarjetasTests(ConPlano):
    """Con varias tarjetas en pantalla, cada una hace lo suyo o nada. Pasa por el agente, como en la ventana."""
    LIMPIA = {"pasos": [{"que": "limpiar", "quitar": ["GAS"]}]}
    LIMPIA_MAS = {"pasos": [{"que": "limpiar", "quitar": ["GAS", "M-DUCTO", "PUERTA"]}]}

    def setUp(self):
        super().setUp()
        self.red = Red(*[respuesta([{"type": "text", "text": "Listo."}]) for _ in range(8)])
        self.a, self.visto = agente.Agente(cliente=self.red.cliente()), []

    def ensena(self, nombre, args):
        """Lo que pasa cuando Claude pide algo que espera permiso. Devuelve el numero y la tarjeta."""
        antes = len(self.visto)
        self.a._una(self.a.manos[nombre], args, self.visto.append, [], nombre)
        tarjeta, = [e for e in self.visto[antes:] if e["t"] == "permiso"]
        return tarjeta["n"], tarjeta

    def aprueba_la(self, n):
        antes = len(self.visto)
        self.a.decide(n, True, self.visto.append)
        return next(e for e in self.visto[antes:] if e["t"] == "accion")

    def borra(self, *ids):
        p = programas.POR_ID["autocad"]
        programas._mira.side_effect = lambda a: (p, a["herramienta"], a["datos"], "cambia" if a["herramienta"] == "dwg_erase_entities" else "lee",
                                                 {"version": "2.6.1", "herramientas": []})
        return self.ensena("usar_programa", {"programa": "autocad", "herramienta": "dwg_erase_entities", "datos": {"handles": list(ids)}})

    def test_two_cards_on_one_drawing_each_does_its_own(self):
        una, tarjeta = self.ensena("plano_autocad", self.LIMPIA)
        _otra, mas = self.ensena("plano_autocad", self.LIMPIA_MAS)
        self.assertEqual((tarjeta["claro"]["puntos"][0], mas["claro"]["puntos"][0][:16]), ("Borra 1 objetos de 1 capas: GAS", "Borra 5 objetos "))
        self.assertTrue(self.aprueba_la(una)["ok"])
        self.assertEqual(sorted(self.acad.o), ["A1", "A2", "A3", "A4", "B1", "B2"], "solo lo de la primera")

    def test_the_second_card_is_refused_if_the_first_changed_what_it_said(self):
        una, _t = self.ensena("plano_autocad", self.LIMPIA)
        otra, _t = self.ensena("plano_autocad", self.LIMPIA_MAS)
        self.aprueba_la(una)
        hecho = self.aprueba_la(otra)
        self.assertFalse(hecho["ok"])
        self.assertIn("ha cambiado desde que lo aprobaste", hecho["dice"])
        self.assertEqual(len(self.acad.mandado), 1)

    def test_two_general_cards_on_one_drawing_do_not_mix(self):
        una, _t = self.borra("B1")
        otra, _t = self.borra("B2", "B3")
        self.assertTrue(self.aprueba_la(otra)["ok"])
        self.assertIn("B1", self.acad.o)
        self.assertTrue(self.aprueba_la(una)["ok"])
        self.assertEqual(sorted(self.acad.o), ["A1", "A2", "A3", "A4"])

    def test_two_cards_on_two_drawings_never_write_in_the_other(self):
        for pide in (lambda: self.borra("B1"), lambda: self.ensena("plano_autocad", self.LIMPIA)):
            with self.subTest(pide=pide):
                programas._mira.side_effect = None
                self.acad = Acad(PLANTA)
                una, tarjeta = pide()
                self.assertEqual(tarjeta["claro"]["donde"], "AutoCAD · Planta.dwg")
                self.acad.abre("d2", "Otra.dwg", PLANTA)
                with self.assertRaises(Fallo):    # al cambiar de dibujo, primero lo dice y pide mirarlo
                    programas._confirma_dibujo()
                otra, tarjeta = pide()
                self.assertEqual(tarjeta["claro"]["donde"], "AutoCAD · Otra.dwg")
                hecho = self.aprueba_la(una)
                self.assertFalse(hecho["ok"])
                self.assertIn("es para «Planta.dwg», y en AutoCAD está delante «Otra.dwg»", hecho["dice"])
                self.assertEqual(self.acad.escrito, [], "ni en uno ni en otro")
                self.assertTrue(self.aprueba_la(otra)["ok"])
                self.assertEqual({t for t, _h in self.acad.escrito}, {"Otra.dwg"})
                self.assertEqual(len(self.acad.dibujos["d1"][1]), 7)

    def test_going_back_to_the_first_drawing_its_card_still_works(self):
        una, _t = self.borra("B1")
        self.acad.abre("d2", "Otra.dwg", PLANTA)
        with self.assertRaises(Fallo):
            programas._confirma_dibujo()
        self.borra("B2")                          # deja el conector fijado en el otro
        self.acad.abre("d1")
        self.assertTrue(self.aprueba_la(una)["ok"])
        self.assertEqual(self.acad.escrito, [("Planta.dwg", "dwg_erase_entities")])

    def test_changing_tab_at_the_last_moment_does_nothing(self):
        una, _t = self.borra("B1")
        self.acad.entre = lambda h: self.acad.abre("d2", "Otra.dwg", PLANTA) if h == "dwg_erase_entities" else None
        self.assertFalse(self.aprueba_la(una)["ok"])
        self.assertEqual(self.acad.escrito, [])

    def test_nobody_else_moves_the_drawing_between_pinning_and_writing(self):
        una, _t = self.borra("B1")
        libre = []
        self.acad.entre = lambda h: h == "dwg_erase_entities" and libre.append(self.coge_en_otro_hilo())
        self.aprueba_la(una)
        self.assertEqual(libre, [False])
        self.assertTrue(self.coge_en_otro_hilo(), "y al acabar queda libre")

    def coge_en_otro_hilo(self):
        dice = []

        def prueba():
            dice.append(programas.CAD.acquire(blocking=False))
            if dice[0]:
                programas.CAD.release()
        hilo = threading.Thread(target=prueba)
        hilo.start()
        hilo.join()
        return dice[0]

    def test_what_is_approved_cannot_be_changed_afterwards(self):
        args = {"pasos": [{"que": "limpiar", "quitar": ["GAS"]}]}
        una, _t = self.ensena("plano_autocad", args)
        args["pasos"][0]["quitar"].append("MURO")
        _mano, _args, propuesta = self.a.pendientes[una]
        propuesta.datos["ordenes"].clear()
        propuesta.datos["dibujo"]["id"] = "d2"
        with self.assertRaises(AttributeError):
            propuesta.crudo = "{}"
        self.assertTrue(self.aprueba_la(una)["ok"])
        self.assertEqual(len(self.acad.o), 6)

    def test_nothing_shared_is_left_that_could_mix_them(self):
        self.assertFalse(hasattr(plano, "_PLAN"))
        self.assertFalse(hasattr(programas, "_DIBUJO"))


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
