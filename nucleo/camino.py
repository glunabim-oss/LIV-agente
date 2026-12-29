"""Un cambio en un programa, de principio a fin y siempre igual: coger el sitio, dejarlo delante, anotarlo, mandarlo UNA vez y ver que consta.

Lo usan AutoCAD (`ejecuta_cad`), Revit (`ejecuta_revit`), Monday (`ejecuta_monday`) y el correo (`ejecuta_correo`). Lo que cambia
entre unos y otros es como se deja delante, que se prepara, que se manda y como se entiende la respuesta; el orden y lo que se
anota, no. No conoce a ninguno: cada uno trae lo suyo.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import control, operaciones
from .errores import Fallo


@dataclass
class Hecho:
    apunte: control.Apunte
    prueba: dict                                  # lo de antes, para comparar
    salida: object
    fallo: Exception | None
    sabido: str


def lleva(dibujo: dict, fija: Callable, anota: Callable, prepara: Callable, manda: Callable, sabe: Callable) -> Hecho:
    """`anota` da el apunte; `prepara`, la copia, lo que habra que comparar y el archivo; `manda` lo hace; `sabe` dice que consta con
    un fallo de los de ese programa, y su clave. Vuelve si se hizo o si no se sabe: lo que consta que no llego a hacerse sale como fallo."""
    apunte = control.reclama(dibujo, anota)   # desde aqui, este sitio es de este cambio
    try:
        fija(dibujo)
        copia, prueba, archivo = prepara()
        control.o_no_se_hace(lambda: apunte.envia(copia, prueba, archivo))        # queda escrito ANTES de llamar
    except BaseException as exc:
        apunte.no_sale(sabe(exc)[1] if isinstance(exc, Fallo) else type(exc).__name__)
        raise
    salida = fallo = None
    try:
        salida = manda()
    except BaseException as exc:                  # noqa: BLE001 - pase lo que pase, queda anotado lo que consta
        fallo = exc
    sabido, codigo = sabe(fallo) if fallo else (operaciones.RESPONDIDO, "")
    apunte.responde(sabido, codigo)
    if fallo is not None and (sabido == operaciones.RECHAZADO or not isinstance(fallo, Exception)):
        raise fallo
    return Hecho(apunte, prueba, salida, fallo, sabido)
