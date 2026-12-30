"""Lo que se pide desde la tablet y hace el PC: que llegue, que no se haga dos veces y que se vea por donde va."""
import base64
import os
import time
import unittest
from unittest import mock

from nucleo import agente, en_nube, enlace, herramientas, lugar, para_pc, trabajos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_a_la_vez import ConPausa
from tests.test_nube import HAY_SERVIDOR, GemelaTests, Casa

FOTO = {"nombre": "croquis.png", "tipo": "image/png", "datos": b"\x89PNG croquis"}


def en_servidor():
    return mock.patch.dict(os.environ, {"LIV_SERVIDOR": "1"})


class ServidorTests(unittest.TestCase):
    """Donde se apunta."""

    def setUp(self):
        casa_de_prueba(self)
        p = en_servidor()
        p.start()
        self.addCleanup(p.stop)

    def como(self, cual):
        return next(x for x in para_pc._todo()["pedidos"] if x["id"] == cual)

    def test_only_one_pc_gets_it_and_that_one_can_ask_again(self):
        x = para_pc.pide("Escala el plano de la Torre Norte", programa="autocad", fotos=[FOTO])
        got = para_pc.coge(x["id"], "pc1")
        self.assertEqual((got["que"], base64.b64decode(got["fotos"][0]["datos"])), (x["que"], FOTO["datos"]))
        self.assertEqual(para_pc.coge(x["id"], "pc1"), got, "la respuesta se perdio: se le da igual")
        with self.assertRaises(Fallo) as f:
            para_pc.coge(x["id"], "pc2")
        self.assertEqual(f.exception.code, "PARA_PC_YA")
        para_pc._pon(x["id"], "marcha", "")
        with self.assertRaises(Fallo):
            para_pc.coge(x["id"], "pc1")

    def test_what_was_taken_out_is_not_given(self):
        x = para_pc.pide("Abre el modelo", fotos=[FOTO])
        self.assertEqual(len(list(lugar.PARA_PC_FOTOS.iterdir())), 1)
        para_pc.quita(x["id"])
        self.assertEqual(list(lugar.PARA_PC_FOTOS.iterdir()), [])
        with self.assertRaises(Fallo) as f:
            para_pc.coge(x["id"], "pc1")
        self.assertEqual(f.exception.code, "PARA_PC_NO")

    def test_one_of_last_month_does_not_start_alone(self):
        x = para_pc.pide("Lo del mes pasado")
        with mock.patch.object(para_pc.time, "time", return_value=time.time() + 8 * 86400), self.assertRaises(Fallo) as f:
            para_pc.coge(x["id"], "pc1")
        self.assertEqual(f.exception.code, "PARA_PC_VIEJO")
        self.assertEqual(self.como(x["id"])["como"], "espera")

    def test_it_says_what_there_is_and_nothing_empty_goes_in(self):
        for mal in ("", "  ", None, "x" * (para_pc.LARGO + 1)):
            with self.assertRaises(Fallo):
                para_pc.pide(mal)
        x = para_pc.pide("Limpia el plano")
        self.assertIn("Espera a que enciendas tu PC", para_pc.panel(False)["pedidos"][0]["ve"])
        self.assertIn("está encendido", para_pc.panel(True)["pedidos"][0]["ve"])
        para_pc._pon(x["id"], "marcha", "")
        self.assertIn("no llego a tu PC", para_pc.panel(False)["pedidos"][0]["ve"])

    def test_news_are_told_once_even_after_closing(self):
        x, van = para_pc.pide("Limpia el plano"), []
        deja = lambda cual, dato, nota: van.append((cual, dato["texto"])) or True        # noqa: E731
        para_pc.noticias(deja)
        self.assertEqual(van, [])
        para_pc._pon(x["id"], "clic", "escalar Planta.dwg")
        para_pc.noticias(deja)
        para_pc.noticias(deja)
        para_pc._pon(x["id"], "hecho", "Listo: 3 capas fuera.")
        para_pc.noticias(lambda *_: False)          # el disco no ha dejado: se cuenta a la siguiente
        para_pc.noticias(deja)
        self.assertEqual([c for c, _ in van], [f"pp_{x['id']}_clic", f"pp_{x['id']}_hecho"])
        self.assertIn("escalar Planta.dwg", van[0][1])
        self.assertIn("3 capas", van[1][1])

    def test_the_tool_lives_here_and_not_in_the_pc(self):
        self.assertIn("al_pc", [h.nombre for h in en_nube.quedan(herramientas.CATALOGO)])
        mano = herramientas.por_nombre()["al_pc"]
        dicho = mano.hace({"accion": "pedir", "que": "Abre el Excel de cargas", "titulo": "Excel de cargas"})
        self.assertIn("Aún no está hecho", dicho)
        cual = para_pc._todo()["pedidos"][0]["id"]
        self.assertIn(cual, mano.hace({"accion": "ver"}))
        self.assertIn("Quitado", mano.hace({"accion": "quitar", "pedido": cual}))
        self.assertTrue(mano.recela({"accion": "pedir"}), "si ha leido un correo, pedirle algo al PC espera su clic")
        self.assertFalse(mano.recela({"accion": "ver"}))
        with mock.patch.dict(os.environ, {"LIV_SERVIDOR": ""}):
            self.assertNotIn("al_pc", [h.nombre for h in en_nube.quedan(herramientas.CATALOGO)])
            with self.assertRaises(Fallo):
                para_pc.pide("x")


class PCTests(ConPausa):
    """Donde se hace. El servidor es una lista que da cada pedido una vez."""

    def setUp(self):
        super().setUp()
        self.dados = []

    def llega(self, *cuales):
        lugar.guarda(lugar.PARA_PC, {"v": 1, "pedidos": [{"id": f"p_{n:012x}", "que": que, "titulo": que.capitalize(), "programa": "", "proyecto": "", "fotos": [], "puesto": time.time(), "cuando": 0,
                                                          "como": "espera", "dice": ""} for n, que in enumerate(cuales, 1)]})

    def coge(self, cual):
        self.dados.append(cual)
        x = next(x for x in para_pc._todo()["pedidos"] if x["id"] == cual)
        return {**{k: x[k] for k in ("id", "que", "titulo", "programa", "proyecto")}, "fotos": [{**FOTO, "datos": base64.b64encode(FOTO["datos"]).decode()}], "faltan": 0}

    def ronda(self):
        with mock.patch.object(enlace, "coge", self.coge):
            return self.liv.de_la_tablet()

    def de(self, n):
        return para_pc._todo()["pedidos"][n - 1]

    def espera(self, dice):
        for _ in range(250):
            if dice():
                return
            time.sleep(0.02)
        self.fail("no ha llegado a pasar")

    def acaba(self, n):
        chat = trabajos.de_pedido(self.de(n)["id"])
        self.espera(lambda: chat in self.pausa.sigue)
        self.pausa.sigue[chat].set()
        self.espera(lambda: chat not in self.liv.en_marcha())
        return chat

    def test_it_gets_its_own_chat_works_and_tells_how_it_ended(self):
        self.llega("limpia el plano")
        self.assertTrue(self.ronda())
        chat = trabajos.de_pedido(self.de(1)["id"])
        self.assertTrue(self.dice("trabajos")[1]["chats"][0]["tablet"])
        self.assertEqual(self.de(1)["como"], "marcha")
        self.assertFalse(self.ronda(), "nada nuevo que contar")
        self.acaba(1)
        self.ronda()
        self.assertEqual((self.de(1)["como"], self.de(1)["dice"]), ("hecho", "Hecho: limpia el plano"))
        self.assertEqual(self.pausa.fotos["limpia el plano"], ["croquis.png"])
        self.assertEqual(self.dados, [self.de(1)["id"]])
        # Acabado, se quede o no el chat, no vuelve a empezar.
        self.dice("trabajo", {"hace": "borra", "id": chat})
        self.ronda()
        self.assertEqual((self.de(1)["como"], len(self.dados)), ("hecho", 1))

    def test_deleting_its_chat_does_not_make_another(self):
        self.llega("limpia el plano")
        self.ronda()
        chat = self.acaba(1)
        self.dice("trabajo", {"hace": "borra", "id": chat})
        self.ronda()
        self.assertEqual((self.de(1)["como"], len(self.dados), trabajos._todo()["chats"]), ("borrado", 1, []))

    def test_what_does_not_fit_waits_in_the_server(self):
        self.llega(*(f"trabajo {n}" for n in range(1, 7)))
        self.ronda()
        van = len(self.dados)
        self.assertLess(van, 6)
        self.assertEqual(self.de(6)["como"], "espera")
        self.ronda()
        self.assertEqual(len(self.dados), van)
        self.acaba(1)
        self.ronda()
        self.assertEqual(len(self.dados), van + 1)

    def test_closed_right_after_making_the_chat_it_starts_that_same_one(self):
        self.llega("limpia el plano")
        with mock.patch.object(self.liv, "reparte", side_effect=SystemExit), self.assertRaises(SystemExit):
            self.ronda()                            # se apago justo ahi
        self.assertEqual(self.de(1)["como"], "espera")
        chat = trabajos.de_pedido(self.de(1)["id"])
        self.ronda()
        self.assertEqual([c["id"] for c in trabajos._todo()["chats"]], [chat])
        self.acaba(1)
        self.ronda()
        self.assertEqual(self.de(1)["como"], "hecho")

    def test_another_pc_was_faster(self):
        self.llega("limpia el plano", "resume el informe")

        def coge(cual):
            if cual == self.de(1)["id"]:
                raise Fallo("Ese pedido ya lo tiene un PC.", "PARA_PC_YA", 409)
            return self.coge(cual)
        with mock.patch.object(enlace, "coge", coge):
            self.liv.de_la_tablet()
        self.assertEqual([c["titulo"] for c in trabajos._todo()["chats"]], ["Resume el informe"])

    def test_without_network_nothing_starts_and_nothing_breaks(self):
        self.llega("limpia el plano")
        with mock.patch.object(enlace, "coge", side_effect=Fallo("No llego al servidor.", "SERVIDOR_NO", 502)):
            self.assertFalse(self.liv.de_la_tablet())
        self.assertEqual((trabajos._todo()["chats"], self.de(1)["como"]), ([], "espera"))

    def test_a_pc_can_be_told_not_to_take_them(self):
        self.llega("limpia el plano")
        lugar.ajusta(recoge_pedidos=False)
        self.ronda()
        self.assertEqual(self.dados, [])

    def test_a_change_waits_for_a_click_here_and_the_tablet_sees_which(self):
        self.llega("limpia el plano")
        self.ronda()
        chat = trabajos.de_pedido(self.de(1)["id"])
        with mock.patch.object(self.liv, "trabajos", lambda: {"chats": [{"id": chat, "como": "espera", "usd": 0.0}]}), mock.patch.object(self.liv, "que_espera", lambda _c: ["escalar Planta.dwg"]):
            self.ronda()
        self.assertEqual((self.de(1)["como"], self.de(1)["dice"]), ("clic", "escalar Planta.dwg"))
        self.acaba(1)

    def test_who_does_it_knows_it_came_from_the_tablet(self):
        self.llega("limpia el plano")
        with mock.patch.object(agente.Agente, "anota", autospec=True) as anota:
            self.ronda()
            self.espera(lambda: anota.called)
        self.assertIn("desde la tablet", anota.call_args[0][1])
        self.acaba(1)


@unittest.skipUnless(HAY_SERVIDOR, "el servidor es Linux, con su paquete de cifrado")
class DePuntaAPuntaTests(Casa):
    """Con el servidor de verdad en otro proceso, y el PC aqui."""
    setUp, enlaza, vuelta, alli = GemelaTests.setUp, GemelaTests.enlaza, GemelaTests.vuelta, GemelaTests.alli

    def test_from_the_tablet_to_the_pc_and_back(self):
        self.enlaza()
        self.vuelta()
        estado, d = self.n.pide("/api/trabajo", {"hace": "pide_pc", "que": "Limpia el plano de la Torre Norte", "programa": "autocad"})
        self.assertEqual(estado, 200, d)
        self.assertEqual(d["para_pc"]["pedidos"][0]["programa"], "AutoCAD")
        self.vuelta()
        hechos = []
        titulos = para_pc.recoge(enlace.coge, hechos.extend, lambda: True, lambda _c: False)
        self.assertEqual((titulos, len(hechos)), (["Limpia el plano de la Torre Norte"], 1))
        with self.assertRaises(Fallo):             # otro PC, o este dentro de un rato, ya no
            self.vuelta()
            enlace.coge(d["pedido"])
        self.vuelta()
        self.assertEqual(self.n.pide("/api/trabajo", {"hace": "quita_pc", "id": d["pedido"]})[0], 409, "lo tiene el PC")
        para_pc._pon(d["pedido"], "hecho", "Hecho: 3 capas fuera.")
        self.vuelta()
        x = self.n.pide("/api/trabajos")[1]["para_pc"]["pedidos"][0]
        self.assertEqual((x["ve"], x["dice"]), ("Terminado", "Hecho: 3 capas fuera."))
        self.assertEqual(enlace.DICE, [], "que cada lado apunte lo suyo no es un choque que contar")
        self.assertTrue(any("3 capas" in n["texto"] for n in self.n.pide("/api/pulso")[1]["novedades"]))
        enlace.suelta()

    def test_taken_out_in_the_tablet_before_the_pc_wakes(self):
        self.enlaza()
        self.vuelta()
        d = self.n.pide("/api/trabajo", {"hace": "pide_pc", "que": "Limpia el plano"})[1]
        self.vuelta()                              # el PC ya sabe que existe
        self.assertEqual(self.n.pide("/api/trabajo", {"hace": "quita_pc", "id": d["pedido"]})[0], 200)
        self.assertEqual(para_pc.recoge(enlace.coge, lambda _: self.fail("no se hace"), lambda: True, lambda _c: False), [])
        self.vuelta()
        self.assertEqual(para_pc._todo()["pedidos"], [])
        enlace.suelta()


if __name__ == "__main__":
    unittest.main()
