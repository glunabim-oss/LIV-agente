"""Las maquetas de «Trabajar»: el modelo que LIV ha preparado y aun no esta en SketchUp, para verlo en su chat y girarlo.

Se dibuja con la misma geometria que se le mandaria a SketchUp, asi que se ve aunque este cerrado. Cada una lleva dentro sus
piezas: no depende de los papeles del conector, que se limpian solos, y sigue en su chat al cerrar y abrir LIV.

Ponerla es un clic de la persona y vale una vez. Antes se escribe que se va a poner: si LIV se cierra en medio, o SketchUp no
contesta, consta que puede estar puesta, y no se repite hasta que la persona diga como ha quedado.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from contextlib import contextmanager

from . import hilo, lugar, sketchup_mcp
from .errores import Fallo

ES = re.compile(r"m_[0-9a-f]{12}")
GUARDA = 6                      # las que se conservan de cada chat
MALLAS = 3                      # las ultimas geometrias hechas, para no repetir la cuenta al volver a abrirlas
AL_LADO = [1500, 0, 0]          # en una plantilla hay una persona de pie en el origen: que no caiga encima
QUIETA, YENDO, PUESTA, DUDA = "quieta", "yendo", "puesta", "duda"
CERROJO = threading.RLock()
_SUELTAS: dict[str, dict] = {}  # las que no se han podido escribir: se ven mientras LIV siga abierta
_YENDO: set[str] = set()        # las que se estan poniendo ahora mismo
_BOCETOS: dict[str, str] = {}   # de cada chat, el ultimo boceto de este turno que aun no se ha ensenado
_MALLAS: dict[str, dict] = {}


# ───── Guardarlas ─────────────────────────────────────────────────────────

def _ruta(cual: str):
    if not ES.fullmatch(str(cual or "")):
        raise Fallo("Ese modelo no lo conozco.", "MAQUETA_CUAL", 400)
    return lugar.MAQUETAS / f"{cual}.json"


def _escribe(m: dict) -> bool:
    try:
        lugar.MAQUETAS.mkdir(parents=True, exist_ok=True)
        lugar.pon(_ruta(m["id"]), json.dumps(m, ensure_ascii=False).encode("utf-8"))
    except OSError:
        _SUELTAS[m["id"]] = m
        return False
    _SUELTAS.pop(m["id"], None)
    return True


def _lee(cual: str) -> dict:
    if cual in _SUELTAS:
        return dict(_SUELTAS[cual])
    try:
        m = json.loads(lugar.insiste(_ruta(cual).read_bytes))
        if isinstance(m, dict) and m.get("id") == cual and isinstance(m.get("piezas"), list):
            return m
    except (OSError, ValueError):
        pass
    raise Fallo("Ese modelo ya no está guardado. Pídemelo otra vez.", "MAQUETA_NADA", 404)


def _todas() -> list[dict]:
    try:
        nombres = [r.stem for r in lugar.MAQUETAS.glob("m_*.json") if ES.fullmatch(r.stem)]
    except OSError:
        nombres = []
    salen = []
    for cual in {*nombres, *_SUELTAS}:
        try:
            salen.append(_lee(cual))
        except Fallo:
            continue
    return sorted(salen, key=lambda m: float(m.get("t") or 0))


def _cambia(cual: str, **cambios) -> dict:
    m = {**_lee(cual), **cambios}
    _escribe(m)
    return m


def _como(m: dict) -> str:
    """Si se quedo a medio poner y nadie la esta poniendo, no se sabe."""
    return DUDA if m["como"] == YENDO and m["id"] not in _YENDO else m["como"]


def ficha(m: dict) -> dict:
    """Lo que se ensena de ella. Las piezas no van: la geometria se pide aparte."""
    return {**{k: m.get(k) for k in ("id", "chat", "boceto", "nombre", "medidas", "aparte", "revisado", "vale", "pegas", "sustituye", "usd", "modelo", "nuevo", "abiertas")},
            "cotas": [{k: c.get(k) for k in ("que", "mm", "hay", "bien", "de")} for c in m.get("cotas") or []],
            "avisos": [a["dice"] for a in m.get("avisos") or []], "como": _como(m), "cuantas": len(m["piezas"]), "guardada": m["id"] not in _SUELTAS}


def guarda(chat: str, boceto: str, usd: float = 0.0, aparte: bool = False, **dicho) -> dict:
    """Un boceto acabado, a su chat. El mismo boceto dos veces es la misma maqueta. `aparte`: lo ha hecho la pareja de modela.py,
    y `dicho` es lo de quien lo reviso."""
    from . import programas                       # aqui, que programas importa medio LIV
    buzon = programas._buzon_su()
    suyo, resumen = sketchup_mcp._lee_boceto(boceto, buzon), sketchup_mcp.resumen(boceto, buzon)
    with CERROJO:
        suyas = [m for m in _todas() if m.get("chat") == chat]
        igual = next((m for m in suyas if m.get("boceto") == boceto), None)
        if igual:
            return ficha(igual)
        m = {"id": "m_" + uuid.uuid4().hex[:12], "t": time.time(), "chat": chat, "boceto": boceto, "nombre": resumen["nombre"],
             "medidas": str(resumen["medidas_mm"]).removesuffix(" mm"), "piezas": suyo["piezas"], "descripcion": suyo.get("descripcion") or "",
             "cotas": resumen["cotas"], "avisos": resumen["avisos"], "aparte": aparte, "revisado": False, "vale": False, "pegas": [], "sustituye": None, "usd": round(float(usd), 5), "como": QUIETA,
             "modelo": "", "nuevo": False, "abiertas": "", "cerrada": False,
             **{k: v for k, v in dicho.items() if k in ("revisado", "vale", "pegas", "sustituye")}}
        _escribe(m)
        for otra in suyas:                        # la version de antes, sin poner, deja sitio a esta
            if otra.get("boceto") in (suyo.get("de") or ()) and _como(otra) == QUIETA and not otra.get("cerrada"):
                _cambia(otra["id"], cerrada=True)
        # Las mas viejas dejan sitio; una de la que hay dudas no se quita sola.
        for vieja in [x for x in suyas if _como(x) in (QUIETA, PUESTA)][:max(0, len(suyas) + 1 - GUARDA)]:
            _borra(vieja["id"])
    return ficha(m)


def _borra(cual: str) -> None:
    _SUELTAS.pop(cual, None)
    _MALLAS.pop(cual, None)
    try:
        lugar.insiste(lambda: _ruta(cual).unlink(missing_ok=True))
    except OSError:
        pass


def lee(cual: str) -> dict:
    return ficha(_lee(cual))


def de_chat(chat: str, menos=()) -> list[dict]:
    """Las de un chat que siguen a la vista, en su orden. `menos`: las que ya se ven en una tarjeta de permiso."""
    with CERROJO:
        return [ficha(m) for m in _todas() if m.get("chat") == chat and not m.get("cerrada") and m["id"] not in menos]


def cierra(cual: str) -> None:
    """La persona la quita de delante. Con dudas de si esta puesta, sigue: antes hay que decir como quedo."""
    with CERROJO:
        if _como(_lee(cual)) in (DUDA, YENDO):
            raise Fallo("Antes dime si ha llegado a ponerse: míralo en SketchUp.", "MAQUETA_DUDA", 409)
        _cambia(cual, cerrada=True)


def deja(cual: str) -> None:
    """Ha dicho que no a ponerla: no se le vuelve a ofrecer."""
    try:
        cierra(cual)
    except Fallo:
        pass


def borra_chat(chat: str) -> None:
    with CERROJO:
        for m in _todas():
            if m.get("chat") == chat:
                _borra(m["id"])


# ───── Las que hace LIV hablando ──────────────────────────────────────────

def dibujada(salida) -> None:
    """LIV ha dibujado un boceto en este chat: el ultimo del turno es el que se ensena."""
    textos = " ".join(b.get("text", "") for b in salida if isinstance(b, dict) and b.get("type") == "text") if isinstance(salida, list) else str(salida)
    hay = re.search(r'"boceto":\s*"(b\d{1,15})"', textos)
    if hay and hilo.en():
        _BOCETOS[hilo.en()] = hay[1]


def del_turno(chat: str) -> dict | None:
    """Al acabar el turno: la maqueta de lo que ha dibujado y no ha puesto."""
    boceto = _BOCETOS.pop(chat, "")
    if not boceto:
        return None
    try:
        m = guarda(chat, boceto)
    except Fallo:
        return None
    return m if m["como"] in (QUIETA, DUDA) else None


def se_pone(boceto, sustituye=None) -> str:
    """LIV pide permiso para poner un boceto: su maqueta, para verla en la misma tarjeta. Vacio si no puede ser."""
    if not hilo.en() or not boceto:
        return ""
    try:
        m = guarda(hilo.en(), str(boceto), sustituye=sustituye)
    except Fallo:
        return ""
    _BOCETOS.pop(hilo.en(), None)                 # ya se ve ahi
    return m["id"]


def _de_boceto(boceto) -> list[dict]:
    return [m for m in _todas() if m.get("boceto") == str(boceto)]


@contextmanager
def poniendo(boceto):
    """Mientras se pone en SketchUp, lo pida quien lo pida: al salir, consta si esta, si no, o si no se sabe."""
    with CERROJO:
        suyas = {m["id"]: _como(m) for m in _de_boceto(boceto)} if boceto else {}
        mias = set(suyas) - _YENDO
        _YENDO.update(mias)
        for cual in suyas:
            _cambia(cual, como=YENDO)
    acaba = {cual: DUDA for cual in suyas}         # si se cae por otra cosa, no se sabe
    try:
        yield
        acaba = {cual: PUESTA for cual in suyas}
        _BOCETOS.pop(hilo.en(), None)
    except Fallo as exc:
        if not no_se_sabe(exc):
            acaba = {cual: QUIETA if como == YENDO else como for cual, como in suyas.items()}
        if suyas and hilo.en():
            _BOCETOS[hilo.en()] = str(boceto)      # sigue sin poner: al acabar el turno se vuelve a ver
        raise
    finally:
        with CERROJO:
            for cual, como in acaba.items():
                _cambia(cual, como=como)
            _YENDO.difference_update(mias)


def no_se_sabe(fallo: Fallo) -> bool:
    """Si con ese fallo puede haberse hecho igualmente."""
    return "Puede que lo haya" in str(fallo) or fallo.code in ("SKETCHUP_LENTO", "ENLACE_LENTO", "ENLACE_CAIDO", "ENLACE_ROTO") and "No ha llegado a hacerlo" not in str(fallo)


# ───── Verlas ─────────────────────────────────────────────────────────────

def malla(cual: str) -> dict:
    """La geometria, para girarla en la ventana."""
    with CERROJO:
        if cual not in _MALLAS:
            m = _lee(cual)
            while len(_MALLAS) >= MALLAS:
                del _MALLAS[next(iter(_MALLAS))]
            _MALLAS[cual] = sketchup_mcp.malla(m["nombre"], m["piezas"])
        return _MALLAS[cual]


def imagen(cual: str) -> bytes:
    """El dibujo plano, para una ventana que no puede con el 3D."""
    m = _lee(cual)
    return sketchup_mcp.pinta(m["nombre"], m["piezas"], ["frente", "iso", "derecha"])


# ───── Ponerlas ───────────────────────────────────────────────────────────

def pon(cual: str, otra_vez: bool = False) -> dict:
    """La persona ha pulsado «Ponerlo en SketchUp». Su clic es el permiso, y es para ese dibujo y no otro.
    `otra_vez`: habia dudas, lo ha mirado y no esta."""
    from . import abre_sketchup, llaves, programas
    with CERROJO:
        m = _lee(cual)
        como = _como(m)
        if como == YENDO:
            raise Fallo("Ya lo estoy poniendo.", "MAQUETA_YENDO", 409)
        if como == PUESTA:
            raise Fallo("Este ya está puesto. Si quieres otra copia, pídemela.", "MAQUETA_PUESTA", 409)
        if como == DUDA and not otra_vez:
            raise Fallo("Puede que ya esté puesto. Míralo en SketchUp y dime si está.", "MAQUETA_DUDA", 409)
        _YENDO.add(cual)
    try:
        try:
            if llaves.lee("sketchup").get("puesta") is not True:
                raise Fallo("", "PROGRAMA_SIN_CONECTAR", 409)
            sketchup_mcp.repon(m["boceto"], m, programas._buzon_su())
            sustituye = m.get("sustituye")
            listo = abre_sketchup.prepara(m["nombre"], bool(sustituye))
            if not _escribe({**m, "como": YENDO}):
                raise Fallo("No he podido dejar escrito en el disco que lo voy a poner, y no lo pongo sin eso. Mira si queda sitio.", "MAQUETA_DISCO", 500)
            try:
                dicho = programas.usa({"programa": "sketchup", "herramienta": "crear_equipo", "datos": {
                    "boceto": m["boceto"], "ventana": listo["proceso"], **({"sustituye": sustituye} if sustituye else {}),
                    **({"en": AL_LADO} if listo["nuevo"] else {})}})
            except Fallo as exc:
                _cambia(cual, como=DUDA if no_se_sabe(exc) else QUIETA)
                raise
        except Fallo as exc:
            if exc.code == "PROGRAMA_SIN_CONECTAR":   # lo de siempre esta escrito para el modelo; esto lo lee la persona
                raise Fallo("Falta conectar SketchUp: hazlo en «Conexiones» y vuelve a pulsar. El dibujo se queda aquí.", exc.code, 409) from None
            raise Fallo(programas._suyo(str(exc)), exc.code, 409) from None
        abiertas = re.search(r"no ha cerrado como sólido: ([^\"]{1,400}?)\. Se ven bien", str(dicho))
        return ficha(_cambia(cual, como=PUESTA, modelo=listo["modelo"], nuevo=listo["nuevo"], abiertas=abiertas[1] if abiertas else ""))
    finally:
        _YENDO.discard(cual)


def esta(cual: str) -> dict:
    """La persona lo ha mirado en SketchUp y si que esta."""
    with CERROJO:
        if _como(_lee(cual)) != DUDA:
            raise Fallo("De ese modelo no hay dudas.", "MAQUETA_CLARA", 409)
        return ficha(_cambia(cual, como=PUESTA))


def desde_ventana(dato: dict) -> dict:
    """Los botones de su tarjeta."""
    cual, hace = str(dato.get("id") or ""), dato.get("hace")
    if hace == "malla":
        return malla(cual)
    if hace == "pon":
        return pon(cual, dato.get("otra_vez") is True)
    if hace == "esta":
        return esta(cual)
    if hace == "cierra":
        cierra(cual)
        return {}
    if hace == "lee":
        return lee(cual)
    raise Fallo("Con un modelo no se puede hacer eso.", "MAQUETA_HACE", 400)
