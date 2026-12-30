"""Seguir donde se estaba: recargar con un permiso a la vista, cortarse a mitad de un turno, y lo que quedo sin aclarar."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import actualiza, agente, almacen, control, coordinador, lugar, montaje, pc, servidor, sesion
from nucleo.errores import Fallo
from tests.apoyo import Red, respuesta
from tests.test_agente import usa
from tests.test_historial import LIMPIA, ConHistorial
from tests.test_plano import PLANTA, Acad
from tests.test_servidor import Caso, Falsos

ORDEN = {"orden": "Stop-Process -Name chrome", "para_que": "cerrar Chrome"}
RAIZ = Path(__file__).resolve().parent.parent


def dice(texto):
    return respuesta([{"type": "text", "text": texto}])


class SesionTests(unittest.TestCase):
    def test_each_line_is_numbered_and_only_the_missing_ones_come_back(self):
        s = sesion.Sesion()
        uno = s.empieza("hola", "trabajo")
        for d in "abc":
            s.apunta(uno, {"t": "texto", "d": d})
        self.assertEqual([e["d"] for e in s.turno(uno, 1)["eventos"]], ["b", "c"])
        self.assertEqual([e["sec"] for e in s.turno()["eventos"]], [1, 2, 3])
        self.assertEqual((s.turno()["dicho"], s.turno()["hilo"], s.turno()["marcha"]), ("hola", "trabajo", True))
        self.assertEqual(len(s.turno("tu_de_antes", 2)["eventos"]), 3, "de otro turno, entero")
        s.apunta(uno, {"t": "fin", "como": "completo"})
        self.assertFalse(s.turno()["marcha"])
        self.assertNotIn("sec", s.apunta(uno, {"t": "texto", "d": "tarde"}), "tras el fin no se añade nada")
        self.assertEqual(len(s.turno()["eventos"]), 4)

    def test_a_new_conversation_forgets_it_but_never_one_that_is_running(self):
        s = sesion.Sesion()
        uno = s.empieza("hola", "raro")
        s.olvida()
        self.assertEqual((s.turno()["id"], s.turno()["hilo"]), (uno, ""))
        s.apunta(uno, {"t": "fin"})
        s.olvida()
        self.assertIsNone(s.turno())


class PuertaTests(Caso):
    def pide_permiso(self, *mas):
        self.abre(respuesta([usa("ejecutar", ORDEN)], "tool_use"), dice("Lo tienes en pantalla."), *mas)
        return self.turno(dato={"texto": "cierra chrome"})

    def test_reloading_with_a_card_waiting_brings_the_same_card(self):
        tarjeta, = [e for e in self.pide_permiso() if e["t"] == "permiso"]
        codigo, d = self.dice("sesion")
        self.assertEqual(codigo, 200)
        self.assertEqual(d["permisos"], [{k: v for k, v in tarjeta.items() if k not in ("turno", "sec")}], "la tarjeta vuelve igual")
        self.assertEqual((d["turno"]["dicho"], d["turno"]["marcha"], d["turno"]["eventos"][-1]["t"]), ("cierra chrome", False, "fin"))
        with mock.patch.object(pc, "ejecuta", return_value="codigo de salida 0") as ejecuta:
            self.turno("/api/permiso", dato={"n": tarjeta["n"], "si": True, "huella": d["permisos"][0]["huella"]})
        ejecuta.assert_called_once()
        self.assertEqual(self.dice("sesion")[1]["permisos"], [])

    def test_a_click_on_something_else_does_nothing_and_the_card_stays(self):
        self.pide_permiso()
        with mock.patch.object(pc, "ejecuta") as ejecuta:
            for huella in ("", "otra"):
                codigo, d = self.dice("permiso", {"n": 1, "si": True, "huella": huella})
                self.assertEqual((codigo, d["codigo"]), (409, "PERMISO_OTRO"))
        ejecuta.assert_not_called()
        self.assertEqual(len(self.dice("sesion")[1]["permisos"]), 1)

    def test_what_is_shown_decides_the_print(self):
        a = self.pide_permiso()[0]["huella"]
        self.abre(respuesta([usa("ejecutar", {**ORDEN, "orden": "Stop-Process -Name edge"})], "tool_use"), dice("Listo."))
        self.assertNotEqual(self.turno(dato={"texto": "cierra edge"})[0]["huella"], a)

    def test_every_turn_ends_saying_how(self):
        self.assertEqual(self.pide_permiso()[-1]["como"], "completo")
        self.abre(401)
        self.assertEqual(self.turno(dato={"texto": "hola"})[-1]["como"], "fallo")
        self.abre(dice("x"))
        with mock.patch.object(agente.Agente, "turno", side_effect=lambda t, emite: emite({"t": "parado", "quita": []}) or {}):
            self.assertEqual(self.turno(dato={"texto": "hola"})[-1]["como"], "parado")
        with mock.patch.object(servidor.Puerta, "_cuenta", side_effect=RuntimeError("roto")), mock.patch("sys.stderr"):
            crudo = self.crudo({"texto": "hola"})
        self.assertIn(b'"t": "fin", "como": "fallo"', crudo, "aunque se rompa por dentro")

    def crudo(self, dato, corta_en=None):
        """La peticion a pelo. `corta_en`: la ventana se va en cuanto lee eso."""
        cuerpo = json.dumps(dato).encode()
        with socket.create_connection(("127.0.0.1", self.servidor.server_port), 10) as c:
            c.sendall(b"POST /api/turno HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Liv: " + self.liv.clave.encode() + b"\r\nX-Hilo: trabajo\r\nContent-Type: application/json\r\n"
                      + b"Connection: close\r\nContent-Length: %d\r\n\r\n" % len(cuerpo) + cuerpo)
            crudo = b""
            while trozo := c.recv(65536):
                crudo += trozo
                if corta_en and corta_en in crudo:
                    break
        return crudo

    def test_if_the_window_goes_away_the_turn_ends_and_the_rest_is_waiting(self):
        self.abre(dice("x"))
        sigue, hechos = threading.Event(), []

        def largo(_texto, emite):
            emite({"t": "accion", "ve": "paso uno", "ok": True})
            sigue.wait(10)
            for n in range(40):                    # escribir en un cable cortado no falla a la primera
                emite({"t": "accion", "ve": f"paso {n}", "ok": True})
                time.sleep(0.005)
            hechos.append(1)
            return {}
        with mock.patch.object(agente.Agente, "turno", side_effect=largo):
            self.crudo({"texto": "limpia el plano"}, corta_en=b"paso uno")
            a_medias = self.dice("sesion")[1]["turno"]
            self.assertEqual((a_medias["marcha"], a_medias["hilo"], a_medias["dicho"]), (True, "trabajo", "limpia el plano"))
            sigue.set()
            for _ in range(200):
                d = self.dice("sesion", {"turno": a_medias["id"], "sec": 1})[1]
                if not d["turno"]["marcha"]:
                    break
                time.sleep(0.02)
        self.assertEqual(hechos, [1], "el trabajo no se corta porque la ventana se vaya")
        self.assertEqual([e["sec"] for e in d["turno"]["eventos"]], list(range(2, 43)))
        self.assertEqual((d["turno"]["eventos"][-1]["t"], d["turno"]["eventos"][-1]["como"]), ("fin", "completo"))
        self.assertNotIn("abiertas", d, "lo que quedo sin aclarar se cuenta al abrir, no en cada mirada")


class PedidoTests(Caso):
    """Una peticion que la ventana pierde de vista: LIV dice que fue de ella, y lo que dice no cambia despues."""
    def test_asking_for_one_that_never_came_makes_sure_it_never_happens(self):
        self.abre(dice("Hecho."))
        d = self.dice("sesion", {"turno": "", "sec": 0, "pedido": "p-uno"})[1]
        self.assertEqual((d["fue"], d["turno"]), ("no", None))
        codigo, _, crudo = self.pide("/api/turno", {"texto": "paga la factura"}, mas={"X-Pedido": "p-uno"})      # venia de camino
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (409, "PEDIDO_TARDE"))
        self.assertEqual(self.dice("sesion")[1]["turno"], None)

    def test_one_that_came_is_found_by_its_name_and_is_done_once(self):
        self.abre(dice("Hecho."), dice("Hola."))
        self.turno(dato={"texto": "paga la factura"}, mas={"X-Pedido": "p-dos"})
        d = self.dice("sesion", {"turno": "", "sec": 0, "pedido": "p-dos"})[1]
        self.assertEqual((d["fue"], d["turno"]["dicho"], d["turno"]["eventos"][-1]["t"]), (d["turno"]["id"], "paga la factura", "fin"))
        self.assertEqual(self.pide("/api/turno", {"texto": "paga la factura"}, mas={"X-Pedido": "p-dos"})[0], 409)
        self.turno(dato={"texto": "hola"}, mas={"X-Pedido": "p-tres"})
        otra = self.dice("sesion", {"turno": "", "sec": 0, "pedido": "p-dos"})[1]
        self.assertEqual(otra["fue"], d["fue"])
        self.assertNotEqual((otra["turno"] or {}).get("id"), d["fue"], "ya hay otro turno: se sabe que empezo, y no se confunden")

    def test_one_that_was_refused_did_not_start(self):
        self.abre(dice("x"))
        with mock.patch.object(self.liv, "arranca", side_effect=Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)):
            self.assertEqual(self.pide("/api/turno", {"texto": "hola"}, mas={"X-Pedido": "p-cuatro"})[0], 409)
        self.assertEqual(self.dice("sesion", {"turno": "", "sec": 0, "pedido": "p-cuatro"})[1]["fue"], "no")

    def test_only_the_last_ones_are_remembered(self):
        self.abre(dice("x"))
        for n in range(coordinador.PEDIDOS + 20):
            self.liv.llega(f"p-{n}")
        self.assertEqual((len(self.liv._pedidos), self.liv.que_fue(f"p-{coordinador.PEDIDOS + 19}")), (coordinador.PEDIDOS, "llega"))


class CerradaTests(Caso):
    """LIV se cierra mientras hace algo que se le pidio hablando: al abrirla, lo dice."""
    def test_what_was_being_done_is_told_when_it_opens_again(self):
        self.abre(dice("x"))
        visto = []

        def turno(_texto, emite):
            emite({"t": "accion", "ve": "enviar el correo a Ana Ruiz", "ok": True})
            for _ in range(500):                   # lo escribe otro hilo, hasta el disco: en un equipo cargado tarda mas
                crudo = lugar.insiste(lugar.A_MEDIAS.read_bytes)
                if b"Ana Ruiz" in crudo:
                    break
                time.sleep(0.01)
            visto.append(crudo)
            return {}
        with mock.patch.object(agente.Agente, "turno", side_effect=turno):
            self.turno(dato={"texto": "avisa a Ana y apunta la visita"})
        self.assertFalse(lugar.A_MEDIAS.exists(), "acabo: ya no queda a medias")
        self.assertNotIn("a medias", str(self.dice("sesion")[1]["turno"]))
        lugar.A_MEDIAS.write_bytes(visto[0])      # como lo dejaria un cierre de golpe en ese momento
        nueva = servidor.Liv(agente=self.liv.agente(), sentidos=Falsos())
        t = nueva.sigue("", 0, True)["turno"]
        self.assertEqual((t["dicho"], t["marcha"], [e["t"] for e in t["eventos"]]), ("avisa a Ana y apunta la visita", False, ["accion", "nota", "fin"]))
        self.assertRegex(t["eventos"][1]["d"], "Consta que hizo: enviar el correo a Ana Ruiz. Puede que algo más. Mira cómo quedó antes de volver a pedirlo")
        lugar.guarda(lugar.A_MEDIAS, {"turno": "tu_1", "dicho": "x", "hizo": [{"ve": "enviar", "ok": False}]})
        self.assertIn("No consta que hiciera nada, pero puede que sí", sesion.cortado()["eventos"][1]["d"])
        self.assertIsNone(nueva.sigue("tu_x", 3, False)["turno"], "solo al abrir")

    def test_a_disk_that_does_not_write_does_not_stop_the_conversation(self):
        self.abre(dice("Hola."))
        with mock.patch.object(lugar, "guarda", side_effect=OSError("lleno")):
            sesion.apunta_a_medias("tu_1", "hola", [])
        lugar.A_MEDIAS.write_text("[]", encoding="utf-8")
        self.assertIsNone(sesion.cortado())
        self.assertEqual(self.turno(dato={"texto": "hola"})[-1]["t"], "fin")


class Cortado(ConHistorial):
    def se_corta(self, hecho):
        with self.assertRaises(Fallo):
            self.corta(hecho)


class SinAclararTests(Cortado):
    """Un cambio en un plano que quedo a medias, desde la ventana."""
    def setUp(self):
        super().setUp()
        self.red = Red(*[dice("Listo.") for _ in range(6)])
        self.liv = servidor.Liv(agente=agente.Agente(cliente=self.red.cliente()), sentidos=Falsos())
        self.servidor = servidor.Servidor(self.liv)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
    pide, turno, dice = Caso.pide, Caso.turno, Caso.dice

    def abiertas(self):
        return self.dice("sesion")[1]["abiertas"]

    def test_the_window_shows_it_and_a_click_settles_it(self):
        self.se_corta(True)
        o, = self.abiertas()
        self.assertEqual((o["estado"], o["dibujo"]), ("incierta", "Planta.dwg"))
        self.assertTrue(o["copia"] and o["puntos"])
        self.assertEqual(self.dice("aclara", {"id": o["id"], "como": "inventado"})[1]["codigo"], "OPERACION_DECLARA")
        codigo, d = self.dice("aclara", {"id": o["id"], "como": "se_hizo"})
        self.assertEqual(codigo, 200, d)
        self.assertEqual((self.una().op.estado, self.una().op.declarado, self.abiertas()), ("resuelta_por_ti", "se_hizo", []))
        self.assertEqual(self.dice("aclara", {"id": o["id"], "como": "se_hizo"})[1]["codigo"], "PLANO_NADA_QUE_ACLARAR")
        self.assertIn("ha pulsado", " ".join(self.liv.agente().notas))

    def test_she_can_go_and_look_at_the_drawing(self):
        for hecho, queda in ((True, "completada"), (False, "no_consta")):
            with self.subTest(hecho=hecho):
                self.acad = Acad(PLANTA)
                self.se_corta(hecho)
                o, = self.abiertas()
                antes = len(self.acad.mandado)
                codigo, d = self.dice("aclara", {"id": o["id"], "como": "mira"})
                self.assertEqual((codigo, self.una().op.estado), (200, queda), d)
                self.assertEqual(len(self.acad.mandado), antes, "mirar no cambia el plano")

    def test_with_another_drawing_in_front_it_is_left_as_it_was(self):
        self.se_corta(True)
        o, = self.abiertas()
        self.acad.abre("d2", "Otra.dwg", [("Z1", "GAS", 0, 0)])
        codigo, d = self.dice("aclara", {"id": o["id"], "como": "mira"})
        self.assertEqual((codigo, d["codigo"], self.una().op.estado), (409, "PLANO_NO_DELANTE", "incierta"))
        self.assertIn("Planta.dwg", d["error"])

    def test_the_window_gets_the_words_for_the_person_not_the_ones_for_the_model(self):
        fallo = Fallo("Usa `cambios_en_planos` con `resuelve`.", "PLANO_SIN_ACLARAR", 409)
        with mock.patch.object(montaje, "comprueba", side_effect=fallo):
            self.assertIn("cambios_en_planos", self.dice("aclara", {"id": "x", "como": "mira"})[1]["error"], "si no hay otra, esa")
            fallo.claro = "Aún no se ve hecho."
            self.assertEqual(self.dice("aclara", {"id": "x", "como": "mira"})[1]["error"], "Aún no se ve hecho.")

    def sin_salir(self):
        """LIV se cerro con el clic dado y antes de mandar nada: lo escribe otro proceso, que ya no esta."""
        guion = f"""
import os, sys
from pathlib import Path
from nucleo import control, lugar
lugar.OPERACIONES = Path(sys.argv[1])
control.Apunte({{"pid": 7, "id": "d1"}}, "plano_autocad", {LIMPIA['pasos']!r}, [{{"cmd": "erase_entities", "params": {{"handles": ["A"]}}}}],
                 {{"dibujo": "Planta.dwg", "que": "Limpiar el plano", "para": "dejo solo la arquitectura"}})
os._exit(9)
"""
        hecho = subprocess.run([sys.executable, "-E", "-s", "-B", "-c", guion, str(lugar.OPERACIONES)], cwd=RAIZ, capture_output=True, text=True, timeout=60)
        self.assertEqual(hecho.returncode, 9, hecho.stderr)

    def test_what_never_left_asks_for_the_click_again(self):
        self.sin_salir()
        o, = self.abiertas()
        self.assertEqual(o["estado"], "esperando")
        eventos = self.turno("/api/otra_vez", dato={"id": o["id"]})
        tarjeta, = [e for e in eventos if e["t"] == "permiso"]
        self.assertEqual((self.acad.mandado, self.abiertas()), ([], []), "solo se enseña; la tarjeta nueva ocupa su sitio")
        self.turno("/api/permiso", dato={"n": tarjeta["n"], "si": True, "huella": tarjeta["huella"]})
        self.assertEqual((len(self.acad.mandado), self.una().op.estado), (1, "completada"))

    def test_or_it_is_dropped(self):
        self.sin_salir()
        o, = self.abiertas()
        self.assertEqual(self.dice("aclara", {"id": o["id"], "como": "cancela"})[0], 200)
        self.assertEqual((self.una().op.estado, self.abiertas()), ("cancelada", []))

    def test_an_uncertain_one_is_never_shown_as_a_new_card(self):
        self.se_corta(True)
        self.assertEqual(self.dice("otra_vez", {"id": self.abiertas()[0]["id"]})[1]["codigo"], "PLANO_SIN_ACLARAR")

    def test_if_autocad_goes_quiet_in_a_turn_the_card_comes_with_it(self):
        self.abiertas()

        def turno(_texto, emite):
            self.se_corta(True)
            return {}
        with mock.patch.object(agente.Agente, "turno", side_effect=turno):
            eventos = self.turno(dato={"texto": "limpia"})
            self.assertEqual([e["t"] for e in eventos], ["operacion", "fin"])
        with mock.patch.object(agente.Agente, "turno", return_value={}):
            self.assertEqual([e["t"] for e in self.turno(dato={"texto": "hola"})], ["fin"], "se dice una vez")

    def test_without_a_history_nothing_breaks(self):
        with mock.patch.object(almacen, "lista", side_effect=Fallo("roto", "OPERACIONES_ROTO", 500)):
            self.assertEqual(self.abiertas(), [])


class VolverTests(Cortado):
    def test_going_back_says_what_is_not_settled(self):
        self.se_corta(True)
        with mock.patch.object(actualiza, "anterior", return_value="0.62.1"), mock.patch.object(actualiza, "se_puede", return_value=True):
            with self.assertRaises(Fallo) as f:
                actualiza.pide_volver()
            self.assertEqual(f.exception.code, "ACTUALIZA_SIN_ACLARAR")
            self.assertIn("Planta.dwg", str(f.exception))
            self.assertFalse((actualiza.sitio() / "vuelve.json").exists())
            self.assertEqual(actualiza.pide_volver(acepta=True), "0.62.1")
        self.assertEqual(self.una().op.estado, "incierta", "sigue apuntado")

    def test_going_back_to_one_that_does_not_follow_the_record_is_said(self):
        with mock.patch.object(actualiza, "se_puede", return_value=True), mock.patch.object(actualiza, "anterior", return_value="0.71.0"):
            actualiza.pide_volver()               # sin nada apuntado en planos, no hay nada que decir
            control.Apunte({"pid": 7, "id": "d1"}, "plano_autocad", [], [], {}).no_sale("AUTOCAD_OTRO")
            with self.assertRaisesRegex(Fallo, "con la 0.71.0 no podré preparar planos"):
                actualiza.pide_volver()
            with mock.patch.object(actualiza, "anterior", return_value="0.72.0"):
                actualiza.pide_volver()


class UnaSolaTests(unittest.TestCase):
    """Con procesos de verdad: dos LIV a la vez no puede ser."""
    GUION = "import sys, time\nfrom nucleo import unica\nprint(unica.coge(), flush=True)\n"

    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.casa = {**os.environ, "LOCALAPPDATA": d.name}

    def lanza(self, mas):
        p = subprocess.Popen([sys.executable, "-s", "-B", "-c", self.GUION + mas], cwd=RAIZ, env=self.casa, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_the_second_calls_the_first_and_the_first_answers(self):
        una = self.lanza("for _ in range(300):\n    if unica.llaman(): print('voy', flush=True); break\n    time.sleep(.1)\ntime.sleep(60)")
        self.assertEqual(una.stdout.readline().strip(), "True")
        otra = self.lanza("print(unica.llama(), flush=True)")
        self.assertEqual([otra.stdout.readline().strip() for _ in range(2)], ["False", "viene"])
        self.assertEqual(una.stdout.readline().strip(), "voy")

    def test_a_first_that_dies_leaves_nothing_behind(self):
        una = self.lanza("time.sleep(60)")
        self.assertEqual(una.stdout.readline().strip(), "True")
        otra = self.lanza("print(unica.llama(), flush=True)")
        self.assertEqual(otra.stdout.readline().strip(), "False")
        una.kill()                                 # de golpe, sin despedirse
        self.assertEqual(otra.stdout.readline().strip(), "sola")

    def test_a_first_that_does_not_answer_is_said(self):
        una = self.lanza("time.sleep(60)")
        una.stdout.readline()
        otra = self.lanza("unica.ESPERA = 1\nprint(unica.llama(), unica._aviso().exists(), flush=True)")
        otra.stdout.readline()
        self.assertEqual(otra.stdout.readline().strip(), "nada False")


if __name__ == "__main__":
    unittest.main()
