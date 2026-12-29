"""Una reunion: lo que se guarda de cada una, donde esta su audio y su texto, y como se dice.

Aqui no se graba, ni se transcribe, ni se redacta, ni se aprueba nada: de eso saben otros, y todos leen y guardan por aqui.
El cerrojo es de todos: quien lee para cambiar lo tiene cogido hasta que guarda.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
from pathlib import Path

from . import agenda, archivos, lugar, proyectos, tareas
from .errores import Fallo

CERROJO = threading.RLock()
TITULO = 80
ESTADOS = {"grabando": "grabando", "subiendo": "trayendo el audio", "grabada": "sin pasar a texto",
           "cola": "en cola", "transcribiendo": "pasándola a texto", "transcrita": "sin acta",
           "redactando": "escribiendo el acta", "lista": "con acta"}
MOTORES = {"pc": "este PC", "elevenlabs": "ElevenLabs"}
SUENAN = {".webm": "audio/webm", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".m4a": "audio/mp4",
          ".mp4": "video/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".aac": "audio/aac",
          ".flac": "audio/flac", ".wma": "audio/x-ms-wma", ".mov": "video/quicktime",
          ".mkv": "video/x-matroska", ".3gp": "video/3gpp", ".amr": "audio/amr", ".aiff": "audio/aiff"}
ULTIMA = {"n": None, "vez": 0}   # la ultima que LIV miro o toco: la ventana la ensena elegida


def limpio(texto, tope: int) -> str:
    return " ".join(str(texto or "").split())[:tope]


def _segundo(marca) -> int:
    """El segundo de una marca hh:mm:ss (o ya en segundos); -1 si no la hay."""
    if isinstance(marca, int) and not isinstance(marca, bool):
        return marca if marca >= 0 else -1
    m = re.fullmatch(r"\[?(\d{1,2}):(\d\d):(\d\d)\]?", str(marca or "").strip())
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) if m else -1


def acta_sana(dato: dict) -> dict:
    lista = lambda clave: dato.get(clave) if isinstance(dato.get(clave), list) else []   # noqa: E731
    pendientes = []
    for p in lista("pendientes")[:40]:
        if isinstance(p, str):
            p = {"que": p}
        if not isinstance(p, dict) or not limpio(p.get("que"), tareas.TEXTO):
            continue
        cuando = limpio(p.get("cuando"), 10)
        try:
            dt.date.fromisoformat(cuando)
        except ValueError:
            cuando = ""
        pendientes.append({"que": limpio(p.get("que"), tareas.TEXTO - 70), "quien": limpio(p.get("quien"), 60),
                           "cuando": cuando, "tarea": bool(p.get("tarea")), "minuto": _segundo(p.get("minuto"))})
    acuerdos, minutos, sabidos = [], [], dato.get("minutos") if isinstance(dato.get("minutos"), list) else []
    for i, a in enumerate(lista("acuerdos")[:40]):
        dicho = limpio(a.get("acuerdo") if isinstance(a, dict) else a, 400)
        if dicho:
            acuerdos.append(dicho)
            minutos.append(_segundo(a.get("minuto") if isinstance(a, dict) else sabidos[i] if i < len(sabidos) else -1))
    temas = [{"tema": limpio(t.get("tema"), 120), "dicho": limpio(t.get("dicho"), 900)}
             for t in lista("temas")[:25] if isinstance(t, dict) and limpio(t.get("tema"), 120)]
    return {"resumen": limpio(dato.get("resumen"), 1800),
            "asistentes": [a for a in (limpio(x, 80) for x in lista("asistentes")[:40]) if a],
            "temas": temas, "acuerdos": acuerdos, "minutos": minutos,
            "pendientes": pendientes, "dudas": [d for d in (limpio(x, 300) for x in lista("dudas")[:15]) if d]}


def saneada(r) -> dict | None:
    if not isinstance(r, dict) or isinstance(r.get("id"), bool) or not isinstance(r.get("id"), int):
        return None
    acta = r.get("acta")
    hechas = r.get("hechas") if isinstance(r.get("hechas"), dict) else {}
    gasto = r.get("gasto") if isinstance(r.get("gasto"), dict) else {}
    try:
        cuando, dura = float(r.get("cuando") or 0), max(0, int(r.get("dura") or 0))
        proyecto, pesa = int(r.get("proyecto") or 0), max(0, int(r.get("bytes") or 0))
        usd, creditos = float(gasto.get("usd") or 0), max(0, int(gasto.get("creditos") or 0))
    except (TypeError, ValueError):
        return None
    estado = r.get("estado") if r.get("estado") in ESTADOS else "grabada"
    return {"id": r["id"], "titulo": limpio(r.get("titulo"), TITULO) or "Reunión", "cuando": cuando, "dura": dura,
            "proyecto": proyecto, "origen": "archivo" if r.get("origen") == "archivo" else "grabada",
            "audio": Path(str(r.get("audio") or "")).name, "ruta": str(r.get("ruta") or "")[:600], "bytes": pesa,
            "estado": estado, "motor": r.get("motor") if r.get("motor") in MOTORES else "",
            "oido": limpio(r.get("oido"), 60), "texto": bool(r.get("texto")), "hablantes": bool(r.get("hablantes")),
            "cortada": bool(r.get("cortada")), "a_medias": bool(r.get("a_medias")), "a_mano": bool(r.get("a_mano")),
            "acta": acta_sana(acta) if isinstance(acta, dict) else None, "aprobada": bool(r.get("aprobada")) and isinstance(acta, dict), "fallo": limpio(r.get("fallo"), 400),
            "gasto": {"usd": round(usd, 5), "creditos": creditos},
            "hechas": {"bitacora": bool(hechas.get("bitacora")), "word": str(hechas.get("word") or "")[:600]},
            "creado": float(r.get("creado") or cuando or 0)}


def lee() -> dict:
    got = lugar.lee(lugar.REUNIONES, {})
    got = got if isinstance(got, dict) else {}
    lista, vistos = [], set()
    for r in got.get("reuniones") if isinstance(got.get("reuniones"), list) else []:
        sana = saneada(r)
        if sana and sana["id"] not in vistos:
            vistos.add(sana["id"])
            lista.append(sana)
    siguiente = got.get("siguiente") if isinstance(got.get("siguiente"), int) else 1
    return {"siguiente": lugar.numero(max([siguiente] + [r["id"] + 1 for r in lista])), "reuniones": lista}


def guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.REUNIONES, todo)
    except OSError as exc:
        raise Fallo(f"No se han podido guardar las reuniones ({type(exc).__name__}).", "REUNION_DISCO", 502) from exc


def una(todo: dict, n: int) -> dict:
    for r in todo["reuniones"]:
        if r["id"] == n:
            return r
    raise Fallo("Esa reunión ya no está.", "REUNION_NADA", 404)


def cambia(n: int, **campos) -> dict:
    """Cambiar unos campos de una reunion y guardarlo. Devuelve como queda."""
    with CERROJO:
        todo = lee()
        r = una(todo, n)
        r.update(campos)
        guarda(todo)
        return dict(r)


def solo_numero(n) -> int:
    """Desde la ventana una reunion se dice por su numero y nada mas: un clic no adivina titulos."""
    if isinstance(n, bool) or not isinstance(n, (int, str)):
        raise Fallo("Falta decir qué reunión.", "REUNION_CUAL", 400)
    try:
        return int(n)
    except ValueError:
        raise Fallo("Falta decir qué reunión.", "REUNION_CUAL", 400) from None


def halla(todo: dict, cual) -> dict:
    """Una reunion por su numero o por unas palabras de su titulo (tiene que ser una sola).
    Sin decir cual, la ultima."""
    lista = todo["reuniones"]
    if not lista:
        raise Fallo("No hay ninguna reunión guardada.", "REUNION_NADA", 404)
    if cual in (None, ""):
        return max(lista, key=lambda r: (r["cuando"], r["id"]))
    if isinstance(cual, int) and not isinstance(cual, bool) or re.fullmatch(r"\s*\d{1,6}\s*", str(cual)):
        return una(todo, int(cual))
    quiere = [w for w in re.findall(r"[a-z0-9]+", agenda._plano(cual)) if w not in ("la", "el", "de", "del", "reunion")]
    son = [r for r in lista if quiere and all(w in agenda._plano(r["titulo"] + " " + nombre_proyecto(r)) for w in quiere)]
    if not son:
        raise Fallo(f"No encuentro ninguna reunión con «{limpio(cual, 60)}».", "REUNION_NADA", 404)
    if len(son) > 1:
        nuevas = sorted(son, key=lambda r: r["cuando"], reverse=True)[:5]
        raise Fallo("Hay varias que encajan: " + "; ".join(f"n.º {r['id']} «{r['titulo']}» ({dia_corto(r)})" for r in nuevas)
                    + ". Di cuál por su número.", "REUNION_VARIAS", 409)
    return son[0]


def toca(n: int) -> None:
    """LIV acaba de mirar o tocar esta: la ventana la ensena."""
    ULTIMA["n"] = n
    ULTIMA["vez"] += 1


# ───── Sus archivos ─────

def sala_de_audio() -> Path:
    try:
        lugar.SALA.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Fallo(f"No se puede guardar el audio en este PC ({type(exc).__name__}).", "REUNION_DISCO", 502) from exc
    return lugar.SALA


def su_audio(r: dict) -> Path | None:
    """Donde esta el audio de una reunion, si sigue estando."""
    if r["audio"]:
        ruta = lugar.SALA / r["audio"]
    elif r["ruta"]:
        try:
            ruta = archivos._dentro(Path(r["ruta"]))
        except Fallo:
            return None
    else:
        return None
    try:
        return ruta if ruta.is_file() else None
    except OSError:
        return None


def su_texto(n: int) -> Path:
    return lugar.SALA / f"r{n}.txt"


def texto(n: int) -> str:
    """Lo que se dijo, tal como quedo transcrito."""
    try:
        return su_texto(n).read_text(encoding="utf-8")
    except OSError:
        return ""


def borra_archivos(r: dict, solo_audio: bool = False) -> None:
    """Lo que LIV guardo de esa reunion. Un audio que se leyo donde estaba (no se copio) no se toca."""
    for ruta in ([lugar.SALA / r["audio"]] if r["audio"] else []) + ([] if solo_audio else [su_texto(r["id"])]):
        try:
            ruta.unlink()
        except OSError:
            pass


# ───── Como se dice ─────

def momento(r: dict) -> dt.datetime:
    return dt.datetime.fromtimestamp(r["cuando"])


def dia_corto(r: dict, hoy: dt.date | None = None) -> str:
    m, hoy = momento(r), hoy or dt.date.today()
    dia = f"{agenda.DIAS[m.weekday()][:3]} {m.day} {agenda.MESES[m.month - 1][:3]}"
    return dia + (f" {m.year}" if m.year != hoy.year else "") + f" · {m:%H:%M}"


def dia_largo(r: dict) -> str:
    m = momento(r)
    return f"{agenda.fecha_larga(m.date())}, {m:%H:%M}"


def cuanto_dura(segundos: int) -> str:
    if segundos <= 0:
        return ""
    if segundos < 90:
        return f"{segundos} s"
    minutos = round(segundos / 60)
    return f"{minutos} min" if minutos < 60 else f"{minutos // 60} h {minutos % 60:02d} min"


def cuanto_pesa(pesa: int) -> str:
    return f"{pesa / 1048576:.0f} MB" if pesa >= 1048576 else f"{max(1, round(pesa / 1024))} KB"


# ───── De que proyecto es ─────

def su_proyecto(r: dict) -> dict | None:
    if not r["proyecto"]:
        return None
    return next((p for p in proyectos._todo()["proyectos"] if p["id"] == r["proyecto"]), None)


def nombre_proyecto(r: dict) -> str:
    p = su_proyecto(r)
    return p["nombre"] if p else ""


def que_obra(r: dict) -> str:
    """Que proyecto es, aunque le cambien el nombre: lo que se aprueba va atado a el."""
    p = su_proyecto(r)
    return f"{p['id']}:{p['creado']}" if p else ""


def cual_proyecto(dicho, estricto: bool) -> int:
    """El numero del proyecto que se dice. Desde la ventana, por su numero; LIV, tambien por su nombre."""
    if dicho in (None, "", 0, "0"):
        return 0
    todo = proyectos._todo()
    if estricto:
        n = proyectos._solo_numero(dicho)
        return n if any(p["id"] == n for p in todo["proyectos"]) else 0
    return proyectos._halla(todo, dicho)["id"]
