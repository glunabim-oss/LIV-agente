"""La contabilidad de las boletas: que el libro, los meses, los clientes y el Excel den lo mismo, y que nada se dé por hecho."""
import datetime as dt
import io
import re
import unittest
import zipfile
from unittest import mock

from nucleo import boletas, boletas_cobros as cobros, boletas_f29 as f29, boletas_libro as libro, boletas_vista as vista, honorarios as h, lugar, pc
from nucleo.errores import Fallo
from tests.test_boletas import Caso, fila


class ConAnio(Caso):
    """Un año con de todo: tres clientes, una anulada, cobradas, a medias, de más y sin cobrar."""
    def setUp(self):
        super().setUp()
        self.importa(fila(1, "10/01/2026", bruto=1_000_000), fila(2, "20/01/2026", bruto=500_000, quien=h.EMISOR, rut="22.222.222-2", nombre="Hidrotec"), mes="2026-01")
        self.importa(fila(3, "05/10/2026", bruto=800_000), fila(4, "06/10/2026", "NULA", bruto=700_000), fila(5, "15/11/2026", bruto=600_000, quien=h.EMISOR, rut="10.000.013-K", nombre="Salud Sur"), mes="2026-11")
        self.importa(fila(6, "01/12/2026", bruto=300_000), mes="2026-12")
        cobros.apunta(self.una(1)["id"], {"fecha": "2026-01-31"})
        cobros.apunta(self.una(2)["id"], {"monto": 100_000, "fecha": "2026-02-01"})
        cobros.apunta(self.una(6)["id"], {"monto": 300_000, "fecha": "2026-12-05"})

    def todo(self):
        return boletas._todo()


class CuadraTests(ConAnio):
    def test_every_view_adds_up_to_the_same(self):
        t = self.todo()
        a = libro.anual(t, 2026)
        self.assertEqual(libro.suma(libro.libro(t, 2026)), a["suma"])
        for k in (*libro.CIFRAS, "boletas", "anuladas"):
            self.assertEqual(sum(m[k] for m in a["meses"]), a["suma"][k], k)
            self.assertEqual(sum(c[k] for c in libro.clientes(t, 2026)), a["suma"][k], k)
        self.assertEqual(sum(libro.por_cobrar(t)["tramos"]), a["suma"]["saldo"])
        for x in (*libro.libro(t), a["suma"]):
            self.assertEqual(x["liquido"] - x["cobrado"], x["saldo"] - x["de_mas"])
        for m in a["meses"]:                          # y lo mismo que dice el mes para el F29
            s = f29.mes(t, m["mes"])["suma"]
            self.assertEqual((m["bruto"], m["retenido"], m["ppm"], m["cobrado"], m["boletas"], m["anuladas"]), (s["bruto"], s["retenido"], s["ppm"], s["cobrado"], s["boletas"], s["anuladas"]))

    def test_a_cancelled_one_is_in_the_book_and_adds_nothing(self):
        x = next(a for a in libro.libro(self.todo()) if a["folio"] == 4)
        self.assertEqual([x[k] for k in libro.CIFRAS], [0] * 7)
        self.assertIn("era de $700.000", x["nota"])
        self.assertEqual(x["dice"], "Anulada")
        self.assertNotIn(4, [b["folio"] for c in libro.por_cobrar(self.todo())["clientes"] for b in c["boletas"]])

    def test_practice_never_gets_in(self):
        with boletas.CERROJO:
            t = self.todo()
            t["boletas"].append({**self.una(1), "id": "b_p", "folio": 900001, "prueba": True})
            boletas._guarda(t)
        self.assertNotIn(900001, [a["folio"] for a in libro.libro(self.todo())])

    def test_the_year_is_the_one_of_the_receipt_and_the_filters_add_their_own(self):
        self.assertEqual(libro.suma(libro.libro(self.todo(), 2025))["bruto"], 0)
        p = vista.panel("2026-12", 2026, {"quien": "11111111-1", "como": "sin_cobrar"})["libro"]
        self.assertEqual([f["folio"] for f in p["filas"]], [3])
        self.assertEqual((p["total"]["bruto"], p["suma"]["bruto"]), ("$800.000", "$3.200.000"), "el total es de lo filtrado; el del año no se mueve")
        self.assertEqual([f["folio"] for f in vista.panel("", 2026, {"mes": "01"})["libro"]["filas"]], [1, 2])
        self.falla("BOLETA_PERIODO", vista.panel, "", "dosmil")
        self.assertEqual(vista.panel("", 2024, "no es un filtro")["libro"]["filas"], [])

    def test_missing_who_pays_the_tax_is_said(self):
        with boletas.CERROJO:
            t = self.todo()
            next(b for b in t["boletas"] if b["folio"] == 3)["modalidad"] = ""
            boletas._guarda(t)
        self.assertEqual(vista.panel()["libro"]["sin_quien"], 1)


class CobrarTests(ConAnio):
    def test_by_age_since_the_date_of_the_receipt_and_from_any_year(self):
        c = libro.por_cobrar(self.todo())
        self.assertEqual([(x["nombre"], x["total"]) for x in c["clientes"]], [("Acme", 678_000), ("Salud Sur", 600_000), ("Hidrotec", 400_000)])
        self.assertEqual(c["tramos"], [0, 600_000, 678_000, 400_000])
        self.el_dia(dt.date(2027, 3, 1))
        self.assertEqual(libro.por_cobrar(self.todo())["tramos"], [0, 0, 0, 1_678_000])
        self.assertEqual(libro.anual(self.todo(), 2027)["suma"]["saldo"], 0)

    def test_the_edges_of_each_group(self):
        for dias, tramo in ((30, 0), (31, 1), (60, 1), (61, 2), (90, 2), (91, 3)):
            self.el_dia(dt.date(2026, 11, 15) + dt.timedelta(days=dias))
            suya = next(b for c in libro.por_cobrar(self.todo())["clientes"] for b in c["boletas"] if b["folio"] == 5)
            self.assertEqual((suya["dias"], suya["tramo"]), (dias, tramo))


class TocaTests(ConAnio):
    def dice(self):
        return [x["que"] for x in libro.toca(self.todo())]

    def test_what_is_due_goes_first_and_nothing_is_called_overdue(self):
        son = libro.toca(self.todo())
        self.assertEqual([x["que"] for x in son if x["ojo"]], ["No me consta presentado el F29 de enero de 2026", "Presentar el F29 de noviembre de 2026", "Cobrar 3 boletas de hace más de 30 días"])
        self.assertEqual(son[1]["cuando"], "2026-12-21", "el 20 cae en domingo")
        self.assertEqual(son[0]["va"], {"vista": "mes", "mes": "2026-01"})
        self.assertNotIn("vencid", str(son).lower())
        self.assertEqual([x["ojo"] for x in son], sorted((x["ojo"] for x in son), reverse=True))

    def test_filed_paid_observed_and_changed(self):
        f29.presenta("2026-11", {"folio": "123456", "fecha": "2026-12-10"})
        self.assertIn("Apuntar el pago del F29 de noviembre de 2026", self.dice())
        f29.paga("2026-11", {"monto": 91_500, "fecha": "2026-12-10"})
        self.assertFalse([x for x in self.dice() if "F29 de noviembre" in x])
        f29.contesta("2026-11", f29.mes(self.todo(), "2026-11")["presentada"]["id"], f29.OBSERVADA, "Falta algo")
        self.assertIn("Resolver las observaciones del F29 de noviembre de 2026", self.dice())
        self.importa(fila(5, "15/11/2026", bruto=600_000, quien=h.EMISOR, rut="10.000.013-K", nombre="Salud Sur"), fila(7, "16/11/2026", bruto=100_000, quien=h.EMISOR), mes="2026-11")
        self.assertIn("Revisar el F29 de noviembre de 2026", self.dice())

    def test_many_months_are_one_line(self):
        for n, m in enumerate(range(2, 8)):
            self.importa(fila(20 + n, f"10/{m:02d}/2026", quien=h.EMISOR), mes=f"2026-{m:02d}")
        self.assertIn("No me constan presentados 7 F29", self.dice())
        self.assertLess(len(self.dice()), 9)

    def test_someone_new_is_not_nagged(self):
        lugar.BOLETAS.unlink()
        self.assertEqual(libro.toca(self.todo()), [])
        self.assertIn("Aún no hay boletas", vista.consulta({"que": "pendientes"}))
        self.assertEqual({m["f29"] for m in vista.panel()["libro"]["meses"]}, {"Sin datos"})

    def test_a_missing_report_is_asked_for(self):
        self.assertIn("Traer el informe del SII de octubre de 2026", self.dice())
        self.assertNotIn("Traer el informe del SII de noviembre de 2026", self.dice())


class ExcelTests(ConAnio):
    def hojas(self, datos):
        z = zipfile.ZipFile(io.BytesIO(datos))
        nombres = re.findall(r'<sheet [^>]*name="([^"]+)"', z.read("xl/workbook.xml").decode())
        return {n: z.read(f"xl/worksheets/sheet{k}.xml").decode() for k, n in enumerate(nombres, 1)}

    def test_figures_are_figures_and_the_totals_a_formula_already_worked_out(self):
        hs = self.hojas(libro.excel(self.todo(), 2026))
        self.assertEqual(list(hs), ["Libro 2026", "Meses", "Clientes", "Por cobrar", "Notas"])
        s = libro.anual(self.todo(), 2026)["suma"]
        for hoja, columna, fila_ in (("Libro 2026", "G", 8), ("Meses", "C", 14), ("Clientes", "D", 5)):
            total = re.search(rf'<c r="{columna}{fila_}"[^>]*>(.*?)</c>', hs[hoja])[1]
            self.assertIn(f"SUM({columna}2:{columna}{fila_ - 1})", total)
            self.assertIn(f"<v>{s['bruto']}</v>", total, "quien no recalcula tambien ve el total")
        self.assertIn("11.111.111-1", hs["Libro 2026"])
        self.assertIn("No es una declaración", hs["Notas"])

    def test_what_others_wrote_is_text(self):
        self.importa(fila(8, "02/12/2026", nombre='=HYPERLINK("http://x","y") | otra', rut="22.222.222-2"), fila(6, "01/12/2026", bruto=300_000))
        for hoja, xml in self.hojas(libro.excel(self.todo(), 2026)).items():
            self.assertFalse([f for f in re.findall(r"<f>(.*?)</f>", xml) if not f.startswith("SUM(")], hoja)

    def test_an_empty_year_also_works(self):
        self.assertIn("Notas", self.hojas(libro.excel(self.todo(), 2020)))

    def test_the_button_writes_a_new_file_and_opens_only_that(self):
        vista._HECHO.clear()
        self.falla("BOLETA_DOC", vista.desde_ventana, {"que": "abre_hecho"})
        tocados = []
        p = mock.patch.object(pc, "carpeta", return_value=self.casa)
        p.start()
        self.addCleanup(p.stop)
        sale = vista.desde_ventana({"que": "excel", "anio": 2026}, lambda r, q: tocados.append(r))
        self.assertTrue(sale["hecho"])
        self.assertRegex(tocados[0], r"Libro de honorarios 2026\.xlsx$")
        with mock.patch.object(pc, "_lanza") as lanza:
            self.assertEqual(vista.desde_ventana({"que": "abre_hecho", "ruta": "/etc/passwd"}), {})
        self.assertEqual(lanza.call_args[0][0], tocados[0])
        self.falla("BOLETA_PERIODO", vista.desde_ventana, {"que": "excel", "anio": "x"})


class AgenteTests(ConAnio):
    def test_the_year_and_what_is_due_without_any_tax_number(self):
        dicho = vista.consulta({"que": "anio"})
        self.assertIn("Bruto: $3.200.000", dicho)
        self.assertRegex(dicho, r"Enero: 2, bruto \$1\.500\.000.*no me consta presentado")
        self.assertIn("No es el cálculo de su Renta", dicho)
        dicho += vista.consulta({"que": "pendientes"})
        self.assertIn("Presentar el F29 de noviembre de 2026 (plazo 21/12/2026)", dicho)
        self.assertNotRegex(dicho, r"\d\.\d{3}\.\d{3}-[\dK]|\d{7,8}-[\dK]")
        self.assertEqual((vista.ve({"que": "pendientes"}), vista.ve({"que": "anio", "anio": 2025})), ("tus boletas · qué toca", "tus boletas · año 2025"))
        with self.assertRaises(Fallo):
            vista.consulta({"que": "anio", "anio": 12})


if __name__ == "__main__":
    unittest.main()
