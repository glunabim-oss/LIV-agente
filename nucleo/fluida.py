"""La conversacion fluida: hablarle a LIV sin esperar turnos y poder cortarla.

Quien piensa y quien hace es siempre Claude, con el turno de siempre de LIV
(agente.py): las mismas herramientas, los mismos permisos, el mismo diario.
ElevenLabs pone solo los sentidos:
  - el oido, en directo: la ventana le manda el microfono y recibe lo que se va
    entendiendo (Scribe). Aqui se pide el pase de un solo uso; la clave no sale
    de este servidor.
  - la voz: cada frase de Claude, como en los demas modos (vozpro.py).

Antes la llevaba un agente de ElevenLabs, con su propio modelo decidiendo y
pidiendo las herramientas. Se quito a proposito: contestaba otro distinto del
que hace las cosas.

Referencia oficial (elevenlabs.io/docs):
  POST /v1/single-use-token/realtime_scribe     el pase; caduca a los 15 minutos
  wss  /v1/speech-to-text/realtime              el oido en directo
"""
from __future__ import annotations

import json
import re

from . import registro, vozpro
from .errores import Fallo

DONDE = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
# El primero sabe cuando has terminado de hablar por lo que dices, no solo por el silencio. Si una
# cuenta no lo tiene, el segundo, que cierra la frase por silencio.
OIDOS = (
    {"model_id": "scribe_v3_live", "commit_strategy": "turn_prediction", "end_of_turn_silence_ms": "500",
     "vad_silence_threshold_secs": "1.5"},
    {"model_id": "scribe_v2_realtime", "commit_strategy": "vad", "vad_silence_threshold_secs": "0.8"},
)
COMUN = {"audio_format": "pcm_16000", "language_code": "es"}
PASE = re.compile(r"[A-Za-z0-9_\-.]{8,400}")


def estado() -> dict:
    return {"clave": vozpro.hay_clave()}


def pase() -> dict:
    """Lo que la ventana necesita para abrir el oido: donde, con que ajustes y el pase."""
    if not vozpro.hay_clave():
        raise Fallo("Para la conversación fluida falta tu clave de ElevenLabs. Ponla en «voz profesional».",
                    "FLUIDA_SIN_CLAVE", 409)
    try:
        crudo = vozpro._pide("POST", "/v1/single-use-token/realtime_scribe", vozpro._clave())
    except Fallo as fallo:
        if fallo.code == "CLAVE_VOZ_PERMISO":
            raise Fallo("A tu clave de ElevenLabs le falta el permiso para escucharte. En elevenlabs.io, en "
                        "Developers, API Keys, edita la clave y activa «Speech to Text».",
                        "CLAVE_VOZ_PERMISO", 403) from None
        raise
    try:
        dado = json.loads(crudo or b"{}").get("token")
    except (ValueError, AttributeError):
        dado = None
    if not isinstance(dado, str) or not PASE.fullmatch(dado):
        raise Fallo("ElevenLabs no ha dado el pase para escucharte.", "FLUIDA_SIN_PASE", 502)
    return {"pase": dado, "donde": DONDE, "oidos": [{**COMUN, **o} for o in OIDOS]}


def apunta(dato) -> dict:
    """Una conversacion que se acaba de cerrar, para la caja negra: numeros, nunca lo que se dijo."""
    dato = dato if isinstance(dato, dict) else {}

    def numero(que: str, tope: int) -> int:
        try:
            return max(0, min(tope, int(float(dato.get(que) or 0))))
        except (TypeError, ValueError, OverflowError):
            return 0
    oido = str(dato.get("oido") or "")
    registro.apunta({"fluida": True, "oido": oido if oido in [o["model_id"] for o in OIDOS] else "?",
                     "segundos": numero("segundos", 86400), "turnos": numero("turnos", 9999),
                     "cortes": numero("cortes", 9999), "ecos": numero("ecos", 9999), "caidas": numero("caidas", 999)})
    return {"apuntado": True}
