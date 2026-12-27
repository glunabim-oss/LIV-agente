"""El servidor MCP de SketchUp: mirar el modelo abierto, revisarlo y poner equipos en el, para LIV.

    estado            que SketchUp hay abierto y con que modelo
    mirar_modelo      los grupos y componentes, con sus medidas
    revisar_modelo    lo que esta mal: geometria suelta, no solidos, escalas, ejes, medidas raras
    ver               una imagen del modelo
    crear_equipo      un componente hecho de piezas (cajas, cilindros, tubos, prismas), en milimetros
    colocar           mas copias de un componente que ya esta en el modelo
    mover, borrar     lo que esta suelto en el modelo
    guardar_copia     una copia .skp en Documentos\\LIV\\SketchUp; el archivo de la persona no se guarda

Las piezas se calculan aqui (puntos y caras) y el complemento, dentro de SketchUp, solo las dibuja y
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

from . import archivos, pc
from .errores import Fallo

VIVO = 9                          # segundos sin latir para darlo por cerrado (late cada dos)
PLAZO = 40                        # algo menos de lo que LIV espera (enlaces.llama)
PIEZAS, COPIAS, SITIOS = 80, 600, 100
CHICO, GRANDE = 1, 100_000        # mm de una pieza: SketchUp no hace caras de menos de un milimetro
VISTAS = ("actual", "iso", "planta", "frente", "atras", "derecha", "izquierda")
EJES = {"x": (2, 0, 1), "y": (0, 2, 1), "z": (0, 1, 2)}     # donde cae cada coordenada (u, v, largo)
UNIDADES = {0: "pulgadas", 1: "pies", 2: "mm", 3: "cm", 4: "m"}
_NUMERO = itertools.count(1)


# ───── Los papeles ────────────────────────────────────────────

def _buzon() -> Path:
    dicho = os.environ.get("LIV_SKETCHUP_BUZON", "")
    if not dicho:
        raise Fallo("Falta instalar el complemento de SketchUp.", "SKETCHUP_SIN", 409)
    return Path(dicho)


def ventanas() -> list[dict]:
    """Los SketchUp abiertos que contestan, el ultimo en latir primero."""
    salen = []
    for ruta in _buzon().glob("vivo-*.json"):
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


def _area(perfil) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(perfil, perfil[1:] + perfil[:1])) / 2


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
            if lado(a, b, c) * lado(a, b, d) <= 0 and lado(c, d, a) * lado(c, d, b) <= 0:
                return True
    return False


def _redondo(diametro: float, segmentos: int) -> list[tuple]:
    return [(diametro / 2 * math.cos(2 * math.pi * k / segmentos), diametro / 2 * math.sin(2 * math.pi * k / segmentos))
            for k in range(segmentos)]


def volumen(puntos, caras) -> float:
    total = 0.0
    for cara in caras:
        a = puntos[cara[0]]
        for i in range(1, len(cara) - 1):
            b, c = puntos[cara[i]], puntos[cara[i + 1]]
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return total / 6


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


def _pieza(dato: dict, n: int) -> dict:
    if not isinstance(dato, dict):
        raise Fallo("Cada pieza es un objeto con su `forma` y sus medidas.", "SKETCHUP_PIEZA", 400)
    nombre = " ".join(str(dato.get("nombre") or f"pieza {n}").split())[:60]
    forma, que = pc.plano(str(dato.get("forma") or "")).strip(), f"«{nombre}»"
    conocidos = {"nombre", "forma", "color", "repite", "en", *{
        "caja": ("medidas",), "cilindro": ("diametro", "largo", "eje"), "tubo": ("diametro", "interior", "largo", "eje"),
        "prisma": ("perfil", "largo", "eje")}.get(forma, ())}
    if forma not in ("caja", "cilindro", "tubo", "prisma"):
        raise Fallo(f"{que}: la forma es caja, cilindro, tubo o prisma.", "SKETCHUP_PIEZA", 400)
    sobran = sorted(set(dato) - conocidos)
    if sobran:
        raise Fallo(f"{que}: una pieza de forma {forma} no lleva {', '.join(sobran)}.", "SKETCHUP_PIEZA", 400)
    en = _tres(dato.get("en") or [0, 0, 0], f"La posición de {que}")
    eje = str(dato.get("eje") or "z").lower()
    if eje not in EJES:
        raise Fallo(f"{que}: el eje es x, y o z.", "SKETCHUP_PIEZA", 400)
    hueco = None
    if forma == "caja":
        a, b, largo = _tres(dato.get("medidas"), f"Las medidas de {que}", CHICO, GRANDE)
        perfil, eje = [(0, 0), (a, 0), (a, b), (0, b)], "z"
    else:
        largo = _numero(dato.get("largo"), f"El largo de {que}", CHICO, GRANDE)
        if forma == "prisma":
            crudo = dato.get("perfil")
            if not isinstance(crudo, list) or not 3 <= len(crudo) <= 100 or any(
                    not isinstance(p, (list, tuple)) or len(p) != 2 for p in crudo):
                raise Fallo(f"{que}: el perfil son entre 3 y 100 puntos [a, b], en milímetros.", "SKETCHUP_PIEZA", 400)
            perfil = [tuple(_numero(v, f"Un punto del perfil de {que}") for v in p) for p in crudo]
            if perfil[0] == perfil[-1]:
                perfil.pop()
            if any(math.dist(a, b) < CHICO for a, b in zip(perfil, perfil[1:] + perfil[:1])):
                raise Fallo(f"{que}: hay dos puntos del perfil a menos de 1 mm.", "SKETCHUP_PIEZA", 400)
            if len(perfil) < 3 or abs(_area(perfil)) < 1 or _cruza(perfil):
                raise Fallo(f"{que}: el perfil se cruza consigo mismo o no encierra nada.", "SKETCHUP_PIEZA", 400)
        else:
            diametro = _numero(dato.get("diametro"), f"El diámetro de {que}", 3, GRANDE)
            interior = diametro
            if forma == "tubo":
                interior = _numero(dato.get("interior"), f"El diámetro interior de {que}", 3, GRANDE)
                if diametro - interior < 2 * CHICO:
                    raise Fallo(f"{que}: entre el diámetro ({diametro:g}) y el interior ({interior:g}) queda menos de 1 mm de "
                                "pared.", "SKETCHUP_PIEZA", 400)
            lados = max(6, min(48 if diametro > 400 else 24, int(interior * 2)))
            perfil = _redondo(diametro, lados)
            hueco = _redondo(interior, lados) if forma == "tubo" else None
    puntos, caras = _levanta(perfil, largo, eje, en, hueco)
    sale = {"nombre": nombre, "forma": forma, "puntos": puntos, "caras": caras, "curva": forma in ("cilindro", "tubo")}
    color = dato.get("color")
    if color not in (None, ""):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color)):
            raise Fallo(f"{que}: el color va como #d9dde2.", "SKETCHUP_PIEZA", 400)
        sale["color"] = str(color).lower()
    copias = _copias(dato.get("repite"), que)
    if copias:
        sale["copias"] = copias
    return sale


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
    hechas = [_pieza(p, n) for n, p in enumerate(piezas, 1)]
    if sum(len(p.get("copias") or [0]) for p in hechas) > COPIAS:
        raise Fallo(f"Son más de {COPIAS} piezas contando las repetidas. Simplifícalo.", "SKETCHUP_PIEZA", 400)
    esquinas = [[q + (c[i] if c else 0) for i, q in enumerate(p)] for h in hechas for p in h["puntos"]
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


def ojo(herramienta: str, datos: dict) -> list[str]:
    """Lo que la persona tiene que ver de un vistazo antes de aprobar."""
    try:
        if herramienta == "crear_equipo":
            e = equipo(datos.get("nombre"), datos.get("piezas"), datos.get("en"), datos.get("giro"), datos.get("etiqueta"))
            cuantas = sum(len(p.get("copias") or [0]) for p in e["piezas"])
            return [f"añade al modelo abierto «{e['nombre']}», de {_medidas(e['caja'])} (ancho × fondo × alto), con {cuantas} "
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
        if m["inclinado"] or not recto:
            apunta("están girados fuera de los ejes; mira si es a propósito", f, de,
                   "inclinado" if m["inclinado"] else f"{m['giro']:g}°")
        if SIN_NOMBRE.fullmatch((f["nombre"] or f["definicion"]).strip()):
            apunta("no tienen nombre propio", f, de)
        if not de and caja:
            mayor = max(b - a for a, b in zip(*caja))
            if mayor < 10 or mayor > 200_000:
                apunta("tienen una medida rara: ¿metros tomados por milímetros, o al revés?", f, de, _medidas(caja))
        clave = (de, f["definicion"], tuple(round(x, 3) for x in f["matriz"]))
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


def crear(nombre, piezas, en=None, giro=0, etiqueta=None, descripcion=None, ventana=None) -> dict:
    dato = equipo(nombre, piezas, en, giro, etiqueta, descripcion)
    puesto = _dicho(_pide("crea", dato, ventana))
    puesto.pop("solido", None)
    return {"puesto": puesto, "piezas": sum(len(p.get("copias") or [0]) for p in dato["piezas"]),
            "comprobado": "cada pieza es un sólido cerrado y las medidas son las pedidas", "avisos": _tamano(dato["caja"])}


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

    @su.tool(name="crear_equipo", annotations=pone, description=(
        "Crea un equipo como un solo componente hecho de piezas y lo pone en el modelo. TODO EN MILÍMETROS. El equipo se "
        "dibuja alrededor de su punto de inserción [0, 0, 0] (x = ancho, y = fondo, z = alto) y `en` dice dónde va ese punto "
        "en el modelo; `giro`, grados sobre la vertical. Cada pieza: `nombre`, `forma`, `en` [x, y, z], `color` #rrggbb y: "
        "caja: `medidas` [ancho, fondo, alto], `en` es su esquina más baja. cilindro: `diametro`, `largo`, `eje` x|y|z, `en` "
        "es el centro de su base. tubo: igual, con `interior` (diámetro). prisma: `perfil` [[a, b], …] y `largo` por `eje` "
        "(con eje z el perfil es [x, y]; con x, [y, z]; con y, [x, z]). `repite`: {veces, paso: [x, y, z]}, para aletas o "
        "lamas; una lista de dos hace una cuadrícula. Si una pieza no queda como sólido cerrado, no se pone nada."))
    def _crear(nombre: str, piezas: list[dict[str, Any]], en: list[float] | None = None, giro: float = 0,
               etiqueta: str = "", descripcion: str = "", ventana: int | None = None) -> str:
        return dice(crear, nombre, piezas, en, giro, etiqueta, descripcion, ventana)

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
