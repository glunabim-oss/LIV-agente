"""Las imagenes de un informe: una copia derecha y sin lo que esconde una foto, con su pie, que va a Word y vuelve."""
import base64
import io
import json
import re
import unittest
import zipfile
from unittest import mock

from nucleo import documentos, figuras, hilo, informes, lugar, miniatura, pc, trabajos, word_a_texto
from nucleo.errores import Fallo
from tests.test_estante import PNG, pdf
from tests.test_informes import ConInforme, TurnoTests as _Turno
from tests.apoyo import respuesta

# Un JPEG de 48 x 32 hecho con el telefono girado (EXIF 6), con el nombre del aparato dentro.
TUMBADA = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/4QA+RXhpZgAATU0AKgAAAAgAAgEPAAIAAAAQAAAAJgESAAMAAAABAAYAAAAAAABUZWxlZm9ub1NlY3JldG8A/9sAQwANCQoLCggNCwoLDg4NDxMgFRMSEhMnHB"
    "4XIC4pMTAuKS0sMzpKPjM2RjcsLUBXQUZMTlJTUjI+WmFaUGBKUVJP/9sAQwEODg4TERMmFRUmTzUtNU9PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09P/8AA"
    "EQgAIAAwAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGB"
    "kaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz"
    "9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKS"
    "o1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/a"
    "AAwDAQACEQMRAD8AyqKKK84+zCsutSsuvosg/wCXny/U8HO/+Xfz/QKKKK+iPBNSiiivzs+8CsutSsuvosg/5efL9Twc7/5d/P8AQKKKK+iPBP/Z")
OTRA = PNG.replace(b"IEND", b"IEND")[:-12] + b"\0\0\0\x04tEXtotra" + b"\0\0\0\0" + PNG[-12:]      # otra imagen, a efectos de su huella


class ConFotos(ConInforme):
    def setUp(self):
        super().setUp()
        figuras._MANDADAS.clear()
        self.foto = self.docs / "Fachada (2).png"
        self.foto.write_bytes(PNG)

    def escribe(self, texto, **mas):
        return self.usa(**{"que": "escribe", "titulo": "Visita", "texto": texto, **mas})

    def texto(self):
        return informes.vista(self.chat)["texto"]


class PonerTests(ConFotos):
    def test_a_photo_of_the_pc_is_copied_and_goes_on_its_own_line(self):
        dicho = self.escribe(f"## Fachada\nSe ve aquí ![Fachada norte]({self.foto}) y nada más.\n\n| a | ![en tabla]({self.foto}) |\n| --- | --- |\n| 1 | 2 |")
        self.assertNotIn("NO he podido", dicho)
        self.assertEqual(self.texto(), "## Fachada\nSe ve aquí  y nada más.\n![Fachada norte](fig:1)\n\n| a | en tabla |\n| --- | --- |\n| 1 | 2 |")
        self.foto.unlink()
        datos, tipo = informes.foto(self.chat, 1)
        self.assertEqual((datos, tipo), (PNG, "image/png"), "es una copia: borrar la original no la quita del informe")
        self.assertNotIn(str(self.docs), json.dumps(informes.vista(self.chat)))

    def test_what_cannot_be_put_is_said_and_left_to_confirm_without_losing_the_report(self):
        (self.docs / "rota.png").write_bytes(b"no soy una foto")
        (self.docs / "plano.dwg").write_bytes(b"AC1032")
        dicho = self.escribe("Texto que ha costado.\n" + "\n".join(f"![{pie}]({origen})" for pie, origen in (
            ("No está", self.docs / "nada.jpg"), ("Rota", self.docs / "rota.png"), ("Un plano", self.docs / "plano.dwg"), ("De la web", "https://x.es/a.jpg"),
            ("Mandada", "enviada:cuarto.jpg"), ("Inventada", "fig:9"), ("Fuera", "C:\\Windows\\x.png" if pc.WINDOWS else "/etc/x.png"))))
        self.assertEqual(informes.vista(self.chat)["pendientes"], ["Imagen: " + p for p in ("No está", "Rota", "Un plano", "De la web", "Mandada", "Inventada", "Fuera")])
        self.assertIn("Texto que ha costado.", self.texto())
        self.assertIn("NO he podido poner estas imágenes", dicho)
        self.assertIn("vuelva a mandar", dicho)

    def test_the_same_photo_is_kept_once_and_moving_it_does_not_take_it_again(self):
        self.escribe(f"Uno.\n![A]({self.foto})\nDos.\n![B]({self.foto})")
        self.assertEqual(self.texto(), "Uno.\n![A](fig:1)\nDos.\n![B](fig:1)")
        self.assertEqual(len(list(lugar.INFORMES.glob("*.png"))), 1)
        self.usa(que="cambia", cambios=[{"busca": "\n![A](fig:1)", "pon": ""}, {"busca": "![B](fig:1)", "pon": "![Otro pie](fig:1)"}])
        self.assertEqual(self.texto(), "Uno.\nDos.\n![Otro pie](fig:1)")
        self.assertIn("Imágenes puestas: fig:1 (Fachada (2).png).", self.usa(que="lee"))

    def test_the_pictures_sent_in_this_chat_and_only_in_this_one(self):
        otro = trabajos.nuevo("otro")["id"]
        figuras.mandadas(self.chat, [{"nombre": "Sala.png", "tipo": "image/png", "datos": PNG}])
        figuras.mandadas(self.chat, [{"nombre": "captura 2", "tipo": "image/png", "datos": OTRA}, {"nombre": "x.pdf", "tipo": "application/pdf", "datos": b"%PDF"}])
        figuras.mandadas(otro, [{"nombre": "Ajena.png", "tipo": "image/png", "datos": PNG}])
        self.escribe("Hola.\n![Uno](enviada:sala.png)\n![Dos](enviada:1)\n![Tres](enviada:Ajena.png)")
        self.assertEqual(self.texto(), "Hola.\n![Uno](fig:1)\n![Dos](fig:2)\n[[Imagen: Tres]]")
        self.assertEqual(informes.foto(self.chat, 2)[0], OTRA)
        self.assertIn("Mandadas en este chat: enviada:Sala.png; enviada:captura 2.", self.usa(que="lee"))

    def test_a_page_of_a_pdf_and_a_piece_of_it(self):
        plano = self.docs / "Plano de planta.pdf"
        plano.write_bytes(pdf("una", "dos"))
        vistas = []

        def pagina(ruta, n, lado):
            import pypdf
            caja = pypdf.PdfReader(ruta).pages[n - 1].mediabox
            vistas.append((n, lado, round(float(caja.width) / float(caja.height), 2)))
            return PNG if len(vistas) == 1 else OTRA
        with mock.patch.object(miniatura, "pagina", pagina):
            dicho = self.escribe(f"Hola.\n![Entera]({plano}#pagina=2)\n![Trozo]({plano}#pagina=2&recorte=0 50 50 100)\n![No hay]({plano}#pagina=7)")
        self.assertEqual(vistas, [(2, figuras.LADO, 2.0), (1, figuras.LADO, 2.0)])
        self.assertIn("tiene 2 páginas, y no la 7", dicho)
        self.assertEqual(self.texto(), "Hola.\n![Entera](fig:1)\n![Trozo](fig:2)\n[[Imagen: No hay]]")

    def test_deleting_the_chat_deletes_its_copies_and_no_others(self):
        self.escribe(f"Uno.\n![A]({self.foto})")
        otro = lugar.INFORMES / "t_000000000000-abc.png"
        otro.write_bytes(PNG)
        informes.borra(self.chat)
        self.assertEqual([r.name for r in lugar.INFORMES.iterdir()], [otro.name])
        self.assertTrue(self.foto.is_file())


class LimpiaTests(unittest.TestCase):
    def test_a_photo_does_not_carry_where_and_with_what_it_was_taken(self):
        self.assertIn(b"TelefonoSecreto", TUMBADA)
        limpia, giro = figuras._sin_datos(TUMBADA)
        self.assertEqual((giro, b"TelefonoSecreto" in limpia, b"Exif" in limpia), (6, False, False))
        self.assertEqual(documentos._clase(limpia), ("image/jpeg", 48, 32), "y sigue siendo la misma foto")

    def test_a_turned_or_big_photo_is_done_again_and_a_good_one_is_not(self):
        with mock.patch.object(pc, "encoge", return_value=figuras._sin_datos(TUMBADA)[0]) as encoge:
            figuras.lista(TUMBADA)
            figuras.lista(PNG)
            self.assertEqual(encoge.call_count, 1)

    @unittest.skipUnless(pc.WINDOWS, "lo hace Windows")
    def test_windows_really_stands_up_a_photo_taken_sideways(self):
        from tests.apoyo import casa_de_prueba
        casa_de_prueba(self)
        datos, clase = figuras.lista(TUMBADA)
        self.assertEqual(clase, ("image/jpeg", 32, 48))
        self.assertNotIn(b"TelefonoSecreto", datos)

    @unittest.skipUnless(pc.WINDOWS, "lo hace Windows")
    def test_windows_really_draws_a_piece_of_a_page(self):
        import tempfile
        from pathlib import Path
        from tests.apoyo import casa_de_prueba
        casa_de_prueba(self)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as sitio:
            ruta = Path(sitio).resolve() / "Plano ñ.pdf"
            ruta.write_bytes(pdf("una", "dos"))
            datos = figuras._del_pdf(ruta, 2, "0 0 50 100")
        tipo, ancho, alto = documentos._clase(datos)
        self.assertEqual((tipo, ancho, alto), ("image/png", figuras.LADO, figuras.LADO), "media hoja de 400 x 200 es un cuadrado")


class VentanaTests(ConFotos):
    def test_the_person_fills_a_gap_or_removes_it_and_removes_a_figure(self):
        self.escribe(f"Uno.\n\n[[Imagen: Sala de máquinas]]\n\nDos.\n\n[[Imagen: Cubierta]]\n\n![A]({self.foto})")
        with self.assertRaises(Fallo):
            self.haz("confirma", marca="Imagen: Cubierta", valor="no hay")
        with self.assertRaises(Fallo) as e:
            informes.pon_imagen(self.chat, "Imagen: Cubierta", b"nada")
        self.assertIn("no es una imagen", str(e.exception))
        informes.pon_imagen(self.chat, "Imagen: Sala de máquinas", OTRA, "sala.png")
        self.haz("quita", marca="Imagen: Cubierta")
        v = self.haz("quita", n=1, cual=2)
        self.assertEqual(v["texto"], "Uno.\n\n![Sala de máquinas](fig:2)\n\nDos.")
        self.assertEqual(v["figuras"]["2"], list(documentos._clase(OTRA)[1:]))
        self.assertIn("ha puesto la imagen «Sala de máquinas»; ha quitado la imagen «Cubierta»; ha quitado la imagen «A»", informes.nota(self.chat))
        self.assertIn("![A](fig:1)", self.haz("deshaz")["texto"], "y deshacer la devuelve")
        self.assertEqual(informes.foto(self.chat, 1)[0], PNG)
        for mal in ({"n": 9, "cual": 1}, {"n": 1, "cual": 1}, {"n": 1}, {"n": "1", "cual": 2}, {"marca": "Imagen: Cubierta"}, {}):
            with self.assertRaises(Fallo):
                self.haz("quita", **mal)

    def test_removing_one_of_two_that_are_the_same_photo_leaves_the_other(self):
        self.escribe(f"Uno.\n![A]({self.foto})\nDos.\n![B]({self.foto})")
        self.assertEqual(self.haz("quita", n=1, cual=2)["texto"], "Uno.\n![A](fig:1)\nDos.")

    def test_a_copy_that_is_gone_is_said_in_the_window_and_in_the_word(self):
        self.escribe(f"Uno.\n![A]({self.foto})")
        next(lugar.INFORMES.glob("*.png")).unlink()
        with self.assertRaises(Fallo) as e:
            informes.foto(self.chat, 1)
        self.assertEqual(e.exception.status, 404)
        self.haz("word")
        self.assertIn("[Por confirmar: Imagen: A]", word_a_texto.lee(self.word())["texto"])


class WordTests(ConFotos):
    def dentro(self):
        with zipfile.ZipFile(self.word()) as z:
            return z.read("word/document.xml").decode(), {n: z.read(n) for n in z.namelist() if "/media/figura" in n}, z.read("word/_rels/document.xml.rels").decode()

    def test_it_goes_to_word_with_its_numbered_caption_and_comes_back_the_same(self):
        foto2 = self.docs / "dos.png"
        foto2.write_bytes(OTRA)
        self.escribe(f"Uno.\n\n![Fachada «norte» & sur]({self.foto})\n\nDos.\n\n![]({foto2})\n\n![Otra vez]({self.foto})\n\n1. Punto\n2. Otro")
        antes = self.texto()
        self.haz("word")
        cuerpo, medios, rels = self.dentro()
        self.assertEqual((cuerpo.count("<w:drawing>"), sorted(medios.values()) == sorted([PNG, OTRA])), (3, True), "la repetida va una vez")
        for rid in set(re.findall(r'r:embed="(\w+)"', cuerpo)):
            self.assertIn(f'Id="{rid}"', rels)
        hay = word_a_texto.lee(self.word())
        self.assertIn("![Fachada «norte» & sur](word:1)", hay["texto"])
        self.corrige("Uno.", "Uno corregido.")
        self.assertNotIn("no puede llevar", self.haz("trae")["dice"])
        self.assertEqual(self.texto(), antes.replace("Uno.", "Uno corregido."), "las mismas figuras, con sus números")

    def test_a_picture_changed_in_word_comes_as_a_new_one(self):
        self.escribe(f"Uno.\n\n![A]({self.foto})")
        self.haz("word")
        ruta, saco = self.word(), io.BytesIO()
        with zipfile.ZipFile(ruta) as de, zipfile.ZipFile(saco, "w") as a:
            for n in de.namelist():
                a.writestr(n, OTRA if "/media/figura" in n else de.read(n).replace(b"Figura 1. A", b"Figura 1. Cambiada"))
        ruta.write_bytes(saco.getvalue())
        self.haz("trae")
        self.assertEqual(self.texto(), "Uno.\n\n![Cambiada](fig:2)")
        self.assertEqual(informes.foto(self.chat, 2)[0], OTRA)

    def test_a_picture_word_can_draw_and_the_window_cannot_is_said(self):
        self.escribe(f"Uno.\n\n![A]({self.foto})")
        self.haz("word")
        ruta, saco = self.word(), io.BytesIO()
        with zipfile.ZipFile(ruta) as de, zipfile.ZipFile(saco, "w") as a:
            for n in de.namelist():
                a.writestr(n, b"\x01\0\0\0un EMF" if "/media/figura" in n else de.read(n))
        ruta.write_bytes(saco.getvalue())
        self.assertIn("imágenes de un tipo que no sé llevar", self.haz("trae")["dice"])
        self.assertEqual(self.texto(), "Uno.\n\n[[Imagen: A]]")


class TurnoTests(ConFotos):
    agente = _Turno.agente

    def test_a_picture_sent_with_the_request_can_be_used(self):
        a = self.agente(respuesta([{"type": "text", "text": "Vale."}]), chat=self.chat, diario=True)
        a.turno("ponla en el informe", lambda e: None, imagenes=[{"n": 1, "nombre": "Sala.png", "tipo": "image/png", "datos": PNG}])
        self.escribe("Hola.\n![Sala](enviada:Sala.png)")
        self.assertIn("![Sala](fig:1)", self.texto())

    def test_what_was_sent_to_her_follows_the_report_to_its_chat(self):
        figuras.mandadas("", [{"nombre": "Sala.png", "tipo": "image/png", "datos": PNG}])
        with hilo.dentro(self.chat):
            informes.hereda()
        self.assertEqual((figuras.nombres(self.chat), figuras.nombres("")), (["Sala.png"], []))


if __name__ == "__main__":
    unittest.main()
