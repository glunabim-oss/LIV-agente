"""El antes y el despues de un plano: que el dibujo dice la verdad de lo que se borra y de lo que quedo, y que nunca estorba."""
import dataclasses
import json
import os
import unittest
from unittest import mock

from nucleo import autocad, ejecuta_cad, evidencia_cad as ev, guion_cad, historial, permiso, plano, vista_plano
from nucleo.errores import Fallo
from tests.test_plano import PLANTA, Acad, ConPlano

TODO = {"pasos": [{"que": "limpiar", "quitar": ["GAS"]}, {"que": "capas", "cambios": [{"de": ["PUERTA"], "a": "A-DOOR"}]}, {"que": "escalar", "de": "m", "a": "mm"},
                  {"que": "centrar"}]}


class VistaTests(ConPlano):
    def propone(self, **a):
        p = plano.propone(a)
        return p, json.loads(vista_plano.abre(permiso.claro("plano_autocad", a, p)["dibujo"]))

    def test_before_saying_yes_the_card_shows_what_goes(self):
        p, d = self.propone(**TODO)
        self.assertEqual(d["antes"]["cuenta"], {"queda": 4, "capa": 2, "borra": 1})
        self.assertEqual({g: len(x["lineas"]) for g, x in d["antes"]["grupos"].items()}, d["antes"]["cuenta"])
        self.assertIsNone(d["despues"], "aun no se ha hecho: no se ensena como si lo estuviera")
        self.assertEqual((d["antes"]["mide"], d["mide_despues"], d["antes"]["avisos"]), ("10 × 10", "10 000 × 10 000", []))
        self.assertEqual(permiso.vista("plano_autocad", p), "")
        self.assertEqual(self.acad.escrito, [], "dibujar no escribe")

    def test_afterwards_it_is_read_again_from_the_drawing_in_the_same_place(self):
        p, antes = self.propone(**TODO)
        plano.hace(TODO, p)
        cual = permiso.vista("plano_autocad", p)
        d = json.loads(vista_plano.abre(cual))
        self.assertEqual(d["despues"]["cuenta"], {"queda": 4, "capa": 2})
        self.assertEqual((d["despues"]["mide"], d["despues"]["avisos"]), ("10 000 × 10 000", []), "sin nada raro, ningun aviso")
        for g in ("queda", "capa"):                 # escalado y movido, cae donde estaba: se puede comparar
            for a, b in zip(antes["antes"]["grupos"][g]["lineas"], d["despues"]["grupos"][g]["lineas"]):
                self.assertLessEqual(max(abs(x - y) for x, y in zip(a, b)), 1)
        self.assertEqual(historial.por_plano()[0]["cambios"][0]["vista"], cual)

    def test_the_one_that_went_wrong_is_pointed_at(self):
        real = self.acad.hace

        def uno_menos(ordenes):
            for o in ordenes:
                if o["cmd"] == "scale_entities":
                    o["params"]["handles"].remove("B1")
            real(ordenes)
        self.acad.hace = uno_menos
        paso = {"pasos": [{"que": "escalar", "factor": 1.1}]}
        p, _ = self.propone(**paso)
        with self.assertRaises(Fallo):
            plano.hace(paso, p)
        d = json.loads(vista_plano.abre(permiso.vista("plano_autocad", p)))
        self.assertEqual((d["despues"]["cuenta"], len(d["despues"]["grupos"]["mal"]["lineas"])), ({"queda": 6, "mal": 1}, 1))
        self.assertEqual(len(d["despues"]["aros"]), 1)

    def test_what_it_measures_afterwards_is_measured_not_calculated(self):
        """Lo que encontro la tercera auditoria: las medidas del «Después» eran las previstas."""
        real = self.acad.hace

        def a_medias(ordenes):
            for o in ordenes:
                if o["cmd"] == "scale_entities":
                    o["params"]["handles"] = ["A1"]
            real(ordenes)
        self.acad.hace = a_medias
        paso = {"pasos": [{"que": "escalar", "factor": 2}]}
        p, antes = self.propone(**paso)
        with self.assertRaises(Fallo):
            plano.hace(paso, p)
        d = json.loads(vista_plano.abre(permiso.vista("plano_autocad", p)))
        self.assertEqual(antes["mide_despues"], "20 × 20")
        self.assertNotEqual(d["despues"]["mide"], "20 × 20")
        self.assertEqual(d["despues"]["mide"], plano._mide(ev.foto(autocad.pide, 100).objetos))

    def test_the_boxes_afterwards_are_the_ones_in_the_drawing(self):
        self.acad.sin_lineas = True
        self.acad.hace = lambda ordenes: None      # dice que si, y no hace nada
        self.acad.contador = getattr(self.acad, "contador", 0)
        p, antes = self.propone(pasos=[{"que": "limpiar", "quitar": ["GAS"]}, {"que": "capas", "cambios": [{"de": ["PUERTA"], "a": "A-DOOR"}]}])
        hay = ev.foto(autocad.pide, 100)
        como = ev.compara(ev.espera(hay, p.datos["ordenes"]), hay.objetos, .01, hay.objetos)
        d = plano._leido(p.datos, antes, hay, como)
        self.assertEqual(d["cuenta"], {"queda": 4, "mal": 3}, "la que debia borrarse sigue ahi, y las puertas en su capa de antes")
        self.assertEqual(len(d["grupos"]["mal"]["cajas"]), 3)

    def test_without_reading_it_again_it_says_so_and_never_says_after(self):
        p, _ = self.propone(**TODO)
        with mock.patch.object(ejecuta_cad, "foto", side_effect=Fallo("no se deja leer", "PLANO_A_MEDIAS", 502)):
            self.assertIn("No lo he podido comprobar", plano.hace(TODO, p))
        d = json.loads(vista_plano.abre(permiso.vista("plano_autocad", p)))
        self.assertEqual((d["despues"], d["sin_lectura"]), (None, True))

    def test_if_the_drawing_moves_while_it_is_drawn_it_is_said(self):
        p, antes = self.propone(pasos=[{"que": "centrar"}])
        hay = ev.foto(autocad.pide, 100)
        d = plano._leido(p.datos, antes, dataclasses.replace(hay, contador="de antes"), None)
        self.assertTrue(any("ha cambiado mientras lo dibujaba" in a for a in d["avisos"]), d["avisos"])
        self.assertTrue(any("No he podido compararlo" in a for a in d["avisos"]))

    def test_one_ring_for_each_thing_however_many_lines_it_has(self):
        d = vista_plano.reparte({"A": [(1, [0, 0, 10, 0]), (1, [0, 0, 0, 10]), (9, [5, 5])], "B": [(2, [1, 1, 2, 2])]}, lambda h: "mal" if h == "A" else "queda")
        self.assertEqual((d["aros"], len(d["grupos"]["mal"]["lineas"])), ([[5.0, 5.0, 7.1]], 2))

    def test_layers_that_are_off_are_not_drawn_but_are_counted(self):
        capas = self.acad.dwg_list_layers
        self.acad.dwg_list_layers = lambda d: {"layers": [{**c, "is_frozen": c["name"] == "MURO"} for c in capas(d)["layers"]]}
        _, d = self.propone(pasos=[{"que": "centrar"}])
        self.assertEqual((d["antes"]["cuenta"]["queda"], d["antes"]["dibujados"]["queda"]), (7, 5))
        self.assertIn("2 objetos están en capas apagadas", d["antes"]["avisos"][0])

    def test_without_the_lines_there_are_boxes_and_it_says_so(self):
        for sin in ("scripts", "lineas"):
            with self.subTest(sin=sin):
                self.acad = Acad(PLANTA)
                self.acad.sin_lineas = sin == "lineas"
                with mock.patch.object(plano.programas, "con_scripts", return_value=sin != "scripts"):
                    p, d = self.propone(**TODO)
                self.assertEqual({g: len(x["cajas"]) for g, x in d["antes"]["grupos"].items()}, {"queda": 4, "capa": 2, "borra": 1})
                self.assertIn("recuadro", d["antes"]["avisos"][0])
                self.assertIn("Hecho", plano.hace(TODO, p))

    def test_a_drawing_that_fails_never_stops_the_change(self):
        with mock.patch.object(vista_plano, "guarda", side_effect=OSError("disco lleno")):
            p = plano.propone(TODO)
            claro = permiso.claro("plano_autocad", TODO, p)
            self.assertNotIn("dibujo", claro)
            self.assertIn("Hecho", plano.hace(TODO, p))
        self.assertEqual(permiso.vista("plano_autocad", p), "")

    def test_a_very_big_one_says_that_something_is_missing(self):
        with mock.patch.object(plano, "PUNTOS", 15):
            _, d = self.propone(pasos=[{"que": "centrar"}])
        self.assertIn("faltan objetos", d["antes"]["avisos"][0])
        self.assertLess(d["antes"]["dibujados"]["queda"], d["antes"]["cuenta"]["queda"])


class ArchivosTests(ConPlano):
    def test_only_the_last_ones_are_kept_and_only_by_name(self):
        nombres = [vista_plano.nuevo() for _ in range(5)]
        with mock.patch.object(vista_plano, "GUARDA", 3):
            for i, n in enumerate(nombres):
                vista_plano.guarda(n, {"v": i})
                os.utime(vista_plano._ruta(n), (1000 + i, 1000 + i))
            vista_plano.guarda(nombres[4], {"v": 4})
        self.assertEqual([vista_plano.hay(n) for n in nombres], [False, False, True, True, True])
        for malo in ("", None, "../clave", "pv_0", nombres[0]):
            with self.assertRaises(Fallo) as f:
                vista_plano.abre(malo)
            self.assertEqual(f.exception.code, "VISTA_NADA")

    def test_what_is_not_a_drawing_is_refused(self):
        for malo in ("", "no es base64", "aG9sYQ=="):
            with self.assertRaises(Fallo):
                vista_plano.lee(malo)


class GuionTests(unittest.TestCase):
    def test_the_script_that_reads_the_lines_only_reads(self):
        for mal in ("ForWrite", "UpgradeOpen", "Commit(", "Erase(", "TransformBy(matriz", "AppendEntity", "AddNewlyCreated", "SendString", "System.IO.File", "Process"):
            self.assertNotIn(mal, guion_cad.TRAZOS)
        with mock.patch.object(guion_cad, "TRAZOS", guion_cad.TRAZOS + " "), self.assertRaises(Fallo):
            guion_cad.orden_trazos(marco=[0, 0, 1, 1])
        with self.assertRaises(ValueError):
            guion_cad.orden_trazos(code="x")


if __name__ == "__main__":
    unittest.main()
