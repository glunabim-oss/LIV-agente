"""El instalador de Windows: que lo que da por sabido de LIV siga siendo verdad.

Hacerlo, instalarlo y abrirlo se prueba en un Windows de verdad (instalador/prueba.ps1, en cada subida). Aqui, lo que se rompe en
silencio si alguien cambia un nombre en un lado y no en el otro.
"""
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import VERSION, actualiza, unica, ventana
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

with mock.patch.dict(os.environ):                 # al cargarse se declara servidor: aqui no lo es
    import liv_nube

RAIZ = Path(__file__).resolve().parent.parent


@unittest.skipUnless((RAIZ / "instalador").is_dir(), "no viaja en el ZIP")
class AcuerdosTests(unittest.TestCase):
    def setUp(self):
        self.iss = (RAIZ / "instalador/liv.iss").read_bytes().decode("utf-8-sig")
        self.cs = (RAIZ / "instalador/LIV.cs").read_text(encoding="utf-8")

    def test_the_icon_and_the_window_have_the_same_name(self):
        nombres = set(re.findall(r'AppUserModelID: "([^"]+)"', self.iss)) | set(re.findall(r'UserModelID\("([^"]+)"\)', self.cs))
        self.assertEqual(nombres, {ventana.NOMBRE})

    def test_it_looks_for_an_open_liv_where_liv_says_it(self):
        for archivo in (unica._archivo(), unica._cierra()):
            self.assertIn("\\agente\\" + archivo.name, self.iss)
        for archivo in ("lista", "vuelve", "recien", "anterior"):
            self.assertIn(f"actualiza\\{archivo}.json", self.iss, "una actualizacion a medias pisaria lo recien instalado")

    def test_the_launcher_understands_what_liv_and_its_starter_say(self):
        dicen = "".join((RAIZ / f).read_text(encoding="utf-8") for f in ("liv.py", "nucleo/prepara.py", "nucleo/ventana.py", "instalar/cambia.py", "instalar/python.cmd", "INICIAR_LIV.cmd"))
        frases = re.findall(r'new\[\] \{ "([^"]+)",', self.cs) + re.findall(r'linea\.Contains\("([^"]+)"\)', self.cs)
        self.assertGreaterEqual(len(frases), 7)
        for f in frases:
            self.assertIn(f, dicen)

    def test_it_never_asks_for_admin_nor_lets_choose_the_folder_it_later_deletes(self):
        for linea in ("PrivilegesRequired=lowest", "DisableDirPage=yes", "UsePreviousAppDir=no", r"DefaultDirName={localappdata}\Programs\LIV"):
            self.assertIn(linea, self.iss)
        borra = self.iss[self.iss.index("[UninstallDelete]"):self.iss.index("[Code]")]
        self.assertEqual(re.findall(r'Name: "([^"]+)"', borra), ["{app}"], "los datos no se tocan")

    def test_the_version_is_one_the_updater_can_compare(self):
        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+$")
        self.assertGreater(actualiza._numero(VERSION), (0, 101, 1), "quien viene del ZIP tiene que verla como nueva")


class CierraTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(unica.suelta)

    def test_the_installer_can_ask_liv_to_close(self):
        self.assertTrue(unica.coge())
        self.assertFalse(unica.piden_cerrar())
        unica._cierra().write_bytes(b"")
        self.assertTrue(unica.piden_cerrar())
        unica.suelta()
        self.assertTrue(unica.coge())
        self.assertFalse(unica.piden_cerrar(), "lo que se pidio a la de antes no cierra a la nueva")
        self.assertEqual(unica._numero().read_text(), str(os.getpid()))

    @unittest.skipUnless(os.name == "nt", "es de Windows")
    def test_a_hung_one_is_closed_and_the_place_is_free(self):
        guion = "import sys, time; from pathlib import Path; from nucleo import lugar, unica; lugar.AGENTE = Path(sys.argv[1]); print(unica.coge(), flush=True); time.sleep(90)"
        otra = subprocess.Popen([sys.executable, "-E", "-s", "-B", "-c", guion, str(unica.lugar.AGENTE)],
                                cwd=RAIZ, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        self.addCleanup(otra.stdout.close)
        self.addCleanup(otra.wait)
        self.addCleanup(otra.kill)
        self.assertEqual(otra.stdout.readline().strip(), b"True")
        self.assertFalse(unica.coge())
        self.assertTrue(unica.cierra_colgada())
        self.assertIsNotNone(otra.wait(timeout=20))

    def test_a_number_that_is_no_longer_liv_is_left_alone(self):
        unica._numero().parent.mkdir(parents=True, exist_ok=True)
        for dicho in ("", "nada", "4"):                       # el 4 es el propio Windows
            unica._numero().write_text(dicho)
            self.assertFalse(unica.cierra_colgada(), dicho)

    def test_without_the_installer_the_taskbar_is_left_as_it_was(self):
        with mock.patch.object(ventana, "ICONO", Path("no-esta/LIV.exe")):
            self.assertTrue(ventana.marca())


class ServidorAlDiaTests(unittest.TestCase):
    """El servidor se pone al dia en minutos, pero no le quita la ventana a quien la esta usando."""

    def mira(self, *, pulso=0.0, tocada=0.0, ocupada=False, hay=True, hace=None, mal=None, intentado=False):
        liv = mock.Mock(pulso=pulso, tocada=tocada, ocupada=lambda: ocupada)
        vez = [0.0 if hace is None else time.monotonic() - hace, intentado]
        with mock.patch.multiple(actualiza, se_puede=lambda: True, mira=mock.DEFAULT, hay=lambda: {"version": "9.0.0"} if hay else None,
                                 preparada=lambda: False, libre=lambda: True, prepara=mock.Mock(side_effect=mal)) as m, \
                mock.patch.object(liv_nube.cierre, "_VA", {"dentro": 0, "cerrando": False}):
            try:
                return liv_nube._al_dia(liv, vez), m["mira"].call_count, vez[0]
            except Fallo:
                return "fallo", m["mira"].call_count, vez[0]

    def test_when(self):
        ahora = time.monotonic()
        self.assertEqual(self.mira()[:2], (True, 1))
        self.assertEqual(self.mira(hay=False)[:2], (False, 1))
        self.assertEqual(self.mira(pulso=ahora - 2)[:2], (True, 1), "abierta y quieta: con la tablet encendida no se actualizaba nunca")
        self.assertEqual(self.mira(pulso=ahora - 2, tocada=ahora - 2)[:2], (False, 1), "alguien la usa, o tiene un texto a medias: se mira, para ofrecerle «Actualizar», y no se pone sola")
        self.assertEqual(self.mira(pulso=ahora - 2, tocada=ahora - liv_nube.NADIE - 1)[:2], (True, 1))
        self.assertEqual(self.mira(ocupada=True)[:2], (False, 1))
        self.assertEqual(self.mira(hace=10)[:2], (True, 0), "ya se sabia que la hay, y se acaba de dejar de usar")
        self.assertEqual(self.mira(hace=10, hay=False)[:2], (False, 0))
        self.assertEqual(self.mira(hace=10, intentado=True)[:2], (False, 0), "no se pudo poner: hasta volver a mirar, no se insiste")
        dicho, _, vez = self.mira(mal=Fallo("no baja", "ACTUALIZA_BAJA", 502))
        self.assertEqual(dicho, "fallo")
        self.assertGreater(vez, 0, "si falla, no insiste a cada latido")


if __name__ == "__main__":
    unittest.main()
