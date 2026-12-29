"""Los fallos de dentro: los que no deberian pasar. A la persona se le dice una frase con una referencia; aqui queda lo que hace
falta para encontrarlos: donde fue, con que herramienta, en que chat y en que turno.

Vive en tu PC y no se manda a nadie. Lleva el camino por el programa, no lo que habia en cada sitio; y lo que dice el propio
fallo va sin claves, sin direcciones de correo y sin el nombre de tu carpeta de usuario.
"""
from __future__ import annotations

import json
import re
import secrets
import sys
import threading
import time
import traceback
from pathlib import Path

from . import VERSION, hilo, lugar
from .errores import Fallo

GUARDA = 200                       # las que se conservan
PASOS, LARGO = 12, 240             # del camino, y letras de lo que dice el fallo
CALLADA = 600.0                    # segundos sin repetir la misma, cuando falla con cada latido de la ventana
LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CERROJO = threading.Lock()
_YA: dict[tuple, tuple[float, str]] = {}
CASA = Path(__file__).resolve().parent.parent

TAPA = (
    (re.compile(r"://[^/\s:@]+:[^/\s@]+@"), "://···@"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]+"), r"\1 ···"),
    (re.compile(r"(?i)((?:api[_-]?key|token|secret\w*|secreto|passw\w*|pwd|contrase\w+|clave|authorization|cookie|state|code)[\"']?\s*[:=]\s*[\"']?)[^\s\"',;&]+"), r"\1···"),
    (re.compile(r"\b(?:sk|pk|rk|xi|gh[opsu]|github_pat|xox[a-z])[-_][\w-]{6,}"), "···"),
    (re.compile(r"\beyJ[\w-]+(?:\.[\w-]+)*"), "···"),
    (re.compile(r"(https?://[^\s?\"']+)\?[^\s\"']+"), r"\1?···"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "(un correo)"),
    (re.compile(r"(?=[\w+=-]*\d)[\w+=-]{32,}"), "···"),
)


def limpia(texto) -> str:
    """Lo que dice un fallo, sin nada que abra una puerta."""
    texto = " ".join(str(texto or "").split())
    for casa in {str(Path.home()), str(Path.home()).replace("\\", "\\\\")}:
        if len(casa) > 3:
            texto = re.sub(re.escape(casa), "~", texto, flags=re.IGNORECASE)
    for que, por in TAPA:
        texto = que.sub(por, texto)
    return texto if len(texto) <= LARGO else texto[:LARGO - 1] + "…"


def _camino(exc: BaseException) -> list[str]:
    """Por donde iba, del primero al ultimo: archivo, linea y funcion. Nunca lo que valia cada cosa."""
    sale = []
    for paso in traceback.extract_tb(exc.__traceback__):
        ruta = Path(paso.filename)
        try:
            donde = ruta.resolve().relative_to(CASA).as_posix()
        except (ValueError, OSError):
            donde = "/".join(ruta.parts[-2:])      # de Python o de un paquete
        sale.append(f"{donde}:{paso.lineno} {paso.name}")
    return sale[-PASOS:]


def _de_donde(exc: BaseException) -> list[dict]:
    """El fallo que habia detras de este, si lo hay."""
    sale, otra = [], exc
    while len(sale) < 3:
        otra = otra.__cause__ or (None if otra.__suppress_context__ else otra.__context__)
        if otra is None or otra is exc:
            break
        sale.append({"tipo": type(otra).__name__, "dice": limpia(otra), "camino": _camino(otra)[-3:]})
    return sale


def apunta(exc: BaseException, donde: str, codigo: str = "INTERNO", **con) -> str:
    """Un fallo, al disco. Da su referencia, o vacio si no se ha podido escribir: apuntarlo no puede hacer que falle nada mas."""
    try:
        cual = "".join(secrets.choice(LETRAS) for _ in range(4))
        dato = {"cuando": time.strftime("%Y-%m-%d %H:%M:%S"), "averia": cual, "version": VERSION, "donde": donde, "codigo": codigo,
                "tipo": type(exc).__name__, "dice": limpia(exc), **{k: limpia(v)[:80] for k, v in con.items() if v},
                **({"chat": hilo.en()} if hilo.en() else {}), **({"turno": hilo.turno()} if hilo.turno() else {}),
                "hilo": threading.current_thread().name, "camino": _camino(exc), **({"detras": d} if (d := _de_donde(exc)) else {})}
        with CERROJO:
            previas = lugar.AVERIAS.read_text(encoding="utf-8").splitlines() if lugar.AVERIAS.is_file() else []
            lugar.pon(lugar.AVERIAS, ("\n".join([*previas[-(GUARDA - 1):], json.dumps(dato, ensure_ascii=False)]) + "\n").encode("utf-8"))
        return cual
    except Exception:                              # noqa: BLE001
        return ""


def frase(exc: BaseException, donde: str, codigo: str = "INTERNO", **con) -> str:
    """Lo que lee la persona. Lo demas queda apuntado."""
    cual = apunta(exc, donde, codigo, **con)
    return f"Ha fallado por dentro. Queda apuntado como avería {cual}." if cual else f"Ha fallado por dentro ({type(exc).__name__})."


def de_fondo(exc: BaseException, donde: str) -> None:
    """Algo que LIV hace sola con cada latido y no puede tumbar lo demas. La misma averia se apunta una vez cada rato. Un `Fallo` no
    es una averia: es que falta algo, y quien lo da ya lo cuenta en su sitio."""
    if isinstance(exc, Fallo):
        return
    camino = _camino(exc)
    firma, ahora = (donde, type(exc).__name__, camino[-1] if camino else ""), time.monotonic()
    with CERROJO:
        if ahora - _YA.get(firma, (-CALLADA, ""))[0] < CALLADA:
            return
        _YA[firma] = (ahora, "")
    apunta(exc, donde)


def ultimas(cuantas: int = GUARDA) -> list[dict]:
    try:
        lineas = lugar.AVERIAS.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    sale = []
    for linea in lineas[-cuantas:]:
        try:
            dato = json.loads(linea)
        except ValueError:
            continue
        if isinstance(dato, dict):
            sale.append(dato)
    return sale


def estado() -> dict:
    hay = ultimas()
    return {"cuantas": len(hay), "ultima": str(hay[-1].get("cuando") or "") if hay else ""}


def cuenta(d: dict) -> list[str]:
    """Una, en lineas."""
    suyo = "  ".join(f"{k} {d[k]}" for k in ("herramienta", "programa", "orden", "encargo", "chat", "turno") if d.get(k))
    return [f"  {d.get('averia', '?')}  {d.get('cuando', '')}  LIV {d.get('version', '?')}  {d.get('donde', '')}  [{d.get('codigo', '')}]",
            f"      {d.get('tipo', '')}: {d.get('dice', '')}", *([f"      {suyo}"] if suyo else []),
            *(f"      {p}" for p in d.get("camino") or []),
            *(f"      detras, {x.get('tipo', '')}: {x.get('dice', '')}  ({'; '.join(x.get('camino') or [])})" for x in d.get("detras") or [])]


def informe() -> str:
    """Todas, de la mas nueva a la mas vieja, para mandarlas."""
    hay = ultimas()
    return "\n".join([f"AVERÍAS DE LIV {VERSION}", "Lleva por dónde iba el programa cuando falló. No lleva claves, ni lo que has hablado con LIV.", "",
                      *([linea for d in reversed(hay) for linea in (*cuenta(d), "")] if hay else ["Ninguna."])]) + "\n"


def vigila() -> None:
    """Lo que se rompa en un hilo sin que nadie lo recoja tambien queda apuntado."""
    de_hilo, de_todo = threading.excepthook, sys.excepthook

    def en_hilo(a):
        if a.exc_value is not None and not isinstance(a.exc_value, SystemExit):
            apunta(a.exc_value, "hilo suelto")
        de_hilo(a)

    def en_todo(tipo, exc, camino):
        if isinstance(exc, Exception):
            apunta(exc, "programa")
        de_todo(tipo, exc, camino)
    threading.excepthook, sys.excepthook = en_hilo, en_todo
