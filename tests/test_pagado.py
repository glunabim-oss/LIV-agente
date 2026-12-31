"""Los pagos registrados (nucleo/pagado.py): con su proyecto, su comprobante y lo que se cambio en Monday. Lo que se vigila: que
«registrado» solo se diga despues de mirarlo, que lo que falte se pueda terminar sin repetir lo que ya esta, y que el mismo
comprobante no entre dos veces sin que la persona lo sepa."""
import datetime as dt
from unittest import mock

from nucleo import almacen, cartera, cobros, contactos, declara, encargos, escenas, herramientas, lugar, monday_tablero, pagado, pc, proyectos, taller, vinculos
from nucleo.errores import Fallo

from tests.apoyo import png
from tests.test_cobros import ConPagos, FILAS, dicho, leido
from tests.test_programas import espera


class SeVaLaLuz(BaseException):
    pass


class ConRegistro(ConPagos):
    def setUp(self):
        super().setUp()
        contactos.pon("Luis Ortega", "luis@hidrotec.test")
        proyectos.pon("Nave Hidrotec", "Hidrotec", "ID-021")
        proyectos.pon("Torre Norte", "Constructora Andes", "ID-014")

    def con_uno(self, *respuestas, **llega):
        cobros._NUEVAS.clear()                                 # lo que ya se le habia ensenado
        return super().con_uno(*respuestas, **llega)

    def pagos(self):
        return pagado._todo()["pagos"]

    def como(self, c):
        return cobros._uno(cobros._todo(), c["id"])["como"]

    def ficha(self, n=1):
        return cartera.panel(n, proyectos._ULTIMO["vez"])["ficha"]["pagos"]

    def abre_otra_vez(self):
        """Como si LIV se abriera de nuevo."""
        cobros._VIVOS.clear()
        cobros._AL_ABRIR[0] = True
        parche = mock.patch.object(almacen, "ARRANQUE", "otro")
        parche.start()
        self.addCleanup(parche.stop)


class RegistrarTests(ConRegistro):
    def test_it_stays_tied_to_its_project_its_receipt_and_what_changed(self):
        c = self.con_uno()
        self.assertEqual(c["obra"], 1, "lo dice el nombre de la cuota")
        d = cobros.hazlo(c["id"])
        self.assertEqual(d["como"], "hecho")
        self.assertIn("Comprobado en Monday: está como se pidió.", d["texto"])
        r, = self.ficha()["lista"]
        self.assertEqual((r["importe"], r["fecha"], r["quien"], r["cuota"]["id"], r["papel"], r["como"], r["correo"]["n"]), ("1250000", "23/12/2026", "Hidrotec SpA", "30001", "comprobante.pdf", "bien", c["n"]))
        self.assertEqual(self.ficha(2)["lista"], [])
        self.assertIn("{", lugar.PAGADO.read_text(encoding="utf-8"))
        self.assertEqual([f.tarjeta.get("cobro") for f in almacen.lista(5)], [r["uid"]] * 2, "cada cambio de Monday sabe de que pago es")
        proyectos.cambia(1, nombre="Nave Hidrotec, ampliación")
        self.assertEqual(len(self.ficha()["lista"]), 1, "cambia de nombre y sigue siendo suyo")

    def test_it_is_written_down_before_monday_is_touched(self):
        c, visto = self.con_uno(), []
        haz = monday_tablero._haz
        with mock.patch.object(monday_tablero, "_haz", lambda *a: visto.append((len(self.pagos()), self.cambiado())) or haz(*a)):
            cobros.hazlo(c["id"])
        self.assertEqual(visto, [(1, [])])
        otro = self.con_uno(dicho(cuota="30003", referencia="OP-9"), texto="Has recibido una transferencia por $ 900.000", asunto="Transferencia", adjuntos=(("otro_comprobante.pdf", b"%PDF-1.4 otro"),))
        antes = len(self.cambiado())
        with mock.patch.object(lugar, "guarda", side_effect=lambda ruta, x, _g=lugar.guarda: (_ for _ in ()).throw(OSError("lleno")) if ruta == lugar.PAGADO else _g(ruta, x)):
            self.cae("PAGADO_DISCO", cobros.hazlo, otro["id"])
        self.assertEqual((len(self.cambiado()), self.como(otro)), (antes, "listo"), "sin poder apuntarlo, no se toca Monday")

    def test_her_project_wins_and_a_clash_is_said(self):
        c = self.con_uno(asunto="Pago Torre Norte ID-014")
        self.assertEqual((c["obra"], c["dudas"][0]), (1, "La cuota parece de «ID-021 NAVE HIDROTEC» y el correo, de «ID-014 TORRE NORTE». Mira cuál es."))
        self.assertEqual([o["n"] for o in c["obras"]], [2, 1])
        d = cobros.elige(c["id"], "30003", None, 2)
        self.assertEqual((d["obra"], [x for x in d["dudas"] if x.startswith("La cuota parece")]), (2, []))
        self.assertEqual(cobros.elige(c["id"], "30001")["obra"], 2, "lo que ella dijo no se cambia")
        cobros.hazlo(c["id"], None, 0)
        self.assertEqual((self.ficha(1)["lista"], self.ficha(2)["lista"], self.ficha(1)["sueltos"]), ([], [], []), "dijo que de ninguno")
        cobros.desde_ventana({"que": "obra", "id": c["id"], "obra": 2})
        self.assertEqual(len(self.ficha(2)["lista"]), 1)
        self.cae("PROYECTO_NADA", cobros.pon_obra, c["id"], 99)

    def test_without_a_project_it_is_offered_in_the_card_of_each_one(self):
        c = self.con_uno(dicho(cuota="30003"), asunto="Pago")
        proyectos.quita(2)
        c = cobros.elige(c["id"], "30003")
        cobros.hazlo(c["id"])
        with pagado.CERROJO:                                   # no se supo de quien era
            todo = pagado._todo()
            todo["pagos"][0]["obra"] = ""
            pagado._guarda(todo)
        suelto, = self.ficha()["sueltos"]
        self.assertEqual(len(cartera.desde_ventana({"n": 1, "pago": {"es": suelto["uid"]}})["ficha"]["pagos"]["lista"]), 1)
        f = cartera.desde_ventana({"n": 1, "pago": {"quita": suelto["uid"]}})["ficha"]["pagos"]
        self.assertEqual((len(f["lista"]), len(f["sueltos"])), (0, 1))
        self.cae("PAGADO_ORDEN", cartera.desde_ventana, {"n": 1, "pago": {"borra": "x"}})

    def test_two_cards_of_the_same_payment_do_not_register_it_twice_unnoticed(self):
        uno = self.con_uno()
        dos = self.con_uno(dicho(cuota="30002"))
        self.assertFalse([x for x in dos["dudas"] if "ya lo registraste" in x], "al prepararla aun no estaba")
        cobros.hazlo(uno["id"])
        antes = len(self.cambiado())
        self.cae("COBRO_REPETIDO", cobros.hazlo, dos["id"])
        self.assertEqual((len(self.cambiado()), len(self.pagos())), (antes, 1))
        d = cobros.vista_de(cobros._uno(cobros._todo(), dos["id"]))
        self.assertTrue(d["dudas"][0].startswith("Ese mismo comprobante ya lo registraste el "), d["dudas"])
        self.assertIn("en «Nave Hidrotec»", d["dudas"][0])
        self.assertEqual((cobros.hazlo(dos["id"])["como"], len(self.pagos())), ("hecho", 2), "si dice que si, es otro pago")

    def test_the_same_data_from_another_paper_is_also_said_and_never_expires(self):
        cobros.hazlo(self.con_uno()["id"])
        lugar.guarda(lugar.COBROS, {})
        cobros._VIVOS.clear()
        d = self.con_uno(dicho(cuota="30002"), adjuntos=(("comprobante_dos.pdf", b"%PDF-1.4 distinto"),))
        self.assertTrue([x for x in d["dudas"] if x.startswith("Ya registraste uno con los mismos datos el ")], d["dudas"])


class QuedarTests(ConRegistro):
    """Como queda de verdad, diga lo que diga Monday."""
    def deshace(self, columna, valor, cuota="30001"):
        self.api.tras["Estado"] = lambda: self.fila(cuota).__setitem__(columna, valor)

    def test_if_monday_says_yes_but_it_did_not_stay_it_is_not_registered(self):
        c = self.con_uno()
        self.deshace("est", "Pendiente")
        d = cobros.hazlo(c["id"])
        self.assertEqual((d["como"], d["texto"]), ("medias", "En Monday falta algo: «Estado Pago» pone «Pendiente»."))
        r, = self.ficha()["lista"]
        self.assertEqual((r["como"], r["cobro"]), ("falta", c["id"]))
        self.assertEqual([x["id"] for x in cobros.pendientes()], [c["id"]], "sigue esperando en el correo")
        self.api.tras.clear()
        d = cobros.desde_ventana({"que": "mira", "id": c["id"]})
        self.assertEqual((d["como"], d["resto"], d["subido"], [(x["n"], x["antes"], x["valor"]) for x in d["cambios"]]), ("listo", True, True, [("Estado Pago", "Pendiente", "Pagado")]))
        self.cae("COBRO_EMPEZADO", cobros.elige, c["id"], "30002")
        d = cobros.hazlo(c["id"])
        self.assertEqual((d["como"], self.fila()["est"], len(self.api.subido), len(self.pagos())), ("hecho", "Pagado", 1, 1))
        r, = self.ficha()["lista"]
        self.assertEqual(r["como"], "bien", "se ha comprobado entero, no solo lo ultimo")
        self.assertIn("Cuota: 1", r["cuota"]["senas"])
        self.assertNotIn("Fecha", r["cuota"]["senas"], "las de antes de tocarla")

    def test_what_was_missing_is_finished_with_what_she_had_corrected(self):
        c = self.con_uno()
        self.api.falla["Estado"] = (200, "INTERNAL", "boom")
        self.assertEqual(cobros.hazlo(c["id"], {"doc": "F-118", "medio": ""})["como"], "medias")
        self.api.falla.clear()
        d = cobros.revisa(c["id"])
        self.assertEqual({x["id"]: x["valor"] for x in d["cambios"]}, {"canc": "1250000", "fecha": "2026-12-23", "doc": "F-118", "est": "Pagado"})
        cobros.hazlo(c["id"])
        self.assertEqual((self.fila()["doc"], self.fila().get("medio"), self.fila()["comp"]), ("F-118", None, ["comprobante.pdf"]))

    def test_if_nothing_was_done_the_card_is_as_before(self):
        c = self.con_uno()
        self.api.falla["Sube"] = (200, "INTERNAL", "boom")
        with self.assertRaises(Fallo) as fallo:
            cobros.hazlo(c["id"])
        self.assertIn("No se ha registrado nada.", str(fallo.exception))
        self.assertEqual((self.como(c), self.pagos(), self.cambiado()), ("listo", [], []))
        self.assertEqual(list(lugar.PAGADO_PAPELES.glob("*")), [])
        self.api.falla.clear()
        self.assertEqual(cobros.hazlo(c["id"])["como"], "hecho")

    def test_if_monday_keeps_silent_but_did_it_it_is_seen(self):
        c = self.con_uno()
        self.api.corta["Estado"] = "despues"
        d = cobros.hazlo(c["id"])
        self.assertEqual((d["como"], self.fila()["est"]), ("hecho", "Pagado"))

    def test_if_monday_keeps_silent_and_it_is_not_seen_nothing_is_repeated_until_she_says(self):
        c = self.con_uno()
        self.api.corta["Estado"] = "antes"
        d = cobros.hazlo(c["id"])
        self.assertEqual(d["como"], "medias")
        self.assertIn("Todavía podría llegar: no lo repito.", d["texto"])
        self.api.corta.clear()
        d = cobros.revisa(c["id"])
        self.assertEqual(d["como"], "medias")
        self.assertIn("dilo en su tarjeta de «Trabajar»", d["texto"])
        self.cae("COBRO_YA", cobros.hazlo, c["id"])
        dudosa, = [f for f in almacen.lista(20, solo_abiertas=True) if f.op.estado == "incierta"]
        declara.cierra(dudosa, "no_se_hizo")
        self.assertEqual(cobros.revisa(c["id"])["como"], "listo")
        self.assertEqual((cobros.hazlo(c["id"])["como"], len(self.api.subido)), ("hecho", 1))

    def test_if_it_arrives_late_it_is_seen_without_repeating(self):
        c = self.con_uno()
        self.api.corta["Estado"] = "antes"
        cobros.hazlo(c["id"])
        self.api.corta.clear()
        self.fila().update(est="Pagado", canc="1250000", fecha="2026-12-23", medio="Transferencia", doc="OP-7781")
        self.assertEqual(cobros.revisa(c["id"])["como"], "hecho")
        self.assertEqual([f for f in almacen.lista(20, solo_abiertas=True) if f.op.estado == "incierta"], [], "y la tarjeta de «Trabajar» se cierra")

    def test_a_column_that_cannot_be_compared_does_not_close_the_payment(self):
        from nucleo import evidencia_monday as ev
        c, compara = self.con_uno(), ev.celda
        with mock.patch.object(ev, "celda", lambda quiso, hay: None if "Transferencia" in str(quiso) else compara(quiso, hay)):
            cobros.hazlo(c["id"])
            for f in almacen.lista(20, solo_abiertas=True):      # como si Monday lo hubiera confirmado: no queda nada en duda
                almacen.pasa(f.op.id, "comprobada", "") if hasattr(almacen, "pasa") else None
            with mock.patch.object(pagado, "_dudosas", lambda _uid: []):
                d = cobros.revisa(c["id"])
                self.assertEqual((d["como"], len(d["a_mirar"])), ("medias", 1), d)
                self.assertIn("no lo he podido comprobar entero", d["texto"])
                self.assertEqual(self.ficha()["lista"][0]["como"], "parte")
                self.assertIn(c["id"], [x["id"] for x in cobros.pendientes()])
                # Lo mira la persona. Pero si mientras tanto falta algo, su clic no lo tapa.
                puesto = self.fila()["est"]
                self.fila()["est"] = "Pendiente"
                self.assertNotEqual(cobros.desde_ventana({"que": "visto", "id": c["id"]})["como"], "hecho")
                self.fila()["est"] = puesto
                cobros._cambia(c["id"], como="medias")
                self.assertEqual(cobros.desde_ventana({"que": "visto", "id": c["id"]})["como"], "hecho")
        self.assertEqual((self.ficha()["lista"][0]["como"], self.ficha()["lista"][0]["dice"]), ("bien", "Está en Monday. Lo que yo no sé comparar lo miraste tú."))

    def test_if_it_cannot_be_looked_at_again_that_is_what_it_says(self):
        c = self.con_uno()
        with mock.patch.object(pagado, "mira", side_effect=Fallo("No he podido leer.", "MONDAY_SIN_LEER", 504)):
            d = cobros.hazlo(c["id"])
        self.assertEqual(d["como"], "hecho")
        self.assertIn("Comprobado en Monday: está así.", d["texto"], "lo que se vio al escribirlo")
        c = self.con_uno(dicho(cuota="30002", referencia="OP-2"), adjuntos=(("comprobante2.pdf", b"%PDF-1.4 2"),))
        self.deshace("est", "Pendiente", "30002")
        with mock.patch.object(pagado, "mira", side_effect=Fallo("No he podido leer.", "MONDAY_SIN_LEER", 504)):
            d = cobros.hazlo(c["id"])
        self.assertEqual(d["como"], "medias")
        self.assertIn("No he podido volver a mirarlo en Monday.", d["texto"])

    def test_closing_liv_in_the_middle_loses_nothing(self):
        for i, (donde, falta, subidos) in enumerate((("_pon", {"canc", "fecha", "medio", "doc", "est"}, 1), ("_sube", {"canc", "fecha", "medio", "doc", "est"}, 0))):
            with self.subTest(donde):
                cuota = ("30001", "30002")[i]
                c = self.con_uno(dicho(cuota=cuota, referencia=f"OP-{i}"), adjuntos=((f"comprobante{i}.pdf", f"%PDF-1.4 {i}".encode()),))
                antes = len(self.api.subido)
                with mock.patch.object(monday_tablero, donde, side_effect=SeVaLaLuz), mock.patch.object(cobros, "_VIVOS", mock.MagicMock(__contains__=lambda _s, _x: False)), \
                        mock.patch.object(cobros, "_cambia", side_effect=lambda cual, _c=cobros._cambia, **p: None if p.get("como") == "medias" else _c(cual, **p)), self.assertRaises(SeVaLaLuz):
                    cobros.hazlo(c["id"])
                self.abre_otra_vez()
                self.assertEqual(self.como(c), "medias")
                self.assertIn(c["id"], [x["cobro"]["id"] for x in cobros.toca()], "al abrir se vuelve a ensenar")
                self.assertEqual(cobros.toca(), [], "una vez")
                self.assertEqual(self.ficha()["lista"][0]["dice"], "LIV se cerró mientras lo registraba: no consta cómo quedó.")
                d = cobros.revisa(c["id"])
                self.assertEqual((d["como"], {x["id"] for x in d["cambios"]}, d["subido"]), ("listo", falta, subidos == 1))
                self.assertEqual((cobros.hazlo(c["id"])["como"], len(self.api.subido) - antes, self.fila(cuota)["comp"]), ("hecho", 1, [f"comprobante{i}.pdf"]))

    def test_a_percentage_someone_changed_there_is_not_written_over(self):
        from tests import monday_api_falsa as M
        from tests.test_cobros import COLUMNAS
        self.api.enteros["301"] = M.un_tablero("Pagos clientes", [*COLUMNAS, ("tanto", "% Pactado", "numbers")], [("g1", "Pendientes", "#579bfc"), ("g2", "Recibidos", "#00c875")], FILAS)
        c = self.con_uno(dicho(porcentaje="40", cambios=[*leido()["cambios"], {"columna": "tanto", "valor": "40"}]))
        self.deshace("tanto", "50")
        self.assertEqual(cobros.hazlo(c["id"])["como"], "medias")
        d = cobros.revisa(c["id"])
        self.assertEqual((d["como"], d["texto"]), ("medias", "En Monday falta algo: «% Pactado» pone «50»."))
        self.assertEqual(self.fila()["tanto"], "50")

    def test_what_someone_changes_later_is_seen_when_she_looks(self):
        cobros.hazlo(self.con_uno()["id"])
        uid = self.ficha()["lista"][0]["uid"]
        self.fila()["est"] = "Pendiente"
        antes = len(self.cambiado())
        r, = cartera.desde_ventana({"n": 1, "pago": {"mira": uid}})["ficha"]["pagos"]["lista"]
        self.assertEqual((r["como"], r["dice"], len(self.cambiado())), ("falta", "En Monday falta algo: «Estado Pago» pone «Pendiente».", antes))
        self.api.enteros["301"]["items"] = [x for x in self.api.enteros["301"]["items"] if x["id"] != "30001"]
        self.assertIn("la fila ya no está en el tablero", cartera.desde_ventana({"n": 1, "pago": {"mira": uid}})["ficha"]["pagos"]["lista"][0]["dice"])

    def test_what_waits_is_not_thrown_away_by_age_or_number(self):
        c = self.con_uno()
        self.deshace("est", "Pendiente")
        cobros.hazlo(c["id"])
        with cobros._CERROJO:
            todo = cobros._todo()
            todo["cobros"][0]["vez"] = 1
            todo["cobros"] += [{"id": f"x{i}", "como": "fuera", "vez": 9e9, "n": i, "direccion": ""} for i in range(cobros.GUARDA + 20)]
            cobros._guarda(todo)
        self.assertIn(c["id"], [x["id"] for x in cobros._todo()["cobros"]])
        self.assertEqual(len(cobros._todo()["cobros"]), cobros.GUARDA)
        cobros.fuera(c["id"])
        self.assertEqual((cobros.pendientes(), len(self.pagos())), ([], 1), "si lo deja asi, en lo registrado sigue constando")

    def test_one_from_before_says_it_cannot_be_checked(self):
        c = self.con_uno()
        cobros._cambia(c["id"], como="medias", texto="x")
        self.cae("COBRO_SIN_APUNTE", cobros.revisa, c["id"])


class MirarTests(ConRegistro):
    def test_the_receipt_opens_by_its_number_and_only_if_it_is_a_picture_or_a_pdf(self):
        cobros.hazlo(self.con_uno()["id"])
        uid = self.ficha()["lista"][0]["uid"]
        with mock.patch.object(pc, "_lanza") as lanza:
            cartera.desde_ventana({"n": 1, "pago": {"papel": uid}})
            self.assertTrue(str(lanza.call_args[0][0]).endswith(f"{uid}.pdf"))
            todo = pagado._todo()
            todo["pagos"][0]["papel"]["tipo"] = "application/x-msdownload"
            pagado._guarda(todo)
            self.cae("PAGADO_PAPEL", pagado.abre, uid)
            self.cae("PAGADO_NADA", pagado.abre, "../../cobros")
            self.assertEqual(lanza.call_count, 1)

    def test_a_capture_is_kept_because_it_is_nowhere_else(self):
        self.claude(dicho())
        foto = png(300, 200)
        taller.pon(foto, "captura")
        c = cobros.desde_ventana({"que": "prepara", "captura": True, "dicho": "la nave"})
        self.assertTrue(espera(lambda: not cobros._VIVOS))
        cobros.hazlo(c["id"])
        papel, = lugar.PAGADO_PAPELES.glob("*")
        self.assertEqual((papel.suffix, self.ficha()["lista"][0]["correo"]), (".png", None))

    def test_claude_can_say_them_but_not_as_the_truth_about_what_is_owed(self):
        mano = herramientas.por_nombre()["pagos"]
        self.assertIn("Solo sé los pagos que se han registrado desde aquí", mano.hace({}))
        cobros.hazlo(self.con_uno()["id"])
        dice = mano.hace({"quien": "hidrotec", "desde": "2026-12-01", "hasta": "2026-12-31"})
        for trozo in ("23/12/2026: 1250000 CLP, de Hidrotec SpA, en ID-021 NAVE HIDROTEC", "Cuota «Nave Hidrotec» (N° Cuota: 1", ") de «Pagos clientes»", "Comprobado en Monday", "lo debido hoy lo dice Monday"):
            self.assertIn(trozo, dice)
        for no in ({"desde": "2027-01-01"}, {"quien": "Acme"}, {"proyecto": "Torre Norte"}):
            self.assertIn("No consta ninguno así", mano.hace(no), no)
        self.assertEqual(proyectos._ULTIMO["n"], 2, "la ventana ensena el que se ha preguntado")
        self.cae("PAGADO_FECHA", mano.hace, {"desde": "diciembre"})
        self.assertNotIn("pagos", encargos.PUEDE)

    def test_a_strange_file_does_not_break_the_card(self):
        for raro in ({"pagos": 3}, {"pagos": [None, 4, {"uid": "a"}, {"uid": "b", "cuota": {}, "tablero": {"id": "1"}}, {"uid": "c", "cuota": {"id": "1"}, "tablero": {"id": "2"}, "correo": {"n": "x"}},
                                              {"uid": "d", "cuota": {"id": "1"}, "tablero": {"id": "2"}, "partes": 7, "visto": 3}]}, []):
            lugar.guarda(lugar.PAGADO, raro)
            self.assertLessEqual(len(self.ficha()["sueltos"]), 1)
            pagado.dice()

    def test_an_unfinished_one_is_seen_in_the_mail_panel(self):
        c = self.con_uno()
        self.api.tras["Estado"] = lambda: self.fila().__setitem__("est", "Pendiente")
        cobros.hazlo(c["id"])
        self.assertEqual([x["como"] for x in escenas.datos({"cual": "correo"})["pagos"]], ["medias"])
        self.assertEqual(vinculos.marca(1), self.pagos()[0]["obra"])
        self.assertLess(abs(self.pagos()[0]["cuando"] - dt.datetime.now().timestamp()), 60)
