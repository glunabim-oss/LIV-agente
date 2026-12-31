"""Una ronda de observaciones contra las anteriores del mismo proyecto: que vuelve a salir, que es nuevo y que ya no se menciona.

Se sabe en la misma lectura que ya se paga (pedidos.py): a Claude se le dan los puntos de las rondas anteriores, cada uno con su clave, y
dice cual se repite y cual dan por bueno. Aqui se elige que rondas se le dan y se cuenta lo que ha dicho.

- Que un punto no vuelva a salir no quiere decir que lo aprueben: se dice «ya no la menciona». Solo es «la da por buena» si el correo lo dice.
- Lo que se contesto la otra vez sale de lo que apunto la persona, no de lo que diga el correo.
"""
from __future__ import annotations

import datetime as dt
import re

from . import cobros, observado, proyectos, vinculos

JUNTAS = 3                      # rondas anteriores que se le dan
PUBLICOS = re.compile(r"(gmail|googlemail|hotmail|outlook|live|msn|yahoo|ymail|icloud|me|proton|protonmail|gmx)\.[a-z.]+")
ESTADOS = {"resuelta": "Resuelta", "en_curso": "En curso", "no_corresponde": "No corresponde"}

EXPLICA = """
- repite (en cada punto): si pide lo mismo que uno de LO QUE YA HABÍAN OBSERVADO, aunque lo diga con otras palabras, la clave de ese punto. Tiene que ser la misma \
corrección en el mismo sitio: si solo se parece o es otra lámina, vacío.
- cerradas: las claves de los puntos anteriores que este correo da por resueltos o conformes, solo si lo dice. Que no los nombre no basta."""


def _llego(p: dict) -> dt.datetime:
    return observado.llego(p) or dt.datetime.fromtimestamp(p.get("vez") or 0)


def _casa(p: dict) -> str:
    """La empresa de quien escribe, por su direccion; con un correo de los de todo el mundo, la direccion entera."""
    suya = str(p.get("direccion") or "").lower()
    casa = suya.rpartition("@")[2]
    return suya if PUBLICOS.fullmatch(casa) else casa


def _obra(p: dict) -> str:
    """De que proyecto es: el que dice su ficha, o el que nombra el asunto."""
    if p.get("proyecto"):
        return p["proyecto"]
    n, _como = vinculos.de_correo(p.get("hilo") or "", p.get("asunto"))
    return next((o["nombre"] for o in proyectos._todo()["proyectos"] if o["id"] == n), "") if n else ""


def _misma(p: dict, q: dict, obra: str) -> bool:
    if p.get("hilo") and p.get("hilo") == q.get("hilo"):
        return True
    return obra == q["proyecto"] if obra and q.get("proyecto") else bool(_casa(p)) and _casa(p) == _casa(q)


def anteriores(p: dict, todos: list[dict]) -> list[dict]:
    """Las rondas de antes que pueden ser de lo mismo, la ultima primero."""
    obra, cuando = _obra(p), _llego(p)
    son = [q for q in todos if q["id"] != p["id"] and q["clase"] == "observaciones" and q["como"] in ("listo", "hecho") and q.get("puntos") and _llego(q) < cuando and _misma(p, q, obra)]
    return sorted(son, key=_llego, reverse=True)[:JUNTAS]


def en_texto(son: list[dict]) -> tuple[str, dict[str, list]]:
    """Lo que se le da a Claude, y a que punto lleva cada clave."""
    claves, trozos = {}, []
    for letra, q in zip("ABCDEFG", son):
        lineas = []
        for i, x in enumerate(q["puntos"]):
            claves[f"{letra}{i + 1}"] = [q["id"], i]
            lineas.append(f"{letra}{i + 1}. {(x.get('donde') or '') + ': ' if x.get('donde') else ''}{x['texto']}")
        trozos.append(f"Ronda del {_llego(q):%d/%m/%Y}" + (f", proyecto «{q['proyecto']}»" if q.get("proyecto") else "") + ":\n" + "\n".join(lineas))
    return "\n\n".join(trozos), claves


def forma(suya: dict) -> dict:
    """La de siempre, con lo que se repite."""
    punto = suya["properties"]["puntos"]["items"]
    punto = {**punto, "required": [*punto["required"], "repite"], "properties": {**punto["properties"], "repite": {"type": "string"}}}
    return {**suya, "required": [*suya["required"], "cerradas"],
            "properties": {**suya["properties"], "puntos": {"type": "array", "items": punto}, "cerradas": {"type": "array", "items": {"type": "string"}}}}


def entiende(claves: dict, son: list[dict], puntos: list, cerradas) -> dict:
    """Lo que se guarda: {"vistas": [id], "repite": {punto: [id, i]}, "cerradas": [[id, i]]}. Una clave que no se le dio no vale."""
    limpia = lambda c: claves.get(re.sub(r"[^A-Z0-9]", "", str(c or "").upper()))      # noqa: E731
    repite = {str(i): de for i, x in enumerate(puntos) if (de := limpia(x.get("repite")))}
    dadas = [de for c in cerradas if (de := limpia(c)) and de not in repite.values()] if isinstance(cerradas, list) else []
    return {"vistas": [q["id"] for q in son], "repite": repite, "cerradas": [de for i, de in enumerate(dadas) if de not in dadas[:i]]}


# ───── Contarlo ─────

def _veces(q: dict, i: int, todos: dict[str, dict]) -> int:
    """Cuantas veces se ha observado ya ese punto, siguiendo de una ronda a la de antes."""
    n, vistos = 1, {(q["id"], i)}
    while (de := ((q.get("ronda") or {}).get("repite") or {}).get(str(i))) and de[0] in todos and tuple(de) not in vistos:
        vistos.add(tuple(de))
        q, i, n = todos[de[0]], de[1], n + 1
    return n


def _que_paso(q: dict, i: int, hecha: bool | None) -> str:
    r = (q.get("respuestas") or {}).get(str(i)) or {}
    if r.get("hecho") or r.get("lamina") or r.get("estado"):
        como = ESTADOS.get(r.get("estado")) or ("Resuelta" if hecha else "En curso")
        return f"Pusiste «{como}»" + (f", en {r['lamina']}" if r.get("lamina") else "") + (f": {r['hecho'].rstrip('.')}" if r.get("hecho") else "") + "."
    return "Su tarea está hecha." if hecha else "Su tarea sigue pendiente." if hecha is False else "No la apuntaste."


def cuenta(p: dict, todos: list[dict], hechas) -> dict | None:
    """Para la tarjeta, la hoja y Claude. `hechas(p)`: que puntos de una ronda tienen su tarea hecha. None, si no hay con que comparar."""
    suyo = p.get("ronda")
    if not isinstance(suyo, dict) or not p.get("puntos"):
        return None
    por_id, obra = {q["id"]: q for q in todos}, p.get("proyecto") or ""
    valen = {k: por_id[k] for k in suyo.get("vistas") or [] if k in por_id and _misma(p, por_id[k], obra)}
    if not valen:
        return None
    hay = lambda de: isinstance(de, list) and len(de) == 2 and de[0] in valen and 0 <= de[1] < len(valen[de[0]]["puntos"])      # noqa: E731
    dicho = lambda q, i: (q["puntos"][i]["donde"] + ": " if q["puntos"][i].get("donde") else "") + q["puntos"][i]["texto"]      # noqa: E731
    ultima, repite = max(valen.values(), key=_llego), {}
    for k, de in (suyo.get("repite") or {}).items():
        if not hay(de) or not k.isdigit() or int(k) >= len(p["puntos"]):
            continue
        q, veces = valen[de[0]], _veces(valen[de[0]], de[1], por_id) + 1
        quien = "" if q["quien"] == p["quien"] else f" {cobros._corta(q['quien'], 60)}"
        repite[k] = (f"Ya la observó{quien} el {_llego(q):%d/%m/%Y}" + (f", y van {veces} veces" if veces > 2 else "") + f". {_que_paso(q, de[1], hechas(q).get(de[1]))}")
    dadas = [de for de in suyo.get("cerradas") or [] if hay(de)]
    salen = [suyo["repite"][k] for k in repite] + dadas
    return {"dia": f"{_llego(ultima):%d/%m/%Y}", "repite": repite, "nuevas": len(p["puntos"]) - len(repite), "cerradas": [dicho(valen[a], i) for a, i in dadas],
            "calla": [dicho(ultima, i) for i in range(len(ultima["puntos"])) if [ultima["id"], i] not in salen]}
