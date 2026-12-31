"""Si las cuentas de una tabla cuadran: cantidad por precio, la suma, el IVA y el total. Las hace este PC, no el modelo.

Solo avisa: hay tablas que suman de otra manera, y lo que no se entiende no se comprueba.
"""
from __future__ import annotations

import re

from . import agenda, coteja, edita_word
from .cirugia import Paquete
from .errores import Fallo

SUMA = re.compile(r"(sub ?total|total|suma|neto|(valor|monto|precio|costo) neto)( (neto|general|bruto|final|a pagar|honorarios|proyecto|presupuesto|oferta|sin iva|con iva|iva incluido))?")
IVA = re.compile(r"(\d+ ?% ?)?(de )?(i\.?v\.?a\.?|impuesto)\b.*")
OTRO = re.compile(r".*\b(descuento|retencion|anticipo|recargo|utilidad|gastos? general(es)?|imprevistos|dcto)\b.*")
CANTIDAD, UNITARIO = re.compile(r"cant(idad|\.)?.*"), re.compile(r"((valor|precio|p\.?|v\.?|costo) ?unit\w*\.?|unitario|(valor|precio)/.*).*")
NIVEL = re.compile(r"\s*(\d+)\.(\d+)")


def _cifra(texto: str) -> float | None:
    return coteja._monto(texto) if re.search(r"\d", texto) and "%" not in texto else None


def _escrito(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".") if n == int(n) else f"{n:,.2f}".replace(",", "x").replace(".", ",").replace("x", ".")


def _casi(a: float, b: float) -> bool:
    """Con pesos se redondea al peso; con UF, al centesimo."""
    return abs(a - b) <= (2 if max(abs(a), abs(b)) >= 1000 else 0.05)


def tabla(filas: list[list[str]]) -> list[str]:
    """Lo que no cuadra en una tabla, en frases. Vacia si cuadra o si no es una tabla de cuentas."""
    if len(filas) < 4:
        return []
    cabeza = [agenda._plano(c).strip(" :") for c in filas[0]]
    rotulo = lambda f: next((agenda._plano(c).strip(" :.") for c in f if re.search(r"[^\W\d_]{3}", c)), "")      # noqa: E731
    pie = next((i for i, f in enumerate(filas[1:], 1) if SUMA.fullmatch(rotulo(f)) and _cifra(f[-1]) is not None), 0)
    partidas = [f for f in filas[1:pie or None] if len(f) == len(filas[0])]
    mal = []
    cant, unit = (next((k for k, c in enumerate(cabeza) if r.fullmatch(c)), None) for r in (CANTIDAD, UNITARIO))
    if None not in (cant, unit) and cant != unit and max(cant, unit) < len(cabeza) - 1:
        for f in partidas:
            a, b, c = _cifra(f[cant]), _cifra(f[unit]), _cifra(f[-1])
            if None not in (a, b, c) and not _casi(a * b, c):
                mal.append(f"«{rotulo(f)[:50]}»: {_escrito(a)} × {_escrito(b)} son {_escrito(a * b)}, y pone {_escrito(c)}")
    cifras = [n for f in filas[1:pie] if (n := _cifra(f[-1])) is not None] if pie else []
    con_nivel = {bool(NIVEL.match(f[0])) for f in filas[1:pie]} if pie else set()
    if len(cifras) < 2 or len(con_nivel) > 1 or any(OTRO.fullmatch(rotulo(f)) for f in filas[1:]):
        return mal                                # capitulos con sus partidas dentro, descuentos: suman de otra manera
    va, neto = sum(cifras), None
    for f in filas[pie:]:
        n, que = _cifra(f[-1]), rotulo(f)
        if n is None:
            continue
        if IVA.fullmatch(que) and neto is not None:
            tasa = re.search(r"(\d+(?:[.,]\d+)?) ?%", " ".join(f))
            debe = neto * float(tasa[1].replace(",", ".") if tasa else 19) / 100
            if not _casi(debe, n):
                mal.append(f"El IVA de {_escrito(neto)} es {_escrito(round(debe, 2))}, y pone {_escrito(n)}")
            va = neto + n
        elif SUMA.fullmatch(que):
            if not _casi(va, n):
                mal.append(f"«{que}»: suma {_escrito(round(va, 2))}, y pone {_escrito(n)}")
            neto = va = n
        else:
            break                                 # debajo empieza otra cosa
    return mal


def word(origen) -> list[str]:
    """Lo que no cuadra en las tablas de un Word: una ruta o sus bytes."""
    try:
        doc = edita_word.Word(Paquete(origen, "Word"), proteje=False)
        pieza = doc.pieza(doc.parte)
        raiz, mal = pieza.raiz.hijo("body") or pieza.raiz, []
        for n, t in enumerate(raiz.todos("tbl"), 1):
            mal += [f"Tabla {n}, {m[:1].lower() + m[1:]}." for m in tabla([[doc._dice_celda(pieza, c) for c in doc._celdas(f)] for f in t.hijos if f.nombre == "tr"])]
        return mal[:8]
    except (Fallo, ValueError, IndexError):
        return []                                 # no poder comprobarlo no impide nada
