"""El antes y el despues de un cambio en un plano, dibujado para la ventana.

De AutoCAD llegan las lineas de cada objeto, que lee un guion fijo; aqui se les pone su color segun lo que les pasa: lo que se
borra, lo que cambia de capa, lo que se queda y lo que no ha quedado como se esperaba. Se dibuja siempre en el mismo encuadre,
para poder comparar. Es para mirarlo: lo que consta de un cambio lo dice `historial`, no este dibujo.

Tres cosas que no se mezclan: `antes`, leido del plano al proponer; lo previsto, que son cuentas (`mide_despues`, y lo de antes
sin lo que se borra); y `despues`, leido del plano al acabar. Sin esa lectura no hay `despues`: va `sin_lectura`.

Se guarda en un archivo por dibujo, los ultimos `GUARDA`. Son cuentas y archivos: quien habla con AutoCAD es `plano`.
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import re
import struct
import threading
import uuid

from . import lugar
from .errores import Fallo

REJA = 32767
GUARDA = 60
CABE = 40_000_000                                 # letras ya abiertas: con mas, algo no va bien
MARGEN = .015
TIPOS = {1: "lineas", 2: "cajas", 3: "bordes"}
GRUPOS = ("queda", "capa", "borra", "mal", "nuevo", "cambio")
NOMBRE = re.compile(r"pv_[0-9a-f]{12}d?")
_DEJADO = threading.local()                      # el dibujo que deja un paso sin permiso, para colgarlo debajo de su linea


def nuevo() -> str:
    return "pv_" + uuid.uuid4().hex[:12]


def deja(cual: str) -> None:
    _DEJADO.cual = cual


def recoge() -> str:
    """El dibujo que ha dejado el paso que acaba de hacerse, una vez."""
    cual, _DEJADO.cual = getattr(_DEJADO, "cual", ""), ""
    return cual


# ───── El encuadre ─────

def encuadre(marco: tuple[float, float, float, float]) -> list[float]:
    """Lo que ocupa el plano y un poco mas, para que el borde se vea entero."""
    x0, y0, x1, y1 = marco
    aire = max(x1 - x0, y1 - y0, 1e-9) * MARGEN
    return [x0 - aire, y0 - aire, x1 + aire, y1 + aire]


def sigue(marco: list[float], guion: list[dict]) -> list[float]:
    """El mismo encuadre despues del cambio: si el plano se escala o se mueve, el encuadre va con el."""
    x0, y0, x1, y1 = marco
    for paso in guion:
        if paso["que"] == "escala":
            f, x, y = paso["factor"], paso["x"], paso["y"]
            x0, y0, x1, y1 = x + (x0 - x) * f, y + (y0 - y) * f, x + (x1 - x) * f, y + (y1 - y) * f
        elif paso["que"] == "mueve":
            x0, y0, x1, y1 = x0 + paso["x"], y0 + paso["y"], x1 + paso["x"], y1 + paso["y"]
    return [x0, y0, x1, y1]


# ───── Lo que llega de AutoCAD ─────

def lee(datos: str) -> dict[str, list[tuple[int, list[int]]]]:
    """De lo que contesta el guion, los trazos de cada objeto: su tipo y sus puntos seguidos, x, y, x, y…"""
    try:
        if not datos:
            raise ValueError("vacio")
        with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(datos, validate=True))) as f:
            crudo = f.read(CABE + 1)
        if len(crudo) > CABE:
            raise ValueError("no cabe")
        out, i = {}, 0
        while i < len(crudo):
            handle, cuantos = struct.unpack_from("<qH", crudo, i)
            i += 10
            suyos = []
            for _ in range(cuantos):
                tipo, n = struct.unpack_from("<BH", crudo, i)
                i += 3
                suyos.append((tipo, list(struct.unpack_from(f"<{2 * n}H", crudo, i))))
                i += 4 * n
            out[f"{handle:X}"] = suyos
        return out
    except (ValueError, OSError, EOFError, struct.error) as exc:
        raise Fallo("AutoCAD ha contestado un dibujo que no entiendo.", "VISTA_RARA", 502) from exc


def de_cajas(objetos: dict, marco: list[float]) -> dict[str, list[tuple[int, list[int]]]]:
    """Sin poder leer las lineas, el recuadro de cada objeto. `objetos`: los de una `evidencia_cad.Foto`."""
    pasa, out = REJA / max(marco[2] - marco[0], marco[3] - marco[1]), {}
    for h, o in objetos.items():
        if not o.caja:
            continue
        x0, y0, x1, y1 = ((o.caja[0] - marco[0]) * pasa, (o.caja[1] - marco[1]) * pasa, (o.caja[3] - marco[0]) * pasa, (o.caja[4] - marco[1]) * pasa)
        if min(x0, y0) < 0 or max(x1, y1) > REJA:
            continue
        a, b, c, d = (round(v) for v in (x0, y0, x1, y1))
        out[h] = [(1, [a, b, c, d])] if a == c or b == d else [(2, [a, b, c, b, c, d, a, d, a, b])]
    return out


# ───── El dibujo ─────

def reparte(trazos: dict, grupo) -> dict:
    """Los trazos en sus colores. `grupo(handle)` dice a cual va cada objeto; con vacio, no se dibuja."""
    grupos, cuenta, aros = {}, {}, []
    for h, suyos in trazos.items():
        g = grupo(h)
        if not g or not suyos:
            continue
        cuenta[g] = cuenta.get(g, 0) + 1
        para = grupos.setdefault(g, {})
        for tipo, linea in suyos:
            if tipo in TIPOS:
                para.setdefault(TIPOS[tipo], []).append(linea)
        if g == "mal":                            # uno solo entre miles no se ve: su centro y su radio, para rodearlo
            xs, ys = [v for _t, li in suyos for v in li[::2]], [v for _t, li in suyos for v in li[1::2]]
            ancho, alto = max(xs) - min(xs), max(ys) - min(ys)
            aros.append([min(xs) + ancho / 2, min(ys) + alto / 2, round((ancho ** 2 + alto ** 2) ** .5 / 2, 1)])
    return {"grupos": grupos, "dibujados": cuenta, **({"aros": aros[:40]} if aros else {})}


def hoja(marco: list[float]) -> list[int]:
    """El ancho y el alto del encuadre, en la reja."""
    ancho, alto = marco[2] - marco[0], marco[3] - marco[1]
    pasa = REJA / max(ancho, alto)
    return [round(ancho * pasa), round(alto * pasa)]


# ───── Los archivos ─────

def _ruta(cual: str):
    if not NOMBRE.fullmatch(str(cual or "")):
        raise Fallo("Ese dibujo no existe.", "VISTA_NADA", 404)
    return lugar.PLANOS_VISTOS / f"{cual}.json.gz"


def hay(cual) -> bool:
    return bool(NOMBRE.fullmatch(str(cual or ""))) and _ruta(cual).is_file()


def guarda(cual: str, dibujo: dict) -> None:
    ruta = _ruta(cual)
    lugar.pon(ruta, gzip.compress(json.dumps(dibujo, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 5))
    viejos = sorted(ruta.parent.glob("pv_*.json.gz"), key=lambda r: r.stat().st_mtime, reverse=True)[GUARDA:]
    for r in viejos:
        r.unlink(missing_ok=True)


def abre(cual) -> bytes:
    """El dibujo, como lo entiende la ventana."""
    try:
        return gzip.decompress(_ruta(cual).read_bytes())
    except (OSError, EOFError) as exc:
        raise Fallo("Este dibujo ya no está guardado: conservo los últimos.", "VISTA_NADA", 404) from exc
