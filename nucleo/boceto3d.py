"""El dibujo de un equipo antes de ponerlo: para que LIV vea lo que ha hecho y lo corrija sin tocar el modelo.

Sin tarjeta grafica y sin paquetes: cada cara se rellena renglon a renglon y en cada punto gana la mas cercana.
"""
from __future__ import annotations

import math
import struct
import zlib
from array import array

VISTAS = {"frente": (0, -1, 0), "atras": (0, 1, 0), "derecha": (1, 0, 0), "izquierda": (-1, 0, 0), "planta": (0, 0, 1), "abajo": (0, 0, -1),
          "iso": (0.62, -1, 0.5), "iso_izquierda": (-0.62, -1, 0.5), "iso_atras": (0.62, 1, 0.5), "iso_abajo": (-0.62, -1, -0.62)}
FONDO, LINEA = (244, 247, 250), 0.42
LLANO = math.cos(math.radians(35))


def _uno(v):
    largo = math.sqrt(sum(q * q for q in v)) or 1.0
    return tuple(q / largo for q in v)


def _cruz(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _normal(puntos):
    x = y = z = 0.0
    for a, b in zip(puntos, puntos[1:] + puntos[:1]):
        x += (a[1] - b[1]) * (a[2] + b[2])
        y += (a[2] - b[2]) * (a[0] + b[0])
        z += (a[0] - b[0]) * (a[1] + b[1])
    return _uno((x, y, z))


def pinta(piezas: list[dict], desde: str, ancho: int = 560, alto: int = 720) -> list[bytearray]:
    """Los renglones (RGB) de una vista. Cada pieza: puntos, caras, color (r, g, b), curva y, si hace falta, copias y opacidad."""
    mira = _uno(VISTAS[desde])
    derecha = _uno(_cruz((0, 0, 1), mira)) if abs(mira[2]) < 0.99 else (1.0, 0.0, 0.0)
    sube = _cruz(mira, derecha)
    if abs(mira[2]) > 0.99:
        sube = (0.0, 1.0, 0.0)
        derecha = _cruz(sube, mira)
    luz = _uno(tuple(sum(f * e for f, e in zip((0.35, 0.55 if mira[2] >= 0 else -0.55, 0.9), ejes)) for ejes in zip(derecha, sube, mira)))
    caras, vistos = [], []
    for n, p in enumerate(piezas):
        opaca = p.get("opacidad", 1.0) >= 0.95
        color = p["color"]
        for salto in p.get("copias") or [(0, 0, 0)]:
            planos = []
            for q in p["puntos"]:
                q = (q[0] + salto[0], q[1] + salto[1], q[2] + salto[2])
                planos.append((sum(a * b for a, b in zip(q, derecha)), sum(a * b for a, b in zip(q, sube)), sum(a * b for a, b in zip(q, mira)), q))
            vistos += planos
            bordes: dict[tuple, list] = {}
            for cara in p["caras"]:
                normal = _normal([planos[i][3] for i in cara])
                for a, b in zip(cara, cara[1:] + cara[:1]):
                    bordes.setdefault((min(a, b), max(a, b)), []).append(normal)
                if sum(a * b for a, b in zip(normal, mira)) <= 1e-6:
                    continue
                claro = 0.66 + 0.36 * max(0.0, sum(a * b for a, b in zip(normal, luz)))
                caras.append(([planos[i] for i in cara], tuple(min(255, int(c * claro)) for c in color), opaca))
            for (a, b), suyas in bordes.items():
                if p.get("lineas", True) and (len(suyas) != 2 or not p.get("curva") or sum(x * y for x, y in zip(*suyas)) < LLANO):
                    if any(sum(x * y for x, y in zip(s, mira)) > 1e-6 for s in suyas):
                        caras.append(((planos[a], planos[b]), _raya(color), opaca))
    x0, x1 = min(q[0] for q in vistos), max(q[0] for q in vistos)
    y0, y1 = min(q[1] for q in vistos), max(q[1] for q in vistos)
    k = min((ancho - 40) / max(x1 - x0, 1e-6), (alto - 40) / max(y1 - y0, 1e-6))
    mx, my = ancho / 2 - (x0 + x1) / 2 * k, alto / 2 + (y0 + y1) / 2 * k
    hondo = array("d", [-1e30]) * (ancho * alto)
    lienzo = [bytearray(bytes(FONDO) * ancho) for _ in range(alto)]
    poco = max(x1 - x0, y1 - y0) * 0.002
    # Las caras, luego sus lineas y al final lo transparente.
    for orden, (puntos, color, opaca) in sorted(enumerate(caras), key=lambda c: (not c[1][2], len(c[1][0]) == 2, c[0])):
        suyos = [(q[0] * k + mx, my - q[1] * k, q[2]) for q in puntos]
        if len(suyos) == 2:
            _linea(lienzo, hondo, suyos, color, ancho, alto, poco)
        else:
            _cara(lienzo, hondo, suyos, color, ancho, alto, opaca)
    return lienzo


def _raya(color) -> tuple:
    """El color de las aristas: mas oscuro que la pieza; en una casi negra, mas claro, o no se veria."""
    return tuple(int(c * LINEA) for c in color) if max(color) > 70 else tuple(min(255, int(c * 0.7 + 62)) for c in color)


def _cara(lienzo, hondo, puntos, color, ancho, alto, opaca) -> None:
    # La profundidad es un plano en la pantalla: z = a x + b y + c.
    nx = ny = nz = 0.0
    for p, q in zip(puntos, puntos[1:] + puntos[:1]):
        nx += (p[1] - q[1]) * (p[2] + q[2])
        ny += (p[2] - q[2]) * (p[0] + q[0])
        nz += (p[0] - q[0]) * (p[1] + q[1])
    if abs(nz) < 1e-9:
        return
    a, b = -nx / nz, -ny / nz
    c = puntos[0][2] - a * puntos[0][0] - b * puntos[0][1]
    crudo = bytes(color)
    lados = [(p, q) for p, q in zip(puntos, puntos[1:] + puntos[:1]) if p[1] != q[1]]
    for fila in range(max(0, math.ceil(min(p[1] for p in puntos) - 0.5)), min(alto - 1, math.floor(max(p[1] for p in puntos) - 0.5)) + 1):
        y = fila + 0.5
        cortes = sorted(p[0] + (y - p[1]) * (q[0] - p[0]) / (q[1] - p[1]) for p, q in lados if (p[1] <= y) != (q[1] <= y))
        renglon, base = lienzo[fila], fila * ancho
        for izq, der in zip(cortes[::2], cortes[1::2]):
            desde, hasta = max(0, math.ceil(izq - 0.5)), min(ancho - 1, math.floor(der - 0.5))
            z = a * (desde + 0.5) + b * y + c
            for col in range(desde, hasta + 1):
                if z > hondo[base + col]:
                    if opaca:
                        hondo[base + col] = z
                        renglon[col * 3:col * 3 + 3] = crudo
                    else:
                        renglon[col * 3:col * 3 + 3] = bytes((v + w) // 2 for v, w in zip(renglon[col * 3:col * 3 + 3], crudo))
                z += a


def _linea(lienzo, hondo, puntos, color, ancho, alto, poco) -> None:
    (xa, ya, za), (xb, yb, zb) = puntos
    pasos = max(1, int(max(abs(xb - xa), abs(yb - ya))))
    crudo = bytes(color)
    for n in range(pasos + 1):
        t = n / pasos
        col, fila = int(xa + (xb - xa) * t), int(ya + (yb - ya) * t)
        if 0 <= col < ancho and 0 <= fila < alto and za + (zb - za) * t >= hondo[fila * ancho + col] - poco:
            lienzo[fila][col * 3:col * 3 + 3] = crudo


def png(vistas: list[list[bytearray]]) -> bytes:
    """Unas cuantas vistas, una al lado de otra."""
    ancho = sum(len(v[0]) // 3 for v in vistas)
    crudo = b"".join(b"\0" + b"".join(bytes(v[fila]) for v in vistas) for fila in range(len(vistas[0])))

    def trozo(clase: bytes, dato: bytes) -> bytes:
        return struct.pack(">I", len(dato)) + clase + dato + struct.pack(">I", zlib.crc32(clase + dato))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, len(vistas[0]), 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(crudo, 6)) + trozo(b"IEND", b""))
