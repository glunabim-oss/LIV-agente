"""Quien esta trabajando en este hilo: que ejecucion es, en que chat de «Trabajar», y donde se escribe lo que va a cambiar.

Es el contrato de todos los agentes, hablen con la persona o trabajen aparte: nadie cambia nada sin una ejecucion con su
identificador y su sitio donde apuntarlo antes. Quien no la tiene puede mirar y entregar lo suyo a quien se lo pidio, y nada mas.
"""
from __future__ import annotations

import contextvars
from collections.abc import Callable
from contextlib import contextmanager

from .errores import Fallo

SIN_APUNTAR = "Esto no lo hago desde aquí: no tengo dónde dejar escrito lo que voy a cambiar. No he tocado nada."

_EN: contextvars.ContextVar = contextvars.ContextVar("liv_trabajo", default="")
_TURNO: contextvars.ContextVar = contextvars.ContextVar("liv_turno", default="")
_ANTES: contextvars.ContextVar = contextvars.ContextVar("liv_antes", default=None)


@contextmanager
def ejecuta(cual: str, apunta: Callable[[str], None] | None = None, chat: str | None = None):
    """Todo lo que se haga aqui dentro es de esta ejecucion. `apunta` deja en el disco lo que se va a cambiar, y da un Fallo si no
    puede; sin el, aqui no se cambia nada. `chat`: el de «Trabajar», si es de otro que el de ahora."""
    if not cual:
        raise ValueError("una ejecucion sin identificador")
    puestos = [(_TURNO, _TURNO.set(cual)), (_ANTES, _ANTES.set(apunta)), (_EN, _EN.set(_EN.get() if chat is None else chat))]
    try:
        yield
    finally:
        for donde, antes in puestos:
            donde.reset(antes)


def turno(cual: str | None = None) -> str:
    """La ejecucion de este hilo, para saber luego que hizo. Con `cual`, se dice."""
    if cual is not None:
        _TURNO.set(cual)
    return _TURNO.get()


def va(ve: str) -> None:
    """Se va a cambiar algo. Vuelve cuando consta en el disco; si no se puede escribir, o no hay donde, sale un Fallo y no se hace.
    Es la misma regla para todos: hablando con LIV, en un chat, en un encargo aparte, con tarjeta o sin ella."""
    apunta = _ANTES.get()
    if apunta is None:
        raise Fallo(SIN_APUNTAR, "SIN_SITIO_DONDE_APUNTAR", 409)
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
