"""Las redes de ductos en IFC, y los conectores de CYPE y Edificius que viven de ellas.

Lo que se vigila: que un número leído de un archivo ajeno sea ese número y en su unidad, que lo que no se sabe se
diga, y que LIV no aparente que maneja CYPE o Edificius.
"""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from nucleo import cype_mcp, documentos, edificius_mcp, gela_mcp, llaves, openbim, openbim_mcp, programas, redes
from nucleo.errores import Fallo
from tests import obra_ifc, test_openbim
from tests.apoyo import casa_de_prueba, llama_a
from tests.test_openbim import Caso

setUpModule, tearDownModule = test_openbim.setUpModule, test_openbim.tearDownModule      # los modelos de siempre
HAY = obra_ifc.HAY
R = lambda v: ("IfcReal", float(v))      # noqa: E731
RECT = {"ancho_mm": 600, "alto_mm": 400}


def T(quien, desde, hasta, **mas):
    return {"id": quien, "desde": desde, "hasta": hasta, **mas}


RED = [T("Montante", [0, 0, 0], [0, 0, 3], **RECT, caudal_m3h=4200),
       T("P1", [0, 0, 3], [6, 0, 3], **RECT, caudal_m3h=4200, velocidad_m_s=4.861, perdida_pa=3.2),
       T("R1", [6, 0, 3], [6, 4, 3], diametro_mm=250, caudal_m3h=1200),
       T("P2", [6, 0, 3], [10, 0, 3], ancho_mm=500, alto_mm=400, caudal_m3h=3000),
       T("P3", [10, 0, 3], [14, 0, 3], diametro_mm=400, caudal_m3h=3000)]
EQUIPOS = [{"id": "VEX-01", "tipo": "ventilador", "en": [0, 0, -0.5], "hacia": [0, 0, 1], "medidas_mm": [1000, 900, 900]},
           {"id": "Rejilla 1", "tipo": "rejilla", "en": [6, 4, 3], "medidas_mm": [100, 400, 400]},
           {"id": "Rejilla 2", "tipo": "rejilla", "en": [14, 0, 3], "medidas_mm": [100, 500, 500]}]


class ConRed(Caso):
    def dibuja(self, tramos=None, equipos=None, nombre="Red", **mas):
        dato, dicho = redes.crea(tramos or RED, equipos, **mas)
        ruta = self.casa / f"{nombre}.ifc"
        ruta.write_bytes(dato)
        return str(ruta), dicho


@unittest.skipUnless(HAY, "falta IfcOpenShell")
class DibujaTests(ConRed):
    def test_what_is_drawn_passes_the_official_validation_in_both_schemas_and_reads_back_whole(self):
        import ifcopenshell
        import ifcopenshell.validate as oficial
        for esquema in ("IFC4", "IFC2X3"):
            with self.subTest(esquema):
                ruta, dicho = self.dibuja(RED, EQUIPOS, esquema, esquema=esquema)
                nota = oficial.json_logger()
                oficial.validate(ifcopenshell.open(ruta), nota, express_rules=True)
                self.assertEqual(nota.statements, [])
                modelo = openbim.abre(ruta)
                dada = redes.revisa(modelo)
                self.assertEqual((dada["continua"], dada["redes_separadas"]), ("sí", 1), dada)
                lista, base = redes.datos(modelo)
                p1 = next(f for f in lista if f["nombre"] == "P1")
                self.assertEqual((p1["caudal_m3h"], p1["velocidad_m_s"], p1["perdida_pa"]), (4200, 4.861, 3.2))
                self.assertEqual({f["nombre"]: redes.seccion(f) for f in lista},
                                 {"Montante": "600 × 400 mm", "P1": "600 × 400 mm", "R1": "Ø 250 mm", "P2": "500 × 400 mm", "P3": "Ø 400 mm"})
                self.assertEqual(base["falta"].get("caudal_m3h"), None)

    def test_pipes_are_pipes(self):
        ruta, _ = self.dibuja([T("A", [0, 0, 1], [5, 0, 1], diametro_mm=80), T("B", [5, 0, 1], [5, 5, 1], diametro_mm=80)], uso="agua fría", esquema="IFC2X3")
        self.assertEqual({f["clase"] for f in redes.datos(openbim.abre(ruta))[0]}, {"IfcPipeSegment"})

    def test_what_cannot_be_drawn_is_said_and_nothing_is_guessed(self):
        recto = T("A", [0, 0, 3], [10, 0, 3], **RECT)
        for tramos, equipos, codigo in (
                ([], None, "RED_DATO"), ([recto, recto], None, "RED_DATO"), ([T("A", [0, 0, 0], [0, 0, 0], **RECT)], None, "RED_DATO"),
                ([T("A", [0, 0, 0], [5, 0, 0])], None, "RED_DATO"), ([{**recto, "color": "rojo"}], None, "RED_DATO"),
                ([recto, T("B", [5, 0, 3], [5, 5, 3], diametro_mm=200)], None, "RED_NUDO"),
                ([recto, T("B", [10, 0, 3], [10, 5, 3], ancho_mm=300, alto_mm=400)], None, "RED_NUDO"),
                ([recto], [{"id": "X", "tipo": "cohete", "en": [0, 0, 3], "medidas_mm": [1, 1, 1]}], "RED_DATO")):
            with self.assertRaises(Fallo) as fallo:
                redes.crea(tramos, equipos)
            self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        with self.assertRaises(Fallo):
            redes.crea([recto], uso="telepatía")

    def test_flows_that_do_not_add_up_are_warned(self):
        mal = [dict(t, caudal_m3h=2000) if t["id"] == "R1" else t for t in RED]
        self.assertTrue(redes.crea(mal)[1].get("avisos"))
        self.assertFalse(redes.crea(RED)[1].get("avisos"))

    def test_the_system_is_named_with_its_accents(self):
        ruta, _ = self.dibuja([T("A", [0, 0, 3], [5, 0, 3], **RECT)], uso="extracción")
        self.assertEqual(redes.datos(openbim.abre(ruta))[0][0]["sistema"], "Extracción")

    def test_it_takes_the_floors_of_the_model_it_is_for_and_clashes_can_be_looked_for(self):
        dicho = openbim_mcp.crear_red("Nueva", [T("N1", [0, 1, 3], [12, 1, 3], **RECT)], referencia=self.muros)
        self.assertTrue(dicho["guardado_en"].endswith(os.path.join("OpenBIM", "Nueva.ifc")))
        suyas = {f["planta"] for f in openbim.abre(self.muros).filas if f["planta"]}
        self.assertLessEqual({f["planta"] for f in openbim.abre(dicho["guardado_en"]).filas if f["clase"] == "IfcDuctSegment"}, suyas)
        choca = openbim_mcp.buscar_choques(dicho["guardado_en"], self.muros)
        while "en_marcha" in choca:
            choca = openbim_mcp.seguir_choques()
        self.assertIsInstance(choca["choques"], int)


@unittest.skipUnless(HAY, "falta IfcOpenShell")
class LeeTests(ConRed):
    def obra(self, *piezas, nombre="ajeno"):
        obra = obra_ifc.Obra("Nave Hidrotec", semilla=7)
        for n, datos in enumerate(piezas):
            obra.tubo("IfcDuctSegment", f"D{n}", (0, n * 1000, 3000), 315, 6000, datos=datos)
        return openbim.abre(str(obra.guarda(self.casa / f"{nombre}.ifc")))

    def test_the_names_of_other_programs_are_understood_with_the_unit_they_write(self):
        lista, base = redes.datos(self.obra({"X": {"Air Flow (l/s)": R(100), "Pressure Drop [mmca]": R(1)}}))
        self.assertAlmostEqual(lista[0]["caudal_m3h"], 360, 1)
        self.assertAlmostEqual(lista[0]["perdida_pa"], 9.8066, 2)
        self.assertEqual(base["campos_usados"]["caudal_m3h"], "X.Air Flow (l/s)")

    def test_a_number_without_unit_or_that_reads_two_ways_is_not_converted(self):
        lista, base = redes.datos(self.obra({"X": {"Caudal": R(4200)}}))
        self.assertNotIn("caudal_m3h", lista[0])
        self.assertTrue(base["sin_convertir"])
        self.assertNotIn("caudal_m3h", redes.datos(self.obra({"X": {"Caudal": ("IfcLabel", "4.200 m3/h")}}, nombre="b"))[0][0])
        self.assertEqual(redes.datos(self.obra({"X": {"Caudal": R(4200)}}, nombre="c"), campos={"caudal_m3h": "X.Caudal [m3/h]"})[0][0]["caudal_m3h"], 4200)

    def test_a_duct_drawn_from_the_floor_up_has_no_section_until_the_file_says_it(self):
        obra = obra_ifc.Obra("Nave Hidrotec", semilla=8)
        obra.caja("IfcDuctSegment", "De abajo arriba", (0, 0, 3000), (10000, 600, 400))
        lista, base = redes.datos(openbim.abre(str(obra.guarda(self.casa / "caja.ifc"))))
        self.assertEqual((redes.seccion(lista[0]), base["falta"]["sección"]), ("", "en 1 de 1"), "10000 × 600 no es su sección: es su planta")

    def test_a_short_wide_piece_drawn_along_its_axis_keeps_its_section(self):
        ruta, _ = self.dibuja([T("Corto", [0, 0, 3], [0.3, 0, 3], **RECT)], nombre="corto")
        self.assertEqual(redes.seccion(redes.datos(openbim.abre(ruta))[0][0]), "600 × 400 mm")

    def test_a_network_without_ports_is_not_called_continuous(self):
        self.assertEqual(redes.revisa(self.obra({}, {}))["continua"], "no se puede saber: el archivo no trae bocas")

    def test_open_ends_and_displaced_mouths_are_found(self):
        import ifcopenshell
        ruta, _ = self.dibuja(RED, EQUIPOS)
        ifc = ifcopenshell.open(ruta)
        ifc.remove(ifc.by_type("IfcRelConnectsPorts")[0])
        ifc.write(str(self.casa / "rota.ifc"))
        self.assertEqual(redes.revisa(openbim.abre(str(self.casa / "rota.ifc")))["continua"], "no")


@unittest.skipUnless(HAY, "falta IfcOpenShell")
class EdificiusTests(ConRed):
    def test_it_prepares_the_certified_schema_and_says_how_it_goes_in(self):
        dicho = edificius_mcp.preparar_ifc("Red", RED, EQUIPOS)
        self.assertEqual(dicho["esquema"], "IFC2X3")
        self.assertIn(os.path.join("LIV", "Edificius"), dicho["guardado_en"])
        self.assertIn("un solo bloque", dicho["como_se_mete"][0])

    def test_what_is_lost_on_the_way_back_is_named(self):
        import ifcopenshell
        import ifcopenshell.guid
        enviado = edificius_mcp.preparar_ifc("Red", RED, EQUIPOS)["guardado_en"]
        self.assertEqual(edificius_mcp.comprobar_vuelta(enviado, enviado)["conclusion"], "La red ha vuelto entera.")
        ifc = ifcopenshell.open(enviado)
        ifc.remove(next(e for e in ifc.by_type("IfcFlowFitting") if e.Name == "Codo 1"))      # deja sus bocas sueltas
        for e in ifc.by_type("IfcRoot"):
            e.GlobalId = ifcopenshell.guid.new()
        vuelto = str(self.casa / "vuelto.ifc")
        ifc.write(vuelto)
        dicho = edificius_mcp.comprobar_vuelta(enviado, vuelto)
        self.assertEqual(dicho["perdidos"], ["Codo 1"])
        self.assertEqual(dicho["uniones"]["enviadas"] - dicho["uniones"]["conservadas"], 2)
        self.assertIn("no ha vuelto entera", dicho["conclusion"])

    def test_an_export_with_generic_objects_is_warned(self):
        obra = obra_ifc.Obra("Nave Hidrotec", semilla=5)
        obra.tubo("IfcDuctSegment", "D", (0, 0, 0), 315, 6000)
        obra.caja("IfcBuildingElementProxy", "Cosa", (0, 0, 0), (100, 100, 100))
        dicho = edificius_mcp.revisar_exportacion(str(obra.guarda(self.casa / "e.ifc")))
        self.assertTrue(dicho["objetos_genericos"].startswith("1:"))
        self.assertIn("no dice que venga de Edificius", dicho["aviso"])


def _gela(tipo, pide):
    """El motor, de mentira: cada tramo a 5 m/s y 1 Pa por metro."""
    if pide["caudal_m3h"] == 666:
        raise Fallo("No vale el caudal.", "GELA_DATOS", 422)
    return {"status": "preview", "warnings": [], "assumptions": ["Densidad 1,204"],
            "result": {"velocidad_m_s": 5.0, "perdida_pa_m": 1.0, "perdida_pa": pide["largo_m"]}}


class ConGela(Caso):
    def setUp(self):
        super().setUp()
        self.pedido = []
        for parche in (mock.patch.object(cype_mcp, "_entorno_gela", return_value={}), mock.patch.object(gela_mcp, "_version", return_value="1.7"),
                       mock.patch.object(gela_mcp, "calcula", side_effect=lambda t, p: (self.pedido.append(p), _gela(t, p))[1]),
                       mock.patch.object(cype_mcp, "_HECHOS", {})):
            parche.start()
            self.addCleanup(parche.stop)


class ContrasteTests(ConGela):
    TRAMO = {"id": "T1", **RECT, "largo_m": 10, "caudal_m3h": 4200}

    def test_each_number_is_compared_and_the_worst_goes_first(self):
        dicho = cype_mcp.contrastar(tramos=[{**self.TRAMO, "velocidad_m_s": 5.1, "perdida_pa": 10}, {**self.TRAMO, "id": "T2", "perdida_pa": 15},
                                            {**self.TRAMO, "id": "T3", "perdida_pa_m": 1.02}], rugosidad_mm=0.15)
        self.assertEqual((dicho["comparados"], dicho["coinciden"], dicho["difieren"]), (3, 2, 1))
        self.assertEqual((dicho["lista"][0]["tramo"], dicho["lista"][0]["diferencia_pct"]), ("T2", {"perdida_pa": 50.0}))
        self.assertEqual({p["rugosidad_mm"] for p in self.pedido}, {0.15}, "la que dijo la persona, y ninguna otra")
        self.assertNotIn("densidad_kg_m3", self.pedido[0])

    def test_what_cannot_be_compared_is_said_and_never_counts_as_matching(self):
        dicho = cype_mcp.contrastar(tramos=[self.TRAMO, {"id": "T2", "caudal_m3h": 100, "velocidad_m_s": 2}, {**self.TRAMO, "id": "T3", "caudal_m3h": 666, "perdida_pa": 1}],
                                    rugosidad_mm=0.15)
        self.assertEqual((dicho["comparados"], dicho["coinciden"], dicho["sin_comparar"]), (0, 0, 3))
        porque = {f["tramo"]: f["sin_comparar"] for f in dicho["lista"]}
        self.assertIn("no hay con qué comparar", porque["T1"])
        self.assertEqual(porque["T2"], "falta largo, sección")
        self.assertIn("No vale el caudal", porque["T3"])

    def test_the_roughness_is_asked_and_not_assumed(self):
        for datos, codigo in (({"tramos": [self.TRAMO]}, "CYPE_RUGOSIDAD"), ({"rugosidad_mm": 0.1}, "CYPE_QUE"),
                              ({"rugosidad_mm": 0.1, "tramos": [{"id": "x", "color": 1}]}, "RED_DATO")):
            with self.assertRaises(Fallo) as fallo:
                cype_mcp.contrastar(**datos)
            self.assertEqual(fallo.exception.code, codigo)

    def test_a_long_network_goes_in_parts_without_losing_any(self):
        tramos = [{**self.TRAMO, "id": f"T{n}", "perdida_pa": 10} for n in range(90)]
        vistos, desde = 0, 1
        while desde:
            dicho = cype_mcp.contrastar(tramos=tramos, rugosidad_mm=0.15, desde=desde)
            vistos += dicho["comparados"]
            desde = int(dicho["sigue_en"].split(":")[1]) if "sigue_en" in dicho else 0
        self.assertEqual(vistos, 90)

    def test_the_excel_carries_what_is_needed_to_repeat_it(self):
        n = cype_mcp.contrastar(tramos=[{**self.TRAMO, "id": "=1+1", "perdida_pa": 10}], rugosidad_mm=0.15)["contraste"]
        dicho = documentos.lee(Path(cype_mcp.guardar_contraste(n)["guardado_en"]))
        for lleva in ("Motor de GELA\t1.7", "Rugosidad (mm)\t0.15", "Coincide", "Pendiente: tiene que revisarlo un ingeniero", "'=1+1"):
            self.assertIn(lleva, dicho)
        with self.assertRaises(Fallo):
            cype_mcp.guardar_contraste(99)


class CypeTests(Caso):
    def test_without_gela_it_says_so_instead_of_calculating_by_itself(self):
        with self.assertRaises(Fallo) as fallo:
            cype_mcp.contrastar(tramos=[{**ContrasteTests.TRAMO, "perdida_pa": 1}], rugosidad_mm=0.1)
        self.assertEqual(fallo.exception.code, "CYPE_GELA")

    def test_the_projects_are_those_of_the_chosen_folder_and_links_are_not_followed(self):
        with self.assertRaises(Fallo) as fallo:
            cype_mcp.proyectos()
        self.assertIn("Directorio de ficheros", str(fallo.exception))
        base = self.casa / "Documentos" / "CYPE"
        obra = base / "user_1" / "proy_884" / "CYPEHVAC"
        obra.mkdir(parents=True)
        (obra / "Clima.ifc").write_text("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('x'),'2;1');\nFILE_NAME('Clima.ifc','2026-12-01T10:00:00',('A'),('B'),"
                                        "'CYPE','CYPEHVAC 2027.b Versi\\X2\\00F3\\X0\\n','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;", encoding="utf-8")
        (obra / "programa.exe").write_bytes(b"x")
        secreto = self.raiz / "fuera"
        secreto.mkdir()
        (secreto / "ajeno.pdf").write_bytes(b"x")
        try:
            (obra / "enlace").symlink_to(secreto, target_is_directory=True)
        except OSError:
            pass
        llaves.guarda("cype", carpeta=str(base))
        self.assertEqual([o["obra"] for o in cype_mcp.proyectos()["obras"]], ["proy_884"])
        suyos = cype_mcp.proyecto("884")["archivos"]
        self.assertEqual([Path(a["archivo"]).name for a in suyos], ["Clima.ifc"])
        self.assertEqual((suyos[0]["programa"], suyos[0]["exportado"], suyos[0]["esquema"]), ("CYPEHVAC 2027.b Versión", "2026-12-01 10:00", "IFC4"))
        for otra in ("", "..", "../..", "user_1"):
            with self.assertRaises(Fallo):
                cype_mcp.proyecto(otra)

    @unittest.skipUnless(HAY, "falta IfcOpenShell")
    def test_the_rooms_come_with_their_loads_as_the_file_says_them(self):
        obra = obra_ifc.Obra("Nave Hidrotec", semilla=9)
        obra.caja("IfcSpace", "Oficina 1", (0, 0, 0), (5000, 4000, 2700), datos={"CYPE": {"Carga de refrigeración (W)": R(2350), "Color": ("IfcLabel", "rojo")}})
        ruta = str(obra.guarda(self.casa / "r.ifc"))
        self.assertEqual(cype_mcp.resultados(ruta, "recintos")["lista"][0]["datos"], {"CYPE.Carga de refrigeración (W)": 2350.0})
        for que, codigo in (("tramos", "CYPE_NADA"), ("todo", "CYPE_QUE")):
            with self.assertRaises(Fallo) as fallo:
                cype_mcp.resultados(ruta, que)
            self.assertEqual(fallo.exception.code, codigo)


@unittest.skipUnless(HAY, "falta IfcOpenShell")
class ServidorTests(ConGela):
    def test_every_tool_says_if_it_writes_and_none_pretends_to_drive_the_program(self):
        try:
            import asyncio

            for modulo, cual, escriben in ((cype_mcp, "cype", {"guardar_contraste"}), (edificius_mcp, "edificius", {"preparar_ifc"})):
                todas = asyncio.run(modulo.servidor().list_tools())
                self.assertEqual({t.name for t in todas if not t.annotations.read_only_hint}, escriben)
                self.assertEqual({t.name for t in todas} - escriben, set(programas.POR_ID[cual].lee))
        except ImportError:
            self.skipTest("falta el paquete mcp")
        self.assertIn("no ofrece ninguna forma", cype_mcp.estado()["no_se_puede"])
        self.assertIn("SDK", edificius_mcp.estado()["bloqueado"]["por_que"])

    def test_every_tool_passes_each_field_to_its_place(self):
        try:
            cype, edificius, abierto = cype_mcp.servidor(), edificius_mcp.servidor(), openbim_mcp.servidor()
        except ImportError:
            self.skipTest("falta el paquete mcp")
        hecho = llama_a(edificius, "preparar_ifc", nombre="Red", tramos=RED, equipos=EQUIPOS, sistema="Impulsión 1", uso="impulsión", proyecto="Torre Norte",
                        plantas=[{"nombre": "Nivel 1", "cota_m": 0}], radio_ancho=1.2)
        ruta = hecho["guardado_en"]
        self.assertEqual(llama_a(edificius, "revisar_exportacion", archivo=ruta, cuales={"clase": "ductos"})["esquema"], "IFC2X3")
        self.assertEqual(llama_a(edificius, "datos_red", archivo=ruta, desde=2, cuantos=1)["lista"][0]["sistema"], "Impulsión 1")
        self.assertEqual(llama_a(edificius, "comprobar_vuelta", enviado=ruta, devuelto=ruta)["perdidos"], [])
        self.assertEqual(llama_a(cype, "resultados", archivo=ruta, que="tramos", cuales={"nombre": "P1"}, desde=1, cuantos=5)["cuantos"], 1)
        dicho = llama_a(cype, "contrastar", archivo=ruta, cuales={"nombre": "P1"}, rugosidad_mm=0.09, tolerancia_pct=60, densidad_kg_m3=1.1)
        self.assertEqual((dicho["comparados"], self.pedido[0]["rugosidad_mm"], self.pedido[0]["densidad_kg_m3"]), (1, 0.09, 1.1))
        self.assertTrue(llama_a(cype, "guardar_contraste", contraste=dicho["contraste"], nombre="Uno")["guardado_en"].endswith("Uno.xlsx"))
        otra = llama_a(abierto, "crear_red", nombre="Otra", tramos=RED, equipos=EQUIPOS)
        self.assertEqual(llama_a(abierto, "revisar_red", archivo=otra["guardado_en"])["continua"], "sí")
        self.assertEqual(llama_a(abierto, "datos_red", archivo=otra["guardado_en"])["cuantos"], 5)


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.casa = casa_de_prueba(self)

    def test_one_engine_serves_the_three_and_the_folder_of_cype_is_optional(self):
        for cual in programas.CON_IFC:
            self.assertEqual(programas.falta(programas.POR_ID[cual]), "instalar")
        with mock.patch.object(programas, "_openbim_listo", return_value=True):
            for cual in programas.CON_IFC:
                p = programas.POR_ID[cual]
                self.assertEqual(programas.falta(p), "", "sin elegir carpeta también vale")
                self.assertIn(cual + "_mcp", json.dumps(programas._receta(p), default=str))
            llaves.guarda("cype", puesta=True)
            self.assertIn("Directorio de ficheros", programas._fila(programas.POR_ID["cype"])["aviso"])

    def test_the_box_that_asks_sums_up_what_will_be_drawn(self):
        for cual, herramienta in (("edificius", "preparar_ifc"), ("openbim", "crear_red")):
            self.assertEqual(programas.POR_ID[cual].avisa(herramienta, {"tramos": RED, "equipos": EQUIPOS}),
                             ["5 tramos y 3 equipos, con secciones de 600 × 400 mm, Ø 250 mm, 500 × 400 mm, Ø 400 mm."])
            self.assertEqual(programas.POR_ID[cual].avisa(herramienta, {"tramos": "x"}), [])

    def test_two_installs_of_the_same_engine_do_not_run_at_once(self):
        with mock.patch.object(programas, "_HACE", {"openbim": "instalando"}), self.assertRaises(Fallo) as fallo:
            programas.desde_ventana({"programa": "cype", "hace": "instala"})
        self.assertEqual(fallo.exception.code, "PROGRAMA_EN_ELLO")


if __name__ == "__main__":
    unittest.main()
