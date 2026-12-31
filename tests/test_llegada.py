"""Avisar de que ha llegado un correo: una vez, diciendo de que cuenta, en el PC y en los aparatos."""
import json
import time
import unittest
from unittest import mock

from nucleo import cobros, correo, empuja, llegada, lugar, pedidos, recados
from tests import buzon as B
from tests.test_buzones import ACME, HIDRO, LUIS, MARTA, Dos
from tests import test_empuja as E

DIA = E.DIA


class Caso(Dos):
    def setUp(self):
        super().setUp()
        llegada._VISTO.clear()
        self.addCleanup(llegada._VISTO.clear)
        recados.recupera()
        self.assertEqual(llegada.mira(), [], "lo que ya estaba no es nuevo")

    def llega(self, cual, quien=LUIS, asunto="Hola", **mas):
        return self.buzon(cual).pon(B.correo(quien, asunto, "Texto.", para=("Ana", f"ana@{cual}.test")), hace_horas=0, **mas)

    def vuelta(self, **mas):
        return llegada.cuenta(llegada.mira(), **mas)


class LlegadaTests(Caso):
    def test_it_is_told_once_and_says_whose_it_is(self):
        n = self.llega("hidrotec", MARTA, "Nave: observaciones al plano")
        dicho, = self.vuelta()
        self.assertEqual((dicho["titulo"], dicho["texto"]), ("Correo para Hidrotec", "Marta Gil: Nave: observaciones al plano"))
        self.assertEqual(dicho["correo"], {"abre": n, "carpeta": f"{HIDRO}: Bandeja de entrada"})
        self.assertIn("Esto", correo.lee(1, f"{HIDRO}: Bandeja de entrada"))
        self.assertEqual(self.vuelta(), [])
        x, = recados.dame()
        self.assertEqual((x["clase"], x["dato"]["clase"], x["nota"]), ("novedades", "correo", ""), "a Claude no se le cuenta: lo ha escrito otro")
        self.assertNotIn("de", x["dato"])

    def test_nothing_is_marked_as_read_and_what_is_already_read_is_not_told(self):
        n = self.llega("acme")
        self.llega("acme", leido=True)
        dicho, = self.vuelta()
        self.assertEqual(dicho["correo"]["abre"], n)
        self.assertEqual(self.buzon("acme").marcas_de()[n], set())

    def test_several_go_in_one_notice_that_opens_the_inbox(self):
        for i in range(5):
            self.llega("acme", LUIS, f"Plano {i}")
        self.llega("hidrotec", MARTA, "Otra cosa")
        acme, hidro = self.vuelta()
        self.assertEqual(acme["titulo"], "5 correos nuevos para Acme")
        self.assertEqual(acme["texto"], "Luis Ortega: Plano 4 · Luis Ortega: Plano 3 · Luis Ortega: Plano 2 · y 2 más")
        self.assertEqual(acme["correo"], {"sitio": "entrada", "cuenta": ACME, "refresca": True})
        self.assertEqual(hidro["titulo"], "Correo para Hidrotec")

    def test_one_account_that_does_not_answer_does_not_silence_the_other(self):
        self.llega("acme")
        self.llega("hidrotec")
        correo._suelta_buzon()
        self.buzon("acme").corta_en = "LOGIN"
        self.assertEqual([d["titulo"] for d in self.vuelta()], ["Correo para Hidrotec"])
        self.buzon("acme").corta_en = ""
        self.assertEqual([d["titulo"] for d in self.vuelta()], ["Correo para Acme"], "el suyo no se pierde")

    def test_the_first_look_at_an_account_only_tells_the_last_minutes(self):
        lugar.LLEGADO.unlink()
        llegada._VISTO.clear()
        self.assertEqual(self.vuelta(), [])
        lugar.LLEGADO.unlink()
        llegada._VISTO.clear()
        self.llega("acme", asunto="Prueba")                   # se pone la cuenta y se manda uno a si misma enseguida
        self.assertEqual([d["texto"] for d in self.vuelta()], ["Luis Ortega: Prueba"])
        self.assertEqual(self.vuelta(), [])

    def test_a_server_that_counts_again_does_not_tell_everything(self):
        self.buzon("acme").serie = 8
        self.assertEqual(self.vuelta(), [])
        self.llega("acme")
        self.assertEqual(len(self.vuelta()), 1)

    def test_it_is_remembered_after_closing_and_with_a_full_disk(self):
        self.llega("acme")
        with mock.patch.object(lugar, "guarda", side_effect=OSError("lleno")):
            self.assertEqual(len(self.vuelta()), 1)
            self.assertEqual(self.vuelta(), [], "sin disco tampoco se repite cada minuto")
        self.llega("acme", asunto="Otro")
        self.assertEqual(len(self.vuelta()), 1)
        llegada._VISTO.clear()                                # se cierra LIV
        self.assertEqual(self.vuelta(), [])

    def test_it_can_be_turned_off_and_does_not_tell_later_what_came_meanwhile(self):
        llegada.pon(False)
        self.assertFalse(correo.estado()["avisa"])
        self.llega("acme")
        self.assertEqual(self.vuelta(), [])
        llegada.pon(True)
        self.assertEqual(self.vuelta(), [])
        self.llega("acme")
        self.assertEqual(len(self.vuelta()), 1)

    def test_a_payment_or_a_request_is_not_told_twice_where_it_is_told_its_way(self):
        n = self.llega("acme", asunto="Solicitud de cotización")
        with mock.patch.object(pedidos, "_todo", return_value={"avisa": True, "pedidos": [{"llave": f"{ACME}|Bandeja de entrada|{n}"}]}), \
                mock.patch.object(cobros, "_todo", return_value={"avisa": True, "cobros": []}):
            llegan = llegada.mira()
            self.assertEqual(llegada.cuenta(llegan, suyos=True), [])
            llegada._VISTO.clear()
            lugar.guarda(lugar.LLEGADO, {"visto": {ACME: {"n": n - 1, "serie": "7"}, HIDRO: {"n": 1, "serie": "7"}}})
            self.assertEqual(len(llegada.cuenta(llegada.mira(), suyos=False)), 1, "si de eso avisa otro sitio, aqui se dice el correo")

    def test_with_a_single_account_it_does_not_say_whose(self):
        correo.quita(HIDRO)
        self.llega("acme", asunto="")
        dicho, = self.vuelta()
        self.assertEqual((dicho["titulo"], dicho["texto"], dicho["correo"]["carpeta"]), ("Correo nuevo", "Luis Ortega: (sin asunto)", "Bandeja de entrada"))

    def test_an_old_one_is_not_told_as_new_when_the_window_opens(self):
        self.llega("acme")
        self.vuelta()
        self.assertEqual(recados.dame(reloj=time.time() + recados.TARDE + 5), [])
        self.assertEqual(recados.sin_ver(), [])

    def test_the_round_looks_every_minute_and_does_the_rest_at_once_only_if_something_came(self):
        hace, llegan = [], [[], ["uno"], []]
        salir = mock.Mock()
        salir.wait.side_effect = [False, False, True]
        with mock.patch.object(correo, "asoma", lambda: hace.append("asoma") or True):
            correo.ronda(salir, y_luego=lambda: hace.append("pagos"), llegan=lambda: llegan.pop(0), avisa=lambda hay: hace.append(hay))
        self.assertEqual(hace, ["asoma", "pagos", "asoma", "pagos", ["uno"]], "al abrir, y cuando llega; el tercer minuto no hay nada")
        self.assertEqual([c.args[0] for c in salir.wait.call_args_list], [60.0] * 3)

    def test_the_notice_comes_even_if_the_rest_fails(self):
        salir, dicho = mock.Mock(), []
        salir.wait.return_value = True
        with mock.patch.object(correo, "asoma", return_value=True):
            correo.ronda(salir, y_luego=lambda: 1 / 0, llegan=lambda: ["uno"], avisa=dicho.append)
        self.assertEqual(dicho, [["uno"]])


@unittest.skipUnless(E.ec, "sin el paquete de cifrado, que solo lleva el servidor")
class AparatosTests(E.AvisarTests):
    """En la tablet y el telefono, con LIV cerrada."""
    for _n in [n for n in dir(E.AvisarTests) if n.startswith("test_")]:
        locals()[_n] = None                       # las suyas ya se pasan alli
    del _n

    def aviso(self, n, asunto="Plano", cuenta=ACME):
        return llegada.aviso(cuenta, "Bandeja de entrada", [{"n": n, "quien": "Luis Ortega", "asunto": asunto}])

    def test_it_reaches_every_device_even_with_a_window_open_elsewhere(self):
        otro = self.alta("Telefono")
        dicho = self.aviso(9)
        with mock.patch.object(empuja.time, "time", return_value=DIA):
            empuja.correo(dicho)
            empuja.correo(dicho)
        recados.deja(dicho["id"], "novedades", {"clase": "correo"}, de="correo", t=DIA)
        recados.oido([dicho["id"]])                # lo ha visto una ventana
        empuja.reparte(DIA + 5)
        empuja.da_vuelta(DIA + 60)
        for uno in (self.tablet, otro):
            self.assertEqual([(x["titulo"], x["texto"]) for x in self.leidos(uno)], [("Correo nuevo", "Luis Ortega: Plano")])
        self.assertEqual(empuja.abre(dicho["id"]), {"que": "correo", "correo": {"abre": 9, "carpeta": "Bandeja de entrada"}, "titulo": "Correo nuevo", "texto": "Luis Ortega: Plano"})

    def test_what_came_at_night_goes_together_in_the_morning(self):
        noche = DIA - 9 * 3600                     # las tres
        with mock.patch.object(empuja.time, "time", return_value=noche):
            for n in (9, 10, 11):
                empuja.correo(self.aviso(n, f"Plano {n}"))
            empuja.correo(self.aviso(4, "Nave", HIDRO))
        empuja.reparte(noche + 5)
        self.assertEqual(self.llegan, [])
        empuja.reparte(DIA)
        self.assertEqual(sorted((x["titulo"], x["texto"]) for x in self.leidos()),
                         [("3 correos nuevos", "Luis Ortega: Plano 11 · Luis Ortega: Plano 10 · Luis Ortega: Plano 9"), ("Correo nuevo", "Luis Ortega: Nave")])

    def test_a_device_that_hides_the_text_does_not_say_who_wrote(self):
        empuja.desde_ventana(self.tablet[0], {"texto": False})
        with mock.patch.object(empuja.time, "time", return_value=DIA):
            empuja.correo(self.aviso(9))
        empuja.reparte(DIA + 5)
        self.assertNotIn("Luis", json.dumps(self.leidos()))


if __name__ == "__main__":
    unittest.main()
