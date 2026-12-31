"""«Trabajar» por carpetas y chats: cada trabajo con su conversacion, guardada, y sin mezclarse con las otras."""
import json
import threading
import time
import unittest
from unittest import mock

from nucleo import trabajos_vista, hoja, agente, copia, diario, encargos, herramientas, hilo, lugar, maquetas, sketchup_mcp, programas, proyectos, taller, trabajos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, png, respuesta
from tests.test_agente import usa
from tests.test_servidor import Caso, Falsos

ORDEN = {"orden": "Stop-Process -Name chrome", "para_que": "cerrar Chrome"}
CAPAS = {"programa": "autocad", "herramienta": "dwg_list_layers", "datos": {}}


def dice(texto):
    return respuesta([{"type": "text", "text": texto}])


class Guardado(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def falla(self, codigo, hace, *a, **k):
        with self.assertRaises(Fallo) as visto:
            hace(*a, **k)
        self.assertEqual(visto.exception.code, codigo)
        return str(visto.exception)

    def test_a_chat_is_named_after_what_was_asked(self):
        for dicho, titulo in (("Oye LIV, por favor, limpia el plano y céntralo", "Limpia el plano y céntralo"),
                              ("necesito limpiar el plano. Luego lo escalas", "Limpiar el plano"),
                              ("vamos a modelar una caldera", "Modelar una caldera"), ("hola", "Hola"), ("oye liv, ¿qué capas tiene el plano?", "¿Qué capas tiene el plano?"), ("   ", "Trabajo nuevo"),
                              ("escala 1.50 del plano", "Escala 1.50 del plano")):
            self.assertEqual(trabajos.titulo_de(dicho), titulo)
        largo = trabajos.titulo_de("modela la caldera de condensación con todas sus conexiones y sus soportes de pared")
        self.assertTrue(len(largo) <= 49 and largo.endswith("…"), largo)

    def test_folders_hold_chats_and_deleting_one_never_deletes_them(self):
        una = trabajos.haz({"hace": "carpeta", "nombre": "  Torre   Norte "})["carpeta"]
        chat = trabajos.nuevo("limpia el plano", una)["id"]
        suelto = trabajos.nuevo("otra cosa")["id"]
        d = trabajos_vista.panel()
        self.assertEqual([c["nombre"] for c in d["carpetas"]], ["Torre Norte"])
        self.assertEqual({c["id"]: c["carpeta"] for c in d["chats"]}, {chat: una, suelto: ""})
        self.falla("CARPETA_REPETIDA", trabajos.haz, {"hace": "carpeta", "nombre": "TORRE NORTE"})
        self.falla("TRABAJO_SIN_NOMBRE", trabajos.haz, {"hace": "carpeta", "nombre": "  "})
        trabajos.haz({"hace": "mueve", "id": suelto, "carpeta": una})
        trabajos.haz({"hace": "titulo", "id": suelto, "titulo": "Cubicación"})
        trabajos.haz({"hace": "carpeta_nombre", "id": una, "nombre": "Torre Norte, piso 2"})
        self.assertEqual([c["titulo"] for c in trabajos_vista.panel()["chats"] if c["carpeta"] == una and c["id"] == suelto], ["Cubicación"])
        trabajos.haz({"hace": "carpeta_borra", "id": una})
        d = trabajos_vista.panel()
        self.assertEqual((d["carpetas"], {c["carpeta"] for c in d["chats"]}, len(d["chats"])), ([], {""}, 2))
        self.falla("TRABAJO_NADA", trabajos.haz, {"hace": "mueve", "id": suelto, "carpeta": una})
        self.falla("TRABAJO_QUE", trabajos.haz, {"hace": "vuela", "id": suelto})

    def test_a_folder_named_like_a_project_is_that_project(self):
        proyectos.pon("ID-0160 Loteo Norte")
        una = trabajos.haz({"hace": "carpeta", "nombre": "id-0160 loteo norte"})["carpeta"]
        self.assertEqual(trabajos_vista.panel()["carpetas"], [{"id": una, "nombre": "ID-0160 LOTEO NORTE", "proyecto": True}])
        self.assertEqual(trabajos.nuevo("limpia el plano del Loteo Norte")["carpeta"], una, "va solo a la carpeta del proyecto que nombra")
        self.assertEqual(trabajos.nuevo("limpia el plano")["carpeta"], "")
        self.assertIn("ID-0160 LOTEO NORTE", trabajos_vista.rastro(trabajos.nuevo("mide", una)["id"]))

    def test_what_a_chat_has_cost_counts_everything_done_for_it(self):
        chat = trabajos.nuevo("limpia el plano")["id"]
        for turno, dicho in (("tu_1", "limpia el plano"), ("tu_2", "y centralo")):
            hoja.empieza(chat, turno, dicho)
            trabajos.acaba(chat, turno, [{"t": "texto", "d": "ya"}, {"t": "fin", "como": "completo", "usd": 0.02}])
        trabajos.llega(chat, [{"t": "texto", "d": "El modelo esta."}], 0.5)      # lo que se le encargo aparte
        r = trabajos_vista.resumen(chat)
        self.assertEqual((r["usd"], r["veces"], bool(r["empezo"])), (0.54, 2, True))
        self.assertEqual(taller.panel()["chat"], None, "sin un chat abierto no hay cuenta que ensenar")
        with hilo.dentro(chat):
            self.assertEqual(taller.panel()["chat"]["usd"], 0.54)

    def test_what_happened_comes_back_and_a_cut_turn_says_so(self):
        chat = trabajos.nuevo("limpia el plano")["id"]
        hoja.empieza(chat, "tu_1", "limpia el plano")
        trabajos.acaba(chat, "tu_1", [{"t": "texto", "d": "Voy"}, {"t": "texto", "d": " a ello."}, {"t": "sigue", "usd": 1}, {"t": "voz", "n": 3},
                                      {"t": "permiso", "n": 1, "ve": "limpiar", "huella": "x"}, {"t": "accion", "ve": "mirar capas", "ok": True, "tema": "conexiones"},
                                      {"t": "fin", "como": "completo", "usd": 0.02, "mes": 9}])
        hoja.empieza(chat, "tu_2", "y céntralo")
        with hoja.ruta(chat).open("a", encoding="utf-8") as f:
            f.write('{"turno": "tu_3", "dic')                     # LIV se cerro escribiendo
        d = trabajos_vista.abre(chat)
        self.assertEqual(d["turnos"][0], {"turno": "tu_1", "dicho": "limpia el plano", "eventos": [
            {"t": "texto", "d": "Voy a ello."}, {"t": "accion", "ve": "mirar capas", "ok": True}, {"t": "fin", "como": "completo", "usd": 0.02}]})
        self.assertEqual((d["turnos"][1]["dicho"], d["turnos"][1]["eventos"][0]["d"], len(d["turnos"])), ("y céntralo", trabajos_vista.CORTADO, 2))
        self.assertEqual(len(trabajos_vista.abre(chat, marcha="tu_2")["turnos"]), 1, "el que esta en marcha lo cuenta la sesion")
        self.assertEqual(trabajos_vista.panel()["chats"][0]["usd"], 0.02)

    def test_a_long_chat_opens_by_its_end(self):
        chat = trabajos.nuevo("uno")["id"]
        for n in range(trabajos_vista.ENSENA + 5):
            hoja.empieza(chat, f"tu_{n}", f"paso {n}")
            trabajos.acaba(chat, f"tu_{n}", [{"t": "texto", "d": "hecho"}])
        d = trabajos_vista.abre(chat)
        self.assertEqual((d["antes"], len(d["turnos"]), d["turnos"][-1]["dicho"]), (5, trabajos_vista.ENSENA, f"paso {trabajos_vista.ENSENA + 4}"))
        self.assertEqual(trabajos_vista.abre(chat, entero=True)["antes"], 0)
        antes = trabajos_vista.rastro(chat)
        self.assertIn("Empezó pidiendo: paso 0", antes)
        self.assertNotIn("paso 20\n", antes)

    def test_a_deleted_chat_leaves_nothing_on_the_disk(self):
        chat = trabajos.nuevo("uno")["id"]
        hoja.empieza(chat, "tu_1", "uno")
        self.falla("OCUPADA", trabajos.haz, {"hace": "borra", "id": chat}, chat)
        trabajos.haz({"hace": "borra", "id": chat})
        self.assertEqual((trabajos_vista.panel()["chats"], list(lugar.CHATS.iterdir())), ([], []))
        self.falla("TRABAJO_NADA", trabajos_vista.abre, chat)
        for malo in ("../../clave", "t_..", "", None):
            self.falla("TRABAJO_NADA", hoja.ruta, malo)

    def test_they_go_in_the_daily_copy(self):
        chat = trabajos.nuevo("uno")["id"]
        hoja.empieza(chat, "tu_1", "uno")
        dentro, _ = copia._dentro()
        self.assertIn("trabajos.json", dentro)
        self.assertIn(f"chats/{chat}.jsonl", dentro)

    def test_the_program_belongs_to_each_chat(self):
        uno, otro = trabajos.nuevo("a")["id"], trabajos.nuevo("b", programa="revit")["id"]
        taller.elige("sketchup")                                   # fuera de un chat: con el que empezara el siguiente
        with hilo.dentro(uno):
            taller.elige("autocad")
            programas.apunta(programas.POR_ID["autocad"], "dwg_list_layers", "mira", True)
            self.assertEqual([a["bien"] for a in taller.panel()["actos"]], [True])
        with hilo.dentro(otro):
            self.assertEqual((taller.elegido(), taller.panel()["actos"]), ("revit", []))
        self.assertEqual((taller.elegido(), trabajos.programa(uno)), ("sketchup", "autocad"))


class ChatsTests(Caso):
    """Desde la ventana, con Claude de mentira."""
    def dile(self, texto, donde, **mas):
        return self.turno(dato={"texto": texto}, mas={"X-Hilo": donde, **mas})

    def pedido(self, n=-1):
        p = self.red.pedidos[n]
        return p["system"], json.dumps(p["messages"], ensure_ascii=False)

    def test_each_chat_has_its_own_conversation(self):
        self.abre(dice("Limpio."), dice("Modelo."), dice("Sigo limpio."), dice("Hola."))
        una = self.dice("trabajo", {"hace": "carpeta", "nombre": "Torre Norte"})[1]["carpeta"]
        eventos = self.dile("limpia el plano ALFA", "nuevo", **{"X-Carpeta": una})
        a = eventos[0]["trabajo"]
        self.assertEqual((eventos[0]["t"], a["titulo"], a["carpeta"], a["como"]), ("trabajo", "Limpia el plano ALFA", una, "marcha"))
        b = self.dile("modela la caldera BETA", "nuevo")[0]["trabajo"]["id"]
        self.assertNotIn("ALFA", "".join(self.pedido()), "lo de un trabajo no llega a otro")
        self.dile("y ahora céntralo", a["id"])
        sistema, hablado = self.pedido()
        self.assertIn("ALFA", hablado)
        self.assertNotIn("BETA", sistema + hablado)
        self.dile("hola", "liv")
        con_ella = "".join(self.pedido())
        self.assertIn("«Limpia el plano ALFA»", con_ella, "ella sabe que chats hay")
        self.assertFalse([x for x in ("limpia el plano ALFA", "céntralo", "Limpio.") if x in con_ella], "pero no lo que se habla en ellos")
        d = self.dice("trabajos")[1]
        self.assertEqual({c["id"]: c["como"] for c in d["chats"]}, {a["id"]: "", b: ""})
        visto = self.dice("trabajo_abre", {"id": a["id"]})[1]
        self.assertEqual([t["dicho"] for t in visto["turnos"]], ["limpia el plano ALFA", "y ahora céntralo"])
        self.assertEqual(self.dice("sesion")[1]["turno"]["hilo"], "liv")

    def test_a_chat_goes_on_after_closing_liv(self):
        self.abre(dice("Quedan tres capas."))
        chat = self.dile("limpia el plano", "nuevo")[0]["trabajo"]["id"]
        self.abre(dice("Sí."))                                     # otra LIV, con lo que hay en el disco
        self.dile("¿seguimos?", chat)
        sistema, hablado = self.pedido()
        self.assertIn("limpia el plano", sistema)
        self.assertIn("Quedan tres capas.", sistema)
        self.assertNotIn("¿seguimos?", sistema, "lo de ahora no se le cuenta como pasado")
        self.assertIn("¿seguimos?", hablado)

    def test_work_asked_while_chatting_moves_to_its_own_chat(self):
        self.abre(dice("Hola."), respuesta([usa("usar_programa", CAPAS)], "tool_use"), dice("Tiene tres."), dice("¿Sí?"), dice("Son esas."))
        self.dile("hola", "liv")
        eventos = self.dile("¿qué capas tiene el plano?", "liv")
        quienes = [e["t"] for e in eventos]
        self.assertLess(quienes.index("trabajo"), quienes.index("accion"), "la ventana lo sabe antes de ver el paso")
        chat = next(e for e in eventos if e["t"] == "trabajo")["trabajo"]
        self.assertEqual(trabajos.fila(chat["id"])["programa"], "autocad")
        self.assertEqual([t["dicho"] for t in self.dice("trabajo_abre", {"id": chat["id"]})[1]["turnos"]], ["¿qué capas tiene el plano?"])
        self.assertEqual(self.dice("sesion")[1]["turno"]["hilo"], chat["id"])
        self.dile("oye", "liv")
        self.assertNotIn("dwg_list_layers", self.pedido()[1], "con ella se empieza limpio")
        self.assertIn("sigue en su propio chat", self.pedido()[1])
        self.dile("¿cuáles?", chat["id"])
        self.assertIn("dwg_list_layers", self.pedido()[1], "y el trabajo conserva la conversacion entera")

    def test_monday_and_plain_requests_do_not_open_chats(self):
        self.abre(respuesta([usa("usar_programa", {"programa": "monday", "herramienta": "x", "datos": {}})], "tool_use"), dice("Hecho."))
        with mock.patch.object(programas, "usa", return_value="ok"):
            self.dile("cambia el estado", "trabajo")
        self.assertEqual(trabajos_vista.panel()["chats"], [])

    def test_lets_work_in_revit_opens_a_chat_with_it(self):
        self.abre(respuesta([usa("mostrar", {"panel": "charla", "cual": "Revit"})], "tool_use"), dice("Listo."))
        eventos = self.dile("vamos a trabajar en Revit", "liv")
        self.assertEqual(trabajos.fila(next(e for e in eventos if e["t"] == "trabajo")["trabajo"]["id"])["programa"], "revit")

    def test_a_click_goes_to_the_chat_that_asked(self):
        pide = respuesta([usa("ejecutar", ORDEN)], "tool_use")
        self.abre(pide, dice("Lo tienes ahí."), pide, dice("Lo tienes ahí."), dice("Hecho."))
        eventos = self.dile("cierra chrome", "nuevo")
        uno, t1 = eventos[0]["trabajo"]["id"], next(e for e in eventos if e["t"] == "permiso")
        eventos = self.dile("cierra chrome en otro", "nuevo")
        otro, t2 = eventos[0]["trabajo"]["id"], next(e for e in eventos if e["t"] == "permiso")
        self.assertNotEqual(t1["n"], t2["n"])
        d = self.dice("sesion")[1]
        self.assertEqual({(t["n"], t["hilo"]) for t in d["permisos"]}, {(t1["n"], uno), (t2["n"], otro)})
        self.assertEqual({c["id"]: c["como"] for c in self.dice("trabajos")[1]["chats"]}, {uno: "espera", otro: "espera"})
        with mock.patch.object(herramientas.pc, "ejecuta", return_value="ok"), mock.patch.dict(herramientas.__dict__):
            self.turno("/api/permiso", dato={"n": t1["n"], "si": False}, mas={"X-Hilo": otro})
        self.assertEqual({t["n"] for t in self.dice("sesion")[1]["permisos"]}, {t2["n"]})
        self.assertEqual(self.dice("sesion")[1]["turno"]["hilo"], uno)
        self.assertEqual(len(self.dice("trabajo_abre", {"id": uno})[1]["turnos"]), 2)
        self.assertEqual(self.turno("/api/permiso", dato={"n": 99999, "si": False})[0]["codigo"], "PERMISO_NADA")

    def test_one_thing_at_a_time_and_the_chat_in_use_is_not_deleted(self):
        self.abre(dice("x"))
        sigue, dentro = threading.Event(), threading.Event()

        def largo(_texto, emite):
            dentro.set()
            sigue.wait(10)
            return {}
        with mock.patch.object(agente.Agente, "turno", side_effect=largo):
            va = threading.Thread(target=self.dile, args=("limpia el plano", "nuevo"))
            va.start()
            dentro.wait(5)
            chat = self.dice("trabajos")[1]["chats"][0]
            self.assertEqual(chat["como"], "marcha")
            self.assertEqual(self.dice("trabajo", {"hace": "borra", "id": chat["id"]})[1]["codigo"], "OCUPADA")
            self.assertEqual(self.dice("trabajo_abre", {"id": chat["id"]})[1]["turnos"], [], "lo que esta en marcha lo cuenta la sesion")
            self.liv.agente(chat["id"]).cerrojo.acquire()
            codigo, _, crudo = self.pide("/api/turno", {"texto": "hola"}, mas={"X-Hilo": chat["id"]})
            self.assertEqual((codigo, json.loads(crudo)["codigo"]), (409, "OCUPADA"))
            self.liv.agente(chat["id"]).cerrojo.release()
            sigue.set()
            va.join(5)
        self.assertEqual(self.dice("trabajo", {"hace": "borra", "id": chat["id"]})[0], 200)
        codigo, _, crudo = self.pide("/api/turno", {"texto": "hola"}, mas={"X-Hilo": chat["id"]})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (404, "TRABAJO_NADA"))

    def test_spoken_work_is_named_after_what_was_heard_and_silence_opens_nothing(self):
        self.abre(dice("Voy."), sentidos=Falsos("limpia el plano", voz=False))
        audio = b"RIFF" + b"\0" * 60
        eventos = self.turno(audio=audio, mas={"X-Hilo": "nuevo"})
        self.assertEqual([e["t"] for e in eventos][:2], ["oido", "trabajo"])
        self.assertEqual(eventos[1]["trabajo"]["titulo"], "Limpia el plano")
        self.sentidos.oido = Fallo("nada", "VOICE_NO_SPEECH", 422)
        self.turno(audio=audio, mas={"X-Hilo": "nuevo"})
        self.assertEqual(len(trabajos_vista.panel()["chats"]), 1)

    def test_what_is_said_meanwhile_and_the_pictures_stay_in_the_chat(self):
        self.abre(dice("Es un plano."))
        taller.quita()
        self.addCleanup(taller.quita)
        taller.pon(png(), "planta.png")
        chat = self.dile("¿qué ves?", "nuevo")[0]["trabajo"]["id"]
        self.assertIn({"t": "con", "d": ["planta.png"]}, self.dice("trabajo_abre", {"id": chat})[1]["turnos"][0]["eventos"])
        v = self.liv.arranca(chat, "a", chat)
        with mock.patch.object(agente.Agente, "dice_mientras", return_value=True):
            self.dice("mientras", {"texto": "deja las cotas", "chat": chat})
            self.dice("mientras", {"texto": "esto es para ella", "chat": ""})
        self.assertEqual([(e["t"], e["d"]) for e in v.sesion.turno()["eventos"]], [("mientras", "deja las cotas")])
        self.liv.acaba(v)

    def test_a_model_made_apart_comes_back_to_its_chat(self):
        self.abre()
        chat = trabajos.nuevo("modela una caldera")["id"]
        with hilo.dentro(chat):
            e = encargos.Encargo(1, "Caldera", "modela una caldera", 1.0)
        self.assertEqual((e.chat, encargos.Encargo(2, "Parte", "el parte", 1.0, "rutina").chat), (chat, ""))
        with mock.patch.dict("os.environ", LIV_SKETCHUP_BUZON=str(programas._buzon_su())):
            cual = sketchup_mcp.boceto("Caldera", [{"nombre": "cuerpo", "forma": "caja", "medidas": [450, 350, 800]}])[0]["boceto"]
        e.como, e.dice, e.maqueta = "hecho", "La caldera está lista.", maquetas.guarda(chat, cual)["id"]
        with mock.patch.object(encargos, "TODOS", [e]):
            hecho, = self.dice("pulso")[1]["encargos"]
            d = self.dice("trabajo_abre", {"id": chat})[1]
        self.assertEqual((hecho["chat"], d["maquetas"][0]["nombre"], d["turnos"][0]["eventos"][1]["d"]), (chat, "Caldera", "La caldera está lista."))
        self.assertIn("ha acabado", " ".join(self.liv.agente(chat).notas))
        self.assertNotIn("ha acabado", " ".join(self.liv.agente("").notas))

    def test_the_diary_keeps_everything_but_the_talk_with_her_does_not_start_from_work(self):
        diario.apunta("limpia el plano", "Hecho.", chat="t_0123456789ab")
        diario.apunta("hola", "Buenas.")
        self.assertNotIn("limpia", diario.rastro())
        self.assertIn("limpia el plano", diario.busca("plano"))

    def test_without_a_place_to_save_it_the_work_from_the_talk_goes_on(self):
        self.abre(respuesta([usa("usar_programa", CAPAS)], "tool_use"), dice("Tiene tres."))
        lugar.TRABAJOS.write_bytes(b"{roto")
        lugar.lee(lugar.TRABAJOS, {})
        with mock.patch.object(programas, "usa", return_value="0"):
            eventos = self.dile("¿qué capas tiene?", "liv")
        self.assertEqual((eventos[-1]["como"], [e["t"] for e in eventos].count("trabajo")), ("completo", 0))
        self.assertEqual(lugar.TRABAJOS.read_bytes(), b"{roto")
        self.assertTrue(self.dice("trabajos")[1]["danado"])

    def test_old_chats_leave_the_memory_but_not_the_ones_waiting(self):
        self.abre()
        chats = [trabajos.nuevo(f"trabajo {n}")["id"] for n in range(12)]
        self.liv.agente(chats[0]).pendientes[1] = ("x", {}, None)
        for n, c in enumerate(chats):
            self.liv.agente(c).ultima = time.monotonic() - 100 + n
        self.assertLessEqual(len(self.liv._agentes), 8)
        self.assertIn(chats[0], self.liv._agentes)
        self.liv.cambia("claude-opus-5-6", "")
        self.assertEqual({a.elegido for a in self.liv._agentes.values()}, {"claude-opus-5-6"})


if __name__ == "__main__":
    unittest.main()
