"""El historial de lo que LIV hace en los planos: se anota antes, se dice lo que consta y no se pierde."""
import io
import json
import os
import sqlite3
import subprocess
import sys
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import control_cad, autocad, almacen, copia, copia_plano, herramientas, historial, lugar, operaciones as op, permiso, plano, programas
from nucleo.errores import Fallo
from nucleo.propuesta import Propuesta
from tests.apoyo import casa_de_prueba
from tests.test_plano import PLANTA, Acad, ConPlano

LIMPIA = {"pasos": [{"que": "limpiar", "quitar": ["GAS"]}], "para_que": "dejo solo la arquitectura"}
OTRA = {"pasos": [{"que": "escalar", "de": "m", "a": "mm"}]}
RAIZ = Path(__file__).resolve().parent.parent


def ficha(error):
    return Fallo(json.dumps({"id": "x", "ok": False, "result": None, "error": error}), "MCP_FALLO", 502)


def mal(cual="disk I/O error"):
    return mock.patch.object(almacen.sqlite3, "connect", side_effect=sqlite3.OperationalError(cual))


class ConHistorial(ConPlano):
    def scripts_no(self):
        plano._SIN_GUION.append(1)

    def corta(self, hecho, vuelve=False):
        """AutoCAD no contesta a la orden. `hecho`: si la llega a hacer. `vuelve`: si despues contesta a lo demas."""
        real, propuesta, mudo = self.acad.dwg_send_code, plano.propone(LIMPIA), []

        def tarde(d):
            if hecho:
                real(d)
            mudo.append(1)
            raise ficha("plugin read timeout; host work may still be running. Inspect its outcome before retrying writes.")

        def calla(h):
            if mudo and not vuelve and h != "dwg_send_code":
                raise ficha("HOST_BUSY: AutoCAD is busy")
        self.acad.entre = calla
        try:
            with mock.patch.object(self.acad, "dwg_send_code", side_effect=tarde, create=True):
                return plano.hace(LIMPIA, propuesta)
        finally:
            self.acad.entre = lambda h: None

    def una(self):
        return almacen.lista(1)[0]


class PlanoTests(ConHistorial):
    def test_what_was_done_is_told_with_its_permission_and_its_hour(self):
        self.aprueba(**LIMPIA)
        dicho = historial.cuenta({})
        for trozo in ("«Planta.dwg» · Limpiar el plano", "Borra 1 objetos de 1 capas: GAS", "Para: dejo solo la arquitectura", "Lo aprobó la persona. Hecho y comprobado. 6 comprobados por capa y caja.",
                      "El plano de antes está en Documentos, LIV, Copias de planos: «Planta · antes de LIV"):
            self.assertIn(trozo, dicho)
        self.assertRegex(dicho, r"\d\d/\d\d/20\d\d a las \d\d:\d\d")
        f = self.una()
        self.assertEqual((f.op.estado, f.op.veredicto.como, f.op.ultimo.sabido, f.op.aprobada), ("completada", "comprobada", op.RESPONDIDO, ""))
        self.assertEqual(f.op.contenido["alcance"]["objetos"], 1)
        self.assertEqual([(de, a) for _n, _c, de, a, _x in almacen.eventos(f.op.id)],
                         [("propuesta", "esperando"), ("esperando", "lista"), ("lista", "reclamada"), ("reclamada", "enviando"), ("enviando", "verificando"), ("verificando", "completada")])

    def test_it_is_written_down_before_autocad_is_called(self):
        visto = []
        suya = plano.propone(LIMPIA)
        self.acad.entre = lambda h: h == "dwg_send_code" and visto.append((self.una().op.estado, bool(self.una().tarjeta["copia"]), almacen.evidencia(self.una().op.id) is not None))
        plano.hace(LIMPIA, suya)
        self.assertEqual(visto[0], ("enviando", True, True))
        self.assertEqual({v[0] for v in visto[1:]}, {"completada"}, "leer las lineas para el dibujo, solo con el cambio ya anotado")
        self.assertIsNone(almacen.evidencia(self.una().op.id), "ya se sabe: no hace falta guardar el plano de antes")

    def test_if_it_cannot_be_written_down_the_drawing_is_not_touched(self):
        propuesta = plano.propone(LIMPIA)
        with mal(), self.assertRaises(Fallo) as f:
            plano.hace(LIMPIA, propuesta)
        self.assertEqual(f.exception.code, "PLANO_SIN_ANOTAR")
        self.assertIn("No he tocado el plano", str(f.exception))
        self.assertEqual(self.acad.mandado, [])
        # y si falla justo en el «voy a enviar», tampoco
        suya = plano.propone(LIMPIA)
        with mock.patch.object(control_cad.Apunte, "envia", side_effect=Fallo("x", "ALMACEN_DISCO", 500)), self.assertRaises(Fallo) as f:
            plano.hace(LIMPIA, suya)
        self.assertEqual((f.exception.code, self.acad.mandado), ("PLANO_SIN_ANOTAR", []))
        self.assertIn("No se hizo", historial.cuenta({}))

    def test_looking_still_works_without_the_history_and_proposing_does_not(self):
        """Sin leer el historial no se sabe si ese dibujo tiene un cambio sin aclarar."""
        self.aprueba(**LIMPIA)
        with mal():
            self.assertIn("6 objetos", plano.hace({}))
            with self.assertRaisesRegex(Fallo, "historial de cambios"):
                plano.propone({"pasos": [{"que": "centrar"}]})

    def test_done_but_not_written_down_says_both_things(self):
        propuesta = plano.propone(LIMPIA)
        real, veces = almacen.cambia, []

        def lleno(*a, **k):
            veces.append(1)
            if len(veces) > 1:
                raise Fallo("x", "ALMACEN_DISCO", 500)
            return real(*a, **k)
        with mock.patch.object(almacen, "cambia", side_effect=lleno):
            dicho = plano.hace(LIMPIA, propuesta)
        self.assertIn("Hecho y comprobado", dicho)
        self.assertIn("no lo he podido anotar", dicho)
        # en la base se quedo a medias: la proxima vez se mira el plano y se sabe
        self.assertIn("SÍ se hizo", plano.propone({"pasos": [{"que": "centrar"}]}).datos["ojo"][0])
        self.assertEqual(self.una().op.estado, "completada")

    def test_what_did_not_start_says_why(self):
        propuesta = plano.propone(LIMPIA)
        self.acad.abre("d2", "Otra.dwg", PLANTA)
        with self.assertRaises(Fallo):
            plano.hace(LIMPIA, propuesta)
        self.assertEqual((self.una().op.estado, self.una().op.ultimo.sabido, self.una().op.ultimo.enviado), ("fallida", op.NO_ENVIADO, ""))
        self.assertIn("No se hizo: tenías delante otro dibujo.", historial.cuenta({}))
        self.assertEqual(self.acad.mandado, [])

    def test_a_drawing_that_changed_and_a_rolled_back_one(self):
        propuesta = plano.propone(LIMPIA)
        self.acad.o["B3"]["capa"] = "MURO"
        with self.assertRaises(Fallo):
            plano.hace(LIMPIA, propuesta)
        self.assertIn("No se hizo: el dibujo había cambiado", historial.cuenta({}))
        self.acad.o["B3"]["capa"] = "GAS"
        self.scripts_no()
        propuesta = plano.propone(LIMPIA)
        with mock.patch.object(self.acad, "dwg_batch_execute", create=True, side_effect=ficha("BATCH_ROLLED_BACK: step 1 failed; transaction rolled back.")), self.assertRaisesRegex(Fallo, "El plano está como antes"):
            plano.hace(LIMPIA, propuesta)
        self.assertIn("Falló a la mitad y AutoCAD lo deshizo entero.", historial.cuenta({"cuantos": 1}))

    def test_no_answer_but_it_can_be_seen(self):
        """Se midio en su PC: a los 30 segundos el conector deja de esperar, AutoCAD termina el cambio y vuelve a contestar."""
        self.assertIn("Está hecho: lo he visto al leerlo. El programa no contestó.", self.corta(hecho=True, vuelve=True))
        self.assertEqual((self.una().op.estado, self.una().op.ultimo.sabido, len(self.acad.o)), ("completada", op.SIN_RESPUESTA, 6))

    def test_no_answer_and_nothing_changed(self):
        with self.assertRaisesRegex(Fallo, "no se ve ningún cambio desde entonces: está como antes. No me consta si llegó a empezar") as f:
            self.corta(hecho=False, vuelve=True)
        self.assertEqual((f.exception.code, self.una().op.estado), ("PLANO_NO_CONSTA", "no_consta"))
        self.assertIn("No lo vuelvas a proponer por tu cuenta", str(f.exception))
        self.assertTrue(almacen.evidencia(self.una().op.id)["ordenes"], "con que reconstruirlo")

    def sin_saber(self, hecho=True):
        with self.assertRaises(Fallo) as f:
            self.corta(hecho)
        self.assertEqual(f.exception.code, "PLANO_SIN_SABER")
        return f.exception

    def test_what_cannot_be_seen_is_said_as_not_known_and_never_repeated(self):
        exc = self.sin_saber()
        self.assertIn("NO SÉ si el cambio se ha hecho", str(exc))
        self.assertIn("No lo repitas", str(exc))
        self.assertIn("No sé si se hizo", exc.claro)
        self.assertEqual((self.una().op.estado, op.se_puede_proponer(self.una().op)), ("incierta", op.NO))
        self.assertIn("NO SÉ SI SE HIZO: AutoCAD no contestó.", historial.cuenta({}))
        self.assertEqual(len(self.acad.mandado), 1)
        self.assertIsNotNone(almacen.evidencia(self.una().op.id))

    def test_the_next_time_it_looks_before_proposing(self):
        """Escalar dos veces no es escalar una: antes de proponer otro cambio se mira si el anterior se hizo."""
        for hecho, dice, estado in ((True, "SÍ se hizo", "completada"), (False, "no dejó ningún cambio que se vea", "no_consta")):
            with self.subTest(hecho=hecho):
                self.setUp()
                self.sin_saber(hecho)
                ojo = permiso.claro("plano_autocad", OTRA, plano.propone(OTRA))["ojo"][0]
                self.assertIn("Mi cambio anterior («Limpiar el plano», del ", ojo)
                self.assertIn(dice, ojo)
                self.assertEqual(self.una().op.estado, estado)

    def test_done_and_undone_is_not_known_and_nothing_else_is_written_there(self):
        self.sin_saber()
        self.acad.contador()
        self.acad.o["B3"] = dict(capa="GAS", x=105, y=55, w=1.0)             # la persona lo deshizo: esta como antes, pero algo paso
        with self.assertRaises(Fallo) as f:
            plano.propone(OTRA)
        self.assertEqual((f.exception.code, self.una().op.estado), ("PLANO_SIN_ACLARAR", "incierta"))
        # tampoco con una orden suelta, ni se le llega a pedir permiso
        p = programas.POR_ID["autocad"]
        programas.valida.side_effect = lambda a: (p, a["herramienta"], a["datos"], "cambia", {"version": "2.6.1", "herramientas": []})
        suelta = {"programa": "autocad", "herramienta": "dwg_erase_entities", "datos": {"handles": ["A1"]}}
        with self.assertRaisesRegex(Fallo, "no se sabe si se hizo"):
            programas.propone(suelta)
        with self.assertRaisesRegex(Fallo, "no se sabe si se hizo"):
            programas.usa(suelta, Propuesta.de("", dibujo={"id": "d1", "titulo": "Planta.dwg", "pid": 7}))
        self.assertEqual(self.acad.escrito.count(("Planta.dwg", "dwg_erase_entities")), 0)
        # en otro dibujo, si
        self.acad.abre("d2", "Otra.dwg", PLANTA)
        with self.assertRaises(Fallo):
            autocad.confirma()
        self.assertTrue(plano.propone(OTRA))

    def test_the_person_says_how_it_ended_and_the_doubt_is_kept(self):
        self.sin_saber()
        self.acad.o["B2"]["x"] += 40
        args = {"resuelve": "se_hizo"}
        mano = herramientas.por_nombre()["cambios_en_planos"]
        self.assertEqual((mano.espera(args), mano.espera({})), (True, False))
        propuesta = control_cad.propone(args)
        tarjeta = permiso.claro("cambios_en_planos", args, propuesta)
        self.assertEqual((tarjeta["donde"], tarjeta["puntos"][1]), ("AutoCAD · Planta.dwg", "La persona dice que se hizo."))
        with self.assertRaisesRegex(Fallo, "con su clic"):
            control_cad.cambios(args)
        self.assertIn("Apuntado", control_cad.cambios(args, propuesta))
        o = self.una().op
        self.assertEqual((o.estado, o.ultimo.sabido, o.declarado), ("resuelta_por_ti", op.SIN_RESPUESTA, "se_hizo"))
        self.assertIn("La persona dice que se hizo.", historial.cuenta({}))
        self.assertTrue(plano.propone(OTRA), "y el dibujo queda libre")
        with self.assertRaisesRegex(Fallo, "ningún cambio sin aclarar"):
            control_cad.propone(args)

    def test_the_same_file_opened_again_warns(self):
        self.sin_saber()
        self.acad.abre("d9", "Planta.dwg", PLANTA)
        with self.assertRaises(Fallo):
            autocad.confirma()
        self.assertIn("No sé si se hizo mi cambio anterior en este plano («Limpiar el plano»", plano.propone(OTRA).datos["ojo"][0])

    def test_stopping_liv_in_the_middle_is_not_known_either(self):
        propuesta, real = plano.propone(LIMPIA), self.acad.dwg_send_code

        def para(d):
            real(d)
            raise KeyboardInterrupt
        with mock.patch.object(self.acad, "dwg_send_code", side_effect=para, create=True), self.assertRaises(KeyboardInterrupt):
            plano.hace(LIMPIA, propuesta)
        self.assertEqual((self.una().op.estado, self.una().op.ultimo.codigo), ("incierta", "KeyboardInterrupt"))

    def test_two_yes_to_the_same_card_do_it_once(self):
        """La segunda no puede: o el dibujo ya no es el aprobado, o el sitio esta ocupado."""
        propuesta, salen = plano.propone(LIMPIA), []

        def da():
            try:
                plano.hace(LIMPIA, propuesta)
                salen.append("si")
            except Fallo as f:
                salen.append(f.code)
        hilos = [threading.Thread(target=da) for _ in range(3)]
        [h.start() for h in hilos]
        [h.join() for h in hilos]
        self.assertEqual((sorted(salen), len(self.acad.mandado)), (["PLANO_CAMBIO", "PLANO_CAMBIO", "si"], 1))

    def test_the_loose_orders_are_not_kept_quiet(self):
        p = programas.POR_ID["autocad"]
        programas.apunta(p, "dwg_erase_entities", "cambia", True, datos={"handles": ["B1"]})
        programas.apunta(p, "dwg_list_layers", "lee", True)
        dicho = historial.cuenta({})
        self.assertIn("No tengo apuntado ningún cambio.", dicho)
        self.assertIn("dwg_erase_entities · bien", dicho)
        self.assertNotIn("dwg_list_layers", dicho)

    def test_it_can_be_asked_by_drawing(self):
        self.aprueba(**LIMPIA)
        self.assertIn("Limpiar el plano", historial.cuenta({"dibujo": "planta"}))
        self.assertIn("ningún cambio en un dibujo que se llame «torre»", historial.cuenta({"dibujo": "Torre"}))
        self.assertIn("Limpiar el plano", historial.cuenta({"cuantos": "muchos"}))


class PorPlanoTests(ConHistorial):
    """La lista de «Trabajar»: que le hizo LIV a cada plano, y la copia de antes."""

    def lanza(self):
        parche = mock.patch.object(copia_plano.pc, "_lanza")
        self.addCleanup(parche.stop)
        return parche.start()

    def apunta(self, dibujo="Planta.dwg", **tarjeta):
        o = op.crea("autocad:1:" + str(len(almacen.lista(400))), "plano_autocad", parametros={"n": len(almacen.lista(400))}, alcance={})
        almacen.nueva([o], {"dibujo": dibujo, "que": "Centrar el plano", "puntos": [], **tarjeta})
        return o

    def test_a_real_change_is_listed_under_its_plan_with_its_copy(self):
        self.aprueba(**LIMPIA)
        uno, = historial.por_plano()
        cambio, = uno["cambios"]
        self.assertEqual((uno["nombre"], uno["hechos"], uno["duda"]), ("Planta.dwg", 1, False))
        self.assertTrue(uno["carpeta"] and not uno["carpeta"].endswith("Planta.dwg"), uno["carpeta"])
        self.assertTrue(uno["ultimo"].startswith("Hoy, "))
        self.assertEqual((cambio["color"], cambio["copia"], cambio["misma"], cambio["sin_carpeta"]), ("bien", "si", False, False))
        self.assertIn("Hecho y comprobado", cambio["dice"])
        self.assertTrue(cambio["puntos"])

    def test_two_changes_without_saving_say_they_share_the_copy(self):
        self.aprueba(**LIMPIA)
        self.aprueba(**OTRA)
        uno, = historial.por_plano()
        self.assertEqual([c["misma"] for c in uno["cambios"]], [True, False], "la de arriba no es el plano justo antes de ese cambio")

    def test_plans_with_the_same_name_in_two_folders_are_not_mixed(self):
        for sitio in ("C:\\Obras\\Torre\\Planta.dwg", "C:\\Obras\\Nave\\Planta.dwg", "c:\\obras\\torre\\planta.dwg"):
            self.apunta(archivo=sitio)
        self.assertEqual(sorted((p["carpeta"].lower(), len(p["cambios"])) for p in historial.por_plano()), [("c:\\obras\\nave", 1), ("c:\\obras\\torre", 2)])
        self.apunta()                             # de este solo consta el nombre: no se sabe de cual es
        self.assertEqual(sorted((p["carpeta"] == "", len(p["cambios"])) for p in historial.por_plano()), [(False, 1), (False, 2), (True, 1)])

    def test_plans_with_the_same_name_say_which_job_they_are_from(self):
        for sitio in ("C:\\Obras\\ID-014 Torre Norte\\Planos\\Planta.dwg", "C:\\Obras\\Nave\\Planos\\Planta.dwg", "C:\\Obras\\Edificio\\Planos\\Planta.dwg",
                      "C:\\Obras\\Edificio\\Planos\\Corte.dwg"):
            self.apunta(dibujo=sitio.rsplit("\\", 1)[1], archivo=sitio)
        self.apunta()
        self.assertEqual([p["obra"] for p in historial.por_plano()], ["Carpeta sin apuntar", "Planos", "Edificio", "Nave", "ID-014 Torre Norte"])

    def test_an_old_change_goes_with_the_only_plan_of_that_name_and_says_so(self):
        self.apunta()
        self.apunta(archivo="C:\\Obras\\Torre\\Planta.dwg")
        uno, = historial.por_plano()
        self.assertEqual([c["sin_carpeta"] for c in uno["cambios"]], [False, True])

    def test_what_did_not_happen_or_is_not_known_is_not_counted_as_done(self):
        with self.assertRaises(Fallo):
            self.corta(True)
        uno, = historial.por_plano()
        self.assertEqual((uno["hechos"], uno["duda"], uno["cambios"][0]["color"]), (0, True, "ojo"))

    def test_the_copy_opens_read_only_so_it_cannot_be_overwritten_by_mistake(self):
        self.aprueba(**LIMPIA)
        lanza, cambio = self.lanza(), historial.por_plano()[0]["cambios"][0]
        self.assertIn("solo lectura", historial.abre_copia(cambio["id"]))
        ruta = Path(lanza.call_args.args[0])
        self.assertEqual((ruta.parent, ruta.name), (copia_plano.carpeta(), self.una().tarjeta["copia"]))
        self.assertFalse(ruta.stat().st_mode & 0o200)

    def test_a_copy_that_is_gone_or_a_made_up_one_opens_nothing(self):
        lanza = self.lanza()
        self.aprueba(**LIMPIA)
        cual = self.una().op.id
        (copia_plano.carpeta() / self.una().tarjeta["copia"]).unlink()
        self.assertEqual(historial.por_plano()[0]["cambios"][0]["copia"], "ya_no")
        fuera = self.apunta(copia="../../otro.dwg")
        for mal_ in (cual, fuera.id, "../otro.dwg", None, {"a": 1}):
            with self.assertRaises(Fallo) as e:
                historial.abre_copia(mal_)
            self.assertEqual(e.exception.status, 404)
        lanza.assert_not_called()

    def test_opened_copies_are_still_cleaned_up(self):
        plano_ = lugar.AGENTE / "Nave.dwg"
        for i in range(copia_plano.GUARDA + 2):
            plano_.write_bytes(b"AC1032" + bytes([i]))
            suya = copia_plano.carpeta() / copia_plano.haz(plano_)
            os.utime(suya, (1_000_000 + i, 1_000_000 + i))
            os.chmod(suya, 0o444)
        self.assertLessEqual(len(copia_plano._suyas("Nave")), copia_plano.GUARDA)

    def test_the_side_of_the_panel_survives_a_history_that_cannot_be_read(self):
        self.aprueba(**LIMPIA)
        self.assertEqual((historial.breve()["total"], "cambios" in historial.breve()["filas"][0]), (1, False))
        with mal():
            self.assertEqual(historial.breve(), {"filas": [], "total": 0})


class CorteTests(unittest.TestCase):
    """LIV se cierra de golpe, de verdad: otro proceso que se mata a si mismo."""
    def setUp(self):
        casa_de_prueba(self)

    def corta(self, tras):
        guion = f"""
import os, sys
from pathlib import Path
from nucleo import lugar, control_cad
lugar.OPERACIONES = Path(sys.argv[1])
a = control_cad.Apunte({{"pid": 7, "id": "d1"}}, "plano_autocad", [], [{{"cmd": "erase_entities", "params": {{"handles": ["A"]}}}}], {{"dibujo": "Planta.dwg", "que": "Limpiar el plano"}})
if {tras!r} == "enviar":
    a.envia()
os._exit(9)
"""
        hecho = subprocess.run([sys.executable, "-E", "-s", "-B", "-c", guion, str(lugar.OPERACIONES)], cwd=RAIZ, capture_output=True, text=True, timeout=60)
        self.assertEqual(hecho.returncode, 9, hecho.stderr)

    def test_before_sending_it_is_known_that_nothing_was_done(self):
        self.corta("reclamar")
        self.assertIn("No se hizo: LIV se cerró antes de empezar.", historial.cuenta({}))

    def test_after_sending_it_is_not_known(self):
        self.corta("enviar")
        self.assertIn("NO SÉ SI SE HIZO: LIV se cerró mientras AutoCAD trabajaba.", historial.cuenta({}))
        self.assertIn("cambio anterior", historial.dudoso({"pid": 7, "id": "d1", "titulo": "Planta.dwg"}))
        self.assertIsNotNone(control_cad.pendiente({"pid": 7, "id": "d1"}), "y ocupa su dibujo")
        self.assertEqual(almacen.eventos(almacen.lista(1)[0].op.id)[-1][3], "enviando", "mirar no escribe nada")


class AlmacenTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def apunta(self, cual="d1"):
        return control_cad.Apunte({"pid": 7, "id": cual}, "plano_autocad", [], [], {"dibujo": "Planta.dwg", "que": "Centrar el plano"})

    def test_without_a_base_reading_makes_none(self):
        self.assertEqual((almacen.lista(), almacen.eventos("x"), lugar.OPERACIONES.exists()), ([], [], False))

    def test_what_comes_back_is_what_went_in(self):
        a = self.apunta()
        a.envia("copia.dwg", {"foto": [1.1, 6.24e6]})
        self.assertEqual(almacen.evidencia(a.op.id), {"foto": [1.1, 6.24e6]})
        a.responde()
        a.observa(op.COMO_EL_RESULTADO)
        fila, = almacen.lista(1)
        self.assertEqual((fila.op, fila.tarjeta["copia"], almacen.evidencia(a.op.id)), (a.op, "copia.dwg", None))

    def test_only_one_change_at_a_time_in_each_drawing(self):
        uno = self.apunta()
        dos = self.apunta()                       # el primero no habia enviado: pierde el sitio, y al ir a enviar no puede
        with self.assertRaises(Fallo) as f:
            uno.envia()
        self.assertEqual(f.exception.code, "ALMACEN_OTRO")
        dos.envia()
        with self.assertRaises(almacen.Ocupado):
            self.apunta()
        self.apunta("d2")
        dos.responde(ficha("plugin read timeout"))
        with self.assertRaises(almacen.Ocupado):
            self.apunta()

    def test_eight_programs_at_once_send_one(self):
        """Procesos de verdad, todos a por el mismo dibujo."""
        guion = """
import sys
from pathlib import Path
from nucleo import lugar, control_cad
from nucleo.errores import Fallo
lugar.OPERACIONES = Path(sys.argv[1])
sys.stdin.readline()
try:
    control_cad.Apunte({"pid": 7, "id": "d1"}, "plano_autocad", [], [], {}).envia()
    print("enviado")
except Fallo as f:
    print(f.code)
"""
        van = [subprocess.Popen([sys.executable, "-E", "-s", "-B", "-c", guion, str(lugar.OPERACIONES)], cwd=RAIZ, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for _ in range(8)]
        for p in van:
            p.stdin.write("ya\n")
            p.stdin.flush()
        dicen = [p.communicate(timeout=60)[0].strip() for p in van]
        self.assertEqual(dicen.count("enviado"), 1, dicen)
        self.assertLessEqual(set(dicen), {"enviado", "ALMACEN_OCUPADO", "ALMACEN_OTRO"})
        self.assertEqual([f.op.estado for f in almacen.abiertas("autocad:7:d1")], ["incierta"], "de otro proceso que ya no esta")

    def test_a_base_of_the_version_before_is_brought_up_to_date(self):
        self.apunta()
        con = sqlite3.connect(lugar.OPERACIONES)
        con.execute("DROP TABLE evidencia")
        con.execute("UPDATE meta SET valor = '0.61.0' WHERE clave = 'escribe_desde'")
        con.commit()
        self.assertEqual((len(almacen.lista()), almacen.evidencia("x")), (1, None), "leer no la cambia")
        a = self.apunta("d2")
        a.envia("", {"foto": 1})
        self.assertEqual((almacen.evidencia(a.op.id), con.execute("SELECT valor FROM meta WHERE clave = 'escribe_desde'").fetchone()[0]), ({"foto": 1}, almacen.ESCRIBE_DESDE))
        con.close()

    def test_only_one_can_take_the_next_step(self):
        """Dos hilos con la misma operacion en la mano: entra uno, y el otro no escribe nada."""
        a, salen, puerta = self.apunta(), [], threading.Barrier(4)

        def da():
            puerta.wait()
            try:
                almacen.cambia(a.op, op.envia(a.op))
                salen.append("si")
            except Fallo as f:
                salen.append(f.code)
        hilos = [threading.Thread(target=da) for _ in range(4)]
        [h.start() for h in hilos]
        [h.join() for h in hilos]
        self.assertEqual(sorted(salen), ["ALMACEN_OTRO"] * 3 + ["si"])
        self.assertEqual(len(almacen.eventos(a.op.id)), 4)

    def test_an_event_is_never_changed(self):
        self.apunta()
        con = sqlite3.connect(lugar.OPERACIONES)
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE eventos SET a = 'completada'")

    def test_a_row_touched_by_hand_is_not_told_as_true(self):
        self.apunta()
        con = sqlite3.connect(lugar.OPERACIONES)
        con.execute("UPDATE operaciones SET cuerpo = replace(cuerpo, 'autocad:7:d1', 'autocad:7:d9')")
        con.commit()
        con.close()
        self.assertEqual(almacen.lista(), [])
        r, = almacen.ilegibles("autocad:7:d1")
        self.assertEqual((r["dibujo"], r["que"], almacen.ilegibles("autocad:7:d2")), ("Planta.dwg", "Centrar el plano", []))
        with self.assertRaises(almacen.Ocupado):
            self.apunta()
        self.apunta("d2")
        almacen.cierra_ilegible(r["id"])
        self.apunta()

    def test_a_broken_base_is_set_aside_and_a_new_one_starts(self):
        self.apunta()
        entera = lugar.OPERACIONES.read_bytes()
        for roto in (b"no soy una base" * 500, entera[:4096] + b"\xff" * (len(entera) - 4096)):
            with self.subTest(roto=roto[:10]):
                for vieja in lugar.DANADOS.glob("*.db"):
                    vieja.unlink()
                lugar.OPERACIONES.write_bytes(roto)
                with self.assertRaises(Fallo) as f:
                    self.apunta("d2")
                self.assertEqual(f.exception.code, "HISTORIAL_POR_REVISAR", "lo que habia a medias ya no consta: no es que este libre")
                almacen.revisado()
                self.apunta("d2")
                self.assertEqual([f.op.destino for f in almacen.lista()], ["autocad:7:d2"])
                self.assertEqual([r.read_bytes() for r in lugar.DANADOS.glob("operaciones *.db")], [roto], "el original sigue entero")
                self.assertIn("apareció dañado", historial.cuenta({}))

    def test_a_full_disk_does_not_throw_the_base_away(self):
        self.apunta()
        with mal("database or disk is full"), self.assertRaises(Fallo) as f:
            almacen.lista()
        self.assertEqual((f.exception.code, almacen.apartadas(), len(almacen.lista())), ("ALMACEN_DISCO", 0, 1))

    def test_an_older_liv_reads_it_but_does_not_write(self):
        self.apunta()
        con = sqlite3.connect(lugar.OPERACIONES)
        con.execute("UPDATE meta SET valor = '9.0.0' WHERE clave = 'escribe_desde'")
        con.commit()
        con.close()
        self.assertEqual(len(almacen.lista()), 1)
        with self.assertRaises(Fallo) as f:
            self.apunta()
        self.assertEqual(f.exception.code, "ALMACEN_NUEVO")

    def test_after_a_year_what_is_closed_goes_and_what_is_not_known_stays(self):
        cerrada, dudosa = self.apunta("vieja"), self.apunta("dudosa")
        cerrada.no_sale(Fallo("x", "AUTOCAD_OTRO", 409))
        dudosa.envia()
        dudosa.responde(ficha("plugin read timeout"))
        con = sqlite3.connect(lugar.OPERACIONES)
        con.execute("UPDATE operaciones SET creada = '2020-01-01T00:00:00.000Z', cerrada = CASE cerrada WHEN '' THEN '' ELSE '2020-01-01T00:00:00.000Z' END")
        con.commit()
        con.close()
        self.apunta("nueva")
        self.assertEqual({f.op.destino.split(":")[-1] for f in almacen.lista()}, {"dudosa", "nueva"})
        self.assertEqual(almacen.eventos(cerrada.op.id), [])

    def test_it_goes_in_the_daily_backup_whole(self):
        self.apunta()
        (lugar.AGENTE / "agenda.json").write_text("{}", encoding="utf-8")
        with zipfile.ZipFile(copia.haz()) as z:
            dentro = z.read("operaciones.db")
        self.apunta("d2")
        almacen.pon(dentro)
        self.assertEqual([f.op.destino for f in almacen.lista()], ["autocad:7:d1"])
        self.assertEqual([p["dibujo"] for p in almacen.por_revisar()["planos"]], ["Planta.dwg"], "lo de d2 estaba en marcha y no va en la copia")
        lugar.OPERACIONES.write_bytes(b"rota" * 900)
        with zipfile.ZipFile(copia.haz()) as z:
            self.assertEqual(set(z.namelist()) & {"operaciones.db", "agenda.json"}, {"agenda.json"}, "una rota no impide copiar lo demas")
        self.assertEqual([r for r in os.listdir(lugar.AGENTE) if "para-copia" in r], [])

    def test_a_broken_one_in_a_backup_does_not_stop_the_rest(self):
        self.apunta()
        buena = lugar.OPERACIONES.read_bytes()
        lugar.OPERACIONES.unlink()
        for crudo, quedan in ((buena, 1), (b"rota", 1)):
            with self.subTest(crudo=crudo[:4]):
                hoja = io.BytesIO()
                with zipfile.ZipFile(hoja, "w") as z:
                    z.writestr("agenda.json", "{}")
                    z.writestr("operaciones.db", crudo)
                (lugar.AGENTE / "recupera.zip").write_bytes(hoja.getvalue())
                self.assertIn("He recuperado la copia", copia.pon_pendiente())
                self.assertEqual(len(almacen.lista()), quedan)
        self.assertEqual([r for r in os.listdir(lugar.AGENTE) if "recuperada" in r], [])


class CuentaTests(unittest.TestCase):
    def test_every_way_of_ending_has_its_words(self):
        """Tambien los estados que esta version no produce: si vienen de una mas nueva, se entienden."""
        def en(estado, sabido="", codigo="", veredicto=None, declarado=""):
            base = op.crea("autocad:7:d1", "plano_autocad", parametros={})
            return historial.como_quedo(op.replace(base, estado=estado, veredicto=veredicto, declarado=declarado, intentos=(op.Intento("in_1", "x", "x", sabido, codigo),)))
        dichos = [en("completada", veredicto=op.dictamina(op.RESPONDIDO, op.COMO_EL_RESULTADO)), en("completada", veredicto=op.dictamina(op.SIN_RESPUESTA, op.COMO_EL_RESULTADO)),
                  en("completada", veredicto=op.dictamina(op.RESPONDIDO, op.ILEGIBLE)), en("parcial", veredicto=op.dictamina(op.RESPONDIDO, op.OTRA_COSA)),
                  en("no_consta", op.SIN_RESPUESTA, veredicto=op.dictamina(op.SIN_RESPUESTA, op.SIN_CAMBIOS)), en("fallida", op.RECHAZADO, "DOCUMENT_CHANGED"), en("fallida", op.RECHAZADO, "RARO"),
                  en("incierta", op.SIN_RESPUESTA, "READ_TIMEOUT"), en("incierta", op.SIN_RESPUESTA, "ERROR: RARO"),
                  en("fallida", op.SIN_RESPUESTA, "ERROR: RARO"), en("resuelta_por_ti", declarado="se_hizo"), en("declarada", declarado="se_hizo"), en("cancelada"), en("enviando"), en("esperando")]
        self.assertTrue(all(dichos))
        self.assertEqual(len(set(dichos)), len(dichos))
        self.assertEqual(set(op.ESTADOS) - {"completada", "parcial", "fallida", "no_consta", "incierta", "declarada", "resuelta_por_ti", "cancelada", "enviando", "esperando", "reclamada", "verificando", "lista", "propuesta"}, set())
        self.assertNotIn("RARO", " ".join(dichos))


del Acad, ConPlano        # sus pruebas no se repiten aqui

if __name__ == "__main__":
    unittest.main()
