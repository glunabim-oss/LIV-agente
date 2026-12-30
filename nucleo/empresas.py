"""De que empresa es cada proyecto, para quien lleva varias y no quiere mezclarlas.

No se adivina: se sabe por datos fijos, y se dice por cual.

- «dicho»: lo dijo la persona. Manda sobre todo lo demas.
- «carpeta»: su carpeta esta dentro de otra que lleva el nombre de esa empresa, y de ninguna otra.
- «monday»: viene de Monday, y la persona dijo de que empresa es lo de Monday.

Las hay principales y las hay que son solo el formato de otra: una subcontratada que pone su logo en algunos proyectos. El
proyecto es siempre de la principal; el formato dice con que logo sale, y nada mas. Se guarda como una empresa que lleva en
`de` a la suya, y al decir que un proyecto es de ella se entiende eso.

Si la carpeta dice una y Monday otra, ninguna: se queda sin empresa hasta que la persona lo diga.

Se guarda en un archivo suyo: una LIV anterior no lo conoce, y asi no puede borrarlo. Un proyecto se recuerda por cuando
se apunto, que es lo mismo en el PC y en el servidor aunque le cambie el numero; uno que solo esta en Monday, por su
elemento de alli. Una empresa nueva lleva la marca de su nombre: apuntada en los dos sitios, es la misma.
"""
from __future__ import annotations

import hashlib
import re
import threading

from . import agenda, lugar, proyectos, vinculos
from .errores import Fallo

CERROJO = threading.RLock()
TOPE = 8                         # empresas: una por color
NOMBRE = 30
SIN = "sin empresa"
COMO = {"dicho": "Lo dijiste tú.", "carpeta": "Por la carpeta en la que está.", "monday": "Porque está en tu Monday.",
        "choca": "Su carpeta dice una y Monday otra: dime tú cuál es."}
_USUARIO = re.compile(r"^(?:[a-z]:)?[\\/]+(?:users|usuarios|home)[\\/]+[^\\/]+[\\/]*", re.I)     # la carpeta de la persona se llama como quiera


# ───── Lo que se guarda ─────

def _todo() -> dict:
    got = lugar.lee(lugar.EMPRESAS, {})
    got = got if isinstance(got, dict) else {}
    lista, ids, nombres = [], set(), set()
    for e in got.get("empresas") if isinstance(got.get("empresas"), list) else []:
        if not isinstance(e, dict):
            continue
        cual, nombre = str(e.get("id") or ""), agenda._texto(e.get("nombre"), NOMBRE)
        if not cual or not proyectos._palabras(nombre) or cual in ids or agenda._plano(nombre) in nombres:
            continue
        ids.add(cual)
        nombres.add(agenda._plano(nombre))
        color = e.get("color")
        lista.append({"id": cual, "nombre": nombre, "color": color if isinstance(color, int) and 1 <= color <= TOPE else 1 + len(lista) % TOPE,
                      "de": str(e.get("de") or "")})
    solas = {e["id"] for e in lista if not e["de"]}
    for e in lista:                               # un formato es de una principal; si no la hay, lo es ella
        e["de"] = e["de"] if e["de"] in solas else ""
    de = got.get("de") if isinstance(got.get("de"), dict) else {}
    return {"version": 1, "empresas": lista[:TOPE], "de": {str(k): str(v) for k, v in de.items() if isinstance(v, str)}, "monday": str(got.get("monday") or "")}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.EMPRESAS, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar las empresas ({type(exc).__name__}).", "EMPRESAS_DISCO", 500) from exc


def _halla(todo: dict, dicho) -> dict:
    """Una por su marca o por su nombre, entero. No se busca la que se parezca: es justo lo que no puede confundirse."""
    texto = str(dicho or "").strip()
    una = next((e for e in todo["empresas"] if e["id"] == texto or agenda._plano(e["nombre"]) == agenda._plano(texto)), None)
    if una is None:
        hay = ", ".join(e["nombre"] for e in todo["empresas"])
        raise Fallo(f"No hay ninguna empresa que se llame «{texto[:40]}». " + (f"Las que hay son: {hay}." if hay else
                    "Aún no ha puesto ninguna: se ponen en «Proyectos», con «Separar por empresa»."), "EMPRESA_NADA", 404)
    return una


def lista() -> list[dict]:
    return _todo()["empresas"]


def _principal(todo: dict, cual: str) -> str:
    return next((e["de"] or e["id"] for e in todo["empresas"] if e["id"] == cual), "")


def _se_dice(todo: dict, cual: str) -> str:
    """«Hidrotec», o «Hidrotec, con el formato de Acme»."""
    e = next((e for e in todo["empresas"] if e["id"] == cual), None)
    if e is None:
        return ""
    suya = next((x for x in todo["empresas"] if x["id"] == e["de"]), None)
    return f"{suya['nombre']}, con el formato de {e['nombre']}" if suya else e["nombre"]


def cuales() -> str:
    """Las que hay, para decirselo a Claude: las principales, y de quien es cada formato."""
    todas = lista()
    return ", ".join(e["nombre"] + "".join(f" (y su formato {f['nombre']}, que es solo el logo: el proyecto es de {e['nombre']})" for f in todas if f["de"] == e["id"])
                     for e in todas if not e["de"])


def una(dicho) -> dict:
    return _halla(_todo(), dicho)


def pon(nombres) -> None:
    """Empresas nuevas. Las que ya estan se dejan como estan."""
    with CERROJO:
        todo = _todo()
        for dicho in nombres if isinstance(nombres, list) else [nombres]:
            nombre = agenda._texto(dicho, NOMBRE)
            if not proyectos._palabras(nombre):
                continue
            plano = agenda._plano(nombre)
            if any(agenda._plano(e["nombre"]) == plano for e in todo["empresas"]):
                continue
            if len(todo["empresas"]) >= TOPE:
                raise Fallo(f"Caben {TOPE} empresas.", "EMPRESAS_LLENO", 409)
            cual, ya = hashlib.sha256(plano.encode()).hexdigest()[:10], {e["id"] for e in todo["empresas"]}
            while cual in ya:                     # una que se llamaba asi y ahora se llama de otra manera
                cual = hashlib.sha256(cual.encode()).hexdigest()[:10]
            usados = {e["color"] for e in todo["empresas"]}
            todo["empresas"].append({"id": cual, "nombre": nombre, "color": next(c for c in range(1, TOPE + 1) if c not in usados), "de": ""})
        _guarda(todo)


def cambia(cual, nombre) -> None:
    with CERROJO:
        todo, dicho = _todo(), agenda._texto(nombre, NOMBRE)
        e = _halla(todo, cual)
        if not proyectos._palabras(dicho):
            raise Fallo("La empresa necesita un nombre.", "EMPRESA_NOMBRE", 400)
        if any(o is not e and agenda._plano(o["nombre"]) == agenda._plano(dicho) for o in todo["empresas"]):
            raise Fallo("Ya hay una empresa que se llama así.", "EMPRESA_YA", 409)
        e["nombre"] = dicho
        _guarda(todo)


def depende(cual, de) -> None:
    """Es solo el formato de otra, o deja de serlo (`de` vacio). Sus proyectos lo siguen."""
    with CERROJO:
        todo = _todo()
        e, suya = _halla(todo, cual), _halla(todo, de) if de else None
        if suya and (suya is e or suya["de"]):
            raise Fallo("Un formato es de una empresa principal, y esa no lo es.", "EMPRESA_FORMATO", 409)
        if suya and any(x["de"] == e["id"] for x in todo["empresas"]):
            raise Fallo(f"«{e['nombre']}» tiene formatos suyos: di antes de quién son.", "EMPRESA_FORMATO", 409)
        e["de"] = suya["id"] if suya else ""
        todo["monday"] = _principal(todo, todo["monday"])
        _guarda(todo)


def quita(cual) -> None:
    """Se va la empresa, y no sus proyectos: quedan sin ella."""
    with CERROJO:
        todo = _todo()
        e = _halla(todo, cual)
        if any(x["de"] == e["id"] for x in todo["empresas"]):
            raise Fallo(f"«{e['nombre']}» tiene formatos suyos: quítalos antes, o di de quién son.", "EMPRESA_FORMATO", 409)
        todo["empresas"].remove(e)
        todo["de"] = {k: v for k, v in todo["de"].items() if v != e["id"]}
        todo["monday"] = "" if todo["monday"] == e["id"] else todo["monday"]
        _guarda(todo)


def pon_monday(cual) -> None:
    """De que empresa es lo de Monday. Vacio: de ninguna en concreto."""
    with CERROJO:
        todo = _todo()
        todo["monday"] = _principal(todo, _halla(todo, cual)["id"]) if cual else ""
        _guarda(todo)


# ───── De cual es un proyecto ─────

def _clave(p: dict | None, m: dict | None) -> str:
    return (repr(float(p["creado"])) if p["creado"] else f"n{p['id']}") if p else "m" + str(m["id"])


def _seguidas(nombre: str, carpeta: str) -> bool:
    return proyectos._seguidas(proyectos._palabras(nombre), proyectos._palabras(carpeta))


def _por_carpeta(todo: dict, ruta: str) -> str:
    """La empresa que nombra alguna de las carpetas donde esta la suya. La suya no cuenta: su nombre es el del proyecto, y puede
    ser para otra empresa. Ni la de la persona ni la de su OneDrive, que son de todos."""
    dentro = [c for c in re.split(r"[\\/]+", _USUARIO.sub("", ruta)) if c][:-1]
    son = {e["id"] for e in todo["empresas"] for c in dentro if not agenda._plano(c).startswith("onedrive") and _seguidas(e["nombre"], c)}
    formatos = {x for x in son if _principal(todo, x) != x}
    if len({_principal(todo, x) for x in son}) != 1 or len(formatos) > 1:
        return ""
    return (formatos or son).pop()                # dentro de la suya, la del formato dice mas


def de(o: dict, todo: dict | None = None) -> tuple[str, str]:
    """(la marca de su empresa, o la del formato con que sale; por que se sabe). `o`: una obra de `vinculos.obras`."""
    todo = todo or _todo()
    vale, p, m = {e["id"] for e in todo["empresas"]}, o["p"], o["m"]
    for clave in ([_clave(p, None)] if p else []) + ([_clave(None, m)] if m else []):
        if todo["de"].get(clave) in vale:
            return todo["de"][clave], "dicho"
    por_carpeta = _por_carpeta(todo, p["carpeta"]) if p and p["carpeta"] else ""
    por_monday = todo["monday"] if m and o["como"] != "nombre" and todo["monday"] in vale else ""       # «se llaman igual» no lo ha confirmado nadie
    if por_carpeta and por_monday and _principal(todo, por_carpeta) != por_monday:
        return "", "choca"
    return (por_carpeta, "carpeta") if por_carpeta else (por_monday, "monday") if por_monday else ("", "")


def de_esa(cual) -> set[int]:
    """Los proyectos de este PC que son de una empresa, con el formato que sea; o, dicho un formato, los que salen con el."""
    todo = _todo()
    quiere = _halla(todo, cual)["id"]
    return {o["p"]["id"] for o in vinculos.obras() if o["p"] for x, _como in [de(o, todo)] if quiere in (x, _principal(todo, x))}


def por_proyecto() -> dict[int, tuple[str, str]]:
    """De cada proyecto de este PC: como se llama su empresa y por que se sabe. Sin empresas puestas, nada."""
    todo = _todo()
    if not todo["empresas"]:
        return {}
    return {o["p"]["id"]: (_se_dice(todo, cual), como) for o in vinculos.obras() if o["p"] for cual, como in [de(o, todo)]}


def asigna(p: dict | None, m: dict | None, cual) -> None:
    """La persona dice de que empresa es. Vacio: se olvida lo dicho, y vuelve a lo que se sepa por lo demas."""
    with CERROJO:
        todo = _todo()
        suya = _halla(todo, cual)["id"] if str(cual or "").strip() else ""
        for clave in ([_clave(p, None)] if p else []) + ([_clave(None, m)] if m else []):
            todo["de"].pop(clave, None)
        if suya:
            todo["de"][_clave(p, m)] = suya
        _guarda(todo)


def asigna_obra(clave, cual) -> None:
    """Desde la ventana: el proyecto se dice por su numero, o «m123» si solo esta en Monday."""
    solo = clave[1:] if isinstance(clave, str) and clave.startswith("m") else None
    n = None if solo else proyectos._solo_numero(clave)
    o = next((o for o in vinculos.obras() if (solo and not o["p"] and str(o["m"]["id"]) == solo) or (o["p"] and o["p"]["id"] == n)), None)
    if o is None:
        raise Fallo("Ese proyecto ya no está.", "PROYECTO_NADA", 404)
    asigna(o["p"], o["m"], cual)


def desde_ventana(dato: dict) -> None:
    """Un clic en la hoja de las empresas."""
    if dato.get("pon") is not None:
        pon(dato["pon"])
    elif dato.get("formato"):
        depende(dato["formato"], dato.get("de"))
    elif dato.get("cambia"):
        cambia(dato["cambia"], dato.get("nombre"))
    elif dato.get("quita"):
        quita(dato["quita"])
    elif dato.get("monday") is not None:
        pon_monday(dato["monday"])
    else:
        raise Fallo("No se entiende qué hacer con las empresas.", "EMPRESA_ORDEN", 400)


def viste(obras: list[dict]) -> dict:
    """Para el panel: las que hay, de cual es lo de Monday y, por cada obra y en su orden, su empresa. `suya`: lo elegido, que puede ser un formato."""
    todo = _todo()
    return {"empresas": todo["empresas"], "monday": todo["monday"] if any(e["id"] == todo["monday"] for e in todo["empresas"]) else "",
            "de": [{"empresa": _principal(todo, cual), "suya": cual, "empresa_como": COMO.get(como, "")} for cual, como in (de(o, todo) for o in obras)]}
