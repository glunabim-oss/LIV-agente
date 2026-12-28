"""python -m unittest tests.test_monday_reglas

Las reglas de la guia que comprueba el programa: que paran a tiempo, que no paran de mas, y que despues se mira si quedo."""
import json
import unittest
from unittest import mock

from nucleo import monday, monday_guia as mg, monday_reglas as mr, programas
from nucleo.errores import Fallo
from tests.test_monday_tablero import ConTablero, mt

GUIA = """# Obras en curso
Una obra se cobra cuando llega el dinero.
- Antes de «Pagado»: Monto, Fecha de entrega, Notas
- Antes de «Listo»: Acta firmada
A «Pagado» solo desde «Facturado» o «Pendiente»
No escribir en: Responsable
## Compras
Solo consulta: la lleva Carmen.
"""


class LeerTests(unittest.TestCase):
    def test_only_lines_written_as_rules_are_rules(self):
        r = mr._lee(GUIA)
        self.assertEqual(r["antes"][0], ("Pagado", ["Monto", "Fecha de entrega", "Notas"]))
        self.assertEqual(r["desde"], [("Pagado", ["Facturado", "Pendiente"])])
        self.assertEqual((r["no"], r["consulta"]), (["Responsable"], True))
        self.assertEqual(mr._lee("Antes de cambiarlo se mira.\nEs de solo consulta casi siempre.\nPasa a «Pagado» desde «Facturado»."),
                         {"antes": [], "desde": [], "no": [], "consulta": False, "papeles": False})

    def test_columns_are_the_same_with_or_without_the_small_words(self):
        self.assertTrue(mr._misma("Fecha Pago", "Fecha de pago"))
        self.assertFalse(mr._misma("Monto", "Monto Cancelado"))
        self.assertEqual(mr._estado("Pre-Cierre"), mr._estado("PRE CIERRE"))
        self.assertFalse(mr._misma("% Pactado", "% Cancelado"))

    def test_what_monday_answers_is_compared_as_a_person_would(self):
        for quiso, hay in (("pagado", "Pagado"), ("2027-01-04", "2027-01-04 09:00"), ("4500000", "4500000.0"), ("12,5", "12.5 %")):
            self.assertTrue(mr._igual(quiso, hay), (quiso, hay))
        for quiso, hay in (("Pagado", "Facturado"), ("450", "4500"), ("x", "")):
            self.assertFalse(mr._igual(quiso, hay), (quiso, hay))


class ComprobarTests(ConTablero):
    def setUp(self):
        super().setUp()
        parche = mock.patch.object(mr, "_AVISADO", {})
        parche.start()
        self.addCleanup(parche.stop)
        mg.pon("guia.md", GUIA.replace("Fecha de entrega", "Entrega").encode())

    def conector(self, item, **valores):
        return {"boardId": 101, **({"itemId": item} if item else {}), "columnValues": json.dumps(valores)}

    def test_a_payment_without_what_the_guide_asks_is_not_even_asked(self):
        self.manda()
        dicho = self.cae("GUIA_FALTA", mt.detalle, self.PAGO)
        self.assertIn("antes de «Pagado» falta «Notas»", dicho)
        self.assertNotIn("Monto", dicho, "lo que ya esta puesto no se pide")
        self.assertEqual((self.api.subido, self.api.puesto), ([], []))
        completo = {**self.PAGO, "cambios": [*self.PAGO["cambios"], {"columna": "Notas", "valor": "Factura 120"}]}
        self.assertNotIn("OJO", mt.detalle(completo))
        self.assertIn("Comprobado en Monday: está así.", mt.sube(completo))

    def test_if_the_person_insists_it_goes_on_with_the_warning_written(self):
        self.manda()
        self.cae("GUIA_FALTA", mt.detalle, self.PAGO)
        self.assertIn("OJO, según tu guía: antes de «Pagado» falta «Notas»", mt.detalle(self.PAGO))
        self.assertIn("Subido", mt.sube(self.PAGO))
        otra = {**self.PAGO, "tarea": "10002"}
        self.cae("GUIA_FALTA", mt.detalle, otra)

    def test_changes_through_the_connector_are_checked_too(self):
        self.cae("GUIA_FALTA", mr.del_conector, self.conector(10005, pago={"label": "Facturado"}, ok={"checked": "true"}) | {"columnValues": json.dumps({"resp": {"personsAndTeams": [{"id": 11}]}})})
        self.assertIn("no está en el tablero", self.cae("GUIA_FALTA", mr.del_conector, self.conector(10001, estado={"label": "Listo"})))
        self.assertEqual(mr.del_conector(self.conector(10001, estado={"label": "Detenido"})), [])
        self.assertEqual(mr.del_conector(self.conector(10005, pago={"label": "Pagado"})), [], "ya estaba asi")
        self.assertEqual(mr.del_conector({"boardId": 999}), [])

    def test_a_state_is_reached_only_from_where_the_guide_says(self):
        self.api.enteros["101"]["items"][0]["celdas"].update(pago="Pagado", nota="x")
        mg.pon("guia.md", "# Obras en curso\nA «Pendiente» solo desde «Facturado»".encode())
        dicho = self.cae("GUIA_FALTA", mr.del_conector, self.conector(10001, pago={"label": "Pendiente"}))
        self.assertIn("se pasa desde «Facturado», y está en «Pagado»", dicho)

    def test_a_board_only_to_look_at_is_never_changed(self):
        for _ in range(2):
            self.cae("GUIA_CONSULTA", mr.del_conector, {"boardId": 102, "itemId": 20001, "columnValues": "{}"})
        self.cae("GUIA_CONSULTA", mr.del_conector, {"boardId": 102, "itemName": "Nueva"})

    def test_a_new_task_may_fill_what_later_is_not_touched(self):
        self.assertEqual(mr.del_conector(self.conector(None, resp={"personsAndTeams": [{"id": 11}]})), [])

    def test_the_rule_of_another_board_is_not_applied(self):
        mg.pon("guia.md", b"# Obras en curso norte\nSolo consulta\n# Obras en curso sur\nSolo consulta")
        self.assertEqual(mr.del_conector(self.conector(10001, estado={"label": "Listo"})), [])

    def test_if_it_did_not_stay_it_says_so(self):
        self.assertIn("no coincide: «Pago» sigue en «Facturado»", mr.comprueba("10001", {"pago": "Pagado"}, {"pago": "Pago"}))
        self.assertEqual(mr.comprueba("10001", {"ok": "si"}, {}), "")
        self.api.falla["Filas"] = (500, "", "")
        self.assertIn("No he podido volver a leerla", mr.comprueba("10001", {"pago": "Pagado"}, {}))

    def test_without_a_guide_nothing_is_stopped(self):
        mg.quita()
        self.manda()
        self.assertNotIn("OJO", mt.detalle(self.PAGO))
        self.assertEqual(mr.cuantas(), 0)

    def test_the_window_says_how_many_it_checks(self):
        self.assertEqual(monday.panel()["guia"]["reglas"], 5)


class PermisoTests(ConTablero):
    def test_the_permission_of_the_connector_goes_through_the_rules(self):
        mg.pon("guia.md", b"# Compras\nSolo consulta")
        args = {"programa": "monday", "herramienta": "change_item_column_values", "datos": {}}
        p = programas.POR_ID["monday"]
        for como, para in (("cambia", True), ("lee", False)):
            with mock.patch.object(programas, "valida", return_value=(p, args["herramienta"], {"boardId": 102}, como, {"herramientas": [], "version": ""})):
                if para:
                    with self.assertRaises(Fallo) as fallo:
                        programas.detalle(args)
                    self.assertEqual(fallo.exception.code, "GUIA_CONSULTA")
                else:
                    self.assertIn("Programa: Monday", programas.detalle(args))


if __name__ == "__main__":
    unittest.main()
