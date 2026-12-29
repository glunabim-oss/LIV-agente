"""Lo entregado: que consta lo que salio de verdad, a quien, y quien se ha quedado con una revision vieja."""
import datetime as dt
import email.policy
import json
import os
import time
from unittest import mock

from nucleo import almacen, cartera, contactos, copia, correo, despacho, ejecuta_correo, en_palabras, encargos, entregado, herramientas, iniciativa, lugar, numera, operaciones as op, proyectos, vinculos
from nucleo.errores import Fallo
from tests.test_correo import ConObras

LUIS, MARIA = "luis@acme.test", "maria@acme.test"


class Caso(ConObras):
    def setUp(self):
        super().setUp()
        for cosa in (entregado._VISTAS, entregado._HUELLAS):
            cosa.clear()
            self.addCleanup(cosa.clear)
        parche = mock.patch.object(ejecuta_correo, "ESPERAS", (0.0,))
        parche.start()
        self.addCleanup(parche.stop)

    def olvida(self):
        """Como si hubiera pasado el rato que vale lo mirado de la carpeta."""
        entregado._VISTAS.clear()
        despacho._VISTO.clear()

    def archivo(self, nombre, dato=None):
        ruta = self.obra / nombre
        ruta.write_bytes(dato if dato is not None else b"dato " + nombre.encode())
        self.olvida()
        return ruta

    def manda(self, *nombres, para=LUIS, asunto="Planos", **mas):
        args = {"para": para, "asunto": asunto, "texto": f"Van. {time.monotonic()}", "adjuntos": [str(self.obra / n) for n in nombres], **mas}
        self.tarjeta = ejecuta_correo.propone(args)
        return ejecuta_correo.envia(args, self.tarjeta)

    def ficha(self, n=1):
        return entregado.vista(proyectos.uno(n))

    def docs(self, i=0):
        return [(d["nombre"], d["marca"]) for d in self.ficha()["lista"][i]["docs"]]

    def crudas(self):
        return entregado._todo()["entregas"]


class SaleTests(Caso):
    def test_what_went_is_kept_with_who_when_and_its_fingerprint(self):
        self.manda("Planos/C-101_R02.pdf", para=f"{LUIS}, {MARIA}")
        (e,) = self.crudas()
        self.assertEqual((e["quedo"], e["como"], e["mano"], [q["correo"] for q in e["quien"]], e["de"]), ("salio", "correo", False, [LUIS, MARIA], "carpeta"))
        self.assertEqual(e["quien"][0]["nombre"], "Luis Ortega", "si es un contacto, con su nombre")
        pieza = next(email.message_from_bytes(self.salida.enviados[-1]["crudo"], policy=email.policy.default).iter_attachments())
        self.assertEqual(e["docs"][0]["huella"], entregado.huella(pieza.get_payload(decode=True)))
        v = self.ficha()["lista"][0]
        self.assertEqual((v["quien"], v["dia"], v["como"], v["duda"]), ("Luis Ortega y maria@acme.test", "hoy", "por correo", False))

    def test_it_is_written_down_before_it_goes(self):
        visto, de_verdad = [], correo.entrega

        def entrega(*a):
            visto.append([(e["quedo"], e["docs"][0]["nombre"]) for e in self.crudas()])
            return de_verdad(*a)
        with mock.patch.object(correo, "entrega", entrega):
            self.manda("Planos/C-101_R02.pdf")
        self.assertEqual(visto, [[("", "C-101_R02.pdf")]])

    def test_a_mail_without_documents_or_an_invitation_is_not_a_delivery(self):
        self.manda()
        correo.envia_cita(LUIS, "Reunión", "El lunes.", "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", "REQUEST")
        correo.borrador(LUIS, "Planos", "Van.", adjuntos=[str(self.obra / "Planos/C-101_R02.pdf")])
        self.assertEqual(self.crudas(), [])

    def test_what_did_not_go_does_not_count(self):
        self.salida.corta_en = "DATA"
        self.falla("CORREO_CORTADO", self.manda, "Planos/C-101_R02.pdf")
        self.assertEqual((self.crudas(), self.ficha()["lista"]), ([], []))

    def test_whoever_the_server_refused_has_not_got_it(self):
        self.manda("Planos/C-101_R02.pdf", para=f"{LUIS}, nadie@rechaza.test")
        self.assertEqual([q["correo"] for q in self.crudas()[0]["quien"]], [LUIS])

    def test_one_that_is_not_known_says_so_until_it_is(self):
        self.salida.corta_tras = "acepta"
        self.falla("CORREO_DUDA", self.manda, "Planos/C-101_R02.pdf")
        self.salida.corta_tras = ""
        self.assertTrue(self.ficha()["lista"][0]["duda"])
        self.assertEqual(self.docs(), [("C-101_R02.pdf", "")], "de lo que no se sabe si llego no se dice que se ha quedado viejo")
        self.assertIn("NO SE SABE si salió", entregado.dice("hospital"))
        fila = almacen.lista(1)[0]
        for dicho, queda in (("se_hizo", [False]), ("no_se_hizo", [])):
            o = op.resuelve(fila.op, dicho)
            with mock.patch.object(almacen, "lista", return_value=[mock.Mock(op=o, tarjeta=fila.tarjeta)]):
                self.assertEqual([e["duda"] for e in self.ficha()["lista"]], queda, dicho)

    def test_if_it_cannot_be_written_down_the_mail_goes_and_it_is_said(self):
        lugar.ENTREGADO.write_text("{roto", encoding="utf-8")
        dicho = self.manda("Planos/C-101_R02.pdf")
        self.assertIn("no lo he podido apuntar entre lo entregado", dicho)
        self.assertEqual((len(self.salida.enviados), lugar.ENTREGADO.read_text(encoding="utf-8")), (1, "{roto"))
        self.assertTrue(self.ficha()["danado"])
        self.assertIn("dañado", entregado.dice())

    def test_the_history_still_does_not_say_who_or_what(self):
        self.manda("Planos/C-101_R02.pdf")
        f = almacen.lista(1)[0]
        self.assertEqual(f.tarjeta["entrega"], self.crudas()[0]["uid"])
        self.assertNotIn("C-101", json.dumps(f.tarjeta) + almacen._escribe(f.op))
        self.assertNotIn(LUIS, json.dumps(f.tarjeta) + almacen._escribe(f.op))

    def test_the_record_of_a_delivery_does_not_expire(self):
        self.manda("Planos/C-101_R02.pdf")
        self.manda(asunto="Sin nada")
        with mock.patch.object(almacen, "DIAS", -1):
            self.manda(asunto="Otro")
        self.assertEqual([f.tarjeta["dibujo"] for f in almacen.lista(9)], ["Otro", "Planos"])

    def test_the_name_in_the_history_is_the_one_used_here(self):
        self.assertEqual(entregado.CORREO, ejecuta_correo.ACCION)


class AMediasTests(Caso):
    """Salio, pero no para todos. Lo que no puede pasar: que alguien a quien el servidor rechazo figure con una revision."""
    MALO = "nadie@rechaza.test"

    def manda_a_dos(self, **mas):
        return self.manda("Planos/C-101_R02.pdf", para=f"{LUIS}, {self.MALO}", **mas)

    def tienen(self):
        return [([q["correo"] for q in e["quien"]], e["quedo"]) for e in entregado._vivas()]

    def sin_disco(self, vez=1):
        """El disco no deja apuntar lo entregado desde la `vez`. Lo demas, si."""
        de_verdad, van = lugar.guarda, [0]

        def guarda(ruta, dato):
            if ruta == lugar.ENTREGADO:
                van[0] += 1
                if van[0] >= vez:
                    raise OSError("lleno")
            return de_verdad(ruta, dato)
        return mock.patch.object(lugar, "guarda", guarda)

    def cierra_liv(self):
        entregado._FALTA.clear()

    def setUp(self):
        super().setUp()
        self.addCleanup(entregado._FALTA.clear)

    def test_whoever_was_refused_is_said_by_name(self):
        self.manda_a_dos()
        v = self.ficha()["lista"][0]
        self.assertEqual((v["todos"], v["ojo"]), ("Luis Ortega", f"No le llegó a {self.MALO}: el servidor no admitió su dirección."))
        self.assertIn(f"No le llegó a {self.MALO}", entregado.dice("hospital"))

    def test_if_it_cannot_be_written_down_it_is_said_and_tried_again(self):
        with self.sin_disco(2):
            self.assertIn("a quién no le ha llegado no lo he podido apuntar aún", self.manda_a_dos())
            self.assertEqual(self.tienen(), [([LUIS], "salio")], "mientras, se cuenta como es")
        self.assertEqual(len(self.crudas()[0]["quien"]), 2)
        ejecuta_correo.repasa()
        self.assertEqual(([q["correo"] for q in self.crudas()[0]["quien"]], self.crudas()[0]["quedo"], entregado._FALTA), ([LUIS], "salio", {}))

    def test_if_liv_closes_before_that_it_is_rebuilt_from_the_history(self):
        with self.sin_disco(2):
            self.manda_a_dos()
        self.cierra_liv()
        self.assertEqual(self.tienen(), [([LUIS], "salio")])
        self.assertNotIn(self.MALO, json.dumps([f.op.crudo + str(f.op.intentos) for f in almacen.lista(5)]), "sin decir allí quién es")
        entregado.al_dia()
        self.assertEqual([q["correo"] for q in self.crudas()[0]["quien"]], [LUIS])

    def test_one_from_before_that_only_says_how_many_is_not_taken_as_given_to_all(self):
        with self.sin_disco(2):
            self.manda_a_dos()
        self.cierra_liv()
        with mock.patch.object(entregado, "sena", return_value="otra"):       # lo que dejaba la 0.96: cuantos, y no quienes
            self.assertEqual(self.tienen()[0][1], "parte")
            v = self.ficha()["lista"][0]
            self.assertEqual((v["ojo"], v["duda"], v["docs"][0]["marca"]), ("Salió, pero el servidor no admitió una de esas direcciones, y no consta cuál.", False, ""))
            args = {"para": self.MALO, "asunto": "x", "texto": "x", "adjuntos": [str(self.obra / "Planos/C-101_R02.pdf")]}
            self.assertNotIn("Ya lo tiene", ejecuta_correo.propone(args).detalle)
            entregado.al_dia()
            self.assertEqual(self.crudas()[0]["quedo"], "", "lo que no se sabe no se deja escrito")

    def test_who_was_refused_is_known_even_if_the_line_is_cut_afterwards(self):
        for como, consta in (("recoge", True), ("pierde", False)):
            with self.subTest(como):
                lugar.ENTREGADO.unlink(missing_ok=True)
                self.salida.corta_tras = como
                self.salida.copia = (lambda crudo: self.buzon.pon(crudo, "Enviados")) if consta else None
                try:
                    dicho = self.manda_a_dos(asunto=como)
                except Fallo as fallo:
                    dicho = str(fallo)
                self.salida.corta_tras = ""
                self.assertIn(f"El servidor NO ha admitido a: {self.MALO}", dicho)
                self.assertEqual(self.tienen(), [([LUIS], "salio" if consta else "duda")])
                self.assertEqual(self.crudas()[0]["quedo"], "salio" if consta else "", "y si ya consta, queda escrito")

    def test_found_later_and_not_knowing_who_was_admitted_it_does_not_say_all(self):
        self.salida.corta_tras, self.salida.copia = "recoge", lambda crudo: self.buzon.pon(crudo, "Enviados")
        de_verdad = correo.entrega

        def entrega(*a):
            try:
                return de_verdad(*a)
            except Fallo as fallo:
                del fallo.malos
                raise
        with mock.patch.object(correo, "entrega", entrega):
            self.manda("Planos/C-101_R02.pdf", para=f"{LUIS}, {MARIA}")
        self.assertEqual(self.ficha()["lista"][0]["ojo"], "Salió, pero no consta si el servidor admitió todas las direcciones.")

    def test_while_one_is_leaving_the_round_does_not_decide_for_it(self):
        visto, de_verdad = [], correo.entrega

        def entrega(*a):
            entregado.al_dia()
            visto.append(len(self.crudas()))
            return de_verdad(*a)
        with mock.patch.object(correo, "entrega", entrega):
            self.manda("Planos/C-101_R02.pdf")
        self.assertEqual((visto, self.crudas()[0]["quedo"]), ([1], "salio"))


class ProyectoTests(Caso):
    def test_the_folder_says_it_without_the_subject_naming_it(self):
        self.manda("Planos/C-101_R02.pdf", para=MARIA, asunto="Lo hablado")
        self.assertEqual(len(self.ficha()["lista"]), 1)

    def test_what_the_person_chooses_at_the_side_wins(self):
        for n, donde in ((2, [0, 1]), (0, [0, 0])):
            lugar.ENTREGADO.unlink(missing_ok=True)
            despacho.pon(1, "Planos/C-101_R02.pdf")
            correo.escribe({"para": LUIS, "asunto": f"Hospital de Talca {n}", "texto": "Van.", "proyecto": n})
            if n == 0:
                self.assertEqual(self.crudas()[0]["obra"], "-")
            self.assertEqual([len(self.ficha(i)["lista"]) for i in (1, 2)], donde)

    def test_saying_later_whose_the_conversation_is_moves_it(self):
        self.manda("Planos/C-101_R02.pdf")
        e = self.crudas()[0]
        vinculos.pon_correo({"hilo": e["hilo"], "n": 1, "carpeta": "Enviados", "asunto": "Planos", "de": "Ana", "fecha": ""}, 2)
        self.assertEqual([len(self.ficha(i)["lista"]) for i in (1, 2)], [0, 1])

    def test_one_dropped_in_the_window_is_found_in_the_folder_if_it_is_the_same(self):
        for dato, sabe in ((b"dato Planos/C-101_R02.pdf", True), (b"otra cosa", False)):
            correo.adjunta("C-101_R02.pdf", dato)
            correo.escribe({"para": LUIS, "asunto": f"Hospital {sabe}", "texto": "Van.", "proyecto": 1})
            self.assertEqual(bool(self.crudas()[-1]["docs"][0]["ruta"]), sabe)

    def test_another_project_with_the_same_number_does_not_inherit(self):
        self.manda("Planos/C-101_R02.pdf")
        todo = proyectos._todo()
        todo["proyectos"][0]["creado"] += 5
        proyectos._guarda(todo)
        self.assertEqual(self.ficha()["lista"], [])


class RevisionTests(Caso):
    def test_a_newer_one_in_the_folder_is_said_with_the_highest(self):
        self.manda("Planos/C-101_R01.pdf")
        v = self.ficha()
        d = v["lista"][0]["docs"][0]
        self.assertEqual((d["marca"], v["atras"], d["manda"]), ("vieja", 1, {"rel": "Planos/C-101_R03.pdf", "nombre": "C-101_R03.pdf", "para": LUIS}))
        self.assertIn("revisión 3", d["dice"])

    def test_sending_the_new_one_replaces_it_only_for_whoever_gets_it(self):
        self.manda("Planos/C-101_R01.pdf", para=f"{LUIS}, {MARIA}")
        self.manda("Planos/C-101_R03.pdf")
        self.assertEqual([self.docs(i) for i in (0, 1)], [[("C-101_R03.pdf", "")], [("C-101_R01.pdf", "vieja")]])
        d = self.ficha()["lista"][1]["docs"][0]
        self.assertIn("maria@acme.test sigue con esta", d["dice"])
        self.assertEqual(d["manda"]["para"], MARIA, "a quien ya la tiene no se le vuelve a mandar")
        self.manda("Planos/C-101_R03.pdf", para=MARIA)
        self.assertEqual(self.docs(2), [("C-101_R01.pdf", "sustituida")])
        self.assertEqual(self.ficha()["atras"], 0)

    def test_an_older_one_sent_later_replaces_nothing(self):
        self.manda("Planos/C-101_R03.pdf")
        self.manda("Planos/C-101_R02.pdf")
        self.assertEqual(self.docs(1), [("C-101_R03.pdf", "")])

    def test_the_drawing_and_its_pdf_are_not_the_same_document(self):
        self.manda("Planos/C-101_R03.pdf")
        self.archivo("Planos/C-101_R04.dwg")
        self.assertEqual(self.docs(), [("C-101_R03.pdf", "")])

    def test_what_others_send_is_not_a_revision_of_ours(self):
        self.manda("Planos/C-101_R03.pdf")
        (self.obra / entregado.RECIBIDOS).mkdir()
        self.archivo(entregado.RECIBIDOS + "/C-101_R09.pdf")
        self.assertEqual(self.docs(), [("C-101_R03.pdf", "")])

    def test_the_same_file_changed_afterwards_is_said(self):
        ruta = self.archivo("Memoria.docx")
        self.manda("Memoria.docx")
        os.utime(ruta, (1, 1))
        self.assertEqual(self.docs(), [("Memoria.docx", "")], "tocado, pero igual por dentro")
        self.archivo("Memoria.docx", b"corregida")
        self.assertEqual(self.docs(), [("Memoria.docx", "cambiada")])

    def test_one_only_in_the_cloud_is_not_brought_down_to_look(self):
        self.archivo("Memoria.docx")
        self.manda("Memoria.docx")
        self.archivo("Memoria.docx", b"corregida")
        with mock.patch.object(entregado.pc, "sin_bajar", return_value=True):
            self.assertEqual(self.docs(), [("Memoria.docx", "")])


class AntesTests(Caso):
    def dice(self, *nombres, para=LUIS):
        args = {"para": para, "asunto": "Planos", "texto": "x", "adjuntos": [str(self.obra / n) for n in nombres]}
        return ejecuta_correo.propone(args).detalle

    def test_the_card_says_what_they_already_have(self):
        self.manda("Planos/C-101_R02.pdf")
        for nombre, espera, ojo in (("Planos/C-101_R03.pdf", "Sustituye a la revisión 2. Luis Ortega tiene la revisión 2, entregada hoy. Esta es la 3.", False),
                                    ("Planos/C-101_R01.pdf", "Es más antigua. Luis Ortega ya tiene la revisión 2", True),
                                    ("Planos/C-101_R02.pdf", "es el mismo archivo", False)):
            dicho = self.dice(nombre)
            self.assertIn(espera, dicho)
            self.assertEqual("OJO" in dicho, ojo, nombre)
        self.archivo("Planos/C-101_R02.pdf", b"cambiado sin subir la revision")
        self.assertIn("OJO: Misma revisión, otro contenido", self.dice("Planos/C-101_R02.pdf"))
        self.assertNotIn("Ortega tiene", self.dice("Planos/C-101_R03.pdf", para=MARIA))

    def test_the_column_of_the_window_says_it_too(self):
        self.manda("Planos/C-101_R02.pdf")
        despacho.pon(1, "Planos/C-101_R03.pdf")
        v = despacho.antes({"para": LUIS, "asunto": "Planos", "texto": ""})
        self.assertEqual((v["proyecto"], v["avisos"], [t["que"] for t in v["tienen"]]), (1, [], ["Sustituye a la revisión 2"]))
        correo.desadjunta()
        despacho.pon(1, "Planos/C-101_R01.pdf")
        v = despacho.antes({"para": LUIS, "asunto": "Planos", "texto": ""})
        self.assertEqual([a["que"] for a in v["avisos"]], ["Es más antigua", "Hay una más nueva"])

    def test_the_same_name_in_another_project_is_another_document(self):
        self.manda("Planos/C-101_R02.pdf")
        self.assertEqual(entregado.contra([{"nombre": "C-101_R01.pdf", "huella": "x"}], [entregado.persona("", LUIS)], 2), [])

    def test_what_is_not_known_to_have_gone_is_not_said_to_be_theirs(self):
        self.salida.corta_tras = "acepta"
        self.falla("CORREO_DUDA", self.manda, "Planos/C-101_R02.pdf")
        self.assertEqual(entregado.contra([{"nombre": "C-101_R01.pdf", "huella": "x"}], [entregado.persona("", LUIS)], 1), [])


class AManoTests(Caso):
    HOY = dt.date(2026, 12, 29)                    # martes

    def test_one_made_some_other_way_is_kept_as_what_the_person_said(self):
        dicho = entregado.apunta("hospital", ["C-101_R02.pdf"], ["luis ortega"], "whatsapp", "ayer", self.HOY)
        self.assertEqual(dicho, "Apuntado en «Hospital de Talca»: «C-101_R02.pdf», entregado a Luis Ortega ayer, por WhatsApp. "
                         "De «C-101_R02.pdf» consta el nombre, no que lo entregado fuera lo mismo que hay ahora en su carpeta.")
        e = self.crudas()[0]
        self.assertEqual((e["quien"][0]["correo"], e["mano"], e["docs"][0]["huella"], bool(e["docs"][0]["entonces"])), (LUIS, True, "", True))
        self.assertIn("Lo dijo la persona; consta el nombre, no qué contenido llevaba", entregado.dice("hospital"))
        self.assertIn("Sustituye a la revisión 2", ejecuta_correo.propone({"para": LUIS, "asunto": "x", "texto": "x", "adjuntos": [str(self.obra / "Planos/C-101_R03.pdf")]}).detalle,
                      "a quien se lo pasaron por WhatsApp es el mismo del correo")

    def test_one_that_is_not_in_the_folder_keeps_only_its_name_and_says_so(self):
        self.assertIn("queda solo el nombre", entregado.apunta(1, ["Cálculos.xlsx"], ["Marta Gil"], "mano", "", self.HOY))
        self.assertEqual(self.crudas()[0]["docs"][0], {"nombre": "Cálculos.xlsx", "huella": "", "ruta": "", "pesa": 0, "tocado": 0.0, "entonces": "", "mismo": False})

    def test_the_file_of_today_is_not_proof_of_what_was_given_yesterday(self):
        """El caso de la auditoria: lo entrego ayer, hoy lo ha cambiado, y hoy lo apunta."""
        self.archivo("Memoria Rev02.docx", b"corregida hoy")
        entregado.apunta(1, ["Memoria Rev02.docx"], ["Luis Ortega"], "mano", "ayer", self.HOY)
        self.assertEqual(self.crudas()[0]["docs"][0]["huella"], "")
        args = {"para": LUIS, "asunto": "x", "texto": "x", "adjuntos": [str(self.obra / "Memoria Rev02.docx")]}
        dice = ejecuta_correo.propone(args).detalle
        self.assertIn("Puede que ya lo tenga", dice)
        self.assertIn("Consta el nombre, no si era este mismo archivo.", dice)
        for no in ("es el mismo archivo", "no es igual que este"):
            self.assertNotIn(no, dice)
        self.archivo("Memoria Rev02.docx", b"otra vez")
        self.assertIn("El archivo ha cambiado desde que apuntaste la entrega", self.ficha()["lista"][0]["docs"][0]["dice"])

    def test_only_if_the_person_says_it_was_the_same_file(self):
        self.archivo("Memoria Rev02.docx", b"igual")
        self.assertNotIn("consta el nombre", entregado.apunta(1, ["Memoria Rev02.docx"], ["Luis Ortega"], "mano", "ayer", self.HOY, mismo=True))
        args = {"para": LUIS, "asunto": "x", "texto": "x", "adjuntos": [str(self.obra / "Memoria Rev02.docx")]}
        self.assertIn("es el mismo archivo", ejecuta_correo.propone(args).detalle)
        mano = herramientas.por_nombre()["apuntar_entrega"]
        for dicho, consta in ((None, False), ("si", False), (True, True)):
            mano.hace({"proyecto": "hospital", "documentos": ["Memoria Rev02.docx"], "quien": ["Marta Gil"], **({} if dicho is None else {"mismo_archivo": dicho})})
            self.assertEqual(bool(self.crudas()[-1]["docs"][0]["huella"]), consta, dicho)

    def test_those_written_down_before_this_version_stop_claiming_it(self):
        entregado.apunta(1, ["C-101_R02.pdf"], ["Luis Ortega"], "mano", "", self.HOY, mismo=True)
        todo = json.loads(lugar.ENTREGADO.read_text(encoding="utf-8"))
        huella = todo["entregas"][0]["docs"][0]["huella"]
        for sobra in ("mismo", "entonces"):
            todo["entregas"][0]["docs"][0].pop(sobra, None)
        lugar.guarda(lugar.ENTREGADO, todo)
        d = self.crudas()[0]["docs"][0]
        self.assertEqual((d["huella"], d["entonces"]), ("", huella))

    def test_a_path_does_not_get_out_of_the_folder(self):
        (self.casa / "secreto.txt").write_text("x", encoding="utf-8")
        entregado.apunta(1, ["../../secreto.txt"], ["Marta Gil"], "mano", "", self.HOY)
        self.assertEqual((self.crudas()[0]["docs"][0]["nombre"], self.crudas()[0]["docs"][0]["huella"]), ("secreto.txt", ""))

    def test_the_days_are_past_ones(self):
        for dicho, dia in (("", "2026-12-29"), ("hoy", "2026-12-29"), ("ayer", "2026-12-28"), ("el lunes", "2026-12-28"), ("martes", "2026-12-29"),
                           ("el viernes pasado", "2026-12-25"), ("2026-12-01", "2026-12-01"), ("30/12/2025", "2025-12-30")):
            self.assertEqual(entregado._pasado(dicho, self.HOY).isoformat(), dia, dicho)
        self.falla("ENTREGADO_DIA", entregado._pasado, "2027-01-04", self.HOY)

    def test_it_asks_for_what_is_missing(self):
        self.falla("ENTREGADO_DOC", entregado.apunta, 1, [], ["Luis"])
        self.falla("ENTREGADO_QUIEN", entregado.apunta, 1, ["a.pdf"], "")
        self.falla("PROYECTO_NADA", entregado.apunta, "no existe", ["a.pdf"], "Luis")

    def test_only_what_was_said_by_hand_can_be_taken_out(self):
        self.manda("Planos/C-101_R02.pdf")
        v = cartera.desde_ventana({"n": 1, "entrega": {"documento": "Memoria Rev02.docx", "quien": "Luis Ortega, Marta Gil", "como": "mano", "dia": ""}})
        nuevo, viejo = v["ficha"]["entregado"]["lista"]
        self.assertEqual((nuevo["todos"], nuevo["mano"], viejo["mano"]), ("Luis Ortega, Marta Gil", True, False))
        self.falla("ENTREGADO_SALIO", cartera.desde_ventana, {"n": 1, "entrega": {"quita": viejo["uid"]}})
        v = cartera.desde_ventana({"n": 1, "entrega": {"quita": nuevo["uid"]}})
        self.assertEqual([e["uid"] for e in v["ficha"]["entregado"]["lista"]], [viejo["uid"]])
        self.falla("ENTREGADO_NADA", entregado.quita, "nada")


class DiceTests(Caso):
    def test_claude_is_told_only_what_fits(self):
        self.manda("Planos/C-101_R01.pdf")
        self.manda("Memoria Rev02.docx", para=MARIA)
        mano = herramientas.por_nombre()["entregas"]
        self.assertIn("«C-101_R01.pdf» (En su carpeta ya está la revisión 3)", mano.hace({"quien": "luis"}))
        self.assertNotIn("Memoria", mano.hace({"quien": "luis"}))
        self.assertIn("en Hospital de Talca", mano.hace({"documento": "memoria"}))
        self.assertIn("no significa que no se entregara", mano.hace({"quien": "nadie"}))
        self.assertFalse({"entregas", "apuntar_entrega"} & set(encargos.PUEDE))
        self.assertFalse(mano.cambia())
        self.assertTrue(herramientas.por_nombre()["apuntar_entrega"].cambia())

    def test_a_long_list_says_there_is_more(self):
        for i in range(entregado.CUENTA + 2):
            entregado.apunta(1, [f"Plano {i}.pdf"], ["Marta Gil"])
        self.assertIn("y 2 más", entregado.dice())

    def test_the_daily_notice_comes_once_when_the_new_one_has_settled(self):
        self.manda("Planos/C-101_R01.pdf", para=f"{LUIS}, {MARIA}")
        ahora = dt.datetime.now()
        (a,) = iniciativa._de_entregado(ahora)
        self.assertEqual((a["texto"], a["avisa"]), ("En «Hospital de Talca» ya está «C-101_R03.pdf» y Luis Ortega y maria@acme.test tienen la revisión 1", False))
        self.assertTrue(iniciativa._de_entregado(ahora + dt.timedelta(days=2))[0]["avisa"])
        self.assertEqual(iniciativa._de_entregado(ahora + dt.timedelta(days=entregado.RECIENTE + 1)), [])
        self.assertIn(a["tipo"], iniciativa.TIPOS)
        proyectos.cambia(1, estado="cerrado")
        self.assertEqual(iniciativa._de_entregado(ahora), [])

    def test_with_nothing_delivered_no_folder_is_walked(self):
        with mock.patch.object(proyectos, "_recientes", side_effect=AssertionError):
            self.assertEqual((entregado.atrasadas(dt.datetime.now()), self.ficha()["lista"]), ([], []))


class GuardadoTests(Caso):
    def test_odd_things_in_the_file_do_not_break_it(self):
        for raro in ({"entregas": 3}, {"entregas": [None, 4, {"uid": "a"}, {"uid": "b", "docs": [{}], "quien": [{}]}, {"uid": "c", "docs": [{"nombre": "x"}], "quien": ["y", {"nombre": "Z"}], "como": 7}]}):
            lugar.guarda(lugar.ENTREGADO, raro)
            self.assertLessEqual(len(entregado._vivas()), 1)
            self.ficha()

    def test_it_is_in_the_backup_and_is_the_persons(self):
        self.assertIn("ENTREGADO", copia.ENTRAN)
        self.assertIn("ENTREGADO", lugar.SUYO)

    def test_the_revision_comes_from_the_name(self):
        for nombre, es in (("C-101_R02.pdf", ("c 101", "2")), ("Plano-RevB.dwg", ("plano", "B")), ("Informe - R01.docx", ("informe", "1")), ("Sector.pdf", ("sector", ""))):
            self.assertEqual(numera.revision(nombre), es)
        self.assertIs(despacho.revision, numera.revision)

    def test_a_contact_gone_does_not_lose_the_name(self):
        self.manda("Planos/C-101_R02.pdf")
        with mock.patch.object(contactos, "_todo", return_value={"siguiente": 1, "contactos": []}):
            self.assertEqual(self.ficha()["lista"][0]["quien"], "Luis Ortega")

    def test_the_question_of_the_history_is_the_same_one(self):
        self.manda("Planos/C-101_R02.pdf")
        self.assertEqual(en_palabras.como_quedo(almacen.lista(1)[0].op), "Salió: tu servidor de correo lo aceptó.")
        with self.assertRaises(Fallo):
            entregado.quita(self.crudas()[0]["uid"])
