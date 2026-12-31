"""Lo que toca varios archivos se hace entero, aunque se corte en cualquier momento.

No se prueba un corte que se nos ha ocurrido: se corta en cada escritura, una por una, y despues tiene que quedar como si no se
hubiera cortado, o como si no se hubiera empezado. Nunca a medias.
"""
import datetime as dt
import threading
from pathlib import Path
from unittest import mock

from nucleo import acuerdos, aprueba_acta, copia, graba_reunion, lugar, por_acabar, procesa_reunion, proyectos, reunion, reuniones, reuniones_vista, tareas
from nucleo.errores import Fallo
from tests.test_acuerdos import Actas
from tests.test_reuniones import AHORA

LUNES = dt.datetime(2027, 1, 4, 9, 0)


class SeVaLaLuz(BaseException):
    """No es un fallo que nadie recoja: el programa deja de existir ahi."""


class CortesTests(Actas):
    def setUp(self):
        super().setUp()
        proyectos.pon("Nave Hidrotec", "Hidrotec", "ID-021", ahora=AHORA)
        self.nave = next(p["id"] for p in proyectos._todo()["proyectos"] if p["codigo"] == "ID-021")
        self.guardado = {n: (getattr(lugar, n).read_bytes() if getattr(lugar, n).exists() else None) for n in ("TAREAS", "REUNIONES", "ACUERDOS", "PROYECTOS", "POR_ACABAR")}

    def foto(self):
        for n in ("TAREAS", "REUNIONES", "ACUERDOS", "PROYECTOS", "POR_ACABAR"):
            ruta = getattr(lugar, n)
            self.guardado[n] = ruta.read_bytes() if ruta.exists() else None

    def vuelve(self):
        for n, crudo in self.guardado.items():
            ruta = getattr(lugar, n)
            if crudo is None:
                ruta.unlink(missing_ok=True)
            else:
                ruta.write_bytes(crudo)

    def estado(self):
        """Todo lo que tiene que cuadrar entre si."""
        r = reunion.una(reunion.lee(), self.n)
        puntos = aprueba_acta.sus_puntos(r)[1]["puntos"]
        return {"proyecto": r["proyecto"], "aprobada": r["aprobada"], "bitacora": r["hechas"]["bitacora"],
                "apuntadas": [p["tarea"] for p in r["acta"]["pendientes"]], "puntos": [(p["que"], p["estado"], p["anotado"], bool(acuerdos.tarea_de(p)), p["tarea"] and p["tarea"]["es"]) for p in puntos],
                "tareas": sorted((t["texto"], t["nota"], t["para"], t["proyecto"]) for t in tareas._todo()["tareas"]),
                "obras": [(p["nombre"], [a["texto"] for a in p["bitacora"]]) for p in proyectos._todo()["proyectos"]]}

    def corta_en_todas(self, hace, minimo):
        """Hacerlo cortando en la 1.ª escritura, en la 2.ª... hasta que ya no se corta."""
        self.foto()
        antes = self.estado()
        hace()
        bien = self.estado()
        self.assertNotEqual(antes, bien)
        self.assertEqual(por_acabar.de(""), [])
        de_verdad = lugar.guarda
        for error in (OSError, SeVaLaLuz):
            for k in range(1, 30):
                self.vuelve()
                van = [0]

                def guarda(ruta, dato):
                    van[0] += 1
                    if van[0] == k or van[0] > k and error is OSError:         # el disco sigue lleno; la luz solo se va una vez
                        raise error()
                    return de_verdad(ruta, dato)
                with self.subTest(error=error.__name__, escritura=k), mock.patch.object(lugar, "guarda", guarda):
                    try:
                        hace()
                        cortado = False
                    except (Fallo, OSError, SeVaLaLuz):
                        cortado = True
                if not cortado:
                    self.assertGreaterEqual(k - 1, minimo)
                    self.assertEqual(self.estado(), bien)
                    break
                # Se vuelve a abrir LIV: acaba lo que quedara.
                graba_reunion.recoge()
                proyectos.acaba()
                with self.subTest(error=error.__name__, escritura=k):
                    self.assertIn(self.estado(), (antes, bien))
                    self.assertEqual(por_acabar.de(""), [])
                    if k > 1:                                                  # en cuanto esta apuntado, esta decidido
                        self.assertEqual(self.estado(), bien)
                    hace_otra = self.estado()
                    graba_reunion.recoge()
                    self.assertEqual(self.estado(), hace_otra)
            else:
                self.fail("no acaba nunca")

    def test_approving_the_whole_minutes(self):
        sena = self.ficha()["acta"]["sena"]
        self.corta_en_todas(lambda: aprueba_acta.aprueba(self.n, sena=sena, ahora=LUNES), 4)

    def test_approving_one_point(self):
        p = self.punto("pendientes", 0)
        self.corta_en_todas(lambda: aprueba_acta.punto(self.n, p["uid"], "aprueba", p["sena"], LUNES), 4)

    def test_moving_the_meeting_takes_its_tasks(self):
        self.aprueba_todo()
        self.corta_en_todas(lambda: aprueba_acta.cambia(self.n, proyecto=self.nave), 4)
        self.assertEqual({t["proyecto"] for t in tareas._todo()["tareas"]}, {"ID-021 NAVE HIDROTEC"})

    def test_a_correction_that_changes_its_task(self):
        self.aprueba_todo()
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        p = self.punto("pendientes", 0)
        self.assertEqual(p["hara"], "cambia")
        self.corta_en_todas(lambda: aprueba_acta.punto(self.n, p["uid"], "aprueba", p["sena"], LUNES), 4)

    def test_the_minutes_win_over_what_the_person_wrote(self):
        self.aprueba_todo()
        t = tareas._todo()["tareas"][0]
        tareas.cambia(t["id"], para="2027-01-20", ahora=LUNES)
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        p = self.punto("pendientes", 0)
        self.assertEqual(p["hara"], "choque")
        self.corta_en_todas(lambda: aprueba_acta.punto(self.n, p["uid"], "acta", p["sena"], LUNES), 4)
        self.assertEqual(tareas.una(t["id"])["para"], "2027-01-08")

    def test_the_log_of_the_project_gets_each_thing_once(self):
        self.aprueba_todo()
        self.corta_en_todas(lambda: aprueba_acta.a_bitacora(self.n, LUNES), 4)
        self.assertEqual(len(next(p for p in proyectos._todo()["proyectos"] if p["id"] == self.p)["bitacora"]), 1)

    def test_renaming_a_project_takes_its_tasks(self):
        self.aprueba_todo()
        self.corta_en_todas(lambda: proyectos.cambia(self.p, nombre="Hospital Regional"), 3)


class AMediasTests(Actas):
    def setUp(self):
        super().setUp()
        proyectos.pon("Nave Hidrotec", "Hidrotec", ahora=AHORA)
        self.nave = next(p["id"] for p in proyectos._todo()["proyectos"] if p["nombre"] == "Nave Hidrotec")

    def muda_a_medias(self):
        self.aprueba_todo()
        with mock.patch.object(tareas, "_guarda", side_effect=Fallo("El disco.", "TAREAS_DISCO", 500)):
            dicho = self.falla("POR_ACABAR", aprueba_acta.cambia, self.n, proyecto=self.nave)
        return dicho

    def test_choosing_the_same_project_again_finishes_it(self):
        """El caso de la auditoria: ya dice que es de la Nave, y sus tareas seguian en el Hospital."""
        self.muda_a_medias()
        self.assertNotEqual({t["proyecto"] for t in tareas._todo()["tareas"]}, {"Nave Hidrotec"})
        aprueba_acta.cambia(self.n, proyecto=self.nave)
        self.assertEqual({t["proyecto"] for t in tareas._todo()["tareas"]}, {"Nave Hidrotec"})

    def test_it_is_said_that_it_is_decided_and_not_lost(self):
        self.aprueba_todo()
        with mock.patch.object(tareas, "_guarda", side_effect=Fallo("El disco.", "TAREAS_DISCO", 500)), self.assertRaises(Fallo) as visto:
            aprueba_acta.cambia(self.n, proyecto=self.nave)
        self.assertIn("no hace falta que lo repitas", str(visto.exception))

    def test_while_it_is_not_finished_nothing_else_is_done_to_that_meeting(self):
        self.muda_a_medias()
        with mock.patch.object(tareas, "_guarda", side_effect=Fallo("El disco.", "TAREAS_DISCO", 500)):
            for hace in (lambda: aprueba_acta.cambia(self.n, titulo="Otra"), lambda: reuniones.quita(self.n), lambda: aprueba_acta.a_bitacora(self.n), lambda: procesa_reunion.procesa(self.n, "acta")):
                self.falla("POR_ACABAR", hace)
            self.assertTrue(reuniones_vista.panel(self.n)["ficha"])                  # verla, siempre

    def test_what_could_not_be_read_is_not_taken_for_gone(self):
        """Una lectura que falla da una lista vacia: con eso «la reunion ya no esta», y el cambio se quitaba sin hacerlo."""
        self.muda_a_medias()
        p = next(p for p in proyectos._todo()["proyectos"] if p["nombre"] == "Nave Hidrotec")
        por_acabar.empieza("proyecto_nombre", p["id"], {"creado": p["creado"], "antes": "Nave Hidrotec", "despues": "Nave Sur", "pon": {"nombre": "Nave Sur", "codigo": p["codigo"]}})
        antes, lee = [c["id"] for c in por_acabar.de("")], Path.read_bytes
        for nombre in por_acabar.TOCA:
            with self.subTest(nombre):
                ruta = getattr(lugar, nombre)

                def no_se_deja(s, ruta=ruta):
                    if s == ruta:
                        raise PermissionError
                    return lee(s)
                with mock.patch.object(lugar, "PAUSA", 0), mock.patch.object(Path, "read_bytes", no_se_deja):
                    aprueba_acta.acaba(calla=True)
                    proyectos.acaba(calla=True)
                self.assertEqual([c["id"] for c in por_acabar.de("")], antes)
        aprueba_acta.acaba()
        proyectos.acaba()
        self.assertEqual(por_acabar.de(""), [])
        self.assertEqual({t["proyecto"] for t in tareas._todo()["tareas"]}, {"Nave Sur"})

    def test_what_cannot_be_written_down_is_not_started(self):
        self.aprueba_todo()
        de_verdad = lugar.guarda
        with mock.patch.object(lugar, "guarda", lambda ruta, dato: de_verdad(ruta, dato) if ruta != lugar.POR_ACABAR else (_ for _ in ()).throw(OSError())):
            self.falla("POR_ACABAR_DISCO", aprueba_acta.cambia, self.n, proyecto=self.nave)
        self.assertEqual(reunion.una(reunion.lee(), self.n)["proyecto"], self.p)

    def test_choosing_the_project_it_already_has_changes_nothing(self):
        self.aprueba_todo()
        aprueba_acta.a_bitacora(self.n)
        aprueba_acta.cambia(self.n, proyecto=self.p)
        self.assertTrue(reunion.una(reunion.lee(), self.n)["hechas"]["bitacora"])

    def test_another_meeting_with_the_same_number_gets_nothing(self):
        self.aprueba_todo()
        por_acabar.empieza("reunion_muda", self.n, {"creado": 1.0, "a": self.p, "antes": "Nave Hidrotec"})
        antes = tareas._todo()
        graba_reunion.recoge()
        self.assertEqual((tareas._todo(), por_acabar.de("")), (antes, []))

    def test_what_the_person_changes_meanwhile_wins(self):
        self.aprueba_todo()
        self.pide(corrige=self.n, parte="pendientes", i=0, cuando="2027-01-08")
        t = tareas._todo()["tareas"][0]
        tareas.cambia(t["id"], para="2027-01-20", ahora=LUNES)
        p = self.punto("pendientes", 0)
        with mock.patch.object(tareas, "_guarda", side_effect=Fallo("El disco.", "TAREAS_DISCO", 500)):
            self.falla("POR_ACABAR", aprueba_acta.punto, self.n, p["uid"], "acta", p["sena"], LUNES)
        tareas.cambia(t["id"], para="2027-01-25", ahora=LUNES)
        graba_reunion.recoge()
        self.assertEqual((tareas.una(t["id"])["para"], self.punto("pendientes", 0)["estado"]), ("2027-01-25", "aprobado"))


    def test_the_heartbeat_does_not_get_ahead_of_a_change_that_is_being_made(self):
        """El caso de la auditoria: el pulso llega entre apuntarlo y guardar el nombre nuevo. Antes lo daba por no empezado y lo quitaba."""
        self.aprueba_todo()
        for acaba, hace, donde in ((proyectos.acaba, lambda: proyectos.cambia(self.p, nombre="Hospital Regional"), "PROYECTOS"),
                                   (aprueba_acta.acaba, lambda: aprueba_acta.cambia(self.n, proyecto=self.nave), "REUNIONES")):
            de_verdad, visto, hilos = lugar.guarda, [], []

            def guarda(ruta, dato):
                if ruta == getattr(lugar, donde) and not hilos:
                    hilos.append(threading.Thread(target=acaba, kwargs={"calla": True}))
                    hilos[0].start()
                    hilos[0].join(0.3)
                    visto.append((hilos[0].is_alive(), len(por_acabar.de(""))))
                    raise OSError("y ademas falla")
                return de_verdad(ruta, dato)
            with self.subTest(donde), mock.patch.object(lugar, "guarda", guarda):
                self.falla("POR_ACABAR", hace)
            hilos[0].join(10)
            self.assertEqual(visto, [(True, 1)], "espera su turno, y el apunte sigue")
            acaba()
            self.assertEqual(por_acabar.de(""), [])
        self.assertEqual({t["proyecto"] for t in tareas._todo()["tareas"]}, {"Nave Hidrotec"})
        self.assertIn("Hospital Regional", [p["nombre"] for p in proyectos._todo()["proyectos"]])

    def test_those_written_down_by_the_version_before_are_finished_too(self):
        self.aprueba_todo()
        p = next(p for p in proyectos._todo()["proyectos"] if p["id"] == self.p)
        por_acabar.empieza("proyecto_nombre", self.p, {"creado": p["creado"], "antes": p["nombre"], "despues": "Hospital Regional"})
        proyectos.acaba()
        self.assertEqual((proyectos.uno(self.p)["nombre"], por_acabar.de("")), (p["nombre"], []), "aquella no llegó a cambiarlo")

    def test_a_change_of_a_newer_version_is_neither_done_nor_lost(self):
        por_acabar.empieza("reunion_futura", self.n, {"creado": 1.0})
        graba_reunion.recoge()
        self.falla("POR_ACABAR_NUEVO", aprueba_acta.cambia, self.n, titulo="Otra")
        self.assertEqual(len(por_acabar.de("")), 1)

    def test_a_name_taken_meanwhile_does_not_leave_it_stuck(self):
        p = proyectos.uno(self.p)
        por_acabar.empieza("proyecto_nombre", self.p, {"creado": p["creado"], "antes": p["nombre"], "despues": "Nave Hidrotec", "pon": {**{k: p[k] for k in ("codigo", "cliente")}, "nombre": "Nave Hidrotec"}})
        proyectos.acaba(calla=True)
        self.assertEqual((proyectos.uno(self.p)["nombre"], por_acabar.de("")), (p["nombre"], []))


class DanadoTests(Actas):
    """El apunte de lo que quedo a medias no se puede rehacer: si se daña, no se sigue como si no hubiera nada."""
    def dana(self, crudo=None):
        por_acabar.empieza("reunion_muda", self.n, {"creado": 1.0, "a": self.p, "antes": "x", "largo": "y" * 200})
        self.crudo = crudo if crudo is not None else lugar.POR_ACABAR.read_bytes()[:-90]
        lugar.POR_ACABAR.write_bytes(self.crudo)
        self.addCleanup(lugar.resuelto, "POR_ACABAR")

    def test_nothing_that_could_be_half_done_is_touched_until_the_person_looks(self):
        self.dana()
        for hace in (lambda: aprueba_acta.cambia(self.n, titulo="Otra"), lambda: aprueba_acta.aprueba(self.n), lambda: aprueba_acta.a_bitacora(self.n), lambda: proyectos.cambia(self.p, nombre="Otro"),
                     lambda: proyectos.pon("Loteo Norte")):
            self.falla("POR_ACABAR_DANADO", hace)
        graba_reunion.recoge()                                                   # el pulso y el arranque, callados
        proyectos.acaba(calla=True)
        self.assertEqual(lugar.POR_ACABAR.read_bytes(), self.crudo, "sigue donde estaba")
        self.assertTrue(reuniones_vista.panel(self.n)["ficha"])
        self.assertTrue(tareas.pon("Comprar tornillos"))                     # lo que no tiene que ver, sigue

    def test_it_says_what_it_was_and_does_not_offer_an_old_copy(self):
        por_acabar.empieza("reunion_muda", self.n, {"creado": 1.0, "a": self.p, "antes": "x"})
        copia.haz()
        self.dana()
        self.falla("POR_ACABAR_DANADO", aprueba_acta.cambia, self.n, titulo="Otra")
        d, = [d for d in copia.danados() if d["nombre"] == "POR_ACABAR"]
        titulo = reunion.una(reunion.lee(), self.n)["titulo"]
        self.assertEqual((d["espera"], d["copia"], d["medias"]), (True, 0, [f"La reunión «{titulo}»: pasarla a otro proyecto, con sus tareas."]))
        self.falla("DANADO_SIN_COPIA", copia.recupera_uno, "POR_ACABAR")
        copia.de_cero("POR_ACABAR")
        aprueba_acta.cambia(self.n, titulo="Otra")
        self.assertTrue(any(r.read_bytes() == self.crudo for r in lugar.DANADOS.iterdir()), "el original queda guardado")

    def test_one_that_is_not_understood_is_not_skipped(self):
        for raro in (b'{"cambios": [{"id": "a"}]}', b'{"cambios": 3}', b"{}", b"[]", b""):
            with self.subTest(raro):
                self.dana(raro)
                self.falla("POR_ACABAR_DANADO", aprueba_acta.cambia, self.n, titulo="Otra")
                self.assertEqual([d["medias"] for d in copia.danados() if d["nombre"] == "POR_ACABAR"], [[]])
                copia.de_cero("POR_ACABAR")

    def test_if_another_program_has_it_open_it_waits(self):
        por_acabar.empieza("reunion_muda", self.n, {"creado": 1.0, "a": self.p, "antes": "x"})
        de_verdad = Path.read_bytes
        with mock.patch.object(lugar, "PAUSA", 0), mock.patch.object(Path, "read_bytes", lambda r: (_ for _ in ()).throw(PermissionError()) if r == lugar.POR_ACABAR else de_verdad(r)):
            self.falla("POR_ACABAR_LEER", aprueba_acta.cambia, self.n, titulo="Otra")
        aprueba_acta.cambia(self.n, titulo="Otra")
        self.assertEqual(por_acabar.de(""), [])


class DestinoTests(Actas):
    def setUp(self):
        super().setUp()
        proyectos.pon("Nave Hidrotec", "Hidrotec", ahora=AHORA)
        self.nave = next(p["id"] for p in proyectos._todo()["proyectos"] if p["nombre"] == "Nave Hidrotec")

    def test_a_card_for_one_project_does_not_approve_for_another(self):
        ficha, tarjeta = self.ficha()["acta"], reuniones.propone({"reunion": self.n, "que": "aprobar"})
        una = reuniones.propone({"reunion": self.n, "que": "aprobar", "punto": "grúa"})
        p = ficha["puntos"]["pendientes"][1]
        aprueba_acta.cambia(self.n, proyecto=self.nave)
        self.falla("ACUERDO_CAMBIADO", self.pide, aprueba=self.n, sena=ficha["sena"])
        self.falla("ACUERDO_CAMBIADO", self.pide, punto=self.n, uid=p["uid"], sena=p["sena"], hace="aprueba")
        for t in (tarjeta, una):
            self.falla("ACUERDO_CAMBIADO", reuniones.usa, {"reunion": self.n, "que": "aprobar"}, t)
        self.assertEqual(self.tareas(), [])
        self.assertEqual(self.aprueba_todo()["nuevas"], 2)
        self.assertEqual({t[2] for t in self.tareas()}, {"Nave Hidrotec"})

    def test_a_new_name_for_the_same_project_is_the_same_project(self):
        sena = self.ficha()["acta"]["sena"]
        proyectos.cambia(self.p, nombre="Hospital Regional")
        self.assertEqual(self.pide(aprueba=self.n, sena=sena)["nuevas"], 2)

    def test_after_renaming_the_project_a_correction_does_not_look_like_the_persons(self):
        proyectos.cambia(self.p, codigo="ID-014")
        self.aprueba_todo()
        proyectos.cambia(self.p, nombre="Hospital Regional")
        self.pide(corrige=self.n, parte="pendientes", i=0, texto="Mandar los planos y las secciones")
        self.assertEqual(self.punto("pendientes", 0)["hara"], "cambia")


class OrigenTests(Actas):
    def test_the_same_words_in_two_projects_are_two_tasks(self):
        tareas.pon("Pedir la grúa", proyecto="Nave Hidrotec", ahora=AHORA)
        self.aprueba_todo()
        self.assertEqual(sorted(t[2] for t in self.tareas() if t[0] == "Pedir la grúa"), ["Hospital de Talca", "Nave Hidrotec"])
        self.pide(corrige=self.n, parte="pendientes", i=1, texto="Pedir dos grúas")
        self.hace("pendientes", 1)
        self.assertIn(("Pedir la grúa", "", "Nave Hidrotec"), self.tareas())

    def test_the_task_knows_which_point_it_came_from(self):
        self.aprueba_todo()
        self.assertEqual([t["origen"] for t in tareas._todo()["tareas"]], [{"reunion": self.n, "punto": self.punto("pendientes", i)["uid"]} for i in (0, 1)])

    def test_one_she_already_had_is_linked_but_never_changed_without_asking(self):
        tareas.pon("Pedir la grúa", proyecto="Hospital de Talca", ahora=AHORA)
        self.assertEqual(self.aprueba_todo()["nuevas"], 2)
        self.assertEqual(len(self.tareas()), 2)
        self.pide(corrige=self.n, parte="pendientes", i=1, texto="Pedir dos grúas")
        p = self.punto("pendientes", 1)
        self.assertEqual((p["hara"], p["ajena"], p["choca"][0]["tuya"]), ("choque", True, "Pedir la grúa"))
        self.hace("pendientes", 1, "acta")
        self.assertIn("Pedir dos grúas", [t[0] for t in self.tareas()])

    def test_one_she_already_had_does_not_leave_with_the_meeting_nor_with_the_point(self):
        tareas.pon("Pedir la grúa", proyecto="Hospital de Talca", ahora=AHORA)
        proyectos.pon("Nave Hidrotec", "Hidrotec", ahora=AHORA)
        self.aprueba_todo()
        aprueba_acta.cambia(self.n, proyecto=next(p["id"] for p in proyectos._todo()["proyectos"] if p["nombre"] == "Nave Hidrotec"))
        self.assertIn(("Pedir la grúa", "", "Hospital de Talca"), self.tareas())
        self.pide(corrige=self.n, parte="pendientes", i=1, texto="")
        suelto = self.ficha()["acta"]["sueltos"][0]
        self.assertEqual(suelto["como"], "ajena")
        self.falla("ACUERDO_TAREA_TUYA", self.pide, punto=self.n, uid=suelto["uid"], hace="quita_tarea")
