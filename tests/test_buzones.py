"""Dos cuentas de correo, cada una con su servidor de mentira. Los dos numeran sus correos desde el 1: lo que se vigila es que ninguno
de los dos conteste, borre, registre o envie por el otro, y que cuando no se sabe cual es se pregunte."""
import email
import email.policy
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import (agenda, almacen, archivos, buzones, cartera, cobros, contactos, copia, correo, ejecuta_correo, empresas, escenas, herramientas, hilo,
                    lugar, monday_proyectos, obra_chats, papelera, pc, pedidos, porton, proyectos, remite, trabajos, vinculos)
from nucleo.errores import Fallo
from tests import buzon as B
from tests.apoyo import casa_de_prueba, png

ACME, HIDRO, CLAVE = "ana@acme.test", "ana@hidrotec.test", "clave de app"
LUIS, MARTA = ("Luis Ortega", "luis@obra.test"), ("Marta Gil", "marta@obra.test")


class Dos(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.s = {"acme": B.Servidores(self, B.Buzon(ACME), B.Salida(ACME)), "hidrotec": B.Servidores(self, B.Buzon(HIDRO), B.Salida(HIDRO))}
        self.casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        (self.casa / "Documents").mkdir()
        for p in (mock.patch.object(correo, "_abre_imap", lambda sitio, puerto: self.s[sitio.split('.')[1]].abre_imap(sitio, puerto)),
                  mock.patch.object(correo, "_abre_smtp", lambda sitio, puerto, manera: self.s[sitio.split('.')[1]].abre_smtp(sitio, puerto, manera)),
                  mock.patch.object(archivos, "casa", return_value=self.casa), mock.patch.object(pc, "carpeta", side_effect=lambda n: self.casa / "Documents"),
                  mock.patch.object(monday_proyectos, "lista", lambda: []), mock.patch.object(ejecuta_correo, "ESPERAS", (0.0,))):
            p.start()
            self.addCleanup(p.stop)
        empresas.pon(["Acme", "Hidrotec", "Salud Sur"])
        empresas.depende("Salud Sur", "Hidrotec")
        self.id = {e["nombre"]: e["id"] for e in empresas.lista()}
        self.pon(ACME)
        for cual, quien, asunto in (("acme", LUIS, "Torre Norte: planos"), ("hidrotec", MARTA, "Nave: consulta")):
            self.s[cual].buzon.pon(B.correo(quien, asunto, f"Esto es de {cual}.", para=("Ana", f"ana@{cual}.test"), cabeceras={"Message-ID": f"<uno@{cual}.test>"}))
        self.pon(HIDRO, otra=True)

    def pon(self, direccion, **mas):
        sitio = direccion.split("@")[1]
        return correo.pon(direccion, CLAVE, "Ana Ruiz", "imap." + sitio, "smtp." + sitio, **mas)

    def buzon(self, cual):
        return self.s[cual].buzon

    def salieron(self, cual):
        return [email.message_from_bytes(x["crudo"], policy=email.policy.default) for x in self.s[cual].salida.enviados]

    def proyecto(self, nombre, empresa):
        proyectos.pon(nombre)
        n = proyectos._ULTIMO["n"]
        proyectos.cambia(n, empresa=empresa)
        return n

    def falla(self, codigo, fn, *args, **mas):
        with self.assertRaises(Fallo) as visto:
            fn(*args, **mas)
        self.assertEqual(visto.exception.code, codigo, str(visto.exception))
        return visto.exception

    def envia(self, **args):
        args = {"para": "luis@obra.test", "asunto": "Hola", "texto": "Van.", **args}
        tarjeta = ejecuta_correo.propone(args)
        return tarjeta, ejecuta_correo.envia(args, tarjeta)


class CuentasTests(Dos):
    def test_each_keeps_its_place_and_its_company_comes_from_its_domain(self):
        e = correo.estado()
        self.assertEqual([(c["direccion"], c["empresa"]["nombre"]) for c in e["cuentas"]], [(ACME, "Acme"), (HIDRO, "Hidrotec")])
        self.assertEqual((e["direccion"], e["varias"]), (ACME, True), "lo de antes sigue siendo la primera")
        self.assertEqual([x["nombre"] for x in e["empresas"]], ["Acme", "Hidrotec"], "un formato no tiene correo suyo")
        self.assertEqual(lugar.lee(lugar.CORREO, {})["direccion"], ACME, "una LIV de antes la sigue entendiendo")
        for ruta in (lugar.CORREO, lugar.CORREOS):
            self.assertNotIn(CLAVE, ruta.read_text(encoding="utf-8"))

    def test_the_company_of_an_account_is_said_and_a_format_means_its_owner(self):
        buzones.pon_empresa(ACME, "")
        self.assertIsNone(correo.estado()["cuentas"][0]["empresa"])
        buzones.pon_empresa(ACME, "salud sur")
        self.assertEqual(correo.estado()["cuentas"][0]["empresa"]["nombre"], "Hidrotec")
        self.falla("CORREO_CUAL", buzones.elige, "Hidrotec")
        self.falla("CORREO_CUAL", buzones.elige, "Acme")

    def test_putting_one_again_updates_it_and_there_is_a_limit(self):
        self.pon(HIDRO, otra=True)
        self.pon(HIDRO)
        self.assertEqual([c["direccion"] for c in buzones.cuentas()], [ACME, HIDRO])
        self.assertEqual(buzones.empresa(buzones.cuenta(HIDRO))["nombre"], "Hidrotec")
        with mock.patch.object(buzones, "TOPE", 2):
            self.falla("CORREO_MUCHAS", correo.pon, "otra@acme.test", CLAVE, "", "imap.acme.test", "smtp.acme.test", otra=True)

    def test_removing_the_first_leaves_the_other_in_its_place(self):
        correo.pon_firma(png(300, 90), HIDRO)
        correo.quita(ACME)
        self.assertEqual([c["direccion"] for c in buzones.cuentas()], [HIDRO])
        self.assertEqual(lugar.lee(lugar.CORREO, {})["direccion"], HIDRO)
        self.assertFalse(buzones.varias())
        self.assertIn("«Bandeja de entrada»", correo.mira(), "con una sola vuelve a no hacer falta la marca")
        self.assertEqual(correo.firma()["ancho"], 300)
        correo.quita()
        self.assertIsNone(correo.cuenta())

    def test_a_first_account_that_cannot_be_read_does_not_make_the_other_the_only_one(self):
        lugar.CORREO.unlink()
        self.assertEqual([c["direccion"] for c in buzones.cuentas()], [HIDRO])
        self.falla("CORREO_CUAL", correo.mira)
        self.falla("CORREO_CUENTA", correo.lee, 1, ACME + ": Bandeja de entrada")

    def test_backups_do_not_carry_the_passwords(self):
        self.assertIn("CORREOS", copia.NO_ENTRAN)


class MirarTests(Dos):
    def test_the_same_number_is_another_mail_in_each_account(self):
        for direccion, cual in ((ACME, "acme"), (HIDRO, "hidrotec")):
            self.assertIn(f"Esto es de {cual}.", correo.lee(1, direccion + ": Bandeja de entrada"))
            self.assertEqual(correo.visto()["abierto"]["cuenta"], direccion)

    def test_a_number_without_its_account_opens_nothing(self):
        for fn, args in ((correo.lee, (1,)), (correo.lee, (1, "enviados")), (correo.lee_varios, ([1],)), (correo.guarda_adjunto, (1,)), (papelera.borra, (1, "")), (cobros.de_correo, (1,)),
                         (pedidos.de_correo, (1,)), (correo.imagen, (1, "", 0))):
            with self.subTest(fn=fn.__name__), mock.patch.object(cobros, "_el_tablero"):
                self.falla("CORREO_CUAL", fn, *args)
        self.assertEqual([len(b.buzon.pidio("LOGIN")) for b in self.s.values()], [1, 1], "ni se entra: solo al ponerlas")

    def test_the_tool_looks_at_both_and_says_whose_each_is(self):
        ver = herramientas.por_nombre()["correo"].hace
        dicho = ver({})
        self.assertIn(f"«{ACME}: Bandeja de entrada»", dicho)
        self.assertIn(f"«{HIDRO}: Bandeja de entrada»", dicho)
        self.assertIn("Torre Norte: planos", dicho)
        self.assertIn("Nave: consulta", dicho)
        solo = ver({"cuenta": "hidrotec"})
        self.assertNotIn("Torre Norte", solo)
        self.assertIn("Nave: consulta", ver({"cuenta": "Salud Sur"}), "el formato usa el correo de su empresa")
        self.assertNotIn("Torre Norte", ver({"asunto": "Nave"}))
        self.assertEqual(correo.visto()["lista"]["cuenta"], HIDRO, "delante queda donde ha salido algo")
        self.falla("CORREO_OTRA_CUENTA", ver, {"cuenta": "acme", "carpeta": HIDRO + ": enviados"})
        leer = herramientas.por_nombre()["leer_correo"].hace
        self.assertIn("Esto es de hidrotec.", leer({"numero": 1, "cuenta": "Hidrotec"}))
        self.assertIn("Esto es de acme.", leer({"numeros": [1], "carpeta": ACME + ": Bandeja de entrada"}))

    def test_one_that_does_not_answer_does_not_hide_the_other(self):
        self.buzon("acme").corta_en = "SELECT"
        correo._suelta_buzon()
        self.buzon("acme").clave = "otra"
        dicho = correo.mira_donde()
        self.assertIn(f"{ACME}: no lo he podido mirar", dicho)
        self.assertIn("Nave: consulta", dicho)
        self.assertTrue(correo.asoma())
        self.buzon("hidrotec").clave = "otra"
        correo._suelta_buzon()
        self.falla("CORREO_CLAVE", correo.mira_donde)

    def test_the_unread_of_both_count_and_a_quiet_look_does_not_change_the_tab(self):
        correo.mira(HIDRO + ": ")
        self.assertTrue(correo.asoma())
        self.assertEqual(correo.visto()["lista"]["cuenta"], HIDRO)
        self.assertEqual(correo.resumen()["sin_leer"], 2)
        self.assertEqual([c["sin_leer"] for c in correo.estado()["cuentas"]], [1, 1])

    def test_the_window_shows_one_account_and_opens_from_the_other(self):
        v = escenas.datos({"cual": "correo", "cuenta": HIDRO, "sitio": "entrada"})
        self.assertEqual((v["lista"]["cuenta"], [c["asunto"] for c in v["lista"]["correos"]]), (HIDRO, ["Nave: consulta"]))
        v = escenas.datos({"cual": "correo", "sitio": "enviados"})
        self.assertEqual(v["lista"]["carpeta"], HIDRO + ": Enviados", "sin decir cual, la que tiene delante")
        v = escenas.datos({"cual": "correo", "abre": 1, "carpeta": ACME + ": Bandeja de entrada"})
        self.assertEqual((v["abierto"]["asunto"], v["lista"]["cuenta"]), ("Torre Norte: planos", ACME), "la lista de al lado es de su misma cuenta")
        entra = escenas.repasa({"sitio": "entrada", "cuenta": HIDRO})["lista"]
        self.assertEqual((entra["cuenta"], entra["sitio"], len(entra["correos"]), entra["sin_leer"]), (HIDRO, "entrada", 1, 1))
        self.buzon("hidrotec").pon(B.correo(MARTA, "Otra consulta", "Hola."))
        self.assertEqual(escenas.repasa({"sitio": "entrada", "cuenta": HIDRO})["lista"]["sin_leer"], 2)
        self.assertEqual({c["direccion"]: c["sin_leer"] for c in correo.estado()["cuentas"]}[HIDRO], 2, "y la cuenta de su pestaña")
        ya = escenas.datos({"cual": "correo", "de_antemano": "enviados", "cuenta": HIDRO})["de_antemano"]
        self.assertEqual((ya["cuenta"], ya["titulo"]), (HIDRO, "Enviados"))
        self.falla("CORREO_CUENTA", escenas.datos, {"cual": "correo", "sitio": "entrada", "cuenta": "ana@otra.test"})

    def test_the_trash_is_the_one_of_its_account(self):
        hecho = papelera.borra(1, HIDRO + ": Bandeja de entrada")
        self.assertEqual((len(self.buzon("hidrotec").carpetas["INBOX"]), len(self.buzon("hidrotec").carpetas["Papelera"])), (0, 1))
        self.assertEqual((len(self.buzon("acme").carpetas["INBOX"]), len(self.buzon("acme").carpetas["Papelera"])), (1, 0))
        self.assertNotIn("+acme", str(hecho))
        papelera.devuelve(hecho["vuelve"]["n"], hecho["vuelve"]["carpeta"])
        self.assertEqual((len(self.buzon("hidrotec").carpetas["INBOX"]), len(self.buzon("acme").carpetas["INBOX"])), (1, 1))

    def test_contacts_and_projects_see_both_and_none_of_them_is_a_stranger(self):
        self.buzon("hidrotec").pon(B.correo(("Ana", ACME), "Me lo paso", "x", para=("Ana", HIDRO)))
        correo.asoma()
        self.assertEqual({c["correo"] for c in contactos.sugeridos()}, {LUIS[1], MARTA[1]}, "su otra cuenta no es alguien nuevo")
        suyos = contactos._suyos()
        self.assertEqual(suyos[MARTA[1]][0]["carpeta"], HIDRO + ": Bandeja de entrada")
        n = self.proyecto("Torre Norte", "Acme")
        fila = cartera.panel(n, proyectos._ULTIMO["vez"])["ficha"]["correos"][0]
        self.assertEqual((fila["n"], fila["carpeta"]), (1, ACME + ": Bandeja de entrada"))

    def test_what_was_kept_with_one_account_is_still_its_mail_with_two(self):
        correo.quita(HIDRO)
        correo.mira()
        correo.lee(1)
        n = self.proyecto("Nave", "Acme")
        vinculos.pon_correo(correo.visto()["abierto"], n)
        todo = vinculos._todo()
        for h in todo["hilos"].values():
            self.assertEqual(h["cuenta"], ACME)
            del h["cuenta"]                        # como lo dejo una LIV de antes
        vinculos._guarda(todo)
        lugar.guarda(lugar.PEDIDOS, {"visto": {ACME: 1}, "pedidos": [{"id": "p1", "clase": "observaciones", "como": "asoma", "n": 1, "carpeta": "Bandeja de entrada", "llave": f"{ACME}|Bandeja de entrada|1",
                                                                         "quien": "Luis", "asunto": "x", "direccion": LUIS[1], "vez": __import__("time").time()}]})
        self.pon(HIDRO, otra=True)
        self.assertEqual(pedidos.pendientes()[0]["carpeta"], ACME + ": Bandeja de entrada")
        fila = cartera.panel(n, proyectos._ULTIMO["vez"])["ficha"]["correos"][0]
        self.assertEqual(fila["carpeta"], ACME + ": Bandeja de entrada")
        self.assertIn("Esto es de acme.", correo.lee(fila["n"], fila["carpeta"]))


class EnviarTests(Dos):
    def test_an_answer_goes_from_the_one_that_got_it_and_from_no_other(self):
        args = {"responde_a": 1, "carpeta": HIDRO + ": Bandeja de entrada", "texto": "Recibido."}
        tarjeta, dicho = self.envia(**{**args, "para": "", "asunto": ""})
        self.assertIn(f"De: Ana Ruiz <{HIDRO}> · Hidrotec", tarjeta.detalle)
        self.assertIn("Enviado a marta@obra.test", dicho)
        self.assertEqual((len(self.salieron("hidrotec")), self.salieron("acme")), (1, []))
        self.assertEqual(self.salieron("hidrotec")[0]["In-Reply-To"], "<uno@hidrotec.test>")
        self.assertEqual((len(self.buzon("hidrotec").carpetas["Enviados"]), self.buzon("acme").carpetas["Enviados"]), (1, []), "y la copia, en la suya")
        self.falla("CORREO_OTRA_CUENTA", ejecuta_correo.propone, {**args, "cuenta": "Acme"})
        dicho = self.falla("CORREO_CUAL", ejecuta_correo.propone, {"responde_a": 1, "texto": "Recibido."})
        self.assertIn("de qué cuenta es el correo n.º 1", str(dicho))

    def test_a_new_one_goes_from_the_company_of_its_project(self):
        self.proyecto("Torre Norte", "Acme")
        self.proyecto("Nave Industrial", "Salud Sur")
        for args, cual in (({"asunto": "Torre Norte: avance"}, "acme"), ({"asunto": "Nave Industrial, avance"}, "hidrotec"), ({"proyecto": "Nave Industrial"}, "hidrotec"),
                           ({"cuenta": "acme"}, "acme"), ({"cuenta": HIDRO, "asunto": "Otra cosa"}, "hidrotec")):
            with self.subTest(args=args):
                antes = {k: len(self.salieron(k)) for k in self.s}
                tarjeta, _ = self.envia(**{"texto": str(args), **args})
                self.assertNotIn("OJO", tarjeta.detalle)
                self.assertEqual({k: len(self.salieron(k)) - antes[k] for k in self.s}, {k: int(k == cual) for k in self.s})
                self.assertIn(f"ana@{cual}.test", self.salieron(cual)[-1]["From"])

    def test_when_it_is_not_clear_it_asks_and_nothing_goes(self):
        self.proyecto("Torre Norte", "Acme")
        self.proyecto("Sin Dueño", "")
        for args in ({}, {"asunto": "Sin Dueño: avance"}, {"proyecto": "Sin Dueño"}):
            with self.subTest(args=args):
                fallo = self.falla("CORREO_CUAL", ejecuta_correo.propone, {"para": "luis@obra.test", "asunto": "Hola", "texto": "x", **args})
                self.assertIn("pregúntaselo a la persona", str(fallo))
                self.assertIn(f"{ACME} (Acme); {HIDRO} (Hidrotec)", str(fallo))
        buzones.pon_empresa(ACME, "")
        self.assertIn("ninguna cuenta está marcada", str(self.falla("CORREO_CUAL", ejecuta_correo.propone, {"para": "a@b.test", "asunto": "Torre Norte", "texto": "x"})))
        self.falla("CORREO_CUAL", herramientas.por_nombre()["guardar_borrador"].hace, {"para": "a@b.test", "asunto": "Hola", "texto": "x"})
        self.assertEqual([self.salieron(k) for k in self.s], [[], []])

    def test_the_card_warns_when_the_account_is_not_the_one_of_the_project(self):
        self.proyecto("Torre Norte", "Acme")
        tarjeta = ejecuta_correo.propone({"para": "luis@obra.test", "asunto": "Torre Norte: avance", "texto": "x", "cuenta": "hidrotec"})
        self.assertTrue(tarjeta.detalle.startswith("OJO: sale desde la cuenta de Hidrotec, y «Torre Norte» es de Acme."), tarjeta.detalle[:200])
        self.buzon("hidrotec").pon(B.correo(LUIS, "Torre Norte: dudas", "x", para=("Ana", HIDRO)))
        tarjeta = ejecuta_correo.propone({"responde_a": 2, "carpeta": HIDRO + ": Bandeja de entrada", "texto": "x"})
        self.assertTrue(tarjeta.detalle.startswith("OJO: contestas desde la cuenta de Hidrotec, que es la que recibió el correo, y «Torre Norte» es de Acme."), tarjeta.detalle[:200])

    def test_two_companies_at_once_is_not_a_guess(self):
        self.proyecto("Torre Norte", "Acme")
        n = self.proyecto("Nave Industrial", "Hidrotec")
        chat = trabajos.nuevo("Nave", carpeta=trabajos.carpeta_nueva("Nave Industrial", n))["id"]
        with hilo.dentro(chat):
            self.assertEqual(obra_chats.en_curso(vinculos.obras())["nombre"], "Nave Industrial")
            self.assertEqual(remite.completa({"para": "luis@obra.test", "asunto": "Avance"})["cuenta"], HIDRO, "el chat dice de que se habla")
            fallo = self.falla("CORREO_CUAL", remite.completa, {"para": "luis@obra.test", "asunto": "Torre Norte: avance"})
            self.assertIn("«Torre Norte» es de Acme y «Nave Industrial» es de Hidrotec", str(fallo))

    def test_what_was_approved_is_the_account_that_was_seen(self):
        n = self.proyecto("Torre Norte", "Acme")
        args = {"para": "luis@obra.test", "asunto": "Torre Norte: avance", "texto": "Van."}
        tarjeta = ejecuta_correo.propone(args)
        proyectos.cambia(n, empresa="hidrotec")          # cambia mientras la tarjeta espera
        ejecuta_correo.envia(args, tarjeta)
        self.assertEqual((len(self.salieron("acme")), self.salieron("hidrotec")), (1, []), "sale por la que se enseño")
        tarjeta = ejecuta_correo.propone({**args, "cuenta": "acme", "texto": "Otra."})
        correo.quita(ACME)
        self.falla("CORREO_CUENTA", ejecuta_correo.envia, {**args, "texto": "Otra."}, tarjeta)
        self.assertEqual(self.salieron("hidrotec"), [], "si esa cuenta ya no esta, no sale por la otra")

    def test_she_changes_the_account_in_the_card(self):
        args = {"para": "luis@obra.test", "asunto": "Hola", "texto": "Van.", "cuenta": "acme"}
        tarjeta = ejecuta_correo.propone(args)
        carta = tarjeta.datos["carta"]
        self.assertEqual((carta["cuenta"], carta["cuentas"]), (ACME, [ACME, HIDRO]))
        dato = {"para": carta["para"], "cc": "", "asunto": "Hola", "trozos": carta["trozos"], "adjuntos": []}
        nuevos, otra = ejecuta_correo.corrige(args, tarjeta, {**dato, "cuenta": HIDRO})
        self.assertIn(f"<{HIDRO}>", otra.detalle)
        self.assertTrue(ejecuta_correo.otra_version(nuevos, otra, args, tarjeta), "es el mismo correo, rehecho")
        ejecuta_correo.envia(nuevos, otra)
        self.assertEqual((self.salieron("acme"), len(self.salieron("hidrotec"))), ([], 1))
        nuevos, igual = ejecuta_correo.corrige(args, tarjeta, dato)
        self.assertEqual(igual.datos["cuenta"], ACME, "sin tocarla, sigue la suya")
        respuesta_ = ejecuta_correo.propone({"responde_a": 1, "carpeta": HIDRO + ": Bandeja de entrada", "texto": "x"})
        self.assertEqual(respuesta_.datos["carta"]["cuentas"], [], "una respuesta no se cambia de cuenta")

    def test_each_signature_goes_only_with_its_account(self):
        for i, direccion in enumerate((ACME, HIDRO)):
            correo.pon_firma(png(200 + i, 60), direccion)
        self.falla("CORREO_CUAL", correo.pon_firma, png(4, 4))
        for i, cual in enumerate(("acme", "hidrotec")):
            self.envia(cuenta=cual)
            dentro = [p for p in self.salieron(cual)[-1].walk() if p.get_content_type() == "image/png"]
            self.assertEqual([figuras_ancho(p.get_payload(decode=True)) for p in dentro], [200 + i])
        correo.quita_firma(ACME)
        self.assertEqual([bool(c["firma"]) for c in correo.estado()["cuentas"]], [False, True])

    def test_from_the_window_she_picks_it_or_it_does_not_go(self):
        dato = {"para": "luis@obra.test", "asunto": "Hola", "texto": "Van.", "envio": "e1"}
        self.assertIn("Elige con cuál", str(self.falla("CORREO_CUAL", correo.escribe, dato)))
        correo.escribe({**dato, "cuenta": HIDRO})
        correo.escribe({**dato, "envio": "e2", "responde_a": 1, "carpeta": ACME + ": Bandeja de entrada", "cuenta": ACME, "cita": True})
        self.assertEqual([len(self.salieron(k)) for k in self.s], [1, 1])
        self.assertIn("Esto es de acme.", self.salieron("acme")[0].get_body(("plain",)).get_content())
        self.falla("CORREO_OTRA_CUENTA", correo.escribe, {**dato, "envio": "e3", "responde_a": 1, "carpeta": ACME + ": Bandeja de entrada", "cuenta": HIDRO})

    def test_the_sheet_says_it_before_sending(self):
        n = self.proyecto("Torre Norte", "Acme")
        dicho = remite.al_escribir({"cuenta": HIDRO, "asunto": "Torre Norte: avance", "para": ""})["desde"]
        self.assertEqual(dicho["cuenta"], ACME)
        self.assertIn("«Torre Norte» es de Acme, y este correo sale desde la cuenta de Hidrotec.", dicho["dice"])
        self.assertIsNone(remite.al_escribir({"cuenta": ACME, "asunto": "Torre Norte: avance"})["desde"])
        self.assertEqual(remite.al_escribir({"cuenta": HIDRO, "asunto": "Hola", "proyecto": n})["desde"]["cuenta"], ACME, "o por el que elige al lado")
        self.assertIsNone(remite.al_escribir({"cuenta": HIDRO, "asunto": "Torre Norte", "proyecto": 0})["desde"])

    def test_a_cut_one_is_looked_for_where_it_was_sent(self):
        self.s["hidrotec"].salida.corta_tras = "acepta"
        self.s["hidrotec"].salida.copia = lambda crudo: self.buzon("hidrotec").pon(crudo, "Enviados")
        self.assertIn("El correo salió", self.envia(cuenta="hidrotec")[1])
        self.s["hidrotec"].salida.copia = None
        args = {"para": "luis@obra.test", "asunto": "Otro", "texto": "x", "cuenta": "hidrotec"}
        self.falla("CORREO_DUDA", ejecuta_correo.envia, args, ejecuta_correo.propone(args))
        una = almacen.lista(1)[0]
        self.falla("CORREO_SIN_ACLARAR", ejecuta_correo.comprueba, una.op.id)
        self.s["hidrotec"].salida.corta_tras = ""
        ejecuta_correo.envia({**args, "cuenta": "acme"}, ejecuta_correo.propone({**args, "cuenta": "acme"}))
        self.assertEqual(len(self.salieron("acme")), 1, "la duda de una cuenta no ocupa la otra")

    def test_an_invitation_goes_from_its_company_and_is_cancelled_from_the_same(self):
        self.proyecto("Nave Industrial", "Hidrotec")
        agenda.pon("Visita", "2027-02-03", "10:00", proyecto="Nave Industrial")
        n = agenda._todo()["citas"][-1]["id"]
        mandar = herramientas.por_nombre()["enviar_cita"]
        args = {"numero": n, "para": "luis@obra.test"}
        tarjeta = mandar.propone(args)
        self.assertIn(HIDRO, tarjeta.detalle)
        mandar.hace(args, tarjeta)
        self.assertEqual([len(self.salieron(k)) for k in ("acme", "hidrotec")], [0, 1])
        self.falla("CORREO_OTRA_CUENTA", mandar.propone, {"numero": n, "anula": True, "cuenta": "acme"})
        args = {"numero": n, "anula": True}
        mandar.hace(args, mandar.propone(args))
        self.assertEqual([len(self.salieron(k)) for k in ("acme", "hidrotec")], [0, 2])
        agenda.pon("Suelta", "2027-02-04", "10:00")
        self.falla("CORREO_CUAL", mandar.propone, {"numero": agenda._todo()["citas"][-1]["id"], "para": "luis@obra.test"})


class RondaTests(Dos):
    def test_each_mailbox_is_followed_by_itself_and_what_enters_keeps_its_account(self):
        pedidos.ronda()
        self.assertEqual(pedidos._todo()["visto"], {ACME: 1, HIDRO: 1})
        crudo = B.correo(LUIS, "Solicitud de cotización", "Hola Ana, necesitamos una cotización para la climatización de una clínica.", para=("Ana", HIDRO))
        self.buzon("hidrotec").pon(crudo)
        self.buzon("acme").clave = "cambiada"           # la primera no contesta: la otra se mira igual
        correo._suelta_buzon()
        self.falla("CORREO_CLAVE", pedidos.ronda)
        una, = pedidos.pendientes()
        self.assertEqual((una["n"], una["carpeta"]), (2, HIDRO + ": Bandeja de entrada"))
        self.assertEqual(pedidos._todo()["visto"], {ACME: 1, HIDRO: 2})
        correo.lee(2, una["carpeta"])
        self.assertEqual(pedidos.del_abierto(correo.visto()["abierto"])["id"], una["id"])

    def test_a_mail_between_her_own_accounts_is_not_from_a_customer(self):
        pedidos.ronda()
        self.buzon("hidrotec").pon(B.correo(("Ana", ACME), "Solicitud de cotización", "Necesitamos una cotización para una clínica.", para=("Ana", HIDRO)))
        pedidos.ronda()
        self.assertEqual(pedidos.pendientes(), [])


class ServidorTests(Dos):
    def test_the_server_gets_both_and_an_older_pc_does_not_erase_the_second(self):
        from nucleo import enlace
        van = {}
        with mock.patch.object(enlace, "puesto", lambda: True), mock.patch.object(enlace, "_al_mio", lambda ruta, dato: van.update(dato) or {"puestas": ["los 2 correos"]}):
            self.assertIn("los 2 correos", enlace.manda_claves())
        self.assertEqual((van["correo"]["direccion"], [c["direccion"] for c in van["correos"]]), (ACME, [HIDRO]))
        self.assertNotIn("secreto", str(van))
        correo.quita(HIDRO)
        self.assertEqual(porton.pon_claves(van), ["los 2 correos"])
        self.assertEqual([correo._clave(c) for c in buzones.cuentas()], [CLAVE, CLAVE])
        self.assertEqual(buzones.empresa(buzones.cuenta(HIDRO))["nombre"], "Hidrotec")
        porton.pon_claves({"correo": van["correo"]})
        self.assertEqual(len(buzones.cuentas()), 2)
        porton.pon_claves({**van, "correos": []})
        self.assertEqual([c["direccion"] for c in buzones.cuentas()], [ACME], "en el PC ya solo hay una")


def figuras_ancho(datos: bytes) -> int:
    return int.from_bytes(datos[16:20], "big")


if __name__ == "__main__":
    unittest.main()
