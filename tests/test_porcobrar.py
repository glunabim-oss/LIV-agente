"""Los estados de pago sin pagar: se avisa a tiempo, sin decir que falta lo que ya consta, y el recordatorio lo envia la persona."""
import datetime as dt
import time
from pathlib import Path
from unittest import mock

from nucleo import contactos, correo, cuenta_obra, empresas, entregado, iniciativa, lugar, pagado, porcobrar, proyectos, recados
from nucleo.errores import Fallo
from tests import test_cuenta_obra

LUNES = dt.datetime(2027, 1, 18, 10, 0)


def fila(monto, estado, nombre="Loteo Norte · Anticipo", tablero="Pagos"):
    return {"nombre": nombre, "tablero": tablero, "estados": [{"n": "Estado", "t": estado}], "cifras": [["Monto Neto", monto], ["% Pactado", "40"]]}


class Caso(test_cuenta_obra.Caso):
    def setUp(self):
        super().setUp()
        porcobrar._VA.update(mirada=0.0, espera=0.0, va=False, hay=None)
        self.empieza(concepto="Entrega de planos")
        self.fecha(LUNES.date() - dt.timedelta(days=20))

    def fecha(self, dia, cual=1):
        with cuenta_obra.CERROJO:
            todas = cuenta_obra._todas()
            next(iter(todas.values()))["pagos"][cual]["fecha"] = dia.isoformat()
            cuenta_obra._guarda(todas)

    def aqui(self):
        return mock.patch("nucleo.cierre.aparte", lambda f, *a, nombre: f(*a))

    def toca(self, ahora=LUNES, filas=None, **mas):
        """Dos vueltas del pulso: la que mira y la que cuenta."""
        porcobrar._VA.update(mirada=0.0)
        with self.aqui(), mock.patch.object(porcobrar, "_de_monday", **({"side_effect": filas} if isinstance(filas, Exception) else {"return_value": filas})):
            return porcobrar.toca(ahora, **mas) + porcobrar.toca(ahora, **mas)

    @property
    def k(self):
        return next(iter(cuenta_obra._todas())) + ":" + self.cuenta()["pagos"][1]["id"]


class AvisarTests(Caso):
    def test_once_past_its_term_and_again_in_a_week(self):
        self.assertEqual(self.toca(LUNES - dt.timedelta(days=7)), [], "aun no van quince dias")
        uno = self.toca()
        self.assertEqual(len(uno), 1)
        self.assertEqual(uno[0]["texto"], "El estado de pago n.º 2 de «ID-0203 LOTEO NORTE», por $1.200.000, lo hiciste hace 20 días y no me consta pagado.")
        self.assertEqual([r["n"] for r in uno[0]["porcobrar"]], [2], "del primero, hecho antes de LIV, no sabe nada: no avisa")
        self.assertNotIn(str(self.casa), str(uno), "a la ventana no va ninguna ruta")
        self.assertEqual(self.toca(LUNES + dt.timedelta(days=1)), [])
        self.assertEqual(len(self.toca(LUNES + dt.timedelta(days=7))), 1)

    def test_with_the_hours_and_the_silence_of_the_other_notices(self):
        self.assertEqual(self.toca(LUNES.replace(hour=6)), [])
        self.assertEqual(self.toca(LUNES - dt.timedelta(days=1)), [], "domingo")
        self.assertEqual(self.toca(ocupada=True), [])
        iniciativa.cambia(LUNES, calla="cobro")
        self.assertEqual(self.toca(), [])
        iniciativa.cambia(LUNES, vuelve="cobro", cobro_dias=30)
        self.assertEqual(self.toca(), [])
        iniciativa.cambia(LUNES, cobro_dias=7)
        self.assertEqual(len(self.toca()), 1)
        for malo in (1, 400, "mucho", True):
            with self.assertRaises(Fallo):
                iniciativa.cambia(LUNES, cobro_dias=malo)
        with mock.patch.object(lugar, "nube", return_value=True):
            self.assertEqual(porcobrar.toca(LUNES), [])

    def test_what_is_already_paid_is_not_told(self):
        porcobrar.desde_ventana({"hace": "pagado", "k": self.k})
        self.assertEqual(self.toca(), [])
        cuenta_obra.pon_cobrado(*self.k.split(":"), "")
        self.assertEqual(len(self.toca()), 1)

    def test_a_payment_registered_here_counts_for_one_and_only_if_it_is_later(self):
        self.assertEqual(len(porcobrar.sin_pagar(LUNES.date())), 1)
        r = {"uid": "a", "cobro": "c", "cuando": time.time(), "obra": cuenta_obra.vinculos.marca(proyectos._todo()["proyectos"][-1]["id"]), "cuota": {"id": "1", "nombre": "x"}, "tablero": {"id": "2", "nombre": "y"},
             "dice": {"importe": "1.200.000", "fecha": "2026-01-01"}, "quedo": "bien"}
        for fecha, quedan in (("2026-01-01", 1), ("2027-01-10", 0)):
            r["dice"]["fecha"] = fecha
            pagado._guarda({"version": 1, "pagos": [r]})
            self.assertEqual(len(porcobrar.sin_pagar(LUNES.date())), quedan)

    def test_if_monday_says_paid_it_is_noted_and_not_told(self):
        self.assertEqual(self.toca(filas=[fila("1.200.000", "Pagado"), fila("900.000", "Pendiente")]), [])
        self.assertEqual((self.cuenta()["pagos"][1]["por"], cuenta_obra.vista(cuenta_obra._obra("ID-0203"))["pagos"][0]["pagado"]), ("Monday", "Pagado, según Monday"))

    def test_monday_only_counts_when_it_is_that_row_and_no_other(self):
        p = {"monto": 1200000}
        for filas, sale in (([fila("1.200.000", "Pagado")], "pagado"), ([fila("1.200.000", "Pendiente de pago")], "pendiente"), ([fila("1.200.000", "No pagado")], "pendiente"),
                            ([fila("1.200.000", "Pagado parcial")], "pendiente"), ([fila("1.200.000", "Pagado"), fila("1.200.000", "Pendiente")], ""), ([fila("1.428.000", "Pagado")], ""),
                            ([fila("1.200.000", "En diseño")], ""), ([], "")):
            self.assertEqual(porcobrar.segun_monday(filas, p)[0], sale, filas)
        self.assertIn("En Monday está «Pendiente», en «Loteo Norte · Anticipo» de Pagos.", self.toca(filas=[fila("1.200.000", "Pendiente")])[0]["porcobrar"][0]["monday"])

    def test_if_monday_does_not_answer_it_waits_and_then_says_so(self):
        self.assertEqual(self.toca(LUNES - dt.timedelta(days=4), Fallo("No contesta.", "MONDAY_RED", 502)), [])
        self.assertGreater(porcobrar._VA["espera"], time.monotonic())
        porcobrar._VA["espera"] = 0.0
        self.assertEqual(self.toca(filas=Fallo("No contesta.", "MONDAY_RED", 502))[0]["porcobrar"][0]["monday"], "No he podido mirar Monday.")

    def test_paid_while_it_was_looking_is_not_told(self):
        porcobrar._VA["mirada"] = 0.0
        with self.aqui(), mock.patch.object(porcobrar, "_de_monday", return_value=None):
            self.assertEqual(porcobrar.toca(LUNES), [])
        porcobrar.desde_ventana({"hace": "pagado", "k": self.k})
        self.assertEqual(porcobrar.toca(LUNES), [])

    def test_told_late_it_is_told_as_it_is_now(self):
        dato = self.toca()[0]
        self.assertIn("hace 22 días", recados.AHORA["porcobrar"](None, dato, LUNES, LUNES + dt.timedelta(days=2))["texto"])
        porcobrar.desde_ventana({"hace": "pagado", "k": self.k})
        self.assertIsNone(recados.AHORA["porcobrar"](None, dato, LUNES, LUNES + dt.timedelta(days=2)))


class RecordarTests(Caso):
    def setUp(self):
        super().setUp()
        self.addCleanup(correo.desadjunta)
        for quien, que, valor in ((correo, "resumen", {"puesta": True, "sin_leer": 0}), (correo, "cuenta", {"direccion": "yo@acme.test"})):
            parche = mock.patch.object(quien, que, return_value=valor)
            parche.start()
            self.addCleanup(parche.stop)

    def entrega(self, dia):
        entregado.nueva([entregado.doc(Path(self.segundo).name, b"x", self.segundo)], [{"nombre": "Ana Ruiz", "correo": "ana@cliente.test"}], obra=proyectos._todo()["proyectos"][-1]["id"],
                        de="yo@acme.test", cuando=dt.datetime.combine(dia, dt.time(12)).timestamp(), quedo=entregado.SALIO)

    def test_the_days_count_from_when_it_was_sent_and_it_goes_to_the_same_person(self):
        self.entrega(LUNES.date() - dt.timedelta(days=16))
        self.assertIn("se lo mandaste a Ana Ruiz hace 16 días", self.toca()[0]["texto"])
        c = porcobrar.desde_ventana({"hace": "correo", "k": self.k})
        self.assertEqual((c["para"], c["asunto"]), ("Ana Ruiz <ana@cliente.test>", "Estado de pago n.º 2 · ID-0203 LOTEO NORTE"))
        for trozo in ("Hola Ana:", "n.º 2 (Entrega de planos)", "$1.200.000", "del 29 de diciembre de 2026", "Te lo adjunto de nuevo.", "Si ya está hecho"):
            self.assertIn(trozo, c["texto"])
        self.assertEqual([a["nombre"] for a in correo.bandeja()["archivos"]], ["EP-02 ID-0203 LOTEO NORTE.docx"])

    def test_the_pdf_if_it_is_up_to_date(self):
        pdf = Path(self.segundo).with_suffix(".pdf")
        pdf.write_bytes(b"%PDF-1.4")
        porcobrar.recordatorio(self.k)
        self.assertEqual([a["nombre"] for a in correo.bandeja()["archivos"]], [pdf.name])

    def test_without_knowing_who_it_asks_and_never_guesses_between_two(self):
        c = porcobrar.recordatorio(self.k)
        self.assertEqual(c["para"], "")
        self.assertIn("No sé a quién se lo mandaste", c["dice"])
        contactos.pon("Juan Pérez", "juan@cliente.test")
        self.assertEqual(porcobrar.recordatorio(self.k)["para"], "Juan Pérez <juan@cliente.test>")
        contactos.pon("Marta Gil", "marta@cliente.test", "Juan Pérez")
        self.assertEqual(porcobrar.recordatorio(self.k)["para"], "")

    def test_from_the_account_of_the_company_of_the_project(self):
        with mock.patch("nucleo.buzones.cuentas", return_value=[{"direccion": "yo@acme.test"}, {"direccion": "yo@hidro.test"}]), mock.patch("nucleo.buzones.de_empresa", return_value=[{"direccion": "yo@hidro.test"}]):
            with mock.patch.object(empresas, "de", return_value=("e2", "tuya")):
                self.assertEqual(porcobrar.recordatorio(self.k)["cuenta"], "yo@hidro.test")
            with mock.patch.object(empresas, "de", return_value=("", "")):
                self.assertEqual(porcobrar.recordatorio(self.k)["cuenta"], "")

    def test_the_document_moved_and_nonsense(self):
        Path(self.segundo).unlink()
        c = porcobrar.recordatorio(self.k)
        self.assertIn("ya no está donde estaba", c["dice"])
        self.assertNotIn("adjunto", c["texto"])
        self.cae("CUENTA_ARCHIVO", porcobrar.desde_ventana, {"hace": "abre", "k": self.k})
        self.cae("CUENTA_NADA", porcobrar.desde_ventana, {"hace": "correo", "k": "x:y"})
        self.cae("PORCOBRAR_HACE", porcobrar.desde_ventana, {"hace": "borra", "k": self.k})
        with mock.patch.object(correo, "resumen", return_value={"puesta": False, "sin_leer": 0}):
            self.cae("CORREO_SIN_CUENTA", porcobrar.recordatorio, self.k)


class PreguntarTests(Caso):
    def test_who_owes_me_and_marking_it_by_voice(self):
        with mock.patch.object(porcobrar, "_de_monday", return_value=None):
            self.assertIn("n.º 2 de «ID-0203 LOTEO NORTE», por $1.200.000", porcobrar.dice())
            self.assertIn("n.º 2", porcobrar.dice("ID-0203"))
        self.cae("CUENTA_NADA", cuenta_obra.usa, {"que": "pagado", "proyecto": "ID-0203"})
        self.assertIn("En Monday no se ha tocado nada", cuenta_obra.usa({"que": "pagado", "proyecto": "ID-0203", "n": 2}))
        self.assertIn("todos me constan pagados", porcobrar.dice())
        self.assertIn("todavía no", cuenta_obra.usa({"que": "pagado", "proyecto": "ID-0203", "n": 2, "falta": True}))
        self.assertIn("No me consta pagado", cuenta_obra.usa({"que": "ver", "proyecto": "ID-0203"}))

    def test_in_the_project_page(self):
        o = cuenta_obra._obra("ID-0203")
        v = cuenta_obra.vista(o)
        self.assertEqual((v["pagado"], v["barra"], v["pagos"][0]["avisa"], v["pagos"][1]["avisa"]), ("", [0, 70.0], True, False))
        cuenta_obra.desde_ventana(o, {"pagado": v["pagos"][1]["id"]})
        v = cuenta_obra.vista(o)
        self.assertEqual((v["pagado"], v["barra"], v["pagos"][1]["mio"]), ("$900.000", [30.0, 40.0], True))
        cuenta_obra.desde_ventana(o, {"falta": v["pagos"][1]["id"]})
        self.assertEqual(cuenta_obra.vista(o)["pagado"], "")
