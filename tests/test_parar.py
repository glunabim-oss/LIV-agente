"""Que pare cuando se le dice, y que oiga lo que se le dice mientras trabaja."""
import dataclasses
import json
import threading
import time
import unittest
from unittest import mock

from nucleo import agente, habla, herramientas, lugar, nube, permiso, programas, reparto
from nucleo.propuesta import Propuesta
from tests.apoyo import Red, _http, casa_de_prueba, respuesta
from tests.test_agente import usa


class Lenta(Red):
    """Contesta como Red, pero la respuesta que diga `cual` se queda a medias hasta que se suelte."""

    def __init__(self, *respuestas, cual=0):
        super().__init__(*respuestas)
        self.cual, self.sigue, self.empezo = cual, threading.Event(), threading.Event()

    def atiende(self, peticion):
        if len(self.pedidos) != self.cual:
            return super().atiende(peticion)
        self.pedidos.append(json.loads(peticion.content))
        self.cabeceras.append(dict(peticion.headers))
        cuerpo = self.respuestas.pop(0).encode("utf-8")
        corte = cuerpo.index(b"\n\n") + 2

        def trozos():
            yield cuerpo[:corte]
            self.empezo.set()
            self.sigue.wait(10)
            yield cuerpo[corte:]
        return _http().Response(200, content=trozos(), headers={"content-type": "text/event-stream"})


T = lambda d: respuesta([{"type": "text", "text": d}])                                          # noqa: E731
ORDEN = {"type": "tool_use", "id": "toolu_1", "name": "ejecutar", "input": {"orden": "Get-Date", "para_que": "ver la fecha"}}


class PararTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.visto = []

    def pon(self, red):
        self.red = red
        self.a = agente.Agente(cliente=red.cliente())
        return self.a

    def en_otro_hilo(self, dicho):
        hilo = threading.Thread(target=self.a.turno, args=(dicho, self.visto.append), daemon=True)
        hilo.start()
        return hilo

    def test_she_stops_in_the_middle_of_thinking_and_does_the_next_thing(self):
        a = self.pon(Lenta(T("Miro la válvula."), T("La caldera, entonces.")))
        self.addCleanup(self.red.sigue.set)
        hilo = self.en_otro_hilo("modela una válvula")
        self.assertTrue(self.red.empezo.wait(5))
        antes = time.monotonic()
        self.assertTrue(a.para())
        hilo.join(3)
        self.assertFalse(hilo.is_alive(), "esperó a Claude para parar")
        self.assertLess(time.monotonic() - antes, 2)
        self.assertIn({"t": "parado", "quita": []}, self.visto)
        self.assertFalse(a.para(), "ya no hay nada que parar")
        a.turno("modela una caldera", self.visto.append)
        ultimo = self.red.pedidos[-1]["messages"]
        self.assertEqual([m["role"] for m in ultimo], ["user"])
        dicho = json.dumps(ultimo, ensure_ascii=False)
        self.assertIn("te ha PARADO", dicho)
        self.assertIn("modela una caldera", dicho)

    def test_a_card_that_replaces_another_takes_it_away(self):
        """«Sustituye a la anterior, que no hay que aprobar»: la persona tenia que adivinar cual."""
        a = self.pon(Lenta())
        self.addCleanup(reparto.suelta, a)                  # aqui no hay turno que lo suelte al acabar
        orden = {"programa": "Revit", "herramienta": "execute_csharp", "datos": {"code": "x"}}
        with mock.patch.object(programas, "_pide_permiso", return_value=True), mock.patch.object(programas, "propone", return_value=Propuesta.de("x")), \
                mock.patch.object(permiso, "claro", return_value={"que": "x"}):
            manos = herramientas.por_nombre()
            suya = dataclasses.replace(manos["usar_programa"], propone=programas.propone, pregunta=programas._pide_permiso)
            for mas in ({}, {"programa": "Blender"}, {}, {"sustituye": True}):
                a._una(suya, {**orden, **mas}, self.visto.append, [], "usar_programa")
        self.assertEqual([e["n"] for e in self.visto if e["t"] == "retira"], [3], "la ultima de ese programa, y ninguna otra")
        self.assertEqual((sorted(a.pendientes), sorted(a.tarjetas)), ([1, 2, 4], [1, 2, 4]))

    def test_what_was_left_unread_is_still_counted(self):
        a = self.pon(Lenta(T("Miro la válvula.")))
        with mock.patch.object(nube, "apunta", wraps=nube.apunta) as apunta:
            hilo = self.en_otro_hilo("modela una válvula")
            self.assertTrue(self.red.empezo.wait(5))
            a.para()
            hilo.join(3)
            self.red.sigue.set()
            fin = time.monotonic() + 3
            while not apunta.called and time.monotonic() < fin:
                time.sleep(.02)
            self.assertTrue(apunta.called)

    def test_a_permission_asked_in_the_stopped_turn_is_withdrawn_and_an_older_one_stays(self):
        a = self.pon(Lenta(respuesta([ORDEN], "tool_use"), T("Apruébalo."),
                           respuesta([dict(ORDEN, id="toolu_2")], "tool_use"), T("Otra vez."), cual=3))
        self.addCleanup(self.red.sigue.set)
        a.turno("qué día es", self.visto.append)
        hilo = self.en_otro_hilo("y otra vez")
        self.assertTrue(self.red.empezo.wait(5))
        a.para()
        hilo.join(3)
        self.assertIn({"t": "parado", "quita": [2]}, self.visto)
        self.assertEqual(list(a.pendientes), [1])

    def test_stopped_between_two_tools_the_second_is_not_done_and_the_next_order_works(self):
        red = Red(respuesta([usa("recordar", {"dato": "Uno."}, "toolu_1"), usa("recordar", {"dato": "Dos."}, "toolu_2")], "tool_use"), T("Vale."))
        a = self.pon(red)

        def emite(ev):
            self.visto.append(ev)
            if ev["t"] == "accion":
                a.para()
        a.turno("recuerda dos cosas", emite)
        self.assertEqual(len([e for e in self.visto if e["t"] == "accion"]), 1)
        a.turno("otra cosa", self.visto.append)
        mensajes = red.pedidos[-1]["messages"]
        self.assertEqual([m["role"] for m in mensajes], ["user", "assistant", "user"])
        salidas = [b for b in mensajes[-1]["content"] if b["type"] == "tool_result"]
        self.assertEqual([b["tool_use_id"] for b in salidas], ["toolu_1", "toolu_2"], "a cada herramienta, su respuesta")
        self.assertIn("que pares", json.dumps(salidas[1], ensure_ascii=False))

    def test_what_is_said_while_she_works_reaches_her_at_the_next_step(self):
        red = Lenta(respuesta([usa("recordar", {"dato": "Uno."}, "toolu_1")], "tool_use"), T("La del 24."))
        a = self.pon(red)
        self.assertFalse(a.dice_mientras("nadie trabaja"))
        hilo = self.en_otro_hilo("busca la caldera")
        self.assertTrue(red.empezo.wait(5))
        self.assertTrue(a.dice_mientras("la de 24 kW"))
        self.assertFalse(a.dice_mientras("consulta, ¿cuánto falta?"), "una consulta se contesta aparte")
        red.sigue.set()
        hilo.join(5)
        self.assertIn("la de 24 kW", json.dumps(red.pedidos[1]["messages"][-1], ensure_ascii=False))
        self.assertNotIn("sin_oir", [e["t"] for e in self.visto])

    BUSCA = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "baxi duo-tec"}}
    HALLA = {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": []}

    def test_a_web_search_asked_together_with_a_tool_gets_only_the_results_back(self):
        red = Lenta(respuesta([self.BUSCA, usa("recordar", {"dato": "Uno."}, "toolu_1")], "tool_use"),
                    respuesta([self.HALLA, usa("recordar", {"dato": "Dos."}, "toolu_2")], "tool_use"), T("Listo."))
        a = self.pon(red)
        a.lleva_diario = True
        hilo = self.en_otro_hilo("detállala más")
        self.assertTrue(red.empezo.wait(5))
        a.dice_mientras("con salida coaxial")
        red.sigue.set()
        hilo.join(5)
        tipos = lambda n: [b["type"] for b in red.pedidos[n]["messages"][-1]["content"]]           # noqa: E731
        self.assertEqual(tipos(1), ["tool_result"], "con texto al lado, Claude rechaza la petición")
        self.assertEqual(tipos(2)[0], "tool_result")
        self.assertIn("con salida coaxial", json.dumps(red.pedidos[2]["messages"][-1], ensure_ascii=False))
        self.assertNotIn("sin_oir", [e["t"] for e in self.visto])

    def test_stopped_with_a_search_waiting_what_comes_next_is_still_accepted(self):
        for junto, papeles in (([usa("recordar", {"dato": "Uno."}, "toolu_1")], ["user", "assistant", "user"]), ([], ["user"])):
            with self.subTest(junto=bool(junto)):
                self.visto.clear()
                red = Lenta(respuesta([self.BUSCA] + junto, "tool_use" if junto else "pause_turn"), T("Nada."), T("Vale."), cual=1)
                a = self.pon(red)
                hilo = self.en_otro_hilo("busca la caldera")
                self.assertTrue(red.empezo.wait(5))
                a.para()
                hilo.join(3)
                red.sigue.set()
                a.turno("otra cosa", self.visto.append)
                mensajes = red.pedidos[-1]["messages"]
                self.assertEqual([m["role"] for m in mensajes], papeles)
                self.assertNotIn("server_tool_use", json.dumps(mensajes))

    def test_said_when_she_was_already_finishing_it_goes_back_to_the_window(self):
        red = Lenta(T("Listo."))
        a = self.pon(red)
        hilo = self.en_otro_hilo("abre autocad")
        self.assertTrue(red.empezo.wait(5))
        a.dice_mientras("y el correo")
        red.sigue.set()
        hilo.join(5)
        self.assertIn({"t": "sin_oir", "d": ["y el correo"]}, self.visto)

    def test_a_task_that_goes_on_after_a_permission_adds_up(self):
        a = self.pon(Red(respuesta([ORDEN], "tool_use"), T("Apruébalo."), T("Es domingo."), T("Otra.")))
        uno = a.turno("qué día es", self.visto.append)
        with mock.patch("nucleo.pc.ejecuta", return_value="domingo"):
            dos = a.decide(1, True, self.visto.append)
        self.assertEqual(uno["tarea"], uno["usd"])
        self.assertAlmostEqual(dos["tarea"], uno["usd"] + dos["usd"], places=4)
        self.assertGreater(dos["tokens"], 0)
        tres = a.turno("otra", self.visto.append)
        self.assertEqual(tres["tarea"], tres["usd"], "una orden nueva es otra tarea")

    def test_drawing_is_never_left_to_the_small_model(self):
        a = self.pon(Red())
        for elegido, con in ((nube.RAPIDO, nube.CAPAZ), ("claude-sonnet-5-6", "claude-sonnet-5-6"), (nube.CAPAZ, nube.CAPAZ)):
            a.elegido, a.disena = elegido, False
            a._a_disenar(self.visto.append)
            self.assertEqual(a.modelo, con)
        self.assertEqual(len([e for e in self.visto if "Opus" in e.get("ve", "")]), 1)

    def test_what_asks_for_an_answer_out_loud(self):
        for si in ("consulta, ¿qué hora es?", "Liv, consulta: cuánto debe", "Oye Liv, una consulta", "¡Consulta! ¿qué tengo hoy?", "Pregunta: ¿ya está?",
                   "abre autocad\nconsulta, ¿qué hora es?"):
            self.assertTrue(habla.consulta(si), si)
        for no in ("abre autocad", "modela una caldera", "haz la consulta a Ana por correo", "consultas pendientes", ""):
            self.assertFalse(habla.consulta(no), no)
        self.assertEqual(lugar.cuando_habla(), "consulta")


if __name__ == "__main__":
    unittest.main()
