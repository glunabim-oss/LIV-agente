"""Un cambio de Revit dicho en palabras: para la tarjeta que lo pide y para el historial que lo recuerda."""
from __future__ import annotations

import collections

from . import evidencia_revit as ev, fichas
from .orden_cad import corto

FILAS = 8
VUELTA = "Entra entero o no entra nada. Según su conector, en Revit es un solo paso de «Deshacer»; aun así, guarda antes."
CREA = {"wall": "un muro", "level": "un nivel", "grid": "un eje", "family_instance": "un elemento de una familia", "room": "una habitación", "model_curve": "una línea de modelo",
        "slab": "un suelo", "beam": "una viga", "column": "un pilar", "area_reinforcement": "una armadura de área", "rebar": "una armadura"}
MUEVE = {"move": ("Mover", "Sí, mover"), "rotate": ("Girar", "Sí, girar"), "copy": ("Copiar", "Sí, copiar"), "delete": ("Borrar", "Sí, borrar")}
ARCHIVO = {"sync_with_central": ("Sincronizar con el modelo central", "Sí, sincronizar"), "save": ("Guardar el modelo", "Sí, guardar"), "save_as": ("Guardar el modelo en otro archivo", "Sí, guardar"),
           "close": ("Cerrar el modelo", "Sí, cerrar"), "open": ("Abrir un modelo", "Sí, abrir"), "activate": ("Pasar a otro modelo abierto", "Sí, pasar"),
           "new_project": ("Crear un proyecto nuevo", "Sí, crear"), "new_family": ("Crear una familia nueva", "Sí, crear"), "edit_family": ("Abrir una familia para editarla", "Sí, abrir")}


def cuantos(n: int, uno: str = "elemento", varios: str = "elementos") -> str:
    return f"{n} {uno if n == 1 else varios}"


def valor(d: dict) -> str:
    vale = d.get("value")
    if vale is None or vale == "":
        return "vacío"
    return ("sí" if vale else "no") if isinstance(vale, bool) else ev.numero(vale) + (f" {d['unit']}" if d.get("unit") else "") if isinstance(vale, (int, float)) else corto(vale, 90)


# ───── Las ordenes de una en una ─────

def tarjeta(herramienta: str, datos: dict, como: str = "cambia") -> dict:
    """Que hace, sus puntos y el boton, sacado de los datos de la orden."""
    ids = datos.get("elementIds") if isinstance(datos.get("elementIds"), list) else []
    hace, puntos, si = "", [], "Sí, hazlo"
    if como == "script":
        return {"que": "Ejecutar un programa escrito por LIV", "puntos": [], "si": si}
    if herramienta == "manage_parameters":
        pares = [(corto(d.get("name") or d.get("builtInName") or d.get("guid"), 60), valor(d)) for d in datos.get("parameters") or [] if isinstance(d, dict)]
        hace = f"Cambiar «{pares[0][0]}» en {cuantos(len(ids))}" if len(pares) == 1 else f"Cambiar {len(pares)} datos en {cuantos(len(ids))}"
        puntos, si = [f"«{que}» pasa a «{pone}»" for que, pone in pares], "Sí, cambiar"
    elif herramienta == "transform_elements" and datos.get("action") in MUEVE:
        hace, si = MUEVE[datos["action"]][0] + " " + cuantos(len(ids)), MUEVE[datos["action"]][1]
        if isinstance(t := datos.get("translation"), dict) and datos["action"] in ("move", "copy"):
            puntos.append("Lo lleva a " + ", ".join(f"{ev.numero(t[eje])} mm en {eje.upper()}" for eje in "xyz" if isinstance(t.get(eje), (int, float)) and t[eje]))
        if datos["action"] == "rotate":
            puntos.append(f"Gira {ev.numero(datos.get('angleDegrees') or 0)} grados")
    elif herramienta == "create_elements" and datos.get("action") in CREA:
        hace, si = "Crear " + CREA[datos["action"]], "Sí, crear"
    elif herramienta == "manage_documents" and datos.get("action") in ARCHIVO:
        hace, si = ARCHIVO[datos["action"]]
    if ids and len(ids) <= 12 and herramienta in ("manage_parameters", "transform_elements"):
        puntos.append("Con número en Revit: " + ", ".join(str(i) for i in ids))
    return {"que": hace or fichas.HACE["revit"].get(herramienta, "").split(":")[0] or "Cambiar algo en Revit", "puntos": [p for p in puntos if p and not p.endswith(" a ")], "si": si}


# ───── Lo que hay preparado en la cola ─────

def _antes(f: dict, v: ev.Visto) -> str:
    if f["clase"] == "tipo":
        return f["quien"]                         # el modelo contesta con un numero, y ese numero no dice nada
    return "vacío" if v.valor in (None, "") else v.dice or ev.numero(v.valor)


def _grupos(filas: list[dict], vivo: list[ev.Visto], *por) -> list[list]:
    """Los cambios iguales, juntos y en su orden."""
    out = collections.OrderedDict()
    for f, v in zip(filas, vivo):
        out.setdefault(tuple(_antes(f, v) if k == "antes" else f.get(k) for k in por), []).append((f, v))
    return list(out.values())


def _frase(suyos: list) -> str:
    f, n = suyos[0][0], len(suyos)
    clase = corto(f["categoria"], 60)
    if f["clase"] == "borra":
        quienes = list(dict.fromkeys(corto(g["quien"], 60) for g, _v in suyos))
        return f"Borrar {n} de «{clase}»: " + ", ".join(quienes[:3]) + ("…" if len(quienes) > 3 else "")
    habia = list(dict.fromkeys(_antes(g, v) for g, v in suyos))
    tenia = f" (ahora: {corto(habia[0], 60)})" if len(habia) == 1 else f" (ahora hay {len(habia)} valores distintos)"
    tipos = " tipos" if f.get("es_tipo") else ""
    return (f"Pasar {n} de «{clase}» al tipo «{corto(f['pone'], 80)}»" if f["clase"] == "tipo" else f"«{corto(f['que'], 60)}» pasa a «{corto(f['pone'], 80)}» en {n}{tipos} de «{clase}»") + tenia


def de_cola(filas: list[dict], vivo: list[ev.Visto], ya: int, fijos: int, de_antes: bool) -> tuple[dict, list[str]]:
    """La tarjeta de lo preparado y, debajo, todo sin resumir: cada elemento con su numero, lo que pone y lo que pondria."""
    frases, borra, tipos = [_frase(g) for g in _grupos(filas, vivo, "clase", "que", "pone", "categoria", "es_tipo")], sum(f["clase"] == "borra" for f in filas), \
        sum(bool(f.get("es_tipo")) and f["clase"] == "dato" for f in filas)
    ojo, solo = [], ""
    if borra:
        ojo.append(f"Borra {cuantos(borra)}. Revit borra también lo que dependa de {'él' if borra == 1 else 'ellos'}: cotas, etiquetas, puertas de un muro…")
    if tipos:
        ojo.append(f"{cuantos(tipos, 'cambio es en un tipo', 'cambios son en tipos')}: se nota en todos los elementos de ese tipo.")
    if fijos:
        ojo.append(f"{cuantos(fijos, 'dato es de solo lectura y se quedará', 'datos son de solo lectura y se quedarán')} como está{'' if fijos == 1 else 'n'}.")
    if de_antes:
        ojo.append("Esto se preparó en otra sesión, no ahora: mira que sea lo que quieres.")
    if len(frases) == 1:                          # el titulo ya lo dice: debajo, solo lo que hay ahora
        titulo, _, ahora = frases[0].partition(" (ahora")
        frases, solo = [ahora.rstrip(")").lstrip(": ")] if ahora else [], titulo
        frases = ["Ahora " + ("pone: " + f if not f.startswith("hay ") else f) for f in frases]
    puntos = frases[:FILAS] + ([f"Y {len(frases) - FILAS} grupos más: están enteros en los detalles"] if len(frases) > FILAS else [])
    if ya:
        puntos.append(f"{cuantos(ya, 'ya está así y no cambia', 'ya están así y no cambian')}")
    claro = {"que": solo or f"Hacer {len(filas)} cambios en el modelo", "puntos": puntos, "ojo": ojo, "vuelta": VUELTA,
             "si": "Sí, borrar" if borra == len(filas) else "Sí, aplicar"}
    detalle = []
    for g in _grupos(filas, vivo, "clase", "quien", "que", "antes", "pone"):
        f, v = g[0]
        detalle.append(f"- {f['categoria']} · {f['quien']}" + (" (tipo)" if f.get("es_tipo") else "") + ": "
                       + ("SE BORRA" if f["clase"] == "borra" else f"{f['que']}: {_antes(f, v)} → {f['pone']}" + (" (solo lectura: no cambia)" if v.fijo and f["clase"] == "dato" else ""))
                       + " · id " + ", ".join(str(x["id"]) for x, _v in g))
    return claro, detalle
