"""Poner varios archivos que hablan unos de otros como si fuera uno, aunque se corte a la mitad.

Guardar un archivo es todo o nada; guardar cuatro, no. Asi que:
1. Se apunta entero lo que se va a poner (lugar.JUNTANDO). Si no se puede apuntar, no ha cambiado nada.
2. Desde ese momento esta DECIDIDO, y es lo que se lee: `lugar.lee` da lo nuevo de los cuatro aunque en el disco falte alguno. Nadie
   ve medio cambio, tampoco si el disco falla en el segundo.
3. Se escriben, y se quita el apunte. Si se corta, se acaba al abrir o con el pulso.

Quien guarde uno de ellos entretanto lo hace partiendo de lo nuevo, asi que lo suyo es posterior y vale: ese ya no se pone.
Solo puede haber uno a la vez: quien empieza, quien acaba y quien lo recoge tienen cogido CERROJO de principio a fin. Va antes que
el de cada archivo, y siempre en ese orden (nucleo/gemela.py).

Un apunte que no se entiende no se da por acabado: se aparta entero en «dañados» y se le dice a la persona. No se pierde nada: hasta
que los dos sitios no terminan, ninguno apunta que estan de acuerdo, y a la vuelta siguiente se vuelven a juntar.
"""
from __future__ import annotations

import contextlib
import hashlib
import threading
import uuid

from . import lugar, mezcla

# Una tarea dice el nombre de su proyecto; un vinculo, el numero de un contacto: llegan juntos o no llegan.
JUNTOS = ("AGENDA", "TAREAS", "CONTACTOS", "PROYECTOS", "VINCULOS", "REUNIONES", "ACUERDOS", "ENTREGADO", "PAGADO")
CERROJO = threading.RLock()
_VA: dict = {"lote": None, "ciego": False}         # el decidido que falta por acabar; y si hay un apunte que no se deja leer


class Ciego(Exception):
    """Hay un apunte, o uno de sus archivos, que ahora no se deja leer."""


def marca(dato) -> str:
    return "" if dato is mezcla.NADA else hashlib.sha256(mezcla._marca(dato).encode("utf-8")).hexdigest()


def vale(dato) -> bool:
    """Si se entiende entero. Una sola entrada rara, y no se sigue con las demas: seria dar por hecho lo que no se sabe leer."""
    van = dato.get("van")
    return isinstance(van, list) and bool(van) and isinstance(dato.get("id", ""), str) \
        and all(isinstance(c, dict) and c.get("cual") in JUNTOS and isinstance(c.get("era"), str) and isinstance(c.get("dato"), dict) for c in van) \
        and len({c["cual"] for c in van}) == len(van)


def olvida() -> None:
    """Como recien abierta: lo que se sepa, del disco."""
    _VA.update(lote=None, ciego=False)
    lugar.destapa()


def falta() -> bool:
    return bool(_VA["lote"]) or _VA["ciego"]


def cuales() -> set[str]:
    return {c["cual"] for c in _VA["lote"]["van"]} if _VA["lote"] else set()


def recoge() -> None:
    """Si quedo uno a medias, que desde ya se lea entero. Al abrir, antes de que nadie lea nada, o con el cerrojo de todos."""
    if _VA["lote"]:
        return
    lote = lugar.lee(lugar.JUNTANDO, None)
    if lote is None and lugar.sin_leer(lugar.JUNTANDO):
        _VA["ciego"] = True                        # no se sabe cuales estan a medias: hasta saberlo, ninguno se da por bueno
        for n in JUNTOS:
            lugar.tapa(getattr(lugar, n))
        raise Ciego
    if _VA["ciego"]:
        _VA["ciego"] = False
        lugar.destapa()
    if lote is None:
        return
    _VA["lote"] = lote
    for c in lote["van"]:
        _coloca(c)


def _coloca(c: dict) -> None:
    ruta = getattr(lugar, c["cual"])
    hay = lugar.del_disco(ruta, mezcla.NADA)
    if lugar.sin_leer(ruta):
        lugar.tapa(ruta)
    elif not lugar.danado(c["cual"]) and marca(hay) == c["era"]:
        lugar.encima(ruta, c["dato"])


def pon(van: list[dict]) -> None:
    """Con CERROJO y los de esos archivos cogidos, y sin otro a medias."""
    if len(van) < 2:
        for c in van:
            lugar.guarda(getattr(lugar, c["cual"]), c["dato"])
        return
    lote = {"id": uuid.uuid4().hex, "van": van}
    with lugar.sin_que_lean():                     # entre apuntarlo y que se lea no cabe nadie
        lugar.guarda(lugar.JUNTANDO, lote)
        _VA["lote"] = lote
        for c in van:
            lugar.encima(getattr(lugar, c["cual"]), c["dato"])
    with contextlib.suppress(OSError, Ciego):      # decidido esta; lo que el disco no deje escribir ahora se acaba luego
        acaba()


def acaba() -> dict[str, str]:
    """Escribir lo que falte del que esta decidido, y quitar el apunte. Dice que fue de cada uno: puesto, ya estaba, despues (alguien lo
    ha cambiado sobre lo nuevo) o danado (espera a que la persona elija, y entonces manda lo que elija)."""
    lote, como = _VA["lote"], {}
    if not lote:
        return como
    for c in lote["van"]:
        ruta, cual = getattr(lugar, c["cual"]), c["cual"]
        if lugar.tapada(ruta):
            lugar.destapa(ruta)
            _coloca(c)
            if lugar.tapada(ruta):
                raise Ciego
        if lugar.danado(cual):
            lugar.destapa(ruta)
            como[cual] = "danado"
        elif lugar.esta_encima(ruta):
            lugar.guarda(ruta, c["dato"])
            como[cual] = "puesto"
        else:
            como[cual] = "ya" if marca(lugar.del_disco(ruta, mezcla.NADA)) == marca(c["dato"]) else "despues"
    suyo = lugar.lee(lugar.JUNTANDO, None)
    if isinstance(suyo, dict) and suyo.get("id") == lote.get("id"):
        lugar.insiste(lambda: lugar.JUNTANDO.unlink(missing_ok=True))
    elif lugar.sin_leer(lugar.JUNTANDO):
        raise Ciego
    _VA["lote"] = None
    return como
