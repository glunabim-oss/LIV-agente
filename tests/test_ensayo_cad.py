"""El ensayo de AutoCAD contra uno de mentira que se porta como el conector que lei: que nunca toque el original, que el
informe no diga de quien es el plano y que cuente lo que ha pasado, tambien cuando AutoCAD no se porta bien."""
import hashlib
import json
import math
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from nucleo import autocad, ensayo_cad, enlaces, evidencia_cad as ev, guion_cad, llaves, lugar, operaciones as op, plano, programas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

SECRETO = "Hospital de Talca"
PLANTA = [("A1", "Line", "MURO", 100, 50), ("A2", "Line", "MURO", 109, 50), ("A3", "Polyline", "PUERTA", 100, 59), ("B1", "Circle", "M-DUCTO", 103, 53),
          ("B3", "BlockReference", "GAS", 105, 55), ("C1", "MText", "TEXTOS " + SECRETO, 104, 57), ("D1", "Line", "CERRADA", 101, 52)]


def ficha(error, **mas):
    """Como lo manda el conector: su hoja entera, con el error al final."""
    return Fallo(json.dumps({"id": "x", "ok": False, "result": mas or None, "error": error}), "MCP_FALLO", 502)


class Acad:
    """Un AutoCAD con varios dibujos, contador de cambios, cola y un conector que recuerda uno."""
    LEEN = {"dwg_get_current_target", "dwg_list_available_targets", "dwg_switch_target", "dwg_list_open_documents", "dwg_query_entities",
            "dwg_get_drawing_info", "dwg_list_layers", "dwg_zoom_extents"}

    def __init__(self, carpeta):
        self.planta = {h: {"tipo": t, "capa": c, "caja": [x, y, 0, x + 1, y + 1, 0]} for h, t, c, x, y in PLANTA}
        self.docs, self.delante, self.fijado, self.serie = {}, None, None, 0
        self.escrito, self.cola, self.ocupado = [], None, 0
        self.niega, self.guarda_bien, self.redondeo, self.cortado, self.lento = True, True, 0.0, threading.Event(), False
        self.original = Path(carpeta) / f"{SECRETO}.dwg"
        self.original.write_bytes(b"AC1032" + bytes(range(256)) * 40)
        self.abre(self.original)
        self.cerrado, self.papel = False, False

    # ───── lo que hace la persona ─────
    def abre(self, ruta):
        self.serie += 1
        cual = f"doc{self.serie}"
        self.docs[cual] = {"ruta": Path(ruta), "objetos": json.loads(json.dumps(self.planta)), "sesion": f"s{self.serie}", "n": 5, "pasos": [], "hechos": []}
        self.delante = cual
        return cual

    def pulsa(self, texto):
        """Las respuestas de la persona en la consola."""
        d = self.docs[self.delante]
        if "pestaña «Modelo»" in texto:
            self.papel, d["n"] = False, d["n"] + 1
        elif "Ctrl+Z" in texto and d["pasos"]:
            d["hechos"].append(json.loads(json.dumps(d["objetos"])))
            d["objetos"], d["n"] = d["pasos"].pop(), d["n"] + 1
        elif "Ctrl+Y" in texto and d["hechos"]:
            d["objetos"], d["n"] = d["hechos"].pop(), d["n"] + 1
        elif "cierra el dibujo" in texto:
            suyo = next(c for c, d in self.docs.items() if d["ruta"].name in texto)
            del self.docs[suyo]
            self.delante = next(iter(self.docs))
        elif "¿Lo has visto" in texto:
            return "S"
        elif "Escribe SI" in texto:
            return "SI"
        elif "Número" in texto:
            return "1"
        return ""

    # ───── el conector ─────
    def __call__(self, _p, h, datos, plazo=0):
        if h in ("dwg_query_entities", "dwg_list_open_documents") and self.ocupado:
            self.ocupado -= 1
            if not self.ocupado and self.cola:
                self.cola, hace = None, self.cola
                hace()
            raise ficha("HOST_BUSY: AutoCAD is busy (a long operation); the command was not started and will not run later.")
        if h not in self.LEEN:
            if self.fijado is None:
                raise ficha("TARGET_UNCONFIRMED: verify before writes.")
            if self.niega and h != "dwg_open_drawing" and self.fijado != self.delante:
                raise ficha("DOCUMENT_CHANGED: the active drawing changed; command was not started.")
            if h not in ("dwg_open_drawing", "dwg_activate_document"):
                self.escrito.append((self.docs[self.delante]["ruta"], h))
        return json.dumps({"ok": True, "result": getattr(self, h)(datos)})

    def dwg_get_current_target(self, _d):
        return {"state": "bound" if self.fijado else "none", "pid": 7 if self.fijado else None}

    def dwg_list_available_targets(self, _d):
        return {"targets": [] if self.cerrado else [{"pid": 7}]}

    def dwg_switch_target(self, d):
        espera = d.get("expected_document_id") or (None if d.get("rebind") else self.fijado)
        if espera and espera != self.delante:
            raise ficha("DOCUMENT_CHANGED: verification expected another document_id. Previous binding was preserved.")
        self.fijado = self.delante
        return {"document_id": self.delante, "document_title": str(self.docs[self.delante]["ruta"])}

    def dwg_list_open_documents(self, _d):
        return {"documents": [{"name": d["ruta"].name, "path": str(d["ruta"]), "document_id": c, "active": c == self.delante, "has_unsaved_changes": d["n"] > 5}
                              for c, d in self.docs.items()]}

    def dwg_open_drawing(self, d):
        assert Path(d["path"]).is_file()
        self.abre(d["path"])
        return {"opened": True}

    def dwg_activate_document(self, d):
        self.delante = d["document_id"]
        return {}

    def dwg_get_drawing_info(self, _d):
        papel = self.papel and self.docs[self.delante]["ruta"] != self.original
        return {"drawing_name": SECRETO, "insunits": "Meters", "current_space": "paper" if papel else "model", "current_layout": SECRETO if papel else "Model"}

    def dwg_list_layers(self, _d):
        return {"layers": [{"name": o["capa"], "is_locked": o["capa"] == "CERRADA"} for o in self.planta.values()]}

    def dwg_zoom_extents(self, _d):
        return {}

    def dwg_query_entities(self, d):
        doc, todos = self.docs[self.delante], sorted(self.docs[self.delante]["objetos"].items())
        desde, cabe = int(d.get("cursor") or 0), min(3, d.get("limit") or 3)
        van, fin = todos[desde:desde + cabe], desde + cabe >= len(todos)
        filas = [{"handle": h, "type": o["tipo"], "layer": o["capa"], "extents": {"min": dict(zip("xyz", o["caja"][:3])), "max": dict(zip("xyz", o["caja"][3:]))},
                  "position": dict(zip("xyz", o["caja"][:3])) if o["tipo"] in ("MText", "BlockReference") else None} for h, o in van]
        return {"entities": filas, "document_id": self.delante, "snapshot": f"{doc['sesion']}:m:{doc['n']}:x",
                "output": {"complete": fin, "next_calls": [] if fin else [{"tool": "x", "arguments": {**d, "cursor": str(desde + cabe)}}]}}

    def _cambia(self, doc, ordenes):
        antes = json.loads(json.dumps(doc["objetos"]))
        for i, o in enumerate(ordenes):
            p = o["params"]
            for h in p["handles"]:
                if h not in doc["objetos"] or doc["objetos"][h]["capa"] == "CERRADA":
                    doc["objetos"] = antes
                    raise ficha(f"BATCH_ROLLED_BACK: step {i} failed; transaction rolled back.", results=[{"error": "entity not found"}], rolled_back=True)
                e = doc["objetos"][h]
                if o["cmd"] == "scale_entities":
                    b = [p["basePoint"][k] for k in "xyz"] * 2
                    e["caja"] = [b[j] + (v - b[j]) * p["scale"] + self.redondeo for j, v in enumerate(e["caja"])]
                    if e["tipo"] == "MText":      # al escalar, AutoCAD vuelve a medir el texto
                        e["caja"][3] += p["scale"] / 7
                else:
                    e["caja"] = [v + [p["vector"][k] for k in "xyz"][j % 3] for j, v in enumerate(e["caja"])]
        doc["pasos"].append(antes)
        doc["n"] += 1

    def dwg_batch_execute(self, d):
        assert d["atomic"] is True
        ordenes = json.loads(d["commands"])
        assert len(ordenes) <= 20
        doc = self.docs[self.delante]
        if self.lento and len(ordenes) == 19:
            self._tarda(lambda: self._cambia(doc, ordenes))
        self._cambia(doc, ordenes)
        return {}

    def _tarda(self, hace):
        self.cola, self.ocupado = hace, 4
        raise ficha("plugin read timeout; host work may still be running. Inspect its outcome before retrying writes.")

    @staticmethod
    def _huella(doc):
        return hashlib.sha256(json.dumps(sorted(doc["objetos"].items())).encode()).hexdigest()

    def dwg_send_code(self, d):
        assert hashlib.sha256(d["code"].encode()).hexdigest() == guion_cad.HUELLA
        doc, x = self.docs[self.delante], d["data"]
        dice = lambda que, **mas: {"ok": True, "compiled": True, "result": {"resultado": que, "huella": self._huella(doc), "objetos": len(doc["objetos"]), **mas}}      # noqa: E731
        if x["modo"] == "mira":
            return dice("MIRADO")
        if self.guarda_bien and x["espera"] != self._huella(doc):
            return dice("OTRO_DIBUJO")
        paso, = x["pasos"]
        assert paso["que"] == "mueve"
        hace = lambda: self._cambia(doc, [{"cmd": "move_entities", "params": {"handles": x["solo"], "vector": {"x": paso["x"], "y": 0, "z": 0}}}])      # noqa: E731
        if x.get("tarda_ms", 0) > 30000:
            self._tarda(hace)
        if x.get("tarda_ms"):                     # aqui le cortan el conector: AutoCAD sigue con lo suyo
            self.cola, self.ocupado = hace, 3
            assert self.cortado.wait(20)
            raise Fallo("El conector se ha cerrado de golpe con eso.", "ENLACE_CAIDO", 502)
        hace()
        return dice("CAMBIADO", movidos=1)

    def corta(self, *_a):
        self.fijado = None                        # un conector nuevo no recuerda nada
        self.cortado.set()


class Montado(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        aparte = tempfile.TemporaryDirectory()
        self.addCleanup(aparte.cleanup)
        llaves.guarda("autocad", puesta=True, scripts=True)
        self.acad, self.dicho = Acad(aparte.name), []
        for parche in (mock.patch.object(programas, "valida"), mock.patch.object(enlaces.ACTIVOS, "llama", side_effect=lambda *a, **k: self.acad(*a, **k)),
                       mock.patch.object(enlaces.ACTIVOS, "cierra", side_effect=self.acad.corta),
                       mock.patch.object(programas._mcp(), "_resultado", side_effect=lambda dicho, cabe: dicho)):
            parche.start()
            self.addCleanup(parche.stop)

    def ensaya(self, responde=None, dicho=None):
        esperas = threading.Event()
        e = ensayo_cad.Ensayo(di=lambda *q: self.dicho.append(" ".join(map(str, q))), pregunta=responde or self.acad.pulsa, duerme=lambda s: esperas.wait(.3 if s >= 3 else .01))
        return e.corre(str(self.acad.original) if dicho is None else dicho)


class EnteroTests(Montado):
    def test_the_seven_questions_get_their_answer(self):
        antes = json.loads(json.dumps(self.acad.docs["doc1"]["objetos"]))
        informe = self.ensaya()
        p = informe["pasos"]
        self.assertFalse({k: v for k, v in p.items() if "fallo" in v})
        self.assertTrue(p["1_contador"]["quieto_a_los_3_s"] and p["1_contador"]["encuadrar_no_lo_mueve"])
        self.assertEqual(p["1_contador"]["editar"]["observado"], op.COMO_EL_RESULTADO)
        self.assertEqual((p["1_contador"]["deshacer"]["observado"], p["1_contador"]["deshacer"]["lo_mueve"]), (op.COMO_ANTES, True))
        self.assertEqual(p["1_contador"]["rehacer"]["observado"], op.COMO_EL_RESULTADO)
        self.assertEqual((p["1_contador"]["se_vio"], p["1_contador"]["deshacer"]["con"]), (True, "ctrl_z"))
        self.assertEqual((p["2_lectura"]["objetos"], p["2_lectura"]["unidad"], p["2_lectura"]["se_recalculan"]), (7, "m", 1))
        self.assertEqual((p["3_largo"]["sabido"], p["3_largo"]["codigo"], p["3_largo"]["observado"]), (op.SIN_RESPUESTA, "READ_TIMEOUT", op.COMO_EL_RESULTADO))
        self.assertGreater(p["3_largo"]["lectura"]["antes_dijo"]["HOST_BUSY"], 0)
        self.assertEqual((p["4_otro_delante"]["sabido"], p["4_otro_delante"]["codigo"], p["4_otro_delante"]["fijar_la_1_con_la_2_delante"]),
                         (op.RECHAZADO, "DOCUMENT_CHANGED", "AUTOCAD_OTRO"))
        self.assertEqual(p["5_protegida"]["con_el_dibujo_cambiado"], {"dice": "OTRO_DIBUJO", "no_toca_nada": True})
        self.assertEqual(p["5_protegida"]["con_el_dibujo_aprobado"]["observado"], op.COMO_EL_RESULTADO)
        self.assertEqual((p["6_desvio"]["por_1000"]["observado"], p["6_desvio"]["bloqueados"]), (op.COMO_EL_RESULTADO, 1))
        self.assertGreater(p["6_desvio"]["por_1000"]["por_tipo"]["MText"]["caja"], 100)      # su caja no sirve para comprobar
        self.assertEqual((p["7_cortada"]["cortado_a_medias"], p["7_cortada"]["sabido"], p["7_cortada"]["observado"]), (True, op.SIN_RESPUESTA, op.COMO_EL_RESULTADO))
        self.assertEqual(p["7_reabierta"], {"dibujo_nuevo": True, "sesion_nueva": True})
        self.assertEqual(informe["capacidades"], {"con_el_conector": {"al_escribir": "destino", "atomico": True}, "con_el_guion": {"al_escribir": "estado"}})
        self.assertTrue(informe["original_intacto"] and informe["copias_sin_guardar"])
        self.assertEqual(self.acad.docs["doc1"]["objetos"], antes)
        self.assertEqual({r.parent for r, _h in self.acad.escrito}, {lugar.ENSAYO})

    def test_the_report_does_not_say_whose_drawing_it_is(self):
        informe = json.dumps(self.ensaya(), ensure_ascii=False)
        for suyo in (SECRETO, "Talca", "MURO", "M-DUCTO", "GAS", ".dwg", str(self.acad.original.parent)):
            self.assertNotIn(suyo, informe)

    def test_without_a_yes_there_is_no_code(self):
        self.ensaya(lambda t: "" if "Escribe SI" in t else self.acad.pulsa(t))
        self.assertNotIn("dwg_send_code", [h for _r, h in self.acad.escrito])
        self.setUp()
        llaves.guarda("autocad", scripts=False)
        preguntas = []
        informe = self.ensaya(lambda t: preguntas.append(t) or self.acad.pulsa(t))
        self.assertFalse([t for t in preguntas if "Escribe SI" in t])
        self.assertNotIn("dwg_send_code", [h for _r, h in self.acad.escrito])
        self.assertIs(informe["pasos"]["5_protegida"]["hecho"], False)
        self.assertIsNone(informe["capacidades"]["con_el_guion"])
        self.assertEqual(informe["pasos"]["7_cortada"]["observado"], op.COMO_EL_RESULTADO)

    def test_a_heavy_drawing_reaches_the_limit_without_code(self):
        self.acad.lento = True
        e = ensayo_cad.Ensayo(di=lambda *_q: None, pregunta=lambda t: "" if "Escribe SI" in t else self.acad.pulsa(t), duerme=lambda s: None)
        with mock.patch.object(e, "desvio", return_value={"por_1000": {"segundos": 20}}):
            p = e.corre(str(self.acad.original))["pasos"]
        self.assertEqual((p["3_largo"]["sabido"], p["3_largo"]["observado"]), (op.SIN_RESPUESTA, op.COMO_EL_RESULTADO))

    def test_choosing_among_the_open_drawings(self):
        self.assertTrue(self.ensaya(dicho="")["original_intacto"])
        self.assertTrue(any(SECRETO in t for t in self.dicho))        # en su pantalla si sale el nombre


    def test_a_huge_drawing_asks_before_spending_the_afternoon(self):
        with mock.patch.object(ensayo_cad, "DESPACIO", 0):
            informe = self.ensaya(lambda t: "" if "¿Sigo con este?" in t else self.acad.pulsa(t))
            self.assertEqual(list(informe["pasos"]), ["2_lectura"])
            self.assertEqual((informe["seguir_con_uno_lento"], informe["original_intacto"], self.acad.escrito), (False, True, []))
            self.assertIn("minutos", " ".join(self.dicho))
            self.assertIn("7_reabierta", self.ensaya()["pasos"])

    def test_not_connected_is_said_to_the_person_and_not_to_claude(self):
        dicho = []
        with mock.patch.object(autocad, "abre", side_effect=Fallo("x", "PROGRAMA_SIN_CONECTAR", 409)), mock.patch.object(enlaces.ACTIVOS, "cierra_todo"), \
                mock.patch.object(ensayo_cad, "_imprime", side_effect=lambda *q: dicho.append(" ".join(q))):
            self.assertEqual(ensayo_cad.main([]), 1)
        self.assertIn("Abre LIV, conéctalo en «Conexiones»", dicho[0])


class AntesDeEmpezarTests(Montado):
    """Lo que paso la primera vez en su PC: AutoCAD no contestaba, y se entero despues de copiar y de preguntar."""
    def test_autocad_is_checked_first_and_waited_for(self):
        self.acad.cerrado, vueltas = True, []

        def responde(texto):
            if "Cuando esté listo" in texto:
                self.assertFalse(lugar.ENSAYO.exists())       # aun no se ha copiado ni preguntado nada
                vueltas.append(texto)
                self.acad.cerrado = len(vueltas) < 3
                return ""
            return self.acad.pulsa(texto)
        with mock.patch.object(ensayo_cad.pc, "corre", side_effect=[False, True, None]):
            informe = self.ensaya(responde)
        self.assertEqual(len(vueltas), 3)
        dicho = " ".join(self.dicho)
        self.assertIn("AutoCAD no está abierto. Ábrelo", dicho)
        self.assertIn("MCPSTART", dicho)
        self.assertNotIn("PROGRAMA_CERRADO", dicho)
        self.assertIn("7_reabierta", informe["pasos"])

    def test_leaving_there_leaves_nothing_behind(self):
        self.acad.cerrado = True
        with mock.patch.object(ensayo_cad.pc, "corre", return_value=False), self.assertRaises(ensayo_cad.Sale):
            self.ensaya(lambda _t: "N")
        self.assertFalse(lugar.ENSAYO.exists())

    def test_a_stray_key_is_asked_again(self):
        dichos = ["KJSI", "SI"]
        informe = self.ensaya(lambda t: dichos.pop(0) if "Escribe SI" in t else self.acad.pulsa(t))
        self.assertTrue(informe["guion_permitido"])
        self.assertIn("Eso no lo entiendo", " ".join(self.dicho))

    def test_what_was_not_tried_is_not_reported_as_bad(self):
        with mock.patch.object(ensayo_cad.Ensayo, "_abre", side_effect=ficha("HOST_BUSY: AutoCAD is busy")):
            informe = self.ensaya()
        self.assertEqual((informe["cortado"], informe["capacidades"], informe["original_intacto"]), ("HOST_BUSY", None, True))
        self.assertIn("Pulsa Esc en AutoCAD", " ".join(self.dicho))


class LoQueFaltaTests(Montado):
    """Como acabo la segunda vez en su PC: tres preguntas sin respuesta y las demas bien."""
    def deja(self, **cambia):
        pasos = {"2_lectura": {"objetos": 18298}, "1_contador": {"deshacer": {"lo_mueve": True, "observado": op.COMO_EL_RESULTADO}, "se_vio": True}, "atomico": {"sabido": op.REVERTIDO, "queda_como_estaba": True},
                 "5_protegida": {"fallo": "QUERY_CHANGED"}, "4_otro_delante": {"sabido": op.RECHAZADO, "la_1_sigue_igual": True}, "6_desvio": {"por_1000": {"segundos": 2}},
                 "3_largo": {"sabido": op.SIN_RESPUESTA}, "7_cortada": {"sabido": op.SIN_RESPUESTA}, "7_reabierta": {"fallo": "MCP_FALLO"}}
        lugar.ENSAYO.mkdir(parents=True, exist_ok=True)
        (lugar.ENSAYO / ensayo_cad.INFORME).write_text(json.dumps({"conector": "", "pasos": pasos, **cambia}), encoding="utf-8")

    def test_only_what_is_missing_is_done_and_the_rest_is_kept(self):
        self.deja()
        informe = self.ensaya()
        self.assertEqual(sorted(informe["de_antes"]), ["3_largo", "4_otro_delante", "6_desvio", "7_cortada", "atomico"])
        p = informe["pasos"]
        self.assertTrue(p["1_contador"]["deshacer"]["lo_mueve"])
        self.assertEqual(p["5_protegida"]["con_el_dibujo_cambiado"]["dice"], "OTRO_DIBUJO")
        self.assertEqual(p["7_reabierta"], {"dibujo_nuevo": True, "sesion_nueva": True})
        self.assertEqual(p["6_desvio"], {"por_1000": {"segundos": 2}})
        self.assertEqual(informe["capacidades"]["con_el_guion"], {"al_escribir": "estado"})
        self.assertTrue(informe["original_intacto"])

    def test_all_again_if_asked_or_if_the_connector_is_another(self):
        self.deja()
        self.assertNotIn("de_antes", self.ensaya(lambda t: "T" if "escribe T" in t else self.acad.pulsa(t)))
        self.deja(conector="9.9")
        self.assertNotIn("de_antes", self.ensaya())
        (lugar.ENSAYO / ensayo_cad.INFORME).write_text("[1", encoding="utf-8")
        self.assertNotIn("de_antes", self.ensaya())

    def test_an_undo_that_does_nothing_is_tried_twice_and_explained(self):
        informe = self.ensaya(lambda t: "1" if "¿Qué pasó" in t else "" if "Ctrl+Z" in t or "_U" in t else self.acad.pulsa(t))
        self.assertEqual({k: informe["pasos"]["1_contador"]["deshacer"][k] for k in ("lo_mueve", "dice_la_persona")}, {"lo_mueve": False, "dice_la_persona": "no hizo nada"})
        self.assertNotIn("rehacer", informe["pasos"]["1_contador"])

    def test_an_undo_that_undoes_something_else_is_not_taken_for_ours(self):
        """Paso en su PC: Ctrl+Z movio el contador, el dibujo seguia movido y la ventana le dijo «Lo ha deshecho»."""
        preguntas = []

        def responde(t):
            preguntas.append(t)
            if "Ctrl+Z" in t or "_U" in t:
                self.acad.docs[self.acad.delante]["n"] += 1
                return ""
            return "2" if "¿Qué pasó" in t else self.acad.pulsa(t)
        paso = self.ensaya(responde)["pasos"]["1_contador"]
        self.assertEqual({k: paso["deshacer"][k] for k in ("lo_mueve", "volvio", "con", "observado", "dice_la_persona")},
                         {"lo_mueve": True, "volvio": False, "con": "", "observado": op.COMO_EL_RESULTADO, "dice_la_persona": "deshizo otra cosa"})
        self.assertTrue([t for t in preguntas if "_U" in t])
        self.assertFalse([t for t in preguntas if "Lo ha deshecho" in t])
        self.assertNotIn("rehacer", paso)

    def test_if_the_copy_opens_in_a_layout_it_goes_to_the_model_first(self):
        self.acad.papel = True
        informe = self.ensaya()
        paso = informe["pasos"]["1_contador"]
        self.assertEqual((paso["en_modelo"], paso["leer_no_lo_mueve"], paso["deshacer"]["volvio"], paso["deshacer"]["con"], paso["deshacer"]["seguia_en_modelo"]), (True, True, True, "ctrl_z", True))
        self.assertNotIn(SECRETO, json.dumps(informe, ensure_ascii=False))

    def test_in_a_layout_nothing_is_moved_and_it_is_asked_again_next_time(self):
        self.acad.papel, movidos = True, []
        real = self.acad.pulsa

        def responde(t):
            if "¿Lo has visto" in t:
                movidos.append(t)
            return "" if "pestaña «Modelo»" in t else real(t)
        paso = self.ensaya(responde)["pasos"]["1_contador"]
        self.assertEqual((paso["hecho"], paso["en_modelo"], movidos), (False, False, []))
        self.assertFalse(ensayo_cad.CONTESTADA["1_contador"](paso))

    def test_the_change_to_undo_is_one_you_can_see(self):
        """La primera vez se movio un objeto un milimetro: la persona solo vio el encuadre, y con razon dijo que no habia cambio."""
        e = ensayo_cad.Ensayo(di=lambda *_q: None, pregunta=None, duerme=None)
        cajas = {f"{i:X}": ev.Objeto("Line", "T", (float(i), 0, 0, i + (5000.0 if i < 400 else 1.0), 1, 0), None) for i in range(1000)}
        cajas["C"] = ev.Objeto("RotatedDimension", "T", (0, 0, 0, 9e9, 1, 0), None)
        e.base = mock.Mock(objetos=cajas)
        with mock.patch.object(plano, "_capas", return_value={}):
            ids, dx = e._a_la_vista()
        self.assertEqual((len(ids), dx), (300, 540.0))
        self.assertNotIn("C", ids)
        self.assertTrue(all(cajas[h].caja[3] - cajas[h].caja[0] == 5000 for h in ids))

    def test_the_command_is_tried_when_the_keys_do_nothing(self):
        def responde(t):
            return "" if "Ctrl+Z" in t else self.acad.pulsa("Ctrl+Z") if "_U" in t else self.acad.pulsa(t)
        self.assertEqual(self.ensaya(responde)["pasos"]["1_contador"]["deshacer"]["con"], "orden_u")

    def test_when_only_the_undo_is_missing_there_is_no_talk_of_code(self):
        """Como quedo su tercer informe."""
        self.deja()
        self.ensaya()
        ruta = lugar.ENSAYO / ensayo_cad.INFORME
        viejo = json.loads(ruta.read_text(encoding="utf-8"))
        viejo["pasos"].update({"5_protegida": {"con_el_dibujo_cambiado": {"dice": "OTRO_DIBUJO", "no_toca_nada": True},
                                               "con_el_dibujo_aprobado": {"dice": "CAMBIADO", "observado": op.COMO_EL_RESULTADO}},
                               "7_reabierta": {"sesion_nueva": True}, "1_contador": {"deshacer": {"lo_mueve": False, "dice_la_persona": "no hizo nada"}}})
        ruta.write_text(json.dumps(viejo), encoding="utf-8")
        preguntas, self.acad.escrito = [], []
        informe = self.ensaya(lambda t: preguntas.append(t) or self.acad.pulsa(t))
        self.assertFalse([t for t in preguntas if "Escribe SI" in t])
        self.assertNotIn("dwg_send_code", [h for _r, h in self.acad.escrito])
        self.assertEqual(len(informe["de_antes"]), 7)
        self.assertTrue(informe["pasos"]["1_contador"]["deshacer"]["lo_mueve"])
        self.assertEqual(informe["capacidades"]["con_el_guion"], {"al_escribir": "estado"})

    def test_a_read_that_moves_is_read_again_and_counted(self):
        pide, veces = self.acad.dwg_query_entities, []

        def baila(d):
            if d.get("cursor") and len(veces) < 2:
                veces.append(1)
                raise ficha("QUERY_CHANGED: the drawing lifetime or revision changed; restart the query without a cursor.")
            return pide(d)
        with mock.patch.object(self.acad, "dwg_query_entities", side_effect=baila):
            informe = self.ensaya()
        self.assertEqual((len(informe["relecturas"]), informe["pasos"]["2_lectura"]["objetos"]), (2, 7))

    def test_a_script_that_was_not_seen_to_refuse_is_not_judged(self):
        with mock.patch.object(ensayo_cad.Ensayo, "protegida", side_effect=ficha("Odd thing at 5")):
            informe = self.ensaya()
        self.assertEqual(informe["capacidades"]["con_el_guion"], {"al_escribir": "sin determinar"})
        self.assertEqual({k: informe["pasos"]["5_protegida"][k] for k in ("fallo", "pista")}, {"fallo": "MCP_FALLO", "pista": "Odd thing at"})

    def test_autocad_busy_closing_is_waited_for(self):
        abre, veces = self.acad.dwg_open_drawing, []

        def ocupado(d):
            veces.append(1)
            if len(veces) in (2, 3):
                raise ficha("AutoCAD has a command in progress. No drawing was opened; finish or cancel it.")
            return abre(d)
        with mock.patch.object(self.acad, "dwg_open_drawing", side_effect=ocupado):
            self.assertEqual(self.ensaya()["pasos"]["4_otro_delante"]["sabido"], op.RECHAZADO)


class NoEsLaCopiaTests(Montado):
    def test_going_back_to_the_original_stops_the_writing(self):
        """La persona cambia de pestana a su plano a la mitad: desde ahi no se escribe nada en ningun sitio."""
        antes, vueltas = json.dumps(self.acad.docs["doc1"]["objetos"]), []

        def responde(texto):
            dicho = self.acad.pulsa(texto)
            if "Ctrl+Z" in texto:
                self.acad.delante = "doc1"
                vueltas.append(len(self.acad.escrito))
            return dicho
        informe = self.ensaya(responde)
        self.assertEqual(json.dumps(self.acad.docs["doc1"]["objetos"]), antes)
        self.assertNotIn(self.acad.original, [r for r, _h in self.acad.escrito])
        self.assertTrue(informe["original_intacto"])
        self.assertEqual(informe["pasos"]["1_contador"]["nuestro"], "ENSAYO_NO_ES_LA_COPIA")

    def test_even_if_autocad_confuses_the_drawing_the_name_must_be_the_copy(self):
        e = ensayo_cad.Ensayo(di=lambda *_q: None, pregunta=lambda _t: "", duerme=lambda _s: None)
        e.uno = {"id": "doc1", "pid": 7, "titulo": "LIV-ensayo-aa-1.dwg"}
        with self.assertRaises(Fallo) as mal:
            e._manda([e._corre(["A1"], 1)])
        self.assertEqual(mal.exception.code, "ENSAYO_NO_ES_LA_COPIA")
        self.assertEqual(self.acad.escrito, [])

    def test_a_bad_copy_stops_everything(self):
        with mock.patch.object(ensayo_cad.shutil, "copyfile", side_effect=lambda a, b: Path(b).write_bytes(b"x")), self.assertRaises(ensayo_cad.Sale):
            self.ensaya()
        self.assertEqual(len(self.acad.docs), 1)

    def test_something_that_is_not_a_drawing(self):
        otro = self.acad.original.with_suffix(".txt")
        otro.write_text("hola")
        for mal in (str(otro), str(otro.parent / "no-esta.dwg")):
            with self.assertRaises(ensayo_cad.Sale):
                self.ensaya(dicho=mal)

    def test_only_its_own_old_copies_are_deleted(self):
        lugar.ENSAYO.mkdir(parents=True)
        (lugar.ENSAYO / "LIV-ensayo-viejo-1.dwg").write_bytes(b"x")
        (lugar.ENSAYO / "mio.dwg").write_bytes(b"x")
        self.ensaya()
        self.assertFalse((lugar.ENSAYO / "LIV-ensayo-viejo-1.dwg").exists())
        self.assertTrue((lugar.ENSAYO / "mio.dwg").exists() and self.acad.original.exists())


class SeCuentaLoQuePasaTests(Montado):
    def test_a_connector_that_writes_in_the_wrong_drawing_is_found_out(self):
        self.acad.niega = False
        informe = self.ensaya()
        self.assertEqual(informe["pasos"]["4_otro_delante"]["sabido"], op.RESPONDIDO)
        self.assertEqual(informe["capacidades"]["con_el_conector"]["al_escribir"], "nada")
        self.assertTrue(informe["original_intacto"])

    def test_a_script_that_does_not_refuse_does_not_count_as_safe(self):
        self.acad.guarda_bien = False
        informe = self.ensaya()
        self.assertIs(informe["pasos"]["5_protegida"]["con_el_dibujo_cambiado"]["no_toca_nada"], False)
        self.assertEqual(informe["capacidades"]["con_el_guion"], {"al_escribir": "destino"})

    def test_a_drawing_that_rounds_too_much_is_not_called_right(self):
        self.acad.redondeo = 0.01
        self.assertEqual(self.ensaya()["pasos"]["6_desvio"]["por_1000"]["observado"], op.OTRA_COSA)

    def test_a_broken_step_does_not_take_the_others_with_it(self):
        with mock.patch.object(ensayo_cad.Ensayo, "atomico", side_effect=RuntimeError(SECRETO)):
            informe = self.ensaya()
        self.assertTrue(informe["pasos"]["atomico"]["fallo"].startswith("RuntimeError@"))
        self.assertNotIn(SECRETO, json.dumps(informe, ensure_ascii=False))
        self.assertIn("7_reabierta", informe["pasos"])

    def test_the_whole_program_leaves_the_report(self):
        with mock.patch("builtins.input", side_effect=self.acad.pulsa), mock.patch("builtins.print"), mock.patch.object(ensayo_cad.time, "sleep"), \
                mock.patch.object(enlaces.ACTIVOS, "cierra_todo") as cierra, mock.patch.object(ensayo_cad.os, "name", "posix"):
            self.assertEqual(ensayo_cad.main(['"' + str(self.acad.original) + '"']), 0)
        self.assertTrue(cierra.called)
        self.assertTrue(json.loads((lugar.ENSAYO / "informe-ensayo-autocad.json").read_text(encoding="utf-8"))["original_intacto"])

    def test_autocad_closed_is_said_and_nothing_else(self):
        dicho = []
        with mock.patch.object(autocad, "abre", side_effect=Fallo("AutoCAD está cerrado.", "PROGRAMA_CERRADO", 409)), mock.patch.object(enlaces.ACTIVOS, "cierra_todo"), \
                mock.patch.object(ensayo_cad, "_imprime", side_effect=lambda *q: dicho.append(" ".join(q))):
            self.assertEqual(ensayo_cad.main([]), 1)
        self.assertIn("AutoCAD está cerrado.", dicho[0])


class EvidenciaTests(unittest.TestCase):
    def setUp(self):
        self.o = {h: ev.Objeto(t, c, (x, y, 0.0, x + 1.0, y + 1.0, 0.0), None) for h, t, c, x, y in PLANTA}
        self.antes = ev.Foto("d", "s:m:1:x", self.o)

    def ve(self, debe, objetos, contador="s:m:2:x", mm=None):
        return ev.observa(self.antes, debe, ev.Foto("d", contador, objetos), mm)

    def escala(self, f=1000.0):
        return ev.espera(self.antes, [{"cmd": "scale_entities", "params": {"handles": list(self.o), "basePoint": {"x": 104, "y": 54, "z": 0}, "scale": f}}])

    def test_an_inner_object_left_unscaled_is_seen_though_the_size_is_right(self):
        debe = self.escala()
        hay = {**debe, "B1": self.o["B1"]}
        que, como = self.ve(debe, hay)
        self.assertEqual((que, como.distintos), (op.OTRA_COSA, ("B1",)))
        self.assertIn("1 no están como se esperaba", como.dice)

    def test_the_counter_goes_first_and_only_in_the_same_session(self):
        debe = self.escala()
        self.assertEqual(self.ve(debe, self.o, "s:m:1:x")[0], op.SIN_CAMBIOS)
        self.assertEqual(self.ve(debe, self.o, "s:m:3:x")[0], op.COMO_ANTES)
        otro = ev.Foto("d2", "s:m:1:x", self.o)   # reabierto: aunque el numero coincida, no prueba nada
        self.assertEqual(ev.observa(self.antes, debe, otro)[0], op.COMO_ANTES)
        self.assertEqual(ev.observa(self.antes, debe, None)[0], op.ILEGIBLE)

    def test_the_layer_and_the_erased_ones_are_exact(self):
        debe = ev.espera(self.antes, [{"cmd": "erase_entities", "params": {"handles": ["B3"]}}, {"cmd": "change_layer", "params": {"handles": ["B1"], "layer": "CLIMA"}}])
        self.assertEqual(self.ve(debe, debe)[0], op.COMO_EL_RESULTADO)
        que, como = self.ve(debe, {**debe, "B3": self.o["B3"]})
        self.assertEqual((que, como.vuelven), (op.OTRA_COSA, ("B3",)))
        self.assertEqual(self.ve(debe, {**debe, "B1": self.o["B1"]})[1].distintos, ("B1",))
        self.assertEqual(self.ve(debe, {h: o for h, o in debe.items() if h != "A1"})[1].faltan, ("A1",))
        que, como = self.ve(debe, {**debe, "Z9": self.o["A1"]})        # la persona dibujo algo nuevo: lo pedido esta hecho
        self.assertEqual((que, como.nuevos), (op.COMO_EL_RESULTADO, 1))

    def test_the_margin_comes_from_the_rounding_and_has_a_ceiling(self):
        self.assertLess(ev.tolerancia(10_000, 1000), 1e-8)
        self.assertLess(ev.tolerancia(10_000_000, 1000), 1e-5)
        # lo medido en su plano: a 3.120.000.000 de unidades, el arco que mas baila se fue 0,00019 y no estaba mal
        self.assertGreater(ev.tolerancia(3.12e9, 1), 5 * 1.9e-4)
        self.assertLess(ev.tolerancia(3.12e9, 1), ev.TECHO_MM / 10)
        self.assertIsNone(ev.tolerancia(1e13, 1000))                    # tan lejos no se puede comprobar una decima de milimetro
        self.assertGreater(ev.tolerancia(10_000, None), math.ulp(10_000.0))
        lejos = {h: ev.Objeto(o.tipo, o.capa, tuple(v + 1e13 for v in o.caja), None) for h, o in self.o.items()}
        antes = ev.Foto("d", "s:m:1:x", lejos)
        debe = ev.espera(antes, [{"cmd": "move_entities", "params": {"handles": list(lejos), "vector": {"x": 5, "y": 0, "z": 0}}}])
        self.assertEqual(ev.observa(antes, debe, ev.Foto("d", "s:m:2:x", debe), 1000.0)[0], op.ILEGIBLE)

    def test_a_change_too_small_to_see_proves_nothing(self):
        debe = ev.espera(self.antes, [{"cmd": "move_entities", "params": {"handles": ["A1"], "vector": {"x": 0, "y": 0, "z": 0}}}])
        self.assertEqual(self.ve(debe, self.o)[0], op.ILEGIBLE)

    def test_texts_count_by_their_point_and_say_so(self):
        o = {"T": ev.Objeto("MText", "T", (0, 0, 0, 5, 1, 0), (0.0, 0.0, 0.0)), "H": ev.Objeto("Hatch", "T", (0, 0, 0, 1, 1, 0), None)}
        como = ev.compara(o, {"T": ev.Objeto("MText", "T", (0, 0, 0, 9, 1, 0), (0.0, 0.0, 0.0)), "H": ev.Objeto("Hatch", "T", (0, 0, 0, 2, 1, 0), None)}, 1e-9)
        self.assertEqual((como.iguales, como.por_sitio, como.solo_capa), (True, 1, 1))
        self.assertEqual(como.dice, "1 por capa y posición; 1 solo por capa.")
        self.assertFalse(ev.compara(o, {**o, "T": ev.Objeto("MText", "T", (0, 0, 0, 5, 1, 0), (3.0, 0.0, 0.0))}, 1e-9).iguales)

    def test_what_recalculates_counts_by_its_box_when_the_box_is_right(self):
        o = {"H": ev.Objeto("Hatch", "T", (0, 0, 0, 1, 1, 0), None), "C": ev.Objeto("RotatedDimension", "T", (0, 0, 0, 1, 1, 0), None)}
        como = ev.compara(o, {**o, "C": ev.Objeto("RotatedDimension", "T", (0, 0, 0, 1470, 1, 0), None)}, 1e-9)
        self.assertEqual((como.iguales, como.por_caja, como.solo_capa), (True, 1, 1))

    def test_an_unknown_error_leaves_a_clue_without_names(self):
        for texto, pista in (("The drawing is already open with read_only=true.", "The drawing is already open with read_only"),
                             (f"No file at 'C:\\{SECRETO}\\a.dwg'.", "No file at"), (f"«{SECRETO}» no", ""), ('{"error": "Odd thing: \\"x\\""}', "Odd thing")):
            self.assertEqual(ev.pista(Fallo(texto, "MCP_FALLO", 502)), pista)
        for texto, codigo in (("AutoCAD has a command in progress. No drawing was opened", "COMMAND_IN_PROGRESS"), ("AutoCAD is not in application context. No", "NOT_IN_CONTEXT")):
            self.assertEqual((ev.codigo(ficha(texto)), ev.sabido(ficha(texto))), (codigo, op.RECHAZADO))

    def test_what_autocad_says_is_never_guessed(self):
        for texto, sabido, codigo in [("DOCUMENT_CHANGED: x; command was not started.", op.RECHAZADO, "DOCUMENT_CHANGED"), ("HOST_BUSY: x", op.RECHAZADO, "HOST_BUSY"),
                                      ("plugin connect timeout", op.RECHAZADO, "CONNECT_TIMEOUT"), ("ATOMIC_BATCH_COMMIT_FAILED: x. Drawing state is unknown", op.SIN_RESPUESTA, "ATOMIC_BATCH_COMMIT_FAILED"),
                                      ("plugin read timeout; host work may still be running.", op.SIN_RESPUESTA, "READ_TIMEOUT"), ("plugin closed connection", op.SIN_RESPUESTA, "CLOSED_CONNECTION"),
                                      ("algo que no habia visto nunca", op.SIN_RESPUESTA, "MCP_FALLO")]:
            for fallo in (Fallo(texto, "MCP_FALLO", 502), ficha(texto)):
                self.assertEqual((ev.sabido(fallo), ev.codigo(fallo)), (sabido, codigo), texto)
        dentro = ficha("BATCH_ROLLED_BACK: step 1 failed", results=[{"error": "DOCUMENT_CHANGED: no es este el que manda"}])
        self.assertEqual(ev.sabido(dentro), op.REVERTIDO)
        self.assertEqual(ev.sabido(Fallo(str(dentro)[:-6], "MCP_FALLO", 502)), op.REVERTIDO)       # cortada
        self.assertEqual(ev.sabido(Fallo('{"ok": false, "res', "MCP_FALLO", 502)), op.SIN_RESPUESTA)
        for codigo in ("ENLACE_LENTO", "ENLACE_CAIDO", "ENLACE_FALLO"):
            self.assertEqual(ev.sabido(Fallo("El conector ha tardado.", codigo, 504)), op.SIN_RESPUESTA)
        self.assertEqual(ev.sabido(None), op.RESPONDIDO)

    def test_a_drawing_that_changes_while_being_read_is_not_a_photo(self):
        hojas = [{"document_id": "d", "snapshot": "s:m:1:x", "entities": [{"handle": "A"}], "output": {"complete": False, "next_calls": [{"arguments": {"cursor": "1"}}]}},
                 {"document_id": "d", "snapshot": "s:m:2:x", "entities": [{"handle": "B"}], "output": {"complete": True}}]
        with self.assertRaises(Fallo) as mal:
            ev.foto(lambda _h, _d: hojas.pop(0))
        self.assertEqual(mal.exception.code, "FOTO_MOVIDA")
        with self.assertRaises(Fallo) as mal:
            ev.foto(lambda _h, _d: {"document_id": "d", "snapshot": "s", "entities": [], "output": {"complete": False}})
        self.assertEqual(mal.exception.code, "FOTO_A_MEDIAS")


class GuionTests(unittest.TestCase):
    def test_a_touched_script_is_not_sent(self):
        self.assertEqual(guion_cad.orden(modo="mira")["code"], guion_cad.GUION)
        with mock.patch.object(guion_cad, "GUION", guion_cad.GUION + " "), self.assertRaises(Fallo) as mal:
            guion_cad.orden(modo="mira")
        self.assertEqual(mal.exception.code, "GUION_TOCADO")
        with self.assertRaises(ValueError):
            guion_cad.orden(code="x")

    def test_it_only_touches_the_model_and_never_files_or_other_programs(self):
        for mal in ("System.IO", "Process", "SendStringToExecute", "SaveAs", "Purge", "Reflection", "DllImport", "Http", "Registry", "File."):
            self.assertNotIn(mal, guion_cad.GUION)
        self.assertEqual(guion_cad.GUION.count("t.Commit()"), 1)
        # Los candados: se abren despues de comprobar el dibujo, se cierran antes de dar nada por hecho, y solo los que lo estaban.
        g = guion_cad.GUION
        self.assertLess(g.index("if (espera != antes)"), g.index("IsLocked = false"))
        self.assertLess(g.index("IsLocked = true"), g.index("t.Commit()"))
        self.assertEqual((g.count("IsLocked = false"), g.count("IsLocked = true")), (1, 1))
        self.assertIn("if (!suya.IsLocked || !abre.Contains(suya.Name)) continue;", g)
        antes_de_cambiar = guion_cad.GUION.index("if (espera != antes)")
        self.assertLess(antes_de_cambiar, guion_cad.GUION.index("UpgradeOpen"))

    def test_what_it_answers_is_read_or_refused(self):
        self.assertEqual(guion_cad.resultado({"ok": True, "result": {"resultado": "MIRADO"}}), {"resultado": "MIRADO"})
        for hoja, codigo in (({"ok": False, "compiled": False, "executed": False}, "GUION_NO_EMPEZO"), ({"ok": False, "compiled": True, "executed": True, "error": "x"}, "GUION_FALLO"),
                             ({}, "GUION_RARO")):
            with self.assertRaises(Fallo) as mal:
                guion_cad.resultado(hoja)
            self.assertEqual(mal.exception.code, codigo)


if __name__ == "__main__":
    unittest.main()
