"""El buscador de arriba: lo que se tiene en este PC, por su nombre. Proyectos, contactos, tareas, citas, reuniones,
tableros y tareas de Monday y los archivos de tus carpetas. Contesta al momento: no sale a internet ni pasa por Claude."""
from __future__ import annotations

import datetime as dt

from . import agenda, contactos, estante, monday, pc, proyectos, reunion, tablero, tareas

DE_CADA = 4                     # de cada clase
TODO = 14


def _citas():
    ahora = dt.datetime.now()
    vistas = set()
    for inicio, _fin, c in agenda._entre(agenda._todo()["citas"], ahora - dt.timedelta(days=30), ahora + dt.timedelta(days=365)):
        if c["id"] not in vistas:
            vistas.add(c["id"])
            yield {"que": "cita", "n": c["id"], "t": c["titulo"], "dia": inicio.date().isoformat(), "d": tareas._corto(inicio.date().isoformat(), ahora.date()) + (f" {inicio:%H:%M}" if c["hora"] else ""),
                   "x": c["lugar"]}


def _de_monday():
    if not monday.conectado():
        return
    for t in monday._tableros():
        yield {"que": "tablero", "n": t["id"], "t": t["nombre"], "d": "Tablero de Monday", "x": ""}


def _tareas_monday():
    if not monday.conectado():
        return
    for p in monday._partes():
        for a in p["tareas"]:
            yield {"que": "monday", "n": a["id"], "tablero": a["t"], "t": a["nombre"], "d": a["tablero"], "x": a["quien"]}


def _suyos():
    hoy = dt.date.today()
    return (
        lambda: ({"que": "proyecto", "n": p["id"], "t": p["nombre"], "d": " · ".join(x for x in (proyectos._su_codigo(p).strip(" ()"), p["cliente"]) if x), "x": ""} for p in proyectos._todo()["proyectos"]),
        lambda: ({"que": "contacto", "n": c["id"], "t": c["nombre"], "d": c["empresa"] or c["correo"], "x": c["correo"]} for c in contactos._todo()["contactos"]),
        _de_monday,
        lambda: ({"que": "tarea", "n": t["id"], "t": tareas.que(t), "d": " · ".join(x for x in (tareas._corto(t["para"], hoy) if t["para"] else "", t["proyecto"]) if x), "x": ""}
                 for t in tareas._todo()["tareas"] if not t["hecha"]),
        _citas,
        lambda: ({"que": "reunion", "n": r["id"], "t": r["titulo"], "d": reunion.dia_corto(r), "x": ""} for r in reunion.lee()["reuniones"]),
        _tareas_monday,
        lambda: ({"que": "archivo", "n": estante._clave(a["ruta"]), "t": a["nombre"], "d": a["donde"], "x": ""} for a in estante.para_buscar()),
    )


def _vale(palabras: list[str], uno: dict) -> int:
    """0 si no es; cuanto mas, mejor: en el nombre antes que en lo demas, y por delante lo que empieza asi."""
    nombre, resto = pc.plano(uno["t"]), pc.plano(f"{uno['d']} {uno['x']}")
    if not all(p in nombre or p in resto for p in palabras):
        return 0
    return 1 + 2 * sum(p in nombre for p in palabras) + 2 * nombre.startswith(palabras[0]) + any(x.startswith(palabras[0]) for x in nombre.split())


def busca(dicho, solo: str = "") -> list[dict]:
    """Lo que encaja con lo escrito. Con `solo`, de una sola clase («monday»)."""
    palabras = pc.plano(str(dicho or "")[:120]).split()
    if not palabras or len("".join(palabras)) < 2:
        return []
    salen = []
    for i, de in enumerate([_tareas_monday] if solo == "monday" else _suyos()):
        hay = tablero._seguro(lambda de=de: [(v, uno) for uno in (de() or ()) if (v := _vale(palabras, uno))]) or []
        hay.sort(key=lambda x: -x[0])
        salen += [(-v, i, k, uno) for k, (v, uno) in enumerate(hay[:TODO if solo else DE_CADA])]
    salen.sort(key=lambda x: x[:3])
    return [{k: v for k, v in uno.items() if k != "x"} for *_, uno in salen[:TODO]]
