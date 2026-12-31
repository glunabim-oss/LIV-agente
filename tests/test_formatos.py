"""«Sigue este formato»: el archivo de la persona se guarda entero y los siguientes salen de el, no de una descripcion."""
import json
from unittest import mock

from nucleo import (agente, cartera, copia, edita, empresas, en_nube, encargos, formatos, herramientas, lugar, redacta, taller)
from nucleo.errores import Fallo
from tests import test_imagen_word, test_membrete

P = test_imagen_word.P
CABEZA = f'<w:hdr xmlns:w="{redacta.W}"><w:p><w:r><w:t>Estudio Ruiz</w:t></w:r></w:p></w:hdr>'


class Caso(test_membrete.Caso):
    def deja(self, nombre="Estado de pago Torre Norte_Rev02.docx", texto="# Estado de pago\n\nCliente: Acme, que paga a treinta días.\n\n| Partida | Monto |\n|---|---|\n| Proyecto | 100 |"):
        ruta = self.casa / nombre
        ruta.write_bytes(redacta.word(texto) if nombre.endswith(".docx") else redacta.excel("Partida | Monto\nProyecto | 100\nTotal | =SUMA(B2:B2)")[0])
        return str(ruta)

    def cae(self, codigo, fn, *a, **k):
        with self.assertRaises(Fallo) as c:
            fn(*a, **k)
        self.assertEqual(c.exception.code, codigo)
        return str(c.exception)


class SeguirTests(Caso):
    def test_the_next_one_is_made_on_the_same_file(self):
        original = self.deja()
        dicho = formatos.usa({"que": "guardar", "archivo": original, "formato": "Estado de pago", "empresa": "Acme", "notas": "No hablar de IVA"})
        self.assertIn("Guardado el formato «Estado de pago» (Acme)", dicho)
        with open(original, "wb") as f:
            f.write(b"")                                                     # ya no depende del que mando
        visto = []
        dicho = formatos.usa({"que": "nuevo", "formato": "estado de pago", "nombre": "EP 03 Nave"}, lambda r, q: visto.append(str(r)))
        ruta = self.casa / "LIV" / "EP 03 Nave.docx"
        self.assertEqual(visto, [str(ruta)])
        for trozo in (str(ruta), "No hablar de IVA", "Cambia TODOS", "Cliente: Acme", "Partida"):
            self.assertIn(trozo, dicho)
        # Lo que se le cambia va en ese mismo archivo, sin dejar una revision por el camino.
        hecho = edita.word(str(ruta), [{"que": "cambiar", "busca": "Cliente: Acme", "pon": "Cliente: Hidrotec"}, {"que": "celda", "tabla": 1, "fila": 2, "columna": 2, "pon": "250"}])
        self.assertIn(f"Hecho en {ruta} ", hecho)
        self.assertEqual([p.name for p in (self.casa / "LIV").iterdir()], ["EP 03 Nave.docx"])
        self.assertIn("Cliente: Acme", formatos.usa({"que": "ver", "formato": "Estado de pago"}), "el formato guardado no cambia")

    def test_an_excel_keeps_its_sums(self):
        formatos.guarda(self.deja("Cotizacion.xlsx"))
        dicho = formatos.nuevo("Cotizacion", nombre="C-01")
        self.assertIn("editar_excel", dicho)
        self.assertIn("250", edita.excel(str(self.casa / "LIV" / "C-01.xlsx"), [{"celda": "B2", "pon": "250"}]))
        self.cae("FORMATO_CONTENIDO", formatos.nuevo, "Cotizacion", contenido="Hola")

    def test_a_letter_keeps_its_page_and_its_header_even_from_another_section(self):
        cuerpo = P("Carta vieja con bastante texto para verse") + '<w:p><w:pPr><w:sectPr><w:headerReference w:type="default" r:id="rId1"/></w:sectPr></w:pPr></w:p>' + P("Fin de antes") \
            + test_imagen_word.SECCION.format("", "")
        doc = test_imagen_word.crudo(cuerpo, {"word/header1.xml": CABEZA}, [("header", "header1.xml")])
        ruta = self.casa / "Carta.docx"
        ruta.write_bytes(test_membrete.EnUnWordTests.con_tipo(doc))
        formatos.guarda(str(ruta))
        formatos.nuevo("carta", nombre="Carta nueva", contenido="Estimada Ana:\n\n- Uno\n\nSaludos")
        datos = self.word("Carta nueva.docx")
        self.sana(datos)
        s = self.lee(datos)
        self.assertNotIn("vieja", s)
        self.assertNotIn("Fin de antes", s)
        self.assertEqual((s.count("<w:sectPr"), s.count("headerReference")), (1, 1))
        self.assertLess(s.index("headerReference"), s.index("pgSz"))
        self.assertIn("Estimada Ana:", s)

    def test_over_one_that_is_not_kept(self):
        dicho = formatos.nuevo(archivo=self.deja(), nombre="Suelto")
        self.assertIn("sobre «Estado de pago Torre Norte_Rev02.docx»", dicho)
        self.assertEqual(formatos.vista(), [])
        self.assertIn(b"PK", self.word("Suelto.docx")[:4])

    def test_the_wrong_company_is_said(self):
        self.viste("Hidrotec", guia="Factura con IVA")
        empresas.asigna(self.torre, None, "Acme")
        formatos.guarda(self.deja(), "Estado de pago", "Hidrotec")
        dicho = formatos.nuevo("Estado de pago", proyecto="ID-014")
        self.assertIn("ese formato es de Hidrotec, y el proyecto es de Acme", dicho)
        self.assertIn("Factura con IVA", dicho)
        empresas.depende("Hidrotec", "Acme")
        self.assertNotIn("OJO", formatos.nuevo("Estado de pago", proyecto="ID-014"), "un formato de esa empresa vale")


class GuardarTests(Caso):
    def test_same_name_is_the_same_format_and_each_company_has_its_own(self):
        a = formatos.guarda(self.deja(), "Estado de pago", "Acme", "Sin IVA")
        self.assertTrue(formatos.guarda(self.deja(texto="Otro"), "estado de PAGO", "Acme")["ya"])
        formatos.guarda(self.deja(texto="De la otra"), "Estado de pago", "Hidrotec")
        self.assertEqual(len(formatos.vista()), 2)
        self.assertEqual(len(list(lugar.FORMATOS_HOJAS.iterdir())), 2, "del cambiado no queda el de antes")
        self.assertNotIn(a["id"], [f["id"] for f in formatos.vista()])
        self.assertEqual(formatos.halla("Estado de pago", "Acme")["notas"], "Sin IVA")
        self.cae("FORMATO_VARIOS", formatos.halla, "Estado de pago")
        self.assertIn("Otro", formatos.usa({"que": "ver", "formato": "estado de pago acme"}))

    def test_what_is_not_worth(self):
        (self.casa / "a.doc").write_bytes(b"x")
        (self.casa / "b.docx").write_bytes(b"x")
        (self.casa / "c.pdf").write_bytes(b"%PDF")
        for codigo, archivo in (("EDITA_VIEJO", "a.doc"), ("EDITA_ABRIR", "b.docx"), ("EDITA_TIPO", "c.pdf"), ("EDITA_NADA", "no.docx")):
            self.cae(codigo, formatos.guarda, str(self.casa / archivo))
        self.cae("FORMATO_ARCHIVO", formatos.guarda, "")
        self.cae("FORMATO_ARCHIVO", formatos.nuevo)
        self.cae("FORMATO_NADA", formatos.nuevo, "Cotización")
        self.cae("FORMATO_QUE", formatos.usa, {"que": "otra"})
        self.assertFalse(lugar.FORMATOS_HOJAS.exists())
        with mock.patch.object(formatos, "PESA", 10):
            self.cae("FORMATO_GRANDE", formatos.guarda, self.deja())

    def test_the_name_says_what_it_is(self):
        for archivo, dicho, sale in (("Estado_de_pago_Rev02.docx", "", "Estado de pago"), ("x.docx", "Formato de cotización", "cotización"), ("Acta.docx", "", "Acta")):
            self.assertEqual(formatos.guarda(self.deja(archivo), dicho)["nombre"], sale)

    def test_taking_it_away_and_strange_data(self):
        formatos.guarda(self.deja(), "Carta")
        formatos.usa({"que": "quitar", "formato": "carta"})
        self.assertEqual((formatos.vista(), list(lugar.FORMATOS_HOJAS.iterdir())), ([], []))
        for raro in ([], {"formatos": 3}, {"formatos": [3, {"id": "../x", "clase": ".docx", "nombre": "a"}, {"id": "f_0123456789ab", "clase": ".docx", "nombre": "sin archivo"}]}):
            lugar.FORMATOS.write_text(json.dumps(raro), encoding="utf-8")
            self.assertEqual((formatos.vista(), formatos.para_el_modelo()), ([], ""))

    def test_the_window_adds_opens_and_removes(self):
        with open(self.deja(), "rb") as f:
            datos = f.read()
        v = formatos.recibe(datos, "Cotización_Rev01.docx", empresas.una("Acme")["id"])["formatos"]
        self.assertEqual([(f["nombre"], f["es"]) for f in v], [("Cotización", "Word")])
        self.assertEqual(cartera.panel()["formatos"], v)
        with mock.patch("nucleo.pc._lanza") as lanza:
            formatos.desde_ventana({"abre": v[0]["id"]})
        self.assertTrue(lanza.call_args[0][0].endswith(v[0]["id"] + ".docx"))
        self.assertEqual(formatos.desde_ventana({"quita": v[0]["id"]}), {"formatos": []})
        self.cae("FORMATO_TIPO", formatos.recibe, b"x", "a.pdf", "")
        self.cae("EDITA_ABRIR", formatos.recibe, b"x", "a.docx", "")


class QuienTests(Caso):
    def test_she_knows_them_from_the_first_word_and_only_in_the_pc(self):
        formatos.guarda(self.deja(), "Estado de pago", "Acme", "Sin IVA")
        dice = agente.Agente(cliente=object(), diario=True).sistema
        self.assertIn("«Estado de pago» (Acme) [Sin IVA]", dice)
        self.assertNotIn("Estado de pago", agente.Agente(cliente=object()).sistema)
        self.assertNotIn("formato", en_nube.HERRAMIENTAS)
        self.assertNotIn("formato", encargos.PUEDE)
        self.assertNotIn("formato", en_nube.RUTAS)

    def test_the_tool_and_the_backup(self):
        h = next(h for h in herramientas.CATALOGO if h.nombre == "formato")
        self.assertEqual([h.recela({"que": q}) for q in ("guardar", "quitar", "nuevo", "ver")], [True, True, False, False])
        self.assertEqual(h.ve({"que": "guardar", "archivo": r"C:\a\Estado.docx"}), "guardar formato · Estado.docx")
        self.assertIn("FORMATOS", copia.ENTRAN)
        self.assertIn("FORMATOS_HOJAS", copia.CARPETAS)


class MandarTests(Caso):
    def test_a_document_left_in_the_chat_is_kept_and_its_place_said(self):
        self.addCleanup(taller.toma_archivos)
        n = taller.pon_archivo(b"PK", r"C:\fakepath\Estado de pago.docx")
        ruta = self.casa / "LIV" / "Recibidos" / "Estado de pago.docx"
        self.assertEqual(ruta.read_bytes(), b"PK")
        otro = taller.pon_archivo(b"PK", "Estado de pago.docx")
        taller.quita_archivo(otro)
        self.assertEqual([p.name for p in ruta.parent.iterdir()], ["Estado de pago.docx"], "el que se quita no deja rastro, y el otro sigue")
        van = taller.toma_archivos()
        self.assertEqual([f["n"] for f in van], [n])
        self.assertEqual(taller.con_archivos("Sigue este formato", van), f"Sigue este formato\n\n[Archivo que manda, ya en su PC: {ruta}]")
        self.assertEqual(taller.con_archivos("Hola", []), "Hola")
        for codigo, nombre in (("TALLER_ARCHIVO", "virus.exe"), ("TALLER_ARCHIVO", "sin tipo"), ("TALLER_ARCHIVO", "pagina.html")):
            self.cae(codigo, taller.pon_archivo, b"x", nombre)
        with mock.patch.object(lugar, "nube", return_value=True):
            self.cae("SOLO_EN_EL_PC", taller.pon_archivo, b"x", "a.docx")
