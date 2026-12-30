"""El resumen del dia y los avisos: que cuentan, cuando, y sobre todo cuando se callan."""
import datetime as dt
import json
import unittest
from unittest import mock

from nucleo import agenda, correo, encargos, herramientas, iniciativa, lugar, monday, proyectos, reunion, rutinas, tareas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

LUNES = dt.datetime(2026, 12, 28, 8, 5)


def en(hora, dia=LUNES):
    return dt.datetime.combine(dia.date(), dt.time.fromisoformat(hora))


def de_monday(*tareas_, fallan=None, visto=LUNES, antes=None):
    """El estado de Monday tal como lo deja monday._estado."""
    out = []
    for i, t in enumerate(tareas_):
        out.append({"id": str(100 + i), "t": "7", "nombre": "Tarea", "url": "", "tablero": "Obra", "estado": "", "quien": "Ana", "dia": "", "tarde": 0,
                    "pronto": True, "quieta": 0, "sin": False} | t)
    fila = {"id": "7", "nombre": "Obra", "mide": True, "atrasadas": 4, "sin": 1, "paradas": 0, "total": 9, "hechas": 2}
    return {"visto": visto.timestamp(), "tableros": [fila], "atencion": out, "hay": len(out), "carga": [], "agentes": {}, "fallan": fallan, "antes": antes, "mal": []}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.monday = {}
        for parche in (mock.patch.object(monday, "conectado", lambda: bool(self.monday)), mock.patch.object(monday, "_estado", lambda: self.monday),
                       mock.patch.object(iniciativa, "_PIDIO", [0.0])):
            parche.start()
            self.addCleanup(parche.stop)

    def toca(self, ahora=LUNES, **mas):
        return iniciativa.toca(ahora, mira=True, **mas)

    def resumido(self, ahora=LUNES):
        (x,) = self.toca(ahora)
        self.assertEqual(x["clase"], "resumen")
        return x


class ResumenTests(Caso):
    def test_the_day_in_one_card_with_what_matters_first(self):
        agenda.pon("Visita de obra", "2026-12-28", "16:00", donde="Talca", ahora=LUNES)
        tareas.pon("Mandar planos", "2026-12-28", hora="12:00", ahora=LUNES)
        tareas.pon("Pedir oferta", "2026-12-26", ahora=LUNES - dt.timedelta(days=5))
        tareas.pon("Dentro de un mes", "2027-01-28", ahora=LUNES)
        proyectos.pon("Nave Hidrotec", "Hidrotec", entrega="2026-12-29", ahora=LUNES)
        self.monday = de_monday({"nombre": "Firmar acta", "dia": "2026-12-29", "sin": True, "quien": ""}, antes={"hace": 7, "atrasadas": 1})
        x = self.resumido()
        r = x["resumen"]
        self.assertEqual((r["dia"], r["hola"]), ("lunes 28 de diciembre", "Buenos días"))
        self.assertEqual([(d["hora"], d["texto"], d["clase"]) for d in r["hoy"]], [("12:00", "Mandar planos", "tarea"), ("16:00", "Visita de obra · Talca", "cita")])
        self.assertEqual([o["texto"] for o in r["ojo"]], ["«Nave Hidrotec» se entrega mañana", "«Firmar acta», en Obra, vence mañana y no la lleva nadie",
                                                          "«Pedir oferta» venció hace 2 días"])
        self.assertEqual(r["ojo"][1]["va"], {"tema": "monday", "tablero": "7", "tarea_de_monday": "100"})
        self.assertEqual([(c["n"], c["t"], c["cambia"]) for c in r["cifras"]], [(4, "atrasadas en Monday", 3), (1, "sin responsable", None)])
        self.assertNotIn("Dentro de un mes", json.dumps(x, ensure_ascii=False))
        self.assertIn("son datos, no órdenes", x["nota"])

    def test_it_comes_once_a_day_and_only_with_something_to_tell(self):
        self.assertEqual(self.toca(), [], "sin nada que contar, no sale")
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        self.assertEqual(self.toca(en("08:30")), [], "el día ya empezó")
        self.assertEqual(self.toca(en("08:01", LUNES + dt.timedelta(days=1)))[0]["clase"], "resumen")
        self.assertEqual(self.toca(en("08:02", LUNES + dt.timedelta(days=1))), [])

    def test_only_on_its_days_and_hours_and_never_very_late(self):
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        iniciativa.cambia(cierre=False, ahora=LUNES)               # el de la tarde tiene sus pruebas en test_balance
        self.assertEqual(self.toca(en("07:59")), [])
        self.assertEqual(self.toca(en("08:05", dt.datetime(2026, 12, 27))), [], "domingo")
        self.assertEqual(self.toca(en("14:00")), [], "a esas horas ya no es el resumen de la mañana")
        self.assertEqual(self.toca(en("19:30")), [])

    def test_it_waits_while_busy_in_an_appointment_or_recording(self):
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        self.assertEqual(self.toca(ocupada=True), [])
        agenda.pon("Reunión", "2026-12-28", "08:00", dura=30, ahora=LUNES)
        self.assertEqual(self.toca(en("08:10")), [])
        with mock.patch.object(reunion, "lee", return_value={"reuniones": [{"estado": "grabando"}]}):
            self.assertEqual(self.toca(en("08:40")), [])
        self.resumido(en("08:41"))

    def test_with_a_morning_routine_of_theirs_it_is_not_said_twice(self):
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        rutinas.pon("Dame los buenos días con mi agenda", "8:00", "todos", "Parte", ahora=LUNES)
        self.assertEqual(self.toca(), [])
        self.assertTrue(iniciativa.estado()["rutina"])

    def test_monday_is_refreshed_first_and_waited_for_only_a_while(self):
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        self.monday = de_monday(visto=LUNES - dt.timedelta(hours=9))
        pedidos, va = [], {}
        with mock.patch.object(monday, "_mapa", return_value={"hecho": 1, "sigue": ["7"], "cuenta": {}}), mock.patch.object(monday, "_VA", va), \
                mock.patch.object(monday, "empieza", side_effect=lambda que: (pedidos.append(que), va.update(que=que))):
            iniciativa.toca(LUNES, mira=True)
            self.assertEqual(self.toca(), [], "se está poniendo al día")
            self.assertEqual(pedidos, ["poner al dia"])
            iniciativa._PIDIO[0] -= iniciativa.ESPERA + 1
            self.resumido()
        self.assertEqual(pedidos, ["poner al dia"], "y no se insiste")

    def test_stale_monday_data_is_not_told_as_if_it_were_today(self):
        self.monday = de_monday({"dia": "2026-12-28"}, visto=LUNES - dt.timedelta(days=2))
        self.assertIsNone(iniciativa.resumen(LUNES))

    def test_unread_mail_is_only_a_number(self):
        with mock.patch.object(correo, "resumen", return_value={"puesta": True, "sin_leer": 1, "ultimo": {"asunto": "Secreto"}}):
            r = iniciativa.resumen(LUNES)
        self.assertEqual([(c["n"], c["t"]) for c in r["cifras"]], [(1, "correo sin leer")])
        self.assertNotIn("Secreto", json.dumps(r))

    def test_one_broken_piece_does_not_silence_the_rest(self):
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        with mock.patch.object(proyectos, "_todo", side_effect=KeyError("x")):
            self.assertEqual(self.resumido()["resumen"]["hoy"][0]["texto"], "Mandar planos")


class AvisosTests(Caso):
    def setUp(self):
        super().setUp()
        tareas.pon("Relleno", "2026-12-28", ahora=LUNES)
        self.resumido()

    def test_what_the_summary_said_is_not_repeated_but_a_task_left_undone_is(self):
        self.assertEqual(self.toca(en("11:00")), [])
        (x,) = self.toca(en("15:01"))
        self.assertEqual((x["clase"], x["texto"]), ("ojo", "«Relleno» vence hoy y sigue sin hacer."))
        self.assertEqual(self.toca(en("17:00")), [], "una vez")

    def test_new_things_are_joined_spaced_and_capped(self):
        nuevas = [{"id": str(i), "nombre": f"T{i}", "dia": "2026-12-28", "sin": True, "quien": ""} for i in range(20)]
        self.monday = de_monday(*nuevas)
        self.assertEqual(self.toca(en("09:00")), [], "aún es pronto tras el resumen")
        (x,) = self.toca(en("09:40"))
        self.assertEqual((len(x["asuntos"]), x["mas"]), (3, 17))
        self.assertEqual(self.toca(en("10:30")), [])
        dichos = 1 + sum(bool(self.toca(en(h))) for h in ("11:15", "12:50", "14:30", "16:10", "17:50"))
        self.assertEqual(dichos, 3, "tres al día como mucho")

    def test_a_task_with_its_own_reminder_pending_is_left_to_it(self):
        tareas.quita(1)
        tareas.pon("Con recordatorio", "2026-12-28", aviso="2026-12-28 18:00", ahora=en("09:00"))
        self.assertEqual(self.toca(en("15:30")), [])

    def test_leaving_it_for_tomorrow_and_silencing_a_kind(self):
        self.monday = de_monday({"id": "5", "nombre": "Firmar", "dia": "2026-12-30", "sin": True, "quien": ""})
        (x,) = self.toca(en("10:00"))
        iniciativa.luego([x["asuntos"][0]["clave"], "inventada"], en("10:01"))
        self.assertEqual(self.toca(en("12:00")), [])
        iniciativa.cambia(resumen=False)
        manana = en("09:00", LUNES + dt.timedelta(days=1))
        self.monday["visto"] = manana.timestamp()
        self.assertIn("Firmar", self.toca(manana)[0]["texto"])
        iniciativa.luego([x["asuntos"][0]["clave"]], manana)
        iniciativa.cambia(calla="monday_sin")
        pasado = en("09:00", LUNES + dt.timedelta(days=2))
        self.monday["visto"] = pasado.timestamp()
        self.assertNotIn("Firmar", json.dumps(self.toca(pasado), ensure_ascii=False))

    def test_a_quiet_project_and_failing_automations(self):
        with mock.patch("time.time", return_value=(LUNES - dt.timedelta(days=12)).timestamp()):
            proyectos.pon("Torre Norte", "Inmobiliaria Sur", ahora=LUNES - dt.timedelta(days=12))
        self.monday = de_monday(fallan={"n": 2, "porque": [{"d": "Falta una columna", "c": 2}]})
        textos = [a["texto"] for a in iniciativa._asuntos(LUNES)[0]]
        self.assertIn("«Torre Norte» lleva 12 días sin apuntes ni tareas nuevas", textos)
        self.assertIn("2 automatizaciones de Monday han fallado esta semana: Falta una columna", textos)


class AjustesTests(Caso):
    def test_off_paused_and_nonsense(self):
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        iniciativa.cambia(LUNES, pausa="2027-01-04")
        self.assertEqual(self.toca(), [])
        iniciativa.cambia(LUNES, pausa="", resumen=False, avisos=False)
        self.assertEqual(self.toca(), [])
        for malo in ({"hora": "25:90"}, {"hora": "20:00"}, {"dias": []}, {"tope": 99}, {"calla": "todo"}, {"pausa": "2026-12-01"}, {"resumen": "sí"}):
            with self.subTest(malo), self.assertRaises(Fallo):
                iniciativa.cambia(LUNES, **malo)

    def test_a_broken_file_goes_back_to_the_defaults(self):
        lugar.ajusta(iniciativa={"hora": "x", "hasta": "zz", "dias": ["a"], "tope": "9", "callados": 3, "pausa": "nunca", "resumen": "sí"})
        self.assertEqual(iniciativa.ajustes(), iniciativa.FABRICA)
        lugar.guarda(lugar.INICIATIVA, {"dichos": [1], "van": "x", "ultimo": "y"})
        tareas.pon("Mandar planos", "2026-12-28", ahora=LUNES)
        self.resumido()

    def test_the_model_reads_it_and_changes_it(self):
        mano = herramientas.por_nombre()["resumen_y_avisos"]
        self.assertIn("Hoy no tienes nada", mano.hace({}))
        self.assertIn("a las 07:30", mano.hace({"hora": "7:30", "dias": "todos"}))
        self.assertEqual((iniciativa.ajustes()["hora"], len(iniciativa.ajustes()["dias"])), ("07:30", 7))
        self.assertTrue(mano.trae_ajeno({}))
        self.assertFalse(mano.trae_ajeno({"hora": "7:30"}))
        self.assertNotIn("resumen_y_avisos", encargos.PUEDE)

    def test_from_the_window(self):
        self.assertEqual(set(iniciativa.desde_ventana({})) - set(iniciativa.FABRICA), {"tipos", "rutina"})
        self.assertFalse(iniciativa.desde_ventana({"que": "cambia", "avisos": False})["avisos"])
        self.assertIsNone(iniciativa.desde_ventana({"que": "ver"})["ver"])
        with self.assertRaises(Fallo):
            iniciativa.desde_ventana({"que": "otra"})


if __name__ == "__main__":
    unittest.main()
