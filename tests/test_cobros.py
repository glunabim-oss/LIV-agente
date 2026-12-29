"""Los pagos que llegan por correo (nucleo/cobros.py): contra un buzon que habla IMAP, un Monday de mentira con la forma
del suyo y la red de Claude preparada. Lo que se vigila: que reconocerlos no gaste ni toque nada, que nada cambie en
Monday sin el clic, y que un correo no pueda llevar el cambio a otro sitio."""
import json
import threading

from types import SimpleNamespace
from unittest import mock

from nucleo import cobros, contactos, correo, encargos, escenas, herramientas, iniciativa, lugar, monday_guia, nube, taller

from tests import buzon as B
from tests import monday_api_falsa as M
from tests.apoyo import Red, png, respuesta
from tests.test_correo import Caso
from tests.test_monday_agentes import ConAgentes, tablero
from tests.test_programas import espera

LUIS = ("Luis Ortega", "luis@hidrotec.test")
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
COLUMNAS = [("est", "Estado Pago", "status", ("Pendiente", "Solicitado", "Pagado", "Parcial")), ("cuota", "N° Cuota", "text"), ("bruto", "Monto Bruto", "numbers"),
            ("canc", "Monto Cancelado", "numbers"), ("fecha", "Fecha de Pago", "date"), ("medio", "Medio de Pago", "status", ("Transferencia", "Cheque")),
            ("doc", "Documento", "text"), ("comp", "Comprobante", "file")]
FILAS = [("30001", "Nave Hidrotec", "g1", {"est": "Pendiente", "cuota": "1", "bruto": "1250000"}), ("30002", "Nave Hidrotec", "g1", {"est": "Pendiente", "cuota": "2", "bruto": "3750000"}),
         ("30003", "Torre Norte", "g1", {"est": "Pendiente", "cuota": "1", "bruto": "900000"}), ("30004", "Clínica Sur", "g2", {"est": "Pagado", "cuota": "1", "bruto": "640000"})]
GUIA = """# Pagos clientes
Cada fila es una cuota.
Antes de «Pagado»: Monto Cancelado, Fecha de Pago, Medio de Pago, Documento
No escribir en: Monto Bruto
"""
CUERPO = "Buenas tardes, Ana:\n\nHemos realizado la transferencia del anticipo de la nave por $ 1.250.000.\nAdjunto el comprobante.\n\nSaludos, Luis"


def leido(**mas):
    return {"es_cobro": True, "por_que": "", "importe": "1250000", "moneda": "CLP", "fecha": "2026-12-23", "quien_paga": "Hidrotec SpA", "medio": "Transferencia", "referencia": "OP-7781", "porcentaje": "",
            "adjunto": 1, "cuota": "30001", "otras": [], "columna_archivo": "comp",
            "cambios": [{"columna": "canc", "valor": "1250000"}, {"columna": "fecha", "valor": "2026-12-23"}, {"columna": "medio", "valor": "Transferencia"},
                        {"columna": "doc", "valor": "OP-7781"}, {"columna": "est", "valor": "Pagado"}],
            "dudas": [], "despues": "Falta el reparto en Liquidación interna.", **mas}


def dicho(razon="end_turn", **mas):
    return respuesta([{"type": "text", "text": json.dumps(leido(**mas), ensure_ascii=False)}], razon)


class ConPagos(Caso, ConAgentes):
    def setUp(self):
        ConAgentes.setUp(self)
        self.s = B.Servidores(self)
        self.buzon, self.salida = self.s.buzon, self.s.salida
        for donde, nombre, valor in ((correo, "_abre_imap", self.s.abre_imap), (correo, "_abre_smtp", self.s.abre_smtp), (iniciativa, "_con_otra_cosa", lambda _a: False)):
            parche = mock.patch.object(donde, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        parche = mock.patch.dict(M.COLORES, {"Solicitado": "#579bfc", "Parcial": "#fdab3d", "Transferencia": "#579bfc", "Cheque": "#a25ddc"})
        parche.start()
        self.addCleanup(parche.stop)
        self.api.enteros["301"] = M.un_tablero("Pagos clientes", COLUMNAS, [("g1", "Pendientes", "#579bfc"), ("g2", "Recibidos", "#00c875")], FILAS)
        mapa = lugar.lee(lugar.MONDAY, {})
        suyas = [{"id": i, "titulo": t, "tipo": k, **({"estados": [{"n": e, "hecho": e == "Pagado"} for e in r[0]]} if r else {})} for i, t, k, *r in COLUMNAS]
        mapa["tableros"] += [tablero("301", "Pagos clientes", columnas=suyas), tablero("302", "Pagos a proveedores", columnas=suyas), tablero("303", "Gastos fijos", columnas=suyas)]
        lugar.guarda(lugar.MONDAY, mapa)
        self.cuenta()
        self.addCleanup(lambda: espera(lambda: not cobros._VIVOS))
        self.red = None

    def claude(self, *respuestas):
        self.red = Red(*respuestas)
        encargos._PRINCIPAL[0] = lambda: SimpleNamespace(_cliente=self.red.cliente(), fondo="claude-opus-5-6")

    def llega(self, texto=CUERPO, asunto="Pago anticipo nave", de=LUIS, adjuntos=(("comprobante.pdf", PDF),), **mas):
        return self.buzon.pon(B.correo(de, asunto, texto, adjuntos=adjuntos, **mas))

    def con_uno(self, *respuestas, **llega):
        """Un comprobante recien llegado y ya leido."""
        self.claude(*(respuestas or (dicho(),)))
        cobros.vigila()
        self.llega(**llega)
        self.assertEqual(cobros.vigila(), 1)
        cual = cobros.toca()[0]["cobro"]["id"]
        cobros.prepara(cual)
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        return cobros.vista_de(cobros._uno(cobros._todo(), cual))

    def fila(self, ident="30001"):
        return next(x for x in self.api.enteros["301"]["items"] if x["id"] == ident)["celdas"]

    def cambiado(self):
        return [p for p in self.api.puesto if p[0] != "nada"] + self.api.subido


class ReconocerTests(ConPagos):
    def huele(self, texto, asunto="Hola", adjuntos=(), **mas):
        return cobros.parece(correo._mensaje(B.correo(LUIS, asunto, texto, adjuntos=adjuntos, **mas)))

    def test_receipts_are_recognised_by_what_they_say_or_what_they_bring(self):
        for texto, asunto, adjuntos in (
                (CUERPO, "Pago", (("doc.pdf", PDF),)), ("Has recibido una transferencia por $ 640.000 de HIDROTEC SPA.", "Aviso de transferencia", ()),
                ("Buenas tardes, te dejo esto.", "Obra", (("Comprobante_transferencia.png", png(200, 200)),)),
                ("Les transferimos el saldo de la factura 118: 900.000 pesos.", "Factura 118", ()), ("La cuota ya está pagada, va el voucher", "Cuota 2", (("foto.png", png(300, 300)),))):
            self.assertTrue(self.huele(texto, asunto, adjuntos), texto)

    def test_what_is_not_money_that_comes_in_does_not_bother(self):
        for texto, asunto, adjuntos, mas in (
                ("Te envío la cotización por $ 1.250.000.", "Cotización", (("cotizacion.pdf", PDF),), {}), ("¿Nos vemos mañana en la obra?", "Visita", (), {}),
                ("Gracias por tu compra. Comprobante de pago: $ 9.990", "Tu recibo de Tienda", (), {"cabeceras": {"List-Unsubscribe": "<mailto:x@y.test>"}}),
                ("Tienes una factura pendiente de $ 45.000 que vence el 5 de enero.", "Recordatorio de pago", (("factura.pdf", PDF),), {}),
                ("Perfecto, gracias.\n\nEl lun, 21 dic 2026 a las 10:00, Ana Ruiz <ana@prueba.test> escribió:\n> Adjunto el comprobante de la transferencia por $ 1.250.000", "Re: pago", (), {})):
            self.assertFalse(self.huele(texto, asunto, adjuntos, **mas), texto)

    def test_watching_starts_today_costs_nothing_and_leaves_the_mailbox_as_it_was(self):
        self.claude()
        viejo = self.llega()
        self.assertEqual(cobros.vigila(), 0, "los que ya estaban los conoce la persona")
        self.llega("¿Nos vemos mañana?", "Visita", adjuntos=())
        nuevo = self.llega()
        self.assertEqual(cobros.vigila(), 1)
        x, = cobros.toca()
        self.assertEqual((x["clase"], x["cobro"]["n"], x["cobro"]["como"], x["cobro"]["quien"]), ("cobro", nuevo, "asoma", "Luis Ortega"))
        self.assertIn("parece un comprobante de pago, de Luis Ortega", x["texto"])
        self.assertEqual((cobros.vigila(), cobros.toca()), (0, []), "cada uno, una vez")
        self.assertEqual(self.red.pedidos, [])
        self.assertEqual(self.buzon.marcas_de()[viejo], set())
        self.assertEqual(self.buzon.marcas_de()[nuevo], set(), "sigue sin leer")
        self.assertEqual(self.cambiado(), [])

    def test_without_a_board_or_turned_off_or_from_a_silenced_sender_nothing_is_said(self):
        cobros.vigila()
        cobros.ajusta(avisa=False)
        self.llega()
        self.assertEqual(cobros.vigila(), 0)
        self.assertEqual(self.buzon.pidio("FETCH 1 "), [])
        cobros.ajusta(avisa=True)
        self.assertEqual(cobros.vigila(), 1)
        cobros.fuera(cobros._todo()["cobros"][0]["id"], calla=True)
        self.llega()
        self.assertEqual(cobros.vigila(), 0)
        with mock.patch.object(cobros, "tablero", return_value=None):
            self.llega(de=("Marta Gil", "marta@acme.test"))
            self.assertEqual(cobros.vigila(), 0)

    def test_what_the_person_sends_to_herself_is_not_a_payment(self):
        cobros.vigila()
        self.llega(de=("Ana Ruiz", "ana@prueba.test"))
        self.assertEqual(cobros.vigila(), 0)

    def test_it_waits_for_the_end_of_a_meeting_unless_she_asked(self):
        with mock.patch.object(iniciativa, "_con_otra_cosa", lambda _a: True):
            cobros.vigila()
            self.llega()
            cobros.vigila()
            self.assertEqual(cobros.toca(), [])
        self.assertEqual(len(cobros.toca()), 1)

    def test_the_board_is_the_clients_one_and_she_can_choose_another(self):
        self.assertEqual(cobros.tablero()["id"], "301")
        e = cobros.estado()
        self.assertEqual([t["id"] for t in e["tableros"]][:1], ["301"])
        self.assertNotIn("101", [t["id"] for t in e["tableros"]], "sin estado «Pagado» no vale")
        cobros.ajusta(tablero="303")
        self.assertEqual(cobros.tablero()["id"], "303")
        self.cae("COBRO_TABLERO", lambda: cobros.ajusta(tablero="102"))


class PrepararTests(ConPagos):
    def test_the_card_says_what_would_change_and_monday_is_untouched(self):
        monday_guia.pon("guia.md", GUIA.encode())
        contactos.pon("Luis Ortega", LUIS[1])
        c = self.con_uno()
        self.assertEqual((c["como"], c["cuota"]["nombre"], c["archivo"]["nombre"], c["faltas"], c["dudas"]), ("listo", "Nave Hidrotec", "comprobante.pdf", [], []))
        self.assertIn("Monto Bruto: 1250000", c["cuota"]["senas"])
        self.assertEqual([(x["n"], x["antes"], x["valor"]) for x in c["cambios"]][-1], ("Estado Pago", "Pendiente", "Pagado"))
        self.assertEqual(self.cambiado(), [])
        aviso, = cobros.toca()
        self.assertIn("listo para registrarlo", aviso["texto"])
        self.assertGreater(c["usd"], 0)
        self.assertEqual(nube.gasto()["usd"], round(c["usd"], 6))

    def test_what_goes_to_claude_is_one_question_without_tools(self):
        monday_guia.pon("guia.md", GUIA.encode())
        self.con_uno()
        pedido, = self.red.pedidos
        self.assertNotIn("tools", pedido)
        self.assertEqual(pedido["output_config"]["format"]["type"], "json_schema")
        texto, papel = pedido["messages"][0]["content"]
        self.assertEqual((papel["type"], papel["source"]["media_type"]), ("document", "application/pdf"))
        self.assertIn("Antes de «Pagado»", texto["text"])
        self.assertIn("transferencia del anticipo", texto["text"])
        self.assertIn('"30003"', texto["text"])
        self.assertNotIn("30004", texto["text"], "las pagadas no se le ofrecen")
        bruto = next(x for x in json.loads(texto["text"].split("Sus columnas:\n")[1].split("\n")[0]) if x["id"] == "bruto")
        self.assertTrue(bruto["no se escribe"])

    def test_what_does_not_fit_gets_one_second_chance_and_then_is_shown(self):
        monday_guia.pon("guia.md", GUIA.encode())
        sin_doc = [x for x in leido()["cambios"] if x["columna"] != "doc"]
        c = self.con_uno(dicho(cambios=sin_doc), dicho())
        self.assertEqual((c["como"], c["faltas"], len(self.red.pedidos)), ("listo", [], 2))
        self.assertIn("Documento", self.red.pedidos[1]["messages"][-1]["content"])

    def test_if_it_still_does_not_fit_she_sees_it(self):
        monday_guia.pon("guia.md", GUIA.encode())
        sin_doc = [x for x in leido()["cambios"] if x["columna"] != "doc"]
        c = self.con_uno(dicho(cambios=sin_doc), dicho(cambios=sin_doc))
        self.assertEqual(c["como"], "listo")
        self.assertIn("Documento", c["faltas"][0])

    def test_a_row_out_of_the_pending_ones_or_a_strange_column_is_never_proposed(self):
        for cuota in ("30004", "10001", "20001", "lo que sea"):
            with self.subTest(cuota):
                c = self.con_uno(*[dicho(cuota=cuota, cambios=[*leido()["cambios"], {"columna": "comp", "valor": "x"}, {"columna": "otra", "valor": "x"}, {"columna": "est", "valor": "Regalado"}])] * 2)
                self.assertEqual((c["como"], c["cuota"]), ("falta", None))
                self.assertEqual({x["id"] for x in c["cambios"]}, {"canc", "fecha", "medio", "doc", "est"})
                self.assertEqual(next(x for x in c["cambios"] if x["id"] == "est")["valor"], "Pagado")
                self.assertEqual({x["id"] for x in c["otras"]}, {"30001", "30002", "30003"})

    def test_the_program_sees_what_does_not_match_without_trusting_what_was_read(self):
        c = self.con_uno(dicho(importe="999000", dudas=["Revisa la cuota."]))
        self.assertEqual(c["dudas"], ["El importe del comprobante no coincide con ninguna cifra de esa cuota.", "Quien manda el correo no está en tus contactos.", "Revisa la cuota."])
        c = self.con_uno(dicho(importe="640.000", cuota="", otras=["30003"]))
        self.assertIn("Ya hay una cuota pagada por ese importe: «Clínica Sur». Puede que esté registrado.", c["dudas"])
        self.assertEqual((c["otras"][0]["id"], c["podrian"]), ("30003", 1))

    def test_what_is_not_a_payment_says_why_and_offers_nothing(self):
        c = self.con_uno(dicho(es_cobro=False, por_que="Es una factura por pagar."))
        self.assertEqual((c["como"], c["texto"]), ("no", "Es una factura por pagar."))
        self.assertIn("No es un pago: Es una factura", cobros.toca()[0]["texto"])
        self.assertEqual(list(lugar.COBROS_HOJAS.glob("*")) if lugar.COBROS_HOJAS.exists() else [], [])

    def test_an_answer_cut_or_refused_is_said_and_can_be_tried_again(self):
        c = self.con_uno(dicho("max_tokens"), dicho())
        self.assertEqual(c["como"], "mal")
        self.assertIn("volver a probar", c["texto"])
        self.assertGreater(c["usd"], 0, "lo gastado se cuenta")
        cobros.prepara(c["id"])
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual(cobros._uno(cobros._todo(), c["id"])["como"], "listo")

    def test_if_she_turned_it_on_it_prepares_itself_and_keeps_quiet_about_what_is_not(self):
        self.claude(dicho(es_cobro=False, por_que="Es publicidad."), dicho())
        cobros.ajusta(sola=True)
        cobros.vigila()
        self.llega()
        cobros.vigila()
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual(cobros.toca(), [])
        self.llega()
        cobros.vigila()
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual(cobros.toca()[0]["cobro"]["como"], "listo")

    def test_discarded_while_it_was_being_read_stays_discarded(self):
        self.claude()
        cobros.vigila()
        self.llega()
        cobros.vigila()
        cobros.toca()
        cual, suelta = cobros._todo()["cobros"][0]["id"], threading.Event()
        with mock.patch.object(cobros, "_prepara", side_effect=lambda *_a: suelta.wait(5) and {"como": "listo"}):
            cobros.prepara(cual)
            cobros.fuera(cual)
            suelta.set()
            self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual((cobros._uno(cobros._todo(), cual)["como"], cobros.toca()), ("fuera", []))

    def test_the_monthly_limit_stops_it(self):
        self.claude(dicho())
        lugar.ajusta(tope_mes=1)
        nube.apunta(2)
        cobros.vigila()
        self.llega()
        cobros.vigila()
        cobros.prepara(cobros._todo()["cobros"][0]["id"])
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        c = cobros._todo()["cobros"][0]
        self.assertEqual((c["como"], self.red.pedidos), ("mal", []))
        self.assertIn("tope", c["texto"])


class HacerloTests(ConPagos):
    def test_her_click_uploads_the_receipt_and_fills_the_row(self):
        c = self.con_uno()
        d = cobros.hazlo(c["id"])
        self.assertEqual(d["como"], "hecho")
        self.assertEqual({k: self.fila()[k] for k in ("est", "canc", "fecha", "medio", "doc", "comp")},
                         {"est": "Pagado", "canc": "1250000", "fecha": "2026-12-23", "medio": "Transferencia", "doc": "OP-7781", "comp": ["comprobante.pdf"]})
        self.assertEqual(self.api.subido[0][4], PDF)
        self.assertIn("Subido «comprobante.pdf»", d["texto"])
        self.assertEqual(d["despues"], "Falta el reparto en Liquidación interna.")
        self.cae("COBRO_YA", cobros.hazlo, c["id"])
        self.assertEqual(len(self.api.subido), 1, "dos clics no lo suben dos veces")
        self.assertEqual(list(lugar.COBROS_HOJAS.glob("*")), [])

    def test_she_can_correct_a_value_or_leave_a_column_alone(self):
        c = self.con_uno()
        cobros.hazlo(c["id"], {"est": "Parcial", "canc": "600000", "doc": "", "bruto": "1", "comp": "x"})
        self.assertEqual((self.fila()["est"], self.fila()["canc"], self.fila().get("doc"), self.fila()["bruto"]), ("Parcial", "600000", None, "1250000"))

    def test_a_wrong_value_is_said_and_nothing_is_done(self):
        c = self.con_uno()
        self.cae("MONDAY_NUMERO", cobros.hazlo, c["id"], {"canc": "mucho"})
        self.assertEqual((self.cambiado(), cobros._uno(cobros._todo(), c["id"])["como"]), ([], "listo"))

    def test_if_the_row_changed_since_then_it_is_shown_again_first(self):
        c = self.con_uno()
        self.fila()["est"] = "Solicitado"
        self.cae("COBRO_CAMBIO", cobros.hazlo, c["id"])
        self.assertEqual(self.cambiado(), [])
        nuevo = cobros._uno(cobros._todo(), c["id"])
        self.assertEqual(nuevo["cambios"][-1]["antes"], "Solicitado")
        self.assertEqual(cobros.hazlo(c["id"])["como"], "hecho")

    def test_breaking_the_guide_by_hand_takes_a_second_click(self):
        monday_guia.pon("guia.md", GUIA.encode())
        c = self.con_uno()
        self.cae("COBRO_GUIA", cobros.hazlo, c["id"], {"doc": ""})
        self.assertEqual(self.cambiado(), [])
        self.assertIn("Documento", cobros._uno(cobros._todo(), c["id"])["faltas"][0])

    def test_she_says_which_one_it_is(self):
        c = self.con_uno(dicho(cuota="", otras=["30002", "30001"]))
        self.assertEqual([x["id"] for x in c["otras"]][:2], ["30002", "30001"])
        self.cae("COBRO_YA", cobros.hazlo, c["id"])
        self.cae("COBRO_CUOTA", cobros.elige, c["id"], "30004")
        d = cobros.elige(c["id"], "30002")
        self.assertEqual((d["como"], d["cuota"]["id"], d["dudas"][0]), ("listo", "30002", "El importe del comprobante no coincide con ninguna cifra de esa cuota."))
        d = cobros.elige(c["id"], "30001", {"doc": "F-118"})
        self.assertNotIn("El importe del comprobante no coincide con ninguna cifra de esa cuota.", d["dudas"])
        cobros.hazlo(c["id"], {"doc": "F-118"})
        self.assertEqual((self.fila()["doc"], self.fila("30002")["est"]), ("F-118", "Pendiente"))

    def test_if_monday_fails_halfway_it_says_so_and_does_not_offer_to_repeat(self):
        c = self.con_uno()
        self.api.falla["Estado"] = (200, "INTERNAL", "boom")
        d = cobros.hazlo(c["id"])
        self.assertEqual(d["como"], "medias")
        for trozo in ("Monday ha contestado con un error: «boom». En Monday falta algo:", "«Monto Cancelado» pone «vacío»", "«Estado Pago» pone «Pendiente»"):
            self.assertIn(trozo, d["texto"])
        self.assertNotIn("comprobante", d["texto"], "ese sí está")
        self.cae("COBRO_YA", cobros.hazlo, c["id"])

    def test_closing_liv_halfway_is_not_forgotten(self):
        c = self.con_uno()
        for como, queda in (("haciendo", "medias"), ("leyendo", "asoma")):
            cobros._cambia(c["id"], como=como)
            self.assertEqual(cobros._todo()["cobros"][0]["como"], queda)

    def test_a_receipt_registered_twice_is_warned(self):
        c = self.con_uno()
        cobros.hazlo(c["id"])
        d = self.con_uno(dicho(cuota="30002"))
        self.assertTrue(any(x.startswith("Ese mismo comprobante ya lo registraste") for x in d["dudas"]), d["dudas"])

    def test_a_payment_without_papers_changes_only_the_row(self):
        c = self.con_uno(dicho(adjunto=0), texto="Has recibido una transferencia por $ 1.250.000 de HIDROTEC SPA.", asunto="Aviso de transferencia", adjuntos=())
        self.assertIsNone(c["archivo"])
        cobros.hazlo(c["id"])
        self.assertEqual((self.fila()["est"], self.api.subido), ("Pagado", []))


class CapturaTests(ConPagos):
    """El pago que llega por WhatsApp: la persona pega la captura."""
    def manda(self, *respuestas, dicho_="", fotos=1):
        self.claude(*(respuestas or (dicho(),)))
        for i in range(fotos):
            taller.pon(png(300, 200 + i), f"captura {i + 1}")
        c = cobros.desde_ventana({"que": "prepara", "captura": True, "dicho": dicho_})
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        return cobros.vista_de(cobros._uno(cobros._todo(), c["id"]))

    def test_it_ends_in_the_same_card_and_the_same_row(self):
        c = self.manda(dicho_="es el anticipo de la nave", fotos=2)
        self.assertEqual((c["como"], c["quien"], c["n"], c["cuota"]["id"], c["archivo"]["nombre"]), ("listo", "Hidrotec SpA", 0, "30001", "captura 1.png"))
        self.assertNotIn("Quien manda el correo no está en tus contactos.", c["dudas"])
        bloques = self.red.pedidos[0]["messages"][0]["content"]
        self.assertEqual([b["type"] for b in bloques], ["text", "image", "image"])
        self.assertIn("La persona dice de ellas: «es el anticipo de la nave»", bloques[0]["text"])
        self.assertIn("en una captura", cobros.toca()[0]["nota"])
        self.assertEqual(self.cambiado(), [])
        self.assertEqual(cobros.hazlo(c["id"])["como"], "hecho")
        self.assertEqual((self.fila()["est"], self.fila()["comp"]), ("Pagado", ["captura 1.png"]))

    def test_the_same_capture_twice_is_the_same_payment(self):
        c = self.manda()
        cobros.hazlo(c["id"])
        taller.pon(png(300, 200), "otra vez")
        self.assertEqual(cobros.desde_ventana({"que": "prepara", "captura": True})["como"], "hecho")
        self.assertEqual(len(self.red.pedidos), 1)

    def test_without_a_board_the_captures_stay_put(self):
        taller.pon(png(300, 200), "x")
        with mock.patch.object(cobros, "tablero", return_value=None):
            self.cae("COBRO_TABLERO", cobros.desde_ventana, {"que": "prepara", "captura": True})
        self.assertEqual(len(taller.puestas()), 1)
        taller.quita()
        self.cae("COBRO_CAPTURA", cobros.desde_ventana, {"que": "prepara", "captura": True})

    def test_after_closing_liv_it_asks_to_paste_it_again(self):
        c = self.manda(dicho("max_tokens"))
        cobros._CAPTURAS.clear()
        cobros.prepara(c["id"])
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertIn("Vuelve a pegarlas", cobros._uno(cobros._todo(), c["id"])["texto"])

    def test_by_voice_it_takes_the_last_ones_she_sent(self):
        self.claude(dicho())
        taller.pon(png(300, 200), "x")
        taller.toma()
        self.assertIn("No lo registres tú", herramientas.por_nombre()["registrar_pago"].hace({"dicho": "pago de la nave"}))
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual(cobros.toca()[0]["cobro"]["como"], "listo")

    def con_tanto(self, puesto):
        """El tablero con la columna del porcentaje acordado, y lo que tiene la primera cuota."""
        self.api.enteros["301"] = M.un_tablero("Pagos clientes", [*COLUMNAS, ("tanto", "% Pactado", "numbers")], [("g1", "Pendientes", "#579bfc"), ("g2", "Recibidos", "#00c875")],
                                               [(i, n, g, {**v, **({"tanto": puesto} if puesto and i == "30001" else {})}) for i, n, g, v in FILAS])

    def test_the_percentage_of_the_chat_fills_an_empty_one_but_never_changes_one(self):
        pone = [*leido()["cambios"], {"columna": "tanto", "valor": "40"}]
        self.con_tanto("")
        c = self.manda(dicho(porcentaje="40", importe="500000", cambios=pone))
        self.assertEqual(next(x["valor"] for x in c["cambios"] if x["id"] == "tanto"), "40")
        self.assertFalse([x for x in c["dudas"] if "importe" in x], "500.000 es el 40 % de 1.250.000")
        self.con_tanto("50")
        c = self.manda(dicho(porcentaje="40", importe="500000", cambios=pone), fotos=3)
        self.assertNotIn("tanto", [x["id"] for x in c["cambios"]])
        self.assertIn("Hablan del 40 % y en Monday «% Pactado» de esa cuota es 50 %. No lo cambio: si está mal, corrígelo tú allí.", c["dudas"])
        cobros.hazlo(c["id"], {"tanto": "40"})
        self.assertEqual(self.fila()["tanto"], "50")


class VentanaTests(ConPagos):
    def test_the_open_mail_offers_it_and_the_list_says_what_waits(self):
        cobros.vigila()
        n, otro = self.llega(), self.llega("¿Nos vemos mañana?", "Visita", adjuntos=())
        self.assertEqual(escenas.datos({"cual": "correo", "abre": n})["pago"], {"como": "parece"})
        self.assertIsNone(escenas.datos({"cual": "correo", "abre": otro})["pago"])
        cobros.vigila()
        v = escenas.datos({"cual": "correo", "abre": n})
        self.assertEqual((v["pago"]["como"], [c["n"] for c in v["pagos"]]), ("asoma", [n]))

    def test_an_old_mail_can_be_prepared_by_asking(self):
        self.claude(dicho())
        n = self.llega()
        dice = herramientas.por_nombre()["registrar_pago"].hace({"numero": n})
        self.assertIn("No lo registres tú", dice)
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual(cobros.toca()[0]["cobro"]["como"], "listo")
        herramientas.por_nombre()["registrar_pago"].hace({"numero": n})
        self.assertEqual((cobros.toca()[0]["cobro"]["como"], len(self.red.pedidos)), ("listo", 1), "no se lee dos veces")

    def test_from_the_window(self):
        self.claude(dicho())
        n = self.llega()
        c = cobros.desde_ventana({"que": "prepara", "n": n, "carpeta": "INBOX"})
        self.assertEqual(c["como"], "leyendo")
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        self.assertEqual(cobros.desde_ventana({"que": "ver", "id": c["id"]})["como"], "listo")
        self.assertEqual([x["id"] for x in cobros.desde_ventana({"que": "fuera", "id": c["id"], "calla": True})["pendientes"]], [])
        self.assertEqual(cobros.estado()["callados"], [LUIS[1]])
        self.assertEqual(cobros.desde_ventana({"que": "cambia", "vuelve": LUIS[1], "sola": True})["sola"], True)
        self.cae("COBRO_ORDEN", cobros.desde_ventana, {"que": "borra"})
        self.cae("COBRO_NADA", cobros.desde_ventana, {"que": "hazlo", "id": "x"})

    def test_a_job_nobody_watches_cannot_use_it(self):
        self.assertNotIn("registrar_pago", encargos.PUEDE)

    def test_numbers_as_people_write_them(self):
        for dicho_, vale in (("1.250.000", 1250000), ("$ 1.250.000", 1250000), ("1250000", 1250000), ("12.50", 12.5), ("1.250,75", 1250.75), ("1,250.75", 1250.75), ("12,5", 12.5), ("", None),
                             ("ninguno", None)):
            self.assertEqual(cobros._numero(dicho_), vale, dicho_)
