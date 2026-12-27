"""Las rutas que no se miran ni para decir que no."""
import unittest
from pathlib import Path
from unittest import mock

from nucleo import archivos, proyectos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba


class RedTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_a_network_path_is_refused_before_touching_the_disk(self):
        """Solo mirarla haría que Windows llamase a ese servidor y se identificase."""
        no, casa = AssertionError("ha mirado"), archivos.casa()
        with mock.patch.object(archivos, "casa", lambda: casa), mock.patch.object(Path, "resolve", side_effect=no), mock.patch.object(Path, "exists", side_effect=no), mock.patch.object(Path, "stat", side_effect=no):
            for ruta in (r"\\malo.test\x\Clima.ifc", "//malo.test/x", '"\\\\malo.test\\x"', r"\\?\UNC\malo.test\x", r"/\malo.test/x"):
                for mira in (archivos.sin_red, archivos._dentro, proyectos._resuelve):
                    with self.subTest(ruta=ruta, mira=mira.__name__), self.assertRaises(Fallo) as fallo:
                        mira(ruta)
                    self.assertEqual(fallo.exception.status, 403)

    def test_a_path_of_the_person_is_not_taken_for_one(self):
        archivos.sin_red(str(archivos.casa() / "Documentos" / "Clima.ifc"))
        archivos.sin_red("Clima.ifc")


if __name__ == "__main__":
    unittest.main()
