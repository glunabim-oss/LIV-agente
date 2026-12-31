"""Las boletas de honorarios de punta a punta, con el SII de practica: ningun duplicado, ninguna atribucion por parecido, y nada dado por hecho sin que conste."""
import datetime as dt
import json
import re
import socket
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from nucleo import (almacen, averias, boletas, boletas_cobros as cobros, boletas_f29 as f29, boletas_vista as vista, control, copia, ejecuta_boleta as ejecuta, en_nube, encargos, gemela, historial, honorarios as h,
                    lugar, pagado, permiso, proyectos, sii_conector as sii, sii_externo, sii_simulado)
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba

HOY = dt.date(2026, 12, 20)
CABEZA = "N°\tFecha\tFecha emisión\tEstado\tRUT\tNombre\tBrutos\tRet. Emisor\tRet. Receptor\tLíquido\tFecha anulación"


def fila(folio, dia="05/12/2026", estado="VIG", rut="11.111.111-1", nombre="Acme", bruto=1_000_000, quien=h.RECEPTOR, anulada=""):
    t = h.importes(bruto, quien, h.fecha(dia))
    return "\t".join(map(str, (folio, dia, dia, estado, rut, nombre, bruto, t.ppm, t.ret_receptor, t.liquido, anulada)))


def hoja(*filas):
    return "\n".join([CABEZA, *filas]).encode()


class Caso(unittest.TestCase):
    def setUp(self):
        self.casa = casa_de_prueba(self)
        self.el_dia(HOY)
        boletas._LEIDOS.clear()
        vista._HOJAS.clear()
        # Pase lo que pase en estas pruebas, nada llama a nadie.
        for que in ("create_connection", "getaddrinfo"):
            p = mock.patch.object(socket, que, side_effect=AssertionError("esto no debe salir a internet"))
            p.start()
            self.addCleanup(p.stop)
        boletas.pon_rut("12.345.678-5")

    def el_dia(self, dia):
        p = mock.patch.object(h, "hoy", return_value=dia)
        p.start()
        self.addCleanup(p.stop)

    def falla(self, codigo, trabajo, *a, **k):
        with self.assertRaises(Fallo) as mal:
            trabajo(*a, **k)
        self.assertEqual(mal.exception.code, codigo, str(mal.exception))
        return str(mal.exception)

    def importa(self, *filas, mes="2026-12"):
        return boletas.importa(boletas.lee_informe(hoja(*filas), "informe.txt")["clave"], mes)

    def todas(self):
        return boletas._todo()["boletas"]

    def una(self, folio):
        return next(b for b in self.todas() if b["folio"] == folio)

    def prepara(self, **mas):
        return boletas.prepara({"rut": "11.111.111-1", "nombre": "Acme", "glosa": "Proyecto de climatización", "bruto": 1_000_000, "modalidad": h.RECEPTOR, "fecha": "2026-12-18", **mas})

    def practica(self):
        vista.desde_ventana({"que": "practica", "si": True})

    def propone(self, b, **mas):
        return ejecuta.propone({"boleta": b["id"], **mas})


# ───── El registro ─────

class ImportarTests(Caso):
    def test_the_same_report_twice_changes_nothing(self):
        self.assertEqual(self.importa(fila(41), fila(42, quien=h.EMISOR))["nuevas"], 2)
        antes = json.dumps(self.todas())
        otra = self.importa(fila(41), fila(42, quien=h.EMISOR))
        self.assertEqual((otra["nuevas"], otra["cambian"], otra["iguales"]), (0, 0, 2))
        self.assertEqual(json.dumps(self.todas()), antes)
        self.assertEqual(len(boletas._todo()["meses"]["2026-12"]["informes"]), 1)

    def test_a_cancelled_one_keeps_its_story_and_an_old_report_does_not_revive_it(self):
        self.importa(fila(41))
        self.importa(fila(41, estado="ANUL", anulada="09/12/2026"))
        b = self.una(41)
        self.assertEqual((b["estado"], b["anulada"], len(b["historia"])), ("anulada", "2026-12-09", 2))
        self.assertEqual(b["historia"][1]["antes"]["estado"], "vigente")
        visto = boletas.lee_informe(hoja(fila(41)), "viejo.txt")
        self.assertIn("me consta anulada", visto["chocan"][0])
        boletas.importa(visto["clave"], "2026-12")
        self.assertEqual(self.una(41)["estado"], "anulada")

    def test_looking_at_a_report_saves_nothing_and_it_must_be_mine(self):
        visto = boletas.lee_informe(hoja(fila(41)), "i.txt")
        self.assertEqual((visto["mes"], visto["nuevas"][0]["bruto"], self.todas()), ("2026-12", "$1.000.000", []))
        self.falla("BOLETA_OTRO_RUT", boletas.lee_informe, b"RUT 11.111.111-1\t\n" + hoja(fila(41)), "i.txt")
        self.falla("BOLETA_INFORME", boletas.importa, "otra", "2026-12")
        self.falla("BOLETA_PERIODO", boletas.importa, visto["clave"], "2026-11")

    def test_the_report_confirms_and_corrects_what_was_typed(self):
        boletas.apunta({"folio": 41, "rut": "11111111-1", "nombre": "Acme", "bruto": "1.000.000", "modalidad": h.RECEPTOR, "fecha": "05/12/2026"})
        self.assertFalse(self.una(41)["oficial"])
        self.falla("BOLETA_REPETIDA", boletas.apunta, {"folio": "41", "rut": "11111111-1", "nombre": "Acme", "bruto": 1, "modalidad": h.RECEPTOR, "fecha": "05/12/2026"})
        visto = boletas.lee_informe(hoja(fila(41, bruto=1_100_000)), "i.txt")
        self.assertIn("el bruto: $1.000.000 → $1.100.000", visto["cambian"][0]["que"])
        boletas.importa(visto["clave"], "2026-12")
        b = self.una(41)
        self.assertEqual((b["oficial"], b["bruto"], b["historia"][-1]["antes"]["bruto"], len(self.todas())), (True, 1_100_000, 1_000_000, 1))

    def test_a_mistyped_number_lets_go_of_what_was_not_its_own(self):
        p = self.prepara()
        boletas.apunta({"folio": 41, "preparada": p["id"]})
        self.importa(fila(41, rut="22.222.222-2", nombre="Hidrotec", bruto=300_000))
        b, p = self.una(41), boletas._todo()["borradores"][0]
        self.assertEqual((b["nombre"], b["de"], p["estado"], p["boleta"]), ("Hidrotec", "", boletas.PREPARADA, ""))
        self.assertIn("«Acme»", b["ojo"][0])

    def test_looking_alike_is_not_being_the_same(self):
        p = self.prepara()
        self.importa(fila(41, "17/12/2026"), fila(42, "19/12/2026"))
        todo = boletas._todo()
        self.assertEqual([b["folio"] for b in boletas.candidatas(todo)[p["id"]]], [41, 42])
        self.assertEqual((todo["borradores"][0]["estado"], [b["de"] for b in todo["boletas"]]), (boletas.PREPARADA, ["", ""]))
        boletas.es_esta(p["id"], self.una(42)["id"])
        self.assertEqual((self.una(42)["glosa"], self.una(41)["de"], boletas._todo()["borradores"][0]["estado"]), ("Proyecto de climatización", "", boletas.EMITIDA))
        self.falla("BOLETA_TARDE", boletas.es_esta, p["id"], self.una(41)["id"])

    def test_an_extra_withholding_is_kept_as_the_sii_says_it(self):
        rara = "\t".join(("41", "05/12/2026", "", "VIG", "11.111.111-1", "Acme", "1000000", "0", "182500", "817500", ""))
        visto = boletas.lee_informe(hoja(rara), "i.txt")
        self.assertIn("préstamo solidario", visto["avisos"][0])
        boletas.importa(visto["clave"], "2026-12")
        self.assertEqual(self.una(41)["ret_receptor"], 182_500)

    def test_originals_are_kept_whole_and_noticed_if_changed(self):
        self.importa(fila(41))
        doc = boletas._todo()["meses"]["2026-12"]["informes"][0]["doc"]
        self.assertEqual(boletas.lee_doc(doc["archivo"]), hoja(fila(41)))
        (lugar.BOLETAS_DOCS / doc["archivo"]).write_bytes(b"otra cosa")
        self.falla("BOLETA_DOC_CAMBIADO", boletas.lee_doc, doc["archivo"])
        for malo in ("../boletas.json", "d_x.pdf", ""):
            self.falla("BOLETA_DOC", boletas.lee_doc, malo)
        self.falla("BOLETA_DOC", boletas.guarda_doc, b"MZ", "factura.exe")


class VentanaTests(Caso):
    def test_the_window_finds_everything_it_reads(self):
        """Lo que `ui/boletas.js` lee de cada cosa esta en lo que manda el PC: un campo que falte se ve como «undefined», o decide mal."""
        self.practica()
        fuente = (Path(sii_externo.__file__).parent.parent / "ui" / "boletas.js").read_text(encoding="utf-8")
        visto = boletas.lee_informe(hoja(fila(41), fila(42, quien=h.EMISOR)), "i.txt")
        boletas.importa(visto["clave"], "2026-12")
        cobros.apunta(self.una(41)["id"], {"monto": 1000})
        b = self.prepara()
        sii_simulado.falla("corte_despues")
        self.falla("BOLETA_DUDA", ejecuta.hace, self.propone(b))
        p = vista.panel("2026-12")
        funcion = lambda n: re.search(rf"^(?:async )?function {n}\(.*?^}}", fuente, re.M | re.S)[0]        # noqa: E731
        for nombre, letra, dato in (("el_informe", "i", visto), ("duda", "d", p["dudas"][0]), ("preparada", "b", p["preparadas"][0]), ("fila", "b", p["boletas"][0]), ("la_boleta", "b", p["boletas"][0]),
                                    ("la_preparada", "b", p["preparadas"][0]), ("el_mes", "p", p), ("el_mes", "m", p["del_mes"]), ("siempre", "p", p), ("el_resumen", "l", p["libro"]), ("el_resumen", "m", p["libro"]["meses"][0]),
                                    ("el_libro", "l", p["libro"]), ("el_libro", "b", p["libro"]["filas"][0]), ("por_cobrar", "c", p["libro"]["cobrar"]), ("por_cobrar", "x", p["libro"]["cobrar"]["clientes"][0]),
                                    ("por_cobrar", "b", p["libro"]["cobrar"]["clientes"][0]["boletas"][0]), ("los_clientes", "l", p["libro"]), ("los_clientes", "c", p["libro"]["clientes"][0]), ("lo_que_toca", "x", p["libro"]["toca"][0]), ("del_mes", "m", p["del_mes"]), ("los_ajustes", "c", p["conector"]), ("los_ajustes", "p", p)):
            usa = set(re.findall(rf"\b{letra}\.([a-z_0-9]+)\b(?!\()", funcion(nombre)))
            self.assertTrue(usa, nombre)
            self.assertLessEqual(usa, set(dato), f"{nombre}: {usa - set(dato)}")


class GuardarTests(Caso):
    def test_a_damaged_file_is_not_an_empty_one(self):
        self.importa(fila(41))
        lugar.BOLETAS.write_text("{roto", encoding="utf-8")
        self.falla("DATOS_DANADOS", vista.panel)
        self.falla("DATOS_DANADOS", vista.consulta, {})
        self.falla("DATOS_DANADOS", self.prepara)
        self.assertEqual(lugar.BOLETAS.read_text(encoding="utf-8"), "{roto")
        lugar.resuelto("BOLETAS")

    def test_a_newer_file_is_not_touched_and_what_is_not_understood_is_kept(self):
        self.importa(fila(41))
        d = json.loads(lugar.BOLETAS.read_text(encoding="utf-8"))
        d["boletas"].append({"id": "b_rara", "folio": "x"})
        lugar.BOLETAS.write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(vista.panel()["raros"], 1)
        self.prepara()
        self.assertEqual(json.loads(lugar.BOLETAS.read_text(encoding="utf-8"))["raros"][0]["dato"]["id"], "b_rara")
        self.assertIn("no entiendo", " ".join(f29.mes(boletas._todo(), "2026-12")["faltan"]))
        d["version"] = 2
        lugar.BOLETAS.write_text(json.dumps(d), encoding="utf-8")
        self.falla("BOLETA_VERSION", self.prepara)
        self.assertEqual(json.loads(lugar.BOLETAS.read_text(encoding="utf-8")), d)

    def test_a_previous_liv_opens_as_ever_and_the_new_data_is_backed_up(self):
        lugar.BOLETAS.unlink()
        self.assertEqual(vista.panel()["boletas"], [], "sin el archivo, como quien viene de la version anterior")
        self.assertFalse(lugar.BOLETAS.exists(), "mirar no crea nada")
        self.assertIn("BOLETAS", copia.ENTRAN)
        self.assertIn("BOLETAS_DOCS", copia.CARPETAS)
        self.assertNotIn("BOLETAS", gemela.COMPARTE, "de momento no salen de este PC")
        for h_ in ("boletas", "preparar_boleta", "emitir_boleta"):
            self.assertNotIn(h_, encargos.PUEDE)
            self.assertNotIn(h_, en_nube.HERRAMIENTAS)
        self.assertNotIn("boletas", en_nube.RUTAS)

    def test_the_disk_failing_changes_nothing(self):
        with mock.patch.object(lugar, "guarda", side_effect=OSError("lleno")):
            self.falla("BOLETA_DISCO", self.prepara)
        self.assertEqual(boletas._todo()["borradores"], [])

    def test_the_id_is_checked_and_not_swapped(self):
        self.importa(fila(41))
        self.falla("BOLETA_OTRO_RUT", boletas.pon_rut, "11.111.111-1")
        self.assertEqual(boletas.pon_rut("12345678-5"), "12345678-5")


# ───── Preparar y aprobar ─────

class PrepararTests(Caso):
    def test_who_pays_the_tax_is_asked_never_assumed(self):
        self.assertIn("No lo supongo", self.falla("BOLETA_QUIEN", self.prepara, modalidad=None))
        self.falla("BOLETA_SIN_TASA", self.prepara, fecha="2031-01-01")
        b = self.prepara(bruto=None, liquido=847_500)
        self.assertEqual(b["bruto"], 1_000_000)

    def test_who_paid_before_is_known_unless_two_share_the_name(self):
        self.prepara()
        b = boletas.prepara({"nombre": "acme", "glosa": "Otra", "bruto": 500_000, "modalidad": h.EMISOR})
        self.assertEqual((b["receptor"]["rut"], b["fecha"]), ("11111111-1", "2026-12-20"))
        self.prepara(rut="22.222.222-2")
        self.falla("BOLETA_RUT", boletas.prepara, {"nombre": "Acme", "glosa": "Otra", "bruto": 1, "modalidad": h.EMISOR})

    def test_the_sheet_says_everything_and_that_it_is_practice(self):
        self.practica()
        p = self.propone(self.prepara())
        for dice in ("PRÁCTICA", "Quien paga: Acme", "Su RUT: 11.111.111-1", "Bruto: $1.000.000", "Retención (15,25 %): $152.500", "Te tienen que pagar: $847.500", "Mes del impuesto: diciembre de 2026"):
            self.assertIn(dice, p.detalle)
        claro = permiso.claro("emitir_boleta", {}, p)
        self.assertEqual((claro["que"], claro["si"]), ("Practicar una boleta", "Sí, practicar"))
        p = self.propone(self.prepara(modalidad=h.EMISOR, fecha="2027-01-02"))
        self.assertIn("Pago provisional tuyo (16 %): $160.000", p.detalle)

    def test_nothing_is_issued_without_the_click(self):
        self.practica()
        b = self.prepara()
        self.falla("BOLETA_PERMISO", ejecuta.usa, {"boleta": b["id"]})
        self.assertEqual(sii_simulado._todo()["boletas"], [])

    def test_any_change_after_seeing_it_voids_the_approval(self):
        self.practica()
        for cambio in ({"bruto": 1_000_001}, {"fecha": "2026-12-19"}, {"modalidad": h.EMISOR}, {"glosa": "Otra cosa"}, {"nombre": "Acme SpA"}, {"rut": "22.222.222-2"}):
            with self.subTest(cambio=cambio):
                b = self.prepara()
                p = self.propone(b)
                boletas.prepara(cambio, b["id"])
                self.falla("BOLETA_CAMBIADA", ejecuta.hace, p)
        self.assertEqual(sii_simulado._todo()["boletas"], [])
        self.assertEqual(almacen.lista(20), [])


class EmitirTests(Caso):
    def setUp(self):
        super().setUp()
        self.practica()

    def test_one_click_one_invoice_checked_afterwards(self):
        b = self.prepara()
        dicho = ejecuta.hace(self.propone(b))
        self.assertIn("n.º 900001 del SII de práctica. No es real. Lo he comprobado", dicho["dice"])
        self.assertEqual([(f.op.estado, f.op.destino.split(":")[0]) for f in almacen.lista(5)], [("completada", "sii_prueba")])
        suya = self.una(900001)
        self.assertTrue(suya["prueba"])
        self.assertEqual(f29.mes(boletas._todo(), "2026-12")["suma"]["boletas"], 0, "la de practica no cuenta")
        self.assertEqual(boletas._todo()["borradores"][0]["estado"], boletas.PREPARADA, "la de verdad sigue por emitir")
        self.assertIn("sii", ejecuta.CONECTORES)

    def test_the_same_approval_twice_or_a_second_one_for_the_same_invoice(self):
        b = self.prepara()
        uno, otro = self.propone(b), self.propone(b)
        ejecuta.hace(uno)
        for p in (uno, otro):
            self.falla("BOLETA_YA_EMITIDA", ejecuta.hace, p)
        self.falla("BOLETA_YA_EMITIDA", self.propone, b)
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)

    def test_the_window_sheet_is_spent_by_the_first_click(self):
        b = self.prepara()
        hoja_ = vista.desde_ventana({"que": "revisa", "boleta": b["id"], "accion": "emitir"})["hoja"]
        self.assertFalse(hoja_["real"])
        vista.desde_ventana({"que": "aprueba", "huella": hoja_["huella"]})
        self.falla("BOLETA_HOJA", vista.desde_ventana, {"que": "aprueba", "huella": hoja_["huella"]})
        self.falla("BOLETA_HOJA", vista.desde_ventana, {"que": "aprueba", "huella": "inventada"})
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)

    def test_eight_at_once_issue_one(self):
        b = self.prepara()
        propuestas, salen, barrera = [self.propone(b) for _ in range(8)], [], threading.Barrier(8)

        marca = boletas.marca_en_curso            # con el disco lento, dos clics se pisaban: no salia ninguna, y uno decia que ya estaba emitida
        parche = mock.patch.object(boletas, "marca_en_curso", lambda *a: (time.sleep(.05), marca(*a), time.sleep(.05))[1])
        parche.start()
        self.addCleanup(parche.stop)

        def uno(p):
            barrera.wait(20)
            try:
                salen.append(ejecuta.hace(p)["dice"])
            except Fallo as fallo:
                salen.append(fallo.code)
        hilos = [threading.Thread(target=uno, args=(p,)) for p in propuestas]
        [t.start() for t in hilos]
        [t.join(60) for t in hilos]
        self.assertEqual(len(salen), 8)
        self.assertEqual(sum("900001" in s for s in salen), 1, salen)
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)
        self.assertNotIn("en_curso", boletas._todo()["borradores"][0])

    def test_catching_up_does_not_undo_one_that_is_starting_right_now(self):
        b, de_verdad, vez = self.prepara()["id"], almacen.lista, []

        def lista(*a, **k):
            filas = de_verdad(*a, **k)
            if not vez:                           # empieza otra justo despues de leer el historial
                vez.append(1)
                todo = boletas._todo()
                boletas.marca_en_curso(b, "op-de-ahora", boletas.sello(todo, boletas.borrador(todo, b)), True)
            return filas
        with mock.patch.object(almacen, "lista", lista):
            ejecuta.al_dia()
        suya = boletas.borrador(boletas._todo(), b)
        self.assertEqual(suya["en_curso"], "op-de-ahora")
        self.assertNotIn("No se emitió", json.dumps(suya["historia"], ensure_ascii=False))
        otra = self.falla("BOLETA_EN_MARCHA", boletas.marca_en_curso, b, "op-otra", boletas.sello(boletas._todo(), suya), True)
        self.assertNotIn("ya está emitida", otra)

    def test_a_cut_after_issuing_is_not_repeated_nor_attributed(self):
        b = self.prepara()
        sii_simulado.falla("corte_despues")
        dice = self.falla("BOLETA_DUDA", ejecuta.hace, self.propone(b))
        self.assertIn("di si es esa", dice)
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)
        self.assertEqual(self.todas(), [], "no se da por suya aunque sea igual")
        duda = ejecuta.dudas()[0]
        self.assertEqual(([p["folio"] for p in duda["parecidas"]], duda["practica"]), ([900001], True))
        # Hasta aclararlo no sale ninguna otra, ni esta ni de otro.
        self.falla("BOLETA_SIN_ACLARAR", self.propone, self.prepara(nombre="Hidrotec", rut="22.222.222-2"))
        self.falla("BOLETA_EN_CURSO", boletas.prepara, {"bruto": 5}, b["id"])
        self.falla("BOLETA_TARDE", boletas.descarta, b["id"])
        self.falla("BOLETA_DUDA", ejecuta.comprueba, duda["id"])
        self.falla("BOLETA_NADA", ejecuta.es_la, duda["id"], 7)
        self.assertIn("900001", ejecuta.es_la(duda["id"], 900001))
        self.assertEqual((ejecuta.dudas(), self.una(900001)["de"]), ([], b["id"]))
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)

    def test_a_cut_without_issuing_is_the_persons_call_and_then_it_can_go_again(self):
        b = self.prepara()
        sii_simulado.falla("corte_antes")
        self.assertIn("aún podría aparecer", self.falla("BOLETA_DUDA", ejecuta.hace, self.propone(b)))
        vista.desde_ventana({"que": "no_salio", "id": ejecuta.dudas()[0]["id"]})
        self.assertNotIn("en_curso", boletas._todo()["borradores"][0])
        ejecuta.hace(self.propone(b))
        self.assertEqual([x["folio"] for x in sii_simulado._todo()["boletas"]], [900001])

    def test_saying_it_was_issued_without_knowing_which_never_issues_it_again(self):
        from nucleo import declara
        b = self.prepara()
        sii_simulado.falla("corte_antes")
        self.falla("BOLETA_DUDA", ejecuta.hace, self.propone(b))
        declara.cierra(control.busca(ejecuta.dudas()[0]["id"]), "se_hizo")
        ejecuta.al_dia()
        self.assertTrue(boletas._todo()["borradores"][0]["dicha"])
        self.falla("BOLETA_YA_EMITIDA", self.propone, b)

    def test_what_is_known_not_to_have_gone_can_be_tried_again(self):
        for como, dice in (("cupo", "cupo"), ("clave", "credencial")):
            with self.subTest(como=como):
                b = self.prepara()
                sii_simulado.falla(como)
                self.assertIn(dice, self.falla(sii_simulado and {"cupo": "SII_LIMITE", "clave": "SII_CREDENCIAL"}[como], ejecuta.hace, self.propone(b)))
                self.assertEqual((ejecuta.dudas(), "en_curso" in boletas.borrador(boletas._todo(), b["id"])), ([], False))
                self.assertIn(dice, vista._conector(boletas._todo())["fallo"])
                ejecuta.hace(self.propone(b))

    def test_an_odd_answer_or_a_server_error_leave_the_doubt(self):
        for como in ("raro", "caido"):
            b = self.prepara()
            sii_simulado.falla(como)
            self.falla("BOLETA_DUDA", ejecuta.hace, self.propone(b))
            vista.desde_ventana({"que": "no_salio", "id": ejecuta.dudas()[0]["id"]})

    def test_if_what_there_was_cannot_be_read_first_nothing_is_sent(self):
        b = self.prepara()
        with mock.patch.object(sii_simulado.Simulado, "lista", side_effect=sii.fallo("SII_CORTE")):
            self.falla("SII_CORTE", ejecuta.hace, self.propone(b))
        self.assertEqual((sii_simulado._todo()["boletas"], ejecuta.dudas()), ([], []))
        self.assertNotIn("en_curso", boletas._todo()["borradores"][0])

    def test_closing_liv_halfway_leaves_it_uncertain_and_sends_nothing_on_opening(self):
        b = self.prepara()
        with mock.patch.object(control.Apunte, "responde", side_effect=RuntimeError("se fue la luz")), self.assertRaises(RuntimeError):
            ejecuta.hace(self.propone(b))
        self.assertEqual(almacen.lista(1)[0].op.estado, "enviando")
        with mock.patch.object(almacen, "ARRANQUE", "otra vez"):
            panel = vista.panel()
            self.assertEqual((len(panel["dudas"]), panel["preparadas"][0]["en_curso"]), (1, True))
            self.assertEqual(len(sii_simulado._todo()["boletas"]), 1, "abrir no manda nada")
            self.falla("BOLETA_DUDA", ejecuta.comprueba, panel["dudas"][0]["id"])
            ejecuta.es_la(panel["dudas"][0]["id"], 900001)
            self.assertEqual(vista.panel()["dudas"], [])

    def test_the_history_failing_after_sending_does_not_say_it_was_not_issued(self):
        b = self.prepara()
        with mock.patch.object(control.Apunte, "responde", side_effect=Fallo("El disco está lleno.", "PLANO_HISTORIAL", 507)), self.assertRaises(Fallo):
            ejecuta.hace(self.propone(b))
        self.assertIn("en_curso", boletas._todo()["borradores"][0])
        self.assertNotIn("No se emitió", json.dumps(boletas._todo(), ensure_ascii=False))
        with self.assertRaises(Fallo):
            ejecuta.hace(self.propone(b))
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)

    def test_closing_before_sending_frees_it(self):
        b = self.prepara()
        with mock.patch.object(control.Apunte, "envia", side_effect=KeyboardInterrupt), mock.patch.object(control.Apunte, "no_sale"), mock.patch.object(boletas, "no_salio"), self.assertRaises(KeyboardInterrupt):
            ejecuta.hace(self.propone(b))
        self.assertIn("en_curso", boletas._todo()["borradores"][0])
        with mock.patch.object(almacen, "ARRANQUE", "otra vez"):
            self.assertFalse(vista.panel()["preparadas"][0]["en_curso"])
            ejecuta.hace(self.propone(b))
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)

    def test_issued_but_not_written_down_is_recovered_from_the_history(self):
        b = self.prepara()
        with mock.patch.object(boletas, "nace", side_effect=Fallo("El disco está lleno.", "BOLETA_DISCO", 507)):
            self.assertIn("lo vuelvo a intentar yo", ejecuta.hace(self.propone(b))["dice"])
        self.assertEqual(self.todas(), [])
        ejecuta.al_dia()
        self.assertEqual([x["folio"] for x in self.todas()], [900001])
        ejecuta.al_dia()
        self.assertEqual(len(self.todas()), 1)

    def test_cancelling_too_is_once_and_with_its_reason(self):
        b = self.prepara()
        nacida = ejecuta.hace(self.propone(b))["boleta"]
        self.falla("BOLETA_CAUSA", ejecuta.propone, {"que": "anular", "boleta": nacida})
        p = ejecuta.propone({"que": "anular", "boleta": nacida, "causa": 3})
        self.assertIn("Error al escribirla", p.detalle)
        sii_simulado.falla("corte_despues")
        self.assertIn("Anulada", ejecuta.hace(p)["dice"], "en el listado consta: eso si lo prueba")
        self.assertEqual(self.una(900001)["estado"], "anulada")
        self.falla("BOLETA_CAMBIADA", ejecuta.hace, p)
        self.falla("BOLETA_YA_ANULADA", ejecuta.propone, {"que": "anular", "boleta": nacida, "causa": 3})

    def test_a_late_cancellation_waits_for_who_pays_and_still_counts(self):
        nacida = ejecuta.hace(self.propone(self.prepara()))["boleta"]
        self.el_dia(dt.date(2027, 1, 15))
        p = ejecuta.propone({"que": "anular", "boleta": nacida, "causa": 1})
        self.assertIn("se sigue declarando", p.detalle)
        self.assertIn("Falta que la confirme", ejecuta.hace(p)["dice"])
        self.assertEqual(self.una(900001)["estado"], "anulacion_pendiente")
        self.el_dia(dt.date(2027, 3, 2))
        otra = ejecuta.hace(self.propone(self.prepara(glosa="Otra")))["boleta"]
        self.falla("BOLETA_FUERA_DE_PLAZO", ejecuta.propone, {"que": "anular", "boleta": otra, "causa": 1})

    def test_the_records_carry_the_operation_and_nothing_private(self):
        b = self.prepara()
        sii_simulado.falla("clave")
        self.falla("SII_CREDENCIAL", ejecuta.hace, self.propone(b))
        try:
            raise sii.fallo("SII_CAIDO")
        except Fallo as exc:
            averias.apunta(exc, "boletas", "SII_CAIDO")
        actos = lugar.ACTOS.read_text(encoding="utf-8")
        self.assertIn(almacen.lista(1)[0].op.id, actos)
        self.assertIn('"accion": "emitir"', actos)
        for texto in (actos, averias.informe()):
            for privado in ("11111111", "11.111.111", "12345678", "Acme", "1000000", "1.000.000", "climatización"):
                self.assertNotIn(privado, texto)
        c = vista._conector(boletas._todo())
        self.assertTrue(c["consultado"] and "credencial" in c["fallo"])

    def test_it_shows_in_the_history_in_its_own_words(self):
        sii_simulado.falla("corte_antes")
        self.falla("BOLETA_DUDA", ejecuta.hace, self.propone(self.prepara()))
        x = historial.por_aclarar()[0]
        self.assertEqual((x["programa"], x["cosa"]), ("El SII de práctica", "boleta"))
        self.assertIn("NO SÉ SI SE HIZO: El SII de práctica no contestó", x["dice"])


# ───── El de fuera, apagado ─────

class ExternoTests(Caso):
    def test_it_is_off_and_cannot_call_anyone(self):
        c = sii_externo.Externo()
        self.assertFalse(sii_externo.ENCENDIDO)
        self.assertEqual(len(c.falta()), 4)
        b = self.prepara()
        self.falla("SII_APAGADO", self.propone, b)
        for trabajo in (lambda: c.lista("2026-12"), lambda: c.emite(b, "x"), lambda: c.anula(1, "2026-12", 1, "x")):
            self.falla("SII_APAGADO", trabajo)
        # Aunque alguien cambie el interruptor, no hay codigo que llame.
        with mock.patch.object(sii_externo, "ENCENDIDO", True):
            self.falla("SII_APAGADO", ejecuta.hace, self.propone(b))
        self.assertNotIn("en_curso", boletas._todo()["borradores"][0])
        fuente = Path(sii_externo.__file__).read_text(encoding="utf-8")
        for red in ("urllib", "http.client", "socket", "requests", "import red"):
            self.assertNotIn(red, fuente)

    def test_nobody_offers_to_file_the_f29(self):
        for c in ejecuta.CONECTORES.values():
            self.assertFalse(c.sabe.f29_presenta or c.sabe.f29_prepara)
        self.falla("SII_NO_SABE", sii.exige, sii_simulado.Simulado(), "f29_presenta")

    def test_what_it_would_send(self):
        b = self.prepara(direccion="Calle 1", comuna="Talca", region="7")
        d = sii_externo.pedido_de_emision(b)
        self.assertEqual((d["Retencion"], d["FechaEmision"], d["Detalles"][0]["Valor"], d["Receptor"]["Region"]), (1, "18-12-2026", 1_000_000, 7))
        self.assertNotIn("Password", json.dumps(d))
        self.falla("SII_RECHAZADO", sii_externo.pedido_de_emision, self.prepara())

    def test_how_it_reads_what_they_answer(self):
        self.assertEqual([sii_externo.entiende_fallo(n).code for n in (401, 402, 429, 400, 408, 500, 502)],
                         ["SII_CREDENCIAL", "SII_LIMITE", "SII_LIMITE", "SII_RECHAZADO", "SII_CAIDO", "SII_CAIDO", "SII_CAIDO"])
        una = {"encabezado": {"numero": 7, "estado": "ANUL", "fechaBoleta": "2026-12-07T00:00:00"}, "receptor": {"rut": "11111111-1", "razonSocial": "Acme"}, "honorarios": {"brutos": 5000, "retencionEmisor": 0, "retencionReceptor": 763}}
        f = sii_externo.entiende_lista({"cantidadDocumentos": 1, "boletas": [una]})[0]
        self.assertEqual((f["folio"], f["estado"], f["liquido"], f["fecha"]), (7, "anulada", 4237, "2026-12-07"))
        for malo in ({}, None, {"cantidadDocumentos": 2, "boletas": [una]}, {"cantidadDocumentos": 1, "boletas": [{**una, "honorarios": {}}]}):
            self.falla("SII_RARO", sii_externo.entiende_lista, malo)
        self.falla("SII_RARO", sii_externo.entiende_emision, {"folio": "x"}, self.prepara())


# ───── Cobros ─────

class CobrosTests(Caso):
    def setUp(self):
        super().setUp()
        self.importa(fila(41), fila(42, quien=h.EMISOR, bruto=500_000))

    def como(self, folio):
        return cobros.cuenta(self.una(folio))

    def test_issued_is_not_paid_and_a_part_leaves_a_balance(self):
        self.assertEqual((self.como(41)["como"], self.como(41)["falta"]), (cobros.SIN, 847_500))
        i = self.una(41)["id"]
        cobros.apunta(i, {"monto": "400.000", "fecha": "10/12/2026"})
        self.assertEqual((self.como(41)["como"], self.como(41)["falta"]), (cobros.PARTE, 447_500))
        self.falla("COBRO_REPETIDO", cobros.apunta, i, {"monto": 400_000, "fecha": "10/12/2026"})
        cobros.apunta(i, {})
        self.assertEqual(self.como(41)["como"], cobros.ENTERA)
        cobros.quita(i, self.una(41)["cobros"][0]["id"])
        self.assertEqual((self.como(41)["ha"], len(self.una(41)["cobros"])), (447_500, 2), "el quitado sigue escrito")

    def test_the_differences_are_explained(self):
        cobros.apunta(self.una(41)["id"], {"monto": 1_000_000})
        self.assertIn("sin descontar la retención", self.como(41)["ojo"][0])
        cobros.apunta(self.una(42)["id"], {"monto": 423_750})
        self.assertIn("Falta justo el impuesto", self.como(42)["ojo"][0])
        self.importa(fila(41, estado="ANUL", anulada="12/12/2026"))
        self.assertIn("Está anulada y consta cobrado", self.como(41)["ojo"][0])
        self.falla("BOLETA_YA_ANULADA", cobros.apunta, self.una(41)["id"], {"monto": 1})
        self.falla("BOLETA_FECHA", cobros.apunta, self.una(42)["id"], {"monto": 1, "fecha": "2027-01-01"})

    def test_a_registered_payment_is_pointed_at_and_not_spent_twice(self):
        pago = {"uid": "u1", "cobro": "", "cuando": 0, "obra": "", "dice": {"importe": "$ 1.000.000", "moneda": "$", "fecha": "2026-12-11", "quien_paga": "Acme"}, "quien": "Acme", "quedo": pagado.BIEN}
        with mock.patch.object(pagado, "_todo", return_value={"pagos": [pago]}):
            self.assertEqual([p["ref"] for p in vista.panel("2026-12")["boletas"][1]["posibles"]], [])
            cobros.apunta(self.una(41)["id"], {"ref": "u1"})
            c = self.una(41)["cobros"][0]
            self.assertEqual((c["monto"], c["fecha"], c["ref"]), (847_500, "2026-12-11", "u1"))
            self.assertIn("152.500", self.falla("COBRO_REPARTIDO", cobros.apunta, self.una(42)["id"], {"ref": "u1", "monto": 500_000}))
            cobros.apunta(self.una(42)["id"], {"ref": "u1"})
            self.falla("COBRO_REPARTIDO", cobros.apunta, self.una(42)["id"], {"ref": "u1", "monto": 1})
        self.assertIn("ya no está", " ".join(cobros.cuenta(self.una(41), {})["ojo"]))


# ───── El mes ─────

class MesTests(Caso):
    def mes(self, p="2026-12"):
        return f29.mes(boletas._todo(), p)

    def test_only_what_she_pays_goes_to_her_form(self):
        self.importa(fila(41), fila(42, quien=h.EMISOR, bruto=500_000), fila(43, quien=h.EMISOR, bruto=300_000, estado="ANUL", anulada="08/12/2026"))
        s = self.mes()["suma"]
        self.assertEqual((s["bruto"], s["retenido"], s["base"], s["ppm"], s["cobrado"], s["anuladas"]), (1_500_000, 152_500, 500_000, 76_250, 0, 1))
        cobros.apunta(self.una(42)["id"], {"monto": 100_000})
        self.assertEqual((self.mes()["suma"]["ppm"], self.mes()["suma"]["cobrado"]), (76_250, 100_000), "cobrarla en parte no cambia el impuesto")

    def test_the_month_is_complete_only_with_the_report_taken_afterwards(self):
        self.importa(fila(42, quien=h.EMISOR))
        self.assertIn("aún no ha acabado", self.mes()["faltan"][0])
        self.assertIn("descargado después", self.mes()["faltan"][1])
        self.el_dia(dt.date(2027, 1, 4))
        self.importa(fila(42, quien=h.EMISOR), fila(43, "30/12/2026", quien=h.EMISOR))
        v = self.mes()
        self.assertEqual((v["completo"], v["origen"], f29.como_va(v)), (True, "Oficial, del SII", "Boletas completas"))
        boletas.apunta({"folio": 44, "rut": "11111111-1", "nombre": "Acme", "bruto": 1000, "modalidad": h.EMISOR, "fecha": "31/12/2026"})
        self.prepara(fecha="2026-12-30")
        dice = " ".join(self.mes()["faltan"])
        for trozo in ("Apuntadas a mano, sin confirmar por el SII: n.º 44", "No salen en el informe del SII: n.º 44", "1 boleta preparada"):
            self.assertIn(trozo, dice)
        self.assertEqual(self.mes()["origen"], "Provisional")

    def test_the_same_report_taken_again_after_the_month_ends_completes_it(self):
        self.importa(fila(42, quien=h.EMISOR))
        self.el_dia(dt.date(2027, 1, 4))
        self.assertFalse(self.mes()["completo"])
        for _ in range(2):
            self.importa(fila(42, quien=h.EMISOR))
        self.assertTrue(self.mes()["completo"])
        self.assertEqual(len(boletas._todo()["meses"]["2026-12"]["informes"]), 2)

    def test_a_month_with_nothing_needs_its_empty_report(self):
        self.el_dia(dt.date(2027, 1, 4))
        self.assertFalse(self.mes()["completo"])
        visto = boletas.lee_informe((CABEZA + "\n").encode(), "vacio.txt")
        self.falla("BOLETA_PERIODO", boletas.importa, visto["clave"], "")
        boletas.importa(visto["clave"], "2026-12")
        v = self.mes()
        self.assertEqual((v["completo"], v["nada"], v["plazo"]["dia"]), (True, True, "2027-01-28"))

    def test_filed_accepted_and_paid_are_three_things_and_she_says_them(self):
        self.importa(fila(42, quien=h.EMISOR))
        self.falla("BOLETA_FECHA", f29.presenta, "2026-12", {"folio": "12345678"})
        self.el_dia(dt.date(2027, 1, 12))
        self.falla("F29_FOLIO", f29.presenta, "2026-12", {"folio": ""})
        f29.presenta("2026-12", {"folio": "12345678", "total": "200.000"})
        v = self.mes()
        self.assertEqual((v["presentada"]["estado"], v["presentada"]["ppm"], v["pagado"], f29.como_va(v)), (f29.PRESENTADA, 152_500, 0, "Presentada, sin constar el pago"))
        self.falla("F29_REPETIDO", f29.presenta, "2026-12", {"folio": "12345678"})
        f29.contesta("2026-12", v["presentada"]["id"], f29.ACEPTADA)
        f29.paga("2026-12", {"monto": 200_000}, boletas.guarda_doc(b"%PDF-1", "comprobante.pdf"))
        self.falla("F29_REPETIDO", f29.paga, "2026-12", {"monto": 200_000})
        self.assertEqual(f29.como_va(self.mes()), "Aceptada por el SII y pagada")
        # Aparece otra despues: se dice, no se cambia lo declarado.
        self.importa(fila(42, quien=h.EMISOR), fila(43, quien=h.EMISOR, bruto=100_000))
        self.assertIn("puede que toque rectificar", " ".join(self.mes()["avisos"]))
        self.assertEqual(self.mes()["presentada"]["ppm"], 152_500)

    def test_the_paper_says_what_it_is_and_what_it_is_not(self):
        self.importa(fila(41), fila(42, quien=h.EMISOR))
        with mock.patch("nucleo.pc.carpeta", return_value=self.casa):
            ruta = vista.expediente("2026-12")
        self.assertTrue(ruta.endswith("F29 2026-12 - Honorarios.docx"))
        texto = f29.texto(boletas._todo(), "2026-12")
        for trozo in ("no es una declaración", "Código 152", "$152.500", "Qué falta", "Sin presentar, que conste aquí", "IVA", "contador"):
            self.assertIn(trozo, texto)

    def test_a_different_official_figure_wins_and_is_shown(self):
        rara = "\t".join(("42", "05/12/2026", "", "VIG", "11.111.111-1", "Acme", "1000000", "150000", "0", "1000000", ""))
        self.importa(rara)
        v = self.mes()
        self.assertEqual((v["suma"]["ppm"], v["suma"]["calculado"]), (150_000, 152_500))
        self.assertIn("Uso lo del SII", " ".join(v["avisos"]))


class AgenteTests(Caso):
    def test_it_gets_the_sums_done_and_no_ids(self):
        self.importa(fila(41), fila(42, quien=h.EMISOR))
        dicho = vista.consulta({"mes": "2026-12"})
        self.assertIn("código 152: $152.500", dicho)
        self.assertIn("LIV no presenta ni paga", dicho)
        dicho += vista.consulta({"que": "por_cobrar"}) + vista.prepara({"nombre": "Acme", "glosa": "Otra", "bruto": 100, "modalidad": h.EMISOR}) + vista.consulta({"que": "preparadas"})
        self.assertIn("NO está emitida", dicho)
        for privado in ("11111111", "11.111.111", "12345678", "12.345.678"):
            self.assertNotIn(privado, dicho)
        self.assertIn("no lo invento", self.falla("BOLETA_RUT", vista.prepara, {"nombre": "Nueva", "glosa": "x", "bruto": 5, "modalidad": h.EMISOR}))

    def test_its_card_comes_from_a_payment_request_once(self):
        proyectos.pon("Loteo Norte", "Acme", "ID-0203")
        from nucleo import cuenta_obra, vinculos
        o = vinculos.obras()[0]
        with cuenta_obra.CERROJO:
            clave = cuenta_obra._suya(o, {})[0]
            cuenta_obra._guarda({clave: {"total": 3_000_000, "moneda": "$", "pagos": [{"id": "e1", "n": 1, "fecha": "2026-12-01", "concepto": "Anticipo", "pct": 30, "monto": 900_000, "ruta": "", "t": 5}]}})
        self.importa(fila(41))
        x = vista.panel()["por_facturar"][0]
        datos = vista.desde_ventana({"que": "de_pago", "cuenta": x["cuenta"], "id": x["id"]})["datos"]
        self.assertEqual((datos["rut"], datos["bruto"], datos["glosa"]), ("11.111.111-1", "$900.000", "Anticipo, ID-0203 LOTEO NORTE"))
        vista.desde_ventana({"que": "prepara", **datos})
        self.assertEqual(vista.panel()["por_facturar"], [])
        self.assertEqual(vista.panel()["preparadas"][0]["proyecto"], "ID-0203 LOTEO NORTE")


if __name__ == "__main__":
    unittest.main()
