"""Mandar un aviso a un navegador que no esta abierto (Web Push: RFC 8030, 8188, 8291 y 8292).

Lo reparte el servicio de quien hizo el navegador: Google en Chrome, Apple en Safari, Mozilla en Firefox. Va cifrado para ese aparato y
solo el lo abre: quien lo reparte sabe que hay un aviso, cuando y cuanto ocupa, pero no lo que dice. La direccion a la que se manda la da
el navegador, que esta fuera de aqui: por eso solo valen las de esos servicios.
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import re
import time
import urllib.parse

from . import red
from .errores import Fallo

SITIOS = re.compile(r"fcm\.googleapis\.com|[a-z0-9.-]+\.push\.services\.mozilla\.com|updates\.push\.services\.mozilla\.com|web\.push\.apple\.com|[a-z0-9-]+\.push\.apple\.com"
                    r"|[a-z0-9.-]+\.notify\.windows\.com")
CONTACTO = "mailto:avisos@example.com"           # la norma pide uno: este no es de nadie, para no dar el de la persona
CABE = 3000


def b64(crudo: bytes) -> str:
    return base64.urlsafe_b64encode(crudo).rstrip(b"=").decode("ascii")


def de_b64(texto) -> bytes:
    texto = str(texto or "").rstrip("=")
    return base64.b64decode(texto + "=" * (-len(texto) % 4), altchars=b"-_", validate=True)


def llave_nueva() -> str:
    """Con la que este servidor firma lo que manda. Es secreta: se guarda cerrada."""
    from cryptography.hazmat.primitives.asymmetric import ec
    return b64(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big"))


def _privada(llave: str):
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.derive_private_key(int.from_bytes(de_b64(llave), "big"), ec.SECP256R1())


def _punto(privada) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return privada.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def publica(llave: str) -> str:
    return b64(_punto(_privada(llave)))


def vale(dada) -> dict:
    """Lo que da el navegador al darle permiso, si es lo que tiene que ser."""
    from cryptography.hazmat.primitives.asymmetric import ec
    try:
        direccion, llaves = str(dada["endpoint"]), dada["keys"]
        partes = urllib.parse.urlsplit(direccion)
        if partes.scheme != "https" or partes.port or partes.username or len(direccion) > 1500 or not direccion.isascii() or not SITIOS.fullmatch(partes.hostname or ""):
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), de_b64(llaves["p256dh"]))
        if len(de_b64(llaves["auth"])) != 16:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise Fallo("Este navegador no deja recibir avisos con LIV cerrada.", "AVISOS_NAVEGADOR", 400) from None
    return {"endpoint": direccion, "p256dh": str(llaves["p256dh"]), "auth": str(llaves["auth"])}


def cierra(texto: bytes, p256dh: str, auth: str, _privada_=None, _sal: bytes | None = None) -> bytes:
    """El aviso cifrado para ese aparato, con una llave que se tira despues (RFC 8291)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    suya, sal = de_b64(p256dh), _sal or os.urandom(16)
    una = _privada_ or ec.generate_private_key(ec.SECP256R1())
    mia = _punto(una)

    def saca(de: bytes, con: bytes, para: bytes, largo: int) -> bytes:
        return HKDF(hashes.SHA256(), largo, con, para).derive(de)
    comun = una.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), suya))
    entrada = saca(comun, de_b64(auth), b"WebPush: info\0" + suya + mia, 32)
    llave, vez = saca(entrada, sal, b"Content-Encoding: aes128gcm\0", 16), saca(entrada, sal, b"Content-Encoding: nonce\0", 12)
    return sal + (4096).to_bytes(4, "big") + bytes([len(mia)]) + mia + AESGCM(llave).encrypt(vez, texto + b"\x02", None)


def firma(direccion: str, llave: str, ahora: float | None = None) -> str:
    """Quien lo manda (RFC 8292): solo vale para ese servicio, y doce horas."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    partes, privada = urllib.parse.urlsplit(direccion), _privada(llave)
    dice = ".".join(b64(json.dumps(x, separators=(",", ":")).encode("ascii")) for x in (
        {"typ": "JWT", "alg": "ES256"}, {"aud": f"https://{partes.hostname}", "exp": int((time.time() if ahora is None else ahora) + 12 * 3600), "sub": CONTACTO}))
    r, s = decode_dss_signature(privada.sign(dice.encode("ascii"), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={dice}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={b64(_punto(privada))}"


def manda(suyo: dict, dato: dict, llave: str, dura: int, urge: bool) -> str:
    """«vale», «fuera» (ese aparato ya no los quiere) o «luego»."""
    crudo = json.dumps(dato, ensure_ascii=False).encode("utf-8")
    if len(crudo) > CABE:
        raise ValueError("demasiado largo")
    try:
        como = red.manda(suyo["endpoint"], cierra(crudo, suyo["p256dh"], suyo["auth"]), {
            "Authorization": firma(suyo["endpoint"], llave), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(dura),
            "Urgency": "high" if urge else "normal"})
    except (OSError, http.client.HTTPException):
        return "luego"
    if 200 <= como < 300:
        return "vale"
    return "fuera" if como in (400, 401, 403, 404, 410) else "luego"
