"""Lo que se pide en cada chat de «Trabajar», y lo que LIV reparte: un archivo por encargo, desde que se piden hasta que acaban.

El archivo lleva el encargo entero, con sus fotos, y no se quita al empezar: se quita cuando el trabajo ha acabado, que no es
lo mismo que acabar el turno: si lo preparado espera un clic, sigue aqui. Lo que se pide hablando o escribiendo en un chat
entra igual, tambien antes de empezar, y con el turno que lo hace: si ese turno no esta en la hoja, no llego a empezar. En que
punto iba no se apunta aqui otra vez, para que no puedan decir cosas distintas: lo dice la hoja de su chat, donde lo pedido
se escribe, hasta el disco, antes de hacer nada. Asi:
  espera    en su hoja solo consta que se puso en la cola: seguro que no empezo
  cortado   consta que empezo y no que acabara: pudo hacer cosas
  fallo     acabo con un fallo: pudo hacer cosas
  permiso   algo de lo que preparo esperaba un clic: eso no se hizo. La tarjeta no se guarda, se prepara otra vez con lo que haya
Al abrir LIV ninguno arranca solo: gastan, piden clics y uno cortado puede estar hecho a medias. Los empieza la persona.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time

from . import lugar, trabajos
from .errores import Fallo

FOTO = re.compile(r"[0-9a-f]{64}")


def _hoja(chat: str):
    if not trabajos.ES.fullmatch(str(chat or "")):
        raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
    return lugar.COLA / f"{chat}.json"


def _foto(huella: str):
    return lugar.COLA / f"{huella}.foto"


def guarda(x: dict) -> None:
    """El encargo entero, hasta el disco. Las fotos, aparte: la que llevan varios esta una sola vez."""
    fotos = []
    for f in x["fotos"]:
        huella = hashlib.sha256(f["datos"]).hexdigest()
        if not _foto(huella).is_file():
            lugar.pon(_foto(huella), f["datos"])
        fotos.append({"nombre": f["nombre"], "tipo": f["tipo"], "huella": huella})
    x.setdefault("puesto", time.time_ns())
    lugar.pon(_hoja(x["chat"]), json.dumps({"v": 2, "chat": x["chat"], "que": x["que"], "fotos": fotos, "puesto": x["puesto"],
                                                 **({"turno": x["turno"]} if x.get("turno") else {})}, ensure_ascii=False).encode("utf-8"))


def quita(chat: str) -> None:
    """Ha acabado, o ya no se quiere."""
    lugar.insiste(lambda: _hoja(chat).unlink(missing_ok=True))
    _barre()


def _barre() -> None:
    """Las fotos que ya no lleva ningun trabajo. Si uno no se entiende, no se toca ninguna."""
    try:
        usadas = {f.get("huella") for r in lugar.COLA.glob("t_*.json") for f in json.loads(r.read_bytes())["fotos"]}
        for foto in lugar.COLA.glob("*.foto"):
            if foto.stem not in usadas:
                foto.unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass


def _datos(f: dict) -> bytes:
    if "datos" in f:                               # la 0.73.0 las llevaba dentro
        return base64.b64decode(f["datos"], validate=True)
    if not FOTO.fullmatch(f["huella"]):
        raise ValueError("no es una foto suya")
    datos = lugar.insiste(_foto(f["huella"]).read_bytes)
    if hashlib.sha256(datos).hexdigest() != f["huella"]:
        raise ValueError("la foto no es la que era")
    return datos


def _lee(ruta) -> dict | None:
    """Uno, o None si no se entiende: en su chat sigue lo que se pidio, y dice que no acabo."""
    try:
        d = json.loads(lugar.insiste(ruta.read_bytes).decode("utf-8"))
        fotos = [{"nombre": str(f["nombre"]), "tipo": str(f["tipo"]), "datos": _datos(f)} for f in d["fotos"]]
        if d["chat"] != ruta.stem or not isinstance(d["que"], str) or not d["que"]:
            return None
        return {"chat": d["chat"], "que": d["que"], "fotos": fotos, "puesto": int(d["puesto"]), **({"turno": str(d["turno"])} if d.get("turno") else {})}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _sin_empezar(x: dict, quedo: trabajos.Quedo) -> trabajos.Quedo:
    """Se guardo el encargo y LIV se cerro antes de empezarlo: queda como uno de la cola, con lo pedido a la vista en su chat. Si
    ademas habia algo suyo de antes sin acabar, manda eso."""
    x.pop("turno")
    if quedo.como and quedo.como != "espera":
        return quedo
    try:
        trabajos.en_cola(x["chat"], x["que"])
        guarda(x)
    except (OSError, Fallo):
        pass                                       # se ve igual en la lista; solo falta en su hoja
    return trabajos.Quedo("espera")


def quedaron() -> list[dict]:
    """Los que no habian acabado al cerrarse LIV, en su orden, cada uno con `parado`: en que punto iba. Los acabados se quitan."""
    sale = []
    try:
        rutas = sorted(lugar.COLA.glob("t_*.json"))
    except OSError:
        return []
    for ruta in rutas:
        x = _lee(ruta)
        if x is None:
            continue
        quedo = trabajos.como_quedo(x["chat"]) if trabajos.hay(x["chat"]) else trabajos.Quedo("")
        if x.get("turno") and trabajos.hay(x["chat"]) and not trabajos.consta_pedido(x["chat"], x["turno"]):
            quedo = _sin_empezar(x, quedo)
        if quedo.como:
            sale.append({**x, "parado": quedo.como, "espera": list(quedo.espera), "no": list(quedo.no), "iba": quedo.iba})
        elif not lugar.danado("TRABAJOS"):         # con la lista de chats rota, que no salga no quiere decir que se borrara
            try:
                quita(x["chat"])
            except OSError:
                pass
    return sorted(sale, key=lambda x: x["puesto"])
