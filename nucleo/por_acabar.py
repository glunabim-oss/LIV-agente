"""Lo que toca varios archivos a la vez, apuntado antes de empezar para poder acabarlo si se corta.

Guardar un archivo es todo o nada. Guardar tres seguidos, no: si se va la luz o se llena el disco despues del primero, una
reunion dice que es de un proyecto y sus tareas siguen en otro. Por eso esos cambios se apuntan aqui ANTES, enteros, y se
quitan al acabar. Lo que siga apuntado se termina la proxima vez: al abrir LIV, con el pulso, o antes de tocar lo mismo.

Lo apuntado esta DECIDIDO, no «preparado»: dentro va todo lo que hay que cambiar, tambien lo primero. Quien lo recoge no tiene que
adivinar si se llego a empezar: lo hace, y lo que ya este hecho no se nota. Quien empieza un cambio y quien lo recoge cogen el mismo
cerrojo, el de lo que se cambia: el pulso no se adelanta a un cambio que se esta haciendo.

Si este archivo se daña no se sigue como si no hubiera nada: hasta que la persona lo mire, no se toca lo que podria estar a medias.

Este modulo solo guarda la lista. Como se acaba cada clase de cambio lo sabe quien lo empezo (`reuniones`, `proyectos`), y
tiene que poder hacerse dos veces seguidas sin que se note: no se sabe por donde se corto.
"""
from __future__ import annotations

import re
import threading
import time
import uuid

from . import lugar
from .errores import Fallo

CERROJO = threading.RLock()
QUEDA = "Está decidido y apuntado, pero el disco no me ha dejado terminarlo. Lo acabo yo en cuanto pueda: no hace falta que lo repitas."
NO_SE_LEE = "Está decidido y apuntado, pero uno de los archivos que cambia no se deja leer ahora. Lo acabo yo en cuanto se pueda: no hace falta que lo repitas."
TOCA = ("REUNIONES", "ACUERDOS", "TAREAS", "PROYECTOS")      # lo que cambian estos cambios


def vale(dato) -> bool:
    """Si se entiende entero. Un cambio que no se entiende no se salta: seria darlo por acabado."""
    son = dato.get("cambios")
    return isinstance(son, list) and all(isinstance(c, dict) and c.get("id") and isinstance(c.get("datos"), dict) and isinstance(c.get("clase"), str)
                                         and isinstance(c.get("sobre"), int) for c in son)


def _todo() -> list[dict]:
    son = lugar.lee(lugar.POR_ACABAR, {"cambios": []})["cambios"]
    if lugar.danado("POR_ACABAR"):
        raise Fallo("No he cambiado nada: se me quedó un cambio a medias y el apunte de cuál era se ha dañado. Antes de tocar reuniones o proyectos, la persona tiene que mirarlo en "
                    "Ajustes, «Versión y copia de seguridad».", "POR_ACABAR_DANADO", 409)
    if lugar.sin_leer(lugar.POR_ACABAR):
        raise Fallo("No he cambiado nada: otro programa tiene abierto un archivo mío y no puedo ver si quedaba algo a medias. Vuelve a probar en un momento.", "POR_ACABAR_LEER", 503)
    return son


def cuales(crudo: bytes) -> list[tuple[str, int]]:
    """De un archivo dañado, lo que aun se lea: que se estaba cambiando y sobre que."""
    return [(m[1].decode(), int(m[2])) for m in re.finditer(rb'"clase":\s*"([a-z_]+)",\s*"sobre":\s*(\d{1,9})\b', crudo)]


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
    return [c for c in _todo() if c["clase"].startswith(clase) and sobre in (None, c["sobre"])]


def se_ha_leido(*nombres: str) -> None:
    """Que la ultima lectura de esos archivos fue de verdad. Una que falla da lo mismo que un archivo vacio, y «no esta» seria mentira:
    el cambio se quitaria sin hacerlo. Que el archivo no exista si es una respuesta."""
    if any(lugar.danado(n) or lugar.sin_leer(getattr(lugar, n)) for n in nombres or TOCA):
        raise Fallo(NO_SE_LEE, "POR_ACABAR_LEER", 503)


def corre(cambio: dict, como):
    """Hacer lo que falta, con el cerrojo de lo que se cambia ya cogido. Con un fallo del disco se queda apuntado, y se dice asi; con otro, el cambio no vale y se quita."""
    for n in TOCA:
        lugar.lee(getattr(lugar, n), None)
    se_ha_leido()
    try:
        sale = como(cambio["datos"])
        se_ha_leido()
    except OSError as exc:
        raise Fallo(QUEDA, "POR_ACABAR", 507) from exc
    except Fallo as exc:
        if exc.code == "POR_ACABAR_LEER":
            raise
        if exc.status >= 500:
            raise Fallo(QUEDA, "POR_ACABAR", 507) from exc
        acabado(cambio)
        raise
    acabado(cambio)
    return sale
