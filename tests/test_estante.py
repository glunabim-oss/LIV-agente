"""El panel de archivos: lo último de las carpetas, uno por dentro y a dónde se lleva.

Lo que se vigila: que la ventana solo puede nombrar archivos que este PC le ha enseñado; que no se sale de la carpeta de
usuario ni se entra donde viven las claves, tampoco por un enlace; que nada se mueve, se pisa ni se borra; que lo que
puede ejecutar cosas ni se abre ni se manda; y que a Monday no sube nada sin haber enseñado antes qué se va a hacer.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

from nucleo import archivos, busca, correo, estante, lugar, miniatura, monday, monday_tablero, pc, proyectos, tablero
from nucleo.errores import Fallo
from nucleo.propuesta import Propuesta
from tests.apoyo import casa_de_prueba

PNG = (b"\x89PNG\r\n\x1a\n" + b"".join(len(d).to_bytes(4, "big") + c + d + zlib.crc32(c + d).to_bytes(4, "big") for c, d in (
    (b"IHDR", (40).to_bytes(4, "big") + (30).to_bytes(4, "big") + b"\x08\x02\0\0\0"),
    (b"IDAT", zlib.compress(b"".join(b"\0" + b"\x20\x60\xc0" * 40 for _ in range(30)))), (b"IEND", b""))))


def pdf(*paginas: str) -> bytes:
    """Un PDF de verdad, pequeño, con una línea en cada página."""
    n = len(paginas)
    cosas = [b"<< /Type /Catalog /Pages 2 0 R >>",
             b"<< /Type /Pages /Count %d /Kids [%s] >>" % (n, b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(n))),
             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, texto in enumerate(paginas):
        dibuja = b"BT /F1 24 Tf 40 100 Td (%s) Tj ET" % texto.encode("latin-1")
        cosas += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % (5 + 2 * i),
                  b"<< /Length %d >>\nstream\n%s\nendstream" % (len(dibuja), dibuja)]
    out, donde = b"%PDF-1.4\n", []
    for i, c in enumerate(cosas):
        donde.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i + 1, c)
    tabla = len(out)
    return out + b"xref\n0 %d\n0000000000 65535 f \n" % (len(cosas) + 1) + b"".join(b"%010d 00000 n \n" % d for d in donde) \
        + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(cosas) + 1, tabla)


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.casa = Path(tempfile.mkdtemp(prefix="liv-estante-")).resolve()
        self.addCleanup(shutil.rmtree, self.casa, True)
        self.sitios = {"descargas": self.casa / "Descargas", "escritorio": self.casa / "Escritorio", "documentos": self.casa / "Documentos"}
        for s in self.sitios.values():
            s.mkdir()
        self.obra = self.casa / "Documentos" / "P-010 Hospital"
        (self.obra / "Planos").mkdir(parents=True)
        self.lanzado = []
        for donde, que, por in ((archivos, "casa", lambda: self.casa), (pc, "carpeta", lambda n: self.sitios.get(pc.clave_de(n) or n)), (pc, "nubes", lambda: []),
                                (pc, "_lanza", lambda ruta, nombre: self.lanzado.append(ruta)), (pc, "nube_fuera", lambda ruta=None: None)):
            p = mock.patch.object(donde, que, por)
            p.start()
            self.addCleanup(p.stop)
        self.pon("Descargas/Despiece.png", PNG, 1)
        self.pon("Descargas/oferta.pdf", pdf("Oferta"), 3)
        self.pon("Documentos/notas.txt", "Llamar a Ángel".encode(), 5)
        self.pon("Documentos/P-010 Hospital/Planos/CL-03_Rev01.pdf", pdf("uno"), 8)
        self.pon("Documentos/P-010 Hospital/Planos/CL-03_Rev02.pdf", pdf("dos"), 6)
        proyectos.pon("Hospital de Talca", "Acme", "P-010", None, "", str(self.obra))
        proyectos.pon("Nave Hidrotec")
        self.obra_n = next(p["id"] for p in proyectos._todo()["proyectos"] if p["carpeta"])
        estante.olvida()
        estante._DADOS.clear()

    def pon(self, rel, dato, horas=1.0):
        ruta = self.casa / rel
        ruta.write_bytes(dato)
        os.utime(ruta, (time.time() - horas * 3600,) * 2)
        return ruta

    def hay(self, **dato):
        return estante.desde_ventana(dato)["archivos"]

    def nombres(self, **dato):
        return [a["nombre"] for a in self.hay(**dato)]

    def id(self, nombre):
        return next(a["id"] for a in self.hay() if a["nombre"] == nombre)

    def falla(self, codigo, **dato):
        with self.assertRaises(Fallo) as caso:
            estante.desde_ventana(dato)
        self.assertEqual(caso.exception.code, codigo)


class ListaTests(Caso):
    def test_the_newest_of_every_folder_comes_first_and_each_says_where_it_is(self):
        self.assertEqual([(a["nombre"], a["donde"]) for a in self.hay()],
                         [("Despiece.png", "Descargas"), ("oferta.pdf", "Descargas"), ("notas.txt", "Documentos"),
                          ("CL-03_Rev02.pdf", "Hospital de Talca / Planos"), ("CL-03_Rev01.pdf", "Hospital de Talca / Planos")])

    def test_a_project_file_inside_documents_is_listed_once_and_as_the_projects(self):
        suyos = self.hay(ver="proyecto", proyecto=str(self.obra_n))
        self.assertEqual([a["nombre"] for a in suyos], ["CL-03_Rev02.pdf", "CL-03_Rev01.pdf"])
        self.assertEqual({a["proyecto"] for a in suyos}, {self.obra_n})

    def test_it_is_searched_by_name_extension_or_project_without_minding_accents(self):
        self.assertEqual(self.nombres(busca="hospital cl-03"), ["CL-03_Rev02.pdf", "CL-03_Rev01.pdf"])
        self.assertEqual(self.nombres(busca="PDF"), ["oferta.pdf", "CL-03_Rev02.pdf", "CL-03_Rev01.pdf"])
        self.assertEqual(self.nombres(busca="nada de esto"), [])

    def test_a_kind_can_be_chosen(self):
        self.assertEqual(self.nombres(clase="fotos"), ["Despiece.png"])
        self.assertEqual(self.nombres(clase="word"), ["notas.txt"])
        self.assertEqual(self.nombres(clase="lo que sea"), [])

    def test_searching_everything_finds_what_is_deeper_than_the_usual_look(self):
        hondo = self.casa / "Documentos" / "a" / "b" / "c" / "d" / "e" / "f" / "g"
        hondo.mkdir(parents=True)
        (hondo / "perdido.dwg").write_bytes(b"x")
        self.assertEqual(self.nombres(busca="perdido"), [])
        self.assertEqual(self.nombres(busca="perdido", fondo=True), ["perdido.dwg"])

    def test_the_projects_with_and_without_folder_are_told_apart(self):
        d = estante.desde_ventana({})
        self.assertEqual([(p["nombre"], p["carpeta"], p["hay"]) for p in d["proyectos"]], [("Hospital de Talca", "P-010 Hospital", 2)])
        self.assertEqual([p["nombre"] for p in d["sin_carpeta"]], ["Nave Hidrotec"])
        self.assertEqual([c["nombre"] for c in d["carpetas"]], ["Descargas", "Escritorio", "Documentos"])

    def test_no_path_ever_reaches_the_window(self):
        clave = self.id("CL-03_Rev01.pdf")
        for d in (estante.desde_ventana({}), estante.desde_ventana({"hace": "ficha", "id": clave})):
            self.assertNotIn(str(self.casa).replace("\\", "\\\\"), json.dumps(d))

    def test_a_star_is_kept_and_a_favourite_that_is_gone_is_not_listed(self):
        clave = self.id("oferta.pdf")
        self.assertTrue(estante.desde_ventana({"hace": "estrella", "id": clave, "si": True})["favorito"])
        self.assertEqual(self.nombres(ver="favoritos"), ["oferta.pdf"])
        self.assertEqual([a["favorito"] for a in self.hay()][:2], [False, True])
        tablero.anota_archivo(self.casa / "Documentos" / "notas.txt", "leído")          # lo demas del tablero no se los lleva
        self.assertEqual(self.nombres(ver="favoritos"), ["oferta.pdf"])
        (self.casa / "Descargas" / "oferta.pdf").unlink()
        self.assertEqual(self.nombres(ver="favoritos"), [])

    def test_the_search_box_answers_with_what_is_known_and_the_key_opens_it(self):
        estante.desde_ventana({})
        uno = next(x for x in busca.busca("despiece") if x["que"] == "archivo")
        self.assertEqual((uno["t"], uno["d"]), ("Despiece.png", "Descargas"))
        self.assertEqual(estante.ficha(uno["n"])["nombre"], "Despiece.png")


class LimitesTests(Caso):
    def test_a_key_that_was_never_given_opens_nothing(self):
        for clave in ("", None, "0" * 16, str(self.casa / "Documentos" / "notas.txt")):
            for hace in ("ficha", "abre", "carpeta", "estrella", "copia", "correo", "monday"):
                if hace != "carpeta" or clave:
                    self.falla("ARCHIVO_NADA", hace=hace, id=clave, proyecto=self.obra_n)
        self.assertEqual(self.lanzado, [])

    def test_a_file_that_becomes_forbidden_is_refused_even_with_its_key(self):
        clave = estante._clave(self.casa / "AppData" / "secreto.txt")
        (self.casa / "AppData").mkdir()
        (self.casa / "AppData" / "secreto.txt").write_text("x", encoding="utf-8")
        self.falla("RUTA_VETADA", hace="ficha", id=clave)
        self.falla("RUTA_FUERA", hace="ficha", id=estante._clave(Path(tempfile.gettempdir()) / "otro.txt"))

    @unittest.skipIf(os.name == "nt", "crear enlaces en Windows pide permisos")
    def test_a_link_to_somewhere_else_is_not_followed(self):
        fuera = Path(tempfile.mkdtemp(prefix="liv-fuera-"))
        self.addCleanup(shutil.rmtree, fuera, True)
        (fuera / "ajeno.txt").write_text("x", encoding="utf-8")
        (self.casa / "Descargas" / "atajo").symlink_to(fuera)
        (self.casa / "Descargas" / "atajo.txt").symlink_to(fuera / "ajeno.txt")
        self.assertEqual([n for n in self.nombres() if "a" == n[0]], [])

    def test_what_can_run_things_is_not_opened_previewed_or_sent(self):
        self.pon("Descargas/instala.exe", b"MZ", .5)
        clave = self.id("instala.exe")
        f = estante.ficha(clave)
        self.assertEqual((f["abre"], f["vista"]), (False, ""))
        self.falla("ARCHIVO_PELIGRO", hace="abre", id=clave)
        self.falla("ADJUNTO_PELIGRO", hace="correo", id=clave)
        with self.assertRaises(Fallo):
            estante.vista(clave)
        self.assertEqual(self.lanzado, [])

    def test_only_the_usual_folders_are_opened_by_name(self):
        self.assertIn("Descargas", estante.desde_ventana({"hace": "carpeta", "carpeta": "descargas"})["dice"])
        self.falla("CARPETA_NADA", hace="carpeta", carpeta=str(self.casa / "AppData"))
        self.falla("CARPETA_NADA", hace="carpeta", carpeta="musica")
        self.assertEqual(self.lanzado, [str(self.sitios["descargas"])])


class FichaTests(Caso):
    def test_the_revision_comes_from_the_name_and_a_newer_one_is_pointed_out(self):
        f = estante.ficha(self.id("CL-03_Rev01.pdf"))
        self.assertEqual((f["revision"], f["nueva"]["nombre"], f["proyecto"]["nombre"]), ("1", "CL-03_Rev02.pdf", "Hospital de Talca"))
        self.assertEqual([o["nombre"] for o in f["otras"]], ["CL-03_Rev02.pdf"])
        f = estante.ficha(f["nueva"]["id"])
        self.assertEqual((f["revision"], f["nueva"]), ("2", None))
        self.assertEqual(estante.ficha(self.id("oferta.pdf"))["revision"], "")

    def test_text_is_shown_as_text_and_a_picture_as_it_is(self):
        f = estante.ficha(self.id("notas.txt"))
        self.assertEqual((f["vista"], f["texto"]), ("texto", "Llamar a Ángel"))
        self.assertEqual(estante.vista(self.id("Despiece.png")), (PNG, "image/png", 1))

    def test_a_picture_is_served_by_what_it_is_and_not_by_its_name(self):
        self.pon("Descargas/falsa.png", b"<script>alert(1)</script>", .2)
        with mock.patch.object(miniatura, "saca", side_effect=Fallo("nada", "VISTA_NADA", 415)) as saca, self.assertRaises(Fallo):
            estante.vista(self.id("falsa.png"))
        self.assertEqual(saca.call_count, 1)

    def test_a_file_only_in_the_cloud_is_not_brought_down_just_to_look(self):
        with mock.patch.object(pc, "sin_bajar", lambda ruta: True), mock.patch.object(archivos, "leer", side_effect=AssertionError):
            f = estante.ficha(self.id("notas.txt"))
            self.assertEqual(f["vista"], "")
            self.assertIn("nube", f["porque"])
            with self.assertRaises(Fallo):
                estante.vista(self.id("Despiece.png"))

    def test_a_page_of_a_pdf_is_asked_by_its_number(self):
        with mock.patch.object(miniatura, "saca", return_value=(PNG, 7)) as saca:
            self.assertEqual(estante.vista(self.id("oferta.pdf"), 3), (PNG, "image/png", 7))
            estante.vista(self.id("oferta.pdf"), "../x")
        self.assertEqual([c.args[1] for c in saca.call_args_list], [3, 1])


class LlevarTests(Caso):
    def test_a_copy_goes_to_the_project_and_nothing_is_moved_or_overwritten(self):
        clave = self.id("oferta.pdf")
        r = estante.desde_ventana({"hace": "copia", "id": clave, "proyecto": self.obra_n})
        self.assertIn("Hospital de Talca", r["dice"])
        self.assertTrue((self.casa / "Descargas" / "oferta.pdf").is_file())
        self.assertEqual((self.obra / "oferta.pdf").read_bytes(), pdf("Oferta"))
        self.pon("Descargas/oferta.pdf", b"otra", 0)
        estante.desde_ventana({"hace": "copia", "id": clave, "proyecto": self.obra_n})
        self.assertEqual((self.obra / "oferta.pdf").read_bytes(), pdf("Oferta"))
        self.assertEqual((self.obra / "oferta (2).pdf").read_bytes(), b"otra")
        self.assertEqual({n for n in self.nombres(ver="proyecto") if "oferta" in n}, {"oferta.pdf", "oferta (2).pdf"})
        self.falla("ARCHIVO_YA", hace="copia", id=self.id("CL-03_Rev01.pdf"), proyecto=self.obra_n)

    def test_it_is_put_ready_for_the_next_mail_and_not_sent(self):
        with mock.patch.object(correo, "adjunta", side_effect=lambda nombre, datos, ruta="": {"archivos": [nombre, len(datos), Path(ruta).name]}) as pon:
            self.assertEqual(estante.desde_ventana({"hace": "correo", "id": self.id("Despiece.png")}), {"archivos": ["Despiece.png", len(PNG), "Despiece.png"]})
        self.assertEqual(pon.call_count, 1)

    def test_monday_first_shows_the_plan_and_only_uploads_with_the_second_click(self):
        clave = self.id("oferta.pdf")
        self.falla("ARCHIVO_PLAN", hace="monday", id=clave, tablero="1", tarea="71", hazlo=True)
        with mock.patch.object(monday_tablero, "propone", return_value=Propuesta.de("Subir: oferta.pdf")) as plan, \
                mock.patch.object(monday_tablero, "sube", return_value="Subido.") as sube:
            self.assertEqual(estante.desde_ventana({"hace": "monday", "id": clave, "tablero": "1", "tarea": "71"}), {"plan": "Subir: oferta.pdf"})
            self.assertEqual(estante.desde_ventana({"hace": "monday", "id": clave, "tablero": "1", "tarea": "71", "hazlo": "si"}), {"plan": "Subir: oferta.pdf"})
            sube.assert_not_called()
            self.assertEqual(estante.desde_ventana({"hace": "monday", "id": clave, "tablero": "1", "tarea": "71", "hazlo": True}), {"dice": "Subido."})
        self.assertEqual(sube.call_args.args[0], {"tablero": "1", "tarea": "71", "archivo": str(self.casa / "Descargas" / "oferta.pdf")})
        self.assertEqual(plan.call_count, 2)
        self.falla("ARCHIVO_PLAN", hace="monday", id=clave, tablero="1", tarea="71", hazlo=True)

    def test_the_monday_search_brings_only_tasks_of_monday(self):
        partes = [{"tareas": [{"id": "71", "t": "1", "nombre": "Oferta de clima", "tablero": "Torre Norte", "quien": "Ana Ruiz"}]}]
        estante.desde_ventana({})
        with mock.patch.object(monday, "conectado", lambda: True), mock.patch.object(monday, "_partes", lambda: partes), mock.patch.object(monday, "_tableros", lambda: []):
            self.assertEqual([x["que"] for x in busca.busca("oferta", "monday")], ["monday"])
            self.assertIn("archivo", [x["que"] for x in busca.busca("oferta")])


class ElegirTests(Caso):
    def test_what_the_person_clicks_wins_over_the_last_project_liv_touched(self):
        otro = next(p["id"] for p in proyectos._todo()["proyectos"] if p["nombre"] == "Nave Hidrotec")
        proyectos._apunta_ultimo(self.obra_n)
        self.assertEqual(proyectos.panel(otro)["ficha"]["nombre"], "Hospital de Talca")
        self.assertEqual(proyectos.panel(otro, "clic")["ficha"]["nombre"], "Nave Hidrotec")


class MiniaturaTests(Caso):
    @unittest.skipIf(pc.WINDOWS, "lo que pasa donde no hay Windows")
    def test_elsewhere_it_says_so_and_runs_nothing(self):
        with mock.patch.object(subprocess, "run", side_effect=AssertionError), self.assertRaises(Fallo) as caso:
            miniatura.saca(self.casa / "Descargas" / "oferta.pdf")
        self.assertEqual(caso.exception.code, "VISTA_WINDOWS")

    def test_the_file_name_never_goes_inside_the_script(self):
        ruta = self.pon("Descargas/a' ; calc ; '.pdf", pdf("x"))
        vistos = []

        def corre(orden, env, **k):
            vistos.append((orden, env))
            Path(env["LIV_SALE"]).write_bytes(PNG)
            return subprocess.CompletedProcess(orden, 0, b"4", b"")
        with mock.patch.object(pc, "WINDOWS", True), mock.patch.object(pc, "SIN_VENTANA", 0), mock.patch.object(subprocess, "run", corre):
            miniatura._VISTAS.clear()
            self.assertEqual(miniatura.saca(ruta, 2), (PNG, 4))
            self.assertEqual(miniatura.saca(ruta, 2), (PNG, 4))
        self.assertEqual(len(vistos), 1, "la segunda vez no se vuelve a sacar")
        self.assertNotIn("calc", " ".join(vistos[0][0]))
        self.assertEqual((vistos[0][1]["LIV_FOTO"], vistos[0][1]["LIV_PAGINA"]), (str(ruta), "2"))
        self.assertEqual(list(lugar.CAPTURAS.glob("vista-*")), [], "no deja imágenes sueltas")

    @unittest.skipUnless(pc.WINDOWS, "lo hace Windows")
    def test_windows_really_draws_a_page_and_says_how_many_there_are(self):
        ruta = self.pon("Descargas/tres hojas ñ.pdf", pdf("primera", "segunda", "tercera"))
        datos, paginas = miniatura._pide(miniatura.PAGINA, ruta, 800, 2)
        self.assertEqual((datos[:8], paginas), (miniatura.PNG, 3))
        self.assertEqual(int.from_bytes(datos[16:20], "big"), 800)
        self.assertNotEqual(datos, miniatura._pide(miniatura.PAGINA, ruta, 800, 1)[0])

    @unittest.skipUnless(pc.WINDOWS, "lo hace Windows")
    def test_windows_really_gives_the_thumbnail_of_the_explorer(self):
        datos, _ = miniatura._pide(miniatura.MINIATURA, self.casa / "Descargas" / "Despiece.png", 256)
        self.assertEqual(datos[:8], miniatura.PNG)
        self.assertEqual(miniatura._pide(miniatura.MINIATURA, self.pon("Descargas/raro.zzz", b"nada"), 256)[0], b"")


if __name__ == "__main__":
    unittest.main()
