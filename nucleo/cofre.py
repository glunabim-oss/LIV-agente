"""El cofre: como guarda LIV una clave en este PC.

La cifra Windows para la sesion de la persona (DPAPI): copiar el archivo a otro
PC, o abrirlo desde otra cuenta, no sirve de nada. Lo usan el correo y las
conexiones, y tambien las claves de Claude y de ElevenLabs. Una clave no se
escribe nunca en claro, ni en un registro, ni se le pasa a Claude.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

from . import lugar
from .errores import Fallo

EN_WINDOWS = sys.platform == "win32"


def dpapi(datos: bytes, cifrar: bool) -> bytes:
    """El cifrado de Windows para datos de un usuario: solo su sesion los vuelve a abrir."""
    import ctypes
    from ctypes import wintypes

    class Trozo(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    funcion = crypt32.CryptProtectData if cifrar else crypt32.CryptUnprotectData
    funcion.argtypes = [ctypes.POINTER(Trozo), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Trozo)]
    funcion.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    tampon = ctypes.create_string_buffer(datos, len(datos))
    entra = Trozo(len(datos), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char)))
    sale = Trozo()
    if not funcion(ctypes.byref(entra), None, None, None, None, 0x1, ctypes.byref(sale)):   # 0x1: sin ventanas
        raise OSError(ctypes.get_last_error(), "Windows no ha querido cifrar")
    try:
        return ctypes.string_at(sale.pbData, sale.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(sale.pbData, ctypes.c_void_p))


def _del_servidor():
    """En el servidor no hay sesion de Windows que las cierre: la llave la crea el instalador, fuera de la carpeta de los datos, y solo
    puede leerla LIV. Asi una copia de los datos no lleva las claves a la vista. Quien mande en el servidor si puede abrirlas."""
    from cryptography.fernet import Fernet
    try:
        return Fernet(Path(os.environ["LIV_LLAVE"]).read_bytes().strip())
    except (KeyError, OSError, ValueError) as exc:
        raise Fallo("Al servidor le falta la llave con que se cierran las claves. No guardo ninguna sin ella: vuelve a pasar el instalador.", "SERVIDOR_SIN_LLAVE", 500) from exc


def cifra(clave: str) -> dict:
    crudo = clave.encode("utf-8")
    if os.environ.get("LIV_SERVIDOR") == "1":
        return {"como": "servidor", "dato": base64.b64encode(_del_servidor().encrypt(crudo)).decode("ascii")}
    if EN_WINDOWS:
        return {"como": "windows", "dato": base64.b64encode(dpapi(crudo, True)).decode("ascii")}
    return {"como": "claro", "dato": base64.b64encode(crudo).decode("ascii")}       # fuera de Windows: solo pruebas


def abre(secreto) -> str:
    """La clave guardada. ValueError u OSError si no se puede abrir (otro PC, otra cuenta, un archivo roto)."""
    secreto = secreto if isinstance(secreto, dict) else {}
    crudo = base64.b64decode(str(secreto.get("dato") or ""), validate=True)
    if secreto.get("como") == "windows":
        crudo = dpapi(crudo, False)
    elif secreto.get("como") == "servidor":
        from cryptography.fernet import InvalidToken
        try:
            crudo = _del_servidor().decrypt(crudo)
        except InvalidToken as exc:
            raise ValueError("esa clave se cerro con otra llave") from exc
    return crudo.decode("utf-8")


def lee_suelta(ruta: Path) -> str:
    """Una clave que va sola en su archivo (la de Claude, la de ElevenLabs). Las que guardo una version anterior a la 1.1 en un PC estan sin cifrar
    hasta que `asegura` las cierra."""
    texto = ruta.read_text(encoding="utf-8").strip()
    if not texto.startswith("{"):
        return texto
    try:
        return abre(json.loads(texto))
    except (ValueError, Fallo) as exc:
        raise OSError("no se deja abrir") from exc


def pon_suelta(ruta: Path, valor: str) -> None:
    lugar.pon(ruta, (json.dumps(cifra(valor)) if _se_cierran() else valor).encode("utf-8"))
    os.chmod(ruta, 0o600)


def _se_cierran() -> bool:
    return EN_WINDOWS or os.environ.get("LIV_SERVIDOR") == "1"       # fuera de ahi solo hay pruebas


def asegura(ruta: Path) -> bool:
    """Cifrar una clave que se guardo sin cifrar. Antes de tocar la que hay se comprueba que la nueva se deja abrir: si algo no va, se
    queda como estaba y LIV sigue. Da si la ha cambiado."""
    if not _se_cierran():
        return False
    try:
        valor = ruta.read_text(encoding="utf-8").strip()
        if not valor or valor.startswith("{") or abre(cifra(valor)) != valor:
            return False
        pon_suelta(ruta, valor)
        return True
    except (OSError, ValueError, Fallo):
        return False
