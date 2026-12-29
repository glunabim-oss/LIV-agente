"""La vista previa de un modelo: se ve sin SketchUp, sigue ahi al cerrar LIV, y ponerla vale una vez.

SketchUp y Claude son de mentira. La geometria es la de verdad.
"""
import array
import base64
import json
import unittest
from unittest import mock

from nucleo import abre_sketchup, encargos, formas3d, hoja_encargo, llaves, lugar, maquetas, programas, sketchup_mcp as su, trabajos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_espera_clic import EnUnChat

CAJA = {"nombre": "cuerpo", "forma": "caja", "medidas": [450, 350, 800], "color": "#ff0000"}
CHAT = "t_0123456789ab"


def dice(texto):
    return respuesta([{"type": "text", "text": texto}])


def usa(n, herramienta, datos):
    return respuesta([{"type": "tool_use", "id": n, "name": "usar_programa", "input": {"programa": "SketchUp", "herramienta": herramienta, "datos": datos}}], "tool_use")


class Con(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        maquetas._SUELTAS.clear(), maquetas._BOCETOS.clear(), maquetas._MALLAS.clear(), maquetas._YENDO.clear()
        parche = mock.patch.dict("os.environ", LIV_SKETCHUP_BUZON=str(programas._buzon_su()))
        parche.start()
        self.addCleanup(parche.stop)

    def boceto(self, nombre="Caldera", piezas=None, base=None):
        return su.boceto(nombre, piezas or [CAJA], base)[0]["boceto"]

    def falla(self, codigo, hace, *a, **k):
        with self.assertRaises(Fallo) as fallo:
            hace(*a, **k)
        self.assertEqual(fallo.exception.code, codigo)
        return str(fallo.exception)

    def sketchup(self, contesta="{}", nuevo=False):
        """Conectado y abierto, y con lo que conteste el conector."""
        llaves.guarda("sketchup", puesta=True)
        for parche in (mock.patch.object(abre_sketchup, "prepara", return_value={"proceso": 7, "modelo": "Sala", "nuevo": nuevo}),
                       mock.patch.object(programas, "valida", side_effect=lambda a: (programas.POR_ID["sketchup"], a["herramienta"], a["datos"], "cambia", {"version": "1", "herramientas": []}))):
            parche.start()
            self.addCleanup(parche.stop)
        return mock.patch.object(programas, "pide_a", **({"side_effect": contesta} if callable(contesta) or isinstance(contesta, Exception) else {"return_value": contesta}))


class MallaTests(Con):
    def puntos(self, m, que="puntos"):
        a = array.array("f")
        a.frombytes(base64.b64decode(m[que]))
        return [tuple(a[i:i + 3]) for i in range(0, len(a), 3)]

    def test_it_is_the_same_shape_and_size_that_goes_to_sketchup_centred(self):
        m = su.malla("Caldera", [CAJA])
        p = self.puntos(m)
        self.assertEqual((m["medidas"], m["vertices"], m["opacos"], m["nombres"], m["trozos"]), ([450, 350, 800], 36, 36, ["cuerpo"], [[0, 0, 36]]))
        self.assertEqual([(min(q[k] for q in p), max(q[k] for q in p)) for k in range(3)], [(-225, 225), (-175, 175), (-400, 400)])
        self.assertEqual(len(self.puntos(m, "rayas")), 24, "las doce aristas de una caja")
        self.assertAlmostEqual(formas3d.volumen(p, [[i, i + 1, i + 2] for i in range(0, 36, 3)]) / (450 * 350 * 800), 1, places=5)

    def test_a_face_with_a_notch_is_not_filled(self):
        ele = [[0, 0], [100, 0], [100, 20], [20, 20], [20, 100], [0, 100]]
        p = self.puntos(su.malla("Escuadra", [{"nombre": "ele", "forma": "prisma", "perfil": ele, "largo": 10, "eje": "z"}]))
        self.assertAlmostEqual(formas3d.volumen(p, [[i, i + 1, i + 2] for i in range(0, len(p), 3)]), 3600 * 10, delta=1)

    def test_copies_colours_and_what_lets_the_light_through(self):
        vidrio = {"nombre": "vidrio", "forma": "caja", "medidas": [100, 5, 100], "opacidad": 0.4, "color": "#0000ff"}
        m = su.malla("Mueble", [vidrio, {**CAJA, "repite": {"veces": 3, "paso": [600, 0, 0]}}])
        self.assertEqual((m["nombres"], m["opacos"], m["vertices"]), (["cuerpo", "vidrio"], 108, 144), "lo opaco, delante")
        colores = base64.b64decode(m["colores"])
        self.assertEqual((tuple(colores[:4]), tuple(colores[-4:])), ((255, 0, 0, 255), (0, 0, 255, 102)))
        self.assertEqual(m["medidas"][0], 1650)
        json.dumps(m)

    def test_a_round_piece_is_smooth_and_a_box_is_not(self):
        def normales(pieza):
            n = array.array("b")
            n.frombytes(base64.b64decode(su.malla("X", [pieza])["normales"]))
            return {tuple(n[i:i + 3]) for i in range(0, len(n), 4)}
        self.assertEqual(len(normales(CAJA)), 6)
        self.assertGreater(len(normales({"nombre": "tubo", "forma": "cilindro", "diametro": 100, "largo": 300})), 12)


class GuardarTests(Con):
    def test_it_stays_in_its_chat_and_does_not_need_the_connector_papers(self):
        cual = self.boceto()
        m = maquetas.guarda(CHAT, cual, 0.5, aparte=True, revisado=True, vale=True, pegas=[], sustituye=None)
        self.assertEqual(maquetas.guarda(CHAT, cual)["id"], m["id"], "el mismo boceto no son dos")
        (programas._buzon_su() / f"boceto-{cual}.json").unlink()
        maquetas._MALLAS.clear()
        otra, = maquetas.de_chat(CHAT)
        self.assertEqual((otra["nombre"], otra["medidas"], otra["como"], otra["vale"], otra["guardada"]), ("Caldera", "450 × 350 × 800", "quieta", True, True))
        self.assertNotIn("piezas", otra)
        self.assertEqual(maquetas.malla(m["id"])["vertices"], 36)
        self.assertTrue(maquetas.imagen(m["id"]).startswith(b"\x89PNG"))
        self.assertEqual(maquetas.de_chat("t_ffffffffffff"), [])

    def test_a_new_version_takes_the_place_of_the_one_it_comes_from(self):
        uno = self.boceto()
        a = maquetas.guarda(CHAT, uno)["id"]
        medio = self.boceto(base=uno, piezas=[{"nombre": "cuerpo", "color": "#00ff00"}])
        b = maquetas.guarda(CHAT, self.boceto(base=medio, piezas=[{"nombre": "cuerpo", "medidas": [500, 350, 800]}]))["id"]
        self.assertEqual([m["id"] for m in maquetas.de_chat(CHAT)], [b])
        self.assertEqual(maquetas.lee(a)["como"], "quieta", "pero no se ha borrado")

    def test_the_oldest_leave_room_but_never_one_with_doubts(self):
        ids = [maquetas.guarda(CHAT, self.boceto(f"Equipo {n}"))["id"] for n in range(maquetas.GUARDA)]
        maquetas._cambia(ids[0], como=maquetas.YENDO)
        for n in range(2):
            maquetas.guarda(CHAT, self.boceto(f"Otro {n}"))
        quedan = [m["id"] for m in maquetas.de_chat(CHAT)]
        self.assertEqual((ids[0] in quedan, ids[1] in quedan, len(quedan)), (True, False, maquetas.GUARDA))

    def test_without_disk_it_is_seen_the_same_and_says_so(self):
        with mock.patch.object(lugar, "pon", side_effect=OSError):
            m = maquetas.guarda(CHAT, self.boceto())
        self.assertFalse(m["guardada"])
        self.assertEqual(maquetas.malla(m["id"])["vertices"], 36)

    def test_ids_are_not_paths(self):
        self.falla("MAQUETA_CUAL", maquetas.lee, "../../clave")
        self.falla("MAQUETA_NADA", maquetas.lee, "m_" + "0" * 12)

    def test_a_job_apart_keeps_its_drawing_if_liv_closes_before_telling(self):
        m = maquetas.guarda(CHAT, self.boceto(), aparte=True)["id"]
        e = "e_" + "a" * 12
        hoja_encargo.empieza(e, "Caldera", "modela una caldera", "", CHAT, dibuja=True)
        hoja_encargo.acaba(e, "hecho", "La caldera está lista.", 0.4, m)
        with mock.patch.object(encargos, "TODOS", []):
            encargos.recupera()
            hecho, = encargos.acabados()
        self.assertEqual((hecho["maqueta"]["id"], hecho["dice"]), (m, "La caldera está lista."))


class PonerTests(Con):
    def test_before_touching_sketchup_it_is_written_and_a_second_click_does_nothing(self):
        cual = maquetas.guarda(CHAT, self.boceto())["id"]
        visto = []

        def contesta(_p, _h, datos):
            visto.append((json.loads((lugar.MAQUETAS / f"{cual}.json").read_text(encoding="utf-8"))["como"], datos))
            self.falla("MAQUETA_YENDO", maquetas.pon, cual)
            return "{}"
        with self.sketchup(contesta):
            m = maquetas.pon(cual)
            self.falla("MAQUETA_PUESTA", maquetas.pon, cual)
        self.assertEqual((m["como"], m["modelo"], len(visto), visto[0][0]), ("puesta", "Sala", 1, "yendo"))
        self.assertNotIn("en", visto[0][1])

    def test_in_a_new_model_it_goes_beside_the_figure(self):
        cual = maquetas.guarda(CHAT, self.boceto())["id"]
        with self.sketchup(nuevo=True) as pide:
            self.assertTrue(maquetas.pon(cual)["nuevo"])
        self.assertEqual(pide.call_args.args[2]["en"], maquetas.AL_LADO)

    def test_if_it_cannot_be_written_it_is_not_put(self):
        cual = maquetas.guarda(CHAT, self.boceto())["id"]
        with self.sketchup() as pide, mock.patch.object(lugar, "pon", side_effect=OSError):
            self.falla("MAQUETA_DISCO", maquetas.pon, cual)
        pide.assert_not_called()

    def test_if_sketchup_does_not_answer_nobody_repeats_it_until_the_person_looks(self):
        cual = maquetas.guarda(CHAT, self.boceto())["id"]
        with self.sketchup(Fallo("SketchUp no contesta. Puede que lo haya hecho: míralo antes de repetir.", "MCP_FALLO", 504)):
            self.assertIn("Puede que", self.falla("MCP_FALLO", maquetas.pon, cual))
        self.assertEqual(maquetas.lee(cual)["como"], "duda")
        with self.sketchup() as pide:
            self.falla("MAQUETA_DUDA", maquetas.pon, cual)
            self.falla("MAQUETA_DUDA", maquetas.cierra, cual)
            pide.assert_not_called()
            self.assertEqual(maquetas.pon(cual, otra_vez=True)["como"], "puesta")

    def test_a_clear_no_leaves_it_ready_to_try_again(self):
        cual = maquetas.guarda(CHAT, self.boceto())["id"]
        with self.sketchup(Fallo("SketchUp no está abierto.", "MCP_FALLO", 409)):
            self.falla("PROGRAMA_CERRADO", maquetas.pon, cual)
        self.assertEqual(maquetas.lee(cual)["como"], "quieta")

    def test_if_liv_closed_while_putting_it_there_are_doubts(self):
        cual = maquetas.guarda(CHAT, self.boceto())["id"]
        maquetas._cambia(cual, como=maquetas.YENDO)
        self.assertEqual(maquetas.lee(cual)["como"], "duda")
        self.assertEqual(maquetas.esta(cual)["como"], "puesta")
        self.falla("MAQUETA_CLARA", maquetas.esta, cual)

    def test_an_answer_that_never_came_back_is_a_doubt_and_a_refusal_is_not(self):
        for codigo, texto, si in (("ENLACE_LENTO", "Ha tardado.", True), ("ENLACE_CAIDO", "Se ha caído.", True), ("MCP_FALLO", "Puede que lo haya hecho", True),
                                  ("SKETCHUP_LENTO", "No ha llegado a hacerlo.", False), ("PROGRAMA_CERRADO", "Cerrado.", False), ("MCP_FALLO", "Esa pieza no.", False)):
            self.assertEqual(maquetas.no_se_sabe(Fallo(texto, codigo, 500)), si, codigo + texto)


class EnSuChatTests(EnUnChat):
    """Con el servidor entero: lo que dibuja LIV hablando, su tarjeta, y lo que se contesta."""

    def monta(self, *respuestas, contesta="{}", abierto=True):
        maquetas._SUELTAS.clear(), maquetas._BOCETOS.clear(), maquetas._MALLAS.clear(), maquetas._YENDO.clear()
        parche = mock.patch.dict("os.environ", LIV_SKETCHUP_BUZON=str(programas._buzon_su()))
        parche.start()
        self.addCleanup(parche.stop)
        self.cual = su.boceto("Caldera", [CAJA])[0]["boceto"]
        self.puestos = []

        def valida(a):
            return programas.POR_ID["sketchup"], a["herramienta"], a["datos"], "lee" if a["herramienta"] == "boceto" else "cambia", {"version": "1", "herramientas": []}

        def pide_a(_p, herramienta, _datos):
            if herramienta == "boceto":
                return [{"type": "text", "text": json.dumps({"boceto": self.cual})}]
            self.puestos.append(herramienta)
            if isinstance(contesta, Exception):
                raise contesta
            return contesta
        for parche in (mock.patch.object(programas, "valida", side_effect=valida), mock.patch.object(programas, "pide_a", side_effect=pide_a),
                       mock.patch.object(programas, "falta", return_value=""), mock.patch.object(programas, "_su_abierto", return_value=abierto)):
            parche.start()
            self.addCleanup(parche.stop)
        self.abre(*[r(self.cual) if callable(r) else r for r in respuestas])
        self.chat = trabajos.nuevo("modela una caldera")["id"]
        return self.turno(dato={"texto": "modela una caldera"}, mas={"X-Hilo": self.chat})

    def suyas(self):
        return self.dice("trabajo_abre", {"id": self.chat})[1]["maquetas"]

    def contesta_a(self, si):
        t = self.tarjeta
        return self.turno("/api/permiso", dato={"n": t["n"], "si": si, "huella": t["huella"]})

    def test_what_she_draws_ends_up_on_the_chat_ready_to_turn(self):
        eventos = self.monta(usa("a", "boceto", {}), dice("Aquí la tienes."))
        m = next(e for e in eventos if e["t"] == "maqueta")["maqueta"]
        self.assertEqual((m["nombre"], m["como"], m["chat"], m["aparte"]), ("Caldera", "quieta", self.chat, False))
        self.assertEqual(self.dice("maqueta", {"id": m["id"], "hace": "malla"})[1]["vertices"], 36)
        self.assertEqual([x["id"] for x in self.suyas()], [m["id"]])
        self.assertEqual([x["id"] for x in (self.abre(), self.suyas())[1]], [m["id"]], "y al cerrar y abrir LIV")
        self.assertEqual(self.dice("maqueta", {"id": m["id"], "hace": "cierra"})[0], 200)
        self.assertEqual(self.suyas(), [])

    def test_the_permission_shows_the_model_and_the_card_does_not_come_twice(self):
        eventos = self.monta(usa("a", "boceto", {}), lambda c: usa("b", "crear_equipo", {"boceto": c}), dice("Lo tienes."), dice("Puesta."))
        self.tarjeta = next(e for e in eventos if e["t"] == "permiso")
        suya = self.tarjeta["claro"]["maqueta"]
        self.assertEqual((maquetas.lee(suya)["nombre"], [e["t"] for e in eventos].count("maqueta"), self.suyas()), ("Caldera", 0, []))
        self.assertEqual(self.puestos, [])
        self.contesta_a(True)
        self.assertEqual((self.puestos, maquetas.lee(suya)["como"]), (["crear_equipo"], "puesta"))

    def test_saying_no_does_not_offer_it_again(self):
        eventos = self.monta(usa("a", "boceto", {}), lambda c: usa("b", "crear_equipo", {"boceto": c}), dice("Lo tienes."))
        self.tarjeta = next(e for e in eventos if e["t"] == "permiso")
        self.contesta_a(False)
        self.assertEqual((self.puestos, self.suyas()), ([], []))

    def test_with_sketchup_closed_there_is_no_permission_to_ask_but_the_model_is_seen(self):
        eventos = self.monta(usa("a", "boceto", {}), lambda c: usa("b", "crear_equipo", {"boceto": c}), dice("Abre SketchUp."), abierto=False)
        self.assertEqual([e["t"] for e in eventos if e["t"] in ("permiso", "maqueta")], ["maqueta"])
        self.assertEqual([m["como"] for m in self.suyas()], ["quieta"])

    def test_if_sketchup_fails_the_preview_and_what_is_left_stay(self):
        for fallo, como in ((Fallo("SketchUp no está abierto.", "MCP_FALLO", 409), "quieta"), (Fallo("Puede que lo haya hecho.", "SKETCHUP_LENTO", 504), "duda")):
            eventos = self.monta(usa("a", "boceto", {}), lambda c: usa("b", "crear_equipo", {"boceto": c}), dice("Lo tienes."), dice("No he podido."), contesta=fallo)
            self.tarjeta = next(e for e in eventos if e["t"] == "permiso")
            m = next(e for e in self.contesta_a(True) if e["t"] == "maqueta")["maqueta"]
            self.assertEqual((m["como"], [x["como"] for x in self.suyas()]), (como, [como]))

    def test_deleting_the_chat_deletes_its_models(self):
        self.monta(usa("a", "boceto", {}), dice("Aquí la tienes."))
        self.assertEqual(len(list(lugar.MAQUETAS.glob("m_*.json"))), 1)
        self.dice("trabajo", {"hace": "borra", "id": self.chat})
        self.assertEqual(list(lugar.MAQUETAS.glob("m_*.json")), [])

    def test_looking_at_the_open_model_asks_nobody_else(self):
        self.monta(dice("Hola."))
        self.assertEqual(self.dice("sketchup_mira", {"chat": self.chat})[0], 409)
        foto = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "aaaa"}}]
        with mock.patch.object(su, "ventanas", return_value=[{"proceso": 3, "modelo": None}, {"proceso": 9, "modelo": "Sala"}]), \
                mock.patch.object(programas, "pide_a", return_value=foto) as pide:
            codigo, d = self.dice("sketchup_mira", {"chat": self.chat})
        self.assertEqual((codigo, d["vista"]["accion"], pide.call_args.args[1:]), (200, "ver", ("ver", {"desde": "actual", "ventana": 9})))


if __name__ == "__main__":
    unittest.main()
