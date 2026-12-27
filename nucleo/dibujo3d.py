"""Una imagen de unas cuantas piezas de un modelo, sin tarjeta grafica ni mas paquetes que numpy.

    encuadre    desde donde mirar para que se vea lo que importa
    pinta       el PNG: las piezas en su color y lo de alrededor en gris

Cada triangulo se rellena renglon a renglon, y en cada pixel gana el que esta mas cerca. La camara es la misma que se escribe en el BCF: quien abra la incidencia en Zoom o en
Revit ve lo mismo que en la imagen.
"""
from __future__ import annotations

import math
import struct
import zlib

ANCHO, ALTO, ABRE = 960, 640, 60.0          # ABRE: grados a lo ancho, como los cuenta BCF 2.1 (que solo admite de 45 a 60)
ROJO, AZUL, AMBAR, GRIS, FONDO = (198, 40, 40), (21, 101, 192), (239, 140, 0), (200, 206, 212), (255, 255, 255)
CANTO = math.cos(math.radians(25))           # dos caras que doblan mas que esto llevan su linea
TANDA, RENGLONES = 2_000_000, 400_000        # pixeles y renglones que se calculan de una vez


def _np():
    import numpy as np
    return np


def _base(camara):
    np = _np()
    ojo, hacia, arriba = (np.array(camara[c], dtype=float) for c in ("ojo", "hacia", "arriba"))
    hacia = hacia / np.linalg.norm(hacia)
    lado = np.cross(hacia, arriba)
    lado = lado / np.linalg.norm(lado)
    return ojo, hacia, lado, np.cross(lado, hacia)


def _mirando(centro, hacia, lejos) -> dict:
    np = _np()
    hacia = np.array(hacia, dtype=float) / np.linalg.norm(hacia)
    lado = np.cross(hacia, (0, 0, 1.0))
    lado = lado / np.linalg.norm(lado)
    return {"ojo": (np.array(centro) - hacia * lejos).tolist(), "hacia": hacia.tolist(), "arriba": np.cross(lado, hacia).tolist(), "abre": ABRE}


def _k(camara, w: int) -> float:
    """Pixeles por metro a un metro del ojo."""
    return w / 2 / math.tan(math.radians(camara.get("abre", ABRE) / 2))


LADOS = [(x, y, z) for z in (-0.62, 0.55) for x, y in ((1, 1.25), (-1, 1.25), (-1, -1.25), (1, -1.25))]


def _acerca(np, puntos, hacia, ancho: int = ANCHO, alto: int = ALTO) -> dict:
    """La camara mas cercana, mirando hacia ahi, en la que caben todos los puntos."""
    camara = _mirando(puntos.mean(0), hacia, 1.0)
    _, frente, lado, arriba = _base(camara)
    x, y, z = puntos @ lado, puntos @ arriba, puntos @ frente
    tx = math.tan(math.radians(ABRE / 2)) * 0.92
    ty = tx * alto / ancho
    # Cada lado del cuadro es una recta: el ojo va donde se cruzan las dos mas exigentes de cada par.
    derecha, izquierda = float((x - tx * z).max()), float((x + tx * z).min())
    alta, baja = float((y - ty * z).max()), float((y + ty * z).min())
    ex, ey = (derecha + izquierda) / 2, (alta + baja) / 2
    ez = min(-(derecha - izquierda) / 2 / tx, -(alta - baja) / 2 / ty, float(z.min()) - 0.3)
    return {**camara, "ojo": (lado * ex + arriba * ey + frente * ez).tolist()}


def encuadre(piezas: list, contexto: list, foco=None) -> dict:
    """La camara desde donde mejor se ven las piezas. `foco` es la zona que importa: ((x, y, z), (x, y, z))."""
    np = _np()
    puntos = np.concatenate([m[0] for m, _ in piezas])
    if foco is not None:                          # un ducto de 30 m que choca en un punto: se mira el choque, no el ducto
        f0, f1 = np.array(foco[0], dtype=float), np.array(foco[1], dtype=float)
        centro, talla = (f0 + f1) / 2, max(1.2, float(np.linalg.norm(f1 - f0)) * 1.8)
        bajo, alto = np.maximum(puntos.min(0), centro - talla), np.minimum(puntos.max(0), centro + talla)
        lejos = max(0.25, float(np.linalg.norm(alto - bajo)) / 2) / math.sin(math.atan(math.tan(math.radians(ABRE / 2)) * ALTO / ANCHO))
    mejor, vista = -1, None
    for hacia in LADOS if foco is not None else LADOS[:4]:        # un choque suele verse mejor desde abajo; lo demas, desde arriba
        camara = _mirando(centro, hacia, lejos) if foco is not None else _acerca(np, puntos, hacia)
        cuanto = _se_ve(piezas, contexto, camara, foco)
        if cuanto > mejor * 1.08:                 # a igualdad, la primera
            mejor, vista = cuanto, camara
    return vista


def _se_ve(piezas, contexto, camara, foco) -> int:
    """Cuantos pixeles de las piezas quedan a la vista desde ahi, en una prueba pequena."""
    np, (w, h) = _np(), (150, 100)
    suyo, _, _ = _capa([m for m, _ in piezas], camara, w, h)
    otro, _, _ = _capa([m for m, _ in contexto], camara, w, h, desde=_corte(piezas, camara, foco))
    visto = np.isfinite(suyo) & (suyo <= otro + 0.02)
    if foco is None:
        return int(visto.sum())
    ojo, hacia, lado, arriba = _base(camara)      # y lo que importa es lo de alrededor del choque
    p = (np.array(foco[0]) + np.array(foco[1])) / 2 - ojo
    fondo = float(p @ hacia)
    k = _k(camara, w)
    x, y = w / 2 + float(p @ lado) / fondo * k, h / 2 - float(p @ arriba) / fondo * k
    filas, columnas = np.mgrid[0:h, 0:w]
    cerca = (columnas - x) ** 2 + (filas - y) ** 2 < 24 ** 2
    clases = _capa([m for m, _ in piezas], camara, w, h)[2][cerca & visto]
    reparto = [int((clases == n).sum()) for n in range(len(piezas))]
    return min(reparto) * 3 + sum(reparto)        # que se vean los dos, no solo uno


def _corte(piezas, camara, foco) -> float:
    """Lo de alrededor se quita hasta un poco antes de las piezas: si no, la losa de delante lo tapa todo."""
    np = _np()
    ojo, hacia, _, _ = _base(camara)
    puntos = np.concatenate([m[0] for m, _ in piezas]) if foco is None else np.array(foco, dtype=float)
    return max(0.05, float(((puntos - ojo) @ hacia).min()) - (0.05 if foco is None else 0.6))


def detras(mallas: dict, camara, desde: float, cerca_de) -> list[str]:
    """Las de alrededor que quedan enteras detras del corte, las mas cercanas primero: las que se ven y no tapan."""
    np = _np()
    ojo, hacia, _, _ = _base(camara)
    puntos = np.array(cerca_de, dtype=float) if isinstance(cerca_de, tuple) else np.concatenate([m[0] for m, _ in cerca_de])
    medio = (puntos.min(0) + puntos.max(0)) / 2
    lejos = {g: float(np.linalg.norm(np.maximum(0, np.maximum(m[0].min(0) - medio, medio - m[0].max(0)))))
             for g, m in mallas.items() if len(m[0]) and float(((m[0] - ojo) @ hacia).min()) > desde}
    return sorted(lejos, key=lejos.get)


def _recorta(np, t, z, de, claro, desde):
    """Los triangulos, cortados por el plano que esta a `desde` del ojo: lo de mas aca no se ve."""
    dentro = z > desde
    cuantos = dentro.sum(1)
    sale = [(t[cuantos == 3], z[cuantos == 3], de[cuantos == 3], claro[cuantos == 3])]
    for n in (1, 2):
        suyos = np.nonzero(cuantos == n)[0]
        if not len(suyos):
            continue
        solo = np.argmax(dentro[suyos] if n == 1 else ~dentro[suyos], axis=1)      # el que esta a un lado, el solo
        a, b, c = (t[suyos, (solo + i) % 3] for i in range(3))
        za, zb, zc = (z[suyos, (solo + i) % 3] for i in range(3))
        fb, fc = ((desde - za) / (zb - za))[:, None], ((desde - za) / (zc - za))[:, None]
        pb, pc, plano = a + (b - a) * fb, a + (c - a) * fc, np.full(len(suyos), desde)
        nuevos = [((a, pb, pc), (za, plano, plano))] if n == 1 else [((pb, b, c), (plano, zb, zc)), ((pb, c, pc), (plano, zc, plano))]
        for puntos, zs in nuevos:
            sale.append((np.stack(puntos, axis=1), np.stack(zs, axis=1), de[suyos], claro[suyos]))
    return tuple(np.concatenate(x) for x in zip(*sale))


def _capa(mallas, camara, w, h, desde: float = 0.05):
    """La profundidad, la luz y de que pieza es cada pixel. Cada triangulo se rellena renglon a renglon."""
    np = _np()
    ojo, hacia, lado, arriba = _base(camara)
    k = _k(camara, w)
    hondo = np.full(w * h, np.inf)
    luz, cual = np.zeros(w * h), np.full(w * h, -1, dtype=np.int32)
    if not mallas:
        return hondo.reshape(h, w), luz.reshape(h, w), cual.reshape(h, w)
    t = np.concatenate([m[0][m[1]] for m in mallas]) - ojo
    de = np.concatenate([np.full(len(m[1]), n, dtype=np.int32) for n, m in enumerate(mallas)])
    normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    largo = np.linalg.norm(normal, axis=1)
    sol = np.array(hacia) * -0.55 + np.array(lado) * -0.35 + np.array(arriba) * 0.75
    claro = 0.62 + 0.38 * np.abs((normal / np.maximum(largo, 1e-30)[:, None]) @ (sol / np.linalg.norm(sol)))
    t, z, de, claro = _recorta(np, t[largo > 0], (t @ hacia)[largo > 0], de[largo > 0], claro[largo > 0], desde)
    x, y, inverso = w / 2 + (t @ lado) / z * k, h / 2 - (t @ arriba) / z * k, 1 / z
    # 1/z es un plano en la pantalla: inverso = a x + b y + c
    dx1, dy1, dx2, dy2 = x[:, 1] - x[:, 0], y[:, 1] - y[:, 0], x[:, 2] - x[:, 0], y[:, 2] - y[:, 0]
    area = dx1 * dy2 - dx2 * dy1
    bueno = (np.abs(area) > 1e-9) & (x.max(1) > 0) & (x.min(1) < w) & (y.max(1) > 0) & (y.min(1) < h)
    x, y, inverso, de, claro, area, dx1, dy1, dx2, dy2 = (q[bueno] for q in (x, y, inverso, de, claro, area, dx1, dy1, dx2, dy2))
    d1, d2 = inverso[:, 1] - inverso[:, 0], inverso[:, 2] - inverso[:, 0]
    pa, pb = (d1 * dy2 - d2 * dy1) / area, (d2 * dx1 - d1 * dx2) / area
    pc = inverso[:, 0] - pa * x[:, 0] - pb * y[:, 0]
    arriba_, abajo_ = np.clip(np.ceil(y.min(1) - 0.5), 0, h).astype(np.int64), np.clip(np.floor(y.max(1) - 0.5) + 1, 0, h).astype(np.int64)
    altos = np.maximum(0, abajo_ - arriba_)
    # Por tandas de renglones, para no pedir memoria de mas.
    hasta = np.cumsum(altos)
    c = 0
    while c < len(x):
        fin = max(c + 1, int(np.searchsorted(hasta, (hasta[c - 1] if c else 0) + RENGLONES, side="right")))
        quien = np.repeat(np.arange(c, fin), altos[c:fin])
        empieza = np.repeat(np.cumsum(altos[c:fin]) - altos[c:fin], altos[c:fin])
        fila = arriba_[quien] + np.arange(len(quien)) - empieza
        yc, izq, der = fila + 0.5, np.full(len(quien), np.inf), np.full(len(quien), -np.inf)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            yi, yj, xi, xj = y[quien, i], y[quien, j], x[quien, i], x[quien, j]
            cruza = (np.minimum(yi, yj) <= yc) & (yc <= np.maximum(yi, yj)) & (yi != yj)
            corte = xi + (yc - yi) * (xj - xi) / np.where(yi == yj, 1, yj - yi)
            izq, der = np.where(cruza, np.minimum(izq, corte), izq), np.where(cruza, np.maximum(der, corte), der)
        vale = der >= izq
        quien, fila, izq, der = quien[vale], fila[vale], izq[vale], der[vale]
        a, b = np.clip(np.ceil(izq - 0.5), 0, w).astype(np.int64), np.clip(np.floor(der - 0.5) + 1, 0, w).astype(np.int64)
        anchos = np.maximum(0, b - a)
        van = np.cumsum(anchos)
        r = 0
        while r < len(quien):
            f = max(r + 1, int(np.searchsorted(van, (van[r - 1] if r else 0) + TANDA, side="right")))
            suyos = np.repeat(np.arange(r, f), anchos[r:f])
            if len(suyos):
                col = a[suyos] + np.arange(len(suyos)) - np.repeat(np.cumsum(anchos[r:f]) - anchos[r:f], anchos[r:f])
                q, fi = quien[suyos], fila[suyos]
                zz = 1 / np.maximum(pa[q] * (col + 0.5) + pb[q] * (fi + 0.5) + pc[q], 1e-9)
                donde = fi * w + col
                cerca = np.nonzero(zz < hondo[donde])[0]
                donde, zz, q = donde[cerca], zz[cerca], q[cerca]
                np.minimum.at(hondo, donde, zz)
                gana = zz == hondo[donde]
                luz[donde[gana]], cual[donde[gana]] = claro[q[gana]], de[q[gana]]
            r = f
        c = fin
    return hondo.reshape(h, w), luz.reshape(h, w), cual.reshape(h, w)


def _cantos(malla):
    """Las lineas de una pieza: donde la superficie dobla o se acaba."""
    np = _np()
    puntos, caras = malla
    _, junto = np.unique(np.round(puntos, 5), axis=0, return_inverse=True)
    junto = np.ravel(junto)
    donde = np.zeros((int(junto.max()) + 1, 3))
    donde[junto] = puntos
    caras = junto[caras]
    normal = np.cross(donde[caras[:, 1]] - donde[caras[:, 0]], donde[caras[:, 2]] - donde[caras[:, 0]])
    largo = np.linalg.norm(normal, axis=1)
    caras, normal = caras[largo > 1e-12], normal[largo > 1e-12] / largo[largo > 1e-12][:, None]
    if not len(caras):
        return np.zeros((0, 2, 3))
    todos = np.sort(np.concatenate([caras[:, [0, 1]], caras[:, [1, 2]], caras[:, [2, 0]]]), axis=1)
    de = np.tile(np.arange(len(caras)), 3)
    orden = np.lexsort((todos[:, 1], todos[:, 0]))
    todos, de = todos[orden], de[orden]
    iguales = (todos[1:] == todos[:-1]).all(1)
    primero = np.concatenate([[True], ~iguales])
    ultimo = np.concatenate([~iguales, [True]])
    solos = primero & ultimo
    pares = np.nonzero(primero[:-1] & iguales)[0]
    doblan = np.abs((normal[de[pares]] * normal[de[pares + 1]]).sum(1)) < CANTO
    return donde[np.concatenate([todos[solos], todos[pares[doblan]]])]


def _lineas(mallas, camara, w, h, hondo, desde: float = 0.05):
    """Que pixeles pisa una linea que queda a la vista."""
    np = _np()
    sale = np.zeros(w * h, dtype=bool)
    ojo, hacia, lado, arriba = _base(camara)
    k = _k(camara, w)
    todos = [c for c in (_cantos(m) for m in mallas) if len(c)]
    if not todos:
        return sale.reshape(h, w)
    p = np.concatenate(todos) - ojo
    z = p @ hacia
    p, z = p[z.min(1) > 0.02], z[z.min(1) > 0.02]
    x, y = w / 2 + (p @ lado) / z * k, h / 2 - (p @ arriba) / z * k
    pasos = np.minimum(np.ceil(np.hypot(x[:, 0] - x[:, 1], y[:, 0] - y[:, 1]) * 1.3).astype(int) + 1, 4000)
    plano = hondo.ravel()
    for c in range(0, len(x), 4000):
        cuantos = pasos[c:c + 4000]
        quien = np.repeat(np.arange(c, c + len(cuantos)), cuantos)
        u = (np.arange(len(quien)) - np.repeat(np.cumsum(cuantos) - cuantos, cuantos)) / np.maximum(1, np.repeat(cuantos, cuantos) - 1)
        px, py = x[quien, 0] * (1 - u) + x[quien, 1] * u, y[quien, 0] * (1 - u) + y[quien, 1] * u
        zz = 1 / ((1 - u) / z[quien, 0] + u / z[quien, 1])
        fx, fy = np.floor(px).astype(np.int64), np.floor(py).astype(np.int64)
        buenos = (fx >= 0) & (fx < w) & (fy >= 0) & (fy < h) & (zz > desde)
        donde, zz = (fy * w + fx)[buenos], zz[buenos]
        sale[donde[zz <= plano[donde] * 1.004 + 0.004]] = True
    return sale.reshape(h, w)


def png(pixeles) -> bytes:
    h, w = pixeles.shape[:2]
    crudo = b"".join(b"\0" + fila.tobytes() for fila in pixeles)

    def trozo(clase: bytes, dato: bytes) -> bytes:
        return struct.pack(">I", len(dato)) + clase + dato + struct.pack(">I", zlib.crc32(clase + dato))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(crudo, 6)) + trozo(b"IEND", b""))


def pinta(piezas: list, contexto: list, camara: dict, foco=None, ancho: int = ANCHO, alto: int = ALTO) -> bytes:
    """El PNG. `piezas` y `contexto` son listas de (malla, color). Lo tapado de las piezas se ve a traves del gris."""
    np = _np()
    w, h = ancho * 2, alto * 2                    # al doble y luego a la mitad: sin escalones
    corte = _corte(piezas, camara, foco)
    colores = np.array([c for _, c in piezas], dtype=float)
    tinte = np.array([c or GRIS for _, c in contexto] or [GRIS], dtype=float)
    hp, lp, cp = _capa([m for m, _ in piezas], camara, w, h)
    hc, lc, cc = _capa([m for m, _ in contexto], camara, w, h, desde=corte)
    imagen = np.tile(np.array(FONDO, dtype=float), (h, w, 1))
    detras = np.isfinite(hc)
    imagen[detras] = tinte[cc[detras]] * lc[detras][:, None]
    raya = _lineas([m for m, _ in contexto], camara, w, h, hc, corte)
    imagen[_gorda(np, raya) & detras] *= 0.78
    suyo = np.isfinite(hp)
    color = np.zeros((h, w, 3))
    color[suyo] = colores[cp[suyo]] * lp[suyo][:, None]
    color[_gorda(np, _lineas([m for m, _ in piezas], camara, w, h, hp)) & suyo] *= 0.5
    delante, tapado = suyo & (hp <= hc + 0.02), suyo & (hp > hc + 0.02)
    imagen[delante] = color[delante]
    imagen[tapado] = imagen[tapado] * 0.45 + color[tapado] * 0.55
    if foco is not None:
        _marca(np, imagen, camara, foco)
    chica = imagen.reshape(alto, 2, ancho, 2, 3).mean((1, 3))
    return png(np.clip(chica + 0.5, 0, 255).astype(np.uint8))


def _gorda(np, raya):
    gorda = raya.copy()
    gorda[1:] |= raya[:-1]
    gorda[:, 1:] |= raya[:, :-1]
    return gorda


def _marca(np, imagen, camara, foco) -> None:
    """Un aro alrededor del choque."""
    h, w = imagen.shape[:2]
    ojo, hacia, lado, arriba = _base(camara)
    k = _k(camara, w)
    a, b = np.array(foco[0], dtype=float), np.array(foco[1], dtype=float)
    p = np.array([[(a, b)[i][0], (a, b)[j][1], (a, b)[m][2]] for i in (0, 1) for j in (0, 1) for m in (0, 1)]) - ojo
    z = np.maximum(p @ hacia, 0.05)
    x, y = w / 2 + (p @ lado) / z * k, h / 2 - (p @ arriba) / z * k
    cx, cy = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
    r = min(h * 0.45, max(h * 0.045, float(np.hypot(x - cx, y - cy).max()) * 1.25))
    filas, columnas = np.mgrid[0:h, 0:w]
    lejos = np.abs(np.hypot(columnas - cx, filas - cy) - r)
    imagen[lejos < h * 0.0052] = (255, 255, 255)
    imagen[lejos < h * 0.0030] = AMBAR
