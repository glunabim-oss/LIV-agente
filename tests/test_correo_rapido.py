"""Abrir un correo sin esperar: los de la lista se traen antes, y de uno grande se ve primero el texto."""
import os
from unittest import mock

from nucleo import correo, escenas, papelera
from tests import buzon as B
from tests.test_correo import Caso

LUIS = ("Luis Ortega", "luis@prueba.test")
ENTRADA = "Bandeja de entrada"


class RapidoTests(Caso):
    def setUp(self):
        super().setUp()
        self.cuenta()
        self.corto = self.buzon.pon(B.correo(LUIS, "Corto", "Hola."))
        self.grande = self.buzon.pon(B.correo(LUIS, "Planos", "Van los planos.", adjuntos=[("planos.pdf", os.urandom(400_000))]))
        self.otro = self.buzon.pon(B.correo(LUIS, "Otro", "Otra cosa."))

    def pide(self, **dato):
        return escenas.datos({"cual": "correo", "carpeta": ENTRADA, **dato})

    def sin_red(self, hace):
        antes = len(self.buzon.pedido)
        out = hace()
        self.assertEqual(self.buzon.pedido[antes:], [], "no ha hecho falta el servidor de correo")
        return out

    def test_the_mails_of_the_list_are_there_before_being_clicked(self):
        self.assertEqual(escenas.repasa({"adelanta": [self.otro, self.grande, self.corto, "x", -1], "carpeta": ENTRADA}), {"adelantados": 3})
        self.assertEqual([m for m in self.buzon.marcas_de().values() if m], [], "traerlos no los marca como leídos")
        self.pide()
        self.assertEqual(self.sin_red(lambda: self.pide(abre=self.corto, ya=True))["abierto"]["texto"], "Hola.")
        grande = self.sin_red(lambda: self.pide(abre=self.grande, ya=True))["abierto"]
        self.assertEqual((grande["texto"], grande["a_medias"], grande["adjuntos"]), ("Van los planos.", True, []))
        self.assertEqual(self.sin_red(lambda: escenas.repasa({"adelanta": [self.corto], "carpeta": ENTRADA})), {"adelantados": 0})

    def test_what_is_left_of_a_big_one_comes_after_and_only_what_is_left(self):
        self.pide(abre=self.grande, ya=True)
        self.buzon.pedido.clear()
        entero = self.pide(abre=self.grande, resto=True)["abierto"]
        self.assertEqual((entero["a_medias"], [a["nombre"] for a in entero["adjuntos"]]), (False, ["planos.pdf"]))
        self.assertEqual(self.buzon.pidio("UID FETCH"), [f"UID FETCH {self.grande} (UID BODY.PEEK[]<{correo.PRIMERO}.{correo.ENTERO - correo.PRIMERO}>)"])

    def test_the_rest_of_one_does_not_replace_another_opened_meanwhile(self):
        self.pide(abre=self.grande, ya=True)
        self.pide(abre=self.otro, ya=True)
        self.assertEqual(self.pide(abre=self.grande, resto=True), {"abierto": None, "otro": True})
        self.assertEqual(correo.visto()["abierto"]["n"], self.otro)

    def test_half_a_mail_is_never_taken_for_the_whole_one(self):
        self.pide(abre=self.grande, ya=True)
        self.assertIn("planos.pdf", correo.lee(self.grande, ENTRADA))
        correo._ULTIMO.clear()
        self.pide(abre=self.grande, ya=True)
        self.assertEqual(correo.guarda_pieza(self.grande, ENTRADA, adjunto=1)["nombre"], "planos.pdf")

    def test_what_liv_does_on_its_own_does_not_make_a_click_wait(self):
        self.pide()
        entradas = len(self.buzon.entradas)
        with correo.por_detras(), correo._visita(""):
            pass
        self.assertEqual(len(self.buzon.entradas), entradas + 1, "tiene su propia conexión")
        with correo.por_detras(), correo._visita(""):
            ficha = correo._DETRAS.set(False)
            self.pide(abre=self.corto, ya=True)
            correo._DETRAS.reset(ficha)
        self.assertEqual(len(self.buzon.entradas), entradas + 1, "y el clic, la suya: sin volver a entrar")

    def test_a_connection_that_died_is_replaced_without_asking_the_person(self):
        self.pide(abre=self.corto, ya=True)
        next(v for k, v in correo._ABIERTO.items() if not k[-1])["buzon"].sock.close()
        self.assertEqual(self.pide(abre=self.otro, ya=True)["abierto"]["texto"], "Otra cosa.")

    def test_one_that_came_after_the_folder_was_opened_is_found(self):
        self.pide(abre=self.corto, ya=True)
        self.assertEqual(self.pide(abre=self.buzon.pon(B.correo(LUIS, "Nuevo", "Recién.")), ya=True)["abierto"]["texto"], "Recién.")

    def test_if_the_server_counts_again_the_old_ones_are_forgotten(self):
        self.pide(abre=self.corto, ya=True)
        self.buzon.serie += 1
        self.buzon.carpetas["INBOX"][0]["crudo"] = B.correo(LUIS, "Otro distinto", "Soy otro.").replace(b"\n", b"\r\n")
        self.pide(refresca=True)
        self.assertEqual(self.pide(abre=self.corto, ya=True)["abierto"]["texto"], "Soy otro.")

    def test_deleting_one_only_forgets_that_one(self):
        correo.adelanta([self.corto, self.otro], ENTRADA)
        papelera.borra([self.corto], ENTRADA)
        self.assertEqual([k[2] for k in correo._ULTIMO], [self.otro])

    def test_they_do_not_pile_up_in_memory(self):
        with mock.patch.object(correo, "GUARDADOS", 300_000):
            correo.adelanta([self.corto, self.otro], ENTRADA)
            correo.lee(self.grande, ENTRADA)
        self.assertEqual([k[2] for k in correo._ULTIMO], [self.grande], "el último se queda siempre")

    def test_the_last_ones_of_the_inbox_are_brought_when_liv_looks_by_itself(self):
        correo.asoma()
        correo.adelanta_entradas()
        self.sin_red(lambda: correo.lee(self.otro, ENTRADA, ya=True))
