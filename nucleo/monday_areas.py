"""El Monday de la empresa por areas, y lo que lleva la persona: lo primero que se ve en su panel. No pide nada a
Monday: sale de lo que ya se sabe de el (el mapa, la guia de uso y lo ultimo mirado).

El area de cada tablero la dice la guia («Area: Finanzas»). Sin guia, o si no habla de el, la carpeta o el espacio en
que esta, si se llama como un area. Lo que no se sepa va aparte, sin inventarle una.
"""
from __future__ import annotations

import re

from . import monday, monday_api, monday_sistema, monday_reglas, monday_tablero, pc
from .errores import Fallo

AREAS = ("Comercial", "Finanzas", "Operaciones", "Dirección")
SUELTOS = "Otros tableros"
# Los que solo llevan automatizaciones («W1. Crea pago», «WF / De leads a CRM»): de fabrica no se ensenan.
AUTOMATICO = re.compile(r"^\W*w\d+\b|\bwf\b|\bworkflows?\b|\bautomatizaci(?:on|ones)\b", re.I)
MIAS = 60                       # tareas de la persona que se dan a la ventana


def _area_de(texto: str) -> str:
    """El area que nombra una carpeta o un espacio: «02 Finanzas» es Finanzas."""
    dicho = pc.plano(texto).split()
    return next((a for a in AREAS if pc.plano(a) in dicho), "")


def oculto(t: dict) -> bool:
    """Si ese tablero no se ensena en las listas de la ventana. Manda lo que haya elegido la persona."""
    elegido = (monday._mapa().get("ocultos") or {}).get(t["id"])
    return elegido if isinstance(elegido, bool) else bool(AUTOMATICO.search(pc.plano(t["nombre"])))


def oculta(cual, si: bool) -> None:
    """Solo en LIV: en Monday no cambia nada, y LIV lo sigue conociendo si se le pregunta por el."""
    t = monday._busca(cual)
    monday._guarda(ocultos={**(monday._mapa().get("ocultos") or {}), t["id"]: si})


def donde() -> dict[str, dict]:
    """De cada tablero, su area y, si esta en una carpeta de la guia, cual. Tambien de los ocultos."""
    return {t["id"]: {"area": a["n"], "de": f["n"] if f["es"] == "carpeta" else ""} for a in areas(todos=True) for f in a["filas"] for t in f["tableros"]}


def _filas(todos: bool = False) -> dict[str, list[dict]]:
    """Area -> sus filas. Una carpeta de la guia es una fila con todos sus tableros."""
    apartados = {a["t"]: a for a in monday_sistema._apartados() if a["area"]}
    estado = {f["id"]: f for f in monday._estado().get("tableros") or []}
    areas: dict[str, list[dict]] = {}
    carpetas: dict[str, dict] = {}
    for t in monday._tableros():
        if not todos and oculto(t):
            continue
        uno = {"id": t["id"], "n": t["nombre"], "cuantas": t["cuantas"], "tarde": (estado.get(t["id"]) or {}).get("atrasadas") or 0}
        suyos = [apartados[p["t"]] for p in monday_reglas.apartados({"nombre": t["nombre"], "carpeta": t.get("carpeta") or ""}) if p["t"] in apartados]
        a = next((x for x in suyos if x["es"] != "panel"), None)
        area = a["area"] if a else _area_de(t.get("carpeta") or "") or _area_de(t.get("espacio") or "") or SUELTOS
        if a and a["es"] == "carpeta":
            if a["t"] not in carpetas:
                carpetas[a["t"]] = {"n": a["t"], "es": "carpeta", "tableros": []}
                areas.setdefault(area, []).append(carpetas[a["t"]])
            carpetas[a["t"]]["tableros"].append(uno)
        else:
            areas.setdefault(area, []).append({"n": t["nombre"], "es": "", "tableros": [uno]})
    for a in apartados.values():                              # los dashboards: Monday no deja leerlos, solo abrirlos
        if a["es"] == "panel":
            areas.setdefault(a["area"], []).append({"n": a["t"], "es": "panel", "tableros": []})
    orden = {t: i for i, t in enumerate(apartados)}
    for filas in areas.values():
        filas.sort(key=lambda f: orden.get(f["n"], len(orden)))
    return areas


def areas(todos: bool = False) -> list[dict]:
    hay = _filas(todos)
    conocidas = {pc.plano(a): a for a in AREAS}
    juntas: dict[str, list[dict]] = {}
    for n, filas in hay.items():
        juntas.setdefault(conocidas.get(pc.plano(n), n), []).extend(filas)
    van = [a for a in AREAS if a in juntas] + sorted(a for a in juntas if a not in AREAS and a != SUELTOS) + [a for a in (SUELTOS,) if a in juntas]
    return [{"n": a, "filas": juntas[a]} for a in van]


def apunta_yo() -> None:
    """Quien es la persona en Monday, para saber cuales son sus tareas. Se pregunta una vez, al mirar sus tableros."""
    if monday._mapa().get("yo"):
        return
    try:
        yo = monday_api.pide("yo", monday_tablero._tuya()).get("me")
    except Fallo:
        return
    if isinstance(yo, dict) and yo.get("name"):
        monday._guarda(yo=monday._linea(yo["name"], 60))


def mio() -> dict:
    """Las tareas abiertas que lleva la persona en los tableros que se siguen, lo mas urgente primero."""
    yo = str(monday._mapa().get("yo") or "")
    suyas = [a for a in monday._con_dueno() if yo and pc.plano(yo) in [pc.plano(n) for n in a["quien"].split(", ")]]
    suyas.sort(key=lambda a: (-a["tarde"], a["dia"] or "9999", a["nombre"]))
    return {"yo": yo, "total": len(suyas),
            "tareas": [{k: a[k] for k in ("id", "t", "nombre", "tablero", "estado", "dia", "tarde")} for a in suyas[:MIAS]]}


def panel() -> dict:
    espacios = [e for e in dict.fromkeys(t["espacio"] for t in monday._tableros()) if e]
    return {"areas": areas(), "mio": mio(), "espacio": espacios[0] if len(espacios) == 1 else "",
            "ocultos": sum(1 for t in monday._tableros() if oculto(t))}


def raiz() -> str:
    """La direccion de su Monday: la de cualquiera de sus tableros, sin el tablero."""
    url = next((t["url"] for t in monday._tableros() if "/boards/" in t["url"]), "")
    return url.split("/boards/")[0] if url else ""
