"""«Oye LIV» (nucleo/oye.py): que solo escuche encendido, que conozca su nombre y que no se despierte con otra cosa.

Con onnxruntime puesto (en las pruebas automaticas lo esta) se usa el modelo de verdad, con frases dichas por voces que no
estuvieron en su entrenamiento (tests/oye_voces.npz).
"""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

from nucleo import lugar, oye, paquetes
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

HAY = bool(importlib.util.find_spec("onnxruntime")) and oye.MODELO.is_file()
if HAY:
    import numpy as np
VOCES = Path(__file__).with_name("oye_voces.npz")


class Tonto:
    """Una oreja que contesta lo que se le diga."""
    def __init__(self, *notas):
        self.notas, self.hasta, self.olvidos = list(notas), 0.0, 0

    def oye(self, _pcm):
        return self.notas.pop(0)

    def olvida(self):
        self.olvidos += 1


class LlaveTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        oye._OREJA[0] = None
        self.addCleanup(oye._OREJA.__setitem__, 0, None)

    def test_it_is_off_until_asked_and_then_hears_nothing(self):
        self.assertFalse(oye.estado()["puesto"])
        with self.assertRaises(Fallo) as mal:
            oye.escucha(b"\0" * 3200)
        self.assertEqual(mal.exception.code, "OYE_APAGADO")

    def test_the_first_time_it_installs_what_is_missing_and_only_then_turns_on(self):
        puestos = []
        with mock.patch.object(oye.Path, "is_file", return_value=True), mock.patch.object(oye, "Oreja", lambda: Tonto()), \
                mock.patch.object(paquetes, "cambia", lambda *a: puestos.append(a)):
            self.assertTrue(oye.desde_ventana({"puesto": True})["puesto"])
            oye.desde_ventana({"puesto": False})
            self.assertIsNone(oye._OREJA[0], "apagado no se queda en la memoria")
            oye.desde_ventana({"puesto": True})
        self.assertEqual(len(puestos), 1, "la segunda vez ya está")
        self.assertEqual(puestos[0][0], lugar.PROGRAMAS / "oye", "en su carpeta, sin tocar los paquetes de LIV")
        self.assertIn("--only-binary=:all:", puestos[0][1])

    def test_if_it_cannot_be_installed_it_stays_off(self):
        with mock.patch.object(oye.Path, "is_file", return_value=True), \
                mock.patch.object(paquetes, "cambia", side_effect=Fallo("Sin internet.", "PAQUETE_NO", 503)):
            with self.assertRaises(Fallo):
                oye.desde_ventana({"puesto": True})
        self.assertFalse(oye.puesto())

    def test_how_sure_it_must_be_is_the_persons_choice_and_one_call_is_one_call(self):
        lugar.ajusta(oye=True)
        oye._OREJA[0] = tonto = Tonto(0.6, 0.6, 0.6, 0.9)
        lugar.ajusta(oye_sensible="prudente")
        self.assertFalse(oye.escucha(b"", True)["llama"])
        oye.desde_ventana({"sensible": "normal"})
        self.assertTrue(oye.escucha(b"")["llama"])
        self.assertFalse(oye.escucha(b"")["llama"], "el final de la misma llamada no es otra")
        tonto.hasta = 0.0
        self.assertTrue(oye.escucha(b"")["llama"])
        with self.assertRaises(Fallo):
            oye.desde_ventana({"sensible": "todo"})

    def test_too_much_at_once_is_refused(self):
        lugar.ajusta(oye=True)
        with self.assertRaises(Fallo) as mal:
            oye.escucha(b"\0" * (oye.CABE + 2))
        self.assertEqual(mal.exception.code, "OYE_LARGO")


@unittest.skipUnless(HAY, "sin onnxruntime o sin el modelo")
class ModeloTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.oreja = oye.Oreja()
        z = np.load(VOCES)
        cls.frases = list(zip(z["dice"], np.split(z["a"], np.cumsum(z["n"])[:-1])))

    def nota(self, audio, trozo=1600):
        """Como llega de la ventana: a trozos, viniendo de un silencio."""
        self.oreja.olvida()
        datos = np.concatenate([np.zeros(4800, "<i2"), audio.astype("<i2"), np.zeros(8000, "<i2")]).tobytes()
        return max(self.oreja.oye(datos[i:i + trozo * 2]) for i in range(0, len(datos), trozo * 2))

    def test_it_knows_its_name_in_voices_it_never_heard(self):
        suyas = [(d, self.nota(a)) for d, a in self.frases if d.startswith("1")]
        self.assertGreaterEqual(len(suyas), 8)
        self.assertGreaterEqual(sum(v >= oye.SENSIBLE["normal"] for _, v in suyas) / len(suyas), 0.85, suyas)

    def test_it_does_not_wake_up_with_something_else(self):
        otras = [(d, self.nota(a)) for d, a in self.frases if d.startswith("0")]
        self.assertGreaterEqual(len(otras), 8)
        self.assertLessEqual(sum(v >= oye.SENSIBLE["normal"] for _, v in otras) / len(otras), 0.15, otras)
        self.assertLess(self.nota(np.zeros(32000, np.int16)), 0.1)
        self.assertLess(self.nota((np.random.default_rng(1).normal(0, 3000, 48000)).astype(np.int16)), 0.3)

    def test_how_the_audio_is_cut_does_not_matter(self):
        audio = next(a for d, a in self.frases if d.startswith("1"))
        self.assertAlmostEqual(self.nota(audio, 1600), self.nota(audio, 4410), places=3)


if __name__ == "__main__":
    unittest.main()
