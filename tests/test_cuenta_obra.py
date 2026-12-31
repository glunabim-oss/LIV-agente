"""La cuenta de un proyecto: el siguiente estado de pago empieza donde acabo el anterior, y el documento dice esas cifras y no otras."""
import datetime as dt
import json
from pathlib import Path
from unittest import mock

from nucleo import cartera, copia, cuenta_obra, edita, en_nube, encargos, formatos, herramientas, hilo, lugar, papel, proyectos, redacta
from tests import test_formatos

HOY = dt.date.today().isoformat()
VIEJO = """# Estado de pago

**Proyecto:** Loteo Norte

**Cliente:** Juan Pérez

**Fecha:** 3 de noviembre de 2026

Corresponde al anticipo del 30% de los honorarios pactados.

| Detalle | Monto |
|---|---|
| Total honorarios | $3.000.000 |
| Este estado de pago | $900.000 |
| Saldo por cobrar | $2.100.000 |"""


class Caso(test_formatos.Caso):
    def setUp(self):
        super().setUp()
        proyectos.pon("Loteo Norte", "Juan Pérez", "ID-0203")
        (self.casa / "LIV").mkdir(exist_ok=True)

    def viejo(self, nombre="estado de pago anticipo 30% Juan Pérez_Rev01.docx", texto=VIEJO):
        ruta = self.casa / "LIV" / nombre
        ruta.write_bytes(redacta.word(texto))
        return ruta

    def pide(self, **mas):
        return cuenta_obra.usa({"que": "siguiente", "proyecto": "ID-0203", **mas})

    def empieza(self, **mas):
        ruta = self.viejo()
        return self.pide(**{"porcentaje": 40, "total": 3000000, "antes": [{"concepto": "Anticipo", "porcentaje": 30, "fecha": "2026-11-03", "archivo": str(ruta)}], **mas})

    def cuenta(self):
        return next(iter(cuenta_obra._todas().values()))

    @property
    def segundo(self):
        return str(self.casa / "LIV" / "EP-02 ID-0203 LOTEO NORTE.docx")


class SiguienteTests(Caso):
    def test_the_first_time_it_shows_the_last_one_and_makes_nothing_up(self):
        self.assertIn("no encuentro ningún estado de pago", self.pide(porcentaje=40))
        self.viejo()
        self.viejo("estado de pago Otra Persona.docx", "Total $1")
        dicho = self.pide(porcentaje=40)
        self.assertIn("anticipo 30% Juan Pérez_Rev01.docx", dicho)
        self.assertIn("Total honorarios | $3.000.000", dicho)
        self.assertNotIn("Otra Persona", dicho)
        self.assertEqual(cuenta_obra._todas(), {})

    def test_the_next_one_starts_from_the_last_with_every_figure_done(self):
        dicho = self.empieza(concepto="Entrega de planos")
        for trozo in ("n.º 2", "Cobrado antes: $900.000 (30 %)", "Este estado de pago: $1.200.000 (40 %)", "Acumulado: $2.100.000 (70 %)", "Saldo por cobrar: $900.000 (30 %)", "Total honorarios | $3.000.000"):
            self.assertIn(trozo, dicho)
        self.assertNotIn("OJO", dicho)
        self.assertEqual([(p["n"], p["monto"], p["fecha"]) for p in self.cuenta()["pagos"]], [(1, 900000, "2026-11-03"), (2, 1200000, HOY)])
        self.assertTrue(self.cuenta()["pagos"][1]["ruta"].endswith("EP-02 ID-0203 LOTEO NORTE.docx"))
        # El tercero sale ya del segundo, sin volver a decir nada.
        dicho = self.pide(resto=True)
        self.assertIn("n.º 3", dicho)
        self.assertIn("sobre «EP-02 ID-0203 LOTEO NORTE.docx»", dicho)
        self.assertIn("Saldo por cobrar: $0", dicho)
        self.cae("CUENTA_LLENA", self.pide, porcentaje=1)
        self.assertIn("pasa de $3.000.000 a $4.000.000", self.pide(porcentaje=10, total=4000000))

    def test_what_is_not_written_in_that_document_is_said(self):
        self.assertIn("no veo el total", self.empieza(total=3500000, antes=[{"monto": 900000, "archivo": str(self.viejo())}]))

    def test_never_more_than_the_whole(self):
        self.empieza()
        dicho = self.cae("CUENTA_PASA", self.pide, porcentaje=40)
        self.assertIn("van $2.100.000 (70 %) y quedan $900.000 (30 %)", dicho)
        self.assertEqual(len(self.cuenta()["pagos"]), 2)

    def test_the_same_one_twice_in_a_day_is_asked(self):
        self.empieza(porcentaje=20)
        self.assertIn("EP-02", self.cae("CUENTA_YA", self.pide, porcentaje=20))
        self.assertIn("n.º 3", self.pide(porcentaje=20, otro=True))

    def test_figures_that_do_not_add_up_or_are_not_figures(self):
        self.cae("CUENTA_CUADRA", self.empieza, monto=1000000)
        self.cae("CUENTA_CUANTO", self.empieza, porcentaje=None)
        self.cae("CUENTA_CIFRA", self.empieza, porcentaje=140)
        self.cae("CUENTA_CIFRA", self.empieza, total="mucho")
        self.cae("CUENTA_MONEDA", self.empieza, moneda="doblones")
        self.cae("CHATS_SIN_PROYECTO", cuenta_obra.usa, {"que": "siguiente", "proyecto": "Nada de nada"})
        self.cae("CUENTA_PROYECTO", cuenta_obra.usa, {"que": "siguiente"})
        self.assertEqual(cuenta_obra._todas(), {})

    def test_the_last_one_takes_the_odd_peso(self):
        proyectos.pon("Edificio Mirador", "", "ID-0204")
        pide = lambda **m: cuenta_obra.usa({"que": "siguiente", "proyecto": "ID-0204", **m})      # noqa: E731
        pide(porcentaje=33.33, total=1000001)
        pide(porcentaje=33.33, otro=True)
        pide(porcentaje=33.34)
        c = cuenta_obra._suya(cuenta_obra._obra("ID-0204"), cuenta_obra._todas())[1]
        self.assertEqual(sum(p["monto"] for p in c["pagos"]), 1000001)

    def test_in_uf_with_its_decimals(self):
        dicho = self.pide(porcentaje=30, total=95.5, moneda="UF")
        self.assertIn("Este estado de pago: 28,65 UF (30 %)", dicho)
        self.assertIn("Saldo por cobrar: 66,85 UF (70 %)", dicho)

    def test_with_nothing_of_hers_a_plain_one_already_right(self):
        dicho = self.pide(porcentaje=30, total=1000000)
        self.assertIn("es uno sencillo", dicho)
        ruta = self.casa / "LIV" / "EP-01 ID-0203 LOTEO NORTE.docx"
        self.assertEqual(cuenta_obra.estado(ruta)["mal"], [])
        self.pide(porcentaje=20, concepto="Avance | dos")
        self.assertEqual(len(self.cuenta()["pagos"]), 2)

    def test_with_her_format_and_no_last_one_it_starts_on_the_format(self):
        formatos.guarda(str(self.viejo("modelo.docx")), nombre="Estado de pago")
        self.assertIn("sobre «Estado de pago»", self.pide(porcentaje=30, total=3000000))

    def test_if_the_document_cannot_be_made_nothing_is_counted(self):
        with mock.patch.object(formatos, "nuevo", side_effect=formatos.Fallo("no", "FORMATO_DISCO", 500)):
            self.cae("FORMATO_DISCO", self.empieza)
        self.assertEqual(cuenta_obra._todas(), {})


class CuadrarTests(Caso):
    def test_the_document_has_to_say_the_account(self):
        self.empieza()
        hecho = edita.word(self.segundo, [{"que": "cambiar", "busca": "anticipo del 30%", "pon": "avance del 40%"}])
        self.assertIn("LA CUENTA NO CUADRA", hecho)
        self.assertIn("El saldo dice $2.100.000 y es $900.000.", hecho)
        self.assertIn("Este cobro dice $900.000 y es $1.200.000.", hecho)
        self.assertIn("Fecha: 3 de noviembre de 2026", hecho, "la fecha del anterior se marca")
        self.assertNotIn("Cliente: Juan", hecho.split("SIGUEN IGUAL")[1], "el cliente es el mismo: no")
        hecho = edita.word(self.segundo, [{"que": "celda", "tabla": 1, "fila": 3, "columna": 2, "pon": "$1.200.000"}, {"que": "celda", "tabla": 1, "fila": 4, "columna": 2, "pon": "$900.000"},
                                          {"que": "cambiar", "busca": "3 de noviembre", "pon": "31 de diciembre"}])
        self.assertIn("La cuenta cuadra: n.º 2, $1.200.000 (40 %)", hecho)

    def test_figures_in_a_sentence_too_and_taxes_do_not_confuse_it(self):
        self.empieza(antes=[{"porcentaje": 30}])
        ruta = self.viejo(texto="Honorarios totales: $3.000.000. Saldo por cobrar: $500.000. Este estado de pago es de $1.200.000, el 40%.")
        with cuenta_obra.CERROJO:
            todas = cuenta_obra._todas()
            next(iter(todas.values()))["pagos"][1]["ruta"] = str(ruta)
            cuenta_obra._guarda(todas)
        self.assertEqual(cuenta_obra.estado(ruta)["mal"], ["El saldo dice $500.000 y es $900.000."])
        self.viejo(texto="Este estado de pago: $1.428.000 con IVA.\n\nNeto: $1.200.000, el 40%.")
        self.assertEqual(cuenta_obra.estado(ruta)["mal"], [])

    def test_each_earlier_one_on_its_own_and_calling_the_last_one_the_balance(self):
        self.empieza()
        self.pide(resto=True)
        tercero = self.viejo("EP-03 ID-0203 LOTEO NORTE.docx", "Estado de pago anterior N.º 1: $900.000.\n\nEstado de pago anterior N.º 2: $1.200.000.\n\nSaldo final: $900.000, el 30%.\n\n"
                             "Honorarios totales con IVA: $3.570.000.")
        self.assertEqual(cuenta_obra.estado(tercero)["mal"], [])
        self.viejo("EP-03 ID-0203 LOTEO NORTE.docx", "Estado de pago anterior N.º 1: $950.000.\n\nSaldo final: $900.000, el 30%.")
        self.assertEqual(cuenta_obra.estado(tercero)["mal"], ["Lo cobrado antes dice $950.000 y es $2.100.000."])

    def test_the_next_revision_is_the_same_payment(self):
        self.empieza()
        edita._recuerda(Path(self.segundo), b"otra cosa", Path(self.segundo))      # como si lo hubiera tocado ella en Word
        hecho = edita.word(self.segundo, [{"que": "cambiar", "busca": "3 de noviembre", "pon": "31 de diciembre"}])
        self.assertIn("LA CUENTA NO CUADRA con el estado de pago n.º 2", hecho)
        self.assertNotEqual(self.cuenta()["pagos"][1]["ruta"], self.segundo)

    def test_the_older_one_keeps_its_own_figures(self):
        self.empieza()
        self.pide(porcentaje=10, total=4000000)
        c = self.cuenta()
        s = cuenta_obra.suma(c, c["pagos"][1]["id"])
        self.assertEqual((s["total"], s["antes"], s["este"], s["saldo"]), (3000000, 900000, 1200000, 900000))


class VerTests(Caso):
    def test_the_project_page_and_its_two_buttons(self):
        self.empieza()
        n = proyectos._todo()["proyectos"][-1]["id"]
        v = cartera.panel(n, proyectos._ULTIMO["vez"])["ficha"]["cuenta"]
        self.assertEqual((v["total"], v["acumulado"], v["lleva"], v["saldo"], [p["n"] for p in v["pagos"]]), ("$3.000.000", "$2.100.000", "70 %", "$900.000", [2, 1]))
        self.assertNotIn(str(self.casa), json.dumps(v), "a la ventana no va ninguna ruta")
        with mock.patch("nucleo.pc._lanza") as lanza:
            cartera.desde_ventana({"n": n, "cuenta": {"abre": v["pagos"][0]["id"]}})
        self.assertEqual(lanza.call_args[0][0], self.segundo)
        self.cae("CUENTA_ORDEN", cartera.desde_ventana, {"n": n, "cuenta": {"quita": v["pagos"][1]["id"]}})
        despues = cartera.desde_ventana({"n": n, "cuenta": {"quita": v["pagos"][0]["id"]}})
        self.assertEqual(despues["ficha"]["cuenta"]["acumulado"], "$900.000")
        self.assertTrue((self.casa / "LIV" / "EP-02 ID-0203 LOTEO NORTE.docx").is_file())
        self.cae("CUENTA_NADA", cartera.desde_ventana, {"n": n, "cuenta": {"abre": "x"}})

    def test_the_card_of_the_document(self):
        self.empieza()
        with hilo.ejecuta("t1", None, "liv"):
            papel.dejado(self.segundo)
        cual = papel.del_turno("t1", "liv")[0]["id"]
        v = papel.desde_ventana({"id": cual, "hace": "lee"})["cuenta"]
        self.assertEqual((v["n"], v["este"], v["pct"], v["barra"]), (2, "$1.200.000", "40 %", [30.0, 40.0]))
        self.assertIsNone(papel.desde_ventana({"id": cual, "hace": "no_cobra"})["cuenta"])
        self.cae("CUENTA_NADA", papel.desde_ventana, {"id": cual, "hace": "no_cobra"})

    def test_asking_how_it_goes_and_taking_one_out(self):
        self.assertIn("No llevo la cuenta", cuenta_obra.usa({"que": "ver", "proyecto": "ID-0203"}))
        self.empieza()
        self.assertIn("quedan $900.000", cuenta_obra.usa({"que": "ver", "proyecto": "loteo norte"}))
        self.assertIn("Quitado de la cuenta el n.º 2", cuenta_obra.usa({"que": "quitar", "proyecto": "ID-0203", "n": 2}))
        self.assertIn("Quitada la cuenta entera", cuenta_obra.usa({"que": "quitar", "proyecto": "ID-0203"}))
        self.cae("CUENTA_NADA", cuenta_obra.usa, {"que": "quitar", "proyecto": "ID-0203"})

    def test_a_broken_record_does_not_break_the_page(self):
        lugar.CUENTAS.write_text(json.dumps({"cuentas": {"1": 3, "2": {"total": "x"}, "3": {"total": 5, "pagos": [{}, 7]}}}), encoding="utf-8")
        self.assertEqual(cuenta_obra._todas(), {"3": {"total": 5.0, "moneda": "$", "pagos": []}})

    def test_the_tool_and_where_it_lives(self):
        h = next(h for h in herramientas.CATALOGO if h.nombre == "estado_de_pago")
        self.assertTrue(h.sale and h.cambia() and not h.permiso)
        self.assertNotIn(h.nombre, encargos.PUEDE)
        self.assertNotIn(h.nombre, en_nube.HERRAMIENTAS)
        self.assertIn("CUENTAS", copia.ENTRAN)
        self.assertEqual(h.ve({"que": "siguiente", "proyecto": "ID-0203", "porcentaje": 40}), "estado de pago · ID-0203 · 40 %")
