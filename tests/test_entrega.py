"""Archivar el informe en la carpeta de su proyecto: lo que se ensena es lo que se copia, y nunca se pisa nada."""
import shutil
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agente, edita, entrega, herramientas, hilo, informes, lugar, nube, permiso, proyectos, trabajos
from nucleo.errores import Fallo
from tests.apoyo import Red, respuesta
from tests.test_agente import usa
from tests.test_informes import PIDE, ConInforme

LISTO = {**PIDE, "texto": "## 1. Objeto\nComprobar el caudal de los salones."}


class ConObra(ConInforme):
    def setUp(self):
        super().setUp()
        self.casa = lugar.AGENTE.resolve()
        self.obra = self.casa / "OneDrive - Estudio" / "ID-014 Torre Norte"
        self.obra.mkdir(parents=True)
        proyectos.pon("Torre Norte", carpeta=str(self.obra))
        self.sitio = self.obra / "Entregables"

    def pide(self, **mas):
        return entrega.haz(self.chat, {"hace": "archiva", **mas})

    def plan(self, **mas):
        return self.pide(**mas)["plan"]

    def archiva(self, **mas):
        plan = self.plan(**mas)
        self.assertIn("sello", plan, plan.get("porque"))
        return self.pide(**{**mas, "proyecto": plan["proyecto"], "sello": plan["sello"]})

    def hay(self, sitio=None):
        return sorted(p.name for p in (sitio or self.sitio).iterdir())

    def falla(self, codigo, hace, *a, **k):
        with self.assertRaises(Fallo) as e:
            hace(*a, **k)
        self.assertEqual(e.exception.code, codigo)
        return str(e.exception)


class ArchivarTests(ConObra):
    def test_it_shows_first_and_copies_only_after_the_click(self):
        self.usa(**LISTO)
        plan = self.plan()
        self.assertEqual((plan["nombre"], plan["donde"], plan["rev"], plan["archivos"], plan["faltan"]),
                         ("Torre Norte", "ID-014 Torre Norte › Entregables", "R01", ["Informe de ventilación - R01.pdf", "Informe de ventilación - R01.docx"], 0))
        self.assertFalse(self.sitio.exists(), "mirar no crea nada")
        self.assertFalse((self.docs / "LIV").exists(), "ni el Word")
        v = self.pide(proyecto=plan["proyecto"], sello=plan["sello"])
        self.assertEqual((v["dice"], v["archivado"], v["rev"]), ("", {"rev": "R01", "nombre": "Torre Norte", "donde": "ID-014 Torre Norte › Entregables", "al_dia": True}, "R01"))
        self.assertEqual(self.hay(), ["Informe de ventilación - R01.docx", "Informe de ventilación - R01.pdf"])
        self.assertEqual((self.sitio / "Informe de ventilación - R01.docx").read_bytes(), self.word().read_bytes())
        self.assertTrue(self.word().exists(), "el de Documentos se queda")
        self.assertIn("Informe archivado: «Informe de ventilación», R01 (PDF y Word)", proyectos.ficha("Torre Norte"))
        self.assertIn("ya está archivado", self.plan()["porque"].lower())

    def test_an_archived_revision_is_closed_and_the_next_one_goes_beside_it(self):
        self.usa(**LISTO)
        self.archiva()
        antes = {p.name: p.read_bytes() for p in self.sitio.iterdir()}
        self.usa(que="cambia", cambios=[{"busca": "salones", "pon": "despachos"}])
        v = informes.vista(self.chat)
        self.assertEqual((v["archivado"]["al_dia"], v["rev"]), (False, "R02"))
        self.assertEqual(self.archiva()["archivado"]["rev"], "R02")
        self.assertEqual(len(self.hay()), 4)
        for nombre, datos in antes.items():
            self.assertEqual((self.sitio / nombre).read_bytes(), datos)

    def test_changing_the_word_after_archiving_asks_to_bring_it_and_then_goes_as_the_next(self):
        self.usa(**LISTO)
        self.archiva()
        self.corrige("salones", "despachos")
        self.assertFalse(informes.vista(self.chat)["archivado"]["al_dia"])
        self.assertIn("Traer mis cambios", self.plan()["porque"])
        self.falla("INFORME_ARCHIVADO", self.haz, "pdf")
        self.haz("trae")
        self.assertEqual(self.archiva()["archivado"]["rev"], "R02")
        self.assertIn("despachos", informes.vista(self.chat)["texto"])

    def test_what_the_person_wrote_in_word_before_archiving_goes_as_it_is(self):
        self.usa(**LISTO)
        self.haz("word")
        self.corrige("salones", "despachos")
        self.archiva()
        self.assertEqual((self.sitio / "Informe de ventilación - R01.docx").read_bytes(), self.word().read_bytes())
        self.assertTrue(informes.vista(self.chat)["archivado"]["al_dia"])

    def test_with_a_word_that_cannot_be_read_nothing_is_archived(self):
        self.usa(**LISTO)
        self.haz("word")
        with mock.patch.object(informes, "como_word", return_value="desconocido"):
            plan = self.plan()
            self.assertIn("No puedo leer el Word", plan["porque"])
            self.assertNotIn("sello", plan, "sin plan no hay boton de archivar")
            self.assertTrue(informes.vista(self.chat)["hay"], "el panel se sigue viendo")

    def test_a_number_already_taken_is_never_overwritten(self):
        self.sitio.mkdir()
        for nombre in ("Informe de ventilación - R01.pdf", "informe de ventilación - r03.DOCX", "Otro informe - R08.pdf", "Informe de ventilación - R01 firmado.pdf"):
            (self.sitio / nombre).write_bytes(b"de otro")
        self.usa(**LISTO)
        self.haz("pdf")
        self.assertEqual(self.archiva()["archivado"]["rev"], "R04")
        self.assertEqual((self.sitio / "Informe de ventilación - R01.pdf").read_bytes(), b"de otro")
        self.assertEqual(self.word().stem, "Informe de ventilación - R04", "el Word lleva dentro el mismo número")

    def test_losing_the_files_in_documents_does_not_archive_it_twice(self):
        for se_borra in ("pdf", "word"):
            with self.subTest(se_borra):
                self.usa(**{**LISTO, "titulo": "Informe " + se_borra})
                self.archiva()
                Path(informes._lee(self.chat)[se_borra]["ruta"]).unlink()
                self.assertIn("Ya está archivado", self.plan().get("porque", ""))

    def test_if_anything_changes_after_showing_it_nothing_is_copied(self):
        self.usa(**LISTO)
        self.haz("word")
        cambios = (lambda: self.corrige("Comprobar", "Mirar"),
                   lambda: (self.haz("trae"), self.usa(que="cambia", cambios=[{"busca": "Mirar", "pon": "Revisar"}])),
                   lambda: (self.sitio.mkdir(), (self.sitio / f"Informe de ventilación - {informes.vista(self.chat)['rev']}.pdf").write_bytes(b"x")))
        for cambia in cambios:
            plan = self.plan()
            cambia()
            self.falla("ENTREGA_CAMBIA", self.pide, proyecto=plan["proyecto"], sello=plan["sello"])
        self.assertEqual(len(self.hay()), 1)
        self.falla("ENTREGA_CAMBIA", self.pide, sello="otro")
        self.assertEqual(len(self.hay()), 1)

    def test_a_copy_that_fails_halfway_says_what_was_done_and_can_be_finished(self):
        self.usa(**LISTO)
        plan, de_verdad = self.plan(), edita._guarda

        def falla(destino, datos, encima):
            if destino.suffix == ".docx" and destino.parent == self.sitio:
                raise Fallo("No me deja escribir ahí.", "EDITA_ABIERTO", 409)
            return de_verdad(destino, datos, encima)
        with mock.patch.object(edita, "_guarda", side_effect=falla):
            dicho = self.falla("ARCHIVA_FALLO", self.pide, proyecto=plan["proyecto"], sello=plan["sello"])
        self.assertIn("He archivado Informe de ventilación - R01.pdf, pero no el resto", dicho)
        self.assertEqual(informes.vista(self.chat)["archivado"], {}, "no se da por hecho")
        self.assertEqual(self.archiva()["archivado"]["rev"], "R01")
        self.assertEqual(len(self.hay()), 2)

    def test_if_it_cannot_be_noted_in_the_project_it_says_so_but_it_is_archived(self):
        self.usa(**LISTO)
        with mock.patch.object(proyectos, "anota", side_effect=Fallo("no", "PROYECTO_NOTA", 500)):
            v = self.archiva()
        self.assertIn("no he podido apuntarlo en la bitácora", v["dice"])
        self.assertTrue(v["archivado"]["al_dia"])

    def test_only_the_pdf_if_wanted_and_the_word_later(self):
        self.usa(**LISTO)
        self.archiva(word=False)
        self.assertEqual(self.hay(), ["Informe de ventilación - R01.pdf"])
        self.assertIn("porque", self.plan(word=False))
        self.archiva()
        self.assertEqual(self.hay(), ["Informe de ventilación - R01.docx", "Informe de ventilación - R01.pdf"])

    def test_it_uses_the_folder_that_is_there_and_warns_of_what_is_missing(self):
        (self.obra / "04 ENTREGABLES").mkdir()
        self.usa(**PIDE)
        self.assertEqual((self.plan()["donde"], self.plan()["faltan"]), ("ID-014 Torre Norte › 04 ENTREGABLES", 2))
        self.archiva()
        self.assertEqual(len(self.hay(self.obra / "04 ENTREGABLES")), 2)
        self.assertIn("Con 2 por confirmar", proyectos.ficha("Torre Norte"))


class DeQueProyectoTests(ConObra):
    def test_the_folder_of_the_chat_goes_before_the_header(self):
        otra = self.casa / "OneDrive - Estudio" / "ID-021 Nave Hidrotec"
        otra.mkdir()
        proyectos.pon("Nave Hidrotec", carpeta=str(otra))
        self.usa(**LISTO)
        self.assertEqual(self.plan()["nombre"], "Torre Norte")
        self.chat = trabajos.nuevo("Otro informe", trabajos.carpeta_nueva("Nave Hidrotec"))["id"]
        self.usa(**LISTO)
        self.assertEqual(self.plan()["nombre"], "Nave Hidrotec")
        elegido = proyectos.uno("Torre Norte")["id"]
        self.assertEqual(self.archiva(proyecto=elegido)["archivado"]["nombre"], "Torre Norte")
        self.assertEqual(self.plan()["proyecto"], elegido, "se acuerda de donde se archivó")

    def test_without_project_or_folder_it_asks_and_offers_the_ones_that_have_one(self):
        proyectos.pon("Loteo Norte")
        self.usa(**{**LISTO, "proyecto": "Una obra que no está"})
        plan = self.plan()
        self.assertEqual((plan["proyecto"], [p["nombre"] for p in plan["proyectos"]]), (0, ["Torre Norte"]))
        self.assertNotIn("sello", plan)
        self.assertIn("no tiene carpeta", self.plan(proyecto=proyectos.uno("Loteo Norte")["id"])["porque"])
        for malo in ("Torre Norte", True, [1], {"id": 1}):
            self.falla("ENTREGA_PROYECTO", self.pide, proyecto=malo)
        self.assertIn("ya no está", self.plan(proyecto=999)["porque"])
        shutil.rmtree(self.obra)
        self.assertEqual(self.plan()["proyectos"], [])

    def test_a_chat_without_report_and_opening_the_folder(self):
        self.falla("INFORME_NADA", self.pide)
        self.usa(**LISTO)
        self.falla("ENTREGA_CARPETA", entrega.haz, self.chat, {"hace": "abre_archivado"})
        self.archiva()
        entrega.haz(self.chat, {"hace": "abre_archivado"})
        self.assertEqual(self.lanza.call_args[0][0], str(self.sitio))


class PorLivTests(ConObra):
    def test_it_waits_for_the_click_and_the_card_says_what_and_where(self):
        mano = herramientas.por_nombre()["informe"]
        self.assertFalse(mano.espera({"que": "escribe"}))
        self.assertTrue(mano.espera({"que": "archiva"}))
        self.falla("INFORME_SIN_CHAT", mano.propone, {"que": "archiva"})
        self.usa(**PIDE)
        with hilo.dentro(self.chat):
            propuesta = mano.propone({"que": "archiva"})
        self.assertFalse(self.sitio.exists())
        c = permiso.claro("informe", {"que": "archiva"}, propuesta)
        self.assertEqual((c["que"], c["si"]), ("Archivar el informe «Informe de ventilación» como R01 en «Torre Norte»", "Sí, archivar"))
        self.assertIn("Ocupación", c["ojo"][0])
        self.assertIn("Archivado el R01", mano.hace({"que": "archiva"}, propuesta))
        self.assertEqual(len(self.hay()), 2)

    def test_a_whole_turn_leaves_it_waiting(self):
        self.usa(**LISTO)
        red, eventos = Red(respuesta([usa("informe", {"que": "archiva"})], "tool_use"), respuesta([{"type": "text", "text": "Lo tienes para aprobar."}])), []
        with mock.patch.object(nube, "hay_clave", lambda *a: True), hilo.dentro(self.chat):
            agente.Agente(cliente=red.cliente(), chat=self.chat).turno("Archívalo en su proyecto", eventos.append)
        tarjeta = next(e for e in eventos if e.get("t") == "permiso")
        self.assertIn("Torre Norte", tarjeta["claro"]["que"])
        self.assertFalse(self.sitio.exists())


if __name__ == "__main__":
    unittest.main()
