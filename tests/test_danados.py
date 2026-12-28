"""Un archivo de datos roto no se pierde ni se pisa: el original queda, y la persona elige como seguir."""
import datetime as dt
import json
import os
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import actualiza, agenda, agente, copia, iniciativa, lugar, nube, rutinas, servidor, tareas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta


class Base(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)

    def corta(self, ruta=None):
        """Como lo deja un corte de luz: solo la primera mitad."""
        ruta = ruta or lugar.TAREAS
        entero = ruta.read_bytes()
        ruta.write_bytes(entero[:len(entero) // 2])
        return ruta.read_bytes()

    def apartados(self):
        return sorted(lugar.DANADOS.iterdir()) if lugar.DANADOS.is_dir() else []


class ApartarTests(Base):
    def test_a_cut_file_stays_there_and_nothing_is_written_over_it(self):
        tareas.pon("Revisar conductos", None)
        roto = self.corta()
        self.assertEqual(tareas._todo()["tareas"], [], "leer no revienta")
        for hace in (lambda: tareas.pon("Otra", None), lambda: tareas.pon("Y otra", None)):
            with self.assertRaisesRegex(Fallo, "tus tareas está dañado") as mal:
                hace()
            self.assertEqual(mal.exception.code, "DATOS_DANADOS")
        self.assertEqual(lugar.TAREAS.read_bytes(), roto)
        (aparte,) = self.apartados()
        self.assertEqual(aparte.read_bytes(), roto)
        self.assertRegex(aparte.name, r"^tareas \d{4}-\d\d-\d\d \d{6}\.json$")

    def test_reading_it_many_times_or_opening_liv_again_keeps_one_original(self):
        tareas.pon("Una", None)
        self.corta()
        for _ in range(5):
            tareas._todo()
        lugar._ROTOS.clear()                      # LIV cerrada y abierta otra vez
        self.assertEqual([d["nombre"] for d in lugar.revisa()], ["TAREAS"])
        self.assertEqual(len(self.apartados()), 1)

    def test_empty_zeros_and_another_kind_of_thing_are_damaged_too(self):
        for roto in (b"", b"\0" * 64, b"[]", b'"hola"', b"null", b"\xff\xfe{}"):
            with self.subTest(roto):
                lugar.AGENDA.write_bytes(roto)
                self.assertEqual(agenda._todo()["citas"], [])
                self.assertTrue(lugar.danado("AGENDA"))
                self.assertEqual(lugar.AGENDA.read_bytes(), roto)

    def test_what_can_be_rebuilt_is_set_aside_and_liv_goes_on(self):
        lugar.AJUSTES.write_text('{"modo": "lin', encoding="utf-8")
        self.assertEqual(lugar.ajustes(), {})
        lugar.ajusta(modo="linea")
        self.assertEqual(lugar.modo(), "linea")
        self.assertEqual([a.read_text(encoding="utf-8") for a in self.apartados()], ['{"modo": "lin'])
        (d,) = lugar.danados()
        self.assertEqual((d["nombre"], d["espera"]), ("AJUSTES", False), "y se dice")

    def test_if_it_cannot_be_set_aside_it_is_not_written_over(self):
        lugar.GASTO.write_text("{roto", encoding="utf-8")
        tareas.pon("Una", None)
        roto = self.corta()
        with mock.patch.object(lugar, "_escribe", side_effect=OSError("disco lleno")):
            nube.gasto()
            tareas._todo()
            with self.assertRaises(OSError):
                lugar.guarda(lugar.GASTO, {})
            with self.assertRaises(Fallo):
                tareas.pon("Otra", None)
            with self.assertRaisesRegex(Fallo, "no lo toco"):
                copia.de_cero("TAREAS")
        self.assertEqual((lugar.GASTO.read_text(encoding="utf-8"), lugar.TAREAS.read_bytes()), ("{roto", roto))

    def test_a_file_saved_by_hand_with_notepad_is_not_damaged(self):
        lugar.TAREAS.write_bytes(b"\xef\xbb\xbf" + json.dumps({"siguiente": 5, "tareas": []}).encode())
        self.assertEqual((tareas._todo()["siguiente"], lugar.danados()), (5, []))

    def test_if_the_person_repairs_it_or_takes_it_away_it_works_again(self):
        tareas.pon("Una", None)
        bueno = lugar.TAREAS.read_bytes()
        self.corta()
        tareas._todo()
        lugar.TAREAS.write_bytes(bueno)
        self.assertEqual(len(tareas._todo()["tareas"]), 1)
        self.corta()
        tareas._todo()
        lugar.TAREAS.unlink()
        tareas.pon("Otra", None)
        self.assertEqual(lugar.danados(), [])

    def test_the_file_with_keys_written_by_hand_is_never_touched(self):
        lugar.MCP.write_text("{a medio escribir", encoding="utf-8")
        self.assertEqual(lugar.lee(lugar.MCP, {}), {})
        self.assertEqual((lugar.MCP.read_text(encoding="utf-8"), self.apartados()), ("{a medio escribir", []))

    def test_every_data_file_has_decided_what_happens_if_it_breaks(self):
        suyos = {n for n in dir(lugar) if n.isupper() and isinstance(getattr(lugar, n), Path) and getattr(lugar, n).suffix == ".json"}
        self.assertEqual(suyos, set(lugar.SUYO) | set(lugar.SIGUE) | set(lugar.INTACTO))
        self.assertFalse(set(lugar.SUYO) & set(lugar.SIGUE))
        self.assertLessEqual(set(lugar.SUYO), set(copia.ENTRAN), "lo que se bloquea tiene que poder recuperarse")

    def test_saving_reaches_the_disk_before_replacing_the_old_one(self):
        pasos, cambia, vacia = [], os.replace, os.fsync
        with mock.patch.object(lugar.os, "fsync", side_effect=lambda f: (pasos.append("disco"), vacia(f))), \
                mock.patch.object(lugar.os, "replace", side_effect=lambda a, b: (pasos.append("cambia"), cambia(a, b))):
            tareas.pon("Una", None)
        self.assertEqual(pasos, ["disco", "cambia"])


class ElegirTests(Base):
    def test_recovering_brings_back_only_that_file(self):
        tareas.pon("Revisar conductos", None)
        copia.haz()
        agenda.pon("Llamada", (dt.date.today() + dt.timedelta(days=2)).isoformat(), "10:00")
        roto = self.corta()
        tareas._todo()
        (d,) = copia.estado()["danados"]
        self.assertLess(abs(d["copia"] - dt.datetime.now().timestamp()), 120)
        copia.recupera_uno("TAREAS")
        self.assertEqual([t["texto"] for t in tareas._todo()["tareas"]], ["Revisar conductos"])
        self.assertEqual(len(agenda._todo()["citas"]), 1, "lo demás no vuelve atrás")
        self.assertEqual([a.read_bytes() for a in self.apartados()], [roto])
        self.assertIn("n.º 2", tareas.pon("Otra", None))
        self.assertEqual(copia.estado()["danados"], [])

    def test_starting_over_leaves_it_empty_and_the_original_kept(self):
        tareas.pon("Una", None)
        roto = self.corta()
        tareas._todo()
        self.assertEqual(copia.estado()["danados"][0]["copia"], 0, "no hay de dónde recuperar, y no se ofrece")
        with self.assertRaisesRegex(Fallo, "ninguna copia buena"):
            copia.recupera_uno("TAREAS")
        copia.de_cero("TAREAS")
        tareas.pon("Primera", None)
        self.assertEqual([a.read_bytes() for a in self.apartados()], [roto])
        with self.assertRaisesRegex(Fallo, "ya está resuelto"):
            copia.de_cero("TAREAS")

    def test_todays_copy_never_replaces_the_only_good_one(self):
        """Con el archivo roto, la copia de hoy ocupa el sitio de la que habia: tiene que llevar lo bueno dentro."""
        tareas.pon("Revisar conductos", None)
        hecha = copia.haz()
        with zipfile.ZipFile(hecha) as z:
            fecha = z.getinfo("tareas.json").date_time
        self.corta()
        for _ in range(3):
            self.assertEqual(copia.haz(), hecha)
        with zipfile.ZipFile(hecha) as z:
            self.assertIn("Revisar conductos", z.read("tareas.json").decode())
            self.assertEqual(z.getinfo("tareas.json").date_time, fecha, "y dice de cuándo es de verdad")
        tareas._todo()
        copia.recupera_uno("TAREAS")
        self.assertEqual(len(tareas._todo()["tareas"]), 1)

    def test_a_damaged_copy_is_skipped_and_the_one_before_is_used(self):
        tareas.pon("Buena", None)
        buena = copia.haz()
        vieja = buena.with_name(f"LIV {copia._este_pc()} 2026-01-01.zip")
        os.replace(buena, vieja)
        os.utime(vieja, (1_760_000_000, 1_760_000_000))
        buena.write_bytes(b"esto no es un zip")
        (copia.carpeta() / "LIV OTRO-PC-RARO 2026-12-01.zip").write_bytes(vieja.read_bytes())
        self.corta()
        tareas._todo()
        copia.recupera_uno("TAREAS")
        self.assertEqual(len(tareas._todo()["tareas"]), 1)

    def test_recovering_a_whole_copy_also_keeps_the_damaged_original(self):
        tareas.pon("De antes", None)
        nombre = copia.haz().name
        roto = self.corta()
        lugar.CORREO.write_text("{roto", encoding="utf-8")      # y otro roto no impide recuperar
        with mock.patch.object(actualiza, "se_puede", return_value=True), mock.patch.object(actualiza, "_libre"):
            copia.pide_recuperar(nombre)
        lugar._ROTOS.clear()
        self.assertIn("He recuperado", copia.pon_pendiente())
        lugar.revisa()
        self.assertEqual([t["texto"] for t in tareas._todo()["tareas"]], ["De antes"])
        self.assertIn(roto, [a.read_bytes() for a in self.apartados()])
        self.assertFalse(lugar.danado("TAREAS"))

    def test_routines_come_back_without_closing_liv(self):
        rutinas.pon(que="Dame el parte", hora="9:00", dias="laborables")
        copia.haz()
        self.corta(lugar.RUTINAS)
        rutinas._CACHE[0] = None
        self.assertEqual(rutinas.vistas(), [])
        with self.assertRaises(Fallo):
            rutinas.pon(que="Otra", hora="10:00", dias="laborables")
        copia.recupera_uno("RUTINAS")
        self.assertEqual(len(rutinas.vistas()), 1)


class DecirloTests(Base):
    def test_claude_is_told_so_it_does_not_say_there_is_nothing(self):
        red = Red(*[respuesta([{"type": "text", "text": "Vale."}]) for _ in range(3)])
        a = agente.Agente(cliente=red.cliente())
        tareas.pon("Una", None)
        copia.haz()
        self.corta()
        tareas._todo()
        dicho = lambda: json.dumps(red.pedidos[-1]["messages"][-1], ensure_ascii=False)      # noqa: E731
        a.turno("qué tengo pendiente", lambda e: None)
        self.assertIn("DAÑADOS en el disco: tus tareas", dicho())
        a.turno("y ahora", lambda e: None)
        self.assertNotIn("DAÑADOS", dicho(), "una vez basta")
        copia.recupera_uno("TAREAS")
        a.turno("y ahora", lambda e: None)
        self.assertIn("ya están resueltos", dicho())

    def test_the_summary_of_the_day_waits(self):
        tareas.pon("Una", None)
        self.corta()
        tareas._todo()
        with mock.patch.object(iniciativa, "_asuntos") as mira:
            ahora = dt.datetime(2026, 12, 28, 9, 0)
            self.assertEqual(iniciativa.toca(ahora, mira=True), [])
        mira.assert_not_called()


class VentanaTests(Base):
    def test_the_heartbeat_says_it_and_the_panel_solves_it(self):
        from tests.test_servidor import Caso
        caso = Caso()
        caso.setUp()
        self.addCleanup(caso.doCleanups)
        caso.abre()
        self.assertEqual(caso.dice("pulso")[1]["danados"], [])
        tareas.pon("Una", None)
        copia.haz()
        self.corta()
        tareas._todo()
        self.assertEqual(caso.dice("pulso")[1]["danados"], ["tus tareas"])
        (d,) = caso.dice("programa")[1]["copia"]["danados"]
        self.assertEqual((d["nombre"], d["espera"], d["copia"] > 0), ("TAREAS", True, True))
        self.assertNotEqual(caso.pide("/api/programa", {"que": "dano_copia", "nombre": "CLAVE"})[0], 200)
        self.assertEqual(caso.dice("programa", {"que": "dano_copia", "nombre": "TAREAS"})[1]["copia"]["danados"], [])
        self.assertEqual(len(tareas._todo()["tareas"]), 1)
        self.corta()
        tareas._todo()
        caso.dice("programa", {"que": "dano_cero", "nombre": "TAREAS"})
        self.assertEqual((tareas._todo()["tareas"], caso.dice("pulso")[1]["danados"]), ([], []))
        with mock.patch.object(servidor.pc, "_lanza") as abre:
            caso.dice("programa", {"que": "dano_carpeta"})
        self.assertEqual(abre.call_args.args[0], str(lugar.DANADOS))


if __name__ == "__main__":
    unittest.main()
