"""Lo que LIV dice sin que le pregunten no se da por dicho hasta que la ventana lo confirma, y lo que llega tarde se dice como toca."""
import datetime as dt
import json
import unittest
from unittest import mock

from nucleo import agenda, avisos, cobros, iniciativa, lugar, pedidos, recados, rutinas, servidor, tareas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_servidor import Caso as ConVentana

HOY = dt.datetime(2026, 12, 31, 9, 50)


class Base(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        recados.recupera()

    def abre_otra(self):
        """LIV se cierra de golpe y se abre otra, con lo que haya en el disco."""
        recados.recupera()

    def dame(self, reloj=HOY, ahora=0.0):
        return [x["dato"] for x in recados.dame(reloj.timestamp(), ahora)]

    def en_disco(self):
        return [x["id"] for x in lugar.lee(lugar.RECADOS, {}).get("recados", [])]

    def deja(self, de, t=HOY):
        return lambda cual, dato, clave: recados.deja(cual, "avisos", dato, "", de, clave, t.timestamp())


class EntregaTests(Base):
    def test_it_comes_back_with_the_same_id_until_the_window_confirms(self):
        recados.deja("aviso_1", "avisos", {"texto": "Llamar"}, "[nota]", t=HOY.timestamp())
        [uno] = recados.dame(HOY.timestamp(), 100.0)
        self.assertEqual(uno, {"clase": "avisos", "dato": {"texto": "Llamar", "id": "aviso_1"}, "nota": "[nota]"})
        self.assertEqual(recados.dame(HOY.timestamp(), 101.0), [], "se le da un momento para confirmar")
        [otra] = recados.dame(HOY.timestamp(), 100.0 + recados.OTRA_VEZ)
        self.assertEqual((otra["dato"], otra["nota"]), (uno["dato"], ""), "al modelo se le cuenta una vez")
        self.abre_otra()
        self.assertEqual(self.dame(), [uno["dato"]], "y si LIV se cierra sin que nadie lo confirme, tambien")
        for raro in (None, "aviso_1", [None, 3, "otro"], {}):
            recados.oido(raro)
        self.assertEqual(self.en_disco(), ["aviso_1"])
        recados.oido(["aviso_1"])
        self.assertEqual((self.dame(ahora=1e6), self.en_disco()), ([], []))
        self.assertTrue(recados.deja("aviso_1", "avisos", {"texto": "Llamar"}), "si lo vuelven a traer, ya esta dicho")
        self.assertEqual(self.dame(ahora=2e6), [])

    def test_nothing_unconfirmed_is_ever_thrown_away_to_make_room(self):
        with mock.patch.object(recados, "CABEN", 3):
            for i in range(3):
                self.assertTrue(recados.deja(f"a{i}", "avisos", {"texto": str(i)}, t=HOY.timestamp()))
            self.assertFalse(recados.deja("a3", "avisos", {"texto": "3"}, t=HOY.timestamp()), "no cabe: quien lo trae no lo da por dicho")
            self.assertTrue(recados.deja("a0", "avisos", {"texto": "0"}), "el que ya estaba, sigue a salvo")
            for i in range(4):                             # estas no tienen a quien volver
                recados.novedad({"clase": "liv", "texto": f"n{i}"})
            self.assertEqual([x["texto"] for x in self.dame()], ["0", "1", "2", "n0", "n1", "n2", "n3"])
            self.abre_otra()
            self.assertEqual(len(self.en_disco()), 7)
            recados.oido(self.en_disco())                  # se confirman todos de una vez, sean los que sean
            self.assertEqual(self.en_disco(), [])
            self.assertTrue(recados.deja("a3", "avisos", {"texto": "3"}, t=HOY.timestamp()))

    def test_a_reminder_that_does_not_fit_comes_back_from_its_place(self):
        avisos.pon("Llamar a la obra", a_las="09:50", dia="2026-12-31", ahora=HOY - dt.timedelta(hours=1))
        dichos = []
        with mock.patch.object(recados, "CABEN", 0):
            avisos.vencidos(HOY.timestamp(), deja=self.deja("aviso"))
        self.assertEqual(self.en_disco(), [])
        avisos.vencidos(HOY.timestamp(), deja=lambda cual, dato, clave: dichos.append(dato["texto"]) or True)
        self.assertEqual(len(dichos), 1)

    def test_a_broken_file_or_a_strange_line_stops_nothing(self):
        bueno = {"id": "a", "clase": "avisos", "dato": {"texto": "Llamar"}, "t": HOY.timestamp()}
        lugar.guarda(lugar.RECADOS, {"recados": [3, {"id": "b"}, {**bueno, "id": "c", "clase": "otra"}, {**bueno, "t": "ayer"}, bueno]})
        self.abre_otra()
        self.assertEqual(self.dame(), [{"texto": "Llamar", "id": "a"}])
        lugar.RECADOS.write_bytes(b"{roto")
        self.abre_otra()
        self.assertEqual(self.dame(), [])


class FuentesTests(Base):
    """Quien descubre algo no lo da por dicho hasta que esta a salvo."""
    def casos(self):
        avisos.pon("Llamar", a_las="09:50", dia="2026-12-31", ahora=HOY - dt.timedelta(hours=1))
        agenda.pon("Reunión de obra", "2026-12-31", "10", donde="Sala 2", ahora=HOY - dt.timedelta(hours=1))
        tareas.pon("Mandar los planos", "2026-12-31", ahora=HOY - dt.timedelta(hours=1), hora="11:00", aviso="2026-12-31T09:50")
        return (("aviso", lambda deja=None: avisos.vencidos(HOY.timestamp(), deja), 1), ("agenda", lambda deja=None: agenda.vencidas(HOY, deja), 1),
                ("tarea", lambda deja=None: tareas.recuerda(HOY, deja), 1))

    def test_with_the_disk_full_it_is_said_and_stays_pending_where_it_was(self):
        for de, mira, _n in self.casos():
            with self.subTest(de):
                with mock.patch.object(lugar, "guarda", side_effect=OSError("no queda sitio")):
                    mira(self.deja(de))
                    [visto] = self.dame()
                    recados.oido([visto["id"]])
                    with self.assertRaises((OSError, Fallo)):  # no puede apuntar que ya esta: el latido lo recoge y sigue
                        mira(self.deja(de))
                    self.assertEqual(self.dame(ahora=1e6), [], "se dice, y una sola vez")
                self.assertEqual(len(mira()), 1, "si LIV se cerrara ahora, su sitio aun lo tiene")

    def test_a_close_between_the_two_writes_loses_nothing_and_repeats_nothing(self):
        for de, mira, _n in self.casos():
            with self.subTest(de):
                guarda = lugar.guarda

                def corta(ruta, dato, *a):
                    if ruta != lugar.RECADOS:
                        raise KeyboardInterrupt        # LIV se cierra justo entre dejarlo a salvo y darlo por dicho
                    guarda(ruta, dato, *a)
                with mock.patch.object(lugar, "guarda", corta), self.assertRaises(KeyboardInterrupt):
                    mira(self.deja(de))
                self.abre_otra()
                mira(self.deja(de))
                [visto] = self.dame()
                recados.oido([visto["id"]])
                self.assertEqual((mira(), self.en_disco()), ([], []))

    def test_the_same_number_another_day_is_another_alert(self):
        for hora in ("09:00", "09:30"):                # al quedarse sin avisos, el numero 1 se vuelve a dar
            avisos.pon("Llamar", a_las=hora, dia="2026-12-31", ahora=HOY - dt.timedelta(hours=3))
            avisos.vencidos(HOY.timestamp(), self.deja("aviso"))
            self.assertEqual(len(self.dame()), 1)
            recados.oido(self.en_disco())


class TardeTests(Base):
    """Lo que no llego a decirse a su hora se dice como queda ahora, o no se dice."""
    def tarde(self, de, mira, **pasa):
        mira(HOY, self.deja(de))
        self.assertEqual(len(self.dame()), 1)
        self.abre_otra()
        return HOY + dt.timedelta(**pasa)

    def test_an_alert_says_when_it_was_for(self):
        avisos.pon("Llamar", a_las="09:50", dia="2026-12-31", ahora=HOY - dt.timedelta(hours=1))
        luego = self.tarde("aviso", lambda a, d: avisos.vencidos(a.timestamp(), d), hours=2)
        [visto] = self.dame(luego)
        self.assertEqual(visto["texto"], "Llamar")
        self.assertRegex(visto["tarde"], "a las 09:50$")

    def test_an_appointment_does_not_say_in_ten_minutes_two_hours_later(self):
        for pasa, dice in (({"minutes": 4}, "Tienes hoy a las 10:00: Reunión de obra, en Sala 2."),
                           ({"hours": 2}, "No llegué a avisarte. Tenías hoy a las 10:00: Reunión de obra, en Sala 2."),
                           ({"days": 1}, "No llegué a avisarte. Tenías ayer a las 10:00: Reunión de obra, en Sala 2.")):
            with self.subTest(dice):
                casa_de_prueba(self)
                self.abre_otra()
                agenda.pon("Reunión de obra", "2026-12-31", "10", donde="Sala 2", ahora=HOY - dt.timedelta(hours=1))
                self.assertEqual([d["texto"] for d in self.dame(self.tarde("agenda", agenda.vencidas, **pasa))], [dice])

    def test_an_appointment_moved_or_deleted_is_not_told(self):
        for hace in (lambda: agenda.quita(1, ahora=HOY), lambda: agenda.cambia(1, hora="16", ahora=HOY)):
            casa_de_prueba(self)
            self.abre_otra()
            agenda.pon("Reunión de obra", "2026-12-31", "10", ahora=HOY - dt.timedelta(hours=1))
            luego = self.tarde("agenda", agenda.vencidas, minutes=5)
            hace()
            self.assertEqual((self.dame(luego), self.en_disco()), ([], []))

    def test_a_task_is_told_as_it_is_now_and_not_if_it_is_done(self):
        for hace, quedan in ((lambda: None, 1), (lambda: tareas.cambia(1, hecha=True, ahora=HOY), 0), (lambda: tareas.quita(1), 0)):
            casa_de_prueba(self)
            self.abre_otra()
            tareas.pon("Mandar los planos", "2026-12-31", ahora=HOY - dt.timedelta(hours=1), aviso="2026-12-31T09:50")
            luego = self.tarde("tarea", tareas.recuerda, days=1)
            hace()
            vistos = self.dame(luego)
            self.assertEqual(len(vistos), quedan)
            for v in vistos:
                self.assertEqual(v["tarde"], "ayer a las 09:50")
                self.assertNotIn("para hoy", v["texto"])

    def test_the_summary_of_another_day_is_dropped_and_what_mattered_is_looked_at_again(self):
        tareas.pon("Mandar los planos", "2026-12-31", ahora=HOY - dt.timedelta(hours=1))
        r = iniciativa.resumen(HOY)
        nov = {"clase": "resumen", "titulo": "tu día", "texto": iniciativa.dicho(r), "resumen": r, "nota": "[n]"}
        self.assertIsNone(iniciativa.tarde(None, nov, HOY, HOY + dt.timedelta(days=1)))
        self.assertEqual(iniciativa.tarde(None, nov, HOY, HOY + dt.timedelta(hours=3))["resumen"]["dia"], r["dia"])
        lugar.guarda(lugar.INICIATIVA, {"dichos": {"x": "2026-12-31", "otro": "2026-12-31"}})
        ojo = {"clase": "ojo", "texto": "a.", "asuntos": [{"clave": "x"}]}
        self.assertEqual(iniciativa.tarde(None, ojo, HOY, HOY + dt.timedelta(hours=1)), ojo)
        self.assertIsNone(iniciativa.tarde(None, ojo, HOY, HOY + dt.timedelta(days=1)))
        self.assertEqual(iniciativa._todo()["dichos"], {"otro": "2026-12-31"})

    def test_a_card_is_told_as_it_is_now(self):
        with mock.patch.object(cobros, "_todo", return_value={"cobros": []}), mock.patch.object(pedidos, "_todo", return_value={"pedidos": []}):
            for clase in ("cobro", "pedido"):
                with mock.patch.object(recados.time, "time", return_value=HOY.timestamp()):
                    recados.novedad({"clase": clase, "titulo": "correo", "texto": "Ha llegado.", clase: {"id": "7"}, "nota": "[n]"})
                self.assertEqual(self.dame(HOY + dt.timedelta(seconds=30), ahora=0)[0][clase], {"id": "7"}, "recien llegada, tal cual")
                self.abre_otra()
                self.assertEqual((self.dame(HOY + dt.timedelta(hours=1)), self.en_disco()), ([], []), "ya no esta: no se ensena una tarjeta vieja")

    def test_old_news_go_but_what_the_person_asked_for_is_always_told(self):
        recados.deja("n", "novedades", {"clase": "vigila", "texto": "Ha llegado un archivo."}, t=HOY.timestamp())
        recados.deja("a", "avisos", {"texto": "Llamar"}, t=HOY.timestamp())
        self.assertEqual([d["texto"] for d in self.dame(HOY + dt.timedelta(days=3))], ["Ha llegado un archivo.", "Llamar"])
        self.assertEqual([d["texto"] for d in self.dame(HOY + dt.timedelta(days=9), 1e6)], ["Llamar"])

    def test_if_it_cannot_be_asked_it_is_told_as_it_was(self):
        with mock.patch.dict(recados.AHORA, {"agenda": mock.Mock(side_effect=RuntimeError("rota"))}):
            recados.deja("c", "avisos", {"texto": "En 10 minutos: Reunión."}, de="agenda", clave=[1, "x"], t=HOY.timestamp())
            self.assertEqual([d["texto"] for d in self.dame(HOY + dt.timedelta(hours=1))], ["En 10 minutos: Reunión."])


class VentanaTests(ConVentana):
    def pulso(self):
        d = self.dice("pulso")[1]
        return d["avisos"], d["novedades"]

    def test_through_the_beat_a_lost_answer_and_a_close(self):
        self.abre()
        avisos.pon("Llamar a Hidrotec", en_minutos=0.0001)
        nueva = {"clase": "vigila", "titulo": "Descargas", "texto": "Ha llegado oferta.pdf.", "nota": "[ruta]"}
        with mock.patch.object(rutinas, "toca", side_effect=[[], [dict(nueva)], [], [], [], []]):
            __import__("time").sleep(0.05)
            (aviso,), _ = self.pulso()
            _, (novedad,) = self.pulso()
            self.assertNotIn("nota", novedad)
            self.assertEqual(self.pulso(), ([], []), "en espera de la confirmacion")
            servidor.Liv(agente=self.liv.agente(""), sentidos=self.liv.sentidos)              # otra LIV, con el mismo disco
            avs, novs = self.pulso()
            self.assertEqual(([a["id"] for a in avs], [n["id"] for n in novs]), ([aviso["id"]], [novedad["id"]]))
            self.assertEqual(self.dice("oido", {"ids": [aviso["id"], novedad["id"]]}), (200, {"vale": True}))
            self.assertEqual(json.loads(lugar.RECADOS.read_text(encoding="utf-8")), {"recados": []})

    def test_a_source_that_breaks_does_not_silence_the_others(self):
        self.abre()
        avisos.pon("Llamar a Hidrotec", en_minutos=0.0001)
        __import__("time").sleep(0.05)
        rota = RuntimeError("rota")
        with mock.patch.object(tareas, "recuerda", side_effect=rota), mock.patch.object(rutinas, "toca", side_effect=rota), mock.patch.object(cobros, "toca", side_effect=rota):
            self.liv.decir.append("Ya tengo la versión 9.")
            avs, novs = self.pulso()
        self.assertEqual(([a["texto"] for a in avs], [n["texto"] for n in novs]), (["Llamar a Hidrotec"], ["Ya tengo la versión 9."]))


if __name__ == "__main__":
    unittest.main()
