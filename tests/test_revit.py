"""Un cambio en Revit: se ensena lo que hay en la cola, se hace entero o nada, una vez, y se comprueba en el modelo."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import almacen, control_cad, ejecuta_revit, enlaces, evidencia_revit as ev, hilo, historial, llaves, manejo, montaje, operaciones as op, permiso, procesos, programas, revit, trabajos
from nucleo.errores import Fallo
from nucleo.evidencia_revit import Visto
from tests.apoyo import casa_de_prueba
from tests.revit_doble import Mal, Revit

APLICA = {"programa": "revit", "herramienta": "apply_changes", "datos": {"actionSummary": "Revisar muros", "transactionName": "Revisar muros"}}
NOTA = "INSERT INTO staged_param_updates (target_unique_id, param_id, new_value_text) VALUES ('{}', -1000, '{}');"
NUM = "INSERT INTO staged_param_updates (target_unique_id, param_id, new_value_num) VALUES ('{}', {}, {});"
ALTO, CAUDAL, ESTRUCTURAL, AREA, FUNCION = -1001, -1002, -1003, -1004, -1005
BORRA = "INSERT INTO staged_deletes (target_unique_id) VALUES ('{}');"
HERRAMIENTAS = ("ping list_revit_instances sync_db query_sql stage_sql apply_changes manage_parameters manage_selection manage_dialogs manage_documents get_job_status transform_elements create_elements "
                "execute_csharp launch_revit export_view_image").split()


class ConRevit(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        raiz = tempfile.TemporaryDirectory()
        self.addCleanup(raiz.cleanup)
        self.rv = Revit(Path(raiz.name))
        llaves.guarda("revit", puesta=True, version="4.0.3", scripts=True)
        suyas = [mock.Mock(description="", input_schema=None) for _ in HERRAMIENTAS]
        for t, n in zip(suyas, HERRAMIENTAS):
            t.name = n
        for parche in (mock.patch.object(programas, "falta", return_value=""), mock.patch.object(programas, "_abre", return_value={"version": "4.0.3", "herramientas": suyas}),
                       mock.patch.object(enlaces.ACTIVOS, "llama", side_effect=lambda *a, **k: self.rv.llama(*a)), mock.patch.object(revit, "PAUSA", 0),
                       mock.patch.object(procesos, "WINDOWS", True), mock.patch.object(procesos, "_crudos", lambda: [{"pid": 77, "exe": "Revit.exe"}] if self.rv.abierto else [{"pid": 1, "exe": "x.exe"}], create=True),
                       mock.patch.dict(ejecuta_revit._PREPARA, chat=None)):
            parche.start()
            self.addCleanup(parche.stop)

    def orden(self, herramienta, **datos):
        return {"programa": "revit", "herramienta": herramienta, "datos": datos}

    def pide(self, herramienta, **datos):
        orden = self.orden(herramienta, **datos)
        return programas.usa(orden, programas.propone(orden) if programas._pide_permiso(orden) else None)

    def prepara(self, *sql):
        self.pide("sync_db", actionSummary="leer", categories=["Muros", "Puertas"])
        self.pide("stage_sql", sql="\n".join(sql))

    def aplica(self, propuesta=None):
        return programas.usa(APLICA, propuesta or programas.propone(APLICA))

    def bloquea(self, codigo, haz):
        with self.assertRaises(Fallo) as f:
            haz()
        self.assertEqual(f.exception.code, codigo, str(f.exception))
        return f.exception

    def vale(self, i, cual="Comentarios"):
        return self.rv.vivo[i].datos[cual].valor

    def una(self):
        return almacen.lista(1)[0]

    def veces(self, herramienta, **con):
        return sum(h == herramienta and all(d.get(k) == v for k, v in con.items()) for h, d in self.rv.pedidas)

    def corta(self, antes=False, herramienta="apply_changes"):
        """Esa orden no contesta. `antes`: se corta sin que Revit llegue a hacerla."""
        def pasa(h, d):
            if h == herramienta and not d.get("dryRun") and d.get("action") != "get":
                raise Fallo("Revit ha tardado demasiado.", "ENLACE_LENTO", 504)
        setattr(self.rv, "entre" if antes else "despues", pasa)

    def deja(self):
        self.rv.entre = self.rv.despues = lambda h, d: None


class TarjetaTests(ConRevit):
    def test_the_card_says_what_would_change_in_words(self):
        self.prepara(NOTA.format("u-101", "Revisado"), NOTA.format("u-103", "Revisado"), NOTA.format("u-102", "Revisado"), NUM.format("u-101", ALTO, 3200),
                     "INSERT INTO staged_type_changes (target_unique_id, new_type_unique_id) VALUES ('u-102', 't-21');")
        p = programas.propone(APLICA)
        c = permiso.claro("usar_programa", APLICA, p)
        self.assertEqual((c["que"], c["donde"], c["si"]), ("Hacer 5 cambios en el modelo", "Revit · Torre Norte.rvt", "Sí, aplicar"))
        self.assertEqual(c["puntos"], ["Pasar 1 de «Muros» al tipo «Muro básico: 300 mm» (ahora: Muro básico: 200 mm)", "«Comentarios» pasa a «Revisado» en 3 de «Muros» (ahora hay 2 valores distintos)",
                                       "«Altura desconectada» pasa a «3200 mm» en 1 de «Muros» (ahora: 3000,0 mm)"])
        for trozo in ("Modelo: Torre Norte.rvt", "- Muros · Muro básico: 200 mm: Comentarios: vacío → Revisado · id 101, 103", "Comentarios: viejo → Revisado · id 102", "3000,0 mm → 3200 mm · id 101"):
            self.assertIn(trozo, p.detalle)
        for raro in ("INSERT", "staged_", "param_id", "u-101", "{"):
            self.assertNotIn(raro, p.detalle + " ".join([c["que"], *c["puntos"], *c.get("ojo", [])]))
        self.assertEqual(self.vale(101), "", "preguntar no cambia nada")
        self.assertEqual(self.veces("apply_changes", dryRun=True), 1, "y se ha ensayado")

    def test_a_single_kind_of_change_is_the_title(self):
        self.prepara(BORRA.format("u-103"))
        c = permiso.claro("usar_programa", APLICA, programas.propone(APLICA))
        self.assertEqual((c["que"], c["si"]), ("Borrar 1 de «Muros»: Muro básico: 200 mm", "Sí, borrar"))
        self.assertIn("Revit borra también lo que dependa", c["ojo"][0])
        self.pide("stage_sql", sql="DELETE FROM staged_deletes;" + NOTA.format("u-102", "Revisado"))
        c = permiso.claro("usar_programa", APLICA, programas.propone(APLICA))
        self.assertEqual((c["que"], c["puntos"]), ("«Comentarios» pasa a «Revisado» en 1 de «Muros»", ["Ahora pone: viejo"]))

    def test_changing_a_type_and_what_cannot_be_changed_are_warned(self):
        self.prepara(f"INSERT INTO staged_param_updates (target_unique_id, param_id, new_value_text) VALUES ('t-20', {FUNCION}, 'Interior');", NUM.format("u-101", AREA, 12), NOTA.format("u-102", "viejo"))
        c = permiso.claro("usar_programa", APLICA, programas.propone(APLICA))
        self.assertIn("se nota en todos los elementos de ese tipo", c["ojo"][0])
        self.assertIn("1 dato es de solo lectura y se quedará como está", c["ojo"][1])
        self.assertIn("1 ya está así y no cambia", c["puntos"])
        self.assertIn("(solo lectura: no cambia)", programas.propone(APLICA).detalle)

    def test_what_was_left_from_another_day_is_shown_and_said(self):
        self.prepara(NOTA.format("u-101", "de ayer"))
        ejecuta_revit._PREPARA["chat"] = None      # LIV se ha cerrado y se ha vuelto a abrir
        c = permiso.claro("usar_programa", APLICA, programas.propone(APLICA))
        self.assertIn("«de ayer»", c["que"])
        self.assertIn("Esto se preparó en otra sesión", c["ojo"][0])
        self.assertIn("ya había 1 cambios preparados de otra vez", self.pide("stage_sql", sql=NOTA.format("u-102", "de hoy")))
        self.assertNotIn("ya había", self.pide("stage_sql", sql=NOTA.format("u-103", "de hoy")))

    def test_nobody_is_asked_for_something_that_would_not_work(self):
        self.pide("sync_db", actionSummary="leer", categories=["Muros"])
        self.bloquea("REVIT_NADA", lambda: programas.propone(APLICA))
        for sql, codigo, dice in ((NOTA.format("u-104", "x"), "REVIT_SIN_VER", "sync_db"), (NOTA.format("u-102", "viejo"), "REVIT_IGUAL", "ya está así"),
                                  (NUM.format("u-101", AREA, 1), "REVIT_IGUAL", "solo lectura"), (f"INSERT INTO staged_param_updates (target_unique_id, param_id, new_value_text) VALUES ('u-101', {FUNCION}, 'x');",
                                                                                                   "REVIT_NO_ENTRA", "es un dato del tipo")):
            with self.subTest(codigo=codigo, dice=dice):
                self.pide("stage_sql", sql=sql)
                self.assertIn(dice, str(self.bloquea(codigo, lambda: programas.propone(APLICA))))
                self.pide("stage_sql", sql="DELETE FROM staged_param_updates;")
        self.assertEqual(self.veces("apply_changes", dryRun=False), 0)

    def test_an_element_someone_else_is_editing_stops_everything_before_asking(self):
        self.prepara(NOTA.format("u-101", "x"), NOTA.format("u-102", "x"))
        self.rv.ajenos.add("u-102")
        fallo = self.bloquea("REVIT_NO_ENTRA", lambda: programas.propone(APLICA))
        self.assertIn("lo está editando otra persona del equipo", fallo.claro)

    def test_a_queue_too_big_for_one_answer_is_read_in_pieces(self):
        for i in range(400):
            self.rv.vivo[1000 + i] = self.rv.vivo[101].__class__(f"m-{i}", "Muros", None, None, {"Comentarios": self.rv.vivo[104].datos["Comentarios"].__class__("String", "a" * 60)}, de=20)
        self.prepara(*[NOTA.format(f"m-{i}", "b" * 90) for i in range(400)])
        with mock.patch.object(programas, "ENSENA", 90_000):
            p = programas.propone(APLICA)
        self.assertIn("1399", p.detalle)
        self.assertIn("en 400 de «Muros»", permiso.claro("usar_programa", APLICA, p)["que"])
        self.assertIn("los 400 y están bien", self.aplica(p))

    def test_too_many_changes_are_not_put_in_front_of_anyone(self):
        self.prepara(*[NOTA.format(f"z-{i}", "x") for i in range(ejecuta_revit.TOPE + 1)])
        self.bloquea("REVIT_MUCHOS", lambda: programas.propone(APLICA))


class AplicarTests(ConRevit):
    def test_it_is_done_once_whole_and_checked_in_the_model(self):
        self.prepara(NOTA.format("u-101", "Revisado"), NUM.format("u-101", ALTO, 3200), NUM.format("u-102", CAUDAL, 85), NUM.format("u-103", ESTRUCTURAL, 1),
                     "INSERT INTO staged_type_changes (target_unique_id, new_type_unique_id) VALUES ('u-102', 't-21');")
        dicho = self.aplica()
        self.assertIn("Hecho y comprobado. He leído en el modelo los 5 y están bien.", dicho)
        self.assertEqual((self.vale(101), round(self.vale(101, "Altura desconectada") * 304.8), self.rv.vivo[102].de), ("Revisado", 3200, 21))
        self.assertEqual(self.veces("apply_changes", dryRun=False, errorPolicy="atomic", docKey="proy-1"), 1)
        f = self.una()
        self.assertEqual((f.op.estado, f.op.veredicto.como, f.op.destino), ("completada", "comprobada", "revit:77:proy-1"))
        self.assertIn("«Torre Norte.rvt» (Revit) · Hacer 5 cambios en el modelo", historial.cuenta({}))
        self.assertEqual([(p["nombre"], p["hechos"]) for p in historial.por_plano("revit")], [("Torre Norte.rvt", 1)])
        self.assertEqual(historial.por_plano("autocad"), [])

    def test_it_is_written_down_before_revit_is_told(self):
        self.prepara(NOTA.format("u-101", "x"))
        visto = []
        self.rv.entre = lambda h, d: visto.append(self.una().op.estado) if h == "apply_changes" and not d["dryRun"] else None
        self.aplica(programas.propone(APLICA))
        self.assertEqual(visto, ["enviando"])

    def test_the_connector_saying_done_is_not_enough(self):
        self.prepara(NOTA.format("u-101", "x"))
        self.rv.miente = True
        fallo = self.bloquea("PLANO_SIN_SABER", self.aplica)
        self.assertIn("El programa dice una cosa y al leerlo se ve otra", str(fallo))
        self.assertIn("Mira el modelo", fallo.claro)
        self.assertEqual(self.una().op.estado, "incierta")
        self.assertTrue(historial.por_aclarar()[0]["dijo_si"])
        self.assertIn("Revit dijo que sí, y al leerlo se ve otra cosa. Hay que mirar el modelo.", historial.cuenta({}))

    def test_a_change_that_only_half_stuck_says_which(self):
        self.prepara(NOTA.format("u-101", "x"), NOTA.format("u-102", "x"))
        self.rv.despues = lambda h, d: setattr(self.rv.vivo[102].datos["Comentarios"], "valor", "otra cosa") if h == "apply_changes" and not d["dryRun"] else None
        dicho = self.aplica()
        self.assertIn("no todo ha quedado como se esperaba. De 2, 1 está bien", dicho)
        self.assertIn("Muro básico: 200 mm (id 102): «Comentarios» pone «otra cosa» y tenía que poner «x»", dicho)
        self.assertIn("no lo repitas por tu cuenta", dicho)

    def test_if_one_fails_nothing_goes_in(self):
        self.prepara(NOTA.format("u-101", "x"), NOTA.format("u-102", "x"))
        p = programas.propone(APLICA)
        self.rv.entre = lambda h, d: self.rv.ajenos.add("u-102") if h == "apply_changes" else None      # alguien lo coge en ese momento
        fallo = self.bloquea("REVIT_DESHECHO", lambda: self.aplica(p))
        self.assertIn("lo está editando otra persona del equipo (Element is checked out by another user.)", str(fallo))
        self.assertEqual((self.vale(101), self.una().op.estado), ("", "fallida"))
        self.assertIn("Falló a la mitad y Revit lo deshizo entero.", historial.cuenta({}))

    def test_what_was_approved_is_what_is_applied(self):
        """Ni lo que se añade a la cola después, ni sobre datos que alguien ha cambiado entre medias, ni en otro modelo."""
        def otro_mas():
            self.pide("stage_sql", sql=NOTA.format("u-102", "de rebote"))

        def alguien():
            self.rv.vivo[101].datos["Comentarios"].valor = "lo ha escrito Ana"

        def otro_modelo():
            self.rv.titulo, self.rv.archivo = "Copia de Torre.rvt", "C:\\Obras\\Copia\\Copia de Torre.rvt"      # de la misma plantilla: su clave es la misma
        for hace, codigo in ((otro_mas, "REVIT_CAMBIO"), (alguien, "REVIT_CAMBIO"), (otro_modelo, "REVIT_OTRO")):
            with self.subTest(hace.__name__):
                self.prepara("DELETE FROM staged_param_updates;", NOTA.format("u-101", "x"))
                p = programas.propone(APLICA)
                hace()
                self.bloquea(codigo, lambda: self.aplica(p))
                self.assertEqual((self.veces("apply_changes", dryRun=False), self.una().op.estado), (0, "fallida"))

    def test_a_twin_model_from_the_same_template_is_told_apart_when_asking_too(self):
        self.prepara(NOTA.format("u-101", "x"))
        real = self.rv.list_revit_instances({})
        self.rv.titulo = "Copia de Torre.rvt"      # la ventana de Revit ya es otra y la lista de abiertos aun no lo dice
        with mock.patch.object(self.rv, "list_revit_instances", lambda d: real):
            self.bloquea("REVIT_OTRO", lambda: programas.propone(APLICA))

    def test_deleting_counts_what_revit_took_along(self):
        self.prepara(BORRA.format("u-103"), NOTA.format("u-103", "da igual, se va"))
        dicho = self.aplica()
        self.assertIn("Hecho y comprobado", dicho)
        self.assertIn("Se ha borrado 1 elemento más, que dependía de lo borrado.", dicho)
        self.assertIn("dependía de lo borrado", historial.cuenta({}))
        self.assertEqual({103, 104} & set(self.rv.vivo), set())

    def test_a_value_that_cannot_be_compared_is_not_called_good_nor_bad(self):
        self.prepara(f"INSERT INTO staged_param_updates (target_unique_id, param_id, new_value_text, value_mode) VALUES ('u-101', {ALTO}, '3100', 'value_string');", NOTA.format("u-102", "x"))
        dicho = self.aplica()
        self.assertIn("Hecho, según el programa. No lo he podido comprobar. De 2, 1 está bien; 1 ha cambiado, pero no sé comparar su valor exacto.", dicho)

    def test_without_a_click_there_is_no_change(self):
        self.prepara(NOTA.format("u-101", "x"))
        self.bloquea("REVIT_PERMISO", lambda: programas.usa(APLICA))
        self.assertEqual(self.vale(101), "")

    def test_if_it_cannot_be_written_down_it_is_not_done(self):
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        with mock.patch.object(almacen, "nueva", side_effect=Fallo("lleno", "ALMACEN_MAL", 507)):
            self.bloquea("PLANO_SIN_ANOTAR", lambda: self.aplica(p))
        self.assertEqual(self.vale(101), "")

    def test_what_one_chat_prepared_is_not_applied_from_another(self):
        uno, otro = trabajos.nuevo("cambia los ductos")["id"], trabajos.nuevo("cambia los muros")["id"]
        with hilo.dentro(uno):
            self.prepara(NOTA.format("u-101", "x"))
        with hilo.dentro(otro):
            for haz in (lambda: programas.propone(APLICA), lambda: self.pide("stage_sql", sql=NOTA.format("u-102", "x"))):
                self.assertIn("Cambia los ductos", str(self.bloquea("REVIT_DE_OTRO", haz)))
        with hilo.dentro(uno):
            self.aplica()
        with hilo.dentro(otro):
            self.pide("stage_sql", sql=NOTA.format("u-102", "x"))


class SinSaberTests(ConRevit):
    def test_silence_with_the_work_done_is_seen_in_the_model(self):
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        self.corta()
        self.assertIn("Está hecho: lo he visto al leerlo", self.aplica(p))

    def test_silence_with_nothing_done_is_not_repeated_by_itself(self):
        hilo.turno("tu_uno")
        self.addCleanup(hilo.turno, "")
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        self.corta(antes=True)
        self.assertIn("No me consta si llegó a empezar", str(self.bloquea("PLANO_NO_CONSTA", lambda: self.aplica(p))))
        self.deja()
        self.bloquea("PLANO_NO_INSISTAS", lambda: programas.propone(APLICA))
        hilo.turno("tu_dos")
        c = permiso.claro("usar_programa", APLICA, programas.propone(APLICA))
        self.assertEqual(c["si"], "Sí, hazlo otra vez")
        self.assertIn("Esto ya lo mandé una vez en este modelo", c["ojo"][0])
        self.assertIn("Hecho y comprobado", self.aplica())

    def test_silence_and_no_answer_after_keeps_the_model_taken_until_it_is_clear(self):
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        self.corta()

        def mudo(h, d):
            if any(x == "apply_changes" and not y["dryRun"] for x, y in self.rv.pedidas[:-1]):
                raise Mal("Revit UI did not become idle within 5s to start operation.")
        self.rv.entre = mudo
        self.assertIn("Puede que el programa siga con ello", str(self.bloquea("PLANO_SIN_SABER", lambda: self.aplica(p))))
        self.assertIn("En Revit hay un cambio mío", manejo.veda({"programa": "Revit.exe", "titulo": "Autodesk Revit"}))
        self.assertEqual(manejo.veda({"programa": "acad.exe", "titulo": "AutoCAD"}), "", "lo de Revit no para AutoCAD")
        self.deja()
        suya, = historial.por_aclarar()
        self.assertEqual((suya["programa"], suya["lugar"], suya["suelta"]), ("Revit", "modelo", True))
        self.assertEqual(montaje.comprueba(suya["id"]), "Lo he mirado: ese cambio sí se hizo.")
        self.assertEqual((historial.por_aclarar(), manejo.veda({"programa": "revit.exe", "titulo": "Autodesk Revit"})), ([], ""))

    def test_nothing_else_is_written_there_meanwhile(self):
        self.prepara(NOTA.format("u-101", "x"))
        self.rv.miente = True
        self.bloquea("PLANO_SIN_SABER", self.aplica)
        self.bloquea("PLANO_SIN_ACLARAR", lambda: programas.propone(self.orden("transform_elements", action="delete", elementIds=[102])))
        self.bloquea("PLANO_SIN_ACLARAR", lambda: programas.propone(self.orden("manage_documents", action="save")))
        self.assertTrue(self.pide("query_sql", sql="SELECT 1", docKey="proy-1"), "leer si")
        self.assertTrue(self.pide("manage_dialogs", action="click"), "y contestar un cuadro, que puede ser lo que lo tiene parado")
        fila = control_cad.busca(self.una().op.id)
        self.assertEqual(control_cad.cierra(fila, "no_se_hizo"), op.DECLARA["no_se_hizo"])
        self.assertTrue(programas.propone(self.orden("transform_elements", action="delete", elementIds=[102])))

    def test_something_long_is_followed_until_it_ends(self):
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        self.rv.lento["apply_changes"] = 3
        self.assertIn("Hecho y comprobado", self.aplica(p))
        self.assertEqual((self.veces("apply_changes", dryRun=False), self.veces("get_job_status")), (1, 4))

    def test_a_dialog_nobody_answers_is_told_by_its_name(self):
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        self.rv.lento["apply_changes"], self.rv.cuadro = 10**6, "Los muros se solapan"
        with mock.patch.object(revit, "CUADRO", 0.05):
            fallo = self.bloquea("PLANO_SIN_SABER", lambda: self.aplica(p))
        self.assertIn("Revit está esperando en un cuadro: «Los muros se solapan»", fallo.claro)
        self.assertEqual((self.una().op.estado, self.veces("apply_changes", dryRun=False)), ("incierta", 1))

    def test_closed_says_so_and_changes_nothing(self):
        self.prepara(NOTA.format("u-101", "x"))
        p = programas.propone(APLICA)
        self.rv.abierto = False
        self.bloquea("PROGRAMA_CERRADO", lambda: self.aplica(p))
        self.assertEqual(self.una().op.estado, "fallida")
        self.bloquea("PROGRAMA_CERRADO", lambda: programas.propone(APLICA))
        self.assertTrue(self.pide("launch_revit"), "y se puede abrir")


class SueltaTests(ConRevit):
    PON = {"action": "set", "actionSummary": "x", "elementIds": [101, 102], "parameters": [{"name": "Comentarios", "value": "ok"}]}

    def test_a_value_is_checked_where_it_was_put(self):
        orden = self.orden("manage_parameters", **self.PON)
        c = permiso.claro("usar_programa", orden, programas.propone(orden))
        self.assertEqual((c["que"], c["puntos"], c["donde"], c["si"]), ("Cambiar «Comentarios» en 2 elementos", ["«Comentarios» pasa a «ok»", "Con número en Revit: 101, 102"], "Revit · Torre Norte.rvt", "Sí, cambiar"))
        self.assertIn("Hecho y comprobado. He leído en el modelo los 2 y están bien.", self.pide("manage_parameters", **self.PON))
        self.assertIn("Hecho y comprobado", self.pide("manage_parameters", **{**self.PON, "parameters": [{"name": "Altura desconectada", "value": 2500, "unit": "mm"}]}))
        self.assertIn("Hecho y comprobado", self.pide("manage_parameters", **{**self.PON, "parameters": [{"name": "Estructural", "value": True}]}))

    def test_what_did_not_stay_is_said_even_if_revit_says_yes(self):
        self.rv.vivo[102].datos["Comentarios"].fijo = True
        dicho = self.pide("manage_parameters", **self.PON)
        self.assertIn("no todo ha quedado como se esperaba", dicho)
        self.assertIn("(id 102): «Comentarios» pone «viejo» y tenía que poner «ok»", dicho)

    def test_a_no_that_comes_as_a_normal_answer_is_a_no(self):
        """El conector contesta bien, y dentro pone que ha fallado. Antes de la 0.89.0, LIV decia que estaba hecho."""
        for herramienta, datos in (("create_elements", {"action": "wall", "actionSummary": "x"}), ("transform_elements", {"action": "move", "elementIds": [999], "actionSummary": "x"}),
                                   ("manage_parameters", {**self.PON, "parameters": [{"name": "Área", "value": 1, "unit": "m2"}]})):
            with self.subTest(herramienta):
                self.bloquea("MCP_FALLO", lambda: self.pide(herramienta, **datos))
                self.assertEqual(self.una().op.estado, "fallida")
        self.assertEqual(historial.por_aclarar(), [], "y no deja el modelo cogido: lo deshizo Revit")
        self.rv.no_deja.add("save")
        self.bloquea("MCP_FALLO", lambda: self.pide("manage_documents", action="save"))

    def test_deleting_is_checked_and_creating_is_believed(self):
        self.assertIn("Hecho y comprobado", self.pide("transform_elements", action="delete", elementIds=[102], actionSummary="x"))
        self.assertIn("Hecho, según el programa. No lo he podido comprobar.", self.pide("create_elements", action="wall", wall={"height": 3000}, actionSummary="x"))

    def test_a_script_that_fails_is_only_doubtful_if_something_moved(self):
        """Sin una operación que lo envuelva, un programa puede fallar a medias: lo dice el contador de cambios de Revit."""
        explica = {"explica": {"titulo": "Ordenar los muros", "cambia": ["Pone nota en cada muro"]}}
        orden = {**self.orden("execute_csharp", code="falla();"), **explica}
        self.pide("sync_db", actionSummary="leer")
        self.bloquea("PLANO_NO_CONSTA", lambda: programas.usa(orden, programas.propone(orden)))
        self.rv.entre = lambda h, d: self.rv._toca() if h == "execute_csharp" else None
        orden["datos"]["code"] = "falla(); otra();"
        self.bloquea("PLANO_SIN_SABER", lambda: programas.usa(orden, programas.propone(orden)))

    def test_a_reading_that_takes_long_comes_back_with_its_answer(self):
        self.rv.lento["export_view_image"] = 2
        self.assertIn('"success": true', self.pide("export_view_image"))

    def test_what_is_not_the_model_does_not_go_to_the_history(self):
        self.pide("manage_dialogs", action="click")
        self.pide("manage_documents", action="save")
        self.assertEqual(almacen.lista(5), [])
        self.pide("manage_documents", action="sync_with_central")
        self.assertEqual(self.una().tarjeta["que"], "Sincronizar con el modelo central")


class CuentasTests(unittest.TestCase):
    def fila(self, **mas):
        return {"clase": "dato", "id": 1, "quien": "Muro", "que": "Dato", "dato": 7, "guarda": "Double", "pone": "x", **mas}

    def test_units_are_learnt_from_what_was_there_and_never_for_temperatures(self):
        filas = [self.fila(habia=100.0, simbolo="L/s"), self.fila(habia=50.0, simbolo="L/s"), self.fila(habia=0.0, simbolo="L/s")]
        antes = [Visto(True, valor=v) for v in (3.5315, 1.76575, 0.0)]
        self.assertAlmostEqual(ev.escalas(filas, antes)["7"], 0.035315)
        self.assertEqual(ev.escalas(filas, [Visto(True, valor=v) for v in (3.5, 1.9, 0.0)]), {}, "si no coinciden, no se sabe")
        self.assertEqual(ev.escalas([self.fila(habia=20.0, simbolo="°C")], [Visto(True, valor=293.15)]), {})

    def test_what_has_to_be_there_depends_on_the_kind_of_value(self):
        for mas, debe in (({"guarda": "Integer", "texto": "Yes"}, (True, 1)), ({"guarda": "Integer", "texto": "Fase 2"}, (False, None)), ({"guarda": "String", "num": 3.0}, (True, "3")),
                          ({"guarda": "ElementId", "elemento": -5}, (True, -1)), ({"modo": "clear"}, (True, 0)), ({"guarda": "String", "modo": "clear"}, (True, "")), ({"texto": "3 m"}, (False, None))):
            with self.subTest(mas=mas):
                self.assertEqual(ev.que_debe(self.fila(**mas)), debe)

    def test_what_is_known_of_each_answer(self):
        mal = lambda t: Fallo(t, "MCP_FALLO", 502)      # noqa: E731
        for fallo, herramienta, datos, sabe in (
                (None, "apply_changes", {}, op.RESPONDIDO), (mal("Revit UI did not become idle within 5s to start 'x'."), "apply_changes", {}, op.RECHAZADO),
                (mal('{"errorCode":"DOC_KEY_MISMATCH"}'), "apply_changes", {}, op.RECHAZADO), (mal('{"errorCode":"APPLY_CHANGES_FATAL"}'), "apply_changes", {}, op.SIN_RESPUESTA),
                (mal("Something odd"), "create_elements", {}, op.REVERTIDO), (mal("Something odd"), "family_parameters", {}, op.SIN_RESPUESTA),
                (mal("x"), "execute_csharp", {"transactionName": "y"}, op.REVERTIDO), (mal("x"), "execute_csharp", {}, op.SIN_RESPUESTA),
                (mal("The operation was canceled."), "create_elements", {}, op.SIN_RESPUESTA), (Fallo("x", "ENLACE_LENTO", 504), "create_elements", {}, op.SIN_RESPUESTA),
                (Fallo("x", "ENLACE_CERRADO", 502), "create_elements", {}, op.RECHAZADO), (ValueError("x"), "create_elements", {}, op.SIN_RESPUESTA)):
            with self.subTest(fallo=str(fallo), herramienta=herramienta):
                self.assertEqual(ev.sabido(fallo, herramienta, datos), sabe)


if __name__ == "__main__":
    unittest.main()
