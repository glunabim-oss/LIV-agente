"""Las cuentas de un Excel, hechas sin Excel: para decir a que pasa un total al cambiar una celda.

Sabe las operaciones y las funciones corrientes de una hoja de cargas o de un presupuesto. Quien la
usa no se fia a ciegas: primero comprueba que con los datos de antes da lo mismo que guardo Excel, y
solo entonces cree lo que da con los nuevos (ver `edita_excel`). Lo que no sabe, lo dice con `NoSe`.
"""
from __future__ import annotations

import math
import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal


class NoSe(Exception):
    """Una formula que aqui no se sabe hacer."""


class Mal(Exception):
    """Un error de Excel (#DIV/0!, #N/A...) como resultado."""


FICHA = re.compile(r"""\s*(?:
    (?P<texto>"(?:[^"]|"")*") |
    (?P<numero>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?(?![\w.(!:])) |
    (?P<sitio>(?:(?:'(?:[^']|'')+'|[^\W\d][\w.]*)!)?
        (?:\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6}(?::\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6})?|\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|\$?[1-9]\d{0,6}:\$?[1-9]\d{0,6})(?![\w.(!])) |
    (?P<funcion>[^\W\d][\w.]*)\s*\( |
    (?P<nombre>[^\W\d][\w.]*) |
    (?P<signo><=|>=|<>|[-+*/^&=<>%(),:])
)""", re.X)
SUELTO = re.compile(r"(\$?)([A-Za-z]{1,3})(\$?)([1-9]\d{0,6})")
FILAS, COLUMNAS = 1_048_576, 16_384


def columna(letras: str) -> int:
    n = 0
    for letra in letras.upper():
        n = n * 26 + ord(letra) - 64
    return n


def letras(n: int) -> str:
    out = ""
    while n > 0:
        n, resto = divmod(n - 1, 26)
        out = chr(65 + resto) + out
    return out


def fichas(formula: str) -> list[tuple[str, str]]:
    sale, i = [], 0
    formula = formula.rstrip()
    while i < len(formula):
        m = FICHA.match(formula, i)
        if not m or m.end() == i:
            raise NoSe(formula[i:i + 10])
        sale.append((m.lastgroup, m.group(m.lastgroup)))
        i = m.end()
    return sale


def desplaza(formula: str, filas: int, columnas: int) -> str:
    """La misma formula escrita `filas` mas abajo y `columnas` mas a la derecha: lo que no lleva $ se mueve."""
    def mueve(m):
        c = columna(m.group(2)) + (0 if m.group(1) else columnas)
        f = int(m.group(4)) + (0 if m.group(3) else filas)
        if not (1 <= c <= COLUMNAS and 1 <= f <= FILAS):
            raise NoSe("fuera de la hoja")
        return f"{m.group(1)}{letras(c)}{m.group(3)}{f}"

    sale, i = [], 0
    while i < len(formula):
        m = FICHA.match(formula, i)
        if not m or m.end() == i:
            raise NoSe(formula[i:i + 10])
        trozo = formula[i:m.end()]
        if m.lastgroup == "sitio":
            dicho = m.group("sitio")
            hoja, _, donde = dicho.rpartition("!")
            if not SUELTO.match(donde):
                raise NoSe("filas o columnas enteras")
            trozo = trozo.replace(dicho, (hoja + "!" if hoja else "") + SUELTO.sub(mueve, donde))
        sale.append(trozo)
        i = m.end()
    return "".join(sale)


# ───── De texto a arbol ─────────────────────────────────────────

class Rango:
    __slots__ = ("hoja", "f1", "c1", "f2", "c2")

    def __init__(self, hoja, f1, c1, f2, c2):
        self.hoja, self.f1, self.c1, self.f2, self.c2 = hoja, min(f1, f2), min(c1, c2), max(f1, f2), max(c1, c2)

    @property
    def una(self) -> bool:
        return self.f1 == self.f2 and self.c1 == self.c2


def _sitio(dicho: str, hoja: str) -> Rango:
    suya, _, donde = dicho.rpartition("!")
    if suya:
        hoja = suya[1:-1].replace("''", "'") if suya.startswith("'") else suya
    a, _, b = donde.replace("$", "").partition(":")
    b = b or a
    if a.isalpha():
        return Rango(hoja, 1, columna(a), FILAS, columna(b))
    if a.isdigit():
        return Rango(hoja, int(a), 1, int(b), COLUMNAS)
    ma, mb = SUELTO.fullmatch(a), SUELTO.fullmatch(b)
    return Rango(hoja, int(ma.group(4)), columna(ma.group(2)), int(mb.group(4)), columna(mb.group(2)))


PESO = {"=": 1, "<>": 1, "<": 1, ">": 1, "<=": 1, ">=": 1, "&": 2, "+": 3, "-": 3, "*": 4, "/": 4, "^": 5}


class _Lector:
    def __init__(self, formula: str, hoja: str, nombres: dict):
        self.f, self.i, self.hoja, self.nombres = fichas(formula), 0, hoja, nombres
        self.hondo = 0

    def mira(self):
        return self.f[self.i] if self.i < len(self.f) else ("fin", "")

    def toma(self, signo=None):
        ficha = self.mira()
        if signo is not None and ficha != ("signo", signo):
            raise NoSe(f"falta {signo}")
        self.i += 1
        return ficha

    def todo(self):
        arbol = self.expresion(0)
        if self.i != len(self.f):
            raise NoSe("sobra algo")
        return arbol

    def expresion(self, desde):
        self.hondo += 1
        if self.hondo > 60:
            raise NoSe("demasiado anidada")
        izquierda = self.unidad()
        while True:
            clase, signo = self.mira()
            if clase != "signo" or PESO.get(signo, 0) <= desde:
                break
            self.i += 1
            izquierda = ("op", signo, izquierda, self.expresion(PESO[signo]))
        self.hondo -= 1
        return izquierda

    def unidad(self):
        clase, dicho = self.toma()
        if clase == "signo" and dicho in "+-":
            suyo = self.unidad()                   # en Excel el menos va antes que la potencia: -2^2 = 4
            return ("menos", suyo) if dicho == "-" else ("mas", suyo)
        if clase == "signo" and dicho == "(":
            arbol = self.expresion(0)
            self.toma(")")
        elif clase == "texto":
            arbol = ("vale", dicho[1:-1].replace('""', '"'))
        elif clase == "numero":
            arbol = ("vale", float(dicho))
        elif clase == "sitio":
            arbol = ("sitio", _sitio(dicho, self.hoja))
        elif clase == "funcion":
            nombre = dicho.upper().removeprefix("_XLFN.")
            args = []
            if self.mira() == ("signo", ")"):
                self.i += 1
            else:
                while True:
                    args.append(("vale", None) if self.mira() in (("signo", ","), ("signo", ")")) else self.expresion(0))
                    cierra = self.toma()
                    if cierra == ("signo", ")"):
                        break
                    if cierra != ("signo", ","):
                        raise NoSe("falta una coma")
            if nombre not in HACE and nombre not in ("IF", "IFERROR", "IFNA", "IFS", "CHOOSE"):
                raise NoSe(nombre)
            arbol = ("funcion", nombre, args)
        elif clase == "nombre" and dicho.upper() in ("TRUE", "FALSE"):
            arbol = ("vale", dicho.upper() == "TRUE")
        elif clase == "nombre" and dicho.lower() in self.nombres:
            suyo = self.nombres[dicho.lower()]
            dentro = _Lector(suyo, self.hoja, {})
            if any(c == "sitio" and "!" not in d for c, d in dentro.f):
                raise NoSe("un nombre sin hoja")
            arbol = dentro.todo()
        else:
            raise NoSe(dicho)
        while self.mira() == ("signo", "%"):
            self.i += 1
            arbol = ("ciento", arbol)
        return arbol


def arbol(formula: str, hoja: str, nombres: dict | None = None):
    return _Lector(formula, hoja, nombres or {}).todo()


def sitios(nodo) -> list[Rango]:
    """Las celdas que mira una formula."""
    if nodo[0] == "sitio":
        return [nodo[1]]
    sale = []
    for parte in nodo[1:]:
        if isinstance(parte, tuple):
            sale += sitios(parte)
        elif isinstance(parte, list):
            for una in parte:
                sale += sitios(una)
    return sale


# ───── Las cuentas ──────────────────────────────────────────────

def _num(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, float):
        return v
    if isinstance(v, list):
        raise NoSe("un rango donde va un numero")
    raise NoSe("un texto en una cuenta")           # Excel a veces lo convierte y a veces no


def _hay(v: float) -> float:
    if isinstance(v, complex) or math.isnan(v) or math.isinf(v):
        raise Mal("#NUM!")
    return v


def _texto(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        raise NoSe("verdadero o falso como texto")
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        raise NoSe("un decimal como texto")        # el separador depende del PC
    return v


def _cierto(v) -> bool:
    if isinstance(v, str):
        raise NoSe("un texto como condicion")
    return bool(_num(v))


def _compara(a, b) -> int:
    if a is None:
        a = "" if isinstance(b, str) else False if isinstance(b, bool) else 0.0
    if b is None:
        b = "" if isinstance(a, str) else False if isinstance(a, bool) else 0.0
    orden = lambda v: 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0
    if orden(a) != orden(b):
        return -1 if orden(a) < orden(b) else 1
    if isinstance(a, str):
        a, b = a.casefold(), b.casefold()
    return (a > b) - (a < b)


def _condicion(dicho):
    """Lo que escribe la gente en SUMAR.SI: ">5", "<>x", "EN*", 12."""
    if isinstance(dicho, str):
        signo, resto = re.match(r"(<=|>=|<>|=|<|>)?(.*)", dicho, re.S).groups()
        try:
            numero = float(resto) if resto.strip() else None
        except ValueError:
            numero = None
        if numero is not None:
            prueba = {"<": lambda v: v < numero, ">": lambda v: v > numero, "<=": lambda v: v <= numero, ">=": lambda v: v >= numero}.get(signo)
            if prueba:
                return lambda v: isinstance(v, float) and prueba(v)
            igual = lambda v: isinstance(v, float) and v == numero
            return (lambda v: not igual(v)) if signo == "<>" else igual
        if signo in ("<", ">", "<=", ">="):
            raise NoSe("comparar textos")
        if not resto:
            return (lambda v: v not in (None, "")) if signo == "<>" else (lambda v: v in (None, ""))
        patron = re.compile("".join({"*": ".*", "?": "."}.get(t, re.escape(t.lstrip("~") or t)) for t in re.findall(r"~[*?~]|.", resto, re.S)),
                            re.I | re.S)
        encaja = lambda v: isinstance(v, str) and bool(patron.fullmatch(v))
        return (lambda v: not encaja(v)) if signo == "<>" else encaja
    if dicho is None:
        raise NoSe("condicion vacia")
    return lambda v: type(v) is type(dicho) and v == dicho


def _redondea(n: float, cifras: float, como) -> float:
    n, cifras = _num(n), int(_num(cifras))
    if abs(cifras) > 12 or abs(n) > 1e15:
        raise NoSe("demasiadas cifras")
    return float(Decimal(repr(n)).quantize(Decimal(1).scaleb(-cifras), rounding=como))


def _numeros(args) -> list[float]:
    """Los numeros de unos argumentos como los cuenta SUMA: en un rango, los textos y vacios no cuentan."""
    sale = []
    for a in args:
        if isinstance(a, list):
            sale += [v for fila in a for v in fila if isinstance(v, float)]
        else:
            sale.append(_num(a))
    return sale


def _llano(a) -> list:
    return [v for fila in a for v in fila] if isinstance(a, list) else [a]


def _media(ns):
    if not ns:
        raise Mal("#DIV/0!")
    return math.fsum(ns) / len(ns)


def _si_conjunto(pares):
    if len(pares) % 2:
        raise NoSe("condiciones sueltas")
    zonas = [(_llano(pares[i]), _condicion(pares[i + 1])) for i in range(0, len(pares), 2)]
    if len({len(z) for z, _ in zonas}) != 1:
        raise NoSe("rangos distintos")
    return [i for i in range(len(zonas[0][0])) if all(prueba(z[i]) for z, prueba in zonas)]


def _suma_si(zona, condicion, suma=None):
    suma = zona if suma is None else suma
    a, b = _llano(zona), _llano(suma)
    if len(a) != len(b):
        raise NoSe("rangos distintos")
    prueba = _condicion(condicion)
    return [v for k, v in zip(a, b) if prueba(k) and isinstance(v, float)]


def _suma_productos(*args):
    zonas = [_llano(a) for a in args]
    if len({len(z) for z in zonas}) != 1:
        raise NoSe("rangos distintos")
    return math.fsum(math.prod(v if isinstance(v, float) else 0.0 for v in fila) for fila in zip(*zonas))


def _coincide(que, zona, como=1.0):
    lista, como = _llano(zona), _num(como)
    if como == 0:
        prueba = _condicion(que if not isinstance(que, str) else "=" + que)
        for i, v in enumerate(lista):
            if prueba(v):
                return float(i + 1)
        raise Mal("#N/A")
    if como != 1:
        raise NoSe("de mayor a menor")
    sitio = 0
    for i, v in enumerate(lista):
        if v is None or type(v) is not type(que):
            continue
        if _compara(v, que) > 0:
            break
        sitio = i + 1
    if not sitio:
        raise Mal("#N/A")
    return float(sitio)


def _buscarv(que, zona, k, aprox=True, tumbada=False):
    zona = zona if isinstance(zona, list) else [[zona]]
    zona = [list(f) for f in zip(*zona)] if tumbada else zona
    k = int(_num(k))
    if not zona or not 1 <= k <= len(zona[0]):
        raise Mal("#REF!")
    return zona[int(_coincide(que, [[f[0]] for f in zona], 1.0 if _cierto(aprox) else 0.0)) - 1][k - 1]


def _indice(zona, f, c=None):
    zona = zona if isinstance(zona, list) else [[zona]]
    f, c = int(_num(f)), None if c is None else int(_num(c))
    if c is None:
        f, c = (1, f) if len(zona) == 1 else (f, 1)
    if f < 1 or c < 1:
        raise NoSe("una fila entera")
    if f > len(zona) or c > len(zona[0]):
        raise Mal("#REF!")
    return zona[f - 1][c - 1]


def _mediana(ns):
    if not ns:
        raise Mal("#NUM!")
    ns = sorted(ns)
    m = len(ns) // 2
    return ns[m] if len(ns) % 2 else (ns[m - 1] + ns[m]) / 2


def _esimo(zona, k, mayor):
    ns, k = sorted(_numeros([zona]), reverse=mayor), int(_num(k))
    if not 1 <= k <= len(ns):
        raise Mal("#NUM!")
    return ns[k - 1]


def _divide(a, b):
    if b == 0:
        raise Mal("#DIV/0!")
    return a / b


def _multiplo(n, paso, arriba):
    n, paso = _num(n), _num(paso)
    if n < 0 or paso <= 0:
        raise NoSe("multiplos de negativos")
    veces = round(n / paso, 9)
    return (math.ceil(veces) if arriba else math.floor(veces)) * paso


def _subtotal(k, *zonas):
    raise NoSe("subtotal")                         # se salta otros subtotales y filas filtradas: aqui no se ve


def _logicos(args):
    vistos = [v for a in args for v in _llano(a) if v is not None and not (isinstance(a, list) and isinstance(v, str))]
    if not vistos:
        raise Mal("#VALUE!")
    return [_cierto(v) for v in vistos]


def _raiz(n):
    if _num(n) < 0:
        raise Mal("#NUM!")
    return math.sqrt(_num(n))


def _log(n, base=10.0):
    if _num(n) <= 0 or _num(base) <= 0 or _num(base) == 1:
        raise Mal("#NUM!")
    return math.log(_num(n)) / math.log(_num(base))


HACE = {
    "SUM": lambda *a: math.fsum(_numeros(a)), "AVERAGE": lambda *a: _media(_numeros(a)),
    "MIN": lambda *a: min(_numeros(a), default=0.0), "MAX": lambda *a: max(_numeros(a), default=0.0),
    "PRODUCT": lambda *a: math.prod(_numeros(a)), "MEDIAN": lambda *a: _mediana(_numeros(a)),
    "COUNT": lambda *a: float(sum(isinstance(v, float) for z in a for v in _llano(z))),
    "COUNTA": lambda *a: float(sum(v is not None for z in a for v in _llano(z))),
    "COUNTBLANK": lambda a: float(sum(v in (None, "") for v in _llano(a))),
    "COUNTIF": lambda z, c: float(sum(map(_condicion(c), _llano(z)))),
    "COUNTIFS": lambda *a: float(len(_si_conjunto(a))),
    "SUMIF": lambda z, c, s=None: math.fsum(_suma_si(z, c, s)), "AVERAGEIF": lambda z, c, s=None: _media(_suma_si(z, c, s)),
    "SUMIFS": lambda s, *a: math.fsum(v for v in (_llano(s)[i] for i in _si_conjunto(a)) if isinstance(v, float)),
    "AVERAGEIFS": lambda s, *a: _media([v for v in (_llano(s)[i] for i in _si_conjunto(a)) if isinstance(v, float)]),
    "SUMPRODUCT": _suma_productos,
    "ROUND": lambda n, c=0.0: _redondea(n, c, ROUND_HALF_UP), "ROUNDUP": lambda n, c=0.0: _redondea(n, c, ROUND_UP),
    "ROUNDDOWN": lambda n, c=0.0: _redondea(n, c, ROUND_DOWN), "TRUNC": lambda n, c=0.0: _redondea(n, c, ROUND_DOWN),
    "CEILING": lambda n, p: _multiplo(n, p, True), "FLOOR": lambda n, p: _multiplo(n, p, False),
    "INT": lambda n: float(math.floor(_num(n))), "ABS": lambda n: abs(_num(n)), "SQRT": _raiz,
    "SIGN": lambda n: float((_num(n) > 0) - (_num(n) < 0)),
    "POWER": lambda a, b: _potencia(_num(a), _num(b)), "EXP": lambda n: math.exp(_num(n)), "PI": lambda: math.pi,
    "LN": lambda n: _log(n, math.e), "LOG": _log, "LOG10": _log,
    "MOD": lambda a, b: _num(a) - _num(b) * math.floor(_divide(_num(a), _num(b))),
    "SIN": lambda n: math.sin(_num(n)), "COS": lambda n: math.cos(_num(n)), "TAN": lambda n: math.tan(_num(n)),
    "RADIANS": lambda n: math.radians(_num(n)), "DEGREES": lambda n: math.degrees(_num(n)),
    "AND": lambda *a: all(_logicos(a)), "OR": lambda *a: any(_logicos(a)), "NOT": lambda v: not _cierto(v),
    "ISBLANK": lambda v: v is None, "ISNUMBER": lambda v: isinstance(v, float), "ISTEXT": lambda v: isinstance(v, str),
    "VLOOKUP": _buscarv, "HLOOKUP": lambda q, z, k, a=True: _buscarv(q, z, k, a, tumbada=True),
    "INDEX": _indice, "MATCH": _coincide, "SUBTOTAL": _subtotal,
    "LARGE": lambda z, k: _esimo(z, k, True), "SMALL": lambda z, k: _esimo(z, k, False),
    "CONCATENATE": lambda *a: "".join(map(_texto, a)), "CONCAT": lambda *a: "".join(_texto(v) for z in a for v in _llano(z)),
    "LEFT": lambda t, n=1.0: _texto(t)[:int(_num(n))], "RIGHT": lambda t, n=1.0: _texto(t)[-int(_num(n)):] if _num(n) >= 1 else "",
    "MID": lambda t, d, n: _texto(t)[int(_num(d)) - 1:int(_num(d)) - 1 + int(_num(n))], "LEN": lambda t: float(len(_texto(t))),
    "UPPER": lambda t: _texto(t).upper(), "LOWER": lambda t: _texto(t).lower(), "TRIM": lambda t: re.sub(r" +", " ", _texto(t)).strip(" "),
    "TRUE": lambda: True, "FALSE": lambda: False,
}


def _potencia(a, b):
    if a == 0 and b <= 0:
        raise Mal("#DIV/0!" if b < 0 else "#NUM!")
    return _hay(a ** b)


def _una(v):
    """Un rango de una sola celda vale como esa celda; uno mayor donde va un valor, no se sabe."""
    if isinstance(v, list):
        if len(v) == 1 and len(v[0]) == 1:
            return v[0][0]
        raise NoSe("un rango donde va un valor")
    return v


ZONAS = {"SUM", "AVERAGE", "MIN", "MAX", "PRODUCT", "MEDIAN", "COUNT", "COUNTA", "COUNTBLANK", "SUMPRODUCT", "AND", "OR",
         "CONCAT", "SUBTOTAL"}
# De las demas, que argumentos son rangos (contando desde 0); el resto son valores sueltos.
CUALES = {"COUNTIF": (0,), "SUMIF": (0, 2), "AVERAGEIF": (0, 2), "VLOOKUP": (1,), "HLOOKUP": (1,), "INDEX": (0,), "MATCH": (1,),
          "LARGE": (0,), "SMALL": (0,)}


def calcula(nodo, mira):
    """El valor de un arbol. `mira(rango)` da las celdas: una lista de filas, y Mal si alguna es un error."""
    clase = nodo[0]
    if clase == "vale":
        return nodo[1]
    if clase == "sitio":
        return mira(nodo[1])
    if clase in ("menos", "mas", "ciento"):
        v = _num(_una(calcula(nodo[1], mira)))
        return -v if clase == "menos" else v / 100 if clase == "ciento" else v
    if clase == "op":
        signo, a, b = nodo[1], _una(calcula(nodo[2], mira)), _una(calcula(nodo[3], mira))
        if signo in ("=", "<>", "<", ">", "<=", ">="):
            c = _compara(a, b)
            return {"=": c == 0, "<>": c != 0, "<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0}[signo]
        if signo == "&":
            return _texto(a) + _texto(b)
        a, b = _num(a), _num(b)
        return _hay(a + b if signo == "+" else a - b if signo == "-" else a * b if signo == "*" else
                    _divide(a, b) if signo == "/" else _potencia(a, b))
    nombre, args = nodo[1], nodo[2]
    if nombre == "IF":
        if not 2 <= len(args) <= 3:
            raise NoSe("SI con otros argumentos")
        elegida = args[1] if _cierto(_una(calcula(args[0], mira))) else args[2] if len(args) == 3 else ("vale", False)
        v = _una(calcula(elegida, mira))
        return 0.0 if v is None else v
    if nombre in ("IFERROR", "IFNA"):
        try:
            v = _una(calcula(args[0], mira))
            return 0.0 if v is None else v
        except Mal as mal:
            if nombre == "IFNA" and str(mal) != "#N/A":
                raise
            v = _una(calcula(args[1], mira)) if len(args) > 1 else None
            return "" if v is None else v
    if nombre == "IFS":
        for i in range(0, len(args) - 1, 2):
            if _cierto(_una(calcula(args[i], mira))):
                return _una(calcula(args[i + 1], mira))
        raise Mal("#N/A")
    if nombre == "CHOOSE":
        k = int(_num(_una(calcula(args[0], mira))))
        if not 1 <= k < len(args):
            raise Mal("#VALUE!")
        return _una(calcula(args[k], mira))
    dados = [calcula(a, mira) for a in args]
    if nombre in ("COUNTIFS", "SUMIFS", "AVERAGEIFS"):
        zona = (lambda i: i % 2 == 0) if nombre == "COUNTIFS" else (lambda i: i == 0 or i % 2 == 1)
    elif nombre in ZONAS:
        zona = lambda i: True
    else:
        zona = lambda i: i in CUALES.get(nombre, ())
    dados = [v if zona(i) else _una(v) for i, v in enumerate(dados)]
    try:
        v = HACE[nombre](*dados)
    except (TypeError, OverflowError, IndexError) as exc:
        raise NoSe(nombre) from exc
    except ValueError as exc:
        raise NoSe(nombre) from exc
    v = _una(v)
    return 0.0 if v is None else _hay(v) if isinstance(v, float) else v
