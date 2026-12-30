"""El paso de trabajar a cerrarse: quien esta dentro, y cuando se puede cerrar la puerta sin dejar nada a medias.

Todo lo que empieza trabajo entra por aqui antes de empezarlo: lo que pide una ventana (nucleo/servidor.py), lo que LIV hace sola con el
pulso, lo que llega por correo o desde la tablet, y lo que va en su propio hilo (`aparte`), que sigue dentro hasta que acaba. Quien ya esta
dentro puede empezar mas cosas: la puerta no se cierra con alguien dentro.

Para reiniciarse hay dos pasos. PREPARAR la version (actualiza.py) no pasa por aqui y se hace trabajando. CERRARSE (`cierra`) es de una
vez: con el cerrojo cogido se mira que no quede nadie, y desde ese instante no entra nadie mas. Si queda alguien no pasa nada: la version
sigue preparada, y se vuelve a probar. Mirar si se esta ocupada y cerrarse despues, en dos veces, dejaba empezar algo entre medias.

El cerrojo se tiene un momento. Nadie entra teniendo cogido uno de los que mira `libre` (encargos, reuniones): se esperarian uno a otro.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from contextlib import contextmanager

from .errores import Fallo

_CERROJO = threading.Lock()
_VA = {"dentro": 0, "cerrando": False}


class Cerrando(Fallo):
    def __init__(self):
        super().__init__("Me estoy reiniciando y vuelvo en un minuto. Esto no lo he hecho: pídemelo otra vez entonces.", "CERRANDO", 503)


def _entra() -> dict:
    with _CERROJO:
        if _VA["cerrando"]:
            raise Cerrando
        _VA["dentro"] += 1
        return _VA


def _sale(va: dict) -> None:
    with _CERROJO:
        va["dentro"] -= 1


@contextmanager
def trabaja():
    """Lo que se haga aqui dentro no lo corta un reinicio. Si ya se esta cerrando, `Cerrando`, y no se empieza."""
    va = _entra()
    try:
        yield
    finally:
        _sale(va)


def aparte(hace: Callable, *args, nombre: str) -> threading.Thread:
    """En su hilo. Cuenta desde ahora, y no desde que el hilo arranque, hasta que acabe."""
    va = _entra()

    def corre():
        try:
            hace(*args)
        finally:
            _sale(va)
    hebra = threading.Thread(target=corre, daemon=True, name=nombre)
    try:
        hebra.start()
    except BaseException:
        _sale(va)
        raise
    return hebra


def cierra(libre: Callable[[], bool]) -> bool:
    """Cerrar la puerta, si no hay nadie dentro y `libre` dice que tampoco queda nada en marcha. True, solo a quien la cierra."""
    with _CERROJO:
        if _VA["cerrando"] or _VA["dentro"] or not libre():
            return False
        _VA["cerrando"] = True
        return True


def cerrando() -> bool:
    return _VA["cerrando"]
