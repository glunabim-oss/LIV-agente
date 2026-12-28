"""Que pieza lleva cada cosa, dicho en un solo sitio y al arrancar, no por el orden en que se cargan los archivos.

`programas` no conoce a quien controla los cambios de cada programa: se lo dice esto. Si falta, ese programa no se toca.
"""
from __future__ import annotations

from . import ejecuta_cad, programas


def monta() -> None:
    programas.pon_ejecutor("autocad", ejecuta_cad)
