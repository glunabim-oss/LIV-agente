"""Mandar un correo a la Papelera y devolverlo: solo la persona, solo esos, y nunca para siempre."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from nucleo import correo, encargos, herramientas, papelera
from nucleo.errores import Fallo
from tests import buzon as falso
from tests.test_correo import Caso


class PapeleraTests(Caso):
    def setUp(self):
        super().setUp()
        self.cuenta()
        for n in range(3):
            self.buzon.pon(falso.correo("Luis Ortega <luis@acme.test>", asunto=f"Asunto {n}"), leido=bool(n))

    def son(self, carpeta="INBOX"):
        return [m["uid"] for m in self.buzon.carpetas[carpeta]]

    def falla_con(self, codigo, *args):
        with self.assertRaises(Fallo) as caso:
            papelera.borra(*args)
        self.assertEqual(caso.exception.code, codigo)
        return str(caso.exception)

    def test_it_moves_that_mail_and_no_other_and_can_be_undone(self):
        for sabe in ("MOVE UIDPLUS", "UIDPLUS"):
            with self.subTest(sabe):
                self.buzon.sabe = sabe
                antes, marcas = self.son(), self.buzon.marcas_de()
                correo._suelta_buzon()
                hecho = papelera.borra([antes[1]], "Bandeja de entrada")
                self.assertEqual(self.son(), [antes[0], antes[2]])
                self.assertEqual(self.buzon.marcas_de(), {n: marcas[n] for n in self.son()}, "a los demás no se les toca ni una marca")
                self.assertEqual(len(self.son("Papelera")), 1)
                papelera.devuelve(hecho["vuelve"]["n"], hecho["vuelve"]["carpeta"])
                self.assertEqual((len(self.son()), self.son("Papelera")), (3, []))
        self.assertEqual([p for p in self.buzon.pedido if p.startswith("EXPUNGE")], [], "nunca la limpieza general, que se llevaría otros")

    def test_a_whole_conversation_goes_together(self):
        hecho = papelera.borra([3, 1], "")
        self.assertEqual((hecho["hechos"], self.son(), len(hecho["vuelve"]["n"])), (2, [2], 2))

    def test_what_is_in_the_bin_is_never_deleted_for_good(self):
        papelera.borra([1], "")
        self.assertIn("para siempre", self.falla_con("PAPELERA_YA", [1], "papelera"))
        self.assertEqual(self.son("Papelera"), [1])

    def test_a_server_that_could_take_others_with_it_is_not_asked(self):
        self.buzon.sabe = ""
        self.falla_con("PAPELERA_NO_SABE", [1], "")
        self.assertEqual(self.son(), [1, 2, 3])
        self.assertEqual(self.buzon.pidio("UID STORE") + self.buzon.pidio("UID COPY"), [])

    def test_if_the_line_drops_it_says_it_does_not_know(self):
        self.buzon.corta_en = "UID MOVE"
        self.assertIn("no sé si", self.falla_con("PAPELERA_DUDA", [1], ""))

    def test_a_mail_that_is_gone_or_a_strange_number(self):
        self.falla_con("CORREO_NADA", [99], "")
        for raro in (None, [], "1:*", ["1"], [0], [-1], [True], list(range(1, 60))):
            self.falla_con("CORREO_NUMERO", raro, "")
        self.assertEqual(self.son(), [1, 2, 3])

    def test_the_deleted_one_is_not_shown_as_still_open(self):
        correo.lee(2)
        papelera.borra([2], "")
        self.assertIsNone(correo.visto()["abierto"])
        with self.assertRaises(Fallo):
            correo.lee(2)

    def test_only_the_window_gets_here(self):
        quien = [p.name for p in Path(papelera.__file__).parent.glob("*.py") if p.name != "papelera.py"
                 and re.search(r"\bpapelera\.\w|import.*\bpapelera\b", p.read_text(encoding="utf-8"))]
        self.assertEqual(quien, ["servidor.py"], "ninguna herramienta del modelo llega a la Papelera")
        self.assertFalse([h.nombre for h in herramientas.CATALOGO if "papelera" in h.nombre or "borra_correo" in h.nombre])
        self.assertNotIn("correo_borra", encargos.PUEDE)


del Caso


if __name__ == "__main__":
    unittest.main()
