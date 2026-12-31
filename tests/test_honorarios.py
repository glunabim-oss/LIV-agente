"""Las reglas de una boleta de honorarios: tasas por año, pesos enteros, RUT, mes del impuesto y plazos. Y leer el informe del SII."""
import datetime as dt
import io
import unittest
import zipfile

from nucleo import boletas_informe as informe, honorarios as h
from nucleo.errores import Fallo

VIEJA = """<html><body><table><tr><td>Contribuyente: ANA RUIZ</td><td>RUT: 12.345.678-5</td></tr></table>
<table border=1><tr><th colspan=3>Boleta</th><th colspan=2>Emisión</th><th colspan=2>Receptor</th><th colspan=4>Honorarios</th></tr>
<tr><th>N°</th><th>Estado</th><th>Fecha</th><th>Usuario</th><th>Fecha</th><th>Rut</th><th>Nombre</th><th>Brutos</th><th>Ret. Emisor</th><th>Ret. Receptor</th><th>Líquido</th></tr>
<tr><td>41</td><td>VIG</td><td>05/12/2026</td><td>ANA</td><td>06/12/2026</td><td>11.111.111-1</td><td>ACME &amp; HIJOS</td><td>1.000.000</td><td>0</td><td>152.500</td><td>847.500</td></tr>
<tr><td>42</td><td>ANUL</td><td>10/12/2026</td><td>ANA</td><td>10/12/2026</td><td>22222222-2</td><td>Hidrotec</td><td>500.000</td><td>76.250</td><td>0</td><td>500.000</td></tr>
<tr><td colspan=7>Totales</td><td>1.500.000</td><td>76.250</td><td>152.500</td><td>1.347.500</td></tr></table></body></html>"""


class Cuentas(unittest.TestCase):
    def test_who_withholds_decides_what_you_receive_and_what_you_owe(self):
        a = h.importes(100_000, h.RECEPTOR, "2026-12-31")
        self.assertEqual((a.ret_receptor, a.ppm, a.liquido), (15_250, 0, 84_750))
        b = h.importes(100_000, h.EMISOR, "2026-12-31")
        self.assertEqual((b.ret_receptor, b.ppm, b.liquido), (0, 15_250, 100_000))
        with self.assertRaises(Fallo) as mal:
            h.importes(100_000, "", "2026-12-31")
        self.assertEqual(mal.exception.code, "BOLETA_QUIEN")

    def test_the_rate_is_that_of_the_year_of_the_invoice(self):
        self.assertEqual([h.importes(100_000, h.EMISOR, d).ppm for d in ("2024-06-01", "2025-06-01", "2026-12-31", "2027-01-01", "2028-01-01")], [13_750, 14_500, 15_250, 16_000, 17_000])
        for fuera in ("2019-05-01", "2029-01-01"):
            with self.assertRaises(Fallo) as mal:
                h.tasa(fuera)
            self.assertEqual(mal.exception.code, "BOLETA_SIN_TASA")

    def test_rounding_is_exact_and_never_through_a_float(self):
        self.assertEqual([h.impuesto(n, 1525) for n in (1, 3, 4, 200, 1_111_111)], [0, 0, 1, 31, 169_444])
        self.assertEqual(h.impuesto(9_999_999_999, 1525), 1_525_000_000)
        self.assertIsInstance(h.importes(333_333, h.RECEPTOR, "2026-01-01").liquido, int)
        self.assertEqual([h.difiere(1_000_000, n, "2026-05-01") for n in (152_500, 152_501, 152_499, 182_500)], [0, 0, 0, 30_000])

    def test_from_the_net_amount_to_the_gross_one(self):
        for neto in (84_750, 1, 999, 1_234_567, 700_000):
            bruto = h.bruto_para(neto, "2026-03-01")
            self.assertGreaterEqual(h.importes(bruto, h.RECEPTOR, "2026-03-01").liquido, neto)
            self.assertLess(bruto - 1 - h.impuesto(bruto - 1, 1525), neto)

    def test_money_and_ids_are_not_guessed(self):
        self.assertEqual([h.pesos(x) for x in ("$ 1.250.000", "1,250,000", 1250000, "1.500,00", 7.0)], [1_250_000, 1_250_000, 1_250_000, 1_500, 7])
        for mal in ("1.25", "1,5", "12.34.5", "-5", "mil", 1.5, True, "", None, "99999999999999"):
            with self.subTest(mal=mal), self.assertRaises(Fallo):
                h.pesos(mal)
        self.assertEqual([h.rut(x) for x in ("11.111.111-1", "12345678-5", "10000013k")], ["11111111-1", "12345678-5", "10000013-K"])
        for mal in ("11.111.111-2", "hola", "", "0-0"):
            with self.subTest(mal=mal), self.assertRaises(Fallo):
                h.rut(mal)

    def test_the_month_is_that_of_the_invoice_date_and_its_deadline(self):
        self.assertEqual(h.periodo("2026-12-31"), "2026-12")
        self.assertEqual((h.plazo("2026-12", True)["dia"], h.plazo("2026-12", False)["dia"]), ("2027-01-20", "2027-01-28"))
        self.assertEqual(h.plazo("2027-01", True), {"dia": "2027-02-22", "movido": True, "nota": h.plazo("2027-01", True)["nota"]}, "el 20 cae en sábado")
        self.assertIn("feriado", h.plazo("2026-12", True)["nota"])
        self.assertEqual([h.anulable("2026-12-31", d) for d in (dt.date(2027, 1, 10), dt.date(2027, 1, 11), dt.date(2027, 3, 1), dt.date(2027, 3, 2))], ["sola", "confirma", "confirma", "tramite"])


class Informe(unittest.TestCase):
    def test_the_page_the_sii_gives_as_a_spreadsheet(self):
        i = informe.lee(VIEJA.encode("cp1252"))
        self.assertEqual((i.emisor, len(i.filas), i.malas, i.avisos), ("12345678-5", 2, [], []))
        a, b = i.filas
        self.assertEqual((a["folio"], a["fecha"], a["emitida"], a["rut"], a["nombre"], a["bruto"], a["ret_receptor"], a["liquido"], a["modalidad"], a["estado"]),
                         (41, "2026-12-05", "2026-12-06", "11111111-1", "ACME & HIJOS", 1_000_000, 152_500, 847_500, h.RECEPTOR, "vigente"))
        self.assertEqual((b["estado"], b["modalidad"], b["ret_emisor"], b["liquido"]), ("anulada", h.EMISOR, 76_250, 500_000))

    def test_pasted_text_and_csv_say_the_same(self):
        filas = [["N° Boleta", "Fecha Boleta", "Estado", "RUT Receptor", "Nombre Receptor", "Total Honorarios", "Retención Emisor", "Retención Receptor", "Honorarios Líquidos"],
                 ["41", "05-12-2026", "Vigente", "11.111.111-1", "Acme; e hijos", "1.000.000", "0", "152.500", "847.500"]]
        pegado = "\n".join("\t".join(f) for f in filas)
        csv_ = "\n".join(";".join(f'"{x}"' for x in f) for f in filas)
        uno, otro = informe.lee(pegado.encode()), informe.lee(b"\xef\xbb\xbf" + csv_.encode())
        self.assertEqual(uno.filas, otro.filas)
        self.assertEqual(uno.filas[0]["nombre"], "Acme; e hijos")

    def test_a_real_workbook(self):
        from nucleo import redacta
        datos, _nota = redacta.excel("N° | Fecha | Estado | RUT | Nombre | Brutos | Retención Emisor | Retención Receptor\n41 | 2026-12-05 | VIG | 11111111-1 | Acme | 1000000 | 152500 | 0")
        i = informe.lee(datos)
        self.assertEqual((i.filas[0]["folio"], i.filas[0]["fecha"], i.filas[0]["ret_emisor"], i.filas[0]["modalidad"]), (41, "2026-12-05", 152_500, h.EMISOR))

    def lee(self, *filas, cabeza="N°\tFecha\tEstado\tRUT\tNombre\tBrutos\tRet. Emisor\tRet. Receptor\tLíquido"):
        return informe.lee("\n".join([cabeza, *filas]).encode())

    def test_what_is_not_understood_is_said_and_not_kept(self):
        i = self.lee("1\t05/12/2026\tVIG\t11111111-1\tAcme\t1000\t0\t153\t847", "2\t05/12/2026\tRARO\t11111111-1\tAcme\t1000\t0\t0\t1000", "3\t05/12/2026\tVIG\t11111111-9\tAcme\t1000\t0\t0\t1000",
                     "4\t40/12/2026\tVIG\t11111111-1\tAcme\t1000\t0\t0\t1000", "5\t05/12/2026\tVIG\t11111111-1\tAcme\t1000\t0\t153\t900", "6\t05/12/2026\tVIG\t11111111-1\tAcme\t1000\t10\t153\t847",
                     "1\t06/12/2026\tVIG\t11111111-1\tAcme\t1000\t0\t153\t847")
        self.assertEqual([f["folio"] for f in i.filas], [1])
        self.assertEqual(len(i.malas), 6)
        self.assertIn("no conozco el estado", i.malas[0]["dice"])
        self.assertIn("sale dos veces", i.malas[-1]["dice"])

    def test_one_withholding_column_is_read_by_what_was_left_to_pay(self):
        i = self.lee("1\t05/12/2026\tVIG\t11111111-1\tAcme\t1000\t153\t847", "2\t05/12/2026\tVIG\t11111111-1\tAcme\t1000\t153\t1000", "3\t05/12/2026\tVIG\t11111111-1\tAcme\t1000\t0\t1000",
                     cabeza="N°\tFecha\tEstado\tRUT\tNombre\tBrutos\tRetenido\tPagado")
        self.assertEqual([f["modalidad"] for f in i.filas], [h.RECEPTOR, h.EMISOR, ""])
        self.assertTrue(any("no dice quién paga" in a for a in i.avisos))

    def test_without_the_invoice_date_or_the_state_it_warns(self):
        i = self.lee("1\t05/12/2026\t11111111-1\tAcme\t1000", cabeza="Folio\tFecha de emisión\tRUT\tNombre\tMonto bruto")
        self.assertIn("solo trae la fecha de emisión", i.avisos[0])
        self.assertIn("anuladas", i.avisos[1])

    def test_a_pending_cancellation_still_counts(self):
        i = self.lee("1\t05/12/2026\tVigente con solicitud de anulación pendiente\t11111111-1\tAcme\t1000\t153\t0\t1000", "2\t05/12/2026\tNULA\t11111111-1\tAcme\t1000\t153\t0\t1000")
        self.assertEqual([f["estado"] for f in i.filas], ["anulacion_pendiente", "anulada"])

    def test_other_files_are_refused_with_what_to_do(self):
        for datos, dice in ((b"", "no hay nada"), (b"%PDF-1.4 x", "PDF"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1xx", ".xlsx"), (b"hola que tal", "columnas"), (b"PK\x03\x04roto", "no se deja leer")):
            with self.subTest(dice=dice), self.assertRaises(Fallo) as mal:
                informe.lee(datos)
            self.assertIn(dice, str(mal.exception))
        bomba = io.BytesIO()
        with zipfile.ZipFile(bomba, "w") as z:
            z.writestr("xl/workbook.xml", "<!DOCTYPE x [<!ENTITY a 'b'>]><workbook/>")
        with self.assertRaises(Fallo):
            informe.lee(bomba.getvalue())


if __name__ == "__main__":
    unittest.main()
