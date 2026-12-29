"""Los fallos de dentro: la persona lee una frase con una referencia; en su PC queda por dónde iba, sin claves ni lo que hablaba."""
import json
import threading
import unittest
from pathlib import Path
from unittest import mock

from nucleo import averias, comprobar, copia, cuaderno, herramientas, hilo, lugar, nube, pc, registro
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_servidor import Caso as ConVentana

LLAVE = "sk-" + "ant-api03-" + "Ab1" * 12


def rompe(dice="x", con=RuntimeError):
    try:
        raise con(dice)
    except con as exc:
        return exc


class AveriasTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_it_says_where_it_was_and_whose_it_was(self):
        def dentro(clave_secreta):
            return {}[clave_secreta]
        with hilo.ejecuta("tu_7", None, "t_1"):
            try:
                dentro("lo-que-valia")
            except KeyError as exc:
                frase = averias.frase(exc, "herramienta", herramienta="correo")
        [d] = averias.ultimas()
        self.assertEqual(frase, f"Ha fallado por dentro. Queda apuntado como avería {d['averia']}.")
        self.assertEqual((d["tipo"], d["chat"], d["turno"], d["herramienta"], d["codigo"]), ("KeyError", "t_1", "tu_7", "correo", "INTERNO"))
        self.assertRegex(d["camino"][-1], r"^tests/test_averias\.py:\d+ dentro$")
        self.assertNotIn("clave_secreta", json.dumps(d), "ni el codigo ni lo que valia cada cosa")

    def test_no_key_gets_in(self):
        for dicho, queda in ((f"clave {LLAVE} mala", "clave ··· mala"), ("Authorization: Bearer abc.def-123", "Authorization: ··· ···"),
                             ("https://ana:secreta1@mail.test/x", "https://···@mail.test/x"), ('{"token": "abc123"}', '{"token": "···"}'),
                             ("password=Hola123; fin", "password=···; fin"), ("contraseña: Hola123", "contraseña: ···"),
                             ("GET https://x.test/a?code=1&s=2 mal", "GET https://x.test/a?··· mal"), ("eyJhbGciOi.eyJzdWIi.abc", "···"),
                             ("a ana@estudio.test no", "a (un correo) no"), ("a1" * 20, "···"),
                             (str(Path.home() / "Documents" / "Torre Norte.docx"), str(Path("~") / "Documents" / "Torre Norte.docx"))):
            with self.subTest(dicho):
                sale = averias.limpia(dicho)
                self.assertEqual(sale, queda)
        self.assertEqual(len(averias.limpia("ab " * 900)), averias.LARGO)
        averias.apunta(rompe("la clave es " + LLAVE), "x", orden=LLAVE)
        self.assertNotIn("Ab1Ab1", lugar.AVERIAS.read_text(encoding="utf-8"))

    def test_it_keeps_what_was_behind(self):
        try:
            try:
                raise ValueError("lo primero " + LLAVE)
            except ValueError as uno:
                raise RuntimeError("lo segundo") from uno
        except RuntimeError as exc:
            averias.apunta(exc, "x")
        [atras] = averias.ultimas()[0]["detras"]
        self.assertEqual((atras["tipo"], atras["dice"]), ("ValueError", "lo primero ···"))

    def test_writing_it_never_breaks_anything_else(self):
        with mock.patch.object(lugar, "pon", side_effect=OSError):
            self.assertEqual(averias.frase(rompe(), "x"), "Ha fallado por dentro (RuntimeError).")
        lugar.AVERIAS.write_text("esto no es\n[1]\n", encoding="utf-8")
        averias.apunta(rompe(), "x")
        self.assertEqual(len(averias.ultimas()), 1)

    def test_only_the_last_ones_are_kept(self):
        with mock.patch.object(averias, "GUARDA", 3):
            for n in range(5):
                averias.apunta(rompe(f"fallo {n}"), "x")
        self.assertEqual([d["dice"] for d in averias.ultimas()], ["fallo 2", "fallo 3", "fallo 4"])

    def test_what_fails_with_every_beat_is_written_once(self):
        for _ in range(5):
            averias.de_fondo(rompe(), "agenda")
            averias.de_fondo(rompe(), "tareas")
            averias.de_fondo(Fallo("falta la llave", "MONDAY_SIN_LLAVE", 409), "monday")
        self.assertEqual([d["donde"] for d in averias.ultimas()], ["agenda", "tareas"])

    def test_a_thread_nobody_was_watching_leaves_it_written(self):
        antes = threading.excepthook, __import__("sys").excepthook
        dicho = []
        threading.excepthook = dicho.append
        try:
            averias.vigila()
            t = threading.Thread(target=lambda: 1 / 0, name="liv-suelto")
            t.start()
            t.join(5)
        finally:
            threading.excepthook, __import__("sys").excepthook = antes
        self.assertEqual([(d["tipo"], d["hilo"]) for d in averias.ultimas()], [("ZeroDivisionError", "liv-suelto")])
        self.assertEqual(len(dicho), 1, "lo de antes tambien se entera")

    def test_the_check_shows_them(self):
        self.assertEqual(comprobar.rotos(), [])
        averias.apunta(rompe("algo raro"), "herramienta", herramienta="correo")
        dice = "\n".join(comprobar.rotos())
        for que in ("RuntimeError: algo raro", "herramienta correo", "tests/test_averias.py"):
            self.assertIn(que, dice)


class VentanaTests(ConVentana):
    def rota(self):
        return herramientas.Herramienta("rota", "Se rompe.", {}, lambda a: 1 / 0, lambda a: "mirar algo")

    def test_a_turn_knows_its_chat_its_number_and_what_went_wrong(self):
        usa = {"type": "tool_use", "id": "toolu_1", "name": "rota", "input": {}}
        self.abre(respuesta([usa], "tool_use"), respuesta([{"type": "text", "text": "No he podido."}]))
        a = self.liv.agente("")
        a.base = (*a.base, self.rota())
        a.nueva()
        eventos = self.turno(dato={"texto": "mira algo"})
        mal = next(e for e in eventos if e["t"] == "accion" and not e["ok"])
        [d] = averias.ultimas()
        turno = eventos[0]["turno"]
        self.assertIn(d["averia"], mal["dice"])
        self.assertEqual((d["turno"], d["herramienta"]), (turno, "rota"))
        suyo = registro.ultimos(1)[0]
        self.assertEqual((suyo["turno"], suyo["tropiezos"]), (turno, [{"herramienta": "rota", "codigo": "INTERNO", "averia": d["averia"]}]))
        self.assertNotIn("chat", suyo)

    def test_a_turn_that_breaks_and_a_request_claude_does_not_take(self):
        self.abre()
        for exc, codigo, donde in ((rompe("roto"), "INTERNO", "turno"), (Fallo("Claude ha rechazado la peticion: x", "NUBE_RECHAZA", 502), "NUBE_RECHAZA", "claude")):
            with mock.patch.object(type(self.liv.agente("")), "turno", side_effect=exc):
                eventos = self.turno(dato={"texto": "hola"}, mas={"X-Hilo": "nuevo"})
            self.assertEqual(next(e["codigo"] for e in eventos if e["t"] == "fallo"), codigo)
            d = averias.ultimas()[-1]
            self.assertEqual((d["donde"], d["codigo"], d["chat"][:2]), (donde, codigo, "t_"))
            self.assertEqual(registro.ultimos(1)[0]["chat"], d["chat"])

    def test_the_beat_goes_on_and_leaves_it_written(self):
        self.abre()
        with mock.patch.object(cuaderno, "si_cambia", side_effect=rompe("mal")):
            for _ in range(3):
                self.assertEqual(self.dice("pulso")[0], 200)
        self.assertEqual([(d["donde"], d["dice"]) for d in averias.ultimas()], [("cuaderno", "mal")])

    def test_the_report_is_written_where_the_person_can_send_it(self):
        self.abre()
        self.assertEqual(self.dice("programa")[1]["averias"], {"cuantas": 0, "ultima": ""})
        averias.apunta(rompe("algo raro"), "x")
        with mock.patch.object(pc, "_lanza") as abre:
            r = self.dice("programa", {"que": "averias"})[1]
        self.assertEqual((r["averias"]["cuantas"], r["reinicia"]), (1, False))
        [(destino, _)] = [c.args for c in abre.call_args_list]
        self.assertEqual(Path(destino).parent, copia.carpeta().parent)
        dice = Path(destino).read_bytes().decode("utf-8-sig")
        self.assertIn("RuntimeError: algo raro\r\n", dice)

    def test_the_window_breaking_is_written_too(self):
        self.abre()
        with mock.patch.object(nube, "gasto", side_effect=rompe("mal")), mock.patch.object(copia, "estado", side_effect=rompe("mal")):
            codigo, r = self.dice("programa")
        self.assertEqual((codigo, r["codigo"], averias.ultimas()[0]["orden"]), (500, "INTERNO", "/api/programa"))


if __name__ == "__main__":
    unittest.main()
