"""Lo que comparten Word y Excel para cambiar el aspecto: los colores, si una letra se lee sobre su fondo, y poner un elemento en su sitio."""
from __future__ import annotations

import re

from .cirugia import Nodo, Pieza
from .errores import Fallo

# De cada color: el tono entero, el claro (para rellenar una celda) y el oscuro.
NOMBRES = {"blanco": ("FFFFFF",) * 3, "negro": ("000000", "7F7F7F", "000000"), "gris": ("BFBFBF", "EDEDED", "595959"), "rojo": ("C00000", "F8CBAD", "7B0000"),
           "verde": ("548235", "E2EFDA", "375623"), "azul": ("2F5597", "DDEBF7", "1F3864"), "celeste": ("9DC3E6", "DDEBF7", "2E75B6"), "amarillo": ("FFD966", "FFF2CC", "BF9000"),
           "naranjo": ("F4B183", "FBE5D6", "C55A11"), "morado": ("7030A0", "E4DFEC", "3F1A5C"), "rosado": ("F4B6C2", "FBE4E9", "C2185B"), "cafe": ("8B5E3C", "EADFD5", "4E3420"),
           "beige": ("F5EBDD", "FAF5EC", "D9C7A8"), "turquesa": ("3FB8AF", "D5F0EE", "1F7A74"), "marino": ("1F3864", "D6DCE5", "14233F"), "dorado": ("C9A227", "F6ECC8", "8A6D12"), "fucsia": ("D6249F", "F9DCEF", "8E1569")}
IGUALES = {"naranja": "naranjo", "roja": "rojo", "blanca": "blanco", "negra": "negro", "amarilla": "amarillo", "morada": "morado", "violeta": "morado", "lila": "morado", "purpura": "morado",
           "rosa": "rosado", "rosada": "rosado", "marron": "cafe", "cian": "turquesa", "crema": "beige", "dorada": "dorado", "gris": "gris", "plomo": "gris", "plomos": "gris", "calipso": "turquesa"}
CLARO, OSCURO = {"claro", "clara", "clarito", "clarita", "suave", "pastel", "palido", "palida", "tenue", "bajito"}, {"oscuro", "oscura", "fuerte", "intenso", "intensa", "profundo"}
SOBRAN = {"color", "un", "una", "tono", "de", "del", "el", "la", "muy", "mas", "bien", "poco", "y"}
NADA = ("ninguno", "sin", "nada", "quitar", "automatico", "automático", "auto")


def color(dicho, que: str = "color") -> str | None:
    """Seis cifras, vacio si es «ninguno», o None si no se ha dicho."""
    if dicho in (None, ""):
        return None
    llano = " ".join(str(dicho).strip().lstrip("#").split())
    if llano.lower() in NADA:
        return ""
    if re.fullmatch(r"[0-9A-Fa-f]{6}", llano):
        return llano.upper()
    sueltas = [p for p in re.findall(r"\w+", llano.lower().translate(str.maketrans("áéíóú", "aeiou"))) if p not in SOBRAN]
    bases = [q for p in sueltas if (q := IGUALES.get(p, p)) in NOMBRES]
    if bases and all(p in CLARO | OSCURO or IGUALES.get(p, p) in NOMBRES for p in sueltas) and (len(bases) == 1 or bases == ["azul", "marino"]):
        return NOMBRES[bases[-1]][1 if CLARO & set(sueltas) else 2 if OSCURO & set(sueltas) else 0]
    raise Fallo(f"«{llano[:30]}» no es un color que entienda en `{que}`: dilo con seis cifras, como FBE5D6 (naranja claro), o «ninguno».", "HECHURA_COLOR", 400)


def nombra(cual: str) -> str:
    """Como se llama ese color, para quien no lee seis cifras: el que mas se le parece de los que LIV sabe decir."""
    r, g, b = (int(cual[k:k + 2], 16) for k in (0, 2, 4))
    lejos = lambda c: (2 * (r - int(c[:2], 16)) ** 2 + 4 * (g - int(c[2:4], 16)) ** 2 + 3 * (b - int(c[4:], 16)) ** 2)      # noqa: E731
    base, n = min(((k, n) for k, tres in NOMBRES.items() for n in range(3)), key=lambda x: (lejos(NOMBRES[x[0]][x[1]]), x[1]))
    if lejos("00B0F0") < lejos(NOMBRES[base][n]):
        return "celeste"                          # el vivo, el de la paleta de Office
    como = "" if NOMBRES[base][n] == NOMBRES[base][0] else (" claro", " oscuro")[n - 1]
    return {"marino": "azul marino", "cafe": "café"}.get(base, base) + como


def en_palabras(dicho: str) -> str:
    """Un texto con colores en cifras, con su nombre delante. Las cifras se quedan: la ventana pinta con ellas la muestra."""
    dicho = re.sub(r"\b(negrita|cursiva|subrayado) (sí|no)\b(?=[,:])", lambda m: ("en " if m[2] == "sí" and m[1] != "subrayado" else "" if m[2] == "sí" else "sin ") + m[1], dicho, flags=re.I)
    dicho = re.sub(r"(?<=\(antes )((?:[0-9A-F]{6}(?:, )?)+)(?=\))", lambda m: ", ".join("#" + c for c in m[1].split(", ")), dicho)
    return re.sub(r"#([0-9A-Fa-f]{6})\b", lambda m: f"{nombra(m[1])} #{m[1].upper()}", dicho)


def _luz(c: str) -> float:
    def canal(x):
        x = int(x, 16) / 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * canal(c[:2]) + 0.7152 * canal(c[2:4]) + 0.0722 * canal(c[4:])


def se_lee(letra: str, fondo: str) -> bool:
    a, b = sorted((_luz(letra or "000000"), _luz(fondo or "FFFFFF")))
    return (b + 0.05) / (a + 0.05) >= 3


def que_se_lea(fondo: str) -> str:
    """Negro o blanco: lo que mas se lea sobre ese fondo."""
    return "000000" if _luz(fondo or "FFFFFF") > 0.18 else "FFFFFF"


def cifra(dicho, que: str, menos: float, mas: float) -> float | None:
    if dicho in (None, ""):
        return None
    try:
        n = float(str(dicho).replace(",", "."))
    except ValueError:
        n = float("nan")
    if not menos <= n <= mas:
        raise Fallo(f"`{que}` tiene que ser un número entre {menos:g} y {mas:g}.", "HECHURA_CIFRA", 400)
    return n


def con(pieza: Pieza, nodo: Nodo | None, etiqueta: str, orden: tuple, nuevos: dict) -> bytes:
    """Ese elemento (o uno nuevo) con esos hijos dentro, cada uno donde toca: a Word y a Excel el orden les importa.

    `nuevos`: nombre -> sus bytes, o None para quitarlo. Lo demas que llevara sigue igual."""
    p = pieza.prefijo
    hay = [(h.nombre, pieza.bytes_de(h)) for h in nodo.hijos if h.nombre not in nuevos] if nodo is not None else []
    for nombre in sorted(nuevos, key=orden.index):
        if nuevos[nombre] is None:
            continue
        sitio = next((k for k, (n, _) in enumerate(hay) if n in orden and orden.index(n) > orden.index(nombre)), len(hay))
        hay.insert(sitio, (nombre, nuevos[nombre]))
    abre = pieza.crudo[nodo.ini:nodo.dentro] if nodo is not None else f"<{p}{etiqueta}>".encode()
    if abre.endswith(b"/>"):
        abre = abre[:-2].rstrip() + b">"
    return abre + b"".join(b for _, b in hay) + f"</{p}{etiqueta}>".encode()
