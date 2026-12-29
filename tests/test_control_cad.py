"""Todo lo que LIV escribe en AutoCAD pasa por el mismo control, y no saber no es estar libre."""
import dataclasses
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import ejecuta_cad, control_cad, autocad, almacen, historial, hilo, lugar, manejo, operaciones as op, permiso, plano, procesos, programas
from nucleo.errores import Fallo
from tests.test_historial import LIMPIA, OTRA, ConHistorial, ficha

TARDA = "plugin read timeout; host work may still be running. Inspect its outcome before retrying writes."


class ConOrdenes(ConHistorial):
    def setUp(self):
        super().setUp()
        # Su AutoCAD esta abierto. Sin decirlo, en un Windows de verdad se mira, no hay ninguno, y lo de antes ya no puede seguir.
        for nombre, valor in (("WINDOWS", True), ("_crudos", lambda: [{"pid": 7, "exe": "acad.exe"}])):
            parche = mock.patch.object(procesos, nombre, valor, create=True)
            parche.start()
            self.addCleanup(parche.stop)
        p = programas.POR_ID["autocad"]
        programas.valida.side_effect = lambda a: (p, a["herramienta"], a["datos"], "lee" if a["herramienta"] in p.lee else "script" if a["herramienta"] in p.codigo else "cambia",
                                                 {"version": "2.6.1", "herramientas": []})

    def orden(self, herramienta="dwg_erase_entities", **datos):
        return {"programa": "autocad", "herramienta": herramienta, "datos": datos or {"handles": ["B1"]}}

    def manda(self, orden):
        return programas.usa(orden, programas.propone(orden))

    def falla(self, error, hace=lambda: None, calla=False, herramienta="dwg_erase_entities"):
        """La orden acaba con ese error. `hace`: lo que llego a pasar en el dibujo. `calla`: despues AutoCAD ya no contesta."""
        mudo = []

        def entre(h):
            if h == herramienta:
                hace()
                mudo.append(1)
                raise ficha(error)
            if mudo and calla:
                raise ficha("HOST_BUSY: AutoCAD is busy")
        self.acad.entre = entre

    def bloquea(self, codigo, haz):
        with self.assertRaises(Fallo) as f:
            haz()
        self.assertEqual(f.exception.code, codigo, str(f.exception))
        return f.exception


class RepetirSueltaTests(ConOrdenes):
    def test_a_single_order_follows_the_same_rule(self):
        hilo.turno("tu_uno")
        self.addCleanup(hilo.turno, "")
        antes = programas.propone(self.orden())
        self.falla(TARDA)
        self.bloquea("PLANO_NO_CONSTA", lambda: self.manda(self.orden()))
        self.acad.entre, vieja = lambda h: None, self.una().op.id
        self.bloquea("PLANO_NO_INSISTAS", lambda: programas.propone(self.orden()))
        self.bloquea("PLANO_YA_MANDADO", lambda: programas.usa(self.orden(), antes))
        self.assertEqual(self.una().op.id, vieja, "no ha salido nada mas")
        hilo.turno("tu_dos")
        p = programas.propone(self.orden())
        self.assertIn("OJO: Esto ya lo mandé una vez en este plano", p.detalle)
        claro = permiso.claro("usar_programa", self.orden(), p)
        self.assertEqual((claro["si"], claro["ojo"][0]), ("Sí, hazlo otra vez", p.dibujo["repite"]["dice"]))
        programas.usa(self.orden(), p)
        self.assertEqual((self.una().op.estado, self.una().tarjeta["repite"]), ("completada", vieja))


class SueltaTests(ConOrdenes):
    def test_it_is_written_down_before_it_is_sent(self):
        visto = []
        self.acad.entre = lambda h: h == "dwg_erase_entities" and visto.append(self.una().op.estado)
        self.manda(self.orden())
        self.assertEqual(visto, ["enviando"])
        f = self.una()
        self.assertEqual((f.op.accion, f.op.estado, f.op.veredicto.como, f.tarjeta["que"], f.tarjeta["dibujo"]), ("orden_suelta", "completada", "segun_el_programa", "Borrar 1 objeto", "Planta.dwg"))
        self.assertNotIn("B1", almacen._escribe(f.op), "de los datos queda la huella")
        dicho = historial.cuenta({})
        self.assertIn("Hecho, según el programa. No lo he podido comprobar.", dicho)
        self.assertNotIn("Además, órdenes sueltas", dicho, "no se cuenta dos veces")

    def test_if_it_cannot_be_written_down_it_is_not_sent(self):
        propuesta = programas.propone(self.orden())
        with mock.patch.object(almacen, "nueva", side_effect=Fallo("x", "ALMACEN_DISCO", 500)):
            self.bloquea("PLANO_SIN_ANOTAR", lambda: programas.usa(self.orden(), propuesta))
        self.assertEqual(self.acad.escrito, [])

    def test_without_an_answer_the_same_order_never_goes_out_twice(self):
        """Lo que encontro la auditoria: la orden llegaba dos veces y no constaba en ningun sitio."""
        self.falla(TARDA, calla=True)
        una = programas.propone(self.orden())
        f = self.bloquea("PLANO_SIN_SABER", lambda: programas.usa(self.orden(), una))
        self.assertIn("No lo repitas", str(f))
        self.assertIn("Mira el plano", f.claro)
        self.assertEqual((self.una().op.estado, self.acad.pedido.count("dwg_erase_entities")), ("incierta", 1))
        for otra in (lambda: programas.usa(self.orden(), una), lambda: control_cad.libre(una.dibujo)):
            self.bloquea("PLANO_SIN_ACLARAR", otra)
        self.assertEqual(self.acad.pedido.count("dwg_erase_entities"), 1)

    def test_if_it_answers_afterwards_the_counter_says_whether_it_was_done(self):
        self.falla(TARDA)
        f = self.bloquea("PLANO_NO_CONSTA", lambda: self.manda(self.orden()))
        self.assertIn("no se ve ningún cambio", f.claro)
        self.falla(TARDA, hace=lambda: self.acad.o.pop("B1"))
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden()))
        self.assertEqual(self.una().op.veredicto.repetir, op.SI_LO_RESUELVES)

    def test_an_error_that_changed_nothing_is_just_an_error(self):
        self.falla("Layer 'X' not found")
        f = self.bloquea("MCP_FALLO", lambda: self.manda(self.orden()))
        self.assertIn("not found", str(f))
        self.assertIn("AutoCAD dio un error, y no se ve ningún cambio", historial.cuenta({}))
        self.acad.entre = lambda h: None
        self.manda(self.orden())                  # y se puede seguir

    def test_an_error_halfway_that_did_change_something_is_not_known(self):
        self.falla("Object reference not set", hace=lambda: self.acad.o.pop("B2"))
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden()))
        o, = historial.por_aclarar()
        self.assertEqual((o["estado"], o["suelta"], o["error"]), ("incierta", True, True))

    def test_an_error_does_not_prove_that_nothing_was_written(self):
        """Lo que encontro la segunda auditoria: una exportacion puede dejar su archivo y contestar con un error."""
        with tempfile.TemporaryDirectory() as d:
            sale = Path(d) / "Planta.dxf"
            orden = lambda: self.orden("dwg_export_dxf", output_path=str(sale))      # noqa: E731
            self.falla("export failed: disk quota", hace=lambda: sale.write_text("a medias"), herramienta="dwg_export_dxf")
            f = self.bloquea("PLANO_SIN_SABER", lambda: self.manda(orden()))
            self.assertIn("algo ha cambiado", str(f))
            self.assertEqual(self.una().op.estado, "incierta")

    def test_an_error_with_its_file_untouched_is_a_plain_failure(self):
        with tempfile.TemporaryDirectory() as d:
            sale = Path(d) / "Planta.dxf"
            for antes in (None, "lo de ayer"):
                if antes:
                    sale.write_text(antes)
                self.falla("export failed: bad layer", herramienta="dwg_export_dxf")
                with self.assertRaisesRegex(Fallo, "bad layer"):
                    self.manda(self.orden("dwg_export_dxf", output_path=str(sale)))
                self.assertEqual(self.una().op.estado, "no_consta")

    def test_what_nothing_can_prove_is_not_known(self):
        for herramienta, datos in (("dwg_send_code", {"code": "x"}), ("dwg_export_dxf", {"output_path": r"Z:\no esta\a.dxf"}), ("dwg_export_dxf", {"output_path": "a.dxf"}),
                                   ("dwg_batch_execute", {"commands": [{"cmd": "erase_entities"}, {"cmd": "export_dxf"}]})):
            self.assertIsNone(ejecuta_cad._aparte(herramienta, datos, ""), herramienta)
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(ejecuta_cad._aparte("dwg_export_dxf", {"output_path": str(Path(d) / "sin extension")}, ""), "AutoCAD se la pone: seria otro archivo")
            self.assertIsNone(ejecuta_cad._aparte("dwg_save_drawing", {}, str(Path(d) / "Planta.dwg")), "su propio archivo no se ve")
        self.falla("eval error", herramienta="dwg_set_system_variable")
        self.acad.dwg_get_variables = lambda _d: {"variables": {"OSMODE": 1, "OTRA": "error: no se deja"}}
        f = self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden("dwg_set_system_variable", name="OTRA", value=1)))
        self.assertIn("no puedo comprobar", str(f))

    def test_a_variable_is_looked_at_itself(self):
        vale = {"OSMODE": 1}
        self.falla("failed", hace=lambda: vale.update(OSMODE=4), herramienta="dwg_set_system_variable")
        self.acad.dwg_get_variables = lambda _d: {"variables": dict(vale)}
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden("dwg_set_system_variable", name="osmode", value=4)))
        self.assertEqual(self.una().op.estado, "incierta")
        control_cad.cierra(self.una(), "se_hizo")
        self.falla("failed", herramienta="dwg_set_system_variable")
        with self.assertRaisesRegex(Fallo, "failed"):
            self.manda(self.orden("dwg_set_system_variable", name="osmode", value=9))
        self.assertEqual(self.una().op.estado, "no_consta")

    def test_saving_is_looked_at_in_its_file_and_code_in_nothing(self):
        self.falla(TARDA, herramienta="dwg_save_drawing")
        self.bloquea("PLANO_NO_CONSTA", lambda: self.manda(self.orden("dwg_save_drawing", confirm=True)))      # su archivo esta como estaba
        self.falla(TARDA, herramienta="dwg_save_drawing", hace=lambda: self.archivo_del_dibujo().write_bytes(b"otro"))
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden("dwg_save_drawing", confirm=True)))
        control_cad.cierra(self.una(), "se_hizo")
        with mock.patch.object(ejecuta_cad, "_aparte", return_value=None):
            self.falla(TARDA, herramienta="dwg_save_drawing")
            self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden("dwg_save_drawing", confirm=True)))

    def test_which_orders_show_in_the_drawing(self):
        for datos, deja in (({"commands": [{"cmd": "erase_entities"}]}, True), ({"commands": '[{"cmd": "save_drawing"}]'}, False), ({"commands": "roto"}, False)):
            self.assertEqual(autocad.deja_rastro("dwg_batch_execute", datos), deja)

    def archivo_del_dibujo(self):
        return Path(ejecuta_cad._de_antes({"id": "d1"})[1])

    def test_looking_at_it_later_settles_it(self):
        self.falla(TARDA, calla=True)
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden()))
        self.acad.entre = lambda h: None
        self.assertIn("no dejó nada que se vea", ejecuta_cad.comprueba(self.una().op.id))
        self.assertEqual(self.una().op.estado, "no_consta")

    def test_the_connector_restarting_is_still_one_attempt(self):
        veces = []

        def entre(h):
            if h == "dwg_erase_entities" and not veces:
                veces.append(1)
                raise Fallo("An error occurred invoking 'dwg_erase_entities': TARGET_UNCONFIRMED: verify", "MCP_FALLO", 502)
        self.acad.entre = entre
        self.manda(self.orden())
        self.assertEqual((len(almacen.lista(9)), self.una().op.estado), (1, "completada"))

    def test_every_way_of_writing_is_in_the_list(self):
        """Lo que no lee y no escribe en el dibujo se dice a mano; todo lo demas pasa por el historial."""
        p = programas.POR_ID["autocad"]
        self.assertEqual(autocad.NO_ESCRIBEN - p.lee, {"dwg_open_drawing", "dwg_capture_view_image", "dwg_inspect_view_region"})
        self.assertFalse(autocad.SIN_RASTRO & p.lee)


class DeclaraTests(ConOrdenes):
    def corta_del_todo(self):
        self.falla(TARDA, calla=True)
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden()))
        return control_cad.busca(self.una().op.id)

    def test_saying_how_it_ended_does_not_free_the_drawing_while_autocad_is_silent(self):
        dice = control_cad.cierra(self.corta_del_todo(), "no_se_hizo")
        self.assertIn("puede seguir con ello", dice)
        self.assertEqual((self.una().op.estado, self.una().op.declarado, historial.por_aclarar()), ("declarada", "no_se_hizo", []), "lo dicho queda apuntado y no se pregunta otra vez")
        dibujo = {"pid": 7, "id": "d1", "titulo": "Planta.dwg"}
        f = self.bloquea("PLANO_SIGUE", lambda: control_cad.libre(dibujo))
        self.assertIn("ciérralo", f.claro)
        with self.assertRaises(almacen.Ocupado):
            control_cad.Apunte(dibujo, "plano_autocad", [], [], {})
        self.acad.entre = lambda h: None          # vuelve a contestar: atiende en orden, asi que lo de antes acabo
        control_cad.libre(dibujo)
        self.assertEqual((self.una().op.estado, self.una().op.declarado), ("resuelta_por_ti", "no_se_hizo"))

    def test_if_it_answers_the_click_frees_it_at_once(self):
        fila = self.corta_del_todo()
        self.acad.entre = lambda h: None
        self.assertEqual(control_cad.cierra(fila, "se_hizo"), op.DECLARA["se_hizo"])
        self.assertEqual(self.una().op.estado, "resuelta_por_ti")

    def test_a_closed_autocad_cannot_be_at_it(self):
        fila = self.corta_del_todo()
        with mock.patch.object(procesos, "vive", return_value=False) as vive:
            control_cad.cierra(fila, "no_se_hizo")
        self.assertEqual((vive.call_args.args, self.una().op.estado), (("acad.exe", "7"), "resuelta_por_ti"))

    def test_which_program_is_alive(self):
        hay = [{"pid": 7, "exe": "acad.exe"}, {"pid": 8, "exe": "chrome.exe"}]
        with mock.patch.object(procesos, "WINDOWS", True), mock.patch.object(procesos, "_crudos", side_effect=lambda: hay, create=True):
            self.assertEqual([procesos.vive("acad.exe", x) for x in ("7", "8", "9", "")], [True, False, False, True], "otro programa con ese numero no es aquel")
            hay.clear()
            self.assertIsNone(procesos.vive("acad.exe"), "si Windows no lo dice, no se sabe")


class DanadoTests(ConOrdenes):
    def rompe(self):
        with self.assertRaises(Fallo):
            self.corta(True)
        lugar.OPERACIONES.write_bytes(b"esto no es una base" * 400)

    def test_a_damaged_history_stops_every_way_of_writing_even_after_restarting(self):
        self.rompe()
        dibujo, antes = {"pid": 7, "id": "d1", "titulo": "Planta.dwg"}, len(self.acad.escrito)
        for _vez in range(2):                     # la segunda, con la base nueva ya puesta: como al volver a abrir LIV
            for haz in (lambda: plano.propone(OTRA), lambda: programas.propone(self.orden()), lambda: control_cad.libre(dibujo), lambda: control_cad.Apunte(dibujo, "plano_autocad", [], [], {}),
                        lambda: control_cad.libre({**dibujo, "id": "d9"})):
                f = self.bloquea("HISTORIAL_POR_REVISAR", haz)
        self.assertIn("se ha dañado", f.claro)
        self.assertIn("se ha dañado", manejo.veda({"programa": "acad.exe", "titulo": "Planta.dwg"}), "tampoco con el raton")
        self.assertEqual(len(self.acad.escrito), antes)
        self.assertIn("6 objetos", plano.hace({}), "leer si se puede; aquel cambio si se habia hecho")

    def test_the_mark_goes_first_and_without_it_the_base_stays(self):
        self.rompe()
        with mock.patch.object(lugar, "pon", side_effect=OSError("disco lleno")):
            self.bloquea("ALMACEN_DISCO", lambda: almacen.lista())
        self.assertEqual((almacen.apartadas(), lugar.OPERACIONES.exists()), (0, True))

    def test_what_can_still_be_read_of_it_is_told(self):
        with self.assertRaises(Fallo):
            self.corta(True)
        with mock.patch.object(almacen, "vale", return_value=False):
            almacen._aparta()
        o, = historial.por_aclarar()
        self.assertEqual((o["id"], o["porque"]), ("revisar", "danado"))
        self.assertIn("«Planta.dwg»: Limpiar el plano", o["puntos"][0])

    def test_a_mark_that_cannot_be_read_still_counts(self):
        lugar.REVISAR.write_bytes(b"\xff\xfe{")
        self.bloquea("HISTORIAL_POR_REVISAR", lambda: control_cad.libre({"pid": 7, "id": "d1"}))
        self.assertEqual(historial.por_aclarar()[0]["estado"], "revisar")

    def test_only_the_person_takes_it_off_and_only_if_autocad_is_done(self):
        self.rompe()
        historial.por_aclarar()

        def callado(_h):
            raise ficha("HOST_BUSY: AutoCAD is busy")
        self.acad.entre = callado
        self.bloquea("PLANO_SIGUE", lambda: control_cad.revisa("revisar"))
        self.assertIsNotNone(almacen.por_revisar())
        self.acad.entre = lambda h: None
        self.assertIn("Ya puedo", control_cad.revisa("revisar"))
        self.assertEqual((almacen.por_revisar(), historial.por_aclarar()), (None, []))
        self.manda(self.orden())
        self.bloquea("PLANO_NADA_QUE_ACLARAR", lambda: control_cad.revisa("revisar"))

    def test_an_emptied_file_is_not_a_new_one(self):
        lugar.OPERACIONES.write_bytes(b"")
        os.utime(lugar.OPERACIONES, (1_700_000_000, 1_700_000_000))
        self.bloquea("HISTORIAL_POR_REVISAR", lambda: self.manda(self.orden()))
        almacen.revisado()
        self.manda(self.orden())                  # y no vuelve a saltar

    def test_a_row_that_cannot_be_read_blocks_its_drawing_and_no_other(self):
        with self.assertRaises(Fallo):
            self.corta(True)
        con = sqlite3.connect(lugar.OPERACIONES)
        con.execute("UPDATE operaciones SET cuerpo = '{'")
        con.commit()
        con.close()
        dibujo = {"pid": 7, "id": "d1", "titulo": "Planta.dwg"}
        self.bloquea("PLANO_SIN_ACLARAR", lambda: control_cad.libre(dibujo))
        control_cad.libre({**dibujo, "id": "d2"})
        o, = historial.por_aclarar()
        self.assertEqual((o["estado"], o["que"]), ("ilegible", "Limpiar el plano"))
        control_cad.revisa(o["id"])
        control_cad.libre(dibujo)
        self.assertEqual(almacen.eventos(o["id"])[-1][2:], ("incierta", "resuelta_por_ti", "ILEGIBLE"))


class RatonTests(ConOrdenes):
    def test_the_mouse_does_not_touch_autocad_while_there_is_a_doubt(self):
        acad = {"programa": "acad.exe", "titulo": "Planta.dwg"}
        self.assertEqual(manejo.veda(acad), "")
        self.falla(TARDA, calla=True)
        self.bloquea("PLANO_SIN_SABER", lambda: self.manda(self.orden()))
        self.assertIn("tampoco con el ratón", manejo.veda(acad))
        self.assertEqual(manejo.veda({"programa": "winword.exe", "titulo": "Acta.docx - Word"}), "")
        with mock.patch.object(procesos, "vive", return_value=False):
            self.assertEqual(manejo.veda(acad), "", "aquel AutoCAD ya se cerro: este es otro")


class TurnoTests(ConOrdenes):
    def test_what_a_turn_did_is_known_after_a_restart(self):
        hilo.turno("tu_7")
        self.addCleanup(hilo.turno, "")
        self.manda(self.orden())
        hilo.turno("tu_8")
        self.manda(self.orden(handles=["B2"]))
        self.assertEqual(historial.del_turno("tu_7"), ["Borrar 1 objeto, en «Planta.dwg»: Hecho, según el programa. No lo he podido comprobar."])
        self.assertEqual((historial.del_turno(""), historial.del_turno("tu_9")), ([], []))




class NoInsistasTests(ConHistorial):
    """Lo que no consta si empezo no se pierde ni se repite solo: lo vuelve a pedir la persona."""
    def cae(self):
        with self.assertRaises(Fallo) as f:
            self.corta(hecho=False, vuelve=True)
        return f.exception

    def test_the_agent_cannot_propose_the_same_again_in_the_same_turn(self):
        hilo.turno("tu_uno")
        self.addCleanup(hilo.turno, "")
        self.assertEqual(self.cae().code, "PLANO_NO_CONSTA")
        with self.assertRaises(Fallo) as f:
            plano.propone(LIMPIA)
        self.assertEqual(f.exception.code, "PLANO_NO_INSISTAS")
        plano.propone({"pasos": [{"que": "centrar"}]})                          # otra cosa, si
        hilo.turno("tu_dos")                                                    # la persona ha vuelto a hablar
        ojos = permiso.claro("plano_autocad", LIMPIA, plano.propone(LIMPIA))["ojo"]
        self.assertTrue(any("No me consta si llegó a empezar" in o for o in ojos), ojos)

    def otra_sesion(self):
        """Otro dia: AutoCAD se ha cerrado y abierto, y LIV tambien. El dibujo ya no tiene el mismo numero."""
        real = autocad.confirma
        p = mock.patch.object(autocad, "confirma", side_effect=lambda *a: {**real(*a), "pid": 99})
        p.start()
        self.addCleanup(p.stop)

    def test_repeating_it_takes_a_click_that_names_it_however_long_after(self):
        """Lo que encontro la quinta auditoria: bastaba con decir cualquier otra cosa. Y con reabrir AutoCAD se olvidaba."""
        hilo.turno("tu_uno")
        self.addCleanup(hilo.turno, "")
        self.cae()
        vieja = self.una()
        for _ in range(25):                                                     # mas de las veinte que se miraban
            almacen.nueva([op.crea("autocad:7:otro", "plano_autocad", parametros={"pasos": [{"que": "centrar"}]}, alcance={})], {"dibujo": "Otro.dwg"})
        hilo.turno("tu_dos")
        for sesion_ in ("la misma", "otra"):
            with self.subTest(sesion_):
                if sesion_ == "otra":
                    self.otra_sesion()
                p = plano.propone(LIMPIA)
                claro = permiso.claro("plano_autocad", LIMPIA, p)
                self.assertEqual((p.datos["repite"]["id"], claro["si"]), (vieja.op.id, "Sí, hazlo otra vez"))
                self.assertIn("Esto ya lo mandé una vez en este plano", claro["ojo"][0])
                self.assertIn(historial.nombre(vieja), claro["ojo"][0])

    def test_the_click_is_kept_with_what_it_repeats_and_works_once(self):
        self.cae()
        vieja = self.una().op.id
        dos = [plano.propone(LIMPIA) for _ in range(2)]                         # dos tarjetas iguales delante
        with mock.patch.object(self.acad, "dwg_send_code", side_effect=ficha("plugin read timeout"), create=True), self.assertRaises(Fallo) as f:
            plano.hace(LIMPIA, dos[0])
        self.assertEqual((f.exception.code, self.una().tarjeta["repite"]), ("PLANO_NO_CONSTA", vieja))
        with self.assertRaises(Fallo) as f:
            plano.hace(LIMPIA, dos[1])                                          # ese clic era para repetir la primera, no esta
        self.assertEqual((f.exception.code, self.acad.mandado), ("PLANO_YA_MANDADO", []))
        plano.hace(LIMPIA, plano.propone(LIMPIA))
        self.assertIn("Era repetirlo, y así lo aprobó la persona", historial.cuenta({}))
        self.assertEqual(self.una().op.estado, "completada")

    def test_once_it_is_well_done_there_is_nothing_to_warn_about(self):
        self.cae()
        plano.hace(LIMPIA, plano.propone(LIMPIA))
        self.assertIsNone(control_cad.anterior(autocad.confirma(), "plano_autocad", {"pasos": LIMPIA["pasos"]}))

    def test_a_plan_with_the_same_name_in_another_folder_is_another(self):
        self.cae()
        otro = {"pid": 99, "id": "x", "titulo": "Planta.dwg"}
        pide = lambda archivo: control_cad.anterior(otro, "plano_autocad", {"pasos": LIMPIA["pasos"]}, archivo)       # noqa: E731
        self.assertIsNone(pide("C:/Otra obra/Planta.dwg"))
        self.assertIsNotNone(pide(self.una().tarjeta["archivo"].upper()))
        self.assertIsNotNone(pide(""), "si no se sabe el archivo, se avisa por el nombre")

    def test_the_evidence_of_the_last_ones_is_kept_and_no_more(self):
        with mock.patch.object(almacen, "PRUEBAS", 2):
            for _ in range(4):
                self.cae()
        self.assertEqual([almacen.evidencia(f.op.id) is not None for f in almacen.lista()], [True, True, False, False])
        self.assertEqual([f.op.ocupa for f in almacen.lista()], [False] * 4, "el dibujo queda libre: AutoCAD ya ha contestado")

    def test_the_ones_closed_by_an_older_liv_are_told_as_what_they_are(self):
        self.cae()
        o = self.una().op
        vieja = dataclasses.replace(o, estado="fallida", veredicto=dataclasses.replace(o.veredicto, estado="fallida", repetir=op.SI))
        self.assertTrue(op.no_consta(vieja))
        self.assertEqual(op.se_puede_proponer(vieja), op.SI_LO_PIDES)
        self.assertIn("No me consta si llegó a empezar", historial.como_quedo(vieja))


class ComoAntesTests(unittest.TestCase):
    """Que algo este igual no prueba que no se ejecutara, y asi se dice."""
    def test_a_file_is_also_its_contents(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "a.dxf")
            self.assertEqual(ejecuta_cad._sello(ruta), [])
            with open(ruta, "wb") as f:
                f.write(b"uno")
            antes, s = ejecuta_cad._sello(ruta), os.stat(ruta)
            self.assertIs(ejecuta_cad._aparte_igual({"archivo": ruta, "sello": antes}), True)
            with open(ruta, "wb") as f:
                f.write(b"dos")
            os.utime(ruta, ns=(s.st_atime_ns, s.st_mtime_ns))
            self.assertIs(ejecuta_cad._aparte_igual({"archivo": ruta, "sello": antes}), False, "mismo tamano y misma fecha")
            self.assertIs(ejecuta_cad._aparte_igual({"archivo": ruta, "sello": antes[:2]}), True, "lo apuntado por una version de antes se entiende")
            self.assertIs(ejecuta_cad._aparte_igual({"archivo": ruta, "sello": []}), False, "antes no existia")

    def test_not_seen_is_not_told_as_not_started(self):
        visto, no_empezo = op.dictamina(op.SIN_RESPUESTA, op.SIN_CAMBIOS).dice, op.dictamina(op.RECHAZADO, op.ILEGIBLE).dice
        self.assertIn("No me consta si llegó a empezar", visto)
        self.assertNotIn("no se hizo", visto)
        self.assertEqual(no_empezo, "No se ha hecho.")


del ConHistorial


if __name__ == "__main__":
    unittest.main()
