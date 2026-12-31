"""Quien es quien: cada proyecto es uno solo en toda LIV.

El mismo proyecto vive en varios sitios: aqui tiene un numero; en Monday, una fila y a veces un tablero; en el correo,
conversaciones; en el disco, planos. Aqui se dice cual es cual, y por que se sabe:

- «lo confirmaste»: lo dijo la persona con un clic. Manda sobre todo lo demas, y sigue valiendo si le cambian el nombre
  o el codigo en cualquiera de los dos sitios.
- «mismo codigo»: se usa sin preguntar.
- «se llaman igual»: se ensena, y se dice que nadie lo ha confirmado. No vale para cambiar nada alli.

Primero se reparten los confirmados, luego los codigos y al final los nombres: quien se parece no le quita el suyo a quien
lo es. Si encajan varios, ninguno. Lo que la persona dice que no es, no vuelve a proponerse solo.

Se guarda solo lo que dice la persona, en un archivo aparte: una LIV anterior no lo conoce, y asi no puede borrarlo. Cada
proyecto lleva una marca que no se repite: si el numero 7 pasara a ser otro proyecto, no hereda los enlaces del primero.
"""
from __future__ import annotations

import threading
import time
import uuid

from . import agenda, buzones, historial, lugar, monday_proyectos, proyectos
from .errores import Fallo

CERROJO = threading.RLock()
HILOS = 3000                     # conversaciones de correo que se recuerdan
PUEDEN = 300                     # filas de Monday entre las que se elige
CORREOS = 12                     # que ensena la ficha
COMO = {"confirmado": "Lo confirmaste tú.", "codigo": "Tienen el mismo código.", "nombre": "Se llaman igual, pero no lo has confirmado."}


# ───── Lo que se guarda ─────

def _todo() -> dict:
    got = lugar.lee(lugar.VINCULOS, {})
    got = got if isinstance(got, dict) else {}
    regs, hilos = got.get("proyectos"), got.get("hilos")
    suyos = {}
    for uid, r in (regs if isinstance(regs, dict) else {}).items():
        if not isinstance(r, dict) or not isinstance(r.get("n"), int):
            continue
        m = r.get("monday") if isinstance(r.get("monday"), dict) and r["monday"].get("id") else None
        no = r.get("no") if isinstance(r.get("no"), list) else []
        suyos[uid] = {"n": r["n"], "creado": r.get("creado") or 0.0, "no": [str(x) for x in no],
                      **({"monday": {"id": str(m["id"]), "nombre": str(m.get("nombre") or ""), "cuando": m.get("cuando") or 0}} if m else {})}
    return {"version": 1, "proyectos": suyos, "hilos": {k: h for k, h in (hilos if isinstance(hilos, dict) else {}).items() if isinstance(h, dict)}}


def _guarda(todo: dict) -> None:
    if len(todo["hilos"]) > HILOS:
        todo["hilos"] = dict(sorted(todo["hilos"].items(), key=lambda x: x[1].get("cuando") or 0)[-HILOS:])
    try:
        lugar.guarda(lugar.VINCULOS, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar los enlaces ({type(exc).__name__}).", "VINCULOS_DISCO", 500) from exc


def _suyo(todo: dict, p: dict) -> tuple[str, dict]:
    """La marca de un proyecto y lo que se guarda de el. Sin nada guardado, la marca va vacia."""
    return next(((uid, r) for uid, r in todo["proyectos"].items() if r["n"] == p["id"] and r["creado"] == p["creado"]),
                ("", {"n": p["id"], "creado": p["creado"], "no": []}))


def _marca(todo: dict, p: dict) -> tuple[str, dict]:
    uid, r = _suyo(todo, p)
    if not uid:
        uid = uuid.uuid4().hex
        todo["proyectos"][uid] = r
    return uid, r


def _de_marca(todo: dict, uid: str, lista: list[dict]) -> dict | None:
    r = todo["proyectos"].get(uid)
    return next((p for p in lista if r and p["id"] == r["n"] and p["creado"] == r["creado"]), None)


def marca(n) -> str:
    """La marca de un proyecto de este PC, para que otra cosa lo recuerde aunque cambie de nombre. Se le pone si no la tenia."""
    with CERROJO:
        todo, p = _todo(), proyectos.uno(n)
        uid, r = _suyo(todo, p)
        if not uid:
            uid, r = _marca(todo, p)
            _guarda(todo)
        return uid


# ───── Con Monday ─────

def _codigo(x: dict) -> tuple:
    return tuple(proyectos._palabras(x["codigo"]))


def _por_nombre(p: dict, m: dict) -> bool:
    """Se llaman igual y ningun codigo dice lo contrario."""
    return agenda._plano(proyectos.pelado(p["nombre"])) == agenda._plano(proyectos.pelado(m["nombre"])) and not (_codigo(p) and _codigo(m) and _codigo(p) != _codigo(m))


def obras() -> list[dict]:
    """Los proyectos de LIV y los de Monday, juntos: el que esta en los dos sale una vez, con `como` se sabe que es el mismo."""
    todo, lista = _todo(), proyectos._todo()["proyectos"]
    libres = {str(m["id"]): m for m in monday_proyectos.lista()}
    hay_monday, pares, perdidos, reg = bool(libres), {}, {}, {p["id"]: _suyo(todo, p)[1] for p in lista}
    for p in lista:
        dicho = reg[p["id"]].get("monday")
        if dicho and dicho["id"] in libres:
            pares[p["id"]] = (libres.pop(dicho["id"]), "confirmado")
        elif dicho and hay_monday:
            perdidos[p["id"]] = dicho["nombre"] or "sin nombre"
    for como, encaja in (("codigo", lambda p, m: bool(_codigo(p)) and _codigo(p) == _codigo(m)), ("nombre", _por_nombre)):
        # De cada uno, los que encajan; solo se juntan los que se eligen uno a otro sin mas pretendientes.
        quedan = [p for p in lista if p["id"] not in pares and not reg[p["id"]].get("monday")]
        van = [(p, [i for i, m in libres.items() if i not in reg[p["id"]]["no"] and encaja(p, m)]) for p in quedan]
        for p, son in van:
            if len(son) == 1 and sum(son[0] in otros for _p, otros in van) == 1:
                pares[p["id"]] = (libres.pop(son[0]), como)
    salen = []
    for p in lista:
        m, como = pares.get(p["id"], (None, ""))
        salen.append({"p": p, "m": m, "como": como, "perdido": perdidos.get(p["id"], ""), "nombre": proyectos.formato(p["nombre"], p["codigo"] or (m["codigo"] if m else "")),
                      "cliente": p["cliente"] or (m["cliente"] if m else ""), "codigo": p["codigo"] or (m["codigo"] if m else "")})
    return salen + [{"p": None, "m": m, "como": "", "perdido": "", "nombre": proyectos.formato(m["nombre"], m["codigo"]), "cliente": m["cliente"], "codigo": m["codigo"]} for m in libres.values()]


def _una(todas: list[dict], n) -> dict:
    o = next((o for o in todas if o["p"] and o["p"]["id"] == proyectos._solo_numero(n)), None)
    if o is None:
        raise Fallo("Ese proyecto ya no está.", "PROYECTO_NADA", 404)
    return o


def enlace(o: dict, todas: list[dict]) -> dict | None:
    """Para la ficha: con cual de Monday va, por que, y los que quedan sin pareja por si hay que elegir otro."""
    libres = [x["m"] for x in todas if x["p"] is None]
    if o["p"] is None or not (o["m"] or o["perdido"] or libres):
        return None
    suyas = set(proyectos._utiles(o["nombre"])) | set(_codigo(o))
    parecido = lambda m: -len(suyas & (set(proyectos._utiles(m["nombre"])) | set(_codigo(m))))                              # noqa: E731
    return {"como": o["como"], "dice": COMO.get(o["como"], ""), "m": o["m"]["id"] if o["m"] else "", "nombre": o["m"]["nombre"] if o["m"] else "",
            "perdido": o["perdido"],
            "pueden": [{"id": m["id"], "nombre": m["nombre"], "codigo": m["codigo"]} for m in sorted(libres, key=lambda m: (parecido(m), agenda._plano(m["nombre"])))][:PUEDEN]}


def enlaza(n, cual) -> None:
    """La persona dice que este proyecto es esa fila de Monday. Alli no cambia nada."""
    with CERROJO:
        todas = obras()
        o, cual = _una(todas, n), str(cual)
        otro = next((x for x in todas if x["m"] and str(x["m"]["id"]) == cual), None)
        if otro is None:
            raise Fallo("Ese proyecto ya no está en lo que sé de Monday.", "PROYECTO_NADA", 404)
        if otro["p"] and otro["p"]["id"] != o["p"]["id"] and otro["como"] != "nombre":
            raise Fallo(f"Ese de Monday ya es «{otro['p']['nombre']}». Si no lo es, dilo antes en su ficha: «No es este».", "PROYECTO_ENLAZADO", 409)
        todo = _todo()
        _uid, r = _marca(todo, o["p"])
        r["monday"] = {"id": cual, "nombre": otro["m"]["nombre"], "cuando": int(time.time())}
        r["no"] = [x for x in r["no"] if x != cual]
        _guarda(todo)


def suelta(n) -> None:
    """La persona dice que no es ese: se quita, y no se vuelve a proponer solo."""
    with CERROJO:
        o, todo = _una(obras(), n), _todo()
        _uid, r = _marca(todo, o["p"])
        antes = r.pop("monday", None)
        for cual in {str(o["m"]["id"]) if o["m"] else "", antes["id"] if antes else ""} - {""}:
            if cual not in r["no"]:
                r["no"].append(cual)
        _guarda(todo)


def dice(cual) -> str:
    """Para Claude, al pie de la ficha: que numero tiene en Monday y si se puede contar con el. Solo numeros: los nombres de alli son de otros."""
    try:
        n = proyectos._halla(proyectos._todo(), cual)["id"]
    except Fallo:
        return ""
    o = next((o for o in obras() if o["p"] and o["p"]["id"] == n), None)
    if o is None or not (o["m"] or o["perdido"]):
        return ""
    if o["perdido"]:
        return "\nEn Monday: el que la persona enlazó ya no está en el tablero que junta los proyectos."
    if o["como"] == "nombre":
        return (f"\nEn Monday hay uno que se llama igual (elemento {o['m']['id']}), sin confirmar. No cambies nada allí a cuenta de este proyecto: "
                "que la persona lo confirme antes en su ficha, en «Resumen».")
    de, suyo = (monday_proyectos._todo().get("de") or {}).get("id"), (o["m"].get("suyo") or {}).get("id")
    return (f"\nEn Monday es el elemento {o['m']['id']}" + (f" del tablero {de}" if de else "") + (f", y su tablero propio es el {suyo}" if suyo else "")
            + (" (lo confirmó la persona)." if o["como"] == "confirmado" else " (tiene el mismo código)."))


# ───── Con el correo ─────

def _con_codigo(todas: list[dict]) -> list[dict]:
    """Los proyectos de este PC; al que no tiene codigo se le presta el de Monday, si se sabe que es el mismo."""
    return [{**o["p"], "codigo": o["p"]["codigo"] or (o["codigo"] if o["como"] in ("confirmado", "codigo") else "")} for o in todas if o["p"]]


def de_correo(hilo: str, asunto, por_gente=None, todo: dict | None = None, lista: list[dict] | None = None) -> tuple[int, str]:
    """De que proyecto es un correo y como se sabe: lo dijo la persona de esa conversacion, lo nombra el asunto, o es el unico
    de quien escribe (`por_gente` lo dice). (0, "elegido"): la persona dijo que de ninguno."""
    todo, lista = todo or _todo(), _con_codigo(obras()) if lista is None else lista
    dicho = todo["hilos"].get(hilo) if hilo else None
    if dicho:
        if not dicho.get("uid"):
            return 0, "elegido"
        p = _de_marca(todo, dicho["uid"], lista)
        if p:
            return p["id"], "elegido"
    n = proyectos.de_texto(asunto, lista)
    if n:
        return n, "asunto"
    n = por_gente() if por_gente else 0
    return (n, "gente") if n else (0, "")


def pon_correo(abierto: dict | None, n) -> None:
    """La persona dice de que proyecto es la conversacion que tiene abierta; con 0, de ninguno."""
    hilo, n = (abierto or {}).get("hilo") or "", proyectos._solo_numero(n)
    if not hilo:
        raise Fallo("Ese correo no trae con qué reconocer su conversación, así que no puedo recordarlo.", "CORREO_SIN_HILO", 409)
    with CERROJO:
        todo, uid = _todo(), ""
        if n:
            uid, _r = _marca(todo, proyectos.uno(n))
        todo["hilos"][hilo] = {"uid": uid, "cuando": int(time.time()), "n": abierto["n"], "carpeta": abierto["carpeta"], "cuenta": str(abierto.get("cuenta") or ""), "asunto": str(abierto["asunto"])[:160],
                               "quien": str(abierto["de"])[:90], "fecha": str(abierto["fecha"])[:60]}
        _guarda(todo)


def correos(o: dict, todas: list[dict], a_la_vista: dict | None) -> list[dict]:
    """Los de un proyecto: los que dijo la persona y los que lo nombran entre los ultimos que ya se han traido. No se pregunta al buzon."""
    if o["p"] is None:
        return []
    todo, lista, salen = _todo(), _con_codigo(todas), {}
    for c in (a_la_vista or {}).get("correos") or []:
        n, _como = de_correo(c.get("hilo") or "", c["asunto"], None, todo, lista)
        if n == o["p"]["id"]:
            salen.setdefault(c.get("hilo") or f"n{c['n']}", {"n": c["n"], "carpeta": c.get("carpeta") or a_la_vista["carpeta"], "asunto": c["asunto"], "quien": c["quien"], "cuando": c["cuando"]})
    uid, _r = _suyo(todo, o["p"])
    for hilo, h in sorted(todo["hilos"].items(), key=lambda x: x[1].get("cuando") or 0, reverse=True):
        if uid and h.get("uid") == uid:
            salen.setdefault(hilo, {"n": h.get("n"), "carpeta": buzones.guardada(h.get("cuenta"), h.get("carpeta")), "asunto": h.get("asunto") or "", "quien": h.get("quien") or "", "cuando": h.get("fecha") or ""})
    return list(salen.values())[:CORREOS]


# ───── Con los planos y lo cambiado ─────

def cambios(o: dict, todas: list[dict]) -> list[dict]:
    """Lo que LIV ha cambiado que es de este proyecto: en los planos de su carpeta, en su fila y su tablero de Monday si se sabe
    que es el suyo, y los correos que han salido de aqui."""
    seguro, todo, lista = o["m"] if o["como"] != "nombre" else None, _todo(), _con_codigo(todas)
    return historial.de_proyecto(o["p"]["id"] if o["p"] else 0, [x["p"] for x in todas if x["p"]], str(seguro["id"]) if seguro else "",
                                 str((seguro.get("suyo") or {}).get("id") or "") if seguro else "",
                                 del_correo=lambda hilo, asunto: de_correo(hilo, asunto, None, todo, lista)[0])
