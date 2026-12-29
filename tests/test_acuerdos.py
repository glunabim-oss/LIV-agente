"""Un acta la escribe una maquina: es una propuesta. Cada acuerdo y cada pendiente se aprueba por separado.

Lo que se vigila: que sin aprobar no sale ninguna tarea; que lo aprobado es lo que se estaba viendo; que corregir un punto lo
devuelve a revision y, al aprobarlo, cambia su tarea y no crea otra; que lo que la persona cambio en su tarea no se pisa; que
rehacer el acta reconoce lo de antes sin duplicar ni perder nada aprobado; y que quitar algo del acta no borra nada solo.
"""
import datetime as dt
import json
from unittest import mock

from nucleo import acuerdos, agente, aprueba_acta, copia, herramientas, lugar, permiso, por_acabar, proyectos, reunion, reuniones, reuniones_vista, tareas
from tests.apoyo import respuesta
from tests.test_reuniones import AHORA, T, U, Base, acta

PENDIENTES = [{"que": "Mandar los planos de cubierta", "quien": "Luis", "cuando": "2027-01-05", "minuto": "00:00:16"},
              {"que": "Pedir la grúa", "quien": "", "cuando": ""}]
PUNTOS = {"acuerdos": ["La enfriadora se recibe el 15 de enero.", "Se repite la prueba de presión."], "pendientes": PENDIENTES}


class Actas(Base):
    def setUp(self):
        super().setUp()
        dia = acuerdos._dia                       # el año solo se dice si no es este: aqui, siempre 2027
        parche = mock.patch.object(acuerdos, "_dia", lambda cuando, _hoy: dia(cuando, dt.date(2027, 1, 1)))
        parche.start()
        self.addCleanup(parche.stop)
        self.p = self.hospital()
        self.claude(*acta(**PUNTOS))
        self.n = self.graba()
        self.espera(self.n)

    def pide(self, **dato):
        return reuniones.desde_ventana(dato)

    def ficha(self):
        return self.pide(elige=self.n)["ficha"]

    def punto(self, lista, i):
        a = self.ficha()["acta"]
        return a["puntos"][lista][i]

    def hace(self, lista, i, que="aprueba"):
        p = self.punto(lista, i)
        return self.pide(punto=self.n, uid=p["uid"], sena=p["sena"], hace=que)

    def aprueba_todo(self):
        return self.pide(aprueba=self.n, sena=self.ficha()["acta"]["sena"])

    def tareas(self):
        return [(tareas.que(t), t["para"], t["proyecto"]) for t in tareas._todo()["tareas"]]

    def rehace(self, **cambios):
        self.claude(*acta(**{**PUNTOS, **cambios}))
        self.pide(redacta=self.n)
        self.espera(self.n)
        return self.ficha()["acta"]


class ApproveTests(Actas):
    def test_nothing_becomes_a_task_until_it_is_approved(self):
        f = self.ficha()
        self.assertEqual([p["estado"] for lista in f["acta"]["puntos"].values() for p in lista], ["revisar"] * 4)
        self.assertEqual((self.tareas(), f["por_anotar"], aprueba_acta.de_proyecto(self.p, AHORA.date())), ([], 0, []))
        self.falla("ACUERDO_SIN_APROBAR", self.pide, bitacora=self.n)

    def test_one_point_alone_goes_to_its_project_with_who_and_when(self):
        d = self.hace("pendientes", 0)
        self.assertEqual((d["aprobados"], d["nuevas"], d["ficha"]["aprobada"]), (1, 1, False))
        self.assertEqual(self.tareas(), [("Mandar los planos de cubierta (Luis)", "2027-01-05", "Hospital de Talca")])
        self.assertEqual([(p["estado"], p["como"], p["hara"]) for p in d["ficha"]["acta"]["puntos"]["pendientes"]], [("aprobado", "va", ""), ("revisar", "", "nueva")])
        self.hace("acuerdos", 0)
        hay = aprueba_acta.de_proyecto(self.p, dt.date(2027, 1, 6))
        self.assertEqual([(a["que"], a["quien"], a["dia"], a["tarde"]) for a in hay],
                         [("La enfriadora se recibe el 15 de enero.", "", "", False), ("Mandar los planos de cubierta", "Luis", "mar 5 ene", True)])

    def test_approving_the_minutes_approves_what_is_shown_and_only_once(self):
        d = self.aprueba_todo()
        self.assertEqual((d["aprobados"], d["nuevas"], d["ficha"]["aprobada"]), (4, 2, True))
        self.assertEqual(self.aprueba_todo()["aprobados"], 0)
        self.assertEqual(len(self.tareas()), 2)

    def test_what_is_approved_is_what_was_being_seen(self):
        p, toda = self.punto("pendientes", 0), self.ficha()["acta"]["sena"]
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-02-01")
        self.falla("ACUERDO_CAMBIADO", self.pide, punto=self.n, uid=p["uid"], sena=p["sena"], hace="aprueba")
        self.falla("ACUERDO_CAMBIADO", self.pide, aprueba=self.n, sena=toda)
        self.falla("ACUERDO_CAMBIADO", self.pide, punto=self.n, uid="otro", hace="aprueba")
        self.assertEqual(self.tareas(), [])

    def test_a_misplaced_click_can_be_taken_back_without_losing_or_doubling_the_task(self):
        self.hace("pendientes", 1)
        d = self.hace("pendientes", 1, "revisa")
        self.assertEqual(d["ficha"]["acta"]["puntos"]["pendientes"][1]["estado"], "revisar")
        self.hace("pendientes", 1)
        self.assertEqual(len(self.tareas()), 1)

    def test_if_the_list_is_full_what_did_go_in_is_kept(self):
        with mock.patch.object(tareas, "TOPE", 1):
            self.falla("TAREAS_LLENO", self.aprueba_todo)
        f = self.ficha()
        self.assertEqual([p["estado"] for p in f["acta"]["puntos"]["pendientes"]], ["aprobado", "revisar"])
        self.assertFalse(f["aprobada"])
        self.assertEqual(self.aprueba_todo()["nuevas"], 1)
        self.assertEqual(len(self.tareas()), 2)

    def test_a_crash_between_the_task_and_the_note_is_finished_later_and_does_not_double_it(self):
        p = self.punto("pendientes", 1)
        with mock.patch.object(acuerdos, "guarda", side_effect=OSError):
            self.falla("POR_ACABAR", self.pide, punto=self.n, uid=p["uid"], sena=p["sena"], hace="aprueba")
            self.assertEqual(len(self.tareas()), 1)
            self.assertEqual(self.punto("pendientes", 1)["estado"], "revisar")
        self.assertEqual((self.punto("pendientes", 1)["estado"], self.punto("pendientes", 1)["como"]), ("aprobado", "va"))
        self.assertEqual((len(self.tareas()), por_acabar.de("")), (1, []))

    def test_a_deleted_task_is_not_put_back_alone(self):
        self.aprueba_todo()
        tareas.quita(tareas._todo()["tareas"][1]["id"])
        self.assertEqual(self.punto("pendientes", 1)["como"], "fuera")
        self.aprueba_todo()
        self.assertEqual(len(self.tareas()), 1)
        self.hace("pendientes", 1, "otra")
        self.assertEqual(len(self.tareas()), 2)
        self.falla("ACUERDO_CON_TAREA", self.hace, "pendientes", 1, "otra")


class CorrectTests(Actas):
    def setUp(self):
        super().setUp()
        self.aprueba_todo()

    def test_a_corrected_point_goes_back_to_review_and_the_rest_stays(self):
        a = self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")["ficha"]["acta"]
        self.assertEqual([p["estado"] for p in a["puntos"]["pendientes"] + a["puntos"]["acuerdos"]], ["revisar", "aprobado", "aprobado", "aprobado"])
        p = a["puntos"]["pendientes"][0]
        self.assertEqual((p["antes"], p["hara"]), ("mar 5 ene", "cambia"))
        self.assertEqual(self.tareas()[0][1], "2027-01-05", "la tarea no se toca hasta que se aprueba")
        self.assertEqual(self.hace("pendientes", 0)["cambiadas"], 1)
        self.assertEqual((self.tareas()[0], len(self.tareas())), (("Mandar los planos de cubierta (Luis)", "2027-01-08", "Hospital de Talca"), 2))

    def test_what_it_says_and_who_does_it_reach_the_task_whole(self):
        self.pide(corrige=self.n, parte="pendientes", i=0, quien="Marta Gil")
        self.pide(corrige=self.n, parte="pendientes", i=0, texto="Mandar los planos de cubierta y de sala")
        self.hace("pendientes", 0)
        t = tareas._todo()["tareas"][0]
        self.assertEqual((t["texto"], t["nota"]), ("P-14 Hospital de Talca", "Mandar los planos de cubierta y de sala (Marta Gil)"))

    def test_putting_back_what_was_approved_needs_no_click(self):
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        a = self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-05")["ficha"]["acta"]
        self.assertEqual(a["puntos"]["pendientes"][0]["estado"], "aprobado")

    def test_what_the_person_changed_in_the_task_is_not_overwritten(self):
        n = tareas._todo()["tareas"][0]["id"]
        tareas.cambia(n, para="2027-01-20")
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        p = self.punto("pendientes", 0)
        self.assertEqual((p["hara"], p["choca"]), ("choque", [{"que": "Para cuándo", "tuya": "mié 20 ene", "acta": "vie 8 ene"}]))
        d = self.aprueba_todo()
        self.assertEqual((d["chocan"], d["ficha"]["aprobada"], self.tareas()[0][1]), (1, False, "2027-01-20"))
        self.hace("pendientes", 0, "tarea")
        self.assertEqual([a["dia"] for a in aprueba_acta.de_proyecto(self.p, AHORA.date()) if a["quien"]], ["mié 20 ene"], "en su proyecto, la fecha que puso la persona")
        self.assertEqual((self.tareas()[0][1], self.punto("pendientes", 0)["estado"]), ("2027-01-20", "aprobado"))
        # Y otra correccion despues vuelve a preguntar solo si cambia algo que choque.
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-09")
        self.hace("pendientes", 0)
        self.assertEqual(self.tareas()[0][1], "2027-01-09")

    def test_or_the_minutes_win_if_the_person_says_so(self):
        n = tareas._todo()["tareas"][0]["id"]
        tareas.cambia(n, para="2027-01-20")
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        self.hace("pendientes", 0, "acta")
        self.assertEqual(self.tareas()[0][1], "2027-01-08")

    def test_a_change_in_another_field_does_not_clash(self):
        n = tareas._todo()["tareas"][0]["id"]
        tareas.cambia(n, para="2027-01-20", prioridad="alta")
        self.pide(corrige=self.n, parte="pendientes", i=0, quien="Marta Gil")
        self.assertEqual(self.punto("pendientes", 0)["hara"], "cambia")
        self.hace("pendientes", 0)
        t = tareas.una(n)
        self.assertEqual((tareas.que(t), t["para"], t["prioridad"]), ("Mandar los planos de cubierta (Marta Gil)", "2027-01-20", "alta"))

    def test_a_done_task_stays_done(self):
        n = tareas._todo()["tareas"][0]["id"]
        tareas.cambia(n, hecha=True)
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        self.hace("pendientes", 0)
        t = tareas.una(n)
        self.assertEqual((t["hecha"], t["para"], len(self.tareas())), (True, "2027-01-05", 2))

    def test_the_correction_goes_to_the_point_that_was_being_written(self):
        uid = self.punto("pendientes", 1)["uid"]
        self.pide(corrige=self.n, parte="pendientes", i=0, texto="")
        a = self.pide(corrige=self.n, parte="pendientes", i=1, uid=uid, texto="Pedir la grúa grande")["ficha"]["acta"]
        self.assertEqual([p["que"] for p in a["pendientes"]], ["Pedir la grúa grande"])
        self.falla("REUNION_ARREGLO", self.pide, corrige=self.n, parte="pendientes", i=0, uid="no", texto="x")

    def test_taking_a_point_out_asks_about_its_task(self):
        a = self.pide(corrige=self.n, parte="pendientes", i=1, texto="")["ficha"]["acta"]
        self.assertEqual([(s["que"], s["motivo"], s["como"]) for s in a["sueltos"]], [("Pedir la grúa", "quitado", "va")])
        self.assertEqual(len(self.tareas()), 2, "no se borra sola")
        a = self.pide(punto=self.n, uid=a["sueltos"][0]["uid"], hace="quita_tarea")["ficha"]["acta"]
        self.assertEqual((a["sueltos"], len(self.tareas())), ([], 1))

    def test_a_task_the_person_touched_or_did_is_kept_and_said(self):
        uno, dos = tareas._todo()["tareas"]
        tareas.cambia(uno["id"], hecha=True)
        tareas.cambia(dos["id"], para="2027-03-01")
        self.pide(corrige=self.n, parte="pendientes", i=0, texto="")
        a = self.pide(corrige=self.n, parte="pendientes", i=0, texto="")["ficha"]["acta"]
        self.assertEqual([s["como"] for s in a["sueltos"]], ["hecha", "tuya"])
        for s in a["sueltos"]:
            self.falla("ACUERDO_TAREA_TUYA", self.pide, punto=self.n, uid=s["uid"], hace="quita_tarea")
            self.pide(punto=self.n, uid=s["uid"], hace="deja")
        self.assertEqual((self.ficha()["acta"]["sueltos"], len(self.tareas())), ([], 2))

    def test_the_tasks_follow_the_meeting_to_its_project_unless_moved(self):
        otro = 2
        proyectos.pon("Nave Hidrotec", codigo="P-20")
        tareas.cambia(tareas._todo()["tareas"][1]["id"], proyecto="")
        self.pide(cambia=self.n, proyecto=otro)
        self.assertEqual(self.tareas(), [("Mandar los planos de cubierta (Luis)", "2027-01-05", "Nave Hidrotec"), ("Pedir la grúa", "", "")])
        self.assertEqual(self.punto("pendientes", 0)["hara"], "")

    def test_the_log_takes_only_what_is_approved_and_each_thing_once(self):
        self.pide(corrige=self.n, parte="acuerdos", i=1, texto="Se repite la prueba el lunes.")
        self.assertTrue(self.pide(bitacora=self.n)["ficha"]["bitacora"])
        self.hace("acuerdos", 1)
        self.assertEqual(self.ficha()["por_anotar"], 1)
        self.pide(bitacora=self.n)
        self.pide(bitacora=self.n)
        notas = [a["texto"] for a in proyectos._todo()["proyectos"][0]["bitacora"]]
        self.assertEqual([x.split("Acuerdos: ")[1] for x in notas], ["La enfriadora se recibe el 15 de enero.", "Se repite la prueba el lunes."])


class RedoTests(Actas):
    def test_the_same_said_again_keeps_its_approval_and_its_task(self):
        self.aprueba_todo()
        a = self.rehace()
        self.assertEqual({p["estado"] for lista in a["puntos"].values() for p in lista}, {"aprobado"})
        self.assertFalse(self.ficha()["aprobada"], "el acta, entera, se mira otra vez")
        self.aprueba_todo()
        self.assertEqual(len(self.tareas()), 2)

    def test_said_in_another_way_is_proposed_as_the_same_and_does_not_double_the_task(self):
        self.aprueba_todo()
        a = self.rehace(pendientes=[{"que": "Mandar los planos de cubierta firmados", "quien": "Luis", "cuando": "2027-01-07"}, PENDIENTES[1]])
        p = a["puntos"]["pendientes"][0]
        self.assertEqual((p["estado"], p["parece"], p["antes"], p["hara"]), ("revisar", True, "«Mandar los planos de cubierta» · mar 5 ene", "cambia"))
        self.aprueba_todo()
        self.assertEqual([t[:2] for t in self.tareas()], [("Mandar los planos de cubierta firmados (Luis)", "2027-01-07"), ("Pedir la grúa", "")])

    def test_if_it_is_not_the_same_the_old_one_stays_apart(self):
        self.aprueba_todo()
        self.rehace(pendientes=[{"que": "Mandar los planos de cubierta firmados", "quien": "Luis", "cuando": "2027-01-07"}, PENDIENTES[1]])
        a = self.hace("pendientes", 0, "distinto")["ficha"]["acta"]
        self.assertEqual((a["puntos"]["pendientes"][0]["hara"], [s["que"] for s in a["sueltos"]]), ("nueva", ["Mandar los planos de cubierta"]))
        self.aprueba_todo()
        self.assertEqual(len(self.tareas()), 3)

    def test_another_floor_is_another_thing(self):
        self.assertEqual(acuerdos.parecido("Revisar los ductos de la planta 2", "Revisar los ductos de la planta 3"), 0.0)
        self.assertLess(acuerdos.parecido("Mandar los planos de cubierta", "Mandar los planos de clima"), acuerdos.SE_PARECE)
        self.assertGreater(acuerdos.parecido("Pedir la grúa para el montaje", "Pedir grúa para montaje"), acuerdos.SE_PARECE)

    def test_something_approved_that_the_new_minutes_forget_is_not_lost(self):
        self.aprueba_todo()
        a = self.rehace(acuerdos=["Otro acuerdo distinto."], pendientes=[])
        self.assertEqual([(s["clase"], s["motivo"], s["como"]) for s in a["sueltos"]],
                         [("acuerdo", "rehecha", "")] * 2 + [("pendiente", "rehecha", "va")] * 2)
        a = self.pide(punto=self.n, uid=a["sueltos"][0]["uid"], hace="vuelve")["ficha"]["acta"]
        self.assertEqual(a["acuerdos"], ["Otro acuerdo distinto.", "La enfriadora se recibe el 15 de enero."])
        self.assertEqual([p["estado"] for p in a["puntos"]["acuerdos"]], ["revisar", "aprobado"])
        a = self.pide(punto=self.n, uid=a["sueltos"][1]["uid"], hace="vuelve")["ficha"]["acta"]
        self.assertEqual((a["pendientes"][0]["que"], a["puntos"]["pendientes"][0]["como"], len(a["sueltos"])), ("Mandar los planos de cubierta", "va", 2))
        a = self.rehace()
        self.assertEqual((a["sueltos"], len(self.tareas())), ([], 2), "si vuelve a salir, es el")

    def test_what_nobody_approved_leaves_no_trace(self):
        a = self.rehace(acuerdos=["Otro."], pendientes=[])
        self.assertEqual((a["sueltos"], len(a["puntos"]["acuerdos"])), ([], 1))


class OldMinutesTests(Actas):
    def test_minutes_from_before_keep_what_was_done_with_them(self):
        for que, para in (("Mandar los planos de cubierta (Luis)", "2027-01-05"), ("Otra cosa", "")):
            tareas.pon(que, para or None, "Hospital de Talca")
        dato = json.loads(lugar.REUNIONES.read_text(encoding="utf-8"))
        dato["reuniones"][0]["acta"]["pendientes"][0]["tarea"] = True
        lugar.guarda(lugar.REUNIONES, dato)
        lugar.ACUERDOS.unlink(missing_ok=True)
        a = self.ficha()["acta"]
        self.assertEqual([(p["estado"], p["como"]) for p in a["puntos"]["pendientes"]], [("aprobado", "va"), ("revisar", "")])
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        self.hace("pendientes", 0)
        self.assertEqual((self.tareas()[0][1], len(self.tareas())), ("2027-01-08", 2))

    def test_an_older_liv_can_correct_the_minutes_and_this_one_notices(self):
        self.aprueba_todo()
        dato = json.loads(lugar.REUNIONES.read_text(encoding="utf-8"))
        dato["reuniones"][0]["acta"]["pendientes"][0]["cuando"] = "2027-02-02"
        lugar.guarda(lugar.REUNIONES, dato)
        p = self.punto("pendientes", 0)
        self.assertEqual((p["estado"], p["antes"], p["hara"]), ("revisar", "mar 5 ene", "cambia"))

    def test_another_meeting_with_the_same_number_does_not_inherit_anything(self):
        self.aprueba_todo()
        dato = json.loads(lugar.REUNIONES.read_text(encoding="utf-8"))
        dato["reuniones"][0].update(creado=5.0, aprobada=False)
        for p in dato["reuniones"][0]["acta"]["pendientes"]:
            p["tarea"] = False
        lugar.guarda(lugar.REUNIONES, dato)
        self.assertEqual({p["estado"] for lista in self.ficha()["acta"]["puntos"].values() for p in lista}, {"revisar"})

    def test_a_damaged_file_shows_the_minutes_but_approves_nothing(self):
        self.aprueba_todo()
        roto = b'{"version": 1, "reuniones": {"1"'
        lugar.ACUERDOS.write_bytes(roto)
        f = self.ficha()
        self.assertIsNone(f["acta"]["puntos"])
        self.assertIn("está dañado", f["acta"]["no_guarda"])
        self.falla("DATOS_DANADOS", self.pide, aprueba=self.n)
        self.assertEqual((lugar.ACUERDOS.read_bytes(), len(self.tareas())), (roto, 2))
        copia.de_cero("ACUERDOS")
        self.assertIsNotNone(self.ficha()["acta"]["puntos"])

    def test_it_travels_in_the_backup_and_goes_with_its_meeting(self):
        self.assertIn("ACUERDOS", copia.ENTRAN)
        self.ficha()
        self.assertIn("1", acuerdos.todo()["reuniones"])
        self.pide(quita=self.n)
        self.assertEqual(acuerdos.todo()["reuniones"], {})

    def test_strange_things_in_the_file_are_left_out(self):
        lugar.guarda(lugar.ACUERDOS, {"reuniones": {"1": {"creado": 1, "puntos": [None, 3, {"uid": "a"}, {"uid": "b", "clase": "acuerdo", "que": "X", "tarea": {"id": True}}]},
                                                     "x": {}, "2": 7}})
        self.assertEqual([(p["uid"], p["tarea"]) for p in acuerdos.todo()["reuniones"]["1"]["puntos"]], [("b", None)])


class VoiceTests(Actas):
    def setUp(self):
        super().setUp()
        self.mano = herramientas.por_nombre()["usar_acta"]

    def test_by_voice_it_waits_for_the_click_and_the_card_says_which(self):
        self.claude(respuesta([U(1, "usar_acta", {"que": "aprobar"})], "tool_use"), respuesta([T("Hecho.")]))
        vistos = []
        self.principal.turno("aprueba el acta", vistos.append)
        self.assertEqual([v["t"] for v in vistos if v["t"] in ("accion", "permiso")], ["permiso"])
        self.assertEqual(self.tareas(), [])
        propuesta = self.mano.propone({"que": "aprobar"})
        clara = permiso.claro("usar_acta", {"que": "aprobar"}, propuesta)
        self.assertEqual(clara["que"], "Aprobar 4 puntos del acta de «Coordinación de clima del Hospital de Talca»")
        self.assertIn("Mandar los planos de cubierta · Luis · mar 5 ene · tarea nueva", clara["puntos"])
        self.assertEqual(clara["ojo"], ["Pone o cambia 2 tareas en tu agenda."])
        self.assertIn("4 puntos de «", self.mano.hace({"que": "aprobar"}, propuesta))
        self.assertTrue(self.ficha()["aprobada"])
        self.falla("ACUERDO_NADA", self.mano.propone, {"que": "aprobar"})

    def test_only_some_of_them(self):
        propuesta = self.mano.propone({"que": "aprobar", "punto": "luis"})
        self.assertIn("1 punto de «", self.mano.hace({"que": "aprobar", "punto": "luis"}, propuesta))
        self.assertEqual((len(self.tareas()), self.ficha()["aprobada"]), (1, False))
        self.falla("ACUERDO_NADA", self.mano.propone, {"que": "aprobar", "punto": "ascensor"})

    def test_what_changed_after_the_card_is_not_approved(self):
        propuesta = self.mano.propone({"que": "aprobar"})
        self.pide(corrige=self.n, parte="acuerdos", i=0, texto="Otra cosa.")
        self.falla("ACUERDO_CAMBIADO", self.mano.hace, {"que": "aprobar"}, propuesta)
        self.falla("ACUERDO_PERMISO", self.mano.hace, {"que": "aprobar"})
        self.assertEqual(self.tareas(), [])

    def test_a_clash_is_left_for_the_person(self):
        self.aprueba_todo()
        tareas.cambia(tareas._todo()["tareas"][0]["id"], para="2027-01-20")
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        self.falla("ACUERDO_NADA", self.mano.propone, {"que": "aprobar"})
        self.pide(corrige=self.n, parte="acuerdos", i=0, texto="Otra cosa.")
        propuesta = self.mano.propone({"que": "aprobar"})
        self.assertIn("los decides en la pestaña Reuniones", " ".join(permiso.claro("usar_acta", {}, propuesta)["ojo"]))
        self.mano.hace({"que": "aprobar"}, propuesta)
        self.assertEqual((self.tareas()[0][1], self.ficha()["aprobada"]), ("2027-01-20", False))

    def test_claude_knows_what_counts_and_what_does_not_yet(self):
        self.hace("acuerdos", 0)
        dicho = reuniones_vista.dice(self.n)
        self.assertIn("La persona ha aprobado 1 de 4 puntos", dicho)
        self.assertIn("- La enfriadora se recibe el 15 de enero. · aprobado", dicho)
        self.assertIn("- Pedir la grúa · por revisar", dicho)
        ficha = herramientas.por_nombre()["proyectos"].hace({"proyecto": "Hospital de Talca"})
        self.assertIn("Acordado en sus reuniones, aprobado por la persona:\n- La enfriadora se recibe el 15 de enero. · reunión n.º 1", ficha)
        self.assertNotIn("Pedir la grúa", ficha)

    def test_the_word_says_it_is_a_draft_until_it_is_approved(self):
        r = reunion.una(reunion.lee(), self.n)
        self.assertIn("**Estado:** borrador, sin aprobar. Por revisar: 4 de 4 puntos", reuniones_vista._documento(r))
        uno = self.pide(word=self.n)["word"]
        self.aprueba_todo()
        self.assertNotIn("Estado:", reuniones_vista._documento(reunion.una(reunion.lee(), self.n)))
        self.assertNotEqual(self.pide(word=self.n)["word"], uno, "el de antes ponía borrador")

    def test_the_other_uses_still_wait_only_when_there_are_other_peoples_words(self):
        for que in ("word", "bitacora"):
            self.assertFalse(self.mano.espera({"que": que}))
            self.assertTrue(agente.recela(self.mano, {"que": que}))
            self.assertEqual(permiso.claro("usar_acta", {"que": que}, self.mano.propone({"que": que})), {})
