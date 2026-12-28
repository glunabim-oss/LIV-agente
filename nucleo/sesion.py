"""Lo que la ventana necesita para seguir donde estaba: el turno que hay en marcha, o el ultimo, linea a linea.

La ventana se recarga, se corta o se cierra; el turno sigue aqui. Cada linea lleva de que turno es y su numero, asi que
quien se perdio algo pide desde donde se quedo. Solo se guarda el ultimo, y solo mientras LIV esta abierta: lo hablado
de otros dias esta en el diario, y lo que se hace en los planos, en su historial.
"""
from __future__ import annotations

import re
import threading
import uuid

V = 1
HILOS = re.compile(r"liv|trabajo|t_[0-9a-f]{12}")       # con ella, desde un panel, o un chat de «Trabajar»
COMO = ("completo", "parado", "fallo")


class Sesion:
    def __init__(self):
        self._cerrojo = threading.Lock()
        self._id, self._dicho, self._hilo = "", "", ""
        self._lineas: list[dict] = []
        self._marcha = False
        self.contadas: set[str] = set()            # los cambios sin aclarar que ya ha visto la ventana

    def empieza(self, dicho: str = "", hilo: str = "") -> str:
        with self._cerrojo:
            self._id, self._dicho, self._marcha, self._lineas = "tu_" + uuid.uuid4().hex, dicho, True, []
            self._hilo = hilo if HILOS.fullmatch(hilo or "") else ""
            return self._id

    def apunta(self, turno: str, evento: dict) -> dict:
        """La linea, con su numero. `fin` cierra el turno; despues ya no se le anade nada."""
        with self._cerrojo:
            if turno != self._id or not self._marcha:
                return evento
            evento = {**evento, "turno": turno, "sec": len(self._lineas) + 1}
            self._lineas.append(evento)
            if evento["t"] == "fin":
                self._marcha = False
            return evento

    def muda(self, hilo: str) -> None:
        """Lo que empezo hablando con ella ha resultado ser un trabajo."""
        with self._cerrojo:
            self._hilo = hilo

    def olvida(self) -> None:
        """Conversacion nueva: lo de antes no vuelve al recargar."""
        with self._cerrojo:
            if not self._marcha:
                self._id, self._dicho, self._hilo, self._lineas = "", "", "", []

    def turno(self, visto: str = "", sec=0) -> dict | None:
        """El turno, con las lineas que faltan: todas, o las que van detras de `sec` si es el que ya se estaba viendo."""
        with self._cerrojo:
            if not self._id:
                return None
            desde = max(0, sec) if visto == self._id and isinstance(sec, int) else 0
            return {"id": self._id, "dicho": self._dicho, "hilo": self._hilo, "marcha": self._marcha, "eventos": self._lineas[desde:]}
