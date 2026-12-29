"""Un cambio en un programa, de principio a fin y siempre igual: coger el sitio, dejarlo delante, anotarlo, mandarlo UNA vez y ver que consta.

Lo usan AutoCAD (`ejecuta_cad`) y Revit (`ejecuta_revit`). Lo que cambia entre unos y otros es como se deja delante, que se prepara,
que se manda y como se entiende la respuesta; el orden y lo que se anota, no.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import control_cad, operaciones


@dataclass
class Hecho:
    apunte: control_cad.Apunte
    prueba: dict                                  # lo de antes, para comparar
    salida: object
    fallo: Exception | None
    sabido: str


def lleva(dibujo: dict, fija: Callable, anota: Callable, prepara: Callable, manda: Callable, sabe: Callable | None = None) -> Hecho:
    """`anota` da el apunte; `prepara`, la copia, lo que habra que comparar y el archivo; `manda` lo hace; `sabe` dice que consta con
    un fallo, y su clave. Vuelve si se hizo o si no se sabe: lo que consta que no llego a hacerse sale como fallo."""
    apunte = control_cad.reclama(dibujo, anota)   # desde aqui, este sitio es de este cambio
    try:
        fija(dibujo)
        copia, prueba, archivo = prepara()
        control_cad.o_no_se_hace(lambda: apunte.envia(copia, prueba, archivo))        # queda escrito ANTES de llamar
    except BaseException as exc:
        apunte.no_sale(exc)
        raise
    salida = fallo = None
    try:
        salida = manda()
    except BaseException as exc:                  # noqa: BLE001 - pase lo que pase, queda anotado lo que consta
        fallo = exc
    sabido = apunte.responde(fallo, sabe)
    if fallo is not None and (sabido == operaciones.RECHAZADO or not isinstance(fallo, Exception)):
        raise fallo
    return Hecho(apunte, prueba, salida, fallo, sabido)
