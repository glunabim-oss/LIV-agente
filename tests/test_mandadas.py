"""Las imagenes que manda la persona se pueden usar: van adjuntas a un correo, se vuelven a mirar, y se leen con buenos ojos."""
import email
import email.policy
import json
import os
import time
import unittest
from unittest import mock

from nucleo import agente, correo, figuras, hilo, informes, lugar, nube, trabajos
from nucleo.errores import Fallo
from tests.apoyo import Red, png, respuesta
from tests.test_agente import usa
from tests.test_correo import Caso

T = lambda t: respuesta([{"type": "text", "text": t}])                # noqa: E731
FOTOS = [{"n": i, "nombre": f"captura {i}", "tipo": "image/png", "datos": png(20 + i, 20)} for i in (1, 2, 3)]


class ConChat(Caso):
    def setUp(self):
        super().setUp()
        self.cuenta()
        figuras._MANDADAS.clear()
        self.chat, self.visto = trabajos.nuevo("Modificaciones")["id"], []

    def agente(self, *respuestas, **k):
        self.red = Red(*respuestas)
        return agente.Agente(cliente=self.red.cliente(), chat=self.chat, **k)

    def borrador(self, i=-1):
        return email.message_from_bytes(self.buzon.carpetas["Borradores"][i]["crudo"], policy=email.policy.default)

    def van(self, mensaje):
        return [(a.get_filename(), a.get_content_type(), a.get_payload(decode=True)) for a in mensaje.iter_attachments()]


class CorreoTests(ConChat):
    ESCRIBE = {"para": "luis@prueba.test", "asunto": "Cambios", "texto": "Hola Luis:\n\nVan los cambios.\n\nAna"}

    def test_put_these_in_the_mail_and_they_go_attached(self):
        a = self.agente(respuesta([usa("guardar_borrador", {**self.ESCRIBE, "adjuntos": ["enviada:captura 1", "enviada:captura 2", "enviada:captura 3"]})], "tool_use"), T("Listo."))
        a.turno("incorpóralas en el correo", self.visto.append, imagenes=FOTOS)
        self.assertEqual(self.van(self.borrador()), [(f"captura {i}.png", "image/png", FOTOS[i - 1]["datos"]) for i in (1, 2, 3)])
        dicho = self.red.pedidos[0]["messages"][0]["content"][-1]["text"]
        self.assertIn("SÍ puedes usarlas", dicho)
        self.assertIn("borrador de correo · luis@prueba.test · con captura 1 y 2 más", [e.get("ve") for e in self.visto])

    def test_asked_for_later_even_after_closing_liv(self):
        self.agente(T("Vistas.")).turno("mira", self.visto.append, imagenes=FOTOS)
        figuras._MANDADAS.clear()
        a = self.agente(respuesta([usa("mirar_archivo", {"ruta": "enviada:captura 2"})], "tool_use"),
                        respuesta([usa("guardar_borrador", {**self.ESCRIBE, "adjuntos": ["enviada:captura 2"]}, "toolu_2")], "tool_use"), T("Listo."))
        a.turno("adjunta la segunda", self.visto.append)
        self.assertIn("enviada:captura 1.png; enviada:captura 2.png; enviada:captura 3.png", json.dumps(self.red.pedidos[0]["system"], ensure_ascii=False))
        self.assertIn('"type": "image"', json.dumps(self.red.pedidos[1]["messages"][-1]))
        self.assertEqual([n for n, _t, _d in self.van(self.borrador())], ["captura 2.png"])

    def test_sending_shows_them_and_waits_for_her_click(self):
        a = self.agente(respuesta([usa("enviar_correo", {**self.ESCRIBE, "adjuntos": ["enviada:captura 1"]})], "tool_use"), T("Apruébalo."), T("Enviado."))
        a.turno("mándaselo", self.visto.append, imagenes=FOTOS[:1])
        pide = next(e for e in self.visto if e["t"] == "permiso")
        self.assertIn("captura 1", pide["ve"] + pide["detalle"])
        self.assertEqual(self.salida.enviados, [])
        a.decide(pide["n"], True, self.visto.append)
        self.assertEqual(self.van(self.enviado()), [("captura 1.png", "image/png", FOTOS[0]["datos"])])
        self.assertNotIn(str(lugar.MANDADAS), json.dumps(self.visto, default=str))

    def test_one_that_is_not_there_is_said_with_the_ones_there_are(self):
        figuras.mandadas(self.chat, FOTOS[:1])
        with hilo.dentro(self.chat), self.assertRaises(Fallo) as visto:
            correo.borrador("luis@prueba.test", "x", "y", adjuntos=["enviada:plano"])
        self.assertIn("captura 1.png", str(visto.exception))

    def test_out_of_a_chat_they_can_go_too_and_do_not_stay(self):
        figuras.mandadas("", FOTOS[:1])
        self.assertFalse(lugar.MANDADAS.exists())
        ruta = figuras.ruta("", "captura 1")
        self.assertEqual(ruta.name, "captura 1.png")
        os.utime(ruta.parent, (time.time() - 90000,) * 2)
        figuras.mandadas("", FOTOS[1:2])
        figuras.ruta("", "captura 2")
        self.assertFalse(ruta.exists())


class DentroTests(ConChat):
    """Las imagenes dentro del texto, junto a lo que explican."""
    TEXTO = "Hola Luis:\n\n1. Baja el ducto.\n![Baño 1 | nuevo](enviada:captura 1)\n\n2. Sube la rejilla. ![Cocina](enviada:captura 2)\n\nAna <b>"
    ARGS = {"para": "luis@prueba.test", "asunto": "Cambios", "texto": TEXTO}

    def partes(self, mensaje):
        pagina = next(p for p in mensaje.walk() if p.get_content_type() == "text/html").get_content()
        dentro = {p["Content-ID"][1:-1]: p for p in mensaje.walk() if p.get_content_maintype() == "image" and p["Content-ID"]}
        return mensaje.get_body(("plain",)).get_content(), pagina, dentro

    def pide(self, args=None):
        a = self.agente(respuesta([usa("enviar_correo", args or self.ARGS)], "tool_use"), T("Apruébalo."), T("Hecho."), T("Hecho."))
        a.turno("ponlas en la respuesta", self.visto.append, imagenes=FOTOS)
        return a, next(e for e in self.visto if e["t"] == "permiso")

    def test_each_goes_after_what_it_explains(self):
        correo.pon_firma(png(400, 120))
        a, pide = self.pide()
        a.decide(pide["n"], True, self.visto.append)
        mensaje = self.enviado()
        llano, pagina, dentro = self.partes(mensaje)
        self.assertEqual(self.van(mensaje), [], "van dentro, no adjuntas")
        self.assertIn("1. Baja el ducto.\n[Imagen 1: Baño 1 nuevo]\n\n2. Sube la rejilla.", llano.replace("\r\n", "\n"))
        citas = __import__("re").findall(r"cid:([^\"]+)", pagina)
        self.assertEqual([dentro[c].get_payload(decode=True) for c in citas[:2]], [FOTOS[0]["datos"], FOTOS[1]["datos"]])
        self.assertEqual((len(citas), set(citas)), (3, set(dentro)), "las dos y la firma, cada una con su sitio")
        orden = [pagina.index(t) for t in ("Baja el ducto", citas[0], "Baño 1 nuevo</div>", "Sube la rejilla", citas[1], "Ana &lt;b&gt;", citas[2])]
        self.assertEqual(orden, sorted(orden))
        self.assertNotIn("enviada:", llano + pagina)
        self.assertIn("Con 2 imágenes dentro del texto", json.dumps(self.red.pedidos[-1], ensure_ascii=False))

    def test_the_card_shows_what_will_be_seen(self):
        _a, pide = self.pide()
        self.assertEqual([(f["marca"], f["pie"]) for f in pide["fotos"]], [("[Imagen 1: Baño 1 nuevo]", "Baño 1 nuevo"), ("[Imagen 2: Cocina]", "Cocina")])
        for f, foto in zip(pide["fotos"], FOTOS):
            self.assertIn(f["marca"], pide["detalle"])
            self.assertEqual(correo.metida(f["k"]), (foto["datos"], "image/png"))
        with self.assertRaises(Fallo):
            correo.metida("../otra")
        self.assertEqual(self.salida.enviados, [])

    def test_another_image_in_its_place_is_not_what_was_approved(self):
        a, pide = self.pide()
        una = figuras._mandada(self.chat, "captura 1")
        una["ruta"].write_bytes(png(77, 20))
        figuras._MANDADAS.clear()
        a.decide(pide["n"], True, self.visto.append)
        self.assertEqual(self.salida.enviados, [])

    def corrige(self, a, pide, **mas):
        carta = pide["carta"]
        dato = {c: carta[c] for c in ("para", "cc", "asunto")} | {"trozos": [t if isinstance(t, str) else {"foto": t, "pie": pide["fotos"][t - 1]["pie"]} for t in carta["trozos"]],
                                                                 "adjuntos": list(range(len(carta["adjuntos"])))} | mas
        return a.corrige(pide["n"], pide["huella"], dato)

    def test_corrected_in_its_card_what_goes_is_what_she_left(self):
        a, pide = self.pide({**self.ARGS, "adjuntos": ["enviada:captura 3", "enviada:captura 1"]})
        gastado = len(self.red.pedidos)
        nueva = self.corrige(a, pide, asunto="Cambios nivel 2", cc="ana@prueba.test", adjuntos=[0],
                             trozos=["Hola Luis:", {"foto": 2, "pie": "Cocina [nueva]"}, "2. Sube la rejilla.\n![otra](C:/privado/foto.png)"])
        self.assertEqual((nueva["n"], nueva["id"]), (pide["n"], pide["id"]))
        self.assertNotEqual(nueva["huella"], pide["huella"])
        self.assertEqual([f["pie"] for f in nueva["fotos"]], ["Cocina nueva"])
        self.assertEqual((len(self.red.pedidos), self.salida.enviados), (gastado, []), "corregir no gasta ni envía")
        with self.assertRaises(Fallo) as visto:
            a.comprueba(pide["n"], pide["huella"])
        self.assertEqual(visto.exception.code, "PERMISO_OTRO")
        a.comprueba(nueva["n"], nueva["huella"])
        a.decide(nueva["n"], True, self.visto.append)
        mensaje = self.enviado()
        llano, _pagina, dentro = self.partes(mensaje)
        self.assertEqual((mensaje["Subject"], len(self.salida.enviados), [n for n, _t, _d in self.van(mensaje)]), ("Cambios nivel 2", 1, ["captura 3.png"]))
        self.assertEqual([p.get_payload(decode=True) for p in dentro.values()], [FOTOS[1]["datos"]])
        self.assertEqual(llano.replace("\r\n", "\n").strip(), "Hola Luis:\n\n[Imagen 1: Cocina nueva]\n\n2. Sube la rejilla.\n! [otra](C:/privado/foto.png)")
        dicho = json.dumps(self.red.pedidos[-1]["messages"][-1], ensure_ascii=False)
        self.assertIn("ELLA LO CORRIGIÓ", dicho)
        self.assertNotIn("Baja el ducto", dicho)

    def test_a_wrong_correction_leaves_the_card_as_it_was(self):
        a, pide = self.pide()
        for mal, codigo in (({"para": "luis"}, "CORREO_DIRECCION"), ({"trozos": []}, "CORREO_TEXTO"), ({"trozos": [{"foto": 9}]}, "CORREO_TEXTO"),
                            ({"trozos": [{"foto": 1}, {"foto": 1}]}, "CORREO_TEXTO"), ({"trozos": "x"}, "CORREO_TEXTO"), ({"trozos": ["a" * 11_000]}, "CORREO_TEXTO")):
            with self.subTest(mal=str(mal)[:40]), self.assertRaises(Fallo) as visto:
                self.corrige(a, pide, **mal)
            self.assertEqual(visto.exception.code, codigo)
            self.assertNotRegex(str(visto.exception), "inventes|guardar_borrador")
        self.assertEqual(a.tarjetas[pide["n"]]["huella"], pide["huella"])
        self.falla("PERMISO_OTRO", a.corrige, pide["n"], "otra", {})
        self.falla("PERMISO_NADA", a.corrige, 99, "", {})
        a.decide(pide["n"], True, self.visto.append)
        self.assertEqual(len(self.salida.enviados), 1)

    def test_a_new_image_put_while_correcting(self):
        a, pide = self.pide({**self.ARGS, "texto": "Hola.\n![Baño](enviada:1)\nAna", "adjuntos": ["enviada:3"]})
        nueva = png(90, 60)
        k = correo.pon_nueva(nueva, "detalle (viga).png")["k"]
        self.assertEqual(len(figuras.nombres(self.chat)), 3, "sin guardar el correo no queda en ningún sitio")
        otra = self.corrige(a, pide, trozos=["Hola.", {"foto": 1, "pie": "Baño"}, "Mira la viga:", {"nueva": k, "pie": "Viga"}, "Ana"])
        self.assertEqual([f["pie"] for f in otra["fotos"]], ["Baño", "Viga"])
        self.assertEqual(otra["carta"]["adjuntos"], ["captura 3.png"], "«la 3» sigue siendo la 3, aunque ahora haya una más")
        self.assertEqual(figuras.nombres(self.chat)[-1], "detalle viga.png")
        self.corrige(a, otra, asunto="Viga")
        a.decide(pide["n"], True, self.visto.append)
        _llano, _pagina, dentro = self.partes(self.enviado())
        self.assertEqual([p.get_payload(decode=True) for p in dentro.values()], [FOTOS[0]["datos"], nueva])
        self.assertEqual(self.van(self.enviado()), [("captura 3.png", "image/png", FOTOS[2]["datos"])])
        dicho = json.dumps(self.red.pedidos[-1]["messages"][-1], ensure_ascii=False)
        self.assertIn("![Viga](enviada:detalle viga.png)", dicho)
        self.assertIn("las ha puesto ella", dicho)

    def test_a_new_one_that_is_not_an_image_or_is_no_longer_here(self):
        a, pide = self.pide()
        for mala in (b"", b"MZ no soy una foto", b"<svg xmlns='http://www.w3.org/2000/svg'/>"):
            self.falla("IMAGEN_TIPO", correo.pon_nueva, mala, "x.png")
        with self.assertRaises(Fallo) as visto:
            self.corrige(a, pide, trozos=["Hola.", {"nueva": "no está", "pie": ""}])
        self.assertEqual(visto.exception.code, "IMAGEN_NADA")
        with self.assertRaises(Fallo) as visto:
            self.corrige(a, pide, trozos=[{"nueva": correo.pon_nueva(png(9, 9))["k"], "pie": ""}] * (correo.METIDAS + 1))
        self.assertEqual(visto.exception.code, "CORREO_FOTOS")
        self.assertEqual((a.tarjetas[pide["n"]]["huella"], len(figuras.nombres(self.chat))), (pide["huella"], 3))

    def test_the_one_done_again_takes_the_place_of_the_other(self):
        otro = {**self.ARGS, "asunto": "Re: CAMBIOS", "texto": "Más corto.\n![Cocina](enviada:captura 2)\nAna"}
        a, pide = self.pide()
        self.corrige(a, pide, trozos=["Hola, Luis, lo cambié yo.", {"foto": 1, "pie": "Baño"}, "Ana"])
        self.red.respuestas[:] = [respuesta([usa("enviar_correo", otro, "toolu_2")], "tool_use"), T("Listo."), T("Enviado.")]
        self.visto.clear()
        a.turno("hazlo más corto", self.visto.append)
        self.assertEqual([e["n"] for e in self.visto if e["t"] == "retira"], [pide["n"]])
        self.assertIn("retiro la tarjeta anterior de este correo: vale la nueva", [e.get("ve") for e in self.visto])
        nueva = next(e for e in self.visto if e["t"] == "permiso")
        self.assertEqual(list(a.tarjetas), [nueva["n"]])
        pedido = json.dumps(self.red.pedidos[-2]["messages"][-1], ensure_ascii=False)
        self.assertIn("lo cambié yo", pedido, "la nueva versión parte de lo que ella dejó")
        self.assertIn("![Baño](enviada:captura 1.png)", pedido)
        self.assertNotIn("las ha puesto ella", pedido)
        self.assertIn("la he retirado", json.dumps(self.red.pedidos[-1]["messages"][-1], ensure_ascii=False))
        self.falla("PERMISO_NADA", a.decide, pide["n"], True, self.visto.append)
        a.decide(nueva["n"], True, self.visto.append)
        self.assertEqual(len(self.salida.enviados), 1)

    def test_two_different_mails_are_two_cards(self):
        fila = lambda i, **m: usa("enviar_correo", {"para": "luis@prueba.test", "asunto": "Cambios", "texto": "Hola.", **m}, f"toolu_{i}")      # noqa: E731
        a = self.agente(respuesta([fila(1), fila(2, texto="Otro.")], "tool_use"), T("Dos."),
                        respuesta([fila(3, asunto="Visita"), fila(4, para="ana@prueba.test"), fila(5, sustituye=False)], "tool_use"), T("Más."),
                        respuesta([fila(6, asunto="Visita de obra", sustituye=True)], "tool_use"), T("Una menos."))
        a.turno("dos correos", self.visto.append)
        self.assertEqual(len(a.tarjetas), 2, "los del mismo turno son distintos")
        a.turno("otros tres", self.visto.append)
        self.assertEqual(len(a.tarjetas), 5)
        a.turno("el último, con otro asunto", self.visto.append)
        self.assertEqual((sorted(a.tarjetas), [e["n"] for e in self.visto if e["t"] == "retira"]), ([1, 2, 3, 4, 6], [5]))

    def test_corrected_from_elsewhere_while_she_clicks_it_does_not_go(self):
        a, pide = self.pide()
        a.comprueba(pide["n"], pide["huella"])
        self.corrige(a, pide, asunto="Otro")
        self.falla("PERMISO_OTRO", a.decide, pide["n"], True, self.visto.append)
        self.assertEqual((self.salida.enviados, pide["n"] in a.tarjetas), ([], True))

    def test_if_an_image_is_another_now_it_is_not_corrected_on_top(self):
        a, pide = self.pide()
        figuras._mandada(self.chat, "captura 1")["ruta"].write_bytes(png(77, 20))
        figuras._MANDADAS.clear()
        with self.assertRaises(Fallo) as visto:
            self.corrige(a, pide)
        self.assertEqual(visto.exception.code, "PERMISO_OTRO")

    def test_a_tall_one_does_not_fill_the_mail(self):
        medidas = [correo._metida_html({"ancho": w, "alto": h, "pie": ""}, "x").split("width=")[1].split(" alt")[0] for w, h in ((1100, 620), (640, 900), (300, 200), (2, 9000))]
        self.assertEqual(medidas, ['"640" height="361"', '"370" height="520"', '"300" height="200"', '"1" height="4500"'])

    def test_a_draft_carries_them_too_and_one_can_be_attached_as_well(self):
        figuras.mandadas(self.chat, FOTOS)
        with hilo.dentro(self.chat):
            dicho = correo.borrador(**self.ARGS, adjuntos=["enviada:captura 3"])
        self.assertIn("Con 2 imágenes dentro del texto", dicho)
        _llano, _pagina, dentro = self.partes(self.borrador())
        self.assertEqual((len(dentro), [n for n, _t, _d in self.van(self.borrador())]), (2, ["captura 3.png"]))

    def test_if_one_cannot_go_nothing_goes(self):
        figuras.mandadas(self.chat, FOTOS[:1])
        with hilo.dentro(self.chat):
            for mala in ("enviada:plano", "https://prueba.test/a.png", str(lugar.CASA / "nada.png")):
                with self.assertRaises(Fallo) as visto:
                    correo.para_aprobar({**self.ARGS, "texto": f"Hola\n![Baño](enviada:captura 1)\n![Otra]({mala})"})
                self.assertIn("No puedo poner en el texto la imagen «Otra»", str(visto.exception))
            with mock.patch.object(correo, "METIDAS", 1), self.assertRaises(Fallo) as visto:
                correo.para_aprobar({**self.ARGS, "texto": "![a](enviada:1)\n![b](enviada:1)"})
            self.assertEqual(visto.exception.code, "CORREO_FOTOS")

    def test_what_she_writes_by_hand_is_left_as_it_is(self):
        correo.escribe({"para": "luis@prueba.test", "asunto": "x", "texto": "![a](enviada:1)", "borrador": True})
        self.assertIn("![a](enviada:1)", self.borrador().get_content())


class GuardarTests(ConChat):
    def test_two_different_ones_never_share_a_name_and_the_same_one_keeps_it(self):
        otra = {**FOTOS[1], "nombre": "captura 1"}
        self.assertEqual([f["nombre"] for f in figuras.mandadas(self.chat, [FOTOS[0], otra])], ["captura 1", "captura 1 (2)"])
        self.assertEqual(figuras.mandadas(self.chat, FOTOS[:1])[0]["nombre"], "captura 1")
        self.assertEqual(figuras.ruta(self.chat, "captura 1 (2)").read_bytes(), otra["datos"])

    def test_a_name_cannot_leave_its_folder(self):
        (f,) = figuras.mandadas(self.chat, [{**FOTOS[0], "nombre": "..\\..\\x/../y"}])
        self.assertEqual(figuras.ruta(self.chat, f["nombre"]).parent.parent, lugar.MANDADAS / self.chat)
        self.assertEqual(figuras._del_chat("../" + self.chat), [])

    def test_a_chat_keeps_so_many_and_loses_them_when_it_is_deleted(self):
        figuras.mandadas(self.chat, FOTOS)
        with mock.patch.object(figuras, "CUANTAS", 3):
            figuras.mandadas(self.chat, [{**FOTOS[0], "nombre": "nueva", "datos": png(50, 50)}])
        self.assertEqual(figuras.nombres(self.chat), ["captura 2.png", "captura 3.png", "nueva.png"])
        self.assertEqual(figuras._mandada(self.chat, "1")["nombre"], "nueva.png", "por número, de las últimas que mandó")
        informes.borra(self.chat)
        self.assertEqual((figuras.nombres(self.chat), (lugar.MANDADAS / self.chat).exists()), ([], False))

    def test_a_disk_that_fails_leaves_them_at_hand(self):
        lugar.MANDADAS.write_text("no soy una carpeta")
        figuras.mandadas(self.chat, FOTOS[:1])
        self.assertEqual(figuras._mandada(self.chat, "captura 1")["datos"], FOTOS[0]["datos"])


class LeerTests(ConChat):
    def test_with_the_cheap_model_the_able_one_reads_them_once(self):
        a = self.agente(T("captura 1: baño 1, ducto 110 mm."), T("Es el baño 1."), T("De nada."), modelo=nube.AUTO)
        a.turno("¿qué cambia?", self.visto.append, imagenes=FOTOS)
        lee, sigue = self.red.pedidos
        self.assertEqual((lee["model"], sigue["model"]), (nube.CAPAZ, nube.RAPIDO))
        self.assertEqual([b["type"] for b in lee["messages"][0]["content"]], ["image"] * 3 + ["text"])
        self.assertIn("ducto 110 mm", sigue["messages"][0]["content"][-1]["text"])
        self.assertIn("mirar tus imágenes con detalle", [e.get("ve") for e in self.visto])
        self.assertGreater(a.tarea, nube.coste({"input_tokens": 100, "output_tokens": 20}, nube.CAPAZ)["usd"], "lo que cuesta mirarlas se cuenta")
        a.turno("gracias", self.visto.append)
        self.assertEqual(self.red.pedidos[-1]["model"], nube.RAPIDO)

    def test_a_receipt_or_a_model_chosen_by_hand_goes_straight_on(self):
        a = self.agente(T("Vale."), modelo=nube.AUTO)
        a.turno("llegó el pago, súbelo", self.visto.append, imagenes=FOTOS[:1])
        b = self.agente(T("Vale."), modelo=nube.CAPAZ)
        b.turno("¿qué es?", self.visto.append, imagenes=FOTOS[:1])
        self.assertEqual(len(self.red.pedidos), 1)

    def test_if_reading_them_fails_the_work_goes_on(self):
        a = self.agente(500, T("Lo miro yo."), modelo=nube.AUTO)
        self.assertEqual(a.turno("¿qué es?", self.visto.append, imagenes=FOTOS[:1])["dijo"], "Lo miro yo.")


if __name__ == "__main__":
    unittest.main()
