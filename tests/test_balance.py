"""La agenda viva: cumplida o postergada, la ficha con su trabajo, y como ha ido el dia o la semana."""
import datetime as dt
import unittest
from unittest import mock

from nucleo import agenda, balance, empuja, hilo, hoja, iniciativa, lugar, proyectos, recados, tareas, trabajos
from nucleo.errores import Fallo
from nucleo.herramientas import CATALOGO
from tests.apoyo import casa_de_prueba

HOY = dt.datetime(2026, 12, 30, 15, 0)                # miercoles
MANANA = "2026-12-31"


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        iniciativa._MIRADA[0] = 0.0
        self.a_las(HOY)

    def a_las(self, cuando):
        """Lo que se marca queda con esta hora."""
        p = mock.patch.object(agenda.time, "time", lambda: cuando.timestamp())
        p.start()
        self.addCleanup(p.stop)

    def cita(self, titulo="Visita de obra", dia="2026-12-30", hora="16:00", **k):
        agenda.pon(titulo, dia, hora, ahora=k.pop("ahora", HOY), **k)
        return agenda._todo()["citas"][-1]["id"]

    def una(self, n):
        return agenda.una(n)

    def herramienta(self, nombre, **a):
        return next(h for h in CATALOGO if h.nombre == nombre).hace(a)


class CitasTests(Caso):
    def test_a_done_one_says_so_and_does_not_ring(self):
        n = self.cita()
        self.assertIn("completada", agenda.marca(n, ahora=HOY))
        self.assertEqual(agenda.vencidas(HOY.replace(hour=15, minute=55)), [])
        agenda.marca(n, hecha=False, ahora=HOY)
        self.assertEqual(len(agenda.vencidas(HOY.replace(hour=15, minute=55))), 1)

    def test_postponing_moves_it_rings_again_and_remembers_when_it_was(self):
        n = self.cita()
        agenda.vencidas(HOY.replace(hour=15, minute=50))
        agenda.pospon(n, 60, ahora=HOY.replace(hour=15, minute=51))
        c = self.una(n)
        self.assertEqual((c["dia"], c["hora"], c["movidas"][0]["de"], c["movidas"][0]["a"]), ("2026-12-30", "17:00", "2026-12-30T16:00", "2026-12-30T17:00"))
        self.assertEqual(agenda.vencidas(HOY.replace(hour=16, minute=0)), [])
        self.assertEqual(len(agenda.vencidas(HOY.replace(hour=16, minute=50))), 1)

    def test_an_overdue_one_is_postponed_from_now_and_rings_at_its_hour(self):
        n = self.cita("Entregar planos", hora="14:00", entrega=True)
        agenda.pospon(n, 10, ahora=HOY)
        self.assertEqual(self.una(n)["hora"], "15:10")
        self.assertEqual(agenda.vencidas(HOY.replace(minute=1)), [], "su aviso de siempre caeria ya")
        suena = agenda.vencidas(HOY.replace(minute=10))
        self.assertEqual([x["texto"] for x in suena], ["Ahora: Entregar planos."])
        self.assertEqual(agenda.vencidas(HOY.replace(minute=11)), [], "una vez")

    def test_in_ten_minutes_rings_again_and_does_not_move_it(self):
        n = self.cita()
        agenda.vencidas(HOY.replace(minute=50))
        agenda.recuerda_en(n, None, 10, HOY.replace(minute=50))
        c = self.una(n)
        self.assertEqual((c["hora"], c["movidas"]), ("16:00", []))
        self.assertEqual(agenda.vencidas(HOY.replace(minute=55)), [])
        self.assertEqual(len(agenda.vencidas(HOY.replace(hour=16, minute=0))), 1)

    def test_only_looking_does_not_use_up_a_repeated_reminder(self):
        n = self.cita()
        agenda.recuerda_en(n, None, 10, HOY)
        agenda.vencidas(HOY.replace(minute=11), deja=lambda *_: False)
        self.assertTrue(self.una(n)["suena"])

    def test_of_a_repeated_one_only_that_time_changes(self):
        n = self.cita("Reunión de obra", dia="2026-12-23", hora="10:00", repite="semana")
        agenda.marca(n, "2026-12-23", ahora=HOY)
        agenda.pospon(n, dia="2026-12-30", para="2026-12-31", hora="11:00", ahora=HOY)
        serie, suelta = agenda._todo()["citas"]
        self.assertEqual((serie["salta"], list(serie["hechas"]), serie["hora"]), (["2026-12-30"], ["2026-12-23"], "10:00"))
        self.assertEqual((suelta["dia"], suelta["hora"], suelta["repite"], suelta["hechas"], len(suelta["movidas"])), (MANANA, "11:00", "", {}, 1))
        self.assertNotEqual(serie["uid"], suelta["uid"])

    def test_it_is_not_postponed_to_the_past(self):
        n = self.cita()
        for k in ({"para": "2026-12-29"}, {"hora": "14:00"}, {}):
            with self.assertRaises(Fallo):
                agenda.pospon(n, ahora=HOY, **k)
        self.assertEqual((self.una(n)["hora"], self.una(n)["movidas"]), ("16:00", []))

    def test_a_delivery_is_a_moment_and_clashes_with_nothing(self):
        self.cita()
        self.assertNotIn("coincide", agenda.pon("Entregar planos", "hoy", "16:00", ahora=HOY, entrega=True))
        self.assertIn("entrega a las 16:00", agenda.describe(agenda._todo()["citas"][-1]))

    def test_an_old_agenda_still_reads(self):
        lugar.guarda(lugar.AGENDA, {"siguiente": 2, "citas": [{"id": 1, "titulo": "Vieja", "dia": "2026-12-30", "hora": "16:00", "hechas": "x", "movidas": [1], "suena": "z", "suena_de": 4, "chat": "../x"}]})
        c = self.una(1)
        self.assertEqual((c["entrega"], c["proyecto"], c["chat"], c["hechas"], c["movidas"], c["suena"]), (False, "", "", {}, [], ""))

    def test_deleting_can_be_undone(self):
        n = self.cita()
        agenda.quita(n, ahora=HOY)
        self.assertIsNone(self.una(n))
        agenda.devuelve(n)
        self.assertEqual(self.una(n)["titulo"], "Visita de obra")
        self.assertEqual(agenda._todo()["borradas"], [])


class TareasTests(Caso):
    def test_a_task_moves_with_its_reminder(self):
        tareas.pon("Llamar a Luis", "hoy", hora="14:00", ahora=HOY.replace(hour=9))
        tareas.recuerda(HOY)
        tareas.pospon(1, para="mañana", ahora=HOY)
        t = tareas.una(1)
        self.assertEqual((t["para"], t["hora"], t["aviso"], t["avisada"], t["movidas"][0]["de"]), (MANANA, "14:00", f"{MANANA}T14:00", False, "2026-12-30T14:00"))

    def test_later_today_rings_at_the_new_hour(self):
        tareas.pon("Llamar a Luis", "hoy", hora="14:00", ahora=HOY.replace(hour=9))
        tareas.recuerda(HOY)
        tareas.pospon(1, minutos=60, ahora=HOY)
        self.assertEqual((tareas.una(1)["hora"], tareas.una(1)["aviso"]), ("16:00", "2026-12-30T16:00"))

    def test_a_done_one_or_the_past_is_refused(self):
        tareas.pon("Llamar a Luis", "hoy", ahora=HOY)
        with self.assertRaises(Fallo):
            tareas.pospon(1, para="2026-12-29", ahora=HOY)
        tareas.cambia(1, hecha=True, ahora=HOY)
        with self.assertRaises(Fallo):
            tareas.pospon(1, para="mañana", ahora=HOY)


class FichaTests(Caso):
    def chat(self, dicho="Agéndame la entrega", acciones=()):
        c = trabajos.nuevo(dicho)["id"]
        hoja.suma(c, {"turno": "tu_1", "dicho": dicho, "ev": [*({"t": "accion", "ve": v, "ok": True} for v in acciones), {"t": "texto", "d": "Apuntada."}]})
        return c

    def test_what_is_asked_in_a_chat_leads_back_to_it(self):
        proyectos.pon("Torre Norte", codigo="ID-014")
        c = self.chat()
        trabajos.haz({"hace": "mueve", "id": c, "carpeta": trabajos.carpeta_nueva("ID-014 Torre Norte", 1)})
        with hilo.dentro(c):
            self.herramienta("apuntar_cita", titulo="Entregar planos", dia="2030-01-07", hora="16:00", entrega=True)
            self.herramienta("apuntar_tarea", texto="Revisar cotas")
        f = balance.ficha("cita", 1)
        self.assertEqual((f["trabajo"]["id"], f["trabajo"]["avance"], f["proyecto"]["nombre"], f["proyecto"]["n"], f["entrega"]), (c, "Apuntada.", "ID-014 TORRE NORTE", 1, True))
        self.assertEqual(balance.ficha("tarea", 1)["trabajo"]["id"], c)

    def test_one_from_before_is_found_by_what_was_done_in_its_chat(self):
        n = self.cita("Entregar planos")
        c = self.chat(acciones=[f"cambiar la cita n.º {n}"])
        self.chat("Otra cosa", acciones=[f"cambiar la cita n.º {n}9"])
        self.assertEqual(balance.ficha("cita", n, ahora=HOY)["trabajo"]["id"], c)
        self.chat("Y otra", acciones=["apuntar cita · Entregar planos"])
        self.assertIsNone(balance.ficha("cita", n, ahora=HOY)["trabajo"], "si son dos, no se adivina")

    def test_a_chat_of_another_device_is_said_and_not_opened(self):
        n = self.cita(chat="t_0123456789ab")
        self.assertEqual(balance.ficha("cita", n, ahora=HOY)["trabajo"]["id"], "")

    def test_the_clicks(self):
        n = self.cita()
        pide = lambda **k: balance.desde_ventana({"clase": "cita", "n": n, "dia": "2026-12-30", **k}, HOY)
        self.assertEqual(pide(que="pospon", como="manana")["ficha"]["dia"], MANANA)
        self.assertEqual(pide(que="pospon", como="otro", para="2027-01-04", hora="9:30", dia=MANANA)["ficha"]["pasos"][-1], "De mañana a las 16:00 a lun 4 a las 09:30")
        self.assertEqual(pide(que="cambia", lo={"titulo": "Visita", "lugar": "Talca", "notas": "Casco", "entrega": True, "avisa": 30, "hora": "10:00"}, dia="2027-01-04")["ficha"]["lugar"], "Talca")
        self.assertTrue(pide(que="hecha", dia="2027-01-04")["ficha"]["hecha"])
        self.assertTrue(pide(que="quita")["quitada"])
        self.assertEqual(pide(que="devuelve", dia="2027-01-04")["ficha"]["titulo"], "Visita")
        for malo in ({"que": "x"}, {"que": "pospon", "como": "nunca"}, {"que": "ver", "n": "1"}, {"que": "ver", "clase": "correo"}):
            with self.assertRaises(Fallo):
                pide(**{"dia": "2027-01-04", **malo})

    def test_moving_one_time_of_a_series_closes_its_card(self):
        n = self.cita(repite="semana")
        r = balance.desde_ventana({"que": "pospon", "clase": "cita", "n": n, "dia": "2026-12-30", "como": "manana"}, HOY)
        self.assertIn("postergada", r["dice"])
        self.assertEqual(len(agenda._todo()["citas"]), 2)

    def test_which_reminders_still_make_sense(self):
        a, b = self.cita(), self.cita("Otra", hora="17:00")
        agenda.marca(a, ahora=HOY)
        son = [{"clase": "cita", "n": a, "dia": "2026-12-30"}, {"clase": "cita", "n": b, "dia": "2026-12-30"}, {"clase": "cita", "n": 99, "dia": "2026-12-30"}, {"clase": "tarea", "n": 5}, {"clase": "cita", "n": b, "dia": "z"}]
        self.assertEqual(balance.desde_ventana({"que": "siguen", "son": son}, HOY)["siguen"], [False, True, False, False, False])

    def test_renaming_a_project_renames_it_in_the_agenda(self):
        proyectos.pon("Torre Norte")
        n = self.cita(proyecto="Torre Norte")
        proyectos.cambia("Torre Norte", nombre="Torre Sur")
        self.assertEqual(self.una(n)["proyecto"], "Torre Sur")


class CuentaTests(Caso):
    def lleno(self):
        self.cita("Entregar memoria", hora="12:00", entrega=True)               # sin hacer
        self.cita("Reunión", hora="10:00")                                      # paso, y no se sabe
        self.cita("Visita", hora="18:00")                                       # por delante
        agenda.marca(self.cita("Llamada", hora="11:00"), ahora=HOY)              # cumplida
        agenda.pospon(self.cita("Dentista", hora="17:00", personal=True), para="mañana", ahora=HOY)
        self.cita("Cumpleaños de Ana", hora=None)                               # no se cumple
        tareas.pon("Mandar acta", "2026-12-29", ahora=HOY)
        tareas.pon("Pedir precios", "hoy", ahora=HOY)
        tareas.pon("Revisar cotas", "hoy", ahora=HOY)
        tareas.cambia(3, hecha=True, ahora=HOY)

    def nombres(self, b):
        return {k: [x["titulo"] for x in b[k]] for k in ("cumplido", "sin_hacer", "sin_marcar", "postergado", "queda")}

    def test_each_thing_falls_in_one_place(self):
        self.lleno()
        b = balance.cuenta("dia", None, HOY)
        self.assertEqual(self.nombres(b), {"cumplido": ["Llamada", "Revisar cotas"], "sin_hacer": ["Entregar memoria"], "sin_marcar": ["Reunión"],
                                           "postergado": ["Dentista"], "queda": ["Visita", "Pedir precios"]})
        self.assertEqual((b["atrasadas"], b["postergado"][0]["a"]), (1, "mañana a las 17:00"))
        self.assertIn("2 cosas cumplidas. 1 postergada: «Dentista». 1 sin hacer: «Entregar memoria».", b["dice"])

    def test_the_week_counts_day_by_day_and_what_moved_inside_it_is_still_ahead(self):
        self.lleno()
        b = balance.cuenta("semana", None, HOY)
        self.assertEqual((b["desde"], b["hasta"], len(b["dias"])), ("2026-12-28", "2027-01-03", 7))
        self.assertEqual(self.nombres(b)["sin_hacer"], ["Mandar acta", "Entregar memoria"])
        self.assertEqual((self.nombres(b)["postergado"], "Dentista" in self.nombres(b)["queda"]), ([], True))
        self.assertEqual([(d["corto"], d["cumplido"], d["sin_hacer"]) for d in b["dias"][:3]], [("lun", 0, 0), ("mar", 0, 1), ("mié", 2, 1)])

    def test_done_ahead_of_time_counts_the_day_it_was_done(self):
        n = self.cita("Entregar planos", dia="2027-01-04", hora="12:00", entrega=True)
        agenda.marca(n, ahora=HOY)
        self.assertEqual(self.nombres(balance.cuenta("dia", None, HOY))["cumplido"], ["Entregar planos"])
        self.assertEqual(self.nombres(balance.cuenta("dia", "2027-01-04", HOY))["cumplido"], [])

    def test_an_empty_day_says_so(self):
        self.assertIn("nada apuntado", balance.cuenta("dia", None, HOY)["dice"])


class CierreTests(Caso):
    TARDE = HOY.replace(hour=18, minute=30)

    def toca(self, ahora):
        return [x for x in iniciativa.toca(ahora, mira=True) if x["clase"] == "balance"]

    def test_once_at_the_end_of_the_day(self):
        self.cita("Entregar memoria", hora="12:00", entrega=True)
        self.assertEqual(self.toca(self.TARDE - dt.timedelta(minutes=1)), [])
        uno = self.toca(self.TARDE)
        self.assertEqual((uno[0]["balance"]["tramo"], len(uno[0]["balance"]["sin_hacer"])), ("dia", 1))
        self.assertEqual(self.toca(self.TARDE + dt.timedelta(minutes=5)), [])

    def test_the_last_of_the_days_tells_the_week(self):
        self.cita("Entregar memoria", hora="12:00", entrega=True)
        self.assertEqual(self.toca(self.TARDE + dt.timedelta(days=2))[0]["balance"]["tramo"], "semana")

    def test_nothing_to_tell_off_or_too_late_is_silence(self):
        self.assertEqual(self.toca(self.TARDE), [])
        self.cita("Entregar memoria", dia=MANANA, hora="12:00", entrega=True)
        otro = self.TARDE + dt.timedelta(days=1)
        self.assertEqual(self.toca(otro + dt.timedelta(seconds=iniciativa.CIERRA + 60)), [])
        iniciativa.cambia(cierre=False, ahora=HOY)
        self.assertEqual(self.toca(otro), [])

    def test_one_that_was_not_seen_is_made_again_the_same_day_and_dropped_the_next(self):
        self.cita("Entregar memoria", hora="12:00", entrega=True)
        dato = self.toca(self.TARDE)[0]
        agenda.marca(1, ahora=self.TARDE)
        self.assertEqual(len(recados.AHORA["balance"](None, dato, self.TARDE, self.TARDE + dt.timedelta(hours=1))["balance"]["cumplido"]), 1)
        self.assertIsNone(recados.AHORA["balance"](None, dato, self.TARDE, self.TARDE + dt.timedelta(days=1)))


class LoQueHaceLivTests(Caso):
    def test_said_out_loud(self):
        self.herramienta("apuntar_cita", titulo="Entregar planos", dia="2030-01-07", hora="16:00")
        self.assertIn("completada", self.herramienta("cambiar_cita", numero=1, hecha=True))
        self.herramienta("cambiar_cita", numero=1, hecha=False)
        self.assertIn("postergada", self.herramienta("cambiar_cita", numero=1, dia="2030-01-08", postergada=True))
        self.herramienta("cambiar_cita", numero=1, hora="17:00")
        self.assertEqual((self.una(1)["dia"], self.una(1)["hora"], len(self.una(1)["movidas"])), ("2030-01-08", "17:00", 1), "corregir una hora no es postergar")
        self.herramienta("apuntar_tarea", texto="Llamar", para="2030-01-07")
        self.assertIn("Postergada", self.herramienta("cambiar_tarea", numero=1, para="2030-01-09", postergada=True))
        self.assertIn("BALANCE", self.herramienta("agenda", balance="semana", desde="2030-01-07"))

    def test_the_phone_buttons_answer_an_appointment(self):
        n = self.cita()
        va = {"cita": n, "dia": "2026-12-30", "dicho": "En 10 minutos: x."}
        self.assertEqual(empuja._botones(va), ["hecha", "luego"])
        sale = lambda cual: {"id": cual, "titulo": "x", "texto": "x", "va": va, "t": 1.0}
        with mock.patch.object(empuja, "_todo", lambda: {"salidos": [sale("a"), sale("b")], "cola": [], "hechos": [], "noche": False}), mock.patch.object(empuja, "_guarda"), \
                mock.patch.object(empuja, "_visto"):
            empuja.contesta("a", "luego")
            self.assertTrue(self.una(n)["suena"])
            empuja.contesta("b", "hecha")
            self.assertEqual(list(self.una(n)["hechas"]), ["2026-12-30"])
            self.assertEqual(empuja.abre("b")["que"], "cita")


if __name__ == "__main__":
    unittest.main()
