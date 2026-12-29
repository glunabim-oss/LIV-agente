"""El PIN de la ventana en este PC, y las claves de Claude y ElevenLabs cifradas."""
import json
import os
import sys
import time
import unittest
from unittest import mock

from nucleo import cofre, lugar, pestillo, recados
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_servidor import Caso

PIN = "48213"
SIN_TOCAR = pestillo.sin_tocar


class PestilloTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.p = pestillo.Pestillo()
        parche = mock.patch.object(pestillo, "sin_tocar", lambda: None)
        parche.start()
        self.addCleanup(parche.stop)

    def falla(self, codigo, **dato):
        with self.assertRaises(Fallo) as f:
            self.p.haz(dato)
        self.assertEqual(f.exception.code, codigo)
        return str(f.exception)

    def test_without_a_pin_nothing_is_asked(self):
        self.assertFalse(self.p.deja("estado"))
        self.assertEqual(self.p.estado(), {"puesto": False, "minutos": 15, "echado": False})
        self.falla("PESTILLO_SIN", que="echa")

    def test_a_pin_is_kept_only_as_its_print_and_asked_when_liv_opens(self):
        dado = self.p.haz({"que": "pon", "pin": PIN})
        self.assertRegex(dado["codigo"], r"^[A-Z0-9]{5}-[A-Z0-9]{5}$")
        self.assertFalse(self.p.deja("estado"), "quien lo acaba de poner sigue dentro")
        crudo = lugar.PESTILLO.read_text(encoding="utf-8")
        self.assertNotIn(PIN, crudo)
        self.assertNotIn(dado["codigo"].replace("-", ""), crudo)
        otra = pestillo.Pestillo()
        for ruta in ("estado", "turno", "tablero", "escena", "correo_adjunto", "salir"):
            with self.assertRaises(Fallo) as f:
                otra.deja(ruta)
            self.assertEqual((f.exception.code, f.exception.status), ("PESTILLO", 423))
        self.assertTrue(otra.deja("pulso") and otra.deja("pestillo"))
        self.assertFalse(otra.haz({"que": "entra", "pin": PIN})["echado"])
        self.assertFalse(otra.deja("estado"))

    def test_easy_ones_are_refused(self):
        for malo, codigo in (("123", "PIN_CORTO"), ("12a4", "PIN_CORTO"), ("", "PIN_CORTO"), ("1111", "PIN_FACIL"), ("1234", "PIN_FACIL"), ("9876", "PIN_FACIL")):
            self.falla(codigo, que="pon", pin=malo)

    def test_failures_wait_longer_each_time_and_closing_liv_does_not_forget_them(self):
        self.p.haz({"que": "pon", "pin": PIN})
        self.p.echa()
        for _ in range(4):
            self.falla("PESTILLO_NO", que="entra", pin="00001")
        self.assertIn("un minuto", self.falla("PESTILLO_ESPERA", que="entra", pin="00001"))
        self.p = pestillo.Pestillo()
        self.falla("PESTILLO_ESPERA", que="entra", pin=PIN)
        ahora = time.time()
        with mock.patch.object(pestillo.time, "time", lambda: ahora + 61):
            self.assertIn("2 minutos", self.falla("PESTILLO_ESPERA", que="entra", pin="00001"))
        with mock.patch.object(pestillo.time, "time", lambda: ahora + 61 + 121):
            self.p.haz({"que": "entra", "pin": PIN})
        self.assertEqual(lugar.lee(lugar.PESTILLO, {})["fallos"], 0)

    def test_the_recovery_code_opens_and_takes_the_pin_away(self):
        codigo = self.p.haz({"que": "pon", "pin": PIN})["codigo"]
        self.p.echa()
        dado = self.p.haz({"que": "entra", "pin": codigo.lower()})
        self.assertTrue(dado["quitado"])
        self.assertFalse(dado["puesto"] or pestillo.Pestillo().deja("estado"))

    def test_changing_or_removing_it_needs_the_one_now(self):
        codigo = self.p.haz({"que": "pon", "pin": PIN})["codigo"]
        self.falla("PESTILLO_NO", que="pon", pin="77410")
        self.falla("PESTILLO_NO", que="quita", antes="0000")
        self.falla("PESTILLO_NO", que="quita", antes=codigo)
        self.p.haz({"que": "minutos", "minutos": 30})
        self.p.haz({"que": "pon", "antes": PIN, "pin": "77410"})
        self.assertEqual(self.p.estado()["minutos"], 30)
        self.p.echa()
        for dato in ({"que": "quita", "antes": "77410"}, {"que": "minutos", "minutos": 0}, {"que": "pon", "antes": "77410", "pin": PIN}):
            self.falla("PESTILLO", **dato)          # con el echado solo se puede entrar
        self.p.haz({"que": "entra", "pin": "77410"})
        self.assertFalse(self.p.haz({"que": "quita", "antes": "77410"})["puesto"])

    def test_it_locks_when_nobody_touches_the_pc_and_not_while_working_elsewhere(self):
        self.p.haz({"que": "pon", "pin": PIN})
        reloj = [time.monotonic()]
        with mock.patch.object(pestillo.time, "monotonic", lambda: reloj[0]):
            def pasan(minutos, nadie, ruta="pulso"):         # la ventana late todo el rato
                with mock.patch.object(pestillo, "sin_tocar", lambda: nadie):
                    for _ in range(minutos):
                        reloj[0] += 60
                        self.p.echado("pulso")
                    return self.p.echado(ruta)
            self.assertFalse(pasan(60, 3.0), "trabaja en AutoCAD: no se bloquea")
            self.assertFalse(pasan(14, 14 * 60.0))
            self.assertTrue(pasan(1, 15 * 60.0))
            self.p.haz({"que": "entra", "pin": PIN})
            for _ in range(3):
                self.assertFalse(pasan(10, 99 * 60.0, "turno"), "le esta hablando sin tocar nada")
            self.p.haz({"que": "minutos", "minutos": 0})
            self.assertFalse(pasan(200, 99 * 60.0))
            self.p.haz({"que": "minutos", "minutos": 5})
            reloj[0] += 6 * 60                                # la ventana estuvo cerrada
            with mock.patch.object(pestillo, "sin_tocar", lambda: 0.0):
                self.assertTrue(self.p.echado("estado"))

    def test_on_the_server_each_device_has_its_own(self):
        self.p.haz({"que": "pon", "pin": PIN})
        self.p.echa()
        with mock.patch.object(lugar, "nube", lambda: True):
            self.assertFalse(self.p.deja("estado"))

    @unittest.skipUnless(sys.platform == "win32", "es de Windows")
    def test_windows_says_how_long_nobody_has_touched_it(self):
        self.assertGreaterEqual(SIN_TOCAR(), 0)


class EnLaPuertaTests(Caso):
    """Quien manda es el servidor: tapar la ventana no bastaria."""

    def setUp(self):
        super().setUp()
        recados.recupera()

    def test_locked_gives_nothing_and_says_only_how_many_wait(self):
        self.abre(respuesta([{"type": "text", "text": "Hola."}]))
        self.assertEqual(self.dice("pestillo", {"que": "pon", "pin": PIN})[0], 200)
        self.assertEqual(self.dice("estado")[0], 200)
        self.dice("pestillo", {"que": "echa"})
        recados.deja("aviso_1", "avisos", {"texto": "Llamar a la clínica"})
        for ruta in ("estado", "tablero", "sesion", "trabajos", "escena"):
            codigo, dado = self.dice(ruta)
            self.assertEqual((codigo, dado["codigo"]), (423, "PESTILLO"), ruta)
        codigo, dado = self.dice("turno", {"texto": "¿Qué tengo hoy?"})
        self.assertEqual((codigo, self.red.pedidos), (423, []))
        codigo, dado = self.dice("pulso")
        self.assertEqual((codigo, dado), (200, {"echado": True, "avisan": 1}))
        self.assertEqual(self.dice("pestillo", {"que": "entra", "pin": "00001"})[1]["codigo"], "PESTILLO_NO")
        self.assertEqual(self.dice("pestillo", {"que": "entra", "pin": PIN})[0], 200)
        self.assertEqual([x["texto"] for x in self.dice("pulso")[1]["avisos"]], ["Llamar a la clínica"], "al entrar llega entero")

    def test_the_window_still_counts_as_open(self):
        self.abre()
        self.dice("pestillo", {"que": "pon", "pin": PIN})
        self.liv.pestillo.echa()
        self.liv.pulso = 0.0
        self.dice("pulso")
        self.assertGreater(self.liv.pulso, 0, "si no, LIV se cerraria creyendo que no hay ventana")


class ClavesTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        parche = mock.patch.dict(os.environ)
        parche.start()
        self.addCleanup(parche.stop)
        os.environ.pop("LIV_SERVIDOR", None)

    def en_windows(self, dpapi=lambda datos, cifrar: bytes(b ^ 90 for b in datos)):
        if sys.platform == "win32" and dpapi.__name__ == "<lambda>":
            return                                          # alli, con el cifrado de verdad
        for nombre, valor in (("EN_WINDOWS", True), ("dpapi", dpapi)):
            parche = mock.patch.object(cofre, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)

    def test_a_key_is_never_written_as_it_is(self):
        self.en_windows()
        for ruta in (lugar.CLAVE, lugar.CLAVE_VOZ):
            cofre.pon_suelta(ruta, "sk-secreta-ñ")
            crudo = ruta.read_text(encoding="utf-8")
            self.assertNotIn("secreta", crudo)
            self.assertEqual(json.loads(crudo)["como"], "windows")
            self.assertEqual(cofre.lee_suelta(ruta), "sk-secreta-ñ")

    def test_the_one_from_before_is_closed_once_and_still_works(self):
        self.en_windows()
        lugar.CLAVE.write_text("sk-de-antes\n", encoding="utf-8")
        self.assertEqual(cofre.lee_suelta(lugar.CLAVE), "sk-de-antes")
        self.assertTrue(cofre.asegura(lugar.CLAVE))
        self.assertNotIn("antes", lugar.CLAVE.read_text(encoding="utf-8"))
        self.assertEqual(cofre.lee_suelta(lugar.CLAVE), "sk-de-antes")
        self.assertFalse(cofre.asegura(lugar.CLAVE))
        self.assertFalse(cofre.asegura(lugar.CLAVE_VOZ), "sin clave no hay nada que hacer")

    def test_if_windows_cannot_the_key_stays_as_it_was(self):
        def no_puede(datos, cifrar):
            raise OSError("no")

        def otra(datos, cifrar):
            return datos if cifrar else b"otra cosa"
        for roto in (no_puede, otra):
            with self.subTest(roto.__name__):
                self.en_windows(roto)
                lugar.CLAVE.write_text("sk-de-antes", encoding="utf-8")
                self.assertFalse(cofre.asegura(lugar.CLAVE))
                self.assertEqual(lugar.CLAVE.read_text(encoding="utf-8"), "sk-de-antes")


if __name__ == "__main__":
    unittest.main()
