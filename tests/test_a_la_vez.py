"""Varios agentes a la vez: cada chat con su turno, ella libre, y dentro de cada programa uno solo."""
import json
import threading
import time
import unittest
from unittest import mock

from nucleo import trabajos_vista, hoja, agente, cola, coordinador, herramientas, hilo, lugar, programas, proyectos, repartir, reparto, taller, trabajos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, png, respuesta
from tests.test_agente import usa
from tests.test_servidor import Caso


class Pausa:
    """Turnos que no acaban hasta que se les dice, cada uno por el chat que lo lleva."""

    def __init__(self):
        self.dentro, self.sigue, self.fotos, self.todos = {}, {}, {}, []

    def turno(self, este, texto, emite, **mas):
        self.fotos[texto] = [f["nombre"] for f in mas.get("imagenes") or ()]
        with este.cerrojo:
            este._para.clear()
            sigue = self.sigue[este.chat] = threading.Event()      # suyo: el de una LIV que se cerro de golpe se queda como estaba
            self.todos.append(sigue)
            self.dentro.setdefault(texto, threading.Event()).set()
            while not sigue.wait(0.02):
                if este._para.is_set():
                    emite({"t": "parado", "quita": []})
                    return {}
            emite({"t": "texto", "d": "Hecho: " + texto})
            return {}

    def espera(self, texto):
        return self.dentro.setdefault(texto, threading.Event()).wait(5)


class ConPausa(Caso):
    def setUp(self):
        super().setUp()
        self.abre(respuesta([{"type": "text", "text": "x"}]))
        self.pausa = Pausa()
        parche = mock.patch.object(agente.Agente, "turno", autospec=True, side_effect=self.pausa.turno)
        parche.start()
        self.addCleanup(parche.stop)
        self.addCleanup(lambda: [e.set() for e in self.pausa.todos])
        self.salidas = {}

    def lanza(self, texto, donde):
        def va():
            self.salidas[texto] = self.turno(dato={"texto": texto}, mas={"X-Hilo": donde})
        t = threading.Thread(target=va)
        t.start()
        self.assertTrue(self.pausa.espera(texto))
        return t


class ALaVezTests(ConPausa):
    def test_two_chats_and_her_work_at_the_same_time(self):
        uno, dos = self.lanza("limpia el plano", "nuevo"), self.lanza("resume el informe", "nuevo")
        ella = self.lanza("hola", "liv")
        chats = {c["titulo"]: c for c in self.dice("trabajos")[1]["chats"]}
        self.assertEqual({c["como"] for c in chats.values()}, {"marcha"})
        plano, informe = chats["Limpia el plano"]["id"], chats["Resume el informe"]["id"]
        d = self.dice("sesion")[1]                 # al recargar la ventana se siguen todos
        self.assertEqual({t["hilo"] for t in [d["turno"], *d["turnos"]]}, {plano, informe, "liv"})
        self.pausa.sigue[informe].set()
        dos.join(5)
        self.assertEqual({c["id"]: c["como"] for c in self.dice("trabajos")[1]["chats"]}, {plano: "marcha", informe: ""})
        self.pausa.sigue[""].set()
        self.pausa.sigue[plano].set()
        uno.join(5)
        ella.join(5)
        for texto in ("limpia el plano", "resume el informe", "hola"):
            eventos = self.salidas[texto]
            self.assertEqual([e["d"] for e in eventos if e["t"] == "texto"], ["Hecho: " + texto])
            self.assertEqual(len({e["turno"] for e in eventos}), 1, "cada linea es de su turno")
            self.assertEqual([e["sec"] for e in eventos], list(range(1, len(eventos) + 1)))
        self.assertEqual(self.dice("trabajo_abre", {"id": informe})[1]["turnos"][0]["eventos"][0]["d"], "Hecho: resume el informe")

    def test_she_knows_what_the_others_are_doing_and_is_told_once(self):
        va = self.lanza("limpia el plano", "nuevo")
        chat = self.dice("trabajos")[1]["chats"][0]["id"]
        ella = self.lanza("hola", "liv")
        self.assertIn("trabajando ahora: «Limpia el plano»", self.liv.agente("").notas[-1])
        self.assertEqual(self.liv.como_van(), "")
        self.pausa.sigue[chat].set()
        va.join(5)
        self.assertIn("han acabado: «Limpia el plano»", self.liv.como_van())
        self.pausa.sigue[""].set()
        ella.join(5)

    def test_stopping_one_leaves_the_others(self):
        uno, dos = self.lanza("limpia el plano", "nuevo"), self.lanza("resume el informe", "nuevo")
        ids = {c["titulo"]: c["id"] for c in self.dice("trabajos")[1]["chats"]}
        self.assertEqual(self.dice("para", {"chat": ids["Limpia el plano"]})[1], {"parada": True})
        uno.join(5)
        self.assertEqual(self.salidas["limpia el plano"][-1]["como"], "parado")
        self.assertTrue(dos.is_alive())
        self.pausa.sigue[ids["Resume el informe"]].set()
        dos.join(5)
        self.assertEqual(self.salidas["resume el informe"][-1]["como"], "completo")

    def test_there_is_a_limit_and_she_is_not_in_it(self):
        hilos = [self.lanza(f"trabajo {n}", "nuevo") for n in range(coordinador.A_LA_VEZ)]
        codigo, _, crudo = self.pide("/api/turno", {"texto": "otro más"}, mas={"X-Hilo": "nuevo"})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (409, "TRABAJOS_LLENOS"))
        self.assertEqual(len(trabajos_vista.panel()["chats"]), coordinador.A_LA_VEZ, "lo que no cabe no deja un chat vacio")
        ella = self.lanza("hola", "liv")
        for e in list(self.pausa.sigue.values()):
            e.set()
        for t in [*hilos, ella]:
            t.join(5)
        self.assertEqual(self.liv._vueltas, [])

    def test_another_model_does_not_break_the_one_that_is_working(self):
        va = self.lanza("limpia el plano", "nuevo")
        chat = self.dice("trabajos")[1]["chats"][0]["id"]
        este = self.liv.agente(chat)
        self.dice("modelo", {"modelo": "claude-haiku-5-5"})
        self.assertIs(self.liv.agente(chat), este)
        self.pausa.sigue[chat].set()
        va.join(5)
        self.assertEqual(self.liv.agente(chat).elegido, "claude-haiku-5-5")


class ConReparto(ConPausa):
    def reparte(self, *trabajos_, desde=""):
        with hilo.dentro(desde):
            return repartir.reparte([t if isinstance(t, dict) else {"que": t, "titulo": t.capitalize()} for t in trabajos_])

    def espera(self, dice):
        for _ in range(200):
            if dice():
                return
            time.sleep(0.02)
        self.fail("no ha llegado a pasar")

    def ids(self):
        return {c["titulo"]: c["id"] for c in trabajos_vista.panel()["chats"]}

    def acaba_ya(self, *cuales):
        for c in cuales:
            self.espera(lambda: c in self.pausa.sigue)
            self.pausa.sigue[c].set()


class RepartirTests(ConReparto):
    """Una frase con varios trabajos: LIV abre los chats y los pone en marcha."""

    def test_one_sentence_opens_and_starts_every_chat(self):
        proyectos.pon("Hospital de Talca")
        dice = self.reparte({"que": "limpia el plano", "titulo": "Limpiar el plano", "programa": "autocad", "proyecto": "Hospital de Talca"},
                            {"que": "redacta el informe", "titulo": "Redactar el informe"})
        self.assertIn("En marcha, cada uno en su chat de «Trabajar»: «Limpiar el plano», «Redactar el informe».", dice)
        self.assertTrue(self.pausa.espera("limpia el plano") and self.pausa.espera("redacta el informe"))
        ids, d = self.ids(), self.dice("trabajos")[1]
        self.assertEqual({c["id"]: (c["como"], c["programa"]) for c in d["chats"]},
                         {ids["Limpiar el plano"]: ("marcha", "AutoCAD"), ids["Redactar el informe"]: ("marcha", "")})
        self.assertEqual([(c["nombre"], c["proyecto"]) for c in d["carpetas"]], [("Hospital de Talca", True)])
        solas = self.dice("pulso")[1]["solas"]
        self.assertEqual({(s["hilo"], s["dicho"]) for s in solas}, {(ids["Limpiar el plano"], "limpia el plano"), (ids["Redactar el informe"], "redacta el informe")})
        self.acaba_ya(*ids.values())
        self.espera(lambda: not self.liv._vueltas)
        self.assertEqual(self.dice("pulso")[1]["solas"], [])
        # La ventana lo sigue por su sesion, y al abrir el chat esta entero.
        uno = next(s for s in solas if s["dicho"] == "limpia el plano")
        t = self.dice("sesion", {"turno": uno["turno"], "sec": 0, "hilo": uno["hilo"]})[1]["turno"]
        self.assertEqual([(e["t"], e.get("d") or e.get("como")) for e in t["eventos"]], [("texto", "Hecho: limpia el plano"), ("fin", "completo")])
        self.assertEqual([(x["dicho"], x["eventos"][0]["d"]) for x in self.dice("trabajo_abre", {"id": uno["hilo"]})[1]["turnos"]],
                         [("limpia el plano", "Hecho: limpia el plano")])
        self.assertEqual(self.sentidos.dichas, [], "nada de esto se dice en voz alta")

    def test_what_does_not_fit_waits_and_starts_by_itself(self):
        dice = self.reparte(*[f"trabajo {n}" for n in range(6)])
        self.assertIn("En cola, empiezan solos según acaben otros: «Trabajo 4», «Trabajo 5».", dice)
        ids = self.ids()
        como = {c["titulo"]: c["como"] for c in self.dice("trabajos")[1]["chats"]}
        self.assertEqual([como[f"Trabajo {n}"] for n in range(6)], ["marcha"] * 4 + ["cola"] * 2)
        visto = self.dice("trabajo_abre", {"id": ids["Trabajo 5"]})[1]["turnos"]
        self.assertEqual((visto[0]["dicho"], visto[0]["eventos"][0]["d"]), ("trabajo 5", trabajos_vista.ESPERA_SITIO))
        self.assertIn("en cola: «Trabajo 4», «Trabajo 5»", self.liv.como_van())
        self.dice("trabajo", {"hace": "borra", "id": ids["Trabajo 4"]})        # borrar el chat lo saca de la cola
        self.acaba_ya(ids["Trabajo 1"])
        self.assertTrue(self.pausa.espera("trabajo 5"))
        self.assertEqual(self.liv.retoma.en_cola(), [])
        self.acaba_ya(*(ids[f"Trabajo {n}"] for n in (0, 2, 3, 5)))
        self.espera(lambda: not self.liv._vueltas)
        self.assertNotIn("trabajo 4", self.pausa.dentro)
        visto = self.dice("trabajo_abre", {"id": ids["Trabajo 5"]})[1]["turnos"]
        self.assertEqual([(v["dicho"], v["eventos"][0]["d"]) for v in visto], [("trabajo 5", "Hecho: trabajo 5")], "ya no dice que esta en la cola")

    def test_a_job_does_not_split_itself_again(self):
        self.reparte("limpia el plano")
        self.assertTrue(self.pausa.espera("limpia el plano"))
        chat = self.ids()["Limpia el plano"]
        with self.assertRaises(Fallo) as mal:
            self.reparte("la mitad", "la otra mitad", desde=chat)
        self.assertEqual((mal.exception.code, list(self.ids())), ("REPARTIR_OTRA_VEZ", ["Limpia el plano"]))
        self.acaba_ya(chat)

    def test_one_wrong_job_starts_none(self):
        for codigo, mandado in (("REPARTIR_NADA", []), ("REPARTIR_NADA", [{"que": "limpia"}, {"titulo": "Sin nada"}]), ("REPARTIR_NADA", "limpia"),
                                ("REPARTIR_MUCHOS", [{"que": "x"}] * 9), ("REPARTIR_LARGO", [{"que": "x" * 6000}] * 2)):
            with self.assertRaises(Fallo) as mal:
                repartir.reparte(mandado)
            self.assertEqual((mal.exception.code, self.ids()), (codigo, {}))

    def test_the_pictures_go_only_to_who_needs_them(self):
        taller.pon(png(), "captura.png")
        taller.toma()                                       # han ido con lo que ha dicho
        self.reparte({"que": "mira esto", "titulo": "Mirar", "fotos": True}, {"que": "redacta", "titulo": "Redactar"})
        self.assertTrue(self.pausa.espera("mira esto") and self.pausa.espera("redacta"))
        self.assertEqual(self.pausa.fotos, {"mira esto": ["captura.png"], "redacta": []})
        self.acaba_ya(*self.ids().values())

    def test_stopping_one_of_them(self):
        self.reparte("limpia el plano", "redacta el informe")
        self.assertTrue(self.pausa.espera("limpia el plano") and self.pausa.espera("redacta el informe"))
        ids = self.ids()
        self.assertEqual(self.dice("para", {"chat": ids["Limpia el plano"]})[1], {"parada": True})
        self.espera(lambda: self.liv.vuelta(ids["Limpia el plano"]) is None)
        self.assertIsNotNone(self.liv.vuelta(ids["Redacta el informe"]))
        self.acaba_ya(ids["Redacta el informe"])


class ColaTests(ConReparto):
    """LIV se cierra con trabajos en cola: ni se pierden, ni empiezan solos, ni empiezan dos veces."""

    def llena(self, n=6, **mas):
        self.reparte(*[{"que": f"trabajo {i}", "titulo": f"Trabajo {i}", **mas} for i in range(n)])
        for i in range(min(n, coordinador.A_LA_VEZ)):
            self.assertTrue(self.pausa.espera(f"trabajo {i}"))
        return self.ids()

    def otra_vez(self, acaban=True):
        """LIV se cierra y se abre otra, con lo que haya en el disco. `acaban`: a los que estaban en marcha les dio tiempo."""
        self.liv.salir.set()
        if acaban:
            for e in list(self.pausa.sigue.values()):
                e.set()
            self.espera(lambda: not self.liv._vueltas)
        self.pausa.dentro.clear()
        self.pausa.sigue = {}
        self.abre(respuesta([{"type": "text", "text": "x"}]))

    def en_disco(self):
        nombres = {c["id"]: c["titulo"] for c in trabajos_vista.panel()["chats"]}
        return sorted(nombres.get(r.stem, r.stem) for r in lugar.COLA.glob("t_*.json"))

    def como(self):
        return {c["titulo"]: c["como"] for c in self.dice("trabajos")[1]["chats"]}

    def notas(self, chat):
        return [(t["dicho"], [e["d"] for e in t["eventos"] if e["t"] == "nota"]) for t in self.dice("trabajo_abre", {"id": chat})[1]["turnos"]]

    def test_each_one_is_on_disk_until_it_ends(self):
        ids = self.llena()
        self.assertEqual(self.en_disco(), [f"Trabajo {n}" for n in range(6)], "empezar no lo quita")
        self.acaba_ya(ids["Trabajo 0"])
        self.assertTrue(self.pausa.espera("trabajo 4"))
        self.assertEqual(self.en_disco(), [f"Trabajo {n}" for n in range(1, 6)], "acabar, si")

    def test_one_cut_halfway_keeps_everything_and_only_the_person_repeats_it(self):
        """Lo que encontro la segunda auditoria: el encargo se quitaba al empezar, y con el cierre se perdian el encargo y sus fotos."""
        taller.pon(png(), "captura.png")
        taller.toma()
        ids = self.llena(5, fotos=True)
        self.otra_vez(acaban=False)
        d, chat = self.dice("sesion")[1], ids["Trabajo 1"]
        self.assertEqual(([q["titulo"] for q in d["quedan"]], [q["titulo"] for q in d["cortados"]]), (["Trabajo 4"], [f"Trabajo {n}" for n in range(4)]))
        self.assertEqual((self.como()["Trabajo 1"], self.notas(chat)), ("cortada", [("trabajo 1", [trabajos_vista.CORTADO])]))
        self.assertIn("sin acabar", self.liv.como_van())
        self.dice("trabajo", {"hace": "empieza", "id": ""})
        self.assertTrue(self.pausa.espera("trabajo 4"))
        time.sleep(0.1)
        self.assertEqual(set(self.pausa.dentro), {"trabajo 4"}, "«Empezarlos» no repite los que se cortaron")
        self.dice("trabajo", {"hace": "empieza", "id": chat})
        self.assertTrue(self.pausa.espera("trabajo 1"))
        self.assertEqual(self.pausa.fotos["trabajo 1"], ["captura.png"])
        self.assertIn("no repitas lo que ya conste hecho", self.liv.agente(chat).notas[-1])
        self.dice("trabajo", {"hace": "acabado", "id": ids["Trabajo 2"]})
        self.assertEqual((self.como()["Trabajo 2"], "Trabajo 2" in self.en_disco()), ("", False))
        self.assertEqual(self.pide("/api/trabajo", {"hace": "acabado", "id": ids["Trabajo 4"]})[0], 409, "uno en marcha no se da por acabado")

    def test_closing_at_any_point_of_the_start_loses_nothing(self):
        ids = self.llena(5)
        chat, papel = ids["Trabajo 4"], lugar.CHATS / f"{ids['Trabajo 4']}.jsonl"
        self.assertEqual(hoja.como_acabo(chat), "espera")
        hoja.empieza(chat, "tu_x", "trabajo 4")                 # hasta aqui llego: consta que empezo
        self.assertEqual([x["parado"] for x in cola.quedaron() if x["chat"] == chat], ["cortado"])
        with papel.open("a", encoding="utf-8") as f:
            f.write('{"turno": "tu_x", "ev": [{"t": "te')           # y a medio escribir como acabo
        self.assertEqual(hoja.como_acabo(chat), "cortado")
        papel.write_bytes(b"\xff\xfe\x00")
        self.assertEqual(hoja.como_acabo(chat), "cortado", "si no se entiende, no se dice que no empezo")

    def test_one_that_fails_can_be_done_again_whole(self):
        with mock.patch.object(self.pausa, "turno", side_effect=Fallo("No hay internet.", "RED", 502)) as falla, \
                mock.patch.object(agente.Agente, "turno", lambda *a, **k: falla()):
            self.reparte("trabajo 0")
            self.espera(lambda: self.como()["Trabajo 0"] == "cortada")
        chat = self.ids()["Trabajo 0"]
        self.assertEqual(hoja.como_acabo(chat), "fallo")
        self.otra_vez()
        self.assertEqual(self.como()["Trabajo 0"], "cortada", "tambien tras reiniciar")
        self.dice("trabajo", {"hace": "empieza", "id": chat})
        self.assertTrue(self.pausa.espera("trabajo 0"))
        self.acaba_ya(chat)
        self.espera(lambda: self.en_disco() == [])
        self.assertEqual(self.como()["Trabajo 0"], "")

    def test_the_same_picture_is_kept_once_and_goes_with_the_last_one(self):
        taller.pon(png(), "captura.png")
        taller.toma()
        ids = self.llena(3, fotos=True)
        self.assertEqual(len(list(lugar.COLA.glob("*.foto"))), 1)
        self.acaba_ya(ids["Trabajo 0"], ids["Trabajo 1"])
        self.espera(lambda: len(self.en_disco()) == 1)
        self.assertEqual(len(list(lugar.COLA.glob("*.foto"))), 1, "aun la lleva otro")
        self.acaba_ya(ids["Trabajo 2"])
        self.espera(lambda: list(lugar.COLA.iterdir()) == [])

    def test_the_queue_of_the_version_before_is_understood(self):
        ids = self.llena(5)
        papel = lugar.COLA / f"{ids['Trabajo 4']}.json"
        d = json.loads(papel.read_bytes())
        papel.write_text(json.dumps({**d, "v": 1, "fotos": [{"nombre": "a.png", "tipo": "image/png", "datos": "AAAA"}]}), encoding="utf-8")
        self.assertEqual([x["fotos"][0]["datos"] for x in cola.quedaron() if x["fotos"]], [b"\0\0\0"])

    def test_after_closing_they_wait_for_the_person_and_start_once(self):
        ids = self.llena()
        self.otra_vez()
        d = self.dice("sesion")[1]
        self.assertEqual(d["quedan"], [{"hilo": ids[f"Trabajo {n}"], "titulo": f"Trabajo {n}"} for n in (4, 5)])
        self.assertEqual([self.como()[f"Trabajo {n}"] for n in (3, 4, 5)], ["", "parada", "parada"])
        self.assertEqual(self.notas(ids["Trabajo 4"]), [("trabajo 4", [trabajos_vista.SE_QUEDO])])
        self.assertIn("sin empezar", self.liv.como_van())
        time.sleep(0.1)
        self.assertEqual(self.pausa.dentro, {}, "ninguno empieza solo")
        self.dice("trabajo", {"hace": "empieza", "id": ids["Trabajo 5"]})
        self.assertTrue(self.pausa.espera("trabajo 5"))
        self.assertEqual((self.como()["Trabajo 5"], self.como()["Trabajo 4"]), ("marcha", "parada"))
        codigo, _, crudo = self.pide("/api/trabajo", {"hace": "empieza", "id": ids["Trabajo 5"]})
        self.assertEqual((codigo, json.loads(crudo)["codigo"]), (409, "TRABAJO_YA"), "un segundo clic no lo empieza otra vez")
        self.dice("trabajo", {"hace": "empieza", "id": ""})
        self.assertTrue(self.pausa.espera("trabajo 4"))
        self.otra_vez()
        d = self.dice("sesion")[1]
        self.assertEqual((d["quedan"], d["cortados"], list(lugar.COLA.iterdir())), ([], [], []))

    def test_more_than_fit_go_back_to_the_queue_and_survive_again(self):
        ids = self.llena(8)
        self.acaba_ya(ids["Trabajo 0"])
        self.assertTrue(self.pausa.espera("trabajo 4"))
        self.otra_vez()
        self.assertEqual(self.liv.retoma.cortados(), [])
        self.reparte(*[f"nuevo {n}" for n in range(3)])
        self.dice("trabajo", {"hace": "empieza", "id": ""})
        self.assertTrue(self.pausa.espera("trabajo 5"), "en su orden")
        self.assertEqual([self.como()[f"Trabajo {n}"] for n in (6, 7)], ["cola", "cola"])
        self.assertEqual(self.notas(ids["Trabajo 6"]), [("trabajo 6", [trabajos_vista.ESPERA_SITIO])])
        self.otra_vez()
        self.assertEqual([q["titulo"] for q in self.dice("sesion")[1]["quedan"]], ["Trabajo 6", "Trabajo 7"])

    def test_while_closing_nothing_starts(self):
        ids = self.llena(5)
        self.liv.salir.set()
        self.acaba_ya(*(ids[f"Trabajo {n}"] for n in range(4)))
        self.espera(lambda: not self.liv._vueltas)
        self.assertNotIn("trabajo 4", self.pausa.dentro)
        self.assertEqual(self.en_disco(), ["Trabajo 4"])

    def test_one_with_something_done_after_does_not_come_back(self):
        ids = self.llena(5)
        with mock.patch.object(cola, "quita", side_effect=PermissionError):      # acaba y su archivo no se deja quitar
            self.acaba_ya(ids["Trabajo 0"])
            self.assertTrue(self.pausa.espera("trabajo 4"))
            self.acaba_ya(*(ids[f"Trabajo {n}"] for n in range(1, 5)))
            self.espera(lambda: not self.liv._vueltas)
        self.assertEqual(len(self.en_disco()), 5)
        self.otra_vez()
        d = self.dice("sesion")[1]
        self.assertEqual((d["quedan"], d["cortados"], list(lugar.COLA.iterdir())), ([], [], []))

    def test_what_could_not_be_saved_does_not_start_and_says_so(self):
        """Lo que reparte LIV cumple lo mismo que lo que pide la persona: sin guardarlo entero no se empieza."""
        for donde, que in ((cola, "guarda"), (hoja, "en_cola")):
            with self.subTest(que), mock.patch.object(donde, que, side_effect=OSError):
                dice = self.reparte("sin sitio " + que, "y otro " + que)
                self.assertIn(f"SIN EMPEZAR, porque no se han podido guardar en el disco: «Sin sitio {que}», «Y otro {que}»", dice)
                self.assertNotIn("En marcha", dice)
                self.assertNotIn("En cola", dice)
                chat = self.ids()["Sin sitio " + que]
                self.assertEqual((self.como()["Sin sitio " + que], self.liv.en_marcha(), self.en_disco()), ("nocabe", set(), []))
                self.assertEqual(self.notas(chat), [("sin sitio " + que, [trabajos_vista.SIN_GUARDAR])])
                # Con el disco igual, «Empezar» tampoco lo empieza, y sigue ahi.
                codigo, r = self.dice("trabajo", {"hace": "empieza", "id": chat})
                self.assertEqual((codigo, r["codigo"], self.como()["Sin sitio " + que]), (500, "TRABAJOS_DISCO", "nocabe"))
                self.assertIn("no se han podido guardar", self.liv.como_van())
            self.assertEqual(self.liv.en_marcha(), set(), "que vuelva a haber sitio no lo empieza solo")
            self.dice("trabajo", {"hace": "empieza", "id": chat})
            self.assertTrue(self.pausa.espera("sin sitio " + que))
            self.assertIn("Sin sitio " + que, self.en_disco())
            self.assertFalse(self.liv.agente(chat).notas, "no habia empezado: no hay nada que comprobar")
            self.acaba_ya(chat)
            self.espera(lambda: not self.liv._vueltas)

    def test_one_that_does_not_fit_does_not_stop_the_others(self):
        de_verdad = cola.guarda

        def guarda(x):
            if x["que"] == "trabajo 1":
                raise OSError
            de_verdad(x)
        with mock.patch.object(cola, "guarda", guarda):
            dice = self.reparte("trabajo 0", "trabajo 1", "trabajo 2")
        self.assertIn("En marcha, cada uno en su chat de «Trabajar»: «Trabajo 0», «Trabajo 2».", dice)
        self.assertIn("SIN EMPEZAR", dice)
        self.assertEqual(self.como(), {"Trabajo 0": "marcha", "Trabajo 1": "nocabe", "Trabajo 2": "marcha"})

    def test_writing_in_one_that_did_not_fit_starts_it_with_both_things(self):
        with mock.patch.object(cola, "guarda", side_effect=OSError):
            self.reparte("limpia el plano")
        chat = self.ids()["Limpia el plano"]
        va = threading.Thread(target=lambda: self.turno(dato={"texto": "sin las cotas"}, mas={"X-Hilo": chat}))
        va.start()
        self.assertTrue(self.pausa.espera("sin las cotas"))
        [x] = [json.loads(r.read_bytes()) for r in lugar.COLA.glob("t_*.json")]
        self.assertEqual(x["que"], "limpia el plano\n\nDespués añadió: sin las cotas")
        self.acaba_ya(chat)
        va.join(5)

    def test_a_broken_file_does_not_stop_the_others(self):
        ids = self.llena()
        (lugar.COLA / f"{ids['Trabajo 4']}.json").write_bytes(b"\0\0\0")
        self.otra_vez()
        self.assertEqual([q["titulo"] for q in self.dice("sesion")[1]["quedan"]], ["Trabajo 5"])
        self.assertEqual(self.notas(ids["Trabajo 4"]), [("trabajo 4", [hoja.NO_EMPEZO])])

    def test_deleting_the_chat_takes_it_out_for_good(self):
        ids = self.llena(5)
        self.otra_vez()
        self.dice("trabajo", {"hace": "borra", "id": ids["Trabajo 4"]})
        self.assertEqual((self.liv.retoma.parados(), list(lugar.COLA.iterdir())), ([], []))

    def test_with_the_list_of_chats_broken_nothing_is_thrown_away(self):
        self.llena(5)
        with mock.patch.object(lugar, "danado", lambda n: n == "TRABAJOS"), mock.patch.object(trabajos, "hay", lambda c: False):
            self.assertEqual(cola.quedaron(), [])
        self.assertEqual(len(self.en_disco()), 5)

    def test_writing_in_one_that_waited_starts_it_with_what_was_said(self):
        taller.pon(png(), "captura.png")
        taller.toma()
        ids = self.llena(5, fotos=True)
        chat = ids["Trabajo 4"]
        self.otra_vez()
        va = self.lanza("hazlo, pero en la capa nueva", chat)
        nota = self.liv.agente(chat).notas[-1]
        self.assertTrue("El encargo: trabajo 4]" in nota and "no había empezado" in nota, nota)
        self.assertEqual((self.pausa.fotos["hazlo, pero en la capa nueva"], self.liv.retoma.parados()), (["captura.png"], []))
        self.assertEqual([x["que"] for x in cola.quedaron()], ["trabajo 4\n\nDespués añadió: hazlo, pero en la capa nueva"], "si se corta, no se pierde lo dicho")
        self.acaba_ya(chat)
        va.join(5)
        self.assertEqual(list(lugar.COLA.iterdir()), [])
        self.assertEqual(self.notas(chat), [("trabajo 4", []), ("hazlo, pero en la capa nueva", [])], "lo que se pidio sigue a la vista")
        self.assertIn("Persona: trabajo 4", trabajos_vista.rastro(chat))


class PedidoDeVerasTests(Caso):
    """La frase entera, con Claude de mentira: ella reparte y los demas trabajan."""

    PIDE = {"trabajos": [{"que": "Limpia el plano ALFA", "titulo": "Limpiar el plano"}, {"que": "Redacta el informe BETA", "titulo": "Redactar el informe"}]}

    def test_she_splits_it_without_asking_and_each_one_only_knows_its_part(self):
        texto = lambda d: respuesta([{"type": "text", "text": d}])                       # noqa: E731
        self.abre(respuesta([usa("repartir", self.PIDE)], "tool_use"), texto("Listo."), texto("Listo."), texto("Listo."))
        eventos = self.turno(dato={"texto": "limpia el plano ALFA y redacta el informe BETA"}, mas={"X-Hilo": "liv"})
        paso = next(e for e in eventos if e["t"] == "accion")
        self.assertEqual((paso["ve"], paso["ok"], paso["reparte"]), ("repartir · 2 trabajos", True, True))
        self.assertFalse([e for e in eventos if e["t"] in ("permiso", "trabajo")], "ni pide permiso ni se la lleva a un chat")
        for _ in range(250):
            if not self.liv._vueltas:
                break
            time.sleep(0.02)
        chats = {c["titulo"]: c["id"] for c in trabajos_vista.panel()["chats"]}
        for titulo, suyo, ajeno in (("Limpiar el plano", "ALFA", "BETA"), ("Redactar el informe", "BETA", "ALFA")):
            dicho = trabajos_vista.turnos(chats[titulo])
            self.assertEqual([t["eventos"][0]["d"] for t in dicho], ["Listo."])
            self.assertIn(suyo, dicho[0]["dicho"])
            suyos = [p for p in self.red.pedidos if suyo in json.dumps(p["messages"]) and ajeno not in json.dumps(p["messages"])]
            self.assertEqual(len(suyos), 1)

    def test_after_reading_something_foreign_it_waits_for_the_click_and_shows_it_all(self):
        self.abre(respuesta([{"type": "text", "text": "x"}]))
        a, eventos = agente.Agente(cliente=object(), catalogo=herramientas.CATALOGO), []
        a.ajeno = True
        a._una(herramientas.por_nombre()["repartir"], self.PIDE, eventos.append, [], "repartir")
        (tarjeta,) = eventos
        self.assertEqual((tarjeta["t"], trabajos_vista.panel()["chats"]), ("permiso", []), "sin su clic no empieza ninguno")
        self.assertEqual(tarjeta["detalle"].split("repartir · 2 trabajos\n\n")[1], "1. Limpiar el plano\nLimpia el plano ALFA\n\n2. Redactar el informe\nRedacta el informe BETA")


class RepartoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(reparto._TIENE.clear)
        self.para, self.avisos = threading.Event(), []

    def coge(self, programa, quien, chat=""):
        with hilo.dentro(chat):
            reparto.coge(programa, quien, self.para, self.avisos.append)

    def test_the_second_waits_and_knows_for_whom(self):
        chat = trabajos.nuevo("limpia el plano")["id"]
        self.coge("autocad", "a", chat)
        self.coge("autocad", "a", chat)            # el mismo entra las veces que quiera
        self.coge("revit", "b")                    # y otro programa no molesta
        self.coge("monday", "b")
        entra = threading.Thread(target=self.coge, args=("autocad", "c"))
        entra.start()
        time.sleep(0.1)
        self.assertTrue(entra.is_alive())
        self.assertEqual(self.avisos, ["AutoCAD lo está usando «Limpia el plano»: espero a que acabe"])
        reparto.suelta("a")
        entra.join(3)
        self.assertEqual(reparto._TIENE["autocad"][0], "c")

    def test_two_never_wait_for_each_other(self):
        self.coge("autocad", "a")
        self.coge("revit", "b")
        with self.assertRaises(Fallo) as mal:
            self.coge("revit", "a")
        self.assertEqual(mal.exception.code, "PROGRAMA_EN_USO")

    def test_waiting_can_be_stopped(self):
        self.coge("sketchup", "a")
        self.para.set()
        with self.assertRaises(reparto.Dejalo):
            self.coge("sketchup", "b")

    def test_what_one_chat_prepared_in_revit_is_not_applied_from_another(self):
        uno, otro = trabajos.nuevo("cambia los ductos")["id"], trabajos.nuevo("cambia los muros")["id"]
        programas._PREPARADO.append("UPDATE ductos")
        programas._PREPARA[0] = uno
        with hilo.dentro(uno):
            programas._de_otro_chat()
        with hilo.dentro(otro), self.assertRaises(Fallo) as mal:
            programas._de_otro_chat()
        self.assertEqual(mal.exception.code, "REVIT_DE_OTRO")
        trabajos.haz({"hace": "borra", "id": uno})
        with hilo.dentro(otro):
            programas._de_otro_chat()              # aquel chat ya no esta: no se queda bloqueado para siempre


class ClicTests(unittest.TestCase):
    """Un clic que tiene que esperar a que otro suelte el programa."""

    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(reparto._TIENE.clear)
        self.hechos = []
        self.mano = mock.Mock(nombre="mano", propone=None, sale=False, espera=lambda a: True)
        self.mano.nombre = "usar_programa"
        self.mano.ve = lambda a: "AutoCAD · borrar"
        self.mano.hace = lambda a: self.hechos.append(a) or "hecho"
        self.mano.trae_ajeno = lambda a: False
        self.a = agente.Agente(cliente=object(), catalogo=herramientas.CATALOGO)
        self.a.pendientes[7], self.a.tarjetas[7] = (self.mano, {"programa": "autocad", "herramienta": "erase_entities"}, None), {"n": 7}

    def test_stopped_while_waiting_nothing_is_touched(self):
        reparto._TIENE["autocad"] = ("otro", "")
        eventos = []
        va = threading.Thread(target=self.a.decide, args=(7, True, eventos.append))
        va.start()
        for _ in range(100):
            if eventos:
                break
            time.sleep(0.02)
        self.assertIn("espero a que acabe", eventos[0]["ve"])
        self.assertIn(7, self.a.pendientes, "mientras espera, sigue sin hacerse")
        self.assertTrue(self.a.para())
        va.join(3)
        self.assertEqual((self.hechos, eventos[-1], self.a.pendientes), ([], {"t": "parado", "quita": [7]}, {}))
        self.assertIn("No se ha hecho", self.a.notas[-1])

    def test_after_the_click_the_program_is_free_again(self):
        with mock.patch.object(agente.Agente, "turno", return_value={"usd": 0.0}):
            self.a.decide(7, True, lambda e: None)
        self.assertEqual((len(self.hechos), reparto._TIENE), (1, {}))


if __name__ == "__main__":
    unittest.main()
