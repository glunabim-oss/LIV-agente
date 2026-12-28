"""Varios agentes trabajan a la vez, pero dentro de un programa solo cabe uno: AutoCAD, Revit, SketchUp y Blender tienen un
documento delante, y dos a la vez se lo cambiarian el uno al otro.

Quien usa uno lo tiene hasta que acaba su turno. Otro que lo necesite espera, y se dice a quien. Quien ya tiene un programa
y pide otro ocupado no espera: dos esperandose el uno al otro no acabarian nunca.
"""
from __future__ import annotations

import threading
import time

from . import hilo, programas, trabajos
from .errores import Fallo

DE_UNO = frozenset(("autocad", "revit", "sketchup", "blender"))
SUELTAS = {("sketchup", "boceto")}         # lo que se hace sin entrar en el programa
ESPERA = 20 * 60.0
_PUERTA = threading.Condition()
_TIENE: dict[str, tuple[object, str]] = {}         # programa -> (el agente que lo usa, su chat)


class Dejalo(Exception):
    """La persona ha dicho que pare mientras esperaba."""


def _de(chat: str) -> str:
    try:
        return f"«{trabajos.fila(chat)['titulo']}»"
    except Fallo:
        return "otro trabajo"


def coge(programa: str, quien, para, avisa) -> None:
    """Entrar en un programa. `para`: el aviso de que lo deje. `avisa(texto)`: se llama una vez, si hay que esperar."""
    if programa not in DE_UNO:
        return
    hasta, dicho = time.monotonic() + ESPERA, False
    with _PUERTA:
        while programa in _TIENE and _TIENE[programa][0] is not quien:
            nombre, otro = programas.POR_ID[programa].nombre, _de(_TIENE[programa][1])
            if any(q is quien for q, _ in _TIENE.values()) or time.monotonic() > hasta:
                raise Fallo(f"{nombre} lo está usando {otro}. No he hecho nada en él: díselo a la persona, y que lo pida cuando ese acabe.",
                            "PROGRAMA_EN_USO", 409)
            if not dicho:
                dicho = True
                avisa(f"{nombre} lo está usando {otro}: espero a que acabe")
            _PUERTA.wait(0.2)
            if para.is_set():
                raise Dejalo
        _TIENE[programa] = (quien, hilo.en())


def suelta(quien) -> None:
    """Al acabar el turno: todos los que tenga."""
    with _PUERTA:
        for programa in [p for p, (q, _) in _TIENE.items() if q is quien]:
            del _TIENE[programa]
        _PUERTA.notify_all()
