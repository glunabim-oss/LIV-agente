"""Adonde tiene que mirar la ventana despues de lo que LIV acaba de hacer.

El tema de cada herramienta ya dice que panel se ensena. Aqui va lo que falta para que se vea lo que se acaba de tocar:
el dia del calendario, el correo que se abre o el programa. Lo apunta quien lo sabe (la agenda, las tareas, `mostrar`) y
lo recoge `herramientas.con_tema`, que lo pone en el suceso que va a la ventana. Es de cada hilo: lo que mira un encargo
aparte no mueve la pantalla de quien esta hablando.
"""
from __future__ import annotations

import datetime as dt
import threading

_AQUI = threading.local()


def limpia() -> None:
    """Antes de usar una herramienta: lo de otra no cuenta."""
    _AQUI.dato = {}


def pon(**dato) -> None:
    _AQUI.dato = {**getattr(_AQUI, "dato", {}), **dato}


def dia(fecha) -> None:
    """El dia que se ensena en el calendario: una fecha, o su texto «2027-01-04». Vacio, no lo mueve."""
    if fecha:
        pon(dia=fecha.isoformat() if isinstance(fecha, dt.date) else str(fecha))


def toma() -> dict:
    dato = getattr(_AQUI, "dato", {})
    limpia()
    return dato
