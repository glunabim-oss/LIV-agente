"""Los avisos en la tablet con LIV cerrada: que se cifren como dice la norma, que salgan a su hora y una sola vez."""
import base64
import datetime as dt
import json
import time
import unittest
from unittest import mock

from nucleo import agenda, al_terminar, aparatos, avisos, cofre, empuja, enlace, lugar, pestillo, recados, red, tareas, trabajos, webpush
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_nube import HAY_SERVIDOR, Casa, Navegador

try:
    from cryptography.hazmat.primitives.asymmetric import ec
except ImportError:                                # en el PC no hace falta: esto es del servidor
    ec = None
DIA = dt.datetime(2027, 3, 10, 12, 0).timestamp()


def navegador(sitio="fcm.googleapis.com", cual="uno"):
    """Lo que da un navegador al permitirle los avisos, y con que se abre lo que recibe."""
    llave = ec.generate_private_key(ec.SECP256R1())
    return {"endpoint": f"https://{sitio}/fcm/send/{cual}", "keys": {"p256dh": webpush.b64(webpush._punto(llave)), "auth": webpush.b64(b"0123456789abcdef")}}, llave


def abre(crudo: bytes, llave, auth=b"0123456789abcdef") -> dict:
    """Lo que hace el navegador al otro lado."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    sal, suya, resto = crudo[:16], crudo[21:86], crudo[86:]
    comun = llave.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), suya))
    saca = lambda de, con, para, n: HKDF(hashes.SHA256(), n, con, para).derive(de)       # noqa: E731
    entrada = saca(comun, auth, b"WebPush: info\0" + webpush._punto(llave) + suya, 32)
    texto = AESGCM(saca(entrada, sal, b"Content-Encoding: aes128gcm\0", 16)).decrypt(saca(entrada, sal, b"Content-Encoding: nonce\0", 12), resto, None)
    return json.loads(texto[:-1])


@unittest.skipUnless(ec, "sin el paquete de cifrado, que solo lleva el servidor")
class NormaTests(unittest.TestCase):
    def test_the_example_of_the_standard(self):
        """RFC 8291, apartado 5: con sus mismas llaves tiene que salir byte a byte lo mismo."""
        sale = webpush.cierra(b"When I grow up, I want to be a watermelon", "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", "BTBZMqHH6r4Tts7J_aSIgg",
                              webpush._privada("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), webpush.de_b64("DGv6ra1nlYgDCS1FRnbzlw"))
        self.assertEqual(webpush.b64(sale), "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_"
                                            "yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")

    def test_the_signature_is_for_that_service_and_says_nothing_of_the_person(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        llave = webpush.llave_nueva()
        dicho = webpush.firma("https://web.push.apple.com/abc", llave, 1_000_000)
        t, k = dicho.removeprefix("vapid t=").split(", k=")
        self.assertEqual(k, webpush.publica(llave))
        cabeza, cuerpo, sello = t.split(".")
        self.assertEqual(json.loads(webpush.de_b64(cuerpo)), {"aud": "https://web.push.apple.com", "exp": 1_000_000 + 43200, "sub": webpush.CONTACTO})
        crudo = webpush.de_b64(sello)
        self.assertEqual(len(crudo), 64)
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), webpush.de_b64(k)).verify(
            encode_dss_signature(int.from_bytes(crudo[:32], "big"), int.from_bytes(crudo[32:], "big")), f"{cabeza}.{cuerpo}".encode(), ec.ECDSA(hashes.SHA256()))

    def test_it_only_calls_the_services_of_the_browsers(self):
        bueno, _ = navegador()
        self.assertEqual(webpush.vale(bueno)["endpoint"], bueno["endpoint"])
        for mal in ("http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://fcm.googleapis.com.malo.test/x", "https://fcm.googleapis.com:8443/x", "https://yo@fcm.googleapis.com/x", "https://malo.test/x", ""):
            with self.assertRaises(Fallo, msg=mal):
                webpush.vale({**bueno, "endpoint": mal})
        for llaves in ({}, None, {**bueno["keys"], "auth": "corta"}, {**bueno["keys"], "p256dh": webpush.b64(b"\x04" + b"\x01" * 64)}):
            with self.assertRaises(Fallo):
                webpush.vale({**bueno, "keys": llaves})
        for dado in ("web.push.apple.com", "updates.push.services.mozilla.com", "wns2-by3p.notify.windows.com"):
            webpush.vale(navegador(dado)[0])


@unittest.skipUnless(ec, "sin el paquete de cifrado, que solo lleva el servidor")
class AvisarTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        empuja._ARMADOS.clear()
        recados.recupera()
        self.llegan, self.contesta = [], 201
        p = mock.patch.object(red, "manda", self.manda)
        p.start()
        self.addCleanup(p.stop)
        self.tablet = self.alta("Tablet")

    def alta(self, nombre, texto=True):
        a, _ = aparatos.alta(aparatos.codigo()["codigo"], nombre, "ventana", "482915")
        dado, llave = navegador(cual=nombre.encode("ascii", "ignore").decode())
        empuja.desde_ventana(a["id"], {"pon": dado, "texto": texto})
        return a["id"], dado["endpoint"], llave

    def manda(self, direccion, datos, cabeceras, espera=15):
        self.llegan.append((direccion, datos, cabeceras))
        return self.contesta

    def leidos(self, de=None):
        _, direccion, llave = de or self.tablet
        return [abre(d, llave) for a, d, _ in self.llegan if a == direccion]

    def test_a_reminder_rings_on_time_and_once_even_if_the_pc_already_said_it(self):
        tareas.pon("Llamar a Marta", aviso=dt.datetime.fromtimestamp(DIA).isoformat(timespec="minutes"), ahora=dt.datetime.fromtimestamp(DIA - 7200))
        empuja.da_vuelta(DIA - 30)
        self.assertEqual(self.llegan, [], "aun no es la hora")
        self.assertEqual(len(tareas.recuerda(dt.datetime.fromtimestamp(DIA + 1))), 1)      # la LIV del PC lo da por dicho antes
        for n in range(4):
            empuja.da_vuelta(DIA + 10 + n * 5)
        self.assertEqual(len(self.leidos()), 1)
        self.assertIn("Llamar a Marta", self.leidos()[0]["titulo"])
        self.assertEqual(self.llegan[0][2]["Urgency"], "high")
        self.assertNotIn(b"Marta", self.llegan[0][1])

    def test_a_full_queue_throws_nothing_away(self):
        self.contesta = 503                        # el servicio no va
        with mock.patch.object(empuja, "CABEN", 3), mock.patch.object(empuja, "RECUERDA", 5):
            self.assertEqual([empuja._encola(f"n_{i}", "LIV", f"aviso {i}", False, ahora=DIA) for i in range(5)], [True, True, True, False, False])
            self.assertTrue(empuja._encola("n_0", "LIV", "aviso 0", False, ahora=DIA), "ese ya estaba")
            self.assertTrue(empuja._encola("urge", "Agenda", "Visita de obra", True, ahora=DIA), "lo que tiene hora entra antes")
            with self.assertRaises(Fallo) as mal:
                empuja.llega({"id": "pc_1", "titulo": "LIV", "texto": "x"})
            self.assertEqual(mal.exception.code, "AVISOS_LLENO")
            self.assertEqual([x["id"] for x in empuja._todo()["cola"]], ["n_0", "n_1", "n_2", "urge"])
            self.contesta = 201
            empuja.reparte(DIA + 5)
            self.assertEqual(empuja._todo()["cola"], [])
            self.assertTrue(empuja._encola("n_3", "LIV", "aviso 3", False, ahora=DIA), "no se dio por hecho: vuelve a ofrecerse y entra")

    def test_an_appointment_deleted_meanwhile_does_not_ring(self):
        dia = dt.datetime.fromtimestamp(DIA)
        agenda.pon("Visita de obra", dia.date().isoformat(), "12:15", avisa=15, ahora=dia - dt.timedelta(hours=2))
        empuja.da_vuelta(DIA - 20)
        self.assertTrue(empuja._ARMADOS)
        agenda.quita(1, ahora=dia)
        empuja.da_vuelta(DIA + 25)
        self.assertEqual(self.llegan, [])

    def test_a_plain_notice_rings_at_its_minute(self):
        lugar.guarda(lugar.AVISOS, [{"id": 1, "texto": "Sacar el pan", "cuando": DIA}])
        self.assertEqual(len(avisos.vencidos(DIA + 1, lambda *_: False)), 1)
        for t in (-30, -10, -1):
            empuja.da_vuelta(DIA + t)
        self.assertEqual(self.llegan, [])
        empuja.da_vuelta(DIA + 1)
        self.assertEqual(self.leidos()[0]["texto"], "Sacar el pan")

    def test_what_was_seen_in_a_window_is_not_sent(self):
        recados.deja("n_1", "novedades", {"clase": "cobro", "titulo": "pago", "texto": "Ha llegado un pago."}, t=DIA)
        recados.deja("n_2", "novedades", {"clase": "pc", "titulo": "tu PC", "texto": "«Plano»: terminado."}, t=DIA)
        empuja.da_vuelta(DIA + 5)
        recados.oido(["n_1"])
        empuja.da_vuelta(DIA + 25)
        self.assertEqual([(x["titulo"], x["texto"]) for x in self.leidos()], [("Tu PC", "«Plano»: terminado.")])

    def test_at_night_only_what_cannot_wait(self):
        noche = DIA + 11 * 3600                    # las once
        recados.deja("n_1", "novedades", {"clase": "cobro", "titulo": "pago", "texto": "Ha llegado un pago."}, t=noche)
        recados.deja("n_2", "novedades", {"clase": "pc", "titulo": "tu PC", "texto": "Terminado."}, t=noche)
        empuja.da_vuelta(noche + 30)
        self.assertEqual([x["texto"] for x in self.leidos()], ["Terminado."])
        empuja.da_vuelta(noche + 8 * 3600 + 60)
        self.assertEqual([x["texto"] for x in self.leidos()], ["Terminado.", "Ha llegado un pago."])
        empuja.desde_ventana(self.tablet[0], {"noche": False})
        recados.deja("n_3", "novedades", {"clase": "cobro", "titulo": "pago", "texto": "Otro."}, t=noche)
        empuja.da_vuelta(noche + 30)
        self.assertEqual(len(self.llegan), 3)

    def test_each_device_gets_its_own_and_one_that_fails_is_tried_again(self):
        movil = self.alta("Teléfono", texto=False)
        recados.deja("n_1", "novedades", {"clase": "pc", "titulo": "tu PC", "texto": "Terminado."}, t=DIA)
        de = self.manda
        with mock.patch.object(red, "manda", lambda d, *a, **k: 503 if d == movil[1] else de(d, *a, **k)):
            empuja.da_vuelta(DIA + 25)
        self.assertEqual((len(self.leidos()), len(self.leidos(movil))), (1, 0))
        empuja.da_vuelta(DIA + 27)
        self.assertEqual(len(self.llegan), 1, "todavia no se insiste")
        empuja.da_vuelta(DIA + 80)
        self.assertEqual((len(self.leidos()), [x["texto"] for x in self.leidos(movil)]), (1, [empuja.OCULTO]))
        self.assertEqual(empuja._todo()["cola"], [])

    def test_closed_in_the_middle_it_goes_on_and_old_ones_are_dropped(self):
        recados.deja("n_1", "novedades", {"clase": "pc", "titulo": "tu PC", "texto": "Terminado."}, t=DIA)
        self.contesta = 500
        empuja.da_vuelta(DIA + 25)
        empuja._ARMADOS.clear()                    # LIV se reinicia: lo que falta esta en el disco
        self.contesta, self.llegan = 201, []
        empuja.da_vuelta(DIA + 100)
        self.assertEqual(len(self.llegan), 1)
        self.contesta = 500
        recados.deja("n_2", "novedades", {"clase": "pc", "titulo": "tu PC", "texto": "Otro."}, t=DIA)
        empuja.da_vuelta(DIA + 200)
        self.llegan.clear()
        empuja.da_vuelta(DIA + 90000)
        self.assertEqual((self.llegan, empuja._todo()["cola"]), ([], []))

    def test_a_removed_or_locked_device_gets_nothing(self):
        self.contesta = 410
        recados.deja("n_1", "novedades", {"clase": "pc", "titulo": "tu PC", "texto": "Terminado."}, t=DIA)
        empuja.da_vuelta(DIA + 25)
        self.assertFalse(empuja.estado(self.tablet[0])["puesto"], "el navegador ya no los quiere")
        self.contesta = 201
        otro = self.alta("Otra")
        for _ in range(aparatos.FALLOS):
            with self.assertRaises(Fallo):
                aparatos.comprueba(otro[0], "000000")
        self.assertEqual(aparatos.con_avisos(), [])
        with self.assertRaises(Fallo):
            empuja.desde_ventana(otro[0], {"prueba": True})

    def test_nothing_secret_is_kept_open(self):
        with mock.patch.object(cofre, "cifra", lambda x: {"como": "claro", "dato": base64.b64encode(x[::-1].encode()).decode()}), mock.patch.object(cofre, "abre", lambda s: base64.b64decode((s or {}).get("dato", "")).decode()[::-1]):
            a = self.alta("Tercera")
            lugar.EMPUJA.unlink()
            llave = empuja._llave()
            dicho = lugar.APARATOS.read_text("utf-8") + lugar.EMPUJA.read_text("utf-8")
        for secreto in (a[1], llave, "MDEyMzQ1Njc4OWFiY2RlZg"):
            self.assertNotIn(secreto, dicho)

    def test_a_long_job_that_ends_with_nobody_there_reaches_the_tablet_once_and_also_at_night(self):
        noche = dt.datetime.fromtimestamp(DIA).replace(hour=23, minute=30).timestamp()
        with mock.patch.object(al_terminar.time, "time", lambda: noche):
            al_terminar.acabo("s1", "Limpia el plano", "completo", "El plano está limpio.", 300)
            al_terminar.acabo("e1", "Parte de la mañana", "hecho", "Hoy no hay nada.", 300, rutina=True)
        for t in (5, 25, 45):
            empuja.da_vuelta(noche + t, lambda: 900.0)
        self.assertEqual([(x["titulo"], x["texto"]) for x in self.leidos()], [("LIV ha terminado", "«Limpia el plano»: El plano está limpio.")])
        empuja.da_vuelta(noche + 9 * 3600, lambda: 900.0)
        self.assertEqual(self.leidos()[-1]["texto"], "«Parte de la mañana»: Hoy no hay nada.")

    def test_touching_one_opens_its_own_thing_and_what_is_gone_is_read(self):
        hoy = dt.datetime.now().replace(second=0, microsecond=0)
        tareas.pon("Llamar a Marta", hoy.date().isoformat())
        tarea = tareas.vistas()["pendientes"][0]["n"]
        chat = trabajos.nuevo("Prepara el informe")["id"]
        va = {"t": {"tarea": tarea}, "c": empuja._de_su_clave("agenda", [4, "2027-03-10T16:00"]), "h": {"chat": chat}, "p": {"panel": "pc_pedido"}, "pc_9": None}
        for cual, suyo in va.items():
            empuja._encola(cual, "LIV ha terminado", "Texto " + cual, True, ahora=time.time(), va=suyo)
        abre = lambda cual: empuja.desde_ventana(self.tablet[0], {"abre": cual})["abre"]        # noqa: E731
        self.assertEqual((abre("t")["que"], abre("t")["tarea"]["n"]), ("tarea", tarea))
        self.assertEqual((abre("c")["que"], abre("c")["dia"]), ("dia", "2027-03-10"))
        self.assertEqual(abre("h"), {"que": "chat", "chat": chat})
        self.assertEqual(abre("p")["que"], "pc_pedido")
        self.assertEqual(abre("pc_9"), {"que": "ella", "titulo": "LIV ha terminado", "texto": "Texto pc_9"}, "lo del PC se lee: su chat no esta aqui")
        self.assertIsNone(abre("de hace un mes"))
        tareas.cambia(tarea, hecha=True)
        trabajos.haz({"hace": "borra", "id": chat})
        self.assertEqual([(abre(x)["que"], abre(x)["texto"]) for x in "th"], [("ella", "Texto t"), ("ella", "Texto h")])
        empuja._encola("nuevo", "a", "b", True, ahora=time.time() + empuja.GUARDA + 9)
        self.assertEqual([x["id"] for x in empuja._todo()["salidos"]], ["nuevo"], "no se guardan para siempre")
        empuja.reparte()
        self.assertEqual(set(self.leidos()[0]), {"id", "titulo", "texto", "botones"}, "en el aviso no viaja que se abre")

    def test_each_kind_knows_what_it_opens(self):
        recados.deja("n_1", "novedades", {"clase": "reunion", "titulo": "Obra", "texto": "Ya está el acta."}, t=DIA)
        recados.deja("tarea_3_x", "avisos", {"tarea": 3, "texto": "Recordatorio: x."}, de="tarea", clave=[3, "2027-03-10T12:00"], t=DIA)
        recados.deja("cita_3_x", "avisos", {"cita": True, "texto": "En 10 minutos: x."}, de="agenda", clave=[3, "2027-03-10T12:00"], t=DIA)
        recados.deja("a_1", "avisos", {"texto": "Saca la basura."}, de="aviso", clave=DIA, t=DIA)
        empuja.da_vuelta(DIA + 25)
        self.assertEqual({x["id"]: x["va"] for x in empuja._todo()["salidos"]}, {
            "n_1": {"panel": "reuniones"}, "tarea_3_x": {"tarea": 3, "dicho": "Recordatorio: x."}, "cita_3_x": {"cita": 3, "dia": "2027-03-10", "dicho": "En 10 minutos: x."}, "a_1": {"dicho": "Saca la basura."}})

    def test_a_reminder_is_read_at_a_glance_and_said_aloud_when_touched(self):
        ahora = dt.datetime.now().replace(second=0, microsecond=0)
        tareas.pon("Llamar a Marta", ahora.date().isoformat(), hora=f"{ahora:%H:%M}", prioridad="alta")
        t = tareas.una(1)
        lugar.guarda(lugar.TAREAS, {**tareas._todo(), "tareas": [{**t, "proyecto": "Torre Norte", "aviso": ahora.isoformat(timespec="minutes"), "avisada": False}]})
        empuja.da_vuelta(time.time())
        empuja.da_vuelta(time.time() + empuja.ANTES + 1)
        leido = self.leidos()[0]
        self.assertEqual((leido["titulo"], leido["texto"]), ("Llamar a Marta", f"Torre Norte · Hoy a las {ahora:%H:%M} · Prioridad alta"))
        self.assertFalse(tareas.una(1)["avisada"], "mandarlo no es haberlo visto")
        va = empuja.desde_ventana(self.tablet[0], {"abre": leido["id"]})["abre"]
        self.assertEqual((va["que"], va["di"][:28]), ("tarea", "Recordatorio: Llamar a Marta"))
        self.assertTrue(tareas.una(1)["avisada"], "lo ha tocado: ni aqui ni en el PC se repite")
        self.assertEqual(recados.dame(), [])

    def suena(self, **suyo):
        """Una tarea cuyo recordatorio acaba de llegar a la tablet."""
        ahora = dt.datetime.now().replace(second=0, microsecond=0)
        tareas.pon("Llamar a Marta", ahora.date().isoformat(), **suyo)
        lugar.guarda(lugar.TAREAS, {**tareas._todo(), "tareas": [{**tareas.una(1), "aviso": ahora.isoformat(timespec="minutes"), "avisada": False}]})
        empuja.da_vuelta(time.time())
        empuja.da_vuelta(time.time() + empuja.ANTES + 1)
        return self.leidos()[-1]

    def test_done_and_later_are_answered_from_the_notice(self):
        x = self.suena()
        self.assertEqual(x["botones"], ["hecha", "luego"])
        antes = dt.datetime.now()
        empuja.contesta(x["id"], "luego")
        t = tareas.una(1)
        falta = (dt.datetime.fromisoformat(t["aviso"]) - antes).total_seconds() / 60
        self.assertTrue(10 <= falta <= 11 and not t["avisada"] and not t["hecha"], (falta, t))
        # Ni un segundo antes, tampoco recien empezado el minuto; y en punto, no un minuto de mas.
        for micros, sale in ((980_000, "2026-12-30T10:02"), (0, "2026-12-30T10:01")):
            guardado = tareas._todo()
            tareas.aplaza(1, 10, dt.datetime(2026, 12, 30, 9, 51, 0, micros))
            self.assertEqual(tareas.una(1)["aviso"], sale)
            lugar.guarda(lugar.TAREAS, guardado)
        empuja.contesta(x["id"], "luego")
        self.assertEqual(tareas.una(1)["aviso"], t["aviso"], "pulsarlo en dos aparatos no lo retrasa mas")
        empuja.contesta(x["id"], "hecha")
        self.assertTrue(tareas.una(1)["hecha"])
        empuja.contesta(x["id"], "luego")
        self.assertTrue(tareas.una(1)["hecha"])
        for cual, que, code in (("otro", "hecha", "AVISO_VIEJO"), (x["id"], "borra", "AVISO_QUE")):
            with self.assertRaises(Fallo) as c:
                empuja.contesta(cual, que)
            self.assertEqual(c.exception.code, code)

    def test_a_repeated_one_goes_back_to_its_hour(self):
        x = self.suena(repite="diaria")
        hora = tareas.una(1)["aviso"][11:]
        empuja.contesta(x["id"], "luego")
        self.assertNotEqual(tareas.una(1)["aviso"][11:], hora)
        empuja.contesta(x["id"], "hecha")
        otra = tareas.una(tareas.una(1)["sigue"])
        self.assertEqual((otra["aviso"][11:], otra["era"]), (hora, ""))
        empuja.contesta(x["id"], "hecha")
        self.assertEqual(len(tareas._todo()["tareas"]), 2, "hecha dos veces no deja dos siguientes")

    def test_moving_a_put_off_task_starts_from_its_own_hour(self):
        dia = dt.date.today() + dt.timedelta(days=3)
        tareas.pon("Visita", dia.isoformat(), hora="10:00", aviso="30 minutos antes")
        tareas.aplaza(1, 10)
        self.assertEqual(tareas.una(1)["era"], f"{dia}T09:30")
        tareas.cambia(1, hora="12:00")
        self.assertEqual((tareas.una(1)["aviso"], tareas.una(1)["era"]), (f"{dia}T11:30", ""))

    def test_a_plain_notice_and_an_appointment_can_wait_and_the_rest_has_no_buttons(self):
        for cual, va in (("a_1", {"dicho": "Saca la basura."}), ("c_1", {"dia": "2027-03-10", "dicho": "En 10 minutos: Visita de obra, en Talca."}), ("f_1", {"chat": ""})):
            empuja._encola(cual, "x", "y", True, va=va)
        empuja.reparte()
        self.assertEqual({x["id"]: x.get("botones") for x in self.leidos()}, {"a_1": ["luego"], "c_1": ["luego"], "f_1": None})
        empuja.contesta("a_1", "luego")
        empuja.contesta("c_1", "luego")
        self.assertEqual([a["texto"] for a in avisos._todos()], ["Saca la basura.", "Visita de obra, en Talca."])
        empuja.desde_ventana(self.tablet[0], {"texto": False})
        empuja._encola("a_2", "x", "y", True, va={"dicho": "z"})
        empuja.reparte()
        self.assertNotIn("botones", self.leidos()[-1], "sin decir de que se trata, no se sabe a que se contesta")

    def test_the_words_of_each_kind(self):
        self.assertEqual(tareas.en_aviso([99, "x"]), None)
        self.assertEqual(empuja._se_lee("tarea", [99, "x"], {"texto": "Recordatorio: x."}), ("Recordatorio", "Recordatorio: x."))
        self.assertEqual(empuja._se_lee("aviso", DIA, {"texto": "Saca la basura."}), ("Aviso", "Saca la basura."))
        agenda.pon("Visita de obra", "2027-03-10", "16:00", donde="Talca")
        self.assertEqual(empuja._se_lee("cita", [1, "2027-03-10T16:00"], {"texto": "En 10 minutos: Visita de obra, en Talca."}), ("Visita de obra", "En 10 minutos · Talca"))

    def test_what_the_pc_sees_goes_out_only_if_nobody_is_there(self):
        with mock.patch.object(enlace, "puesto", lambda: True):
            for quieto, van in ((10, 0), (600, 1), (None, 2)):
                with mock.patch.object(pestillo, "sin_tocar", lambda q=quieto: q):
                    enlace.avisa({"clase": "cobro", "titulo": "pago", "texto": "Ha llegado un pago de Hidrotec."})
                self.assertEqual(len(enlace.AVISAR), van)
            enlace.avisa({"clase": "aprende", "texto": "x"})
            with mock.patch.object(enlace, "_al_mio", lambda que, dato: empuja.llega(dato)):
                enlace._manda_avisos()
        self.assertEqual(len(enlace.AVISAR), 0)
        empuja.da_vuelta(DIA)
        with self.assertRaises(Fallo):
            empuja.llega({"id": "n_1", "texto": "x"})
        self.assertEqual(len(empuja._todo()["hechos"]), 2)


@unittest.skipUnless(HAY_SERVIDOR, "el servidor es Linux, con su paquete de cifrado")
class PuertaTests(Casa):
    def test_only_a_device_that_is_in_can_ask_for_them(self):
        n = self.dentro()
        estado, d = n.pide("/api/nube")
        self.assertEqual((estado, d["avisos"]["puesto"], len(webpush.de_b64(d["avisos"]["llave"]))), (200, False, 65))
        dado, _ = navegador()
        d = n.pide("/api/nube", {"avisos": {"pon": dado}})[1]
        self.assertTrue(d["avisos"]["puesto"] and d["avisos"]["texto"])
        self.assertTrue(next(a for a in d["aparatos"] if a["este"])["avisa"])
        self.assertEqual(n.pide("/api/nube", {"avisos": {"pon": {**dado, "endpoint": "https://malo.test/x"}}})[0], 400)
        self.assertEqual(n.pide("/api/nube", {"avisos": {"noche": False}})[1]["avisos"]["noche"], False)
        self.assertFalse(n.pide("/api/nube", {"avisos": {"quita": True}})[1]["avisos"]["puesto"])
        self.assertIn(n.pide("/avisos-sw.js", metodo="GET")[0], (200, 0))

    def test_a_button_needs_the_device_but_not_the_pin(self):
        n = self.dentro()
        n.pide("/entra/sal", {})
        self.assertEqual(n.pide("/api/estado", {})[1]["codigo"], "SESION_FUERA")
        self.assertEqual(n.pide("/entra/aviso", {"id": "x", "hace": "hecha"})[1]["codigo"], "AVISO_VIEJO", "llega: lo que no hay es ese aviso")
        self.assertEqual(Navegador(self.base).pide("/entra/aviso", {"id": "x", "hace": "hecha"})[1]["codigo"], "APARATO_NO")


if __name__ == "__main__":
    unittest.main()
