"""El ensayo de Monday: todo en su tablero de prueba, y nada en los de la persona."""
import copy
import threading
import unittest
from unittest import mock

from nucleo import almacen, ensayo_monday as en, historial, lugar, monday, pc, programas
from tests.test_monday_cambios import ConCambios


class EnsayoTests(ConCambios):
    def setUp(self):
        super().setUp()
        propone = mock.patch.object(programas, "propone", side_effect=lambda a: self.propone(a["herramienta"], **a["datos"]))
        usa = mock.patch.object(programas, "usa", side_effect=lambda a, p=None: en.em.manda(a["herramienta"], a["datos"], "cambia", p))
        for x in (propone, usa):
            x.start()
            self.addCleanup(x.stop)
        self.suyos = copy.deepcopy(self.api.enteros)

    def ensaya(self):
        en.empieza()
        for h in threading.enumerate():
            if h.name == "liv-ensayo-monday":
                h.join(400)
                self.assertFalse(h.is_alive(), f"el ensayo no ha acabado: va por «{en.estado()['va']}»")       # a medias, lo que se mirase no diria nada
        e = en.estado()
        self.assertEqual(len(e["pasos"]), 0 if e["falla"] else len(en.PASOS), self.como(e))       # sin tablero no hay pasos, y lo dice
        return e

    def como(self, e):
        return {p["id"]: (p["bien"], p["dice"], p["codigo"]) for p in e["pasos"]}

    def test_every_kind_of_change_is_tried_and_the_boards_of_the_person_stay_as_they_were(self):
        e = self.ensaya()
        self.assertEqual([p["id"] for p in e["pasos"] if not p["bien"]], [], self.como(e))
        self.assertEqual([p["id"] for p in e["pasos"]], [x[0] for x in en.PASOS])
        self.assertEqual({k: x for k, x in self.api.enteros.items() if k != "777"}, self.suyos)
        self.assertEqual(self.api.enteros["777"]["items"], [], "no deja nada suyo dentro")
        self.assertEqual((e["va"], e["falla"], almacen.abiertas()), ("", "", []))
        self.assertIn("Persona", self.como(e)["celdas"][1])

    def test_the_second_time_it_uses_the_same_board(self):
        self.ensaya()
        columnas = len(self.api.enteros["777"]["columns"])
        with mock.patch.object(type(self.api), "TableroNuevo", side_effect=AssertionError("otro tablero")):
            self.assertTrue(all(p["bien"] for p in self.ensaya()["pasos"]))
        self.assertEqual(len(self.api.enteros["777"]["columns"]), columnas)

    def test_a_board_with_another_name_is_never_touched(self):
        """Si el numero guardado fuera el de un tablero suyo, se hace otro; no se escribe en ese."""
        lugar.guarda(lugar.MONDAY_ENSAYO, {"tablero": "101"})
        self.assertTrue(all(p["bien"] for p in self.ensaya()["pasos"]))
        self.assertEqual(self.api.enteros["101"], self.suyos["101"])

    def test_if_it_is_renamed_in_the_middle_it_stops_writing(self):
        real = en._Ensayo.crea

        def y_luego(yo):
            dicho = real(yo)
            self.api.enteros["777"]["name"] = "Obras de verdad"
            return dicho
        with mock.patch.object(en._Ensayo, "crea", y_luego):
            e = self.ensaya()
        self.assertEqual({p["codigo"] for p in e["pasos"][1:]}, {"ENSAYO_TABLERO"})
        self.assertEqual(len(self.api.enteros["777"]["items"]), 1)

    def test_a_step_in_doubt_does_not_stop_the_others(self):
        real = type(self.api).Mira
        ciego = {"si": False}

        def mira(yo, q, v, quien):
            if ciego["si"]:
                raise RuntimeError("sin respuesta")
            return real(yo, q, v, quien)
        vacia = en._Ensayo.vacia

        def a_ciegas(yo):
            self.api.tras["Estado"], self.api.corta["Estado"] = lambda: ciego.update(si=True), "despues"
            try:
                return vacia(yo)
            finally:
                ciego["si"] = False
                self.api.corta.clear()
                self.api.tras.clear()
        with mock.patch.object(type(self.api), "Mira", mira), mock.patch.object(en._Ensayo, "vacia", a_ciegas):
            e = self.ensaya()
        self.assertEqual([(p["id"], p["codigo"]) for p in e["pasos"] if not p["bien"]], [("vacia", "MONDAY_SIN_SABER")], self.como(e))
        self.assertLess(len(self.api.enteros["777"]["items"]), 2, self.como(e))

    def test_what_does_not_match_is_said_with_the_column(self):
        with mock.patch.object(en.em.ev, "celda", side_effect=lambda q, h: False if isinstance(q, str) and q.startswith("1250") else True):
            dicho = self.como(self.ensaya())["celdas"]
        self.assertFalse(dicho[0])
        self.assertIn("Importe", dicho[1])

    def test_without_a_connection_it_says_so_and_nothing_more(self):
        self.api.falla["TableroNuevo"] = (200, "UserUnauthorizedException", "User unauthorized to perform action")
        e = self.ensaya()
        self.assertEqual(e["pasos"], [])
        self.assertTrue(e["falla"])

    def test_the_rehearsal_does_not_fill_the_list_of_changes(self):
        self.pide("change_item_column_values", **self.pago())
        self.ensaya()
        self.assertEqual([c["tarea"] for c in historial.de_monday()], ["Hospital de Talca"])

    def test_the_report_has_nothing_of_theirs(self):
        self.cae("ENSAYO_NADA", en.informe)
        self.ensaya()
        with mock.patch.object(pc, "carpeta", return_value=str(lugar.AGENTE)):
            texto = open(monday.desde_ventana({"hace": "ensayo_informe"})["ruta"], encoding="utf-8-sig").read()
        self.assertEqual(texto.count("BIEN  "), len(en.PASOS))
        for suyo in ("Hospital", "Obras en curso", "Ana Ruiz", "777", "estudio.monday"):
            self.assertNotIn(suyo, texto)

    def test_only_one_at_a_time_and_only_when_the_person_clicks(self):
        self.assertEqual(monday.desde_ventana({"hace": "cambios"})["ensayo"]["pasos"], [])
        self.assertNotIn("777", self.api.enteros)
        with en._UNO:
            self.cae("ENSAYO_YA", en.empieza)


if __name__ == "__main__":
    unittest.main()
