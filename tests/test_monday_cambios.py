"""Un cambio en Monday: apuntado antes, mandado una vez y vuelto a mirar. Tambien cuando se corta a la mitad, que es cuando importa."""
import json
import socket
import threading
import unittest
import urllib.error
from unittest import mock

from nucleo import almacen, control_cad, ejecuta_monday as em, evidencia_monday as ev, historial, hilo, lugar, montaje, monday, monday_api, monday_tablero as mt, operaciones as op, programas, sitios
from nucleo.errores import Fallo
from nucleo.propuesta import Propuesta
from tests.test_monday_tablero import ConTablero, png


# Los campos de cada herramienta, copiados de su codigo (github.com/mondaycom/mcp, 85b14f6): obligatorios y opcionales. LIV comprueba
# lo mismo antes de mandar, y una orden a la que le falte uno no llega a salir.
CAMPOS = {"change_item_column_values": ({"boardId": int, "itemId": int, "columnValues": str}, {"createLabelsIfMissing": bool}),
          "create_item": ({"boardId": int, "name": str, "columnValues": str}, {"groupId": str, "createLabelsIfMissing": bool, "parentItemId": int, "duplicateFromItemId": int}),
          "create_items": ({"boardId": int, "items": list}, {}), "create_update": ({"itemId": int, "body": str}, {"mentionsList": str, "parentId": int}),
          "move_item_to_group": ({"itemId": int, "groupId": str}, {}), "delete_item": ({"itemId": int}, {})}


def encaja(herramienta, datos):
    debe, puede = CAMPOS.get(herramienta, ({}, None))
    if puede is None:
        return
    esquema = {"properties": dict.fromkeys({**debe, **puede}, {}), "required": list(debe)}
    t = mock.Mock(input_schema=esquema)
    t.name = herramienta
    programas._encaja(programas.POR_ID["monday"], t, datos)
    for k, x in datos.items():
        assert isinstance(x, {**debe, **puede}[k]), (herramienta, k, x)


class Conector:
    """El oficial de Monday, con la forma de sus respuestas (github.com/mondaycom/mcp). `corta`: lo hace, o no, y no contesta;
    `ciego`: y desde entonces tampoco deja leer."""

    def __init__(self, api):
        self.api, self.llamadas, self.corta, self.falla, self.ciego = api, [], "", "", False

    def __call__(self, _cual, herramienta, datos, *_a, **_k):
        encaja(herramienta, datos)
        self.llamadas.append(herramienta)
        self.api.sordo = self.api.sordo or self.ciego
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

    delete_column = create_notification

    def update_items(self, d):
        for x in d["updates"]:
            self.change_item_column_values(x)
        return {"results": [{"index": i, "item_id": str(x["itemId"])} for i, x in enumerate(d["updates"])]}


class ConCambios(ConTablero):
    def setUp(self):
        super().setUp()
        self.mcp = Conector(self.api)
        parche = mock.patch.object(programas, "pide_a", self.mcp)
        parche.start()
        self.addCleanup(parche.stop)

    def propone(self, herramienta, **datos):
        encaja(herramienta, datos)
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
        self.mcp.ciego = True                                  # lo hace y contesta, pero al ir a mirarlo ya no se puede leer
        self.assertIn("según Monday", self.pide("change_item_column_values", **self.pago()))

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


    def test_without_reading_it_now_nothing_is_written(self):
        """Lo que se leyo para la tarjeta no prueba como esta ahora: alguien puede haberlo cambiado, y sin leer no se sabria."""
        p = self.propone("change_item_column_values", **self.pago())
        self.fila("10001")["pago"] = "Pendiente"
        self.api.sordo = True
        self.cae("MONDAY_SIN_LEER", em.manda, "change_item_column_values", self.pago(), "cambia", p)
        self.assertEqual((self.mcp.llamadas, self.fila("10001")["pago"], self.ultimo().op.estado, almacen.abiertas()), ([], "Pendiente", "fallida", []))
        self.cae("MONDAY_SIN_LEER", lambda: self.propone("change_item_column_values", **self.pago()))
        self.api.sordo = False
        self.cae("MONDAY_CAMBIO", em.manda, "change_item_column_values", self.pago(), "cambia", p)

    def test_a_read_that_fails_once_is_tried_again(self):
        p, real, veces = self.propone("change_item_column_values", **self.pago()), em._lee, []

        def a_la_segunda(*a):
            veces.append(1)
            if len(veces) == 1:
                raise Fallo("x", "MONDAY_ESPERA", 504)
            return real(*a)
        with mock.patch.object(em, "_lee", a_la_segunda):
            self.assertIn("Comprobado", em.manda("change_item_column_values", self.pago(), "cambia", p))
        self.assertEqual(self.mcp.llamadas, ["change_item_column_values"], "se repite leer, no escribir")

    def test_if_the_cell_changes_while_the_file_goes_up_it_is_not_overwritten(self):
        self.manda()
        p, real = mt.propone(self.PAGO), type(self.api).Sube

        def sube(api, *a):
            self.fila("10001")["pago"] = "Pendiente"
            return real(api, *a)
        with mock.patch.object(type(self.api), "Sube", sube):
            self.assertIn("ya está", self.cae("MONDAY_CAMBIO", mt.sube, self.PAGO, p))
        self.assertEqual((len(self.api.subido), self.fila("10001")["pago"]), (1, "Pendiente"))


class SolapeTests(ConCambios):
    """Un cambio de varias tareas y uno de una de ellas tocan lo mismo, aunque su sitio se llame distinto."""

    def varias(self, *ids):
        return {"updates": [{"boardId": 101, "itemId": i, "columnValues": json.dumps({"nota": "x"})} for i in ids]}

    def en_duda(self, herramienta, **datos):
        self.mcp.corta, antes = "antes", self.mcp.corta
        self.cae("MONDAY_SIN_SABER", lambda: self.pide(herramienta, **datos))
        self.mcp.corta = antes
        self.mcp.llamadas.clear()

    def libre(self, tarea):
        self.assertIn("Comprobado", self.pide("change_item_column_values", **self.pago("Pendiente", tarea)))

    def cogida(self, herramienta="change_item_column_values", **datos):
        self.cae("PLANO_SIN_ACLARAR", lambda: self.pide(herramienta, **datos))

    def test_several_in_doubt_hold_each_of_their_tasks_and_no_other(self):
        self.en_duda("update_items", **self.varias(10001, 10002))
        self.cogida(**self.pago())
        self.cogida("create_update", itemId=10002, body="x")
        self.cogida("delete_item", itemId=10002)
        self.assertEqual(self.mcp.llamadas, [])
        self.libre(10003)

    def test_one_in_doubt_holds_any_group_where_it_is(self):
        self.en_duda("change_item_column_values", **self.pago(tarea=10002))
        self.cogida("update_items", **self.varias(10001, 10002))
        self.assertIn("Comprobado", self.pide("update_items", **self.varias(10001, 10003)))
        self.libre(10001)

    def test_the_database_refuses_it_too_even_if_nobody_looked_before(self):
        self.en_duda("update_items", **self.varias(10001, 10002))
        dibujo = {"programa": "monday", "pid": "", "id": "10002", "titulo": "x", "recursos": ["monday::10002"]}
        with self.assertRaises(almacen.Ocupado):
            control_cad.Apunte(dibujo, "monday_celdas", [], [], {"dibujo": "x"}, {"partes": []})

    def test_what_changes_the_board_holds_all_its_tasks_and_creating_does_not(self):
        self.en_duda("delete_column", boardId=101, columnId="nota")
        self.cogida(**self.pago())
        self.cogida("create_update", itemId=10003, body="sin decir de qué tablero es")
        self.assertIn("Comprobado", self.pide("change_item_column_values", boardId=102, itemId=20001, columnValues=json.dumps({"estado": {"label": "Listo"}})))
        control_cad.cierra(almacen.abiertas()[0], "arreglado")
        self.en_duda("create_item", boardId=101, name="Loteo Norte", columnValues="{}")
        self.libre(10003)
        self.cogida("create_item", boardId=101, name="Valle Norte", columnValues="{}")

    def test_a_task_in_doubt_holds_what_changes_its_board(self):
        self.en_duda("create_update", itemId=10001, body="x")
        self.cogida("delete_column", boardId=101, columnId="nota")

    def test_all_the_doubts_in_the_way_are_looked_at(self):
        for i in (10001, 10002):
            self.en_duda("change_item_column_values", **self.pago("Listo", i))
        self.fila("10001")["pago"] = "Listo"
        self.cogida("update_items", **self.varias(10001, 10002, 10003))
        self.assertEqual([f.op.destino for f in almacen.abiertas()], ["monday::10002"], "la que ya se ve hecha queda aclarada")

    def test_one_that_cannot_be_read_and_the_ones_of_before(self):
        quiere = ("monday::1", "~tablero::9:todo")
        self.assertTrue(sitios.choca_rota("tablero::5", quiere), "podia tocarla: no saberlo no es estar libre")
        self.assertFalse(sitios.choca_rota("autocad:7:d1", quiere))
        self.assertTrue(sitios.chocan(sitios.recursos_de("tablero::9", {}), quiere), "sin la lista, cuenta el tablero entero")
        self.assertFalse(sitios.chocan(sitios.recursos_de("tablero::8", {}), quiere))
        self.assertFalse(sitios.chocan(quiere, ("monday::2", "~tablero::9:todo")), "dos tareas del mismo tablero no se estorban")
        self.assertTrue(sitios.chocan(("autocad:7:d1",), ("autocad:7:d1",)))

    def test_two_groups_that_cross_do_not_wait_for_each_other_forever(self):
        uno, otro = ["monday::1", "monday::2"], ["monday::2", "monday::1"]
        hechos = []

        def va(cuales):
            for _ in range(200):
                with em._turno_en(cuales):
                    hechos.append(1)
        hilos = [threading.Thread(target=va, args=(x,), daemon=True) for x in (uno, otro)]
        [h.start() for h in hilos]
        [h.join(20) for h in hilos]
        self.assertEqual(len(hechos), 400)


class CorteTests(ConCambios):
    """La conexion se corta: o llego a hacerse, o no. Desde aqui solo se sabe mirando."""

    def test_if_it_was_done_it_is_said_and_not_repeated(self):
        self.mcp.corta = "despues"
        for herramienta, datos in (("change_item_column_values", self.pago()), ("create_item", {"boardId": 101, "name": "Loteo Norte", "columnValues": "{}"}), ("create_update", {"itemId": 10001, "body": "Enviado"}),
                                   ("delete_item", {"itemId": 10004})):
            with self.subTest(herramienta):
                self.assertIn("no contestó, pero lo he vuelto a mirar y SÍ está hecho", self.pide(herramienta, **datos))
        self.assertEqual(len(self.mcp.llamadas), 4)

    def test_if_monday_answered_with_an_error_and_nothing_moved_asking_again_needs_another_click(self):
        """Contesto: ya ha acabado con ello. No consta que lo hiciera, y repetirlo lo decide la persona."""
        nueva = {"boardId": 101, "name": "Loteo Norte", "columnValues": "{}"}
        self.mcp.falla = "Failed: Something strange"
        with self.assertRaises(Fallo) as f:
            self.pide("create_item", **nueva)
        self.assertEqual((f.exception.code, self.ultimo().op.estado), ("MONDAY_NO_CONSTA", "no_consta"))
        self.assertIn("sigue como estaba", f.exception.claro)
        self.mcp.falla = ""
        p = self.propone("create_item", **nueva)
        self.assertIn("Esto ya lo mandé una vez en este tablero", p.dibujo["repite"]["dice"])
        self.cae("PLANO_YA_MANDADO", em.manda, "create_item", nueva, "cambia", Propuesta.de("x", dibujo={**p.dibujo, "repite": None}))
        self.assertIn("Comprobado", em.manda("create_item", nueva, "cambia", p))
        self.assertEqual(sum(x["name"] == "Loteo Norte" for x in self.api.enteros["101"]["items"]), 1)

    def test_silence_and_nothing_seen_is_not_a_no(self):
        """Perder la respuesta no cancela lo que se mando: puede llegar mas tarde."""
        self.mcp.corta = "antes"
        with self.assertRaises(Fallo) as f:
            self.pide("change_item_column_values", **self.pago())
        self.assertEqual((f.exception.code, self.ultimo().op.estado), ("MONDAY_SIN_SABER", "incierta"))
        self.assertIn("aún no se ve, pero todavía podría llegar", f.exception.claro)
        self.mcp.corta = ""
        self.cae("PLANO_SIN_ACLARAR", lambda: self.pide("change_item_column_values", **self.pago("Pendiente")))
        duda, = historial.por_aclarar()
        self.assertIn("todavía podría hacerlo", duda["riesgo"])
        with self.assertRaises(Fallo) as f:
            montaje.comprueba(duda["id"])
        self.assertIn("aún no se ve hecho", f.exception.claro)
        self.fila("10001")["pago"] = "Pagado"                 # y llega
        self.assertEqual(montaje.comprueba(duda["id"]), "Lo he mirado: ese cambio sí se hizo.")
        self.assertIn("Comprobado", self.pide("change_item_column_values", **self.pago("Pendiente")))
        self.assertEqual(self.mcp.llamadas, ["change_item_column_values"] * 2)

    def test_when_the_line_of_the_connector_itself_breaks_monday_has_not_answered(self):
        for dicho in ("Failed to create item: fetch failed", "Failed to create item: Unknown error", "Failed to create item: Network connection lost."):
            with self.subTest(dicho):
                self.mcp.falla = dicho
                self.cae("MONDAY_SIN_SABER", lambda: self.pide("create_item", boardId=101, name=dicho, columnValues="{}"))
                self.assertTrue(op.puede_seguir(self.ultimo().op))
                control_cad.cierra(self.ultimo(), "no_se_hizo")

    def test_only_the_person_gives_it_up_and_knowing_the_risk(self):
        self.mcp.corta = "antes"
        self.cae("MONDAY_SIN_SABER", lambda: self.pide("change_item_column_values", **self.pago()))
        p = control_cad.propone({"resuelve": "no_se_hizo"})
        self.assertIn("quedaría dos veces", str(control_cad.claro(p)))
        self.assertNotIn("quedaría dos veces", str(control_cad.claro(control_cad.propone({"resuelve": "se_hizo"}))))
        self.assertIn("Ya se puede volver a cambiar esa tarea", control_cad.cambios({"resuelve": "no_se_hizo"}, p))
        self.assertEqual((almacen.abiertas(), self.ultimo().op.declarado), ([], "no_se_hizo"))

    def test_the_same_order_of_a_program_of_this_pc_still_waits_for_it(self):
        """De AutoCAD si se puede saber que ha acabado: ahi lo que diga la persona no basta."""
        with mock.patch.object(control_cad.autocad, "ha_acabado", return_value=False):
            self.assertFalse(control_cad._ha_acabado("autocad:7:d1"))
        self.assertFalse(control_cad._ha_acabado("monday::1"), "de Monday no consta nunca")

    def test_in_the_same_turn_the_agent_cannot_insist(self):
        self.mcp.falla = "Failed: Something strange"
        with mock.patch.object(hilo, "turno", return_value="t1"):
            self.cae("MONDAY_NO_CONSTA", lambda: self.pide("change_item_column_values", **self.pago()))
            self.assertIn("en esta tarea", self.cae("PLANO_NO_INSISTAS", lambda: self.pide("change_item_column_values", **self.pago())))

    def test_a_task_with_the_same_name_that_was_already_there_does_not_count_as_done(self):
        self.mcp.corta = "antes"
        self.cae("MONDAY_SIN_SABER", lambda: self.pide("create_item", boardId=101, name="Torre Norte", columnValues="{}"))

    def test_without_being_able_to_look_it_is_not_known_and_only_that_task_waits(self):
        p, otra = self.propone("change_item_column_values", **self.pago()), self.propone("change_item_column_values", **self.pago(tarea=10003))
        self.mcp.corta, self.mcp.ciego = "despues", True
        with self.assertRaises(Fallo) as f:
            em.manda("change_item_column_values", self.pago(), "cambia", p)
        self.assertEqual((f.exception.code, self.ultimo().op.estado), ("MONDAY_SIN_SABER", "incierta"))
        self.assertIn("que mire la tarea", str(f.exception))
        duda, = historial.por_aclarar()
        self.assertEqual((duda["programa"], duda["el"], duda["ese"], duda["dibujo"]), ("Monday", "la tarea", "esa tarea", "Hospital de Talca"))
        self.mcp.corta, self.mcp.ciego, self.api.sordo = "", False, False
        self.assertIn("Comprobado", em.manda("change_item_column_values", self.pago(tarea=10003), "cambia", otra), "las demás tareas siguen libres")
        self.assertEqual(montaje.comprueba(duda["id"]), "Lo he mirado: ese cambio sí se hizo.")
        self.assertEqual(historial.por_aclarar(), [])

    def test_when_the_network_is_back_the_doubt_is_cleared_alone_and_nothing_is_done_twice(self):
        p = self.propone("create_update", itemId=10001, body="Enviado")
        self.mcp.corta, self.mcp.ciego = "despues", True
        self.cae("MONDAY_SIN_SABER", em.manda, "create_update", {"itemId": 10001, "body": "Enviado"}, "cambia", p)
        self.mcp.corta, self.mcp.ciego, self.api.sordo = "", False, False
        self.cae("MONDAY_YA_ESTA", em.manda, "create_update", {"itemId": 10001, "body": "Enviado"}, "cambia", p)
        self.assertEqual(len(self.api.escrito()["10001"]), 1)

    def test_if_liv_was_closed_in_the_middle_it_is_looked_at_when_coming_back(self):
        self.mcp.change_item_column_values = lambda d: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.pide("change_item_column_values", **self.pago())
        with mock.patch.object(almacen, "ARRANQUE", "otra vez"):
            self.cae("PLANO_SIN_ACLARAR", lambda: self.propone("change_item_column_values", **self.pago("Pendiente")))
            self.assertIn("En esta tarea hay un cambio de LIV que no se sabe si se hizo", str(control_cad.sin_aclarar(almacen.abiertas()[0])))
            self.fila("10001")["pago"] = "Pagado"
            self.assertIn("SÍ se hizo", self.propone("change_item_column_values", **self.pago("Pendiente")).dibujo["aclarado"])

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
        for corta, dice in (("despues", None), ("antes", "MONDAY_SIN_SABER")):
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
