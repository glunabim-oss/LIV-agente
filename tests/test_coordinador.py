"""El reparto de trabajos, sin servidor ni ventana: quien trabaja, quien espera y que queda escrito en cada paso."""
import ast
import json
import unittest
from pathlib import Path
from unittest import mock

from nucleo import hoja, agente, cola, lugar, repartir, trabajos
from nucleo.coordinador import A_LA_VEZ, Coordinador
from nucleo.errores import Fallo
from nucleo.retoma import OTRA_VEZ
from tests.apoyo import casa_de_prueba

NUCLEO = Path(__file__).resolve().parent.parent / "nucleo"


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(repartir.LANZA.__setitem__, 0, repartir.LANZA[0])
        self.abre()

    def abre(self):
        """LIV se abre: otro coordinador, con lo que haya en el disco."""
        self.van = []
        self.c = Coordinador(self.van.append, agente.Agente(extra=lambda: []))

    def reparte(self, n):
        chats = [trabajos.nuevo(f"trabajo {i}")["id"] for i in range(n)]
        self.c.reparte("", [{"chat": c, "que": f"trabajo {i}", "fotos": []} for i, c in enumerate(chats)])
        return chats

    def acaba(self, v, como="completo"):
        eventos = [{"t": "fin", "como": como}]
        trabajos.acaba(v.chat, v.sesion.id, eventos)
        v.sesion.apunta(v.sesion.id, eventos[0])
        self.c.acaba(v)


class CoordinadorTests(Caso):
    def test_it_starts_the_ones_that_fit_and_the_next_when_one_ends(self):
        chats = self.reparte(A_LA_VEZ + 1)
        self.assertEqual(([v.chat for v in self.van], self.c.retoma.en_cola()), (chats[:-1], chats[-1:]))
        self.c.consta(self.van[0], "trabajo 0")
        self.acaba(self.van[0])
        self.assertEqual((self.van[-1].chat, self.c.retoma.en_cola()), (chats[-1], []))

    def test_closing_at_each_step_leaves_it_where_it_was(self):
        """Todos los puntos en que LIV se puede cerrar, uno detras de otro, sobre el mismo trabajo."""
        [chat] = self.reparte(1)
        v = self.van[0]
        self.abre()                                # sacado de la cola, y aun sin escribir que empezo
        self.assertEqual((self.c.retoma.parados(), self.c.retoma.cortados()), ([chat], []))
        self.c.consta(v, "trabajo 0")
        self.abre()                                # escrito, y sin acabar
        self.assertEqual((self.c.retoma.parados(), self.c.retoma.cortados()), ([], [chat]))
        trabajos.acaba(chat, v.sesion.id, [{"t": "fin", "como": "completo"}])
        self.assertEqual(len(list(lugar.COLA.iterdir())), 1)
        self.abre()                                # acabado, y sin quitar de la cola
        self.assertEqual((self.c.retoma.parados(), self.c.retoma.cortados(), list(lugar.COLA.iterdir())), ([], [], []))

    def test_what_was_asked_is_written_before_the_agent_knows_anything(self):
        [chat] = self.reparte(1)
        orden = []
        with mock.patch.object(hoja, "empieza", side_effect=lambda *a: orden.append("escrito")), \
                mock.patch.object(agente.Agente, "anota", side_effect=lambda *a: orden.append("dicho")):
            self.van[0].encargo["nota"] = True
            self.c.consta(self.van[0], "trabajo 0")
        self.assertEqual(orden, ["escrito", "dicho"])

    def test_a_failed_one_is_repeated_only_by_the_person_and_the_agent_is_warned(self):
        [chat] = self.reparte(1)
        self.c.consta(self.van[0], "trabajo 0")
        self.acaba(self.van[0], "fallo")
        self.assertEqual((self.c.retoma.cortados(), len(self.van)), ([chat], 1), "sola no se repite")
        with self.assertRaises(Fallo):
            self.c.empieza_parados("")             # «Empezarlos» no la incluye
        self.c.empieza_parados(chat)
        self.c.consta(self.van[1], "trabajo 0")
        self.assertIn(OTRA_VEZ, self.c.agente(chat).notas)
        self.acaba(self.van[1])
        self.assertEqual((self.c.retoma.cortados(), cola.quedaron()), ([], []))

    def test_closing_starts_nothing_new(self):
        self.reparte(A_LA_VEZ + 1)
        self.c.salir.set()
        self.c.consta(self.van[0], "trabajo 0")
        self.acaba(self.van[0])
        self.assertEqual((len(self.van), len(self.c.retoma.en_cola())), (A_LA_VEZ, 1))

    def test_what_is_written_can_be_read_by_a_person(self):
        [chat] = self.reparte(1)
        self.assertEqual(json.loads((lugar.COLA / f"{chat}.json").read_bytes())["que"], "trabajo 0")


class LimitesTests(unittest.TestCase):
    """Que cada pieza siga sin saber lo que no le toca: es lo que permite cambiar una sin tocar las demas."""
    def importa(self, modulo):
        arbol = ast.parse((NUCLEO / f"{modulo}.py").read_text(encoding="utf-8"))
        sale = set()
        for n in ast.walk(arbol):
            if isinstance(n, ast.Import):
                sale |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                sale |= {n.module.split(".")[0]} if n.module else {a.name for a in n.names}
        return sale

    def test_the_jobs_know_nothing_of_the_window(self):
        for modulo in ("coordinador", "retoma", "turno", "cola", "hoja", "trabajos", "trabajos_vista", "sesion"):
            self.assertEqual(self.importa(modulo) & {"http", "socket", "socketserver", "urllib", "servidor", "ventana"}, set(), modulo)

    def test_who_waits_does_not_know_how_a_turn_is_told(self):
        self.assertNotIn("turno", self.importa("coordinador"))
        self.assertNotIn("coordinador", self.importa("turno"))

    def test_what_is_kept_does_not_know_how_it_is_shown(self):
        """La hoja de un chat no sabe de listas ni de palabras; la lista, no sabe como se ensena; y quien retoma un encargo no
        sabe quien trabaja ni con que agente: se lo dicen."""
        self.assertEqual(self.importa("hoja") & {"trabajos", "trabajos_vista", "cola", "retoma", "coordinador", "agente"}, set())
        self.assertEqual(self.importa("trabajos") & {"trabajos_vista", "cola", "retoma", "coordinador", "agente", "sesion"}, set())
        self.assertEqual(self.importa("cola") & {"trabajos_vista", "retoma", "coordinador", "agente"}, set())
        self.assertEqual(self.importa("retoma") & {"coordinador", "agente", "sesion", "turno", "hilo"}, set())
        self.assertEqual(self.importa("coordinador") & {"cola"}, set(), "los archivos de los encargos son de retoma")

    def test_the_order_list_is_touched_only_by_its_owner(self):
        for ruta in NUCLEO.glob("*.py"):
            if ruta.stem != "retoma":
                fuente = ruta.read_text(encoding="utf-8")
                for suyo in ("retoma._", "._sin_registrar"):
                    self.assertNotIn(suyo, fuente, ruta.name)

    def test_the_server_asks_and_does_not_reach_inside(self):
        fuente = (NUCLEO / "servidor.py").read_text(encoding="utf-8")
        for suyo in ("_vueltas", "_sesiones", "_agentes", "_reparto", "_pedidos"):
            self.assertNotIn(f".{suyo}", fuente)

    def test_nothing_below_reaches_up(self):
        for ruta in NUCLEO.glob("*.py"):
            if ruta.stem != "servidor":
                self.assertEqual(self.importa(ruta.stem) & {"coordinador"}, set(), ruta.name)


if __name__ == "__main__":
    unittest.main()
