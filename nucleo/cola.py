"""Los trabajos repartidos que aun no caben, un archivo por cada uno, para que no se pierdan si LIV se cierra.

El archivo es el turno para empezar: antes de ponerse con un trabajo se borra el suyo, y si no se puede borrar no se empieza.
Asi, se cierre LIV cuando se cierre, ninguno empieza dos veces. Lo peor que puede pasar es que uno no llegue a empezar, y su
chat lo dice. Al abrir LIV los que quedaran no arrancan solos: gastan y piden clics, asi que los empieza la persona.
"""
from __future__ import annotations

import base64
import json
import time

from . import lugar, trabajos
from .errores import Fallo


def _hoja(chat: str):
    if not trabajos.ES.fullmatch(str(chat or "")):
        raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
    return lugar.COLA / f"{chat}.json"


def guarda(x: dict) -> None:
    """Uno que espera, con sus fotos: mientras espera, y nada mas, estan en el disco."""
    fotos = [{"nombre": f["nombre"], "tipo": f["tipo"], "datos": base64.b64encode(f["datos"]).decode("ascii")} for f in x["fotos"]]
    lugar.pon(_hoja(x["chat"]), json.dumps({"v": 1, "chat": x["chat"], "que": x["que"], "fotos": fotos, "puesto": time.time_ns()}, ensure_ascii=False).encode("utf-8"))


def quita(chat: str) -> None:
    """Deja de esperar: porque empieza, o porque ya no se quiere. OSError si no se puede, y entonces sigue esperando."""
    lugar.insiste(lambda: _hoja(chat).unlink(missing_ok=True))


def _lee(ruta) -> dict | None:
    """Uno, o None si no se entiende: en su chat sigue lo que se pidio, y dice que no llego a empezar."""
    try:
        d = json.loads(lugar.insiste(ruta.read_bytes).decode("utf-8"))
        fotos = [{"nombre": str(f["nombre"]), "tipo": str(f["tipo"]), "datos": base64.b64decode(f["datos"], validate=True)} for f in d["fotos"]]
        if d["chat"] != ruta.stem or not isinstance(d["que"], str) or not d["que"]:
            return None
        return {"chat": d["chat"], "que": d["que"], "fotos": fotos, "puesto": int(d["puesto"])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def quedaron() -> list[dict]:
    """Los que esperaban al cerrarse LIV, en su orden. Los que ya no hacen falta se quitan."""
    sale = []
    try:
        rutas = sorted(lugar.COLA.glob("t_*.json"))
    except OSError:
        return []
    for ruta in rutas:
        x = _lee(ruta)
        if x is None:
            continue
        # Sin su chat (se borro), o con algo hecho despues en el (otra version de LIV), ya no espera.
        if trabajos.hay(x["chat"]) and trabajos.sin_empezar(x["chat"]):
            sale.append(x)
        elif not lugar.danado("TRABAJOS"):
            try:
                quita(x["chat"])
            except OSError:
                pass
    return sorted(sale, key=lambda x: x["puesto"])
