"""La conversación fluida: ElevenLabs oye y habla; quien piensa y quien hace es Claude.

Lo que se vigila: que la clave no llega a la ventana (va un pase de un solo uso), que si a la
clave le falta el permiso se dice cuál, que no queda ningún otro modelo decidiendo ni tocando
las herramientas, y que callar la voz no para lo que se está haciendo.
"""
import json
import re
import threading
import unittest
from pathlib import Path
from unittest import mock

from nucleo import comprobar, fluida, registro, servidor, tareas, vozpro
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_agente import usa
from tests.test_servidor import Caso as CasoServidor

BUENA = "sk_" + "a1b2c3d4" * 5
UI = Path(__file__).resolve().parents[1] / "ui"


class PaseTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.pedidas = []

    def sirve(self, sale):
        def pide(metodo, ruta, clave, cuerpo=None, plazo=0):
            self.pedidas.append((metodo, ruta, clave))
            if isinstance(sale, Exception):
                raise sale
            return sale
        for nombre, valor in (("_pide", pide), ("hay_clave", lambda: True), ("_clave", lambda: BUENA)):
            parche = mock.patch.object(vozpro, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)

    def falla(self, codigo):
        with self.assertRaises(Fallo) as visto:
            fluida.pase()
        self.assertEqual(visto.exception.code, codigo)
        return str(visto.exception)

    def test_without_a_key_nothing_is_asked(self):
        with mock.patch.object(vozpro, "hay_clave", return_value=False):
            self.assertIn("falta tu clave", self.falla("FLUIDA_SIN_CLAVE"))
            self.assertEqual(fluida.estado(), {"clave": False})

    def test_the_window_gets_a_single_use_pass_and_never_the_key(self):
        self.sirve(b'{"token": "sutkn_abc-123.def"}')
        dado = fluida.pase()
        self.assertEqual(self.pedidas, [("POST", "/v1/single-use-token/realtime_scribe", BUENA)])
        self.assertEqual(dado["pase"], "sutkn_abc-123.def")
        self.assertNotIn(BUENA, json.dumps(dado))
        self.assertEqual(dado["donde"], "wss://api.elevenlabs.io/v1/speech-to-text/realtime")
        self.assertIn(dado["donde"].split("/v1")[0], servidor.NORMA, "la ventana tiene que poder conectar ahí")

    def test_the_settings_are_the_ones_the_reference_accepts(self):
        self.sirve(b'{"token": "sutkn_abc-123"}')
        primero, segundo = fluida.pase()["oidos"]
        for oido in (primero, segundo):
            self.assertEqual((oido["audio_format"], oido["language_code"]), ("pcm_16000", "es"))
            self.assertTrue(all(isinstance(v, str) for v in oido.values()), "van en la dirección")
        self.assertEqual((primero["model_id"], primero["commit_strategy"]), ("scribe_v3_live", "turn_prediction"))
        self.assertLess(int(primero["end_of_turn_silence_ms"]) / 1000, float(primero["vad_silence_threshold_secs"]))
        # Lo de acertar el final de la frase solo lo admite el primero: con otro, ElevenLabs lo rechaza.
        self.assertEqual((segundo["model_id"], segundo["commit_strategy"]), ("scribe_v2_realtime", "vad"))
        self.assertNotIn("end_of_turn_silence_ms", segundo)

    def test_a_key_without_permission_says_which_one_to_turn_on(self):
        self.sirve(vozpro._traduce(401, json.dumps({"detail": {
            "status": "missing_permissions", "message": "The API key you used is missing the permission speech_to_text"}}).encode()))
        self.assertIn("«Speech to Text»", self.falla("CLAVE_VOZ_PERMISO"))

    def test_other_failures_arrive_as_they_are_and_a_strange_answer_is_not_handed_on(self):
        self.sirve(Fallo("No hay conexion con ElevenLabs.", "VOZ_SIN_RED", 503))
        self.falla("VOZ_SIN_RED")
        for raro in (b"", b"[]", b"no es json", b'{"token": 5}', b'{"token": "con espacios y&mas=cosas"}'):
            self.sirve(raro)
            self.falla("FLUIDA_SIN_PASE")

    def test_the_black_box_keeps_numbers_and_never_what_was_said(self):
        fluida.apunta({"oido": "scribe_v3_live", "segundos": "62.7", "turnos": 4, "cortes": 2, "ecos": 1, "caidas": -3,
                       "dicho": "algo privado"})
        fluida.apunta({"oido": "algo privado", "segundos": "nan", "turnos": None, "cortes": "x", "ecos": 1e400})
        fluida.apunta("raro")
        una, dos, _ = registro.ultimos(3)
        self.assertEqual((una["oido"], una["segundos"], una["turnos"], una["cortes"], una["ecos"], una["caidas"]),
                         ("scribe_v3_live", 62, 4, 2, 1, 0))
        self.assertEqual((dos["oido"], dos["segundos"], dos["cortes"], dos["ecos"]), ("?", 0, 0, 0))
        self.assertNotIn("privado", json.dumps(registro.ultimos(3)))
        self.assertIn("fluida scribe_v3_live  62 s  turnos 4  cortes 2  ecos 1  caidas 0", "\n".join(comprobar.turnos()))


class SoloClaudeTests(unittest.TestCase):
    def test_nothing_of_the_elevenlabs_agent_is_left(self):
        for archivo in [*UI.glob("*.js"), *UI.glob("*.html"), *Path(fluida.__file__).parent.glob("*.py")]:
            dicho = archivo.read_text(encoding="utf-8")
            for resto in ("convai", "ElevenLabsAgents", "clientTools", "fluida_mano", "fluida_cerebro", "livekit"):
                self.assertNotIn(resto, dicho, archivo.name)
        self.assertEqual([p.name for p in UI.glob("elevenlabs*")], [])

    def test_the_window_may_only_talk_to_this_server_and_to_the_ear(self):
        donde = servidor.NORMA.split("connect-src", 1)[1].split(";")[0].split()
        self.assertEqual(donde, ["'self'", "wss://api.elevenlabs.io"])
        self.assertNotIn("unsafe", servidor.NORMA)

    def test_what_is_said_goes_through_the_same_turn_as_what_is_typed(self):
        puente = (UI / "puente.js").read_text(encoding="utf-8")
        charla = puente[puente.index("async function atiende()"):puente.index("async function conversaFluida()")]
        self.assertEqual((re.findall(r"turno\('(\w+)'", charla), charla.count("sirve(libre)")), ([], 1))
        sirve = puente[puente.index("function sirve(quien)"):puente.index("function miraTurno()")]
        self.assertEqual(re.findall(r"turno\('(\w+)'", sirve), ["turno"])


class CallarTests(CasoServidor):
    def test_silencing_her_does_not_stop_the_work(self):
        """Callarla a media tarea: la voz se corta y la tarea se hace entera igual."""
        self.abre(respuesta([{"type": "text", "text": "Voy con ello."}, usa("apuntar_tarea", {"texto": "Llamar a Hidrotec"})], "tool_use"),
                  respuesta([{"type": "text", "text": "Apuntada la tarea de llamar."}]))
        pasa, puede = threading.Event(), threading.Event()
        de_verdad = tareas.pon

        def despacio(*a, **k):
            pasa.set()
            puede.wait(10)
            return de_verdad(*a, **k)
        visto = {}
        with mock.patch.object(tareas, "pon", side_effect=despacio):
            hilo = threading.Thread(target=lambda: visto.update(eventos=self.turno(dato={"texto": "apunta llamar a Hidrotec"})))
            hilo.start()
            self.assertTrue(pasa.wait(10))
            self.assertEqual(self.dice("calla")[0], 200)
            puede.set()
            hilo.join(20)
        self.assertEqual([t["texto"] for t in tareas._todo()["tareas"]], ["Llamar a Hidrotec"])
        self.assertTrue(next(e for e in visto["eventos"] if e["t"] == "accion")["ok"])
        self.assertIn("Apuntada", "".join(e["d"] for e in visto["eventos"] if e["t"] == "texto"), "lo que dice se sigue leyendo")
        tras = [e["t"] for e in visto["eventos"]][[e["t"] for e in visto["eventos"]].index("accion"):]
        self.assertNotIn("voz", tras)
        self.assertNotIn("muda", tras)


if __name__ == "__main__":
    unittest.main()
