"""Quien pregunta por correo por una entrega (nucleo/preguntan.py y nucleo/consultas.py). Lo que se vigila: que reconocerlo y mirar
lo que consta no gaste, que lo que no consta se diga asi, y que la respuesta no prometa un dia que la persona no ha dicho."""
import datetime as dt
import json
from pathlib import Path
from unittest import mock

from nucleo import agenda, archivos, consultas, contactos, correo, despacho, entregado, lugar, pc, pedidos, preguntan, proyectos, sin_contestar, tareas, vinculos

from tests import buzon as B
from tests.test_pedidos import LUIS, OBS, PIDE, ConPedidos, dicho
from tests.test_programas import espera

HOY = dt.date(2026, 12, 31)


def pide_el(d: dt.date) -> str:
    return ("Estimada Ana,\n\nJunto con saludar, quisiera consultar por el estado de avance de los\nantecedentes de los proyectos de extracción del Mirador del Parque.\n\n"
            f"Quisiera saber si podemos contar con los antecedentes el {d.day} de {agenda.MESES[d.month - 1]}, por favor.\n\nMuchas gracias.")


class ReconocerTests(ConPedidos):
    SI = (("Consulta", "Hola, ¿cómo va el proyecto de la clínica?", ""), ("Planos", "¿Cuándo nos envían los planos de clima?", ""),
          ("Memoria", "Aún no hemos recibido la memoria de cálculo. La necesitamos para el viernes.", "2027-01-01"), ("Entrega", "Favor indicar fecha estimada de entrega del proyecto.", ""),
          ("Clima", "Seguimos a la espera de los planos rev C. ¿Los tendremos el 08/01?", "2027-01-08"), ("Cotización", "¿Tienen novedades de la cotización?", ""),
          ("Informe", "Necesito saber para cuándo estaría el informe, ojalá antes del 15 de enero.", "2027-01-15"))
    NO = (("Avance", "Adjunto informe de estado de avance del proyecto para su conocimiento."), ("Gracias", "Recibido el proyecto, muchas gracias. Quedo atento."),
          ("Tu pedido", "¿Cuándo llega tu pedido? Sigue tu paquete con el número de seguimiento. Entrega mañana."), ("Reunión", "¿Cómo estamos para reunirnos el lunes?"),
          ("Oferta", "Conoce nuestros proyectos y las novedades de productos."), ("Planos", "Te envío los planos. Cuando los tengas revisados me avisas."), ("Propuesta", "Quedo atento a su propuesta. Saludos"))

    def test_the_words_that_ask_for_a_delivery_and_the_day(self):
        for asunto, texto, dia in self.SI:
            with self.subTest(texto):
                self.assertEqual((preguntan.pregunta(asunto, texto, HOY) or {}).get("dia"), dia)
                self.assertEqual(pedidos.clase(correo._mensaje(B.correo(LUIS, asunto, texto))), "entrega")
        for asunto, texto in self.NO:
            with self.subTest(texto):
                self.assertIsNone(preguntan.pregunta(asunto, texto, HOY))

    def test_the_day_they_want_and_the_one_they_say_was_agreed(self):
        d = preguntan.pregunta("Mirador", "La entrega estaba programada para el pasado 21 de diciembre, ¿podemos contar con los planos el próximo martes 05 de enero?", HOY)
        self.assertEqual((d["dia"], d["era"]), ("2027-01-05", "2026-12-21"))
        self.assertEqual(preguntan.habiles(dt.date(2027, 1, 5), HOY), 3)

    def test_days_are_read_as_they_are_written(self):
        for texto, dias in (("martes 5", ["2027-01-05"]), ("el lunes pasado", ["2026-12-28"]), ("05-01-2027", ["2027-01-05"]), ("un tubo de 1/2 pulgada", []), ("para mañana", ["2027-01-01"]),
                            ("el 31 de febrero", []), ("el 8 de enero o el 12/01", ["2027-01-08", "2027-01-12"]), ("a las 12", [])):
            with self.subTest(texto):
                self.assertEqual([d.isoformat() for d in preguntan.fechas(texto, HOY)], dias)

    def test_observations_and_quotes_come_first_and_advertising_is_not_a_question(self):
        self.assertEqual(pedidos.clase(correo._mensaje(B.correo(LUIS, "Observaciones rev B", OBS + "\n\n¿Cuándo nos entregan los planos?"))), "observaciones")
        self.assertEqual(pedidos.clase(correo._mensaje(B.correo(LUIS, "Cotización", PIDE + "\n¿Cómo va el proyecto anterior?"))), "presupuesto")
        self.assertEqual(pedidos.clase(correo._mensaje(B.correo(LUIS, "Clima", "¿Cuándo nos envían los planos?", cabeceras={"List-Unsubscribe": "<mailto:x@y.test>"}))), "")


class Con(ConPedidos):
    def setUp(self):
        super().setUp()
        self.casa = (Path(lugar.AGENTE) / "casa").resolve()
        self.docs = self.casa / "Documentos"
        self.docs.mkdir(parents=True)
        for donde, nombre, vale in ((archivos, "casa", lambda: self.casa), (archivos, "raices", lambda donde="": [self.docs]), (pc, "carpeta", lambda _c: None)):
            parche = mock.patch.object(donde, nombre, vale)
            parche.start()
            self.addCleanup(parche.stop)
        self.claude()

    def archivo(self, ruta):
        f = self.docs / ruta
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")

    def pregunta(self, asunto="Mirador del Parque | Consulta", texto=None, dias=6, **mas):
        """Llega uno, y se espera a que este mirado: la tarjeta."""
        pedidos.vigila()
        self.dia = dt.date.today() + dt.timedelta(days=dias)
        self.llega(texto or pide_el(self.dia), asunto, adjuntos=(), **mas)
        self.assertEqual(pedidos.vigila(), 1)
        return self.acaba()

    def acaba(self):
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.novedad = next(iter(pedidos.toca()), None)
        p = pedidos._todo()["pedidos"][-1]
        return pedidos.vista_de(p)

    def pide_a(self, p, que, **mas):
        consultas.desde_ventana({"que": que, "id": p["id"], **mas})
        return self.acaba()

    def fila(self, p, que):
        return next((f["dice"] for f in p["filas"] if f["que"] == que), None)


class MirarTests(Con):
    def test_one_that_is_not_known_is_said_so_without_spending(self):
        p = self.pregunta()
        self.assertEqual((p["clase"], p["como"], p["hay"], p["proyecto"], p["plazo"]), ("entrega", "listo", False, "", self.dia.isoformat()))
        self.assertEqual(self.fila(p, "Proyecto"), "No me consta en tus proyectos.")
        self.assertEqual(self.fila(p, "Presupuesto"), "No encuentro ninguno en tus carpetas.")
        self.assertIn("estado de avance de los antecedentes", p["frase"])
        self.assertEqual(self.novedad["texto"], "Luis Ortega pregunta por una entrega, y no me consta ese proyecto.")
        self.assertEqual(self.red.pedidos, [])
        self.assertEqual(self.buzon.marcas_de()[p["n"]], set(), "sigue sin leer")

    def test_a_known_one_with_what_there_is_of_it(self):
        proyectos.pon("Mirador del Parque", codigo="ID-0207", entrega="2027-03-01")
        obra = proyectos.nombres()[0]
        tareas.apunta("Terminar la memoria", "2027-02-01", obra)
        tareas.apunta("Revisar ductos", None, obra)
        self.archivo("ID-0207 Mirador del Parque/Presupuesto_Rev01.docx")
        self.archivo("Otra obra/Presupuesto Torre Norte.docx")
        self.archivo("Recibidos/Presupuesto Mirador del Parque proveedor.pdf")
        entregado.apunta(obra, ["Planos_RevA.pdf"], [LUIS[0]], "whatsapp")
        p = self.pregunta()
        self.assertEqual((p["hay"], p["proyecto"]), (True, obra))
        self.assertEqual(self.fila(p, "Entrega apuntada"), "lunes 1 de marzo de 2027")
        self.assertTrue(self.fila(p, "Tareas pendientes").startswith("2: Terminar la memoria ("), self.fila(p, "Tareas pendientes"))
        self.assertRegex(self.fila(p, "Lo último que entregaste"), r"^El \d\d/\d\d/\d{4}, a Luis Ortega: Planos_RevA\.pdf\.$")
        self.assertRegex(self.fila(p, "Presupuesto"), r"^«Presupuesto_Rev01\.docx» \(\d\d/\d\d/\d{4}\)\.$")
        self.assertEqual(self.novedad["texto"], f"Luis Ortega pregunta por la entrega de {obra}.")

    def test_without_the_project_a_quote_or_a_folder_with_its_name_is_still_found(self):
        self.archivo("Clientes/Cotización Mirador Parque.pdf")
        self.archivo("Mirador Parque 2026/nota.txt")
        self.archivo("Parque eólico/Presupuesto parque.pdf")
        p = self.pregunta()
        self.assertIn("«Cotización Mirador Parque.pdf»", self.fila(p, "Presupuesto"))
        self.assertNotIn("eólico", json.dumps(p["filas"], ensure_ascii=False))
        self.assertNotIn("«Presupuesto parque.pdf»", self.fila(p, "Presupuesto"))
        self.assertEqual(self.fila(p, "Una carpeta se llama parecido"), "«Mirador Parque 2026».")

    def test_the_only_project_of_that_person_is_said_to_be_a_guess(self):
        contactos.pon(LUIS[0], LUIS[1])
        proyectos.pon("Torre Norte", gente=[LUIS[0]])
        p = self.pregunta()
        self.assertIn("comprueba que pregunta por ese", self.fila(p, "Proyecto"))

    def test_the_person_says_which_one_it_is_and_it_is_remembered(self):
        proyectos.pon("Torre Norte")
        p = self.pregunta(cabeceras={"Message-ID": "<uno@x.test>"})
        q = self.pide_a(p, "consta", proyecto="Torre Norte")
        self.assertEqual((q["hay"], q["proyecto"]), (True, "Torre Norte"))
        hilo = pedidos._uno(pedidos._todo(), p["id"])["hilo"]
        self.assertEqual(vinculos.de_correo(hilo, "otro asunto"), (proyectos._todo()["proyectos"][0]["id"], "elegido"))
        self.assertEqual(self.pide_a(p, "consta", proyecto="")["proyecto"], "")
        self.cae("CONSULTA_PROYECTO", consultas.desde_ventana, {"que": "consta", "id": p["id"], "proyecto": "No existe"})

    def test_what_there_is_that_day_is_looked_at_each_time(self):
        p = self.pregunta()
        self.assertEqual(p["dia"]["tiene"], [])
        agenda.pon("Visita a obra", self.dia.isoformat(), "10:00")
        tareas.apunta("Enviar minuta", self.dia.isoformat())
        dia = pedidos.vista_de(pedidos._uno(pedidos._todo(), p["id"]))["dia"]
        self.assertEqual((dia["tiene"], dia["pasada"], dia["habiles"]), (["10:00 Visita a obra", "Enviar minuta"], False, preguntan.habiles(self.dia, dt.date.today())))

    def test_the_server_says_it_cannot_look_in_the_folders_and_the_pc_offers_to(self):
        with mock.patch.object(lugar, "nube", lambda: True):
            p = self.pregunta()
            self.assertEqual((self.fila(p, "Presupuesto"), p["remira"]), ("Tus carpetas solo las puede mirar tu PC.", False))
        aqui = pedidos.vista_de(pedidos._uno(pedidos._todo(), p["id"]))
        self.assertTrue(aqui["remira"])
        self.assertFalse(self.pide_a(p, "consta")["remira"])

    def test_it_is_marked_in_the_list_and_in_the_mail_and_can_be_put_aside(self):
        p = self.pregunta()
        self.assertEqual([(x["clase"], x["como"]) for x in pedidos.pendientes()], [("entrega", "listo")])
        self.assertEqual(pedidos.del_abierto({"n": p["n"], "carpeta": p["carpeta"]}), {"id": p["id"], "clase": "entrega", "como": "listo"})
        pedidos.desde_ventana({"que": "fuera", "id": p["id"]})
        self.assertEqual(pedidos.pendientes(), [])

    def test_it_is_not_waited_for_like_an_answer(self):
        self.pregunta()
        self.assertEqual(sin_contestar._abiertos(pedidos._todo()["pedidos"]), [])

    def test_interrupted_it_keeps_what_was_seen(self):
        p = self.pregunta()
        pedidos._cambia(p["id"], como="leyendo", va="escribe")
        self.assertEqual(pedidos._uno(pedidos._todo(), p["id"])["como"], "listo")

    def test_several_kinds_at_once_in_one_line(self):
        pedidos.vigila()
        self.llega()
        self.llega(PIDE, "Cotización oficina", adjuntos=())
        self.llega(pide_el(dt.date.today() + dt.timedelta(days=5)), "Mirador del Parque", adjuntos=())
        self.assertEqual(pedidos.vigila(), 3)
        self.assertTrue(espera(lambda: not pedidos._VIVOS))
        self.assertEqual(pedidos.toca()[0]["texto"], "Han llegado 3 correos que piden algo: 1 con observaciones, 1 solicitud de presupuesto y 1 que pregunta por una entrega.")


class ResponderTests(Con):
    def escrita(self, texto, quiere="", **mas):
        p = self.pregunta(**mas)
        self.claude(dicho({"respuesta": texto}))
        return self.pide_a(p, "consta_escribe", dicho=quiere)

    def test_the_answer_is_written_with_what_there_is_and_nothing_from_inside(self):
        proyectos.pon("Mirador del Parque")
        tareas.apunta("Corregir el error del caudal", None, "Mirador del Parque")
        self.archivo("Mirador del Parque/Presupuesto secreto.docx")
        p = self.escrita("Estimado Luis:\n\nPodemos entregarlo el [Fecha por confirmar].\n\nSaludos,", "que vamos bien")
        self.assertEqual((p["como"], p["respuesta"][:14], p["ojo"]), ("listo", "Estimado Luis:", "Falta poner la fecha: la dejé marcada."))
        self.assertGreater(p["usd"], 0)
        self.assertEqual(self.novedad["texto"], "La respuesta a Luis Ortega está escrita. Revísala antes de enviarla.")
        pide = json.dumps(self.red.pedidos[-1], ensure_ascii=False)
        self.assertIn("que vamos bien", pide)
        self.assertIn("Presupuesto: hay uno hecho.", pide)
        for no in ("Corregir el error", "secreto"):
            self.assertNotIn(no, pide)
        self.assertEqual(self.salida.enviados, [])

    def test_a_date_in_it_is_pointed_out(self):
        d = dt.date.today() + dt.timedelta(days=6)
        p = self.escrita(f"Estimado Luis:\n\nLo entregamos el {d.day} de {agenda.MESES[d.month - 1]}.\n\nSaludos,", "que sí")
        self.assertEqual(p["ojo"], f"Pone una fecha: {agenda.fecha_larga(d)}. Envíala solo si puedes cumplirla.")

    def test_if_it_fails_what_was_found_stays_and_the_cost_is_counted(self):
        p = self.pregunta()
        self.claude(dicho({"otra": 1}))
        q = self.pide_a(p, "consta_escribe")
        self.assertEqual((q["como"], q["texto"], q["filas"]), ("listo", "Claude no ha podido leerlo. Puedes volver a probar.", p["filas"]))
        self.assertGreater(q["usd"], 0)

    def test_opening_it_takes_it_off_the_list_and_what_is_left_to_confirm_is_said_before_sending(self):
        p = self.escrita("Lo entregamos el [Fecha por confirmar].")
        consultas.desde_ventana({"que": "consta_abierta", "id": p["id"]})
        self.assertEqual(pedidos.pendientes(), [])
        self.assertEqual(consultas._suyo(p["id"])["respuesta"], "Lo entregamos el [Fecha por confirmar].")
        dicen = [a["dice"] for a in despacho.antes({"texto": "Va el [Fecha por confirmar].", "para": LUIS[1]})["avisos"]]
        self.assertIn("El correo todavía pone «[Fecha por confirmar]».", dicen)

    def test_the_delivery_goes_to_the_agenda_once(self):
        p = self.pregunta()
        q = self.pide_a(p, "consta_apunta", para=self.dia.isoformat())
        self.assertTrue(q["apuntada"].startswith("Tarea apuntada"), q["apuntada"])
        t, = tareas._todo()["tareas"]
        self.assertEqual((t["texto"], t["para"]), ("Entregar lo que piden: mirador parque", self.dia.isoformat()))
        self.pide_a(p, "consta_apunta", para=self.dia.isoformat())
        self.assertEqual(len(tareas._todo()["tareas"]), 1)
        self.cae("PEDIDO_ORDEN", pedidos.apunta, p["id"], {"titulo": "x"})

    def test_without_claude_it_looks_but_does_not_write(self):
        p = self.pregunta()
        with mock.patch.object(pedidos.encargos, "_PRINCIPAL", [None]):
            self.cae("PEDIDO_CLAVE", consultas.desde_ventana, {"que": "consta_escribe", "id": p["id"]})
        self.cae("CONSULTA_ORDEN", consultas.desde_ventana, {"que": "consta_nada", "id": p["id"]})

    def test_asked_by_voice(self):
        self.assertNotIn("entrega", pedidos.FORMA["properties"]["que_es"]["enum"], "Claude no la elige: la reconoce este PC")
        n = self.llega(pide_el(dt.date.today() + dt.timedelta(days=4)), "Mirador del Parque", adjuntos=())
        self.assertIn("Miro qué consta", pedidos.dice({"numero": n, "clase": "entrega"}))
        self.assertEqual(self.acaba()["como"], "listo")
        self.assertEqual(self.red.pedidos, [])
