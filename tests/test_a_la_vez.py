"""Varios agentes a la vez: cada chat con su turno, ella libre, y dentro de cada programa uno solo."""
import json
import threading
import time
import unittest
from unittest import mock

from nucleo import agente, herramientas, hilo, programas, reparto, servidor, trabajos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_servidor import Caso


class Pausa:
    """Turnos que no acaban hasta que se les dice, cada uno por el chat que lo lleva."""

    def __init__(self):
        self.dentro, self.sigue = {}, {}

    def turno(self, este, texto, emite, **_mas):
        with este.cerrojo:
            este._para.clear()
            self.sigue[este.chat] = threading.Event()
            self.dentro.setdefault(texto, threading.Event()).set()
            while not self.sigue[este.chat].wait(0.02):
                if este._para.is_set():
                    emite({"t": "parado", "quita": []})
                    return {}
            emite({"t": "texto", "d": "Hecho: " + texto})
            return {}

    def espera(self, texto):
        return self.dentro.setdefault(texto, threading.Event()).wait(5)


class ALaVezTests(Caso):
    def setUp(self):
        super().setUp()
        self.abre(respuesta([{"type": "text", "text": "x"}]))
        self.pausa = Pausa()
        parche = mock.patch.object(agente.Agente, "turno", autospec=True, side_effect=self.pausa.turno)
        parche.start()
        self.addCleanup(parche.stop)
        self.addCleanup(lambda: [e.set() for e in self.pausa.sigue.values()])
        self.salidas = {}

    def lanza(self, texto, donde):
        def va():
            self.salidas[texto] = self.turno(dato={"texto": texto}, mas={"X-Hilo": donde})
        t = threading.Thread(target=va)
        t.start()
        self.assertTrue(self.pausa.espera(texto))
        return t

    def test_two_chats_and_her_work_at_the_same_time(self):
        uno, dos = self.lanza("limpia el plano", "nuevo"), self.lanza("resume el informe", "nuevo")
        ella = self.lanza("hola", "liv")
        chats = {c["titulo"]: c for c in self.dice("trabajos")[1]["chats"]}
        self.assertEqual({c["como"] for c in chats.values()}, {"marcha"})
        plano, informe = chats["Limpia el plano"]["id"], chats["Resume el informe"]["id"]
        d = self.dice("sesion")[1]                 # al recargar la ventana se siguen todos
        self.assertEqual({t["hilo"] for t in [d["turno"], *d["turnos"]]}, {plano, informe, "liv"})
        self.pausa.sigue[informe].set()
        dos.join(5)
        self.assertEqual({c["id"]: c["como"] for c in self.dice("trabajos")[1]["chats"]}, {plano: "marcha", informe: ""})
        self.pausa.sigue[""].set()
        self.pausa.sigue[plano].set()
        uno.join(5)
        ella.join(5)
        for texto in ("limpia el plano", "resume el informe", "hola"):
            eventos = self.salidas[texto]
            self.assertEqual([e["d"] for e in eventos if e["t"] == "texto"], ["Hecho: " + texto])
            self.assertEqual(len({e["turno"] for e in eventos}), 1, "cada linea es de su turno")
            self.assertEqual([e["sec"] for e in eventos], list(range(1, len(eventos) + 1)))
        self.assertEqual(self.dice("trabajo_abre", {"id": informe})[1]["turnos"][0]["eventos"][0]["d"], "Hecho: resume el informe")

    def test_she_knows_what_the_others_are_doing_and_is_told_once(self):
        va = self.lanza("limpia el plano", "nuevo")
        chat = self.dice("trabajos")[1]["chats"][0]["id"]
        ella = self.lanza("hola", "liv")
        self.assertIn("trabajando ahora: «Limpia el plano»", self.liv.agente("").notas[-1])
        self.assertEqual(self.liv.como_van(), "")
        self.pausa.sigue[chat].set()
        va.join(5)
        self.assertIn("han acabado: «Limpia el plano»", self.liv.como_van())
        self.pausa.sigue[""].set()
        ella.join(5)

    def test_stopping_one_leaves_the_others(self):
        uno, dos = self.lanza("limpia el plano", "nuevo"), self.lanza("resume el informe", "nuevo")
        ids = {c["titulo"]: c["id"] for c in self.dice("trabajos")[1]["chats"]}
        self.assertEqual(self.dice("para", {"chat": ids["Limpia el plano"]})[1], {"parada": True})
        uno.join(5)
        self.assertEqual(self.salidas["limpia el plano"][-1]["como"], "parado")
        self.assertTrue(dos.is_alive())
        self.pausa.sigue[ids["Resume el informe"]].set()
        dos.join(5)
        self.assertEqual(self.salidas["resume el informe"][-1]["como"], "completo")

    def test_there_is_a_limit_and_she_is_not_in_it(self):
        hilos = [self.lanza(f"trabajo {n}", "nuevo") for n in range(servidor.A_LA_VEZ)]
        codigo, _, crudo = self.pide("/api/turno", {"texto": "otro más"}, mas={"X-Hilo": "nuevo"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (409, "TRABAJOS_LLENOS"))
        self.assertEqual(len(trabajos.panel()["chats"]), servidor.A_LA_VEZ, "lo que no cabe no deja un chat vacio")
        ella = self.lanza("hola", "liv")
        for e in list(self.pausa.sigue.values()):
            e.set()
        for t in [*hilos, ella]:
            t.join(5)
        self.assertEqual(self.liv._vueltas, [])

    def test_another_model_does_not_break_the_one_that_is_working(self):
        va = self.lanza("limpia el plano", "nuevo")
        chat = self.dice("trabajos")[1]["chats"][0]["id"]
        este = self.liv.agente(chat)
        self.dice("modelo", {"modelo": "claude-haiku-5-5"})
        self.assertIs(self.liv.agente(chat), este)
        self.pausa.sigue[chat].set()
        va.join(5)
        self.assertEqual(self.liv.agente(chat).elegido, "claude-haiku-5-5")


class RepartoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(reparto._TIENE.clear)
        self.para, self.avisos = threading.Event(), []

    def coge(self, programa, quien, chat=""):
        with hilo.dentro(chat):
            reparto.coge(programa, quien, self.para, self.avisos.append)

    def test_the_second_waits_and_knows_for_whom(self):
        chat = trabajos.nuevo("limpia el plano")["id"]
        self.coge("autocad", "a", chat)
        self.coge("autocad", "a", chat)            # el mismo entra las veces que quiera
        self.coge("revit", "b")                    # y otro programa no molesta
        self.coge("monday", "b")
        entra = threading.Thread(target=self.coge, args=("autocad", "c"))
        entra.start()
        time.sleep(0.1)
        self.assertTrue(entra.is_alive())
        self.assertEqual(self.avisos, ["AutoCAD lo está usando «Limpia el plano»: espero a que acabe"])
        reparto.suelta("a")
        entra.join(3)
        self.assertEqual(reparto._TIENE["autocad"][0], "c")

    def test_two_never_wait_for_each_other(self):
        self.coge("autocad", "a")
        self.coge("revit", "b")
        with self.assertRaises(Fallo) as mal:
            self.coge("revit", "a")
        self.assertEqual(mal.exception.code, "PROGRAMA_EN_USO")

    def test_waiting_can_be_stopped(self):
        self.coge("sketchup", "a")
        self.para.set()
        with self.assertRaises(reparto.Dejalo):
            self.coge("sketchup", "b")

    def test_what_one_chat_prepared_in_revit_is_not_applied_from_another(self):
        uno, otro = trabajos.nuevo("cambia los ductos")["id"], trabajos.nuevo("cambia los muros")["id"]
        programas._PREPARADO.append("UPDATE ductos")
        programas._PREPARA[0] = uno
        with hilo.dentro(uno):
            programas._de_otro_chat()
        with hilo.dentro(otro), self.assertRaises(Fallo) as mal:
            programas._de_otro_chat()
        self.assertEqual(mal.exception.code, "REVIT_DE_OTRO")
        trabajos.haz({"hace": "borra", "id": uno})
        with hilo.dentro(otro):
            programas._de_otro_chat()              # aquel chat ya no esta: no se queda bloqueado para siempre


class ClicTests(unittest.TestCase):
    """Un clic que tiene que esperar a que otro suelte el programa."""

    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(reparto._TIENE.clear)
        self.hechos = []
        self.mano = mock.Mock(nombre="mano", propone=None, sale=False, espera=lambda a: True)
        self.mano.nombre = "usar_programa"
        self.mano.ve = lambda a: "AutoCAD · borrar"
        self.mano.hace = lambda a: self.hechos.append(a) or "hecho"
        self.mano.trae_ajeno = lambda a: False
        self.a = agente.Agente(cliente=object(), catalogo=herramientas.CATALOGO)
        self.a.pendientes[7], self.a.tarjetas[7] = (self.mano, {"programa": "autocad", "herramienta": "erase_entities"}, None), {"n": 7}

    def test_stopped_while_waiting_nothing_is_touched(self):
        reparto._TIENE["autocad"] = ("otro", "")
        eventos = []
        va = threading.Thread(target=self.a.decide, args=(7, True, eventos.append))
        va.start()
        for _ in range(100):
            if eventos:
                break
            time.sleep(0.02)
        self.assertIn("espero a que acabe", eventos[0]["ve"])
        self.assertIn(7, self.a.pendientes, "mientras espera, sigue sin hacerse")
        self.assertTrue(self.a.para())
        va.join(3)
        self.assertEqual((self.hechos, eventos[-1], self.a.pendientes), ([], {"t": "parado", "quita": [7]}, {}))
        self.assertIn("No se ha hecho", self.a.notas[-1])

    def test_after_the_click_the_program_is_free_again(self):
        with mock.patch.object(agente.Agente, "turno", return_value={"usd": 0.0}):
            self.a.decide(7, True, lambda e: None)
        self.assertEqual((len(self.hechos), reparto._TIENE), (1, {}))


if __name__ == "__main__":
    unittest.main()
