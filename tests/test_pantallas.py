"""Colocar ventanas sin pedir permiso (nucleo/pantallas.py)."""
import sys
import unittest

from nucleo import encargos, herramientas, pantallas
from nucleo.errores import Fallo

DOS = [{"asa": 1, "util": (0, 0, 1920, 1040), "principal": True}, {"asa": 2, "util": (1920, 0, 3200, 984), "principal": False}]


def ventana(programa, titulo, asa=1):
    return {"programa": programa, "titulo": titulo, "clase": "", "admin": False, "asa": asa}


class ColocarTests(unittest.TestCase):
    def falla(self, code, hace, *a):
        with self.assertRaises(Fallo) as c:
            hace(*a)
        self.assertEqual(c.exception.code, code)
        return str(c.exception)

    def test_the_window_is_found_by_program_or_by_title(self):
        hay = [ventana("msedge.exe", "SketchUp: manual - Edge", 5), ventana("sketchup.exe", "Caldera.skp - SketchUp Pro 2025", 6), ventana("excel.exe", "Presupuesto.xlsx - Excel", 7),
               ventana("acad.exe", "Planta 2.dwg", 8)]
        for dicho, asa in (("SketchUp", 6), ("excel", 7), ("el presupuesto".split()[1], 7), ("planta 2", 8), ("AutoCAD", 8), ("navegador", 5)):
            self.assertEqual(pantallas.elige(hay, dicho)["asa"], asa, dicho)
        self.assertIn("Planta 2.dwg", self.falla("VENTANA_NO", pantallas.elige, hay, "Photoshop"))
        self.falla("VENTANA_CUAL", pantallas.elige, hay, " ")

    def test_which_screen(self):
        for pide, donde, va in (("otra", 0, 1), ("otra", 1, 0), ("principal", 1, 0), ("la principal", 0, 0), ("2", 0, 1), ("derecha", 0, 1), ("izquierda", 1, 0), ("", 1, 1), ("segunda", 0, 1)):
            self.assertEqual(pantallas.destino(DOS, donde, pide), va, pide)
        self.falla("PANTALLA_NO", pantallas.destino, DOS, 1, "derecha")
        self.falla("PANTALLA_NO", pantallas.destino, DOS, 0, "3")
        self.falla("PANTALLA_UNA", pantallas.destino, DOS[:1], 0, "otra")

    def test_it_always_ends_up_inside_the_screen(self):
        de, a = DOS[0]["util"], DOS[1]["util"]
        self.assertEqual(pantallas.sitio(de, a, (0, 0, 1920, 1040), "igual"), a)
        for r in ((1500, 800, 2400, 1500), (-300, -50, 400, 300), (100, 100, 150, 120)):
            x0, y0, x1, y1 = pantallas.sitio(de, a, r, "igual")
            self.assertTrue(a[0] <= x0 < x1 <= a[2] and a[1] <= y0 < y1 <= a[3], (r, x0, y0, x1, y1))
        self.assertEqual(pantallas.sitio(de, a, (0, 0, 10, 10), "izquierda"), (1920, 0, 2560, 984))
        self.assertEqual(pantallas.sitio(de, a, (0, 0, 10, 10), "derecha"), (2560, 0, 3200, 984))

    def test_it_asks_for_no_permission_and_only_when_someone_is_there(self):
        mano = herramientas.por_nombre()["colocar_ventana"]
        self.assertFalse(mano.permiso)
        self.assertNotIn("colocar_ventana", encargos.PUEDE)


@unittest.skipUnless(sys.platform == "win32", "las ventanas de verdad son de Windows")
class DeVerdadTests(unittest.TestCase):
    def test_a_real_window_is_placed(self):
        import ctypes
        import os
        import subprocess
        import tempfile
        import time
        from pathlib import Path
        from nucleo import mesa, pc
        from tests.test_usar_pc import VENTANA
        with tempfile.TemporaryDirectory() as sitio:
            proceso = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", VENTANA], env={**os.environ, "LIV_SALE": str(Path(sitio) / "x.txt")}, creationflags=pc.SIN_VENTANA)
            m = mesa.Mesa()
            try:
                for _ in range(100):
                    suya = [q for q in m.ventanas() if q["titulo"] == "LIV prueba de manos"]
                    if suya:
                        break
                    time.sleep(0.2)
                self.assertTrue(suya, "no ha encontrado la ventana")
                util = next(p for p in m.pantallas() if p["principal"])["util"]
                self.assertIn("mitad izquierda", pantallas.coloca("LIV prueba de manos", "principal", "izquierda"))
                r = mesa.w.RECT()
                mesa._u.GetWindowRect(suya[0]["asa"], ctypes.byref(r))
                self.assertEqual((r.left, r.top), util[:2])
                self.assertIn("pantalla completa", pantallas.coloca("prueba de manos", "", "completa"))
                self.assertTrue(mesa._u.IsZoomed(suya[0]["asa"]))
                self.assertIn("minimizada", pantallas.coloca("prueba de manos", "", "minimizada"))
                self.assertTrue(mesa._u.IsIconic(suya[0]["asa"]))
            finally:
                m.cierra()
                proceso.kill()
