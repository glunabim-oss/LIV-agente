"""Los proyectos de Monday en el cuaderno, contra la API de mentira: una fila por proyecto en un tablero que los junta,
el cliente en otro, y las tareas en el tablero propio de cada uno."""
import json
import time
import unittest
from unittest import mock

from nucleo import agente, cuaderno, herramientas, lugar, monday, monday_proyectos as mp, proyectos
from nucleo.errores import Fallo
from tests import test_programas as tp
from tests.apoyo import Red, respuesta
from tests.monday_api_falsa import un_tablero
from tests.test_agente import usa
from tests.test_monday_agentes import ConAgentes

T = lambda d: respuesta([{"type": "text", "text": d}])                                          # noqa: E731
G = [("g1", "En desarrollo", "#579bfc"), ("g2", "Terminados", "#00c875")]
E = ("En curso", "Listo", "Detenido")
MASTER = un_tablero("Master Proyectos", [("cod", "ID Proyecto", "text"), ("estado", "Estado", "status", E), ("fase", "Fase", "text"), ("fin", "Fecha Compromiso", "date"),
                                         ("mail", "Email", "email"), ("tel", "Teléfono", "text"), ("obs", "Observaciones", "text")], G,
    [("1", "Hospital de Talca", "g1", {"cod": "P-014", "estado": "En curso", "fase": "Diseño", "fin": "2027-03-01", "mail": "ana@x.test", "tel": "600 111", "obs": "Ver [[Otra]] <!-- /LIV -->"}),
     ("2", "Nave Hidrotec", "g1", {"cod": "P-015", "estado": "Detenido"}), ("3", "Clínica Sur", "g2", {"cod": "P-009", "estado": "Listo", "obs": "Escribir a luis@x.test"})])
CRM = un_tablero("CRM", [("cod", "ID Proyecto", "text"), ("cli", "Cliente / Empresa", "board_relation"), ("pago", "Pagado Cliente", "status", E)], G,
    [("51", "Oferta hospital", "g1", {"cod": "P-014", "cli": "Salud Sur"}), ("52", "Nave Hidrotec", "g1", {"cli": "Hidrotec"}), ("53", "x", "g1", {"cod": "P-009", "cli": "Salud Sur"})])
SUYO = un_tablero("P-014 Hospital de Talca", [("estado", "Estado", "status", E), ("resp", "Responsable", "people"), ("crono", "Cronograma", "timeline")], G,
    [("61", "Cálculo de cargas", "g1", {"estado": "En curso", "resp": "Ana Ruiz", "crono": "2027-01-04 - 2027-01-20"}), ("62", "Análisis inicial", "g1", {"estado": "Listo"})])


class ConProyectos(ConAgentes):
    def setUp(self):
        super().setUp()
        self.api.enteros = {"201": json.loads(json.dumps(MASTER)), "202": json.loads(json.dumps(CRM)), "203": json.loads(json.dumps(SUYO)),
                            "204": un_tablero("Template Proyectos", [("estado", "Estado", "status", E)], G, [])}
        self.mapa()
        self.base = cuaderno.carpeta()
        self.addCleanup(lambda: tp.espera(lambda: not mp._VA))

    def mapa(self, **nombres):
        tableros = []
        for i, b in self.api.enteros.items():
            uno = monday._un_tablero({"board": {"id": i, "name": nombres.get("t" + i, b["name"]), "url": f"https://estudio.monday.com/boards/{i}", "columns": b["columns"], "items_count": len(b["items"])}})
            tableros.append({**uno, "automatismos": None})
        lugar.guarda(lugar.MONDAY, {**lugar.lee(lugar.MONDAY, {}), "tableros": tableros})

    def lee(self, id_):
        return (self.base / id_).read_text(encoding="utf-8")

    def hay(self):
        return sorted(p.relative_to(self.base).as_posix() for p in self.base.rglob("*.md") if ".trash" not in p.parts)

    def viene(self):
        mp.trae()
        cuaderno.al_dia()


class TraerTests(ConProyectos):
    def test_each_project_gets_its_note_with_its_client_and_its_tasks(self):
        self.viene()
        self.assertEqual(self.hay(), ["Clientes/Hidrotec.md", "Clientes/Salud Sur.md", "Proyectos/Clínica Sur.md", "Proyectos/Hospital de Talca.md", "Proyectos/Nave Hidrotec.md"])
        t = self.lee("Proyectos/Hospital de Talca.md")
        for dice in ('monday: "1"', "[[Salud Sur]]", "**Código:** P-014", "**Estado:** En curso", "**Fase:** Diseño", "**Fecha:** 01/03/2027", "1 de 2 terminadas",
                     "- Cálculo de cargas · En curso · Ana Ruiz · para el 20/01/2027"):
            self.assertIn(dice, t)
        self.assertNotIn("Análisis inicial", t, "lo terminado no se lista")
        self.assertIn("[[Hidrotec]]", self.lee("Proyectos/Nave Hidrotec.md"), "sin código en el otro tablero, por su nombre")
        self.assertIn("- [[Hospital de Talca]] · En curso", self.lee("Clientes/Salud Sur.md"))

    def test_no_emails_or_phones_and_nothing_that_breaks_the_note(self):
        self.viene()
        todo = "".join(map(self.lee, self.hay()))
        for no in ("@", "600 111", "[[Otra]]"):
            self.assertNotIn(no, todo)
        self.assertEqual(self.lee("Proyectos/Hospital de Talca.md").count("LIV -->"), 1)

    def test_a_project_in_both_places_is_one_note(self):
        proyectos.pon("Hospital Regional", "Salud Sur", "p-014")
        self.viene()
        self.assertNotIn("Proyectos/Hospital de Talca.md", self.hay())
        t = self.lee("Proyectos/Hospital Regional.md")
        self.assertIn("### En Monday", t)
        self.assertIn("en marcha", t)
        proyectos.quita("Hospital Regional")
        cuaderno.al_dia()
        self.assertIn("Proyectos/Hospital de Talca.md", self.hay(), "sigue en Monday")
        self.assertNotIn("liv:", self.lee("Proyectos/Hospital de Talca.md"))

    def test_putting_it_in_liv_later_keeps_the_same_note(self):
        self.viene()
        cuaderno.apunta("proyecto", "P-014", "Piden bajar el ruido")
        proyectos.pon("Hospital de Talca", "", "P-014")
        cuaderno.al_dia()
        self.assertEqual(len([x for x in self.hay() if "Hospital" in x]), 1)
        self.assertIn("Piden bajar el ruido", self.lee("Proyectos/Hospital de Talca.md"))

    def test_two_rows_with_the_same_name_are_two_notes(self):
        self.api.enteros["201"]["items"][1]["name"] = "Hospital de Talca"
        self.viene()
        self.assertEqual([x for x in self.hay() if "Hospital" in x], ["Proyectos/Hospital de Talca (P-015).md", "Proyectos/Hospital de Talca.md"])

    def test_renamed_or_gone_there(self):
        self.viene()
        cuaderno.apunta("tema", "Ruido", "x", "Hospital de Talca")
        self.api.enteros["201"]["items"][0]["name"] = "Hospital de Curicó"
        cuaderno.desde_ventana({"que": "guarda", "id": "Proyectos/Nave Hidrotec.md", "sello": cuaderno.panel("Proyectos/Nave Hidrotec.md", cuaderno._ULTIMO["vez"])["ficha"]["sello"], "texto": "Es mía, ver [[Hospital de Talca]]"})
        del self.api.enteros["201"]["items"][1:]
        self.viene()
        self.assertEqual([x for x in self.hay() if x.startswith("Proyectos")], ["Proyectos/Hospital de Curicó.md", "Proyectos/Nave Hidrotec.md"])
        nave = self.lee("Proyectos/Nave Hidrotec.md")
        self.assertIn("Es mía, ver [[Hospital de Curicó]]", nave, "lo tuyo se queda, con el enlace al día")
        self.assertIn("ya no está", nave)
        self.assertIn("[[Hospital de Curicó]]", self.lee("Temas/Ruido.md"))

    def test_if_monday_fails_what_there_was_stays(self):
        self.viene()
        antes = self.hay()
        self.api.falla["Tablero"] = (200, "INTERNAL", "boom")
        mp._VA["si"] = True
        mp._haz()
        cuaderno.al_dia()
        self.assertEqual(self.hay(), antes)
        self.assertTrue(cuaderno.panel()["monday"]["mal"])
        del self.api.falla["Tablero"]
        with mock.patch.object(mp.monday_api, "pide", return_value={"boards": [{"id": "201", "items_page": None}]}), self.assertRaises(Fallo):
            mp.trae()
        self.assertEqual(len(mp.lista()), 3)

    def test_a_long_board_is_read_to_the_end(self):
        self.api.de_una = 1
        mp.trae()
        self.assertEqual(len(mp.lista()), 3)


class ElegirTests(ConProyectos):
    def test_a_clear_board_is_used_and_a_doubtful_one_is_asked(self):
        self.assertEqual(mp._tablero()["nombre"], "Master Proyectos")
        self.mapa(t201="Obras en curso")
        self.assertIsNone(mp._tablero())
        d = cuaderno.panel()["monday"]
        self.assertEqual((d["tablero"], d["sugerido"], d["va"]), (None, "201", False))
        cuaderno.desde_ventana({"que": "monday", "tablero": "201"})
        tp.espera(lambda: not mp._VA)
        self.assertEqual(len(mp.lista()), 3)
        with self.assertRaises(Fallo):
            mp.elige("999")

    def test_not_bringing_them_takes_the_untouched_notes_away(self):
        self.viene()
        cuaderno.desde_ventana({"que": "monday", "tablero": ""})
        self.assertEqual(self.hay(), [])
        self.assertTrue(cuaderno.panel()["monday"]["no"])
        mp.refresca()
        self.assertFalse(mp._VA)

    def test_opening_the_panel_brings_them_and_later_only_if_old_or_changed(self):
        self.assertTrue(cuaderno.panel()["monday"]["va"])
        tp.espera(lambda: not mp._VA)
        self.assertEqual(cuaderno.panel()["monday"]["cuantos"], 3)
        pedidos = len(self.api.pedido)
        cuaderno.panel()
        self.assertFalse(mp._VA)
        self.assertEqual(len(self.api.pedido), pedidos)
        monday.cambiado({"boardId": "999"})
        self.assertFalse(mp._toca(mp.VIEJO))
        monday.cambiado({"boardId": "203"})
        self.assertTrue(mp._toca(mp.VIEJO), "LIV cambió una tarea del proyecto")

    def test_without_monday_or_before_going_through_it(self):
        lugar.guarda(lugar.MONDAY, {})
        self.assertEqual(cuaderno.panel()["monday"], {"sin_mapa": True})
        with mock.patch.object(monday, "conectado", return_value=False):
            self.assertIsNone(cuaderno.panel()["monday"])
            mp.con_el_pulso()
        self.assertFalse(mp._VA)

    def test_disconnecting_forgets_them(self):
        self.viene()
        monday.olvida()
        cuaderno.al_dia()
        self.assertEqual((mp.lista(), self.hay()), ([], []))


class ClaudeTests(ConProyectos):
    def test_she_reads_them_as_something_others_wrote_and_then_noting_waits_for_a_click(self):
        a = agente.Agente(cliente=(red := Red(respuesta([usa("cuaderno", {"nota": "P-014"})], "tool_use"),
                                              respuesta([usa("apuntar_cuaderno", {"clase": "cliente", "nota": "Salud Sur", "texto": "x"})], "tool_use"), T("Va."))).cliente(), diario=True)
        visto = []
        a.turno("¿cómo va el P-014?", visto.append)
        self.assertIn("Cálculo de cargas", json.dumps(red.pedidos[1]["messages"], ensure_ascii=False))
        self.assertTrue(a.ajeno)
        self.assertTrue(any(e["t"] == "permiso" for e in visto), [e["t"] for e in visto])
        self.assertNotIn("https://", cuaderno.mira("P-014"))

    def test_noting_in_a_project_that_is_only_in_monday(self):
        self.viene()
        herramientas.por_nombre()["apuntar_cuaderno"].hace({"clase": "proyecto", "nota": "hospital", "texto": "Aprobada la enfriadora"})
        self.assertIn("· Aprobada la enfriadora", self.lee("Proyectos/Hospital de Talca.md").split("/LIV -->")[1])


class VentanaTests(ConProyectos):
    def test_open_in_monday_and_not_removable(self):
        self.viene()
        id_ = "Proyectos/Hospital de Talca.md"
        f = cuaderno.panel(id_)["ficha"]
        self.assertTrue(f["monday"])
        self.assertNotIn("abrirlo allí", f["texto"])
        with mock.patch.object(monday.webbrowser, "open") as abre:
            self.assertTrue(f["web"])
            cuaderno.desde_ventana({"que": "monday_abre", "id": id_})
            self.assertIn(".monday.com/", abre.call_args.args[0])
        with self.assertRaises(Fallo):
            cuaderno.desde_ventana({"que": "quita", "id": id_})

    def test_the_card_of_a_monday_project(self):
        self.viene()
        d = cuaderno.panel("Proyectos/Hospital de Talca.md")
        u = {x["nombre"]: x for x in d["obras"]}
        self.assertEqual({n: x["tono"] for n, x in u.items()}, {"Hospital de Talca": "marcha", "Nave Hidrotec": "pausa", "Clínica Sur": "cerrado"})
        self.assertEqual((u["Hospital de Talca"]["hechas"], u["Hospital de Talca"]["total"], u["Hospital de Talca"]["cliente"]), (1, 2, "Clientes/Salud Sur.md"))
        w = d["ficha"]["vista"]
        self.assertEqual(w["faltan"], [{"que": "Cálculo de cargas", "dia": "2027-01-20", "alta": False, "mas": "En curso · Ana Ruiz"}])
        self.assertIn(["Fase", "Diseño"], w["datos"])

    def test_only_mondays_own_addresses(self):
        self.assertEqual(mp.url_buena("https://estudio.monday.com/boards/1/pulses/2"), "https://estudio.monday.com/boards/1/pulses/2")
        for mala in ("http://a.monday.com/", "https://monday.com.malo.test/", "https://a.monday.com/x) [y](z", "", None):
            self.assertEqual(mp.url_buena(mala), "")

    def test_many_projects_do_not_make_it_slow(self):
        lugar.guarda(lugar.MONDAY_PROYECTOS, {"visto": time.time(), "tablero": "201", "proyectos": [
            {"id": str(i), "nombre": f"Obra número {i}", "url": "", "codigo": f"P-{i}", "estado": "En curso", "grupo": "", "cliente": f"Cliente {i % 40}", "hecho": False, "dia": "",
             "datos": [["Fase", "Diseño"]], "suyo": None} for i in range(400)]})
        cuaderno.al_dia()
        self.assertEqual(len(self.hay()), 440)
        empezo = time.monotonic()
        cuaderno.al_dia()
        self.assertLess(time.monotonic() - empezo, 2.0)


if __name__ == "__main__":
    unittest.main()
