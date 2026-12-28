"""Los programas abiertos y sus ventanas: que se suman bien, que se llaman por su nombre y que solo se puede traer
delante una ventana que este PC tiene abierta. En Windows, ademas, que las llamadas de verdad contestan."""
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from nucleo import estante, mesa, procesos, tablero
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

GB = 1024 ** 3


def P(pid, exe, pesa=0, nacio=1, tarda=0):
    return {"pid": pid, "exe": exe, "ruta": "", "nacio": nacio, "tarda": tarda, "pesa": pesa}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        for donde, que, por in ((estante, "calienta", lambda: None), (estante, "para_buscar", lambda: [])):
            p = mock.patch.object(donde, que, por)
            p.start()
            self.addCleanup(p.stop)
        procesos._ANTES.clear()
        procesos._RELOJ["cuando"] = 0.0
        self.addCleanup(procesos._ANTES.clear)


class SumaTests(Caso):
    def test_the_processes_of_one_program_are_one_line_and_apps_go_apart(self):
        d = procesos.reune([P(1, "Revit.exe", 5 * GB), P(2, "opera.exe", GB), P(3, "opera.exe", GB), P(4, "raro.exe", GB // 2)], {2: 3.0, 3: 1.5},
                           [{"exe": "opera.exe", "nombre": "Opera", "ventanas": [{"asa": "9", "titulo": "Correo"}]}], True)
        self.assertEqual([(u["nombre"], u["mem"], u["cuantos"], u["gpu"]) for u in d["apps"]], [("Opera", 2048.0, 2, 4.5)])
        self.assertEqual([u["nombre"] for u in d["fondo"]], ["Revit", "Raro"], "del que mas memoria usa al que menos")

    def test_without_graphics_numbers_none_are_made_up(self):
        d = procesos.reune([P(1, "a.exe", GB)], None, [], True)
        self.assertEqual((d["con_gpu"], d["fondo"][0]["gpu"]), (False, None))

    def test_the_busiest_engine_counts_as_windows_does(self):
        self.assertEqual(procesos.suma_graficas([
            ("pid_100_luid_0x0_0x1_phys_0_eng_0_engtype_3D", 12.0), ("pid_100_luid_0x0_0x1_phys_0_eng_3_engtype_Copy", 30.0),
            ("pid_7_luid_0x0_0x1_phys_0_eng_0_engtype_3D", 0.0), ("no se entiende", 50.0)]), {100: 30.0})

    def test_the_processor_is_measured_between_two_looks_and_a_reused_number_does_not_count(self):
        hora = {"t": 1000.0}
        lista = [P(1, "a.exe", nacio=5, tarda=0), P(2, "b.exe", nacio=5, tarda=90_000_000)]
        with mock.patch.object(procesos, "WINDOWS", True), mock.patch.object(procesos, "_crudos", lambda: [dict(p) for p in lista]), \
                mock.patch.object(procesos, "_graficas", lambda: None), mock.patch.object(tablero, "abiertas", lambda: []), \
                mock.patch.object(procesos.time, "perf_counter", lambda: hora["t"]), mock.patch.object(os, "cpu_count", lambda: 4):
            self.assertTrue(procesos.lista()["midiendo"], "la primera vez no hay con qué comparar")
            hora["t"] += 2
            lista[0]["tarda"], lista[1]["nacio"], lista[1]["tarda"] = 40_000_000, 77, 95_000_000       # 4 s de 8 posibles; y otro con su numero
            d = procesos.lista()
            self.assertEqual({u["exe"]: u["cpu"] for u in d["fondo"]}, {"a.exe": 50.0, "b.exe": 0.0})
            hora["t"] += 500
            self.assertTrue(procesos.lista()["midiendo"], "de hace mucho saldría una media, no lo de ahora")

    def test_elsewhere_it_says_so(self):
        with mock.patch.object(procesos, "WINDOWS", False):
            self.assertIn("Windows", procesos.desde_ventana({})["nada"])


class VentanasTests(Caso):
    def test_windows_are_grouped_by_program_the_front_one_first(self):
        de = {1: "revit.exe", 2: "explorer.exe", 3: "explorer.exe", 4: "applicationframehost.exe", 5: ""}
        with mock.patch.object(procesos, "de_pid", lambda pid: (de[pid], "")):
            d = procesos.agrupa([{"asa": n * 10, "pid": n, "titulo": f"T{n}"} for n in de])
        self.assertEqual([(p["nombre"], [v["titulo"] for v in p["ventanas"]]) for p in d],
                         [("Revit", ["T1"]), ("Explorador de archivos", ["T2", "T3"]), ("T4", ["T4"]), ("T5", ["T5"])])

    def test_only_a_window_open_right_now_is_brought_to_the_front(self):
        traidas = []
        falsa = mock.Mock(return_value=mock.Mock(trae=lambda asa: traidas.append(asa) or True))
        with mock.patch.object(tablero, "abiertas", lambda: [{"asa": 77, "pid": 1, "titulo": "Plano.dwg - AutoCAD"}]), mock.patch.object(mesa, "Mesa", falsa):
            self.assertIn("Plano.dwg", procesos.desde_ventana({"ve": "77"})["dice"])
            for mala in ("78", "", 0, "77; calc", [77]):
                with self.assertRaises(Fallo) as caso:
                    procesos.desde_ventana({"ve": mala})
                self.assertEqual(caso.exception.code, "VENTANA_NO")
        self.assertEqual(traidas, [77])

    def test_with_the_windows_hidden_nobody_reads_them(self):
        tablero.ver_ventanas(False)
        with mock.patch.object(tablero, "WINDOWS", True), mock.patch.object(tablero, "_titulos", side_effect=AssertionError):
            self.assertEqual(tablero.abiertas(), [])

    def test_the_file_a_program_has_open_is_guessed_from_its_title_and_only_if_it_is_known(self):
        for exe, titulo, espera in (("revit.exe", "Autodesk Revit 2026.1 - [Hospital - Planta: Nivel 1]", "Hospital.rvt"),
                                    ("acad.exe", "Autodesk AutoCAD 2025 - [Plano 2.dwg]", "Plano 2.dwg"),
                                    ("winword.exe", "Memoria - Word", "Memoria.docx"), ("sketchup.exe", "*Caldera.skp - SketchUp Pro", "Caldera.skp")):
            self.assertIn(espera, procesos.archivo_de(exe, titulo), titulo)
        uno = {"exe": "revit.exe", "ventanas": [{"titulo": "Autodesk Revit 2026.1 - [Hospital - Planta: Nivel 1]"}]}
        self.assertIsNone(procesos._su_archivo(uno))
        with mock.patch.object(estante, "para_buscar", lambda: [{"ruta": "/x/hospital.rvt", "nombre": "hospital.rvt", "donde": "Hospital"}]):
            hallado = procesos._su_archivo(uno)
        self.assertEqual((hallado["nombre"], hallado["donde"]), ("hospital.rvt", "Hospital"))
        self.assertNotIn("/x/", str(hallado), "la ruta no sale")

    def test_the_open_file_of_a_program_is_read_from_its_window_and_not_guessed(self):
        casos = {"Autodesk AutoCAD 2026 - [Planta 2 - Clima.dwg]": "Planta 2 - Clima.dwg", "Autodesk AutoCAD 2026": "",
                 "Autodesk Revit 2026.2 - [Torre Norte - Plano de planta: Nivel 1]": "Torre Norte",
                 "Autodesk Revit 2026.2 - [ID-014 - Torre - Plano de planta: Nivel 1 - Clima]": "ID-014 - Torre",
                 "Autodesk AutoCAD 2026 - C:\\obra\\Cubierta.dwg": "Cubierta.dwg", "casa [C:\\obra\\casa.blend] - Blender 5.0": "casa.blend",
                 "* Caldera.skp - SketchUp Pro 2026": "Caldera.skp", "(Unsaved) - Blender 5.0": ""}
        for titulo, archivo in casos.items():
            with mock.patch.object(tablero, "abiertas", lambda t=titulo: [{"asa": 1, "pid": 5, "titulo": t}]), \
                    mock.patch.object(procesos, "de_pid", lambda pid: ("x.exe", "")):
                self.assertEqual(procesos.nombre_abierto("x.exe"), archivo, titulo)
                self.assertEqual(procesos.nombre_abierto("otro.exe"), "")



@unittest.skipUnless(sys.platform == "win32", "las llamadas a Windows solo existen en Windows")
class EnWindowsTests(Caso):
    def test_windows_tells_this_very_process_its_memory_and_its_time(self):
        yo = next(p for p in procesos._crudos() if p["pid"] == os.getpid())
        self.assertRegex(yo["exe"].lower(), "python")
        self.assertTrue(5 * procesos.MB < yo["pesa"] < 8 * GB, yo)
        self.assertGreater(yo["nacio"], 0)
        self.assertGreater(yo["tarda"], 0)
        self.assertEqual(procesos.de_pid(os.getpid())[0], os.path.basename(sys.executable).lower())
        self.assertGreater(len(procesos._crudos()), 10)

    def test_a_busy_process_is_seen_busy(self):
        ocupa = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        try:
            procesos.lista()
            time.sleep(1.5)
            d = procesos.lista()
        finally:
            ocupa.kill()
            ocupa.wait()
        self.assertFalse(d["midiendo"])
        suyo = next(u for u in d["apps"] + d["fondo"] if u["exe"] == os.path.basename(sys.executable).lower())
        self.assertGreater(suyo["cpu"], 100 / (os.cpu_count() or 1) * .3)

    def test_a_program_says_its_own_name(self):
        ruta = os.path.join(os.environ["SystemRoot"], "System32", "notepad.exe")
        self.assertTrue(procesos._descripcion(ruta))
        self.assertEqual(procesos._descripcion(ruta + ".no"), "")

    def test_the_graphics_counters_answer_or_say_they_cannot(self):
        procesos._graficas()
        time.sleep(.3)
        visto = procesos._graficas()
        self.assertTrue(visto is None or all(0 <= v <= 100 for v in visto.values()), visto)


if __name__ == "__main__":
    unittest.main()
