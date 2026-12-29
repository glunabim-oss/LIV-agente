"""El botón «Ponerlo en SketchUp» llega hasta el final aunque SketchUp esté cerrado o en su bienvenida.

Se abre de verdad el complemento sobre el SketchUp de mentira de test_sketchup; lo único fingido es Windows.
"""
import os
import re
import shutil
import subprocess
import time
import unittest
from importlib.util import find_spec
from unittest import mock

from nucleo import abre_sketchup as abre
from nucleo import enlaces, llaves, maquetas, programas
from nucleo import sketchup_mcp as su
from tests.test_sketchup import DOBLE, ConSketchup

A_LA_VISTA = abre._a_la_vista            # la de verdad: en las pruebas se pone otra
CAJA = [{"nombre": "cuerpo", "forma": "caja", "medidas": [450, 350, 800]}]


class Abrir(ConSketchup):
    def setUp(self):
        super().setUp()
        self.instalado = self.casa / "Program Files" / "SketchUp" / "SketchUp 2024"
        plantillas = self.instalado / "Resources" / "en-US" / "Templates"
        plantillas.mkdir(parents=True)
        (self.instalado / "SketchUp.exe").write_bytes(b"")
        for n in ("Temp01a - Simple.skp", "Temp01b - Simple.skp", "Temp02b - Arch.skp"):
            (plantillas / n).write_text(n)
            os.chmod(plantillas / n, 0o444)
        for parche in (mock.patch.dict(os.environ, {"ProgramFiles": str(self.casa / "Program Files"), "ProgramW6432": ""}),
                       mock.patch.object(abre, "_a_la_vista", return_value=[]), mock.patch.object(abre, "ESPERA", 15), mock.patch.object(abre, "CARGANDO", 0.3)):
            parche.start()
            self.addCleanup(parche.stop)
        programas._pon_complemento_su(programas._de_sketchup())
        self.abiertos = []

    def lanza(self, programa, archivo):
        """Lo que hace Windows: SketchUp arranca con ese archivo, y entonces carga el complemento."""
        self.abiertos.append((programa, archivo))
        with open(self.casa / "lanzado.txt", "wb") as salida:
            suyo = subprocess.Popen([shutil.which("ruby"), "-E", "UTF-8", str(DOBLE), str(self.plugins), "25", ""], stdout=salida,
                                    stderr=subprocess.STDOUT, env={**os.environ, "LIV_DOBLE_ABRE": str(archivo)})
        self.addCleanup(suyo.wait)
        self.addCleanup(suyo.kill)


class PreparaTests(Abrir):
    def test_closed_or_at_the_welcome_screen_it_opens_a_blank_model_by_itself(self):
        with mock.patch.object(abre, "_a_la_vista", return_value=[(9, "Le damos la bienvenida a SketchUp")]), mock.patch.object(abre, "_lanza", self.lanza):
            listo = abre.prepara("Baxi Duo-tec E 24 GA: mural")
        (programa, archivo), = self.abiertos
        self.assertEqual((listo["modelo"], listo["nuevo"], programa.name), ("Baxi Duo-tec E 24 GA mural", True, "SketchUp.exe"))
        self.assertEqual(archivo.parent, self.casa / "Documentos" / "LIV" / "SketchUp")
        self.assertEqual(archivo.read_text(), "Temp01b - Simple.skp", "la sencilla, y en métrico")
        self.assertTrue(os.access(archivo, os.W_OK), "la de fábrica es de solo lectura; la copia hay que poder guardarla")

    def test_a_model_that_is_already_open_is_the_one_used(self):
        suyo = self.abre("mesa")
        with mock.patch.object(abre, "_lanza") as lanza:
            self.assertEqual(abre.prepara("Caldera"), {"proceso": suyo.pid, "modelo": "Casa", "nuevo": False})
        lanza.assert_not_called()

    def test_with_two_open_it_is_the_one_in_front(self):
        uno, otro = self.abre("mesa"), self.abre("mesa")
        for delante in (uno, otro):
            with mock.patch.object(abre, "_a_la_vista", return_value=[(delante.pid, "Casa - SketchUp Pro 2024")]):
                self.assertEqual(abre.prepara("Caldera")["proceso"], delante.pid)

    def test_a_model_of_theirs_that_does_not_answer_is_left_alone_and_explained(self):
        for titulo in ("Sin título - SketchUp Pro 2024", "casa.skp - SketchUp 2025", "* Untitled - SketchUp"):
            with self.subTest(titulo), mock.patch.object(abre, "_a_la_vista", return_value=[(9, titulo)]), mock.patch.object(abre, "_lanza") as lanza:
                self.assertIn("modelo abierto", self.falla("PROGRAMA_CERRADO", abre.prepara, "Caldera"))
                lanza.assert_not_called()

    def test_replacing_needs_their_own_model_and_never_a_blank_one(self):
        with mock.patch.object(abre, "_lanza") as lanza:
            self.assertIn("modelo tuyo", self.falla("PROGRAMA_CERRADO", abre.prepara, "Caldera", True))
        lanza.assert_not_called()

    def test_if_it_opens_but_the_add_on_does_not_load_it_says_where_to_turn_it_on(self):
        with mock.patch.object(abre, "ESPERA", 0.2), mock.patch.object(abre, "_lanza"):
            self.assertIn("aún no está listo", self.falla("PROGRAMA_CERRADO", abre.prepara, "Caldera"))
            with mock.patch.object(abre, "con_modelo_mudo", side_effect=[False, True]):
                self.assertIn("administrador de extensiones", self.falla("PROGRAMA_CERRADO", abre.prepara, "Caldera"))
        self.assertEqual(len(list((self.casa / "Documentos" / "LIV" / "SketchUp").glob("Caldera*.skp"))), 2, "nunca encima de otra")

    def test_without_the_desktop_program_it_asks_to_open_it(self):
        shutil.rmtree(self.casa / "Program Files", ignore_errors=False, onerror=lambda f, r, _e: (os.chmod(r, 0o777), f(r)))
        self.assertIn("vuelve a pulsar", self.falla("PROGRAMA_CERRADO", abre.prepara, "Caldera"))

    def test_the_newer_layout_of_folders_and_the_newest_version_are_found(self):
        (self.casa / "Roaming" / "SketchUp" / "SketchUp 2026" / "SketchUp").mkdir(parents=True)
        nuevo = self.casa / "Program Files" / "SketchUp" / "SketchUp 2026" / "SketchUp"
        nuevo.mkdir(parents=True)
        (nuevo / "SketchUp.exe").write_bytes(b"")
        programas._pon_complemento_su(programas._de_sketchup())
        self.assertEqual(abre._programa(), nuevo / "SketchUp.exe")

    @unittest.skipUnless(os.name == "nt", "solo en Windows")
    def test_on_windows_the_windows_can_be_listed(self):
        self.assertEqual(abre._procesos(), set())
        with mock.patch.object(abre, "_procesos", return_value={os.getpid()}):
            self.assertIsInstance(A_LA_VISTA(), list)


@unittest.skipUnless(find_spec("mcp"), "falta el paquete mcp")
class ElBotonTests(Abrir):
    def test_one_click_with_sketchup_closed_ends_with_the_equipment_in_place(self):
        self.addCleanup(enlaces.ACTIVOS.cierra, "sketchup")
        programas.desde_ventana({"programa": "sketchup", "hace": "instala"})
        limite = time.monotonic() + 40
        while llaves.lee("sketchup").get("puesta") is not True and time.monotonic() < limite:
            time.sleep(0.05)
        visto = programas.usa({"programa": "SketchUp", "herramienta": "boceto", "datos": {"nombre": "Caldera", "piezas": CAJA}})
        cual = re.search(r'"boceto": "(b\d+)"', " ".join(b["text"] for b in visto if b["type"] == "text")).group(1)
        m = maquetas.guarda("t_0123456789ab", cual)
        (programas._buzon_su() / f"boceto-{cual}.json").unlink()      # hace dias que se dibujo, y los papeles se limpian solos
        with mock.patch.object(abre, "_lanza", self.lanza):
            puesta_ = maquetas.pon(m["id"])
        self.assertEqual((puesta_["como"], puesta_["modelo"], puesta_["nuevo"], puesta_["abiertas"]), ("puesta", "Caldera", True, ""))
        puesta = next(o for o in su.mirar()["objetos"] if o["nombre"] == "Caldera" or "Caldera" in str(o))
        self.assertEqual((puesta["medidas_mm"], puesta["en_mm"]), ([450, 350, 800], [1500, 0, 0]), "al lado de la figura de la plantilla")


if __name__ == "__main__":
    unittest.main()
