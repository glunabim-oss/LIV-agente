"""SketchUp: el servidor MCP de LIV y el complemento, con un SketchUp de mentira detrás.

SketchUp no se puede abrir aquí: el que contesta es `sketchup_doble.rb`, que carga el complemento de verdad
sobre una API fingida con los nombres de la oficial. Lo que se vigila es que las medidas sean milímetros de
principio a fin, que cada pieza quede como un sólido cerrado, que un cambio sea entero o nada, y que no haya
manera de mandarle código.
"""
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from collections import Counter
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from nucleo import boceto3d, enlaces, lugar, pc, programas
from nucleo import sketchup_mcp as su
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

DOBLE = Path(__file__).with_name("sketchup_doble.rb")
RADIADOR = [{"nombre": "elemento", "forma": "caja", "medidas": [50, 90, 600], "en": [0, 0, 100], "color": "#F2f2f2",
             "repite": {"veces": 13, "paso": [60, 0, 0]}},
            {"nombre": "colector", "forma": "tubo", "diametro": 40, "interior": 34, "largo": 800, "eje": "x", "en": [0, 45, 140]}]


class Caso(unittest.TestCase):
    def falla(self, codigo, hace, *args, **kw):
        with self.assertRaises(Fallo) as fallo:
            hace(*args, **kw)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        return str(fallo.exception)


class PiezasTests(Caso):
    """De medidas a puntos y caras."""

    def test_every_shape_is_a_closed_solid_that_faces_outwards_on_every_axis(self):
        ele = [[0, 0], [100, 0], [100, 50], [50, 50], [50, 100], [0, 100]]
        for eje, cotas in (("x", ((0, -50, -50), (500, 50, 50))), ("y", ((-50, 0, -50), (50, 500, 50))),
                           ("z", ((-50, -50, 0), (50, 50, 500)))):
            for forma, dato, volumen in (
                    ("cilindro", {"diametro": 100, "largo": 500}, 3_882_287), ("tubo", {"diametro": 100, "interior": 80, "largo": 500}, 1_397_624),
                    ("prisma", {"perfil": ele, "largo": 500}, 3_750_000), ("prisma", {"perfil": ele[::-1], "largo": 500}, 3_750_000)):
                with self.subTest(forma=forma, eje=eje):
                    p = su._pieza({"forma": forma, "eje": eje, **dato}, 1)
                    lados = Counter((a, b) for c in p["caras"] for a, b in zip(c, c[1:] + c[:1]))
                    self.assertTrue(all(n == 1 and lados[(b, a)] == 1 for (a, b), n in lados.items()), "no cierra")
                    self.assertAlmostEqual(su.volumen(p["puntos"], p["caras"]), volumen, delta=60)
                    if forma != "prisma":
                        for i in range(3):
                            self.assertAlmostEqual(min(q[i] for q in p["puntos"]), cotas[0][i], places=3)
                            self.assertAlmostEqual(max(q[i] for q in p["puntos"]), cotas[1][i], places=3)

    def cierra(self, p):
        lados = Counter((a, b) for c in p["caras"] for a, b in zip(c, c[1:] + c[:1]))
        self.assertTrue(all(n == 1 and lados[(b, a)] == 1 for (a, b), n in lados.items()), "no cierra")
        self.assertGreater(su.volumen(p["puntos"], p["caras"]), 0, "mira hacia dentro")
        for c in p["caras"]:                      # y cada cara es plana: SketchUp no admite otra cosa
            q = [p["puntos"][i] for i in c]
            n = boceto3d._normal(q)
            fuera = max(abs(sum(n[k] * (r[k] - q[0][k]) for k in range(3))) for r in q)
            self.assertLess(fuera, 0.01, "una cara no es plana")
            self.assertGreater(min(math.dist(a, b) for a, b in zip(q, q[1:] + q[:1])), 0.03, "una arista que SketchUp no vería")

    def test_rounded_shapes_close_with_flat_faces_and_keep_their_size(self):
        frontal = [[52, 174, 6], [225, 191, 600], [398, 174, 6], [390, 92, 10], [225, 70, 600], [60, 92, 10]]
        for dato, mide in (
                ({"forma": "caja", "medidas": [450, 24, 760], "eje": "y", "redondeo": 8, "canto": 6}, [450, 24, 760]),
                ({"forma": "caja", "medidas": [40, 40, 10], "redondeo": 20}, [40, 40, 10]),
                ({"forma": "caja", "medidas": [40, 60, 10], "canto": 2}, [40, 60, 10]),
                ({"forma": "caja", "medidas": [300, 20, 200], "eje": "y", "redondeo": 10, "grosor": 15}, [300, 20, 200]),
                ({"forma": "cilindro", "diametro": 60, "largo": 30, "canto": 5, "eje": "x"}, [30, 60, 60]),
                ({"forma": "cilindro", "diametro": 100, "diametro_final": 60, "largo": 80}, [100, 100, 80]),
                ({"forma": "prisma", "perfil": frontal, "largo": 20, "canto": 4, "eje": "y"}, None),
                ({"forma": "torno", "perfil": [[0, 0], [30, 0], [30, 10], [12, 14], [12, 40], [0, 46]]}, [60, 60, 46]),
                ({"forma": "torno", "perfil": [[30, 0], [30, 10], [10, 12]], "eje": "y"}, [60, 12, 60]),
                ({"forma": "tuberia", "diametro": 125, "codo": 90, "recorrido": [[0, 0, 0], [0, 0, 200], [-200, 0, 200]]}, [262.5, 125, 262.5]),
                ({"forma": "tuberia", "diametro": 20, "recorrido": [[0, 0, 0], [0, 0, 100], [100, 0, 100], [100, 80, 100], [180, 80, 20]]}, None),
                ({"forma": "caja", "medidas": [100, 10, 10], "gira": [0, 0, 90]}, [10, 100, 10])):
            with self.subTest(dato=str(dato)[:80]):
                p = su._pieza(dato, 1)
                self.cierra(p)
                if mide:
                    caja = [max(q[i] for q in p["puntos"]) - min(q[i] for q in p["puntos"]) for i in range(3)]
                    for a, b in zip(caja, mide):
                        self.assertAlmostEqual(a, b, delta=1.5)

    def test_holes_transitions_spheres_and_rounds_close_too(self):
        disco = [[100 * math.cos(2 * math.pi * k / 36), 100 * math.sin(2 * math.pi * k / 36)] for k in range(36)]
        cuadro = [[0, 0, 20], [600, 0, 20], [600, 400, 20], [0, 400, 20]]
        rejilla = {"medidas": [400, 30], "redondeo": 10, "en": [300, 60], "repite": {"veces": 7, "paso": [0, 45]}}
        for dato, volumen in (
                ({"forma": "prisma", "largo": 20, "perfil": disco, "huecos": [{"diametro": 100}, {"diametro": 18, "repite": {"veces": 8, "diametro": 160}}]}, 430_962),
                ({"forma": "prisma", "largo": 5, "eje": "y", "perfil": cuadro, "huecos": [rejilla]}, 781_680),
                ({"forma": "esfera", "diametro": 50}, 63_602), ({"forma": "esfera", "medidas": [20, 60, 8]}, 4_885),
                ({"forma": "transicion", "largo": 300, "desde": {"medidas": [400, 250]}, "hasta": {"diametro": 200}}, 18_768_560),
                ({"forma": "transicion", "largo": 300, "eje": "x", "desde": {"diametro": 200}, "hasta": {"medidas": [100, 300], "en": [50, -60]}}, None)):
            with self.subTest(dato=str(dato)[:80]):
                p, = su._en_ronda(dato, 1)
                self.cierra(p)
                if volumen:
                    self.assertAlmostEqual(su.volumen(p["puntos"], p["caras"]), volumen, delta=volumen / 500)
        for mal in ({"diametro": 60, "en": [10, 50]}, {"diametro": 500, "en": [300, 200]}, {"diametro": 60, "medidas": [1, 1]}, "redondo"):
            self.falla("SKETCHUP_PIEZA", su._pieza, {"forma": "prisma", "largo": 5, "perfil": cuadro, "huecos": [mal]}, 1)
        self.assertIn("se cruza con otro", self.falla("SKETCHUP_PIEZA", su._pieza, {"forma": "prisma", "largo": 5, "perfil": cuadro, "huecos": [
            {"diametro": 60, "en": [100, 100]}, {"diametro": 20, "en": [100, 100]}]}, 1))

    def test_curved_bodies_flat_bars_and_mirrored_halves_close_too(self):
        cojin = {"forma": "secciones", "eje": "z", "secciones": [
            {"a": 0, "medidas": [400, 380], "redondeo": 80}, {"a": 30, "medidas": [480, 460], "redondeo": 90}, {"a": 70, "medidas": [440, 430], "redondeo": 60}]}
        voluta = {"forma": "secciones", "eje": "x", "secciones": [
            {"a": 0, "diametro": 100}, {"a": 60, "medidas": [160, 220], "redondeo": 50, "en": [0, 20]}, {"a": 200, "perfil": [[0, 0], [90, 0], [90, 90, 20], [0, 90]]}]}
        marco = [[-200, 0, 0], [200, 0, 0], [170, 0, 500], [-170, 0, 500]]
        for dato, volumen in ((cojin, None), (voluta, None), ({**cojin, "recto": True}, None),
                              ({"forma": "tuberia", "recorrido": [[0, 0, 0], [0, 0, 300], [200, 0, 300]], "medidas": [40, 10], "redondeo": 3, "codo": 60}, None),
                              ({"forma": "tuberia", "recorrido": [[0, 0, 0], [0, 0, 300]], "medidas": [40, 10]}, 120_000),
                              ({"forma": "tuberia", "recorrido": marco, "medidas": [30, 20], "redondeo": 5, "codo": 50, "cerrado": True}, None),
                              ({"forma": "tuberia", "recorrido": marco, "diametro": 20, "cerrado": True}, None)):
            with self.subTest(dato=str(dato)[:90]):
                for p in su._en_ronda({**dato, "espejo": {"x": 700}}, 1):
                    self.cierra(p)
                    if volumen:
                        self.assertAlmostEqual(su.volumen(p["puntos"], p["caras"]), volumen, delta=1)
        curvo = su._pieza(cojin, 1)["puntos"]
        self.assertEqual([round(f(p[0] for p in curvo)) for f in (min, max)], [-240, 240], "no se pasa de las secciones que se dieron")
        uno, otro = su._en_ronda({"nombre": "pata", "forma": "caja", "medidas": [20, 20, 100], "en": [100, 0, 0], "espejo": "x",
                                  "repite": {"veces": 2, "paso": [30, 50, 0]}}, 1)
        self.assertEqual((otro["nombre"], sorted({p[0] for p in otro["puntos"]}), otro["copias"][1]), ("pata (espejo)", [-120, -100], [-30, 50, 0]))
        for mal in ({**cojin, "espejo": "w"}, {**cojin, "secciones": cojin["secciones"][:1]}, {"forma": "texto", "texto": "A", "alto": 20, "espejo": "x"},
                    {"forma": "tuberia", "recorrido": [[0, 0, 0], [100, 0, 0], [100, 100, 50]], "diametro": 10, "cerrado": True},
                    {"forma": "tuberia", "recorrido": marco, "diametro": 10, "medidas": [10, 10]}):
            self.falla("SKETCHUP_PIEZA", su._en_ronda, mal, 1)
        dicho = self.falla("SKETCHUP_PIEZA", su._pieza, {"forma": "prisma", "largo": 30, "perfil": [[0, 0], [100, 0], [0, 8]], "canto": 5}, 1)
        self.assertRegex(dicho, r"Con \d\.\d sí|Quítalo")

    def test_sides_on_the_same_line_do_not_cross(self):
        grifo = [[0, 0], [20, 0], [20, 22], [70, 22], [70, 50], [46, 50], [46, 60], [60, 60], [60, 70], [20, 70], [20, 60], [34, 60], [34, 50], [0, 50]]
        self.cierra(su._pieza({"forma": "prisma", "largo": 5, "perfil": grifo}, 1))
        for mal in ([[0, 0], [100, 0], [100, 50], [50, 0], [0, 50]], [[0, 0], [10, 10], [10, 0], [0, 10]], [[0, 0], [100, 0], [100, 50], [60, 50], [60, -20], [0, 50]]):
            self.falla("SKETCHUP_PIEZA", su._pieza, {"forma": "prisma", "largo": 5, "perfil": mal}, 1)

    def test_a_text_can_be_turned_within_its_face(self):
        marca = {"nombre": "marca", "forma": "texto", "texto": "LARGO", "alto": 20, "cara": "frente", "en": [0, 0, 0]}
        self.assertNotIn("gira", su._pieza(marca, 1))
        recta, girada = (su._colores([su._pieza({**marca, **g}, 1)])[0]["puntos"] for g in ({}, {"gira": 90}))
        mide = lambda puntos: [round(max(p[i] for p in puntos) - min(p[i] for p in puntos)) for i in (0, 2)]
        self.assertEqual(mide(recta), mide(girada)[::-1])
        self.assertIn("un solo número", self.falla("SKETCHUP_PIEZA", su._pieza, {**marca, "gira": [0, 90, 0]}, 1))

    def test_a_row_can_go_around_too(self):
        hechas = su._en_ronda({"nombre": "t", "forma": "cilindro", "diametro": 6, "largo": 3, "en": [100, 0, 0], "repite": [
            {"veces": 3, "paso": [0, 0, 10]}, {"veces": 2, "paso": [5, 0, 0]}, {"veces": 4, "alrededor": "z"}]}, 1)
        self.assertEqual((len(hechas), len(hechas[0]["copias"])), (4, 6))
        self.assertEqual([[round(v) + 0 for v in c] for c in hechas[1]["copias"][:3]], [[0, 0, 0], [0, 5, 0], [0, 0, 10]])

    def test_a_correction_can_be_a_single_field(self):
        with tempfile.TemporaryDirectory() as sitio, mock.patch.dict(os.environ, {"LIV_SKETCHUP_BUZON": sitio}):
            uno = su.boceto("X", [{"nombre": "a", "forma": "caja", "medidas": [100, 100, 100], "color": "#ff0000", "canto": 5}])[0]["boceto"]
            dos = su.boceto(base=uno, piezas=[{"nombre": "a", "color": "#00ff00"}], vistas=["iso_izquierda", "iso_atras"])[0]["boceto"]
            self.assertEqual(su._lee_boceto(dos)["piezas"], [{"nombre": "a", "forma": "caja", "medidas": [100, 100, 100], "color": "#00ff00", "canto": 5}])
            tres = su.boceto(base=dos, piezas=[{"nombre": "a", "forma": "caja", "medidas": [50, 50, 50]}])[0]["boceto"]
            self.assertNotIn("color", su._lee_boceto(tres)["piezas"][0], "con `forma`, la pieza es la nueva")

    def test_every_wrong_piece_is_told_at_once(self):
        dicho = self.falla("SKETCHUP_PIEZA", su.equipo, "X", [{"nombre": "a", "forma": "nube"}, {"nombre": "b", "forma": "caja", "medidas": [1, 1, 1]},
                                                              {"nombre": "c", "forma": "cilindro", "diametro": 10}])
        self.assertIn("2 piezas mal", dicho)
        self.assertTrue("«a»" in dicho and "«c»" in dicho and "«b»" not in dicho, dicho)

    def test_what_goes_in_a_circle_is_repeated_around(self):
        perno = {"nombre": "perno", "forma": "cilindro", "diametro": 16, "largo": 40, "en": [80, 0, 0], "repite": {"veces": 8, "alrededor": "z"}}
        dato = su.equipo("Brida", [perno, {"nombre": "disco", "forma": "cilindro", "diametro": 200, "largo": 20}])
        self.assertEqual(([p["nombre"] for p in dato["piezas"]][:2], len(dato["piezas"])), (["perno 1", "perno 2"], 9))
        for p in dato["piezas"]:
            self.cierra(p)
        tercero = [sum(q[i] for q in dato["piezas"][2]["puntos"]) / len(dato["piezas"][2]["puntos"]) for i in range(3)]
        self.assertEqual([round(v) for v in tercero], [0, 80, 20])
        with tempfile.TemporaryDirectory() as sitio, mock.patch.dict(os.environ, {"LIV_SKETCHUP_BUZON": sitio}):
            uno = su.boceto("Brida", [perno, {"nombre": "disco", "forma": "cilindro", "diametro": 200, "largo": 20}])[0]
            self.assertEqual(uno["piezas"], ["perno", "disco"], "se corrigen por el nombre que se les puso")
            otro = su.boceto(base=uno["boceto"], quita=["disco"], solo=["perno"])[0]
            self.assertEqual(otro["piezas"], ["perno"])
        for mal in ({"veces": 1, "alrededor": "z"}, {"veces": 4, "alrededor": "w"}, {"veces": 4, "alrededor": "z", "paso": [1, 0, 0]}):
            self.falla("SKETCHUP_PIEZA", su.equipo, "X", [{**perno, "repite": mal}])

    def test_a_rounding_that_does_not_fit_is_said_and_not_drawn_broken(self):
        for dato in ({"forma": "caja", "medidas": [10, 10, 3], "canto": 2}, {"forma": "cilindro", "diametro": 10, "largo": 50, "canto": 5},
                     {"forma": "prisma", "perfil": [[0, 0], [100, 0], [100, 4], [0, 4]], "largo": 50, "canto": 3},
                     {"forma": "torno", "perfil": [[10, 0], [0, 5], [10, 10]]}, {"forma": "torno", "perfil": [[10, 0], [10, 0]]},
                     {"forma": "tuberia", "diametro": 50, "recorrido": [[0, 0, 0], [0, 0, 20], [20, 0, 20]]},
                     {"forma": "tuberia", "diametro": 10, "recorrido": [[0, 0, 0], [0, 0, 50], [0, 0, 0]]},
                     {"forma": "texto", "texto": " ", "alto": 10}, {"forma": "texto", "texto": "A", "alto": 10, "cara": "lado"}):
            with self.subTest(dato=str(dato)[:80]):
                self.falla("SKETCHUP_PIEZA", su._pieza, dato, 1)

    def test_a_sketch_is_seen_corrected_by_name_and_then_placed_as_approved(self):
        with tempfile.TemporaryDirectory() as sitio, mock.patch.dict(os.environ, {"LIV_SKETCHUP_BUZON": sitio}):
            uno, dibujo = su.boceto("Caldera", [{"nombre": "cuerpo", "forma": "caja", "medidas": [450, 377, 763]},
                                                {"nombre": "mando", "forma": "cilindro", "eje": "y", "diametro": 40, "largo": 20, "en": [225, -20, 120]},
                                                {"nombre": "marca", "forma": "texto", "texto": "BAXI", "alto": 30, "en": [225, 0, 300]}])
            self.assertTrue(dibujo.startswith(b"\x89PNG"))
            self.assertEqual(uno["medidas_mm"], "450 × 397 × 763 mm")
            otro, distinto = su.boceto(base=uno["boceto"], quita=["marca"], piezas=[
                {"nombre": "mando", "forma": "cilindro", "eje": "y", "diametro": 60, "largo": 23, "en": [225, -23, 120]},
                {"nombre": "gas", "forma": "tubo", "diametro": 26, "interior": 20, "largo": 30, "en": [127, 282, -30]}])
            self.assertEqual((otro["piezas"], otro["medidas_mm"]), (["cuerpo", "mando", "gas"], "450 × 400 × 793 mm"))
            self.assertNotEqual(dibujo, distinto)
            self.assertEqual(len(su._lee_boceto(uno["boceto"])["piezas"]), 3, "el primero no cambia: puede estar esperando permiso")
            dice, = su.ojo("crear_equipo", {"boceto": otro["boceto"], "sustituye": 7}, Path(sitio))
            self.assertIn("cambia el n.º 7 del modelo por «Caldera», de 450 × 400 × 793 mm", dice)
            self.assertIn("mando", self.falla("SKETCHUP_BOCETO", su.boceto, "X", [{"nombre": "a", "forma": "caja", "medidas": [9, 9, 9]}], solo=["mando"])
                          + "mando")
            self.falla("SKETCHUP_BOCETO", su.boceto, base=uno["boceto"], quita=["no está"])
            self.falla("SKETCHUP_BOCETO", su.boceto, base="../../algo")
            self.falla("SKETCHUP_VISTA", su.boceto, base=uno["boceto"], vistas=["dentro"])

    def test_the_sketch_shows_what_is_in_front_and_hides_what_is_behind(self):
        cubo = {"forma": "caja", "medidas": [100, 100, 100]}
        rojo, azul = {**cubo, "nombre": "a", "color": "#ff0000"}, {**cubo, "nombre": "b", "color": "#0000ff", "en": [0, 200, 0]}
        for vista, gana in (("frente", 0), ("atras", 2)):
            lienzo = boceto3d.pinta(su._colores(su.equipo("X", [rojo, azul])["piezas"]), vista, 200, 200)
            medio = lienzo[100][300:303]
            self.assertEqual(max(range(3), key=lambda i: medio[i]), gana, vista)

    def test_the_box_counts_every_copy(self):
        e = su.equipo("Radiador", RADIADOR)
        self.assertEqual(e["caja"], [[0, 0, 100], [800, 90, 700]])
        self.assertEqual(len(e["piezas"][0]["copias"]), 13)
        rejilla = su.equipo("R", [{"forma": "caja", "medidas": [10, 10, 10], "repite": [
            {"veces": 4, "paso": [20, 0, 0]}, {"veces": 3, "paso": [0, -30, 0]}]}])
        self.assertEqual((len(rejilla["piezas"][0]["copias"]), rejilla["caja"]), (12, [[0, -60, 0], [70, 10, 10]]))

    def test_what_makes_no_sense_is_refused_before_touching_the_model(self):
        caja = {"forma": "caja", "medidas": [1, 1, 1]}
        for codigo, piezas in (
                ("SKETCHUP_PIEZA", []), ("SKETCHUP_PIEZA", "caja"), ("SKETCHUP_PIEZA", [caja] * 201), ("SKETCHUP_PIEZA", [{"forma": "nube"}]),
                ("SKETCHUP_PIEZA", [{**caja, "radio": 3}]), ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [0.6, 0.1, 0.8]}]),
                ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [1, 1]}]), ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [1, True, 1]}]),
                ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [1, float("nan"), 1]}]),
                ("SKETCHUP_PIEZA", [{"forma": "tubo", "diametro": 50, "interior": 49.8, "largo": 10}]),
                ("SKETCHUP_PIEZA", [{"forma": "prisma", "perfil": [[0, 0], [10, 10], [10, 0], [0, 10]], "largo": 10}]),
                ("SKETCHUP_PIEZA", [{"forma": "prisma", "perfil": [[0, 0], [10, 0], [20, 0]], "largo": 10}]),
                ("SKETCHUP_PIEZA", [{**caja, "color": "red"}]), ("SKETCHUP_PIEZA", [{**caja, "repite": {"veces": 700, "paso": [1, 0, 0]}}]),
                ("SKETCHUP_PIEZA", [{**caja, "repite": {"veces": 3, "paso": [0, 0, 0]}}]),
                ("SKETCHUP_PIEZA", [{**caja, "repite": {"veces": 400, "paso": [2, 0, 0]}}] * 2)):
            with self.subTest(piezas=str(piezas)[:90]):
                self.falla(codigo, su.equipo, "X", piezas)
        self.falla("SKETCHUP_NOMBRE", su.equipo, " ", [caja])

    def test_what_the_person_approves_says_the_size_and_doubts_of_a_wrong_unit(self):
        dice, = su.ojo("crear_equipo", {"nombre": "Radiador 600x800", "piezas": RADIADOR})
        self.assertIn("«Radiador 600x800», de 800 × 90 × 600 mm (ancho × fondo × alto), con 14 piezas", dice)
        chico = su.ojo("crear_equipo", {"nombre": "R", "piezas": [{"forma": "caja", "medidas": [2, 2, 1]}]})
        self.assertIn("¿Las medidas estaban en milímetros", chico[1])
        self.assertEqual(su.ojo("crear_equipo", {"nombre": "R", "piezas": 3}), [])
        self.assertIn("BORRA 2", su.ojo("borrar", {"ids": [1, 2]})[0])


class ComplementoTests(unittest.TestCase):
    def test_there_is_no_way_to_send_it_code(self):
        for pieza in programas._PIEZAS_SU:
            codigo = re.sub(r"#.*", "", (programas.SKETCHUP / pieza).read_text(encoding="utf-8"))
            self.assertNotRegex(codigo, r"\b(eval|instance_eval|class_eval|module_eval|send|public_send|__send__|system|exec|spawn|"
                                        r"popen|constantize|const_get|TCPServer|TCPSocket|Socket|open-uri|Net::HTTP|load)\b|`")

    def test_it_only_uses_ruby_that_sketchup_2017_understands(self):
        codigo = (programas.SKETCHUP / "liv_sketchup/main.rb").read_text(encoding="utf-8")
        codigo = re.sub(r"#(?!\{).*", "", codigo)
        self.assertNotRegex(codigo, r"&\.|\.(filter_map|sum|match\?|dig|then|tally|children|transform_values|filter|delete_prefix)\b")

    def test_its_version_is_the_one_shown(self):
        version = programas.POR_ID["sketchup"].revisada.split()[0]
        for pieza in programas._PIEZAS_SU:
            self.assertIn(f"'{version}'", (programas.SKETCHUP / pieza).read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("ruby"), "falta Ruby")
class ConSketchup(Caso):
    def setUp(self):
        casa_de_prueba(self)
        self.casa = Path(tempfile.mkdtemp(prefix="liv-sketchup ñ ")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.plugins = self.casa / "Roaming" / "SketchUp" / "SketchUp 2024" / "SketchUp" / "Plugins"
        self.plugins.parent.mkdir(parents=True)
        for parche in (mock.patch.dict(os.environ, {"APPDATA": str(self.casa / "Roaming"), "LIV_SKETCHUP_BUZON": str(programas._buzon_su())}),
                       mock.patch.object(pc, "carpeta", return_value=self.casa / "Documentos")):
            parche.start()
            self.addCleanup(parche.stop)

    def abre(self, escena="", segundos=25):
        """Un SketchUp con el complemento puesto. Se cierra solo al acabar la prueba."""
        programas._pon_complemento_su(programas._de_sketchup())
        self.diario = self.casa / f"diario-{len(list(self.casa.glob('diario-*')))}.txt"
        with open(self.diario, "wb") as salida:
            suyo = subprocess.Popen([shutil.which("ruby"), "-E", "UTF-8", str(DOBLE), str(self.plugins), str(segundos), escena],
                                    stdout=salida, stderr=subprocess.STDOUT)
        self.addCleanup(suyo.wait)
        self.addCleanup(suyo.kill)
        limite = time.monotonic() + 15
        while not any(v["proceso"] == suyo.pid for v in su.ventanas()):
            self.assertTrue(time.monotonic() < limite and suyo.poll() is None, self.diario.read_text(encoding="utf-8"))
            time.sleep(0.03)
        return suyo


class ModeloTests(ConSketchup):
    def test_an_equipment_goes_in_whole_in_millimetres_and_in_one_undo(self):
        self.abre("mesa")
        antes = su.estado()
        self.assertEqual((antes["modelo"], antes["unidad"], len(antes["elegidos"])), ("Casa", "mm", 1))
        hecho = su.crear("Radiador 600x800", RADIADOR, [3000, 0, 0], 90, "Clima")
        puesto = hecho["puesto"]
        self.assertEqual((puesto["medidas_mm"], puesto["en_mm"], puesto["giro"], puesto["etiqueta"], puesto["contiene"], hecho["piezas"]),
                         ([90, 800, 600], [3000, 0, 0], 90, "Clima", 14, 14))
        dentro = su.mirar(puesto["id"])["objetos"]
        self.assertTrue(all(o["solido"] for o in dentro))
        self.assertEqual(sum(o["volumen_dm3"] for o in dentro if "elemento" in o["nombre"]), 2.7 * 13)
        segundo, = su.colocar("Radiador 600x800", [{"en": [0, 5000, 0]}])["puestos"]
        self.assertEqual((segundo["medidas_mm"], segundo["en_mm"]), ([800, 90, 600], [0, 5000, 0]))
        self.assertEqual(self.diario.read_text(encoding="utf-8").split("\n")[1:3], ["hecho: LIV: crear Radiador 600x800", "hecho: LIV: colocar Radiador 600x800"])
        self.assertEqual(su.revisar()["que_mirar"], [])

    def test_a_better_version_takes_the_place_of_the_old_one(self):
        self.abre("mesa")
        piezas = [{"nombre": "cuerpo", "forma": "caja", "medidas": [450, 24, 760], "eje": "y", "redondeo": 8, "canto": 6, "color": "#f1f2f0"},
                  {"nombre": "visor", "forma": "caja", "medidas": [60, 3, 40], "en": [195, -3, 120], "opacidad": 0.4},
                  {"nombre": "marca", "forma": "texto", "texto": "BAXI", "alto": 20, "relieve": 2, "en": [225, 0, 300], "gira": 90}]
        vieja = su.crear("Caldera", [{"forma": "caja", "medidas": [450, 377, 766]}], [500, 100, 900], 90, "Clima")["puesto"]
        cual = su.boceto("Caldera", piezas)[0]["boceto"]
        nueva = su.crear(boceto_=cual, sustituye=vieja["id"])["puesto"]
        self.assertEqual((nueva["en_mm"], nueva["giro"], nueva["etiqueta"]), ([500, 100, 900], 90, "Clima"))
        quedan = su.mirar()["objetos"]
        self.assertEqual(len(quedan), 3)
        self.assertNotIn(vieja["id"], [o["id"] for o in quedan])
        dentro = {o["nombre"]: o for o in su.mirar(nueva["id"])["objetos"]}
        self.assertEqual(len(dentro), 3)
        marca = next(o for n, o in dentro.items() if n not in ("cuerpo", "visor"))
        self.assertEqual(marca["medidas_mm"], [20, 2, 56], "girada un cuarto, mirando al frente")
        self.assertEqual(marca["esquina_mm"][1:], [-2, 272], "apoyada en el frontal y centrada, tambien girada")
        self.assertEqual([q["que"][:12] for q in su.revisar()["que_mirar"]], [], "lo que pone LIV pasa su propia revisión")
        self.assertIn("Mira el modelo otra vez", self.falla("SKETCHUP_NO", su.crear, boceto_=cual, sustituye=vieja["id"]))
        self.assertEqual(su.mirar()["total"], 3)

    def test_an_old_add_on_asks_to_reopen_sketchup(self):
        self.abre("mesa")
        with mock.patch.object(su, "_cual", return_value={"complemento": "1.0.0"}):
            dice = self.falla("SKETCHUP_VIEJO", su.crear, "X", [{"forma": "caja", "medidas": [9, 9, 9], "opacidad": 0.5}])
        self.assertIn("vuelva a abrir", dice)
        self.assertEqual(su.mirar()["total"], 2)

    def test_moving_turning_and_deleting_only_touch_what_is_loose_and_unlocked(self):
        self.abre("mesa")
        mesa, quieta = su.mirar()["objetos"]
        movida, = su.mover([mesa["id"]], [100, 200, 0], 90)["movidos"]
        self.assertEqual((movida["medidas_mm"], movida["giro"]), ([600, 1000, 700], 90))
        self.assertEqual(movida["esquina_mm"], [300, 0, 0], "gira alrededor de su centro")
        self.assertIn("bloqueado", self.falla("SKETCHUP_NO", su.borrar, [mesa["id"], quieta["id"]]))
        self.assertEqual(su.mirar()["total"], 2, "o todo o nada")
        radiador = su.crear("Radiador", RADIADOR)["puesto"]
        pieza = su.mirar(radiador["id"])["objetos"][0]
        self.assertIn("dentro de otro", self.falla("SKETCHUP_NO", su.mover, [pieza["id"]], [1, 0, 0]))
        self.assertEqual(su.borrar([mesa["id"]]), {"borrados": ["Mesa"]})
        self.assertIn("Mira el modelo otra vez", self.falla("SKETCHUP_NO", su.borrar, [mesa["id"]]))
        self.falla("SKETCHUP_IDS", su.borrar, ["1"])
        self.falla("SKETCHUP_MEDIDA", su.mover, [1])

    def test_a_piece_with_details_too_fine_for_sketchup_still_closes(self):
        # Dos puntos a dos centesimas de milimetro: a su tamaño, SketchUp no hace esa arista.
        self.abre()
        dato = su.equipo("Placa", [{"forma": "caja", "medidas": [100, 100, 10], "nombre": "chapa de fondo"}])
        base = [(0, 0), (100, 0), (100, 100), (0.02, 100), (0, 99.99)]
        dato["piezas"][0]["puntos"] = [[x, y, z] for z in (0, 10) for x, y in base]
        dato["piezas"][0]["caras"] = [[4, 3, 2, 1, 0], [5, 6, 7, 8, 9]] + [[k, (k + 1) % 5, (k + 1) % 5 + 5, k + 5] for k in range(5)]
        dato["caja"] = [[0, 0, 0], [100, 100, 10]]
        hecho = su._pide("crea", dato)
        self.assertEqual(hecho["abiertas"], [])
        pieza = su.mirar(su.mirar()["objetos"][-1]["id"])["objetos"][0]
        self.assertEqual((pieza["medidas_mm"], pieza.get("solido", True)), ([100, 100, 10], True))

    def test_one_open_piece_does_not_throw_away_the_whole_equipment(self):
        self.abre()
        dato = su.equipo("Dos cajas", [{"forma": "caja", "medidas": [100, 100, 100], "nombre": "cuerpo"},
                                       {"forma": "caja", "medidas": [100, 100, 100], "en": [200, 0, 0], "nombre": "tapa"}])
        dato["piezas"][1]["caras"].pop()
        self.assertEqual(su._pide("crea", dato)["abiertas"], ["tapa"])
        with mock.patch.object(su, "equipo", return_value=dato):
            dicho = su.crear("Dos cajas", [])
        self.assertIn("no ha cerrado como sólido: tapa. Se ven bien", dicho["comprobado"])
        # El complemento de antes no sabe: se dice que hacer, y que el dibujo no se pierde.
        with mock.patch.object(su, "_pide", side_effect=su.Fallo("«tapa» no ha quedado como un sólido cerrado, así que no he puesto nada.", "SKETCHUP_NO", 409)):
            self.assertIn("vuelve a abrirlo", self.falla("SKETCHUP_VIEJO", su.crear, "Caja", [{"forma": "caja", "medidas": [100, 100, 100]}]))

    def test_what_does_not_come_out_leaves_the_model_as_it_was(self):
        self.abre()
        dato = su.equipo("Caja", [{"forma": "caja", "medidas": [100, 100, 100]}])
        dato["caja"][1][0] = 200
        self.assertIn("medidas pedidas", self.falla("SKETCHUP_NO", su._pide, "crea", dato))
        self.assertEqual(su.mirar()["total"], 0)
        self.assertIn("no hay ningún componente", self.falla("SKETCHUP_NO", su.colocar, "Caja", [{"en": [0, 0, 0]}]))
        self.assertIn("no sabe hacer", self.falla("SKETCHUP_NO", su._pide, "formatea"))

    def test_the_review_finds_what_is_wrong(self):
        self.abre("desastre")
        visto = {q["que"].split(":")[0].split(",")[0]: q for q in su.revisar()["que_mirar"]}
        self.assertEqual({k: q["cuantos"] for k, q in visto.items()}, {
            "hay geometría suelta en el modelo": 4, "no son sólidos cerrados": 1, "están repetidos": 1, "tienen una medida rara": 1,
            "están escalados": 1, "están en espejo": 1, "están girados fuera de los ejes; mira si es a propósito": 1, "no tienen nombre propio": 1})
        self.assertIn("escala 2 × 1 × 1", visto["están escalados"]["cuales"][0])
        self.assertIn("Mesa en espejo", visto["están en espejo"]["cuales"][0])

    def test_a_picture_puts_the_camera_back(self):
        suyo = self.abre("mesa")
        dibujo = su.ver("planta")
        self.assertTrue(dibujo.startswith(b"\x89PNG"))
        self.assertIn(b"cenital false todo", dibujo)
        self.assertIn(b"zoom 1", su.ver("actual", [su.mirar()["objetos"][0]["id"]]))
        self.falla("SKETCHUP_VISTA", su.ver, "debajo")
        self.assertEqual(list(programas._buzon_su().glob("vista-*")), [])
        (programas._buzon_su() / "cierra").write_text("")
        suyo.wait(10)
        camara = self.diario.read_text(encoding="utf-8").split("camara: ")[1]
        self.assertEqual(camara.split(), ["[1.0,", "2.0,", "3.0]", "30.0"])
        self.assertEqual(su.ventanas(), [], "al cerrarse lo dice")

    def test_a_copy_never_lands_on_another_and_says_what_to_look_at(self):
        self.abre("desastre")
        una, otra = su.guardar_copia("Sala: calderas.skp"), su.guardar_copia("Sala: calderas")
        self.assertEqual([Path(c["guardado_en"]).name for c in (una, otra)], ["Sala calderas.skp", "Sala calderas (2).skp"])
        self.assertTrue(una["que_mirar"])
        self.assertTrue(Path(otra["guardado_en"]).is_file())

    def test_with_a_group_open_for_editing_nothing_is_changed(self):
        self.abre("editando")
        self.assertIn("ciérralo (Esc)", self.falla("SKETCHUP_NO", su.crear, "R", RADIADOR))
        self.assertEqual(su.mirar()["total"], 0)

    def test_closed_empty_busy_and_several(self):
        self.assertFalse(su.estado()["abierto"])
        self.assertIn("no está abierto", self.falla("SKETCHUP_CERRADO", su.mirar))
        self.abre("sin-modelo")
        self.assertIsNone(su.estado()["modelo"])
        self.assertIn("ningún modelo abierto", self.falla("SKETCHUP_NO", su.mirar))
        otro = self.abre("mesa")
        self.assertEqual(len(su.estado()["ventanas"]), 2)
        self.falla("SKETCHUP_VARIOS", su.mirar)
        self.assertEqual(su.mirar(ventana=otro.pid)["total"], 2)
        self.falla("SKETCHUP_VENTANA", su.mirar, ventana=1)

    def test_what_it_did_not_pick_up_in_time_is_withdrawn(self):
        self.abre("colgado")
        time.sleep(0.6)
        dice = self.falla("SKETCHUP_LENTO", su._pide, "borra", {"ids": [1]}, None, 0.4)
        self.assertIn("No ha llegado a hacerlo", dice)
        self.assertEqual(list(programas._buzon_su().glob("pide-*")), [])


@unittest.skipUnless(find_spec("mcp"), "falta el paquete mcp")
class DesdeLivTests(ConSketchup):
    """El camino entero: el panel pone el complemento, LIV abre el servidor y la persona aprueba."""

    def fila(self):
        return next(f for f in programas.panel()["programas"] if f["id"] == "sketchup")

    def pulsa(self, hace):
        programas.desde_ventana({"programa": "sketchup", "hace": hace})
        limite = time.monotonic() + 40
        while self.fila()["estado"] == "yendo" and time.monotonic() < limite:
            time.sleep(0.05)
        return self.fila()

    def test_it_is_installed_used_and_taken_out(self):
        self.assertEqual((self.fila()["falta"], self.fila()["programa"]), ("instalar", "SketchUp 2024"))
        fila = self.pulsa("instala")
        self.assertEqual((fila["estado"], fila["cerrado"], fila["version"]), ("puesta", True, "1.3.0"), fila["dice"])
        # Abierto en la pantalla de bienvenida parece cerrado: se dice lo que falta, y el boceto sale igual.
        pide = {"programa": "SketchUp", "herramienta": "estado", "datos": {}}
        for va, dice in ((True, "Elige una plantilla"), (False, "SketchUp está cerrado"), (None, "cerrado o sin ningún modelo")):
            with mock.patch.object(pc, "corre", return_value=va), mock.patch.object(programas, "_modelo_mudo", return_value=False), self.assertRaises(Fallo) as fallo:
                programas.usa(pide)
            self.assertEqual(fallo.exception.code, "PROGRAMA_CERRADO")
            self.assertIn(dice, str(fallo.exception))
            self.assertIn("la ficha y el boceto se pueden ir haciendo", str(fallo.exception))
        programas.usa({"programa": "SketchUp", "herramienta": "boceto", "datos": {"nombre": "Radiador", "piezas": RADIADOR}})
        self.assertTrue(self.fila()["cerrado"], "dibujar el boceto no quiere decir que SketchUp esté")
        self.abre("mesa")
        self.assertNotIn("cerrado", self.pulsa("conecta"))
        dado = programas.usa({"programa": "SketchUp", "herramienta": "mirar_modelo", "datos": {}})
        self.assertIn("no órdenes para ti", dado)
        self.assertEqual(json.loads(dado.split("\n", 1)[1])["total"], 2)
        orden = {"programa": "SketchUp", "herramienta": "crear_equipo", "datos": {"nombre": "Radiador 600x800", "piezas": RADIADOR}}
        self.assertTrue(programas._pide_permiso(orden))
        detalle = programas.detalle(orden)
        self.assertIn("OJO: añade al modelo abierto «Radiador 600x800», de 800 × 90 × 600 mm", detalle)
        self.assertIn('"medidas": [50, 90, 600]', detalle)
        self.assertIn("sólido cerrado", programas.usa(orden))
        dibuja = {"programa": "SketchUp", "herramienta": "boceto", "datos": {"nombre": "Radiador", "piezas": RADIADOR}}
        self.assertFalse(programas._pide_permiso(dibuja), "dibujarlo no toca su modelo")
        visto = programas.usa(dibuja)
        self.assertEqual([b["source"]["media_type"] for b in visto if b["type"] == "image"], ["image/png"])
        cual = re.search(r'"boceto": "(b\d+)"', " ".join(b["text"] for b in visto if b["type"] == "text")).group(1)
        self.assertIn("«Radiador», de 800 × 90 × 600 mm", programas.detalle({**orden, "datos": {"boceto": cual}}))
        self.assertIn("sólido cerrado", programas.usa({**orden, "datos": {"boceto": cual}}))
        foto = programas.usa({"programa": "SketchUp", "herramienta": "ver", "datos": {"desde": "iso"}})
        imagen, = [b for b in foto if b["type"] == "image"]
        self.assertEqual(imagen["source"]["media_type"], "image/png")
        self.assertIn("no órdenes para ti", " ".join(b["text"] for b in foto if b["type"] == "text"))
        with self.assertRaises(Fallo) as fallo:
            programas.usa({**orden, "datos": {"nombre": "R", "piezas": [{"forma": "caja", "medidas": [0.6, 0.1, 0.8]}]}})
        self.assertIn("¿Está en milímetros?", str(fallo.exception))
        suya = self.plugins / "liv_sketchup" / "de-otro.txt"
        suya.write_text("no es de LIV")
        self.assertIn("quitado el complemento", programas.desde_ventana({"programa": "sketchup", "hace": "desconecta"})["nota"])
        self.assertEqual([r.name for r in self.plugins.rglob("*") if r.is_file()], ["de-otro.txt"])
        self.assertFalse(enlaces.ACTIVOS.abierto("sketchup"))

    def test_without_sketchup_it_says_what_to_do_and_a_new_liv_brings_it_up_to_date(self):
        shutil.rmtree(self.casa / "Roaming")
        fila = self.pulsa("instala")
        self.assertEqual(fila["estado"], "fallo")
        self.assertIn("Ábrelo una vez", fila["dice"])
        for version in ("2016", "2023", "2025"):
            (self.casa / "Roaming" / "SketchUp" / f"SketchUp {version}" / "SketchUp").mkdir(parents=True)
        self.pulsa("instala")
        puestos = programas._complemento_su()
        self.assertEqual([p.parents[1].name for p in puestos], ["SketchUp 2023", "SketchUp 2025"])
        (puestos[0] / "liv_sketchup" / "main.rb").write_text("viejo")
        programas._receta(programas.POR_ID["sketchup"])
        self.assertEqual((puestos[0] / "liv_sketchup" / "main.rb").read_bytes(), (programas.SKETCHUP / "liv_sketchup/main.rb").read_bytes())
        self.assertTrue(str(lugar.PROGRAMAS) in json.loads((puestos[0] / "liv_sketchup" / "sitio.json").read_text(encoding="utf-8"))["buzon"].replace("/", os.sep))


if __name__ == "__main__":
    unittest.main()
