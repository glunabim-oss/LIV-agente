"""Lo de siempre en un plano de AutoCAD: entero o nada, solo lo aprobado, con copia antes, comprobado despues y sin gastar cabeza."""
import base64
import gzip
import hashlib
import json
import struct
import threading
import unittest
from unittest import mock

from nucleo import agente, almacen, autocad, control, copia_plano, declara, ejecuta_revit, encargos, enlaces, evidencia_cad as ev, guion_cad, herramientas, llaves, lugar, nube, orden_cad, permiso, plano, programas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta


class Acad:
    """Un AutoCAD de mentira que contesta como el conector, por paginas, y aplica lo que se le manda.

    Con varios dibujos, como el de verdad: se lee el que esta delante, y se escribe solo si es el que el conector tiene
    fijado. Si no, DOCUMENT_CHANGED y no empieza."""
    LEEN = {"dwg_get_drawing_info", "dwg_list_layers", "dwg_query_entities", "dwg_zoom_extents", "dwg_zoom_to_entity", "dwg_get_current_target",
            "dwg_list_available_targets", "dwg_switch_target", "dwg_list_open_documents", "dwg_get_entity_properties"}

    def __init__(self, objetos, cerradas=(), pagina=3, codigo=True):
        self.dibujos, self.fijado, self.escrito, self.entre, self.codigo = {}, None, [], lambda h: None, codigo
        self.temporal, self.sin_lineas = "", False
        self.n, self.sin_guardar, self.redondeo, self.archivos, self.colores = {}, False, 0.0, {}, {}
        self.abre("d1", "Planta.dwg", objetos)
        self.cerradas, self.pagina, self.pedido, self.mandado, self.a_medias = set(cerradas), pagina, [], [], False
        self.vista, self.abiertas = {"current_space": "model", "current_layout": "Model"}, set()

    def abre(self, cual, titulo="", objetos=()):
        """Poner un dibujo delante, como hace la persona con la pestana."""
        self.dibujos.setdefault(cual, (titulo, {h: dict(capa=c, x=x, y=y, w=1.0) for h, c, x, y in objetos}))
        self.n.setdefault(cual, 5)
        self.delante = cual

    def contador(self):
        """Como el de verdad: se mueve con cualquier cambio, tambien si lo hace la persona."""
        ahora = json.dumps(self.o, sort_keys=True)
        if self.archivos.setdefault(("visto", self.delante), ahora) != ahora:
            self.archivos["visto", self.delante], self.n[self.delante] = ahora, self.n[self.delante] + 1
        return f"s-{self.delante}:m:{self.n[self.delante]}:x"

    @property
    def o(self):
        return self.dibujos[self.delante][1]

    def __call__(self, _p, h, datos, plazo=0):
        self.pedido.append(h)
        self.entre(h)
        if h not in self.LEEN and not (h == "dwg_send_code" and (datos["code"] == guion_cad.TRAZOS or datos["data"]["modo"] == "mira")):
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
        return {"documents": [{"name": t, "path": self.temporal or str(self.archivo(t)), "document_id": c, "active": c == self.delante, "has_unsaved_changes": self.sin_guardar}
                              for c, (t, _o) in self.dibujos.items()]}

    @staticmethod
    def archivo(titulo):
        ruta = lugar.AGENTE / "obra" / titulo
        if not ruta.exists():
            ruta.parent.mkdir(exist_ok=True)
            ruta.write_bytes(b"AC1032 " + titulo.encode() * 50)
        return ruta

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
        filas = [{"handle": h, "type": "Line", "layer": self.o[h]["capa"], "extents": {"min": {"x": self.o[h]["x"], "y": self.o[h]["y"], "z": 0},
                                                                     "max": {"x": self.o[h]["x"] + self.o[h]["w"], "y": self.o[h]["y"] + self.o[h]["w"], "z": 0}}} for h in van]
        mas = sigue < len(todos) and not self.a_medias
        return {"entities": filas, "document_id": self.delante, "snapshot": self.contador(), "output": {"complete": sigue >= len(todos), "next_calls": [{"tool": "dwg_query_entities", "arguments": {**d, "cursor": str(sigue)}}] if mas else []}}

    def dwg_batch_execute(self, d):
        assert d["atomic"] is True
        ordenes = json.loads(d["commands"])
        assert len(ordenes) <= 20
        self.mandado.append(ordenes)
        self.hace(ordenes)
        return {}

    def trazos(self, marco, desde, tope, plazo_ms):
        """Lo que contesta el guion de las lineas: cada objeto, un cuadrado. De dos en dos, para que haya que seguir."""
        if self.sin_lineas:
            raise Fallo("SCRIPT_ERROR: no", "MCP_FALLO", 502)
        pasa, todos, crudo = 32767 / max(marco[2] - marco[0], marco[3] - marco[1]), sorted(self.o, key=lambda h: int(h, 16)), b""
        for h in todos[desde:desde + 2]:
            e = self.o[h]
            x0, y0, x1, y1 = (round(v) for v in ((e["x"] - marco[0]) * pasa, (e["y"] - marco[1]) * pasa, (e["x"] + e["w"] - marco[0]) * pasa, (e["y"] + e["w"] - marco[1]) * pasa))
            if min(x0, y0) >= 0 and max(x1, y1) <= 32767:
                crudo += struct.pack("<qHBH10H", int(h, 16), 1, 1, 5, x0, y0, x1, y0, x1, y1, x0, y1, x0, y0)
        return {"resultado": "TRAZADO", "datos": base64.b64encode(gzip.compress(crudo)).decode(), "sigue": desde + 2 if desde + 2 < len(todos) else -1, "puntos": 10, "fuera": 0, "corto": False}

    def huella(self):
        return hashlib.sha256(json.dumps(sorted(self.o.items())).encode()).hexdigest()

    def dwg_send_code(self, d):
        """El guion fijo de LIV, hecho en Python con sus mismas reglas."""
        if d["code"] == guion_cad.TRAZOS and self.codigo:
            return {"ok": True, "result": self.trazos(**d["data"])}
        assert hashlib.sha256(d["code"].encode()).hexdigest() == guion_cad.HUELLA
        if not self.codigo:
            return {"ok": False, "compiled": False, "executed": False, "result": None}
        x, dice = d["data"], lambda que: {"ok": True, "compiled": True, "executed": True, "result": {"resultado": que, "huella": self.huella(), "objetos": len(self.o)}}
        if x["modo"] == "mira":
            sale = dice("MIRADO")
            sale["result"]["archivo"] = str(self.archivo(self.dibujos[self.delante][0]))
            return sale
        if x["espera"] != self.huella():
            return dice("OTRO_DIBUJO")
        self.mandado.append(x["pasos"])
        self.abiertas = self.cerradas & set(x.get("abre") or [])        # al acabar, cada una con su candado
        queda, ordenes = {h: e["capa"] for h, e in self.o.items()}, []
        for p in x["pasos"]:
            suyos = [h for h, c in queda.items() if p["que"] in ("escala", "mueve") or c in p["de"]]
            if (self.cerradas - self.abiertas) & {queda[h] for h in suyos}:
                return dice("CAPA_BLOQUEADA")
            if p["que"] == "borra":
                ordenes.append({"cmd": "erase_entities", "params": {"handles": suyos}})
                queda = {h: c for h, c in queda.items() if h not in suyos}
            elif p["que"] == "capa":
                ordenes.append({"cmd": "change_layer", "params": {"handles": suyos, "layer": p["a"], "color_index": p.get("color")}})
                queda.update(dict.fromkeys(suyos, p["a"]))
            elif p["que"] == "escala":
                ordenes.append({"cmd": "scale_entities", "params": {"handles": suyos, "basePoint": {"x": p["x"], "y": p["y"]}, "scale": p["factor"]}})
            else:
                assert p["que"] == "mueve"
                ordenes.append({"cmd": "move_entities", "params": {"handles": suyos, "vector": {"x": p["x"], "y": p["y"]}}})
        self.hace(ordenes)
        return dice("CAMBIADO")

    def hace(self, ordenes):
        for o in ordenes:
            p = o["params"]
            for h in p["handles"]:
                e = self.o[h]
                if o["cmd"] == "erase_entities":
                    del self.o[h]
                elif o["cmd"] == "change_layer":
                    e["capa"] = p["layer"]
                    self.colores[p["layer"]] = p.get("color_index")
                elif o["cmd"] == "scale_entities":
                    f, b = p["scale"], p["basePoint"]
                    e.update(x=b["x"] + (e["x"] - b["x"]) * f, y=b["y"] + (e["y"] - b["y"]) * f, w=e["w"] * f)
                else:
                    e.update(x=e["x"] + p["vector"]["x"] + self.redondeo, y=e["y"] + p["vector"]["y"])

    def dwg_zoom_extents(self, _d):
        return {}

    def dwg_zoom_to_entity(self, d):
        self.enfocado = d["handle"]
        return {}


PLANTA = [("A1", "MURO", 100, 50), ("A2", "MURO", 109, 50), ("A3", "PUERTA", 100, 59), ("A4", "PUERTA", 109, 59),
          ("B1", "M-DUCTO", 103, 53), ("B2", "M-DUCTO", 104, 53), ("B3", "GAS", 105, 55)]


class ConPlano(unittest.TestCase):
    scripts = True

    def setUp(self):
        casa_de_prueba(self)
        llaves.guarda("autocad", puesta=True, scripts=self.scripts)
        self.acad = Acad(PLANTA)
        for parche in (mock.patch.object(programas, "valida"), mock.patch.object(enlaces.ACTIVOS, "llama", side_effect=lambda *a, **k: self.acad(*a, **k)),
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
        self.assertIn("Hecho y comprobado. 4 comprobados por capa y caja.", self.aprueba(**self.TODO))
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
        self.assertEqual(self.acad.colores, {"INSTALACIONES": 3})
        self.assertIn("comprobado", self.aprueba(pasos=[{"que": "capas", "cambios": [{"de": ["PUERTA"], "a": "muro"}]}]), "la misma capa, escrita de otra manera")
        self.assertEqual({o["capa"] for o in self.acad.o.values()}, {"INSTALACIONES", "MURO"})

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
        self.acad.a_medias = True
        with self.assertRaisesRegex(Fallo, "leer el dibujo entero"):
            plano.propone({"pasos": [{"que": "centrar"}]})
        self.assertEqual(self.acad.mandado, [])

    def test_something_lost_far_away_does_not_move_the_centre(self):
        self.acad = Acad(PLANTA + [("Z9", "MURO", 9e6, 9e6)])
        suya = plano.propone({"pasos": [{"que": "centrar"}]})
        self.assertIn("Hay un objeto suelto muy lejos", suya.datos["ojo"][-1])
        plano.hace({"pasos": [{"que": "centrar"}]}, suya)
        self.assertEqual((self.acad.o["A1"]["x"], self.acad.o["A1"]["y"]), (-5, -5))

    def test_a_big_plan_still_fits_in_the_twenty_orders(self):
        self.acad = Acad([(f"{i:X}", "MURO" if i % 3 else "GAS", i % 50, i // 50) for i in range(3000)], pagina=1000)
        self.aprueba(pasos=[{"que": "limpiar", "quitar": ["GAS"]}, {"que": "escalar", "factor": 2}, {"que": "centrar"}])
        self.assertLessEqual(len(self.acad.mandado[0]), 20)
        self.assertEqual(len(self.acad.o), 2000)


class ConElConectorTests(PlanoTests):
    """Lo mismo con el codigo apagado en LIV: sin el guion, por el conector."""
    scripts = False

    def test_the_card_says_what_it_does_not_cover(self):
        self.assertIn("No edites el dibujo hasta que termine", plano.claro(plano.propone(self.TODO))["ojo"][0])
        self.assertNotIn("dwg_send_code", self.acad.pedido)

    def test_locked_layers_are_said_and_nothing_is_touched(self):
        self.acad.cerradas = {"MURO"}
        with self.assertRaisesRegex(Fallo, "bloqueadas.*MURO.*enciende los scripts"):
            plano.propone({"pasos": [{"que": "centrar"}]})
        self.assertEqual(self.acad.mandado, [])

    def test_an_object_moved_before_the_yes_is_seen(self):
        suya = plano.propone(self.TODO)
        self.acad.o["B3"]["x"] += 1
        with self.assertRaisesRegex(Fallo, "ha cambiado desde que lo aprobaste"):
            plano.hace(self.TODO, suya)
        self.assertEqual(self.acad.mandado, [])


class ConElGuionTests(ConPlano):
    """El guion fijo: AutoCAD mira que el dibujo sea el aprobado en el mismo instante en que lo cambia."""
    TODO = PlanoTests.TODO

    def test_a_change_in_the_last_instant_is_refused_by_autocad(self):
        """La persona saca un objeto de GAS para conservarlo justo entonces. Ni se borra ni se toca nada."""
        self.assertNotIn("No edites", " ".join(plano.claro(plano.propone(self.TODO)).get("ojo") or []))
        suya, veces = plano.propone(self.TODO), []

        def ahora(h):
            if h == "dwg_send_code":
                veces.append(h)
                self.acad.o["B3"]["capa"] = "MURO"
        self.acad.entre = ahora
        with self.assertRaisesRegex(Fallo, "ha cambiado desde que lo aprobaste"):
            plano.hace(self.TODO, suya)
        self.assertEqual((len(veces), self.acad.mandado, len(self.acad.o)), (1, [], 7))

    def test_locked_layers_are_opened_only_for_this_and_said_in_the_card(self):
        self.acad.cerradas = {"MURO", "GAS", "VACIA"}
        suya = plano.propone(self.TODO)
        ojo = plano.claro(suya)["ojo"][0]
        self.assertEqual(ojo, "Hay 2 capas bloqueadas: GAS, MURO. Las desbloqueo solo para este cambio y las dejo bloqueadas otra vez. De ellas se borra un objeto.")
        self.assertIn("OJO: " + ojo, suya.detalle)
        self.assertEqual((self.acad.mandado, self.acad.abiertas), ([], set()), "sin su clic no se abre ninguna")
        dice = plano.hace(self.TODO, suya)
        self.assertEqual(self.acad.abiertas, {"GAS", "MURO"}, "VACIA no hacia falta y no se toca")
        self.assertIn("Hecho y comprobado", dice)
        self.assertIn("Siguen bloqueadas, comprobado: GAS, MURO.", dice)
        self.assertEqual({o["capa"] for o in self.acad.o.values()}, {"MURO", "PUERTA"})

    def test_one_locked_layer_from_which_nothing_is_erased(self):
        self.acad.cerradas = {"MURO"}
        suya = plano.propone({"pasos": [{"que": "centrar"}]})
        self.assertEqual(suya.datos["ojo"][0], "La capa «MURO» está bloqueada. La desbloqueo solo para este cambio y la dejo bloqueada otra vez.")
        self.assertIn("Sigue bloqueada, comprobado: MURO.", plano.hace({"pasos": [{"que": "centrar"}]}, suya))

    def test_a_locked_layer_that_receives_objects_is_opened_too(self):
        self.acad.cerradas = {"MURO"}
        pasos = {"pasos": [{"que": "capas", "cambios": [{"de": ["PUERTA"], "a": "muro"}]}]}
        suya = plano.propone(pasos)
        self.assertEqual(suya.datos["abre"], ["MURO"])
        self.assertIn("comprobado", plano.hace(pasos, suya))

    def test_locked_layers_the_change_does_not_touch_are_not_mentioned(self):
        self.acad.cerradas = {"MURO"}
        suya = plano.propone({"pasos": [{"que": "limpiar", "quitar": ["GAS"]}]})
        self.assertEqual((suya.datos["abre"], "bloque" in suya.detalle), ([], False))

    def test_a_layer_left_open_is_told_and_never_taken_for_granted(self):
        self.acad.cerradas = {"MURO"}
        suya, real = plano.propone(self.TODO), self.acad.dwg_send_code

        def deja_abierta(d):
            sale = real(d)
            if d["data"]["modo"] == "cambia":
                self.acad.cerradas = set()
            return sale
        with mock.patch.object(self.acad, "dwg_send_code", create=True, side_effect=deja_abierta):
            dice = plano.hace(self.TODO, suya)
        self.assertIn("OJO, díselo a la persona: Estas capas han quedado desbloqueadas: MURO. Bloquéalas en AutoCAD.", dice)
        self.assertNotIn("Sigue bloqueada", dice)

    def test_if_it_cannot_look_at_the_locks_it_says_so(self):
        self.acad.cerradas = {"MURO"}
        suya = plano.propone(self.TODO)
        with mock.patch.object(plano, "_capas", side_effect=Fallo("no contesta", "MCP_FALLO", 502)):
            self.assertIn("No he podido mirar si estas capas siguen bloqueadas: MURO.", plano.hace(self.TODO, suya))

    def test_without_the_script_a_locked_layer_stops_it(self):
        self.acad.cerradas, self.acad.codigo = {"MURO"}, False
        with self.assertRaisesRegex(Fallo, "bloqueadas.*MURO.*Desbloquéalas y vuelve a pedirlo\\.$"):
            plano.propone(self.TODO)

    def test_a_layer_locked_after_the_yes(self):
        """La que no estaba en la tarjeta no se abre, aunque haya permiso para otra."""
        self.acad.cerradas = {"PUERTA"}
        suya = plano.propone(self.TODO)
        self.acad.cerradas = {"PUERTA", "MURO"}
        with self.assertRaisesRegex(Fallo, "no estaba en la tarjeta"):
            plano.hace(self.TODO, suya)
        self.assertEqual(len(self.acad.o), 7)

    def test_if_autocad_does_not_take_the_script_the_connector_does_it(self):
        self.acad.codigo = False
        suya = plano.propone(self.TODO)
        self.assertEqual(suya.datos["huella"], "")
        self.assertIn("comprobado", plano.hace(self.TODO, suya))
        self.assertEqual(self.acad.mandado[0][0]["cmd"], "erase_entities")

    def test_a_script_that_breaks_is_not_used_again_this_time(self):
        suya, real = plano.propone(self.TODO), self.acad.dwg_send_code
        with mock.patch.object(self.acad, "dwg_send_code", create=True, side_effect=lambda d: {"ok": False, "compiled": True, "executed": True, "error": "x"}
                               if d["data"]["modo"] == "cambia" else real(d)), self.assertRaisesRegex(Fallo, "El plano está como antes") as f:
            plano.hace(self.TODO, suya)
        self.assertEqual(f.exception.code, "PLANO_NO_SE_HIZO")
        self.assertEqual(plano.propone(self.TODO).datos["huella"], "")

    def test_a_drawing_that_moves_while_it_is_read_is_not_proposed(self):
        def baila(h):
            if h == "dwg_query_entities":
                self.acad.o["A1"]["x"] += 1
        self.acad.entre = baila
        with self.assertRaisesRegex(Fallo, "está cambiando mientras lo leo"):
            plano.propone(self.TODO)


class CopiaTests(ConPlano):
    """Antes de tocar nada, una copia del archivo: byte a byte."""
    PASO = {"pasos": [{"que": "limpiar", "quitar": ["GAS"]}]}

    def copias(self):
        return sorted(copia_plano.carpeta().iterdir()) if copia_plano.carpeta().is_dir() else []

    def test_the_copy_is_the_file_and_the_original_is_not_touched(self):
        ruta = self.acad.archivo("Planta.dwg")
        antes = ruta.read_bytes()
        dicho = self.aprueba(**self.PASO)
        una, = self.copias()
        self.assertEqual((una.read_bytes(), ruta.read_bytes()), (antes, antes))
        self.assertRegex(una.name, r"^Planta · antes de LIV \d{4}-\d\d-\d\d \d{6}\.dwg$")
        self.assertIn(una.name, dicho)
        self.aprueba(pasos=[{"que": "centrar"}])
        self.assertEqual(self.copias(), [una], "el archivo no ha cambiado: vale la misma")
        ruta.write_bytes(b"guardado")
        self.aprueba(pasos=[{"que": "escalar", "factor": 2}])
        self.assertEqual(len(self.copias()), 2)

    def test_without_a_copy_the_drawing_is_not_changed(self):
        suya = plano.propone(self.PASO)
        with mock.patch.object(copia_plano.os, "replace", side_effect=OSError("lleno")), self.assertRaisesRegex(Fallo, "copia del plano antes de cambiarlo, así que no lo he tocado"):
            plano.hace(self.PASO, suya)
        self.assertEqual((self.acad.mandado, self.copias()), ([], []))

    def test_a_drawing_with_no_file_is_not_changed(self):
        self.acad.archivo = lambda t: ""
        with self.assertRaisesRegex(Fallo, "no está guardado en un archivo"):
            plano.propone(self.PASO)

    def test_after_an_autosave_the_copy_is_still_of_the_drawing(self):
        """AutoCAD da entonces la ruta del temporal: se copia el plano de verdad, o nada."""
        self.acad.temporal = str(lugar.AGENTE / "Planta_1_1_4321.sv$")
        (lugar.AGENTE / "Planta_1_1_4321.sv$").write_bytes(b"temporal")
        self.aprueba(**self.PASO)
        self.assertEqual(self.copias()[0].read_bytes(), self.acad.archivo("Planta.dwg").read_bytes())
        plano._SIN_GUION.append(1)
        with self.assertRaisesRegex(Fallo, "no me dice bien cuál es el archivo"):
            plano.propone({"pasos": [{"que": "centrar"}]})

    def test_what_is_not_saved_is_said_before_the_yes(self):
        for sin, dice in ((True, "Tienes cambios sin guardar"), (None, "No sé si tienes cambios sin guardar"), (False, "")):
            self.acad.sin_guardar = sin
            ojo = " ".join(plano.claro(plano.propone(self.PASO)).get("ojo") or [])
            self.assertEqual("sin guardar" in ojo, bool(dice))
            self.assertIn(dice, ojo)

    def test_the_old_ones_go_and_the_rest_of_the_folder_does_not(self):
        suelta = copia_plano.carpeta() / "Planta · la buena.dwg"
        suelta.parent.mkdir(parents=True)
        suelta.write_bytes(b"de la persona")
        ruta = self.acad.archivo("Planta.dwg")
        for i in range(copia_plano.GUARDA + 4):
            ruta.write_bytes(b"version %d" % i)
            copia_plano.haz(ruta)
        suyas = [r for r in self.copias() if r != suelta]
        self.assertEqual(len(suyas), copia_plano.GUARDA)
        self.assertIn(b"version %d" % (copia_plano.GUARDA + 3), [r.read_bytes() for r in suyas])
        self.assertTrue(suelta.is_file())


class ComprobarTests(ConPlano):
    """Hecho es una cosa y comprobado otra."""
    TODO = PlanoTests.TODO

    def test_one_object_inside_left_behind_is_seen(self):
        """El ancho y el alto del plano no cambian: solo se ve mirando objeto por objeto."""
        real = self.acad.hace

        def uno_menos(ordenes):
            for o in ordenes:
                if o["cmd"] == "scale_entities":
                    o["params"]["handles"].remove("B1")
            real(ordenes)
        self.acad.hace = uno_menos
        paso = {"pasos": [{"que": "escalar", "de": "m", "a": "mm"}]}
        with self.assertRaises(Fallo) as f:
            self.aprueba(**paso)
        self.assertEqual(f.exception.code, "PLANO_PARCIAL")
        self.assertIn("un objeto no ha quedado como se esperaba, en las capas: M-DUCTO (1)", str(f.exception))
        self.assertIn("una línea de la capa «M-DUCTO» (código B1): se ha quedado como estaba, sin cambiar", str(f.exception))
        self.assertIn("El porqué no consta", str(f.exception))
        self.assertIn("un objeto no ha quedado como se esperaba: una línea de la capa «M-DUCTO» (código B1)", f.exception.claro)
        self.assertIn("Te lo he dejado centrado en AutoCAD", f.exception.claro)
        self.assertEqual(self.acad.enfocado, "B1")
        self.assertIn("código B1", declara.cambios({}), "y se puede preguntar despues")

    def test_each_thing_that_can_go_wrong_with_one_is_said_by_its_name(self):
        O, base = ev.Objeto, (0, 0, 0, 10, 2, 0)
        antes = {h: O("BlockReference", "MUROS", base, (0.0, 0.0, 0.0)) for h in "ABCDE"}
        debe = {h: O("BlockReference", "OTRA" if h == "C" else "MUROS", (0, 0, 0, 100, 20, 0), (0.0, 0.0, 0.0)) for h in "ABCD"}
        hay = {"A": O("BlockReference", "MUROS", (0, 0, 0, 101.5, 20, 0), (0.0, 0.0, 0.0)), "B": O("BlockReference", "MUROS", (3, 0, 0, 103, 20, 0), (3.0, 0.0, 0.0)),
               "C": O("BlockReference", "MUROS", (0, 0, 0, 100, 20, 0), (0.0, 0.0, 0.0)), "E": antes["E"]}
        _que, como = ev.observa(ev.Foto("d", "s:1", antes), debe, ev.Foto("d", "s:2", hay))
        dicho = {c.id: orden_cad.que_le_pasa(c) for c in como.casos}
        self.assertEqual({h: d.split("): ")[1] for h, d in dicho.items()}, {
            "A": "mide 101,5 × 20 y debía medir 100 × 20", "B": "está a 3 unidades de donde debía", "C": "tenía que pasar a «OTRA» y sigue en la suya",
            "D": "ha desaparecido", "E": "tenía que borrarse y sigue ahí"})
        self.assertTrue(dicho["A"].startswith("un bloque de la capa «MUROS» (código A)"))

    def test_rounding_like_his_autocad_is_forgiven_and_a_tenth_is_not(self):
        lejos = [(h, c, x + 6.2e6, y) for h, c, x, y in PLANTA]
        for baila, bien in ((0.0002, True), (0.5, False)):
            with self.subTest(baila=baila):
                self.acad = Acad(lejos)
                self.acad.redondeo = baila
                if bien:
                    self.assertIn("Hecho y comprobado", self.aprueba(**self.TODO))
                else:
                    with self.assertRaises(Fallo) as f:
                        self.aprueba(**self.TODO)
                    self.assertEqual(f.exception.code, "PLANO_PARCIAL")

    def test_so_far_away_that_it_cannot_be_checked_it_says_so(self):
        self.acad = Acad([(h, c, x + 6e9, y) for h, c, x, y in PLANTA])
        self.assertIn("Hecho, según el programa. No lo he podido comprobar.", self.aprueba(pasos=[{"que": "escalar", "factor": 2}]))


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
        programas.valida.side_effect = lambda a: (p, a["herramienta"], a["datos"], "cambia" if a["herramienta"] == "dwg_erase_entities" else "lee",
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
                programas.valida.side_effect = None
                self.acad = Acad(PLANTA)
                una, tarjeta = pide()
                self.assertEqual(tarjeta["claro"]["donde"], "AutoCAD · Planta.dwg")
                self.acad.abre("d2", "Otra.dwg", PLANTA)
                with self.assertRaises(Fallo):    # al cambiar de dibujo, primero lo dice y pide mirarlo
                    autocad.confirma()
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
            autocad.confirma()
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
            dice.append(autocad.CAD.acquire(blocking=False))
            if dice[0]:
                autocad.CAD.release()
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
        programas.valida.side_effect = lambda args: (programas.POR_ID["revit"], args["herramienta"], {}, programas.clase(programas.POR_ID["revit"], args["herramienta"], {}), {"herramientas": []})
        a.turno("qué proyecto está abierto en Revit", lambda e: None)
        self.assertEqual({p["model"] for p in self.red.pedidos}, {nube.RAPIDO})
        a = self.agente(self.usa("usar_programa", {"programa": "revit", "herramienta": "create_wall", "datos": {}}), self.fin())
        visto = []
        with mock.patch.object(ejecuta_revit, "para_pedir", return_value={"programa": "revit", "pid": 7, "id": "p", "titulo": "Torre.rvt", "archivo": ""}):
            a.turno("levanta un muro en Revit", visto.append)
        self.assertTrue(any(e["t"] == "permiso" for e in visto), visto)
        self.assertEqual([p["model"] for p in self.red.pedidos], [nube.RAPIDO, nube.CAPAZ])

    def test_saying_how_it_ended_waits_for_the_click(self):
        """De punta a punta: el agente lo pide, sale la tarjeta y solo el clic lo apunta."""
        apunte = control.Apunte({"pid": 7, "id": "d1"}, "plano_autocad", [], [], {"dibujo": "Planta.dwg", "que": "Centrar el plano"})
        apunte.envia()
        apunte.responde(ev.op.SIN_RESPUESTA, "LO_QUE_SEA")
        apunte.observa("ilegible")
        a, visto = self.agente(self.usa("cambios_en_planos", {"resuelve": "no_se_hizo"}), self.fin(), self.fin()), []
        a.turno("mira, el plano no se ha movido", visto.append)
        tarjeta, = [e for e in visto if e["t"] == "permiso"]
        self.assertEqual((tarjeta["claro"]["donde"], tarjeta["claro"]["si"]), ("AutoCAD · Planta.dwg", "Sí, es así"))
        self.assertEqual(almacen.lista(1)[0].op.estado, "incierta")
        a.decide(tarjeta["n"], True, visto.append)
        self.assertEqual(almacen.lista(1)[0].op.estado, "resuelta_por_ti")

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
