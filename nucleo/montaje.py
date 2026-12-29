"""Que pieza lleva cada cosa, dicho en un solo sitio y al arrancar, no por el orden en que se cargan los archivos.

`programas` no conoce a quien controla los cambios de cada programa: se lo dice esto. Si falta, ese programa no se toca.
"""
from __future__ import annotations

from . import control_cad, ejecuta_cad, ejecuta_monday, ejecuta_revit, programas, sitios

QUIEN = {"autocad": ejecuta_cad, "revit": ejecuta_revit, "monday": ejecuta_monday}


def monta() -> None:
    for cual, quien in QUIEN.items():
        programas.pon_ejecutor(cual, quien)


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV» de un cambio que no se sabe como quedo: lo mira quien lleva ese programa."""
    suyo = sitios.de(control_cad.busca(cual).op.destino).id
    return QUIEN["monday" if suyo in sitios.MONDAY else suyo].comprueba(cual)
