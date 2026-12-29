"""Lo que se acordo en cada reunion, punto por punto: que ha aprobado la persona, y que tarea salio de ahi.

Un acta la escribe un modelo a partir de un audio: es una propuesta. Cada acuerdo y cada pendiente se aprueba por separado, y
solo entonces cuenta: un pendiente aprobado pasa a las tareas, un acuerdo aprobado consta en su proyecto. Aprobar el acta
aprueba los que ensena.

Aqui se guarda lo que el acta no lleva, en un archivo aparte (una LIV anterior no lo conoce, y asi no puede borrarlo):

- Cada punto tiene una marca que no se repite. Si se corrige o se rehace el acta, sigue siendo el mismo mientras se reconozca.
- Lo que se aprobo, tal cual (`ok`). Si el punto cambia, vuelve a estar por revisar y se dice que decia antes.
- La tarea que salio de el: que se le puso (`de`) y como quedo (`es`). Si la persona la ha cambiado por su cuenta, no se pisa.
- Los sueltos: lo aprobado que ya no esta en el acta, porque se quito o porque al rehacerla no ha salido. Decide la persona.

Este modulo no sabe de audios ni de actas: recibe la reunion y lleva la cuenta. Quien lo usa (`reuniones`) tiene el cerrojo.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time
import uuid

from . import agenda, lugar, tareas
from .errores import Fallo

CLASES = {"acuerdo": "acuerdos", "pendiente": "pendientes"}       # como se llama cada lista en el acta
SE_PARECE = 0.6                  # palabras en comun para proponer que un punto del acta nueva es uno de antes
VACIAS = {"los", "las", "del", "una", "unos", "unas", "que", "con", "por", "para", "sus"}


# ───── Guardar y leer ─────

def _texto(v, tope: int = 400) -> str:
    return " ".join(str(v or "").split())[:tope]


def _dicho_sano(d) -> dict | None:
    return {"que": _texto(d.get("que")), "quien": _texto(d.get("quien"), 60), "cuando": _texto(d.get("cuando"), 10)} if isinstance(d, dict) and d.get("que") else None


def _tarea_sana(t) -> dict | None:
    if not isinstance(t, dict) or isinstance(t.get("id"), bool) or not isinstance(t.get("id"), int):
        return None
    de, es = t.get("de") if isinstance(t.get("de"), dict) else {}, t.get("es") if isinstance(t.get("es"), dict) else {}
    return {"id": t["id"], "de": {k: str(de.get(k) or "") for k in ("que", "para")},
            "es": {k: str(es.get(k) or "") for k in ("texto", "nota", "para", "proyecto")}}


def _punto_sano(p) -> dict | None:
    dicho = _dicho_sano(p)
    if dicho is None or not p.get("uid") or p.get("clase") not in CLASES:
        return None
    cuando = p.get("aprobado_el")
    return {"uid": str(p["uid"]), "clase": p["clase"], **dicho, "estado": "aprobado" if p.get("estado") == "aprobado" else "revisar",
            "aprobado_el": float(cuando) if isinstance(cuando, (int, float)) else 0.0, "ok": _dicho_sano(p.get("ok")), "parece": bool(p.get("parece")),
            "anotado": bool(p.get("anotado")), "tarea": _tarea_sana(p.get("tarea")), "motivo": "rehecha" if p.get("motivo") == "rehecha" else "quitado"}


def todo() -> dict:
    got = lugar.lee(lugar.ACUERDOS, {})
    regs = got.get("reuniones") if isinstance(got, dict) else None
    out = {}
    for n, r in (regs if isinstance(regs, dict) else {}).items():
        if isinstance(r, dict) and str(n).isdigit():
            lista = lambda clave: [p for p in map(_punto_sano, r.get(clave) if isinstance(r.get(clave), list) else []) if p]   # noqa: E731, B023
            out[str(n)] = {"creado": r.get("creado") or 0.0, "puntos": lista("puntos"), "sueltos": lista("sueltos")}
    return {"version": 1, "reuniones": out}


def guarda(cuentas: dict) -> None:
    try:
        lugar.guarda(lugar.ACUERDOS, cuentas)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar los acuerdos ({type(exc).__name__}).", "ACUERDOS_DISCO", 502) from exc


# ───── Emparejar el acta con lo que ya se sabia de ella ─────

def _lo_dicho(p: dict) -> dict:
    return {"que": p["que"], "quien": p["quien"], "cuando": p["cuando"]}


def _nuevo(clase: str, dicho: dict) -> dict:
    return {"uid": uuid.uuid4().hex, "clase": clase, **dicho, "estado": "revisar", "aprobado_el": 0.0, "ok": None, "parece": False,
            "anotado": False, "tarea": None, "motivo": "quitado"}


def _del_acta(acta: dict) -> list[tuple[str, dict, bool]]:
    """Los puntos de un acta, en su orden: primero los acuerdos y luego los pendientes."""
    return [("acuerdo", {"que": a, "quien": "", "cuando": ""}, False) for a in acta["acuerdos"]] \
        + [("pendiente", {"que": p["que"], "quien": p["quien"], "cuando": p["cuando"]}, p["tarea"]) for p in acta["pendientes"]]


def _palabras(dicho: str) -> set[str]:
    return {p for p in re.findall(r"\w+", agenda._plano(dicho)) if len(p) > 2 and p not in VACIAS or p.isdigit()}


def parecido(uno: str, otro: str) -> float:
    """Cuanto se parecen dos puntos. Con una cifra distinta (planta 2, planta 3) no son el mismo."""
    a, b = _palabras(uno), _palabras(otro)
    cifras = lambda s: {p for p in s if any(c.isdigit() for c in p)}                       # noqa: E731
    return 0.0 if not a or not b or cifras(a) != cifras(b) else len(a & b) / len(a | b)


def _cambia(p: dict, dicho: dict, parece: bool = False) -> None:
    """El punto dice ahora otra cosa: por revisar otra vez. Si vuelve a decir lo que se aprobo, sigue aprobado."""
    if _lo_dicho(p) == dicho and not parece:
        return
    p.update(dicho, parece=parece, estado="aprobado" if p["ok"] == dicho else "revisar")
    if p["estado"] == "revisar":
        p["anotado"] = False


def al_dia(cuentas: dict, r: dict, proyecto: str = "") -> tuple[dict, bool]:
    """Lo que se sabe de los puntos de esta acta, en su mismo orden, y si ha habido que cambiar algo. `proyecto`: su nombre. No guarda."""
    acta, clave = r["acta"], str(r["id"])
    hay = _del_acta(acta) if acta else []
    reg = cuentas["reuniones"].get(clave)
    if reg is not None and reg["creado"] != r["creado"]:          # otra reunion que ha heredado el numero
        reg = None
    if reg is not None and not acta:
        return reg, False                                         # se esta rehaciendo: lo de antes espera
    if reg is None:
        reg = cuentas["reuniones"][clave] = {"creado": r["creado"], "puntos": [], "sueltos": []}
        for clase, dicho, apuntada in hay:                        # un acta de antes: lo que ya se hizo con ella, hecho esta
            p = _nuevo(clase, dicho)
            if r["aprobada"] or apuntada:
                p.update(estado="aprobado", ok=dict(dicho), aprobado_el=r["cuando"])
            if apuntada:
                p["tarea"] = _la_de_antes(p, proyecto)
            if clase == "acuerdo" and r["hechas"]["bitacora"]:
                p["anotado"] = True
            reg["puntos"].append(p)
        return reg, bool(hay)
    if [(p["clase"], _lo_dicho(p)) for p in reg["puntos"]] == [(c, d) for c, d, _ in hay]:
        return reg, False
    libres, sitios = list(reg["puntos"]), [None] * len(hay)

    def casa(si):
        for i, (clase, dicho, _) in enumerate(hay):
            p = next((p for p in libres if sitios[i] is None and p["clase"] == clase and si(p, dicho)), None)
            if p is not None:
                libres.remove(p)
                sitios[i] = p
                _cambia(p, dicho)
    casa(lambda p, d: _lo_dicho(p) == d)
    casa(lambda p, d: agenda._plano(p["que"]) == agenda._plano(d["que"]))
    libres, sobran = list(reg["sueltos"]), libres                 # uno que se quedo suelto vuelve a salir: es el
    casa(lambda p, d: agenda._plano(p["que"]) == agenda._plano(d["que"]))
    reg["sueltos"], libres = libres, sobran
    # Dicho de otra manera: se propone que es el mismo, y lo confirma la persona al aprobarlo. Solo importa si de aquel
    # quedo algo (se aprobo, o tiene su tarea); si no, es uno nuevo y ya esta.
    con_algo = [p for p in libres if p["ok"] or p["tarea"]]
    pares = sorted(((parecido(p["que"], d["que"]), -i, j) for i, (c, d, _) in enumerate(hay) if sitios[i] is None
                    for j, p in enumerate(con_algo) if p["clase"] == c), reverse=True)
    for cuanto, i, j in pares:
        if cuanto >= SE_PARECE and sitios[-i] is None and con_algo[j] in libres:
            sitios[-i] = con_algo[j]
            libres.remove(con_algo[j])
            _cambia(con_algo[j], hay[-i][1], parece=True)
    reg["puntos"] = [p or _nuevo(hay[i][0], hay[i][1]) for i, p in enumerate(sitios)]
    for p in libres:
        _suelta(reg, p, "rehecha")
    return reg, True


def _suelta(reg: dict, p: dict, motivo: str) -> None:
    """Un punto que ya no esta en el acta. Se guarda solo si hay algo que decidir."""
    if tarea_de(p) is None and not (motivo == "rehecha" and p["ok"]):
        return
    reg["sueltos"].append({**p, **(p["ok"] or {}), "motivo": motivo})


# ───── Su tarea ─────

def como_tarea(p: dict) -> str:
    """Un pendiente dicho como tarea: lo que hay que hacer y, si es de otro, de quien."""
    de_otro = p["quien"] and agenda._plano(p["quien"]) not in ("tu", "yo", "nosotros", "todos")
    return (p["que"] + (f" ({p['quien']})" if de_otro else ""))[:tareas.TEXTO]


def _dice(t: dict, dicho: str) -> bool:
    """Si una tarea ya dice eso."""
    return agenda._plano(tareas.que(t)).rstrip(" .") == agenda._plano(dicho).rstrip(" .")


def tarea_de(p: dict) -> dict | None:
    return tareas.una(p["tarea"]["id"]) if p["tarea"] and p["tarea"]["id"] else None


def _foto(t: dict) -> dict:
    return {k: t[k] for k in ("texto", "nota", "para", "proyecto")}


# Una tarea que ya estaba y dice lo mismo no la puso este punto: es de la persona, o de otra reunion. Se enlaza, pero nada de
# lo que diga cuenta como puesto por el, y asi cualquier cambio se pregunta.
AJENA = {"texto": "-", "nota": "-", "para": "-", "proyecto": "-"}


def _dicho_en(t: dict) -> tuple:
    """Lo que dice una tarea, sin contar como se titula: si a su proyecto le cambian el nombre, dice lo mismo."""
    return tareas.que(t), "" if tareas.es_titulo(t) else t["nota"]


def _la_de_antes(p: dict, proyecto: str) -> dict:
    """La tarea que salio de un pendiente antes de que se llevara esta cuenta: la que dice lo mismo en su proyecto, si es una sola."""
    dicho = como_tarea(p)
    son = [t for t in tareas._todo()["tareas"] if _dice(t, dicho) and agenda._plano(t["proyecto"]) == agenda._plano(proyecto)]
    if len(son) != 1:
        return {"id": 0, "de": {"que": dicho, "para": p["cuando"]}, "es": {"texto": "", "nota": "", "para": "", "proyecto": ""}}
    es = _foto(son[0])
    if es["para"] and es["para"] != p["cuando"]:
        es["para"] = p["cuando"]                                  # otra fecha se la puso la persona
    return {"id": son[0]["id"], "de": {"que": dicho, "para": p["cuando"]}, "es": es}


def difiere(p: dict, t: dict | None) -> list[dict]:
    """En que no coinciden el acta y una tarea que la persona ha cambiado por su cuenta: lo decide ella."""
    if t is None or t["hecha"]:
        return []
    de, es, out = p["tarea"]["de"], p["tarea"]["es"], []
    dicho = como_tarea(p)
    if dicho != de["que"] and _dicho_en(t) != _dicho_en(es) and not _dice(t, dicho):
        out.append({"campo": "que", "tuya": tareas.que(t), "acta": dicho})
    if p["cuando"] != de["para"] and t["para"] not in (es["para"], p["cuando"]):
        out.append({"campo": "para", "tuya": t["para"], "acta": p["cuando"]})
    return out


def hara(p: dict) -> str:
    """Que pasa con su tarea si se aprueba ahora: «nueva», «cambia», «choque» o nada."""
    if p["clase"] != "pendiente":
        return ""
    if p["tarea"] is None:
        return "nueva"
    t = tarea_de(p)
    if t is None or t["hecha"]:
        return ""
    if difiere(p, t):
        return "choque"
    return "cambia" if (como_tarea(p), p["cuando"]) != (p["tarea"]["de"]["que"], p["tarea"]["de"]["para"]) else ""


def _apunta(p: dict, proyecto: str | None, ahora: dt.datetime, reunion: int) -> None:
    dicho, origen = como_tarea(p), {"reunion": reunion, "punto": p["uid"]}
    try:
        _, t, puesta = tareas.apunta(dicho, p["cuando"] or None, proyecto, ahora, origen=origen)
    except Fallo as exc:
        if exc.code != "AGENDA_DIA":
            raise
        _, t, puesta = tareas.apunta(dicho, None, proyecto, ahora, origen=origen)        # una fecha que ya no vale no impide apuntarla
    p["tarea"] = {"id": t["id"], "de": {"que": dicho, "para": p["cuando"]}, "es": _foto(puesta) if t["origen"] == origen else dict(AJENA)}


def _pon_al_dia(p: dict, t: dict, manda: str, ahora: dt.datetime) -> None:
    """Llevar a la tarea lo que dice el acta. Con `manda` «tarea», lo que choca se queda como lo puso la persona."""
    choca, dicho = {c["campo"] for c in difiere(p, t)}, como_tarea(p)
    pide = {}
    if dicho != p["tarea"]["de"]["que"] and not ("que" in choca and manda == "tarea") and not _dice(t, dicho):
        pide.update(texto=dicho, nota="")
    if p["cuando"] != p["tarea"]["de"]["para"] and not ("para" in choca and manda == "tarea") and t["para"] != p["cuando"]:
        pide["para"] = p["cuando"]
    if pide:
        tareas.cambia(t["id"], ahora=ahora, **pide)
        t = tareas.una(t["id"])
    # Lo que la persona ha dejado como lo puso ella pasa a ser lo que hay: no se vuelve a preguntar por lo mismo.
    p["tarea"].update(de={"que": dicho, "para": p["cuando"]}, es=_foto(t))


def aprueba(p: dict, proyecto: str | None, ahora: dt.datetime, reunion: int, manda: str = "", vio: dict | None = None) -> str:
    """La persona da por bueno un punto. Devuelve que ha pasado con su tarea. Si choca con lo que ella puso y no ha dicho
    que vale (`manda`: «acta» o «tarea»), no se aprueba. `vio`: como estaba su tarea al decirlo; si despues la ha vuelto a
    cambiar, vale lo ultimo que puso ella."""
    va = hara(p)
    if va == "choque" and manda == "acta" and vio is not None and _foto(tarea_de(p)) != vio:
        manda = "tarea"
    if va == "choque" and manda not in ("acta", "tarea"):
        return "choque"
    if va == "nueva":
        _apunta(p, proyecto, ahora, reunion)
    elif va in ("cambia", "choque"):
        _pon_al_dia(p, tarea_de(p), manda, ahora)
    elif p["tarea"]:
        p["tarea"]["de"] = {"que": como_tarea(p), "para": p["cuando"]}
    p.update(estado="aprobado", aprobado_el=time.time(), ok=_lo_dicho(p), parece=False)
    return va


def otra_vez(p: dict, proyecto: str | None, ahora: dt.datetime, reunion: int) -> None:
    """Apuntar de nuevo una tarea que la persona borro."""
    if p["estado"] != "aprobado" or p["clase"] != "pendiente" or tarea_de(p) is not None:
        raise Fallo("Ese pendiente ya tiene su tarea.", "ACUERDO_CON_TAREA", 409)
    _apunta(p, proyecto, ahora, reunion)


def distinto(reg: dict, p: dict) -> None:
    """La persona dice que este punto no es el de antes: es uno nuevo, y el de antes queda suelto."""
    if not p["parece"]:
        raise Fallo("Ese punto no se ha emparejado con ninguno de antes.", "ACUERDO_SUYO", 409)
    antes = {**p, **p["ok"]} if p["ok"] else dict(p)
    p.update(_nuevo(p["clase"], _lo_dicho(p)))
    _suelta(reg, antes, "rehecha")


def quita(reg: dict, p: dict) -> None:
    """El punto sale del acta. Su tarea no se toca: si sigue viva, lo decide la persona."""
    reg["puntos"].remove(p)
    if p["tarea"]:
        _suelta(reg, p, "quitado")


def cambiada(p: dict, t: dict) -> bool:
    return _dicho_en(t) != _dicho_en(p["tarea"]["es"]) or t["para"] != p["tarea"]["es"]["para"]


def ajena(p: dict) -> bool:
    """Si su tarea ya estaba antes de aprobarlo: no la puso este punto."""
    return bool(p["tarea"]) and p["tarea"]["es"] == AJENA


# ───── Decirlo ─────

def _dia(cuando: str, hoy: dt.date) -> str:
    if not cuando:
        return "sin fecha"
    d = dt.date.fromisoformat(cuando)
    return f"{agenda.DIAS[d.weekday()][:3]} {d.day} {agenda.MESES[d.month - 1][:3]}" + (f" {d.year}" if d.year != hoy.year else "")


def sena(*cosas) -> str:
    """La version de lo que se ensena. La ventana la devuelve con el clic: se aprueba lo que se vio, no lo que haya ahora."""
    return hashlib.sha256(json.dumps(cosas, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def de_punto(p: dict, obra: str) -> str:
    """`obra` es la marca de su proyecto: aprobar para uno no vale para otro."""
    t = tarea_de(p)
    return sena(obra, p["uid"], _lo_dicho(p), p["estado"], hara(p), difiere(p, t))


def _antes(p: dict, hoy: dt.date) -> str:
    """Que decia cuando se aprobo, si ahora dice otra cosa: solo lo que ha cambiado."""
    ok = p["ok"]
    if not ok or p["estado"] == "aprobado":
        return ""
    partes = ["«" + ok["que"] + "»"] if ok["que"] != p["que"] else []
    if ok["quien"] != p["quien"]:
        partes.append(ok["quien"] or "sin responsable")
    if ok["cuando"] != p["cuando"]:
        partes.append(_dia(ok["cuando"], hoy))
    return " · ".join(partes)


def vista(p: dict, hoy: dt.date, obra: str = "") -> dict:
    """Un punto, como lo pinta la ventana."""
    t = tarea_de(p)
    como = "" if p["tarea"] is None else "antes" if not p["tarea"]["id"] else "fuera" if t is None else "hecha" if t["hecha"] else "va"
    choca = [{"que": "Qué hacer" if c["campo"] == "que" else "Para cuándo", "tuya": c["tuya"] if c["campo"] == "que" else _dia(c["tuya"], hoy),
              "acta": c["acta"] if c["campo"] == "que" else _dia(c["acta"], hoy)} for c in difiere(p, t)]
    return {"uid": p["uid"], "sena": de_punto(p, obra), "estado": p["estado"], "antes": _antes(p, hoy), "parece": p["parece"], "como": como,
            "hara": hara(p) if p["estado"] == "revisar" else "", "choca": choca, "ajena": ajena(p)}


def vista_suelto(p: dict, hoy: dt.date) -> dict:
    t = tarea_de(p)
    como = "" if t is None else "hecha" if t["hecha"] else "ajena" if ajena(p) else "tuya" if cambiada(p, t) else "va"
    return {"uid": p["uid"], "clase": p["clase"], "que": p["que"], "quien": p["quien"], "dia": _dia(p["cuando"], hoy) if p["cuando"] else "",
            "motivo": p["motivo"], "como": como, "tarea": tareas.que(t) if t else ""}
