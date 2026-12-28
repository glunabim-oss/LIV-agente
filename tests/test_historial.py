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

from nucleo import almacen, copia, historial, lugar, operaciones as op, permiso, plano, programas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_plano import PLANTA, Acad, ConPlano

LIMPIA = {"pasos": [{"que": "limpiar", "quitar": ["GAS"]}], "para_que": "dejo solo la arquitectura"}
RAIZ = Path(__file__).resolve().parent.parent


def ficha(error):
    return Fallo(json.dumps({"id": "x", "ok": False, "result": None, "error": error}), "MCP_FALLO", 502)


def mal(cual="disk I/O error"):
    return mock.patch.object(almacen.sqlite3, "connect", side_effect=sqlite3.OperationalError(cual))


class ConHistorial(ConPlano):
    def falla(self, exc, args=LIMPIA, antes=True):
        """AutoCAD contesta eso a la orden. Con `antes`, no llega a cambiar nada."""
        real = self.acad.dwg_batch_execute

        def rompe(d):
            if not antes:
                real(d)
            raise exc
        propuesta = plano.propone(args)
        with mock.patch.object(self.acad, "dwg_batch_execute", side_effect=rompe, create=True), self.assertRaises(type(exc)) as visto:
            plano.hace(args, propuesta)
        return visto.exception

    def una(self):
        return almacen.lista(1)[0]


class PlanoTests(ConHistorial):
    def test_what_was_done_is_told_with_its_permission_and_its_hour(self):
        self.aprueba(**LIMPIA)
        dicho = historial.cuenta({})
        for trozo in ("«Planta.dwg» · Limpiar el plano", "Borra 1 objetos de 1 capas: GAS", "Para: dejo solo la arquitectura", "Lo aprobó la persona. Hecho, según AutoCAD.",
                      "No lo he comprobado"):
            self.assertIn(trozo, dicho)
        self.assertRegex(dicho, r"\d\d/\d\d/20\d\d a las \d\d:\d\d")
        f = self.una()
        self.assertEqual((f.op.estado, f.op.veredicto.como, f.op.ultimo.sabido, f.op.aprobada), ("completada", "segun_el_programa", op.RESPONDIDO, ""))
        self.assertEqual(f.op.contenido["alcance"]["objetos"], 1)
        self.assertEqual([(de, a) for _n, _c, de, a, _x in almacen.eventos(f.op.id)],
                         [("propuesta", "esperando"), ("esperando", "lista"), ("lista", "reclamada"), ("reclamada", "enviando"), ("enviando", "verificando"), ("verificando", "completada")])

    def test_it_is_written_down_before_autocad_is_called(self):
        visto = []
        self.acad.entre = lambda h: h == "dwg_batch_execute" and visto.append(self.una().op.estado)
        self.aprueba(**LIMPIA)
        self.assertEqual(visto, ["enviando"])

    def test_if_it_cannot_be_written_down_the_drawing_is_not_touched(self):
        propuesta = plano.propone(LIMPIA)
        with mal(), self.assertRaises(Fallo) as f:
            plano.hace(LIMPIA, propuesta)
        self.assertEqual(f.exception.code, "PLANO_SIN_ANOTAR")
        self.assertIn("No he tocado el plano", str(f.exception))
        self.assertEqual(self.acad.mandado, [])
        # y si falla justo en el «voy a enviar», tampoco
        with mock.patch.object(historial.Apunte, "envia", side_effect=Fallo("x", "ALMACEN_DISCO", 500)), self.assertRaises(Fallo) as f:
            plano.hace(LIMPIA, plano.propone(LIMPIA))
        self.assertEqual((f.exception.code, self.acad.mandado), ("PLANO_SIN_ANOTAR", []))
        self.assertIn("No se hizo", historial.cuenta({}))

    def test_looking_and_proposing_still_work_without_the_history(self):
        with mal():
            self.assertIn("7 objetos", plano.hace({}))
            self.assertIn("GAS", plano.propone(LIMPIA).detalle)

    def test_done_but_not_written_down_says_both_things(self):
        propuesta = plano.propone(LIMPIA)
        with mock.patch.object(historial.Apunte, "_cierra", return_value=False):
            dicho = plano.hace(LIMPIA, propuesta)
        self.assertIn("Hecho en AutoCAD", dicho)
        self.assertIn("no lo he podido anotar", dicho)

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
        self.falla(ficha("BATCH_ROLLED_BACK: step 1 failed; transaction rolled back."))
        self.assertIn("Falló a la mitad y AutoCAD lo deshizo entero.", historial.cuenta({"cuantos": 1}))

    def test_no_answer_is_said_as_not_known(self):
        """Se midio en su PC: a los 30 segundos el conector deja de esperar y AutoCAD termina el cambio."""
        exc = self.falla_sin_respuesta()
        self.assertEqual(exc.code, "PLANO_SIN_SABER")
        self.assertIn("NO SÉ si el cambio se ha hecho", str(exc))
        self.assertIn("No lo repitas", str(exc))
        self.assertIn("no sé si se hizo", exc.claro)
        self.assertIn("NO SÉ SI SE HIZO: AutoCAD no contestó.", historial.cuenta({}))
        self.assertEqual((self.una().op.estado, op.se_puede_proponer(self.una().op)), ("incierta", op.NO))

    def falla_sin_respuesta(self):
        real = self.acad.dwg_batch_execute

        def tarde(d):
            real(d)
            raise ficha("plugin read timeout; host work may still be running. Inspect its outcome before retrying writes.")
        propuesta = plano.propone(LIMPIA)
        with mock.patch.object(self.acad, "dwg_batch_execute", side_effect=tarde, create=True), self.assertRaises(Fallo) as visto:
            plano.hace(LIMPIA, propuesta)
        return visto.exception

    def test_the_next_card_on_that_drawing_warns_of_it(self):
        self.falla_sin_respuesta()
        otra = {"pasos": [{"que": "escalar", "de": "m", "a": "mm"}]}
        tarjeta = permiso.claro("plano_autocad", otra, plano.propone(otra))
        self.assertIn("No sé si se hizo mi cambio anterior en este dibujo («Limpiar el plano»", tarjeta["ojo"][0])
        self.acad.abre("d2", "Otra.dwg", PLANTA)
        with self.assertRaises(Fallo):
            programas._confirma_dibujo()
        self.assertNotIn("cambio anterior", " ".join(permiso.claro("plano_autocad", otra, plano.propone(otra)).get("ojo") or []))

    def test_stopping_liv_in_the_middle_is_not_known_either(self):
        self.falla(KeyboardInterrupt(), antes=False)
        self.assertEqual((self.una().op.estado, self.una().op.ultimo.codigo), ("incierta", "KeyboardInterrupt"))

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


class CorteTests(unittest.TestCase):
    """LIV se cierra de golpe, de verdad: otro proceso que se mata a si mismo."""
    def setUp(self):
        casa_de_prueba(self)

    def corta(self, tras):
        guion = f"""
import os, sys
from pathlib import Path
from nucleo import lugar, historial
lugar.OPERACIONES = Path(sys.argv[1])
a = historial.Apunte({{"pid": 7, "id": "d1"}}, "plano_autocad", [], [{{"cmd": "erase_entities", "params": {{"handles": ["A"]}}}}], {{"dibujo": "Planta.dwg", "que": "Limpiar el plano"}})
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
        self.assertIn("cambio anterior", historial.dudoso({"pid": 7, "id": "d1"}))
        self.assertEqual(almacen.eventos(almacen.lista(1)[0].op.id)[-1][3], "enviando", "mirar no escribe nada")


class AlmacenTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def apunta(self, cual="d1"):
        return historial.Apunte({"pid": 7, "id": cual}, "plano_autocad", [], [], {"dibujo": "Planta.dwg", "que": "Centrar el plano"})

    def test_without_a_base_reading_makes_none(self):
        self.assertEqual((almacen.lista(), almacen.eventos("x"), lugar.OPERACIONES.exists()), ([], [], False))

    def test_what_comes_back_is_what_went_in(self):
        a = self.apunta()
        a.envia()
        a.responde()
        self.assertEqual(almacen.lista(1)[0].op, a.op)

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

    def test_a_broken_base_is_set_aside_and_a_new_one_starts(self):
        self.apunta()
        entera = lugar.OPERACIONES.read_bytes()
        for roto in (b"no soy una base" * 500, entera[:4096] + b"\xff" * (len(entera) - 4096)):
            with self.subTest(roto=roto[:10]):
                for vieja in lugar.DANADOS.glob("*.db"):
                    vieja.unlink()
                lugar.OPERACIONES.write_bytes(roto)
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
                  en("fallida", op.SIN_RESPUESTA, veredicto=op.dictamina(op.SIN_RESPUESTA, op.SIN_CAMBIOS)), en("fallida", op.RECHAZADO, "DOCUMENT_CHANGED"), en("fallida", op.RECHAZADO, "RARO"),
                  en("incierta", op.SIN_RESPUESTA, "READ_TIMEOUT"), en("resuelta_por_ti", declarado="se_hizo"), en("cancelada"), en("enviando"), en("esperando")]
        self.assertTrue(all(dichos))
        self.assertEqual(len(set(dichos)), len(dichos))
        self.assertEqual(set(op.ESTADOS) - {"completada", "parcial", "fallida", "incierta", "resuelta_por_ti", "cancelada", "enviando", "esperando", "reclamada", "verificando", "lista", "propuesta"}, set())
        self.assertNotIn("RARO", " ".join(dichos))


del Acad, ConPlano        # sus pruebas no se repiten aqui

if __name__ == "__main__":
    unittest.main()
