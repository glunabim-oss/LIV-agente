"""Un tablero de Monday entero, y subir un archivo a una tarea: contra la API de mentira, con la forma del esquema oficial."""
import json
import os
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from nucleo import agente, archivos, herramientas, lugar, monday, monday_api, monday_tablero as mt, pc, programas, taller, vista
from nucleo.errores import Fallo
from tests.apoyo import Red, respuesta
from tests.test_monday_agentes import ConAgentes, tablero


def png(lado=4):
    trozo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))                      # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 2, 0, 0, 0)) + trozo(b"IDAT", zlib.compress((b"\0" + b"\xff\xff\xff" * lado) * lado)) + trozo(b"IEND", b"")


class ConTablero(ConAgentes):
    def setUp(self):
        super().setUp()
        for donde, que in ((mt, "_VISTAS"), (mt, "_COLUMNAS"), (taller, "_ULTIMAS")):
            parche = mock.patch.object(donde, que, {})
            parche.start()
            self.addCleanup(parche.stop)
        parche = mock.patch.object(taller, "_PUESTAS", [])
        parche.start()
        self.addCleanup(parche.stop)
        vista.limpia()

    def manda(self, nombre="captura 1", datos=None):
        taller.pon(datos or png(), nombre)
        taller.toma()

    def fila(self, ident, tablero_="101"):
        return next(x for x in self.api.enteros[tablero_]["items"] if x["id"] == ident)["celdas"]

    def sube(self, args):
        """Con su permiso, como lo da la persona."""
        return mt.sube(args, mt.propone(args))

    PAGO = {"tablero": "Obras en curso", "tarea": "hospital", "archivo": "imagen", "cambios": [{"columna": "Pago", "valor": "pagado"}]}


class VerTests(ConTablero):
    def test_the_board_comes_as_it_is_there(self):
        d = mt.ver("Obras en curso")
        self.assertEqual([c["n"] for c in d["columnas"]], ["Estado", "Pago", "Responsable", "Entrega", "Monto", "Comprobantes", "Notas", "Cliente", "Aprobado"])
        self.assertEqual([(g["n"], g["color"]) for g in d["grupos"]], [("Este mes", "#579bfc"), ("Próximos", "#a25ddc"), ("Terminados", "#00c875")])
        talca, clinica = d["filas"][0], d["filas"][-1]
        self.assertEqual((talca["nombre"], talca["grupo"], talca["celdas"]["pago"]), ("Hospital de Talca", "g1", {"t": "Facturado", "color": "#579bfc"}))
        self.assertEqual(talca["celdas"]["rel"], {"t": "Salud Sur"}, "una columna de relación no trae `text`: va por su display_value")
        self.assertEqual((clinica["celdas"]["comp"]["archivos"], clinica["celdas"]["ok"]["si"]), (["pago-1.png", "pago-2.png"], True))
        self.assertEqual(next(c for c in d["columnas"] if c["id"] == "pago")["estados"], ["Pendiente", "Facturado", "Pagado"])

    def test_a_long_board_comes_in_parts_and_a_search_goes_to_monday(self):
        self.api.de_una = 2
        d = mt.ver("101")
        self.assertEqual(len(d["filas"]), 2)
        self.assertEqual([f["id"] for f in mt.ver("101", sigue=d["sigue"])["filas"]], ["10003", "10004", "10005"])
        self.assertEqual([f["nombre"] for f in mt.ver("101", "torre")["filas"]], ["Torre Norte", "Torre Norte, etapa 2"])
        self.assertEqual(self.api.pedido[-1][1]["q"]["rules"][0]["operator"], "contains_text")

    def test_without_the_newest_part_of_the_api_it_is_seen_without_colours(self):
        self.api.vieja = True
        self.assertEqual(mt.ver("101")["filas"][0]["celdas"]["pago"], {"t": "Facturado"})

    def test_a_strange_colour_does_not_reach_the_window(self):
        self.api.enteros["101"]["groups"][0]["color"] = "red;background:url(x)"
        self.assertEqual(mt.ver("101")["grupos"][0]["color"], "")

    def test_a_task_comes_whole_with_what_hangs_from_it(self):
        estado = {"id": "s", "type": "status", "text": "Listo", "label_style": {"color": "#00c875"}}
        self.api.cuelga = {"10001": ([{"id": "5", "name": "Planta", "url": "", "column_values": [{"id": "p", "type": "people", "text": "Luis Ortega"}, estado, {"id": "d", "type": "date", "text": "2027-01-10"}]},
                                      {"id": "6", "name": "Cortes", "column_values": []}],
                                     [{"id": "1", "text_body": " <b>Revisado</b> ", "created_at": "2026-12-27T10:00:00Z", "creator": None, "assets": [{"name": "plano.pdf"}],
                                       "replies": [{"id": "2", "text_body": "Gracias", "created_at": "2026-12-27T11:00:00Z", "creator": {"name": "Luis Ortega"}}]}])}
        d = mt.desde_ventana({"tablero": "101", "ficha": "10001"})
        self.assertEqual((d["fila"]["nombre"], d["fila"]["celdas"]["pago"]["t"]), ("Hospital de Talca", "Facturado"))
        self.assertEqual([(s["nombre"], s["estado"], s["quien"], s["dia"]) for s in d["subtareas"]],
                         [("Planta", {"t": "Listo", "color": "#00c875"}, "Luis Ortega", "2027-01-10"), ("Cortes", {"t": ""}, "", "")])
        u, = d["escrito"]
        self.assertEqual((u["quien"], u["dice"], u["archivos"], [r["dice"] for r in u["respuestas"]]), ("", "<b>Revisado</b>", ["plano.pdf"], ["Gracias"]), "tal cual: la ventana lo pone como texto")
        self.api.vieja = True
        self.assertEqual(mt.ficha("101", "10001")["fila"]["nombre"], "Hospital de Talca")

    def test_a_task_of_another_board_is_not_shown_as_if_it_were_of_this_one(self):
        self.cae("MONDAY_TAREA", mt.ficha, "102", "10001")
        self.cae("MONDAY_TAREA", mt.ficha, "101", "99999")
        self.cae("MONDAY_TAREA", mt.ficha, "101", "1) { x }")

    def test_the_person_writes_an_update_with_her_hand_and_only_in_a_task_she_has_seen(self):
        dato = {"tablero": "101", "tarea": "10001", "nombre": "Hospital de Talca", "escribe": "Enviado <hoy>\ny firmado"}
        self.cae("MONDAY_TAREA", mt.desde_ventana, dato)
        mt.ficha("101", "10001")
        self.cae("MONDAY_VACIO", mt.desde_ventana, {**dato, "escribe": "  "})
        self.cae("MONDAY_LARGO", mt.desde_ventana, {**dato, "escribe": "x" * (mt.COMENTARIO + 1)})
        self.assertEqual(self.api.puesto, [])
        d = mt.desde_ventana(dato)
        self.assertEqual([(q, v) for q, _, v in self.api.puesto], [("comenta", {"i": "10001", "b": "Enviado &lt;hoy&gt;<br>y firmado"})])
        self.assertEqual(len(d["escrito"]), 1, "y se ve lo que ha quedado")

    def test_a_board_that_is_no_longer_there_is_said(self):
        del self.api.enteros["102"]
        self.cae("MONDAY_TABLERO", mt.ver, "Compras")


class CeldaTests(ConTablero):
    def pon(self, columna, valor, tarea="10001", **mas):
        return mt.cambia_celda({"tablero": "101", "tarea": tarea, "nombre": "x", "columna": columna, "valor": valor, **mas})

    def test_each_kind_goes_with_its_official_format_and_comes_back_as_it_stays(self):
        mt.ver("101")
        for columna, valor, manda in (("pago", "Pagado", {"label": "Pagado"}), ("entrega", "2027-02-01", {"date": "2027-02-01"}), ("monto", "12,5", "12.5"), ("nota", "Listo", "Listo"),
                                      ("resp", "11", {"personsAndTeams": [{"id": 11, "kind": "person"}]}), ("ok", "si", {"checked": "true"}), ("ok", "no", None)):
            with self.subTest(columna):
                d = self.pon(columna, valor)
                self.assertEqual(json.loads(self.api.puesto[-1][2]["v"]), {columna: manda})
                self.assertEqual(d["fila"]["id"], "10001")
        self.assertEqual(self.fila("10001")["pago"], "Pagado")
        self.assertEqual(programas.actos(1, "monday")[0]["accion"], "cambiar una tarea")

    def test_what_was_not_shown_or_does_not_exist_never_reaches_monday(self):
        self.cae("MONDAY_TAREA", self.pon, "pago", "Pagado")
        mt.ver("101")
        for codigo, columna, valor in (("MONDAY_ESTADOS", "pago", "Abonado"), ("MONDAY_COLUMNA", "nada", "x"), ("MONDAY_COLUMNA", "rel", "Otro"), ("MONDAY_FECHA", "entrega", "mañana"),
                                       ("MONDAY_NUMERO", "monto", "1.800.000"), ("MONDAY_GENTE", "resp", "Nadie")):
            with self.subTest(columna):
                self.cae(codigo, self.pon, columna, valor)
        self.cae("MONDAY_TAREA", self.pon, "pago", "Pagado", "20001")
        self.assertEqual(self.api.puesto, [])


class SubirTests(ConTablero):
    def test_the_payment_arrived(self):
        self.manda()
        dicho = mt.detalle(self.PAGO)
        for algo in ("Tablero: «Obras en curso»", "Tarea: «Hospital de Talca»", "Subir: captura 1.png (1 KB) → «Comprobantes»", "Pago: Facturado → pagado"):
            self.assertIn(algo, dicho)
        self.assertEqual((self.api.subido, self.api.puesto), ([], []), "pedir permiso no toca nada")
        hecho = self.sube(self.PAGO)
        self.assertEqual(self.api.subido, [("columna", "10001", "comp", "captura 1.png", png(), "image/png")], "llega byte a byte")
        self.assertEqual((self.fila("10001")["pago"], self.fila("10001")["comp"]), ("Pagado", ["captura 1.png"]))
        self.assertIn("Subido «captura 1.png» a «Hospital de Talca», en «Comprobantes»; «Pago» queda en", hecho)
        self.assertEqual(vista.toma(), {"tablero": "101", "tarea_de_monday": "10001"}, "y la ventana lo enseña")
        self.assertEqual([a["accion"] for a in programas.actos(2, "monday")], ["cambiar una tarea", "subir un archivo"])

    def test_if_the_file_does_not_arrive_the_state_is_not_touched(self):
        self.manda()
        self.api.falla["Sube"] = (200, "", "File type not supported")
        self.assertIn("File type not supported", self.cae("MONDAY_NO_CONSTA", self.sube, self.PAGO))
        self.assertEqual((self.fila("10001")["pago"], self.api.puesto), ("Facturado", []))

    def test_if_the_state_fails_it_says_the_file_is_already_there(self):
        self.manda()
        self.api.falla["Estado"] = (200, "", "Column is locked")
        dicho = self.cae("MONDAY_NO_CONSTA", self.sube, self.PAGO)
        self.assertIn("Subido «captura 1.png»", dicho)
        self.assertIn("No vuelvas a subir el archivo", dicho)

    def test_when_in_doubt_it_does_not_choose(self):
        self.manda()
        self.assertIn("«Torre Norte, etapa 2» [10004]", self.cae("MONDAY_VARIAS", mt.detalle, {**self.PAGO, "tarea": "torre"}))
        self.assertIn("«Torre Norte»", mt.detalle({**self.PAGO, "tarea": "Torre Norte"}), "el nombre justo sí es uno")
        self.cae("MONDAY_TAREA", mt.detalle, {**self.PAGO, "tarea": "Planta 2"})
        self.assertIn("Pendiente, Facturado, Pagado", self.cae("MONDAY_ESTADOS", mt.detalle, {**self.PAGO, "cambios": [{"columna": "Pago", "valor": "Abonado"}]}))
        self.api.enteros["101"]["columns"].append({"id": "comp2", "title": "Planos", "type": "file", "archived": False, "settings": {}})
        self.cae("MONDAY_COLUMNA", mt.detalle, self.PAGO)
        self.assertIn("«Planos»", mt.detalle({**self.PAGO, "columna": "planos"}))

    def test_without_a_column_for_files_it_goes_in_a_comment(self):
        self.manda()
        orden = {"tablero": "Compras", "tarea": "20001", "archivo": "imagen", "comentario": "Pagado <hoy>"}
        self.assertIn("en un comentario", mt.detalle(orden))
        self.sube(orden)
        self.assertEqual(self.api.puesto[0][2], {"i": "20001", "b": "Pagado &lt;hoy&gt;"})
        self.assertEqual(self.api.subido[0][:2], ("comentario", self.api.escrito()["20001"][0]["id"]))

    def test_which_image_and_for_how_long(self):
        self.cae("SUBE_NADA", mt.detalle, self.PAGO)
        taller.pon(png(4), "uno"), taller.pon(png(5), "dos")
        taller.toma()
        taller.toma()                                          # el turno siguiente no trae ninguna: siguen siendo las de antes
        self.assertEqual([mt._el_archivo(x)[0] for x in ("imagen", "imagen 1", "la imagen 2")], ["dos.png", "uno.png", "dos.png"])
        self.cae("SUBE_NADA", mt._el_archivo, "imagen 3")
        taller._ULTIMAS["cuando"] -= taller.DURAN + 1
        self.cae("SUBE_NADA", mt._el_archivo, "imagen")

    def test_a_file_of_this_pc_with_the_same_limits_as_always(self):
        aqui = tempfile.TemporaryDirectory()
        self.addCleanup(aqui.cleanup)
        casa = Path(aqui.name).resolve()
        (casa / "Downloads").mkdir(parents=True)
        (casa / "Downloads" / "pago ñandú.pdf").write_bytes(b"%PDF-1.4 x")
        (casa / "Downloads" / "malo.exe").write_bytes(b"MZ")
        (casa / "AppData").mkdir()
        (casa / "AppData" / "x.pdf").write_bytes(b"%PDF")
        with mock.patch.object(Path, "home", return_value=casa):
            self.sube({**self.PAGO, "archivo": str(casa / "Downloads" / "pago ñandú.pdf")})
            self.assertEqual(self.api.subido[0][3:], ("pago ñandú.pdf", b"%PDF-1.4 x", "application/pdf"))
            self.cae("SUBE_TIPO", mt.detalle, {**self.PAGO, "archivo": str(casa / "Downloads" / "malo.exe")})
            self.cae("RUTA_VETADA", mt.detalle, {**self.PAGO, "archivo": str(casa / "AppData" / "x.pdf")})
            self.cae("RUTA_FUERA", mt.detalle, {**self.PAGO, "archivo": str(casa.parent)})

    def test_from_the_window(self):
        mt.ver("101")
        d = mt.sube_de_ventana("101", "10002", "comp", "C:\\x\\pago.png", png())
        self.assertEqual(d["fila"]["celdas"]["comp"]["archivos"], ["orden.pdf", "C:_x_pago.png"])
        self.cae("SUBE_TIPO", mt.sube_de_ventana, "101", "10002", "comp", "x.bat", b"x")
        self.cae("MONDAY_COLUMNA", mt.sube_de_ventana, "101", "10002", "pago", "x.png", png())
        self.cae("MONDAY_TAREA", mt.sube_de_ventana, "101", "20001", "comp", "x.png", png())

    def test_a_name_cannot_break_the_form(self):
        cuerpo, _ = monday_api._formulario("q", {}, ('a"\r\nX: 1.png', b"d", "image/png"))
        self.assertIn(b'filename="a%22X: 1.png"\r\nContent-Type: image/png', cuerpo)

    def test_with_claude_it_waits_for_the_click_and_then_the_window_goes_there(self):
        self.manda()
        red, vistos = Red(respuesta([{"type": "tool_use", "id": "t1", "name": "monday_subir", "input": self.PAGO}], "tool_use"), respuesta([{"type": "text", "text": "¿Lo subo?"}]), respuesta([{"type": "text", "text": "Listo."}])), []
        a = agente.Agente(cliente=red.cliente())
        a.turno("Llegó el pago del hospital, súbelo", vistos.append)
        permiso = next(x for x in vistos if x["t"] == "permiso")
        self.assertIn("Hospital de Talca", json.dumps(permiso, ensure_ascii=False))
        self.assertEqual(self.api.subido, [])
        a.decide(next(iter(a.pendientes)), True, vistos.append)
        hecho = next(x for x in vistos if x.get("tablero"))
        self.assertEqual((hecho["tema"], hecho["tablero"], hecho["tarea_de_monday"], hecho["breve"]), ("monday", "101", "10001", True))
        self.assertEqual(self.fila("10001")["pago"], "Pagado")


class UltimoTests(unittest.TestCase):
    def test_the_last_screenshot(self):
        with tempfile.TemporaryDirectory() as d:
            casa = Path(d).resolve()
            fotos = casa / "Pictures" / "Screenshots"
            fotos.mkdir(parents=True)
            for i, n in enumerate(("vieja.png", "nueva.png")):
                (fotos / n).write_bytes(b"x")
                os.utime(fotos / n, (1.7e9 + i * 100,) * 2)
            with mock.patch.object(Path, "home", return_value=casa), mock.patch.object(pc, "WINDOWS", False):
                dicho = archivos.buscar("", "capturas")
                self.assertLess(dicho.index("nueva.png"), dicho.index("vieja.png"))
                with self.assertRaises(Fallo):
                    archivos.buscar("")


class MostrarTests(ConTablero):
    def test_show_me_a_board(self):
        herramientas._muestra({"panel": "monday", "cual": "compras"})
        self.assertEqual(vista.toma(), {"tema": "monday", "tablero": "102"})
        lugar.guarda(lugar.MONDAY, {**monday._mapa(), "tableros": [tablero("7", "Uno")]})
        self.cae("MONDAY_NO_HAY", herramientas._muestra, {"panel": "monday", "cual": "Compras"})


if __name__ == "__main__":
    unittest.main()
