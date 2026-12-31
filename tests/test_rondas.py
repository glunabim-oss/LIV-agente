"""Una ronda de observaciones contra la anterior (nucleo/rondas.py). Lo que se vigila: que solo se compare con las del mismo proyecto, que
callar no se cuente como aprobar, que lo contestado salga de lo que apunto la persona y que lo viejo se conserve sin estorbar."""
import datetime as dt
import json
import time
from unittest import mock

from nucleo import correo, lugar, observado, pedidos, proyectos, respuestas, rondas, sin_contestar, tareas
from tests.test_pedidos import LUIS, ConPedidos, dicho, leido

UNO = [{"texto": "Acotar el ducto principal", "donde": "CL-03"}, {"texto": "Corregir el caudal del VEX-2", "donde": ""}, {"texto": "Indicar la pendiente", "donde": "CL-05"}]


def otra(*puntos, cerradas=(), **mas):
    return {**leido(**{"proyecto": "Hospital de Talca", **mas}), "puntos": [{"texto": t, "donde": "", "repite": r} for t, r in puntos], "cerradas": list(cerradas)}


class Con(ConPedidos):
    def setUp(self):
        super().setUp()
        proyectos.pon("Hospital de Talca", codigo="ID-0204")
        self.obra = proyectos.nombres()[0]
        self.uno = self.con_uno(leido(puntos=UNO, proyecto="Hospital de Talca"))
        self.dias(self.uno["id"], 20)
        pedidos.apunta(self.uno["id"], {"cuales": [0, 1], "proyecto": self.obra, "para": ""})

    def dias(self, cual, hace):
        """Como si hubiera llegado hace tantos dias."""
        pedidos._cambia(cual, cuando=correo._fecha_corta(dt.datetime.now() - dt.timedelta(days=hace)))

    def segunda(self, d, asunto="Observaciones rev C", de=LUIS):
        """Llega otra y se lee."""
        pedidos.toca()                                         # lo que quedara por contar de la anterior
        self.claude(dicho(d))
        self.llega(asunto=asunto, de=de)
        self.assertEqual(pedidos.vigila(), 1)
        cual = pedidos.toca()[0]["pedido"]["id"]
        pedidos.prepara(cual)
        self.assertTrue(self.hasta(lambda: not pedidos._VIVOS))
        return pedidos.vista_de(pedidos._uno(pedidos._todo(), cual))

    @staticmethod
    def hasta(que):
        from tests.test_programas import espera
        return espera(que)


class CompararTests(Con):
    def test_what_comes_back_what_is_new_and_what_is_no_longer_named(self):
        respuestas.desde_ventana({"que": "respuesta_guarda", "id": self.uno["id"], "puntos": {"0": {"hecho": "Se acotó el tramo.", "lamina": "CL-03_RevC", "estado": "resuelta"}}})
        p = self.segunda(otra(("Falta la cota del ducto principal", "A1"), ("Subir la rejilla 10 cm", ""), cerradas=["a2"]))
        r = p["ronda"]
        dia = f"{dt.date.today() - dt.timedelta(days=20):%d/%m/%Y}"
        self.assertEqual((r["dia"], r["nuevas"], r["cerradas"], r["calla"]), (dia, 1, ["Corregir el caudal del VEX-2"], ["CL-05: Indicar la pendiente"]))
        self.assertEqual(r["repite"], {"0": f"Ya la observó el {dia}. Pusiste «Resuelta», en CL-03_RevC: Se acotó el tramo."})
        self.assertIn("2 puntos, 1 ya te lo había observado.", pedidos._titulo(pedidos._uno(pedidos._todo(), p["id"])))

    def test_claude_is_given_the_earlier_points_as_foreign_text_in_the_same_call(self):
        self.segunda(otra(("Falta la cota", "A1")))
        self.assertEqual(len(self.red.pedidos), 1)
        texto = json.dumps(self.pide(), ensure_ascii=False)
        self.assertIn("LO QUE YA HABÍAN OBSERVADO, sacado de correos anteriores, también de fuera", texto)
        self.assertIn("A1. CL-03: Acotar el ducto principal", texto)
        self.assertIn("repite", json.dumps(self.red.pedidos[0]["output_config"]))

    def test_the_first_round_asks_for_nothing_else(self):
        p = self.segunda(leido(proyecto="Torre Norte"), asunto="Observaciones Torre", de=("Marta Gil", "marta@andes.test"))
        self.assertNotIn("ronda", p)
        self.assertNotIn("YA HABÍAN OBSERVADO", json.dumps(self.pide(), ensure_ascii=False))
        self.assertNotIn("repite", json.dumps(self.red.pedidos[0]["output_config"]))

    def test_the_task_of_a_repeated_one_says_so(self):
        for t in tareas._todo()["tareas"]:
            tareas.cambia(numero=t["id"], hecha=True)
        p = self.segunda(otra(("Falta la cota del ducto", "A1"), ("Otra cosa", "")))
        pedidos.apunta(p["id"], {"proyecto": self.obra, "para": ""})
        una, dos = [t["nota"] for t in tareas._todo()["tareas"] if not t["hecha"]]         # el titulo es el proyecto; el texto va en la nota
        self.assertRegex(una, r"^Falta la cota del ducto\.\nYa la observó el \d\d/\d\d/\d{4}\. Su tarea está hecha\. Del correo de Luis Ortega")
        self.assertTrue(dos.startswith("Otra cosa.\nDel correo de"), dos)
        van = respuestas.desde_ventana({"que": "respuesta", "id": p["id"]})["puntos"]
        self.assertEqual([bool(x["antes"]) for x in van], [True, False])
        self.assertIn("REPETIDA: Ya la observó", respuestas.usa({"correo": p["n"], "hacer": False}))

    def test_if_the_person_says_it_is_another_project_there_is_nothing_to_compare(self):
        p = self.segunda(otra(("Falta la cota", "A1")))
        self.assertIn("ronda", p)
        proyectos.pon("Torre Norte", codigo="ID-0201")
        torre = next(n for n in proyectos.nombres() if "TORRE" in n)
        hecho = pedidos.apunta(p["id"], {"proyecto": torre, "para": ""})
        self.assertNotIn("ronda", hecho)
        self.assertNotIn("Ya la observó", next(t["nota"] for t in tareas._todo()["tareas"] if t["nota"].startswith("Falta la cota")))

    def test_the_third_time_is_counted(self):
        dos = self.segunda(otra(("Falta la cota", "A1")))
        self.dias(dos["id"], 10)
        pedidos.apunta(dos["id"], {"proyecto": self.obra, "para": ""})
        tres = self.segunda(otra(("Sigue faltando la cota", "A1")), asunto="Observaciones rev D")
        self.assertIn("y van 3 veces. Su tarea sigue pendiente.", tres["ronda"]["repite"]["0"])
        self.assertEqual(tres["ronda"]["calla"], [], "solo se cuenta lo que calla de la ultima")

    def test_a_key_that_was_not_given_is_not_believed(self):
        p = self.segunda(otra(("Falta la cota", "Z9"), ("Otra", "<script>"), cerradas=["A9", "B1", 7]))
        self.assertEqual((p["ronda"]["repite"], p["ronda"]["cerradas"], len(p["ronda"]["calla"])), ({}, [], 3))


class CualesTests(Con):
    def ficha(self, **mas):
        return {**pedidos._uno(pedidos._todo(), self.uno["id"]), "id": "x", "hilo": "", "proyecto": "", "asunto": "Obs", "cuando": correo._fecha_corta(dt.datetime.now()), **mas}

    def son(self, **mas):
        return len(rondas.anteriores(self.ficha(**mas), pedidos._todo()["pedidos"]))

    def test_same_project_conversation_or_company(self):
        hilo = "0123456789ab"
        pedidos._cambia(self.uno["id"], hilo=hilo)
        self.assertEqual(self.son(), 1)
        self.assertEqual(self.son(direccion="carmen@hidrotec.test"), 1, "un compañero de la misma empresa")
        self.assertEqual(self.son(direccion="otra@andes.test"), 0)
        self.assertEqual(self.son(direccion="otra@andes.test", hilo=hilo), 1)
        self.assertEqual(self.son(direccion="otra@andes.test", asunto="ID-0204 observaciones"), 1, "lo nombra el asunto")
        self.assertEqual(self.son(proyecto="ID-0201 TORRE NORTE"), 0, "la misma empresa, otro proyecto")
        self.assertEqual(self.son(cuando=correo._fecha_corta(dt.datetime.now() - dt.timedelta(days=30))), 0, "es de antes")

    def test_two_people_with_a_public_address_are_not_the_same_company(self):
        pedidos._cambia(self.uno["id"], direccion="luis@gmail.com")
        self.assertEqual((self.son(direccion="ana@gmail.com"), self.son(direccion="luis@gmail.com")), (0, 1))


class GuardarTests(Con):
    def test_an_old_round_is_kept_lean_and_the_rest_goes(self):
        ahora = time.time()
        with pedidos._CERROJO:
            todo = pedidos._todo()
            todo["pedidos"][0].update(vez=ahora - 100 * 86400, propone={"puntos": {}}, respuesta="Recibido")
            todo["pedidos"] += [{**todo["pedidos"][0], "id": "v1", "vez": ahora - 400 * 86400}, {**todo["pedidos"][0], "id": "v2", "clase": "presupuesto"}, {**todo["pedidos"][0], "id": "v3", "como": "fuera"}]
            pedidos._guarda(todo)
        p, = pedidos._todo()["pedidos"]
        self.assertEqual((p["id"], len(p["puntos"]), "propone" in p, "respuesta" in p), (self.uno["id"], 3, False, False))
        self.assertEqual(pedidos.vista_de(p)["como"], "hecho")
        self.assertEqual(sin_contestar._abiertos([p]), [], "no se le sigue mirando el correo")
        with mock.patch.object(observado, "limpia") as limpia, mock.patch.object(observado, "guarda"):
            pedidos._MIRADO_PLANOS[0] = -1000.0
            pedidos.guarda_planos()
        limpia.assert_called_once_with([])                    # sus copias de planos se quitan a su plazo de siempre
        self.assertFalse(lugar.danado("PEDIDOS"))

    def test_another_round_is_the_answer_they_were_waiting_for(self):
        todos = pedidos._todo()["pedidos"]
        p, desde = todos[0], time.time() - 10 * 86400
        self.assertFalse(sin_contestar._otra_ronda(p, todos, desde))
        nueva = {**p, "id": "x", "cuando": correo._fecha_corta(dt.datetime.now()), "direccion": "otra@andes.test"}
        self.assertTrue(sin_contestar._otra_ronda(p, [*todos, nueva], desde))
        self.assertFalse(sin_contestar._otra_ronda(p, [*todos, {**nueva, "proyecto": "ID-0201 TORRE NORTE"}], desde))
