"""Las piezas de un equipo como triangulos y rayas, para girarlo en la ventana (ui/maqueta.js).

Sale de los mismos puntos y caras que se le mandan a SketchUp. Aqui se parte cada cara, se decide que aristas se marcan y se
suavizan las curvas; la ventana solo lo gira y lo ilumina. Las medidas van en milimetros, contadas desde el centro.
"""
from __future__ import annotations

import base64
from array import array

from . import formas3d
from .boceto3d import LLANO, _cruz, _normal, _raya, _uno

MEDIO = 0.95                # por debajo de esto, una pieza deja ver lo que hay detras


def _por(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _parte(cara, puntos, normal) -> list:
    """Una cara plana de cualquier contorno, en triangulos."""
    if len(cara) == 3:
        return [cara]
    u = _uno(_cruz(normal, (0.0, 0.0, 1.0) if abs(normal[2]) < 0.9 else (1.0, 0.0, 0.0)))
    v = _cruz(normal, u)
    plano = [(_por(puntos[i], u), _por(puntos[i], v)) for i in cara]
    n = len(cara)
    if any(formas3d._cruce(plano[k - 1], plano[k], plano[(k + 1) % n]) < -1e-7 for k in range(n)):
        trozos = formas3d.tapa(plano, [])          # con entrantes: un abanico se saldria del contorno
        if trozos:
            return [[cara[i] for i in t] for t in trozos]
    return [[cara[0], cara[k], cara[k + 1]] for k in range(1, n - 1)]


def _pieza(p: dict) -> tuple[list, list]:
    """Los vertices de sus triangulos, cada uno con su normal, y las aristas que se marcan."""
    puntos, normales, bordes, tocan = p["puntos"], [], {}, {}
    for n, cara in enumerate(p["caras"]):
        normales.append(_normal([puntos[i] for i in cara]))
        for a, b in zip(cara, [*cara[1:], cara[0]]):
            bordes.setdefault((min(a, b), max(a, b)), []).append(n)
        for i in cara:
            tocan.setdefault(i, []).append(n)
    vertices = []
    for n, cara in enumerate(p["caras"]):
        suya, en = normales[n], {}
        for i in cara:
            juntas = [normales[m] for m in tocan[i] if _por(normales[m], suya) >= LLANO] if p.get("curva") else ()
            en[i] = _uno([sum(q) for q in zip(*juntas)]) if len(juntas) > 1 else suya
        for trozo in _parte(list(cara), puntos, suya):
            vertices += [(puntos[i], en[i]) for i in trozo]
    rayas = [(puntos[a], puntos[b]) for (a, b), de in bordes.items()
             if p.get("lineas", True) and (len(de) != 2 or not p.get("curva") or _por(normales[de[0]], normales[de[1]]) < LLANO)]
    return vertices, rayas


def _texto(que: array) -> str:
    return base64.b64encode(que.tobytes()).decode("ascii")


def haz(piezas: list[dict], caja) -> dict:
    """Todo junto, lo opaco delante de lo que se transparenta. `trozos`: de que pieza son los vertices que van de aqui a alli."""
    centro = [(a + b) / 2 for a, b in zip(*caja)]
    puntos, normales, colores, rayas, tintas = array("f"), array("b"), array("B"), array("f"), array("B")
    nombres, trozos, opacos = [], [], 0
    for p in sorted(piezas, key=lambda p: p.get("opacidad", 1.0) < MEDIO):
        vertices, suyas = _pieza(p)
        opacidad = float(p.get("opacidad", 1.0))
        color, raya = (*p["color"], round(255 * (1.0 if opacidad >= MEDIO else opacidad))), (*_raya(p["color"]), 255)
        nombre = str(p.get("de") or p.get("nombre") or "")
        if nombre not in nombres:
            nombres.append(nombre)
        desde = len(puntos) // 3
        for salto in p.get("copias") or [(0, 0, 0)]:
            quita = [c - s for c, s in zip(centro, salto)]
            for q, normal in vertices:
                puntos.extend((q[0] - quita[0], q[1] - quita[1], q[2] - quita[2]))
                normales.extend((round(normal[0] * 127), round(normal[1] * 127), round(normal[2] * 127), 0))
                colores.extend(color)
            for a, b in suyas:
                for q in (a, b):
                    rayas.extend((q[0] - quita[0], q[1] - quita[1], q[2] - quita[2]))
                    tintas.extend(raya)
        trozos.append([nombres.index(nombre), desde, len(puntos) // 3])
        if opacidad >= MEDIO:
            opacos = len(puntos) // 3
    return {"medidas": [round(b - a, 1) for a, b in zip(*caja)], "vertices": len(puntos) // 3, "opacos": opacos, "nombres": nombres, "trozos": trozos,
            "puntos": _texto(puntos), "normales": _texto(normales), "colores": _texto(colores), "rayas": _texto(rayas), "tintas": _texto(tintas)}
