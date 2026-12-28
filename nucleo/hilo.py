"""En que chat de «Trabajar» se esta (trabajos.py), dicho por el hilo donde corre el turno. Vacio: en ninguno."""
from __future__ import annotations

import contextvars
from contextlib import contextmanager

_EN: contextvars.ContextVar = contextvars.ContextVar("liv_trabajo", default="")


_TURNO: contextvars.ContextVar = contextvars.ContextVar("liv_turno", default="")


def turno(cual: str | None = None) -> str:
    """El turno que esta corriendo en este hilo, para saber luego que hizo. Con `cual`, se dice."""
    if cual is not None:
        _TURNO.set(cual)
    return _TURNO.get()


def en() -> str:
    return _EN.get()


def entra(chat: str) -> None:
    _EN.set(chat)


@contextmanager
def dentro(chat: str):
    antes = _EN.set(chat or "")
    try:
        yield
    finally:
        _EN.reset(antes)
