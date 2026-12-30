"""El paso de trabajar a cerrarse: quien esta dentro, y cuando se puede cerrar la puerta sin dejar nada a medias.

Todo lo que empieza trabajo entra por aqui antes de empezarlo: lo que pide una ventana (nucleo/servidor.py), lo que LIV hace sola con el
pulso, lo que llega por correo o desde la tablet, y lo que va en su propio hilo (`aparte`), que sigue dentro hasta que acaba. Quien ya esta
dentro puede empezar mas cosas: la puerta no se cierra con alguien dentro.

Para reiniciarse hay dos pasos. PREPARAR la version (actualiza.py) no pasa por aqui y se hace trabajando. CERRARSE (`cierra`) es de una
vez: con el cerrojo cogido se mira que no quede nadie, y desde ese instante no entra nadie mas. Si queda alguien no pasa nada: la version
sigue preparada, y se vuelve a probar. Mirar si se esta ocupada y cerrarse despues, en dos veces, dejaba empezar algo entre medias.

De cada uno que esta dentro se sabe que clase de trabajo es y desde cuando (`dentro`): asi se dice a que se espera, y se distingue lo que
va de lo que se ha atascado. Nunca lo que se pidio, ni con que: solo su nombre, el que le pone quien lo empieza.

El cerrojo se tiene un momento. Nadie entra teniendo cogido uno de los que mira `libre` (encargos, reuniones): se esperarian uno a otro.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextlib import contextmanager

from .errores import Fallo

_CERROJO = threading.Lock()
_VA = {"van": {}, "cerrando": False}      # van: una llave por cada uno que esta dentro -> (que es, desde cuando)


class Cerrando(Fallo):
    def __init__(self):
        super().__init__("Me estoy reiniciando y vuelvo en un minuto. Esto no lo he hecho: pídemelo otra vez entonces.", "CERRANDO", 503)


def _entra(que: str) -> tuple[dict, object]:
    with _CERROJO:
        if not _VA["cerrando"]:
            llave = object()
            _VA["van"][llave] = (que, time.monotonic())
            return _VA["van"], llave
    print(f"No empiezo «{que}»: LIV se esta reiniciando.", flush=True)
    raise Cerrando


def _sale(van: dict, llave: object) -> None:
    with _CERROJO:
        van.pop(llave, None)


@contextmanager
def trabaja(que: str):
    """Lo que se haga aqui dentro no lo corta un reinicio. Si ya se esta cerrando, `Cerrando`, y no se empieza."""
    mio = _entra(que)
    try:
        yield
    finally:
        _sale(*mio)


def aparte(hace: Callable, *args, nombre: str) -> threading.Thread:
    """En su hilo. Cuenta desde ahora, y no desde que el hilo arranque, hasta que acabe."""
    mio = _entra(nombre)

    def corre():
        try:
            hace(*args)
        finally:
            _sale(*mio)
    hebra = threading.Thread(target=corre, daemon=True, name=nombre)
    try:
        hebra.start()
    except BaseException:
        _sale(*mio)
        raise
    return hebra


def cierra(libre: Callable[[], bool]) -> bool:
    """Cerrar la puerta, si no hay nadie dentro y `libre` dice que tampoco queda nada en marcha. True, solo a quien la cierra."""
    with _CERROJO:
        if _VA["cerrando"] or _VA["van"] or not libre():
            return False
        _VA["cerrando"] = True
    print("No queda nada en marcha: LIV se cierra para volver a abrirse.", flush=True)
    return True


def dentro() -> list[tuple[str, float]]:
    """Lo que hay en marcha, de lo mas antiguo a lo mas nuevo: (que es, segundos que lleva)."""
    with _CERROJO:
        van = sorted(_VA["van"].values(), key=lambda x: x[1])
    return [(que, time.monotonic() - desde) for que, desde in van]


def cerrando() -> bool:
    return _VA["cerrando"]
