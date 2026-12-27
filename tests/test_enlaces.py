"""Los enlaces con los conectores, contra un proceso de verdad que se muere o que no acaba nunca.

Lo que se vigila: que uno caído no deje a LIV sin ese programa hasta reiniciarla, que uno de LIV que se pasa del
plazo se pare de verdad, y que un trabajo largo no se cierre por estar callado.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from importlib.util import find_spec
from pathlib import Path

from nucleo import enlaces, medida
from nucleo.errores import Fallo

SERVIDOR = '''
import os, time
from mcp.server.mcpserver import MCPServer
su = MCPServer("fragil")
@su.tool()
def quien() -> str:
    return str(os.getpid())
@su.tool()
def muere() -> str:
    os._exit(3)
@su.tool()
def tarda(papel: str) -> str:
    time.sleep(3)
    open(papel, "w").close()
    return "hecho"
su.run("stdio")
'''


@unittest.skipUnless(find_spec("mcp"), "falta el paquete mcp")
class EnlacesTests(unittest.TestCase):
    def setUp(self):
        sitio = tempfile.TemporaryDirectory()
        self.addCleanup(sitio.cleanup)
        self.sitio = Path(sitio.name)
        (self.sitio / "fragil.py").write_text(SERVIDOR, encoding="utf-8")
        self.suyos = enlaces.Enlaces()
        self.addCleanup(self.suyos.cierra, "fragil")
        self.receta = {"command": sys.executable, "args": [str(self.sitio / "fragil.py")], "env": dict(os.environ)}

    def quien(self):
        self.suyos.abre("fragil", self.receta)
        return self.suyos.llama("fragil", "quien", {}).content[0].text

    def falla(self, codigo, *args, **kw):
        with self.assertRaises(Fallo) as fallo:
            self.suyos.llama("fragil", *args, **kw)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        return str(fallo.exception)

    def test_one_that_dies_is_said_and_the_next_call_opens_another(self):
        primero = self.quien()
        self.falla("ENLACE_CAIDO", "muere", {})
        self.assertFalse(self.suyos.abierto("fragil"))
        self.assertNotEqual(self.quien(), primero)

    def test_one_of_livs_that_takes_too_long_is_stopped_and_one_of_others_is_not(self):
        papel = self.sitio / "hecho"
        self.receta["corta"] = True
        self.quien()
        self.assertIn("lo he parado", self.falla("ENLACE_LENTO", "tarda", {"papel": str(papel)}, plazo=0.5))
        self.assertFalse(self.suyos.abierto("fragil"))
        time.sleep(4)
        self.assertFalse(papel.exists(), "seguía trabajando para nadie")
        del self.receta["corta"]
        self.quien()
        self.assertIn("Puede que lo haya hecho", self.falla("ENLACE_LENTO", "tarda", {"papel": str(papel)}, plazo=0.2))
        self.assertTrue(self.suyos.abierto("fragil"))

    def test_a_long_job_is_not_closed_for_being_quiet(self):
        self.quien()
        self.suyos.aguanta("fragil", 7200)
        self.assertEqual(self.suyos._vivos["fragil"]["aguanta"], 7200)
        self.suyos.aguanta("no-esta", 5)


class MedidaTests(unittest.TestCase):
    def test_the_rows_that_fit_and_never_none(self):
        filas = [{"dice": "a" * 990} for _ in range(40)]
        n = medida.caben(filas, {"obra": "x"}, 40)
        self.assertTrue(10 < n < 15, n)
        self.assertLessEqual(len(json.dumps({"obra": "x", "filas": filas[:n]}, ensure_ascii=False)), medida.CABE + 100)
        self.assertEqual((medida.caben(filas, {}, 3), medida.caben([{"a": "b" * 99_999}], {}, 5), medida.caben([], {}, 5)), (3, 1, 0))

    def test_a_cut_text_says_it_is_cut(self):
        self.assertEqual(medida.corta("corto", 10), "corto")
        self.assertIn("[cortado", medida.corta("x" * 11, 10))


if __name__ == "__main__":
    unittest.main()
