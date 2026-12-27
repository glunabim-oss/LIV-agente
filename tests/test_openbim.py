"""Los modelos IFC: leerlos, sumarlos, compararlos, revisarlos y buscar sus choques.

Los modelos los hace `obra_ifc.py` con medidas conocidas, así que cada número tiene su respuesta exacta. Lo que
se vigila por encima de todo: que un número que LIV da sea verdad, y que lo que no ha podido mirar lo diga.
"""
import json
import math
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import bcf, choques, openbim, openbim_mcp, pc, programas
from nucleo.errores import Fallo
from tests import obra_ifc
from tests.apoyo import casa_de_prueba, llama_a

_HECHOS: list = []                  # los modelos de siempre se hacen una vez
_BUSCADO: list = []                 # y su búsqueda de choques, también: (de qué carpeta, lo guardado)


def setUpModule():
    if obra_ifc.HAY:
        sitio = Path(tempfile.mkdtemp(prefix="liv-obra-"))
        _HECHOS.append(sitio)
        obra_ifc.clima(sitio / "Clima.ifc")
        obra_ifc.estructura(sitio / "Estructura.ifc")
        obra_ifc.clima(sitio / "Clima rev B.ifc", baja=120)


def tearDownModule():
    _BUSCADO.clear()
    while _HECHOS:
        shutil.rmtree(_HECHOS.pop(), True)


class Caso(unittest.TestCase):
    """Con una carpeta de usuario propia: también para el proceso que mide, que la mira por su cuenta."""

    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.casa = (self.raiz / "Ana María").resolve()
        (self.casa / "Documentos").mkdir(parents=True)
        for parche in (mock.patch.dict(os.environ, {"HOME": str(self.casa), "USERPROFILE": str(self.casa)}),
                       mock.patch.object(pc, "carpeta", lambda n: self.casa / "Documentos"), mock.patch.object(pc, "nube_fuera", lambda r: False),
                       mock.patch.object(openbim, "_ABIERTOS", openbim.OrderedDict()), mock.patch.object(openbim_mcp, "_TRABAJO", [None])):
            parche.start()
            self.addCleanup(parche.stop)
        for modelo in _HECHOS[0].glob("*.ifc") if _HECHOS else ():
            shutil.copy2(modelo, self.casa)
        self.clima, self.muros, self.despues = (str(self.casa / n) for n in ("Clima.ifc", "Estructura.ifc", "Clima rev B.ifc"))

    def falla(self, codigo, hace, *args, **kw):
        with self.assertRaises(Fallo) as fallo:
            hace(*args, **kw)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        return str(fallo.exception)

    def busca(self, *args, **kw):
        dicho = openbim_mcp.buscar_choques(*args, **kw)
        while "en_marcha" in dicho:
            dicho = openbim_mcp.seguir_choques()
        return dicho


class SinMotorTests(unittest.TestCase):
    """Lo que no necesita la biblioteca."""

    def test_what_people_say_is_turned_into_ifc_classes(self):
        self.assertEqual(openbim.clases("Ductos"), ["IfcDuctSegment", "IfcDuctFitting"])
        self.assertEqual(openbim.clases("vigas y columnas"), ["IfcBeam", "IfcColumn"])
        self.assertEqual(openbim.clases(["ifcWall", "IfcWall", "losas"]), ["IfcWall", "IfcSlab"])
        self.assertIn("IfcChiller", openbim.clases("climatización"))
        self.assertIn("IfcPipeSegment", openbim.clases("cañerías"))
        with self.assertRaises(Fallo) as fallo:
            openbim.clases("cachivaches")
        self.assertIn("ductos, tuberías", str(fallo.exception), "dice lo que sí entiende")

    def test_a_missing_engine_and_one_that_windows_cannot_open_are_told_apart(self):
        import builtins
        de_verdad = builtins.__import__

        def sin(clase):
            def importa(nombre, *a, **k):
                if nombre.startswith("ifcopenshell"):
                    raise clase("DLL load failed while importing _ifcopenshell_wrapper")
                return de_verdad(nombre, *a, **k)
            return importa
        for clase, codigo, dice in ((ModuleNotFoundError, "OPENBIM_SIN", "Conexiones"), (ImportError, "OPENBIM_VC", "Visual C++")):
            with mock.patch.object(builtins, "__import__", sin(clase)), self.assertRaises(Fallo) as fallo:
                openbim._biblioteca()
            self.assertEqual(fallo.exception.code, codigo)
            self.assertIn(dice, str(fallo.exception))


@unittest.skipUnless(obra_ifc.HAY, "falta IfcOpenShell")
class ModeloTests(Caso):
    def test_the_card_says_what_the_model_has_and_what_it_lacks(self):
        dado = openbim.ficha(openbim.abre(self.clima))
        self.assertEqual((dado["proyecto"], dado["esquema"], dado["unidad_de_largo"], dado["elementos"]), ("Hospital de Talca", "IFC4", "mm", 22))
        self.assertEqual(dado["clases"], {"IfcDuctSegment": 13, "IfcAirTerminal": 9})
        self.assertEqual([(p["nombre"], p["cota_m"], p["elementos"]) for p in dado["plantas"]], [("Nivel 1", 0, 7), ("Nivel 2", 3.5, 8), ("Nivel 3", 7, 7)])
        self.assertEqual(dado["que_mirar"], {})
        sin = obra_ifc.Obra(semilla=9)
        sin.caja("IfcBuildingElementProxy", "", (0, 0, 0), (100, 100, 100), planta=99)
        raro = openbim.ficha(openbim.abre(str(sin.guarda(self.casa / "raro.ifc"))))
        self.assertEqual(raro["que_mirar"], {"sin planta": 1, "sin nombre": 1, "genéricos (IfcBuildingElementProxy)": 1})

    def test_filters_choose_exactly_what_they_say(self):
        modelo = openbim.abre(self.clima)
        cuantos = lambda **f: len(openbim.elige(modelo, f))      # noqa: E731
        self.assertEqual((cuantos(clase="ductos"), cuantos(clase="difusores"), cuantos(clase="vigas"), cuantos()), (13, 9, 0, 22))
        self.assertEqual(cuantos(clase="ductos", planta="nivel 2"), 5)
        self.assertEqual(cuantos(sistema="impulsion nivel 3"), 7, "sin tilde vale igual")
        self.assertEqual((cuantos(nombre="ramal"), cuantos(nombre="ramal 2-0")), (9, 3))
        self.assertEqual((cuantos(propiedad="GELA.Material"), cuantos(propiedad="Material", valor="galvanizado")), (2, 2))
        self.falla("OPENBIM_FILTRO", openbim.elige, modelo, {"color": "rojo"})
        self.falla("OPENBIM_FILTRO", openbim.elige, modelo, {"valor": "x"})
        self.falla("OPENBIM_ELEMENTO", openbim.elige, modelo, {"guids": ["no-esta"]})

    def test_it_adds_what_the_model_says_and_tells_how_many_lack_it(self):
        dado = openbim.suma(openbim.abre(self.clima), {"clase": "ductos"}, ["planta"], ["Length", "OuterSurfaceArea", "NetVolume"])
        filas = {f["planta"]: f for f in dado["tabla"]}
        # Nivel 1: un principal de 18 m y tres ramales de 1,6. El montante, de 3,5, está en el 2.
        self.assertEqual({p: f["Length"] for p, f in filas.items()}, {"Nivel 1": "22800.0 mm", "Nivel 2": "26300.0 mm", "Nivel 3": "22800.0 mm"})
        self.assertIn("(falta en 3 de 4)", filas["Nivel 1"]["OuterSurfaceArea"])
        self.assertEqual(filas["Nivel 1"]["NetVolume"], "ninguno la trae", "lo que no está no se estima")

    def test_one_element_comes_with_its_data_and_its_neighbours(self):
        modelo = openbim.abre(self.clima)
        principal, = openbim.elige(modelo, {"nombre": "Impulsión 1-01"})
        dado = openbim.elemento(modelo, principal["guid"])
        self.assertEqual((dado["planta"], dado["tipo"], dado["posicion_m"]), ("Nivel 1", "Ducto rectangular", [1, 2.8, 2.27]))
        self.assertEqual(dado["propiedades"]["GELA"], {"Caudal": 3600.0, "Material": "Acero galvanizado"})
        self.assertEqual(sorted(v["nombre"] for v in dado["conectado_con"]), ["Ramal 1-01", "Ramal 1-02", "Ramal 1-03"])

    def test_two_deliveries_are_compared_piece_by_piece(self):
        dado = openbim_mcp.comparar(self.clima, self.despues)
        self.assertEqual((dado["nuevos"], dado["quitados"], dado["cambiados"], dado["iguales"]), (0, 0, 7, 15))
        self.assertTrue(all(c["cambia"] == ["movido -120 mm en Z"] and c["planta"] == "Nivel 2" for c in dado["lista_cambiados"]))
        self.falla("OPENBIM_DISTINTOS", openbim_mcp.comparar, self.clima, self.muros)

    def test_a_file_cut_short_is_not_opened_as_if_it_were_whole(self):
        entero = Path(self.clima).read_bytes()
        Path(self.clima).write_bytes(entero[:len(entero) * 2 // 3])
        dice = self.falla("OPENBIM_CORTADO", openbim.abre, self.clima)
        self.assertIn("le falta el final", dice)
        with zipfile.ZipFile(self.casa / "cortado.ifczip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Clima.ifc", entero[:-2000])
        self.falla("OPENBIM_CORTADO", openbim.abre, str(self.casa / "cortado.ifczip"))
        with zipfile.ZipFile(self.casa / "bien.ifczip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Clima.ifc", entero)
        self.assertEqual(openbim.ficha(openbim.abre(str(self.casa / "bien.ifczip")))["elementos"], 22)
        Path(self.clima).write_bytes(entero)
        self.assertEqual(openbim.ficha(openbim.abre(self.clima))["elementos"], 22, "cuando acaba de llegar, se abre")

    def test_a_locked_file_a_damaged_one_and_one_that_is_not_a_model_are_told_apart(self):
        with mock.patch.object(Path, "open", side_effect=PermissionError("en uso")):
            self.assertIn("lo tiene ocupado otro programa", self.falla("OPENBIM_ABRE", openbim.abre, self.clima))
        (self.casa / "roto.ifc").write_bytes(b"esto no es nada END-ISO-10303-21;")
        self.falla("OPENBIM_ROTO", openbim.abre, str(self.casa / "roto.ifc"))
        (self.casa / "suelto.ifc").write_text("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('','',(''),(''),'','','');\n"
                                              "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n#1=IFCWALL('1hOSvn6df7F8_7GcBWlRGQ',$,'Muro',$,$,$,$,$,$);\n"
                                              "ENDSEC;\nEND-ISO-10303-21;\n", encoding="ascii")
        self.assertIn("no trae ningún proyecto", self.falla("OPENBIM_VACIO", openbim.abre, str(self.casa / "suelto.ifc")))
        (self.casa / "roto.ifczip").write_bytes(b"PK nada")
        self.falla("OPENBIM_ABRE", openbim.abre, str(self.casa / "roto.ifczip"))
        self.falla("OPENBIM_ARCHIVO", openbim.abre, str(self.casa / "plano.dwg"))
        self.falla("OPENBIM_ARCHIVO", openbim.abre, str(self.casa / "no-esta.ifc"))
        self.falla("OPENBIM_ARCHIVO", openbim.abre, "")
        self.falla("RUTA_FUERA", openbim.abre, str(self.raiz / "fuera.ifc"))

    def test_a_model_exported_again_is_read_again(self):
        uno = openbim.abre(self.clima)
        self.assertIs(openbim.abre(self.clima), uno, "mientras no cambia, no se vuelve a leer")
        shutil.copy(self.muros, self.clima)
        self.assertEqual(openbim.ficha(openbim.abre(self.clima))["clases"].get("IfcBeam"), 21)

    def test_old_exports_say_ducts_through_their_type(self):
        obra = obra_ifc.Obra(esquema="IFC2X3", semilla=8)
        obra.caja("IfcFlowSegment", "Ducto", (0, 0, 0), (1000, 200, 200), tipo="Ducto rectangular")
        obra.caja("IfcFlowSegment", "Sin tipo", (0, 900, 0), (1000, 200, 200))
        modelo = openbim.abre(str(obra.guarda(self.casa / "viejo.ifc")))
        dado = openbim.lista(modelo, {"clase": "ductos"})
        self.assertEqual([(e["nombre"], e["clase"]) for e in dado["elementos"]], [("Ducto", "IfcDuctSegment"), ("Sin tipo", "IfcFlowSegment")])
        self.assertIn("1 son tramos de IFC 2x3 sin tipo", dado["ojo"], "puede ser un tubo: se avisa")


@unittest.skipUnless(obra_ifc.HAY, "falta IfcOpenShell")
class ReglasTests(Caso):
    REGLAS = [{"clase": "ductos", "propiedad": "GELA.Caudal", "nombre": "Caudal dicho"},
              {"clase": "difusores", "atributo": "Name", "valor": {"patron": "Difusor .*"}, "nombre": "Nombre de difusor"},
              {"clase": "ventiladores", "propiedad": "GELA.Caudal", "nombre": "Ventiladores"}]

    def test_pass_fail_and_nothing_to_check_are_three_different_things(self):
        dado = openbim_mcp.revisar_reglas(self.clima, reglas=self.REGLAS)
        como = {r["regla"]: r for r in dado["reglas"]}
        self.assertEqual({n: r["resultado"] for n, r in como.items()},
                         {"Caudal dicho": "no cumple", "Nombre de difusor": "cumple", "Ventiladores": "no aplica"})
        self.assertEqual((como["Caudal dicho"]["aplica_a"], como["Caudal dicho"]["fallan"]), (13, 10))
        self.assertIn("no trae ese grupo de propiedades", como["Caudal dicho"]["por"][0]["que"])
        self.assertIn("no hay nada a lo que aplicarla", como["Ventiladores"]["por"])

    def test_rules_kept_in_a_file_give_the_same(self):
        hecho = openbim_mcp.preparar_reglas("Entrega clima", self.REGLAS)
        self.assertTrue(hecho["guardado_en"].endswith(os.path.join("LIV", "OpenBIM", "Entrega clima.ids")), hecho)
        dado = openbim_mcp.revisar_reglas(self.clima, ids=hecho["guardado_en"])
        self.assertEqual(dado["resumen"], {"no cumple": 1, "cumple": 1, "no aplica": 1})
        self.assertEqual(dado["reglas_de"], "Entrega clima.ids")

    def test_numbers_are_equal_with_the_margin_the_standard_gives_and_not_more(self):
        for suyo, pide, es in ((3600.0000001, 3600, True), (99999.899999, 100000, True), (99999.8, 100000, False), (-1e-06, 0, True), (-3e-06, 0, False),
                               (-1.000002, -1, True), (-1.00001, -1, False), (299.99999999999994, 300, True)):
            self.assertIs(openbim._igual(suyo, pide), es, (suyo, pide))
        obra = obra_ifc.Obra(semilla=11)
        for n, caudal in enumerate((3600.0000001, 3599.9, 3700.0)):
            obra.caja("IfcDuctSegment", f"Ducto {n}", (0, n * 900, 0), (1000, 200, 200), datos={"GELA": {"Caudal": ("IfcReal", caudal)}})
        ruta = str(obra.guarda(self.casa / "caudales.ifc"))
        for valor in ("3600", ["3600", "4000"]):
            regla, = openbim_mcp.revisar_reglas(ruta, reglas=[{"clase": "ductos", "propiedad": "GELA.Caudal", "valor": valor}])["reglas"]
            self.assertEqual((regla["resultado"], regla["aplica_a"], regla["fallan"]), ("no cumple", 3, 2), valor)

    def test_a_rule_written_for_another_ifc_version_is_passed_and_said(self):
        """El estándar: «la versión es puramente informativa y no cambia el resultado»."""
        hecho = openbim_mcp.preparar_reglas("Solo 2x3", self.REGLAS[:1])
        ruta = Path(hecho["guardado_en"])
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn('ifcVersion="IFC2X3 IFC4 IFC4X3_ADD2"', texto)
        ruta.write_text(texto.replace('ifcVersion="IFC2X3 IFC4 IFC4X3_ADD2"', 'ifcVersion="IFC2X3"'), encoding="utf-8")
        regla, = openbim_mcp.revisar_reglas(self.clima, ids=str(ruta))["reglas"]
        self.assertEqual((regla["resultado"], regla["fallan"]), ("no cumple", 10))
        self.assertIn("está escrita para IFC2X3 y este modelo es IFC4", regla["ojo"])
        self.assertEqual(openbim._familia("IFC4X3_ADD2"), openbim._familia("IFC4X3"))
        self.assertNotEqual(openbim._familia("IFC4X3"), openbim._familia("IFC4"))

    def test_a_badly_said_rule_is_explained(self):
        for regla in ({"clase": "ductos"}, {"clase": "ductos", "propiedad": "a.b", "material": "x"}, {"propiedad": "a.b"}, {"clase": "ductos", "color": 1}, "x"):
            self.falla("OPENBIM_REGLA", openbim_mcp.revisar_reglas, self.clima, reglas=[regla])
        self.falla("OPENBIM_REGLA", openbim_mcp.revisar_reglas, self.clima, reglas=[])


@unittest.skipUnless(obra_ifc.HAY, "falta IfcOpenShell")
class ChoquesTests(Caso):
    def test_the_known_clashes_are_found_with_their_depth_and_place(self):
        dicho = self.busca(self.clima, self.muros, {"clase": "ductos"}, {"clase": "estructura"}, 5, 50)
        self.assertEqual((dicho["he_mirado"], dicho["choques"], dicho["por_planta"]), ("13 elementos contra 60", 3, {"Nivel 2": 3}))
        self.assertEqual(sorted(c["se_meten_mm"] for c in dicho["los_peores"]), [50, 50, 200])
        self.assertEqual(dicho["demasiado_cerca"]["cuantos"], 2)
        self.assertEqual([c["separacion_mm"] for c in dicho["demasiado_cerca"]["los_mas_justos"]], [30, 30])
        montante = next(c for c in dicho["los_peores"] if c["se_meten_mm"] == 200)
        self.assertEqual(montante["a"]["nombre"], "Montante")
        self.assertEqual(montante["zona_mm"], [500, 400, 200])
        self.assertEqual(montante["punto_m"], [9.25, 8.2, 6.9], "en metros del modelo, en medio de la losa")

    def test_after_a_fall_the_near_ones_already_looked_at_are_not_lost(self):
        """El que arranca de nuevo por el par 40 tiene que dar las mismas holguras que uno que no se ha caído."""
        pedido = {"a": {"archivo": self.clima, "cuales": {"clase": "ductos"}}, "b": {"archivo": self.muros, "cuales": {"clase": "estructura"}},
                  "minimo_mm": 5, "holgura_mm": 50}

        def mira(**mas):
            sale = []
            choques.busca({**pedido, **mas}, sale.append)
            return sale
        entero = mira()
        pares = next(d["pares"] for d in entero if "pares" in d)
        vistos = [[c["a"], c["b"]] for c in (d.get("choque") or d.get("cerca") for d in entero) if c and "mm" in c]
        cerca = lambda sale: sorted((c["a"], c["b"], c["separacion_mm"]) for c in (d.get("cerca") for d in sale) if c and "mm" not in c)      # noqa: E731
        self.assertEqual(len(cerca(entero)), 2)
        self.assertEqual(cerca(mira(desde=pares, vistos=vistos)), cerca(entero))

    def test_a_model_with_survey_coordinates_gives_the_same(self):
        lejos = (350_000_000, 6_280_000_000, 520_000)
        obra_ifc.clima(self.casa / "cl.ifc", cero=lejos)
        obra_ifc.estructura(self.casa / "el.ifc", cero=lejos)
        dicho = self.busca(str(self.casa / "cl.ifc"), str(self.casa / "el.ifc"), {"clase": "ductos"}, {"clase": "estructura"}, 5)
        self.assertEqual(sorted(c["se_meten_mm"] for c in dicho["los_peores"]), [50, 50, 200])
        montante = next(c for c in dicho["los_peores"] if c["se_meten_mm"] == 200)
        self.assertEqual(montante["punto_m"], [350009.25, 6280008.2, 526.9])
        guardado = openbim_mcp.preparar_bcf("Lejos", dicho["busqueda"])["guardado_en"]
        una = bcf.lee(Path(guardado).read_bytes())["incidencias"][0]
        self.assertAlmostEqual(una["vistas"][0]["camara"]["ojo"][1], 6280008, delta=40, msg="la cámara va con las coordenadas del modelo")

    def test_what_touches_what_is_joined_and_what_brushes_are_not_clashes_but_are_told(self):
        obra = obra_ifc.Obra(semilla=5)
        uno = obra.caja("IfcDuctSegment", "uno", (0, 0, 0), (1000, 200, 200))
        otro = obra.caja("IfcDuctSegment", "otro", (990, 0, 0), (1000, 200, 200))
        obra.une(uno, otro)                                       # conectados: se meten 10 mm y no es un choque
        obra.caja("IfcBeam", "pegada", (0, 0, 200), (1000, 200, 300))            # apoyada: ni un milímetro
        obra.caja("IfcBeam", "roza", (0, 197, 0), (500, 300, 200))               # 3 mm
        obra.caja("IfcBeam", "choca", (1500, 100, 100), (200, 600, 400))         # 100 mm
        ruta = str(obra.guarda(self.casa / "todo.ifc"))
        dicho = self.busca(ruta, "", {"clase": "ductos"}, {"clase": "vigas"}, 5)
        self.assertEqual([(c["a"]["nombre"], c["b"]["nombre"], c["se_meten_mm"]) for c in dicho["los_peores"]], [("otro", "choca", 100)])
        self.assertEqual(dicho["lo_que_no_cuento"], {"roces de menos de 5 mm, que no cuento": 1})
        dicho = self.busca(ruta, "", {"clase": "ductos"}, {"clase": "ductos"}, 5)
        self.assertEqual((dicho["choques"], dicho["lo_que_no_cuento"]), (0, {"pares que se tocan porque van conectados": 1}))
        self.falla("OPENBIM_CHOQUES", openbim_mcp.buscar_choques, ruta, "")

    def test_two_turned_pieces_whose_boxes_cross_but_do_not_touch_are_measured(self):
        """Giradas en planta, las cajas que las envuelven se cruzan 2 mm; entre ellas hay 27. Y uno de justo el minimo cuenta."""
        obra = obra_ifc.Obra(semilla=6)
        c, s = math.cos(math.radians(17)), math.sin(math.radians(17))

        def girada(clase, nombre, x, y, dx, dy):
            perfil = obra.m.create_entity("IfcRectangleProfileDef", "AREA", None, obra.m.create_entity("IfcAxis2Placement2D", obra.punto(dx / 2, dy / 2), None),
                                          float(dx), float(dy))
            obra.pieza(clase, nombre, [obra.m.create_entity("IfcExtrudedAreaSolid", perfil, obra.sitio(0, 0, 0), obra.dire(0, 0, 1), 200.0)],
                       obra.sitio(x * c - y * s, x * s + y * c, 0, (0, 0, 1), (c, s, 0)))
        girada("IfcDuctSegment", "ducto", 0, 0, 1000, 200)
        girada("IfcBeam", "a 27", 989, 227, 300, 300)
        girada("IfcBeam", "justo", -295, 0, 300, 200)                 # se mete 5 mm clavados
        ruta = str(obra.guarda(self.casa / "giradas.ifc"))
        dicho = self.busca(ruta, "", {"clase": "ductos"}, {"clase": "vigas"}, 5, 50)
        self.assertEqual([(c["b"]["nombre"], c["se_meten_mm"]) for c in dicho["los_peores"]], [("justo", 5)])
        self.assertEqual([(c["b"]["nombre"], c["separacion_mm"]) for c in dicho["demasiado_cerca"]["los_mas_justos"]], [("a 27", 27)])

    def test_an_open_mesh_is_seen_but_said_to_be_unmeasured_and_no_geometry_is_counted(self):
        obra = obra_ifc.Obra(semilla=6)
        puntos, caras = obra_ifc.cubo(1000)
        obra.malla("IfcWall", "sin tapa", puntos, caras[2:], cerrada=False)
        obra.caja("IfcDuctSegment", "ducto", (-500, 400, 400), (2000, 200, 200))
        obra.pieza("IfcDuctSegment", "sin cuerpo", None, obra.sitio(0, 0, 0))
        dicho = self.busca(str(obra.guarda(self.casa / "abierta.ifc")), "", {"clase": "ductos"}, {"clase": "muros"}, 5)
        self.assertEqual(dicho["choques"], 1)
        self.assertIsNone(dicho["los_peores"][0]["se_meten_mm"])
        self.assertEqual(dicho["lo_que_no_cuento"], {"elementos sin geometría, que no he podido mirar": 1, "choques que veo pero no puedo medir (malla abierta)": 1})

    def test_models_that_do_not_share_their_origin_are_noticed(self):
        obra_ifc.clima(self.casa / "otro.ifc", cero=(900_000, 0, 0))
        dicho = self.busca(str(self.casa / "otro.ifc"), self.muros, {"clase": "ductos"}, {"clase": "estructura"})
        self.assertEqual(dicho["choques"], 0)
        self.assertIn("no comparten origen", dicho["ojo"][0])

    def test_nothing_to_look_at_is_an_error_and_not_zero_clashes(self):
        self.falla("OPENBIM_NADA", self.busca, self.clima, self.muros, {"clase": "bombas"}, {"clase": "vigas"})
        self.falla("OPENBIM_CLASE", openbim_mcp.buscar_choques, self.clima, self.muros, {"clase": "cosas"}, {})
        self.falla("OPENBIM_MEDIDA", openbim_mcp.buscar_choques, self.clima, self.muros, {}, {}, -1)

    def test_the_search_is_kept_with_its_number_and_a_changed_model_invalidates_it(self):
        n = self.busca(self.clima, self.muros, {"clase": "ductos"}, {"clase": "estructura"}, 5)["busqueda"]
        dado = openbim_mcp.ver_choques(n, planta="nivel 2", clase="losas")
        self.assertEqual((dado["hay"], dado["choques"][0]["a"]["nombre"]), (1, "Montante"))
        foto = openbim_mcp.ver(busqueda=n, choque=dado["choques"][0]["n"])
        self.assertTrue(foto.startswith(b"\x89PNG"))
        lista = openbim_mcp.guardar_lista(n)
        self.assertEqual(lista["filas"], 3)
        with zipfile.ZipFile(lista["guardado_en"]) as z:
            self.assertIn("xl/workbook.xml", z.namelist())
        shutil.copy(self.despues, self.clima)
        self.falla("OPENBIM_VIEJO", openbim_mcp.ver, busqueda=n, choque=1)
        self.falla("OPENBIM_VIEJO", openbim_mcp.preparar_bcf, "x", n)
        self.falla("OPENBIM_BUSQUEDA", openbim_mcp.ver_choques, 99)
        self.falla("OPENBIM_BUSQUEDA", openbim_mcp.ver_choques, "../../clave")


class CruceTests(unittest.TestCase):
    """Que quiere decir que una incidencia no salga en una busqueda. No hace falta el motor: es solo logica."""

    def mira(self, objetos, **hecho):
        lado = lambda guids: {g: [] for g in guids}      # noqa: E731
        base = {"choques": [], "cerca": [], "minimo_mm": 5, "cajas": {"a": lado(hecho.pop("a", "DE")), "b": lado(hecho.pop("b", "VW"))}}
        return openbim_mcp._Cruce({**base, **hecho}, []).mira(list(objetos))

    @staticmethod
    def par(n, x, y, **mas):
        return {"n": n, "a": {"guid": x}, "b": {"guid": y}, **mas}

    def test_the_state_of_an_issue_is_never_more_than_what_was_looked_at(self):
        for objetos, hecho, dice in (
                ("DV", {"choques": [self.par(4, "D", "V", se_meten_mm=30)]}, "sigue chocando"),
                ("DV", {}, "ya no choca"),
                ("DV", {"choques": [self.par(4, "D", "W", se_meten_mm=30)]}, "ya no choca"),
                ("DX", {}, "esta búsqueda no lo ha mirado"),
                ("DV", {"a_medias": True}, "esta búsqueda no lo ha mirado"),
                ("DV", {"sin_medir": [["D", "V"]]}, "esta búsqueda no lo ha mirado"),
                ("DV", {"van_unidos": [["V", "D"]]}, "van conectados entre sí: esta búsqueda no los mira"),
                ("DV", {"rozan": [["D", "V", 3]]}, "se siguen metiendo, pero menos de los 5 mm que cuenta esta búsqueda"),
                ("DV", {"rozan": [["D", "V", None]]}, "no chocan, o se rozan menos de los 5 mm que cuenta esta búsqueda"),
                ("DV", {"cerca": [self.par(1, "D", "V", separacion_mm=20)]}, "no se tocan, pero siguen a menos de la holgura pedida"),
                ("DVX", {}, "no choca lo que se ha mirado, pero no se han mirado todos sus objetos"),
                ("D", {}, "su objeto no choca en esta búsqueda"),
                ("X", {}, "esta búsqueda no lo ha mirado"),
                ("D", {"choques": [self.par(4, "D", "W", se_meten_mm=30)]}, "su objeto choca (la incidencia no dice con qué)")):
            with self.subTest(objetos=objetos, hecho=hecho):
                self.assertEqual(self.mira(objetos, **hecho)[0]["estado"], dice)

    def test_objects_of_the_same_side_were_not_compared_and_it_says_so(self):
        dado, _ = self.mira("DEV")
        self.assertEqual((dado["estado"], dado["nota"]), ("ya no choca", "entre los del mismo lado de la búsqueda no se ha mirado"))
        self.assertNotIn("nota", self.mira("DEV", a="DEV", b="DEV")[0], "si era todo contra todo, sí se han mirado")

    def test_the_numbers_of_its_clashes_are_given_back(self):
        dado, suyos = self.mira("DVW", choques=[self.par(1, "D", "V", se_meten_mm=None), self.par(2, "W", "D", se_meten_mm=40), self.par(3, "E", "V", se_meten_mm=90)])
        self.assertEqual((dado["choques"], dado["se_meten_mm"], suyos), ([1, 2], 40, {1, 2}))


@unittest.skipUnless(obra_ifc.HAY, "falta IfcOpenShell")
class IncidenciasTests(Caso):
    """De los choques al BCF, y del BCF de vuelta a los modelos."""

    def setUp(self):
        super().setUp()
        dentro = lambda ruta: json.dumps(str(ruta), ensure_ascii=False)[1:-1]      # noqa: E731
        if not _BUSCADO:
            n = self.busca(self.clima, self.muros, {"clase": "ductos"}, {"clase": "estructura"}, 5)["busqueda"]
            _BUSCADO[:] = [dentro(self.casa), (choques.carpeta() / f"{n}.json").read_text(encoding="utf-8")]
            self.assertIn(_BUSCADO[0], _BUSCADO[1])
        choques.carpeta().mkdir(parents=True, exist_ok=True)
        (choques.carpeta() / "1.json").write_text(_BUSCADO[1].replace(_BUSCADO[0], dentro(self.casa)), encoding="utf-8")
        self.n = 1

    def test_each_clash_is_an_issue_with_its_objects_its_view_and_its_picture(self):
        dado = openbim_mcp.preparar_bcf("Coordinación nivel 2", self.n, datos={"prioridad": "Alta", "etiquetas": "Clima, Estructura", "asignada": "luis@ejemplo.test"},
                                        autor="ana@ejemplo.test")
        self.assertEqual((dado["incidencias"], dado["version"]), (3, "2.1"))
        self.assertIn("Nada se ha subido", dado["que_falta"])
        crudo = Path(dado["guardado_en"]).read_bytes()
        leido = bcf.lee(crudo)
        for i in leido["incidencias"]:
            self.assertEqual((len(i["objetos"]), i["clase"], i["estado"], i["prioridad"], i["etiquetas"], i["modelos"]),
                             (2, "Clash", "Open", "Alta", ["Clima", "Estructura"], ["Clima.ifc", "Estructura.ifc"]))
            self.assertRegex(i["titulo"], r"^Nivel 2 · Ducto «.+» con (Viga|Losa) «.+»: se meten (50|200) mm$")
            foto, clase = bcf.imagen(crudo, i)
            self.assertEqual((clase, foto[16:24]), ("png", (960).to_bytes(4, "big") + (640).to_bytes(4, "big")))
        junto = openbim_mcp.preparar_bcf("Coordinación nivel 2", self.n, agrupar="a")
        self.assertEqual(junto["incidencias"], 2, "un ducto contra dos vigas es una sola")
        self.assertTrue(junto["guardado_en"].endswith("Coordinación nivel 2 (2).bcf"), "nunca encima de otro")

    def test_crossing_says_what_still_clashes_what_no_longer_does_and_what_has_no_issue(self):
        todos = openbim_mcp.ver_choques(self.n)["choques"]
        viga = [c["n"] for c in todos if c["b"]["clase"] == "IfcBeam"]
        ruta = openbim_mcp.preparar_bcf("Vigas", self.n, numeros=viga)["guardado_en"]
        dado = openbim_mcp.cruzar_bcf(ruta, busqueda=self.n)
        self.assertEqual((dado["en_los_modelos"], dado["choques"]["ya_tienen_incidencia"], dado["choques"]["sin_incidencia"]),
                         ({"todos sus objetos están": 2}, 2, 1))
        self.assertEqual({i["choque"]["estado"] for i in dado["lista"]}, {"sigue chocando"})
        self.assertEqual(openbim_mcp.preparar_bcf("Falta", self.n, numeros=dado["choques"]["numeros_sin_incidencia"])["incidencias"], 1)
        # Baja el ducto 120 mm: contra las vigas ya no choca; el BCF es el mismo.
        despues = self.busca(self.despues, self.muros, {"clase": "ductos"}, {"clase": "estructura"}, 5)["busqueda"]
        dado = openbim_mcp.cruzar_bcf(ruta, busqueda=despues)
        self.assertEqual({i["choque"]["estado"] for i in dado["lista"]}, {"ya no choca"})
        self.assertEqual(dado["choques"]["numeros_sin_incidencia"], [1], "el montante sigue, y nadie lo ha apuntado")
        # Una búsqueda que no ha mirado las vigas no puede decir que ya no chocan.
        otra = self.busca(self.despues, self.muros, {"clase": "ductos"}, {"clase": "losas"}, 5)["busqueda"]
        self.assertEqual({i["choque"]["estado"] for i in openbim_mcp.cruzar_bcf(ruta, busqueda=otra)["lista"]}, {"esta búsqueda no lo ha mirado"})

    def test_objects_that_are_gone_and_closed_issues_that_still_clash_are_pointed_out(self):
        ruta = openbim_mcp.preparar_bcf("Todo", self.n)["guardado_en"]
        hecha = openbim_mcp.responder_bcf(ruta, [{"incidencia": "1", "estado": "Closed", "comentario": "Hecho"}])["guardado_en"]
        dado = openbim_mcp.cruzar_bcf(hecha, busqueda=self.n)
        self.assertEqual(dado["choques"]["cerradas_que_siguen_chocando"], [{k: i[k] for k in ("n", "guid")} for i in dado["lista"] if i["estado"] == "Closed"])
        solo = openbim_mcp.cruzar_bcf(ruta, modelos=[self.clima])
        self.assertEqual(solo["en_los_modelos"], {"falta alguno de sus objetos": 3})
        self.assertTrue(all(len(i["no_estan"]) == 1 for i in solo["lista"]))
        self.falla("OPENBIM_CRUZA", openbim_mcp.cruzar_bcf, ruta)

    def test_the_box_that_asks_says_which_issue_each_number_is(self):
        ruta = openbim_mcp.preparar_bcf("Todo", self.n)["guardado_en"]
        una = openbim_mcp.leer_bcf(ruta, "2")
        dicho = programas._ojo_openbim("responder_bcf", {"archivo": ruta, "cambios": [{"incidencia": "2", "estado": "Closed"}, {"incidencia": "99", "comentario": "x"}]})
        self.assertEqual(dicho, [f"la 2 es «{una['titulo'][:90]}», ahora en «Open».", "no veo la «99» en ese BCF."])
        self.assertEqual(programas._ojo_openbim("responder_bcf", {"archivo": "no-esta.bcf", "cambios": [{}]}), [])
        self.assertEqual(programas._ojo_openbim("preparar_bcf", {"nombre": "x"}), [])

    def test_loose_issues_point_at_real_objects_or_are_refused(self):
        guid = openbim.elige(openbim.abre(self.clima), {"nombre": "Montante"})[0]["guid"]
        dado = openbim_mcp.preparar_bcf("Notas", incidencias=[{"titulo": "Aislar el montante", "archivo": self.clima, "objetos": [guid]}, {"titulo": "Falta el plano"}])
        una = next(i for i in bcf.lee(Path(dado["guardado_en"]).read_bytes())["incidencias"] if i["objetos"])
        self.assertEqual((una["titulo"], una["objetos"], len(una["fotos"])), ("Aislar el montante", [guid], 1))
        self.falla("OPENBIM_ELEMENTO", openbim_mcp.preparar_bcf, "x", incidencias=[{"titulo": "y", "archivo": self.clima, "objetos": ["0" * 22]}])
        self.falla("OPENBIM_INCIDENCIA", openbim_mcp.preparar_bcf, "x", incidencias=[{"titulo": "y", "objetos": [guid]}])
        self.falla("OPENBIM_INCIDENCIA", openbim_mcp.preparar_bcf, "x", incidencias=[{"titulo": "y", "color": "rojo"}])
        self.falla("OPENBIM_INCIDENCIA", openbim_mcp.preparar_bcf, "x")

    def test_a_single_issue_and_the_list_are_read_with_what_matters(self):
        ruta = openbim_mcp.preparar_bcf("Todo", self.n, datos={"asignada": "luis@ejemplo.test"})["guardado_en"]
        dado = openbim_mcp.leer_bcf(ruta)
        self.assertEqual((dado["incidencias"], dado["por_estado"], dado["por_asignada"]), (3, {"Open": 3}, {"luis@ejemplo.test": 3}))
        una = openbim_mcp.leer_bcf(ruta, "2")
        self.assertEqual((una["numero"], una["capturas"], len(una["objetos"])), ("2", 1, 2))
        self.assertNotIn("carpeta", una)
        self.assertEqual(openbim_mcp.imagen_bcf(ruta, "2")[1], "png")


@unittest.skipUnless(obra_ifc.HAY, "falta IfcOpenShell")
class ServidorTests(Caso):
    def test_every_tool_passes_each_field_to_its_place(self):
        try:
            su = openbim_mcp.servidor()
        except ImportError:
            self.skipTest("falta el paquete mcp")
        usa = lambda que, **datos: llama_a(su, que, **datos)      # noqa: E731
        ductos, regla = {"clase": "ductos"}, {"clase": "ductos", "propiedad": "GELA.Caudal"}
        self.assertTrue(usa("estado"))
        self.assertEqual(usa("ver_modelo", archivo=self.clima)["elementos"], 22)
        hallados = usa("buscar_elementos", archivo=self.clima, cuales={**ductos, "nombre": "ramal"}, campos=["GELA.Caudal"], tope=4, salta=7)
        self.assertEqual(len(hallados["elementos"]), 2, hallados)
        guid = hallados["elementos"][0]["guid"]
        self.assertEqual(usa("ver_elemento", archivo=self.clima, guid=guid)["guid"], guid)
        self.assertEqual(len(usa("cubicar", archivo=self.clima, cuales=ductos, por=["planta"], medidas=["Length"])["tabla"]), 3)
        self.assertEqual(usa("comparar_modelos", antes=self.clima, ahora=self.despues, cuales=ductos)["cambiados"], 4)
        dicho = usa("buscar_choques", archivo_a=self.clima, archivo_b=self.muros, cuales_a=ductos, cuales_b={"clase": "estructura"}, minimo_mm=60, holgura_mm=50)
        while "en_marcha" in dicho:
            dicho = usa("seguir_choques")
        self.assertEqual((dicho["choques"], dicho["demasiado_cerca"]["cuantos"]), (1, 4), "con 60 mm de mínimo solo queda la losa")
        self.assertEqual([(c["separacion_mm"], c.get("se_meten_mm")) for c in dicho["demasiado_cerca"]["los_mas_justos"]], [(0, 50), (0, 50), (30, None), (30, None)],
                         "los que se tocan menos del mínimo no dejan holgura, y se dice cuánto se meten")
        n = dicho["busqueda"]
        self.assertEqual((usa("ver_choques", busqueda=n, planta="Nivel 2", clase="losas")["hay"], usa("ver_choques", busqueda=n, cerca=True)["hay"]), (1, 4))
        for datos in ({"busqueda": n, "choque": 1}, {"archivo": self.clima, "cuales": ductos}):
            self.assertEqual(usa("ver", **datos)[1], "image/png")
        ids = usa("preparar_reglas", nombre="Caudales", reglas=[regla])["guardado_en"]
        for datos in ({"ids": ids}, {"reglas": [regla]}):
            self.assertEqual(usa("revisar_reglas", archivo=self.clima, **datos)["resumen"], {"no cumple": 1})
        ruta = usa("preparar_bcf", nombre="Losa", busqueda=n, planta="Nivel 2", datos={"estado": "Active"}, autor="ana@ejemplo.test")["guardado_en"]
        self.assertEqual(usa("leer_bcf", archivo=ruta, estado="active")["incidencias"], 1)
        self.assertEqual(usa("leer_bcf", archivo=ruta, incidencia="1")["la_creo"], "ana@ejemplo.test")
        self.assertEqual(usa("cruzar_bcf", archivo=ruta, busqueda=n, modelos=[self.clima, self.muros], estado="active")["incidencias"], 1)
        self.assertEqual(usa("imagen_bcf", archivo=ruta, incidencia="1", cual=1)[1], "image/png")
        self.assertIn("Active → Resolved", usa("responder_bcf", archivo=ruta, cambios=[{"incidencia": "1", "estado": "Resolved"}], autor="x@ejemplo.test")["cambios"][0])
        self.assertTrue(usa("guardar_lista", busqueda=n, nombre="Lista")["guardado_en"].endswith("Lista.xlsx"))

    def test_every_tool_says_if_it_writes_and_errors_arrive_with_their_words(self):
        try:
            import asyncio

            from mcp.server.mcpserver.exceptions import ToolError
        except ImportError:
            self.skipTest("falta el paquete mcp")
        from nucleo import programas
        su = openbim_mcp.servidor()
        todas = asyncio.run(su.list_tools())
        escriben = {t.name for t in todas if not t.annotations.read_only_hint}
        self.assertEqual(escriben, {"preparar_reglas", "preparar_bcf", "responder_bcf", "guardar_lista", "crear_red"})
        self.assertEqual({t.name for t in todas} - escriben, set(programas.POR_ID["openbim"].lee))
        dado = asyncio.run(su.call_tool("ver_modelo", {"archivo": self.clima}))
        self.assertIn("Hospital de Talca", json.dumps(dado, default=lambda o: getattr(o, "__dict__", str(o)), ensure_ascii=False))
        with self.assertRaises(ToolError) as fallo:
            asyncio.run(su.call_tool("ver_modelo", {"archivo": str(self.casa / "no.ifc")}))
        self.assertIn("No encuentro «no.ifc». [OPENBIM_ARCHIVO]", str(fallo.exception))


# Un obrero de mentira: dice lo que haría el de verdad y se cae, se calla o se equivoca donde se le manda.
FALSO = '''
import json, os, sys, time
pedido = json.loads(sys.stdin.buffer.read())
di = lambda d: (sys.stdout.write(json.dumps(d) + "\\n"), sys.stdout.flush())
di({{"cero": [0, 0, 0], "fase": "geometria"}})
{antes}
di({{"pares": 6, "conectados": 0, "van_unidos": [], "ojo": ["aviso"], "miro": [3, 2], "sin_geometria": [[], []], "faltan": [0, 0], "cajas": {{}}, "fase": "pares"}})
for n in range(pedido.get("desde") or 0, 6):
    di({{"par": n, "de": ["a%d" % n, "b%d" % n]}})
    {en_el_par}
    di({{"choque": {{"a": "a%d" % n, "b": "b%d" % n, "mm": 10, "dm3": 1, "sitios": 1, "zona": [[0, 0, 0], [1, 1, 1]]}}}})
{al_final}
di({{"ojo_vistos": pedido.get("vistos"), "fin": True}})
'''


class ObreroTests(unittest.TestCase):
    """El que mide va aparte porque se puede caer. Lo que se vigila: ni un choque perdido, ni uno repetido, ni esperar para siempre."""

    def corre(self, en_el_par="pass", antes="pass", al_final="pass", holgura=0, **ajustes):
        with mock.patch.object(choques, "ARRANCA", FALSO.format(en_el_par=en_el_par, antes=antes, al_final=al_final)):
            with mock.patch.multiple(choques, **ajustes) if ajustes else mock.patch.object(choques, "DENSA", choques.DENSA):
                trabajo = choques.Trabajo({"minimo_mm": 5, "holgura_mm": holgura})
                self.addCleanup(trabajo.para)
                self.assertTrue(trabajo.acabado.wait(60), "no acaba")
        return trabajo

    def nombres(self, trabajo):
        return [c["a"] for c in trabajo.dicho["choques"]]

    def test_when_it_falls_on_a_pair_that_pair_is_noted_and_the_rest_is_measured(self):
        trabajo = self.corre("if n in (1, 4): os._exit(139)")
        self.assertIsNone(trabajo.fallo)
        self.assertEqual(self.nombres(trabajo), ["a0", "a2", "a3", "a5"])
        self.assertEqual(trabajo.dicho["sin_medir"], [["a1", "b1"], ["a4", "b4"]])
        self.assertEqual(trabajo.dicho["ojo"], ["aviso"], "el aviso, una vez")
        self.assertNotIn("a_medias", trabajo.dicho)

    def test_one_that_stays_silent_is_cut_and_the_search_goes_on(self):
        empezo = time.monotonic()
        trabajo = self.corre("if n == 2: time.sleep(600)", MUDO=1.5)
        self.assertEqual((self.nombres(trabajo), trabajo.dicho["sin_medir"]), (["a0", "a1", "a3", "a4", "a5"], [["a2", "b2"]]))
        self.assertLess(time.monotonic() - empezo, 30)

    def test_one_that_falls_again_and_again_is_left_and_it_says_how_much_is_missing(self):
        trabajo = self.corre("os._exit(1)", CAIDAS=2)
        self.assertTrue(trabajo.dicho["a_medias"])
        self.assertEqual((self.nombres(trabajo), len(trabajo.dicho["sin_medir"])), ([], 3))
        self.assertIn("pares sin mirar", trabajo.dicho["ojo"][-1])

    def test_falling_while_measuring_clearances_keeps_the_clashes_and_says_what_is_missing(self):
        trabajo = self.corre(al_final='di({"fase": "holguras"}); os._exit(139)', holgura=50)
        self.assertIsNone(trabajo.fallo)
        self.assertEqual(len(self.nombres(trabajo)), 6)
        self.assertIn("demasiado cerca sin tocarse no se han podido mirar", trabajo.dicho["ojo"][-1])

    def test_the_one_that_takes_over_knows_what_was_already_seen(self):
        trabajo = self.corre("if n == 3: os._exit(139)", holgura=50)
        self.assertEqual(trabajo.pedido["desde"], 4)
        self.assertEqual(trabajo.pedido["vistos"], [["a0", "b0"], ["a1", "b1"], ["a2", "b2"], ["a3", "b3"]])

    def test_one_that_falls_before_starting_is_an_error_and_not_zero_clashes(self):
        trabajo = self.corre(antes="os._exit(139)")
        self.assertEqual(trabajo.fallo.code, "OPENBIM_CAIDO")

    def test_stopping_it_stops_it(self):
        with mock.patch.object(choques, "ARRANCA", FALSO.format(en_el_par="time.sleep(60)", antes="pass", al_final="pass")):
            trabajo = choques.Trabajo({"minimo_mm": 5})
            limite = time.monotonic() + 20
            while trabajo.fase != "pares" and time.monotonic() < limite:
                time.sleep(0.02)
            trabajo.para()
            self.assertTrue(trabajo.acabado.wait(20))
        self.assertEqual(trabajo.fallo.code, "OPENBIM_PARADO")
        self.assertIsNotNone(trabajo._proceso.poll(), "el proceso se ha ido")


if __name__ == "__main__":
    unittest.main()
