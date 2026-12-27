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


def tuberia(anillos, diametro: float, seccion=None, cerrado: bool = False) -> tuple[list, list]:
    """Un contorno que sigue los anillos: redondo o, con `seccion`, el que sea (a lo ancho, a lo alto). Cerrado: vuelve al principio."""
    lados = len(seccion) if seccion else 12 if diametro < 30 else 16 if diametro < 80 else 24
    hacia = anillos[0][1]
    u = _uno(_cruz(hacia, (0, 0, 1) if abs(hacia[2]) < 0.9 else (0, 1, 0) if seccion else (1, 0, 0)))
    puntos, caras = [], []
    for centro, va in anillos:
        eje = _cruz(hacia, va)
        if _punto(eje, eje) > 1e-12:              # la referencia dobla con el tubo: si no, se retuerce
            u = _vuelta(u, _uno(eje), math.acos(max(-1.0, min(1.0, _punto(hacia, va)))))
        hacia, v = va, _cruz(va, u)
        for a, b in seccion or redondo(diametro, lados):
            puntos.append([round(centro[i] + u[i] * a + v[i] * b, 4) for i in range(3)])
    if cerrado:                                   # el ultimo anillo es el primero otra vez
        del puntos[-lados:]
    todos = len(puntos)
    for s in range(len(anillos) - 1):
        caras += [[s * lados + k, s * lados + (k + 1) % lados, ((s + 1) * lados + (k + 1) % lados) % todos, ((s + 1) * lados + k) % todos]
                  for k in range(lados)]
    if cerrado:
        return puntos, _hacia_fuera(puntos, caras)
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


def letras(texto: str, alto: float, cara: str, en, relieve: float, gira_: float = 0) -> tuple[list, list]:
    """El texto a cuadros, centrado en `en` y mirando hacia `cara`. `alto` es el de una mayuscula."""
    derecha, arriba, fuera = CARAS[cara]
    if gira_:
        g = math.radians(gira_)
        derecha, arriba = (tuple(a * math.cos(g) + b * math.sin(g) for a, b in zip(derecha, arriba)),
                           tuple(b * math.cos(g) - a * math.sin(g) for a, b in zip(derecha, arriba)))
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


# ───── Agujeros, transiciones y esferas ──────────────────────────────

def _cruce(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _dentro(p, a, b, c) -> bool:
    return _cruce(a, b, p) >= -1e-9 and _cruce(b, c, p) >= -1e-9 and _cruce(c, a, p) >= -1e-9


def dentro(p, contorno) -> bool:
    cuenta = False
    for a, b in zip(contorno, contorno[1:] + contorno[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            cuenta = not cuenta
    return cuenta


def tapa(contorno, huecos) -> list[list[int]] | None:
    """Los triangulos de un contorno con agujeros: indices sobre todos los puntos seguidos. None si no sale.

    El contorno va al derecho y los huecos al reves. Cada hueco se une al borde por un puente y luego se van cortando orejas."""
    puntos = list(contorno) + [p for h in huecos for p in h]
    va, desde, sitios = list(range(len(contorno))), len(contorno), []
    for h in huecos:
        sitios.append(list(range(desde, desde + len(h))))
        desde += len(h)

    def libre(a, b, lineas):
        for c, d in lineas:
            if len({a, b, c, d}) < 4 or puntos[c] in (puntos[a], puntos[b]) or puntos[d] in (puntos[a], puntos[b]):
                continue
            pa, pb, pc, pd = puntos[a], puntos[b], puntos[c], puntos[d]
            if _cruce(pa, pb, pc) * _cruce(pa, pb, pd) <= 0 and _cruce(pc, pd, pa) * _cruce(pc, pd, pb) <= 0:
                return False
        return True
    for n, h in sorted(enumerate(sitios), key=lambda s: -max(puntos[i][0] for i in s[1])):
        k = max(range(len(h)), key=lambda i: puntos[h[i]][0])
        lineas = list(zip(va, va[1:] + va[:1])) + [x for m in sitios for x in zip(m, m[1:] + m[:1])]
        cerca = sorted(range(len(va)), key=lambda i: math.dist(puntos[va[i]], puntos[h[k]]))

        def cabe(i):
            # El puente tiene que salir hacia dentro del contorno, tambien si ese punto ya tiene otro puente.
            antes, este, luego, va_a = puntos[va[i - 1]], puntos[va[i]], puntos[va[(i + 1) % len(va)]], puntos[h[k]]
            izq, der = _cruce(este, luego, va_a) > 0, _cruce(antes, este, va_a) > 0
            return (izq and der) if _cruce(antes, este, luego) > 0 else (izq or der)
        i = next((i for i in cerca if cabe(i) and libre(va[i], h[k], lineas)), None)
        if i is None:
            return None
        va = va[:i + 1] + h[k:] + h[:k + 1] + va[i:]
    sale, atasco = [], 0
    while len(va) > 3 and atasco < len(va):
        mejor = None
        for i in range(len(va)):
            a, b, c = va[i - 1], va[i], va[(i + 1) % len(va)]
            pa, pb, pc = puntos[a], puntos[b], puntos[c]
            alto = _cruce(pa, pb, pc)
            if alto <= 1e-7 or any(_dentro(puntos[q], pa, pb, pc) for q in va if puntos[q] not in (pa, pb, pc)):
                continue
            # La oreja menos afilada: SketchUp no hace caras como agujas.
            calidad = alto / max(math.dist(pa, pb), math.dist(pb, pc), math.dist(pa, pc)) ** 2
            if mejor is None or calidad > mejor[0]:
                mejor = calidad, i, [a, b, c]
        if mejor is None:
            return None
        sale.append(mejor[2])
        va.pop(mejor[1])
    return sale + [va] if len(va) == 3 and _cruce(*(puntos[i] for i in va)) > 1e-9 else None


def con_huecos(contorno, huecos, largo: float, eje: str, en) -> tuple[list, list] | None:
    """Un contorno levantado, con agujeros que lo atraviesan: bridas, placas, rejillas."""
    contorno = contorno if area(contorno) > 0 else contorno[::-1]
    huecos = [h if area(h) < 0 else h[::-1] for h in huecos]
    triangulos = tapa(contorno, huecos)
    if triangulos is None:
        return None
    planos = contorno + [p for h in huecos for p in h]
    n, puntos = len(planos), []
    for w in (0, largo):
        for u, v in planos:
            suelto = (u, v, w)
            puntos.append([round(en[i] + suelto[EJES[eje][i]], 4) for i in range(3)])
    caras = [t[::-1] for t in triangulos] + [[i + n for i in t] for t in triangulos]
    desde = 0
    for anillo in [contorno] + huecos:
        m = len(anillo)
        caras += [[desde + k, desde + (k + 1) % m, desde + (k + 1) % m + n, desde + k + n] for k in range(m)]
        desde += m
    return puntos, _hacia_fuera(puntos, caras)


def reparte(contorno, cuantos: int) -> list[tuple]:
    """El mismo contorno con mas puntos, conservando los suyos: parte siempre el lado mas largo."""
    sale = list(contorno)
    while len(sale) < cuantos:
        i = max(range(len(sale)), key=lambda k: math.dist(sale[k], sale[(k + 1) % len(sale)]))
        a, b = sale[i], sale[(i + 1) % len(sale)]
        sale.insert(i + 1, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    return sale


def transicion(uno, otro, largo: float, eje: str, en) -> tuple[list, list]:
    """De un contorno a otro distinto: una reduccion, o un ducto rectangular que acaba en redondo."""
    uno, otro = ([p for p in (c if area(c) > 0 else c[::-1])] for c in (uno, otro))
    n = max(len(uno), len(otro), 24)
    uno, otro = reparte(uno, n), reparte(otro, n)

    def angulos(c):
        x, y = (sum(p[i] for p in c) / len(c) for i in (0, 1))
        ancho, alto = (max(p[i] for p in c) - min(p[i] for p in c) for i in (0, 1))
        return [((p[0] - x) / ancho, (p[1] - y) / alto) for p in c]
    a, b = angulos(uno), angulos(otro)
    gira_ = min(range(n), key=lambda s: sum(math.dist(a[k], b[(k + s) % n]) ** 2 for k in range(n)))
    otro = otro[gira_:] + otro[:gira_]
    puntos = []
    for contorno, w in ((uno, 0), (otro, largo)):
        for u, v in contorno:
            suelto = (u, v, w)
            puntos.append([round(en[i] + suelto[EJES[eje][i]], 4) for i in range(3)])
    caras = [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
    for k in range(n):
        q = (k + 1) % n
        caras += [[k, q, q + n], [k, q + n, k + n]]
    return puntos, _hacia_fuera(puntos, caras)


def esfera(medidas, en) -> tuple[list, list]:
    """Una esfera o un huevo, centrado en su punto: meridianos y paralelos, con caras planas."""
    a, b, c = (m / 2 for m in medidas)
    pasos = 12 if max(a, b, c) > 12 else 6
    perfil = [(math.sin(math.pi * k / pasos), -math.cos(math.pi * k / pasos)) for k in range(pasos + 1)]
    perfil[0], perfil[-1] = (0, -1.0), (0, 1.0)
    puntos, caras = torno([(r * 100, h * 100) for r, h in perfil], "z", (0, 0, 0))
    # torno elige sus lados por el tamano: con radio 100 son 24. Los planos siguen planos al estirar.
    return [[round(en[0] + p[0] * a / 100, 4), round(en[1] + p[1] * b / 100, 4), round(en[2] + p[2] * c / 100, 4)] for p in puntos], caras


def _suave(alturas, valores, w: float) -> float:
    """Por donde pasa a la altura w una curva que toca todos los valores sin pasarse de ellos (cubica monotona)."""
    n = len(alturas)
    pasos = [alturas[k + 1] - alturas[k] for k in range(n - 1)]
    sube = [(valores[k + 1] - valores[k]) / pasos[k] for k in range(n - 1)]
    m = [sube[0]] + [0.0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(sube, sube[1:])] + [sube[-1]]
    k = next((k for k in range(n - 1) if w <= alturas[k + 1]), n - 2)
    t, h = (w - alturas[k]) / pasos[k], pasos[k]
    return ((2 * t ** 3 - 3 * t ** 2 + 1) * valores[k] + (t ** 3 - 2 * t ** 2 + t) * h * m[k]
            + (3 * t ** 2 - 2 * t ** 3) * valores[k + 1] + (t ** 3 - t ** 2) * h * m[k + 1])


def piel(secciones, eje: str, en, trozos: int) -> tuple[list, list]:
    """Una sola superficie que pasa por varios contornos distintos, cada uno a su altura: [(contorno, altura), ...]."""
    alturas = [w for _, w in secciones]
    hechos = [c if area(c) > 0 else c[::-1] for c, _ in secciones]
    n = max(24, *(len(c) for c in hechos))
    if len({len(c) for c in hechos}) > 1:
        hechos = [reparte(c, n) for c in hechos]
    while len(hechos[0]) < n:                     # el mismo lado en todos, para que casen
        i = max(range(len(hechos[0])), key=lambda k: sum(math.dist(c[k], c[(k + 1) % len(c)]) for c in hechos))
        for c in hechos:
            a, b = c[i], c[(i + 1) % len(c)]
            c.insert(i + 1, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))

    def sueltos(c):
        x, y = (sum(p[i] for p in c) / n for i in (0, 1))
        ancho, alto = (max(p[i] for p in c) - min(p[i] for p in c) for i in (0, 1))
        return [((p[0] - x) / ancho, (p[1] - y) / alto) for p in c]
    casados = [hechos[0]]
    for c in hechos[1:]:
        a, b = sueltos(casados[-1]), sueltos(c)
        gira_ = min(range(n), key=lambda s: sum(math.dist(a[k], b[(k + s) % n]) ** 2 for k in range(n)))
        casados.append(c[gira_:] + c[:gira_])
    capas = [alturas[k] + (alturas[k + 1] - alturas[k]) * t / trozos for k in range(len(alturas) - 1) for t in range(trozos)] + [alturas[-1]]
    puntos = []
    for w in capas:
        for k in range(n):
            suelto = (*(_suave(alturas, [c[k][i] for c in casados], w) if trozos > 1 else casados[alturas.index(w)][k][i] for i in (0, 1)), w)
            puntos.append([round(en[i] + suelto[EJES[eje][i]], 4) for i in range(3)])
    fin = (len(capas) - 1) * n
    caras = [list(range(n - 1, -1, -1)), list(range(fin, fin + n))]
    for s in range(len(capas) - 1):
        for k in range(n):
            q = (k + 1) % n
            caras += [[s * n + k, s * n + q, (s + 1) * n + q], [s * n + k, (s + 1) * n + q, (s + 1) * n + k]]
    return puntos, _hacia_fuera(puntos, caras)
