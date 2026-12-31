"""Cada correo sale una vez: apuntado antes, y si se corta, buscado despues y nunca repetido solo.

El servidor es el de mentira de siempre (`buzon.py`), que aqui se corta en cada momento posible: antes de recibir el correo, con
el correo aceptado y con el correo perdido. LIV no puede distinguir los dos ultimos, y no tiene que fingir que si.
"""
import base64
import json
import re
import threading
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agenda, almacen, control, correo, declara, despacho, ejecuta_correo, en_palabras, herramientas, historial, lugar, montaje, operaciones as op, proyectos, vinculos
from nucleo.errores import Fallo
from tests import buzon as B
from tests.apoyo import png
from tests.test_correo import CLAVE, Caso, ConObras

A_LUIS = {"para": "luis@prueba.test", "asunto": "Mediciones", "texto": "Ahí van las mediciones."}


class Correos(Caso):
    direccion = "ana@prueba.test"                 # en esta cuenta la copia de «Enviados» la deja LIV, como en Hostinger

    def setUp(self):
        super().setUp()
        parche = mock.patch.object(ejecuta_correo, "ESPERAS", (0.0,))
        parche.start()
        self.addCleanup(parche.stop)
        self.buzon.usuario = self.salida.usuario = self.direccion
        correo.pon(self.direccion, CLAVE, "Ana Ruiz", *(() if self.direccion.endswith("gmail.com") else ("imap.prueba.test", "smtp.prueba.test")))

    def pide(self, **mas):
        """Como lo hace LIV: tarjeta, clic y envio."""
        args = {**A_LUIS, **mas}
        return ejecuta_correo.envia(args, ejecuta_correo.propone(args))

    def duda(self, que="acepta"):
        self.salida.corta_tras = que
        dicho = self.falla("CORREO_DUDA", self.pide)
        self.salida.corta_tras = ""
        return dicho

    def una(self):
        return almacen.lista(1)[0]

    def contesta(self, de=("Luis", "luis@prueba.test"), **senas):
        sena = almacen.evidencia(self.una().op.id)["sena"]
        return self.buzon.pon(B.correo(de, "Re: Mediciones", "Recibido.", para=("Ana", "ana@prueba.test"), cabeceras={"In-Reply-To": sena, **senas}))


class SaleTests(Correos):
    def test_a_mail_is_written_down_before_it_goes_and_closed_when_the_server_takes_it(self):
        visto, de_verdad = [], correo.entrega

        def entrega(*a):
            visto.append(self.una().op.estado)
            return de_verdad(*a)
        with mock.patch.object(correo, "entrega", entrega):
            self.assertEqual(self.pide(), "Enviado a luis@prueba.test. Queda copia en «Enviados».")
        o = self.una().op
        self.assertEqual((visto, o.estado, en_palabras.como_quedo(o)), (["enviando"], "completada", "Salió: tu servidor de correo lo aceptó."))
        self.assertIsNone(almacen.evidencia(o.id))
        self.assertEqual(len(self.salida.enviados), 1)

    def test_the_history_keeps_neither_the_text_nor_who_it_was_for(self):
        self.pide(cc="maria@prueba.test", texto="El precio es SECRETO.")
        self.duda()
        crudo = lugar.OPERACIONES.read_bytes() + b"".join(p.read_bytes() for p in lugar.OPERACIONES.parent.glob(lugar.OPERACIONES.name + "-*"))
        for nada in (b"SECRETO", b"luis@prueba", b"maria@prueba", b"ana@prueba", b"mediciones."):
            self.assertNotIn(nada, crudo)
        todo = json.dumps([f.tarjeta for f in almacen.lista(9)], ensure_ascii=False)
        self.assertIn("Enviar un correo a 2 personas", todo)

    def test_what_cannot_be_written_down_does_not_go(self):
        with mock.patch.object(almacen, "nueva", side_effect=Fallo("sin sitio", "ALMACEN_DISCO", 507)):
            self.assertIn("No he enviado nada", self.falla("CORREO_SIN_ANOTAR", self.pide))
        with mock.patch.object(almacen, "cambia", side_effect=Fallo("sin sitio", "ALMACEN_DISCO", 507)):
            self.falla("CORREO_SIN_ANOTAR", self.pide)
        self.assertEqual(self.salida.enviados, [])

    def test_without_the_piece_that_writes_it_down_nothing_goes(self):
        self.addCleanup(montaje.monta)
        correo.pon_salida(None)
        self.falla("CORREO_SIN_CONTROL", correo.envia, *A_LUIS.values())
        self.assertEqual(self.salida.enviados, [])

    def test_it_needs_the_click(self):
        self.falla("CORREO_PERMISO", ejecuta_correo.envia, A_LUIS)
        self.assertEqual(self.salida.enviados, [])

    def test_when_some_are_refused_it_went_but_not_to_all(self):
        dicho = self.pide(para="luis@prueba.test, nadie@rechaza.test")
        self.assertIn("El servidor NO ha admitido a: nadie@rechaza.test", dicho)
        o = self.una().op
        self.assertEqual((o.estado, en_palabras.como_quedo(o)), ("parcial", "Salió, pero no para todos: el servidor no admitió una dirección."))

    def test_the_invitations_and_what_the_person_writes_go_the_same_way(self):
        correo.escribe({"para": "luis@prueba.test", "asunto": "Hola", "texto": "A mano."})
        self.assertTrue(self.una().tarjeta["mano"])
        correo.envia_cita("luis@prueba.test", "Reunión", "El lunes.", "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", "REQUEST")
        self.assertEqual(self.una().tarjeta["que"], "Enviar una invitación a una persona")
        self.assertEqual([f.op.estado for f in almacen.lista(9)], ["completada"] * 2)

    def test_a_draft_is_not_a_sending(self):
        correo.borrador(*A_LUIS.values())
        self.assertEqual(almacen.lista(9), [])


class SeVeTests(unittest.TestCase):
    def test_asking_to_prepare_a_mail_shows_it_and_drafts_are_only_when_named(self):
        """Lo que se le dice al modelo: con «preparame» se iba a borradores y la persona no veia nada."""
        manos = herramientas.por_nombre()
        for palabra in ("prepárame", "redáctame", "déjame escrito", "en esta misma conversación"):
            self.assertIn(palabra, manos["enviar_correo"].para)
        self.assertNotIn("prepárame", manos["guardar_borrador"].para)
        self.assertIn("solo si dice «borradores»", manos["guardar_borrador"].para)
        for cual, es in (("", True), ("por aprobar", True), ("el preparado", True), ("entrada", False), ("borradores", False), ("enviados", False), ("12", False)):
            self.assertEqual(herramientas.el_por_aprobar({"panel": "correo", "cual": cual}), es, cual)
        self.assertFalse(herramientas.el_por_aprobar({"panel": "agenda"}))


class CortesTests(Correos):
    def test_a_cut_before_the_text_is_known_not_to_have_gone_and_can_be_sent_again(self):
        for orden in ("MAIL", "RCPT", "DATA"):
            self.salida.corta_en = orden
            self.assertIn("No ha salido", self.falla("CORREO_CORTADO", self.pide))
            self.assertEqual((self.una().op.estado, en_palabras.como_quedo(self.una().op)), ("fallida", "No salió: se cortó la conexión antes de entregarlo."), orden)
        self.salida.corta_en = ""
        self.assertFalse(historial.por_aclarar())
        self.assertNotIn("OJO", ejecuta_correo.propone(A_LUIS).detalle)
        self.pide()
        self.assertEqual(len(self.salida.enviados), 1)

    def test_a_cut_after_the_text_is_not_known_and_taken_or_lost_look_the_same(self):
        for que, salieron in (("acepta", 1), ("pierde", 1)):
            with self.subTest(que):
                self.salida.corta_tras = que
                dicho = self.falla("CORREO_DUDA", self.pide, asunto=que)
                self.salida.corta_tras = ""
                self.assertIn("NO SÉ si el correo ha salido", dicho)
                self.assertIn("No lo repitas", dicho)
                self.assertEqual((self.una().op.estado, len(self.salida.enviados)), ("incierta", salieron))

    def test_not_being_in_sent_is_not_said_to_prove_anything(self):
        """En una cuenta donde la copia la deja LIV, un correo que salio y se corto NUNCA aparece en Enviados."""
        dicho = self.duda()
        self.assertIn("no prueba nada", dicho)
        self.assertNotIn("Mira en «Enviados»", dicho)
        self.assertEqual(self.buzon.carpetas["Enviados"], [])

    def test_the_same_one_does_not_go_again_until_it_is_known_and_the_others_do(self):
        self.duda()
        for otra_vez in (lambda: ejecuta_correo.propone(A_LUIS), lambda: ejecuta_correo.propone({**A_LUIS, "texto": "Otro texto, el mismo correo.", "asunto": "RE: mediciones"}),
                         lambda: correo.escribe(dict(A_LUIS))):
            self.falla("CORREO_SIN_ACLARAR", otra_vez)
        self.assertEqual(len(self.salida.enviados), 1)
        self.pide(asunto="Otro tema")
        self.pide(para="maria@prueba.test")
        self.assertEqual(len(self.salida.enviados), 3)

    def test_what_the_window_reads_is_for_the_person(self):
        self.salida.corta_tras = "acepta"
        dicho = self.falla("CORREO_DUDA", correo.escribe, dict(A_LUIS))
        self.assertIn("No sé si el correo ha salido", dicho)
        self.assertNotIn("cambios_en_planos", dicho)

    def test_the_person_says_how_it_ended(self):
        for como, dice, ojo in (("se_hizo", "La persona dice que salió.", True), ("no_se_hizo", "La persona dice que no salió.", False)):
            self.salida.corta_tras = "acepta"
            self.falla("CORREO_DUDA", self.pide, asunto=como)
            self.salida.corta_tras = ""
            declara.cierra(control.busca(self.una().op.id), como)
            self.assertEqual((self.una().op.estado, en_palabras.como_quedo(self.una().op)), ("resuelta_por_ti", dice))
            self.assertEqual("OJO: este mismo correo ya lo mandé" in ejecuta_correo.propone({**A_LUIS, "asunto": como}).detalle, ojo, como)

    def test_the_tool_that_writes_down_what_the_person_says_works_for_a_mail(self):
        self.duda()
        args = {"dibujo": "medic", "resuelve": "se_hizo"}
        propuesta = declara.propone(args)
        self.assertEqual(declara.claro(propuesta)["donde"], "Tu servidor de correo · Mediciones")
        self.assertIn("Apuntado", declara.cambios(args, propuesta))
        self.assertIn("«Mediciones» (correo)", historial.cuenta({"programa": "correo"}))

    def test_if_liv_closes_while_sending_it_is_not_known_and_it_can_still_be_found(self):
        with mock.patch.object(correo, "entrega", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.pide()
        self.assertEqual(self.una().op.estado, "incierta")
        with mock.patch.object(almacen.op, "responde", side_effect=op.responde), mock.patch.object(control.Apunte, "responde", side_effect=SystemExit), self.assertRaises(SystemExit):
            self.pide(asunto="Otro")
        self.assertEqual(self.una().op.estado, "enviando")
        self.falla("CORREO_EN_MARCHA", ejecuta_correo.propone, {**A_LUIS, "asunto": "Otro"})
        with mock.patch.object(almacen, "ARRANQUE", "la siguiente"):
            self.assertEqual((self.una().op.estado, en_palabras.como_quedo(self.una().op)), ("incierta", "NO SÉ SI SALIÓ: LIV se cerró mientras lo enviaba."))
            self.contesta()
            self.assertIn("Salió", montaje.comprueba(self.una().op.id))


class BuscarTests(Correos):
    def test_an_answer_proves_it_went(self):
        self.duda()
        cual = self.una().op.id
        self.assertIn("no lo encuentro", self.claro(montaje.comprueba, cual))
        self.contesta()
        self.assertEqual(montaje.comprueba(cual), "Salió: ya lo han contestado.")
        self.assertEqual(self.una().op.estado, "completada")

    def claro(self, trabajo, *a):
        with self.assertRaises(Fallo) as f:
            trabajo(*a)
        return f.exception.claro

    def test_the_round_finds_it_alone_and_the_card_still_open_says_so(self):
        self.duda()
        cual, antes = self.una().op.id, []
        ejecuta_correo.ronda(lambda: antes.append(1))
        ejecuta_correo.ronda(lambda: antes.append(1))
        self.assertEqual((antes, self.una().op.estado, len(self.una().op.ultimo.observado)), ([1, 1], "incierta", 1), "no se apunta lo mismo en cada ronda")
        self.contesta()
        with self.assertRaises(ZeroDivisionError):
            ejecuta_correo.ronda(lambda: 1 / 0)
        self.assertEqual(self.una().op.estado, "completada", "que falle lo demas no la deja sin mirar")
        self.assertEqual(montaje.comprueba(cual), "Salió: ya lo han contestado.")

    def test_a_returned_mail_went_but_did_not_arrive(self):
        self.duda()
        self.contesta(("Mail Delivery System", "MAILER-DAEMON@prueba.test"))
        self.assertIn("no se pudo entregar", montaje.comprueba(self.una().op.id))

    def test_searching_marks_nothing_as_read(self):
        self.duda()
        n = self.contesta()
        montaje.comprueba(self.una().op.id)
        self.assertNotIn("\\Seen", self.buzon.marcas_de()[n])

    def test_from_another_account_it_says_nothing(self):
        self.duda()
        self.contesta()
        cual = self.una().op.id
        self.cuenta("otra@prueba.test")
        self.falla("CORREO_SIN_ACLARAR", montaje.comprueba, cual)

    def test_asking_again_when_it_did_go_does_not_send_another(self):
        self.duda()
        self.contesta()
        self.falla("CORREO_YA_SALIO", ejecuta_correo.propone, A_LUIS)
        self.assertEqual(len(self.salida.enviados), 1)


class CopiaDelServidorTests(Correos):
    """Una cuenta donde el servidor deja solo la copia en «Enviados», como Gmail."""
    direccion = "ana@gmail.com"

    def test_the_copy_the_server_leaves_proves_it(self):
        self.salida.copia = lambda crudo: self.buzon.pon(crudo, "Enviados")
        self.salida.corta_tras = "acepta"
        dicho = self.pide()
        self.assertIn("El correo salió", dicho)
        self.assertEqual((self.una().op.estado, en_palabras.como_quedo(self.una().op)), ("completada", "Salió: está en «Enviados»."))

    def test_if_it_is_not_there_yet_it_says_where_to_look(self):
        self.assertIn("Mira en «Enviados» dentro de unos minutos", self.duda("pierde"))


class RepetirTests(Correos):
    def test_the_card_says_it_already_went_and_that_click_is_for_that(self):
        self.pide()
        tarjeta = ejecuta_correo.propone(A_LUIS)
        self.assertRegex(tarjeta.detalle, r"^OJO: este mismo correo ya lo mandé el .+\. Salió: tu servidor de correo lo aceptó\. Si lo apruebas, sale otra vez\.\n\nDe: ")
        ejecuta_correo.envia(A_LUIS, tarjeta)
        self.assertEqual(len(self.salida.enviados), 2)

    def test_two_equal_cards_are_one_mail(self):
        una, otra = ejecuta_correo.propone(A_LUIS), ejecuta_correo.propone(A_LUIS)
        ejecuta_correo.envia(A_LUIS, una)
        self.falla("CORREO_YA_SALIO", ejecuta_correo.envia, A_LUIS, otra)
        self.assertEqual(len(self.salida.enviados), 1)

    def test_two_at_the_same_moment_are_one_mail(self):
        """La segunda ya ha pasado las comprobaciones de antes cuando la primera acaba: se decide al reservar."""
        una, otra = ejecuta_correo.propone(A_LUIS), ejecuta_correo.propone(A_LUIS)
        de_verdad, dentro = ejecuta_correo._si_habia, []

        def espera(*a):
            de_verdad(*a)
            if not dentro:                        # la primera en llegar se queda aqui hasta que la otra ha salido entera
                dentro.append(1)
                ejecuta_correo.envia(A_LUIS, una)
        with mock.patch.object(ejecuta_correo, "_si_habia", espera):
            self.falla("CORREO_YA_SALIO", ejecuta_correo.envia, A_LUIS, otra)
        self.assertEqual(len(self.salida.enviados), 1)

    def test_many_threads_with_the_same_click_are_one_mail(self):
        dato, sale = {**A_LUIS, "envio": "hoja-1"}, []

        def manda():
            try:
                sale.append(correo.escribe(dato)["dice"])
            except Fallo as exc:
                sale.append(exc.code)
        hilos = [threading.Thread(target=manda) for _ in range(6)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(30)
        self.assertEqual(len(self.salida.enviados), 1, sale)
        self.assertEqual(sum(1 for s in sale if s not in ("CORREO_YA_SALIO", "CORREO_EN_MARCHA", "CORREO_REPETIDO")), 1, sale)

    def test_one_card_is_worth_one_mail(self):
        tarjeta = ejecuta_correo.propone(A_LUIS)
        ejecuta_correo.envia(A_LUIS, tarjeta)
        self.falla("CORREO_YA_SALIO", ejecuta_correo.envia, A_LUIS, tarjeta)
        self.assertEqual(len(self.salida.enviados), 1)

    def test_from_the_window_repeating_one_needs_its_own_click(self):
        correo.escribe({**A_LUIS, "envio": "hoja-1"})
        dicho = self.falla("CORREO_REPETIDO", correo.escribe, {**A_LUIS, "envio": "hoja-2"})
        self.assertRegex(str(dicho), r"^Este mismo correo ya lo enviaste el .+ Si lo quieres mandar otra vez, pulsa «Enviar otra vez»\.$")
        correo.escribe({**A_LUIS, "envio": "hoja-3", "repite": True})
        self.falla("CORREO_YA_SALIO", correo.escribe, {**A_LUIS, "envio": "hoja-3", "repite": True})
        self.assertEqual(len(self.salida.enviados), 2)

    def test_one_that_did_not_go_can_go_with_the_same_click(self):
        self.salida.corta_en = "DATA"
        self.falla("CORREO_CORTADO", correo.escribe, {**A_LUIS, "envio": "hoja-1"})
        self.salida.corta_en = ""
        correo.escribe({**A_LUIS, "envio": "hoja-1"})
        self.assertEqual(len(self.salida.enviados), 1)

    def test_the_same_words_with_another_drawing_are_another_mail(self):
        correo.adjunta("C-101_R01.pdf", b"%PDF uno")
        correo.escribe({**A_LUIS, "envio": "hoja-1"})
        correo.adjunta("C-101_R02.pdf", b"%PDF dos")
        correo.escribe({**A_LUIS, "envio": "hoja-2"})
        self.assertEqual(len(self.salida.enviados), 2)

    def test_an_invitation_card_is_worth_one_invitation(self):
        agenda.pon("Visita de obra", "2030-05-06", "10:00")
        args = {"numero": agenda._todo()["citas"][0]["id"], "para": "luis@prueba.test"}
        mano = next(h for h in herramientas.CATALOGO if h.propone is agenda.propone_invita)
        tarjeta = mano.propone(args)
        mano.hace(args, tarjeta)
        self.falla("CORREO_YA_SALIO", mano.hace, args, tarjeta)
        mano.hace(args, mano.propone(args))
        self.assertEqual(len(self.salida.enviados), 2)

    def test_another_text_is_another_mail(self):
        self.pide()
        self.assertNotIn("OJO", ejecuta_correo.propone({**A_LUIS, "texto": "Y ahora otra cosa."}).detalle)


class LoAprobadoTests(Correos):
    """El clic aprueba lo que se veia: esa gente, ese texto y esos archivos con lo que llevaban dentro."""
    def setUp(self):
        super().setUp()
        self.plano = self.casa / "C-101_R02.pdf"
        self.plano.write_bytes(b"%PDF-1.4 el que ha visto")

    def args(self, **mas):
        return {"para": "luis@prueba.test", "asunto": "Planos", "texto": "Van.", "adjuntos": [str(self.plano)], **mas}

    def test_a_drawing_that_changes_while_the_card_waits_does_not_go(self):
        args = self.args()
        tarjeta = ejecuta_correo.propone(args)
        self.plano.write_bytes(b"%PDF-1.4 otro con el mismo nombre")
        self.assertIn("«C-101_R02.pdf» ha cambiado en el disco", self.falla("ADJUNTO_CAMBIADO", ejecuta_correo.envia, args, tarjeta))
        self.assertEqual((self.salida.enviados, almacen.lista(5)), ([], []), "ni sale ni consta un intento")
        self.assertIn("Enviado", ejecuta_correo.envia(args, ejecuta_correo.propone(args)), "enseñado otra vez, sí")

    def test_the_heading_of_the_card_says_which_files_go(self):
        ve = herramientas.por_nombre()["enviar_correo"].ve
        for son, dice in ((["C:\\obra\\C-101_R02.pdf"], " · con C-101_R02.pdf"), (["a/b.pdf", "c.pdf", "d.pdf"], " · con b.pdf y 2 más"), ("x/uno.pdf", " · con uno.pdf"), (None, "")):
            self.assertEqual(ve(self.args(adjuntos=son)), "enviar correo · luis@prueba.test" + dice)

    def test_what_is_checked_is_what_goes_and_the_disk_is_not_read_again(self):
        args = self.args()
        tarjeta, de_verdad = ejecuta_correo.propone(args), correo.entrega

        def entrega(*a):
            self.plano.write_bytes(b"cambiado en el ultimo instante")
            return de_verdad(*a)
        with mock.patch.object(correo, "entrega", entrega):
            ejecuta_correo.envia(args, tarjeta)
        self.assertIn(base64.b64encode(b"%PDF-1.4 el que ha visto"), self.salida.enviados[0]["crudo"])

    def test_another_sender_or_another_signature_is_not_what_was_approved(self):
        args = self.args()
        tarjeta = ejecuta_correo.propone(args)
        correo.pon_firma(png(400, 120))
        self.falla("CORREO_CAMBIADO", ejecuta_correo.envia, args, tarjeta)
        self.falla("CORREO_CAMBIADO", ejecuta_correo.envia, {**args, "para": "maria@prueba.test"}, ejecuta_correo.propone(args))
        self.assertEqual(self.salida.enviados, [])

    def test_the_model_is_told_whether_the_signature_goes(self):
        args = self.args()
        sin = ejecuta_correo.propone(args)
        self.assertFalse(sin.datos["firma"])
        self.assertIn("SIN imagen de firma", ejecuta_correo.al_pie(sin))
        correo.pon_firma(png(400, 120))
        con = ejecuta_correo.propone(args)
        self.assertIn("Firma: al pie va tu imagen de firma.", con.detalle)
        self.assertIn("sí va", ejecuta_correo.al_pie(con))
        self.assertIn("sí va", ejecuta_correo.corregido(args, con), "tambien si ella lo ha corregido")
        ejecuta_correo.envia(args, con)
        self.assertIn(base64.b64encode(correo.firma_imagen()[0])[:60], self.salida.enviados[0]["crudo"].replace(b"\r\n", b""), "y de verdad va dentro")

    def test_what_she_attached_goes_as_she_saw_it_when_clicking(self):
        args = self.args(adjuntos=None)
        correo.adjunta("notas.txt", b"una")
        tarjeta = ejecuta_correo.propone(args)
        correo.adjunta("plano.pdf", b"%PDF-1.4")                             # lo puede cambiar hasta que pulsa
        pulsada = tarjeta.con(lleva=correo.bandeja()["sello"])
        correo.desadjunta()                                                 # otro correo se los ha llevado
        self.falla("ADJUNTO_CAMBIADO", ejecuta_correo.envia, args, pulsada)
        self.assertEqual(self.salida.enviados, [])
        correo.adjunta("plano.pdf", b"%PDF-1.4")
        ejecuta_correo.envia(args, tarjeta.con(lleva=correo.bandeja()["sello"]))
        self.assertEqual(len(self.salida.enviados), 1)

    def test_from_the_window_too(self):
        correo.adjunta("plano.pdf", b"%PDF-1.4")
        hoja = {"para": "luis@prueba.test", "asunto": "Planos", "texto": "Van.", "lleva": correo.bandeja()["sello"]}
        correo.desadjunta()
        self.falla("ADJUNTO_CAMBIADO", correo.escribe, hoja)
        correo.escribe({**hoja, "lleva": correo.bandeja()["sello"]})
        self.assertEqual(len(self.salida.enviados), 1)


class DelProyectoTests(ConObras):
    def test_what_was_sent_shows_in_its_project_and_only_there(self):
        for asunto in ("Hospital de Talca: planos", "Sin nombre"):
            ejecuta_correo.envia({**A_LUIS, "asunto": asunto}, ejecuta_correo.propone({**A_LUIS, "asunto": asunto}))
        obras = vinculos.obras()
        suyo = next(o for o in obras if o["p"] and o["p"]["nombre"] == "Hospital de Talca")
        otro = next(o for o in obras if o["p"] and o["p"]["nombre"] == "Nave Hidrotec")
        self.assertEqual([(c["donde"], c["que"]) for c in vinculos.cambios(suyo, obras)], [("Hospital de Talca: planos", "Enviar un correo a una persona")])
        self.assertEqual(vinculos.cambios(otro, obras), [])

    def test_answering_a_conversation_the_person_put_in_a_project_goes_there_too(self):
        n = self.llega("Una consulta", Message_ID="<7@acme.test>")
        abierto = self.panel(abre=n)["abierto"]
        despacho.es_de({"correo": abierto["n"], "carpeta": abierto["carpeta"], "n": next(p["id"] for p in proyectos._todo()["proyectos"] if p["nombre"] == "Nave Hidrotec")})
        args = {"texto": "Te digo mañana.", "responde_a": n}
        ejecuta_correo.envia(args, ejecuta_correo.propone(args))
        obras = vinculos.obras()
        otro = next(o for o in obras if o["p"] and o["p"]["nombre"] == "Nave Hidrotec")
        self.assertEqual([c["donde"] for c in vinculos.cambios(otro, obras)], ["Re: Una consulta"])


class PuertaTests(unittest.TestCase):
    def test_there_is_only_one_door_out(self):
        raiz = Path(correo.__file__).parent
        manda = {p.name for p in raiz.glob("*.py") if re.search(r"\.send_message\(|\.sendmail\(", p.read_text(encoding="utf-8"))}
        entrega = {p.name for p in raiz.glob("*.py") if re.search(r"\bentrega\(listo", p.read_text(encoding="utf-8"))}
        self.assertEqual((manda, entrega), ({"correo.py"}, {"correo.py", "ejecuta_correo.py"}))
        texto = (raiz / "correo.py").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"send_message\(", texto)), 1)
        self.assertNotIn("entrega(", texto.replace("def entrega(", ""))


if __name__ == "__main__":
    unittest.main()
