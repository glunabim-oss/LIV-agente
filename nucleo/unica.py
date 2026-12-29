"""Una sola LIV por persona.

Dos a la vez se pisan los datos, se quitan los motores de voz y contestan a la vez. La que esta abierta tiene cogido un
archivo, y Windows lo suelta solo cuando se cierra, aunque sea de golpe: no hay nada que limpiar a mano. Si se abre LIV
otra vez, la segunda deja un aviso, la primera pone su ventana delante, y la segunda se cierra.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from . import lugar

ESPERA = 20.0                   # segundos que la segunda espera a que la primera conteste
CADA = 0.3
_COGIDO: list = []              # el archivo abierto: mientras lo este, esta es la LIV de la persona


def _archivo() -> Path:
    return lugar.AGENTE / "abierta.lock"


def _aviso() -> Path:
    return lugar.AGENTE / "abre-la-ventana"


def coge() -> bool:
    """Ser la unica. False si ya hay otra. Si el disco no deja ni mirarlo, se sigue: peor es no poder abrirla."""
    if _COGIDO:
        return True
    try:
        _archivo().parent.mkdir(parents=True, exist_ok=True)
        f = open(_archivo(), "a+b")
    except OSError:
        return True
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    _COGIDO.append(f)
    _quita_aviso()                                 # uno viejo no abre nada
    try:
        _cierra().unlink(missing_ok=True)
        _numero().write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass
    return True


def _cierra() -> Path:
    return lugar.AGENTE / "cierra-liv"


def _numero() -> Path:
    return lugar.AGENTE / "abierta.pid"


def piden_cerrar() -> bool:
    """El instalador de Windows (instalador/liv.iss) pide que se cierre para poner otra version. Quien lo pone lo quita."""
    return _cierra().exists()


def cierra_colgada() -> bool:
    """Cerrar la LIV que tiene cogido el sitio y no contesta, con todo lo que abrio. Solo si ese numero sigue siendo un Python: Windows
    los reparte otra vez. True si ya se puede seguir."""
    if os.name != "nt":
        return False
    callado = {"capture_output": True, "timeout": 20, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    try:
        numero = str(int(_numero().read_text(encoding="ascii").strip()))
        quien = subprocess.run(["tasklist", "/FI", "PID eq " + numero, "/FO", "CSV", "/NH"], **callado).stdout.decode("ascii", "replace")
        if not quien.lower().lstrip().startswith('"python'):
            return False
        subprocess.run(["taskkill", "/F", "/T", "/PID", numero], **callado)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    for _ in range(20):
        if coge():
            return True
        time.sleep(CADA)
    return False


def suelta() -> None:
    while _COGIDO:
        _COGIDO.pop().close()


def _quita_aviso() -> bool:
    try:
        _aviso().unlink()
        return True
    except OSError:
        return False


def llaman() -> bool:
    """Para la que esta abierta: si han vuelto a abrir LIV. Contestar es quitar el aviso."""
    return _aviso().exists() and _quita_aviso()


def llama() -> str:
    """Para la segunda. «viene» si la abierta contesta, «sola» si mientras se ha cerrado y ya se puede seguir, «nada» si no contesta."""
    try:
        _aviso().write_bytes(b"")
    except OSError:
        return "nada"
    hasta = time.monotonic() + ESPERA
    while time.monotonic() < hasta:
        time.sleep(CADA)
        if coge():
            return "sola"
        if not _aviso().exists():
            return "viene"
    _quita_aviso()
    return "nada"
