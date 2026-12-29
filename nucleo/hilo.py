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


_ANTES: contextvars.ContextVar = contextvars.ContextVar("liv_antes", default=None)


def antes_de_tocar(apunta) -> None:
    """Quien lleva el turno de este hilo deja aqui como se escribe en el disco lo que se va a hacer."""
    _ANTES.set(apunta)


def va(ve: str) -> None:
    """Se va a cambiar algo. Vuelve cuando consta en el disco; si no se puede escribir, sale un Fallo y no se hace. Es la misma
    regla hablando con LIV, en un chat, con tarjeta o sin ella."""
    apunta = _ANTES.get()
    if apunta is not None:
        apunta(str(ve))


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
