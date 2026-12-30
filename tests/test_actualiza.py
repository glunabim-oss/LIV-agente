"""Actualizarse: solo a una version comprobada, entera, y con vuelta atras si no arranca."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import VERSION, actualiza, cierre, encargos, lugar
from nucleo.errores import Fallo

from tests.apoyo import casa_de_prueba

RAIZ = Path(__file__).resolve().parent.parent
A, B, C = "a" * 40, "b" * 40, "c" * 40


def paquete(version="9.9.9", sha=A, **mas) -> bytes:
    archivos = {"liv.py": "print(1)", "INICIAR_LIV.cmd": "rem nuevo", "instalar/cambia.py": "1", "ui/index.html": "nueva",
                "nucleo/__init__.py": f'"""LIV."""\nVERSION = "{version}"\n', "nucleo/nuevo.py": "X = 1", **mas}
    sale = io.BytesIO()
    with zipfile.ZipFile(sale, "w") as z:
        for n, d in archivos.items():
            z.writestr("LIV-agente-x/" + n, d)
        z.comment = sha.encode()
    return sale.getvalue()


class GitHub:
    """La red de mentira: que versiones hay y cuales han pasado sus pruebas."""
    def __init__(self, *versiones, zip_=None, entregada="", trae=None, movil=""):
        self.versiones, self.zip, self.pide, self.entregada, self.trae, self.movil = versiones, zip_, [], entregada, trae, movil

    def baja(self, direccion, tope, acepta="*/*", espera=10, plazo=60):
        self.pide.append(direccion)
        for sha, version, estado in self.versiones:
            if f"/{sha}/check-runs" in direccion:
                return json.dumps({"check_runs": [{"conclusion": e} for e in estado]}).encode(), "", direccion
            if f"/{sha}/nucleo/__init__.py" in direccion:
                return (f'VERSION = "{version}"\n' + (f'NUEVO = ("{version}", "{self.trae}")\nMOVIL = "{self.movil}"\n' if self.trae is not None else "")).encode(), "", direccion
            if direccion.endswith("/zip/" + sha):
                return self.zip if self.zip is not None else paquete(version, sha), "", direccion
        if "/commits?" in direccion:
            cuantas = int(direccion.rsplit("per_page=", 1)[1])
            return json.dumps([{"sha": s, "commit": {"message": f"Cosas nuevas ({v})\n\nmas"}} for s, v, _ in self.versiones[:cuantas]]).encode(), "", direccion
        if direccion.endswith("/releases/latest"):
            if not self.entregada:
                raise urllib.error.HTTPError(direccion, 404, "no", {}, io.BytesIO())
            return json.dumps({"tag_name": "v1", "target_commitish": self.entregada}).encode(), "", direccion
        raise OSError(direccion)


BIEN = ["success"] * 3


class ActualizaTests(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.programa = self.raiz / "programa (1)"
        for n, d in (("liv.py", "vieja"), ("ui/index.html", "vieja"), ("instalar/x.cmd", "de antes"), ("mio.txt", "de la persona")):
            (self.programa / n).parent.mkdir(parents=True, exist_ok=True)
            (self.programa / n).write_text(d, encoding="utf-8")
        shutil.copy(RAIZ / "instalar/cambia.py", self.programa / "instalar/cambia.py")
        for que in (mock.patch.dict(os.environ, {"LIV_INICIADOR": "1"}), mock.patch.object(actualiza, "PROGRAMA", self.programa)):
            que.start()
            self.addCleanup(que.stop)

    def red(self, *versiones, **mas):
        falsa = GitHub(*versiones, **mas)
        parche = mock.patch.object(actualiza.red, "baja", falsa.baja)
        parche.start()
        self.addCleanup(parche.stop)
        return falsa

    def cambia(self, que="pon"):
        """El que cambia los archivos, como lo llama el iniciador: otro proceso, sin nada de LIV."""
        casa = self.raiz / "casa"
        (casa / "agente").mkdir(parents=True, exist_ok=True)
        if not (casa / "agente/actualiza").exists() and actualiza.sitio().exists():
            shutil.move(actualiza.sitio(), casa / "agente/actualiza")
        r = subprocess.run([sys.executable, "-I", "-B", str(self.programa / "instalar/cambia.py"), que], capture_output=True, text=True,
                           env={**os.environ, "LIV_CASA": str(casa)}, timeout=60)
        if (casa / "agente/actualiza").exists():
            shutil.move(casa / "agente/actualiza", actualiza.sitio())
        return r

    def lee(self, nombre):
        ruta = self.programa / nombre
        return ruta.read_text(encoding="utf-8") if ruta.is_file() else None

    def test_only_a_version_that_passed_everything(self):
        self.red((A, "9.9.9", ["success", "success", None]), (B, "9.9.8", BIEN))
        actualiza.mira()
        self.assertEqual(actualiza.hay()["version"], "9.9.8")
        self.assertEqual(actualiza.estado()["nueva"]["titulo"], "Cosas nuevas")

    def test_a_streak_of_red_ones_does_not_hide_the_last_one_delivered(self):
        mal = ["success", "failure", "success"]
        rojas = (("d" * 40, "9.9.9", mal), ("e" * 40, "9.9.9", mal), ("f" * 40, "9.9.9", mal))
        self.red(*rojas, (C, "9.9.7", BIEN), entregada=C, trae="Lo que trae, dicho para la persona.")
        actualiza.mira()
        self.assertEqual((actualiza.hay()["version"], actualiza.hay()["sha"]), ("9.9.7", C))
        self.assertEqual(actualiza.estado()["nueva"]["titulo"], "Lo que trae, dicho para la persona.")
        # La entregada tambien tiene que haberlo pasado todo, y ser mas nueva que esta.
        for ultima in ((C, "9.9.7", mal), (C, VERSION, BIEN)):
            with self.subTest(ultima=ultima):
                self.red(*rojas, ultima, entregada=C)
                actualiza.mira()
                self.assertIsNone(actualiza.hay())
                self.assertEqual(actualiza._VA["mal"], "")
        # La que se puso y no arranco no se vuelve a ofrecer por este lado.
        lugar.guarda(actualiza.sitio() / "estado.json", {"rota": C})
        self.red(*rojas, (C, "9.9.7", BIEN), entregada=C)
        actualiza.mira()
        self.assertIsNone(actualiza.hay())

    def test_when_github_is_saturated_it_asks_again_and_with_anything_else_it_does_not(self):
        falsa = GitHub((A, "9.9.9", BIEN))
        for codigo, veces, bien in ((503, 2, True), (503, 3, False), (404, 1, False)):
            quedan, pedidas = [veces], []

            def baja(direccion, *a, **k):
                if "raw.githubusercontent.com" in direccion:
                    pedidas.append(1)
                    if quedan[0]:
                        quedan[0] -= 1
                        raise urllib.error.HTTPError(direccion, codigo, "no", {}, io.BytesIO())
                return falsa.baja(direccion, *a, **k)
            with self.subTest(codigo=codigo, veces=veces), mock.patch.object(actualiza, "PAUSAS", (0, 0)), mock.patch.object(actualiza.red, "baja", baja):
                actualiza.sitio().mkdir(parents=True, exist_ok=True)
                lugar.guarda(actualiza.sitio() / "estado.json", {})
                actualiza.mira()
                self.assertEqual((bool(actualiza.hay()), len(pedidas)), (bien, 1 if codigo == 404 else 3))
                self.assertEqual(bool(actualiza._VA["mal"]), not bien)

    def test_with_the_same_or_older_there_is_nothing(self):
        falsa = self.red((A, VERSION, BIEN), (B, "0.1.0", BIEN))
        actualiza.mira()
        self.assertIsNone(actualiza.hay())
        self.assertEqual(len(falsa.pide), 2, "con la primera basta")
        self.assertGreater(actualiza.estado()["mirado"], 0)

    def test_without_checks_it_is_not_offered(self):
        self.red((A, "9.9.9", []), (B, "9.9.8", ["success"]))
        actualiza.mira()
        self.assertIsNone(actualiza.hay())

    def test_without_internet_it_says_so_and_keeps_what_it_knew(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        with mock.patch.object(actualiza.red, "baja", side_effect=OSError("sin red")):
            actualiza.mira()
        self.assertIn("internet", actualiza.estado()["mal"])
        self.assertEqual(actualiza.hay()["version"], "9.9.9")

    def test_the_pc_is_not_told_about_the_tablet(self):
        self.red((A, "9.9.9", BIEN), trae="Esto se nota en todas partes.", movil="En la app suenan los avisos.")
        actualiza.mira()
        self.assertEqual(actualiza.hay()["titulo"], "Esto se nota en todas partes.")
        with mock.patch.object(lugar, "nube", return_value=True):
            self.assertEqual(actualiza._version_de(A), ("9.9.9", "En la app suenan los avisos. Esto se nota en todas partes."))
        self.red((B, "9.9.10", BIEN), trae="", movil="En la app suenan los avisos.")
        actualiza.mira()
        self.assertEqual(actualiza.hay()["titulo"], "", "nada que contar en el PC: ni eso, ni el titulo del cambio")

    def test_installs_and_can_go_back(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        actualiza.prepara()
        self.assertEqual(self.lee("liv.py"), "vieja", "con LIV abierta no se toca nada")
        self.assertEqual(self.cambia().returncode, 0)
        self.assertEqual((self.lee("liv.py"), self.lee("ui/index.html"), self.lee("nucleo/nuevo.py")), ("print(1)", "nueva", "X = 1"))
        self.assertEqual(self.lee("mio.txt"), "de la persona")
        self.assertEqual(actualiza.ha_arrancado(), f"Ya tengo la versión {actualiza.VERSION}. {actualiza.TRAE}", "y dice que trae")
        self.assertEqual(actualiza.ha_arrancado(), "")
        self.assertEqual(actualiza.anterior(), VERSION)
        actualiza.pide_volver()
        shutil.copy(RAIZ / "instalar/cambia.py", self.programa / "instalar/cambia.py")
        self.cambia()
        self.assertEqual((self.lee("liv.py"), self.lee("nucleo/nuevo.py"), self.lee("mio.txt")), ("vieja", None, "de la persona"))

    def test_the_same_folder_written_another_way_is_the_same_folder(self):
        # En Windows, «RUNNER~1» y el nombre largo; aqui, un enlace. Comparar el texto dejaba la actualizacion sin poner.
        otra = self.raiz / "otro nombre"
        try:
            otra.symlink_to(self.programa, target_is_directory=True)
        except OSError:
            self.skipTest("este Windows no deja crear enlaces")
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        with mock.patch.object(actualiza, "PROGRAMA", otra):
            actualiza.prepara()
            self.cambia()
            self.assertEqual(self.lee("liv.py"), "print(1)")
            self.assertEqual(actualiza.anterior(), actualiza.VERSION)

    def test_a_version_that_could_not_be_put_is_told_and_can_be_tried_again(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        actualiza.prepara()
        (actualiza.sitio() / "nueva/liv.py").write_text("a medias", encoding="utf-8")
        self.cambia()
        self.assertEqual(self.lee("liv.py"), "vieja")
        self.assertIn("No he podido poner la versión 9.9.9", actualiza.ha_arrancado())
        self.assertEqual(actualiza.ha_arrancado(), "", "se dice una vez")
        self.assertEqual(actualiza.hay()["version"], "9.9.9")

    def test_if_it_does_not_start_the_old_one_comes_back_and_it_is_not_offered_again(self):
        self.red((A, "9.9.9", BIEN), zip_=paquete(**{"instalar/cambia.py": (RAIZ / "instalar/cambia.py").read_text(encoding="utf-8")}))
        actualiza.mira()
        actualiza.prepara()
        self.cambia()
        self.assertEqual(self.lee("liv.py"), "print(1)")
        self.assertEqual(self.cambia("vuelve").returncode, 0)
        self.assertEqual((self.lee("liv.py"), self.lee("nucleo/nuevo.py")), ("vieja", None))
        self.assertIn("9.9.9 no ha llegado a arrancar", actualiza.ha_arrancado())
        self.assertIsNone(actualiza.hay())
        actualiza.mira()
        self.assertIsNone(actualiza.hay())
        self.assertEqual(self.cambia("vuelve").returncode, 1, "no hay a que volver: el iniciador no entra en bucle")

    def test_a_download_that_is_not_right_changes_nothing(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        malos = {"otra version": paquete("9.9.8"), "otro commit": paquete(sha=B), "a medias": paquete()[:-60], "no es un zip": b"<html>",
                 "se sale": paquete(**{"../../fuera.py": "1"}), "no compila": paquete(**{"nucleo/roto.py": "def ("}),
                 "un disco": paquete(**{"C:/x.py": "1"})}
        for que, crudo in malos.items():
            with self.subTest(que), mock.patch.object(actualiza.red, "baja", return_value=(crudo, "", "")), self.assertRaises(Fallo) as mal:
                actualiza.prepara()
            self.assertEqual(mal.exception.code, "ACTUALIZA_BAJA")
            self.assertFalse((actualiza.sitio() / "lista.json").exists())
        self.cambia()
        self.assertEqual(self.lee("liv.py"), "vieja")

    def test_files_changed_between_download_and_restart_are_not_used(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        actualiza.prepara()
        (actualiza.sitio() / "nueva/liv.py").write_text("otra cosa", encoding="utf-8")
        self.assertEqual(self.cambia().returncode, 0)
        self.assertEqual(self.lee("liv.py"), "vieja")
        self.assertFalse((actualiza.sitio() / "recien.json").exists())

    def test_with_something_going_on_it_waits(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        encargos.TODOS.append(mock.Mock(como="marcha"))
        self.addCleanup(encargos.TODOS.clear)
        self.assertFalse(actualiza.preparada())
        actualiza.prepara()                        # bajarla y revisarla no molesta a nadie
        self.assertTrue(actualiza.preparada())
        self.assertFalse(cierre.cierra(actualiza.libre), "pero no se reinicia")
        encargos.TODOS.clear()
        self.assertTrue(cierre.cierra(actualiza.libre))

    def test_the_folder_of_who_writes_it_is_never_touched(self):
        self.red((A, "9.9.9", BIEN))
        actualiza.mira()
        (self.programa / ".git").mkdir()
        self.assertFalse(actualiza.se_puede())
        with self.assertRaises(Fallo):
            actualiza.prepara()
        (self.programa / ".git").rmdir()
        with mock.patch.dict(os.environ, {"LIV_INICIADOR": ""}):
            self.assertFalse(actualiza.se_puede())

    def test_it_asks_from_time_to_time_and_only_if_it_can(self):
        with mock.patch.object(actualiza, "_VISTO", [0.0]), mock.patch.object(actualiza.threading, "Thread") as hilo:
            actualiza.con_el_pulso()
            actualiza.con_el_pulso()
        self.assertEqual(hilo.call_count, 1, "al abrirse, en el primer pulso; el siguiente es enseguida")
        self.assertLessEqual(actualiza.CADA, 300, "una version nueva se sabe en minutos")
        for hace, veces in ((actualiza.CADA - 5, 0), (actualiza.CADA + 5, 1)):
            with mock.patch.object(actualiza, "_VISTO", [actualiza.time.monotonic() - hace]), mock.patch.object(actualiza.threading, "Thread") as hilo:
                actualiza.con_el_pulso()
            self.assertEqual(hilo.call_count, veces, hace)

    def test_it_never_asks_github_more_than_it_allows(self):
        # Sin cuenta, GitHub deja 60 preguntas a la hora. Lo peor: la lista, las comprobaciones de las que se miran, y la entregada con las suyas.
        self.assertLessEqual(3600 / actualiza.CADA * (1 + actualiza.MIRADAS + 2), 60)
        mal = ["failure"]
        red = self.red(*((x * 40, "9.9.9", mal) for x in "def"), (C, "9.9.7", BIEN), entregada=C)
        actualiza.mira()
        self.assertEqual(len([d for d in red.pide if d.startswith(actualiza.API)]), 1 + actualiza.MIRADAS + 2)


LIV = """import os, sys
from nucleo import VERSION
with open(os.environ["LIV_APUNTA"], "a") as f:
    f.write(VERSION + "\\n")
veces = len(open(os.environ["LIV_APUNTA"]).read().split())
sys.exit(75 if veces == 1 else {sale})
"""


@unittest.skipUnless(os.name == "nt", "es el iniciador de Windows")
class IniciadorTests(unittest.TestCase):
    """INICIAR_LIV.cmd de verdad, en una carpeta con espacio y parentesis, cambiandose a si mismo mientras corre."""

    def corre(self, sale):
        raiz = Path(tempfile.mkdtemp(prefix="liv-inicia-"))
        self.addCleanup(shutil.rmtree, raiz, True)
        programa, casa = raiz / "LIV agente (1)", raiz / "casa nueva"
        shutil.copytree(RAIZ / "instalar", programa / "instalar")
        shutil.copy(RAIZ / "INICIAR_LIV.cmd", programa / "INICIAR_LIV.cmd")
        (programa / "nucleo").mkdir()
        (programa / "nucleo/prepara.py").write_text("", encoding="utf-8")
        (programa / "nucleo/__init__.py").write_text('VERSION = "1.0.0"\n', encoding="utf-8")
        (programa / "liv.py").write_text(LIV.replace("{sale}", "0"), encoding="utf-8")
        nuevos = {"liv.py": LIV.replace("{sale}", str(sale)).encode(), "nucleo/__init__.py": b'VERSION = "2.0.0"\n',
                  # El mismo iniciador, corrido de sitio: si cmd lo siguiera leyendo, caeria a mitad de una linea.
                  "INICIAR_LIV.cmd": (RAIZ / "INICIAR_LIV.cmd").read_bytes().replace(b"title LIV\r\n", b"title LIV\r\n" + b"rem relleno\r\n" * 37)}
        sitio = casa / "GELA/LIV/agente/actualiza"
        for n, d in nuevos.items():
            (sitio / "nueva" / n).parent.mkdir(parents=True, exist_ok=True)
            (sitio / "nueva" / n).write_bytes(d)
        (sitio / "lista.json").write_text(json.dumps({
            "version": "2.0.0", "sha": A, "antes": "1.0.0", "programa": str(programa.resolve()),
            "archivos": {n: actualiza.hashlib.sha256(d).hexdigest() for n, d in nuevos.items()}}), encoding="utf-8")
        apunta = raiz / "apunta.txt"
        r = subprocess.run(["cmd.exe", "/c", "INICIAR_LIV.cmd"], cwd=programa, stdin=subprocess.DEVNULL, capture_output=True, timeout=240,
                           env={**os.environ, "LOCALAPPDATA": str(casa), "LIV_APUNTA": str(apunta)})
        dicho = (r.stdout + r.stderr).decode("utf-8", "replace")
        return apunta.read_text().split(), r.returncode, sitio, dicho

    def test_it_restarts_with_the_new_one(self):
        veces, codigo, sitio, dicho = self.corre(0)
        self.assertEqual((veces, codigo), (["1.0.0", "2.0.0"], 0), dicho)
        self.assertNotIn("not recognized", dicho)

    def test_if_the_new_one_crashes_the_old_one_opens(self):
        veces, codigo, sitio, dicho = self.corre(1)
        self.assertEqual((veces, codigo), (["1.0.0", "2.0.0", "1.0.0"], 0), dicho)
        self.assertTrue((sitio / "fallo.json").is_file())


if __name__ == "__main__":
    unittest.main()
