"""Las tareas: lo que la persona tiene pendiente de hacer.

No son citas (eso es la agenda: un rato ocupado, con gente y lugar) ni avisos sueltos (eso
salta y se acaba): una tarea sigue pendiente hasta que se hace. Puede llevar dia y hora, un
recordatorio que LIV dice en voz alta cuando toca, prioridad, proyecto, cada cuanto se repite
y una nota. Se guardan en este PC, en un archivo suyo; a Claude van solo cuando LIV las mira.

La ventana las ensena en el panel de la agenda, y alli se marcan como hechas con un clic,
sin pasar por Claude.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
import threading
import time

from . import agenda, lugar, vista
from .errores import Fallo

CERROJO = threading.Lock()
TOPE = 500                    # tareas pendientes como mucho
HECHAS = 80                   # las ultimas hechas se guardan, para verlas y poder deshacer
TEXTO = 200                   # letras de una tarea
PROYECTO = 60                 # letras del nombre de un proyecto
LISTA = 60                    # lineas que se le dan a Claude de una vez
A_LA_VISTA = 60               # pendientes que lleva la tarjeta de la ventana, que se desplaza
RECIEN = 3                    # hechas hoy que la tarjeta sigue ensenando, tachadas
NOTA = 1000                   # letras de su nota, que es donde va el desglose
TITULO = 60                   # un titulo mas largo que esto, si no lo ha escrito la persona, se abrevia
SIN_FECHA = ("", "sin fecha", "ninguna", "ninguno", "nunca", "quitar", "quitala", "sin plazo")
NADA = SIN_FECHA + ("no", "sin hora", "sin aviso", "sin recordatorio", "no repetir", "no se repite", "quitalo")
PRIORIDAD = {"alta": "alta", "urgente": "alta", "importante": "alta", "maxima": "alta", "normal": "", "media": "", "": "",
             "baja": "baja", "poca": "baja", "minima": "baja"}
PESO = {"alta": 0, "": 1, "baja": 2}
REPITE = {"diaria": "cada día", "laborables": "de lunes a viernes", "semanal": "cada semana", "mensual": "cada mes",
          "anual": "cada año"}
_CADA = {"cada dia": "diaria", "todos los dias": "diaria", "diario": "diaria", "de lunes a viernes": "laborables",
         "dias laborables": "laborables", "laborable": "laborables", "cada semana": "semanal", "todas las semanas": "semanal",
         "cada mes": "mensual", "todos los meses": "mensual", "cada ano": "anual", "todos los anos": "anual"}
TEMPRANO = "09:00"            # la hora de un recordatorio del que solo se dice el dia
MENSAJE = 300                 # letras de lo que LIV dice al recordarla, si la persona lo ha escrito
TARDE = 120                   # segundos: mas alla, el recordatorio dice de cuando era


# ───── Guardar y leer ────────────────────────────────────────────────────
def _sana(t) -> dict | None:
    if not isinstance(t, dict):
        return None
    try:
        numero = int(t.get("id"))
    except (TypeError, ValueError):
        return None
    texto = agenda._texto(t.get("texto"), TEXTO)
    if numero < 1 or not texto:
        return None
    para = str(t.get("para") or "")
    try:
        para = dt.date.fromisoformat(para).isoformat() if para else ""
    except ValueError:
        para = ""
    numero_o = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    try:
        hora = dt.time.fromisoformat(str(t.get("hora") or "")).strftime("%H:%M") if para and t.get("hora") else ""
    except ValueError:
        hora = ""
    try:
        aviso = dt.datetime.fromisoformat(str(t.get("aviso"))).replace(tzinfo=None).isoformat(timespec="minutes") if t.get("aviso") else ""
    except ValueError:
        aviso = ""
    dia = t.get("dia") if isinstance(t.get("dia"), int) and 1 <= t["dia"] <= 31 else 0
    sigue = t.get("sigue") if isinstance(t.get("sigue"), int) and t["sigue"] > 0 else 0
    return {"id": numero, "texto": texto, "para": para, "hora": hora, "aviso": aviso,
            "avisada": bool(aviso and t.get("avisada")), "mensaje": agenda._texto(t.get("mensaje"), MENSAJE) if aviso else "",
            "prioridad": t["prioridad"] if t.get("prioridad") in ("alta", "baja") else "",
            "repite": t["repite"] if para and t.get("repite") in REPITE else "", "dia": dia, "sigue": sigue,
            "nota": agenda._texto(t.get("nota"), NOTA, lineas=True),
            "proyecto": agenda._texto(t.get("proyecto"), PROYECTO), "personal": t.get("personal") is True,
            "era": str(t["era"]) if aviso and isinstance(t.get("era"), str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", t["era"]) else "",
            "chat": agenda._chat(t.get("chat")), "movidas": agenda.movidas(t.get("movidas")),
            "origen": _origen(t.get("origen")), "hecha": bool(t.get("hecha")), "creada": numero_o(t.get("creada")) or 0.0,
            "acabada": numero_o(t.get("acabada")) if t.get("hecha") else None}


def _origen(o) -> dict | None:
    """De que reunion y de que punto de su acta ha salido, si ha salido de una."""
    vale = isinstance(o, dict) and isinstance(o.get("reunion"), int) and not isinstance(o["reunion"], bool) and isinstance(o.get("punto"), str) and o["punto"]
    return {"reunion": o["reunion"], "punto": o["punto"][:64]} if vale else None


def _todo() -> dict:
    got = lugar.lee(lugar.TAREAS, {})
    got = got if isinstance(got, dict) else {}
    lista = [s for s in map(_sana, got.get("tareas") if isinstance(got.get("tareas"), list) else []) if s]
    try:
        siguiente = int(got.get("siguiente") or 1)
    except (TypeError, ValueError):
        siguiente = 1
    return {"siguiente": lugar.numero(max([siguiente] + [t["id"] + 1 for t in lista])), "tareas": lista, "con_titulo": got.get("con_titulo") is True}


def _guarda(todo: dict) -> None:
    # De las hechas se guardan las ultimas: la lista no crece sin fin.
    hechas = sorted((t for t in todo["tareas"] if t["hecha"]), key=lambda t: t["acabada"] or 0)[-HECHAS:]
    todo["tareas"] = [t for t in todo["tareas"] if not t["hecha"] or t in hechas]
    try:
        lugar.guarda(lugar.TAREAS, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar las tareas ({type(exc).__name__}).", "TAREAS_DISCO", 500) from exc


# ───── Decirlas ──────────────────────────────────────────────────────────
def _para(dicho, hoy: dt.date) -> str:
    """La fecha limite: un dia como los de la agenda, o nada."""
    if agenda._plano(dicho) in SIN_FECHA:
        return ""
    return agenda._dia(dicho, hoy, "día de la tarea").isoformat()


def _hora(dicho) -> str:
    """«10», «10:30», o nada."""
    return "" if agenda._plano(dicho) in NADA else agenda._hora(dicho)


def _prioridad(dicho) -> str:
    plano = agenda._plano(dicho).removeprefix("prioridad ")
    if plano not in PRIORIDAD:
        raise Fallo("La prioridad es alta, normal o baja.", "TAREA_PRIORIDAD", 400)
    return PRIORIDAD[plano]


def _repite(dicho) -> str:
    plano = agenda._plano(dicho)
    if plano in NADA:
        return ""
    plano = _CADA.get(plano, plano)
    if plano not in REPITE:
        raise Fallo("Una tarea se repite cada día, de lunes a viernes, cada semana, cada mes o cada año.",
                    "TAREA_REPITE", 400)
    return plano


_ANTES = re.compile(r"(\d{1,4}|un|una|media)\s*(m|min|mins|minutos?|h|horas?|d|dias?|semanas?)(?: antes)?")


def _aviso(dicho, para: str, hora: str, ahora: dt.datetime) -> str:
    """Cuando recordarla: «09:00» (el dia de la tarea), «2026-12-28 09:00», «mañana a las 9», «30 minutos
    antes», «a su hora», o nada. Devuelve el momento exacto, como se guarda."""
    plano = agenda._plano(dicho).replace("t", " ", 1) if re.match(r"\d{4}-\d\d-\d\dt", agenda._plano(dicho)) else agenda._plano(dicho)
    if plano in NADA:
        return ""
    raro = Fallo(f"No entiendo cuándo recordarla: «{str(dicho).strip()[:40]}». Va como «09:00», «2026-12-31 09:00» o "
                 "«30 minutos antes».", "TAREA_AVISO", 400)
    antes = _ANTES.fullmatch(plano.removesuffix(" antes").strip())
    if plano in ("a la hora", "a su hora", "a esa hora", "0") or antes:
        if not para:
            raise Fallo("Para avisar antes hace falta el día de la tarea.", "TAREA_AVISO", 400)
        cuanto = dt.timedelta()
        if antes:
            unidad = antes[2][0]
            numero = 0.5 if antes[1] == "media" else 1 if antes[1] in ("un", "una") else int(antes[1])
            cuanto = dt.timedelta(minutes=numero * {"m": 1, "h": 60, "d": 1440, "s": 10080}[unidad])
        if not hora and cuanto.total_seconds() % 86400:
            raise Fallo("Para avisar unos minutos u horas antes hace falta la hora de la tarea.", "TAREA_AVISO", 400)
        momento = dt.datetime.fromisoformat(f"{para}T{hora or TEMPRANO}") - cuanto
    else:
        trozos = re.fullmatch(r"(?:(.+?),?\s+(?:a las? )?|a las? )?(\d{1,2}(?:[:.h]\d{2})?h?)", plano)
        try:
            if trozos:
                suya, dia = agenda._hora(trozos[2]), trozos[1] or ""
            else:
                suya, dia = TEMPRANO, plano            # solo el dia: por la manana
            fecha = agenda._dia(dia, ahora.date()) if dia else dt.date.fromisoformat(para) if para else ahora.date()
        except Fallo as exc:
            raise raro from exc
        momento = dt.datetime.fromisoformat(f"{fecha.isoformat()}T{suya}")
        if not dia and not para and momento <= ahora:
            momento += dt.timedelta(days=1)            # esa hora de hoy ya paso: la de mañana
    if momento <= ahora:
        raise Fallo(f"Ese recordatorio ya habría pasado: era para {_momento(momento, ahora.date())}.", "TAREA_AVISO", 400)
    return momento.isoformat(timespec="minutes")


def _momento(cuando: dt.datetime, hoy: dt.date) -> str:
    """«hoy a las 09:30», «mañana a las 09:30», «el lunes 28 de diciembre a las 09:30»."""
    dias = (cuando.date() - hoy).days
    dia = {-1: "ayer", 0: "hoy", 1: "mañana"}.get(dias) or "el " + _plazo(cuando.date().isoformat(), hoy, largo=True)
    return f"{dia} a las {cuando:%H:%M}"


def _aplica(t: dict, ahora: dt.datetime, para=None, hora=None, aviso=None, prioridad=None, repite=None, nota=None,
            mensaje=None, personal=None) -> None:
    """Pone en una tarea lo que se ha dicho (None es «no tocar») y deja lo demas coherente con ello."""
    antes = (t["para"], t["hora"])
    if para is not None:
        t["para"] = _para(para, ahora.date())
    if hora is not None:
        t["hora"] = _hora(hora)
        if t["hora"] and not t["para"]:                # solo la hora: la de hoy, o la de mañana si ya paso
            pasada = dt.datetime.combine(ahora.date(), dt.time.fromisoformat(t["hora"])) <= ahora
            t["para"] = (ahora.date() + dt.timedelta(days=int(pasada))).isoformat()
    if prioridad is not None:
        t["prioridad"] = _prioridad(prioridad)
    if personal is not None:
        t["personal"] = personal is True               # deporte, medico, casa: aparte de lo del trabajo
    if repite is not None:
        t["repite"] = _repite(repite)
        if t["repite"] and not t["para"]:
            t["para"] = ahora.date().isoformat()
    if nota is not None:
        t["nota"] = agenda._texto(nota, NOTA, lineas=True)
    if not t["para"]:                                  # sin dia no hay hora ni cada cuanto
        t["hora"] = t["repite"] = ""
    t["dia"] = int(t["para"][8:]) if t["repite"] in ("mensual", "anual") else 0
    ahora_es = (t["para"], t["hora"])
    if aviso is not None:
        t["aviso"], t["avisada"], t["era"] = _aviso(aviso, t["para"], t["hora"], ahora), False, ""
    elif ahora_es != antes:
        t["aviso"], t["era"] = t.get("era") or t["aviso"], ""          # aplazado o no, se mueve desde su hora
        if t["aviso"] and antes[0] and t["para"]:
            # Cambia el dia o la hora: su recordatorio se mueve lo mismo.
            t["aviso"], t["avisada"] = _mueve(t["aviso"], antes, ahora_es), False
        elif t["aviso"] and antes[0]:
            t["aviso"], t["avisada"] = "", False       # se queda sin dia: su recordatorio era de ese dia
        elif t["hora"] and not antes[1] and not t["aviso"]:
            t["aviso"], t["avisada"] = f"{t['para']}T{t['hora']}", False       # con hora, avisa a su hora
        if t["aviso"] and not t["avisada"] and dt.datetime.fromisoformat(t["aviso"]) <= ahora:
            t["aviso"], t["avisada"] = "", False       # ya habria pasado: no salta de golpe
    if mensaje is not None:
        t["mensaje"] = agenda._texto(mensaje, MENSAJE)
        if t["mensaje"] and not t["aviso"]:
            raise Fallo("Falta cuándo recordarla: con el texto solo, LIV no sabe a qué hora decirlo.", "TAREA_AVISO", 400)
    if not t["aviso"]:
        t["mensaje"] = ""


def _mueve(aviso: str, antes: tuple, despues: tuple) -> str:
    """El recordatorio, movido lo mismo que la tarea."""
    if antes[1] and despues[1]:
        cuanto = dt.datetime.fromisoformat("T".join(despues)) - dt.datetime.fromisoformat("T".join(antes))
    else:
        cuanto = dt.date.fromisoformat(despues[0]) - dt.date.fromisoformat(antes[0])
    return (dt.datetime.fromisoformat(aviso) + cuanto).isoformat(timespec="minutes")


def _siguiente(t: dict, hoy: dt.date) -> str:
    """El dia que vuelve a tocar una tarea que se repite: el primero despues de hoy y de su fecha."""
    fecha = dt.date.fromisoformat(t["para"])
    if t["repite"] in ("mensual", "anual"):
        salto, n = 12 if t["repite"] == "anual" else 1, 0
        while True:
            n += salto
            meses = fecha.year * 12 + fecha.month - 1 + n
            anio, mes = divmod(meses, 12)
            otra = dt.date(anio, mes + 1, min(t["dia"] or fecha.day, calendar.monthrange(anio, mes + 1)[1]))
            if otra > hoy:
                return otra.isoformat()
    if t["repite"] == "semanal":
        return (fecha + dt.timedelta(days=7 * max(1, (hoy - fecha).days // 7 + 1))).isoformat()
    otra = max(fecha, hoy) + dt.timedelta(days=1)
    while t["repite"] == "laborables" and otra.weekday() > 4:
        otra += dt.timedelta(days=1)
    return otra.isoformat()


def _plazo(para: str, hoy: dt.date, largo: bool = False) -> str:
    """«para hoy», «para mañana», «vencida ayer», «vencida hace 3 días», «para el viernes 2 de enero»."""
    if not para:
        return ""
    fecha = dt.date.fromisoformat(para)
    if largo:                                          # solo el dia: «lunes 28 de diciembre»
        return f"{agenda.DIAS[fecha.weekday()]} {fecha.day} de {agenda.MESES[fecha.month - 1]}" \
            + (f" de {fecha.year}" if fecha.year != hoy.year else "")
    dias = (fecha - hoy).days
    if dias == 0:
        return "para hoy"
    if dias == 1:
        return "para mañana"
    if dias == -1:
        return "vencida ayer"
    if dias < 0:
        return f"vencida hace {-dias} días"
    corta = f"{agenda.DIAS[fecha.weekday()]} {fecha.day} de {agenda.MESES[fecha.month - 1]}"
    return f"para el {corta}" + (f" de {fecha.year}" if fecha.year != hoy.year else "")


def _corto(para: str, hoy: dt.date) -> str:
    """El plazo en dos palabras, para la ventana: «hoy», «mañana», «ayer», «hace 3 días», «mar 29», «6 ene 2027»."""
    if not para:
        return ""
    fecha = dt.date.fromisoformat(para)
    dias = (fecha - hoy).days
    if dias < -1:
        return f"hace {-dias} días"
    if -1 <= dias <= 1:
        return ("ayer", "hoy", "mañana")[dias + 1]
    if dias < 7:
        return f"{agenda.DIAS[fecha.weekday()][:3]} {fecha.day}"
    return f"{fecha.day} {agenda.MESES[fecha.month - 1][:3]}" + (f" {fecha.year}" if fecha.year != hoy.year else "")


# ───── El titulo, corto, y el desglose en la nota ────────────────────────
_SUELTA = re.compile(r"(?:[\s,;:.-]+|\s(?:a|al|con|de|del|e|el|en|la|las|lo|los|o|para|por|que|se|sin|su|sus|un|una|y))+$", re.I)


def _breve(texto: str) -> str:
    """Un titulo de unas palabras sacado de una frase larga, sin dejarlo en «los» o en «de»."""
    if len(texto) <= TITULO:
        return texto
    corto = _SUELTA.sub("", texto[:49].rsplit(" ", 1)[0])
    return corto if len(corto) >= 12 else texto[:TITULO]


def es_titulo(t: dict) -> bool:
    """Si el texto de la tarea es solo su proyecto («ID-0160 Loteo Norte»), y lo que hay que hacer esta en la nota."""
    texto, suyo = agenda._plano(t["texto"]), agenda._plano(t["proyecto"])
    if not t["nota"] or not suyo or not texto.endswith(suyo):
        return False
    delante = texto[:-len(suyo)].split()
    return len(delante) <= 2 and (not delante or any(c.isdigit() for c in delante[-1]))


def que(t: dict) -> str:
    """Lo que hay que hacer, en una frase: para decirla, buscarla o ensenarla donde el proyecto ya se sabe."""
    if not es_titulo(t):
        return t["texto"]
    nota = " ".join(t["nota"].split())
    corta = nota if len(nota) <= TEXTO else nota[:TEXTO].rsplit(" ", 1)[0] + "…"
    return corta.rstrip(" .")


def _ordena(t: dict, mano: bool = False) -> None:
    """El titulo de una tarea es corto y su desglose va en la nota: con un proyecto que tiene ID, el titulo es el ID y
    el nombre del proyecto; si no, unas palabras. Con `mano` lo ha escrito la persona: si ya puso el ID, es su titulo."""
    from . import proyectos                       # `proyectos` ya usa este modulo
    titulo, codigo = proyectos.con_id(t["proyecto"])
    dicho, nota = t["texto"], t["nota"]
    if codigo and agenda._plano(t["proyecto"]) == agenda._plano(codigo):      # dicho por su ID: queda con su nombre
        t["proyecto"] = proyectos.canonico(t["proyecto"], False)
    if titulo:
        if agenda._plano(dicho) == agenda._plano(titulo) or mano and agenda._plano(codigo) in agenda._plano(dicho):
            return
        if dicho.lower().startswith(codigo.lower()):
            dicho = dicho[len(codigo):].lstrip(" :·,.–—-")
            dicho = dicho[:1].upper() + dicho[1:]
    elif mano or (titulo := _breve(dicho)) == dicho:
        return
    sabidas = set(re.findall(r"\w+", agenda._plano(nota)))
    if dicho and not set(re.findall(r"\w+", agenda._plano(dicho))) <= sabidas:
        nota = dicho + ("" if not nota else ("" if dicho[-1] in ".!?…:" else ".") + "\n" + nota)
    t["texto"], t["nota"] = titulo, agenda._texto(nota, NOTA, lineas=True)


def ordena_viejas() -> int:
    """Una sola vez: las pendientes apuntadas antes de esta regla, con un proyecto con ID y sin nota, pasan a tenerla.
    No se pierde nada: lo que decian queda en su nota. Devuelve cuantas."""
    if not lugar.existe(lugar.TAREAS):
        return 0
    with CERROJO:
        todo = _todo()
        if todo["con_titulo"]:
            return 0
        cambian = 0
        for t in todo["tareas"]:
            if t["proyecto"] and not t["hecha"] and not t["nota"]:
                antes = t["texto"]
                _ordena(t, mano=True)
                cambian += t["texto"] != antes
        todo["con_titulo"] = True
        _guarda(todo)
    return cambian


def describe(t: dict, hoy: dt.date | None = None, nota: bool = True) -> str:
    hoy, solo_proyecto = hoy or dt.date.today(), es_titulo(t)
    partes = [f"n.º {t['id']}: {t['texto']}" + (f" — {que(t)}" if solo_proyecto and nota else "")]
    if t["hecha"]:
        partes.append("hecha")
    elif t["para"]:
        partes.append(_plazo(t["para"], hoy) + (f" a las {t['hora']}" if t["hora"] else ""))
    if t["prioridad"] and not t["hecha"]:
        partes.append("prioridad " + t["prioridad"])
    if t["aviso"] and not t["avisada"] and not t["hecha"]:
        partes.append("recordatorio " + _momento(dt.datetime.fromisoformat(t["aviso"]), hoy)
                      + (f", diciendo «{t['mensaje']}»" if t["mensaje"] else ""))
    if t["repite"]:
        partes.append(REPITE[t["repite"]])
    if t["personal"]:
        partes.append("personal")
    if t["proyecto"] and not solo_proyecto:
        partes.append(f"proyecto «{t['proyecto']}»")
    if t["movidas"]:
        partes.append(agenda.veces(len(t["movidas"])))
    return " · ".join(partes)


def _orden(t: dict, hoy: dt.date | None = None):
    """Lo vencido y lo de hoy; luego lo de prioridad alta, tenga fecha o no; luego lo que tiene fecha, de
    la mas cercana a la mas lejana; y al final lo demas, por orden de llegada."""
    hoy = (hoy or dt.date.today()).isoformat()
    grupo = (0 if t["para"] and t["para"] <= hoy else 1 if t["prioridad"] == "alta" else 2 if t["para"] else 3)
    return grupo, t["para"] or "9", PESO[t["prioridad"]], t["hora"] or "99", t["id"]


def _por_orden(lista, hoy: dt.date) -> list:
    return sorted(lista, key=lambda t: _orden(t, hoy))


def _halla(todo: dict, numero=None, busca=None) -> dict:
    """Una tarea por su numero o, si no se sabe, por unas palabras de su texto (tiene que ser una sola)."""
    if numero not in (None, ""):
        try:
            n = int(str(numero).strip().lstrip("#"))
        except (TypeError, ValueError) as exc:
            raise Fallo("El número de la tarea no vale: sale al mirar las tareas.", "TAREA_NUMERO", 400) from exc
        for t in todo["tareas"]:
            if t["id"] == n:
                return t
        raise Fallo(f"No hay ninguna tarea con el número {n}. Mira las tareas para ver las que hay.", "TAREA_NADA", 404)
    palabras = agenda._plano(busca).split()
    if not palabras:
        raise Fallo("Hace falta el número de la tarea, o unas palabras de lo que dice.", "TAREA_NUMERO", 400)
    dicen = lambda *campos: [t for t in todo["tareas"] if all(p in agenda._plano(" ".join(t[c] for c in campos)) for p in palabras)]      # noqa: E731
    son = dicen("texto", "proyecto") or dicen("texto", "proyecto", "nota")
    pendientes = [t for t in son if not t["hecha"]]
    son = pendientes or son                       # si hay una pendiente que encaja, es esa y no una ya hecha
    if len(son) == 1:
        return son[0]
    if not son:
        raise Fallo(f"Ninguna tarea dice «{str(busca).strip()[:40]}». Mira las tareas para ver las que hay.",
                    "TAREA_NADA", 404)
    raise Fallo("Hay varias tareas que encajan: " + "; ".join(describe(t) for t in sorted(son, key=_orden)[:6])
                + ". Di cuál por su número.", "TAREA_VARIAS", 409)


# ───── Lo que hace LIV ─────────────────────────────────────────────────
def una(numero: int) -> dict | None:
    """Una tarea por su numero, tal como esta, o None si ya no esta."""
    return next((t for t in _todo()["tareas"] if t["id"] == numero), None)


def pon(texto, para=None, proyecto=None, ahora: dt.datetime | None = None, mano: bool = False, chat: str = "", **suyo) -> str:
    """Apuntar una tarea y decirlo."""
    return apunta(texto, para, proyecto, ahora, mano, chat=chat, **suyo)[0]


def apunta(texto, para=None, proyecto=None, ahora: dt.datetime | None = None, mano: bool = False, origen: dict | None = None, chat: str = "", **suyo) -> tuple[str, dict, dict]:
    """Apuntar una tarea. En `suyo`: hora, aviso, mensaje, prioridad, repite y nota. Con hora y sin decir nada del
    recordatorio, avisa a su hora. `mano`: la ha escrito la persona en la ventana. `origen`: de que punto de que acta sale;
    si la de ese punto ya esta, es esa, diga lo que diga. Devuelve lo que se dice, la tarea, y como se pedia."""
    ahora = ahora or dt.datetime.now()
    dicho = agenda._texto(texto, TEXTO)
    if not dicho:
        raise Fallo("La tarea no dice nada.", "TAREA_VACIA", 400)
    nueva = {"id": 0, "texto": dicho, "para": "", "hora": "", "aviso": "", "avisada": False, "mensaje": "",
             "prioridad": "", "repite": "", "dia": 0, "sigue": 0, "nota": "", "proyecto": agenda._texto(proyecto, PROYECTO), "personal": False, "origen": _origen(origen), "hecha": False,
             "creada": time.time(), "acabada": None, "chat": agenda._chat(chat), "movidas": []}
    _aplica(nueva, ahora, para=para if para not in (None, "") else None, **suyo)
    _ordena(nueva, mano)
    with CERROJO:
        todo = _todo()
        suya = next((t for t in todo["tareas"] if t["origen"] and nueva["origen"] and t["origen"]["punto"] == nueva["origen"]["punto"]), None)
        if suya is not None:
            return "Esa tarea ya estaba apuntada: " + describe(suya, ahora.date()) + ".", dict(suya), nueva
        if sum(1 for t in todo["tareas"] if not t["hecha"]) >= TOPE:
            raise Fallo(f"Hay {TOPE} tareas pendientes: antes de apuntar otra hay que acabar o borrar alguna.",
                        "TAREAS_LLENO", 409)
        # La misma es la que dice lo mismo, del mismo proyecto y para el mismo dia y hora: «llamar a Luis» puede tocar dos
        # veces, y «enviar planos» de dos proyectos son dos tareas.
        # Y dos con el titulo de su proyecto son la misma si tambien lo es su nota.
        igual = next((t for t in todo["tareas"] if not t["hecha"] and agenda._plano(t["texto"]) == agenda._plano(nueva["texto"])
                      and agenda._plano(t["proyecto"]) == agenda._plano(nueva["proyecto"])
                      and (not es_titulo(nueva) or agenda._plano(t["nota"]) == agenda._plano(nueva["nota"]))
                      and (not nueva["para"] or (t["para"], t["hora"]) == (nueva["para"], nueva["hora"]))), None)
        if igual is not None:
            vista.dia(igual["para"])
            return "Esa tarea ya estaba apuntada: " + describe(igual, ahora.date()) + ".", dict(igual), nueva
        nueva["id"] = todo["siguiente"]
        todo["tareas"].append(nueva)
        todo["siguiente"] += 1
        _guarda(todo)
    vista.dia(nueva["para"])
    return "Tarea apuntada, " + describe(nueva, ahora.date()) + ".", dict(nueva), nueva


def cambia(numero=None, busca=None, texto=None, para=None, proyecto=None, hecha=None,
           ahora: dt.datetime | None = None, mano: bool = False, **suyo) -> str:
    """Cambiar una tarea: lo que no se dice (None) se queda como estaba. Con `hecha`, darla por hecha o no.
    Una que se repite, al hacerla, deja apuntada la siguiente; al deshacerlo, se quita."""
    ahora = ahora or dt.datetime.now()
    nueva = None
    with CERROJO:
        todo = _todo()
        t = _halla(todo, numero, busca)
        if texto is not None:
            dicho = agenda._texto(texto, TEXTO)
            if not dicho:
                raise Fallo("La tarea no puede quedarse sin texto.", "TAREA_VACIA", 400)
        if not mano and es_titulo(t):              # lo que decia estaba en la nota: es lo que se cambia, o lo que se lleva a otro proyecto
            if texto is not None and agenda._plano(dicho) != agenda._plano(t["texto"]):
                t["nota"] = "" if suyo.get("nota") is None else t["nota"]
            elif proyecto is not None:
                t["texto"] = _breve(que(t))
        if texto is not None:
            t["texto"] = dicho
        _aplica(t, ahora, para=para, **suyo)
        if proyecto is not None:
            t["proyecto"] = agenda._texto(proyecto, PROYECTO)
        if not mano and (texto is not None or proyecto is not None):
            _ordena(t)
        if hecha is not None and bool(hecha) != t["hecha"]:
            t["hecha"] = bool(hecha)
            t["acabada"] = time.time() if t["hecha"] else None
            if t["hecha"] and t["repite"]:
                dia = _siguiente(t, ahora.date())
                nueva = dict(t, id=todo["siguiente"], para=dia, origen=None, hecha=False, acabada=None, creada=time.time(), avisada=False, era="", movidas=[],
                             aviso=_mueve(t["era"] or t["aviso"], (t["para"], t["hora"]), (dia, t["hora"])) if t["aviso"] else "")
                todo["tareas"].append(nueva)
                todo["siguiente"] += 1
                t["sigue"], t["repite"] = nueva["id"], ""
            elif not t["hecha"] and t["sigue"]:
                otra = next((o for o in todo["tareas"] if o["id"] == t["sigue"] and not o["hecha"]), None)
                if otra is not None:                   # se deshace: vuelve a repetirse esta, y la siguiente sobra
                    t["repite"], t["dia"] = otra["repite"], otra["dia"]
                    todo["tareas"].remove(otra)
                t["sigue"] = 0
        _guarda(todo)
        quedan = sum(1 for o in todo["tareas"] if not o["hecha"])
    if hecha is not None and bool(hecha):
        vuelve = f" La siguiente, {_plazo(nueva['para'], ahora.date())}." if nueva else ""
        return (f"Hecha, {describe(t, ahora.date())}." + vuelve
                + (f" Quedan {quedan} pendientes." if quedan != 1 else " Queda 1 pendiente."))
    vista.dia(t["para"])
    return "Cambiada, " + describe(t, ahora.date()) + "."


def aplaza(numero: int, minutos: int, ahora: dt.datetime | None = None) -> None:
    """Que su recordatorio suene otra vez dentro de un rato. La tarea no se mueve, y si se repite, la siguiente avisa a la hora de siempre."""
    ahora = ahora or dt.datetime.now()
    with CERROJO:
        todo = _todo()
        t = _halla(todo, numero, None)
        t["era"] = t["era"] or t["aviso"]
        t["aviso"], t["avisada"] = (ahora + dt.timedelta(minutes=minutos, seconds=59, microseconds=999999)).isoformat(timespec="minutes"), False
        _guarda(todo)


def pospon(numero=None, busca=None, minutos: int | None = None, para=None, hora=None, ahora: dt.datetime | None = None) -> str:
    """Dejarla para mas tarde: un rato, o el dia y la hora que se digan. Se mueve con su recordatorio, y queda contado que se postergó."""
    ahora = ahora or dt.datetime.now()
    with CERROJO:
        todo = _todo()
        t = _halla(todo, numero, busca)
        if t["hecha"]:
            raise Fallo("Esa tarea ya está hecha.", "TAREA_HECHA", 409)
        de = t["para"] + ("T" + t["hora"] if t["hora"] else "")
        if minutos is not None:
            if not t["hora"]:
                raise Fallo("Esa no tiene hora: dime para qué día la dejo.", "TAREA_POSTERGAR", 400)
            nuevo = agenda.mas_tarde(dt.datetime.fromisoformat(de), minutos, ahora)
            para, hora = nuevo.date().isoformat(), f"{nuevo:%H:%M}"
        elif para in (None, "") and hora in (None, ""):
            raise Fallo("Falta decir para cuándo la dejo.", "TAREA_POSTERGAR", 400)
        dia = agenda._dia(para, ahora.date()) if para not in (None, "") else dt.date.fromisoformat(t["para"] or ahora.date().isoformat())
        suya = agenda._hora(hora) if hora not in (None, "") else t["hora"]
        if dt.datetime.combine(dia, dt.time.fromisoformat(suya)) <= ahora if suya else dia < ahora.date():
            raise Fallo("Ese momento ya ha pasado. Di uno de más adelante.", "TAREA_POSTERGAR", 409)
        _aplica(t, ahora, para=dia.isoformat(), hora=suya)
        if t["hora"] and not t["aviso"]:
            t["aviso"], t["avisada"] = f"{t['para']}T{t['hora']}", False
        t["movidas"] = [*t["movidas"], {"de": de or ahora.date().isoformat(), "a": t["para"] + ("T" + t["hora"] if t["hora"] else ""), "t": time.time()}][-agenda.MOVIDAS:]
        _guarda(todo)
    vista.dia(t["para"])
    return "Postergada, " + describe(t, ahora.date()) + "."


def quita(numero=None, busca=None) -> str:
    with CERROJO:
        todo = _todo()
        t = _halla(todo, numero, busca)
        todo["tareas"].remove(t)
        _guarda(todo)
    return f"Borrada la tarea n.º {t['id']}: {t['texto']}."


def renombra_proyecto(antes, despues) -> int:
    """Las tareas que decian un proyecto pasan a decir su nombre nuevo. Devuelve cuantas eran."""
    viejo, nuevo = agenda._plano(antes), agenda._texto(despues, PROYECTO)
    if not viejo or not nuevo:
        return 0
    with CERROJO:
        todo = _todo()
        suyas = [t for t in todo["tareas"] if agenda._plano(t["proyecto"]) == viejo]
        for t in suyas:
            if es_titulo(t):                       # su titulo es el del proyecto: cambia con el
                t["texto"] = agenda._texto(t["texto"][:-len(t["proyecto"])] + nuevo, TEXTO)
            t["proyecto"] = nuevo
        if suyas:
            _guarda(todo)
    return len(suyas)


def mira(proyecto=None, hechas=None, ahora: dt.datetime | None = None) -> str:
    """Las tareas pendientes, para decirlas: primero lo vencido y lo que tiene fecha. Con `hechas`,
    tambien las ultimas que se acabaron."""
    hoy = (ahora or dt.datetime.now()).date()
    filtro = agenda._plano(proyecto)
    todas = [t for t in _todo()["tareas"] if not filtro or filtro in agenda._plano(t["proyecto"])]
    pendientes = _por_orden((t for t in todas if not t["hecha"]), hoy)
    de = f" del proyecto «{str(proyecto).strip()[:PROYECTO]}»" if filtro else ""
    lineas = []
    if not pendientes:
        lineas.append(f"No hay tareas pendientes{de}.")
    else:
        vencidas = sum(1 for t in pendientes if t["para"] and t["para"] < hoy.isoformat())
        cabeza = f"{len(pendientes)} tarea{'s' if len(pendientes) != 1 else ''} pendiente{'s' if len(pendientes) != 1 else ''}{de}"
        lineas.append(cabeza + (f", {vencidas} vencida{'s' if vencidas != 1 else ''}" if vencidas else "")
                      + f" (hoy es {agenda.fecha_larga(hoy)}):")
        lineas += ["- " + describe(t, hoy, nota=False) + (f"\n  Nota: {' '.join(t['nota'].split())}" if t["nota"] else "")
                   for t in pendientes[:LISTA]]
        if len(pendientes) > LISTA:
            lineas.append(f"… y {len(pendientes) - LISTA} más.")
    if hechas:
        ultimas = sorted((t for t in todas if t["hecha"]), key=lambda t: t["acabada"] or 0, reverse=True)[:10]
        lineas.append("Últimas hechas:" if ultimas else "No hay tareas hechas guardadas.")
        lineas += ["- " + describe(t, hoy) for t in ultimas]
    return "\n".join(lineas)


# ───── Lo que ensena la ventana ──────────────────────────────────────────
def _vista(t: dict, hoy: dt.date) -> dict:
    dias = (dt.date.fromisoformat(t["para"]) - hoy).days if t["para"] else None
    aviso, salta = t["aviso"] if not t["avisada"] and not t["hecha"] else "", ""
    if aviso:                                          # si es el mismo dia de la tarea, basta con la hora
        salta = (aviso[11:] if aviso[:10] == t["para"] else _corto(aviso[:10], hoy) + " " + aviso[11:])
    return {"n": t["id"], "texto": t["texto"], "para": t["para"], "hora": t["hora"], "dias": dias,
            "plazo": (_corto(t["para"], hoy) + " " + t["hora"]).strip(), "prioridad": t["prioridad"], "personal": t["personal"], "aviso": aviso,
            "salta": salta, "mensaje": t["mensaje"] if aviso else "", "repite": t["repite"], "cada": REPITE.get(t["repite"], ""), "nota": t["nota"],
            "proyecto": t["proyecto"], "hecha": t["hecha"], "que": que(t), "titulo": es_titulo(t), "movida": len(t["movidas"]),
            "dicho": describe(t, hoy, nota=False) + ("\n" + t["nota"] if t["nota"] else "")}


def vista_de(numero: int) -> dict | None:
    """Una, como la ensena la ventana, si sigue pendiente."""
    t = una(numero)
    return _vista(t, dt.date.today()) if t and not t["hecha"] else None


def vistas(ahora: dt.datetime | None = None) -> dict:
    """Para la tarjeta de la ventana: las pendientes (lo mas urgente primero), las hechas hoy, y las cuentas."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    todas = _todo()["tareas"]
    pendientes = _por_orden((t for t in todas if not t["hecha"]), hoy)
    desde = dt.datetime.combine(hoy, dt.time()).timestamp()
    recien = sorted((t for t in todas if t["hecha"] and (t["acabada"] or 0) >= desde),
                    key=lambda t: t["acabada"] or 0, reverse=True)
    return {"pendientes": [_vista(t, hoy) for t in pendientes[:A_LA_VISTA]],
            "hechas": [_vista(t, hoy) for t in recien[:RECIEN]],
            "total": len(pendientes),
            "vencidas": sum(1 for t in pendientes if t["para"] and t["para"] < hoy.isoformat()),
            "hoy": sum(1 for t in pendientes if t["para"] == hoy.isoformat()),
            "hechas_hoy": len(recien)}


def del_mes(anio=None, mes=None, ahora: dt.datetime | None = None) -> dict:
    """Las tareas pendientes que vencen en un mes, por dia: lo que el calendario de la ventana ensena
    junto a las citas. Un mes que no vale es el de hoy, como en la agenda."""
    hoy = (ahora or dt.datetime.now()).date()
    try:
        primero = dt.date(int(anio), int(mes), 1)
    except (TypeError, ValueError):
        primero = hoy.replace(day=1)
    clave = primero.isoformat()[:7]
    dias: dict[str, list] = {}
    for t in sorted((t for t in _todo()["tareas"] if not t["hecha"] and t["para"][:7] == clave),
                    key=lambda t: (t["para"], t["hora"] or "99", PESO[t["prioridad"]], t["id"])):
        dias.setdefault(t["para"], []).append(_vista(t, hoy))
    return dias


def su_dia(t: dict) -> str:
    """El dia en que se ensena: el suyo, o en una hecha que no lo tenia, el que se hizo."""
    return t["para"] or (dt.datetime.fromtimestamp(t["acabada"]).date().isoformat() if t["hecha"] and t["acabada"] else "")


def pasada(t: dict, ahora: dt.datetime) -> bool:
    """Si ya se le paso el dia, o la hora."""
    return bool(t["para"]) and (t["para"] < ahora.date().isoformat() or bool(t["hora"]) and f"{t['para']}T{t['hora']}" <= ahora.isoformat(timespec="minutes"))


def entre(desde: str, hasta: str, ahora: dt.datetime | None = None) -> dict:
    """Las de un dia a otro, los dos incluidos, con las hechas: dia -> tareas. Es la semana de la ventana."""
    ahora = ahora or dt.datetime.now()
    dias: dict[str, list] = {}
    for t in sorted((t for t in _todo()["tareas"] if desde <= su_dia(t) <= hasta), key=lambda t: (su_dia(t), t["hora"] or "99", PESO[t["prioridad"]], t["id"])):
        dias.setdefault(su_dia(t), []).append(_vista(t, ahora.date()) | {"pasada": pasada(t, ahora)})
    return dias


def recuerda(ahora: dt.datetime | None = None, deja=None) -> list[dict]:
    """Los recordatorios que ya tocan, dichos para la voz. Cada uno se da UNA vez; la tarea sigue pendiente. `deja(id, dato, clave)`:
    si se dice, solo se dan por dichos los que asegura que estan a salvo en otro sitio."""
    ahora = ahora or dt.datetime.now()
    toca = lambda t: (t["aviso"] and not t["avisada"] and not t["hecha"]        # noqa: E731
                      and dt.datetime.fromisoformat(t["aviso"]) <= ahora)
    if not lugar.existe(lugar.TAREAS):
        return []
    with CERROJO:
        todo = _todo()
        tocan = sorted((t for t in todo["tareas"] if toca(t)), key=lambda t: t["aviso"])
        out, dichas = [_recordatorio(t, ahora) for t in tocan], False
        for t, dato in zip(tocan, out):
            if deja is None or deja(f"tarea_{t['id']}_{t['aviso']}", dato, [t["id"], t["aviso"]]):
                t["avisada"] = dichas = True
        if dichas:
            _guarda(todo)
    return out


def tarde(clave, _dato: dict, _desde: dt.datetime, ahora: dt.datetime) -> dict | None:
    """Uno que no llego a decirse, dicho con la tarea como este ahora. None si ya esta hecha, no esta, o tiene otro recordatorio."""
    t = next((t for t in _todo()["tareas"] if t["id"] == clave[0]), None)
    return _recordatorio(t, ahora) if t and not t["hecha"] and t["aviso"] == clave[1] else None


def _recordatorio(t: dict, ahora: dt.datetime) -> dict:
    era = dt.datetime.fromisoformat(t["aviso"])
    plazo = _plazo(t["para"], ahora.date())
    if plazo.startswith("vencida"):
        plazo = "era para el " + _plazo(t["para"], ahora.date(), largo=True)
    plazo += f" a las {t['hora']}" if t["hora"] else ""
    # Si la persona escribio lo que quiere oir, se dice eso y nada mas.
    suyo = t["mensaje"] and t["mensaje"] + ("" if t["mensaje"][-1] in ".!?…" else ".")
    return {"tarea": t["id"], "cual": {"dia": t["para"], "hora": t["hora"], "titulo": que(t), "personal": t["personal"]}, "texto": suyo or "Recordatorio: " + que(t) + (", de " + t["texto"] if es_titulo(t) else "") + (", " + plazo if plazo else "") + "."
            + (" Es de prioridad alta." if t["prioridad"] == "alta" else ""),
            "tarde": _momento(era, ahora.date()) if (ahora - era).total_seconds() > TARDE else ""}


def en_aviso(clave, ahora: dt.datetime | None = None) -> tuple[str, str] | None:
    """Su recordatorio para leerlo en la tablet o el telefono: arriba lo que hay que hacer, debajo de que obra y cuando."""
    t, hoy = una(clave[0]), (ahora or dt.datetime.now()).date()
    if t is None:
        return None
    obra = t["texto"] if es_titulo(t) else "" if t["proyecto"] and agenda._plano(t["proyecto"]) in agenda._plano(t["texto"]) else t["proyecto"]
    cuando = _corto(t["para"], hoy) + (f" a las {t['hora']}" if t["hora"] else "")
    pie = [obra, cuando[:1].upper() + cuando[1:], "Prioridad alta" if t["prioridad"] == "alta" else ""]
    return t["mensaje"] or que(t), " · ".join(x for x in pie if x) or "Recordatorio"


_OPCIONES = ("hora", "aviso", "mensaje", "prioridad", "repite", "nota", "personal")


def _ya_sono(dato: dict) -> bool:
    """Una que se repite y cuyo recordatorio de hoy ya sono: la ficha lo ensena vacio, y guardar otra cosa no
    puede quitarselo a las siguientes."""
    t = next((t for t in _todo()["tareas"] if t["id"] == dato.get("n")), None)
    return bool(t and t["repite"] and t["avisada"] and dato.get("aviso") == "" and not dato.get("mensaje")
                and dato.get("repite") == t["repite"] and (dato.get("para"), dato.get("hora")) == (t["para"], t["hora"]))


def desde_ventana(dato: dict) -> dict:
    """Lo que se hace con un clic en la tarjeta: anadir una con sus opciones, cambiarla, marcarla hecha (o
    deshacerlo) o borrarla. No pasa por Claude. Devuelve la tarjeta como queda."""
    suyo = {k: dato[k] for k in _OPCIONES if dato.get(k) is not None}
    if dato.get("pon") is not None:
        pon(dato.get("pon"), dato.get("para"), dato.get("proyecto"), mano=True, **suyo)
    elif dato.get("texto") is not None:
        if _ya_sono(dato):
            suyo = {k: v for k, v in suyo.items() if k not in ("aviso", "mensaje")}
        cambia(dato.get("n") or "?", texto=dato["texto"], para=dato.get("para"), proyecto=dato.get("proyecto"), mano=True, **suyo)
    elif dato.get("quita"):
        quita(dato.get("n"))
    elif dato.get("hecha") is not None:
        cambia(dato.get("n"), hecha=bool(dato.get("hecha")))
    else:
        raise Fallo("No se entiende qué hacer con la tarea.", "TAREA_ORDEN", 400)
    return vistas()
