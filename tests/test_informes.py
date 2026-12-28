"""El informe de un chat: un borrador que no se inventa lo que falta, no pierde lo que se corrige en Word y no pisa nada."""
import io
import json
import re
import shutil
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import agente, archivos, edita, herramientas, hilo, informes, lugar, nube, pc, redacta, servidor, taller, trabajos, word_a_texto
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.test_agente import usa
from tests.test_servidor import Falsos

TEXTO = """## 1. Objeto
Comprobar el **caudal** de los salones.

| Salón | Ocupación |
| --- | --- |
| 1 | [[Ocupación]] |

1. Primero.
2. Segundo.

- Un punto
   - y otro dentro

## 2. Conclusiones
Con [[Ocupación]] basta el **[[Modelo del ventilador]]**."""
PIDE = {"que": "escribe", "titulo": "Informe de ventilación", "resumen": "Revisión de los salones.", "proyecto": "Torre Norte", "texto": TEXTO}


class ConInforme(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.docs = lugar.AGENTE / "Documents"
        self.docs.mkdir()
        for donde, que, valor in ((archivos, "casa", lambda: lugar.AGENTE.resolve()), (pc, "carpeta", lambda _q: self.docs), (informes, "_SUELTOS", []), (archivos, "VETADO", set())):
            parche = mock.patch.object(donde, que, valor)
            parche.start()
            self.addCleanup(parche.stop)
        parche = mock.patch.object(pc, "_lanza")
        self.lanza = parche.start()
        self.addCleanup(parche.stop)
        parche = mock.patch.object(edita, "_a_pdf", side_effect=self.pdf)
        parche.start()
        self.addCleanup(parche.stop)
        self.chat = trabajos.nuevo("Redacta un informe de ventilación")["id"]

    def pdf(self, real, carpeta):
        sale = carpeta / "revision.pdf"
        sale.write_bytes(b"%PDF " + real.read_bytes()[-40:])
        return sale

    def usa(self, **args):
        with hilo.dentro(self.chat):
            return informes.usa(args)

    def haz(self, que, **mas):
        return informes.haz(self.chat, {"hace": que, **mas})

    def word(self):
        return Path(informes._lee(self.chat)["word"]["ruta"])

    def corrige(self, viejo, nuevo):
        """La persona cambia algo en Word y lo guarda."""
        ruta, saco = self.word(), io.BytesIO()
        with zipfile.ZipFile(ruta) as de, zipfile.ZipFile(saco, "w") as a:
            for n in de.namelist():
                dato = de.read(n)
                if n == "word/document.xml":
                    assert viejo.encode() in dato
                    dato = dato.replace(viejo.encode(), nuevo.encode())
                a.writestr(n, dato)
        ruta.write_bytes(saco.getvalue())


class BorradorTests(ConInforme):
    def test_what_is_missing_comes_from_the_text_itself(self):
        dicho = self.usa(**PIDE)
        self.assertIn("Por confirmar: Ocupación; Modelo del ventilador.", dicho)
        self.assertIn("no has leído ningún archivo", dicho)
        v = informes.vista(self.chat)
        self.assertEqual((v["hay"], v["titulo"], v["proyecto"], v["rev"], v["pendientes"], v["deshacer"]),
                         (True, "Informe de ventilación", "Torre Norte", "R01", ["Ocupación", "Modelo del ventilador"], False))

    def test_a_datum_is_filled_in_everywhere_without_claude(self):
        self.usa(**PIDE)
        v = self.haz("confirma", marca="Ocupación", valor=" 40 | 45 [[x]] personas ")
        self.assertEqual(v["pendientes"], ["Modelo del ventilador"])
        self.assertIn("| 1 | 40 \\| 45 [x] personas |", v["texto"], "dentro de una tabla, sin partir la celda")
        self.assertIn("Con 40 | 45 [x] personas basta", v["texto"])
        for marca, valor, codigo in (("Ocupación", "3", "INFORME_CONFIRMADO"), ("Modelo del ventilador", "  ", "INFORME_SIN_DATO")):
            with self.assertRaises(Fallo) as e:
                self.haz("confirma", marca=marca, valor=valor)
            self.assertEqual(e.exception.code, codigo)
        self.assertIn("«Ocupación» = «40 | 45 [x] personas»", informes.nota(self.chat), "LIV se entera")
        self.usa(que="lee")
        self.assertNotIn("40", informes.nota(self.chat))

    def test_changes_go_all_or_none_and_can_be_undone(self):
        self.usa(**PIDE)
        for cambios in ([{"busca": "Primero.", "pon": "Uno."}, {"busca": "no está", "pon": ""}], [{"busca": "[[Ocupación]]", "pon": "x"}], [], None, ["x"]):
            with self.assertRaises(Fallo):
                self.usa(que="cambia", cambios=cambios)
        self.assertIn("Primero.", informes.vista(self.chat)["texto"])
        self.usa(que="cambia", cambios=[{"busca": "Primero.", "pon": "Uno."}], titulo="Otro título")
        self.assertEqual((informes.vista(self.chat)["titulo"], "Uno." in informes.vista(self.chat)["texto"]), ("Otro título", True))
        v = self.haz("deshaz")
        self.assertEqual((v["titulo"], "Primero." in v["texto"], v["deshacer"]), ("Informe de ventilación", True, False))
        with self.assertRaises(Fallo):
            self.haz("deshaz")

    def test_what_the_window_or_word_could_not_show_is_cleaned(self):
        self.usa(**{**PIDE, "texto": "# Informe de ventilación\n\nUn *dato* y ![foto](c:/x.png)\n\n---\n```\n2 * 3\n```\n[[a|b # c]] y [[ ]]"})
        self.assertEqual(informes.vista(self.chat)["texto"], "Un dato y\n[[Imagen: foto]]\n\n2 * 3\n[[a b c]] y")

    def test_the_sources_are_the_files_read_in_that_chat(self):
        dato = self.docs / "Cuadro.txt"
        dato.write_text("caudales", encoding="utf-8")
        otro = trabajos.nuevo("otra cosa")["id"]
        lee = herramientas.por_nombre()["leer_archivo"].hace
        for chat in (self.chat, self.chat, otro):
            with hilo.dentro(chat):
                lee({"ruta": str(dato)})
        self.assertFalse(informes.vista(otro)["hay"], "leer no es tener un informe")
        self.assertIn("Antecedentes leídos en este chat: Cuadro.txt.", self.usa(**PIDE))
        v = informes.vista(self.chat)
        self.assertEqual(v["antecedentes"], [{"n": 0, "nombre": "Cuadro.txt"}])
        self.assertNotIn(str(self.docs), json.dumps(v), "la ruta no sale a la ventana")
        self.haz("abre", n=0)
        self.lanza.assert_called_once()
        dato.unlink()
        for n in (0, 7, -1, True, "0", None):
            with self.assertRaises(Fallo) as e:
                self.haz("abre", n=n)
            self.assertEqual(e.exception.status, 404)

    def test_a_damaged_draft_is_not_overwritten(self):
        self.usa(**PIDE)
        hoja = lugar.INFORMES / f"{self.chat}.json"
        hoja.write_text("{roto", encoding="utf-8")
        self.assertIn("dañado", informes.vista(self.chat)["mal"])
        with self.assertRaises(Fallo):
            self.usa(**PIDE)
        self.assertEqual(hoja.read_text(encoding="utf-8"), "{roto")

    def test_the_project_is_the_one_of_its_folder(self):
        with mock.patch.object(trabajos, "_todo", return_value={"carpetas": [{"id": "c", "nombre": "Nave Hidrotec", "proyecto": 3}], "chats": [{"id": self.chat, "carpeta": "c"}]}):
            self.usa(**{k: v for k, v in PIDE.items() if k != "proyecto"})
        self.assertEqual(informes.vista(self.chat)["proyecto"], "Nave Hidrotec")


class WordTests(ConInforme):
    def test_the_word_reads_back_as_the_same_draft(self):
        self.usa(**PIDE)
        self.haz("word")
        hay = word_a_texto.lee(self.word())
        llano = lambda t: re.sub(r"\n+", "\n", t)        # noqa: E731
        self.assertEqual((hay["titulo"], hay["resumen"], hay["fuera"]), ("Informe de ventilación", "Revisión de los salones.", []))
        self.assertEqual(llano(informes.EN_WORD.sub(r"[[\1]]", hay["texto"])), llano(TEXTO))
        with zipfile.ZipFile(self.word()) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("word/media/logo.png", z.namelist())
            self.assertIn("Torre Norte / R01 / Borrador", z.read("word/header1.xml").decode())
            self.assertEqual(z.read("word/document.xml").decode().count("<w:highlight "), 3)

    def test_the_same_version_is_the_same_file_and_a_new_one_never_steps_on_it(self):
        self.usa(**PIDE)
        self.haz("word")
        uno = self.word()
        self.haz("word")
        self.assertEqual((self.word(), len(list(uno.parent.glob("*.docx")))), (uno, 1))
        self.haz("confirma", marca="Ocupación", valor="40")
        self.assertEqual(informes.vista(self.chat)["rev"], "R02")
        self.haz("word")
        self.assertEqual(sorted(r.name for r in uno.parent.glob("*.docx")), ["Informe de ventilación - R01.docx", "Informe de ventilación - R02.docx"])

    def test_a_word_that_cannot_be_read_is_not_the_same_word(self):
        """Lo que encontro la segunda auditoria: no poder leerlo se tomaba por «igual que lo deje»."""
        self.usa(**PIDE)
        self.haz("word")
        self.corrige("Primero.", "Corregido a mano.")
        lee, word = Path.read_bytes, self.word()

        def cogido(ruta):
            if ruta == word:
                raise PermissionError(13, "lo tiene otro programa")
            return lee(ruta)
        with mock.patch.object(Path, "read_bytes", cogido):
            v = informes.vista(self.chat)
            self.assertEqual((v["word"]["como"], v["pdf"]), ("desconocido", ""))
            for intenta in (lambda: self.usa(que="cambia", cambios=[{"busca": "Segundo.", "pon": "2"}]), lambda: self.haz("confirma", marca="Ocupación", valor="40"),
                            lambda: self.haz("trae"), lambda: self.haz("pdf", aunque=True), lambda: self.usa(que="pdf", aunque_falten=True), lambda: self.haz("logo", pon=False)):
                with self.assertRaises(Fallo) as mal:
                    intenta()
                self.assertEqual(mal.exception.code, "INFORME_WORD_NO_SE")
            self.assertIn("no puedo leer su Word", self.usa(que="lee"))
            self.haz("word")                      # abrirlo si: no depende de lo que lleve dentro
        self.assertEqual(informes.vista(self.chat)["word"]["como"], "tuyo", "y lo suyo sigue ahi")

    def test_what_the_person_corrects_in_word_is_never_lost(self):
        self.usa(**PIDE)
        self.haz("word")
        self.corrige("Primero.", "Corregido a mano.")
        self.assertEqual(informes.vista(self.chat)["word"], {"como": "tuyo", "al_dia": True})
        for intenta in (lambda: self.usa(que="cambia", cambios=[{"busca": "Segundo.", "pon": "2"}]), lambda: self.usa(**PIDE),
                        lambda: self.haz("confirma", marca="Ocupación", valor="40"), lambda: self.haz("deshaz"), lambda: self.haz("logo", pon=False)):
            with self.assertRaises(Fallo) as e:
                intenta()
            self.assertIn(e.exception.code, ("INFORME_WORD_SUYO", "INFORME_WORD_TUYO"))
        self.assertIn("trae_word", self.usa(que="lee"))
        v = self.haz("trae")
        self.assertIn("1. Corregido a mano.", v["texto"])
        self.assertEqual((v["word"], v["rev"], v["pendientes"]), ({"como": "igual", "al_dia": True}, "R01", ["Ocupación", "Modelo del ventilador"]), "y sigue siendo ese Word")
        with self.assertRaises(Fallo):
            self.haz("trae")

    def test_a_drawing_that_does_not_fit_is_not_dropped_in_silence(self):
        self.usa(**PIDE)
        self.haz("word")
        self.corrige("Primero.</w:t></w:r>", "Primero.</w:t></w:r><w:r><w:drawing/></w:r>")
        self.assertIn("hay dibujos o imágenes enlazadas que el borrador no puede llevar", self.haz("trae")["dice"])

    def test_the_pdf_warns_of_what_is_missing_and_comes_from_the_corrected_word(self):
        self.usa(**PIDE)
        v = self.haz("pdf")
        self.assertEqual((v["faltan"], v["pdf"], list(self.docs.rglob("*.pdf"))), (["Ocupación", "Modelo del ventilador"], "", []))
        with self.assertRaises(Fallo) as e:
            self.usa(que="pdf")
        self.assertEqual(e.exception.code, "INFORME_FALTAN")
        self.haz("word")
        for falta, dato in (("Ocupación", "40"), ("Modelo del ventilador", "CVB-9")):
            self.corrige(f"[Por confirmar: {falta}]", dato)
        v = self.haz("pdf")
        self.assertEqual((v.get("faltan"), v["pdf"]), (None, "Informe de ventilación - R01.pdf"), "ya lo ha puesto en Word")
        self.assertIn("El PDF está en", v["dice"])
        self.assertEqual(len(list(self.docs.rglob("*.docx"))), 1, "del Word que hay, sin hacer otro")

    def test_a_word_that_is_gone_is_made_again_with_another_number(self):
        self.usa(**PIDE)
        self.haz("word")
        self.word().unlink()
        self.assertEqual(informes.vista(self.chat)["word"]["como"], "falta")
        self.haz("word")
        self.assertTrue(self.word().name.endswith("R02.docx"))

    def test_without_the_logo_there_is_no_picture(self):
        with zipfile.ZipFile(io.BytesIO(redacta.informe("Hola", "T", logo=False))) as z:
            self.assertFalse([n for n in z.namelist() if "media" in n or "header1.xml.rels" in n])
            self.assertNotIn("png", z.read("[Content_Types].xml").decode())

    @unittest.skipUnless(shutil.which("soffice"), "sin LibreOffice")
    def test_another_program_opens_it(self):
        ruta = self.docs / "i.docx"
        ruta.write_bytes(redacta.informe(TEXTO, "Título & más", "Resumen", "Torre / R01"))
        mock.patch.stopall()
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            self.assertTrue(edita._a_pdf(ruta, Path(t)).read_bytes().startswith(b"%PDF"))


class TurnoTests(ConInforme):
    def agente(self, *respuestas, **mas):
        self.red = Red(*respuestas)
        return agente.Agente(cliente=self.red.cliente(), **mas)

    def test_a_report_asked_to_liv_gets_its_own_chat_before_it_is_written(self):
        fin = respuesta([{"type": "text", "text": "Hecho."}])
        dato = self.docs / "Cuadro.txt"
        dato.write_text("caudales", encoding="utf-8")
        with mock.patch.object(nube, "hay_clave", lambda *a: True):
            liv = servidor.Liv(agente=self.agente(respuesta([usa("leer_archivo", {"ruta": str(dato)})], "tool_use"), respuesta([usa("informe", PIDE)], "tool_use"), fin, diario=True), sentidos=Falsos())
            s = servidor.Servidor(liv)
            self.addCleanup(s.server_close)
            import threading
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.shutdown)
            import urllib.request
            base, llave = s.enlace.split("#")[0].rstrip("/"), s.enlace.split("#")[-1].split("=")[-1]
            pide = urllib.request.Request(base + "/api/turno", data=json.dumps({"texto": "prepara un informe de ventilación"}).encode(),
                                          headers={"X-Liv": llave, "Origin": base, "Content-Type": "application/json"})
            lineas = [json.loads(x) for x in urllib.request.urlopen(pide, timeout=20).read().decode().splitlines() if x.strip().startswith("{")]
        nace = next(x for x in lineas if x["t"] == "trabajo")["trabajo"]["id"]
        v = informes.vista(nace)
        self.assertEqual((v["hay"], v["titulo"], [a["nombre"] for a in v["antecedentes"]]), (True, "Informe de ventilación", ["Cuadro.txt"]), "con lo que leyó antes de tener chat")

    def test_writing_a_report_uses_the_capable_model_only_in_auto(self):
        for elegido, sale in ((nube.AUTO, nube.CAPAZ), (nube.RAPIDO, nube.RAPIDO)):
            a = self.agente(respuesta([{"type": "text", "text": "Vale."}]), modelo=elegido, chat=self.chat, diario=True)
            a.turno("Redacta un informe de ventilación con estos planos", lambda e: None)
            self.assertEqual(self.red.pedidos[0]["model"] if hasattr(self.red, "pedidos") else a.modelo, sale)
        for dicho, es in (("prepárame la memoria de cálculo", True), ("haz un informe de la caldera", True), ("hazme un reporte de avance", True),
                          ("¿qué dice el informe del otro día?", False), ("limpia el plano", False), ("¿cuánta memoria tiene el PC?", False)):
            self.assertEqual(informes.pide(dicho), es, dicho)

    def test_claude_is_told_there_is_a_draft_once_and_when_the_person_touches_it(self):
        self.usa(**PIDE)
        fin = lambda: respuesta([{"type": "text", "text": "Vale."}])        # noqa: E731
        a = self.agente(fin(), fin(), fin(), chat=self.chat, diario=True)
        dichos = []
        for paso in ("hola", "sigue", "y ahora"):
            if paso == "y ahora":
                self.haz("confirma", marca="Ocupación", valor="40")
            a.turno(paso, lambda e: None)
            dichos.append(json.dumps([m for m in a.mensajes if m["role"] == "user"][-1]["content"], ensure_ascii=False))
        self.assertEqual(["lleva un informe" in d for d in dichos], [True, False, True])
        self.assertIn("«Ocupación» = «40»", dichos[2])

    def test_the_panel_carries_it_and_deleting_the_chat_deletes_the_draft_not_the_files(self):
        self.usa(**PIDE)
        self.haz("word")
        ruta = self.word()
        with hilo.dentro(self.chat):
            self.assertTrue(taller.panel()["informe"]["hay"])
        self.assertFalse(taller.panel()["informe"]["hay"])
        informes.borra(self.chat)
        self.assertEqual((informes.vista(self.chat), ruta.is_file()), ({"hay": False}, True))


if __name__ == "__main__":
    unittest.main()
