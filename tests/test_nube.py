"""La LIV del servidor: quien entra, que se le deja hacer, y los mismos datos que en el PC.

El servidor es el de verdad, en otro proceso y con su propia carpeta; el PC es esta prueba. Lo que no hay es HTTPS: eso lo pone Caddy.
"""
import base64
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from nucleo import aparatos, avisos, cofre, control, correo, en_nube, enlace, gemela, herramientas, lote, lugar, memoria, mezcla, nube, porton, proyectos, recados, servidor, sitios, tareas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, png

CUENTA = {"direccion": "ana@prueba.test", "secreto": "x", "imap": ["imap.prueba.test", 993], "smtp": ["smtp.prueba.test", 465, "ssl"]}

RAIZ = Path(__file__).resolve().parent.parent
try:
    from cryptography.fernet import Fernet
except ImportError:                               # solo lo lleva el servidor
    Fernet = None
HAY_SERVIDOR = Fernet is not None and os.name != "nt"


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Navegador:
    """Una ventana: guarda sus galletas y dice de que pagina viene."""

    def __init__(self, base, origen=None):
        self.base, self.origen, self.galletas, self.clave = base, base if origen is None else origen, {}, ""

    def pide(self, ruta, dato=None, metodo="POST", **mas):
        cab = {"Content-Type": "application/json", **({"Origin": self.origen} if self.origen else {}), "X-Liv": self.clave, **mas}
        if self.galletas:
            cab["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.galletas.items())
        crudo = None if metodo == "GET" else json.dumps(dato or {}).encode()

        class Quieto(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *_):
                return None
        try:
            r = urllib.request.build_opener(Quieto).open(urllib.request.Request(self.base + ruta, crudo, cab, method=metodo), timeout=20)
        except urllib.error.HTTPError as exc:
            r = exc
        with r:
            for g in r.headers.get_all("Set-Cookie") or []:
                nombre, valor = g.split(";")[0].split("=", 1)
                self.galletas[nombre] = valor
            self.cab, cuerpo = r.headers, r.read()
        try:
            return r.status, json.loads(cuerpo)
        except ValueError:
            return r.status, cuerpo


@unittest.skipUnless(HAY_SERVIDOR, "el servidor es Linux, con su paquete de cifrado")
class Casa(unittest.TestCase):
    """Un servidor de verdad por clase."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="liv-servidor-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, True)
        (cls.dir / "llave").write_bytes(Fernet.generate_key())
        cls.base = f"http://127.0.0.1:{(p := puerto_libre())}"
        cls.entorno = {**{k: v for k, v in os.environ.items() if k in ("PATH", "PYTHONPATH", "LANG", "TMPDIR")}, "HOME": str(cls.dir), "LOCALAPPDATA": str(cls.dir), "LIV_LLAVE": str(cls.dir / "llave"),
                       "LIV_DIRECCION": cls.base, "LIV_PUERTO": str(p), "PYTHONDONTWRITEBYTECODE": "1"}
        cls.proceso = subprocess.Popen([sys.executable, str(RAIZ / "liv_nube.py")], env=cls.entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        cls.addClassCleanup(cls.proceso.stdout.close)
        cls.addClassCleanup(cls.proceso.wait, 20)
        cls.addClassCleanup(cls.proceso.terminate)
        hasta = time.monotonic() + 40
        while True:
            try:
                urllib.request.urlopen(cls.base + "/", timeout=2).close()
                return
            except OSError:
                if cls.proceso.poll() is not None or time.monotonic() > hasta:
                    raise AssertionError("el servidor no arranca: " + (cls.proceso.stdout.read().decode() if cls.proceso.poll() is not None else "callado")) from None
                time.sleep(0.1)

    def codigo(self, *clase):
        dicho = subprocess.run([sys.executable, str(RAIZ / "liv_nube.py"), "codigo", *clase], env=self.entorno, capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL).stdout
        return re.search(r"\b[A-Z2-9]{5}-[A-Z2-9]{5}\b", dicho)[0]

    def dentro(self):
        n = Navegador(self.base)
        estado, got = n.pide("/entra/alta", {"codigo": self.codigo(), "nombre": "Tablet", "pin": "482915", "zona": "America/Santiago"})
        self.assertEqual(estado, 200, got)
        n.clave = got["clave"]
        return n

    def fichero(self, nombre):
        return next(self.dir.glob(f"GELA/*/agente/{nombre}"))


class EntrarTests(Casa):
    def test_a_stranger_sees_only_the_door(self):
        n = Navegador(self.base)
        estado, pagina = n.pide("/", metodo="GET")
        self.assertEqual(estado, 200)
        self.assertNotIn(b"puente.js", pagina)
        manifiesto = n.pide("/liv.webmanifest", metodo="GET")[1]
        for pagina in ((RAIZ / "ui" / "entrada.html").read_bytes(), porton.DE_APP[1]):       # sin la barra del navegador, aunque quede como acceso directo
            for lleva in (b'rel="manifest"', b'name="mobile-web-app-capable" content="yes"', b'name="apple-mobile-web-app-capable" content="yes"'):
                self.assertIn(lleva, pagina)
        self.assertEqual((manifiesto["display"], n.pide("/pantalla.js", metodo="GET")[0]), ("fullscreen", 200))
        for icono in manifiesto["icons"]:             # sin ellos la tablet no deja instalarla como app
            self.assertEqual(n.pide(icono["src"], metodo="GET")[0], 200, icono["src"])
        for ruta in ("/liv", "/puente.js", "/index.html", "/liv_nube.py", "/../nucleo/lugar.py"):
            self.assertEqual(n.pide(ruta, metodo="GET")[0], 303, ruta)
        for ruta in ("/api/estado", "/api/turno", "/api/permiso", "/api/salir"):
            self.assertEqual(n.pide(ruta)[0], 401, ruta)
        for ruta in ("/gemela/estado", "/gemela/dame", "/gemela/claves", "/gemela/aparatos"):
            self.assertEqual(n.pide(ruta, {"cual": "TAREAS"})[0], 403, ruta)
            self.assertEqual(n.pide(ruta, Authorization="Bearer nada")[0], 403, ruta)
        self.assertEqual({k: v for k, v in n.pide("/entra/estado")[1].items() if k != "app"}, {"aparato": "", "clave": ""})

    def test_what_a_stranger_sends_is_not_even_read(self):
        with socket.create_connection(("127.0.0.1", int(self.base.rsplit(":", 1)[1])), timeout=10) as s:
            s.sendall(f"POST /api/turno HTTP/1.1\r\nHost: x\r\nOrigin: {self.base}\r\nContent-Length: 8000000\r\n\r\n".encode())
            self.assertIn(b" 401 ", s.recv(200))

    def test_a_code_works_once_and_the_device_enters_with_its_pin(self):
        codigo, n = self.codigo(), Navegador(self.base)
        for pin, que in (("12", "PIN_CORTO"), ("111111", "PIN_FACIL"), ("123456", "PIN_FACIL"), ("abcdef", "PIN_CORTO")):
            self.assertEqual(n.pide("/entra/alta", {"codigo": codigo, "pin": pin})[1]["codigo"], que)
        estado, got = n.pide("/entra/alta", {"codigo": codigo.lower().replace("-", " "), "nombre": "Tablet", "pin": "482915"})
        self.assertEqual(estado, 200, got)
        self.assertTrue(all(x in n.cab.get_all("Set-Cookie")[0] for x in ("__Host-", "Secure", "HttpOnly", "SameSite=Strict")))
        n.clave = got["clave"]
        self.assertEqual(n.pide("/api/estado")[0], 200)
        self.assertEqual(n.pide("/liv", metodo="GET")[0], 200)
        otro = Navegador(self.base)
        self.assertEqual(otro.pide("/entra/alta", {"codigo": codigo, "pin": "482915"})[1]["codigo"], "CODIGO_NO")
        n.pide("/entra/sal")
        self.assertEqual(n.pide("/api/estado")[0], 401)
        self.assertEqual(n.pide("/entra/pin", {"pin": "482916"})[1]["codigo"], "PIN_NO")
        self.assertEqual(n.pide("/entra/pin", {"pin": "482915"})[0], 200)
        self.assertEqual(n.pide("/api/estado")[0], 200)

    def test_five_wrong_pins_and_the_device_is_out_even_with_the_good_one(self):
        n = self.dentro()
        n.pide("/entra/sal")
        dichos = [n.pide("/entra/pin", {"pin": "000001"})[1]["codigo"] for _ in range(5)]
        self.assertEqual(dichos, ["PIN_NO"] * 4 + ["APARATO_NO"])
        self.assertEqual(n.pide("/entra/pin", {"pin": "482915"})[1]["codigo"], "APARATO_NO")

    def test_another_web_cannot_use_an_open_session(self):
        n = self.dentro()
        for origen in ("https://malo.example", "null", ""):
            otra = Navegador(self.base, origen)
            otra.galletas, otra.clave = dict(n.galletas), n.clave
            self.assertEqual(otra.pide("/api/estado")[0], 403, origen)
            self.assertEqual(otra.pide("/entra/pin", {"pin": "482915"})[0], 403, origen)
        sin_clave = Navegador(self.base)
        sin_clave.galletas = dict(n.galletas)
        self.assertEqual(sin_clave.pide("/api/estado")[0], 403)

    def test_a_removed_device_is_out_at_once(self):
        n, otra = self.dentro(), self.dentro()
        este = next(a for a in otra.pide("/api/nube")[1]["aparatos"] if a["este"])
        self.assertEqual(n.pide("/api/nube", {"quita": este["id"]})[0], 200)
        self.assertEqual(otra.pide("/api/estado")[0], 401)
        self.assertEqual(n.pide("/api/estado")[0], 200)

    def test_no_key_nor_pin_is_kept_as_it_is(self):
        n = self.dentro()
        crudo = self.fichero("aparatos.json").read_text(encoding="utf-8")
        for secreto in ("482915", *n.galletas.values(), n.clave):
            self.assertNotIn(secreto, crudo)

    def test_what_needs_the_pc_says_so(self):
        n = self.dentro()
        for ruta, dato in (("archivos", {}), ("tablero_abre", {}), ("sonido", {}), ("maqueta", {}), ("salir", {}), ("correo_adjunto", {}), ("programa", {"que": "vuelve"}), ("modo", {"modo": "local"}),
                           ("conexion", {"programa": "autocad", "hace": "conecta"}), ("no_existe", {})):
            estado, got = n.pide("/api/" + ruta, dato)
            self.assertEqual((estado, got.get("codigo")), (409, "SOLO_EN_EL_PC"), ruta)
        got = n.pide("/api/estado")[1]
        self.assertTrue(got["nube"])
        self.assertIsNone(got["enlace"])

    def test_the_hour_is_the_persons(self):
        self.dentro()
        self.assertEqual(json.loads(self.fichero("ajustes.json").read_text(encoding="utf-8"))["zona"], "America/Santiago")


class GemelaTests(Casa):
    """El PC (esta prueba) y el servidor, con los mismos datos."""

    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(lugar.hueco, None)
        self.addCleanup(gemela.enlazado, False)
        self.addCleanup(enlace.DICE.clear)
        n = self.dentro()
        for a in n.pide("/api/nube")[1]["aparatos"]:
            if not a["este"]:
                n.pide("/api/nube", {"quita": a["id"]})
        self.n = n
        for nombre in gemela.COMPARTE:             # cada prueba, con el servidor sin nada de la anterior
            (n_ := lugar.casa(self.dir) / "agente" / getattr(lugar, nombre).name).unlink(missing_ok=True)
        shutil.rmtree(n_.parent / "reuniones", ignore_errors=True)

    def enlaza(self):
        enlace.enlaza(self.base, self.codigo("pc"))

    def vuelta(self):
        for _ in range(5):
            if enlace.vuelta():
                return
        self.fail("no se ponen de acuerdo")

    def alli(self, nombre):
        return enlace._al_mio("dame", {"cual": nombre})["dato"]

    def test_what_each_one_does_reaches_the_other_and_nothing_is_lost(self):
        tareas.desde_ventana({"pon": "Comprar tornillos"})
        self.enlaza()
        self.assertTrue(enlace.puesto(), "el servidor estaba vacio: se llena con lo de este PC")
        self.vuelta()
        self.assertEqual([t["texto"] for t in self.alli("TAREAS")["tareas"]], ["Comprar tornillos"])
        # A la vez, sin hablarse: cada uno apunta una, y el servidor marca hecha la primera.
        tareas.desde_ventana({"pon": "Llamar a Marta"})
        uno = self.alli("TAREAS")["tareas"][0]["id"]
        self.assertEqual(self.n.pide("/api/tarea", {"pon": "Pedir la oferta"})[0], 200)
        self.assertEqual(self.n.pide("/api/tarea", {"n": uno, "hecha": True})[0], 200)
        self.vuelta()
        aqui = lugar.lee(lugar.TAREAS, {})["tareas"]
        self.assertEqual(sorted(t["texto"] for t in aqui), ["Comprar tornillos", "Llamar a Marta", "Pedir la oferta"])
        self.assertTrue(next(t for t in aqui if t["id"] == uno)["hecha"])
        self.assertEqual(len({t["id"] for t in aqui}), 3, "nadie comparte numero")
        self.assertEqual(self.alli("TAREAS"), lugar.lee(lugar.TAREAS, {}))
        # Y lo borrado en uno se va del otro.
        cual = next(t["id"] for t in aqui if t["texto"] == "Pedir la oferta")
        tareas.desde_ventana({"n": cual, "quita": True})
        self.vuelta()
        self.assertEqual(len(self.alli("TAREAS")["tareas"]), 2)
        enlace.suelta()

    def test_the_signature_is_one_and_the_same_everywhere(self):
        logo, otro = png(640, 200), png(900, 300)
        alli = lambda: (self.alli("FIRMAS") or {}).get("firmas")
        lugar.guarda(lugar.CORREO, CUENTA)
        correo.pon_firma(logo)
        self.enlaza()
        self.vuelta()
        self.assertEqual(alli()["ana@prueba.test"], {"imagen": base64.b64encode(logo).decode(), "muestra": 400})
        # En la tablet cambia el tamaño y en el PC la imagen, sin hablarse: valen las dos cosas.
        en = alli()
        enlace._al_mio("pon", {"cual": "FIRMAS", "era": gemela.marca({"firmas": en}), "dato": {"firmas": {"ana@prueba.test": {**en["ana@prueba.test"], "muestra": 640}}}})
        correo.pon_firma(otro)
        self.vuelta()
        self.assertEqual((correo.firma_imagen()[0], correo.firma()["muestra"]), (otro, 640))
        self.assertEqual(alli(), lugar.lee(lugar.FIRMAS, {})["firmas"])
        # Quitarla aquí la quita allí, y no vuelve.
        correo.quita_firma()
        self.vuelta()
        self.vuelta()
        self.assertEqual((alli(), correo.firma()), ({}, None))
        # Un servidor que aún no la conoce no para lo demás.
        correo.pon_firma(logo)
        tareas.desde_ventana({"pon": "Comprar tornillos"})
        de_verdad = enlace._al_mio

        def de_antes(que, dato=None, **k):
            self.assertNotEqual((dato or {}).get("cual"), "FIRMAS")
            sale = de_verdad(que, dato, **k)
            if que == "estado":
                sale["datos"].pop("FIRMAS")
            return sale
        with mock.patch.object(enlace, "_al_mio", side_effect=de_antes):
            self.vuelta()
        self.assertEqual([t["texto"] for t in self.alli("TAREAS")["tareas"]], ["Comprar tornillos"])
        enlace.suelta()

    def test_choosing_the_data_of_the_server_does_not_lose_the_signature_of_this_pc(self):
        lugar.guarda(lugar.CORREO, CUENTA)
        self.assertEqual(self.n.pide("/api/tarea", {"pon": "Una de alli"})[0], 200)
        tareas.desde_ventana({"pon": "Una de aqui"})
        correo.pon_firma(png(640, 200))
        self.enlaza()
        enlace.usa_los_del_servidor()
        self.vuelta()
        self.assertEqual(correo.firma()["ancho"], 640)
        self.assertIn("ana@prueba.test", self.alli("FIRMAS")["firmas"])
        enlace.suelta()

    def test_the_same_thing_changed_on_both_sides_is_told(self):
        proyectos.pon("Torre Norte", "", "")
        self.enlaza()
        self.vuelta()
        tareas.desde_ventana({"pon": "Revisar ductos"})
        self.vuelta()
        cual = lugar.lee(lugar.TAREAS, {})["tareas"][0]["id"]
        tareas.desde_ventana({"n": cual, "texto": "Revisar ductos del piso 2"})
        self.n.pide("/api/tarea", {"n": cual, "texto": "Revisar ductos del piso 3"})
        self.vuelta()
        self.assertIn("piso 2", self.alli("TAREAS")["tareas"][0]["texto"])
        self.assertTrue(any("Revisar ductos" in d for d in enlace.DICE), enlace.DICE)
        enlace.suelta()

    def test_a_second_pc_with_its_own_data_chooses_first(self):
        tareas.desde_ventana({"pon": "Del primero"})
        self.enlaza()
        self.vuelta()
        enlace.suelta()
        shutil.rmtree(lugar.GEMELA)                # como si fuera otro PC
        lugar.TAREAS.unlink()
        tareas.desde_ventana({"pon": "Del segundo"})
        self.enlaza()
        self.assertFalse(enlace.puesto())
        self.assertTrue(enlace.vuelta())
        self.assertNotIn("Del segundo", json.dumps(self.alli("TAREAS")))
        with mock.patch.object(enlace.copia, "haz") as copia:
            enlace.usa_los_del_servidor()
        copia.assert_called_once()
        self.vuelta()
        aqui = json.dumps(lugar.lee(lugar.TAREAS, {}))
        self.assertIn("Del primero", aqui)
        self.assertNotIn("Del segundo", aqui)
        enlace.suelta()

    def test_a_broken_file_here_does_not_empty_the_other(self):
        memoria.recuerda("Le gusta el café") if hasattr(memoria, "recuerda") else lugar.guarda(lugar.MEMORIA, [{"id": 1, "texto": "Le gusta el café"}])
        self.enlaza()
        self.vuelta()
        antes = self.alli("MEMORIA")
        self.assertTrue(antes)
        lugar.MEMORIA.write_text("{roto", encoding="utf-8")
        self.assertFalse(enlace.vuelta())
        self.assertEqual(self.alli("MEMORIA"), antes)
        enlace.suelta()

    def test_loose_files_go_both_ways_and_a_missing_folder_deletes_nothing(self):
        lugar.SALA.mkdir(parents=True)
        for n in range(8, 48, 8):
            (lugar.SALA / f"r{n}.txt").write_text(f"acta {n}", encoding="utf-8")
        self.enlaza()
        self.vuelta()
        self.assertEqual(len(enlace._al_mio("estado", {})["sueltos"]), 5)
        (lugar.SALA / "r8.txt").unlink()           # una, borrada: se borra
        self.vuelta()
        self.assertEqual(len(enlace._al_mio("estado", {})["sueltos"]), 4)
        shutil.rmtree(lugar.SALA)                  # todas de golpe: no
        lugar.SALA.mkdir()
        (lugar.GEMELA / "sueltos.json").write_text(json.dumps({f"reuniones/r{n}.txt": "x" for n in range(16, 48, 8)}), encoding="utf-8")
        self.vuelta()
        self.assertEqual(len(list(lugar.SALA.glob("*.txt"))), 4)
        for malo in ("reuniones/../../clave.txt", "reuniones/r1.wav", "otra/r1.txt", ""):
            with self.assertRaises(Fallo):
                enlace._al_mio("suelto", {"cual": malo})
        enlace.suelta()

    def test_only_what_is_shared_can_be_read_and_no_key_travels_alone(self):
        self.enlaza()
        for nombre in ("CLAVE", "CORREO", "CONEXIONES", "APARATOS", "AJUSTES", "../clave"):
            with self.assertRaises(Fallo) as mal:
                enlace._al_mio("dame", {"cual": nombre})
            self.assertEqual(mal.exception.code, "GEMELA_NO", nombre)
        with mock.patch.object(nube, "hay_clave", lambda: True), mock.patch.object(cofre, "lee_suelta", lambda _r: "sk-ant-de-prueba-123456"):
            with mock.patch.object(enlace.vozpro, "hay_clave", lambda: False):
                self.assertIn("Claude", enlace.manda_claves())
        crudo = self.fichero("clave.txt").read_text(encoding="utf-8")
        self.assertNotIn("sk-ant", crudo, "alli se guarda cerrada")
        self.assertTrue(self.n.pide("/api/estado")[1]["clave"])
        enlace.suelta()

    def test_a_pc_that_was_removed_is_told_and_changes_nothing(self):
        self.enlaza()
        self.vuelta()
        suyo = next(a for a in self.n.pide("/api/nube")[1]["aparatos"] if a["clase"] == "pc")
        self.n.pide("/api/nube", {"quita": suyo["id"]})
        tareas.desde_ventana({"pon": "Sin servidor"})
        with self.assertRaises(Fallo) as mal:
            enlace.vuelta()
        self.assertEqual(mal.exception.code, "APARATO_NO")
        self.assertIn("Sin servidor", json.dumps(lugar.lee(lugar.TAREAS, {})))

    def test_one_of_the_two_does_the_background_work(self):
        self.assertTrue(gemela.me_toca())
        self.enlaza()
        self.assertFalse(gemela.me_toca(), "hasta que el servidor no se lo da, no")
        self.vuelta()
        self.assertTrue(gemela.me_toca())
        with mock.patch.object(gemela, "CALLADO", 0):
            self.assertFalse(gemela.me_toca(), "sin llegar al servidor, ya lo hace el")
        self.assertLess(gemela.CALLADO + enlace.PLAZO, gemela.VIVO)
        enlace.suelta()
        self.assertTrue(gemela.me_toca())


    def otro_pc(self):
        """La llave de un segundo PC, con la que llamar como si fuera el."""
        got = enlace._pide(self.base, "entra", {"codigo": self.codigo("pc"), "nombre": "Portátil"})
        return lambda que, **dato: enlace._pide(self.base, que, dato, got["llave"])

    def test_two_pcs_on_at_once_and_only_one_does_the_background_work(self):
        self.enlaza()
        self.vuelta()
        otro = self.otro_pc()
        self.assertFalse(otro("estado", lleva=True)["te_toca"])
        self.vuelta()
        self.assertTrue(gemela.me_toca())
        otro("adios")                              # se va el que no lo llevaba: no cambia nada
        self.vuelta()
        self.assertTrue(gemela.me_toca())
        self.assertFalse(otro("estado", lleva=True)["te_toca"])
        enlace._al_mio("adios")                    # se va el que lo llevaba: el siguiente que llame
        self.assertTrue(otro("estado", lleva=True)["te_toca"])
        enlace.vuelta()
        self.assertFalse(gemela.me_toca())
        enlace.suelta()

    def test_what_one_pc_has_unresolved_is_not_erased_by_the_other(self):
        self.enlaza()
        self.vuelta()
        otro = self.otro_pc()
        suya = [{"recursos": ["monday::55"], "dice": "pasar a Pagado"}]
        otro("estado", dudas=suya, gasto={"mes": "2027-01", "usd": 2.5})
        self.vuelta()                              # este no tiene ninguna, y lo dice
        self.assertEqual(gemela.dudas_del_otro(), suya, "y ademas se entera de la del otro PC")
        self.assertEqual(otro("estado")["dudas"], [], "a cada uno, lo de los demas")
        otro("estado", dudas=[])
        self.vuelta()
        self.assertEqual(gemela.dudas_del_otro(), [], "la quita quien la puso")
        otro("estado", dudas=suya)
        otro("fuera")
        self.vuelta()
        self.assertEqual(gemela.dudas_del_otro(), [])
        enlace.suelta()

    def test_a_renamed_project_and_its_tasks_arrive_together_or_not_at_all(self):
        proyectos.pon("Torre Norte", "", "")
        tareas.pon("Confirmar cotas", proyecto="Torre Norte")
        self.enlaza()
        self.vuelta()
        proyectos.cambia("Torre Norte", nombre="Torre Sur")
        de_verdad, manda = enlace._al_mio, []

        def cae(que, dato=None, *a, **k):
            manda.append((que, sorted(c["cual"] for c in dato["van"]) if que == "pon" and "van" in dato else (dato or {}).get("cual")))
            if que == "pon":
                raise Fallo("No llego al servidor.", "SERVIDOR_NO", 502)
            return de_verdad(que, dato, *a, **k)
        with mock.patch.object(enlace, "_al_mio", cae), self.assertRaises(Fallo):
            enlace.vuelta()
        self.assertEqual([x for x in manda if x[0] == "pon"], [("pon", ["PROYECTOS", "TAREAS"])], "en una sola orden")
        self.assertEqual((self.alli("PROYECTOS")["proyectos"][0]["nombre"], self.alli("TAREAS")["tareas"][0]["proyecto"]), ("Torre Norte", "Torre Norte"))
        self.vuelta()
        self.assertEqual((self.alli("PROYECTOS")["proyectos"][0]["nombre"], self.alli("TAREAS")["tareas"][0]["proyecto"]), ("Torre Sur", "Torre Sur"))
        # Y al reves: si uno de los dos ya no esta como se vio, no se pone ninguno.
        van = [{"cual": "TAREAS", "era": gemela.marca(self.alli("TAREAS")), "dato": {"tareas": []}}, {"cual": "PROYECTOS", "era": "otra", "dato": {"proyectos": []}}]
        with self.assertRaises(Fallo) as mal:
            de_verdad("pon", {"van": van})
        self.assertEqual(mal.exception.code, "GEMELA_CAMBIO")
        self.assertEqual(len(self.alli("TAREAS")["tareas"]), 1)
        with self.assertRaises(Fallo):
            de_verdad("pon", {"van": [{"cual": "CLAVE", "era": "", "dato": {}}]})
        enlace.suelta()

    def test_half_a_change_left_by_a_damaged_journal_never_undoes_the_good_one(self):
        """La secuencia de la auditoria de la 1.5.0, entera: el servidor escribe las tareas, no los proyectos, y su apunte se daña."""
        proyectos.pon("Torre Norte", "", "")
        tareas.pon("Confirmar cotas", proyecto="Torre Norte")
        self.enlaza()
        self.vuelta()
        otro, suya = self.otro_pc(), next(self.dir.rglob("tareas.json")).parent
        este = [a["id"] for a in enlace._al_mio("aparatos")["aparatos"] if a.get("este")][0]
        proyectos.cambia("Torre Norte", nombre="Torre Sur")
        de_verdad = enlace._al_mio

        def a_medias(que, dato=None, *a, **k):
            if que != "pon" or "van" not in dato:
                return de_verdad(que, dato, *a, **k)
            (suya / "tareas.json").write_text(json.dumps(next(c["dato"] for c in dato["van"] if c["cual"] == "TAREAS")), encoding="utf-8")
            (suya / "gemela").mkdir(exist_ok=True)
            (suya / "gemela" / "juntos-de.txt").write_text(este, encoding="utf-8")
            (suya / "gemela" / "juntos.json").write_text('{"id": "x", "van": [{"cual": "TAR', encoding="utf-8")
            raise Fallo("Ahora mismo se está tocando eso.", "GEMELA_OCUPADO", 409)
        with mock.patch.object(enlace, "_al_mio", a_medias):
            self.assertFalse(enlace.vuelta(), "no esta escrito: no se apunta que estan de acuerdo")
        visto = otro("estado")
        self.assertTrue(all(visto["datos"][k] is None for k in gemela.JUNTOS), "al otro PC no se le ofrece medio cambio")
        with self.assertRaises(Fallo) as f:
            otro("pon", van=[])
        self.assertEqual(f.exception.code, "GEMELA_OCUPADO")
        with self.assertRaises(Fallo) as f:
            otro("dame", cual="PROYECTOS")         # por la entrada de antes, de uno en uno, tampoco
        self.assertEqual(f.exception.code, "GEMELA_OCUPADO")
        self.vuelta()
        self.assertEqual(lugar.lee(lugar.PROYECTOS, {})["proyectos"][0]["nombre"], "Torre Sur", "aqui no se ha deshecho")
        self.assertEqual((self.alli("PROYECTOS")["proyectos"][0]["nombre"], self.alli("TAREAS")["tareas"][0]["proyecto"]), ("Torre Sur", "Torre Sur"))
        self.assertFalse((suya / "gemela" / "juntos-de.txt").exists())
        self.assertTrue(otro("estado")["datos"]["PROYECTOS"])
        enlace.suelta()

    def test_with_a_server_from_before_it_goes_on_one_by_one(self):
        tareas.pon("Confirmar cotas")
        self.enlaza()
        de_verdad = enlace._al_mio
        viejo = lambda que, dato=None, *a, **k: {x: y for x, y in de_verdad(que, dato, *a, **k).items() if x not in ("juntos", "te_toca", "grandes")}   # noqa: E731
        with mock.patch.object(enlace, "_al_mio", viejo):
            self.vuelta()
            self.assertTrue(gemela.me_toca())
        self.assertEqual(len(self.alli("TAREAS")["tareas"]), 1)
        enlace.suelta()

    def test_a_file_that_grew_too_big_is_not_a_deleted_one(self):
        lugar.SALA.mkdir(parents=True)
        for n in (8, 16):
            (lugar.SALA / f"r{n}.txt").write_text(f"acta {n}", encoding="utf-8")
        self.enlaza()
        self.vuelta()
        (lugar.SALA / "r8.txt").write_text("larga " * 50, encoding="utf-8")
        with mock.patch.object(gemela, "PESA", 100):
            self.vuelta()
            self.assertEqual(enlace.estado()["grandes"], 1)
        self.assertEqual(sorted(enlace._al_mio("estado", {})["sueltos"]), ["reuniones/r16.txt", "reuniones/r8.txt"], "alli sigue la de antes")
        self.assertTrue((lugar.SALA / "r8.txt").exists())
        self.vuelta()                              # vuelve a caber: viaja, porque se recordaba como estaba
        self.assertEqual(base64.b64decode(enlace._al_mio("suelto", {"cual": "reuniones/r8.txt"})["datos"]).decode(), "larga " * 50)
        self.assertEqual(enlace.estado()["grandes"], 0)
        enlace.suelta()


class AguardaTests(unittest.TestCase):
    """Al abrir el PC, un recordatorio de hace un rato espera a saber si ya se ha visto en la tablet. Y si no se sabe, suena."""

    def setUp(self):
        casa_de_prueba(self)
        self.reloj = 1000.0
        for p in (mock.patch.dict(enlace._VA, {"bien": 0.0, "mal": ""}), mock.patch.object(enlace, "_AGUARDA", [0.0]), mock.patch.object(enlace.time, "monotonic", lambda: self.reloj)):
            p.start()
            self.addCleanup(p.stop)

    def test_it_waits_only_a_little_and_only_if_linked(self):
        self.assertFalse(enlace.por_preguntar(), "sin enlazar no hay a quien preguntar")
        with mock.patch.object(enlace, "puesto", lambda: True):
            self.assertTrue(enlace.por_preguntar())
            self.reloj += 13
            self.assertFalse(enlace.por_preguntar(), "el servidor no contesta: se dice")
            enlace._VA["bien"] = time.time()
            self.assertFalse(enlace.por_preguntar())
            enlace._VA["bien"] = time.time() - 4000           # el PC ha dormido una hora
            self.assertTrue(enlace.por_preguntar())
            enlace._VA["mal"] = "sin red"
            self.assertFalse(enlace.por_preguntar())

    def test_the_reminder_waits_and_is_not_lost(self):
        avisos.pon("Saca la basura", en_minutos=0.0001)
        time.sleep(0.02)
        liv = servidor.Liv(agente=mock.Mock(), sentidos=mock.Mock())
        with mock.patch.object(enlace, "puesto", lambda: True):
            liv.descubre()
            self.assertEqual(len(avisos._todos()), 1)
            self.reloj += 13
            liv.descubre()
        self.assertEqual((len(avisos._todos()), [x["dato"]["texto"] for x in recados.sin_ver()]), (0, ["Saca la basura"]))


class SinRedTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_the_server_restarting_does_not_take_the_work_from_the_pc(self):
        self.addCleanup(gemela._PC.update, {"de": "", "vivos": {}})
        gemela._PC.update(de="", vivos={})
        self.assertTrue(gemela.pc_vivo("a_1"))
        gemela._PC.update(de="", vivos={})         # se reinicia
        gemela.recupera_turno()
        with mock.patch.object(lugar, "nube", lambda: True):
            self.assertFalse(gemela.me_toca(), "hasta ver que no esta")
        self.assertFalse(gemela.pc_vivo("a_2"), "ni se lo queda otro por llamar antes")
        self.assertTrue(gemela.pc_vivo("a_1"))
        with mock.patch.object(gemela, "VIVO", 0):
            gemela.pc_vivo("a_2", False)
        self.assertTrue(gemela.pc_vivo("a_2"), "callado demasiado rato: el siguiente")
        self.assertFalse(gemela.pc_vivo("a_1"))

    def test_in_the_server_the_conversation_is_the_good_one_if_there_is_a_voice_key(self):
        with mock.patch.object(lugar, "nube", lambda: True), mock.patch.dict(os.environ):
            os.environ.pop("LIV_MODO", None)
            self.assertEqual(lugar.modo(), "linea", "sin clave de ElevenLabs no hay con que")
            cofre.pon_suelta(lugar.CLAVE_VOZ, "sk_de_prueba_0123456789")
            self.assertEqual(lugar.modo(), "fluida")
            for dicho, sale in (("linea", "linea"), ("fluida", "fluida"), ("local", "fluida")):
                lugar.ajusta(modo=dicho)
                self.assertEqual(lugar.modo(), sale, dicho)
        self.assertIn("modo", enlace.AJUSTES, "lo que se eligio en el PC llega con las claves")

    def test_what_arrives_together_is_finished_if_the_light_goes_out(self):
        class Luz(BaseException):
            pass
        proyectos.pon("Torre Norte", "", "")
        tareas.pon("Confirmar cotas", proyecto="Torre Norte")
        van = [{"cual": k, "era": gemela.marca(v), "dato": json.loads(json.dumps(v).replace("Torre Norte", "Torre Sur"))}
               for k, v in gemela.dame_juntos().items() if k in ("TAREAS", "PROYECTOS")]
        guarda, veces = lugar.guarda, []

        def corta(*a):
            veces.append(a[0])
            if len(veces) == 3:                    # el apunte, uno, y ahi se corta
                raise Luz
            guarda(*a)
        with mock.patch.object(lugar, "guarda", corta), self.assertRaises(Luz):
            gemela.pon_varios(van)
        lote.olvida()
        enlace.arranca()                           # se vuelve a abrir
        suyos = gemela.dame_juntos()
        self.assertEqual((suyos["TAREAS"]["tareas"][0]["proyecto"], suyos["PROYECTOS"]["proyectos"][0]["nombre"]), ("Torre Sur", "Torre Sur"))
        self.assertFalse(lugar.JUNTANDO.exists())
        # Si entretanto la persona cambio uno, no se le pisa.
        lugar.guarda(lugar.JUNTANDO, {"van": [{"cual": "TAREAS", "era": "otra", "dato": {"tareas": []}}]})
        gemela.acaba()
        self.assertEqual(len(tareas._todo()["tareas"]), 1)

    def test_every_tool_and_route_of_the_server_exists_and_none_reaches_the_pc(self):
        hay = {h.nombre for h in herramientas.CATALOGO}
        self.assertLessEqual(en_nube.HERRAMIENTAS, hay)
        for fuera in ("abrir", "ejecutar", "leer_archivo", "escribir_archivo", "buscar_archivos", "usar_el_pc", "ver_pantalla", "plano_autocad", "modelar_aparte", "monday_subir", "guardar_adjunto", "preparar_whatsapp"):
            self.assertIn(fuera, hay)
            self.assertNotIn(fuera, en_nube.HERRAMIENTAS)
        servidor = (RAIZ / "nucleo" / "servidor.py").read_text(encoding="utf-8")
        for ruta in en_nube.RUTAS:
            self.assertIn(f'ruta == "{ruta}"', servidor)
        self.assertEqual([h.nombre for h in en_nube.quedan(herramientas.CATALOGO)], [h.nombre for h in herramientas.CATALOGO if h.nombre != "al_pc"],
                         "en el PC no cambia nada, salvo que pedirle algo a si mismo no tiene sentido")
        with mock.patch.object(lugar, "nube", lambda: True):
            self.assertEqual({h.nombre for h in en_nube.quedan(herramientas.CATALOGO)}, set(en_nube.HERRAMIENTAS))

    def test_a_good_code_at_the_wrong_door_says_where_it_goes(self):
        for clase, otra, dice in (("pc", "ventana", "LIV en tu PC"), ("ventana", "pc", "tablet")):
            dado = aparatos.codigo(clase)["codigo"]
            with self.assertRaises(Fallo) as f:
                aparatos.alta(dado, "x", otra, "482915")
            self.assertEqual(f.exception.code, "CODIGO_OTRO")
            self.assertIn(dice, str(f.exception))
            aparatos.alta(dado, "x", clase, "482915")       # no se ha gastado: en su sitio vale

    def test_numbers_of_each_place_never_meet(self):
        self.addCleanup(lugar.hueco, None)
        dados = []
        for hueco in (0, 1, 2):
            lugar.hueco(hueco)
            dados.append({lugar.numero(n) for n in range(1, 400)})
            self.assertTrue(all(lugar.numero(n) >= n and lugar.numero(lugar.numero(n)) == lugar.numero(n) for n in range(1, 60)))
        self.assertFalse(dados[0] & dados[1] or dados[1] & dados[2] or dados[0] & dados[2])
        lugar.hueco(None)
        self.assertEqual([lugar.numero(n) for n in range(1, 9)], list(range(1, 9)))

    def test_what_the_other_side_has_unresolved_blocks_the_same_task(self):
        suyo = {"programa": "monday", "recursos": ["monday::55"]}
        with mock.patch.dict(control.__dict__, {"_OTRO": [lambda: [{"recursos": ["monday::55"], "dice": "pasar a Pagado"}]]}):
            with self.assertRaises(Fallo) as mal:
                control._pendientes(suyo)
            self.assertEqual(mal.exception.code, "OTRO_SIN_ACLARAR")
            self.assertEqual(control._pendientes({**suyo, "recursos": ["monday::56"]}), [])
        self.assertTrue(sitios.de(suyo).remoto)

    def test_the_address_is_a_safe_one(self):
        for mala in ("http://liv.example.com", "ftp://x.com", "https://", "https://x y.com", "https://usuario@liv.example.com", ""):
            with self.assertRaises(Fallo):
                enlace.direccion(mala)
        self.assertEqual(enlace.direccion(" LIV.example.com/#algo "), "https://liv.example.com")

    @unittest.skipUnless(HAY_SERVIDOR, "es del servidor")
    def test_without_its_key_the_server_keeps_no_secret(self):
        with mock.patch.dict(os.environ, {"LIV_SERVIDOR": "1", "LIV_LLAVE": str(lugar.AGENTE / "no-esta")}):
            with self.assertRaises(Fallo) as mal:
                cofre.pon_suelta(lugar.CLAVE, "sk-ant-secreta")
            self.assertEqual(mal.exception.code, "SERVIDOR_SIN_LLAVE")
            self.assertFalse(lugar.CLAVE.exists())
            (lugar.AGENTE / "llave").write_bytes(Fernet.generate_key())
            os.environ["LIV_LLAVE"] = str(lugar.AGENTE / "llave")
            cofre.pon_suelta(lugar.CLAVE, "sk-ant-secreta")
            self.assertNotIn("secreta", lugar.CLAVE.read_text(encoding="utf-8"))
            self.assertEqual(cofre.lee_suelta(lugar.CLAVE), "sk-ant-secreta")
            (lugar.AGENTE / "llave").write_bytes(Fernet.generate_key())
            with self.assertRaises(OSError):
                cofre.lee_suelta(lugar.CLAVE)

    def test_a_code_expires_and_a_broken_list_lets_nobody_in(self):
        dado = aparatos.codigo("ventana")["codigo"]
        with mock.patch.object(aparatos.time, "time", lambda t=time.time(): t + aparatos.DURA + 1), self.assertRaises(Fallo):
            aparatos.alta(dado, "Tarde", "ventana", "482915")
        with self.assertRaises(Fallo):
            aparatos.alta(aparatos.codigo("ventana")["codigo"], "Se hace pasar por PC", "pc")
        _, llave = aparatos.alta(aparatos.codigo("ventana")["codigo"], "Tablet", "ventana", "482915")
        self.assertIsNotNone(aparatos.de_llave(llave, "ventana"))
        self.assertIsNone(aparatos.de_llave(llave, "pc"), "la llave de una ventana no abre lo del PC")
        lugar.APARATOS.write_text("{roto", encoding="utf-8")
        try:
            self.assertIsNone(aparatos.de_llave(llave, "ventana"))
        except Fallo as fallo:
            self.assertEqual(fallo.code, "APARATOS_ROTO")


@unittest.skipUnless(HAY_SERVIDOR, "es del servidor")
class ApagarTests(unittest.TestCase):
    """systemd avisa a LIV y a quien la abrio: la senal llega repetida, y antes se quedaba esperandose a si misma."""

    def test_a_repeated_signal_does_not_leave_it_hanging(self):
        def una(_):
            d = Path(tempfile.mkdtemp(prefix="liv-apaga-"))
            try:
                (d / "llave").write_bytes(Fernet.generate_key())
                p = puerto_libre()
                entorno = {**{k: v for k, v in os.environ.items() if k in ("PATH", "PYTHONPATH", "LANG", "TMPDIR")}, "HOME": str(d), "LOCALAPPDATA": str(d), "LIV_LLAVE": str(d / "llave"),
                           "LIV_DIRECCION": f"http://127.0.0.1:{p}", "LIV_PUERTO": str(p), "PYTHONDONTWRITEBYTECODE": "1"}
                with subprocess.Popen([sys.executable, str(RAIZ / "liv_nube.py")], env=entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as liv:
                    for linea in liv.stdout:
                        if b"en marcha" in linea:
                            break
                    for _ in range(40):
                        if liv.poll() is None:
                            liv.send_signal(signal.SIGTERM)
                    try:
                        return liv.wait(20)
                    except subprocess.TimeoutExpired:
                        liv.kill()
                        return "colgada"
            finally:
                shutil.rmtree(d, True)
        with ThreadPoolExecutor(3) as varias:
            self.assertEqual(list(varias.map(una, range(9))), [0] * 9)


@unittest.skipUnless(HAY_SERVIDOR and shutil.which("bash"), "es del servidor")
class ArrancaTests(unittest.TestCase):
    """instalar/arranca_servidor.sh: lo que en Windows hace INICIAR_LIV.cmd."""

    def arranca(self, liv):
        d = Path(tempfile.mkdtemp(prefix="liv-arranca-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "p" / "instalar").mkdir(parents=True)
        for n in ("arranca_servidor.sh", "requisitos-servidor.txt"):
            shutil.copy(RAIZ / "instalar" / n, d / "p" / "instalar" / n)
        (d / "p" / "instalar" / "cambia.py").write_text(f"import sys; open({str(d / 'cambia.log')!r}, 'a').write(sys.argv[1] + ' ')", encoding="utf-8")
        (d / "p" / "liv_nube.py").write_text(liv, encoding="utf-8")
        shutil.copy(RAIZ / "instalar" / "requisitos-servidor.txt", d / "paquetes-puestos.txt")
        return d, subprocess.Popen(["bash", str(d / "p" / "instalar" / "arranca_servidor.sh")], env={**os.environ, "LIV_PYTHON": sys.executable, "LOCALAPPDATA": str(d)}, stdin=subprocess.DEVNULL)

    def test_a_version_that_does_not_start_is_taken_back(self):
        d, p = self.arranca("raise SystemExit(3)")
        self.assertEqual(p.wait(30), 3)
        self.assertEqual((d / "cambia.log").read_text(), "pon vuelve ")

    def test_restarting_to_update_is_not_a_failure(self):
        d, p = self.arranca("raise SystemExit(75)")
        self.assertEqual(p.wait(30), 0)
        self.assertEqual((d / "cambia.log").read_text(), "pon ")

    def test_stopping_the_service_lets_liv_finish(self):
        d, p = self.arranca("import signal,time,os\nhecho=[]\nsignal.signal(signal.SIGTERM, lambda *_: hecho.append(1))\nopen(os.environ['LOCALAPPDATA']+'/lista','w').close()\n"
                            "while not hecho: time.sleep(.05)\ntime.sleep(.5)\nopen(os.environ['LOCALAPPDATA']+'/fin','w').close()")
        for _ in range(200):
            if (d / "lista").exists():
                break
            time.sleep(0.05)
        p.terminate()
        self.assertEqual(p.wait(30), 0)
        self.assertTrue((d / "fin").exists())
        self.assertEqual((d / "cambia.log").read_text(), "pon ")


class MezclaTests(unittest.TestCase):
    def test_a_deletion_does_not_beat_a_change(self):
        antes = {"tareas": [{"id": 1, "t": "a"}, {"id": 2, "t": "b"}], "siguiente": 3}
        aqui = {"tareas": [{"id": 1, "t": "a"}], "siguiente": 3}
        alli = {"tareas": [{"id": 1, "t": "a"}, {"id": 2, "t": "b2"}], "siguiente": 3}
        self.assertEqual({t["id"]: t["t"] for t in mezcla.junta(antes, aqui, alli)["tareas"]}, {1: "a", 2: "b2"})
        self.assertEqual([t["id"] for t in mezcla.junta(antes, aqui, antes)["tareas"]], [1])

    def test_many_random_histories_lose_nothing_new(self):
        import random
        azar = random.Random(7)
        for _ in range(400):
            base = {"x": [{"id": i, "v": azar.randrange(5)} for i in range(1, azar.randrange(2, 8))], "siguiente": 20}
            lados = []
            for resto in (0, 1):
                l = json.loads(json.dumps(base))
                l["x"] = [r for r in l["x"] if azar.random() > .2]
                for r in l["x"]:
                    if azar.random() < .3:
                        r["v"] += 10 + resto
                l["x"] += [{"id": 24 + resto + 8 * k, "v": azar.randrange(99)} for k in range(azar.randrange(3))]
                lados.append(l)
            queda = mezcla.junta(base, *lados)
            hay = {r["id"]: r for r in queda["x"]}
            self.assertEqual(len(hay), len(queda["x"]))
            for l in lados:
                for r in l["x"]:
                    if r["id"] >= 24 or r not in base["x"]:
                        self.assertIn(r["id"], hay)
            self.assertTrue(mezcla.igual(mezcla.junta(queda, queda, queda), queda))


class AlDiaTests(unittest.TestCase):
    def test_a_window_left_open_does_not_keep_the_server_old(self):
        """La ventana pregunta sola cada segundo y medio: eso no es usarla. Con la tablet encendida no se actualizaba nunca."""
        from nucleo import porton
        with mock.patch.dict(os.environ):
            import liv_nube
        liv = mock.Mock(pulso=time.monotonic(), tocada=0.0)
        liv.ocupada.return_value = False
        quien = {"van": {}, "cerrando": False}
        with mock.patch.object(liv_nube.cierre, "_VA", quien), mock.patch.object(liv_nube, "actualiza", mock.Mock(CADA=300)) as pone:
            pone.preparada.return_value = False
            with mock.patch.object(porton, "_TOCADA", [time.monotonic() - 600]):
                self.assertTrue(liv_nube._al_dia(liv, [0.0, False]))
                pone.prepara.assert_called_once_with()
                quien["cerrando"] = False
                liv.ocupada.return_value = True
                self.assertFalse(liv_nube._al_dia(liv, [0.0, False]), "trabajando no se reinicia")
                liv.ocupada.return_value = False
            with mock.patch.object(porton, "_TOCADA", [time.monotonic() - 20]):
                pone.mira.reset_mock()
                vez = [0.0, False]
                self.assertFalse(liv_nube._al_dia(liv, vez), "acaba de hacer algo: se espera")
                pone.mira.assert_called_once_with()       # pero se mira, para que la ventana ofrezca «Actualizar»
            with mock.patch.object(porton, "_TOCADA", [time.monotonic() - 600]):
                pone.prepara.side_effect = OSError("no baja")
                with self.assertRaises(OSError):
                    liv_nube._al_dia(liv, vez)     # en cuanto se deja de tocar, sin esperar a volver a mirar
                self.assertFalse(liv_nube._al_dia(liv, vez), "si no baja no se insiste cada cinco segundos")
                pone.mira.assert_called_once_with()

if __name__ == "__main__":
    unittest.main()
