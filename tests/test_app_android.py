"""La app de Android: la que entrega el servidor va con su direccion y su firma, y abre lo que el servidor cifra."""
import base64
import io
import json
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from nucleo import aparatos, app_android, cofre, empuja, lugar, tareas, vozpro, webpush
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba
from tests.test_nube import HAY_SERVIDOR, Casa, Navegador

RAIZ = Path(__file__).resolve().parent.parent
JAVA = RAIZ / "android" / "java" / "lab" / "gela" / "liv"
CASA = "https://liv.example.com"


def trozos(b):
    """Una lista de Android: cada cosa con su largo delante."""
    sale = []
    while b:
        n = struct.unpack_from("<I", b)[0]
        assert n + 4 <= len(b)
        sale.append(b[4:4 + n])
        b = b[4 + n:]
    return sale


def comprueba(apk: bytes):
    """Lo que hace Android antes de instalarla, escrito aparte de quien la firma. Da el certificado."""
    import hashlib
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_der_public_key
    fin = apk.rfind(b"PK\x05\x06")
    indice = struct.unpack_from("<I", apk, fin + 16)[0]
    assert apk[indice - 16:indice] == b"APK Sig Block 42"
    largo = struct.unpack_from("<Q", apk, indice - 24)[0]
    bloque = indice - largo - 8
    assert struct.unpack_from("<Q", apk, bloque)[0] == largo
    par, cual = struct.unpack_from("<QI", apk, bloque + 8)
    assert cual == 0x7109871A and par + 8 + 24 == largo
    firmante, = trozos(trozos(apk[bloque + 20:bloque + 16 + par])[0])
    datos, firmas, publica = trozos(firmante)
    puesta, = trozos(firmas)
    assert struct.unpack_from("<I", puesta)[0] == 0x0201
    load_der_public_key(publica).verify(trozos(puesta[4:])[0], datos, ec.ECDSA(hashes.SHA256()))
    resumenes, certificados, _ = trozos(datos)
    certificado, = trozos(certificados)
    assert x509.load_der_x509_certificate(certificado).public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo) == publica
    final = apk[fin:fin + 16] + struct.pack("<I", bloque) + apk[fin + 20:]
    uno = 1 << 20
    partes = [p[k:k + uno] for p in (apk[:bloque], apk[indice:fin], final) for k in range(0, len(p), uno)]
    todo = hashlib.sha256(b"\x5a" + struct.pack("<I", len(partes)) + b"".join(hashlib.sha256(b"\xa5" + struct.pack("<I", len(p)) + p).digest() for p in partes)).digest()
    assert trozos(trozos(resumenes)[0][4:])[0] == todo, "lo de dentro no es lo que se firmo"
    return certificado


class FirmaTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        app_android._HECHA.clear()
        self.addCleanup(app_android._HECHA.clear)

    def test_it_carries_its_server_and_android_accepts_it(self):
        apk = app_android.entrega(CASA)
        comprueba(apk)
        with zipfile.ZipFile(io.BytesIO(apk)) as z, zipfile.ZipFile(app_android.BASE) as base:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("assets/servidor.txt").decode(), CASA)
            self.assertEqual({n: z.read(n) for n in base.namelist()}, {n: base.read(n) for n in base.namelist()})
            self.assertNotIn("assets/servidor.txt", base.namelist(), "la del programa no es de ningun servidor")
            self.assertFalse([n for n in base.namelist() if n.startswith("META-INF")], "ni va firmada")
        roto = bytearray(apk)
        roto[60] ^= 1
        with self.assertRaises(AssertionError):
            comprueba(bytes(roto))

    def test_the_signature_stays_unless_nobody_can_open_it(self):
        uno = comprueba(app_android.entrega(CASA))
        app_android._HECHA.clear()
        self.assertEqual(comprueba(app_android.entrega("https://otra.example.com")), uno, "si no, Android no la pondria encima")
        self.assertRegex(app_android.huella(), r"^([0-9A-F]{2}:){31}[0-9A-F]{2}$")
        antes = lugar.APP_FIRMA.read_bytes()
        for no_deja in (OSError, Fallo("Al servidor le falta su llave.", "SERVIDOR_SIN_LLAVE", 500)):
            app_android._HECHA.clear()
            with mock.patch.object(cofre, "abre", side_effect=no_deja), self.assertRaises((OSError, Fallo)):
                app_android.entrega(CASA)
        self.assertEqual(lugar.APP_FIRMA.read_bytes(), antes, "si hoy no se deja abrir, no se cambia por otra")
        with mock.patch.object(cofre, "abre", side_effect=ValueError):
            self.assertNotEqual(comprueba(app_android.entrega(CASA)), uno, "de otro servidor: no tiene arreglo, y hace falta una")

    def test_every_piece_of_the_app_is_in_the_repository(self):
        if not shutil.which("git") or not (RAIZ / ".git").exists():
            self.skipTest("sin git")
        sin = subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "android"], cwd=RAIZ, capture_output=True, text=True)
        self.assertEqual(sin.stdout, "")           # una pieza descartada por .gitignore no llega a nadie

    def test_android_can_play_her_chime(self):
        with zipfile.ZipFile(app_android.BASE) as z:      # Android no toca un sonido que va comprimido dentro de la app
            self.assertEqual(z.getinfo("res/raw/aviso.ogg").compress_type, zipfile.ZIP_STORED)
            self.assertTrue(z.read("res/raw/aviso.ogg").startswith(b"OggS"))

    def test_the_same_version_everywhere(self):
        java = (JAVA / "Ventana.java").read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"static final int VERSION = (\d+);", java)[1]), app_android.VERSION)
        manifiesto = (RAIZ / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn(f'package="{app_android.PAQUETE}"', manifiesto)
        self.assertIn(f"package={app_android.PAQUETE};", (RAIZ / "ui" / "nube.js").read_text(encoding="utf-8"))
        with zipfile.ZipFile(app_android.BASE) as z:
            self.assertTrue(app_android.PAQUETE.encode("utf-16-le") in z.read("AndroidManifest.xml") or app_android.PAQUETE.encode() in z.read("AndroidManifest.xml"))

    def test_only_what_it_needs(self):
        manifiesto = (RAIZ / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        piden = {p.rsplit(".", 1)[1] for p in re.findall(r'uses-permission android:name="([^"]+)"', manifiesto)}
        self.assertEqual(piden, {"INTERNET", "POST_NOTIFICATIONS", "VIBRATE", "WAKE_LOCK", "RECORD_AUDIO", "MODIFY_AUDIO_SETTINGS", "FOREGROUND_SERVICE",
                                 "FOREGROUND_SERVICE_MEDIA_PLAYBACK", "RECEIVE"})
        self.assertIn('android:allowBackup="false"', manifiesto)
        self.assertIn('cleartextTrafficPermitted="false"', (RAIZ / "android" / "res" / "xml" / "red.xml").read_text(encoding="utf-8"))
        abiertos = re.findall(r"<(activity|receiver|service)([^>]*android:exported=\"true\"[^>]*)>", manifiesto)
        self.assertEqual([(q, 'android:permission="com.google.android.c2dm.permission.SEND"' in x) for q, x in abiertos], [("activity", False), ("receiver", True)])


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "sin Java")
class CifraTests(unittest.TestCase):
    def test_the_app_opens_what_the_server_closes(self):
        mira = """package lab.gela.liv;
import java.security.KeyPair;
import java.security.interfaces.ECPublicKey;
import java.util.Scanner;
public final class Mira {
    public static void main(String[] a) throws Exception {
        KeyPair k = Cifra.llaves();
        byte[] punto = Cifra.punto((ECPublicKey) k.getPublic()), secreto = new byte[16];
        java.util.Arrays.fill(secreto, (byte) 7);
        System.out.println(Cifra.b64(punto) + " " + Cifra.b64(secreto));
        System.out.flush();
        Scanner s = new Scanner(System.in);
        while (s.hasNext()) {
            try {
                System.out.println("abre " + Cifra.b64(Cifra.abre(Cifra.de64(s.next()), Cifra.b64(k.getPrivate().getEncoded()), punto, secreto)));
            } catch (java.security.GeneralSecurityException e) {
                System.out.println("no");
            }
        }
    }
}
"""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "Mira.java").write_text(mira, encoding="utf-8")
            subprocess.run([shutil.which("javac"), "-encoding", "UTF-8", "-d", d, str(JAVA / "Cifra.java"), str(Path(d) / "Mira.java")], check=True, capture_output=True, timeout=120)
            with subprocess.Popen([shutil.which("java"), "-cp", d, "lab.gela.liv.Mira"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as p:
                punto, secreto = p.stdout.readline().split()
                dichos = [json.dumps({"titulo": "Llamar a Marta", "texto": "ñ" * n}, ensure_ascii=False).encode() for n in (0, 1, 900)]
                cerrados = [webpush.cierra(x, punto, secreto) for x in dichos]
                roto = cerrados[0][:-1] + bytes([cerrados[0][-1] ^ 1])
                sale, _ = p.communicate("\n".join(webpush.b64(x) for x in [*cerrados, roto, cerrados[0][:40]]) + "\n", timeout=60)
        lineas = sale.split("\n")
        self.assertEqual([base64.urlsafe_b64decode(x[5:] + "===") for x in lineas[:3]], dichos)
        self.assertEqual(lineas[3:5], ["no", "no"])


class VozTests(unittest.TestCase):
    """Un recordatorio en voz alta con LIV cerrada: solo se le dice a la app, que es la que puede."""

    def setUp(self):
        casa_de_prueba(self)
        empuja._ARMADOS.clear()
        empuja._AUDIOS.clear()
        self.van = []
        self.enterContext(mock.patch.object(webpush, "manda", lambda suyo, dato, *a: self.van.append((suyo["endpoint"][-3:], dato)) or "vale"))
        self.ids = []
        for quien, app in (("app", True), ("web", False)):
            a, _ = aparatos.alta(aparatos.codigo()["codigo"], quien, "ventana", "482915")
            aparatos.pon_aviso(a["id"], {"endpoint": "https://fcm.googleapis.com/fcm/send/" + quien, "p256dh": "x", "auth": "y"}, True, app)
            self.ids.append(a["id"])

    def test_only_the_app_and_only_reminders(self):
        tareas.pon("Llamar a Marta", "2027-03-10")
        empuja._encola("t", "Llamar a Marta", "Hoy", True, va={"tarea": 1, "dicho": "Recordatorio: Llamar a Marta."})
        empuja._encola("f", "Terminado", "El informe", True, va={"chat": ""})
        empuja.reparte()
        self.assertEqual({(q, d["id"]): d.get("voz") for q, d in self.van}, {("app", "t"): True, ("web", "t"): None, ("app", "f"): None, ("web", "f"): None})
        with mock.patch.object(vozpro, "di", return_value=b"audio" * 100) as di:
            self.assertEqual((empuja.voz("t"), empuja.voz("t")), (b"audio" * 100, b"audio" * 100))
            di.assert_called_once_with("Recordatorio: Llamar a Marta.")
            for cual in ("f", "nada"):
                with self.assertRaises(Fallo):
                    empuja.voz(cual)
        self.assertEqual(empuja.abre("t")["di"], "", "ya se ha oido: al tocarlo no se repite")

    def test_without_her_voice_it_says_so_and_a_hidden_one_is_not_said(self):
        empuja._encola("a", "Aviso", "Saca la basura", True, va={"dicho": "Saca la basura."})
        with mock.patch.object(vozpro, "di", return_value=None), self.assertRaises(Fallo) as c:
            empuja.voz("a")
        self.assertEqual((c.exception.code, c.exception.status), ("VOZ_NO", 404))
        self.assertTrue(empuja.desde_ventana(self.ids[0], {"texto": False})["puesto"])
        empuja.reparte()
        self.assertEqual(self.van[0][1], {"id": "a", "titulo": "LIV", "texto": empuja.OCULTO})
        self.assertTrue(aparatos.aviso_de(self.ids[0])["app"], "sigue siendo la app")

    def test_the_trial_is_said_too(self):
        empuja.desde_ventana(self.ids[0], {"prueba": True})
        empuja.desde_ventana(self.ids[1], {"prueba": True})
        (_, app), (_, web) = self.van
        self.assertEqual((app["voz"], "voz" in web), (True, False))
        with mock.patch.object(vozpro, "di", return_value=b"x" * 300):
            self.assertEqual(empuja.voz(app["id"]), b"x" * 300)


class PasarTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_the_app_takes_the_place_of_the_browser(self):
        viejo, llave = aparatos.alta(aparatos.codigo()["codigo"], "Tablet", "ventana", "482915")
        dado = aparatos.codigo("ventana", viejo["id"])
        self.assertTrue(dado["pasa"] and aparatos.de_llave(llave, "ventana"), "hasta que no se usa, sigue valiendo el de antes")
        nuevo, otra = aparatos.alta(dado["codigo"], "Tablet", "ventana", "739164")
        self.assertIsNone(aparatos.de_llave(llave, "ventana"))
        self.assertEqual([a["id"] for a in aparatos.lista()], [nuevo["id"]])
        self.assertNotIn("pasa", aparatos.codigo())


@unittest.skipUnless(HAY_SERVIDOR, "la LIV del servidor es solo para Linux")
class PuertaTests(Casa):
    def test_it_is_downloaded_without_a_pin_and_speaks_only_for_a_known_device(self):
        fuera = Navegador(self.base)
        estado, apk = fuera.pide("/LIV.apk", metodo="GET")
        self.assertEqual((estado, fuera.cab["Content-Type"]), (200, app_android.TIPO))
        comprueba(apk)
        n = self.dentro()
        self.assertEqual(n.pide("/entra/estado", {})[1]["app"], app_android.VERSION)
        self.assertEqual(n.pide("/entra/voz", {"id": "x"})[1]["codigo"], "AVISO_VIEJO")
        self.assertEqual(Navegador(self.base).pide("/entra/voz", {"id": "x"})[1]["codigo"], "APARATO_NO")
        dado = n.pide("/api/nube", {"nuevo": "ventana", "pasa": True})[1]["nuevo"]
        app = Navegador(self.base)
        self.assertEqual(app.pide("/entra/alta", {"codigo": dado["codigo"], "nombre": "Tablet", "pin": "739164"})[0], 200)
        self.assertEqual(n.pide("/api/estado", {})[1]["codigo"], "SESION_FUERA", "el navegador de antes ya no entra")


if __name__ == "__main__":
    unittest.main()
