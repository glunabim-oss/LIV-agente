"""Lo que toca varios archivos a la vez, apuntado antes de empezar para poder acabarlo si se corta.

Guardar un archivo es todo o nada. Guardar tres seguidos, no: si se va la luz o se llena el disco despues del primero, una
reunion dice que es de un proyecto y sus tareas siguen en otro. Por eso esos cambios se apuntan aqui ANTES, enteros, y se
quitan al acabar. Lo que siga apuntado se termina la proxima vez: al abrir LIV, con el pulso, o antes de tocar lo mismo.

Este modulo solo guarda la lista. Como se acaba cada clase de cambio lo sabe quien lo empezo (`reuniones`, `proyectos`), y
tiene que poder hacerse dos veces seguidas sin que se note: no se sabe por donde se corto.
"""
from __future__ import annotations

import threading
import time
import uuid

from . import lugar
from .errores import Fallo

CERROJO = threading.RLock()
QUEDA = "Está decidido y apuntado, pero el disco no me ha dejado terminarlo. Lo acabo yo en cuanto pueda: no hace falta que lo repitas."


def _todo() -> list[dict]:
    got = lugar.lee(lugar.POR_ACABAR, {})
    son = got.get("cambios") if isinstance(got, dict) else None
    return [c for c in (son if isinstance(son, list) else []) if isinstance(c, dict) and c.get("id") and isinstance(c.get("datos"), dict)
            and isinstance(c.get("clase"), str) and isinstance(c.get("sobre"), int)]


def empieza(clase: str, sobre: int, datos: dict) -> dict:
    """Apuntarlo. Si no se puede, no se empieza: no ha cambiado nada."""
    cambio = {"id": uuid.uuid4().hex, "clase": clase, "sobre": sobre, "cuando": time.time(), "datos": datos}
    with CERROJO:
        try:
            lugar.guarda(lugar.POR_ACABAR, {"cambios": _todo() + [cambio]})
        except OSError as exc:
            raise Fallo("No he cambiado nada: esto toca varias cosas a la vez, antes lo apunto, y el disco no me deja escribir. Mira si queda sitio.",
                        "POR_ACABAR_DISCO", 507) from exc
    return cambio


def acabado(cambio: dict) -> None:
    """Quitarlo. Si no se puede, no pasa nada: se hara otra vez, y hacerlo dos veces es lo mismo que una."""
    with CERROJO:
        quedan = [c for c in _todo() if c["id"] != cambio["id"]]
        try:
            if quedan:
                lugar.guarda(lugar.POR_ACABAR, {"cambios": quedan})
            else:
                lugar.insiste(lambda: lugar.POR_ACABAR.unlink(missing_ok=True))
        except (OSError, Fallo):
            pass


def de(clase: str, sobre: int | None = None) -> list[dict]:
    """Los que siguen a medias, por orden. `clase` es como empieza su nombre."""
    if not lugar.POR_ACABAR.exists():
        return []
    return [c for c in _todo() if c["clase"].startswith(clase) and sobre in (None, c["sobre"])]


def corre(cambio: dict, como):
    """Hacer lo que falta. Con un fallo del disco se queda apuntado, y se dice asi; con otro, el cambio no vale y se quita."""
    try:
        sale = como(cambio["datos"])
    except OSError as exc:
        raise Fallo(QUEDA, "POR_ACABAR", 507) from exc
    except Fallo as exc:
        if exc.status >= 500:
            raise Fallo(QUEDA, "POR_ACABAR", 507) from exc
        acabado(cambio)
        raise
    acabado(cambio)
    return sale
