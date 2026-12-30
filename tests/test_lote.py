"""Varios archivos puestos como si fueran uno: que nadie vea la mitad, que uno no pise el apunte de otro y que nada se de por hecho sin saberlo."""
import json
import os
import threading
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agenda, contactos, copia, gemela, lote, lugar, mezcla, proyectos, registro, tareas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba


class Luz(BaseException):
    """Se va la luz: nadie llega a recoger nada."""


class LoteTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        proyectos.pon("Torre Norte", "", "")
        tareas.pon("Confirmar cotas", proyecto="Torre Norte")

    def van(self, *cuales, nuevo="Torre Sur"):
        hay = gemela.dame_juntos()
        return [{"cual": k, "era": gemela.marca(hay[k]), "dato": json.loads(json.dumps(hay[k]).replace("Torre Norte", nuevo))} for k in cuales or ("TAREAS", "PROYECTOS")]

    def se_lee(self):
        return tareas._todo()["tareas"][0]["proyecto"], lugar.lee(lugar.PROYECTOS, {})["proyectos"][0]["nombre"]

    def en_disco(self):
        return tuple("Torre Sur" in r.read_text(encoding="utf-8") for r in (lugar.TAREAS, lugar.PROYECTOS))

    def falla_en(self, ruta, con=OSError(28, "lleno")):
        de_verdad = os.replace

        def cambia(de, a):
            if str(a) == str(ruta):
                raise con
            de_verdad(de, a)
        return mock.patch.object(lugar.os, "replace", cambia)

    def a_medias(self, pc=""):
        with self.falla_en(lugar.PROYECTOS), self.assertRaises(gemela.Ocupado):
            gemela.pon_varios(self.van(), pc)

    def test_two_at_once_do_not_share_a_journal(self):
        """El caso de la auditoria: dos peticiones con archivos distintos. La segunda no empieza hasta que la primera ha quitado su apunte."""
        agenda.pon("Visita", "2030-01-02", "10:00")
        contactos.pon("Marta Gil", "marta@andes.test", "Constructora Andes", "600 111 222")
        una, otra = self.van("TAREAS", "PROYECTOS"), self.van("AGENDA", "CONTACTOS")
        dentro, sigue, vistos, guarda = threading.Event(), threading.Event(), [], lugar.guarda

        def despacio(ruta, dato):
            if ruta == lugar.JUNTANDO:
                vistos.append(sorted(c["cual"] for c in dato["van"]))
            guarda(ruta, dato)
            if ruta == lugar.TAREAS:
                dentro.set()
                sigue.wait(5)
        with mock.patch.object(lugar, "guarda", despacio):
            a = threading.Thread(target=gemela.pon_varios, args=(una,))
            a.start()
            self.assertTrue(dentro.wait(5))
            b = threading.Thread(target=gemela.pon_varios, args=(otra,))
            b.start()
            b.join(0.4)
            self.assertTrue(b.is_alive())
            self.assertEqual(vistos, [["PROYECTOS", "TAREAS"]], "la segunda no ha apuntado nada encima")
            sigue.set()
            a.join(5)
            b.join(5)
        self.assertEqual(len(vistos), 2)
        self.assertEqual((self.en_disco(), lugar.JUNTANDO.exists(), lote.falta()), ((True, True), False, False))

    def test_only_its_own_journal_is_removed(self):
        self.a_medias()
        ajeno = {"id": "de otra", "van": [{"cual": "AGENDA", "era": "", "dato": {"citas": []}}]}
        lugar.guarda(lugar.JUNTANDO, ajeno)
        gemela.acaba()
        self.assertEqual(lugar.del_disco(lugar.JUNTANDO, None), ajeno)

    def test_a_disk_that_fails_halfway_never_shows_half(self):
        with self.falla_en(lugar.PROYECTOS):
            with self.assertRaises(gemela.Ocupado):          # decidido, pero sin escribir: al PC no se le dice aun que vale
                gemela.pon_varios(self.van())
            self.assertEqual(self.en_disco(), (True, False))
            self.assertEqual(self.se_lee(), ("Torre Sur", "Torre Sur"), "quien lee ve lo nuevo de los dos")
            gemela.repasa()
            self.assertTrue(lote.falta())
            with self.assertRaises(gemela.Ocupado):
                gemela.dame_juntos()               # y no se empieza otra cosa encima
        gemela.repasa()
        self.assertEqual((self.en_disco(), lote.falta(), lugar.JUNTANDO.exists()), ((True, True), False, False))

    def test_if_the_journal_cannot_be_written_nothing_changes(self):
        with self.falla_en(lugar.JUNTANDO), self.assertRaises(OSError):
            gemela.pon_varios(self.van(), "pc_1")
        self.assertEqual((self.se_lee(), lote.falta(), lugar.JUNTA_DE.exists()), (("Torre Norte", "Torre Norte"), False, False))

    def test_after_the_light_goes_out_the_first_read_is_already_whole(self):
        with self.falla_en(lugar.PROYECTOS, Luz()), self.assertRaises(Luz):
            gemela.pon_varios(self.van())
        lote.olvida()                              # el programa se ha ido: solo queda el disco
        with self.falla_en(lugar.PROYECTOS):       # y al abrir, el disco sigue sin dejar
            gemela.recoge()
            self.assertEqual(self.se_lee(), ("Torre Sur", "Torre Sur"))
        gemela.repasa()
        self.assertEqual((self.en_disco(), lugar.JUNTANDO.exists()), ((True, True), False))

    def test_what_someone_saves_meanwhile_is_kept_and_says_so(self):
        self.a_medias()
        proyectos.pon("Nave Hidrotec", "", "")     # parte de lo nuevo, asi que no lo pierde
        with mock.patch.object(registro, "apunta") as apunta:
            gemela.repasa()
        self.assertEqual([p["nombre"] for p in lugar.lee(lugar.PROYECTOS, {})["proyectos"]], ["Torre Sur", "Nave Hidrotec"])
        self.assertEqual(apunta.call_args.args[0], {"juntos": {"TAREAS": "ya", "PROYECTOS": "despues"}})

    def test_a_journal_that_cannot_be_understood_is_set_aside_not_finished(self):
        raro = [{"cual": "TAREAS", "era": "x", "dato": {}}, {"cual": "OTRA", "era": "x", "dato": {}}]
        for crudo in (b"{\"van\": [", b"[]", json.dumps({"van": []}).encode(), json.dumps({"van": raro}).encode(), json.dumps({"van": raro[:1] * 2}).encode(),
                      json.dumps({"van": [{"cual": "TAREAS", "dato": {}}]}).encode(), json.dumps({"van": [{"cual": "TAREAS", "era": "x", "dato": []}]}).encode()):
            lote.olvida()
            lugar.JUNTANDO.parent.mkdir(parents=True, exist_ok=True)
            lugar.JUNTANDO.write_bytes(crudo)
            gemela.recoge()
            self.assertIn(crudo, [r.read_bytes() for r in lugar.DANADOS.iterdir()], crudo)
            self.assertIn("JUNTANDO", [d["nombre"] for d in lugar.danados()])
            self.assertEqual(self.se_lee(), ("Torre Norte", "Torre Norte"))

    def test_without_its_journal_the_next_round_puts_it_together_again(self):
        """El apunte se daño con uno puesto y otro no. Como nadie apunto que estaban de acuerdo, los dos lados se vuelven a juntar solos."""
        viejo, nuevo = gemela.dame_juntos(), {c["cual"]: c["dato"] for c in self.van()}
        for a_medias, alli in (((), {"TAREAS": nuevo["TAREAS"], "PROYECTOS": viejo["PROYECTOS"]}), (("PROYECTOS",), nuevo)):      # se corto el servidor; se corto el PC
            for k in nuevo:
                lugar.guarda(getattr(lugar, k), (viejo if k in a_medias else nuevo)[k])
            quedan, _ = gemela.junta_varios(gemela.dame_juntos(), viejo, alli)
            self.assertEqual({k: gemela.marca(v) for k, v in quedan.items()}, {k: gemela.marca(v) for k, v in nuevo.items()})
            self.assertEqual(self.se_lee(), ("Torre Sur", "Torre Sur"))

    def test_the_one_from_the_version_before_is_understood(self):
        van = self.van()
        lugar.guarda(lugar.JUNTANDO, {"van": van})
        gemela.recoge()
        self.assertEqual((self.en_disco(), lugar.JUNTANDO.exists()), ((True, True), False))

    def test_a_journal_that_will_not_open_leaves_nothing_readable_as_good(self):
        van = self.van()
        lugar.guarda(lugar.JUNTANDO, {"id": "a", "van": van})
        de_verdad = lugar.insiste

        def cerrado(trabajo):
            if getattr(trabajo, "__self__", None) == lugar.JUNTANDO:
                raise PermissionError
            return de_verdad(trabajo)
        with mock.patch.object(lugar, "insiste", cerrado):
            gemela.recoge()
            self.assertTrue(lugar.lee(lugar.TAREAS, {}) == {} and lugar.sin_leer(lugar.TAREAS))
            with self.assertRaises(OSError):
                lugar.guarda(lugar.TAREAS, {"tareas": []})
            with self.assertRaises(OSError):
                lugar.guarda(lugar.TAREAS, {"tareas": []})
            with self.assertRaises(gemela.Ocupado):
                gemela.dame_juntos()
        gemela.repasa()
        self.assertEqual(self.se_lee(), ("Torre Sur", "Torre Sur"))

    def test_the_backup_takes_the_whole_thing(self):
        self.a_medias()
        datos, _ = copia._dentro()
        self.assertTrue(all(b"Torre Sur" in datos[r.name] for r in (lugar.TAREAS, lugar.PROYECTOS)))

    def test_the_backup_takes_what_is_new_and_not_yet_on_disk(self):
        """La primera vez que se junta, el archivo aun no existe: sin escribir no es «no hay»."""
        van = self.van()
        for r in (lugar.TAREAS, lugar.PROYECTOS):
            r.unlink()
        with self.falla_en(lugar.PROYECTOS), self.assertRaises(gemela.Ocupado):
            gemela.pon_varios([{**c, "era": ""} for c in van])
        self.assertFalse(lugar.PROYECTOS.exists())
        datos, _ = copia._dentro()
        self.assertIn(b"Torre Sur", datos[lugar.PROYECTOS.name])
        self.assertEqual(self.se_lee(), ("Torre Sur", "Torre Sur"))
        lugar.tapa(lugar.PROYECTOS)                # y si no se sabe que dice, no hay copia a la que le falte algo sin decirlo
        with self.assertRaises(Fallo) as f:
            copia.haz()
        self.assertEqual(f.exception.code, "COPIA_NO")

    def dana(self):
        lugar.JUNTANDO.write_bytes(lugar.JUNTANDO.read_bytes()[:-40])
        lote.olvida()                              # y se reinicia
        gemela.recoge()

    def test_a_damaged_journal_is_only_mended_by_who_sent_it(self):
        """La secuencia de la auditoria: escrito a medias, el apunte se daña y se reinicia. Otro PC no puede tomar lo viejo por nuevo."""
        van = self.van()
        self.a_medias("pc_1")
        self.dana()
        self.assertEqual((self.se_lee(), lote.a_reparar()), (("Torre Sur", "Torre Norte"), "pc_1"))
        del_otro = gemela.estado("pc_2")
        self.assertTrue(all(del_otro["datos"][k] is None for k in lote.JUNTOS))
        self.assertIsNotNone(del_otro["datos"]["MEMORIA"], "lo demas sigue")
        for pide in (lambda: gemela.dame_varios(["PROYECTOS"], {}, "pc_2"), lambda: gemela.pon_varios([], "pc_2"), lambda: gemela.pon("PROYECTOS", van[1]["era"], van[1]["dato"], "pc_2")):
            with self.assertRaises(gemela.Ocupado):
                pide()
        suyo = gemela.estado("pc_1")
        self.assertEqual((suyo["repara"], suyo["datos"]["PROYECTOS"]), (True, van[1]["era"]))
        gemela.pon_varios(van[1:], "pc_1")
        self.assertEqual((self.en_disco(), lote.a_reparar()), ((True, True), None))
        self.assertTrue(all(v is not None for v in gemela.estado("pc_2")["datos"].values()))

    def test_a_repair_that_fails_does_not_lift_the_reservation(self):
        """La secuencia de la auditoria de la 1.5.1: quien puede repararlo lo intenta, y es el apunte nuevo el que no se deja escribir."""
        van = self.van()
        self.a_medias("pc_1")
        self.dana()
        lugar.guarda(lugar.TAREAS, json.loads(json.dumps(lugar.lee(lugar.TAREAS, {})).replace("Torre Sur", "Torre Norte")))       # le faltan los dos
        with self.falla_en(lugar.JUNTANDO), self.assertRaises(OSError):
            gemela.pon_varios(van, "pc_1")
        lote.olvida()
        gemela.recoge()
        self.assertEqual((self.en_disco(), lote.a_reparar()), ((False, False), "pc_1"))
        self.assertIsNone(gemela.estado("pc_2")["datos"]["PROYECTOS"])
        self.a_medias("pc_1")                      # y si se queda a medias otra vez, tampoco
        with self.falla_en(lugar.PROYECTOS), self.assertRaises(gemela.Ocupado):
            gemela.dame("PROYECTOS", "pc_1")
        with self.falla_en(lugar.PROYECTOS):
            self.assertIsNotNone(gemela.estado("pc_1")["datos"]["MEMORIA"], "lo que no es de esto sigue")
        self.assertEqual(lugar.JUNTA_DE.read_text(), "pc_1")
        gemela.repasa()
        self.assertEqual((self.en_disco(), lote.a_reparar()), ((True, True), None))

    def test_one_by_one_goes_through_the_same_door(self):
        self.a_medias("pc_1")
        self.dana()
        for k in lote.JUNTOS:
            with self.assertRaises(gemela.Ocupado):
                gemela.dame(k, "pc_2")
        gemela.dame("MEMORIA", "pc_2")
        self.assertEqual(gemela.dame("PROYECTOS", "pc_1"), gemela.dame("PROYECTOS"))

    def test_a_backup_made_meanwhile_says_so_and_keeps_the_good_one(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(copia, "carpeta", lambda: Path(d)):
            buena = copia.haz()
            antes = buena.read_bytes()
            self.a_medias("pc_1")
            self.dana()
            otra = copia.haz()
            self.assertIn("a medias", otra.name)
            self.assertEqual(buena.read_bytes(), antes)

    def test_if_it_was_already_whole_or_its_pc_is_gone_it_goes_on(self):
        for sigue in (lambda: gemela.pon_varios([], "pc_1"), lambda: gemela.olvida("pc_1")):
            self.a_medias("pc_1")
            self.dana()
            self.assertEqual(lote.a_reparar(), "pc_1")
            sigue()
            self.assertIsNone(lote.a_reparar())
            lugar.guarda(lugar.TAREAS, json.loads(json.dumps(lugar.lee(lugar.TAREAS, {})).replace("Torre Sur", "Torre Norte")))

    def test_the_pc_does_not_go_on_with_half_of_it(self):
        viejo, nuevo = gemela.dame_juntos(), {c["cual"]: c["dato"] for c in self.van()}
        with self.falla_en(lugar.PROYECTOS), self.assertRaises(gemela.Ocupado):
            gemela.junta_varios(gemela.dame_juntos(), viejo, nuevo)
        self.assertEqual(self.se_lee(), ("Torre Sur", "Torre Sur"))

    def test_a_turn_that_cannot_be_written_down_is_not_given(self):
        with mock.patch.object(lugar, "guarda", side_effect=OSError):
            self.assertFalse(gemela.pc_vivo("a_1"))
        self.assertTrue(gemela.pc_vivo("a_1"))
        with mock.patch.object(gemela, "VIVO", 0), mock.patch.object(lugar, "guarda", side_effect=OSError):
            self.assertFalse(gemela.pc_vivo("a_1", False))

    def test_bad_requests_leave_no_trace(self):
        van = self.van()
        with self.assertRaises(Fallo):
            gemela.pon_varios([{**van[0], "era": "otra"}, van[1]])
        self.assertEqual((self.se_lee(), lugar.JUNTANDO.exists()), (("Torre Norte", "Torre Norte"), False))
        self.assertIs(lugar.del_disco(lugar.ACUERDOS, mezcla.NADA), mezcla.NADA)


if __name__ == "__main__":
    unittest.main()
