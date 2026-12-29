"""El contrato de todos los agentes: nadie cambia nada sin una ejecución con su identificador y su sitio donde apuntarlo antes.

Vale para el que habla con la persona y para los que trabajan aparte: encargos, rutinas, el que atiende desde Monday, los que
dibujan y el que redacta las actas. Y lo de los encargos no se pierde si LIV se cierra: se cuenta al abrirla, y no se repite solo.
"""
import ast
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agente, encargos, herramientas, hilo, hoja_encargo, lugar, registro
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, respuesta
from tests.test_servidor import Caso as ConVentana

NUCLEO = Path(herramientas.__file__).parent
U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}   # noqa: E731
T = lambda texto: {"type": "text", "text": texto}                                                         # noqa: E731


def en_otro_hilo(que):
    """Como arranca cualquier hilo de LIV: sin ejecución puesta."""
    sale = []
    t = threading.Thread(target=lambda: sale.append(que()))
    t.start()
    t.join(10)
    return sale[0]


class ContratoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.hizo = []

    def corre(self, mano, dentro=None):
        red = Red(respuesta([U(1, mano.nombre, {})], "tool_use"), respuesta([T("Ya.")]))
        a = agente.Agente(cliente=red.cliente(), catalogo=(mano,))

        def va():
            if dentro is None:
                return a.turno("hazlo", lambda _e: None)
            with dentro():
                return a.turno("hazlo", lambda _e: None)
        en_otro_hilo(va)
        return a, red.pedidos[1]["messages"][2]["content"][0]

    def mano(self, nombre="cambia_algo", **mas):
        return herramientas.Herramienta(nombre, "x", {}, lambda a: self.hizo.append(nombre) or "hecho", lambda a: "cambiar algo", **mas)

    def test_without_a_place_to_write_it_down_nothing_is_changed(self):
        for dentro in (None, lambda: hilo.ejecuta("e_1")):
            a, dice = self.corre(self.mano(), dentro)
            self.assertEqual((self.hizo, dice["content"], dice["is_error"]), ([], hilo.SIN_APUNTAR, True))
            self.assertEqual(a.tropiezos, [{"herramienta": "cambia_algo", "codigo": "SIN_SITIO_DONDE_APUNTAR"}])

    def test_a_click_does_not_get_round_it_either(self):
        red = Red(respuesta([U(1, "pide", {})], "tool_use"), respuesta([T("Lo tienes.")]))
        a = agente.Agente(cliente=red.cliente(), catalogo=(self.mano("pide", permiso=True),))
        visto = []

        def va():
            a.turno("hazlo", visto.append)
            with self.assertRaises(Fallo) as mal:
                a.decide(next(e["n"] for e in visto if e["t"] == "permiso"), True, visto.append)
            return mal.exception.code
        self.assertEqual((en_otro_hilo(va), self.hizo, len(a.pendientes)), ("SIN_SITIO_DONDE_APUNTAR", [], 1))

    def test_with_it_it_is_written_first(self):
        orden = []
        mano = herramientas.Herramienta("cambia_algo", "x", {}, lambda a: orden.append("hecho") or "ya", lambda a: "cambiar algo")
        self.corre(mano, lambda: hilo.ejecuta("e_1", orden.append))
        self.assertEqual(orden, ["cambiar algo", "hecho"])

    def test_looking_and_handing_over_need_no_place(self):
        self.corre(self.mano("buscar_archivos"))
        self.corre(self.mano("acta", entrega=True))
        self.assertEqual(self.hizo, ["buscar_archivos", "acta"])

    def test_an_execution_has_a_name_and_leaves_things_as_they_were(self):
        with self.assertRaises(ValueError), hilo.ejecuta("", print):
            pass
        apunta = mock.Mock()
        with hilo.ejecuta("tu_1", apunta, "t_1"):
            with hilo.ejecuta("monday_1"):
                self.assertEqual((hilo.turno(), hilo.en()), ("monday_1", "t_1"))
                with self.assertRaises(Fallo):
                    hilo.va("algo")
            hilo.va("algo")
            self.assertEqual((hilo.turno(), hilo.en()), ("tu_1", "t_1"))
        apunta.assert_called_once_with("algo")
        self.assertEqual((hilo.turno(), hilo.en()), ("", ""))

    def test_nobody_sets_an_agent_to_work_without_deciding_what_it_may_change(self):
        """Si aparece otro sitio que ponga a trabajar a un agente, esta prueba obliga a decir con que ejecucion."""
        CON = {"turno": "la del turno", "encargos": "la del encargo", "monday_remoto": "solo propone", "reuniones": "solo entrega"}
        DENTRO = {"agente": "sigue el suyo", "modela": "dentro del encargo", "servidor": "dentro del turno", "coordinador": "lo hace, no lo corre",
                  "comprobar": "de la linea de ordenes: sin ejecucion, no puede cambiar nada"}
        hacen, ponen = set(), set()
        for ruta in NUCLEO.glob("*.py"):
            for n in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
                if not isinstance(n, ast.Call):
                    continue
                nombre = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                if nombre in ("Agente", "Sola"):
                    hacen.add(ruta.stem)
                if nombre == "ejecuta" and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", "") == "hilo":
                    ponen.add(ruta.stem)
            if ruta.stem != "hilo":
                self.assertNotIn("hilo._ANTES", ruta.read_text(encoding="utf-8"), ruta.name)
        self.assertEqual(ponen, set(CON))
        self.assertLessEqual(hacen, set(CON) | set(DENTRO))

    def test_what_hands_over_is_never_one_of_hers(self):
        self.assertEqual([h.nombre for h in herramientas.CATALOGO if h.entrega], [])


class EncargoTests(unittest.TestCase):
    PIDE = "Resume los informes de la carpeta Documentos y déjalo en un archivo."

    def setUp(self):
        casa_de_prueba(self)
        self.hizo = []

    def monta(self, *respuestas, hace=None):
        mano = herramientas.Herramienta("escribir_archivo", "Escribe.", {}, hace or (lambda a: self.hizo.append(1) or "escrito"), lambda a: "escribir resumen.docx")
        self.red = Red(*respuestas)
        principal = agente.Agente(cliente=self.red.cliente(), catalogo=(mano,))
        encargos.conecta(lambda: principal)

    def lineas(self):
        [hoja] = lugar.ENCARGOS.glob("e_*.jsonl")
        return [{k: v for k, v in json.loads(x).items() if k != "t"} for x in hoja.read_text(encoding="utf-8").splitlines()]

    def acaba(self):
        for _ in range(500):
            if encargos.TODOS[-1].como != "marcha":
                return encargos.TODOS[-1]
            time.sleep(0.01)
        self.fail("no acaba")

    def otra_liv(self):
        """LIV se cierra de golpe y se abre otra, con lo que haya en el disco."""
        encargos.TODOS.clear()
        encargos._NUMERO[0] = 0
        encargos.recupera()
        return encargos.acabados()

    ESCRIBE = staticmethod(lambda: respuesta([U(1, "escribir_archivo", {})], "tool_use"))

    def test_each_step_is_on_disk_before_the_next(self):
        visto = []
        self.monta(self.ESCRIBE(), respuesta([T("Resumen hecho.")]), hace=lambda a: visto.extend(self.lineas()) or "escrito")
        encargos.encarga(self.PIDE, "Resumir")
        self.assertEqual(self.acaba().como, "hecho")
        self.assertEqual(visto, [{"titulo": "Resumir", "encargo": self.PIDE, "origen": "", "chat": ""}, {"va": "escribir resumen.docx"}],
                         "al ir a escribir el archivo ya constaba el encargo y lo que iba a hacer")
        self.assertEqual(self.lineas()[2:], [{"hizo": "escribir resumen.docx", "ok": True}, {"fin": "hecho", "dice": "Resumen hecho.", "usd": mock.ANY}])
        self.assertEqual(len(encargos.acabados()), 1)
        self.assertEqual(list(lugar.ENCARGOS.iterdir()), [], "contado, ya no hace falta")
        self.assertEqual(self.otra_liv(), [])
        self.assertRegex(registro.ultimos(1)[0]["turno"], "^e_[0-9a-f]{12}$")

    def test_without_disk_it_does_not_start(self):
        self.monta(respuesta([T("Hecho.")]))
        with mock.patch.object(lugar, "suma", side_effect=OSError), self.assertRaises(Fallo) as mal:
            encargos.encarga(self.PIDE)
        self.assertEqual((mal.exception.code, encargos.TODOS, self.red.pedidos), ("ENCARGO_DISCO", [], []))

    def test_if_what_it_is_about_to_change_cannot_be_written_it_is_not_changed(self):
        self.monta(self.ESCRIBE(), respuesta([T("No he podido.")]))
        de_verdad = lugar.suma

        def suma(ruta, dato, firme=False):
            if "va" in dato:
                raise OSError("no queda sitio")
            de_verdad(ruta, dato, firme)
        with mock.patch.object(lugar, "suma", suma):
            encargos.encarga(self.PIDE)
            self.acaba()
        self.assertEqual(self.hizo, [])
        self.assertIn("No he tocado nada", self.red.pedidos[1]["messages"][2]["content"][0]["content"])
        self.assertEqual(registro.ultimos(1)[0]["tropiezos"], [{"herramienta": "escribir_archivo", "codigo": "ENCARGO_DISCO"}])

    def a_medias(self, origen=""):
        entro, sigue = threading.Event(), threading.Event()
        self.addCleanup(sigue.set)
        self.monta(self.ESCRIBE(), respuesta([T("Hecho.")]), hace=lambda a: (entro.set(), sigue.wait(10)) and "escrito")
        encargos.encarga(self.PIDE, "Resumir", origen)
        self.assertTrue(entro.wait(5))
        return sigue

    def test_closing_half_way_is_told_on_opening_once_and_never_repeated(self):
        for origen in ("", "rutina"):
            with self.subTest(origen):
                self.a_medias(origen)
                pedidos = len(self.red.pedidos)
                [cuenta] = self.otra_liv()
                self.assertEqual((cuenta["titulo"], cuenta["como"], cuenta["origen"], cuenta["corto"]), ("Resumir", "cortado", origen, "LIV se cerró a mitad de «Resumir»."))
                self.assertIn("Iba a hacer «escribir resumen.docx»: puede estar hecho, o a medias.", cuenta["dice"])
                self.assertEqual(len(self.red.pedidos), pedidos, "no se vuelve a hacer solo")
                self.assertEqual(self.otra_liv(), [], "se cuenta una vez")

    def test_closing_liv_is_not_the_person_stopping_it(self):
        for para, sale in ((encargos.cierra, ["cortado"]), (lambda: encargos.para(encargos.TODOS[-1].numero), [])):
            sigue = self.a_medias()
            para()
            sigue.set()
            self.assertEqual(self.acaba().como, "parado")
            self.assertEqual([c["como"] for c in self.otra_liv()], sale)

    def test_finished_but_not_told_is_told_on_opening(self):
        self.monta(respuesta([T("Resumen hecho: está en Documentos.")]))
        encargos.encarga(self.PIDE, "Resumir")
        self.acaba()
        [cuenta] = self.otra_liv()
        self.assertEqual((cuenta["como"], cuenta["dice"], cuenta["gasto"] > 0), ("hecho", "Resumen hecho: está en Documentos.", True))

    def test_nothing_changed_is_said_as_such_and_a_broken_file_stops_nothing(self):
        encargos_ = {"e_" + "a" * 12: '{"titulo": "Uno", "encargo": "x", "t": 2}\n{"va": "a', "e_" + "b" * 12: "\0\0", "otra": "{}"}
        lugar.ENCARGOS.mkdir()
        for nombre, dentro in encargos_.items():
            (lugar.ENCARGOS / f"{nombre}.jsonl").write_text(dentro, encoding="utf-8")
        [cuenta] = self.otra_liv()
        self.assertEqual((cuenta["titulo"], cuenta["dice"]), ("Uno", "LIV se cerró a mitad de «Uno». No llegó a cambiar nada. Si todavía lo quieres, pídemelo otra vez."))

    def test_a_lost_drawing_is_not_promised(self):
        q = hoja_encargo._segun('{"titulo": "Caldera", "dibuja": true}\n{"fin": "hecho", "dice": "La tienes."}')
        self.assertIn("El dibujo no se guardó", q["dice"])


class VentanaTests(ConVentana):
    def test_the_first_beat_tells_what_was_cut(self):
        hoja_encargo.empieza("e_" + "c" * 12, "Parte de obra", "haz el parte", "", "")
        self.abre()
        [cuenta] = self.dice("pulso")[1]["encargos"]
        self.assertEqual((cuenta["titulo"], cuenta["como"]), ("Parte de obra", "cortado"))
        self.assertEqual(self.dice("pulso")[1]["encargos"], [])
        self.assertEqual(self.dice("tablero")[1]["encargos"][0]["como"], "cortado")


if __name__ == "__main__":
    unittest.main()
