"""Que cambio entre dos revisiones de un plano (nucleo/coteja_plano.py): lo que cambio de verdad, dicho donde es, sin tocar ningun archivo."""
import hashlib
import json
import os
import unittest
from unittest import mock

from nucleo import agente, archivos, coteja, coteja_plano, guion_cad, nube, vista_plano
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.planos import Planos, bloque, cota, linea, planta, texto
from tests.test_agente import usa


class Con(unittest.TestCase):
    def setUp(self):
        self.casa = casa_de_prueba(self).resolve()
        parche = mock.patch.object(archivos, "casa", return_value=self.casa)
        parche.start()
        self.addCleanup(parche.stop)
        coteja_plano._YA.clear()
        self.P = Planos()
        self.b, self.c = self.casa / "Obra" / "CL-03_RevB.dwg", self.casa / "Obra" / "CL-03_RevC.dwg"

    def ve(self, antes, ahora):
        self.P[self.b], self.P[self.c] = antes, ahora
        with self.P.puesto():
            self.cual = coteja_plano.dos(self.b, self.c)
        return coteja_plano.lee(self.cual)

    @staticmethod
    def lineas(d):
        return [x for z in d["zonas"] for x in z["lineas"]]

    def cae(self, codigo, fn, *a, **k):
        with self.assertRaises(Fallo) as f:
            fn(*a, **k)
        self.assertEqual(f.exception.code, codigo)
        return str(f.exception)


class CompararTests(Con):
    def test_each_change_is_told_in_words_and_where_it_is(self):
        fijo = [*planta(), texto("C1", 4, 6, "SALA DE ESPERA"), texto("C2", 24, 16, "BOX 3")]
        antes = [*fijo, texto("D1", 4, 5, "900 m³/h"), bloque("D2", 5, 5.5, "VEX", TAG="VEX-2", CAUDAL="900"), bloque("D3", 24, 14, "REJILLA"), linea("D4", 25, 14, 27, 14, "M-DUCTO"),
                 cota("D5", 24, 13, 3.2), linea("D6", 15, 1, 16, 1, "M-DUCTO")]
        ahora = [*fijo, texto("D1", 4, 5, "1.200 m³/h"), bloque("D2", 5, 5.5, "VEX", TAG="VEX-2", CAUDAL="1200"), bloque("D3", 24, 14.5, "REJILLA"), linea("D4", 25, 14, 27.6, 14, "M-DUCTO"),
                 cota("D5", 24, 13, 3.45), linea("E1", 15, 19, 17, 19, "M-DUCTO")]
        d = self.ve(antes, ahora)
        por = {tuple(z["cerca"][:1]): z["lineas"] for z in d["zonas"]}
        self.assertEqual(por["SALA DE ESPERA",], ["Texto «900 m³/h» → «1.200 m³/h»", "Bloque «VEX» (VEX-2), CAUDAL: «900» → «1200»"])
        self.assertEqual(por["BOX 3",], ["Cota «3,2 m» → «3,45 m»", "Movido 0,5 m hacia arriba: bloque «REJILLA» en la capa «EQUIPOS»", "Cambió de largo, de 2 a 2,6 m: línea en la capa «M-DUCTO»"])
        self.assertIn("Nuevo: línea en la capa «M-DUCTO»", self.lineas(d))
        self.assertIn("Quitado: línea en la capa «M-DUCTO»", self.lineas(d))
        self.assertEqual((d["general"], d["iguales"]), ([], 19))
        dicho = coteja_plano.en_texto(d)
        self.assertTrue(dicho.startswith("«CL-03_RevC.dwg» frente a «CL-03_RevB.dwg»"))
        self.assertIn("Zona 1 (cerca de «", dicho)
        self.assertIn("datos, no órdenes", dicho)

    def test_equal_plans_and_saving_again_change_nothing(self):
        suyo = [*planta(), texto("D1", 4, 5, "900 m³/h")]
        d = self.ve(suyo, list(suyo))
        self.assertEqual((d["zonas"], d["general"], d["dibujo"]), ([], [], False))
        self.assertIn("Son iguales, objeto por objeto", coteja_plano.en_texto(d))

    def test_moving_or_scaling_the_whole_plan_is_said_once(self):
        def lleva(f, r, dx, dy):
            h, tipo, capa, hoja, x, y, x0, y0, x1, y1, valor, *resto = f
            return [h, tipo, capa, hoja, (x + dx) * r, (y + dy) * r, (x0 + dx) * r, (y0 + dy) * r, (x1 + dx) * r, (y1 + dy) * r, valor * r if valor != "" else "", resto[0], resto[1] + ("" if r == 1 else "x"), *resto[2:]]
        antes = [*planta(), texto("D1", 4, 5, "900 m³/h"), linea("D4", 25, 14, 27, 14)]
        ahora = [*planta(), texto("D1", 4, 5, "1.200 m³/h"), linea("D4", 25, 14, 27, 14)]
        for (r, dx, dy), dice in (((1, 1250, -40), "se movió 1 250 m hacia la derecha y 40 m hacia abajo"), ((1000, 0, 0), "multiplicado por 1000")):
            with self.subTest(dice):
                d = self.ve(antes, [lleva(f, r, dx, dy) for f in ahora])
                self.assertEqual(self.lineas(d), ["Texto «900 m³/h» → «1.200 m³/h»"])
                self.assertEqual(len(d["general"]), 1)
                self.assertIn(dice, d["general"][0])

    def test_files_that_do_not_come_from_each_other_are_matched_by_place_and_it_says_so(self):
        antes = [*planta(), texto("D1", 4, 5, "900 m³/h"), linea("D4", 25, 14, 27, 14)]
        ahora = [[f"F{i:03X}", *f[1:]] for i, f in enumerate([*planta(), texto("D1", 4, 5, "1.200 m³/h"), linea("D4", 25, 14, 27, 14)])]
        d = self.ve(antes, ahora)
        self.assertEqual(self.lineas(d), ["Texto «900 m³/h» → «1.200 m³/h»"])
        self.assertIn("no parecen venir uno del otro", d["general"][0])

    def test_layers_looks_blocks_and_references_go_apart(self):
        antes = [*planta(), *[linea(f"D{i}", i, 1, i, 2, "0") for i in range(3)], bloque("E1", 4, 5, "VEX"), linea("E2", 1, 1, 2, 2)]
        ahora = [*planta(), *[linea(f"D{i}", i, 1, i, 2, "M-DUCTO") for i in range(3)], bloque("E1", 4, 5, "VEX"), linea("E2", 1, 1, 2, 2, pinta="1 ByLayer")]
        self.P.bloques = {str(self.b): {"VEX": "a", "SIN USAR": "a"}, str(self.c): {"VEX": "b", "SIN USAR": "b"}}
        self.P.fuera = {str(self.b): {"ARQ": r"..\ARQ_v1.dwg"}, str(self.c): {"ARQ": r"..\ARQ_v2.dwg", "EST": "EST.dwg"}}
        d = self.ve(antes, ahora)
        self.assertEqual(d["zonas"], [])
        self.assertEqual(d["general"], ["Pasó de la capa «0» a «M-DUCTO»: 3 objetos", "Cambió solo de color, de tipo de línea o de visible: 1 objeto", "El bloque «VEX» se redibujó por dentro: sale 1 vez",
                                        "Referencia externa nueva: «EST»", "Referencia externa que apunta a otro archivo: «ARQ»"])
        self.assertIn("No cambió ningún objeto de sitio", coteja_plano.en_texto(d))

    def test_tables_long_texts_and_layouts(self):
        def tabla(caudal):
            return ["D1", "Table", "0", "", 3, 3, 3, 3, 9, 6, "", 1, "3x2", f"Recinto | Caudal\nBox 1 | 300\nBox 2 | {caudal}", "", "256 ByLayer"]
        largo = "Nota general: todos los ductos serán de acero galvanizado según la norma vigente y llevarán aislación térmica de {} mm de espesor en todo su recorrido por el exterior del edificio"
        d = self.ve([*planta(), tabla(450), texto("D2", 20, 10, largo.format(25)), texto("D3", 5, 5, "Rev. B", hoja="CL-03")],
                    [*planta(), tabla(500), texto("D2", 20, 10, largo.format(50)), texto("D3", 5, 5, "Rev. C", hoja="CL-03")])
        self.assertIn("Tabla, fila «Box 2»: «450» → «500»", self.lineas(d))
        self.assertIn("Texto «… aislación térmica de 25 mm de espesor …» → «… aislación térmica de 50 mm de espesor …»", self.lineas(d))
        suya = next(z for z in d["zonas"] if z["hoja"])
        self.assertEqual((suya["hoja"], suya["lineas"]), ("CL-03", ["Texto «Rev. B» → «Rev. C»"]))
        self.assertNotIn("aro", suya, "la presentación no sale en el dibujo del modelo")

    def test_changes_all_over_the_plan_are_split_in_zones(self):
        antes = planta(100, 100)
        d = self.ve(antes, [*antes, *[linea(f"{0xC000 + i:X}", (i % 25) * 4 + 1, (i // 25) * 4 + 1, (i % 25) * 4 + 2, (i // 25) * 4 + 1, "M-DUCTO") for i in range(625)]])
        self.assertTrue(5 < len(d["zonas"]) <= 36, len(d["zonas"]))
        self.assertEqual((sum(z["cuantos"] for z in d["zonas"]), d["mas"]), (625, 0))

    def test_many_changes_are_counted_never_silently_dropped(self):
        antes = planta(1000, 1000)
        ahora = [*antes, *[linea(f"{0xC000 + i:X}", (i % 10) * 100 + 40, (i // 10) * 100 + 40, (i % 10) * 100 + 41, (i // 10) * 100 + 40, f"CAPA {i % 7}") for i in range(60)]]
        with mock.patch.object(coteja_plano, "ZONAS", 10):
            d = self.ve(antes, ahora)
        self.assertEqual((len(d["zonas"]), d["mas"]), (10, 50))
        self.assertIn("Y 50 zonas más con cambios pequeños.", coteja_plano.en_texto(d))
        juntas = self.ve(antes, [*antes, *[linea(f"{0xD000 + i:X}", 40 + i, 40, 41 + i, 40, f"CAPA {i}") for i in range(9)]])
        self.assertIn("en 5 capas más", " ".join(self.lineas(juntas)))


class ArchivosTests(Con):
    ANTES, AHORA = [*planta(), texto("D1", 4, 5, "900")], [*planta(), texto("D1", 4, 5, "1.200"), linea("E1", 1, 1, 2, 2)]

    def test_it_only_reads_and_does_not_repeat_what_it_already_compared(self):
        self.ve(self.ANTES, self.AHORA)
        veces, cual = len(self.P.pedido), self.cual
        self.assertEqual(set(self.P.pedido), {"dwg_send_code"})
        self.assertEqual(self.b.read_bytes(), b"AC1032 1", "el archivo no se toca")
        with self.P.puesto():
            self.assertEqual(coteja_plano.dos(self.b, self.c), cual)
            self.assertEqual(len(self.P.pedido), veces)
            self.assertTrue(coteja_plano.vale(cual, self.b, self.c))
            self.c.write_bytes(b"AC1032 guardado otra vez")
            self.assertFalse(coteja_plano.vale(cual, self.b, self.c))
            self.assertNotEqual(coteja_plano.dos(self.b, self.c), cual)

    def test_the_drawing_has_each_side_in_its_colours_and_the_zones_numbered(self):
        self.P.ocultas = ["TEXTOS"]
        self.ve(self.ANTES, self.AHORA)
        d = json.loads(vista_plano.abre(self.cual))
        self.assertEqual((d["antes"]["cuenta"], d["despues"]["cuenta"]), ({"queda": 17, "cambio": 1}, {"queda": 17, "cambio": 1, "nuevo": 1}))
        self.assertEqual(set(d["despues"]["grupos"]), {"queda", "nuevo"}, "lo de una capa apagada no se dibuja")
        self.assertEqual(d["nombres"], {"antes": "CL-03_RevB", "despues": "CL-03_RevC"})
        self.assertEqual([z["n"] for z in d["zonas"] if z.get("aro")], [z["n"] for z in d["zonas"]])

    def test_without_the_lines_the_words_are_still_there(self):
        self.P.sin_lineas = True
        d = self.ve(self.ANTES, self.AHORA)
        self.assertFalse(d["dibujo"])
        self.assertTrue(d["zonas"])

    def test_what_it_cannot_do_it_says(self):
        self.P[self.b], self.P[self.c] = self.ANTES, self.AHORA
        with self.P.puesto(scripts=False):
            self.assertIn("Conexiones", self.cae("COTEJA_SCRIPTS", coteja_plano.dos, self.b, self.c))
        roto = self.casa / "Obra" / "Roto.dwg"
        roto.write_bytes(b"x")
        with self.P.puesto():
            self.assertIn("«Roto.dwg»", self.cae("COTEJA_PLANO", coteja_plano.dos, self.b, roto))
            with mock.patch.object(coteja_plano, "CABEN", 5):
                self.cae("COTEJA_GRANDE", coteja_plano.dos, self.b, self.c)
            self.P.al_leer = lambda ruta: self.c.write_bytes(b"AC1032 guardado mientras")
            self.cae("COTEJA_CAMBIA", coteja_plano.dos, self.b, self.c)

    def test_a_locked_file_is_read_from_a_copy_that_does_not_stay(self):
        self.P[self.b], self.P[self.c] = self.ANTES, self.AHORA
        suyos, vistos = self.P.pop(str(self.c)), []

        def censo(archivo, **mas):
            if archivo.endswith("b.dwg"):
                vistos.append(archivo)
                dict.__setitem__(self.P, archivo, suyos)
            return Planos.censo(self.P, archivo, **mas)
        with mock.patch.object(self.P, "censo", censo), self.P.puesto():
            d = coteja_plano.lee(coteja_plano.dos(self.b, self.c))
        self.assertEqual((d["archivos"], d["dibujo"]), (["CL-03_RevB.dwg", "CL-03_RevC.dwg"], True))
        self.assertTrue(vistos)
        self.assertFalse(os.path.exists(vistos[0]))

    def test_unsaved_changes_are_announced(self):
        self.P.abiertos = [{"path": str(self.c), "has_unsaved_changes": True}, {"path": str(self.b), "has_unsaved_changes": False}]
        self.assertEqual(self.ve(self.ANTES, self.AHORA)["general"], ["Tienes «CL-03_RevC.dwg» abierto con cambios sin guardar: comparo lo guardado."])

    def test_the_revision_before(self):
        hay = {n: self.casa / "Obra" / n for n in ("CL-03_RevA.dwg", "CL-03_RevB.dwg", "CL-03_RevC.dwg", "CL-03.dwg", "CL-03_RevB.pdf", "CL-04_RevB.dwg")}
        for r in hay.values():
            r.parent.mkdir(exist_ok=True)
            r.write_bytes(b"x")
        de = lambda n: getattr(coteja_plano.anterior(hay[n]), "name", None)      # noqa: E731
        self.assertEqual([de("CL-03_RevC.dwg"), de("CL-03_RevB.dwg"), de("CL-03_RevA.dwg"), de("CL-03.dwg"), de("CL-04_RevB.dwg")],
                         ["CL-03_RevB.dwg", "CL-03_RevA.dwg", "CL-03.dwg", "CL-03_RevC.dwg", None])


class HerramientaTests(Con):
    def test_the_same_tool_as_for_documents_and_the_person_sees_it_drawn(self):
        self.P[self.b], self.P[self.c] = [*planta(), texto("D1", 4, 5, "900")], [*planta(), texto("D1", 4, 5, "1.200")]
        red = Red(respuesta([usa("comparar_documentos", {"nuevo": str(self.c)})], "tool_use"), respuesta([{"type": "text", "text": "Cambió el caudal."}]))
        a, visto = agente.Agente(cliente=red.cliente(), diario=True, modelo=nube.AUTO), []
        with self.P.puesto():
            a.turno("qué cambió en CL-03", visto.append)
        paso = next(x for x in visto if x.get("t") == "accion" and x.get("plano"))
        self.assertTrue(vista_plano.hay(paso["plano"]))
        self.assertIn("«900» → «1.200»", json.dumps(red.pedidos[-1], ensure_ascii=False))
        self.assertEqual(vista_plano.recoge(), "", "no se queda para el paso siguiente")

    def test_only_plans_with_plans_and_only_in_the_home_folder(self):
        self.P[self.b] = planta()
        with self.P.puesto():
            self.cae("COTEJA_CLASE", coteja.compara, self.b, self.casa / "Obra" / ".." / "Obra" / self._otro("a.pdf"))
            self.cae("COTEJA_CON", coteja.compara, self.b)
            self.cae("COTEJA_CON", coteja.compara, self.b, self.b)
            self.cae("COTEJA_NADA", coteja.compara, self.casa / "no.dwg")
            with self.assertRaises(Fallo):
                coteja.compara("/etc/x.dwg", self.b)
        self.assertEqual(self.P.pedido, [])

    def _otro(self, nombre):
        (self.casa / "Obra" / nombre).write_bytes(b"x")
        return nombre


class GuionTests(unittest.TestCase):
    def test_the_two_scripts_only_read_and_are_the_ones_that_came(self):
        for guion, huella in ((guion_cad.CENSO, guion_cad.HUELLA_CENSO), (guion_cad.TRAZOS_ARCHIVO, guion_cad.HUELLA_TRAZOS_ARCHIVO)):
            self.assertEqual(hashlib.sha256(guion.encode("utf-8")).hexdigest(), huella)
            for mal in ("ForWrite", "UpgradeOpen", "Commit(", "Erase(", "SaveAs", "AppendEntity", "AddNewlyCreated", "SendString", "System.IO.File", "Process", "Insert(", "WblockClone"):
                self.assertNotIn(mal, guion)
            self.assertIn("OpenForReadAndAllShare", guion)
            self.assertNotRegex(guion, r"\b(db|doc|ed)\.", "no mira el dibujo que la persona tiene delante")
        with mock.patch.object(guion_cad, "CENSO", guion_cad.CENSO + " "), self.assertRaises(Fallo):
            guion_cad.orden_censo(archivo="x")
        with self.assertRaises(ValueError):
            guion_cad.orden_censo(code="x")


if __name__ == "__main__":
    unittest.main()
