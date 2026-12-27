"""Pedirle a LIV un gesto: «sonríe», «di que sí con la cabeza».

Lo que se vigila: que los movimientos que se le ofrecen al modelo son los que hay grabados de ella,
que lo pedido llega entero a la ventana por los dos caminos (el turno de siempre y la conversación
fluida), y que lo que no sabe hacer se dice en vez de darse por hecho.
"""
import re
import unittest
from pathlib import Path

from nucleo import agente, encargos, fluida, herramientas, servidor
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_agente import Caso as CasoAgente, usa

UI = Path(__file__).resolve().parents[1] / "ui"
MOVERSE = herramientas.por_nombre()["moverse"]
HOLA = {"type": "text", "text": "¡Hola!"}


class NombresTests(unittest.TestCase):
    """El mismo nombre en los dos lados: si no, se le pide a su figura algo que no existe."""

    def test_the_gestures_offered_are_the_ones_her_video_has(self):
        video = (UI / "video.js").read_text(encoding="utf-8")
        gestos = re.search(r"^const GESTOS = \{\n(.*?)^\};", video, re.S | re.M).group(1)
        sabe = re.findall(r"^  (\w+): ", gestos, re.M)
        self.assertGreaterEqual(len(sabe), 2, sabe)
        self.assertEqual(sorted(herramientas.GESTOS), sorted(sabe))
        self.assertEqual(MOVERSE.pide["gesto"]["enum"], list(herramientas.GESTOS))
        self.assertEqual(list(MOVERSE.pide), ["gesto"])

    def test_every_clip_is_there_and_served(self):
        # Un clip que falta no da ningún error: LIV se queda en espera cuando tendría que hablar.
        video = (UI / "video.js").read_text(encoding="utf-8")
        clips = set(re.findall(r"'/(clip-\w+\.webm)'", video))
        self.assertGreaterEqual(len(clips), 8)
        for clip in clips:
            self.assertEqual(servidor.ARCHIVOS.get("/" + clip), (clip, "video/webm"))
        self.assertEqual({ruta.name for ruta in UI.glob("clip-*")}, clips)
        # Los .webm no entran en el repositorio, por si son audio de alguien: estos son la excepción.
        self.assertIn("!ui/clip-*.webm", (UI.parent / ".gitignore").read_text(encoding="utf-8").splitlines())
        for ruta in UI.glob("clip-*"):
            self.assertEqual(ruta.read_bytes()[:4], b"\x1aE\xdf\xa3", f"{ruta.name} no es un WebM")
            self.assertLess(ruta.stat().st_size, 1_500_000, ruta.name)


class HerramientaTests(unittest.TestCase):
    def test_it_is_told_when_to_use_it_and_when_not(self):
        for dicho in ("«sonríe»", "No la uses por tu cuenta", "No se te ven las manos", "no digas que lo has hecho"):
            self.assertIn(dicho, MOVERSE.para)
        self.assertLess(len(MOVERSE.para), 700, "viaja en cada petición")

    def test_it_asks_for_nothing_and_nothing_leaves_the_pc(self):
        self.assertEqual((MOVERSE.permiso, MOVERSE.sale, MOVERSE.obligado, herramientas.tema("moverse")), (False, False, ("gesto",), ""))
        self.assertFalse(MOVERSE.espera({"gesto": "sonrie"}))
        # Tras leer un correo tampoco: lo peor que puede conseguir quien lo escribió es que LIV sonría.
        self.assertFalse(agente.recela(MOVERSE, {"gesto": "sonrie"}))
        # Un encargo aparte trabaja donde nadie la ve.
        self.assertNotIn("moverse", encargos.PUEDE)

    def test_what_she_can_do_is_accepted(self):
        for gesto in herramientas.GESTOS:
            self.assertIn("Lo haces ahora", MOVERSE.hace({"gesto": gesto}))
        MOVERSE.hace({"gesto": " Sonrie "})

    def test_what_she_cannot_do_is_said(self):
        for args, codigo in (({"gesto": "voltereta"}, "MOVERSE_GESTO"), ({"gesto": "gira"}, "MOVERSE_GESTO"),
                             ({}, "MOVERSE_QUE"), ({"gesto": " "}, "MOVERSE_QUE"), ({"gesto": None}, "MOVERSE_QUE")):
            with self.subTest(args), self.assertRaises(Fallo) as mal:
                MOVERSE.hace(args)
            self.assertEqual(mal.exception.code, codigo)

    def test_the_step_reads_as_what_was_asked(self):
        self.assertEqual(MOVERSE.ve({"gesto": "sonrie"}), "moverse · sonreír")
        self.assertEqual(MOVERSE.ve({"gesto": "voltereta"}), "moverse · voltereta")
        self.assertEqual(MOVERSE.ve({}), "moverse · sin decir cómo")


class TurnoTests(CasoAgente):
    """El camino de siempre: el suceso del turno lleva a la ventana el gesto."""

    def mueve(self, args):
        a = self.agente(respuesta([usa("moverse", args)], "tool_use"), respuesta([HOLA]))
        a.turno("sonríe", self.visto.append)
        return self.de("accion")[0], self.red.pedidos[1]["messages"][2]["content"][0]

    def test_the_step_carries_the_gesture_and_no_panel(self):
        paso, resultado = self.mueve({"gesto": "sonrie"})
        self.assertEqual(paso, {"t": "accion", "ve": "moverse · sonreír", "ok": True, "sale": False, "gesto": "sonrie"})
        self.assertNotIn("is_error", resultado)
        # Llega antes que lo que dice al acompañarlo: la ventana lo hace y luego suena.
        self.assertLess([e["t"] for e in self.visto].index("accion"), [e["t"] for e in self.visto].index("texto"))

    def test_a_movement_that_does_not_exist_moves_nothing_and_she_is_told(self):
        paso, resultado = self.mueve({"gesto": "voltereta"})
        self.assertEqual((paso["ok"], "gesto" in paso), (False, False))
        self.assertTrue(resultado["is_error"])
        self.assertIn("no lo sé hacer", resultado["content"])

    def test_the_other_steps_do_not_carry_it(self):
        a = self.agente(respuesta([usa("avisos_puestos", {"gesto": "sonrie"})], "tool_use"), respuesta([HOLA]))
        a.turno("qué avisos hay", self.visto.append)
        self.assertNotIn("gesto", self.de("accion")[0])


class FluidaTests(unittest.TestCase):
    """La conversación fluida: lo que contesta el servidor a la mano lo lleva igual."""

    def setUp(self):
        casa_de_prueba(self)
        self.agente = agente.Agente(cliente=None)

    def test_she_has_it_there_too_even_without_the_key(self):
        mano = fluida.manos(self.agente)["moverse"]
        config = fluida._config(mano)
        self.assertEqual(config["parameters"]["properties"]["gesto"]["enum"], list(herramientas.GESTOS))
        self.assertEqual(config["parameters"]["required"], ["gesto"])
        self.assertIn("No la uses por tu cuenta", config["description"])

    def test_what_was_asked_reaches_the_window(self):
        hecho = fluida.usa(self.agente, "moverse", {"gesto": "asiente"})
        self.assertEqual((hecho["ok"], hecho["gesto"], hecho["sale"]), (True, "asiente", False))
        self.assertNotIn("tema", hecho)
        self.assertNotIn("permiso", hecho)

    def test_a_movement_that_does_not_exist_is_a_failure(self):
        hecho = fluida.usa(self.agente, "moverse", {"gesto": "voltereta"})
        self.assertEqual((hecho["ok"], "gesto" in hecho), (False, False))
        self.assertIn("no lo sé hacer", hecho["dice"])


if __name__ == "__main__":
    unittest.main()
