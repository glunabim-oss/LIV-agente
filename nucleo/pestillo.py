"""El PIN de la ventana de LIV en este PC, si la persona pone uno.

Se pide al abrir LIV y cuando nadie toca el PC durante un rato. Mientras esta echado, el servidor no da nada a la ventana: ni lo que hay
en los paneles, ni lo que dice un aviso (solo cuantos esperan). LIV sigue trabajando detras.

Guarda la entrada a su ventana, no el disco: quien use el PC con la sesion de Windows abierta y sepa donde buscar llega a sus archivos.
Para eso esta el bloqueo de Windows. En el servidor no se usa: alli cada aparato tiene su PIN (aparatos.py).
"""
from __future__ import annotations

import hmac
import re
import secrets
import sys
import threading
import time

from . import aparatos, lugar
from .errores import Fallo

MINUTOS = (0, 5, 15, 30, 60)                 # 0: solo al abrirla
DE_SERIE = 15
SIEMPRE = ("pestillo", "pulso", "calla")     # lo unico que se atiende con el echado; del pulso, solo que lo esta
USA = ("turno", "mientras", "permiso", "reunion")     # hablarle o grabar tambien es estar, aunque no se toque el teclado
FALLOS, ESPERA, MAS = 5, 60, 900             # a los cinco fallos espera un minuto, y el doble cada vez, hasta quince
_CERROJO = threading.RLock()


def _puesto() -> dict:
    got = lugar.lee(lugar.PESTILLO, {})
    return got if isinstance(got, dict) and got.get("pin") and got.get("sal") else {}


def _limpio(dicho) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(dicho or "").upper())[:20]


def sin_tocar() -> float | None:
    """Segundos sin que nadie mueva el raton ni pulse una tecla en este PC, en LIV o en lo que sea. None si no se puede saber."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Ultimo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    ultimo = Ultimo(ctypes.sizeof(Ultimo), 0)
    try:
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(ultimo)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - ultimo.dwTime) & 0xFFFFFFFF) / 1000     # la cuenta de Windows da la vuelta cada 49 dias
    except (OSError, AttributeError):
        return None


def _da(suyo: dict, dicho) -> str:
    """Con que ha entrado: "pin", "codigo", o nada. Los fallos se cuentan en el disco: cerrar LIV y volverla a abrir no los borra."""
    ahora = time.time()
    falta = min(MAS, float(suyo.get("hasta") or 0) - ahora)           # con tope, por si alguien movio el reloj
    if falta > 0:
        raise Fallo(f"Demasiados fallos seguidos. Espera {_dura(falta)} y vuelve a probar.", "PESTILLO_ESPERA", 429)
    limpio = _limpio(dicho)
    huella = aparatos.cierra_pin(limpio, suyo["sal"])
    como = "pin" if hmac.compare_digest(huella, suyo["pin"]) else "codigo" if hmac.compare_digest(huella, str(suyo.get("codigo") or "")) else ""
    if como:
        if suyo.get("fallos"):
            lugar.guarda(lugar.PESTILLO, {**suyo, "fallos": 0, "hasta": 0})
        return como
    fallos = int(suyo.get("fallos") or 0) + 1
    espera = min(MAS, ESPERA * 2 ** (fallos - FALLOS)) if fallos >= FALLOS else 0
    lugar.guarda(lugar.PESTILLO, {**suyo, "fallos": fallos, "hasta": ahora + espera if espera else 0})
    if espera:
        raise Fallo(f"No es. Van {fallos} fallos seguidos: espera {_dura(espera)} y vuelve a probar.", "PESTILLO_ESPERA", 429)
    return ""


def _dura(s: float) -> str:
    return "un minuto" if s <= 60 else f"{int(-(-s // 60))} minutos"


class Pestillo:
    """El de esta LIV: si esta echado o no se sabe aqui, y se olvida al cerrarla."""

    def __init__(self) -> None:
        self.abierto = False
        self.usada = self.latido = time.monotonic()

    def _solo(self) -> float:
        """Segundos sin nadie delante. Con la ventana cerrada no hay latidos: cuenta desde el ultimo."""
        ahora, nadie = time.monotonic(), sin_tocar()
        usada = ahora - self.usada
        return max(usada if nadie is None else min(usada, nadie), ahora - self.latido)

    def echado(self, ruta: str = "") -> bool:
        """Si hay que pedir el PIN. Con `ruta`, ademas apunta que la ventana esta ahi."""
        with _CERROJO:
            suyo = {} if lugar.nube() else _puesto()
            minutos = suyo.get("minutos") or 0
            if suyo and self.abierto and minutos and self._solo() >= minutos * 60:
                self.abierto = False
            self.latido = time.monotonic()
            if ruta in USA and (self.abierto or not suyo):
                self.usada = self.latido
            return bool(suyo) and not self.abierto

    def deja(self, ruta: str) -> bool:
        """Antes de atender nada. Da si esta echado; lo que no se puede contestar asi, no pasa de aqui."""
        echado = self.echado(ruta)
        if echado and ruta not in SIEMPRE:
            raise Fallo("LIV está bloqueada. Pon tu PIN.", "PESTILLO", 423)
        return echado

    def echa(self) -> None:
        with _CERROJO:
            self.abierto = False

    def _abre(self) -> None:
        self.abierto = True
        self.usada = self.latido = time.monotonic()

    def estado(self) -> dict:
        suyo = _puesto()
        return {"puesto": bool(suyo), "minutos": suyo.get("minutos", DE_SERIE), "echado": bool(suyo) and not self.abierto}

    def haz(self, dato: dict) -> dict:
        """Lo que se pulsa: entrar, bloquearla ya, y en Ajustes poner el PIN, cambiarlo o quitarlo."""
        que = str(dato.get("que") or "")
        with _CERROJO:
            suyo = _puesto()
            if que == "entra":
                if not suyo:
                    self._abre()
                    return self.estado()
                como = _da(suyo, dato.get("pin"))
                if not como:
                    raise Fallo("No es. Prueba otra vez.", "PESTILLO_NO", 403)
                self._abre()
                if como == "codigo":                 # no recuerda el PIN: se quita, y que ponga otro
                    lugar.guarda(lugar.PESTILLO, {})
                    return {**self.estado(), "quitado": True}
                return self.estado()
            if self.echado():
                raise Fallo("LIV está bloqueada. Pon tu PIN.", "PESTILLO", 423)
            if que == "echa":
                if not suyo:
                    raise Fallo("Primero pon un PIN.", "PESTILLO_SIN", 409)
                self.echa()
                return self.estado()
            if que in ("pon", "quita") and suyo and _da(suyo, dato.get("antes")) != "pin":
                raise Fallo("Ese no es tu PIN de ahora.", "PESTILLO_NO", 403)
            if que == "quita":
                lugar.guarda(lugar.PESTILLO, {})
                return self.estado()
            if que == "minutos" and suyo:
                if dato.get("minutos") not in MINUTOS or isinstance(dato["minutos"], bool):
                    raise Fallo("Ese tiempo no lo conozco.", "PESTILLO_RATO", 400)
                lugar.guarda(lugar.PESTILLO, {**suyo, "minutos": dato["minutos"]})
                return self.estado()
            if que == "pon":
                pin = str(dato.get("pin") or "")
                if not re.fullmatch(r"[0-9]{4,12}", pin):
                    raise Fallo("El PIN son al menos cuatro cifras.", "PIN_CORTO", 400)
                if aparatos.facil(pin):
                    raise Fallo("Ese PIN se adivina enseguida. Elige otro.", "PIN_FACIL", 400)
                sal, codigo = secrets.token_hex(16), "".join(secrets.choice(aparatos.LETRAS) for _ in range(aparatos.LARGO))
                lugar.guarda(lugar.PESTILLO, {"sal": sal, "pin": aparatos.cierra_pin(pin, sal), "codigo": aparatos.cierra_pin(codigo, sal),
                                              "minutos": suyo.get("minutos", DE_SERIE), "fallos": 0, "hasta": 0})
                self._abre()
                return {**self.estado(), "codigo": f"{codigo[:5]}-{codigo[5:]}"}
            return self.estado()
