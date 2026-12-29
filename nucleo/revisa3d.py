"""Lo que un modelo tiene mal como conjunto, visto con la geometria y no a ojo: antes de ensenarlo y sin gastar a Claude.

Cada pieza suelta ya sale cerrada (sketchup_mcp._solido). Lo que falla al juntarlas es otra cosa, y en una imagen pequena no se
ve: una que se queda en el aire, otra enterrada dentro de la de al lado, dos caras en el mismo plano (en SketchUp parpadean), la
misma puesta dos veces, o unas medidas que no son las de la ficha. Aqui se dice cual es, cuanto y hacia donde.

Son avisos para quien dibuja: una pieza separada puede estarlo a proposito. Las medidas de la ficha no: o cuadran o no.
"""
from __future__ import annotations

import math
from collections import Counter

from . import formas3d, malla3d
from .boceto3d import _cruz, _normal, _uno
from .malla3d import _por

TOCA = 0.6                  # a menos de esto, dos piezas se tocan
PLANO = 0.05                # a menos de esto, dos caras estan en el mismo plano
FINO = 0.0254               # una milesima de pulgada: por debajo, SketchUp junta los puntos
SOLAPE = 25.0               # milimetros cuadrados de dos caras juntas que ya se ven parpadear
CUENTAS = 4_500_000         # comprobaciones entre triangulos, como mucho: unos segundos
HACIA = (("a la izquierda", "a la derecha"), ("por delante", "por detrás"), ("por debajo", "por encima"))
COTAS = 30                  # medidas de la ficha que se comprueban, como mucho


def _menos(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _caja(puntos):
    return [min(p[k] for p in puntos) for k in range(3)], [max(p[k] for p in puntos) for k in range(3)]


class _Harta(Exception):
    """Son demasiadas comprobaciones: se deja donde este y se dice."""


class _Copia:
    __slots__ = ("de", "puntos", "caras", "caja", "opaca", "color", "_tres")

    def __init__(self, p: dict, salto):
        self.de, self.caras, self.color = p["de"], p["caras"], p["color"]
        self.opaca = p.get("opacidad", 1.0) >= malla3d.MEDIO
        self.puntos = [(q[0] + salto[0], q[1] + salto[1], q[2] + salto[2]) for q in p["puntos"]]
        self.caja, self._tres = _caja(self.puntos), None

    @property
    def tres(self) -> list:
        """Sus triangulos, cada uno con su caja."""
        if self._tres is None:
            self._tres = []
            for cara in self.caras:
                for t in malla3d._parte(list(cara), self.puntos, _normal([self.puntos[i] for i in cara])):
                    suyo = tuple(self.puntos[i] for i in t)
                    self._tres.append((suyo, _caja(suyo)))
        return self._tres


def _bloque(p: dict) -> dict:
    """Un texto se dibuja como trazos en su cara de delante: para saber si se apoya, cuenta el bloque entero hasta donde nace."""
    sale = formas3d.CARAS[p["cara"]][2]
    a, b = _caja(p["puntos"])
    for k in range(3):                            # la cara de atras queda a `relieve` hacia dentro
        a[k], b[k] = min(a[k], a[k] - sale[k] * p["relieve"]), max(b[k], b[k] - sale[k] * p["relieve"])
    puntos = [(x, y, z) for z in (a[2], b[2]) for x, y in ((a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1]))]
    return {**p, "puntos": puntos, "caras": [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]}


def _se_cruzan(a, b, aire=0.0) -> bool:
    return all(a[0][k] <= b[1][k] + aire and b[0][k] <= a[1][k] + aire for k in range(3))


# ───── Distancias ─────────────────────────────────────────────────────────

def _mas_cerca(p, t):
    """El punto de un triangulo mas cercano a `p`."""
    a, b, c = t
    ab, ac, ap = _menos(b, a), _menos(c, a), _menos(p, a)
    d1, d2 = _por(ab, ap), _por(ac, ap)
    if d1 <= 0 and d2 <= 0:
        return a
    bp = _menos(p, b)
    d3, d4 = _por(ab, bp), _por(ac, bp)
    if d3 >= 0 and d4 <= d3:
        return b
    vc = d1 * d4 - d3 * d2
    if vc <= 0 <= d1 and d3 <= 0:
        k = d1 / (d1 - d3) if d1 != d3 else 0.0
        return a[0] + ab[0] * k, a[1] + ab[1] * k, a[2] + ab[2] * k
    cp = _menos(p, c)
    d5, d6 = _por(ab, cp), _por(ac, cp)
    if d6 >= 0 and d5 <= d6:
        return c
    vb = d5 * d2 - d1 * d6
    if vb <= 0 <= d2 and d6 <= 0:
        k = d2 / (d2 - d6) if d2 != d6 else 0.0
        return a[0] + ac[0] * k, a[1] + ac[1] * k, a[2] + ac[2] * k
    va = d3 * d6 - d5 * d4
    if va <= 0 and d4 >= d3 and d5 >= d6:
        k = (d4 - d3) / ((d4 - d3) + (d5 - d6)) if (d4 - d3) + (d5 - d6) else 0.0
        return b[0] + (c[0] - b[0]) * k, b[1] + (c[1] - b[1]) * k, b[2] + (c[2] - b[2]) * k
    todo = va + vb + vc
    if not todo:
        return a
    v, w = vb / todo, vc / todo
    return a[0] + ab[0] * v + ac[0] * w, a[1] + ab[1] * v + ac[1] * w, a[2] + ab[2] * v + ac[2] * w


def _corta(p, hacia, t):
    """A que altura de la linea que sale de `p` esta el triangulo, o None."""
    e, f = _menos(t[1], t[0]), _menos(t[2], t[0])
    h = _cruz(hacia, f)
    a = _por(e, h)
    if abs(a) < 1e-12:
        return None
    s = _menos(p, t[0])
    u = _por(s, h) / a
    if u < 0 or u > 1:
        return None
    q = _cruz(s, e)
    v = _por(hacia, q) / a
    if v < 0 or u + v > 1:
        return None
    return _por(f, q) / a


def _entre_lados(a, b, c, d) -> float:
    """Lo que hay entre dos aristas."""
    u, v, r = _menos(b, a), _menos(d, c), _menos(a, c)
    uu, vv, vr, ur, uv = _por(u, u), _por(v, v), _por(v, r), _por(u, r), _por(u, v)
    if uu < 1e-12 or vv < 1e-12:
        return math.inf
    baja = uu * vv - uv * uv
    s = min(1.0, max(0.0, (uv * vr - ur * vv) / baja)) if baja > 1e-9 else 0.0
    t = (uv * s + vr) / vv
    if t < 0:
        t, s = 0.0, min(1.0, max(0.0, -ur / uu))
    elif t > 1:
        t, s = 1.0, min(1.0, max(0.0, (uv - ur) / uu))
    return math.dist([p + q * s for p, q in zip(a, u)], [p + q * t for p, q in zip(c, v)])


RAYO = _uno((0.4142, 0.7321, 0.5406))        # torcido a proposito: que no roce ninguna arista


class _Mira:
    def __init__(self, copias):
        self.copias, self.quedan = copias, CUENTAS // 3

    def cuenta(self, cuantas: int) -> None:
        self.quedan -= cuantas
        if self.quedan < 0:
            raise _Harta

    def dentro(self, p, de: _Copia) -> bool:
        if any(not de.caja[0][k] <= p[k] <= de.caja[1][k] for k in range(3)):
            return False
        self.cuenta(len(de.tres))
        return sum(1 for t, _ in de.tres if (_corta(p, RAYO, t) or 0) > 1e-9) % 2 == 1

    def tocan(self, a: _Copia, b: _Copia) -> bool:
        if self.dentro(a.puntos[0], b) or self.dentro(b.puntos[0], a):
            return True
        zona = [max(p, q) - TOCA for p, q in zip(a.caja[0], b.caja[0])], [min(p, q) + TOCA for p, q in zip(a.caja[1], b.caja[1])]
        ta, tb = ([(t, c) for t, c in x.tres if _se_cruzan(c, zona)] for x in (a, b))
        for unos, otros in ((ta, tb), (tb, ta)):
            for p in {p for t, _ in unos for p in t}:
                if any(p[k] < zona[0][k] or p[k] > zona[1][k] for k in range(3)):
                    continue
                self.cuenta(len(otros))
                if any(all(c[0][k] - TOCA <= p[k] <= c[1][k] + TOCA for k in range(3)) and math.dist(p, _mas_cerca(p, t)) <= TOCA for t, c in otros):
                    return True
        lados = [{tuple(sorted((t[i], t[i - 1]))) for t, _ in x for i in range(3)} for x in (ta, tb)]
        for suyos, otros in ((lados[0], tb), (lados[1], ta)):
            for p, q in suyos:
                caja = _caja((p, q))
                hacia = _menos(q, p)
                self.cuenta(len(otros))
                if any(_se_cruzan(caja, c) and 0 <= (-1 if (k := _corta(p, hacia, t)) is None else k) <= 1 for t, c in otros):
                    return True
        cajas = [(p, q, _caja((p, q))) for p, q in lados[1]]
        for p, q in lados[0]:
            caja = _caja((p, q))
            self.cuenta(len(cajas))
            if any(_se_cruzan(caja, c, TOCA) and _entre_lados(p, q, r, s) <= TOCA for r, s, c in cajas):
                return True
        return False

    def hueco(self, a: _Copia, otras) -> tuple[float, str, str]:
        """Lo que le falta para llegar a la mas cercana: cuanto, de cual y hacia donde esta."""
        def lejos(b):
            return math.dist([0, 0, 0], [max(0.0, a.caja[0][k] - b.caja[1][k], b.caja[0][k] - a.caja[1][k]) for k in range(3)])
        mejor = (math.inf, "", (0, 0, 0))
        for b in sorted(otras, key=lejos)[:3]:
            if lejos(b) >= mejor[0]:
                break
            for x, y, signo in ((a, b, 1), (b, a, -1)):
                puntos = x.puntos[::max(1, len(x.puntos) // 150)]
                self.cuenta(len(puntos) * len(y.tres))
                for p in puntos:
                    for t, _ in y.tres:
                        q = _mas_cerca(p, t)
                        if (d := math.dist(p, q)) < mejor[0]:
                            mejor = (d, b.de, tuple(signo * (m - n) for m, n in zip(p, q)))
        d, de, va = mejor
        k = max(range(3), key=lambda k: abs(va[k]))
        return d, de, HACIA[k][va[k] > 0]


# ───── Lo que se busca ────────────────────────────────────────────────────

def _sueltas(mira: _Mira) -> list[dict]:
    copias = mira.copias
    grupo = list(range(len(copias)))

    def raiz(n):
        while grupo[n] != n:
            grupo[n] = grupo[grupo[n]]
            n = grupo[n]
        return n
    orden = sorted(range(len(copias)), key=lambda n: copias[n].caja[0][0])
    for i, a in enumerate(orden):
        for b in orden[i + 1:]:
            if copias[b].caja[0][0] > copias[a].caja[1][0] + TOCA:
                break
            if raiz(a) != raiz(b) and _se_cruzan(copias[a].caja, copias[b].caja, TOCA) and mira.tocan(copias[a], copias[b]):
                grupo[raiz(a)] = raiz(b)
    grupos: dict[int, list] = {}
    for n in range(len(copias)):
        grupos.setdefault(raiz(n), []).append(copias[n])

    def bulto(suyas):
        a, b = _caja([p for c in suyas for p in c.caja])
        return (b[0] - a[0]) * (b[1] - a[1]) * (b[2] - a[2])
    todos = sorted(grupos.values(), key=bulto, reverse=True)
    cuerpo, visto = [c for g in todos[:1] for c in g], {}
    for suyas in todos[1:]:
        for c in suyas:
            visto.setdefault(c.de, []).append((suyas, c))
    avisos = []
    for de, casos in visto.items():
        d, otra, donde = min((mira.hueco(c, cuerpo) for _, c in casos[:3]), key=lambda h: h[0])
        cuantas = f"«{de}»" if len(casos) == 1 else f"{len(casos)} de «{de}»"
        junto = sorted({x.de for suyas, _ in casos for x in suyas} - {de})
        avisos.append({"pieza": de, "que": "suelta", "dice": f"{cuantas} no {'toca' if len(casos) == 1 else 'tocan'} el resto: queda a {_mm(d)} de «{otra}», {donde}"
                       + (" (junto con " + ", ".join(f"«{x}»" for x in junto[:4]) + ")" if junto else "") + ".",
                       "haz": "Acércala, o ponle lo que la sujeta; si va separada a propósito, déjala."})
    return avisos


def _enterradas(mira: _Mira) -> list[dict]:
    dentro, cuantas, suelo = {}, Counter(c.de for c in mira.copias), min(c.caja[0][2] for c in mira.copias)
    for a in mira.copias:
        for b in mira.copias:
            if a is b or not b.opaca or a.de == b.de or any(a.caja[0][k] < b.caja[0][k] - PLANO or a.caja[1][k] > b.caja[1][k] + PLANO for k in range(3)):
                continue
            if all(mira.dentro(p, b) or _pegado(mira, p, b) for p in _muestra(a)):
                # Por donde le falta menos para asomar. Por el suelo no cuenta: ahi no se ve.
                falta = min([(a.caja[0][k] - b.caja[0][k], HACIA[k][0]) for k in range(3) if k < 2 or b.caja[0][2] > suelo + PLANO]
                            + [(b.caja[1][k] - a.caja[1][k], HACIA[k][1]) for k in range(3)], key=lambda f: f[0])
                dentro.setdefault(a.de, []).append((b.de, *falta))
                break
    avisos = []
    for de, casos in dentro.items():
        otra, d, donde = min(casos, key=lambda c: c[1])
        if d <= PLANO and next(c.color for c in mira.copias if c.de == de) != next(c.color for c in mira.copias if c.de == otra):
            continue                              # a ras: se ve, y parpadea. Lo dice _mismo_plano
        cual = f"«{de}» está entera" if cuantas[de] == 1 else f"{len(casos)} de «{de}» están enteras"
        avisos.append({"pieza": de, "que": "enterrada", "dice": f"{cual} dentro de «{otra}» y no se {'ve' if cuantas[de] == 1 else 'ven'}.",
                       "haz": f"Por donde menos le falta para asomar es {donde}: {_mm(max(0.0, d))}. Sácala, o quítala si no se tiene que ver."})
    return avisos


def _muestra(c: _Copia):
    """Sus esquinas y, entre ellas, unos cuantos puntos: una lama con las dos puntas metidas en el marco se ve por en medio."""
    yield from dict.fromkeys(c.puntos)
    for t, _ in c.tres:
        yield tuple(sum(p[k] for p in t) / 3 for k in range(3))
        for i in range(3):
            if math.dist(t[i], t[i - 1]) > 4:
                for m in (0.25, 0.5, 0.75):
                    yield tuple(t[i][k] + (t[i - 1][k] - t[i][k]) * m for k in range(3))


def _pegado(mira: _Mira, p, de: _Copia) -> bool:
    mira.cuenta(len(de.tres))
    return any(math.dist(p, _mas_cerca(p, t)) <= PLANO for t, c in de.tres if all(c[0][k] - PLANO <= p[k] <= c[1][k] + PLANO for k in range(3)))


def _recorta(uno, otro) -> float:
    """Lo que tienen en comun dos triangulos de un mismo plano, en milimetros cuadrados."""
    def area(q):
        return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1])) / 2
    if area(uno) < 0:
        uno = uno[::-1]
    if area(otro) < 0:
        otro = otro[::-1]
    queda = list(uno)
    for a, b in zip(otro, otro[1:] + otro[:1]):
        lado = [(b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) for p in queda]
        nuevo = []
        for i, p in enumerate(queda):
            j = i - 1
            if (lado[i] >= 0) != (lado[j] >= 0):
                k = lado[j] / (lado[j] - lado[i])
                nuevo.append((queda[j][0] + (p[0] - queda[j][0]) * k, queda[j][1] + (p[1] - queda[j][1]) * k))
            if lado[i] >= 0:
                nuevo.append(p)
        queda = nuevo
        if len(queda) < 3:
            return 0.0
    return area(queda)


def _mismo_plano(mira: _Mira) -> list[dict]:
    suelo = min(c.caja[0][2] for c in mira.copias)
    planos: dict[tuple, list] = {}
    for c in mira.copias:
        for t, caja in c.tres:
            n = _cruz(_menos(t[1], t[0]), _menos(t[2], t[0]))
            doble = math.sqrt(_por(n, n))
            if doble < 2:
                continue
            n = (n[0] / doble, n[1] / doble, n[2] / doble)
            d = _por(n, t[0])
            if n[2] < -0.999 and d >= -suelo - PLANO:         # la cara de apoyo no se ve
                continue
            planos.setdefault(tuple(round(v, 2) + 0.0 for v in n), []).append((d, n, t, caja, c))
    juntas: dict[tuple, float] = {}
    for suyos in planos.values():
        suyos.sort(key=lambda s: s[0])
        for i, (d, n, t, caja, c) in enumerate(suyos):
            for e, m, otro, suya, o in suyos[i + 1:]:
                if e - d > PLANO:
                    break
                if o.de == c.de or o.color == c.color or _por(n, m) < 0.99999 or not _se_cruzan(caja, suya, PLANO):
                    continue
                u = _uno(_cruz(n, (0.0, 0.0, 1.0) if abs(n[2]) < 0.9 else (1.0, 0.0, 0.0)))
                v = _cruz(n, u)
                mira.cuenta(4)
                area = _recorta([(_por(p, u), _por(p, v)) for p in t], [(_por(p, u), _por(p, v)) for p in otro])
                if area > 0:
                    k = tuple(sorted((c.de, o.de)))
                    juntas[k] = juntas.get(k, 0.0) + area
    return [{"pieza": a, "que": "mismo plano", "dice": f"«{a}» y «{b}» comparten cara en el mismo plano ({_cm(area)}): en SketchUp parpadean.",
             "haz": "Adelanta una de las dos 1 mm."}
            for (a, b), area in sorted(juntas.items(), key=lambda j: -j[1]) if area > SOLAPE]


def _repetidas(copias) -> list[dict]:
    vistas, avisos = {}, []
    for c in copias:
        clave = tuple(sorted((round(p[0], 1) + 0.0, round(p[1], 1) + 0.0, round(p[2], 1) + 0.0) for p in c.puntos))
        otra = vistas.setdefault(clave, c)
        if otra is not c and not any(a["pieza"] == c.de for a in avisos):
            avisos.append({"pieza": c.de, "que": "repetida", "dice": (f"«{c.de}» y «{otra.de}» son la misma pieza en el mismo sitio" if otra.de != c.de else
                                                                      f"«{c.de}» está dos veces en el mismo sitio") + ".",
                           "haz": "Quita una."})
    return avisos


def _finas(piezas) -> list[dict]:
    """Las que SketchUp no cerraria: aristas mas cortas de lo que admite, caras torcidas o un lado sin su pareja."""
    avisos = []
    for p in piezas:
        puntos, lados, mal = p["puntos"], Counter(), ""
        for cara in p["caras"]:
            n = _normal([puntos[i] for i in cara])
            medio = [sum(puntos[i][k] for i in cara) / len(cara) for k in range(3)]
            for a, b in zip(cara, [*cara[1:], cara[0]]):
                lados[(a, b)] += 1
                if math.dist(puntos[a], puntos[b]) < FINO:
                    mal = "tiene detalles más finos de lo que SketchUp admite"
            if any(abs(_por(_menos(puntos[i], medio), n)) > FINO for i in cara):
                mal = mal or "tiene una cara torcida"
        if any(veces != 1 or lados[(b, a)] != 1 for (a, b), veces in list(lados.items())):
            mal = mal or "no queda cerrada"
        if mal:
            avisos.append({"pieza": p["de"], "que": "fina", "dice": f"«{p['de']}» {mal}: SketchUp la dejaría abierta.",
                           "haz": "Simplifícala: menos puntos o radios mayores."})
    return avisos


# ───── Las medidas de la ficha ────────────────────────────────────────────

def _mm(v: float) -> str:
    return f"{v:.1f}".removesuffix(".0").replace(".", ",") + " mm"


def _cm(area: float) -> str:
    return f"{area / 100:.1f}".removesuffix(".0").replace(".", ",") + " cm²"


def cotas(pide: list[dict], copias) -> list[dict]:
    """Cada medida de la ficha contra lo que mide el modelo de verdad."""
    salen = []
    for c in pide:
        k = "xyz".index(c["eje"])

        def caja(nombres):
            suyas = [x.caja for x in copias if not nombres or x.de in nombres]
            return min(a[k] for a, _ in suyas), max(b[k] for _, b in suyas)
        if c.get("centro"):
            a, b = caja([c["centro"]])
            medio, (p, q) = (a + b) / 2, caja(c.get("desde") or None)
            hay = q - medio if c.get("lado") == "fin" else medio - p
        else:
            a, b = caja(c.get("piezas") or None)
            hay = b - a
        salen.append({**c, "hay": round(hay, 1), "bien": abs(hay - c["mm"]) <= max(1.0, c["mm"] * 0.005)})
    return salen


def en_claro(c: dict) -> str:
    """Una medida que no cuadra, dicha."""
    return f"{c['que']}: la ficha dice {_mm(c['mm'])} y el modelo mide {_mm(c['hay'])}"


def mira(piezas: list[dict], pide: list[dict] | None = None) -> dict:
    """`piezas`: como las da sketchup_mcp._colores. Devuelve los avisos y, si se han dicho medidas de la ficha, como quedan."""
    copias = [_Copia(p, salto) for p in (_bloque(p) if p["forma"] == "texto" else p for p in piezas) for salto in p.get("copias") or [(0, 0, 0)]]
    avisos, vista, entera = _finas([p for p in piezas if p["forma"] != "texto"]) + _repetidas(copias), _Mira(copias), True
    for busca in (_enterradas, _sueltas, _mismo_plano):
        try:
            avisos += busca(vista)
        except _Harta:
            entera = False                        # esa no se ha acabado; las demas, si
        vista.quedan = CUENTAS // 3
    return {"avisos": avisos, "cotas": cotas(pide or [], copias), "entera": entera}
