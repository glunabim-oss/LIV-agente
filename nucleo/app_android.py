"""La app de Android que entrega este servidor: `/LIV.apk`.

Es la misma para todos (android/LIV.apk, sin firmar) y aqui se le ponen tres cosas: la direccion de este servidor, para que la persona no
tenga que escribirla, el modelo de «Oye LIV», que es el mismo del PC, y su firma. Android solo cambia una app por otra firmada igual, asi que la llave la crea cada servidor la primera vez
y se la queda, cerrada: no hay ninguna en el programa, que es publico. Si se pierde (un servidor nuevo sin sus datos), hay que quitar la app
y volver a ponerla; no se pierde nada, porque en la tablet no se guarda nada de LIV.

La firma es la «v2» de Android: https://source.android.com/docs/security/features/apksigning/v2
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import io
import struct
import threading
import zipfile
from pathlib import Path

from . import cofre, lugar, oye
from .errores import Fallo

VERSION = 3                      # la misma que Ventana.VERSION en android/. Si cambia, la ventana ofrece bajarla otra vez
BASE = Path(__file__).resolve().parent.parent / "android" / "LIV.apk"
TIPO = "application/vnd.android.package-archive"
PAQUETE = "lab.gela.liv"
ECDSA_SHA256 = 0x0201
SENA_V2, MAGIA = 0x7109871A, b"APK Sig Block 42"
TROZO = 1024 * 1024
_CERROJO = threading.Lock()
_HECHA: dict[str, bytes] = {}


def _con_largo(*son: bytes) -> bytes:
    return b"".join(struct.pack("<I", len(x)) + x for x in son)


def _partes(apk: bytes) -> tuple[bytes, bytes, bytes]:
    """Lo que hay dentro, el indice y el final del ZIP."""
    fin = apk.rfind(b"PK\x05\x06")
    if fin < 0 or fin + 22 != len(apk):
        raise ValueError("no es un APK sin firmar")
    largo, desde = struct.unpack_from("<II", apk, fin + 12)
    if desde + largo != fin:
        raise ValueError("no es un APK sin firmar")
    return apk[:desde], apk[desde:fin], apk[fin:]


def _resumen(partes) -> bytes:
    trozos = [p[k:k + TROZO] for p in partes for k in range(0, len(p), TROZO)]
    cada = b"".join(hashlib.sha256(b"\xa5" + struct.pack("<I", len(t)) + t).digest() for t in trozos)
    return hashlib.sha256(b"\x5a" + struct.pack("<I", len(trozos)) + cada).digest()


def firma(apk: bytes, llave, certificado: bytes) -> bytes:
    """El APK con su bloque de firma entre lo de dentro y el indice."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    dentro, indice, final = _partes(apk)
    # En el resumen, el final dice que el indice empieza donde va a empezar el bloque: es como lo mira Android.
    datos = _con_largo(_con_largo(struct.pack("<I", ECDSA_SHA256) + _con_largo(_resumen((dentro, indice, final)))), _con_largo(certificado), b"")
    publica = llave.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    puesta = _con_largo(struct.pack("<I", ECDSA_SHA256) + _con_largo(llave.sign(datos, ec.ECDSA(hashes.SHA256()))))
    v2 = _con_largo(_con_largo(_con_largo(datos, puesta, publica)))
    par = struct.pack("<QI", 4 + len(v2), SENA_V2) + v2
    largo = struct.pack("<Q", len(par) + 8 + len(MAGIA))
    bloque = largo + par + largo + MAGIA
    final = final[:16] + struct.pack("<I", len(dentro) + len(bloque)) + final[20:]
    return dentro + bloque + indice + final


def _con_direccion(base: bytes, direccion: str) -> bytes:
    """Se anade al final: lo que ya habia no se mueve, y sigue alineado como lo pide Android."""
    sale = io.BytesIO(base)
    with zipfile.ZipFile(sale, "a") as z:
        dato = zipfile.ZipInfo("assets/servidor.txt", (2026, 1, 1, 0, 0, 0))
        dato.external_attr = 0o644 << 16
        z.writestr(dato, direccion, zipfile.ZIP_DEFLATED)       # sin comprimir tendria que ir alineado
        if oye.MODELO.is_file():
            modelo = zipfile.ZipInfo("assets/oye_liv.onnx", (2026, 1, 1, 0, 0, 0))
            modelo.external_attr = 0o644 << 16
            z.writestr(modelo, oye.MODELO.read_bytes(), zipfile.ZIP_DEFLATED, 1)
    return sale.getvalue()


def _llave():
    """La de este servidor y su certificado. La primera vez se crean."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, load_der_private_key
    hay = lugar.lee(lugar.APP_FIRMA, {})
    if isinstance(hay, dict) and hay.get("llave"):
        try:
            return load_der_private_key(base64.b64decode(cofre.abre(hay["llave"])), None), base64.b64decode(hay["certificado"])
        except (ValueError, KeyError, TypeError):
            pass                 # se cerro con la llave de otro servidor: no hay quien la recupere, y la app se vuelve a poner con la nueva
    llave = ec.generate_private_key(ec.SECP256R1())
    nombre = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "LIV")])
    certificado = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(llave.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(dt.datetime(2026, 1, 1)).not_valid_after(dt.datetime(2066, 1, 1)).sign(llave, hashes.SHA256())).public_bytes(Encoding.DER)
    crudo = llave.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    lugar.guarda(lugar.APP_FIRMA, {"llave": cofre.cifra(base64.b64encode(crudo).decode("ascii")), "certificado": base64.b64encode(certificado).decode("ascii")})
    return llave, certificado


def huella() -> str:
    """La del certificado, como la pide Google si algun dia hay que registrar la app."""
    return ":".join(f"{b:02X}" for b in hashlib.sha256(_llave()[1]).digest())


def hay() -> bool:
    return BASE.is_file()


def entrega(direccion: str) -> bytes:
    """La app de este servidor, lista para instalar."""
    if not hay():
        raise Fallo("Esta versión de LIV no trae la app de Android.", "APP_NO", 404)
    with _CERROJO:
        if direccion not in _HECHA:
            _HECHA[direccion] = firma(_con_direccion(BASE.read_bytes(), direccion), *_llave())
        return _HECHA[direccion]
