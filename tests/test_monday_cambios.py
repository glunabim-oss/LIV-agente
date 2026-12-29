"""Un cambio en Monday: apuntado antes, mandado una vez y vuelto a mirar. Tambien cuando se corta a la mitad, que es cuando importa."""
import json
import socket
import unittest
import urllib.error
from unittest import mock

from nucleo import almacen, control_cad, ejecuta_monday as em, evidencia_monday as ev, historial, hilo, lugar, montaje, monday, monday_api, monday_tablero as mt, operaciones as op, programas
from nucleo.errores import Fallo
from nucleo.propuesta import Propuesta
from tests.test_monday_tablero import ConTablero, png


class Conector:
    """El oficial de Monday, con la forma de sus respuestas (github.com/mondaycom/mcp). `corta`: lo hace, o no, y no contesta."""

    def __init__(self, api):
        self.api, self.llamadas, self.corta, self.falla = api, [], "", ""

    def __call__(self, _cual, herramienta, datos, *_a, **_k):
        self.llamadas.append(herramienta)
        if self.falla:
            raise Fallo(self.falla, "MCP_FALLO", 502)
        if self.corta == "antes":
            raise Fallo("El conector ha tardado más de 60 segundos en contestar.", "ENLACE_LENTO", 504)
        dicho = getattr(self, herramienta)(datos)
        if self.corta == "despues":
            raise Fallo("El conector ha tardado más de 60 segundos en contestar.", "ENLACE_LENTO", 504)
        return json.dumps(dicho, ensure_ascii=False)

    def change_item_column_values(self, d):
        valores = json.loads(d["columnValues"])
        if valores.pop("name", None):
            next(x for x in self.api.enteros[str(d["boardId"])]["items"] if x["id"] == str(d["itemId"]))["name"] = json.loads(d["columnValues"])["name"]
        self.api.Estado("", {"t": str(d["boardId"]), "i": str(d["itemId"]), "v": json.dumps(valores)}, "")
        return {"message": f"Item {d['itemId']} successfully updated", "item_id": str(d["itemId"])}

    def create_item(self, d):
        self.api.n += 1
        suyas = {k: x.get("label") or x.get("date") if isinstance(x, dict) else x for k, x in json.loads(d.get("columnValues") or "{}").items()}
        self.api.enteros[str(d["boardId"])]["items"].append({"id": str(self.api.n), "name": d["name"], "group": "g1", "celdas": suyas})
        return {"message": "ok", "item_id": str(self.api.n), "item_name": d["name"], "board_id": str(d["boardId"])}

    def create_items(self, d):
        return {"results": [{"index": i, **(self.create_item({**x, "boardId": d["boardId"]}) if x["name"] != "mala" else {"error": "ColumnValueException"})} for i, x in enumerate(d["items"])]}

    def create_update(self, d):
        return {"message": "ok", "update_id": self.api.Comenta("", {"i": str(d["itemId"]), "b": d["body"]}, "")["create_update"]["id"]}

    def move_item_to_group(self, d):
        next(x for b in self.api.enteros.values() for x in b["items"] if x["id"] == str(d["itemId"]))["group"] = d["groupId"]
        return "ok"

    def delete_item(self, d):
        for b in self.api.enteros.values():
            for x in [x for x in b["items"] if x["id"] == str(d["itemId"])]:
                b["items"].remove(x)
                self.api.borradas[x["id"]] = x["name"]
        return {"message": "ok"}

    def create_notification(self, _d):
        return {"message": "ok"}


class ConCambios(ConTablero):
    def setUp(self):
        super().setUp()
        self.mcp = Conector(self.api)
        parche = mock.patch.object(programas, "pide_a", self.mcp)
        parche.start()
        self.addCleanup(parche.stop)

    def propone(self, herramienta, **datos):
        return Propuesta.de("x", dibujo=em.para_pedir(herramienta, datos))

    def pide(self, herramienta, **datos):
        return em.manda(herramienta, datos, "cambia", self.propone(herramienta, **datos))

    def pago(self, estado="Pagado", tarea=10001):
        return {"boardId": 101, "itemId": tarea, "columnValues": json.dumps({"pago": {"label": estado}})}

    def ultimo(self):
        return almacen.lista(1)[0]


class ComprobadoTests(ConCambios):
    def test_what_is_done_is_read_again_and_said(self):
        for herramienta, datos in (("change_item_column_values", self.pago()), ("create_item", {"boardId": 101, "name": "Loteo Norte", "columnValues": '{"pago": {"label": "Pendiente"}}'}),
                                   ("create_update", {"itemId": 10001, "body": "<p>Enviado &amp; firmado</p>"}), ("move_item_to_group", {"itemId": 10001, "groupId": "g3"}),
                                   ("delete_item", {"itemId": 10004})):
            with self.subTest(herramienta):
                self.assertTrue(self.pide(herramienta, **datos).endswith(" Comprobado en Monday: está así."))
                self.assertEqual((self.ultimo().op.estado, self.ultimo().op.veredicto.como), ("completada", "comprobada"))
        self.assertEqual(self.mcp.llamadas, ["change_item_column_values", "create_item", "create_update", "move_item_to_group", "delete_item"], "cada cosa, una vez")

    def test_it_is_written_down_before_being_sent(self):
        visto = []
        real = self.mcp.change_item_column_values
        self.mcp.change_item_column_values = lambda d: (visto.append([f.op.estado for f in almacen.abiertas("monday::10001")]), real(d))[1]
        self.pide("change_item_column_values", **self.pago())
        self.assertEqual(visto, [["enviando"]])

    def test_people_an_empty_cell_and_a_box_are_checked_too(self):
        for columna, valor in (("resp", {"personsAndTeams": [{"id": 12, "kind": "person"}]}), ("nota", None), ("ok", {"checked": "true"}), ("entrega", {"date": "2027-02-01"}), ("monto", "12.5"), ("name", "Torre 2")):
            with self.subTest(columna):
                self.assertIn("Comprobado", self.pide("change_item_column_values", boardId=101, itemId=10003, columnValues=json.dumps({columna: valor})))

    def test_if_an_automation_changes_it_that_is_said_and_the_task_is_not_left_blocked(self):
        real = self.mcp.change_item_column_values

        def y_luego(d):
            dicho = real(d)
            self.fila("10001")["pago"] = "Pendiente"
            return dicho
        self.mcp.change_item_column_values = y_luego
        dicho = self.pide("change_item_column_values", **self.pago())
        self.assertIn("no coincide: «pago» pone «Pendiente»", dicho)
        self.assertIn("automatización", dicho)
        self.assertEqual((self.ultimo().op.estado, almacen.abiertas()), ("parcial", []))

    def test_if_monday_says_yes_and_nothing_moves_it_is_not_taken_as_done(self):
        self.mcp.change_item_column_values = lambda d: {"message": "ok"}
        self.assertIn("sigue en «Facturado»", self.pide("change_item_column_values", **self.pago()))
        self.assertEqual(almacen.abiertas(), [], "Monday ya ha acabado: no es una duda que haya que aclarar")

    def test_several_at_once_say_which_one_did_not_get_in(self):
        dicho = self.pide("create_items", boardId=101, items=[{"name": "Valle Norte"}, {"name": "mala"}])
        self.assertIn("no coincide", dicho)
        self.assertEqual(self.ultimo().op.estado, "parcial")
        self.assertIn("Comprobado", self.pide("create_items", boardId=101, items=[{"name": "A"}, {"name": "B"}]))

    def test_what_cannot_be_read_is_said_to_be_according_to_monday(self):
        self.assertIn("Hecho, según Monday. No lo he podido comprobar.", self.pide("create_notification", user_id=1))
        p = self.propone("change_item_column_values", **self.pago())
        self.api.sordo = True
        self.assertIn("según Monday", em.manda("change_item_column_values", self.pago(), "cambia", p))

    def test_nothing_is_changed_without_the_click(self):
        self.cae("MONDAY_PERMISO", em.manda, "change_item_column_values", self.pago(), "cambia", None)
        self.cae("MONDAY_PERMISO", mt.sube, self.PAGO)
        self.assertEqual((self.mcp.llamadas, self.api.puesto, self.api.subido), ([], [], []))


class EntreMediasTests(ConCambios):
    def test_if_someone_changes_that_cell_after_the_card_nothing_is_touched(self):
        p = self.propone("change_item_column_values", **self.pago())
        self.fila("10001")["pago"] = "Pendiente"
        dicho = self.cae("MONDAY_CAMBIO", em.manda, "change_item_column_values", self.pago(), "cambia", p)
        self.assertIn("«pago» ponía «Facturado» y ahora pone «Pendiente»", dicho)
        self.assertEqual((self.mcp.llamadas, self.ultimo().op.estado), ([], "fallida"))

    def test_another_cell_of_the_task_may_change(self):
        p = self.propone("change_item_column_values", **self.pago())
        self.fila("10001")["nota"] = "Otra cosa"
        self.assertIn("Comprobado", em.manda("change_item_column_values", self.pago(), "cambia", p))

    def test_uploading_is_only_for_the_file_and_the_task_that_were_shown(self):
        self.manda()
        p = mt.propone(self.PAGO)
        self.manda("otra", png(9))                             # manda otra foto antes de pulsar
        self.cae("MONDAY_CAMBIO", mt.sube, self.PAGO, p)
        p = mt.propone(self.PAGO)
        self.fila("10001")["pago"] = "Pendiente"
        self.cae("MONDAY_CAMBIO", mt.sube, self.PAGO, p)
        self.assertEqual((self.api.subido, self.api.puesto), ([], []))


class CorteTests(ConCambios):
    """La conexion se corta: o llego a hacerse, o no. Desde aqui solo se sabe mirando."""

    def test_if_it_was_done_it_is_said_and_not_repeated(self):
        self.mcp.corta = "despues"
        for herramienta, datos in (("change_item_column_values", self.pago()), ("create_item", {"boardId": 101, "name": "Loteo Norte"}), ("create_update", {"itemId": 10001, "body": "Enviado"}),
                                   ("delete_item", {"itemId": 10004})):
            with self.subTest(herramienta):
                self.assertIn("no contestó, pero lo he vuelto a mirar y SÍ está hecho", self.pide(herramienta, **datos))
        self.assertEqual(len(self.mcp.llamadas), 4)

    def test_if_it_was_not_it_is_said_and_asking_again_needs_another_click(self):
        self.mcp.corta = "antes"
        with self.assertRaises(Fallo) as f:
            self.pide("create_item", boardId=101, name="Loteo Norte")
        self.assertEqual((f.exception.code, self.ultimo().op.estado), ("MONDAY_NO_CONSTA", "no_consta"))
        self.assertIn("sigue como estaba", f.exception.claro)
        self.mcp.corta = ""
        p = self.propone("create_item", boardId=101, name="Loteo Norte")
        self.assertIn("Esto ya lo mandé una vez en este tablero", p.dibujo["repite"]["dice"])
        self.cae("PLANO_YA_MANDADO", em.manda, "create_item", {"boardId": 101, "name": "Loteo Norte"}, "cambia", Propuesta.de("x", dibujo={**p.dibujo, "repite": None}))
        self.assertIn("Comprobado", em.manda("create_item", {"boardId": 101, "name": "Loteo Norte"}, "cambia", p))
        self.assertEqual(sum(x["name"] == "Loteo Norte" for x in self.api.enteros["101"]["items"]), 1)

    def test_in_the_same_turn_the_agent_cannot_insist(self):
        self.mcp.corta = "antes"
        with mock.patch.object(hilo, "turno", return_value="t1"):
            self.cae("MONDAY_NO_CONSTA", lambda: self.pide("change_item_column_values", **self.pago()))
            self.assertIn("en esta tarea", self.cae("PLANO_NO_INSISTAS", lambda: self.pide("change_item_column_values", **self.pago())))

    def test_a_task_with_the_same_name_that_was_already_there_does_not_count_as_done(self):
        self.mcp.corta = "antes"
        self.cae("MONDAY_NO_CONSTA", lambda: self.pide("create_item", boardId=101, name="Torre Norte"))

    def test_without_being_able_to_look_it_is_not_known_and_only_that_task_waits(self):
        p, otra = self.propone("change_item_column_values", **self.pago()), self.propone("change_item_column_values", **self.pago(tarea=10003))
        self.mcp.corta, self.api.sordo = "despues", True
        with self.assertRaises(Fallo) as f:
            em.manda("change_item_column_values", self.pago(), "cambia", p)
        self.assertEqual((f.exception.code, self.ultimo().op.estado), ("MONDAY_SIN_SABER", "incierta"))
        self.assertIn("que mire la tarea", str(f.exception))
        duda, = historial.por_aclarar()
        self.assertEqual((duda["programa"], duda["el"], duda["ese"], duda["dibujo"]), ("Monday", "la tarea", "esa tarea", "Hospital de Talca"))
        self.mcp.corta, self.api.sordo = "", False
        self.assertIn("Comprobado", em.manda("change_item_column_values", self.pago(tarea=10003), "cambia", otra), "las demás tareas siguen libres")
        self.assertEqual(montaje.comprueba(duda["id"]), "Lo he mirado: ese cambio sí se hizo.")
        self.assertEqual(historial.por_aclarar(), [])

    def test_when_the_network_is_back_the_doubt_is_cleared_alone_and_nothing_is_done_twice(self):
        p = self.propone("create_update", itemId=10001, body="Enviado")
        self.mcp.corta, self.api.sordo = "despues", True
        self.cae("MONDAY_SIN_SABER", em.manda, "create_update", {"itemId": 10001, "body": "Enviado"}, "cambia", p)
        self.mcp.corta, self.api.sordo = "", False
        self.cae("MONDAY_YA_ESTA", em.manda, "create_update", {"itemId": 10001, "body": "Enviado"}, "cambia", p)
        self.assertEqual(len(self.api.escrito()["10001"]), 1)

    def test_if_liv_was_closed_in_the_middle_it_is_looked_at_when_coming_back(self):
        self.mcp.change_item_column_values = lambda d: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.pide("change_item_column_values", **self.pago())
        with mock.patch.object(almacen, "ARRANQUE", "otra vez"):
            self.assertIn("En esta tarea hay un cambio de LIV que no se sabe si se hizo", str(control_cad.sin_aclarar(almacen.abiertas()[0])))
            self.assertIn("no dejó ningún cambio", self.propone("change_item_column_values", **self.pago("Pendiente")).dibujo["aclarado"])

    def test_a_no_at_the_door_is_a_no(self):
        for dicho in ("Failed to change column values: User unauthorized (details: {\"code\":\"USER_UNAUTHORIZED\"})", "Failed: Complexity budget exhausted",
                      "Failed: invalid value (details: {\"code\":\"ColumnValueException\"})"):
            with self.subTest(dicho):
                self.mcp.falla = dicho
                self.cae("MCP_FALLO", lambda: self.pide("change_item_column_values", **self.pago()))
                self.assertEqual(self.ultimo().op.estado, "fallida")
        self.mcp.falla = "Failed to change column values: Something strange"
        self.assertIn("Something strange", self.cae("MONDAY_NO_CONSTA", lambda: self.pide("change_item_column_values", **self.pago())), "lo que no se reconoce se mira")

    def test_by_the_api_too(self):
        mt.ver("101")
        for corta, dice in (("despues", None), ("antes", "MONDAY_NO_CONSTA")):
            with self.subTest(corta):
                self.api.corta = {"Estado": corta}
                dato = {"tablero": "101", "tarea": "10003", "nombre": "Torre Norte", "columna": "pago", "valor": "Pagado" if corta == "despues" else "Facturado"}
                if dice:
                    self.cae(dice, mt.cambia_celda, dato)
                else:
                    self.assertEqual(mt.cambia_celda(dato)["fila"]["celdas"]["pago"]["t"], "Pagado")
        self.assertEqual((self.ultimo().tarjeta["mano"], self.fila("10003")["pago"]), (True, "Pagado"))

    def test_the_receipt_goes_up_once_even_if_the_answer_is_lost(self):
        self.manda()
        self.api.corta = {"Sube": "despues"}
        dicho = mt.sube(self.PAGO, mt.propone(self.PAGO))
        self.assertIn("SÍ está hecho", dicho)
        self.assertIn("Comprobado en Monday", dicho)
        self.assertEqual((len(self.api.subido), self.fila("10001")["pago"]), (1, "Pagado"))

    def test_if_the_receipt_is_not_there_the_payment_is_not_marked(self):
        self.manda()
        with mock.patch.object(type(self.api), "Sube", lambda *a: {"add_file_to_column": {"id": "1"}}):
            self.cae("MONDAY_SIN_ARCHIVO", mt.sube, self.PAGO, mt.propone(self.PAGO))
        self.assertEqual(self.fila("10001")["pago"], "Facturado")


class RedTests(unittest.TestCase):
    """Que llego a salir y que no: de eso depende todo lo demas."""

    def codigo(self, exc, consulta="mutation X"):
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=exc), self.assertRaises(Fallo) as f:
            monday_api._una(consulta, "k", 1, {})
        return f.exception.code

    def test_only_what_never_left_is_said_not_to_have_arrived(self):
        for exc in (urllib.error.URLError(socket.gaierror(11001, "x")), urllib.error.URLError(ConnectionRefusedError()), urllib.error.URLError(OSError(10051, "x"))):
            self.assertEqual(self.codigo(exc), "MONDAY_RED")
        for exc in (ConnectionResetError(), urllib.error.URLError(ConnectionResetError()), urllib.error.URLError(BrokenPipeError())):
            self.assertEqual(self.codigo(exc), "MONDAY_CORTE")
            self.assertEqual(self.codigo(exc, "query X"), "MONDAY_RED", "leer no deja nada a medias")
        self.assertEqual(self.codigo(TimeoutError()), "MONDAY_ESPERA")

    def test_what_each_answer_proves(self):
        def con(codigo, dicho="x", clave=""):
            f = Fallo(dicho, codigo, 502)
            f.clave = clave
            return f
        for fallo, varias, debe in ((None, False, op.RESPONDIDO), (con("MONDAY_RED"), True, op.RECHAZADO), (con("MONDAY_CORTE"), False, op.SIN_RESPUESTA), (con("MONDAY_ESPERA"), False, op.SIN_RESPUESTA),
                                    (con("MONDAY_API", clave="InternalServerError 500"), False, op.SIN_RESPUESTA), (con("MONDAY_API", clave="ColumnValueException 200"), False, op.RECHAZADO),
                                    (con("MONDAY_API", clave="ColumnValueException 200"), True, op.SIN_RESPUESTA), (con("ENLACE_LENTO"), False, op.SIN_RESPUESTA), (ValueError(), False, op.SIN_RESPUESTA)):
            self.assertEqual(ev.sabido(fallo, varias), debe, (fallo, varias))


class CeldaTests(unittest.TestCase):
    def test_each_kind_is_compared_as_it_is(self):
        c = lambda tipo, t="", **mas: {"tipo": tipo, "t": t, **mas}                     # noqa: E731
        for quiso, hay, debe in (
                ({"label": "pagado"}, c("status", "Pagado"), True), ({"label": "Pagado"}, c("status", "Facturado"), False), ({"index": 1}, c("status", "Listo", n=1), True),
                ("12.5", c("numbers", "12.50"), True), ("450", c("numbers", "4500"), False), ({"date": "2027-01-04"}, c("date", "2027-01-04 09:00", dia="2027-01-04"), True),
                ({"date": "2027-01-04", "time": "09:00:00"}, c("date", "x", dia="2027-01-04", hora="09:00:00"), True), ({"from": "2027-01-01", "to": "2027-01-09"}, c("timeline", "x", de="2027-01-01", a="2027-01-09"), True),
                ({"personsAndTeams": [{"id": 12}]}, c("people", "Luis", gente=["12"]), True), ({"personsAndTeams": [{"id": 12}]}, c("people", "Ana", gente=["11"]), False),
                ({"labels": ["B", "A"]}, c("dropdown", "A, B", opciones=["A", "B"]), True), ({"checked": "true"}, c("checkbox", "v", si=True), True), ({"item_ids": [7]}, c("board_relation", "", une=["7"]), True),
                (None, c("text", ""), True), (None, c("people", "Ana", gente=["11"]), False), ({}, c("checkbox", "", si=False), True), ({"text": "a  b"}, c("long_text", "a b"), True),
                ({"url": "https://x", "text": "x"}, c("link", "x - https://x"), None), ({"lat": "1", "lng": "2"}, c("location", "x"), None)):
            with self.subTest(quiso=quiso, hay=hay):
                self.assertIs(ev.celda(quiso, hay), debe)


class ContarTests(ConCambios):
    def test_what_was_changed_in_monday_is_told_and_does_not_mix_with_the_plans(self):
        self.pide("change_item_column_values", **self.pago())
        dicho = historial.cuenta({"programa": "monday"})
        self.assertIn("«Hospital de Talca» (Monday) · Cambiar los datos de una tarea", dicho)
        self.assertIn("Hecho y comprobado", dicho)
        self.assertEqual(historial.por_plano(), [])
        uno, = historial.de_monday()
        self.assertEqual((uno["tarea"], uno["tablero"], uno["color"]), ("Hospital de Talca", "Obras en curso", "bien"))

    def test_her_hand_in_the_panel_goes_through_the_same_door(self):
        with mock.patch.object(monday, "_partes", return_value=[{"fila": {"id": "101"}, "tareas": [{"id": "10001", "nombre": "Hospital de Talca", "url": ""}]}]), \
                mock.patch.object(programas, "valida", side_effect=lambda a: (programas.POR_ID["monday"], a["herramienta"], a["datos"], "cambia", {"version": "", "herramientas": []})):
            monday._cambia_tarea({"tablero": "101", "tarea": "10001", "estado": "Listo"})
        self.assertEqual((self.fila("10001")["estado"], self.ultimo().tarjeta["mano"], self.ultimo().op.estado), ("Listo", True, "completada"))

    def test_the_values_are_not_kept_in_what_identifies_the_change(self):
        self.pide("create_update", itemId=10001, body="Un secreto")
        self.assertNotIn("secreto", self.ultimo().op.crudo)
        self.assertTrue(lugar.OPERACIONES.is_file())


if __name__ == "__main__":
    unittest.main()
