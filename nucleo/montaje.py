"""Que pieza lleva cada cosa, dicho en un solo sitio y al arrancar, no por el orden en que se cargan los archivos.

`programas` no conoce a quien controla los cambios de cada programa: se lo dice esto. Si falta, ese programa no se toca. Lo mismo el correo: sin quien lo apunte, no sale ninguno.
Y `control`, que decide cuando se suelta un cambio, tampoco conoce a los programas: aqui se le dice quien sabe si cada uno ha acabado.
"""
from __future__ import annotations

from . import almacen, autocad, control, correo, ejecuta_boleta, ejecuta_cad, ejecuta_correo, ejecuta_monday, ejecuta_revit, gemela, programas, revit, sitios

QUIEN = {"autocad": ejecuta_cad, "revit": ejecuta_revit, "monday": ejecuta_monday}


def monta() -> None:
    for cual, quien in QUIEN.items():
        programas.pon_ejecutor(cual, quien)
    for cual, quien in (("autocad", autocad), ("revit", revit)):
        control.pon_quien(cual, quien)
    correo.pon_salida(ejecuta_correo.hace)
    control.pon_otro(gemela.dudas_del_otro)


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV» de un cambio que no se sabe como quedo: lo mira quien lleva ese programa."""
    fila = next((f for f in almacen.lista(400) if f.op.id == cual), None) or control.busca(cual)
    suyo = sitios.de(fila.op.destino).id
    if suyo == "correo":
        return ejecuta_correo.comprueba(cual)
    if suyo in ejecuta_boleta.SITIOS:
        return ejecuta_boleta.comprueba(cual)
    return QUIEN["monday" if suyo in sitios.MONDAY else suyo].comprueba(cual)
