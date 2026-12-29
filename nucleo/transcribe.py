"""Pasar a texto el audio de una reunion: con el oido de este PC, o con ElevenLabs si la persona lo ha elegido.

Recibe un archivo y devuelve lo dicho. No sabe de actas ni de proyectos, y no guarda nada de la reunion.
"""
from __future__ import annotations

import json
import secrets
import urllib.error
import urllib.request
from pathlib import Path

from . import lugar, reunion, vozpro
from .errores import Fallo

PAUSA = 1.5                   # segundos de silencio que abren linea nueva en lo que transcribe ElevenLabs
LINEA = 320                   # letras a partir de las cuales una linea se corta en el siguiente punto
ESCUCHA = ("scribe_v3", "scribe_v2")          # los modelos de ElevenLabs, del mejor al de antes
PLAZO_NUBE = 1800             # segundos que se espera a ElevenLabs por una reunion larga
PARA: set = set()            # las que la persona ha mandado parar
VA: dict = {}                # n -> {"va": segundos, "de": segundos}: por donde va la transcripcion


def motores() -> dict:
    """Con que se puede transcribir en este PC, y con que se va a hacer.

    El oido de este PC se usa sin preguntar si esta: es gratis y el audio no sale. ElevenLabs
    solo si la persona lo ha elegido: el audio sale de su PC y gasta de sus creditos.
    """
    aqui, oido, donde = False, "", ""
    try:
        from sentidos import voice
        aqui = bool(voice.audio_ready())
        if aqui:
            donde = voice.chosen_device() or ""
            oido = voice.long_ear(donde or "cuda")
    except Exception:                          # noqa: BLE001 - sin oido instalado, sencillamente no esta
        aqui = False
    nube_lista = vozpro.hay_clave()
    quiere = lugar.ajustes().get("reunion_motor")
    if quiere == "elevenlabs" and nube_lista:
        elegido = "elevenlabs"
    elif aqui:
        elegido = "pc"
    else:
        elegido = ""
    return {"pc": {"listo": aqui, "oido": oido, "donde": donde}, "elevenlabs": {"listo": nube_lista},
            "elegido": elegido}


def falta_motor(con: dict) -> str:
    if con["elevenlabs"]["listo"]:
        return ("El oído de este PC no está instalado. Se puede hacer con ElevenLabs (el audio sale del PC y gasta "
                "créditos): se elige en la pestaña Reuniones.")
    return ("Hace falta el oído de este PC (se instala con ACTIVAR_AUDIO.cmd) o una clave de ElevenLabs "
            "(se pone en Ajustes, voz).")


def elige_motor(cual) -> dict:
    """Con que se transcriben las reuniones a partir de ahora. Solo lo decide la persona, en la ventana."""
    if cual not in reunion.MOTORES:
        raise Fallo("Eso no es un motor de transcripción.", "REUNION_MOTOR", 400)
    con = motores()
    if not con[cual]["listo"]:
        raise Fallo(falta_motor(con) if cual == "pc" else
                    "Para usar ElevenLabs hace falta su clave: se pone en Ajustes, voz.", "REUNION_MOTOR", 409)
    lugar.ajusta(reunion_motor=cual)
    return motores()


# ───── Con ElevenLabs ─────

def _formulario(campos: dict, ruta: Path, nombre: str):
    """Un formulario con el archivo al final, sin cargarlo entero en memoria:
    (frontera, lo que se manda, cuanto ocupa)."""
    frontera = "liv-" + secrets.token_hex(16)
    cabeza = b"".join(f'--{frontera}\r\nContent-Disposition: form-data; name="{clave}"\r\n\r\n{valor}\r\n'.encode("utf-8")
                      for clave, valor in campos.items())
    cabeza += (f'--{frontera}\r\nContent-Disposition: form-data; name="file"; filename="{nombre}"\r\n'
               "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8")
    cola = f"\r\n--{frontera}--\r\n".encode("ascii")

    def cuerpo():
        yield cabeza
        with open(ruta, "rb") as f:
            while True:
                tramo = f.read(1 << 20)
                if not tramo:
                    break
                yield tramo
        yield cola

    return frontera, cuerpo(), len(cabeza) + ruta.stat().st_size + len(cola)


def _pide_nube(ruta: Path, clave: str, modelo: str, nombres: bool, plazo: float) -> dict:
    campos = {"model_id": modelo, "diarize": "true", "tag_audio_events": "false"}
    if nombres:
        campos["infer_speaker_names"] = "true"
    frontera, cuerpo, largo = _formulario(campos, ruta, "reunion" + (ruta.suffix.lower() or ".webm"))
    peticion = urllib.request.Request(
        vozpro.BASE + "/v1/speech-to-text", data=cuerpo, method="POST",
        headers={"xi-api-key": clave, "Accept": "application/json", "User-Agent": "LIV",
                 "Content-Type": f"multipart/form-data; boundary={frontera}", "Content-Length": str(largo)})
    try:
        with urllib.request.urlopen(peticion, timeout=plazo) as respuesta:
            crudo = respuesta.read()
    except urllib.error.HTTPError as exc:
        fallo = vozpro._traduce(exc.code, exc.read() or b"")
        if fallo.code == "CLAVE_VOZ_PERMISO":
            fallo = Fallo("A tu clave de ElevenLabs le falta el permiso de voz a texto (Speech to Text). En "
                          "elevenlabs.io, en Developers, API Keys, edita la clave y dáselo, o dale acceso a todo.",
                          "CLAVE_VOZ_PERMISO", 403)
        raise fallo from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
            raise Fallo("ElevenLabs ha tardado demasiado en transcribir la reunión.", "VOZ_TARDE", 504) from None
        raise Fallo("No hay conexión con ElevenLabs. Comprueba internet.", "VOZ_SIN_RED", 503) from None
    try:
        dato = json.loads(crudo.decode("utf-8", "replace"))
    except ValueError:
        dato = None
    if not isinstance(dato, dict) or not (isinstance(dato.get("words"), list) or isinstance(dato.get("text"), str)):
        raise Fallo("ElevenLabs ha contestado algo que no entiendo al transcribir.", "VOZ_RARA", 502)
    return dato


def _marca(segundos: float) -> str:
    h, resto = divmod(max(0, int(segundos)), 3600)
    return f"[{h:02}:{resto // 60:02}:{resto % 60:02}]"


def _lineas_nube(dato: dict) -> tuple[list[str], bool]:
    """Lo que devuelve ElevenLabs, en lineas: la hora, quien habla y lo que dice."""
    nombres = dato.get("speaker_names") if isinstance(dato.get("speaker_names"), dict) else {}
    palabras = [p for p in dato.get("words") or [] if isinstance(p, dict) and p.get("type") != "audio_event"]
    if not palabras:
        entero = reunion.limpio(dato.get("text"), 10 ** 7)
        return ([f"[00:00:00] {entero}"] if entero else []), False
    orden: dict = {}
    for p in palabras:
        quien = str(p.get("speaker_id") or "")
        if quien and quien not in orden:
            orden[quien] = reunion.limpio(nombres.get(quien), 60) or f"Persona {len(orden) + 1}"
    con_voces = len(orden) > 1 or any(nombres.get(q) for q in orden)
    lineas, actual, huecos = [], None, any(p.get("type") == "spacing" for p in palabras)

    def cierra():
        dicho = " ".join(actual["texto"].split()) if actual else ""
        if dicho:
            lineas.append(f"{_marca(actual['empieza'])} " + (f"{orden[actual['quien']]}: " if con_voces and actual["quien"] else "")
                          + dicho)

    for p in palabras:
        trozo_, quien = str(p.get("text") or ""), str(p.get("speaker_id") or "")
        if p.get("type") == "spacing":
            if actual:
                actual["texto"] += " "
            continue
        try:
            empieza_, acaba = float(p.get("start") if p.get("start") is not None else -1), float(p.get("end") or 0)
        except (TypeError, ValueError):
            empieza_, acaba = -1.0, 0.0
        if empieza_ < 0:
            empieza_ = actual["fin"] if actual else 0.0
        entera = actual is not None and len(actual["texto"]) > LINEA and actual["texto"].rstrip().endswith((".", "?", "!", "…"))
        if actual is None or quien != actual["quien"] or empieza_ - actual["fin"] > PAUSA or entera:
            cierra()
            actual = {"quien": quien, "empieza": empieza_, "fin": empieza_, "texto": ""}
        actual["texto"] += (" " if actual["texto"] and not huecos else "") + trozo_
        actual["fin"] = max(actual["fin"], acaba)
    cierra()
    return lineas, con_voces


def en_la_nube(ruta: Path, dura: int) -> dict:
    """Transcribir con ElevenLabs. El audio sale de este PC: solo se llega aqui si la persona lo eligio."""
    clave = vozpro._clave()
    if not clave:
        raise Fallo("No hay clave de ElevenLabs puesta.", "VOZ_SIN_CLAVE", 409)
    antes = _creditos()
    plazo = min(PLAZO_NUBE, max(180, dura // 2 + 180)) if dura else PLAZO_NUBE
    dato, ultimo = None, None                  # el fallo del ultimo intento, por si fallan todos
    for modelo, nombres in ((ESCUCHA[0], True), (ESCUCHA[0], False), (ESCUCHA[1], False)):
        try:
            dato = _pide_nube(ruta, clave, modelo, nombres, plazo)
            break
        except Fallo as exc:
            # Un modelo o una opcion que esa cuenta no admite: se prueba sin ella. Lo demas (la
            # clave, el saldo, la red) no se arregla repitiendo.
            if exc.code not in ("VOZ_RECHAZA", "VOZ_FALTA"):
                raise
            ultimo = exc
    if dato is None:
        raise ultimo
    lineas, con_voces = _lineas_nube(dato)
    if not lineas:
        raise Fallo("No se ha oído a nadie hablar en ese audio.", "VOICE_NO_SPEECH", 422)
    despues = _creditos()
    gastado = despues - antes if antes is not None and despues is not None and despues >= antes else 0
    try:
        oida = int(float(dato.get("audio_duration_secs") or 0))
    except (TypeError, ValueError):
        oida = 0
    return {"texto": "\n".join(lineas), "oido": "ElevenLabs", "hablantes": con_voces, "creditos": gastado, "dura": oida}


def _creditos():
    try:
        return int(vozpro.consumo(fresco=True)["usados"])
    except Exception:                          # noqa: BLE001 - no saber lo gastado no impide transcribir
        return None


# ───── En este PC ─────

def en_el_pc(ruta: Path, n: int) -> dict:
    from sentidos import voice

    def avanza(que, segundo, _texto):
        va = VA.setdefault(n, {"va": 0, "de": 0})
        if que == "secs":
            va["de"] = va["de"] or segundo
        else:
            va["va"] = max(va["va"], segundo)

    hecho = voice.transcribe_long(str(ruta), on_line=avanza, stopped=lambda: n in PARA)
    donde = "gráfica" if hecho.get("device") == "cuda" else "procesador"
    return {"texto": hecho["text"], "oido": f"oído {hecho.get('ear') or 'small'} · {donde}", "hablantes": False,
            "creditos": 0, "dura": 0}
