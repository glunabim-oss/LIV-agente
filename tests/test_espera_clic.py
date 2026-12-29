"""Terminar de responder no es terminar el encargo: lo que espera un clic se guarda entero, y lo aprobado queda escrito antes de hacerlo."""
import json
import time
import unittest
from unittest import mock

from nucleo import trabajos_vista, hoja, cola, diario, herramientas, lugar, memoria, pc, sesion, taller, trabajos
from nucleo.agente import Agente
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
        self.chat = next((c["id"] for c in trabajos_vista.panel()["chats"]), "")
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
        self.chat = next((c["id"] for c in trabajos_vista.panel()["chats"]), "")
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
    def test_the_click_waits_until_the_request_is_on_disk(self):
        """Lo que espera un clic y no se pudo guardar sigue en pantalla, pero con el «sí» no se hace nada hasta que quepa."""
        de_verdad = cola.guarda

        def llena(x):
            if x.get("espera"):
                raise OSError("no queda sitio")
            de_verdad(x)
        with mock.patch.object(cola, "guarda", llena):
            self.empieza(dice("Cerrado."))
            eventos = self.pulsa()
            self.assertEqual([e["codigo"] for e in eventos if e["t"] == "fallo"], ["TRABAJOS_DISCO"])
            self.ejecuta.assert_not_called()
            self.assertEqual(self.como(), "espera")
        self.pulsa()                               # ya cabe: el mismo clic vale
        self.ejecuta.assert_called_once()
        self.assertEqual((self.como(), self.en_disco()), ("", []))

    def test_what_did_not_fit_is_saved_as_soon_as_it_does(self):
        de_verdad = cola.guarda
        with mock.patch.object(cola, "guarda", lambda x: (_ for _ in ()).throw(OSError()) if x.get("espera") else de_verdad(x)):
            self.empieza()
        [x] = self.liv.retoma._lista
        self.assertTrue(x["suelto"])
        self.dice("pulso")
        self.assertNotIn("suelto", x)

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
            visto.append((hoja.como_acabo(self.chat), self.en_disco()))
            return "codigo de salida 0"
        self.pulsa(hace=hace)
        self.assertEqual(visto, [("cortado", ["cierra chrome"])], "si LIV se cierra aqui, no puede decir que seguia esperando ni que acabo")
        self.assertEqual((hoja.como_acabo(self.chat), self.en_disco()), ("", []))

    def test_closing_while_it_is_being_done_says_it_may_be_done(self):
        self.empieza(dice("Cerrado."))
        with mock.patch.object(trabajos, "acaba", side_effect=OSError), mock.patch.object(cola, "quita", side_effect=OSError):
            self.pulsa()                           # lo hizo, y no llego a apuntarse nada mas
        d = self.cierra_y_abre()
        self.assertEqual(([x["hilo"] for x in d["cortados"]], d["esperaban"], self.como()), ([self.chat], [], "cortada"))
        self.assertIn("puede estar hecho, o a medias", self.notas()[-1])

    def test_if_the_yes_cannot_be_written_it_is_not_done_and_the_card_stays(self):
        self.empieza()
        real = hoja.suma

        def suma(chat, linea, firme=False):
            if "contesta" in linea:
                raise OSError("disco lleno")
            return real(chat, linea, firme)
        with mock.patch.object(hoja, "suma", suma):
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
        self.chat, self.tarjeta = trabajos_vista.panel()["chats"][0]["id"], tarjetas[0]
        self.pulsa()
        self.assertEqual((self.como(), self.en_disco(), len(hoja.como_quedo(self.chat).espera)), ("espera", ["cierra los dos"], 1))
        self.assertEqual(len(self.cierra_y_abre()["esperaban"]), 1)


    def test_saying_no_to_one_card_does_not_lose_the_other(self):
        """Lo que encontro la cuarta auditoria: el «no» vaciaba lo que esperaba, y al abrir LIV el encargo se borraba."""
        self.dos()
        self.assertNotEqual(self.tarjetas[0]["id"], self.tarjetas[1]["id"])
        self.pulsa_y_se_cierra(0)
        self.ejecuta.assert_not_called()
        d = self.cierra_y_abre(*(t() for t in TARJETA))
        self.assertEqual(([x["hilo"] for x in d["esperaban"]], d["cortados"], self.en_disco()), ([self.chat], [], ["cierra los dos"]))
        quedo = hoja.como_quedo(self.chat)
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
        (papel,) = lugar.CHATS.glob("t_*.jsonl")
        ve = self.tarjetas[0]["ve"]
        crudo = papel.read_text(encoding="utf-8").replace(self.tarjetas[1]["ve"], ve)
        for cual in (0, 1):
            quedo = hoja.segun(crudo + json.dumps({"turno": "tu_x", "contesta": ve, "propuesta": self.tarjetas[cual]["id"], "si": False}) + "\n")
            self.assertEqual((quedo.como, quedo.espera), ("permiso", (ve,)))

    def test_a_no_does_not_turn_a_failure_into_done(self):
        self.abre(respuesta([usa("ejecutar", ORDEN)], "tool_use"), 401)
        self.tarjeta = next(e for e in self.turno(dato={"texto": "cierra chrome"}, mas={"X-Hilo": "nuevo"}) if e["t"] == "permiso")
        self.chat = trabajos_vista.panel()["chats"][0]["id"]
        self.pulsa(si=False)
        self.assertEqual((self.como(), hoja.como_acabo(self.chat), self.en_disco()), ("cortada", "fallo", ["cierra chrome"]))
        self.assertEqual([x["hilo"] for x in self.cierra_y_abre()["cortados"]], [self.chat])

    def test_what_the_previous_version_wrote_is_still_understood(self):
        linea = lambda **d: json.dumps(d, ensure_ascii=False)                   # noqa: E731
        base = [linea(turno="tu_1", dicho="x"), linea(turno="tu_1", ev=[], espera=["uno", "dos"])]
        for mas, sale in (([], ("permiso", ("uno", "dos"), ())),
                          ([linea(turno="tu_2", contesta="uno", si=False)], ("permiso", ("dos",), ("uno",))),
                          ([linea(turno="tu_2", contesta="uno", si=True)], ("cortado", ("dos",), ())),
                          ([linea(turno="tu_2", contesta="uno", si=False), linea(turno="tu_2", ev=[])], ("", (), ("uno",)))):
            q = hoja.segun("\n".join(base + mas))
            self.assertEqual((q.como, q.espera, q.no), sale)


FOTO = {"n": 1, "nombre": "plano.png", "tipo": "image/png", "datos": png()}


class DirectoTests(EnUnChat):
    """Lo que encontro la quinta auditoria: lo pedido directamente se escribia sin sus fotos, y un cierre las perdia."""

    def test_everything_is_on_disk_before_the_agent_starts(self):
        visto, real = [], Agente.turno

        def mira(yo, dicho, emite, **mas):
            (x,) = [json.loads(r.read_bytes()) for r in lugar.COLA.glob("t_*.json")]
            visto.append((x["que"], len(x["fotos"]), len(list(lugar.COLA.glob("*.foto"))), hoja.como_acabo(x["chat"])))
            return real(yo, dicho, emite, **mas)
        with mock.patch.object(Agente, "turno", mira), mock.patch.object(taller, "toma", return_value=[dict(FOTO)]):
            self.abre(dice("Son dos."))
            self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": "nuevo"})
        self.assertEqual(visto, [("cuenta las puertas", 1, 1, "cortado")])
        self.assertEqual(list(lugar.COLA.iterdir()), [], "acabado, no queda ninguna foto en el disco")

    def test_closing_halfway_keeps_the_pictures_and_doing_it_again_sends_them(self):
        self.abre(dice("Son dos."))
        with mock.patch.object(taller, "toma", return_value=[dict(FOTO)]), mock.patch.object(trabajos, "acaba", side_effect=OSError), \
                mock.patch.object(cola, "quita", side_effect=OSError):
            self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": "nuevo"})
        self.chat = trabajos_vista.panel()["chats"][0]["id"]
        d = self.cierra_y_abre(dice("Son dos."))
        self.assertEqual([x["hilo"] for x in d["cortados"]], [self.chat])
        self.dice("trabajo", {"hace": "empieza", "id": self.chat})
        self.espera(lambda: self.red.pedidos and self.como() == "")
        self.assertIn('"image"', json.dumps(self.red.pedidos[0]["messages"]))
        self.assertEqual(list(lugar.COLA.iterdir()), [])

    def test_closing_between_saving_it_and_starting_it_is_told_as_not_started(self):
        """En un chat nuevo, y en uno donde lo anterior habia acabado bien."""
        for hilo in ("nuevo", "suyo"):
            with self.subTest(hilo):
                self.abre(dice("Vale."))
                if hilo == "suyo":
                    self.turno(dato={"texto": "hola"}, mas={"X-Hilo": "nuevo"})
                    hilo = trabajos_vista.panel()["chats"][0]["id"]
                with mock.patch.object(taller, "toma", return_value=[dict(FOTO)]), mock.patch.object(hoja, "empieza", side_effect=OSError), \
                        mock.patch.object(trabajos, "acaba", side_effect=OSError):
                    self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": hilo})
                self.chat = trabajos_vista.panel()["chats"][0]["id"]
                d = self.cierra_y_abre(dice("Son dos."))
                self.assertEqual(([x["hilo"] for x in d["quedan"]], d["cortados"]), ([self.chat], []))
                turno = self.dice("trabajo_abre", {"id": self.chat})[1]["turnos"][-1]
                self.assertEqual((turno["dicho"], turno["eventos"][0]["d"]), ("cuenta las puertas", trabajos_vista.SE_QUEDO), "lo pedido se ve")
                self.dice("trabajo", {"hace": "empieza", "id": self.chat})
                self.espera(lambda: self.red.pedidos and self.como() == "")
                self.assertIn('"image"', json.dumps(self.red.pedidos[0]["messages"]))
                self.assertEqual(self.cierra_y_abre()["quedan"], [], "hecho: no vuelve a ofrecerse")
                trabajos.haz({"hace": "borra", "id": self.chat})

    def test_if_it_cannot_be_saved_it_does_not_start_and_the_pictures_stay_in_the_window(self):
        self.abre(dice("Son dos."))
        with mock.patch.object(taller, "toma", return_value=[dict(FOTO)]), mock.patch.object(taller, "devuelve") as devuelve, \
                mock.patch.object(cola, "guarda", side_effect=OSError("no queda sitio")):
            eventos = self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": "nuevo"})
        fallo = next(e for e in eventos if e["t"] == "fallo")
        self.assertEqual((fallo["codigo"], self.red.pedidos), ("TRABAJOS_DISCO", []))
        self.assertIn("con sus imágenes", fallo["d"])
        devuelve.assert_called_once()

    def test_after_a_failure_the_pictures_are_in_the_chat_and_are_not_sent_twice(self):
        self.abre(401, dice("Son dos."))
        with mock.patch.object(taller, "toma", return_value=[dict(FOTO)]), mock.patch.object(taller, "devuelve") as devuelve:
            self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": "nuevo"})
            devuelve.assert_not_called()
            self.chat = trabajos_vista.panel()["chats"][0]["id"]
            self.assertEqual((self.como(), self.en_disco()), ("cortada", ["cuenta las puertas"]))
            self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": self.chat})
        dicho = json.dumps(self.red.pedidos[-1]["messages"], ensure_ascii=False)
        self.assertNotIn("Después añadió", dicho)
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []))

    def test_work_that_starts_talking_to_her_takes_its_pictures_to_its_chat(self):
        self.abre()
        v = self.liv.arranca("", "limpia el plano", "liv")
        v.pedido, v.fotos = "limpia el plano", [dict(FOTO)]
        chat = self.liv.pasa_a_trabajo(v, {"tema": "charla", "programa": "autocad"}, "limpia el plano")
        self.assertEqual((self.en_disco(), len(list(lugar.COLA.glob("*.foto"))), v.encargo["chat"]), (["limpia el plano"], 1, chat["id"]))
        self.liv.acaba(v)

    def test_if_its_chat_cannot_be_saved_no_empty_one_is_left(self):
        self.abre()
        v = self.liv.arranca("", "limpia el plano", "liv")
        with mock.patch.object(cola, "guarda", side_effect=OSError):
            self.assertIsNone(self.liv.pasa_a_trabajo(v, {"tema": "charla", "programa": "autocad"}, "limpia el plano"))
        self.assertEqual((trabajos_vista.panel()["chats"], v.chat, v.encargo), ([], "", None))
        self.liv.acaba(v)


class AntesDeTocarTests(EnUnChat):
    """Una sola regla, en un chat o hablando con ella, con tarjeta o sin ella: lo que cambia algo se escribe antes, o no se hace."""
    APUNTA = {"dato": "le gusta el café"}

    def recuerda(self, hilo, hace, *mas):
        self.abre(respuesta([usa("recordar", self.APUNTA)], "tool_use"), dice("Vale."), *mas)
        with mock.patch.object(memoria, "recuerda", side_effect=hace) as self.hecho:
            return self.turno(dato={"texto": "recuerda que me gusta el café"}, mas={"X-Hilo": hilo})

    def test_it_is_on_disk_before_it_is_done(self):
        for hilo in ("nuevo", "liv"):
            with self.subTest(hilo):
                visto = []

                def hace(*_a, **_k):
                    chats = trabajos_vista.panel()["chats"]
                    visto.append(hoja.como_quedo(chats[0]["id"]).iba if hilo == "nuevo" else (lugar.lee(lugar.A_MEDIAS, {}).get("iba") or [""])[0])
                    return "Apuntado."
                self.recuerda(hilo, hace)
                self.assertIn("café", visto[0])
                self.assertIsNone(sesion.cortado())

    def test_if_it_cannot_be_written_it_is_not_done(self):
        real, guarda = hoja.suma, lugar.guarda

        def suma(chat, linea, firme=False):
            if "va" in linea:
                raise OSError("no queda sitio")
            return real(chat, linea, firme)

        def no(ruta, dato):
            if ruta == lugar.A_MEDIAS:
                raise OSError("no queda sitio")
            return guarda(ruta, dato)
        for hilo in ("nuevo", "liv"):
            with self.subTest(hilo), mock.patch.object(hoja, "suma", suma), mock.patch.object(lugar, "guarda", no):
                eventos = self.recuerda(hilo, lambda *_a: "Apuntado.")
                self.hecho.assert_not_called()
                paso = next(e for e in eventos if e["t"] == "accion")
                self.assertEqual((paso["ok"], paso["dice"]), (False, sesion.NO_LO_HAGO))
                self.assertEqual(eventos[-1]["como"], "completo", "la conversacion sigue")

    def test_talking_to_her_a_yes_that_cannot_be_written_is_not_done_and_the_card_stays(self):
        self.empieza(hilo="liv")
        guarda = lugar.guarda

        def no(ruta, dato):
            if ruta == lugar.A_MEDIAS:
                raise OSError("no queda sitio")
            return guarda(ruta, dato)
        with mock.patch.object(lugar, "guarda", no):
            eventos = self.pulsa()
            self.ejecuta.assert_not_called()
            self.assertEqual((eventos[0]["codigo"], len(self.dice("sesion")[1]["permisos"])), ("TRABAJOS_DISCO", 1))

    def test_what_it_was_about_to_do_is_told_when_opening(self):
        for hilo in ("nuevo", "liv"):
            with self.subTest(hilo):
                with mock.patch.object(trabajos, "acaba", side_effect=OSError), mock.patch.object(cola, "quita", side_effect=OSError), \
                        mock.patch.object(sesion, "acaba_a_medias"):
                    self.recuerda(hilo, lambda *_a: "Apuntado.")
                self.chat = next((c["id"] for c in trabajos_vista.panel()["chats"]), "")
                d = self.cierra_y_abre()
                if hilo == "liv":
                    self.assertIn("Consta que hizo: ", d["turno"]["eventos"][-2]["d"])
                else:
                    self.assertRegex(self.notas()[-1], "Lo último que iba a hacer es «.*café.*»: puede estar hecho")

    def test_with_her_the_pictures_are_not_kept_and_it_says_so(self):
        sesion.apunta_a_medias("tu_1", "mira esto", fotos=2)
        self.assertEqual([e["d"] for e in sesion.cortado()["eventos"] if e["t"] == "nota"][-1], sesion.SIN_FOTOS)

    def test_what_was_done_stays_in_the_diary(self):
        self.recuerda("liv", lambda *_a: "Apuntado.")
        self.assertIn("LIV hizo: ", diario.rastro())
        self.empieza(dice("Cerrado."), hilo="liv")
        self.pulsa()
        self.assertIn("LIV hizo: cerrar Chrome", diario.rastro())

    def test_every_tool_that_only_looks_exists_and_none_of_them_asks(self):
        todas = {h.nombre: h for h in herramientas.CATALOGO}
        self.assertEqual(herramientas.MIRAN - set(todas), set())
        self.assertEqual([n for n in herramientas.MIRAN if todas[n].permiso or todas[n].recela and n not in ("leer_pagina", "mirar_web")], [])


class SinDiscoTests(EnUnChat):
    """El encargo no se retira hasta que consta en el disco como acabo."""

    def lleno(self):
        """El disco no deja escribir como acaba un turno; lo demas, si."""
        real, self.cabe = hoja.suma, False

        def suma(chat, linea, firme=False):
            if "ev" in linea and not self.cabe:
                raise OSError("no queda sitio")
            return real(chat, linea, firme)
        parche = mock.patch.object(hoja, "suma", suma)
        parche.start()
        self.addCleanup(parche.stop)

    def pide_uno(self, *mas):
        self.lleno()
        self.abre(dice("Hecho: son dos."), *mas)
        with mock.patch.object(taller, "toma", return_value=[{"nombre": "plano.png", "tipo": "image/png", "datos": png()}]):
            eventos = self.turno(dato={"texto": "cuenta las puertas"}, mas={"X-Hilo": "nuevo"})
        self.chat = trabajos_vista.panel()["chats"][0]["id"]
        return eventos

    def test_it_is_kept_until_it_is_written_and_then_removed(self):
        eventos = self.pide_uno()
        self.assertIn(trabajos_vista.SIN_REGISTRAR, [e.get("d") for e in eventos])
        self.assertEqual((self.como(), self.en_disco()), ("singuardar", ["cuenta las puertas"]))
        self.assertEqual(self.dice("pulso")[1]["guardado"], False)
        self.assertEqual(self.como(), "singuardar")
        visto = self.dice("trabajo_abre", {"id": self.chat})[1]["turnos"][-1]["eventos"]
        self.assertEqual([e["d"] for e in visto if e["t"] == "texto"], ["Hecho: son dos."], "lo que contesto se ve aunque no este en el disco")
        self.assertNotIn(trabajos_vista.CORTADO, [e.get("d") for e in visto])
        self.assertEqual(self.dice("trabajo", {"hace": "empieza", "id": self.chat})[0], 409, "ya acabo: no hay nada que repetir")
        self.cabe = True
        self.assertEqual(self.dice("pulso")[1]["guardado"], True, "la ventana vuelve a pedir la lista")
        self.assertEqual((self.como(), hoja.como_acabo(self.chat), list(lugar.COLA.iterdir())), ("", "", []))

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
        self.assertEqual((self.como(), self.liv.retoma.sin_guardar()), ("espera", [self.chat]))
        eventos = self.pulsa()
        self.assertEqual((eventos[0]["codigo"], self.ejecuta.called), ("TRABAJOS_DISCO", False))
        self.cabe = True
        self.pulsa()
        self.ejecuta.assert_called_once()
        self.assertEqual((self.como(), list(lugar.COLA.iterdir())), ("", []))

    def test_half_a_line_does_not_spoil_the_next(self):
        self.empieza()
        papel = hoja.ruta(self.chat)
        with papel.open("a", encoding="utf-8") as f:
            f.write('{"turno": "tu_roto", "ev": [{"t": "te')
        hoja.contesta(self.chat, "tu_y", {"id": self.tarjeta["id"], "ve": self.tarjeta["ve"]}, False)
        self.assertEqual(hoja.como_quedo(self.chat).no, (self.tarjeta["ve"],))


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
        self.assertIn("Iba a hacer «cerrar Chrome»: puede estar hecho, o a medias", visto[0]["eventos"][0]["d"])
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
        (papel,) = lugar.COLA.glob("t_*.json")
        self.assertEqual(set(json.loads(papel.read_bytes())), {"v", "chat", "que", "fotos", "puesto", "turno"})
        self.cierra_y_abre()
        with mock.patch.object(pc, "ejecuta") as ejecuta:
            eventos = self.turno("/api/permiso", dato={"n": self.tarjeta["n"], "si": True, "huella": self.tarjeta["huella"]})
        self.assertEqual(eventos[0]["codigo"], "PERMISO_NADA")
        ejecuta.assert_not_called()


if __name__ == "__main__":
    unittest.main()
