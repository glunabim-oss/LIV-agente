"""La copia de seguridad: lleva todo lo de la persona, ninguna clave, y se recupera sin perder lo de ahora."""
import json
import os
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import actualiza, copia, lugar, tareas
from nucleo.errores import Fallo

from tests.apoyo import casa_de_prueba

LLAVE = "sk-ant-NO-DEBE-SALIR"


class CopiaTests(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        parche = mock.patch.dict(os.environ, {"LIV_INICIADOR": "1"})
        parche.start()
        self.addCleanup(parche.stop)
        parche = mock.patch.object(actualiza, "PROGRAMA", self.raiz / "programa")
        parche.start()
        self.addCleanup(parche.stop)

    def llena(self):
        for nombre in copia.ENTRAN + tuple(copia.NO_ENTRAN):
            ruta = getattr(lugar, nombre)
            if ruta.suffix == ".json":
                lugar.guarda(ruta, {"de": nombre, "token": LLAVE} if nombre in copia.NO_ENTRAN else ["de " + nombre] if nombre in lugar.LISTAS else {"de": nombre})
            elif ruta.suffix:
                ruta.write_text(LLAVE if nombre in copia.NO_ENTRAN else nombre, encoding="utf-8")
        lugar.guarda(lugar.CORREO, {"direccion": "ana@x.test", "secreto": LLAVE})
        (self.raiz / "firma.png").write_bytes(b"foto")
        for nombre, dentro in (("reuniones/r1.txt", "acta"), ("reuniones/r1.webm", "AUDIO"), ("habilidades/mia/SKILL.md", "hola")):
            (self.raiz / nombre).parent.mkdir(parents=True, exist_ok=True)
            (self.raiz / nombre).write_text(dentro, encoding="utf-8")

    def test_every_file_liv_keeps_is_decided(self):
        """Un archivo nuevo en lugar.py tiene que decir aqui si entra en la copia o por que no."""
        suyos = {n for n in dir(lugar) if n.isupper() and isinstance(getattr(lugar, n), Path)} - {"CASA", "AGENTE"}
        self.assertEqual(suyos, set(copia.ENTRAN) | set(copia.NO_ENTRAN) | set(copia.CARPETAS))

    def test_it_has_your_things_and_no_key(self):
        self.llena()
        hecha = copia.haz()
        with zipfile.ZipFile(hecha) as z:
            nombres = set(z.namelist())
            self.assertNotIn(LLAVE.encode(), b"".join(z.read(n) for n in nombres))
        self.assertTrue({"agenda.json", "tareas.json", "contactos.json", "correo.json", "firma.png", "reuniones/r1.txt", "habilidades/mia/SKILL.md"} <= nombres)
        self.assertFalse({"clave.txt", "conexiones.json", "reuniones/r1.webm"} & nombres)
        self.assertEqual(copia.estado()["copias"][0]["nombre"], hecha.name)

    def test_one_a_day_and_the_old_ones_go(self):
        self.llena()
        copia.carpeta().mkdir()
        for dia in range(1, 21):
            (copia.carpeta() / f"LIV {copia._este_pc()} 2020-01-{dia:02}.zip").write_bytes(b"x")
        otra = copia.carpeta() / "LIV OTRO-PC-RARO 2020-01-01.zip"
        otra.write_bytes(b"x")
        copia.haz()
        copia.haz()
        self.assertEqual(len(copia._mias()), copia.GUARDA)
        self.assertTrue(otra.is_file(), "la de otro PC no se toca")

    def test_a_file_that_cannot_be_read_stops_it(self):
        self.llena()
        buena = copia.haz().read_bytes()
        lugar.CORREO.write_text("{roto", encoding="utf-8")
        with self.assertRaises(Fallo):
            copia.haz()
        self.assertEqual(copia._mias()[0].read_bytes(), buena)
        self.assertIn("No he podido guardar", copia.estado()["mal"])

    def test_recovering_puts_it_back_and_keeps_what_there_was(self):
        tareas.pon("De antes", None)
        lugar.guarda(lugar.CORREO, {"direccion": "ana@x.test", "secreto": "cifrada"})
        buena = copia.haz()
        tareas.pon("De ahora", None)
        lugar.CLAVE.write_text("la mia", encoding="utf-8")
        guardada = buena.with_name("LIV otra 2026-01-01.zip")
        guardada.write_bytes(buena.read_bytes())
        copia.pide_recuperar(guardada.name)
        self.assertEqual(len(tareas._todo()["tareas"]), 2, "hasta reiniciar no cambia nada")
        self.assertIn("He recuperado", copia.pon_pendiente())
        self.assertEqual([t["texto"] for t in tareas._todo()["tareas"]], ["De antes"])
        self.assertEqual(lugar.lee(lugar.CORREO, {})["secreto"], "cifrada", "la contrasena que habia se conserva")
        self.assertEqual(lugar.CLAVE.read_text(encoding="utf-8"), "la mia")
        self.assertEqual(copia.pon_pendiente(), "", "una sola vez")
        antes, = [r for r in copia._todas() if "antes de recuperar" in r.name]
        with zipfile.ZipFile(antes) as z:
            self.assertIn("De ahora", z.read("tareas.json").decode())

    def test_on_a_new_pc_the_mail_account_waits_for_its_password(self):
        lugar.guarda(lugar.CORREO, {"direccion": "ana@x.test", "secreto": "cifrada"})
        tareas.pon("Una", None)
        nombre = copia.haz().name
        lugar.CORREO.unlink()
        copia.pide_recuperar(nombre)
        copia.pon_pendiente()
        self.assertFalse(lugar.CORREO.exists())

    def test_what_is_not_a_copy_is_refused(self):
        copia.carpeta().mkdir()
        tareas.pon("Mia", None)
        for n, dentro in (("fuera", {"../fuera.txt": "x"}), ("ajeno", {"clave.txt": "x"}), ("roto", {"tareas.json": "{"}), ("raro", {"habilidades/../../x": "x"}), ("vacio", {})):
            with zipfile.ZipFile(copia.carpeta() / f"LIV {n}.zip", "w") as z:
                for k, v in dentro.items():
                    z.writestr(k, v)
            with self.subTest(n), self.assertRaises(Fallo):
                copia.pide_recuperar(f"LIV {n}.zip")
        for n in ("no está.zip", "../../x.zip", None):
            with self.subTest(n), self.assertRaises(Fallo):
                copia.pide_recuperar(n)
        self.assertEqual(copia.pon_pendiente(), "")
        # Y si se estropea entre elegirla y reiniciar, lo de ahora sigue.
        (lugar.AGENTE / "recupera.zip").write_bytes(b"nada")
        self.assertIn("Lo que tenías sigue aquí", copia.pon_pendiente())
        self.assertEqual(len(tareas._todo()["tareas"]), 1)

    def test_it_is_made_alone_once_a_day(self):
        tareas.pon("Una", None)
        lugar.guarda(lugar.AJUSTES, {})
        with mock.patch.object(copia, "_MIRADO", [0.0]), mock.patch.object(copia.threading, "Thread") as hilo:
            copia.con_el_pulso()
            copia.con_el_pulso()
        self.assertEqual(hilo.call_count, 1)
        copia.haz()
        with mock.patch.object(copia, "_MIRADO", [0.0]), mock.patch.object(copia.threading, "Thread") as hilo:
            copia.con_el_pulso()
        hilo.assert_not_called()

    def test_json_of_the_panel(self):
        json.dumps(copia.estado())


if __name__ == "__main__":
    unittest.main()
