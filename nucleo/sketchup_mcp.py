"""El servidor MCP de SketchUp: mirar el modelo abierto, revisarlo y poner equipos en el, para LIV.

    estado            que SketchUp hay abierto y con que modelo
    mirar_modelo      los grupos y componentes, con sus medidas
    revisar_modelo    lo que esta mal: geometria suelta, no solidos, escalas, ejes, medidas raras
    ver               una imagen del modelo
    boceto            el dibujo de un equipo hecho de piezas, sin tocar el modelo: para verlo y corregirlo
    crear_equipo      ese equipo, puesto como un componente en el modelo, en milimetros
    colocar           mas copias de un componente que ya esta en el modelo
    mover, borrar     lo que esta suelto en el modelo
    guardar_copia     una copia .skp en Documentos\\LIV\\SketchUp; el archivo de la persona no se guarda

Las piezas se calculan aqui (formas3d.py: puntos y caras) y el complemento, dentro de SketchUp, solo las dibuja y
comprueba que cada una es un solido cerrado. No hay forma de mandarle codigo.

Con el complemento se habla por papeles en una carpeta de la persona, sin puertos ni red: ver
sketchup/liv_sketchup/main.rb. Tambien vale para otros asistentes: es un servidor MCP normal, por stdio.
"""
from __future__ import annotations

import itertools
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

from . import archivos, boceto3d, formas3d, malla3d, pc, revisa3d
from .formas3d import CARAS, EJES, volumen
from .errores import Fallo

VIVO = 9                          # segundos sin latir para darlo por cerrado (late cada dos)
PLAZO = 40                        # algo menos de lo que LIV espera (enlaces.llama)
PIEZAS, COPIAS, SITIOS, TRIANGULOS = 200, 600, 100, 60_000
CHICO, GRANDE = 1, 100_000        # mm de una pieza: SketchUp no hace caras de menos de un milimetro
VISTAS = ("actual", "iso", "planta", "frente", "atras", "derecha", "izquierda")
UNIDADES = {0: "pulgadas", 1: "pies", 2: "mm", 3: "cm", 4: "m"}
_NUMERO = itertools.count(1)


# ───── Los papeles ────────────────────────────────────────────

def _buzon() -> Path:
    dicho = os.environ.get("LIV_SKETCHUP_BUZON", "")
    if not dicho:
        raise Fallo("Falta instalar el complemento de SketchUp.", "SKETCHUP_SIN", 409)
    return Path(dicho)


def ventanas(buzon: Path | None = None) -> list[dict]:
    """Los SketchUp abiertos que contestan, el ultimo en latir primero."""
    salen = []
    for ruta in (buzon or _buzon()).glob("vivo-*.json"):
        try:
            dato = json.loads(ruta.read_text(encoding="utf-8"))
            if abs(time.time() - float(dato["hora"])) <= VIVO:
                salen.append(dato)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(salen, key=lambda d: d["proceso"])


def _nombre(ventana: dict) -> str:
    return ventana.get("modelo") or ("sin guardar" if ventana.get("modelo") is not None else "sin modelo")


CERRADO = "SketchUp no está abierto"


def _cual(ventana=None) -> dict:
    hay = ventanas()
    if not hay:
        raise Fallo(f"{CERRADO}, o tiene un cuadro abierto esperando. Ábrelo con un modelo y vuelve a probar.",
                    "SKETCHUP_CERRADO", 409)
    if ventana not in (None, "", 0):
        suya = [v for v in hay if str(v["proceso"]) == str(ventana)]
        if not suya:
            raise Fallo("Ese SketchUp ya no está abierto.", "SKETCHUP_VENTANA", 404)
        return suya[0]
    if len(hay) > 1:
        raise Fallo("Hay varios SketchUp abiertos: " + "; ".join(f"«{_nombre(v)}» (ventana {v['proceso']})" for v in hay)
                    + ". Di en cuál con `ventana`.", "SKETCHUP_VARIOS", 409)
    return hay[0]


def _pide(que: str, datos: dict | None = None, ventana=None, plazo: float = PLAZO) -> Any:
    donde, suyo = _buzon(), _cual(ventana)
    numero = f"{os.getpid()}x{int(time.time() * 1000) % 10**9}x{next(_NUMERO)}"
    papel, dice = donde / f"pide-{suyo['proceso']}-{numero}.json", donde / f"dice-{numero}.json"
    provisional = donde / f"{numero}.tmp"
    provisional.write_text(json.dumps({"id": numero, "hace": que, "datos": datos or {}, "caduca": time.time() + plazo},
                                      ensure_ascii=False), encoding="utf-8")
    os.replace(provisional, papel)
    fin = time.monotonic() + plazo
    while time.monotonic() < fin:
        if dice.exists():
            try:
                vuelve = json.loads(dice.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                time.sleep(0.05)
                continue
            dice.unlink(missing_ok=True)
            if vuelve.get("bien") is not True:
                raise Fallo(str(vuelve.get("dice") or "SketchUp no ha podido."), "SKETCHUP_NO", 422)
            return vuelve.get("dice")
        time.sleep(0.05)
    try:
        papel.unlink()                            # sin recoger: retirado, ya no se hara
        sin_hacer = True
    except OSError:
        sin_hacer = False
    raise Fallo("SketchUp no contesta: está ocupado o tiene un cuadro abierto. "
                + ("No ha llegado a hacerlo." if sin_hacer else "Puede que lo haya hecho: míralo antes de repetir."),
                "SKETCHUP_LENTO", 504)


def limpia() -> None:
    """Lo que quedo de otra vez."""
    for ruta in _buzon().glob("*"):
        try:
            if re.match(r"(pide|hace|dice|vista|vivo)-|.*\.tmp$", ruta.name) and time.time() - ruta.stat().st_mtime > 600:
                ruta.unlink()
            elif ruta.name.startswith("boceto-") and time.time() - ruta.stat().st_mtime > 7 * 24 * 3600:
                ruta.unlink()
        except OSError:
            continue


# ───── Las piezas: de medidas a puntos y caras ────────────────────────────

def _numero(valor, que: str, menos: float = -GRANDE, mas: float = GRANDE) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        raise Fallo(f"{que} tiene que ser un número, en milímetros.", "SKETCHUP_MEDIDA", 400)
    if not menos <= valor <= mas:
        raise Fallo(f"{que} = {valor:g} mm se sale de lo que se puede (de {menos:g} a {mas:g} mm). ¿Está en milímetros?",
                    "SKETCHUP_MEDIDA", 400)
    return float(valor)


def _tres(valor, que: str, menos: float = -10 * GRANDE, mas: float = 10 * GRANDE) -> list[float]:
    if not isinstance(valor, (list, tuple)) or len(valor) != 3:
        raise Fallo(f"{que} son tres números, [x, y, z], en milímetros.", "SKETCHUP_MEDIDA", 400)
    return [_numero(v, f"{que} ({eje})", menos, mas) for v, eje in zip(valor, "xyz")]


def _cruza(perfil) -> bool:
    """Si el contorno se toca o se corta a si mismo."""
    def lado(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    n = len(perfil)
    for i in range(n):
        for j in range(i + 1, n):
            if j in (i, i + 1) or (i, j) == (0, n - 1):
                continue
            a, b, c, d = perfil[i], perfil[(i + 1) % n], perfil[j], perfil[(j + 1) % n]
            if any(max(a[k], b[k]) < min(c[k], d[k]) or max(c[k], d[k]) < min(a[k], b[k]) for k in (0, 1)):
                continue                          # lejos: dos lados en la misma recta no se cruzan por eso
            if lado(a, b, c) * lado(a, b, d) <= 0 and lado(c, d, a) * lado(c, d, b) <= 0:
                return True
    return False


def _levanta(perfil, largo: float, eje: str, en, hueco=None) -> tuple[list, list]:
    """Un contorno (y, si es un tubo, su hueco con los mismos lados) llevado `largo` a lo largo de un eje."""
    n, puntos, caras = len(perfil), [], []
    for contorno in (perfil, hueco) if hueco else (perfil,):
        for w in (0.0, largo):
            for u, v in contorno:
                suelto = (u, v, w)
                puntos.append([round(en[i] + suelto[EJES[eje][i]], 4) for i in range(3)])
    vuelta = [(k, (k + 1) % n) for k in range(n)]
    caras += [[a, b, n + b, n + a] for a, b in vuelta]
    if hueco:
        m = 2 * n
        caras += [[m + b, m + a, m + n + a, m + n + b] for a, b in vuelta]
        caras += [[b, a, m + a, m + b] for a, b in vuelta]                       # los dos anillos, de lado a lado
        caras += [[n + a, n + b, m + n + b, m + n + a] for a, b in vuelta]
    else:
        caras += [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
    if volumen(puntos, caras) < 0:                # segun el eje, el orden sale del reves
        caras = [c[::-1] for c in caras]
    return puntos, caras


MEDIDAS = {"caja": ("medidas", "eje", "redondeo", "canto", "grosor"), "cilindro": ("diametro", "diametro_final", "largo", "eje", "canto"),
           "tubo": ("diametro", "interior", "largo", "eje"), "prisma": ("perfil", "largo", "eje", "canto", "huecos"), "esfera": ("diametro", "medidas"),
           "transicion": ("desde", "hasta", "largo", "eje"), "secciones": ("secciones", "recto", "eje"), "torno": ("perfil", "eje"),
           "tuberia": ("recorrido", "diametro", "medidas", "redondeo", "codo", "cerrado"), "texto": ("texto", "alto", "cara", "relieve", "negrita")}


def _pieza(dato: dict, n: int) -> dict:
    if not isinstance(dato, dict):
        raise Fallo("Cada pieza es un objeto con su `forma` y sus medidas.", "SKETCHUP_PIEZA", 400)
    nombre = " ".join(str(dato.get("nombre") or f"pieza {n}").split())[:60]
    forma, que = pc.plano(str(dato.get("forma") or "")).strip(), f"«{nombre}»"
    if forma not in MEDIDAS:
        raise Fallo(f"{que}: la forma es {', '.join(MEDIDAS)}.", "SKETCHUP_PIEZA", 400)
    sobran = sorted(set(dato) - {"nombre", "forma", "color", "opacidad", "repite", "en", "gira", *MEDIDAS[forma]})
    if sobran:
        raise Fallo(f"{que}: una pieza de forma {forma} no lleva {', '.join(sobran)}.", "SKETCHUP_PIEZA", 400)
    en = _tres(dato.get("en") or [0, 0, 0], f"La posición de {que}")
    eje = str(dato.get("eje") or "z").lower()
    if eje not in EJES:
        raise Fallo(f"{que}: el eje es x, y o z.", "SKETCHUP_PIEZA", 400)
    sale = {"nombre": nombre, "forma": forma}
    if forma == "texto":
        sale.update(_texto(dato, que, en))
    else:
        puntos, caras, curva = _solido(dato, forma, que, en, eje)
        if dato.get("gira") not in (None, [], [0, 0, 0]):
            puntos = formas3d.gira(puntos, _tres(dato["gira"], f"El giro de {que}", -360, 360), en)
        sale.update(puntos=puntos, caras=caras, curva=curva)
    color = dato.get("color")
    if color not in (None, ""):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color)):
            raise Fallo(f"{que}: el color va como #d9dde2.", "SKETCHUP_PIEZA", 400)
        sale["color"] = str(color).lower()
    if dato.get("opacidad") is not None:
        sale["opacidad"] = _numero(dato["opacidad"], f"La opacidad de {que}", 0.05, 1)
    copias = _copias(dato.get("repite"), que)
    if copias:
        sale["copias"] = copias
    return sale


def _en_ronda(dato, n: int) -> list[dict]:
    """Las piezas que salen de una: ella, las que se repiten a su alrededor y su otra mitad."""
    espejo = dato.get("espejo") if isinstance(dato, dict) else None
    if espejo in (None, "", False):
        return _ronda(dato, n)
    unas = _ronda({k: v for k, v in dato.items() if k != "espejo"}, n)
    que = f"«{unas[0]['nombre']}»"
    plano = espejo if isinstance(espejo, dict) else {str(espejo): 0}
    if len(plano) != 1 or not set(plano) <= {"x", "y", "z"}:
        raise Fallo(f"{que}: `espejo` es x, y o z (el plano que pasa por el 0), o {{x: 300}} si pasa por otro sitio.", "SKETCHUP_PIEZA", 400)
    if unas[0]["forma"] == "texto":
        raise Fallo(f"{que}: un texto no lleva `espejo`: saldría al revés.", "SKETCHUP_PIEZA", 400)
    (eje, donde), = plano.items()
    i, donde = "xyz".index(eje), _numero(donde, f"El espejo de {que}")

    def otra(p):
        sale = {**p, "nombre": f"{p['nombre']} (espejo)"[:60], "caras": [c[::-1] for c in p["caras"]],
                "puntos": [[round(2 * donde - v, 4) if k == i else v for k, v in enumerate(q)] for q in p["puntos"]]}
        if p.get("copias"):
            sale["copias"] = [[-v if k == i else v for k, v in enumerate(c)] for c in p["copias"]]
        return sale
    return unas + [otra(p) for p in unas]


def _ronda(dato, n: int) -> list[dict]:
    """La pieza, o las que salen de repetirla alrededor de un eje: los pernos de una brida, las aspas de un ventilador."""
    ronda = dato.get("repite") if isinstance(dato, dict) else None
    filas = []
    if isinstance(ronda, list):                   # una fila y, con ella, la vuelta
        vueltas = [r for r in ronda if isinstance(r, dict) and "alrededor" in r]
        if len(vueltas) == 1:
            filas, ronda = [r for r in ronda if r is not vueltas[0]], vueltas[0]
    if not isinstance(ronda, dict) or "alrededor" not in ronda:
        return [_pieza(dato, n)]
    una = _pieza({**{k: v for k, v in dato.items() if k != "repite"}, "repite": filas}, n)
    que = f"«{una['nombre']}»"
    if set(ronda) - {"veces", "alrededor", "centro", "grados"} or str(ronda["alrededor"]).lower() not in EJES:
        raise Fallo(f"{que}: para repetir en ronda, {{veces, alrededor: x, y o z, centro: [x, y, z], grados}}.", "SKETCHUP_PIEZA", 400)
    if una["forma"] == "texto":
        raise Fallo(f"{que}: un texto no se repite en ronda.", "SKETCHUP_PIEZA", 400)
    veces, vuelta = ronda.get("veces"), _numero(ronda.get("grados", 360), f"Los grados de {que}", -360, 360)
    if isinstance(veces, bool) or not isinstance(veces, int) or not 2 <= veces <= 120 or not vuelta:
        raise Fallo(f"{que}: `veces` es un entero de 2 a 120.", "SKETCHUP_PIEZA", 400)
    centro = _tres(ronda.get("centro") or [0, 0, 0], f"El centro de {que}")
    paso = vuelta / (veces if abs(vuelta) == 360 else veces - 1)
    giros = [[paso * k if e == str(ronda["alrededor"]).lower() else 0 for e in "xyz"] for k in range(veces)]
    return [{**una, "nombre": f"{una['nombre']} {k + 1}"[:60], "puntos": formas3d.gira(una["puntos"], g, centro),
             **({"copias": formas3d.gira(una["copias"], g, [0, 0, 0])} if una.get("copias") else {})} for k, g in enumerate(giros)]


def _contorno(dato, que: str, trozos: int = 0) -> list[tuple]:
    """Una boca o un agujero: redondo, rectangular o a mano, centrado en `en` (o en 0, 0)."""
    if not isinstance(dato, dict) or sum(k in dato for k in ("diametro", "medidas", "perfil")) != 1 or \
            set(dato) - {"diametro", "medidas", "redondeo", "perfil", "en"}:
        raise Fallo(f"{que}: un contorno lleva `diametro`, o `medidas` [a, b] (y `redondeo`), o `perfil`; y `en` [a, b], su centro.",
                    "SKETCHUP_PIEZA", 400)
    crudo = dato.get("en") or [0, 0]
    if not isinstance(crudo, (list, tuple)) or len(crudo) != 2:
        raise Fallo(f"{que}: el centro de un contorno son dos números [a, b].", "SKETCHUP_PIEZA", 400)
    x, y = (_numero(v, f"El centro de un contorno de {que}") for v in crudo)
    if "perfil" in dato:
        return [(a + x, b + y) for a, b in _perfil(dato["perfil"], que)]
    if "diametro" in dato:
        d = _numero(dato["diametro"], f"El diámetro de un contorno de {que}", 2, GRANDE)
        return [(a + x, b + y) for a, b in formas3d.redondo(d, 12 if d < 30 else 24 if d < 400 else 48)]
    lados = dato["medidas"]
    if not isinstance(lados, (list, tuple)) or len(lados) != 2:
        raise Fallo(f"{que}: las medidas de un contorno son [a, b].", "SKETCHUP_PIEZA", 400)
    a, b = (_numero(v, f"Una medida de un contorno de {que}", CHICO, GRANDE) for v in lados)
    radio = _numero(dato.get("redondeo") or 0, f"El redondeo de {que}", 0, min(a, b) / 2)
    radio = max(1.0, min(radio, min(a, b) / 2 - 0.25)) if radio or trozos else 0
    return [(u + x - a / 2, v + y - b / 2) for u, v in formas3d.rectangulo(a, b, radio, 0, trozos)]


def _huecos(crudo, perfil, que: str) -> list[list]:
    """Los agujeros de un prisma. Uno puede repetirse: {…, repite: {veces, paso: [a, b]}} o {veces, diametro} en circulo."""
    if not isinstance(crudo, list) or not 1 <= len(crudo) <= 40:
        raise Fallo(f"{que}: `huecos` es una lista de entre 1 y 40 contornos.", "SKETCHUP_PIEZA", 400)
    salen = []
    for h in crudo:
        ronda = h.get("repite") if isinstance(h, dict) else None
        uno = _contorno({k: v for k, v in h.items() if k != "repite"} if isinstance(h, dict) else h, que)
        if ronda is None:
            salen.append(uno)
            continue
        veces = ronda.get("veces") if isinstance(ronda, dict) else None
        if isinstance(veces, bool) or not isinstance(veces, int) or not 2 <= veces <= 60:
            raise Fallo(f"{que}: en `repite` de un hueco, `veces` es un entero de 2 a 60.", "SKETCHUP_PIEZA", 400)
        if "diametro" in ronda:                   # en circulo alrededor de donde estaba
            r = _numero(ronda["diametro"], f"El círculo de agujeros de {que}", 2, GRANDE) / 2
            salen += [[(a + r * math.cos(2 * math.pi * k / veces), b + r * math.sin(2 * math.pi * k / veces)) for a, b in uno] for k in range(veces)]
        else:
            paso = ronda.get("paso")
            if not isinstance(paso, (list, tuple)) or len(paso) != 2:
                raise Fallo(f"{que}: el `paso` de un hueco son dos números [a, b]; en círculo, `diametro`.", "SKETCHUP_PIEZA", 400)
            pa, pb = (_numero(v, f"El paso de un hueco de {que}") for v in paso)
            salen += [[(a + pa * k, b + pb * k) for a, b in uno] for k in range(veces)]
    if len(salen) > 150 or sum(map(len, salen)) > 1200:
        raise Fallo(f"{que}: son demasiados agujeros. Haz la rejilla con un marco y lamas repetidas.", "SKETCHUP_PIEZA", 400)
    for i, h in enumerate(salen):
        otros = salen[:i]
        if not all(formas3d.dentro(p, perfil) for p in h) or any(formas3d.dentro(p, o) for o in otros for p in h) \
                or any(formas3d.dentro(p, h) for o in otros for p in o) or any(_tocan(h, o) for o in [perfil] + otros):
            raise Fallo(f"{que}: el agujero {i + 1} se sale del contorno o se cruza con otro.", "SKETCHUP_PIEZA", 400)
    return salen


def _tocan(uno, otro) -> bool:
    lados = list(zip(otro, otro[1:] + otro[:1]))
    for a, b in zip(uno, uno[1:] + uno[:1]):
        for c, d in lados:
            if max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0]) or max(a[1], b[1]) < min(c[1], d[1]) \
                    or max(c[1], d[1]) < min(a[1], b[1]):
                continue
            if formas3d._cruce(a, b, c) * formas3d._cruce(a, b, d) <= 0 and formas3d._cruce(c, d, a) * formas3d._cruce(c, d, b) <= 0:
                return True
    return False


def _solido(dato, forma, que, en, eje) -> tuple[list, list, bool]:
    canto = _numero(dato.get("canto") or 0, f"El canto de {que}", 0, GRANDE)
    if forma == "tuberia":
        return _tuberia(dato, que, en)
    if forma == "torno":
        crudo = dato.get("perfil")
        if not isinstance(crudo, list) or not 2 <= len(crudo) <= 100 or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in crudo):
            raise Fallo(f"{que}: el perfil de un torno son entre 2 y 100 puntos [radio, altura].", "SKETCHUP_PIEZA", 400)
        perfil = [(_numero(r, f"Un radio de {que}", 0), _numero(h, f"Una altura de {que}")) for r, h in crudo]
        if any(r == 0 for r, _ in perfil[1:-1]) or any(0 < r < 0.5 for r, _ in perfil):
            raise Fallo(f"{que}: solo la primera y la última punta del perfil pueden estar en el eje (radio 0); las demás, a 0,5 mm o más.",
                        "SKETCHUP_PIEZA", 400)
        cerrado = ([(0.0, perfil[0][1])] if perfil[0][0] else []) + perfil + ([(0.0, perfil[-1][1])] if perfil[-1][0] else [])
        if any(math.dist(a, b) < 0.3 for a, b in zip(perfil, perfil[1:])) or abs(formas3d.area(cerrado)) < 1 or _cruza(cerrado):
            raise Fallo(f"{que}: el perfil se cruza consigo mismo, no encierra nada o tiene dos puntos casi juntos.", "SKETCHUP_PIEZA", 400)
        return (*formas3d.torno(perfil, eje, en), True)
    if forma == "caja":
        tres = _tres(dato.get("medidas"), f"Las medidas de {que}", CHICO, GRANDE)
        a, b, largo = (tres[EJES[eje].index(k)] for k in range(3))
        redondeo = _numero(dato.get("redondeo") or 0, f"El redondeo de {que}", 0, min(a, b) / 2)
        if redondeo:
            redondeo = max(1.0, min(redondeo, min(a, b) / 2 - 0.25))
        if dato.get("grosor") is not None:
            pared = _numero(dato["grosor"], f"El grosor de {que}", CHICO, max(CHICO, min(a, b) / 2 - 0.5))
            trozos = formas3d.cuartos(redondeo)
            return (*_levanta(formas3d.rectangulo(a, b, redondeo, 0, trozos), largo, eje, en,
                              formas3d.rectangulo(a, b, redondeo, pared, trozos)), redondeo > 0)
        canto = _cabe(canto, min(a, b, largo), que)
        return (*formas3d.pila([(formas3d.rectangulo(a, b, redondeo, m, formas3d.cuartos(redondeo)), w)
                                for m, w in formas3d.escalones(largo, canto)], eje, en), redondeo > 0 or canto > 0)
    if forma == "secciones":
        crudo = dato.get("secciones")
        if not isinstance(crudo, list) or not 2 <= len(crudo) <= 30 or any(not isinstance(c, dict) or "a" not in c for c in crudo):
            raise Fallo(f"{que}: son entre 2 y 30 secciones, cada una con `a` (su altura en el eje) y su contorno: {{a: 40, medidas: [300, 200], "
                        "redondeo: 30}.", "SKETCHUP_PIEZA", 400)
        redondas = any(c.get("redondeo") for c in crudo) and all("medidas" in c for c in crudo)
        van = sorted(((_numero(c["a"], f"Una altura de {que}"), {k: v for k, v in c.items() if k != "a"}) for c in crudo), key=lambda c: c[0])
        if any(b[0] - a[0] < CHICO for a, b in zip(van, van[1:])):
            raise Fallo(f"{que}: hay dos secciones a menos de 1 mm.", "SKETCHUP_PIEZA", 400)
        recto = bool(dato.get("recto")) or len(van) == 2
        return (*formas3d.piel([(_contorno(c, que, 5 if redondas else 0), w) for w, c in van], eje, en,
                               1 if recto else 6 if len(van) < 6 else 4 if len(van) < 12 else 2), True)
    if forma == "esfera":
        medidas = _tres(dato["medidas"], f"Las medidas de {que}", 2, GRANDE) if dato.get("medidas") else \
            [_numero(dato.get("diametro"), f"El diámetro de {que}", 2, GRANDE)] * 3
        return (*formas3d.esfera(medidas, en), True)
    largo = _numero(dato.get("largo"), f"El largo de {que}", CHICO, GRANDE)
    if forma == "transicion":
        return (*formas3d.transicion(_contorno(dato.get("desde"), que), _contorno(dato.get("hasta"), que), largo, eje, en), True)
    if forma == "prisma" and dato.get("huecos"):
        if canto:
            raise Fallo(f"{que}: con `huecos` no se puede poner `canto`.", "SKETCHUP_PIEZA", 400)
        perfil = _perfil(dato.get("perfil"), que)
        hecho = formas3d.con_huecos(perfil, _huecos(dato["huecos"], perfil, que), largo, eje, en)
        if hecho is None:
            raise Fallo(f"{que}: no me salen esos agujeros. Simplifica el contorno o haz un marco con piezas.", "SKETCHUP_PIEZA", 400)
        return (*hecho, True)
    if forma == "prisma":
        perfil = _perfil(dato.get("perfil"), que)
        capas = [(formas3d.encoge(perfil, m), w) for m, w in formas3d.escalones(largo, _cabe(canto, 2 * GRANDE, que, largo))]
        if any(c is None or _cruza(c) for c, _ in capas):
            cabe = next((c for c in (canto * k / 10 for k in range(9, 0, -1)) if c >= 0.5 and not any(
                p is None or _cruza(p) for p in (formas3d.encoge(perfil, m) for m, _ in formas3d.escalones(largo, c)))), 0)
            raise Fallo(f"{que}: un canto de {canto:g} mm no cabe en alguna esquina del perfil (una muy aguda, o redondeada con menos radio que "
                        "el canto). " + (f"Con {cabe:.1f} sí." if cabe else "Quítalo, o dale más radio a esas esquinas."), "SKETCHUP_PIEZA", 400)
        return (*formas3d.pila(capas, eje, en), True)
    diametro = _numero(dato.get("diametro"), f"El diámetro de {que}", 2, GRANDE)
    if forma == "tubo":
        interior = _numero(dato.get("interior"), f"El diámetro interior de {que}", 2, GRANDE)
        if diametro - interior < CHICO:
            raise Fallo(f"{que}: entre el diámetro ({diametro:g}) y el interior ({interior:g}) queda menos de medio milímetro de pared.",
                        "SKETCHUP_PIEZA", 400)
        lados = _lados(diametro, interior)
        return (*_levanta(formas3d.redondo(diametro, lados), largo, eje, en, formas3d.redondo(interior, lados)), True)
    final = _numero(dato.get("diametro_final") or diametro, f"El diámetro final de {que}", 2, GRANDE)
    canto = _cabe(canto, min(diametro, final, largo), que)
    lados = _lados(max(diametro, final), min(diametro, final))
    return (*formas3d.pila([(formas3d.redondo(diametro + (final - diametro) * w / largo - 2 * m, lados), w)
                            for m, w in formas3d.escalones(largo, canto)], eje, en), True)


def _lados(mayor: float, menor: float) -> int:
    return max(6, min(48 if mayor > 400 else 24, int(menor * 2)))


def _cabe(canto: float, menor: float, que: str, largo: float = 0) -> float:
    if canto and (canto > menor / 2 - 0.25 or (largo and canto > largo / 2 - 0.1)):
        raise Fallo(f"{que}: un canto de {canto:g} mm no cabe: tiene que ser menos de la mitad de su lado más corto.", "SKETCHUP_PIEZA", 400)
    return canto


def _perfil(crudo, que: str) -> list[tuple]:
    if not isinstance(crudo, list) or not 3 <= len(crudo) <= 100 or any(not isinstance(p, (list, tuple)) or len(p) not in (2, 3) for p in crudo):
        raise Fallo(f"{que}: el perfil son entre 3 y 100 puntos [a, b], o [a, b, radio] para redondear esa esquina, en milímetros.",
                    "SKETCHUP_PIEZA", 400)
    perfil = [tuple(_numero(v, f"Un punto del perfil de {que}") for v in p) for p in crudo]
    if perfil[0][:2] == perfil[-1][:2]:
        perfil.pop()
    if any(math.dist(a[:2], b[:2]) < CHICO for a, b in zip(perfil, perfil[1:] + perfil[:1])):
        raise Fallo(f"{que}: hay dos puntos del perfil a menos de 1 mm.", "SKETCHUP_PIEZA", 400)
    if len(perfil) >= 3:
        perfil = formas3d.esquinas(perfil)
    # Donde acaba una curva y empieza la otra puede quedar el mismo punto dos veces.
    perfil = [p for i, p in enumerate(perfil) if math.dist(p, perfil[i - 1]) > 0.05]
    if len(perfil) < 3 or abs(formas3d.area(perfil)) < 1 or _cruza(perfil):
        raise Fallo(f"{que}: el perfil se cruza consigo mismo o no encierra nada.", "SKETCHUP_PIEZA", 400)
    return perfil


def _tuberia(dato, que, en) -> tuple[list, list, bool]:
    crudo = dato.get("recorrido")
    if not isinstance(crudo, list) or not 2 <= len(crudo) <= 60:
        raise Fallo(f"{que}: el recorrido son entre 2 y 60 puntos [x, y, z], en milímetros.", "SKETCHUP_PIEZA", 400)
    seccion, cerrado = None, bool(dato.get("cerrado"))
    if dato.get("medidas") is not None:
        if dato.get("diametro") is not None:
            raise Fallo(f"{que}: lleva `diametro` si es redonda o `medidas` [ancho, alto] si es una barra, no las dos.", "SKETCHUP_PIEZA", 400)
        seccion = _contorno({"medidas": dato["medidas"], "redondeo": dato.get("redondeo") or 0}, que)
        diametro = max(max(p[0] for p in seccion), max(p[1] for p in seccion)) * 2
    else:
        diametro = _numero(dato.get("diametro"), f"El diámetro de {que}", 2, GRANDE)
    van = [[p + q for p, q in zip(_tres(p, f"Un punto de {que}"), en)] for p in crudo]
    if any(math.dist(a, b) < CHICO for a, b in zip(van, van[1:])):
        raise Fallo(f"{que}: hay dos puntos del recorrido a menos de 1 mm.", "SKETCHUP_PIEZA", 400)
    if cerrado:
        if math.dist(van[0], van[-1]) < CHICO:
            van.pop()
        planos = [len({round(p[i], 3) for p in van}) == 1 for i in range(3)]
        if len(van) < 3 or not any(planos):
            raise Fallo(f"{que}: para cerrarlo hacen falta tres puntos o más, todos en un plano (la misma x, la misma y o la misma z). Si va "
                        "inclinado, dibújalo recto y usa `gira`.", "SKETCHUP_PIEZA", 400)
        medio = [(a + b) / 2 for a, b in zip(van[-1], van[0])]
        van = [medio, *van, medio]
    anillos, mal = formas3d.codos(van, _numero(dato.get("codo") or diametro * 1.5, f"El radio de codo de {que}", 1, GRANDE), diametro * 0.55)
    if anillos is None:
        raise Fallo(f"{que}: en el punto {mal + 1} del recorrido no cabe el codo: los tramos son muy cortos para su diámetro, o vuelve "
                    "sobre sí mismo.", "SKETCHUP_PIEZA", 400)
    return (*formas3d.tuberia(anillos, diametro, seccion, cerrado), True)


def _texto(dato, que, en) -> dict:
    texto = " ".join(str(dato.get("texto") or "").split())[:40]
    if not texto:
        raise Fallo(f"{que}: falta el `texto`.", "SKETCHUP_PIEZA", 400)
    vuelta = dato.get("gira") or 0
    if isinstance(vuelta, (list, tuple)):
        raise Fallo(f"{que}: en un texto `gira` es un solo número, los grados que gira dentro de su `cara`: 90 lo pone de abajo arriba.",
                    "SKETCHUP_PIEZA", 400)
    cara = pc.plano(str(dato.get("cara") or "frente")).strip()
    if cara not in CARAS:
        raise Fallo(f"{que}: la cara es {', '.join(CARAS)}.", "SKETCHUP_PIEZA", 400)
    return {"texto": texto, "alto": _numero(dato.get("alto"), f"El alto de {que}", 4, 5000), "cara": cara, "en": en,
            "relieve": _numero(dato.get("relieve") or 1, f"El relieve de {que}", 0.5, 500), "negrita": dato.get("negrita") is True,
            **({"gira": _numero(vuelta, f"El giro de {que}", -360, 360)} if vuelta else {})}


def _copias(repite, que: str) -> list | None:
    """«veces» y «paso»; dos seguidas hacen una cuadricula."""
    if repite in (None, [], {}):
        return None
    sitios = [[0.0, 0.0, 0.0]]
    for r in repite if isinstance(repite, list) else [repite]:
        veces = r.get("veces") if isinstance(r, dict) else None
        if isinstance(veces, bool) or not isinstance(veces, int) or not 1 <= veces <= COPIAS:
            raise Fallo(f"{que}: `repite` lleva `veces` (hasta {COPIAS}) y `paso` [x, y, z].", "SKETCHUP_PIEZA", 400)
        paso = _tres(r.get("paso"), f"El paso de {que}")
        if veces > 1 and not any(paso):
            raise Fallo(f"{que}: el paso no puede ser cero.", "SKETCHUP_PIEZA", 400)
        if len(sitios) * veces > COPIAS:
            raise Fallo(f"{que}: son más de {COPIAS} copias.", "SKETCHUP_PIEZA", 400)
        sitios = [[round(s[i] + paso[i] * k, 4) for i in range(3)] for s in sitios for k in range(veces)]
    return sitios if len(sitios) > 1 else None


def equipo(nombre, piezas, en=None, giro=0, etiqueta=None, descripcion=None) -> dict:
    """Todo lo que el complemento necesita para dibujarlo, o por que no se puede."""
    nombre = " ".join(str(nombre or "").split())[:80]
    if not nombre:
        raise Fallo("El equipo necesita un nombre, como «Radiador 600x800».", "SKETCHUP_NOMBRE", 400)
    if not isinstance(piezas, list) or not 1 <= len(piezas) <= PIEZAS:
        raise Fallo(f"Un equipo lleva entre 1 y {PIEZAS} piezas; las iguales, con `repite`.", "SKETCHUP_PIEZA", 400)
    hechas, mal = [], []
    for n, p in enumerate(piezas, 1):
        try:
            hechas += [{**h, "de": str(p.get("nombre") or f"pieza {n}")} for h in _en_ronda(p, n)]
        except Fallo as exc:
            mal.append(exc)
    if len(mal) == 1:
        raise mal[0]
    if mal:                                       # todas a la vez: cada vuelta cuesta mandar el equipo entero
        raise Fallo(f"Hay {len(mal)} piezas mal:\n" + "\n".join(f"- {m}" for m in mal[:12]) + ("\n- …" if len(mal) > 12 else ""),
                    "SKETCHUP_PIEZA", 400)
    if sum(len(p.get("copias") or [0]) for p in hechas) > COPIAS:
        raise Fallo(f"Son más de {COPIAS} piezas contando las repetidas. Simplifícalo.", "SKETCHUP_PIEZA", 400)
    if sum(sum(len(c) - 2 for c in p.get("caras") or []) * len(p.get("copias") or [0]) for p in hechas) > TRIANGULOS:
        raise Fallo("Tiene demasiado detalle para que SketchUp vaya bien. Quita piezas repetidas o pon menos curvas.", "SKETCHUP_PIEZA", 400)
    solidas = [h for h in hechas if h["forma"] != "texto"]
    if not solidas:
        raise Fallo("Un equipo no puede ser solo un texto.", "SKETCHUP_PIEZA", 400)
    esquinas = [[q + (c[i] if c else 0) for i, q in enumerate(p)] for h in solidas for p in h["puntos"]
                for c in _extremos(h.get("copias"))]
    caja = [[round(f(e[i] for e in esquinas), 4) for i in range(3)] for f in (min, max)]
    dato = {"nombre": nombre, "piezas": hechas, "caja": caja, "en": _tres(en or [0, 0, 0], "La posición"),
            "giro": _numero(giro or 0, "El giro", -360, 360)}
    if etiqueta:
        dato["etiqueta"] = " ".join(str(etiqueta).split())[:60]
    if descripcion:
        dato["descripcion"] = str(descripcion)[:400]
    return dato


def _extremos(copias) -> list:
    """De las copias, las que pueden dar la esquina de la caja: el resto queda dentro."""
    if not copias:
        return [None]
    return [min(copias, key=lambda c: [s * v for s, v in zip(signos, c)][orden]) for orden in range(3)
            for signos in ((1, 1, 1), (-1, -1, -1))]


def _medidas(caja) -> str:
    return " × ".join(f"{round(b - a, 1):g}" for a, b in zip(*caja)) + " mm" if caja else "sin medidas"


def ojo(herramienta: str, datos: dict, buzon: Path | None = None) -> list[str]:
    """Lo que la persona tiene que ver de un vistazo antes de aprobar."""
    try:
        if herramienta == "crear_equipo":
            suyo = _lee_boceto(datos["boceto"], buzon) if datos.get("boceto") else datos
            e = equipo(datos.get("nombre") or suyo.get("nombre"), suyo.get("piezas"), datos.get("en"), datos.get("giro"), datos.get("etiqueta"))
            cuantas = sum(len(p.get("copias") or [0]) for p in e["piezas"])
            hace = f"cambia el n.º {datos['sustituye']} del modelo por" if datos.get("sustituye") else "añade al modelo abierto"
            return [f"{hace} «{e['nombre']}», de {_medidas(e['caja'])} (ancho × fondo × alto), con {cuantas} "
                    f"pieza{'s' if cuantas != 1 else ''}. Se deshace con Ctrl+Z."] + _tamano(e["caja"])
        if herramienta == "colocar":
            n = len(datos.get("sitios") or [])
            return [f"pone {n} {'copias' if n != 1 else 'copia'} más de «{datos.get('equipo')}». Se deshace con Ctrl+Z."]
        if herramienta == "mover":
            return [f"mueve {len(datos.get('ids') or [])} objeto(s) del modelo. Se deshace con Ctrl+Z."]
        if herramienta == "borrar":
            return [f"BORRA {len(datos.get('ids') or [])} objeto(s) del modelo. Se deshace con Ctrl+Z."]
        if herramienta == "guardar_copia":
            return ["guarda una copia en Documentos\\LIV\\SketchUp. Tu archivo no se guarda ni se toca."]
    except (Fallo, TypeError, AttributeError):
        pass                                      # lo que esta mal lo dira la herramienta, sin hacer nada
    return []


def _tamano(caja) -> list[str]:
    mayor = max(b - a for a, b in zip(*caja))
    if mayor < 30:
        return [f"mide {mayor:g} mm como mucho. ¿Las medidas estaban en milímetros, y no en metros o centímetros?"]
    if mayor > 30_000:
        return [f"mide {mayor / 1000:g} m. ¿Las medidas estaban en milímetros?"]
    return []


# ───── Mirar y revisar ─────────────────────────────────────────

def _matriz(a) -> dict:
    """De las 16 cifras de SketchUp: escala de cada eje, si esta espejado, el giro y si se inclina."""
    w = a[15] or 1.0
    ejes = [[v / w for v in a[i:i + 3]] for i in (0, 4, 8)]
    escala = [math.sqrt(sum(v * v for v in e)) for e in ejes]
    det = sum(ejes[0][i] * (ejes[1][(i + 1) % 3] * ejes[2][(i + 2) % 3] - ejes[1][(i + 2) % 3] * ejes[2][(i + 1) % 3])
              for i in range(3))
    unos = [[v / (s or 1) for v in e] for e, s in zip(ejes, escala)]
    return {"escala": [round(s, 4) for s in escala], "espejado": det < 0,
            "giro": round(math.degrees(math.atan2(unos[0][1], unos[0][0])), 2) % 360,
            "inclinado": unos[2][2] < 0.99999, "en": [round(v / w * 25.4, 1) for v in a[12:15]]}


def _dicho(f: dict) -> dict:
    """La ficha de un objeto, para leer."""
    m = _matriz(f["matriz"])
    sale = {"id": f["id"], "nombre": f["nombre"] or f["definicion"], "tipo": f["tipo"]}
    if f["nombre"] and f["tipo"] == "componente":
        sale["componente"] = f["definicion"]
    caja = f["caja"]
    if caja:
        sale["medidas_mm"] = [round(b - a, 1) for a, b in zip(*caja)]
        sale["esquina_mm"] = [round(v, 1) for v in caja[0]]
    sale["en_mm"] = m["en"]
    if m["giro"]:
        sale["giro"] = m["giro"]
    if any(abs(s - 1) > 0.001 for s in m["escala"]):
        sale["escala"] = m["escala"]
    if f["etiqueta"] not in ("Layer0", "Untagged"):
        sale["etiqueta"] = f["etiqueta"]
    if f["hijos"]:
        sale["contiene"] = f["hijos"]
    else:
        sale["solido"] = f["solido"]
        if f.get("volumen"):
            sale["volumen_dm3"] = float(f"{f['volumen'] / 1e6:.4g}")
    for k in ("oculto", "bloqueado"):
        if f[k]:
            sale[k] = True
    return sale


def estado() -> dict:
    hay = ventanas()
    if not hay:
        return {"abierto": False, "dice": f"{CERRADO}, o le falta el complemento de LIV."}
    if len(hay) > 1:
        return {"abierto": True, "ventanas": [{"ventana": v["proceso"], "modelo": _nombre(v), "ruta": v.get("ruta") or ""}
                                              for v in hay]}
    if hay[0].get("modelo") is None:
        return {"abierto": True, "modelo": None, "sketchup": hay[0].get("sketchup"), "dice": "No hay ningún modelo abierto."}
    v = _pide("estado", plazo=15)
    return {"abierto": True, "modelo": _nombre(v), "ruta": v.get("ruta") or "", "sin_guardar": v.get("cambiado"),
            "unidad": UNIDADES.get(v.get("unidad"), "?"), "elegidos": v.get("elegidos") or [], "editando": v.get("editando"),
            "sketchup": v.get("sketchup"), "complemento": v.get("complemento")}


def mirar(dentro=None, elegidos=False, tope=60, ventana=None) -> dict:
    v = _pide("mira", {"dentro": dentro, "elegidos": elegidos is True, "tope": tope if isinstance(tope, int) else 60}, ventana)
    sale = {"objetos": [_dicho(f) for f in v["lista"]], "total": v["total"], "modelo_mm": _medidas(v["caja"])}
    if v["total"] > len(v["lista"]):
        sale["faltan"] = v["total"] - len(v["lista"])
    if v["suelto"]["caras"] or v["suelto"]["aristas"]:
        sale["geometria_suelta"] = {k: v["suelto"][k] for k in ("caras", "aristas")}
    return sale


SIN_NOMBRE = re.compile(r"(grupo?|group|componente?|component|objeto|object|difference|union)?\s*#?\s*\d*", re.I)


def _revisa(v: dict) -> list[dict]:
    """Lo que hay que mirar en un modelo, de mas a menos serio. Solo cuenta lo que ve; no arregla nada."""
    todas = [(f, "") for f in v["raiz"]] + [(f, de) for de, fichas in v["dentro"].items() for f in fichas]
    halla: dict[str, list] = {}

    def apunta(que, f, de, mas=""):
        halla.setdefault(que, []).append(f"{f['nombre'] or f['definicion'] or 'sin nombre'} (n.º {f['id']}"
                                         + (f", dentro de «{de}»" if de else "") + (f", {mas}" if mas else "") + ")")
    puestos: dict[tuple, dict] = {}
    for f, de in todas:
        m, caja = _matriz(f["matriz"]), f["caja"]
        if not f["hijos"] and f["caras"] and not f["solido"]:
            apunta("no son sólidos cerrados: no sirven para medir volumen ni para restar", f, de)
        if not f["hijos"] and not f["caras"] and not f["aristas"]:
            apunta("están vacíos", f, de)
        if any(abs(s - 1) > 0.001 for s in m["escala"]):
            apunta("están escalados: sus medidas ya no son las del componente", f, de,
                   "escala " + " × ".join(f"{s:g}" for s in m["escala"]))
        if m["espejado"]:
            apunta("están en espejo", f, de)
        recto = min(m["giro"] % 90, 90 - m["giro"] % 90) < 0.02
        # De pie o tumbado un cuarto de vuelta justo (un texto en el frontal) sigue estando en los ejes.
        en_ejes = all(min(abs(x), abs(abs(x) - 1)) < 0.0003 for i in (0, 4, 8) for x in f["matriz"][i:i + 3])
        if (m["inclinado"] or not recto) and not en_ejes:
            apunta("están girados fuera de los ejes; mira si es a propósito", f, de,
                   "inclinado" if m["inclinado"] else f"{m['giro']:g}°")
        if SIN_NOMBRE.fullmatch((f["nombre"] or f["definicion"]).strip()):
            apunta("no tienen nombre propio", f, de)
        if not de and caja:
            mayor = max(b - a for a, b in zip(*caja))
            if mayor < 10 or mayor > 200_000:
                apunta("tienen una medida rara: ¿metros tomados por milímetros, o al revés?", f, de, _medidas(caja))
        clave = (de, f["definicion"], tuple(round(x, 3) for x in f["matriz"]), tuple(round(x, 1) for p in caja or [] for x in p))
        if clave in puestos:
            apunta("están repetidos, uno encima de otro", f, de)
        puestos[clave] = f
    orden = ["no son sólidos", "están repetidos", "tienen una medida", "están escalados", "están en espejo", "están vacíos",
             "están girados", "no tienen nombre"]
    salen = [{"que": que, "cuantos": len(son), "cuales": son[:8]} for que, son in
             sorted(halla.items(), key=lambda x: next(i for i, o in enumerate(orden) if x[0].startswith(o)))]
    suelto = v["suelto"]
    if suelto["caras"] or suelto["aristas"]:
        salen.insert(0, {"que": "hay geometría suelta en el modelo, sin agrupar: se pega a lo que la toca",
                         "cuantos": suelto["caras"] + suelto["aristas"], "cuales": [f"{suelto['caras']} caras y "
                                                                                   f"{suelto['aristas']} aristas"]})
    if v["caja"] and max(abs(x) for p in v["caja"] for x in p) > 5_000_000:
        salen.append({"que": "hay algo a más de 5 km del origen: SketchUp pierde precisión tan lejos", "cuantos": 1, "cuales": []})
    return salen


def revisar(ventana=None) -> dict:
    v = _pide("todo", ventana=ventana)
    salen = _revisa(v)
    dice = {"unidad_del_modelo": UNIDADES.get(v.get("unidad"), "?"), "modelo_mm": _medidas(v["caja"]),
            "objetos_revisados": len(v["raiz"]) + sum(map(len, v["dentro"].values())), "que_mirar": salen}
    if not salen:
        dice["dice"] = "No he visto nada raro en grupos, sólidos, escalas, ejes ni medidas."
    if v.get("cortado"):
        dice["cortado"] = "El modelo es muy grande: he revisado solo los primeros objetos."
    return dice


def ver(desde="actual", ids=None, ventana=None) -> bytes:
    desde = pc.plano(str(desde or "actual")).strip()
    if desde not in VISTAS:
        raise Fallo("Se mira desde: " + ", ".join(VISTAS) + ".", "SKETCHUP_VISTA", 400)
    v = _pide("vista", {"desde": desde, "de": _ids(ids) if ids else [], "numero": int(time.time() * 1000)}, ventana)
    ruta = _buzon() / Path(str(v["archivo"])).name
    try:
        return ruta.read_bytes()
    except OSError as exc:
        raise Fallo("SketchUp no ha dejado la imagen.", "SKETCHUP_VISTA", 502) from exc
    finally:
        ruta.unlink(missing_ok=True)


# ───── Cambiar ──────────────────────────────────────────────

def _ids(ids) -> list[int]:
    if not isinstance(ids, list) or not 1 <= len(ids) <= 200 or any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
        raise Fallo("`ids` son los números que da mirar_modelo, como [123, 456].", "SKETCHUP_IDS", 400)
    return list(dict.fromkeys(ids))


# ───── Bocetos ─────────────────────────────────────────────
#
# Un boceto es un equipo apuntado en un papel, que se dibuja pero no se pone. Cada cambio es un boceto nuevo:
# el que la persona aprueba no puede cambiar despues.

def _lee_boceto(cual, buzon: Path | None = None) -> dict:
    if not re.fullmatch(r"b\d{1,15}", str(cual)):
        raise Fallo("Un boceto se dice por su número, como «b12».", "SKETCHUP_BOCETO", 400)
    try:
        dato = json.loads(((buzon or _buzon()) / f"boceto-{cual}.json").read_text(encoding="utf-8"))
        return dato if isinstance(dato, dict) else {}
    except (OSError, ValueError) as exc:
        raise Fallo(f"El boceto {cual} ya no está. Hazlo otra vez.", "SKETCHUP_BOCETO", 404) from exc


def _colores(hechas) -> list[dict]:
    salen = []
    for h in hechas:
        h = dict(h)
        color = h.get("color") or "#e8ebee"
        h["color"] = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
        if h["forma"] == "texto":
            h["puntos"], h["caras"] = formas3d.letras(h["texto"], h["alto"], h["cara"], h["en"], h["relieve"], h.get("gira", 0))
            h["lineas"] = False
        salen.append(h)
    return salen


def _quiere(vistas) -> list[str]:
    quiere = [pc.plano(str(v)).strip() for v in vistas][:3]
    if any(v not in boceto3d.VISTAS for v in quiere):
        raise Fallo("Las vistas son: " + ", ".join(boceto3d.VISTAS) + ".", "SKETCHUP_VISTA", 400)
    return quiere


def _pinta(dato: dict, quiere: list[str], solo=None) -> bytes:
    dibuja = [h for h in dato["piezas"] if not solo or h["de"] in solo]
    if not dibuja:
        raise Fallo("En `solo` van nombres de piezas de este boceto.", "SKETCHUP_BOCETO", 400)
    return boceto3d.png([boceto3d.pinta(_colores(dibuja), v) for v in quiere])


def pinta(nombre, piezas, vistas) -> bytes:
    """Las piezas de un equipo, dibujadas desde ahi."""
    return _pinta(equipo(nombre, piezas), _quiere(vistas))


def malla(nombre, piezas) -> dict:
    """Las piezas de un equipo como triangulos, para girarlo en la ventana: la misma geometria que va a SketchUp."""
    dato = equipo(nombre, piezas)
    return malla3d.haz(_colores(dato["piezas"]), dato["caja"])


def repon(cual, dato: dict, buzon: Path) -> None:
    """El papel de un boceto, si ya se habia limpiado: para poner uno de hace dias."""
    if not re.fullmatch(r"b\d{1,15}", str(cual)):
        raise Fallo("Un boceto se dice por su número, como «b12».", "SKETCHUP_BOCETO", 400)
    ruta = buzon / f"boceto-{cual}.json"
    if not ruta.is_file():
        _apunta(ruta, {k: dato.get(k) or "" for k in ("nombre", "piezas", "descripcion", "cotas")})


def _apunta(ruta: Path, dato: dict) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    provisional = ruta.with_suffix(".tmp")
    provisional.write_text(json.dumps(dato, ensure_ascii=False), encoding="utf-8")
    os.replace(provisional, ruta)


def dibujo(cual, vistas, solo=None, buzon: Path | None = None) -> bytes:
    """Un boceto que ya esta, visto desde donde se diga."""
    suyo = _lee_boceto(cual, buzon)
    return _pinta(equipo(suyo["nombre"], suyo["piezas"]), _quiere(vistas), solo)


def resumen(cual, buzon: Path | None = None) -> dict:
    """Que es un boceto que ya esta: su nombre, sus medidas y sus piezas."""
    suyo = _lee_boceto(cual, buzon)
    return {"nombre": suyo["nombre"], "medidas_mm": _medidas(equipo(suyo["nombre"], suyo["piezas"])["caja"]),
            "piezas": [p["nombre"] for p in suyo["piezas"]], "cotas": suyo.get("cotas") or [], "avisos": suyo.get("avisos") or []}


def boceto(nombre=None, piezas=None, base=None, quita=None, vistas=None, solo=None, descripcion=None, buzon=None,
           cotas=None) -> tuple[dict, bytes]:
    """Apuntarlo, revisarlo y dibujarlo. Con `base`, las piezas son las que cambian o se anaden: se reconocen por su nombre."""
    vienen, tenia = [], ()                        # los bocetos de los que sale este: el nuevo ocupa su sitio
    if base:
        antes = _lee_boceto(base, buzon)
        vienen, tenia = [*(antes.get("de") or []), str(base)][-60:], antes.get("cotas") or ()
        nuevas = piezas or []
        if not isinstance(nuevas, list) or any(not isinstance(p, dict) or not p.get("nombre") for p in nuevas):
            raise Fallo("Al cambiar un boceto, cada pieza lleva el `nombre` de la que cambia, o uno nuevo si se añade.", "SKETCHUP_BOCETO", 400)
        fuera, suyas = {str(q) for q in quita or []}, {str(p["nombre"]): p for p in nuevas}
        habia = [str(p.get("nombre")) for p in antes["piezas"]]
        faltan = sorted(fuera - set(habia))
        if faltan:
            raise Fallo(f"En ese boceto no hay ninguna pieza que se llame {', '.join(faltan)}.", "SKETCHUP_BOCETO", 404)
        for p in antes["piezas"]:                 # sin `forma`, solo cambia lo que se dice
            nueva = suyas.get(str(p.get("nombre")))
            if nueva is not None and not nueva.get("forma"):
                suyas[str(p["nombre"])] = {k: v for k, v in {**p, **nueva}.items() if v is not None}
        piezas = [suyas.pop(str(p.get("nombre")), p) for p in antes["piezas"] if str(p.get("nombre")) not in fuera] + \
                 [p for p in nuevas if str(p["nombre"]) in suyas]
        nombre, descripcion = nombre or antes["nombre"], descripcion or antes.get("descripcion")
    dato = equipo(nombre, piezas, descripcion=descripcion)
    nombres = [str(p.get("nombre") or f"pieza {n}") for n, p in enumerate(piezas, 1)]
    if len(set(nombres)) < len(nombres):
        raise Fallo("Hay dos piezas con el mismo nombre: ponles nombres distintos, que con ellos se corrigen.", "SKETCHUP_BOCETO", 400)
    pide = _cotas(cotas, set(nombres), tenia)
    quiere = _quiere(vistas or ["frente", "iso"])
    imagen = _pinta(dato, quiere, solo)
    visto = revisa3d.mira(_colores(dato["piezas"]), pide)
    buzon = buzon or _buzon()
    cual = f"b{int(time.time() * 1000)}{next(_NUMERO) % 10}"
    _apunta(buzon / f"boceto-{cual}.json", {"nombre": dato["nombre"], "piezas": [{**p, "nombre": n} for p, n in zip(piezas, nombres)],
                                            "descripcion": dato.get("descripcion", ""), "de": vienen,
                                            "cotas": visto["cotas"], "avisos": visto["avisos"]})
    return {"boceto": cual, "medidas_mm": _medidas(dato["caja"]), "piezas": nombres, "vistas": quiere, "revision": revisado(visto),
            "ahora": "Arregla lo que diga `revision` y compáralo con las fotos y el plano. Si algo no se parece, corrígelo con `base` y solo las "
                     "piezas que cambian. Cuando esté bien, crear_equipo con este `boceto`."}, imagen


def revisado(visto: dict) -> dict:
    """Lo que la geometria dice del conjunto, para quien dibuja."""
    mal, van = [c for c in visto["cotas"] if not c["bien"]], len(visto["cotas"])
    sale: dict = {"cotas": f"cuadran las {van} de la ficha" if van and not mal else [revisa3d.en_claro(c) for c in mal] if mal else
                  "no has dicho ninguna: pon en `cotas` las que da la ficha y se comprueban solas",
                  "conjunto": [a["dice"] + " " + a["haz"] for a in visto["avisos"][:12]] or "sin piezas sueltas, enterradas, repetidas ni caras en el mismo plano"}
    if len(visto["avisos"]) > 12:
        sale["y_mas"] = len(visto["avisos"]) - 12
    if not visto["entera"]:
        sale["ojo"] = "tiene demasiado detalle para revisarlo entero: mira tú si queda alguna pieza en el aire"
    return sale


def _cotas(crudo, nombres, antes=()) -> list[dict]:
    """Las medidas de la ficha que el modelo tiene que cumplir. Las de antes siguen, menos las que se repiten y las de piezas que ya no estan."""
    if crudo in (None, "", []):
        crudo = []
    if not isinstance(crudo, list) or len(crudo) > revisa3d.COTAS or any(not isinstance(c, dict) for c in crudo):
        raise Fallo(f"`cotas` son hasta {revisa3d.COTAS} medidas de la ficha: {{que, mm, eje, piezas}} o {{que, mm, eje, centro, desde}}.", "SKETCHUP_COTA", 400)
    salen = []
    for c in crudo:
        que = " ".join(str(c.get("que") or "").split())[:80]
        if not que:
            raise Fallo("Cada cota dice en `que` qué se mide, como «ancho» o «ida, desde la izquierda».", "SKETCHUP_COTA", 400)
        eje = pc.plano(str(c.get("eje") or "")).strip()
        if eje not in EJES:
            raise Fallo(f"La cota «{que}» necesita su `eje`: x el ancho, y el fondo, z el alto.", "SKETCHUP_COTA", 400)
        suya = {"que": que, "mm": _numero(c.get("mm"), f"La cota «{que}»", 0.1, 10 * GRANDE), "eje": eje, "de": " ".join(str(c.get("de") or "").split())[:80]}
        for campo in ("piezas", "desde"):
            dichas = c.get(campo)
            if dichas:
                suya[campo] = [str(x) for x in (dichas if isinstance(dichas, list) else [dichas])]
        if c.get("centro"):
            suya["centro"] = str(c["centro"])
            suya["lado"] = "fin" if pc.plano(str(c.get("lado") or "")).strip() == "fin" else "principio"
        faltan = [x for x in [*suya.get("piezas", []), *suya.get("desde", []), *([suya["centro"]] if "centro" in suya else [])] if x not in nombres]
        if faltan:
            raise Fallo(f"La cota «{que}» habla de «{faltan[0]}», y no hay ninguna pieza que se llame así.", "SKETCHUP_COTA", 400)
        salen.append(suya)
    dichas = {c["que"] for c in salen}
    siguen = [{k: v for k, v in c.items() if k not in ("hay", "bien")} for c in antes if c["que"] not in dichas
              and all(x in nombres for x in [*c.get("piezas", []), *c.get("desde", []), *([c["centro"]] if c.get("centro") else [])])]
    return (siguen + salen)[-revisa3d.COTAS:]


def _al_dia(ventana, desde=(1, 1, 0)) -> None:
    dicho = str(_cual(ventana).get("complemento") or "0")
    if [int(x) for x in re.findall(r"\d+", dicho)[:3]] < list(desde):
        raise Fallo("SketchUp sigue con el complemento de antes de actualizar LIV. Que la persona cierre SketchUp y lo vuelva a abrir; el "
                    "boceto queda guardado.", "SKETCHUP_VIEJO", 409)


def crear(nombre=None, piezas=None, en=None, giro=0, etiqueta=None, descripcion=None, ventana=None, boceto_=None, sustituye=None) -> dict:
    if boceto_:
        suyo = _lee_boceto(boceto_)
        nombre, piezas, descripcion = nombre or suyo["nombre"], suyo["piezas"], descripcion or suyo.get("descripcion")
    dato = equipo(nombre, piezas, en, giro, etiqueta, descripcion)
    if sustituye is not None:
        dato["sustituye"] = _ids([sustituye])[0]
        dato["mismo_sitio"] = en is None
    if sustituye is not None or any(p["forma"] == "texto" or p.get("opacidad", 1) < 1 for p in dato["piezas"]):
        _al_dia(ventana, (1, 2, 0) if any(p["forma"] == "texto" and p.get("gira") for p in dato["piezas"]) else (1, 1, 0))
    try:
        hecho = _pide("crea", dato, ventana)
    except Fallo as fallo:
        if "sólido cerrado" in str(fallo):         # solo lo dice el complemento de antes: el de ahora lo resuelve
            raise Fallo("SketchUp sigue con el complemento de antes, que no puede con una de las piezas; el nuevo sí. Cierra SketchUp, vuelve "
                        "a abrirlo y pulsa otra vez: el dibujo está guardado y no se paga de nuevo.", "SKETCHUP_VIEJO", 409) from fallo
        raise
    abiertas = [str(n)[:80] for n in hecho.pop("abiertas", None) or []]
    puesto = _dicho(hecho)
    puesto.pop("solido", None)
    return {"puesto": puesto, "piezas": sum(len(p.get("copias") or [0]) for p in dato["piezas"]),
            "comprobado": ("cada pieza es un sólido cerrado y las medidas son las pedidas" if not abiertas else
                           "está puesto entero; SketchUp no ha cerrado como sólido: " + ", ".join(abiertas[:6]) + (f" y {len(abiertas) - 6} más" if len(abiertas) > 6 else "")
                           + ". Se ven bien, pero no sirven para medir volumen ni para restar"), "avisos": _tamano(dato["caja"])}


def colocar(equipo_, sitios, etiqueta=None, ventana=None) -> dict:
    if not isinstance(sitios, list) or not 1 <= len(sitios) <= SITIOS or any(not isinstance(s, dict) for s in sitios):
        raise Fallo(f"`sitios` son entre 1 y {SITIOS} objetos con `en` [x, y, z] en milímetros y, si hace falta, `giro`.",
                    "SKETCHUP_SITIOS", 400)
    dato = {"equipo": str(equipo_ or ""), "sitios": [{"en": _tres(s.get("en"), "El sitio"),
                                                    "giro": _numero(s.get("giro") or 0, "El giro", -360, 360)} for s in sitios]}
    if etiqueta:
        dato["etiqueta"] = " ".join(str(etiqueta).split())[:60]
    return {"puestos": [_dicho(f) for f in _pide("coloca", dato, ventana)]}


def mover(ids, por=None, giro=0, ventana=None) -> dict:
    dato: dict = {"ids": _ids(ids), "giro": _numero(giro or 0, "El giro", -360, 360)}
    if por is not None:
        dato["por"] = _tres(por, "Lo que se mueve")
    if not dato["giro"] and not any(dato.get("por") or []):
        raise Fallo("Falta cuánto moverlo (`por`) o cuánto girarlo (`giro`).", "SKETCHUP_MEDIDA", 400)
    return {"movidos": [_dicho(f) for f in _pide("mueve", dato, ventana)]}


def borrar(ids, ventana=None) -> dict:
    return {"borrados": [f["nombre"] or f["definicion"] for f in _pide("borra", {"ids": _ids(ids)}, ventana)]}


def guardar_copia(nombre=None, ventana=None) -> dict:
    """Una copia, nunca encima de otra, y con lo que haya que mirar del modelo."""
    suyo = _cual(ventana)
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(nombre or suyo.get("modelo") or "Modelo"))
    base = " ".join(re.sub(r"\.skp$", "", base, flags=re.I).split()).strip(" .")[:80] or "Modelo"
    visto = revisar(suyo["proceso"])
    carpeta = (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "SketchUp"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta, n = carpeta / f"{base}.skp", 1
    while ruta.exists():
        n += 1
        ruta = carpeta / f"{base} ({n}).skp"
    _pide("guarda", {"ruta": str(ruta).replace("\\", "/")}, suyo["proceso"])
    if not ruta.is_file():
        raise Fallo("SketchUp ha dicho que sí, pero la copia no está.", "SKETCHUP_GUARDA", 502)
    return {"guardado_en": str(ruta), "que_mirar": visto["que_mirar"]}


COMO_BOCETO = (
    "Dibuja un equipo SIN tocar el modelo y te devuelve su imagen, para que lo compares con las fotos y el plano y lo corrijas las veces "
    "que haga falta antes de pedir permiso. Empieza siempre por aquí. TODO EN MILÍMETROS, alrededor del punto de inserción [0, 0, 0]: x = "
    "ancho, y = fondo (el frente mira hacia -y), z = alto. Para corregir: `base` (el número del boceto anterior), en `piezas` solo las que "
    "cambian o se añaden (con su `nombre`; sin `forma`, basta con los campos que cambian) y en `quita` las que sobran. `vistas`, hasta tres: frente, atras, derecha, izquierda, planta, abajo, "
    "iso, iso_izquierda, iso_atras, iso_abajo; para comparar con una foto, la que mire desde el mismo lado, y sola si importa el detalle. `solo`: nombres de piezas, para verlas de cerca.\n"
    "`cotas`: las medidas que da la ficha, y se comprueban contra el modelo cada vez: {que: «ancho», mm: 450, eje: x} mide el equipo entero; con `piezas` "
    "[nombres], solo esas; {que: «ida, desde la izquierda», mm: 65, eje: x, centro: «ida», desde: [«carcasa»]} mide del borde de menos valor de `desde` "
    "al centro de esa pieza (`lado`: fin, desde el otro borde). `de`: de qué documento y página sale. Pon las tres del cuerpo y dónde cae cada conexión; se "
    "guardan de un boceto a otro. En la respuesta, `revision` dice cuáles no cuadran y qué piezas han quedado en el aire, enterradas, repetidas o en el mismo "
    "plano que otra: arréglalo antes de seguir.\n"
    "Cada pieza: `nombre` (único), `forma`, `en` [x, y, z], `color` #rrggbb, `opacidad` 0-1 y, si hace falta, `gira` [gx, gy, gz] en grados (alrededor "
    "de su `en`), `espejo` x, y o z para tener también su otra mitad al otro lado del 0 (o {x: 300} si el plano va por ahí), y "
    "`repite` {veces, paso: [x, y, z]} (una lista de dos hace una cuadrícula, o una fila en ronda) o {veces, alrededor: z, centro: [x, y, z], grados: 360} en "
    "ronda (pernos, aspas, rejillas redondas). Nada mide menos de 1 mm, ni dos puntos seguidos están más cerca; el relieve de un texto, desde 0,5. "
    "Formas:\n"
    "- caja: `medidas` [ancho, fondo, alto]; `en` es su esquina más baja. `eje`: hacia dónde se levanta (z). `redondeo`: radio de las cuatro "
    "aristas que van con el eje. `canto`: radio con que se redondean los bordes de sus dos tapas. `grosor`: la deja hueca, como un marco. Un "
    "frontal de chapa: eje y, redondeo 12, canto 4.\n"
    "- cilindro: `diametro`, `largo`, `eje`, `en` = centro de su base; `diametro_final` hace un cono; `canto`.\n"
    "- tubo: `diametro`, `interior`, `largo`, `eje`, `en`.\n"
    "- prisma: `perfil` [[a, b] o [a, b, radio], …] y `largo` por `eje`; el radio redondea esa esquina, y uno grande la vuelve un arco; `canto`. Con eje z el perfil es [x, "
    "y]; con x, [y, z]; con y, [x, z]. Para paneles y relieves de cualquier contorno.\n"
    "  Con `huecos` queda agujereado de lado a lado (sin canto): cada uno {diametro} o {medidas: [a, b], redondeo} o {perfil}, con `en` [a, b] su "
    "centro y, si se repite, `repite` {veces, paso: [a, b]} o {veces, diametro} en círculo. Bridas, placas, bocas en un frontal.\n"
    "- esfera: `diametro`, o `medidas` [x, y, z] para un huevo; `en` es su centro.\n"
    "- transicion: de un contorno a otro a lo largo del eje: `desde` y `hasta` (cada uno {diametro} o {medidas: [a, b], redondeo} o {perfil}, "
    "con `en` [a, b] su centro; un `perfil` se mueve eso) y `largo`. Reducciones, campanas.\n"
    "- secciones: UNA superficie suave que pasa por varios contornos: `secciones` [{a: altura en el eje, y su contorno como los de transicion}, "
    "…] y `eje`. Para todo lo que no es recto ni redondo: asientos, carcasas abombadas, volutas, asas gruesas, patas que se afinan. Con 4 a 8 suele "
    "bastar. `recto`: true la hace con quiebros.\n"
    "- torno: `perfil` [[radio, altura], …] que da la vuelta al `eje`, de una punta a la otra, sin cerrarlo (radio 0 solo en las puntas): mandos, manómetros, bridas, purgadores.\n"
    "- tuberia: `recorrido` [[x, y, z], …], `diametro` y `codo` (radio de curva). Los codos salen solos. Con `medidas` [ancho, "
    "alto] y `redondeo` en vez de `diametro` es una barra plana o cuadrada que sigue el recorrido; `cerrado`: true la une con su principio (marcos, "
    "juntas, aros).\n"
    "- texto: `texto`, `alto`, `cara` (frente, atras, derecha, izquierda, arriba, abajo), `relieve`, `negrita`, `gira` (un número: grados dentro de su "
    "cara, 90 de abajo arriba); `en` es su centro.")


# ───── El servidor ──────────────────────────────────────────────

def servidor():
    from mcp.server.mcpserver import Image, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira = ToolAnnotations(read_only_hint=True)
    pone = ToolAnnotations(read_only_hint=False, destructive_hint=False)
    quita = ToolAnnotations(read_only_hint=False, destructive_hint=True)
    su = MCPServer("SketchUp", version="1.0")

    def hace(que, *args):
        try:
            return que(*args)
        except Fallo as fallo:
            raise ToolError(f"{fallo} [{fallo.code}]") from None

    def dice(que, *args) -> str:
        return json.dumps(hace(que, *args), ensure_ascii=False)

    @su.tool(name="estado", annotations=mira, description=(
        "Si SketchUp está abierto, con qué modelo, en qué unidad, qué tiene elegido la persona y si está sin guardar."))
    def _estado() -> str:
        return dice(estado)

    @su.tool(name="mirar_modelo", annotations=mira, description=(
        "Los grupos y componentes del modelo abierto: número (id), nombre, medidas y posición en mm, etiqueta y si es un "
        "sólido. `dentro`: el id de uno, para ver lo que lleva. `elegidos`: solo lo que la persona tiene seleccionado. "
        "`ventana`: solo si hay varios SketchUp abiertos."))
    def _mirar(dentro: int | None = None, elegidos: bool = False, tope: int = 60, ventana: int | None = None) -> str:
        return dice(mirar, dentro, elegidos, tope, ventana)

    @su.tool(name="revisar_modelo", annotations=mira, description=(
        "Revisa el modelo entero sin tocarlo: geometría suelta, piezas que no son sólidos, escaladas, en espejo, giradas "
        "fuera de los ejes, repetidas, sin nombre, y medidas que parecen de otra unidad."))
    def _revisar(ventana: int | None = None) -> str:
        return dice(revisar, ventana)

    @su.tool(name="ver", annotations=mira, description=(
        "Una imagen del modelo. `desde`: actual (lo que ve la persona), iso, planta, frente, atras, derecha o izquierda. "
        "`ids`: para encuadrar solo esos objetos. La cámara de la persona vuelve a su sitio."))
    def _ver(desde: str = "actual", ids: list[int] | None = None, ventana: int | None = None):
        return Image(data=hace(ver, desde, ids, ventana), format="png")

    @su.tool(name="boceto", annotations=mira, description=COMO_BOCETO)
    def _boceto(nombre: str = "", piezas: list[dict[str, Any]] | None = None, base: str = "", quita: list[str] | None = None,
                vistas: list[str] | None = None, solo: list[str] | None = None, descripcion: str = "",
                cotas: list[dict[str, Any]] | None = None):
        dicho, imagen = hace(boceto, nombre, piezas, base, quita, vistas, solo, descripcion, None, cotas)
        return [json.dumps(dicho, ensure_ascii=False), Image(data=imagen, format="png")]

    @su.tool(name="crear_equipo", annotations=pone, description=(
        "Pone un equipo en el modelo como un solo componente. `boceto`: el número que dio la herramienta boceto cuando ya se parece a lo que es; "
        "o, para algo muy simple, `nombre` y `piezas` como allí. `en` [x, y, z] en mm dice dónde va su punto de inserción; `giro`, grados sobre la "
        "vertical. `sustituye`: el id de uno que ya está puesto, para dejar este en su lugar en vez de otro al lado; úsalo siempre que sea "
        "una versión mejor del mismo. Si una pieza no queda como sólido cerrado, se pone igual y lo dice."))
    def _crear(nombre: str = "", piezas: list[dict[str, Any]] | None = None, en: list[float] | None = None, giro: float = 0,
               etiqueta: str = "", descripcion: str = "", ventana: int | None = None, boceto: str = "", sustituye: int | None = None) -> str:
        return dice(crear, nombre, piezas, en, giro, etiqueta, descripcion, ventana, boceto, sustituye)

    @su.tool(name="colocar", annotations=pone, description=(
        "Pone más copias de un componente que ya está en el modelo. `equipo`: su nombre exacto; `sitios`: [{en: [x, y, z] "
        "en mm, giro: grados}, …]."))
    def _colocar(equipo: str, sitios: list[dict[str, Any]], etiqueta: str = "", ventana: int | None = None) -> str:
        return dice(colocar, equipo, sitios, etiqueta, ventana)

    @su.tool(name="mover", annotations=pone, description=(
        "Mueve o gira objetos sueltos del modelo. `ids` de mirar_modelo; `por`: [x, y, z] en mm; `giro`: grados sobre la "
        "vertical, alrededor de su centro."))
    def _mover(ids: list[int], por: list[float] | None = None, giro: float = 0, ventana: int | None = None) -> str:
        return dice(mover, ids, por, giro, ventana)

    @su.tool(name="borrar", annotations=quita, description="Borra objetos sueltos del modelo, por sus `ids`.")
    def _borrar(ids: list[int], ventana: int | None = None) -> str:
        return dice(borrar, ids, ventana)

    @su.tool(name="guardar_copia", annotations=pone, description=(
        "Guarda una copia .skp del modelo en Documentos\\LIV\\SketchUp, sin pisar otra, y dice qué hay que mirar en él. El "
        "archivo de la persona no se guarda: eso lo hace ella."))
    def _guardar(nombre: str = "", ventana: int | None = None) -> str:
        return dice(guardar_copia, nombre, ventana)
    return su


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    limpia()
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
