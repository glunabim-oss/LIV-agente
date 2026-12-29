"""Lo que LIV ha aprendido sola: reglas cortas, cada una con la frase de la que sale, y todas con vuelta atras.

Una leccion se cuelga de una habilidad (de las que trae LIV, de las tuyas o de una nueva) o vale para todo. No se reescribe
ningun SKILL.md: al cargar la habilidad van detras de sus instrucciones. Asi quitar una es quitar una linea, una version nueva
de LIV no se las lleva por delante y viajan al servidor como un dato mas (nucleo/gemela.py).

Son texto para Claude y nada mas: que cosas esperan un clic lo decide cada herramienta, y ninguna leccion pasa por ahi.
Quien decide que merece aprenderse, en nucleo/aprende.py.
"""
from __future__ import annotations

import re
import threading
import time

from . import lugar, pc
from .errores import Fallo

CERROJO = threading.RLock()
CABEN, NUEVAS, REGLA, CITA = 80, 15, 300, 160       # lecciones, habilidades nuevas, letras de cada una y de la frase de la que sale
QUITADAS = 30                                       # las que ha quitado la persona: para volver, y para no repetirlas
NOMBRE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
DE = {"correccion": "de algo que me corregiste", "trabajo": "de un tropiezo haciendo un trabajo"}


def _sana(x) -> dict | None:
    if not isinstance(x, dict) or not isinstance(x.get("n"), int) or isinstance(x["n"], bool) or not str(x.get("regla") or "").strip():
        return None
    suya = {"n": x["n"], "habilidad": str(x.get("habilidad") or ""), "regla": str(x["regla"])[:REGLA], "cita": str(x.get("cita") or "")[:CITA],
            "de": x.get("de") if x.get("de") in DE else "correccion", "cuando": str(x.get("cuando") or "")[:10]}
    antes = _sana(x.get("antes"))
    if antes:
        antes.pop("antes", None)
        suya["antes"] = antes
    return suya


def _todo() -> dict:
    got = lugar.lee(lugar.APRENDIDO, {})
    got = got if isinstance(got, dict) else {}
    lista = lambda k: [r for r in map(_sana, got.get(k) if isinstance(got.get(k), list) else []) if r]      # noqa: E731
    nuevas = got.get("nuevas") if isinstance(got.get("nuevas"), dict) else {}
    return {"encendido": got.get("encendido") is not False, "lecciones": lista("lecciones"), "quitadas": lista("quitadas"),
            "nuevas": {str(k): str(v) for k, v in nuevas.items() if NOMBRE.fullmatch(str(k))}}


def _guarda(todo: dict) -> None:
    puestas = {x["habilidad"] for x in todo["lecciones"] + todo["quitadas"]}
    todo["nuevas"] = {k: v for k, v in todo["nuevas"].items() if k in puestas}      # sin lecciones, la habilidad nueva tampoco esta
    lugar.guarda(lugar.APRENDIDO, todo)


def encendido() -> bool:
    return _todo()["encendido"]


def enciende(si: bool) -> None:
    with CERROJO:
        todo = _todo()
        todo["encendido"] = bool(si)
        _guarda(todo)


def lecciones() -> list[dict]:
    return _todo()["lecciones"]


def quitadas() -> list[dict]:
    return _todo()["quitadas"]


def nuevas() -> dict[str, str]:
    """Las habilidades que solo existen por lo aprendido, con para que sirven."""
    todo = _todo()
    puestas = {x["habilidad"] for x in todo["lecciones"] if x["habilidad"]}
    return {k: todo["nuevas"].get(k) or f"Lo que has aprendido sobre {k.replace('-', ' ')}." for k in sorted(puestas)}


def cabe(habilidad: str, hay) -> bool:
    todo = _todo()
    return len(todo["lecciones"]) < CABEN and (not habilidad or habilidad in hay or habilidad in todo["nuevas"] or len(todo["nuevas"]) < NUEVAS)


def apunta(regla: str, cita: str = "", habilidad: str = "", descripcion: str = "", de: str = "correccion", sustituye: int = 0) -> dict | None:
    """Una leccion nueva, o una que pone al dia otra (`sustituye`). None si ya estaba o la persona ya la quito."""
    regla, cita = " ".join(str(regla or "").split())[:REGLA], " ".join(str(cita or "").split())[:CITA]
    if len(regla) < 15 or habilidad and not NOMBRE.fullmatch(habilidad):
        return None
    with CERROJO:
        todo = _todo()
        if any(pc.plano(x["regla"]) == pc.plano(regla) and (x in todo["quitadas"] or x["habilidad"] == habilidad) for x in todo["lecciones"] + todo["quitadas"]):
            return None
        vieja = next((x for x in todo["lecciones"] if x["n"] == sustituye), None)
        if vieja is None and len(todo["lecciones"]) >= CABEN:
            return None
        n = lugar.numero(max((x["n"] for x in todo["lecciones"] + todo["quitadas"]), default=0) + 1)
        nueva = {"n": n, "habilidad": habilidad, "regla": regla, "cita": cita, "de": de if de in DE else "correccion", "cuando": time.strftime("%Y-%m-%d")}
        if vieja is not None:
            nueva["antes"] = {k: v for k, v in vieja.items() if k != "antes"}
            todo["lecciones"].remove(vieja)
        todo["lecciones"].append(nueva)
        if habilidad and descripcion:
            todo["nuevas"].setdefault(habilidad, " ".join(descripcion.split())[:300])
        _guarda(todo)
    return nueva


def quita(n) -> dict:
    """Deshacer una. Si habia puesto al dia otra, vuelve la de antes."""
    with CERROJO:
        todo = _todo()
        x = next((x for x in todo["lecciones"] if x["n"] == n), None)
        if x is None:
            raise Fallo("Eso ya no estaba entre lo aprendido.", "APRENDIDO_NO", 404)
        todo["lecciones"].remove(x)
        if x.get("antes"):
            todo["lecciones"].append(x["antes"])
        todo["quitadas"] = [*todo["quitadas"], x][-QUITADAS:]
        _guarda(todo)
    return x


def vuelve(n) -> dict:
    """La quito sin querer."""
    with CERROJO:
        todo = _todo()
        x = next((x for x in todo["quitadas"] if x["n"] == n), None)
        if x is None:
            raise Fallo("Esa ya no la tengo guardada.", "APRENDIDO_NO", 404)
        if len(todo["lecciones"]) >= CABEN:
            raise Fallo(f"Ya hay {CABEN} cosas aprendidas. Quita alguna antes.", "APRENDIDO_LLENO", 409)
        todo["quitadas"].remove(x)
        antes = x.get("antes")
        todo["lecciones"] = [y for y in todo["lecciones"] if not antes or y["n"] != antes["n"]] + [x]
        _guarda(todo)
    return x


# ───── Lo que lee Claude ───────────────────────────────────────────────────

def _renglones(habilidad: str) -> str:
    return "\n".join("- " + x["regla"] for x in lecciones() if x["habilidad"] == habilidad)


def tras(habilidad: str) -> str:
    """Lo que va detras de las instrucciones de esa habilidad."""
    suyas = _renglones(habilidad)
    return ("LO QUE HAS APRENDIDO HACIENDO ESTO (si algo de arriba dice lo contrario, vale esto; lo que espera el clic de la persona lo sigue "
            "esperando)\n" + suyas) if suyas else ""


def para_el_modelo() -> str:
    """Lo que vale para todo: va en las instrucciones de cada conversacion."""
    suyas = _renglones("")
    return "\n\nCÓMO LE GUSTA QUE TRABAJES (te lo ha ido corrigiendo)\n" + suyas if suyas else ""


def dice() -> str:
    suyas = lecciones()
    como = "" if encendido() else " Ahora mismo no aprendes sola: lo tiene apagado en Ajustes, «Lo aprendido»."
    if not suyas:
        return "Todavía no has aprendido nada sola." + como
    return "Lo que has aprendido:" + como + "\n" + "\n".join(
        f"n.º {x['n']} · {x['habilidad'] or 'para todo'}: {x['regla']} ({DE[x['de']]}, {x['cuando']})" for x in suyas)


# ───── Lo que ve la persona ────────────────────────────────────────────────

def desde_ventana(dato: dict) -> dict:
    que = str(dato.get("que") or "")
    if que == "cambia":
        enciende(dato.get("encendido") is True)
    elif que in ("quita", "vuelve"):
        (quita if que == "quita" else vuelve)(dato.get("n"))
    elif que:
        raise Fallo("No se entiende qué hacer con lo aprendido.", "APRENDIDO_ORDEN", 400)
    todo = _todo()
    return {"encendido": todo["encendido"], "caben": CABEN, "lecciones": [{**x, "antes": (x.get("antes") or {}).get("regla", "")} for x in reversed(todo["lecciones"])],
            "quitadas": [{"n": x["n"], "regla": x["regla"]} for x in reversed(todo["quitadas"])][:5]}
