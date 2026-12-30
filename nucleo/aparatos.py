"""Quien puede entrar en la LIV del servidor: la tablet, un navegador, el PC.

Cada aparato se da de alta con un codigo de un solo uso que caduca a los diez minutos, y se lleva una llave larga que es solo suya.
Aqui no se guarda ninguna llave, solo su huella: quien leyera este archivo no podria entrar con el. Una ventana pide ademas un PIN, que
la persona elige en ese aparato; a los cinco fallos seguidos el aparato deja de valer y hay que darlo de alta otra vez. El PC no lleva
PIN porque entra solo, y por eso no puede usar LIV: solo compartir los datos y dar de alta o quitar aparatos.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time

from . import cofre, lugar
from .errores import Fallo

LETRAS = "ABCDEFGHJKMNPQRSTVWXYZ23456789"        # sin las que se confunden al copiarlas a mano
LARGO, DURA = 10, 600                            # diez de estas letras dan mas de quinientos billones de codigos: en diez minutos no se prueba ni una pizca
FALLOS, TOPE = 5, 12
CLASES = ("ventana", "pc")
_CERROJO = threading.RLock()


def _todo() -> dict:
    got = lugar.lee(lugar.APARATOS, {})
    got = got if isinstance(got, dict) else {}
    if lugar.danado("APARATOS"):
        raise Fallo("No puedo leer qué aparatos pueden entrar, así que no dejo entrar a ninguno. En el servidor: sudo liv codigo.", "APARATOS_ROTO", 503)
    return {"casa": str(got.get("casa") or ""), "aparatos": [a for a in got.get("aparatos") or [] if isinstance(a, dict) and a.get("id")],
            "codigos": [c for c in got.get("codigos") or [] if isinstance(c, dict) and float(c.get("hasta") or 0) > time.time()]}


def _guarda(todo: dict) -> None:
    lugar.guarda(lugar.APARATOS, todo)


def casa() -> str:
    """El nombre de este servidor, sin decir nada de el: para que un PC sepa si vuelve al mismo."""
    with _CERROJO:
        todo = _todo()
        if not todo["casa"]:
            todo["casa"] = secrets.token_hex(12)
            _guarda(todo)
        return todo["casa"]


def _huella(llave) -> str:
    return hashlib.sha256(str(llave or "").encode("utf-8")).hexdigest()


def _limpio(codigo) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(codigo or "").upper())[:40]


def cierra_pin(pin: str, sal: str) -> str:
    return hashlib.scrypt(pin.encode("utf-8"), salt=bytes.fromhex(sal), n=2 ** 14, r=8, p=1).hex()


def facil(pin: str) -> bool:
    return len(set(pin)) < 3 or pin in "01234567890" or pin in "09876543210"


def codigo(clase: str = "ventana", pasa: str = "") -> dict:
    """Uno nuevo, para dar de alta un aparato. Se ensena una vez. `pasa`: el aparato que se cambia por el nuevo (la tablet, del navegador a la app)."""
    if clase not in CLASES:
        raise Fallo("Ese aparato no lo conozco.", "APARATO_CLASE", 400)
    dicho = "".join(secrets.choice(LETRAS) for _ in range(LARGO))
    with _CERROJO:
        todo = _todo()
        todo["codigos"] = [c for c in todo["codigos"] if c["clase"] != clase] + [{"huella": _huella(dicho), "clase": clase, "hasta": time.time() + DURA, "pasa": pasa}]
        _guarda(todo)
    return {"codigo": f"{dicho[:5]}-{dicho[5:]}", "minutos": DURA // 60, **({"pasa": True} if pasa else {})}


def alta(dicho, nombre, clase: str, pin: str = "") -> tuple[dict, str]:
    """Dar de alta un aparato con su codigo. Da el aparato y su llave, que no se vuelve a ver."""
    if clase == "ventana" and not re.fullmatch(r"\d{6,12}", str(pin or "")):
        raise Fallo("El PIN son al menos seis cifras.", "PIN_CORTO", 400)
    if clase == "ventana" and facil(pin):
        raise Fallo("Ese PIN se adivina enseguida. Elige otro.", "PIN_FACIL", 400)
    sena = _huella(_limpio(dicho))
    with _CERROJO:
        todo = _todo()
        suyo = next((c for c in todo["codigos"] if c["clase"] == clase and hmac.compare_digest(c["huella"], sena)), None)
        if suyo is None and any(hmac.compare_digest(c["huella"], sena) for c in todo["codigos"]):      # es bueno, pero para la otra puerta
            raise Fallo("Ese código es para LIV en tu PC, no para esta página. Ábrela en el PC y ponlo en Ajustes, «Nube y tablet»." if clase == "ventana"
                        else "Ese código es para una tablet o un teléfono: ponlo allí. Para enlazar LIV en el PC, pide otro en el servidor con: liv codigo pc", "CODIGO_OTRO", 403)
        if suyo is None:
            raise Fallo("Ese código no vale: puede haber caducado o haberse usado ya. Pide otro.", "CODIGO_NO", 403)
        if suyo.get("pasa"):
            todo["aparatos"] = [a for a in todo["aparatos"] if a["id"] != suyo["pasa"]]
        if len(todo["aparatos"]) >= TOPE:
            raise Fallo("Hay demasiados aparatos dados de alta. Quita alguno que ya no uses.", "APARATOS_TOPE", 409)
        llave, sal = secrets.token_urlsafe(32), secrets.token_hex(16)
        huecos = {a.get("hueco") for a in todo["aparatos"]}
        nuevo = {"id": secrets.token_hex(6), "clase": clase, "nombre": " ".join(str(nombre or "").split())[:40] or ("Tu PC" if clase == "pc" else "Un aparato"),
                 "huella": _huella(llave), "creado": time.time(), "visto": time.time(), "fallos": 0}
        if clase == "pc":
            hueco = next((h for h in range(1, lugar.HUECOS) if h not in huecos), None)
            if hueco is None:
                raise Fallo("Hay demasiados PC enlazados. Quita alguno que ya no uses.", "APARATOS_TOPE", 409)
            nuevo["hueco"] = hueco
        else:
            nuevo.update(sal=sal, pin=cierra_pin(pin, sal))
        todo["codigos"].remove(suyo)
        todo["aparatos"].append(nuevo)
        _guarda(todo)
    return nuevo, llave


def de_llave(llave, clase: str) -> dict | None:
    if not llave:
        return None
    sena = _huella(llave)
    with _CERROJO:
        return next((a for a in _todo()["aparatos"] if a.get("clase") == clase and not a.get("parado") and hmac.compare_digest(str(a.get("huella")), sena)), None)


def vale(cual: str) -> bool:
    with _CERROJO:
        return any(a["id"] == cual and not a.get("parado") for a in _todo()["aparatos"])


def comprueba(cual: str, pin) -> None:
    """El PIN de ese aparato. Uno solo a la vez: los fallos se cuentan aunque lleguen juntos."""
    with _CERROJO:
        todo = _todo()
        suyo = next((a for a in todo["aparatos"] if a["id"] == cual and not a.get("parado")), None)
        if suyo is None:
            raise Fallo("Este aparato ya no está dado de alta.", "APARATO_NO", 403)
        if not hmac.compare_digest(cierra_pin(str(pin or "")[:40], suyo["sal"]), suyo["pin"]):
            suyo["fallos"] = int(suyo.get("fallos") or 0) + 1
            quedan = FALLOS - suyo["fallos"]
            suyo["parado"] = quedan <= 0
            _guarda(todo)
            if quedan <= 0:
                raise Fallo("Han sido cinco fallos seguidos y este aparato ya no puede entrar. Dalo de alta otra vez con un código nuevo.", "APARATO_NO", 403)
            raise Fallo("Ese PIN no es. " + ("Queda un intento." if quedan == 1 else f"Quedan {quedan} intentos."), "PIN_NO", 403)
        suyo.update(fallos=0, visto=time.time())
        _guarda(todo)


def visto(cual: str) -> None:
    """Apuntar que ha entrado, como mucho cada hora: es para que la persona reconozca el que ya no usa."""
    with _CERROJO:
        todo = _todo()
        suyo = next((a for a in todo["aparatos"] if a["id"] == cual), None)
        if suyo and time.time() - float(suyo.get("visto") or 0) > 3600:
            suyo["visto"] = time.time()
            _guarda(todo)


def pon_aviso(cual: str, suyo: dict | None, texto: bool = True, app: bool = False) -> None:
    """Por donde se le avisa con LIV cerrada (nucleo/empuja.py), o nada para dejar de hacerlo. Se va con el aparato. `app`: la de Android, que
    ademas puede decirlo en voz alta."""
    with _CERROJO:
        todo = _todo()
        a = next((a for a in todo["aparatos"] if a["id"] == cual and a["clase"] == "ventana"), None)
        if a is None:
            return
        a.pop("aviso", None)
        if suyo is not None:
            for otro in todo["aparatos"]:          # el mismo navegador dado de alta dos veces: solo el ultimo
                if (hay := otro.get("aviso")) and hay.get("sena") == _huella(suyo["endpoint"])[:16]:
                    otro.pop("aviso")
            a["aviso"] = {"sena": _huella(suyo["endpoint"])[:16], "texto": texto, "app": app, "suyo": cofre.cifra(json.dumps(suyo))}
        _guarda(todo)


def con_avisos() -> list[dict]:
    """Los aparatos a los que se avisa: {"id", "suyo", "texto", "app", "sena"}. Uno que fallo el PIN cinco veces no: puede tenerlo otro."""
    with _CERROJO:
        hay = [a for a in _todo()["aparatos"] if isinstance(a.get("aviso"), dict) and not a.get("parado")]
    sale = []
    for a in hay:
        try:
            sale.append({"id": a["id"], "suyo": json.loads(cofre.abre(a["aviso"]["suyo"])), "texto": a["aviso"].get("texto") is not False, "app": a["aviso"].get("app") is True, "sena": str(a["aviso"].get("sena") or "")})
        except (OSError, ValueError, AttributeError, KeyError):
            continue
    return sale


def aviso_de(cual: str) -> dict | None:
    return next((a for a in con_avisos() if a["id"] == cual), None)


def quita(cual) -> None:
    with _CERROJO:
        todo = _todo()
        todo["aparatos"] = [a for a in todo["aparatos"] if a["id"] != cual]
        _guarda(todo)


def lista(este: str = "") -> list[dict]:
    with _CERROJO:
        return [{"id": a["id"], "nombre": a["nombre"], "clase": a["clase"], "visto": a.get("visto"), "parado": bool(a.get("parado")), "avisa": bool(a.get("aviso")), "este": a["id"] == este}
                for a in _todo()["aparatos"]]
