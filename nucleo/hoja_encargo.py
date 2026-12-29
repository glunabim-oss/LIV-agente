"""Lo que consta de un encargo aparte, o de una rutina: un archivo por cada uno, mientras no se le ha contado a la persona.

Como en los chats (hoja.py): lo encargado se escribe antes de empezar; lo que se va a cambiar, antes de cambiarlo; y como acabo,
antes de decirlo. Si LIV se cierra en medio, al abrirla se cuenta lo que consta. No se vuelve a hacer solo.
"""
from __future__ import annotations

import json
import re
import threading

from . import lugar, sesion
from .errores import Fallo

ES = re.compile(r"e_[0-9a-f]{12}")
CERROJO = threading.Lock()
CORTADO = "LIV se cerró a mitad de «{}»."           # lo primero que se oye: dice cual


def _ruta(cual: str):
    if not ES.fullmatch(str(cual or "")):
        raise ValueError("no es un encargo")
    return lugar.ENCARGOS / f"{cual}.jsonl"


def _suma(cual: str, dato: dict) -> None:
    with CERROJO:
        lugar.suma(_ruta(cual), dato, firme=True)


def empieza(cual: str, titulo: str, encargo: str, origen: str, chat: str, dibuja: bool = False) -> None:
    try:
        _suma(cual, {"titulo": titulo, "encargo": encargo, "origen": origen, "chat": chat, **({"dibuja": True} if dibuja else {})})
    except OSError:
        raise Fallo("No he podido guardar el encargo en el disco, y no empiezo sin guardarlo. Mira si queda sitio.", "ENCARGO_DISCO", 500) from None


def va(cual: str, ve: str) -> None:
    """Lo que se va a cambiar ahora mismo. Si no se puede escribir, no se hace."""
    try:
        _suma(cual, {"va": str(ve)[:400]})
    except OSError:
        raise Fallo(sesion.NO_LO_HAGO, "ENCARGO_DISCO", 500) from None


def hizo(cual: str, ve: str, bien: bool) -> None:
    try:
        _suma(cual, {"hizo": str(ve)[:400], "ok": bool(bien)})
    except OSError:
        pass                                       # consta que iba a hacerlo: se dira que puede estar hecho


def acaba(cual: str, como: str, dice: str, usd: float, maqueta: str = "") -> bool:
    try:
        _suma(cual, {"fin": como, "dice": dice, "usd": round(usd, 5), **({"maqueta": maqueta} if maqueta else {})})
        return True
    except OSError:
        return False


def quita(cual: str) -> None:
    """Ya se le ha contado a la persona."""
    try:
        lugar.insiste(lambda: _ruta(cual).unlink(missing_ok=True))
    except OSError:
        pass                                       # se contara otra vez al abrir LIV


def _segun(crudo: str) -> dict | None:
    todo, iba, hechos = None, [], []
    fin = None
    for linea in crudo.splitlines():
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if d.get("titulo") and todo is None:
            todo = {k: str(d.get(k) or "") for k in ("titulo", "encargo", "origen", "chat")} | {"empezo": float(d.get("t") or 0), "dibuja": d.get("dibuja") is True}
        elif d.get("va"):
            iba.append(str(d["va"]))
        elif d.get("hizo"):
            if d["hizo"] in iba:
                iba.remove(d["hizo"])
            if d.get("ok"):
                hechos.append(str(d["hizo"]))
        elif d.get("fin"):
            fin = d
    if todo is None:
        return None
    if fin is not None:
        dice = str(fin.get("dice") or "") + (" El dibujo no se guardó al cerrarse LIV: si lo quieres, pídemelo otra vez." if todo["dibuja"] and fin["fin"] == "hecho" and not fin.get("maqueta") else "")
        return {**todo, "como": str(fin["fin"]), "dice": dice, "usd": float(fin.get("usd") or 0.0), "hechos": hechos, "maqueta": str(fin.get("maqueta") or "")}
    dice = [CORTADO.format(todo["titulo"])] + (["Consta que hizo: " + "; ".join(hechos[-6:]) + "."] if hechos else []) \
        + (["Iba a hacer «" + "», «".join(iba[-6:]) + "»: puede estar hecho, o a medias."] if iba else [] if hechos else ["No llegó a cambiar nada."]) \
        + ["Si todavía lo quieres, pídemelo otra vez."]
    return {**todo, "como": "cortado", "dice": " ".join(dice), "usd": 0.0, "hechos": hechos, "maqueta": ""}


def quedaron() -> list[dict]:
    """Los que no se le habian contado a la persona cuando se cerro LIV, en su orden."""
    sale = []
    try:
        rutas = list(lugar.ENCARGOS.glob("e_*.jsonl"))
    except OSError:
        return []
    for ruta in rutas:
        if not ES.fullmatch(ruta.stem):
            continue
        try:
            suyo = _segun(lugar.insiste(ruta.read_bytes).decode("utf-8", "replace"))
        except (OSError, ValueError, TypeError):
            continue
        if suyo is not None:
            sale.append({"id": ruta.stem, **suyo})
    return sorted(sale, key=lambda x: x["empezo"])
