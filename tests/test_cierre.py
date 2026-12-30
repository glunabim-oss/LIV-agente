"""Pasar de trabajar a reiniciarse (nucleo/cierre.py): nada que empiece mientras se baja la version nueva se queda cortado."""
import os
import re
import threading
import time
import unittest
from http.client import HTTPException
from unittest import mock

from nucleo import actualiza, cierre, encargos, porton, procesa_reunion, reunion, servidor
from tests.apoyo import casa_de_prueba
from tests.test_servidor import Caso

with mock.patch.dict(os.environ):
    import liv_nube


class PuertaTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_with_someone_inside_it_does_not_close_and_once_closed_nobody_enters(self):
        with cierre.trabaja("x"):
            self.assertFalse(cierre.cierra(lambda: True))
            with cierre.trabaja("x"):                 # quien ya esta dentro puede empezar mas cosas
                pass
        self.assertFalse(cierre.cierra(lambda: False))
        with cierre.trabaja("x"):
            pass
        self.assertTrue(cierre.cierra(lambda: True))
        self.assertFalse(cierre.cierra(lambda: True), "solo la cierra uno")
        hecho = []
        with self.assertRaises(cierre.Cerrando), cierre.trabaja("x"):
            hecho.append(1)
        with self.assertRaises(cierre.Cerrando):
            cierre.aparte(hecho.append, 1, nombre="x")
        self.assertEqual(hecho, [])

    def test_what_goes_on_its_own_thread_counts_until_it_ends(self):
        sigue = threading.Event()
        with cierre.trabaja("x"):
            hebra = cierre.aparte(sigue.wait, 5, nombre="x")
        self.assertFalse(cierre.cierra(lambda: True))
        sigue.set()
        hebra.join(5)
        self.assertTrue(cierre.cierra(lambda: True))

    def test_many_at_once_never_leave_one_inside(self):
        for _ in range(60):
            cierre._VA.update(van={}, cerrando=False)
            dentro, vio, sale = [], [], threading.Barrier(9)

            def entra():
                sale.wait()
                try:
                    with cierre.trabaja("x"):
                        dentro.append(1)
                        time.sleep(0)
                        vio.append(cierre.cerrando())
                        dentro.pop()
                except cierre.Cerrando:
                    pass
            hebras = [threading.Thread(target=entra) for _ in range(8)]
            for h in hebras:
                h.start()
            sale.wait()
            while not cierre.cierra(lambda: True):
                pass
            self.assertEqual(dentro, [])
            for h in hebras:
                h.join()
            self.assertFalse(any(vio), "nadie estaba dentro con la puerta cerrada")

    def test_it_says_what_it_waits_for_and_for_how_long_and_never_what_was_asked(self):
        self.assertEqual(actualiza.por_que(), [])
        sigue = threading.Event()
        self.addCleanup(sigue.set)
        hebra = cierre.aparte(sigue.wait, 5, nombre="liv-cobro")
        llave = next(iter(cierre._VA["van"]))
        cierre._VA["van"][llave] = ("liv-cobro", time.monotonic() - 750)
        with cierre.trabaja("turno"), cierre.trabaja("liv-encargo-3"), cierre.trabaja("tarea"), mock.patch.object(procesa_reunion, "EN_ELLO", {1}), \
                mock.patch.object(encargos, "TODOS", [mock.Mock(como="marcha", titulo="Ordena las descargas", empezo=time.time() - 130), mock.Mock(como="hecho")]):
            dicho = actualiza.por_que()
            self.assertEqual(dicho[:2], ["un pago que llegó por correo, desde hace 12 min", "el encargo «Ordena las descargas», desde hace 2 min"])
            self.assertEqual(len(dicho), 4)
        sigue.set()
        hebra.join(5)
        self.assertEqual((cierre.dentro(), actualiza.por_que()), ([], []), "lo que acaba deja de contarse")

    def test_what_is_not_a_thread_also_holds_it(self):
        for hay in (mock.patch.object(encargos, "TODOS", [mock.Mock(como="marcha")]), mock.patch.object(procesa_reunion, "EN_ELLO", {1}),
                    mock.patch.object(reunion, "lee", lambda: {"reuniones": [{"estado": "grabando"}]})):
            with hay:
                self.assertFalse(cierre.cierra(actualiza.libre))
        self.assertTrue(cierre.cierra(actualiza.libre))


class ServidorSoloTests(unittest.TestCase):
    """La secuencia de la auditoria de la 1.5.2: el servidor lleva un rato solo, empieza a bajar la version, y vuelve la persona."""
    def setUp(self):
        casa_de_prueba(self)
        self.liv = mock.Mock(tocada=0.0)
        self.liv.ocupada.return_value = False
        self.lista = False
        for nombre, valor in (("se_puede", lambda: True), ("mira", mock.Mock()), ("hay", lambda: {"version": "9.0.0", "sha": "a"}),
                              ("preparada", lambda: self.lista), ("prepara", mock.Mock(side_effect=self.baja))):
            parche = mock.patch.object(actualiza, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        self.mientras = lambda: None

    def baja(self):
        self.mientras()
        self.lista = True

    def va(self, vez):
        return liv_nube._al_dia(self.liv, vez)

    def test_a_job_begun_while_it_downloads_is_not_cut(self):
        sigue, vez = threading.Event(), [0.0, False]
        self.addCleanup(sigue.set)
        with mock.patch.object(porton, "_TOCADA", [0.0]):
            self.mientras = lambda: cierre.aparte(sigue.wait, 5, nombre="trabajo")
            self.assertFalse(self.va(vez))
            self.assertFalse(cierre.cerrando())
            self.assertFalse(self.va(vez), "sigue en ello")
            sigue.set()
            hasta = time.monotonic() + 5
            while not self.va(vez) and time.monotonic() < hasta:
                time.sleep(0.01)
            self.assertTrue(cierre.cerrando())
        actualiza.prepara.assert_called_once_with()           # la que ya habia preparado, sin bajarla otra vez

    def test_someone_back_and_reading_is_not_thrown_out(self):
        with mock.patch.object(porton, "_TOCADA", [0.0]) as tocada:
            self.mientras = lambda: tocada.__setitem__(0, time.monotonic())
            self.assertFalse(self.va(vez := [0.0, False]))
            tocada[0] = time.monotonic() - liv_nube.NADIE - 1
            self.assertTrue(self.va(vez))

    def test_if_the_person_asked_for_it_it_only_waits_for_the_work(self):
        actualiza.al_acabar()
        with mock.patch.object(porton, "_TOCADA", [time.monotonic()]):
            with cierre.trabaja("x"):
                self.assertFalse(self.va([0.0, False]))
            self.assertTrue(self.va([0.0, False]), "acaba de tocar, y la ha pedido: no hay que esperar cinco minutos")


class VentanaTests(Caso):
    def setUp(self):
        super().setUp()
        self.abre()

    def test_asked_for_with_something_going_on_it_waits_and_says_so(self):
        listas = []
        with mock.patch.object(actualiza, "prepara", lambda: listas.append(1)), mock.patch.object(actualiza, "preparada", lambda: bool(listas)):
            with cierre.trabaja("x"):
                estado, dicho = self.dice("programa", {"que": "instala"})
                self.assertEqual((estado, dicho["reinicia"], dicho["programa"]["espera"]), (200, False, True))
                self.assertEqual(dicho["programa"]["por"], ["algo que has hecho en la ventana"])
                self.assertFalse(self.liv.salir.is_set() or cierre.cerrando())
            estado, dicho = self.dice("programa", {"que": "instala"})
            self.assertEqual((estado, dicho["reinicia"], len(listas)), (200, True, 1))
        self.assertTrue(self.liv.salir.wait(3) and self.liv.reinicia)
        estado, dicho = self.dice("tarea", {"pon": "Comprar tornillos"})
        self.assertEqual((estado, dicho["codigo"]), (503, "CERRANDO"))
        self.assertEqual(self.dice("pulso")[0], 200, "lo que solo mira sigue contestando")

    def corta(self):
        try:
            self.dice("programa", {"que": "instala"})
        except (OSError, HTTPException):
            pass

    def test_the_window_that_does_not_hear_it_does_not_leave_it_half_closed(self):
        with mock.patch.object(actualiza, "prepara"), mock.patch.object(servidor.Puerta, "_responde", side_effect=BrokenPipeError):
            threading.Thread(target=self.corta, daemon=True).start()
            self.assertTrue(self.liv.salir.wait(3))


class EntradasTests(unittest.TestCase):
    def test_every_kind_of_work_has_a_name_the_person_understands(self):
        nombres = set()
        for r in servidor.WEB.parent.joinpath("nucleo").glob("*.py"):
            if r.stem != "cierre":
                nombres |= set(re.findall(r'cierre\.aparte\(.*nombre=f?"([^"]+)"', r.read_text(encoding="utf-8")))
        self.assertGreater(len(nombres), 6)
        for nombre in nombres:
            self.assertTrue(any(nombre.startswith(llave) for llave, _ in actualiza.ESPERA_A), nombre)

    def test_every_thread_that_works_goes_through_the_door(self):
        """Un hilo nuevo se decide aqui: si cambia algo, va con `cierre.aparte`; si solo mira o vive con LIV, se apunta."""
        solo = {"cuaderno", "monday_proyectos", "tecla", "actualiza", "habla", "agente", "vuelta", "instala", "enlaces", "procesa_reunion", "manejo", "tiempo", "monday_agentes",
                "tablero", "choques", "turno", "servidor", "conectores", "estante", "mesa", "ensayo_cad", "copia", "monday", "cierre"}
        usan = {r.stem for r in servidor.WEB.parent.joinpath("nucleo").glob("*.py") if "threading.Thread(" in r.read_text(encoding="utf-8")}
        self.assertEqual(usan - solo, set())


if __name__ == "__main__":
    unittest.main()
