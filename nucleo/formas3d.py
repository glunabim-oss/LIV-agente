"""Las formas con las que se modela un equipo: de sus medidas a puntos y caras, en milimetros.

    pila      contornos con los mismos lados, uno encima de otro: cajas y cilindros con el canto redondeado, conos
    torno     un perfil que da la vuelta: mandos, manometros, bridas, tapas abombadas
    tuberia   un recorrido con codos
    gira      una pieza inclinada
    letras    un texto, a cuadros, solo para el boceto: en SketchUp lo hace SketchUp

Cada forma sale cerrada y con todas las caras planas: dos contornos paralelos se unen siempre con trapecios.
"""
from __future__ import annotations

import math

EJES = {"x": (2, 0, 1), "y": (0, 2, 1), "z": (0, 1, 2)}     # donde cae cada coordenada (u, v, largo)
# Hacia donde mira un texto: su derecha, su arriba y hacia donde sale.
CARAS = {"frente": ((1, 0, 0), (0, 0, 1), (0, -1, 0)), "atras": ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
         "derecha": ((0, 1, 0), (0, 0, 1), (1, 0, 0)), "izquierda": ((0, -1, 0), (0, 0, 1), (-1, 0, 0)),
         "arriba": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "abajo": ((-1, 0, 0), (0, 1, 0), (0, 0, -1))}


def volumen(puntos, caras) -> float:
    total = 0.0
    for cara in caras:
        a = puntos[cara[0]]
        for i in range(1, len(cara) - 1):
            b, c = puntos[cara[i]], puntos[cara[i + 1]]
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return total / 6


def _hacia_fuera(puntos, caras):
    return [c[::-1] for c in caras] if volumen(puntos, caras) < 0 else caras


def cuartos(radio: float) -> int:
    """En cuantos trozos se hace un cuarto de vuelta."""
    return 2 if radio < 6 else 3 if radio < 25 else 4 if radio < 100 else 6


def rectangulo(a: float, b: float, radio: float = 0, mete: float = 0, trozos: int = 0) -> list[tuple]:
    """Un rectangulo de a x b desde el origen, con las esquinas redondeadas y encogido `mete` por cada lado."""
    if radio <= 0:
        return [(mete, mete), (a - mete, mete), (a - mete, b - mete), (mete, b - mete)]
    r, n, sale = max(radio - mete, 1.0), trozos or cuartos(radio), []
    for (cx, cy), desde in zip(((a - mete - r, mete + r), (a - mete - r, b - mete - r), (mete + r, b - mete - r), (mete + r, mete + r)),
                               (-90, 0, 90, 180)):
        for k in range(n + 1):
            t = math.radians(desde + 90 * k / n)
            sale.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return sale


def redondo(diametro: float, lados: int) -> list[tuple]:
    return [(diametro / 2 * math.cos(2 * math.pi * k / lados), diametro / 2 * math.sin(2 * math.pi * k / lados)) for k in range(lados)]


def escalones(largo: float, canto: float) -> list[tuple[float, float]]:
    """Por donde pasa un canto redondeado en las dos puntas: (cuanto se mete, a que altura)."""
    if canto <= 0:
        return [(0.0, 0.0), (0.0, largo)]
    n = cuartos(canto)
    sube = [(canto * (1 - math.sin(math.pi / 2 * k / n)), canto * (1 - math.cos(math.pi / 2 * k / n))) for k in range(n + 1)]
    return sube + [(m, largo - w) for m, w in reversed(sube)]


def pila(secciones, eje: str, en) -> tuple[list, list]:
    """Contornos con los mismos puntos, cada uno a su altura: [(contorno, altura), ...]."""
    n, puntos, caras = len(secciones[0][0]), [], []
    for contorno, w in secciones:
        for u, v in contorno:
            suelto = (u, v, w)
            puntos.append([round(en[i] + suelto[EJES[eje][i]], 4) for i in range(3)])
    for s in range(len(secciones) - 1):
        caras += [[s * n + k, s * n + (k + 1) % n, (s + 1) * n + (k + 1) % n, (s + 1) * n + k] for k in range(n)]
    fin = (len(secciones) - 1) * n
    caras += [list(range(n - 1, -1, -1)), list(range(fin, fin + n))]
    return puntos, _hacia_fuera(puntos, caras)


def torno(perfil, eje: str, en) -> tuple[list, list]:
    """[(radio, altura), ...] de una punta a la otra, dando la vuelta alrededor del eje."""
    mayor = max(r for r, _ in perfil)
    lados = 12 if mayor < 6 else 24 if mayor < 200 else 48
    puntos, caras, anillos = [], [], []

    def pone(u, v, w):
        suelto = (u, v, w)
        puntos.append([round(en[i] + suelto[EJES[eje][i]], 4) for i in range(3)])
        return len(puntos) - 1
    for r, w in perfil:
        anillos.append([pone(0, 0, w)] if r == 0 else [pone(u, v, w) for u, v in redondo(2 * r, lados)])
    for a, b in zip(anillos, anillos[1:]):
        for k in range(lados):
            q = (k + 1) % lados
            if len(a) == 1:
                caras.append([a[0], b[q], b[k]])
            elif len(b) == 1:
                caras.append([a[k], a[q], b[0]])
            else:
                caras.append([a[k], a[q], b[q], b[k]])
    if len(anillos[0]) > 1:
        caras.append(anillos[0][::-1])
    if len(anillos[-1]) > 1:
        caras.append(list(anillos[-1]))
    return puntos, _hacia_fuera(puntos, caras)


# ───── Tuberias ─────────────────────────────────────────────

def _resta(a, b):
    return [p - q for p, q in zip(a, b)]


def _suma(a, b, k=1.0):
    return [p + q * k for p, q in zip(a, b)]


def _punto(a, b):
    return sum(p * q for p, q in zip(a, b))


def _cruz(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _uno(a):
    largo = math.sqrt(_punto(a, a))
    return [p / largo for p in a]


def _vuelta(v, eje, angulo):
    """Un vector girado alrededor de otro (de largo uno)."""
    c, s = math.cos(angulo), math.sin(angulo)
    return [v[i] * c + _cruz(eje, v)[i] * s + eje[i] * _punto(eje, v) * (1 - c) for i in range(3)]


def codos(recorrido, radio: float, minimo: float):
    """El recorrido con sus esquinas en curva: los anillos [(centro, direccion)], o en que esquina no cabe el codo."""
    van = [_uno(_resta(b, a)) for a, b in zip(recorrido, recorrido[1:])]
    largos = [math.dist(a, b) for a, b in zip(recorrido, recorrido[1:])]
    dobla = [math.acos(max(-1.0, min(1.0, _punto(a, b)))) for a, b in zip(van, van[1:])]
    anillos = [(list(recorrido[0]), van[0])]
    for n, angulo in enumerate(dobla, 1):
        if angulo < math.radians(1):
            continue
        if angulo > math.radians(170):
            return None, n
        # Lo que cabe: de cada lado, la mitad si alli hay otro codo.
        cabe = min(largos[n - 1] * (0.5 if n > 1 else 0.98), largos[n] * (0.5 if n < len(dobla) else 0.98))
        r = min(radio, cabe / math.tan(angulo / 2))
        if r < minimo:
            return None, n
        eje = _uno(_cruz(van[n - 1], van[n]))
        empieza = _suma(recorrido[n], van[n - 1], -r * math.tan(angulo / 2))
        centro = _suma(empieza, _cruz(eje, van[n - 1]), r)
        trozos = max(2, math.ceil(math.degrees(angulo) / 22.5))
        for k in range(trozos + 1):
            g = angulo * k / trozos
            anillos.append((_suma(centro, _vuelta(_resta(empieza, centro), eje, g)), _vuelta(van[n - 1], eje, g)))
    anillos.append((list(recorrido[-1]), van[-1]))
    limpios = [anillos[0]]
    for centro, hacia in anillos[1:]:
        if math.dist(centro, limpios[-1][0]) > 0.3:
            limpios.append((centro, hacia))
    return limpios, 0


def tuberia(anillos, diametro: float) -> tuple[list, list]:
    lados = 12 if diametro < 30 else 16 if diametro < 80 else 24
    hacia = anillos[0][1]
    u = _uno(_cruz(hacia, (0, 0, 1) if abs(hacia[2]) < 0.9 else (1, 0, 0)))
    puntos, caras = [], []
    for centro, va in anillos:
        eje = _cruz(hacia, va)
        if _punto(eje, eje) > 1e-12:              # la referencia dobla con el tubo: si no, se retuerce
            u = _vuelta(u, _uno(eje), math.acos(max(-1.0, min(1.0, _punto(hacia, va)))))
        hacia, v = va, _cruz(va, u)
        for a, b in redondo(diametro, lados):
            puntos.append([round(centro[i] + u[i] * a + v[i] * b, 4) for i in range(3)])
    for s in range(len(anillos) - 1):
        caras += [[s * lados + k, s * lados + (k + 1) % lados, (s + 1) * lados + (k + 1) % lados, (s + 1) * lados + k] for k in range(lados)]
    fin = (len(anillos) - 1) * lados
    caras += [list(range(lados - 1, -1, -1)), list(range(fin, fin + lados))]
    return puntos, _hacia_fuera(puntos, caras)


def gira(puntos, grados, en) -> list:
    """Girar una pieza alrededor de su punto: primero sobre x, luego y, luego z."""
    sale = [_resta(p, en) for p in puntos]
    for eje, g in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), grados):
        if g:
            sale = [_vuelta(p, eje, math.radians(g)) for p in sale]
    return [[round(q, 4) for q in _suma(p, en)] for p in sale]


# ───── Las letras del boceto ──────────────────────────────────────

_LETRAS = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110", "C": "01111 10000 10000 10000 10000 10000 01111",
    "D": "11110 10001 10001 10001 10001 10001 11110", "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01111 10000 10000 10011 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001", "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100", "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001", "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000", "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100", "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100", "W": "10001 10001 10001 10101 10101 11011 10001", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111", "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110", "2": "01110 10001 00001 00110 01000 10000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110", "6": "01110 10000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000", "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00001 01110",
    "-": "00000 00000 00000 11111 00000 00000 00000", "+": "00000 00100 00100 11111 00100 00100 00000", ".": "00000 00000 00000 00000 00000 01100 01100",
    "/": "00001 00001 00010 00100 01000 10000 10000", "°": "01100 10010 10010 01100 00000 00000 00000", "%": "11001 11001 00010 00100 01000 10011 10011",
    ":": "00000 01100 01100 00000 01100 01100 00000", " ": "00000 00000 00000 00000 00000 00000 00000"}


def letras(texto: str, alto: float, cara: str, en, relieve: float) -> tuple[list, list]:
    """El texto a cuadros, centrado en `en` y mirando hacia `cara`. `alto` es el de una mayuscula."""
    derecha, arriba, fuera = CARAS[cara]
    lado, puntos, caras = alto / 7, [], []
    ancho = (len(texto) * 6 - 1) * lado
    for i, letra in enumerate(texto.upper().translate(str.maketrans("ÁÉÍÓÚÜÑ", "AEIOUUN"))):
        for fila, dibujo in enumerate(_LETRAS.get(letra, "11111 10001 10001 10001 10001 10001 11111").split()):
            for col, punto in enumerate(dibujo):
                if punto == "1":
                    x, y = (i * 6 + col) * lado - ancho / 2, (6 - fila) * lado - alto / 2
                    base = len(puntos)
                    for u, v in ((x, y), (x + lado, y), (x + lado, y + lado), (x, y + lado)):
                        puntos.append([en[j] + derecha[j] * u + arriba[j] * v + fuera[j] * relieve for j in range(3)])
                    caras.append([base, base + 1, base + 2, base + 3])
    return puntos, caras


# ───── Contornos a mano ─────────────────────────────────────────

def esquinas(perfil) -> list[tuple]:
    """[a, b] es una esquina viva; [a, b, radio], redondeada con ese radio (o con el que quepa)."""
    n, sale = len(perfil), []
    for i, p in enumerate(perfil):
        radio = p[2] if len(p) > 2 else 0
        if radio <= 0:
            sale.append((p[0], p[1]))
            continue
        antes, luego = perfil[i - 1], perfil[(i + 1) % n]
        la, lb = math.dist(antes[:2], p[:2]), math.dist(luego[:2], p[:2])
        ua, ub = [(antes[k] - p[k]) / la for k in (0, 1)], [(luego[k] - p[k]) / lb for k in (0, 1)]
        angulo = math.acos(max(-1.0, min(1.0, ua[0] * ub[0] + ua[1] * ub[1])))
        if angulo > math.radians(178) or angulo < math.radians(2):
            sale.append((p[0], p[1]))
            continue
        # De cada lado, la parte que le toca: la mitad si la otra esquina tambien se redondea.
        cabe = min(la * (0.5 if len(antes) > 2 and antes[2] > 0 else 1), lb * (0.5 if len(luego) > 2 and luego[2] > 0 else 1)) * 0.999
        lejos = min(radio / math.tan(angulo / 2), cabe)
        r = lejos * math.tan(angulo / 2)
        medio = [ua[k] + ub[k] for k in (0, 1)]
        largo = math.hypot(*medio)
        centro = [p[k] + medio[k] / largo * r / math.sin(angulo / 2) for k in (0, 1)]
        a = [p[k] + ua[k] * lejos - centro[k] for k in (0, 1)]
        b = [p[k] + ub[k] * lejos - centro[k] for k in (0, 1)]
        gira_ = math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])
        trozos = max(2, math.ceil(abs(gira_) / (math.pi / 2) * cuartos(r) * 1.5))
        for k in range(trozos + 1):
            t = gira_ * k / trozos
            sale.append((centro[0] + a[0] * math.cos(t) - a[1] * math.sin(t), centro[1] + a[0] * math.sin(t) + a[1] * math.cos(t)))
    return sale


def area(perfil) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(perfil, perfil[1:] + perfil[:1])) / 2


def encoge(perfil, mete: float) -> list[tuple] | None:
    """El contorno metido hacia dentro, lado a lado. None si algun lado desaparece."""
    if mete <= 0:
        return list(perfil)
    signo, n, sale = (1 if area(perfil) > 0 else -1), len(perfil), []
    van = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(perfil, perfil[1:] + perfil[:1])]
    van = [(x / math.hypot(x, y), y / math.hypot(x, y)) for x, y in van]
    for i, p in enumerate(perfil):
        a, b = van[i - 1], van[i]
        na, nb = (-a[1] * signo, a[0] * signo), (-b[1] * signo, b[0] * signo)
        k = 1 + na[0] * nb[0] + na[1] * nb[1]
        if k < 0.15:
            return None                           # una punta tan afilada no se puede meter
        sale.append((p[0] + (na[0] + nb[0]) * mete / k, p[1] + (na[1] + nb[1]) * mete / k))
    for i in range(n):
        x, y = sale[(i + 1) % n][0] - sale[i][0], sale[(i + 1) % n][1] - sale[i][1]
        if x * van[i][0] + y * van[i][1] < 0.1:
            return None
    return sale
