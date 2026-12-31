"""El cuaderno: notas enlazadas en archivos de la persona. Lo suyo no se pisa nunca."""
import datetime as dt
import json
import os
import unittest
from unittest import mock

from nucleo import agente, contactos, cuaderno, escenas, herramientas, lugar, pc, proyectos, tareas
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.test_agente import usa

AHORA = dt.datetime(2026, 12, 27, 10, 0)
T = lambda d: respuesta([{"type": "text", "text": d}])                                          # noqa: E731


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.base = cuaderno.carpeta()

    def obra(self, nombre="Hospital de Talca", cliente="Salud Sur", **mas):
        proyectos.pon(nombre, cliente, **mas)
        cuaderno.al_dia()

    def ruta(self, id_):
        return self.base / id_

    def lee(self, id_):
        return self.ruta(id_).read_text(encoding="utf-8")

    def hay(self):
        return sorted(p.relative_to(self.base).as_posix() for p in self.base.rglob("*.md") if ".trash" not in p.parts)

    def falla(self, codigo, que, *a, **k):
        with self.assertRaises(Fallo) as mal:
            que(*a, **k)
        self.assertEqual(mal.exception.code, codigo)
        return str(mal.exception)


class NotasTests(Caso):
    def test_nothing_is_created_until_there_is_something_to_keep(self):
        cuaderno.al_dia()
        self.assertFalse(self.base.exists())
        self.assertIn("vacío", cuaderno.mira())

    def test_a_project_and_its_client_get_linked_notes(self):
        contactos.pon("Ana Ruiz", "ana@hidrotec.test", "Salud Sur", "+56 9 1234", "jefa de obra")
        self.obra(codigo="ID-7", entrega="2027-03-01")
        tareas.pon("Pedir la ficha", "2027-01-10", "Hospital de Talca", prioridad="alta")
        proyectos.anota("hospital", "Aprobado el cambio de enfriadora", AHORA)
        cuaderno.al_dia()
        self.assertEqual(self.hay(), ["Clientes/Salud Sur.md", "Proyectos/ID-7 HOSPITAL DE TALCA.md"])
        obra, cliente = self.lee("Proyectos/ID-7 HOSPITAL DE TALCA.md"), self.lee("Clientes/Salud Sur.md")
        for dice in ("[[Salud Sur]]", "ID-7", "01/03/2027", "Pedir la ficha · para el 10/01/2027 · prioridad alta",
                     "27/12/2026 · Aprobado el cambio de enfriadora"):
            self.assertIn(dice, obra)
        self.assertIn("- [[ID-7 HOSPITAL DE TALCA]] · en marcha", cliente)
        self.assertIn("Ana Ruiz, jefa de obra", cliente)
        self.assertNotIn("ana@", obra + cliente, "los correos no salen de los contactos")
        self.assertNotIn("1234", obra + cliente)

    def test_what_the_person_writes_survives_letter_by_letter(self):
        self.obra()
        ruta = self.ruta("Proyectos/Hospital de Talca.md")
        suyo = "\r\n## Mis ideas\r\n\r\n* Ojo con el   ruido\r\n<b>x</b>\r\n"
        crudo = ruta.read_bytes().decode().replace("\n", "\r\n").replace("tipo: proyecto", "tags: [obra]\r\ntipo: proyecto") + suyo
        ruta.write_bytes(crudo.encode())
        proyectos.cambia("hospital", estado="pausa")
        cuaderno.al_dia()
        queda = ruta.read_bytes().decode()
        self.assertTrue(queda.endswith(suyo))
        self.assertIn("tags: [obra]\r\n", queda)
        self.assertIn("en pausa", queda)
        self.assertNotIn("\n", queda.replace("\r\n", ""), "mezcló los saltos de línea")

    def test_with_nothing_new_nothing_is_written(self):
        self.obra()
        cuaderno.apunta("equipo", "Daikin FXFQ50", "Por ruido", "hospital")
        with mock.patch.object(cuaderno, "_escribe") as escribe:
            cuaderno.al_dia()
            cuaderno.panel()
        escribe.assert_not_called()

    def test_renaming_a_project_moves_its_note_and_fixes_the_links(self):
        self.obra()
        cuaderno.apunta("equipo", "Daikin FXFQ50", "Por ruido", "hospital")
        ruta = self.ruta("Temas/Ideas.md")
        ruta.parent.mkdir()
        ruta.write_text("Ver [[Hospital de Talca#Pendiente|la obra]] y [[Hospital de Talca]]", encoding="utf-8")
        proyectos.cambia("hospital", nombre="Hospital Regional")
        cuaderno.al_dia()
        self.assertIn("Proyectos/Hospital Regional.md", self.hay())
        self.assertNotIn("Proyectos/Hospital de Talca.md", self.hay())
        self.assertEqual(self.lee("Temas/Ideas.md"), "Ver [[Hospital Regional#Pendiente|la obra]] y [[Hospital Regional]]")
        self.assertIn("[[Hospital Regional]]", self.lee("Equipos/Daikin FXFQ50.md"))

    def test_a_note_the_person_renamed_keeps_its_name(self):
        self.obra()
        os.rename(self.ruta("Proyectos/Hospital de Talca.md"), self.ruta("Proyectos/Talca.md"))
        proyectos.cambia("hospital", estado="pausa")
        cuaderno.al_dia()
        self.assertEqual(self.hay(), ["Clientes/Salud Sur.md", "Proyectos/Talca.md"])
        self.assertIn("[[Talca]]", self.lee("Clientes/Salud Sur.md"))

    def test_a_project_named_like_its_client_does_not_share_its_note(self):
        self.obra("Hidrotec", "Hidrotec")
        self.assertEqual(self.hay(), ["Clientes/Hidrotec (cliente).md", "Proyectos/Hidrotec.md"])
        self.assertIn("[[Hidrotec (cliente)]]", self.lee("Proyectos/Hidrotec.md"))

    def test_names_that_windows_or_a_link_cannot_have(self):
        self.obra('Planta 2: "A/B" [nueva] #3', "CON")
        self.assertEqual(self.hay(), ["Clientes/Nota CON.md", "Proyectos/Planta 2 A B nueva 3.md"])

    def test_deleted_from_liv_an_untouched_note_goes_to_the_bin_and_one_with_your_words_stays(self):
        self.obra()
        self.obra("Nave Hidrotec", "Hidrotec")
        ruta = self.ruta("Proyectos/Nave Hidrotec.md")
        ruta.write_text(ruta.read_text(encoding="utf-8") + "\nLa bomba vibra.\n", encoding="utf-8")
        proyectos.quita("hospital")
        proyectos.quita("nave")
        cuaderno.al_dia()
        self.assertEqual(self.hay(), ["Proyectos/Nave Hidrotec.md"])
        self.assertIn("ya no está en LIV", self.lee("Proyectos/Nave Hidrotec.md"))
        self.assertIn("La bomba vibra.", self.lee("Proyectos/Nave Hidrotec.md"))
        self.assertTrue((self.base / ".trash/Hospital de Talca.md").is_file(), "se puede recuperar")

    def test_another_pc_sharing_the_folder_reads_the_notes_and_never_rewrites_them(self):
        self.obra()
        cuaderno.apunta("cliente", "Salud Sur", "Quiere PDF")
        antes = {i: self.lee(i) for i in self.hay()}
        # El otro PC: la misma carpeta, sus propios proyectos (y uno que se llama igual).
        lugar.guarda(lugar.PROYECTOS, {})
        lugar.ajusta(cuaderno_pc="otro")
        self.obra("Hospital de Talca", "Salud Sur", codigo="OTRO")
        self.obra("Torre Norte", "Salud Sur")
        self.assertEqual({i: self.lee(i) for i in antes}, antes)
        self.assertEqual(self.hay(), sorted([*antes, "Proyectos/Torre Norte.md"]))
        self.assertIn("Quiere PDF", cuaderno.mira("Salud Sur"))

    def test_a_note_that_cannot_be_read_or_written_does_not_stop_the_rest(self):
        self.obra()
        self.ruta("Temas").mkdir()
        self.ruta("Temas/rota.md").write_bytes(b"\xff\xfe\x00mal")
        de_verdad = cuaderno._escribe

        def falla(ruta, texto):
            if ruta.name == "Hospital de Talca.md":
                raise PermissionError("abierto en otro programa")
            de_verdad(ruta, texto)
        with mock.patch.object(cuaderno, "_escribe", falla):
            self.obra("Torre Norte", "Salud Sur")
            proyectos.cambia("hospital", estado="pausa")
            self.assertEqual(cuaderno.panel()["mal"], ["Hospital de Talca"])
        self.assertIn("Torre Norte", self.lee("Clientes/Salud Sur.md"))
        self.assertEqual(cuaderno.panel()["mal"], [], "a la siguiente se pone al día")
        self.assertIn("en pausa", self.lee("Proyectos/Hospital de Talca.md"))

    def test_text_cannot_close_the_part_liv_writes(self):
        self.obra(nota="fin <!-- /LIV --> [[Otra")
        proyectos.anota("hospital", "x <!-- LIV: y -->", AHORA)
        cuaderno.al_dia()
        cuaderno.al_dia()
        self.assertEqual(self.lee("Proyectos/Hospital de Talca.md").count("LIV -->"), 1)

    def test_folders_that_lead_elsewhere_are_not_followed(self):
        self.obra()
        fuera = lugar.AGENTE / "fuera"
        fuera.mkdir()
        (fuera / "secreta.md").write_text("clave", encoding="utf-8")
        try:
            os.symlink(fuera, self.base / "Temas", target_is_directory=True)
        except OSError:
            self.skipTest("este Windows no deja crear enlaces")
        self.assertNotIn("secreta", cuaderno.mira())


class ApuntarTests(Caso):
    def test_an_equipment_note_is_made_linked_and_shows_in_the_project(self):
        self.obra()
        self.assertIn("equipo", cuaderno.apunta("equipo", "Daikin FXFQ50", "Elegida por ruido", "hospital", ahora=AHORA))
        self.assertIn("- 27/12/2026 · [[Hospital de Talca]] · Elegida por ruido", self.lee("Equipos/Daikin FXFQ50.md"))
        self.assertIn("- [[Daikin FXFQ50]]", self.lee("Proyectos/Hospital de Talca.md"))
        ficha = herramientas.por_nombre()["proyectos"].hace({"proyecto": "hospital"})
        self.assertIn("Elegida por ruido", ficha, "la ficha trae lo que se sabe de sus equipos")

    def test_the_client_is_found_however_it_is_said_and_never_twice(self):
        self.obra()
        cuaderno.apunta("cliente", "salud sur", "Quiere los informes en PDF")
        self.assertIn("ya estaba", cuaderno.apunta("cliente", "Salud Sur", "quiere los informes en pdf"))
        self.assertEqual(self.lee("Clientes/Salud Sur.md").count("PDF"), 1)
        self.assertEqual(len(self.hay()), 2)

    def test_what_is_noted_goes_under_its_heading_even_with_more_below(self):
        self.obra()
        ruta = self.ruta("Clientes/Salud Sur.md")
        ruta.write_text(ruta.read_text(encoding="utf-8") + "\n## Lo mío\n\nTexto\n", encoding="utf-8")
        cuaderno.apunta("cliente", "Salud Sur", "Uno")
        cuaderno.apunta("cliente", "Salud Sur", "Dos")
        t = self.lee("Clientes/Salud Sur.md")
        self.assertLess(t.index("· Uno"), t.index("· Dos"))
        self.assertLess(t.index("· Dos"), t.index("## Lo mío"))
        self.assertTrue(t.endswith("## Lo mío\n\nTexto\n"))

    def test_a_note_can_be_corrected_or_taken_out_by_its_words(self):
        self.obra()
        for t in ("Paga a 30 días", "Paga por transferencia"):
            cuaderno.apunta("cliente", "Salud Sur", t)
        self.falla("CUADERNO_RENGLON", cuaderno.apunta, "cliente", "Salud Sur", "x", en_lugar_de="paga")
        self.falla("CUADERNO_RENGLON", cuaderno.apunta, "cliente", "Salud Sur", "x", en_lugar_de="Hospital de Talca")   # eso es de LIV
        cuaderno.apunta("cliente", "Salud Sur", "Paga a 60 días", en_lugar_de="30 dias")
        self.assertIn("transferencia", cuaderno.apunta("cliente", "Salud Sur", en_lugar_de="transferencia"))
        t = self.lee("Clientes/Salud Sur.md")
        self.assertIn("60 días", t)
        self.assertNotIn("30 días", t)
        self.assertNotIn("transferencia", t)

    def test_a_projects_own_things_go_to_its_log(self):
        self.falla("CUADERNO_NADA", cuaderno.apunta, "proyecto", "Hospital", "x")
        self.obra()
        cuaderno.apunta("proyecto", "hospital", "Aprobado el cambio")
        self.assertEqual(proyectos.uno("hospital")["bitacora"][0]["texto"], "Aprobado el cambio")
        self.assertEqual(self.lee("Proyectos/Hospital de Talca.md").count("Aprobado"), 1)
        self.falla("CUADERNO_CLASE", cuaderno.apunta, "otra", "Hospital", "x")
        self.falla("CUADERNO_TEXTO", cuaderno.apunta, "cliente", "Hidrotec", "  ")

    def test_after_reading_something_from_others_noting_waits_for_a_click(self):
        self.assertTrue(herramientas.por_nombre()["apuntar_cuaderno"].recela({}))


class LeerTests(Caso):
    def test_the_index_a_note_and_a_search(self):
        self.obra()
        cuaderno.apunta("equipo", "Daikin FXFQ50", "Elegida por nivel sonoro", "hospital")
        self.assertIn("Equipos (1): Daikin FXFQ50.", cuaderno.mira())
        nota = cuaderno.mira("daikin")
        self.assertNotIn("tipo:", nota)
        self.assertIn("La nombran: Hospital de Talca.", nota)
        self.assertIn("nivel sonoro", cuaderno.mira(buscar="nivel SONORO"))
        self.assertIn("no sale", cuaderno.mira(buscar="calderas"))
        self.falla("CUADERNO_NADA", cuaderno.mira, "Torre")
        self.obra("Hospital de Curicó", "Salud Sur")
        self.assertIn("Hospital de Curicó", self.falla("CUADERNO_VARIAS", cuaderno.mira, "hospital"))

    def test_she_is_told_once_which_notes_a_message_names(self):
        self.obra()
        a = agente.Agente(cliente=(red := Red(T("Sí."), T("Sí."))).cliente(), diario=True)
        a.turno("¿cómo va el Hospital de Talca con Salud Sur?", lambda e: None)
        a.turno("¿y el Hospital de Talca, cuándo?", lambda e: None)
        primero, segundo = (json.dumps(p["messages"][-1], ensure_ascii=False) for p in red.pedidos)
        self.assertIn("«Hospital de Talca» (proyecto)", primero)
        self.assertNotIn("(cliente)", primero, "de ese cliente aún no hay nada apuntado")
        self.assertNotIn("En el cuaderno hay", segundo)
        self.assertIn("apuntar_cuaderno", red.pedidos[0]["system"] if isinstance(red.pedidos[0]["system"], str) else json.dumps(red.pedidos[0]["system"]))

    def test_an_errand_cannot_touch_it(self):
        from nucleo import encargos
        self.assertFalse({"cuaderno", "apuntar_cuaderno"} & set(encargos.PUEDE))

    def test_noting_while_working_does_not_change_the_panel(self):
        self.obra()
        visto = []
        a = agente.Agente(cliente=Red(respuesta([usa("apuntar_cuaderno", {"clase": "cliente", "nota": "Salud Sur", "texto": "Quiere PDF"})], "tool_use"),
                                      T("Apuntado.")).cliente(), diario=True)
        a.turno("a Salud Sur le gustan los PDF", visto.append)
        paso = next(e for e in visto if e["t"] == "accion" and "cuaderno" in e["ve"])
        self.assertTrue(paso["ok"])
        self.assertNotIn("tema", paso)


class VentanaTests(Caso):
    def test_the_panel_has_the_notes_the_map_and_the_chosen_one(self):
        self.obra()
        cuaderno.apunta("equipo", "Daikin FXFQ50", "Por ruido", "hospital")
        d = escenas.datos({"cual": "cuaderno", "n": "Proyectos/Hospital de Talca.md", "visto": cuaderno._ULTIMO["vez"]})
        self.assertEqual({n["nombre"] for n in d["notas"]}, {"Hospital de Talca", "Salud Sur", "Daikin FXFQ50"})
        u, = d["obras"]
        self.assertEqual((u["nombre"], u["cliente"], u["con"], u["tono"], u["estado"]), ("Hospital de Talca", "Clientes/Salud Sur.md", ["Equipos/Daikin FXFQ50.md"], "marcha", "en marcha"))
        f = d["ficha"]
        self.assertEqual((f["nombre"], f["clase"], f["proyecto"]), ("Hospital de Talca", "proyecto", 1))
        self.assertEqual(f["vista"]["con"], [{"id": "Equipos/Daikin FXFQ50.md", "porque": "Por ruido"}])
        self.assertEqual(f["salen"]["salud sur"], "Clientes/Salud Sur.md")
        self.assertNotIn("tipo:", f["texto"])
        json.dumps(d)

    def test_a_projects_card_says_how_it_goes(self):
        contactos.pon("Ana Ruiz", "ana@x.test", "Salud Sur", "+56 9", "jefa de obra")
        self.obra(entrega="2027-03-01", codigo="ID-7", gente=["Ana Ruiz"])
        for t, d in (("Vieja", "2020-01-01"), ("Hecha", None), ("Sin fecha", None)):
            tareas.pon(t, d, "Hospital de Talca")
        tareas.cambia(busca="hecha", hecha=True)
        proyectos.anota("hospital", "Aprobado", AHORA)
        d = cuaderno.panel("Proyectos/ID-7 HOSPITAL DE TALCA.md")
        u, w = d["obras"][0], d["ficha"]["vista"]
        self.assertEqual((u["hechas"], u["total"], u["tarde"], u["dia"]), (1, 3, 1, "2027-03-01"))
        self.assertEqual([t["que"] for t in w["faltan"]], ["Vieja", "Sin fecha"])
        self.assertEqual(w["pasado"], [{"dia": "2026-12-27", "texto": "Aprobado", "junta": False}])
        self.assertEqual((w["codigo"], w["gente"]), ("ID-7", [{"nombre": "Ana Ruiz", "es": "jefa de obra"}]))
        self.assertNotIn("ana@", json.dumps(d))
        proyectos.cambia("hospital", estado="cerrado")
        self.assertEqual((cuaderno.panel()["obras"][0]["tono"], cuaderno.panel()["obras"][0]["tarde"]), ("cerrado", 0))

    def test_a_clients_card_has_its_projects_and_what_is_known(self):
        self.obra()
        self.obra("Torre Norte", "Salud Sur")
        cuaderno.apunta("cliente", "Salud Sur", "Quiere PDF", ahora=AHORA)
        ruta = self.ruta("Clientes/Salud Sur.md")
        ruta.write_text(ruta.read_text(encoding="utf-8") + "\n## Lo mío\n\nPagan tarde.\n", encoding="utf-8")
        w = cuaderno.panel("Clientes/Salud Sur.md", cuaderno._ULTIMO["vez"])["ficha"]["vista"]
        self.assertEqual(len(w["obras"]), 2)
        self.assertEqual(w["apuntes"], [{"dia": "2026-12-27", "texto": "Quiere PDF"}])
        self.assertEqual(w["resto"], "## Lo mío\n\nPagan tarde.")

    def test_your_part_is_edited_and_livs_stays(self):
        self.obra()
        id_ = "Proyectos/Hospital de Talca.md"
        f = cuaderno.panel(id_)["ficha"]
        d = cuaderno.desde_ventana({"que": "guarda", "id": id_, "sello": f["sello"], "texto": "## Apuntes\n\nMirar el ruido <!-- /LIV -->"})
        self.assertEqual(d["ficha"]["libre"].rstrip(), "## Apuntes\n\nMirar el ruido")
        self.assertIn("[[Salud Sur]]", self.lee(id_))
        proyectos.cambia("hospital", estado="pausa")       # LIV rehace su parte mientras la persona escribe
        d = cuaderno.desde_ventana({"que": "guarda", "id": id_, "sello": d["ficha"]["sello"], "texto": "## Apuntes\n\nMirar el ruido"})
        self.assertIn("en pausa", self.lee(id_))
        self.falla("CUADERNO_CAMBIO", cuaderno.desde_ventana, {"que": "guarda", "id": id_, "sello": f["sello"], "texto": "otra"})
        self.assertIn("Mirar el ruido", self.lee(id_))

    def test_noting_from_the_window(self):
        self.obra()
        d = cuaderno.desde_ventana({"que": "apunta", "clase": "tema", "nombre": "Ruido en pabellones", "texto": "Máximo 35 dBA", "proyecto": "Hospital de Talca"})
        self.assertEqual(d["ficha"]["id"], "Temas/Ruido en pabellones.md")
        d = cuaderno.desde_ventana({"que": "apunta", "id": "Proyectos/Hospital de Talca.md", "texto": "Visita hecha"})
        self.assertIn("Visita hecha", d["ficha"]["texto"])
        self.assertEqual(proyectos.uno("hospital")["bitacora"][0]["texto"], "Visita hecha", "lo de un proyecto va a su bitácora")

    def test_a_note_is_taken_out_to_the_bin_but_not_a_live_projects(self):
        self.obra()
        cuaderno.apunta("tema", "Error", "x")
        d = cuaderno.desde_ventana({"que": "quita", "id": "Temas/Error.md"})
        self.assertIsNone(d["ficha"])
        self.assertTrue((self.base / ".trash/Error.md").is_file())
        self.falla("CUADERNO_SUYA", cuaderno.desde_ventana, {"que": "quita", "id": "Proyectos/Hospital de Talca.md"})

    def test_only_notes_of_the_notebook_can_be_named(self):
        self.obra()
        (lugar.AGENTE / "ajena.md").write_text("x", encoding="utf-8")
        for id_ in ("../ajena.md", str(lugar.AGENTE / "ajena.md"), "", None, "Proyectos/../../ajena.md"):
            for que in ("abre", "quita", "guarda"):
                self.falla("CUADERNO_NADA", cuaderno.desde_ventana, {"que": que, "id": id_, "texto": "x"})
        with mock.patch.object(pc, "_lanza") as lanza:
            cuaderno.desde_ventana({"que": "abre", "id": "Proyectos/Hospital de Talca.md"})
            cuaderno.desde_ventana({"que": "carpeta"})
        self.assertEqual([c.args[0] for c in lanza.call_args_list], [str(self.ruta("Proyectos/Hospital de Talca.md")), str(self.base)])

    def test_show_takes_the_window_to_a_note(self):
        self.obra()
        self.assertIn("Hospital de Talca", herramientas.por_nombre()["mostrar"].hace({"panel": "cuaderno", "cual": "hospital"}))
        self.assertEqual(cuaderno.panel(None, "0")["ficha"]["nombre"], "Hospital de Talca")

    def test_the_pulse_only_works_when_something_changed(self):
        self.obra()
        with mock.patch.object(cuaderno, "_calla") as trabaja:
            cuaderno.si_cambia()
            trabaja.assert_not_called()
            proyectos.cambia("hospital", estado="pausa")
            cuaderno.si_cambia()
            cuaderno.si_cambia()
        self.assertEqual(trabaja.call_count, 1)


if __name__ == "__main__":
    unittest.main()
