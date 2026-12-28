"""Las observaciones y las solicitudes de presupuesto que llegan por correo (nucleo/pedidos.py): contra un buzon que habla
IMAP y la red de Claude preparada. Lo que se vigila: que reconocerlas no gaste, que nada se apunte sin el clic, que no se
apunte dos veces y que nada salga de su buzon."""
import io
import json
import threading
import zipfile

from types import SimpleNamespace
from unittest import mock

from nucleo import cobros, contactos, correo, encargos, escenas, herramientas, iniciativa, lugar, pedidos, proyectos, tareas
from nucleo.errores import Fallo

from tests import buzon as B
from tests.apoyo import Red, png, respuesta
from tests.test_correo import Caso
from tests.test_programas import espera

LUIS = ("Luis Ortega", "luis@hidrotec.test")
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
OBS = "Estimada Ana:\n\nAdjunto observaciones a los planos de climatización. Favor levantar antes del 8 de enero.\n\nSaludos, Luis"
PIDE = "Hola Ana, necesito cotizar la climatización de una oficina de 300 m2 en Curicó. ¿Me envías un presupuesto?\n\nLuis Ortega\nHidrotec"


def leido(**mas):
    return {"que_es": "observaciones", "por_que": "", "resumen": "Piden corregir dos cosas antes del 8 de enero.", "proyecto": "Hospital de Talca", "plazo": "2027-01-08",
            "puntos": [{"texto": "Acotar el ducto principal", "donde": "CL-03"}, {"texto": "Corregir el caudal del VEX-2 a 1.200 m³/h", "donde": ""}],
            "cliente": "", "contacto": "", "telefono": "", "lugar": "", "tamano": "", "piden": [], "falta": [], "dudas": [], "respuesta": "Estimado Luis: recibidas, las revisamos.", **mas}


def pedido_de(**mas):
    return leido(que_es="presupuesto", puntos=[], proyecto="", plazo="", cliente="Hidrotec", contacto="Luis Ortega", telefono="+56 9 1111 2222", lugar="Curicó", tamano="300 m²",
                 piden=["Proyecto de climatización"], falta=["Los planos de arquitectura"], **mas)


def dicho(d, razon="end_turn"):
    return respuesta([{"type": "text", "text": json.dumps(d, ensure_ascii=False)}], razon)


class ConPedidos(Caso):
    def setUp(self):
        super().setUp()
        parche = mock.patch.object(iniciativa, "_con_otra_cosa", lambda _a: False)
        parche.start()
        self.addCleanup(parche.stop)
        self.cuenta()
        self.addCleanup(lambda: espera(lambda: not pedidos._VIVOS))
        self.red = None

    def cae(self, codigo, que, *args):
        with self.assertRaises(Fallo) as caso:
            que(*args)
        self.assertEqual(caso.exception.code, codigo)

    def claude(self, *respuestas):
        self.red = Red(*respuestas)
        encargos._PRINCIPAL[0] = lambda: SimpleNamespace(_cliente=self.red.cliente(), fondo="claude-opus-5-6")

    def llega(self, texto=OBS, asunto="Observaciones clima rev B", de=LUIS, adjuntos=(("Obs_rev_B.pdf", PDF),), **mas):
        return self.buzon.pon(B.correo(de, asunto, texto, adjuntos=adjuntos, **mas))

    def con_uno(self, d, **llega):
        self.claude(dicho(d))
        pedidos.vigila()
        self.llega(**llega)
        self.assertEqual(pedidos.vigila(), 1)
        cual = pedidos.toca()[0]["pedido"]["id"]
        pedidos.prepara(cual)
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        return pedidos.vista_de(pedidos._uno(pedidos._todo(), cual))

    def pide(self):
        return self.red.pedidos[-1]["messages"][0]["content"]


class ReconocerTests(ConPedidos):
    CASOS = (
        ("observaciones", "RE: Planos Torre Norte", "Revisamos los planos y tenemos las siguientes observaciones:\n1. Falta una cota.", ()),
        ("observaciones", "Torre Norte rev C", "Por favor corregir los comentarios marcados en rojo en el plano adjunto.", ("CL-02.pdf",)),
        ("observaciones", "Informe de interferencias", "Va el informe de interferencias del modelo BIM.", ("Interferencias S51.xlsx",)),
        ("presupuesto", "Consulta", "¿Cuánto saldría el proyecto de clima de una casa de 180 m2?", ()),
        ("presupuesto", "ppto ventilación", "¿Me puedes hacer un ppto para los baños?", ()),
        ("presupuesto", "Invitación a cotizar - Clínica Sur", "Bases adjuntas.", ("Bases técnicas.pdf",)),
        ("", "Cotización equipos", "Adjunto la cotización solicitada por los equipos.", ("cot.pdf",)),
        ("", "Re: Presupuesto Torre Norte", "Gracias por el presupuesto, lo revisamos.", ()),
        ("", "Revisión rev D", "Revisado el proyecto, no hay observaciones.", ()),
        ("", "Observaciones levantadas", "Las observaciones quedaron resueltas. Gracias.", ()),
        ("", "Visita a obra", "¿Puedes mañana a las 16:00?", ()),
        ("", "Re: Observaciones", "Perfecto, gracias.\n\nEl lun, 21 dic 2026 a las 10:00, Ana Ruiz <ana@prueba.test> escribió:\n> Adjunto observaciones a los planos", ()))

    def test_each_kind_is_told_apart_from_the_rest_by_its_words(self):
        for que, asunto, texto, adjuntos in self.CASOS:
            with self.subTest(asunto):
                self.assertEqual(pedidos.clase(correo._mensaje(B.correo(LUIS, asunto, texto, adjuntos=[(a, PDF) for a in adjuntos]))), que)

    def test_advertising_is_not_a_request(self):
        m = correo._mensaje(B.correo(LUIS, "Cotiza ahora", "Solicita tu presupuesto de climatización.", cabeceras={"List-Unsubscribe": "<mailto:x@y.test>"}))
        self.assertEqual(pedidos.clase(m), "")

    def test_watching_starts_today_costs_nothing_and_leaves_the_mailbox_as_it_was(self):
        self.claude()
        viejo = self.llega()
        self.assertEqual(pedidos.vigila(), 0)
        nuevo = self.llega()
        self.assertEqual(pedidos.vigila(), 1)
        x, = pedidos.toca()
        self.assertEqual((x["clase"], x["texto"], x["pedido"]["n"], x["pedido"]["como"]), ("pedido", "Luis Ortega manda observaciones.", nuevo, "asoma"))
        self.assertEqual((pedidos.vigila(), pedidos.toca(), self.red.pedidos), (0, [], []))
        self.assertEqual((self.buzon.marcas_de()[viejo], self.buzon.marcas_de()[nuevo]), (set(), set()), "siguen sin leer")

    def test_several_at_once_are_told_in_one_line(self):
        pedidos.vigila()
        self.llega()
        self.llega()
        self.llega(PIDE, "Cotización oficina", adjuntos=())
        self.assertEqual(pedidos.vigila(), 3)
        x, = pedidos.toca()
        self.assertEqual((x["texto"], x["pedidos"]), ("Han llegado 3 correos que piden algo: 2 con observaciones y 1 solicitud de presupuesto.", 3))
        self.assertNotIn("pedido", x)

    def test_off_or_silenced_nothing_is_said(self):
        pedidos.vigila()
        pedidos.ajusta(avisa=False)
        self.llega()
        self.assertEqual(pedidos.vigila(), 0)
        pedidos.ajusta(avisa=True)
        self.assertEqual(pedidos.vigila(), 1)
        pedidos.fuera(pedidos.pendientes()[0]["id"], True)
        self.llega()
        self.assertEqual(pedidos.vigila(), 0)
        pedidos.ajusta(vuelve=LUIS[1])
        self.llega()
        self.assertEqual(pedidos.vigila(), 1)

    def test_one_round_downloads_each_mail_once_and_a_failure_in_payments_does_not_stop_it(self):
        pedidos.ronda()
        self.llega()
        with mock.patch.object(correo, "_baja", wraps=correo._baja) as baja:
            pedidos.ronda()
        self.assertEqual((baja.call_count, len(pedidos.pendientes())), (1, 1))
        self.llega()
        with mock.patch.object(cobros, "vigila", side_effect=ValueError), self.assertRaises(ValueError):
            pedidos.ronda()
        self.assertEqual(len(pedidos.pendientes()), 2)

    def test_without_an_account_the_round_does_nothing(self):
        correo.quita()
        pedidos.ronda()
        self.assertEqual(pedidos.pendientes(), [])


class LeerTests(ConPedidos):
    def test_the_points_come_out_one_by_one_and_nothing_is_written_yet(self):
        proyectos.pon("Hospital de Talca", cliente="Salud Sur", codigo="P-014")
        p = self.con_uno(leido(proyecto="hospital"))
        self.assertEqual((p["como"], p["proyecto"], p["plazo"], len(p["puntos"])), ("listo", "Hospital de Talca", "2027-01-08", 2))
        self.assertEqual(tareas._todo()["tareas"], [])
        bloques = self.pide()
        self.assertIn("- Hospital de Talca (P-014), de Salud Sur", bloques[0]["text"])
        self.assertEqual([b["type"] for b in bloques], ["text", "document"])
        self.assertNotIn("\0", bloques[0]["text"])
        self.assertNotIn("tools", self.red.pedidos[-1])
        self.assertEqual(pedidos.toca()[0]["texto"], "Las observaciones de Luis Ortega están listas: 2 puntos.")

    def test_a_word_is_read_as_text_and_what_cannot_be_seen_is_said(self):
        hoja = io.BytesIO()
        with zipfile.ZipFile(hoja, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Mover la rejilla R-7</w:t></w:r></w:p></w:body></w:document>')
        self.con_uno(leido(), adjuntos=(("Observaciones.docx", hoja.getvalue()), ("planos.dwg", b"AC1032"), ("roto.xlsx", b"nada"), ("foto.png", png(300, 300))))
        texto = self.pide()[0]["text"]
        self.assertIn("Mover la rejilla R-7", texto)
        self.assertRegex(texto, r"ADJUNTOS QUE NO PUEDES VER: planos\.dwg; roto\.xlsx\.")
        self.assertEqual(self.pide()[1]["type"], "image")

    def test_what_it_was_not_says_why(self):
        p = self.con_uno(leido(que_es="otra_cosa", por_que="Solo avisa de una reunión.", puntos=[]))
        self.assertEqual((p["como"], p["texto"]), ("no", "Solo avisa de una reunión."))

    def test_it_can_turn_out_to_be_the_other_kind(self):
        self.assertEqual(self.con_uno(pedido_de())["clase"], "presupuesto")

    def test_a_date_that_is_not_one_is_left_empty_and_a_past_one_is_warned(self):
        self.assertEqual(self.con_uno(leido(plazo="lo antes posible"))["plazo"], "")
        self.assertIn("El plazo que piden ya ha pasado.", self.con_uno(leido(plazo="2020-01-01"))["dudas"])

    def test_an_answer_that_breaks_can_be_tried_again(self):
        self.claude(dicho(leido(), "max_tokens"), dicho(leido()))
        n = self.llega()
        p = pedidos.de_correo(n)
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.assertEqual(pedidos._uno(pedidos._todo(), p["id"])["como"], "mal")
        pedidos.prepara(p["id"])
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.assertEqual(pedidos._uno(pedidos._todo(), p["id"])["como"], "listo")

    def test_discarded_while_it_was_being_read_stays_discarded(self):
        self.claude()
        suelta = threading.Event()
        n = self.llega()
        with mock.patch.object(pedidos, "_prepara", side_effect=lambda *_a: suelta.wait(5) and {"como": "listo"}):
            p = pedidos.de_correo(n)
            pedidos.fuera(p["id"])
            suelta.set()
            self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.assertEqual((pedidos._uno(pedidos._todo(), p["id"])["como"], pedidos.toca()), ("fuera", []))

    def test_turned_on_it_prepares_itself(self):
        self.claude(dicho(leido()))
        pedidos.ajusta(sola=True)
        pedidos.vigila()
        self.llega()
        pedidos.vigila()
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.assertEqual(pedidos.toca()[0]["pedido"]["como"], "listo")


class ApuntarTests(ConPedidos):
    def suyas(self):
        return [(t["texto"], t["para"], t["proyecto"]) for t in tareas._todo()["tareas"]]

    def test_her_click_writes_only_the_ones_she_left_marked(self):
        p = self.con_uno(leido())
        d = pedidos.apunta(p["id"], {"cuales": [0], "proyecto": "Hospital de Talca", "para": "2027-01-07"})
        self.assertEqual((d["como"], d["texto"]), ("hecho", "1 tarea apuntada en «Hospital de Talca»."))
        self.assertEqual(self.suyas(), [("Acotar el ducto principal", "2027-01-07", "Hospital de Talca")])
        self.assertIn("CL-03. Del correo de Luis Ortega", tareas._todo()["tareas"][0]["nota"])
        self.cae("PEDIDO_YA", pedidos.apunta, p["id"], {})
        self.assertEqual(len(self.suyas()), 1, "dos clics no lo apuntan dos veces")
        self.assertEqual(self.salida.enviados if hasattr(self.salida, "enviados") else [], [])

    def test_nothing_marked_or_a_strange_date_changes_nothing(self):
        p = self.con_uno(leido())
        self.cae("PEDIDO_VACIO", pedidos.apunta, p["id"], {"cuales": []})
        self.cae("PEDIDO_FECHA", pedidos.apunta, p["id"], {"para": "mañana"})
        self.assertEqual((self.suyas(), pedidos._uno(pedidos._todo(), p["id"])["como"]), ([], "listo"))

    def test_the_same_point_already_written_is_not_repeated(self):
        tareas.pon("Acotar el ducto principal")
        p = self.con_uno(leido())
        self.assertEqual(pedidos.apunta(p["id"], {})["texto"], "1 tarea apuntada. 1 ya estaba.")

    def test_a_request_is_one_task_with_what_is_missing_and_the_contact_if_she_wants(self):
        p = self.con_uno(pedido_de(), texto=PIDE, asunto="Cotización oficina", adjuntos=())
        self.assertFalse(p["conocido"])
        d = pedidos.apunta(p["id"], {"titulo": "Preparar presupuesto: Hidrotec", "para": "", "proyecto": "", "contacto": True})
        self.assertEqual(d["texto"], "1 tarea apuntada. Contacto guardado.")
        self.assertEqual(self.suyas(), [("Preparar presupuesto: Hidrotec", "", "")])
        self.assertIn("Falta saber: Los planos de arquitectura.", tareas._todo()["tareas"][0]["nota"])
        self.assertEqual({k: contactos.conoce(LUIS[1])[k] for k in ("nombre", "empresa")}, {"nombre": "Luis Ortega", "empresa": "Hidrotec"})

    def test_when_the_list_is_full_it_says_how_many_went_in(self):
        p = self.con_uno(leido())
        with mock.patch.object(tareas, "TOPE", 1):
            d = pedidos.apunta(p["id"], {})
        self.assertRegex(d["texto"], r"^1 tarea apuntada\. El resto no ha cabido: Hay 1 tareas")
        self.assertNotIn("[", d["texto"])


class VentanaTests(ConPedidos):
    def test_the_open_mail_offers_it_and_the_list_says_what_waits(self):
        pedidos.vigila()
        n, otro = self.llega(), self.llega("¿Nos vemos?", "Visita", adjuntos=())
        self.assertEqual(escenas.datos({"cual": "correo", "abre": n})["pedido"], {"clase": "observaciones", "como": "parece"})
        self.assertIsNone(escenas.datos({"cual": "correo", "abre": otro})["pedido"])
        pedidos.vigila()
        v = escenas.datos({"cual": "correo", "abre": n})
        self.assertEqual((v["pedido"]["como"], [p["n"] for p in v["pedidos"]]), ("asoma", [n]))

    def test_by_voice_it_is_prepared_apart_and_not_read_twice(self):
        self.claude(dicho(leido()))
        n = self.llega()
        self.assertIn("No lo apuntes tú", herramientas.por_nombre()["pedido_de_correo"].hace({"numero": n}))
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        herramientas.por_nombre()["pedido_de_correo"].hace({"numero": n})
        self.assertEqual(([x["pedido"]["como"] for x in pedidos.toca()], len(self.red.pedidos)), (["listo", "listo"], 1))
        self.assertNotIn("pedido_de_correo", encargos.PUEDE)

    def test_from_the_window(self):
        self.claude(dicho(leido()))
        p = pedidos.desde_ventana({"que": "prepara", "n": self.llega(), "carpeta": "INBOX"})
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.assertEqual(pedidos.desde_ventana({"que": "ver", "id": p["id"]})["como"], "listo")
        self.assertEqual(pedidos.desde_ventana({"que": "apunta", "id": p["id"], "cuales": [1]})["como"], "hecho")
        self.assertEqual(pedidos.desde_ventana({})["pendientes"], [])
        self.cae("PEDIDO_ORDEN", pedidos.desde_ventana, {"que": "borra"})
        self.cae("PEDIDO_NADA", pedidos.desde_ventana, {"que": "apunta", "id": "x"})

    def test_closing_liv_halfway_or_a_broken_file_is_not_a_problem(self):
        p = self.con_uno(leido())
        pedidos._cambia(p["id"], como="leyendo")
        self.assertEqual(pedidos._todo()["pedidos"][0]["como"], "asoma")
        lugar.guarda(lugar.PEDIDOS, {"pedidos": [1, {"id": "x"}], "visto": 3, "callados": "a"})
        self.assertEqual(pedidos.estado()["pendientes"], [])
