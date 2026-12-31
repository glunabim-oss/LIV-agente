"""El membrete de cada empresa: el suyo y nunca el de otra, y solo en los documentos que son de ella."""
import io
import json
import re
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import (agente, archivos, cartera, copia, edita, empresas, en_nube, encargos, figuras, gemela, herramientas, hilo, informes, lugar, membrete, mezcla,
                    obra_chats, proyectos, redacta, trabajos)
from nucleo.errores import Fallo
from tests import test_imagen_word
from tests.apoyo import casa_de_prueba, png

AZUL, ROJO = png(600, 200), png(300, 300)


class Caso(test_imagen_word.Caso):
    def setUp(self):
        self.casa = casa_de_prueba(self).resolve()
        for p in (mock.patch.object(archivos, "casa", return_value=self.casa), mock.patch("nucleo.pc.carpeta", return_value=self.casa)):
            p.start()
            self.addCleanup(p.stop)
        empresas.pon(["Acme", "Hidrotec", "GELA"])
        proyectos.pon("Torre Norte", "", "ID-014")
        self.torre = proyectos._todo()["proyectos"][0]

    def viste(self, cual="Acme", datos=AZUL, **textos):
        membrete.pon_logo(cual, datos)
        return membrete.pon(cual, {"cabecera": f"{cual} SpA\nRUT 1-9", "pie": f"Calle de {cual} 5", **textos})

    def word(self, nombre):
        return (self.casa / "LIV" / nombre).read_bytes()

    def margenes(self, datos):
        """(lo escrito, las imagenes) arriba y abajo."""
        z = zipfile.ZipFile(io.BytesIO(datos))
        sale = []
        for clase in ("header", "footer"):
            partes = [n for n in z.namelist() if re.fullmatch(rf"word/{clase}[^/]*\.xml", n)]
            crudo = " ".join(z.read(n).decode() for n in partes)
            fotos = [z.read("word/" + re.search(rf'Id="{i}"[^>]*Target="([^"]+)"|Target="([^"]+)"[^>]*Id="{i}"', z.read(f"word/_rels/{n[5:]}.rels").decode()).group(1))
                     for n in partes for i in re.findall(r'r:embed="([^"]+)"', z.read(n).decode())]
            sale.append((" ".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", crudo)), fotos))
        return sale


class CualTests(Caso):
    def test_a_document_wears_what_its_project_says(self):
        self.viste()
        self.viste("Hidrotec", ROJO)
        empresas.asigna(self.torre, None, "Hidrotec")
        dicho = archivos.escribir("a.docx", "Hola", proyecto="ID-014")
        self.assertIn("membrete de Hidrotec", dicho)
        datos = self.word("a.docx")
        self.sana(datos)
        (arriba, fotos), (abajo, _) = self.margenes(datos)
        self.assertEqual((arriba, fotos, abajo), ("Hidrotec SpA RUT 1-9", [ROJO], "Calle de Hidrotec 5"))

    def test_what_is_not_known_goes_without_and_is_said(self):
        self.viste()
        for args, dice in (({"proyecto": "Torre Norte"}, "no se sabe de qué empresa"), ({}, "no se sabe de qué proyecto"), ({"proyecto": "Otro"}, "no se sabe de qué proyecto"),
                           ({"empresa": "Otra"}, "No hay ninguna empresa")):
            dicho = archivos.escribir("b.docx", "Hola", **args)
            self.assertIn("sin membrete", dicho)
            self.assertIn(dice, dicho)
        self.assertFalse([n for n in zipfile.ZipFile(io.BytesIO(self.word("b.docx"))).namelist() if "header" in n or "media" in n])

    def test_without_companies_nothing_changes_and_nothing_is_said(self):
        lugar.guarda(lugar.EMPRESAS, {})
        self.assertNotIn("membrete", archivos.escribir("c.docx", "Hola", proyecto="Torre Norte"))
        self.assertNotIn("membrete", archivos.escribir("c.txt", "Hola"))
        self.assertEqual(membrete.para_el_modelo(), "")

    def test_a_format_wears_its_own_logo_and_never_its_principal_one(self):
        self.viste(guia="Factura con IVA")
        empresas.depende("Hidrotec", "Acme")
        self.assertIn("no tiene puesto ni logo ni textos", archivos.escribir("d.docx", "Hola", empresa="Hidrotec"))
        self.assertNotIn("word/media/liv1.png", zipfile.ZipFile(io.BytesIO(self.word("d.docx"))).namelist())
        self.viste("Hidrotec", ROJO, guia="Con su orden de compra")
        self.assertIn("Factura con IVA. Con su orden de compra.", archivos.escribir("e.docx", "Hola", empresa="Hidrotec"))      # lo fijo de la principal vale para el
        self.assertEqual(self.margenes(self.word("e.docx"))[0][1], [ROJO])

    def test_the_chat_says_the_project_when_nobody_does(self):
        self.viste()
        empresas.asigna(self.torre, None, "Acme")
        with hilo.dentro(trabajos.nuevo("Memoria")["id"]):
            obra_chats.usa({"proyecto": "ID-014"})
            self.assertIn("membrete de Acme", archivos.escribir("f.docx", "Hola"))

    def test_a_logo_said_aside_and_none_at_all(self):
        self.viste()
        otro = self.casa / "otro.png"
        otro.write_bytes(ROJO)
        archivos.escribir("g.docx", "Hola", logo=str(otro), empresa="Acme")
        (arriba, fotos), _ = self.margenes(self.word("g.docx"))
        self.assertEqual((fotos, "Acme SpA" in arriba), ([ROJO], True))
        self.assertNotIn("membrete", archivos.escribir("h.docx", "Hola", logo="ninguno", empresa="Acme"))
        self.assertFalse([n for n in zipfile.ZipFile(io.BytesIO(self.word("h.docx"))).namelist() if "media" in n])

    def test_gela_brings_its_own_and_can_change_it(self):
        self.assertEqual(membrete.de("GELA")["logo"]["huella"], figuras.logo_de_casa()["huella"])
        self.assertIsNone(membrete.de("Acme")["logo"])
        membrete.pon_logo("GELA", ROJO)
        self.assertEqual(figuras.para_word("", "logo de GELA")["datos"], ROJO)
        membrete.quita_logo("GELA")
        self.assertEqual(figuras.para_word("", "logo GELA")["huella"], figuras.logo_de_casa()["huella"])


class EnUnWordTests(Caso):
    def test_changing_company_leaves_nothing_of_the_other(self):
        self.viste()
        self.viste("Hidrotec", ROJO)
        archivos.escribir("a.docx", "Hola", empresa="Acme")
        dicho = edita.word(str(self.casa / "LIV" / "a.docx"), [{"que": "membrete", "empresa": "Hidrotec"}])
        self.assertNotIn("ya llevaba algo escrito", dicho)
        datos = self.word("a_Rev01.docx")
        self.sana(datos)
        (arriba, fotos), (abajo, _) = self.margenes(datos)
        self.assertEqual((arriba, fotos, abajo), ("Hidrotec SpA RUT 1-9", [ROJO], "Calle de Hidrotec 5"))
        self.assertNotIn("Acme", self.lee(self.word("a.docx")))
        self.assertIn("Acme SpA", self.margenes(self.word("a.docx"))[0][0], "el original no se toca")

    def test_the_text_someone_wrote_up_there_stays_and_it_is_said(self):
        self.viste()
        cabeza = f'<w:hdr xmlns:w="{redacta.W}"><w:p><w:r><w:t>Obra vieja</w:t></w:r></w:p></w:hdr>'
        doc = test_imagen_word.crudo(test_imagen_word.P("Uno") + test_imagen_word.SECCION.format('<w:headerReference w:type="default" r:id="rId1"/>', ""),
                                     {"word/header1.xml": cabeza}, [("header", "header1.xml")])
        doc = self.con_tipo(doc)
        sale = self.hace(doc, {"que": "membrete", "membrete": membrete.de("Acme")})
        self.assertEqual(self.margenes(sale)[0][0], "Acme SpA RUT 1-9 Obra vieja")
        self.assertIn("ya llevaba algo escrito", " ".join(self.notas))
        otra = self.hace(sale, {"que": "membrete", "membrete": membrete.de("Acme")})
        self.assertEqual(self.margenes(otra)[0][0].count("Acme SpA"), 1, "dos veces no se junta")

    @staticmethod
    def con_tipo(datos):
        z = zipfile.ZipFile(io.BytesIO(datos))
        con = {n: z.read(n) for n in z.namelist()}
        con["[Content_Types].xml"] = con["[Content_Types].xml"].replace(
            b"</Types>", b'<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/></Types>')
        return redacta._zip(con)

    def test_the_model_only_says_whose(self):
        """Si trae el membrete puesto en el cambio, no vale: sale siempre de lo que guardo la persona."""
        self.viste()
        van = edita._con_membrete([{"que": "membrete", "empresa": "Acme", "membrete": {"cabecera": "Falso"}}])
        self.assertEqual(van[0]["membrete"]["cabecera"], "Acme SpA\nRUT 1-9")
        for args, codigo in (({}, "MEMBRETE_CUAL"), ({"empresa": "Hidrotec"}, "MEMBRETE_VACIO"), ({"empresa": "Nadie"}, "EMPRESA_NADA")):
            with self.assertRaises(Fallo) as c:
                edita._con_membrete([{"que": "membrete", **args}])
            self.assertEqual(c.exception.code, codigo)
        self.assertIn("poner el membrete de Acme", edita.detalle({"archivo": "x", "cambios": [{"que": "membrete", "empresa": "Acme"}]}))

    def test_texts_alone_and_symbols(self):
        membrete.pon("Acme", {"cabecera": "Uno & <Dos>"})
        sale = self.hace(redacta.word("Hola"), {"que": "membrete", "membrete": membrete.de("Acme")})
        self.assertEqual(self.margenes(sale)[0], ("Uno &amp; &lt;Dos&gt;", []))
        self.assertIn("sin logo", self.hechos[0])


class InformeTests(Caso):
    def informe(self, **mas):
        self.chat = trabajos.nuevo("Informe")["id"]
        with hilo.dentro(self.chat):
            informes.usa({"que": "escribe", "titulo": "Memoria", "texto": "Hola", **mas})
        return self.chat

    def sale(self):
        with mock.patch("nucleo.pc._lanza"):
            v = informes.haz(self.chat, {"hace": "word"})
        return self.margenes(Path(informes._lee(self.chat)["word"]["ruta"]).read_bytes()), v

    def test_a_report_wears_its_company_and_an_unknown_one_none(self):
        self.viste()
        chat = self.informe(proyecto="Torre Norte")
        self.assertTrue(informes.vista(chat)["membrete"]["falta"])
        ((arriba, fotos), _), _ = self.sale()
        self.assertEqual((arriba.strip(), fotos), ("Torre Norte / R01", []))
        empresas.asigna(self.torre, None, "Acme")
        self.assertEqual(informes.vista(chat)["membrete"]["nombre"], "Acme")
        ((arriba, fotos), (abajo, _)), _ = self.sale()
        self.assertEqual((arriba, fotos), ("Acme SpA RUT 1-9 Torre Norte / R02", [AZUL]))
        self.assertIn("Calle de Acme 5", abajo)
        self.assertEqual(self.sale()[0][0][0], "Acme SpA RUT 1-9 Torre Norte / R02", "sin cambios, el mismo")

    def test_a_new_logo_makes_another_word_but_not_over_what_she_changed(self):
        self.viste()
        empresas.asigna(self.torre, None, "Acme")
        self.informe(proyecto="Torre Norte")
        self.sale()
        membrete.pon_logo("Acme", ROJO)
        self.assertEqual(self.sale()[0][0], ("Acme SpA RUT 1-9 Torre Norte / R02", [ROJO]))
        ruta = informes._lee(self.chat)["word"]["ruta"]
        with open(ruta, "ab") as f:
            f.write(b" ")
        membrete.pon_logo("Acme", AZUL)
        (cabeza, _), v = self.sale()
        self.assertEqual(cabeza[1], [ROJO])
        self.assertIn("lo dejo como lo tienes", v["dice"])

    def test_without_companies_or_without_a_project_it_is_gela_as_always(self):
        chat = self.informe()
        self.assertEqual((informes.vista(chat)["membrete"]["casa"], informes.vista(chat)["membrete"]["id"]), (True, ""))
        ((_, fotos), _), _ = self.sale()
        self.assertEqual(fotos, [redacta.LOGO.read_bytes()])


class PonerTests(Caso):
    def test_what_is_put_and_what_is_not(self):
        for codigo, haz in (("MEMBRETE_TIPO", lambda: membrete.pon_logo("Acme", b"hola")), ("EMPRESA_NADA", lambda: membrete.pon_logo("Nadie", AZUL)),
                            ("MEMBRETE_LARGO", lambda: membrete.pon("Acme", {"pie": "a" * 301})), ("MEMBRETE_LARGO", lambda: membrete.pon("Acme", {"pie": "a\n" * 6})),
                            ("MEMBRETE_SIN_LOGO", lambda: membrete.imagen("Acme")), ("MEMBRETE_SIN_LOGO", lambda: figuras.para_word("", "logo de Acme"))):
            with self.assertRaises(Fallo) as c:
                haz()
            self.assertEqual(c.exception.code, codigo)
        membrete.pon("Acme", {"cabecera": "Uno", "guia": "Dos"})
        self.assertEqual({k: membrete.pon("Acme", {"cabecera": ""})[k] for k in membrete.TEXTOS}, {"cabecera": "", "pie": "", "guia": "Dos"})

    def test_strange_data_breaks_nothing(self):
        cual = empresas.una("Acme")["id"]
        for raro in ([], {"membretes": 3}, {"membretes": {cual: 3}}, {"membretes": {cual: {"imagen": "%%", "pie": 4}}}, {"membretes": {cual: {"imagen": "aG9sYQ=="}}}):
            lugar.MEMBRETES.write_text(json.dumps(raro), encoding="utf-8")
            self.assertIsNone(membrete.de("Acme")["logo"])
            membrete.vistas()
            membrete.para_el_modelo()

    def test_taking_the_company_away_takes_its_things(self):
        self.viste()
        cartera.desde_ventana({"empresas": {"quita": empresas.una("Acme")["id"]}})
        self.assertEqual(lugar.lee(lugar.MEMBRETES, {})["membretes"], {})

    def test_the_window_sees_them(self):
        self.viste(guia="Sin IVA")
        e = {e["nombre"]: e["membrete"] for e in cartera.panel()["empresas"]}
        self.assertEqual((bool(e["Acme"]["logo"]), e["Acme"]["propio"], e["Acme"]["guia"]), (True, True, "Sin IVA"))
        self.assertEqual((bool(e["GELA"]["logo"]), e["GELA"]["propio"], e["Hidrotec"]["logo"]), (True, False, ""))
        self.assertNotIn("imagen", json.dumps(e))

    def test_both_sides_share_them_without_mixing(self):
        self.viste()
        aqui = lugar.lee(lugar.MEMBRETES, {})
        lugar.MEMBRETES.unlink()
        self.viste("Hidrotec", ROJO)
        lugar.guarda(lugar.MEMBRETES, mezcla.junta({}, aqui, lugar.lee(lugar.MEMBRETES, {})))
        self.assertEqual((membrete.de("Acme")["logo"]["datos"], membrete.de("Hidrotec")["logo"]["datos"]), (AZUL, ROJO))
        self.assertIn("MEMBRETES", gemela.COMPARTE)
        self.assertNotIn("MEMBRETES", gemela.JUNTOS, "un servidor de antes no lo conoce, y no puede frenar a los demás")
        self.assertIn("MEMBRETES", copia.ENTRAN)


class HerramientaTests(Caso):
    def setUp(self):
        super().setUp()
        self.h = next(h for h in herramientas.CATALOGO if h.nombre == "membrete")

    def test_saying_it_is_enough_and_after_reading_others_it_asks(self):
        (self.casa / "l.png").write_bytes(AZUL)
        dicho = self.h.hace({"empresa": "acme", "logo": str(self.casa / "l.png"), "guia": "Boleta de honorarios, sin IVA"})
        self.assertTrue(dicho.startswith("Guardado."))
        self.assertEqual(membrete.de("Acme")["logo"]["datos"], AZUL)
        self.assertEqual((self.h.recela({"empresa": "Acme", "guia": "x"}), self.h.recela({"empresa": "Acme"}), self.h.recela({})), (True, False, False))
        self.assertIn("Lo que LIV tendrá en cuenta", self.h.detalle({"empresa": "Acme", "guia": "x"}))
        self.assertNotIn("Guardado", self.h.hace({}))
        self.h.hace({"empresa": "Acme", "logo": "ninguno"})
        self.assertIsNone(membrete.de("Acme")["logo"])

    def test_who_can_and_where(self):
        self.assertNotIn("membrete", encargos.PUEDE)
        self.assertIn("membrete", en_nube.HERRAMIENTAS)
        self.assertLessEqual({"membrete", "membrete_ve"}, en_nube.RUTAS)

    def test_she_knows_it_from_the_first_word(self):
        self.viste(guia="Boleta de honorarios, sin IVA")
        self.assertIn("- Acme: Boleta de honorarios, sin IVA.", membrete.para_el_modelo())
        self.assertIn("Boleta de honorarios", agente.Agente(cliente=object(), diario=True).sistema)
        self.assertNotIn("Boleta de honorarios", agente.Agente(cliente=object()).sistema, "un encargo aparte no sabe de sus empresas")
