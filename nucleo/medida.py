"""Lo que cabe en una respuesta de un conector de LIV, y lo que llega entero de internet.

LIV le pasa al modelo hasta `programas.CABE` letras y corta el resto. Un corte a ciegas se lleva lo ultimo, que suele ser
lo mas nuevo, y nadie se entera. Aqui se ponen las filas que caben y se dice cuantas quedan.
"""
from __future__ import annotations

import http.client
import json

from .errores import Fallo

CABE = 14_000                     # letras: algo menos que programas.CABE, que cuenta tambien los avisos


def largo(dato) -> int:
    return len(json.dumps(dato, ensure_ascii=False))


def caben(filas: list, base, tope: int) -> int:
    """Cuantas filas, desde la primera, caben junto a `base`. Una por lo menos."""
    sitio, n = CABE - largo(base), 0
    for fila in filas[:max(0, tope)]:
        sitio -= largo(fila) + 2
        if n and sitio < 0:
            break
        n += 1
    return n


def corta(texto, tope: int) -> str:
    """Un texto largo, cortado y dicho: medio acuerdo sin avisar es peor que ninguno."""
    texto = str(texto or "")
    return texto if len(texto) <= tope else texto[:tope].rstrip() + "… [cortado: sigue en el original]"


def trae(papel, tope: int, quien: str) -> bytes:
    """Lo que manda un servicio, hasta `tope`+1 bytes. Si se corta a medias, se dice: Python no avisa."""
    try:
        crudo = papel.read(tope + 1)
    except (OSError, http.client.HTTPException):
        raise Fallo(f"La conexión con {quien} se ha cortado a medias. Vuelve a pedirlo.", quien.upper() + "_RED", 502) from None
    if len(crudo) <= tope and getattr(papel, "length", None):
        raise Fallo(f"La respuesta de {quien} ha llegado a medias. Vuelve a pedirlo.", quien.upper() + "_MEDIAS", 502)
    return crudo
