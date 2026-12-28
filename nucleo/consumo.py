"""Lo que gasta LIV y por donde pasan su voz y su oido, para cuando la persona lo pregunta hablando.

Son los mismos datos que ensena la ventana. Sin esto, a «¿cuanto gastas?» contestaba que no lo sabia, y a
«¿usas mi PC o ElevenLabs?», lo que le parecia.
"""
from __future__ import annotations

import time

from . import lugar, nube, programas, vozpro
from .errores import Fallo

OYE = {"local": "en este PC, sin coste", "linea": "el servicio de voz del navegador, sin coste",
       "fluida": "ElevenLabs, que cobra el rato que el micrófono está abierto"}


def _miles(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def _habla() -> str:
    if vozpro.activa():
        return "ElevenLabs, que cobra cada letra que LIV dice en voz alta"
    if lugar.modo() == "local" or lugar.voz_pc():
        return "este PC, sin coste"
    return "el navegador, sin coste"


def _creditos() -> str:
    if not vozpro.hay_clave():
        return "ElevenLabs: no hay clave puesta, así que no gasta."
    try:
        c = vozpro.consumo()
    except Fallo as exc:
        return f"ElevenLabs: no se ha podido mirar. {exc}"
    if not c["tope"]:
        return f"ElevenLabs: {_miles(c['usados'])} créditos usados en este periodo."
    vuelve = time.strftime(" El contador vuelve a cero el %d/%m/%Y.", time.localtime(c["vuelve"])) if c["vuelve"] else ""
    return (f"ElevenLabs: {_miles(c['usados'])} créditos usados de {_miles(c['tope'])} en este periodo "
            f"({round(100 * c['usados'] / c['tope'])} %); quedan {_miles(max(0, c['tope'] - c['usados']))}.{vuelve} "
            "Es toda la cuenta, no solo LIV.")


def _por_dias(mes: dict) -> str:
    """Lo de los ultimos dias con gasto, y en que programa: para «¿cuanto gastaste hoy con AutoCAD?»."""
    dias = mes.get("dias") if isinstance(mes.get("dias"), dict) else {}
    out = []
    for dia, suyo in sorted(dias.items(), reverse=True)[:7]:
        if not isinstance(suyo, dict):
            continue
        van = sorted(((n, float(v)) for n, v in suyo.items() if isinstance(v, (int, float))), key=lambda x: -x[1])
        en = [f"{programas.POR_ID[n].nombre if n in programas.POR_ID else n} {v:.2f}" for n, v in van if n]
        out.append(f"{'hoy' if dia == time.strftime('%Y-%m-%d') else dia}: {sum(v for _n, v in van):.2f}" + (f" (trabajando en {', '.join(en)})" if en else ""))
    return "Claude por días, en dólares: " + "; ".join(out) + "." if out else ""


def dice() -> str:
    mes = nube.gasto()
    return "\n".join([
        "Oído: " + OYE.get(lugar.modo(), "sin elegir") + ".",
        "Voz: " + _habla() + ".",
        _creditos(),
        f"Claude, que es quien piensa: {float(mes.get('usd', 0)):.2f} dólares este mes, según la cuenta de LIV.",
        *filter(None, [_por_dias(mes)]),
        "Contesta solo a lo que ha preguntado, en una frase."])
