"""Terminar de responder no es terminar el encargo: lo que espera un clic se guarda entero, y lo aprobado queda escrito antes de hacerlo."""
import json
import time
import unittest
from unittest import mock

from nucleo import cola, lugar, pc, sesion, taller, trabajos
from tests.apoyo import png, respuesta
from tests.test_agente import usa
from tests.test_servidor import Caso

ORDEN = {"orden": "Stop-Process -Name chrome", "para_que": "cerrar Chrome"}


def dice(texto):
    return respuesta([{"type": "text", "text": texto}])


TARJETA = (lambda: respuesta([usa("ejecutar", ORDEN)], "tool_use")), (lambda: dice("Lo tienes en pantalla."))


class EnUnChat(Caso):
    """Con la ventana y Claude de mentira. Cerrar LIV es abrir otra con lo que haya en el disco."""

    def empieza(self, *mas, hilo="nuevo", dicho="cierra chrome"):
        self.abre(*(t() for t in TARJETA), *mas)
        eventos = self.turno(dato={"texto": dicho}, mas={"X-Hilo": hilo})
        self.tarjeta = next(e for e in eventos if e["t"] == "permiso")
        self.chat = next((c["id"] for c in trabajos.panel()["chats"]), "")
        return eventos

    def cierra_y_abre(self, *respuestas):
        self.abre(*respuestas)
        return self.dice("sesion")[1]

    def pulsa(self, si=True, hace="codigo de salida 0"):
        como = {"side_effect": hace} if isinstance(hace, (type, BaseException)) or callable(hace) else {"return_value": hace}
        with mock.patch.object(pc, "ejecuta", **como) as self.ejecuta:
            return self.turno("/api/permiso", dato={"n": self.tarjeta["n"], "si": si, "huella": self.tarjeta["huella"]})

    def como(self):
        return self.dice("trabajos")[1]["chats"][0]["como"]

    def notas(self):
        return [e["d"] for t in self.dice("trabajo_abre", {"id": self.chat})[1]["turnos"] for e in t["eventos"] if e["t"] == "nota"]

    def en_disco(self):
        return [json.loads(r.read_bytes())["que"] for r in lugar.COLA.glob("t_*.json")]

    def dos(self, *mas, hilo="nuevo", ordenes=("chrome", "edge")):
        """Un encargo con dos tarjetas delante."""
        pide = [usa("ejecutar", {**ORDEN, "orden": f"Stop-Process -Name {o}", "para_que": f"cerrar {o}"}, o) for o in ordenes]
        self.abre(respuesta(pide, "tool_use"), dice("Los tienes."), *mas)
        self.tarjetas = [e for e in self.turno(dato={"texto": "cierra los dos"}, mas={"X-Hilo": hilo}) if e["t"] == "permiso"]
        self.chat = next((c["id"] for c in trabajos.panel()["chats"]), "")
        return self.tarjetas

    def pulsa_y_se_cierra(self, cual, si=False):
        """Se contesta, y LIV se cierra antes de escribir como acabo ese turno."""
        self.tarjeta = self.tarjetas[cual]
        with mock.patch.object(trabajos, "acaba", side_effect=OSError), mock.patch.object(cola, "quita", side_effect=OSError), \
                mock.patch.object(sesion, "acaba_a_medias"):
            self.pulsa(si=si)

    def espera(self, que):
        for _ in range(250):
            if que():
                return
            time.sleep(0.02)
        self.fail("no ha llegado")


class ChatTests(EnUnChat):
    def test_closing_before_the_click_loses_neither_the_request_nor_its_pictures(self):
        """Lo que encontro la tercera auditoria: acababa el turno, se quitaba el encargo, y con el cierre no quedaba nada."""
        with mock.patch.object(taller, "toma", return_value=[{"nombre": "plano.png", "tipo": "image/png", "datos": png()}]):
            self.empieza()
        self.assertEqual((self.como(), self.en_disco()), ("espera", ["cierra chrome"]))
        d = self.cierra_y_abre(*(t() for t in TARJETA), dice("Cerrado."))
        self.assertEqual((d["esperaban"], d["cortados"], d["quedan"], d["permisos"]), ([{"hilo": self.chat, "titulo": "Cierra chrome"}], [], [], []))
        self.assertEqual(self.como(), "sinclic")
        (nota,) = self.notas()
        self.assertIn("no se hizo", nota)
        self.assertIn("esperaban su clic cuando se cerró LIV", self.liv.como_van())

        self.assertEqual(self.dice("trabajo", {"hace": "empieza", "id": ""})[0], 409, "«Empezarlos» no lo incluye")
        self.assertEqual(self.dice("trabajo", {"hace": "empieza", "id": self.chat})[0], 200)
        self.espera(lambda: self.como() == "espera")
        pedido = json.dumps(self.red.pedidos[0]["messages"], ensure_ascii=False)
        self.assertIn("ESO NO SE HIZO y aquella tarjeta ya no vale", pedido)
        self.assertIn('"image"', pedido, "con sus fotos")
        (self.tarjeta,) = self.dice("sesion")[1]["permisos"]      # otra tarjeta, preparada ahora
        self.assertEqual(self.pulsa()[-1]["como"], "completo")
        self.ejecuta.assert_called_once()
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []), "ahora si: contestado y hecho")

    def test_the_yes_is_on_disk_before_anything_is_done(self):
        self.empieza(dice("Cerrado."))
        visto = []

        def hace(*_a, **_k):
            visto.append((trabajos.como_acabo(self.chat), self.en_disco()))
            return "codigo de salida 0"
        self.pulsa(hace=hace)
        self.assertEqual(visto, [("cortado", ["cierra chrome"])], "si LIV se cierra aqui, no puede decir que seguia esperando ni que acabo")
        self.assertEqual((trabajos.como_acabo(self.chat), self.en_disco()), ("", []))

    def test_closing_while_it_is_being_done_says_it_may_be_done(self):
        self.empieza(dice("Cerrado."))
        with mock.patch.object(trabajos, "acaba", side_effect=OSError), mock.patch.object(cola, "quita", side_effect=OSError):
            self.pulsa()                           # lo hizo, y no llego a apuntarse nada mas
        d = self.cierra_y_abre()
        self.assertEqual(([x["hilo"] for x in d["cortados"]], d["esperaban"], self.como()), ([self.chat], [], "cortada"))
        self.assertIn("puede estar hecho, o a medias", self.notas()[-1])

    def test_if_the_yes_cannot_be_written_it_is_not_done_and_the_card_stays(self):
        self.empieza()
        real = trabajos._suma

        def suma(chat, linea, firme=False):
            if "contesta" in linea:
                raise OSError("disco lleno")
            return real(chat, linea, firme)
        with mock.patch.object(trabajos, "_suma", suma):
            eventos = self.pulsa()
            self.ejecuta.assert_not_called()
            self.assertEqual((eventos[0]["codigo"], len(self.dice("sesion")[1]["permisos"])), ("TRABAJOS_DISCO", 1))
            self.pulsa(si=False)                   # decir que no, siempre se puede
            self.assertEqual(self.dice("sesion")[1]["permisos"], [])

    def test_saying_no_ends_it(self):
        self.empieza()
        self.pulsa(si=False)
        self.ejecuta.assert_not_called()
        self.assertEqual((self.como(), list(lugar.COLA.iterdir()), self.cierra_y_abre()["esperaban"]), ("", [], []))

    def test_the_person_can_leave_it_and_writing_something_else_keeps_it_waiting(self):
        self.empieza(dice("Son las tres."))
        self.turno(dato={"texto": "¿qué hora es?"}, mas={"X-Hilo": self.chat})
        self.assertEqual((self.como(), self.en_disco()), ("espera", ["cierra chrome\n\nDespués añadió: ¿qué hora es?"]))
        self.assertNotIn("Este chat tenía este encargo", json.dumps(self.red.pedidos[-1]["messages"], ensure_ascii=False), "el agente ya lo sabe")
        self.assertEqual(self.dice("trabajo", {"hace": "acabado", "id": self.chat})[0], 409, "con su tarjeta delante se contesta en ella")
        self.assertEqual(self.dice("trabajo", {"hace": "empieza", "id": self.chat})[0], 409)
        self.cierra_y_abre()
        self.assertEqual(self.dice("trabajo", {"hace": "acabado", "id": self.chat})[0], 200)
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []))

    def test_writing_in_it_after_closing_tells_the_agent_that_it_was_not_done(self):
        self.empieza()
        self.cierra_y_abre(dice("Vale."))
        self.turno(dato={"texto": "mejor déjalo abierto"}, mas={"X-Hilo": self.chat})
        dicho = json.dumps(self.red.pedidos[0]["messages"], ensure_ascii=False)
        self.assertIn("se quedó esperando el permiso", dicho)
        self.assertIn("El encargo: cierra chrome", dicho)
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []))

    def test_two_cards_one_answered_and_it_still_waits(self):
        dos = respuesta([usa("ejecutar", ORDEN, "a"), usa("ejecutar", {**ORDEN, "orden": "Stop-Process -Name edge"}, "b")], "tool_use")
        self.abre(dos, dice("Los tienes."), dice("Uno hecho."))
        tarjetas = [e for e in self.turno(dato={"texto": "cierra los dos"}, mas={"X-Hilo": "nuevo"}) if e["t"] == "permiso"]
        self.chat, self.tarjeta = trabajos.panel()["chats"][0]["id"], tarjetas[0]
        self.pulsa()
        self.assertEqual((self.como(), self.en_disco(), len(trabajos.como_quedo(self.chat).espera)), ("espera", ["cierra los dos"], 1))
        self.assertEqual(len(self.cierra_y_abre()["esperaban"]), 1)


    def test_saying_no_to_one_card_does_not_lose_the_other(self):
        """Lo que encontro la cuarta auditoria: el «no» vaciaba lo que esperaba, y al abrir LIV el encargo se borraba."""
        self.dos()
        self.assertNotEqual(self.tarjetas[0]["id"], self.tarjetas[1]["id"])
        self.pulsa_y_se_cierra(0)
        self.ejecuta.assert_not_called()
        d = self.cierra_y_abre(*(t() for t in TARJETA))
        self.assertEqual(([x["hilo"] for x in d["esperaban"]], d["cortados"], self.en_disco()), ([self.chat], [], ["cierra los dos"]))
        quedo = trabajos.como_quedo(self.chat)
        self.assertEqual((quedo.espera, quedo.no), ((self.tarjetas[1]["ve"],), (self.tarjetas[0]["ve"],)))
        self.assertIn(f"Dijiste que no a «{self.tarjetas[0]['ve']}»", self.notas()[-2])
        self.assertIn(self.tarjetas[1]["ve"], self.notas()[-1])
        self.assertEqual(self.dice("trabajo", {"hace": "empieza", "id": self.chat})[0], 200)
        self.espera(lambda: self.como() == "espera")
        pedido = json.dumps(self.red.pedidos[0]["messages"], ensure_ascii=False)
        self.assertIn(f"ya dijo que NO, así que no se lo vuelvas a proponer: «{self.tarjetas[0]['ve']}»", pedido)

    def test_saying_yes_to_one_and_closing_tells_both_things(self):
        self.dos(dice("Cerrado."))
        self.pulsa_y_se_cierra(0, si=True)
        d = self.cierra_y_abre()
        self.assertEqual(([x["hilo"] for x in d["cortados"]], d["esperaban"], self.como()), ([self.chat], [], "cortada"))
        self.assertIn("puede estar hecho, o a medias", self.notas()[-2])
        self.assertIn(f"Además esperaba tu permiso para «{self.tarjetas[1]['ve']}»: eso no se hizo", self.notas()[-1])

    def test_two_cards_that_read_the_same_are_two(self):
        self.dos()
        (hoja,) = lugar.CHATS.glob("t_*.jsonl")
        ve = self.tarjetas[0]["ve"]
        crudo = hoja.read_text(encoding="utf-8").replace(self.tarjetas[1]["ve"], ve)
        for cual in (0, 1):
            quedo = trabajos._segun(crudo + json.dumps({"turno": "tu_x", "contesta": ve, "propuesta": self.tarjetas[cual]["id"], "si": False}) + "\n")
            self.assertEqual((quedo.como, quedo.espera), ("permiso", (ve,)))

    def test_a_no_does_not_turn_a_failure_into_done(self):
        self.abre(respuesta([usa("ejecutar", ORDEN)], "tool_use"), 401)
        self.tarjeta = next(e for e in self.turno(dato={"texto": "cierra chrome"}, mas={"X-Hilo": "nuevo"}) if e["t"] == "permiso")
        self.chat = trabajos.panel()["chats"][0]["id"]
        self.pulsa(si=False)
        self.assertEqual((self.como(), trabajos.como_acabo(self.chat), self.en_disco()), ("cortada", "fallo", ["cierra chrome"]))
        self.assertEqual([x["hilo"] for x in self.cierra_y_abre()["cortados"]], [self.chat])

    def test_what_the_previous_version_wrote_is_still_understood(self):
        linea = lambda **d: json.dumps(d, ensure_ascii=False)                   # noqa: E731
        base = [linea(turno="tu_1", dicho="x"), linea(turno="tu_1", ev=[], espera=["uno", "dos"])]
        for mas, sale in (([], ("permiso", ("uno", "dos"), ())),
                          ([linea(turno="tu_2", contesta="uno", si=False)], ("permiso", ("dos",), ("uno",))),
                          ([linea(turno="tu_2", contesta="uno", si=True)], ("cortado", ("dos",), ())),
                          ([linea(turno="tu_2", contesta="uno", si=False), linea(turno="tu_2", ev=[])], ("", (), ("uno",)))):
            q = trabajos._segun("\n".join(base + mas))
            self.assertEqual((q.como, q.espera, q.no), sale)


class SinDiscoTests(EnUnChat):
    """El encargo no se retira hasta que consta en el disco como acabo."""

    def lleno(self):
        """El disco no deja escribir como acaba un turno; lo demas, si."""
        real, self.cabe = trabajos._suma, False

        def suma(chat, linea, firme=False):
            if "ev" in linea and not self.cabe:
                raise OSError("no queda sitio")
            return real(chat, linea, firme)
        parche = mock.patch.object(trabajos, "_suma", suma)
        parche.start()
        self.addCleanup(parche.stop)

    def pide_uno(self, *mas):
        self.lleno()
        self.abre(dice("Hecho: son dos."), *mas)
        with mock.patch.object(taller, "toma", return_value=[{"nombre": "plano.png", "tipo": "image/png", "datos": png()}]):
            eventos = self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": "nuevo"})
        self.chat = trabajos.panel()["chats"][0]["id"]
        return eventos

    def test_it_is_kept_until_it_is_written_and_then_removed(self):
        eventos = self.pide_uno()
        self.assertIn(trabajos.SIN_REGISTRAR, [e.get("d") for e in eventos])
        self.assertEqual((self.como(), self.en_disco()), ("singuardar", ["cuenta las puertas"]))
        self.assertEqual(self.dice("pulso")[1]["guardado"], False)
        self.assertEqual(self.como(), "singuardar")
        visto = self.dice("trabajo_abre", {"id": self.chat})[1]["turnos"][-1]["eventos"]
        self.assertEqual([e["d"] for e in visto if e["t"] == "texto"], ["Hecho: son dos."], "lo que contesto se ve aunque no este en el disco")
        self.assertNotIn(trabajos.CORTADO, [e.get("d") for e in visto])
        self.assertEqual(self.dice("trabajo", {"hace": "empieza", "id": self.chat})[0], 409, "ya acabo: no hay nada que repetir")
        self.cabe = True
        self.assertEqual(self.dice("pulso")[1]["guardado"], True, "la ventana vuelve a pedir la lista")
        self.assertEqual((self.como(), trabajos.como_acabo(self.chat), list(lugar.COLA.iterdir())), ("", "", []))

    def test_closing_before_leaves_everything_to_look_at_it(self):
        self.pide_uno()
        d = self.cierra_y_abre()
        self.assertEqual(([x["hilo"] for x in d["cortados"]], self.como(), self.en_disco()), ([self.chat], "cortada", ["cuenta las puertas"]))
        self.assertEqual(len(list(lugar.COLA.glob("*.foto"))), 1)

    def test_nothing_else_starts_in_that_chat_without_writing_the_last_one(self):
        self.pide_uno(dice("Tres."))
        eventos = self.turno(dato={"texto": "¿y ventanas?"}, mas={"X-Hilo": self.chat})
        self.assertEqual((next(e["codigo"] for e in eventos if e["t"] == "fallo"), len(self.red.pedidos)), ("TRABAJOS_DISCO", 1))
        self.assertEqual(self.en_disco(), ["cuenta las puertas"])
        self.cabe = True
        self.turno(dato={"texto": "¿y ventanas?"}, mas={"X-Hilo": self.chat})
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []))
        dichos = [t["dicho"] for t in self.dice("trabajo_abre", {"id": self.chat})[1]["turnos"] if t["dicho"]]
        self.assertEqual(dichos, ["cuenta las puertas", "¿y ventanas?"], "en su orden")

    def test_if_it_was_also_waiting_for_a_click_it_goes_on_waiting(self):
        self.lleno()
        self.empieza(dice("Cerrado."))
        self.assertEqual((self.como(), self.liv.sin_guardar()), ("espera", [self.chat]))
        eventos = self.pulsa()
        self.assertEqual((eventos[0]["codigo"], self.ejecuta.called), ("TRABAJOS_DISCO", False))
        self.cabe = True
        self.pulsa()
        self.ejecuta.assert_called_once()
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []))

    def test_half_a_line_does_not_spoil_the_next(self):
        self.empieza()
        hoja = trabajos._hoja(self.chat)
        with hoja.open("a", encoding="utf-8") as f:
            f.write('{"turno": "tu_roto", "ev": [{"t": "te')
        trabajos.contesta(self.chat, "tu_y", {"id": self.tarjeta["id"], "ve": self.tarjeta["ve"]}, False)
        self.assertEqual(trabajos.como_quedo(self.chat).no, (self.tarjeta["ve"],))


class ConEllaTests(EnUnChat):
    def test_what_waited_while_talking_to_her_is_told_when_opening(self):
        self.empieza(hilo="liv")
        self.assertEqual(self.chat, "")
        d = self.cierra_y_abre()
        self.assertEqual(d["turno"]["dicho"], "cierra chrome")
        self.assertIn("no se hizo", next(e["d"] for e in d["turno"]["eventos"] if e["t"] == "nota"))

    def test_an_approval_cut_halfway_is_not_told_as_waiting(self):
        self.empieza(dice("Cerrado."), hilo="liv")
        visto = []
        self.pulsa(hace=lambda *_a, **_k: visto.append(sesion.cortado()) or "codigo de salida 0")
        self.assertTrue(visto[0]["dicho"].startswith("Sí a «"), visto[0]["dicho"])
        self.assertIn("puede que sí", visto[0]["eventos"][0]["d"])
        self.assertIsNone(sesion.cortado(), "y acabado, ya no queda nada")

    def nota_al_abrir(self):
        return [e["d"] for e in self.cierra_y_abre()["turno"]["eventos"] if e["t"] == "nota"]

    def test_talking_to_her_a_no_also_closes_only_its_card(self):
        self.dos(hilo="liv")
        self.pulsa_y_se_cierra(0)
        nota, = self.nota_al_abrir()
        self.assertIn(f"Esperaba tu permiso para «{self.tarjetas[1]['ve']}»", nota)
        self.assertNotIn(self.tarjetas[0]["ve"], nota)

    def test_talking_to_her_a_yes_tells_both_things(self):
        self.dos(dice("Cerrado."), hilo="liv")
        self.pulsa_y_se_cierra(0, si=True)
        hecho, espera = self.nota_al_abrir()
        self.assertIn("LIV se cerró a mitad", hecho)
        self.assertIn(self.tarjetas[1]["ve"], espera)

    def test_saying_no_to_the_only_one_leaves_nothing_to_tell(self):
        self.dos(hilo="liv", ordenes=("chrome",))
        self.pulsa_y_se_cierra(0)
        self.assertIsNone(self.cierra_y_abre()["turno"])


class DiscoTests(EnUnChat):
    def test_nothing_kept_can_be_run_by_itself(self):
        """Lo guardado es lo pedido y como se llamaba lo que esperaba. Ni la orden ni su permiso: se prepara otra vez, con lo que haya."""
        self.empieza()
        (hoja,) = lugar.COLA.glob("t_*.json")
        self.assertEqual(set(json.loads(hoja.read_bytes())), {"v", "chat", "que", "fotos", "puesto"})
        self.cierra_y_abre()
        with mock.patch.object(pc, "ejecuta") as ejecuta:
            eventos = self.turno("/api/permiso", dato={"n": self.tarjeta["n"], "si": True, "huella": self.tarjeta["huella"]})
        self.assertEqual(eventos[0]["codigo"], "PERMISO_NADA")
        ejecuta.assert_not_called()


if __name__ == "__main__":
    unittest.main()
