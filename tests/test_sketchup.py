"""SketchUp: el servidor MCP de LIV y el complemento, con un SketchUp de mentira detrás.

SketchUp no se puede abrir aquí: el que contesta es `sketchup_doble.rb`, que carga el complemento de verdad
sobre una API fingida con los nombres de la oficial. Lo que se vigila es que las medidas sean milímetros de
principio a fin, que cada pieza quede como un sólido cerrado, que un cambio sea entero o nada, y que no haya
manera de mandarle código.
"""
import json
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

from nucleo import enlaces, lugar, pc, programas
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
                ("SKETCHUP_PIEZA", []), ("SKETCHUP_PIEZA", "caja"), ("SKETCHUP_PIEZA", [caja] * 81), ("SKETCHUP_PIEZA", [{"forma": "esfera"}]),
                ("SKETCHUP_PIEZA", [{**caja, "radio": 3}]), ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [0.6, 0.1, 0.8]}]),
                ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [1, 1]}]), ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [1, True, 1]}]),
                ("SKETCHUP_MEDIDA", [{"forma": "caja", "medidas": [1, float("nan"), 1]}]),
                ("SKETCHUP_PIEZA", [{"forma": "tubo", "diametro": 50, "interior": 49, "largo": 10}]),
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

    def test_what_does_not_come_out_leaves_the_model_as_it_was(self):
        self.abre()
        dato = su.equipo("Caja", [{"forma": "caja", "medidas": [100, 100, 100]}])
        dato["piezas"][0]["caras"].pop()
        self.assertIn("sólido cerrado", self.falla("SKETCHUP_NO", su._pide, "crea", dato))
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
        self.assertEqual((fila["estado"], fila["cerrado"], fila["version"]), ("puesta", True, "1.0.0"), fila["dice"])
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
