"""Algo largo que acaba con la persona fuera: se le dice en la tablet o el telefono (nucleo/al_terminar.py)."""
import time
import unittest
from unittest import mock

from nucleo import al_terminar, empuja, encargos, enlace, pestillo, trabajos
from tests.apoyo import casa_de_prueba, respuesta
from tests.test_servidor import Caso


def salen(quieto=float("inf"), calma=20, luego=30.0):
    return al_terminar.salen(lambda: quieto, calma, time.time() + luego)


class QueAvisaTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_only_what_was_long_and_never_what_the_person_stopped(self):
        al_terminar.acabo("a", "Limpia el plano", "hecho", "Hecho.", al_terminar.LARGO - 1)
        al_terminar.acabo("b", "Ordena las descargas", "parado", "Lo has parado.", 900)
        self.assertEqual(salen(), [])
        al_terminar.acabo("c", "Resume los PDF", "hecho", "**He resumido** doce PDF. El detalle va en el chat.", 300)
        al_terminar.acabo("d", "Parte del dia", "hecho", "Hoy no hay nada.", 5, rutina=True)
        self.assertEqual([(x["titulo"], x["texto"], x["pedido"]) for x in salen()],
                         [("LIV ha terminado", "«Resume los PDF»: He resumido doce PDF.", True), ("LIV ha terminado", "«Parte del dia»: Hoy no hay nada.", False)])
        self.assertEqual(salen(), [], "una vez")

    def test_it_says_how_it_ended_and_what_waits_for_a_click(self):
        for como, espera, titulo in (("tope", "", "LIV lo ha dejado a medias"), ("fallo", "", "LIV no ha podido terminar"), ("completo", "Escalar «planta.dwg»", "LIV espera tu clic")):
            al_terminar.acabo("x", "Plano", como, "No llego a Claude.", 200, espera)
            hay = salen()[0]
            self.assertEqual((hay["titulo"], hay["texto"]), (titulo, "«Plano»: " + (espera or "No llego a Claude.")))

    def test_it_waits_a_moment_and_forgets_it_if_the_person_touches_anything(self):
        al_terminar.acabo("a", "Uno", "hecho", "Hecho.", 200)
        self.assertEqual(salen(luego=5), [], "aun puede estar delante")
        self.assertEqual(salen(quieto=3, luego=10), [], "ha tocado algo despues de que acabara")
        self.assertEqual(salen(luego=60), [])
        al_terminar.acabo("b", "Dos", "hecho", "Hecho.", 200)
        self.assertEqual(len(salen(quieto=400)), 1, "lo ultimo que toco fue antes de que acabara")
        al_terminar.acabo("c", "Tres", "hecho", "Hecho.", 200)
        self.assertEqual(salen(luego=al_terminar.VIEJO + 1), [], "de hace una hora ya no se avisa")

    def test_from_the_pc_it_goes_to_the_server_as_something_asked_for(self):
        llega = []
        al_terminar.acabo("s1", "Limpia el plano", "completo", "El plano está limpio.", 300)
        with mock.patch.object(pestillo, "sin_tocar", lambda: 900.0), mock.patch.object(enlace, "CALMA", 0), mock.patch.object(enlace, "_al_mio", lambda que, dato: llega.append((que, dato))):
            enlace._manda_avisos()
            enlace._manda_avisos()
        self.assertEqual(llega, [("avisa", {"id": "pc_fin_s1", "titulo": "LIV ha terminado", "texto": "«Limpia el plano»: El plano está limpio. Está en tu PC.", "pedido": True})])
        with mock.patch.object(empuja, "_encola", return_value=True) as pone:
            empuja.llega(llega[0][1])
            empuja.llega({"id": "pc_1", "titulo": "pago", "texto": "x"})
        self.assertEqual([c.args[3] for c in pone.call_args_list], [True, False], "lo pedido suena tambien de noche")


class DeVerdadTests(Caso):
    def setUp(self):
        super().setUp()
        parche = mock.patch.object(al_terminar, "LARGO", 0)
        parche.start()
        self.addCleanup(parche.stop)

    def test_a_turn_tells_what_was_asked_and_what_came_out(self):
        self.abre(respuesta([{"type": "text", "text": "Mañana tienes la visita a las cuatro. Nada más."}]))
        self.turno(dato={"texto": "¿Qué tengo mañana?"})
        hay = salen()
        self.assertEqual([(x["titulo"], x["texto"]) for x in hay], [("LIV ha terminado", "«¿Qué tengo mañana?»: Mañana tienes la visita a las cuatro.")])
        self.assertEqual(hay[0]["chat"], "", "hablando con ella: se abre su pantalla")

    def test_what_was_asked_from_the_tablet_is_told_elsewhere(self):
        for pedido, van in (("", 1), ("p_1", 0)):
            chat = trabajos.nuevo("Limpia el plano", pedido=pedido)["id"]
            self.assertEqual(trabajos.de_la_tablet(chat), bool(pedido))
            cuenta = mock.Mock(_v=mock.Mock(chat=chat), _cuenta_al_acabar="Hecho.", _pedido="")
            cuenta._v.sesion.id = "s_" + (pedido or "0")
            from nucleo.turno import Cuenta
            Cuenta._avisa(cuenta, "completo", [], 300)
            self.assertEqual([x["chat"] for x in salen()], [chat] * van)


class EncargoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def corre(self, origen="", falla=None, tardo=300):
        e = encargos.Encargo(1, "Resume los PDF", "Resume los PDF de la carpeta", 1.0, origen)
        e.empezo -= tardo
        encargos._corre(e, mock.Mock(turno=mock.Mock(return_value={"dijo": "He resumido doce PDF."}, side_effect=falla), gastado=0.0, boceto=None, tropiezos=None))
        return salen()

    def test_a_job_on_its_own_tells_it_when_it_ends(self):
        self.assertEqual([x["texto"] for x in self.corre()], ["«Resume los PDF»: He resumido doce PDF."])
        self.assertEqual(self.corre(tardo=3), [])
        self.assertEqual([x["pedido"] for x in self.corre("rutina", tardo=3)], [False])
        self.assertEqual([x["titulo"] for x in self.corre(falla=RuntimeError("x"))], ["LIV no ha podido terminar"])


if __name__ == "__main__":
    unittest.main()
