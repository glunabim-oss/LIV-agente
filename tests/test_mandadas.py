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
