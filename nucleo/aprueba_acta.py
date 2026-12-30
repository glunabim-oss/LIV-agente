"""Punto por punto: lo que la maquina ha escrito en un acta no cuenta hasta que la persona lo aprueba.

Aprobar apunta tareas, y cambiar la reunion de proyecto las mueve: tocan varios archivos, y por eso se apuntan antes enteros y se
acaban aunque se corten (`por_acabar`). Los puntos y su estado los guarda `acuerdos`.
"""
from __future__ import annotations

import datetime as dt

from . import acuerdos, agenda, por_acabar, proyectos, reunion, tareas
from .errores import Fallo

CAMBIADA = "El acta, o su proyecto, ha cambiado desde que la estabas viendo. Mírala otra vez y apruébala."


def sus_puntos(r: dict, guarda: bool = False) -> tuple[dict, dict]:
    """Lo que se sabe de cada punto del acta, en su orden. Con `guarda`, si ha habido que emparejarlos se deja escrito."""
    with reunion.CERROJO:
        cuentas = acuerdos.todo()
        reg, cambio = acuerdos.al_dia(cuentas, r, reunion.nombre_proyecto(r))
        if cambio and guarda:
            acuerdos.guarda(cuentas)
    return cuentas, reg


def version(r: dict, reg: dict) -> str:
    acta = r["acta"]
    return acuerdos.sena(reunion.que_obra(r), acta["resumen"], acta["temas"], acta["asistentes"], [acuerdos.de_punto(p, reunion.que_obra(r)) for p in reg["puntos"]])


def con_acta(n: int) -> tuple[dict, dict]:
    todo = reunion.lee()
    r = reunion.una(todo, n)
    if not r["acta"]:
        raise Fallo("Esa reunión todavía no tiene acta.", "REUNION_SIN_ACTA", 409)
    return todo, r


def aprueba(n: int, si: bool = True, sena=None, cuales: dict | None = None, manda: str = "", ahora: dt.datetime | None = None) -> dict:
    """La persona da por buena el acta, o solo algunos puntos (`cuales`: la marca de cada uno y lo que se veia de el).

    Lo aprobado cuenta desde entonces: un pendiente pasa a las tareas con su proyecto, su responsable y su fecha. Se aprueba
    lo que se estaba viendo: si ha cambiado, no. Y si la persona habia cambiado esa tarea, decide ella que vale."""
    ahora = ahora or dt.datetime.now()
    with reunion.CERROJO:
        acaba(n)
        todo, r = con_acta(n)
        if not si:
            r["aprobada"], r["hechas"]["word"] = False, ""
            reunion.guarda(todo)
            return {"aprobados": 0, "nuevas": 0, "cambiadas": 0, "chocan": 0}
        cuentas, reg = sus_puntos(r, True)
        if cuales is None:
            if sena is not None and sena != version(r, reg):
                raise Fallo(CAMBIADA, "ACUERDO_CAMBIADO", 409)
            elegidos = [p for p in reg["puntos"] if p["estado"] == "revisar"]
        else:
            suyos = {p["uid"]: p for p in reg["puntos"]}
            if any(u not in suyos or (s is not None and s != acuerdos.de_punto(suyos[u], reunion.que_obra(r))) for u, s in cuales.items()):
                raise Fallo(CAMBIADA, "ACUERDO_CAMBIADO", 409)
            elegidos = [p for p in reg["puntos"] if p["uid"] in cuales and p["estado"] == "revisar"]
        como = {p["uid"]: acuerdos.tarea_de(p) for p in elegidos}
        va, mal = por_acabar.corre(por_acabar.empieza("reunion_aprueba", n, {
            "creado": r["creado"], "entera": cuales is None, "manda": manda if cuales is not None else "", "ahora": ahora.isoformat(),
            "puntos": {u: t and acuerdos._foto(t) for u, t in como.items()}}), _COMO["reunion_aprueba"](n))
    if mal:
        raise mal
    return {"aprobados": sum(1 for x in va if x != "choque"), "nuevas": va.count("nueva"), "cambiadas": va.count("cambia") + (va.count("choque") if manda else 0),
            "chocan": 0 if manda else va.count("choque")}


def _aprueba(n: int, d: dict) -> tuple[list[str], Fallo | None]:
    """Lo que hay que hacer con cada punto aprobado: su tarea, y que conste. Lo que ya estaba hecho se reconoce y no se repite."""
    r = _la_misma(n, d)
    if r is None:
        return [], None
    todo = reunion.lee()
    r = reunion.una(todo, n)
    va, mal, nombre, ahora = [], None, reunion.nombre_proyecto(r) or None, dt.datetime.fromisoformat(d["ahora"])
    cuentas, reg = sus_puntos(r)
    for p in reg["puntos"]:
        if p["uid"] not in d["puntos"] or p["estado"] != "revisar":
            continue
        try:
            va.append(acuerdos.aprueba(p, nombre, ahora, n, d["manda"], d["puntos"][p["uid"]]))
        except Fallo as exc:
            if exc.status >= 500:
                raise                        # el disco: se queda apuntado y se acaba luego
            mal = exc                        # lo que ya se ha apuntado queda dicho; lo demas sigue por revisar
            break
    acuerdos.guarda(cuentas)
    for clase, punto in zip(("acuerdo", "pendiente"), ("acuerdos", "pendientes")):
        for i, p in enumerate(x for x in reg["puntos"] if x["clase"] == clase):
            if punto == "pendientes":
                r["acta"]["pendientes"][i]["tarea"] = p["tarea"] is not None
    if d["entera"] and all(p["estado"] == "aprobado" for p in reg["puntos"]):
        r["aprobada"] = True
    r["hechas"].update(word="", bitacora=False)
    reunion.guarda(todo)
    return va, mal


def punto(n: int, uid, hace: str, sena=None, ahora: dt.datetime | None = None) -> dict:
    """Lo que la persona decide sobre un punto del acta, con un clic en el."""
    ahora = ahora or dt.datetime.now()
    if hace in ("aprueba", "acta", "tarea"):
        return aprueba(n, cuales={str(uid): sena}, manda="" if hace == "aprueba" else hace, ahora=ahora)
    with reunion.CERROJO:
        acaba(n)
        todo, r = con_acta(n)
        cuentas, reg = sus_puntos(r, True)
        suelto = next((p for p in reg["sueltos"] if p["uid"] == uid), None)
        p = next((p for p in reg["puntos"] if p["uid"] == uid), None)
        if hace in ("deja", "quita_tarea", "vuelve"):
            if suelto is None:
                raise Fallo("Eso ya está decidido.", "ACUERDO_NADA", 404)
            reg["sueltos"].remove(suelto)
            t = acuerdos.tarea_de(suelto)
            if hace == "quita_tarea" and t:
                if t["hecha"] or acuerdos.cambiada(suelto, t):
                    raise Fallo("Esa tarea ya está hecha, la cambiaste tú o ya estaba antes: se queda. Si no la quieres, bórrala en la Agenda.", "ACUERDO_TAREA_TUYA", 409)
                tareas.quita(t["id"])
            elif hace == "vuelve":
                clase, acta = suelto["clase"], r["acta"]
                if clase == "acuerdo":
                    acta["acuerdos"].append(suelto["que"])
                    acta["minutos"].append(-1)
                    sitio = sum(1 for x in reg["puntos"] if x["clase"] == "acuerdo")
                else:
                    acta["pendientes"].append({"que": suelto["que"], "quien": suelto["quien"], "cuando": suelto["cuando"], "tarea": suelto["tarea"] is not None, "minuto": -1})
                    sitio = len(reg["puntos"])
                reg["puntos"].insert(sitio, {**suelto, "estado": "aprobado" if suelto["ok"] else "revisar", "parece": False})
                r["aprobada"] = r["aprobada"] and bool(suelto["ok"])
        elif p is None:
            raise Fallo(CAMBIADA, "ACUERDO_CAMBIADO", 409)
        elif hace == "revisa":
            p["estado"], r["aprobada"] = "revisar", False
        elif hace == "distinto":
            acuerdos.distinto(reg, p)
        elif hace == "otra":
            acuerdos.otra_vez(p, reunion.nombre_proyecto(r) or None, ahora, n)
        else:
            raise Fallo("Con un punto del acta se puede: aprobarlo, volver a revisarlo o decidir qué pasa con su tarea.", "ACUERDO_QUE", 400)
        # Primero el acta: si se corta aqui en medio, al volver a mirarla los puntos se cuadran con lo que dice ella.
        r["hechas"]["word"] = ""
        reunion.guarda(todo)
        acuerdos.guarda(cuentas)
    return {}


def corrige(n: int, dato: dict) -> None:
    """Un arreglo de la persona en el acta: el resumen, un acuerdo, o que, quien y para cuando de un pendiente. Dejar
    vacio un acuerdo o un pendiente lo quita. Lo corregido vuelve a estar por aprobar, y el Word de antes ya no vale."""
    parte, i = str(dato.get("parte") or ""), dato.get("i")
    with reunion.CERROJO:
        acaba(n)
        todo, r = con_acta(n)
        acta = r["acta"]
        cuentas, reg = sus_puntos(r, True)
        suyos = [p for p in reg["puntos"] if acuerdos.CLASES[p["clase"]] == parte]
        if dato.get("uid"):                      # por su marca: la posicion ha podido cambiar mientras se escribia
            i = next((j for j, p in enumerate(suyos) if p["uid"] == dato["uid"]), -1)
        if parte == "resumen":
            acta["resumen"] = reunion.limpio(dato.get("texto"), 1800)
            if not acta["resumen"]:
                raise Fallo("El resumen no puede quedarse vacío.", "REUNION_ARREGLO", 422)
        elif parte in ("acuerdos", "pendientes"):
            if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(acta[parte]):
                raise Fallo("Eso ya no está en el acta.", "REUNION_ARREGLO", 404)
            fuera = "texto" in dato and not reunion.limpio(dato["texto"], 400)
            if parte == "acuerdos":
                if fuera:
                    del acta["acuerdos"][i], acta["minutos"][i]
                else:
                    acta["acuerdos"][i] = reunion.limpio(dato.get("texto"), 400) or acta["acuerdos"][i]
            else:
                p = acta["pendientes"][i]
                if "cuando" in dato:
                    try:
                        p["cuando"] = dt.date.fromisoformat(str(dato["cuando"])).isoformat() if dato["cuando"] else ""
                    except ValueError:
                        raise Fallo("Esa fecha no vale.", "REUNION_ARREGLO", 422) from None
                if "quien" in dato:
                    p["quien"] = reunion.limpio(dato["quien"], 60)
                if "texto" in dato:
                    p["que"] = reunion.limpio(dato["texto"], tareas.TEXTO - 70)
                if fuera:
                    del acta["pendientes"][i]
            if fuera:
                acuerdos.quita(reg, suyos[i])
            else:
                dicho = acta["acuerdos"][i] if parte == "acuerdos" else acta["pendientes"][i]
                acuerdos._cambia(suyos[i], {"que": dicho, "quien": "", "cuando": ""} if parte == "acuerdos" else {k: dicho[k] for k in ("que", "quien", "cuando")})
            acuerdos.guarda(cuentas)
        else:
            raise Fallo("No sé qué parte del acta cambiar.", "REUNION_ARREGLO", 400)
        r["aprobada"], r["hechas"]["word"] = False, ""
        reunion.guarda(todo)


def de_proyecto(n: int, hoy: dt.date) -> list[dict]:
    """Lo que se ha acordado en un proyecto y la persona ha aprobado: de quien es, para cuando, y como va su tarea."""
    salen = []
    for r in sorted((r for r in reunion.lee()["reuniones"] if n and r["proyecto"] == n and r["acta"]), key=lambda r: (r["cuando"], r["id"]), reverse=True):
        for p in sus_puntos(r)[1]["puntos"]:
            if p["estado"] == "aprobado":
                como, t = acuerdos.vista(p, hoy)["como"], acuerdos.tarea_de(p)
                para = t["para"] if t else p["cuando"]            # si la persona le cambio la fecha a su tarea, vale la suya
                salen.append({"que": p["que"], "quien": p["quien"], "dia": acuerdos._dia(para, hoy) if para else "", "clase": p["clase"], "como": como,
                              "tarde": bool(para) and para < hoy.isoformat() and como in ("va", "antes"), "reunion": r["id"], "en": r["titulo"], "del": reunion.dia_corto(r, hoy)})
    return salen


def acordado(cual) -> str:
    """Para Claude, al pie de la ficha de un proyecto: lo que la persona ha aprobado de sus reuniones."""
    try:
        suyo = proyectos._halla(proyectos._todo(), cual)["id"]
    except Fallo:
        return ""
    hay = de_proyecto(suyo, dt.date.today())
    if not hay:
        return ""
    como = {"hecha": "hecho", "va": "en sus tareas", "antes": "en sus tareas"}
    lineas = ["- " + " · ".join(x for x in (a["que"], a["quien"], a["dia"], como.get(a["como"], ""), f"reunión n.º {a['reunion']}") if x) for a in hay[:12]]
    return "\nAcordado en sus reuniones, aprobado por la persona:\n" + "\n".join(lineas) + (f"\n… y {len(hay) - 12} más, en sus actas." if len(hay) > 12 else "")


# ───── Cambiarla, y a la bitacora ─────

def cambia(n: int, titulo=None, proyecto=None) -> dict:
    """Ponerle otro titulo a una reunion, o decir de que proyecto es (0 la deja sin proyecto)."""
    campos = {}
    if titulo is not None:
        dicho = reunion.limpio(titulo, reunion.TITULO)
        if not dicho:
            raise Fallo("El título no puede quedarse vacío.", "REUNION_TITULO", 400)
        campos.update(titulo=dicho, a_mano=True)
    if proyecto is not None:
        campos["proyecto"] = reunion.cual_proyecto(proyecto, True)
    with reunion.CERROJO:
        acaba(n)
        antes, va = reunion.una(reunion.lee(), n), None
        if campos.get("proyecto", antes["proyecto"]) == antes["proyecto"]:
            campos.pop("proyecto", None)
        else:
            campos["hechas"] = {"bitacora": False, "word": ""}
            if antes["acta"]:
                va = {"creado": antes["creado"], "a": campos["proyecto"], "antes": reunion.nombre_proyecto(antes), "de": antes["proyecto"], "pon": campos}
        if not campos:
            return antes
        if va is None:
            return reunion.cambia(n, **campos)
        por_acabar.corre(por_acabar.empieza("reunion_muda", n, va), _COMO["reunion_muda"](n))      # se hace entero desde lo apuntado
        return reunion.una(reunion.lee(), n)


def _muda(n: int, d: dict) -> None:
    """La reunion es de otro proyecto: las tareas que salieron de ella van con el, menos las que la persona movio."""
    r = _la_misma(n, d)
    if r is not None and "pon" in d and r["proyecto"] == d["de"]:       # sin `pon`: lo apunto una LIV anterior, que la cambiaba aparte
        r = reunion.cambia(n, **d["pon"])
    if r is None or r["proyecto"] != d["a"]:
        return
    cuentas, reg = sus_puntos(r)
    nombre, antes = reunion.nombre_proyecto(r), agenda._plano(d["antes"])
    for p in reg["puntos"]:
        t = acuerdos.tarea_de(p)
        if t and not t["hecha"] and not acuerdos.ajena(p):
            tocada, esta = acuerdos.cambiada(p, t), agenda._plano(t["proyecto"])
            if esta == antes != agenda._plano(nombre):
                tareas.cambia(t["id"], proyecto=nombre)
                esta = agenda._plano(nombre)
            if esta == agenda._plano(nombre) and not tocada:      # si la persona la habia cambiado, sigue constando que fue ella
                p["tarea"]["es"] = acuerdos._foto(tareas.una(t["id"]))
        p["anotado"] = False
    acuerdos.guarda(cuentas)


def por_anotar(r: dict, reg: dict) -> list:
    """Los acuerdos aprobados que faltan en la bitacora. En un acta sin acuerdos, su resumen ([None]), cuando se aprueba."""
    son = [x for x in reg["puntos"] if x["clase"] == "acuerdo"]
    if not son:
        return [None] if r["aprobada"] and r["acta"]["resumen"] and not r["hechas"]["bitacora"] else []
    return [x for x in son if x["estado"] == "aprobado" and not x["anotado"]]


def a_bitacora(n: int, ahora: dt.datetime | None = None) -> dict:
    """Dejar en la bitacora del proyecto los acuerdos aprobados de la reunion que aun no estan en ella."""
    with reunion.CERROJO:
        acaba(n)
        todo, r = con_acta(n)
        p = reunion.su_proyecto(r)
        if p is None:
            raise Fallo("Esa reunión no es de ningún proyecto: dile antes de cuál.", "REUNION_SIN_PROYECTO", 409)
        cuentas, reg = sus_puntos(r, True)
        faltan = por_anotar(r, reg)
        if not faltan:
            if any(x["anotado"] for x in reg["puntos"]) or r["hechas"]["bitacora"]:
                return {"anotada": True}
            raise Fallo("Todavía no has aprobado ningún acuerdo de esa reunión: aprueba antes los que valgan.", "ACUERDO_SIN_APROBAR", 409)
        dicho = "Acuerdos: " + " · ".join(x["que"] for x in faltan) if faltan[0] is not None else r["acta"]["resumen"]
        por_acabar.corre(por_acabar.empieza("reunion_anota", n, {
            "creado": r["creado"], "a": p["id"], "texto": (f"Reunión «{r['titulo']}». " + dicho)[:proyectos.APUNTE], "ahora": (ahora or dt.datetime.now()).isoformat(),
            "puntos": [x["uid"] for x in faltan if x is not None]}), _COMO["reunion_anota"](n))
    return {"anotada": True}


def _anota(n: int, d: dict) -> None:
    r = _la_misma(n, d)
    if r is None or r["proyecto"] != d["a"] or reunion.su_proyecto(r) is None:
        return
    proyectos.anota(d["a"], d["texto"], dt.datetime.fromisoformat(d["ahora"]), una_vez=True)
    todo = reunion.lee()
    r = reunion.una(todo, n)
    cuentas, reg = sus_puntos(r)
    for x in reg["puntos"]:
        x["anotado"] = x["anotado"] or x["uid"] in d["puntos"]
    acuerdos.guarda(cuentas)
    r["hechas"]["bitacora"] = True
    reunion.guarda(todo)


# ───── Lo que toca varios archivos, y se acaba aunque se corte ─────

# Como se acaba cada clase de cambio. Todos se pueden hacer dos veces: no se sabe por donde se corto.
_COMO = {"reunion_muda": lambda n: lambda d: _muda(n, d), "reunion_aprueba": lambda n: lambda d: _aprueba(n, d),
         "reunion_anota": lambda n: lambda d: _anota(n, d)}


def acaba(n: int | None = None, calla: bool = False) -> None:
    """Terminar lo que se quedo a medias (de una reunion, o de todas). Antes de tocar una se acaba lo suyo: si no se puede, no se toca."""
    with reunion.CERROJO:
        try:
            son = por_acabar.de("reunion", n)
        except Fallo:
            if calla:
                return
            raise
        for c in son:
            try:
                if c["clase"] not in _COMO:       # de una LIV mas nueva: no se sabe acabar, y darlo por hecho seria perderlo
                    raise Fallo("Esa reunión tiene un cambio a medias que empezó una versión más nueva de LIV. Actualízame y lo acabo; mientras, no la toco.", "POR_ACABAR_NUEVO", 409)
                por_acabar.corre(c, _COMO[c["clase"]](c["sobre"]))
            except Fallo:
                if not calla:
                    raise


def _la_misma(n: int, d: dict) -> dict | None:
    """La reunion de ese cambio, si sigue: el numero lo puede haber heredado otra."""
    r = next((r for r in reunion.lee()["reuniones"] if r["id"] == n), None)
    por_acabar.se_ha_leido("REUNIONES")            # si no se ha podido leer, no es que ya no este
    return r if r and r["acta"] and r["creado"] == d["creado"] else None
