"""python -m unittest tests.test_monday_sistema

El diagnostico de Monday contra la API de mentira: como se unen los tableros, en que no cuadran con la guia y si las
automatizaciones han dejado hecho lo suyo. La empresa es inventada."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import cobros, copia, herramientas, lugar, monday, monday_guia, monday_reglas, monday_sistema as ms, monday_tablero as mt, pc
from nucleo.errores import Fallo
from tests import test_programas as tp
from tests import monday_api_falsa as M
from tests.monday_api_falsa import un_tablero
from tests.test_monday_agentes import ConAgentes

E = ("Pre-Cierre", "Ganado", "Perdido")
G = [("g1", "Uno", "#579bfc")]
GUIA = """# Cómo va todo
Se empieza por el cliente.

# Clientes
Área: Comercial
Columnas: RUT, Email

# Ventas
Área: Comercial
Columnas: ID Proyecto, Monto Neto
Enlaza con: Clientes
Antes de «Ganado»: ID Proyecto
A «Ganado» solo desde «Pre-Cierre»
Con «Ganado», Monday crea en: Cobros, Obras en marcha
Con «Pre-Cierre», Monday lo mueve a: Cierres

# Cobros
Área: Finanzas
Subelementos: Participante, Monto Liquidado
Comprobantes: en las actualizaciones
No escribir en: Saldo

# Obras en marcha
Área: Operaciones
Es una carpeta
Columnas: Responsable

# Panel de ventas
Es un panel
"""


def con(columnas, **ajustes):
    for c in columnas["columns"]:
        if c["id"] in ajustes:
            c["settings"] = ajustes[c["id"]]
    return columnas


def empresa():
    ventas = con(un_tablero("VENTAS", [("cod", "ID Proyecto", "text"), ("estado", "Estado", "status", E), ("neto", "Monto Neto", "numbers"), ("cli", "Cliente", "board_relation"),
                                       ("mail", "Email", "mirror"), ("total", "Total", "formula")], G,
        [("1", "Hospital de Talca", "g1", {"cod": "P-014", "estado": "Ganado"}), ("2", "Nave Hidrotec", "g1", {"cod": "P-015", "estado": "Ganado"}),
         ("3", "Torre Norte", "g1", {"cod": "P-016", "estado": "Pre-Cierre"})]),
        cli={"boardIds": [401], "allowMultipleItems": False}, mail={"relation_column": {"cli": True}, "displayed_linked_columns": [{"board_id": "401", "column_ids": ["mail"]}]},
        total={"formula": "{neto} * 1.19"})
    clientes = un_tablero("Clientes", [("rut", "RUT", "text"), ("mail", "Correo", "email")], G, [("51", "Hidrotec", "g1", {}), ("52", "Hidrotec", "g1", {}), ("53", "Salud Sur", "g1", {})])
    cobros_ = con(un_tablero("Cobros", [("estado", "Estado", "status", ("Pendiente", "Pagado")), ("saldo", "Saldo", "numbers"), ("comp", "Comprobante", "file"), ("sub", "Subelementos", "subtasks")], G,
        [("10061", "P-014 Hospital de Talca", "g1", {"estado": "Pendiente"}), ("10062", "P-014 Hospital de Talca, saldo", "g1", {"estado": "Pendiente"})]), sub={"boardIds": [499]})
    cobros_["items"][0]["subs"] = 3
    return {"401": clientes, "402": ventas, "403": cobros_, "404": un_tablero("P-014 Hospital de Talca", [("resp", "Responsable", "people")], G, []),
            "405": un_tablero("P-015 Nave Hidrotec", [("quien", "Encargo", "people")], G, []),
            "499": un_tablero("Subelementos de Cobros", [("p", "Participante", "text"), ("m", "Monto pagado", "numbers")], G, [])}


class ConSistema(ConAgentes):
    def setUp(self):
        super().setUp()
        parche = mock.patch.dict(M.COLORES, dict.fromkeys(E, "#579bfc"))
        parche.start()
        self.addCleanup(parche.stop)
        self.api.enteros = empresa()
        self.autos = {"402": [{"n": "Cuando Estado cambia a Ganado, crear un elemento en Cobros", "va": True}]}
        self.mapa()
        monday_guia.pon("guia.md", GUIA.encode())

    def mapa(self, sin=("499",)):
        tableros = []
        for i, b in self.api.enteros.items():
            if i not in sin:
                uno = monday._un_tablero({"board": {"id": i, "name": b["name"], "url": f"https://estudio.monday.com/boards/{i}", "columns": b["columns"], "items_count": len(b["items"]), "groups": b["groups"]}})
                tableros.append({**uno, "automatismos": self.autos.get(i, []), "carpeta": "Obras en marcha" if i in ("404", "405") else ""})
        lugar.guarda(lugar.MONDAY, {**lugar.lee(lugar.MONDAY, {}), "hecho": time.time(), "tableros": tableros})

    def mira(self):
        """Como lo hace la ventana, pero sin hilo: al acabar no queda nada en marcha."""
        try:
            return ms.diagnostica()
        finally:
            monday._VA.clear()

    def cosas(self, donde=None):
        return [c["d"] for c in self.mira()["cosas"] if donde in (None, c["donde"])]

    def efectos(self):
        return {(e["estado"], e["a"]): (e["total"], e["estan"], e["autos"]) for a in self.mira()["apartados"] for e in a["efectos"]}


class LeerTests(ConSistema):
    def test_links_mirrors_formulas_and_subitems_are_told_by_name(self):
        self.mira()
        ventas = next(t for t in ms.panel()["tableros"] if t["id"] == "402")
        self.assertEqual(ventas["da"], [{"n": "Cliente", "a": [{"id": "401", "n": "Clientes"}]}])
        self.assertEqual(ventas["espejos"], [{"n": "Email", "de": [{"id": "401", "n": "Clientes", "c": ["Correo"]}]}])
        self.assertEqual(ventas["formulas"], [{"n": "Total", "dice": "«Monto Neto» * 1.19"}])
        clientes = next(t for t in ms.panel()["tableros"] if t["id"] == "401")
        self.assertEqual(clientes["recibe"], [{"id": "402", "n": "VENTAS", "por": "Cliente"}])
        self.assertEqual(next(t for t in ms.panel()["tableros"] if t["id"] == "403")["sub"], ["Participante", "Monto pagado"])

    def test_it_only_reads(self):
        self.mira()
        self.assertEqual(set(self.nombres()) - {"Esqueleto", "Subelementos", "Tablero", "SigueTablero"}, set())

    def test_an_older_api_without_the_access_level_still_works(self):
        self.api.vieja = True
        self.assertTrue(self.mira()["tableros"][0]["escribo"])

    def test_settings_in_their_older_shapes(self):
        t = ms._uno({"id": "7", "name": "X", "columns": [{"id": "r", "title": "R", "type": "board_relation", "settings": '{"boardIds": [9]}'},
                                                         {"id": "m", "title": "M", "type": "lookup", "settings": {"settings": {"relation_column": {"r": True}, "displayed_linked_columns": {"9": ["a"]}}}},
                                                         {"id": "z", "title": "Z", "type": "text", "archived": True}, {"id": "s", "title": "S", "type": "status", "settings": None}]})
        self.assertEqual((t["enlaza"][0]["a"], t["espejos"][0]["por"], t["espejos"][0]["de"], len(t["columnas"])), (["9"], "r", {"9": ["a"]}, 3))


class CompararTests(ConSistema):
    def test_what_the_guide_names_and_is_not_there(self):
        self.assertEqual(self.cosas("Clientes")[0], "No está la columna «Email».")
        self.assertIn("En los subelementos no está la columna «Monto Liquidado». Lo más parecido es «Monto pagado».", self.cosas("Cobros"))
        self.assertIn("No está la columna «Responsable». Pasa en 1 de sus 2 tableros.", self.cosas("Obras en marcha"))
        self.assertEqual([d for d in self.cosas("Ventas") if "columna" in d or "Ninguna" in d], [], "el nombre en mayúsculas es el mismo")
        self.assertEqual(self.cosas("Panel de ventas"), [], "un panel no se puede leer: no es un fallo")

    def test_a_board_that_is_missing_says_which_ones_look_like_it(self):
        self.api.enteros["403"]["name"] = "Cobros a clientes 2027"
        self.api.enteros["401"]["name"] = "Clientes"
        monday_guia.pon("g.md", "# Cobros proveedores\nColumnas: Saldo\n".encode())
        self.mapa()
        self.assertEqual(self.cosas("Cobros proveedores"), ["Tu guía habla de este tablero y no lo encuentro. Los que se parecen: «Cobros a clientes 2027»."])

    def test_a_link_or_a_state_that_is_gone(self):
        self.api.enteros["402"]["columns"][4]["settings"] = {}
        self.api.enteros["402"]["columns"][2]["settings"] = {"labels": [{"label": "Ganado"}]}
        d = self.cosas()
        self.assertIn("Ninguna columna lo enlaza con «Clientes».", d)
        self.assertIn("Ninguna columna de estado tiene «Pre-Cierre».", d)
        self.assertIn("La columna «Cliente» es de enlace, pero no está enlazada con ningún tablero.", d)

    def test_broken_mirrors_and_formulas_are_found_without_any_guide(self):
        monday_guia.quita()
        b = self.api.enteros
        b["401"]["columns"] = [c for c in b["401"]["columns"] if c["id"] != "mail"]
        b["402"]["columns"] = [c for c in b["402"]["columns"] if c["id"] != "neto"]
        b["403"]["acceso"] = "view"
        d = self.cosas()
        self.assertIn("La columna espejo «Email» enseña una columna de «Clientes» que ya no está.", d)
        self.assertIn("La fórmula «Total» usa una columna que ya no está.", d)
        self.assertIn("Con tu cuenta solo se puede mirar: ahí no podré registrar nada.", d)
        self.assertEqual(ms.panel()["apartados"], [])

    def test_repeated_names_are_pointed_out_but_two_instalments_are_not(self):
        c = next(c for c in self.mira()["cosas"] if c["donde"] == "Clientes" and "repetido" in c["d"])
        self.assertEqual((c["n"], c["q"]), ("ojo", ["Hidrotec"]))
        self.assertFalse([d for d in self.cosas("Cobros") if "repetido" in d])
        cuentas = next(a["cuentas"] for a in ms._todo()["apartados"] if a["t"] == "Cobros")
        self.assertEqual(cuentas["sub"], {"filas": 2, "con": 1, "mas": 3})


class EfectosTests(ConSistema):
    def test_what_monday_had_to_create_is_checked_in_the_rows(self):
        e = self.efectos()
        self.assertEqual(e[("Ganado", "Cobros")], (2, 1, 1), "P-014 tiene su cobro; P-015, no")
        self.assertEqual(e[("Ganado", "Obras en marcha")], (2, 2, 1), "un tablero por proyecto, dentro de la carpeta")
        c = next(c for c in ms._todo()["cosas"] if "en «Cobros»" in c["d"])
        self.assertEqual((c["n"], c["q"]), ("ojo", ["Nave Hidrotec"]))

    def test_a_finished_job_can_be_in_another_folder(self):
        monday_guia.pon("g.md", GUIA.replace("Obras en marcha\nCon", "Obras en marcha o Obras acabadas\nCon").encode())
        m = lugar.lee(lugar.MONDAY, {})
        next(t for t in m["tableros"] if t["id"] == "405")["carpeta"] = "Obras acabadas"
        lugar.guarda(lugar.MONDAY, m)
        self.assertEqual(self.efectos()[("Ganado", "Obras en marcha o Obras acabadas")], (2, 2, 1))

    def test_a_row_that_monday_did_not_move_on(self):
        self.assertEqual(self.efectos()[("Pre-Cierre", "Cierres")], (1, 0, 0))
        self.assertIn("1 fila sigue aquí en «Pre-Cierre»: Monday tenía que pasarlo a «Cierres».", self.cosas("Ventas"))

    def test_if_a_board_cannot_be_read_it_does_not_say_that_things_are_missing(self):
        de_verdad = ms.monday_proyectos._enteras
        def cae(t):
            if t["id"] == "403":
                raise Fallo("No.", "MONDAY_NO_PUEDE", 403)
            return de_verdad(t)
        with mock.patch.object(ms.monday_proyectos, "_enteras", cae):
            e = self.efectos()
        self.assertEqual(e[("Ganado", "Cobros")], (2, None, 1))
        self.assertTrue([c for c in ms._todo()["cosas"] if c["d"].startswith("No he podido leer «Cobros»")])
        self.assertFalse([c for c in ms._todo()["cosas"] if "no aparece" in c["d"]])

    def test_automations_that_cannot_be_seen_are_not_counted_as_none(self):
        self.autos["402"] = None
        self.mapa()
        self.assertIsNone(self.efectos()[("Ganado", "Cobros")][2])


class EnsenarTests(ConSistema):
    def test_from_the_window_it_runs_behind_and_the_panel_has_it(self):
        self.assertIsNone(monday.panel()["sistema"])
        self.assertEqual(monday.desde_ventana({"hace": "sistema"}), {"hecho": 0})
        monday.desde_ventana({"hace": "diagnosticar"})
        tp.espera(lambda: not monday._VA)
        self.assertEqual(monday._FALLO, {})
        r = monday.panel()["sistema"]
        self.assertGreater(r["mal"], 0)
        self.assertEqual(len(monday.desde_ventana({"hace": "sistema"})["tableros"]), 5)

    def test_an_old_map_is_walked_again_first(self):
        lugar.guarda(lugar.MONDAY, {**lugar.lee(lugar.MONDAY, {}), "hecho": time.time() - 7200})
        with mock.patch.object(monday, "aprende") as aprende:
            self.mira()
        aprende.assert_called_once()

    def test_the_file_to_send_has_no_rows_and_no_project_names(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pc, "carpeta", lambda _n: Path(d)):
            self.assertRaises(Fallo, ms.guarda_informe)
            self.mira()
            uno, otro = Path(monday.desde_ventana({"hace": "informe"})["ruta"]), Path(ms.guarda_informe())
            self.assertNotEqual(uno, otro)
            texto = uno.read_text(encoding="utf-8")
        for fuera in ("Hospital de Talca", "Hidrotec", "Salud Sur", "P-014"):
            self.assertNotIn(fuera, texto)
        for dentro in ("tablero de proyecto 1 [404]", "Cliente `cli` board_relation", "«Ganado» crea en «Cobros»: 1 de 2 están", "1 de 2 con subelementos (hasta 3)", "Monto pagado `m` numbers"):
            self.assertIn(dentro, texto)

    def test_claude_gets_the_links_with_the_board_and_the_diagnosis_apart(self):
        with self.assertRaises(Fallo):
            monday.dice("diagnostico")
        self.mira()
        self.assertIn("ENLAZA: «Cliente» → «Clientes»", monday.dice(tablero="VENTAS"))
        self.assertIn("ESPEJO (no se escribe): «Email» ← «Clientes»: Correo", monday.dice(tablero="VENTAS"))
        self.assertIn("(boardId 499): Participante, Monto pagado", monday.dice(tablero="Cobros"))
        dicho = monday.dice("diagnostico")
        self.assertIn("MAL · Clientes: No está la columna «Email».", dicho)
        self.assertTrue(dicho.startswith(monday.AJENO))
        self.assertIn("diagnostico", next(h for h in herramientas.CATALOGO if h.nombre == "monday").pide["que"]["enum"])

    def test_disconnecting_monday_forgets_it_and_the_backup_keeps_it(self):
        self.mira()
        self.assertIn("MONDAY_SISTEMA", copia.ENTRAN)
        monday.olvida()
        self.assertIsNone(ms.resumen())


class ComprobanteTests(ConSistema):
    def test_the_guide_can_send_the_receipts_to_the_updates(self):
        t = next(t for t in monday._tableros() if t["id"] == "403")
        self.assertTrue(monday_reglas.a_comentarios(t))
        p = mt._plan({"tablero": "Cobros", "tarea": "10061"}, trae=("pago.pdf", b"%PDF"))
        self.assertIsNone(p["columna"])
        monday_guia.quita()
        self.assertEqual(mt._plan({"tablero": "Cobros", "tarea": "10061"}, trae=("pago.pdf", b"%PDF"))["columna"]["id"], "comp")


class CuadraTests(unittest.TestCase):
    """Cada cuota lleva el importe del proyecto entero, y aparte su porcentaje."""
    C = [{"id": "n", "n": "Monto Neto", "tipo": "numbers"}, {"id": "b", "n": "Monto Bruto", "tipo": "formula"}, {"id": "p", "n": "% Pactado", "tipo": "numbers"},
         {"id": "i", "n": "IVA %", "tipo": "numbers"}, {"id": "c", "n": "Monto Cancelado", "tipo": "numbers"}]

    def ve(self, importe, pone=(), **celdas):
        return cobros._cuadra({"celdas": {k: {"t": x} for k, x in {"n": "10000000", "b": "11900000", "i": "19", **celdas}.items()}}, self.C, importe, pone)

    def test_the_share_of_the_total_is_what_was_due(self):
        self.assertEqual(self.ve(5950000, p="50"), "")
        self.assertEqual(self.ve(5950000, p="0.5"), "")
        self.assertEqual(self.ve(5950000, [{"columna": "p", "valor": "50"}]), "", "el porcentaje puede ir en el mismo cambio")

    def test_it_says_how_much_was_due(self):
        self.assertEqual(self.ve(4000000, p="50"), "El importe del comprobante no es el de esa cuota: tocaban 5.950.000, el 50 % de «Monto Bruto».")
        self.assertIn("tocaban 5.950.000", self.ve(11900000, p="50"), "el total del proyecto no es la cuota")
        self.assertIn("es el neto, sin el impuesto", self.ve(5000000, p="50"))

    def test_without_the_share_it_says_that_it_cannot_know(self):
        self.assertIn("«% Pactado» está vacío", self.ve(5950000))
        self.assertEqual(self.ve(11900000), "")
        self.assertIn("vacío", self.ve(5950000, [{"columna": "c", "valor": "5950000"}]), "lo que se escribe con el pago no lo demuestra")


class RutinasTests(ConSistema):
    def test_a_routine_can_read_it_but_not_launch_it(self):
        with mock.patch.object(monday, "empieza") as empieza, self.assertRaises(Fallo):
            monday.dice("diagnostico")
        empieza.assert_not_called()


if __name__ == "__main__":
    unittest.main()
