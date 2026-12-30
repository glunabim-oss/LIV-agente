"""Cuando acaba algo largo que la persona dejo haciendose: si ya no esta delante, se le dice en la tablet y el telefono.

Lo dejan aqui un encargo aparte (encargos.py) y un turno, hablando con ella o en un chat de «Trabajar» (turno.py). De lo pedido, solo lo
que ha tardado: en lo que se hace en un momento no da tiempo a irse. De una rutina, siempre: no la esta mirando nadie. Lo que para la
persona no se avisa, y lo que pidio desde la tablet a su PC tampoco sale de aqui: de eso ya avisa para_pc.py.

Se espera un poco. Si en ese rato toca algo, es que esta delante y lo ve en la ventana. Quien lo manda: en el servidor, empuja.py; en el
PC, enlace.py se lo pasa al servidor. Si LIV se cierra en ese momento se pierde el aviso, no lo hecho: eso sigue en su chat.
"""
from __future__ import annotations

import collections
import re
import threading
import time
from collections.abc import Callable

from . import habla

LARGO = 120                      # segundos: desde cuando algo es largo
VIEJO = 3600                     # pasado este rato ya no se avisa
CORTO = 160                      # letras que se dicen, como mucho
COMO = {"hecho": "LIV ha terminado", "completo": "LIV ha terminado", "medias": "LIV lo ha dejado a medias", "tope": "LIV lo ha dejado a medias"}
_CERROJO = threading.Lock()
_ESPERAN: collections.deque = collections.deque(maxlen=20)       # {"id", "titulo", "texto", "pedido", "chat", "t"}


def corto(dice: str) -> str:
    """Lo que se dice en voz alta de algo acabado: su primera frase, y si es larguisima, hasta donde quepa."""
    primera = re.split(r"(?<=[.!?…])\s+|\n+", str(dice or "").strip(), maxsplit=1)[0]
    return primera if len(primera) <= CORTO else primera[:CORTO].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def acabo(cual: str, que: str, como: str, dice: str, segundos: float, espera: str = "", rutina: bool = False, chat: str = "") -> None:
    """`como`: hecho, completo, medias, tope o fallo. `espera`: lo que se queda pendiente de un clic, si es eso."""
    if como == "parado" or segundos < LARGO and not rutina:
        return
    titulo = "LIV espera tu clic" if espera else COMO.get(como, "LIV no ha podido terminar")
    dicho = corto(re.sub(r"[*_`#]+", "", espera or habla.sin_marcas(dice)))
    with _CERROJO:
        _ESPERAN.append({"id": "fin_" + cual[:40], "titulo": titulo, "texto": f"«{que[:80]}»" + (f": {dicho}" if dicho else "."), "pedido": not rutina, "chat": chat, "t": time.time()})


def salen(quieto: Callable[[], float | None], calma: float, ahora: float | None = None) -> list[dict]:
    """Los que hay que avisar ya, y se van de aqui. `quieto`: segundos sin que la persona toque nada; None si no se puede saber."""
    ahora, van = time.time() if ahora is None else ahora, []
    with _CERROJO:
        if not _ESPERAN:
            return []
        hace = quieto()
        for x in list(_ESPERAN):
            lleva = ahora - x["t"]
            if hace is not None and hace < lleva or lleva > VIEJO:      # ha tocado algo despues: esta delante
                _ESPERAN.remove(x)
            elif lleva >= calma:
                _ESPERAN.remove(x)
                van.append(x)
    return van
