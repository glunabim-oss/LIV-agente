"""Un solo tipo de error que se puede ensenar: el mismo que usan el oido y la voz."""
from contextlib import contextmanager

from sentidos.contracts import Problem as Fallo

__all__ = ["Fallo", "sin_tocar"]


@contextmanager
def sin_tocar():
    """Lo que falle aqui dentro, falla antes de tocar nada: consta que no ha cambiado nada. Sin esto, un fallo no lo demuestra."""
    try:
        yield
    except Fallo as exc:
        exc.intacto = True
        raise
