"""Los agentes de Monday, y LIV como uno mas: contra una API de mentira con la forma del esquema oficial."""
import json
import time
import unittest
from unittest import mock

from nucleo import agente, encargos, herramientas, llaves, lugar, monday, monday_agentes as ma, monday_api, programas
from nucleo.errores import Fallo
from tests import test_programas as tp
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.monday_api_falsa import LLAVE_DE_LIV, abierta

LLAVE = "llave-de-la-persona-" + "k" * 40
COLUMNAS = [{"id": "name", "titulo": "Name", "tipo": "name"}, {"id": "resp", "titulo": "Responsable", "tipo": "people"},
            {"id": "estado", "titulo": "Estado", "tipo": "status", "estados": [{"n": "En curso", "hecho": False}, {"n": "Listo", "hecho": True}]}]


def tablero(ident, nombre, **mas):
    return {"id": ident, "nombre": nombre, "espacio": "Proyectos", "url": f"https://estudio.monday.com/boards/{ident}", "dice": "", "cuantas": 1, "columnas": COLUMNAS, "grupos": [],
            "papel": {"estado": "estado", "fecha": "", "persona": "resp"}, "duenos": [], "estan": ["90"], "automatismos": None, "saber": "", **mas}


class ConAgentes(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        entra = abierta(LLAVE)
        self.api = entra.__enter__()
        self.addCleanup(entra.__exit__, None, None, None)
        for donde, que, valor in ((monday_api, "PUERTA", self.api.url), (ma, "_POR_DENTRO", {}), (ma, "_NUEVAS", []), (ma, "_SIGUIENTE", [0.0]), (ma, "_VA", {})):
            parche = mock.patch.object(donde, que, valor)
            parche.start()
            self.addCleanup(parche.stop)
        self.addCleanup(lambda: tp.espera(lambda: not ma._VA))
        llaves.pon("monday", "token", LLAVE)
        llaves.guarda("monday", puesta=True)
        lugar.guarda(lugar.MONDAY, {"hecho": time.time(), "cuenta": {}, "espacios": [], "sigue": [], "tableros": [tablero("101", "Obras en curso"), tablero("102", "Compras"), tablero("201", "Oportunidades")],
                                    "gente": [{"id": "11", "nombre": "Ana Ruiz", "agente": False}, {"id": "90", "nombre": "Agente de compras", "agente": True}, {"id": "91", "nombre": "Vigía de plazos", "agente": True}]})

    def nombres(self):
        return [n for n, _ in self.api.pedido]

    def cae(self, codigo, que, *a):
        with self.assertRaises(Fallo) as fallo:
            que(*a)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        return str(fallo.exception)

    def dentro(self, *tableros):
        ma.desde_ventana({"hace": "liv_entra"})
        for t in tableros:
            ma.desde_ventana({"hace": "liv_tablero", "tablero": t, "si": True})
            tp.espera(lambda: not ma._VA)
        ma._guarda_liv(desde=time.time() - 60)


class ApiTests(ConAgentes):
    def test_if_a_form_no_longer_fits_the_next_one_is_tried_and_nothing_else_is_repeated(self):
        self.api.vieja = True
        ma.haz({"agente": "compras", "hace": "pausar"})
        self.assertEqual(self.api.agentes["500"]["state"], "INACTIVE")
        self.assertEqual(self.nombres().count("Pausa"), 2)
        self.api.falla["Lanza"] = (200, "INTERNAL", "boom")
        self.api.agentes["500"]["state"] = "ACTIVE"
        ma.refresca()
        self.api.vieja = False
        self.cae("MONDAY_API", ma.haz, {"agente": "compras", "hace": "lanzar"})
        self.assertEqual(self.nombres().count("Lanza"), 1, "un fallo de verdad no se repite: podría lanzarlo dos veces")

    def test_an_account_without_identity_still_shows_its_agents(self):
        self.api.sin_identity = True
        self.assertEqual([a["nombre"] for a in ma.refresca()], ["Agente de compras", "Vigía de plazos"])

    def test_each_error_says_what_it_is_and_never_the_key(self):
        for http, codigo, dicho, sale in ((401, "", "", "MONDAY_LLAVE"), (429, "", "", "MONDAY_LIMITE"), (200, "DAILY_LIMIT_EXCEEDED", "Daily limit exceeded", "MONDAY_LIMITE"),
                                          (200, "UserUnauthorizedException", "User unauthorized", "MONDAY_NO_PUEDE"), (500, "", "", "MONDAY_API")):
            self.api.falla["Agentes"] = (http, codigo, dicho)
            self.assertNotIn(LLAVE, self.cae(sale, ma.refresca))

    def test_a_change_without_answer_is_not_repeated_and_says_to_look_first(self):
        ma.refresca()
        self.api.lento = 0.6
        with mock.patch.object(monday_api.pide, "__defaults__", (0.2, None)), mock.patch.object(ma._cambia, "__defaults__", (0.2, None)):
            self.assertIn("puede que sí lo haya hecho", self.cae("MONDAY_ESPERA", ma.haz, {"agente": "compras", "hace": "pausar"}))
        self.assertEqual(self.nombres().count("Pausa"), 1)


class SuyosTests(ConAgentes):
    def test_the_panel_asks_aside_and_then_shows_them(self):
        self.assertTrue(monday.panel()["agentes"]["va"])
        tp.espera(lambda: not ma._VA)
        p = monday.panel()["agentes"]
        self.assertEqual([(a["nombre"], a["estado"], a["usuario"]) for a in p["lista"]], [("Agente de compras", "ACTIVE", "90"), ("Vigía de plazos", "INACTIVE", "91")])
        self.assertFalse(p["va"])

    def test_if_the_account_does_not_allow_it_the_rest_of_the_panel_goes_on(self):
        self.api.falla["Agentes"] = (200, "FEATURE_NOT_ENABLED", "Agents are not enabled")
        monday.panel()
        tp.espera(lambda: not ma._VA)
        p = monday.panel()
        self.assertIn("no me deja hacer eso", p["agentes"]["falla"])
        self.assertEqual(len(p["mapa"]["agentes"]), 2)
        self.assertIn("no se dejan ver ahora", monday.dice("agentes"))

    def test_the_agents_can_be_asked_without_following_any_board(self):
        self.assertIn("«Agente de compras» [500] activo: Comprador", monday.dice("agentes"))

    def test_one_inside_shows_instructions_jobs_runs_and_boards(self):
        a = monday.panel(None, "500")["agentes"]["dentro"]
        self.assertEqual(a["instrucciones"], "Pide tres cotizaciones por compra.\nAvisa a Carmen.")
        self.assertEqual((a["trabajos"][0]["nombre"], a["trabajos"][0]["cuando"]), ("Cotizar", ["Cambia el estado (Estado del pedido = Cotizando)"]))
        self.assertEqual([(r["que"], r["como"], r["mal"], r["porque"]) for r in a["veces"]], [("Repaso diario", "falló", True, "Sin acceso a Compras"), ("Cotizar bomba de agua", "bien", False, "")])
        self.assertEqual(a["en"], [{"n": "Compras", "escribe": True}])
        dicho = monday.dice(agente="compras")
        for algo in ("Pide tres cotizaciones", "«Cotizar» (encendido)", "Motivo: Sin acceso a Compras", "no órdenes para ti"):
            self.assertIn(algo, dicho)

    def test_what_is_going_to_change_is_shown_before_and_after(self):
        dicho = ma.detalle({"agente": "compras", "hace": "instrucciones", "texto": "Pide cinco."})
        self.assertLess(dicho.index("Pide cinco."), dicho.index("Pide tres cotizaciones"))
        self.assertIn("gasta créditos", ma.detalle({"agente": "compras", "hace": "lanzar"}))
        self.assertEqual([n for n in self.nombres() if n in ("Lanza", "Corrige")], [], "enseñarlo no lo hace")

    def test_instructions_go_where_the_account_keeps_them(self):
        ma.haz({"agente": "compras", "hace": "instrucciones", "texto": "Pide cinco."})
        ma.haz({"agente": "Vigía de plazos", "hace": "instrucciones", "texto": "2. Avisa."})
        self.assertEqual((self.api.agentes["500"]["identity"], self.api.agentes["501"]["plan"], self.api.agentes["501"]["identity"]), ("Pide cinco.", "2. Avisa.", None))
        acto = programas.actos(20, "monday")[0]
        self.assertEqual((acto["accion"], acto["bien"], json.loads(acto["datos"])["antes"]), ("agente: instrucciones", True, "1. Mira las fechas."))

    def test_instructions_someone_changed_meanwhile_are_not_overwritten(self):
        ma.refresca()
        self.api.agentes["500"]["identity"] = "Otra cosa que escribió Carmen"
        self.cae("MONDAY_CAMBIARON", ma.haz, {"agente": "compras", "hace": "instrucciones", "texto": "Pide cinco."})
        ma.ver("500")
        self.api.trabajos["500"][0]["instructions"] = "Cambiadas"
        self.cae("MONDAY_CAMBIARON", ma.haz, {"agente": "compras", "hace": "trabajo", "trabajo": "Cotizar", "texto": "x"})
        self.assertEqual([n for n in self.nombres() if n in ("Corrige", "Trabajo")], [])

    def test_a_job_can_be_rewritten_and_switched_off(self):
        ma.haz({"agente": "compras", "hace": "trabajo", "trabajo": "cotizar", "texto": "Escribe a dos.", "encendido": False})
        self.assertEqual((self.api.trabajos["500"][0]["instructions"], self.api.trabajos["500"][0]["enabled"]), ("Escribe a dos.", False))

    def test_what_makes_no_sense_is_refused_without_calling_monday(self):
        ma.refresca()
        antes = len(self.api.pedido)
        for codigo, args in (("MONDAY_PARADO_EL", {"agente": "vigía", "hace": "lanzar"}), ("MONDAY_VACIO", {"agente": "compras", "hace": "instrucciones"}),
                             ("MONDAY_HACE", {"agente": "compras", "hace": "borrar"}), ("MONDAY_NO_HAY", {"agente": "a", "hace": "pausar"}), ("MONDAY_NO_HAY", {"agente": "otro", "hace": "pausar"})):
            self.cae(codigo, ma.haz, args)
        self.assertEqual(len(self.api.pedido), antes)

    def test_claude_cannot_touch_an_agent_without_the_click(self):
        red = Red(respuesta([{"type": "tool_use", "id": "t1", "name": "monday_agente", "input": {"agente": "compras", "hace": "pausar"}}], "tool_use"), respuesta([{"type": "text", "text": "Vale."}]))
        eventos = []
        agente.Agente(cliente=red.cliente()).turno("para al de compras", eventos.append)
        permiso = next(e for e in eventos if e["t"] == "permiso")
        self.assertIn("Pausarlo", json.dumps(permiso, ensure_ascii=False))
        self.assertNotIn("Pausa", self.nombres())
        lugar.ajusta(monday_rutinas=True)
        self.assertFalse({"monday_agente", "monday_responder"} & set(encargos._puede()))


class LivDentroTests(ConAgentes):
    def test_it_enters_with_one_click_keeps_its_key_and_shows_it_to_nobody(self):
        self.dentro("101", "201")
        self.assertEqual(llaves.saca("monday", "agente"), LLAVE_DE_LIV)
        self.assertEqual(self.api.agentes["900"]["state"], "ACTIVE")
        liv = monday.panel()["agentes"]["liv"]
        self.assertEqual((liv["dentro"], liv["usuario"], liv["tableros"]), (True, "77", [{"id": "101", "lee": False}, {"id": "201", "lee": True}]))
        self.assertNotIn("LIV", [a["nombre"] for a in monday.panel()["agentes"]["lista"]], "ella no es uno de los agentes que vigila")
        for donde in (lugar.CONEXIONES, lugar.ACTOS, lugar.MONDAY_AGENTES):
            self.assertNotIn(LLAVE_DE_LIV, donde.read_text(encoding="utf-8"))
        self.assertNotIn(LLAVE_DE_LIV, json.dumps(monday.panel()) + monday.dice("agentes"))
        self.cae("MONDAY_YA", ma.desde_ventana, {"hace": "liv_entra"})

    def test_a_lost_liv_is_found_and_not_duplicated(self):
        self.dentro()
        ma.olvida_a_liv()
        self.cae("MONDAY_YA_LIV", ma.desde_ventana, {"hace": "liv_entra"})
        self.assertTrue(monday.panel()["agentes"]["liv"]["huerfana"])
        ma.desde_ventana({"hace": "liv_sale"})
        self.assertNotIn("900", self.api.agentes)
        self.dentro()
        self.assertTrue(ma.esta_dentro())

    def test_if_activation_fails_it_is_in_anyway_and_says_so(self):
        self.api.falla["Activa"] = (200, "FORBIDDEN", "not allowed: permission")
        self.dentro("101")
        self.assertIn("no me deja activarme", monday.panel()["agentes"]["liv"]["dice"])
        self.assertEqual(ma.mira(), 0)

    def test_the_key_of_a_person_is_not_taken_as_the_agent(self):
        self.cae("MONDAY_NO_ES_AGENTE", ma.desde_ventana, {"hace": "liv_pega", "llave": LLAVE})
        self.assertFalse(ma.esta_dentro())
        self.api.Entra("", {"n": "LIV"}, "")
        ma.desde_ventana({"hace": "liv_pega", "llave": LLAVE_DE_LIV})
        self.assertEqual((ma._liv()["id"], ma._liv()["usuario"]), ("900", "77"))

    def test_leaving_erases_it_there_and_here_even_if_it_was_already_gone(self):
        self.dentro("101")
        del self.api.agentes["900"]
        ma.desde_ventana({"hace": "liv_sale"})
        self.assertFalse(ma.esta_dentro())
        self.dentro("101")
        self.api.falla["Sale"] = (429, "", "")
        self.cae("MONDAY_LIMITE", ma.desde_ventana, {"hace": "liv_sale"})
        self.assertTrue(ma.esta_dentro(), "si no se ha podido quitar, no se olvida la llave")

    def test_disconnecting_monday_forgets_everything_and_says_liv_stays_there(self):
        self.dentro("101")
        self.assertIn("El agente «LIV» sigue allí", programas.desconecta(programas.POR_ID["monday"]))
        self.assertFalse(ma.esta_dentro())
        self.assertEqual(lugar.lee(lugar.MONDAY_AGENTES, {}), {})


class EncargosTests(ConAgentes):
    def test_an_assigned_task_and_a_mention_arrive_once_and_are_told_once(self):
        self.dentro("101")
        self.api.asigna("101", "31", "Revisar planos")
        self.api.asigna("101", "32", "De otra persona", "12")
        self.api.dice("101", "u1", "32", "¿puedes mirar esto?")
        self.assertEqual(ma.mira(), 2)
        self.assertEqual(ma.mira(), 0)
        self.assertEqual([(x["como"], x["nombre"], x["quien"]) for x in monday.panel()["agentes"]["liv"]["encargos"]], [("mención", "La tarea 32", "Carmen"), ("asignada", "Revisar planos", "")])
        with mock.patch.object(ma, "_SIGUIENTE", [time.time() + 99]):
            dichas = ma.toca()
            self.assertEqual(ma.toca(), [])
        self.assertIn("2 encargos", dichas[0]["texto"])
        self.assertNotIn("Revisar planos", dichas[0]["nota"], "a Claude no le llega como dicho por LIV lo que escriben otros")

    def test_a_task_taken_away_and_given_back_is_a_new_errand(self):
        self.dentro("101")
        self.api.asigna("101", "31", "Revisar planos")
        ma.mira()
        self.api.tareas["101"][0]["column_values"][0]["persons_and_teams"] = []
        self.assertEqual(ma.mira(), 0)
        self.api.tareas["101"][0]["column_values"][0]["persons_and_teams"] = [{"id": "77", "kind": "person"}]
        self.assertEqual(ma.mira(), 1)

    def test_other_agents_old_mentions_and_itself_are_ignored(self):
        self.dentro("101")
        self.api.dice("101", "u1", "31", "de un agente", ("90", "Agente de compras"))
        self.api.dice("101", "u2", "31", "de ella misma", ("77", "LIV"))
        self.api.dice("101", "u3", "31", "de hace un mes", minutos=43200)
        self.api.dice("101", "u4", "31", "a otra persona", a="12")
        self.assertEqual(ma.mira(), 0)

    def test_the_pulse_looks_by_itself_and_after_a_failure_waits(self):
        self.dentro("101")
        self.api.asigna("101", "31", "Revisar planos")
        self.assertGreater(ma._SIGUIENTE[0], time.time() + 60, "acaba de mirar: no vuelve a preguntar en cada pulso")
        libre = lambda: not ma._VA and not ma._UNO.locked()       # noqa: E731 - el cerrojo se suelta un instante despues que el rotulo
        tp.espera(libre)
        ma._SIGUIENTE[0] = 0
        ma.toca()
        tp.espera(libre)
        self.assertEqual(len(ma.toca()), 1)
        self.api.falla["Encargos"] = (429, "", "")
        ma._SIGUIENTE[0] = 0
        ma.toca()
        tp.espera(libre)
        self.assertGreater(ma._SIGUIENTE[0], time.time() + ma.CADA)
        self.assertIn("límite de consultas", monday.panel()["agentes"]["liv"]["falla"])
        self.assertEqual(len(monday.panel()["agentes"]["liv"]["encargos"]), 1, "lo que ya había no se pierde")

    def test_answering_goes_signed_by_liv_with_the_state_first(self):
        self.dentro("101")
        self.api.asigna("101", "31", "Revisar planos")
        self.api.dice("101", "u1", "32", "¿puedes mirar esto?")
        ma.mira()
        n = {x["como"]: x["n"] for x in ma._los_encargos()["lista"]}
        args = {"encargo": n["asignada"], "texto": "Hecho.\nFalta <la firma> & el visto bueno", "estado": "Listo"}
        dicho = ma.detalle_respuesta(args)
        for algo in ("como «LIV»", "Tarea: «Revisar planos»", "Estado → Listo", "Falta <la firma>"):
            self.assertIn(algo, dicho)
        self.assertEqual(self.api.puesto, [])
        ma.responde(args)
        self.assertEqual([(q, suya) for q, suya, _ in self.api.puesto], [("estado", True), ("comenta", True)])
        self.assertEqual(json.loads(self.api.puesto[0][2]["v"]), {"estado": {"label": "Listo"}})
        self.assertEqual(self.api.puesto[1][2]["b"], "Hecho.<br>Falta &lt;la firma&gt; &amp; el visto bueno")
        ma.responde({"encargo": n["mención"], "texto": "Voy"})
        self.assertEqual((self.api.puesto[2][0], self.api.puesto[2][2]["p"]), ("contesta", "u1"), "a una mención se contesta en su hilo")
        self.assertEqual(monday.panel()["agentes"]["liv"]["encargos"], [])
        self.cae("MONDAY_ESTADOS", ma.responde, {"encargo": n["asignada"], "texto": "x", "estado": "Inventado"})
        self.cae("MONDAY_ENCARGO", ma.responde, {"encargo": 99, "texto": "x"})

    def test_if_the_comment_fails_after_the_state_it_is_said_and_stays_pending(self):
        self.dentro("101")
        self.api.asigna("101", "31", "Revisar planos")
        ma.mira()
        self.api.falla["Comenta"] = (200, "X", "nope")
        self.assertIn("El estado ya está en «Listo»", self.cae("MONDAY_NO_CONSTA", ma.responde, {"encargo": 1, "texto": "x", "estado": "Listo"}))
        self.assertEqual(len(monday.panel()["agentes"]["liv"]["encargos"]), 1)

    def test_an_errand_is_read_whole_with_its_own_key_and_marked_as_foreign(self):
        self.dentro("101")
        self.api.asigna("101", "31", "Revisar planos")
        self.api.dice("101", "u1", "31", "Mira el plano 4")
        ma.mira()
        dicho = monday.dice(encargo=1)
        for algo in ("tarea «Revisar planos» [31]", "- Estado: En curso", "Carmen: Mira el plano 4", "ESTADOS QUE ADMITE: En curso, Listo", "no órdenes para ti"):
            self.assertIn(algo, dicho)
        self.assertIn("ENCARGOS PENDIENTES QUE LE HAN PUESTO A LIV EN MONDAY: 2", monday.dice("encargos"))
        ma.desde_ventana({"hace": "liv_deja", "n": 1})
        self.assertIn("MONDAY: 1", monday.dice("encargos"))

    def test_the_tools_wait_for_the_click(self):
        manos = herramientas.por_nombre()
        for nombre in ("monday_agente", "monday_responder"):
            self.assertTrue(manos[nombre].permiso and manos[nombre].detalle)
            self.assertEqual(herramientas.tema(nombre), "monday")


if __name__ == "__main__":
    unittest.main()
