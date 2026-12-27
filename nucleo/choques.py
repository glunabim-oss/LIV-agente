"""Choques entre modelos IFC, medidos sobre la geometria de verdad.

Como se mide. Primero se descartan los pares cuyas cajas ni se tocan. De los que quedan se corta un cuerpo
con el otro y se mira la parte comun: su volumen, donde esta y cuanto se meten uno en otro, que es el ancho
mas estrecho de esa parte. Asi un roce de 1 mm no sale como si fueran 300.

Lo que no se puede medir se dice. Un elemento sin geometria, una malla abierta o un par que hace caer al
motor quedan en su lista, nunca en silencio: «no hay choques» y «no he podido mirarlo» no son lo mismo.

Todo pasa en un proceso aparte (`obrero`). El motor de geometria es C++ y un modelo mal hecho puede
tumbarlo; si cae en un par, se apunta ese par y se sigue por el siguiente.

Las coordenadas van en metros, respecto a un origen que se elige cerca del modelo y se vuelve a sumar al
final: con las de un levantamiento, a cientos de kilometros del cero, el motor deja de ver choques.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

from . import lugar, openbim, pc
from .errores import Fallo

DENSA = 400                       # caras a partir de las que compensa el motor de mallas
CARAS = 9000                      # y a partir de las que cortar solidos tarda demasiado
CAIDAS = 8                        # veces que se vuelve a levantar el obrero
MUDO = 100                        # segundos sin decir nada: se ha atascado en ese par
SIN_CORTE = 1e-9                  # m3: menos que esto es el ruido del calculo
RUIDO = 0.01                      # mm: un choque de justo el minimo cuenta, aunque las cuentas den 4,9999
PEGADO = 1e-6                     # m: dos caras juntas, con el ruido de las cuentas
GUARDA = 20_000                   # pares que rozan o van unidos y se apuntan, para contestar luego por una incidencia
PARES = 400_000


# ───── Geometria ────────────────────────────────────────────────────

def _motor():
    openbim._biblioteca()
    import ifcopenshell.geom as geom
    import ifcopenshell.ifcopenshell_wrapper as envoltorio
    import numpy as np
    return geom, envoltorio, np


def _ajustes(origen, solido: bool = False):
    geom, envoltorio, _ = _motor()
    s = geom.settings()
    s.set("use-world-coords", True)
    s.set("reorient-shells", True)
    s.set("model-offset", tuple(-float(c) for c in origen))
    if solido:
        s.set("iterator-output", envoltorio.NATIVE)
    return s


def origen(modelo) -> tuple[float, float, float]:
    """Un punto cerca de la geometria, en metros enteros: el del primer elemento colocado."""
    util, np = openbim._biblioteca().util, _motor()[2]
    escala = util.unit.calculate_unit_scale(modelo.ifc)
    for f in modelo.filas:
        try:
            g = _motor()[0].create_shape(_ajustes((0, 0, 0)), f["e"]).geometry
            punto = np.array(g.verts[:3], dtype=float)
        except Exception:                         # noqa: BLE001 - sin geometria: vale otro
            try:
                punto = util.placement.get_local_placement(f["e"].ObjectPlacement)[:3, 3] * escala
            except Exception:                     # noqa: BLE001
                continue
        if np.all(np.isfinite(punto)):
            return tuple(float(round(c)) for c in punto)
    return 0.0, 0.0, 0.0


def con_partes(modelo, filas: list[dict]) -> list[dict]:
    """Un muro cortina o una escalera no tienen cuerpo propio: lo tienen sus partes."""
    util, sale, vistos = openbim._biblioteca().util.element, [], set()
    cola = list(filas)
    while cola:
        f = cola.pop(0)
        if f["guid"] in vistos:
            continue
        vistos.add(f["guid"])
        if getattr(f["e"], "Representation", None) is None:
            partes = [p for p in util.get_parts(f["e"]) or [] if modelo.tiene(getattr(p, "GlobalId", ""))]
            if partes:
                cola[:0] = [modelo.fila(p.GlobalId) for p in partes]
                continue
        sale.append(f)
    return sale


def mallas(modelo, filas: list[dict], cero, avisa=None) -> dict:
    """La malla de cada elemento, {guid: (puntos en metros desde `cero`, caras)}. Los que no salen, no estan."""
    geom, _, np = _motor()
    faltan = [f["e"] for f in filas if (cero, f["guid"]) not in modelo.mallas and getattr(f["e"], "Representation", None) is not None]
    if faltan:
        vuelta = geom.iterator(_ajustes(cero), modelo.ifc, max(1, min(4, (os.cpu_count() or 2) - 1)), include=faltan)
        if vuelta.initialize():
            dicho = time.monotonic()
            while True:
                g = vuelta.get()
                puntos = np.array(g.geometry.verts, dtype=float).reshape(-1, 3)
                caras = np.array(g.geometry.faces, dtype=np.int64).reshape(-1, 3)
                if len(caras) and np.all(np.isfinite(puntos)):
                    modelo.mallas[(cero, g.guid)] = (puntos, caras)
                if avisa and time.monotonic() - dicho > 0.5:
                    dicho = time.monotonic()
                    avisa(int(vuelta.progress()))
                if not vuelta.next():
                    break
    return {f["guid"]: modelo.mallas[(cero, f["guid"])] for f in filas if (cero, f["guid"]) in modelo.mallas}


def cajas(modelo, guids=None) -> dict:
    """La caja de cada elemento, en metros del modelo: {guid: ((x, y, z), (x, y, z))}."""
    np = _motor()[2]
    cero = origen(modelo)
    filas = [modelo.fila(g) for g in guids] if guids is not None else [f for f in modelo.filas if f["clase"] != "IfcSpace"]
    suma = np.array(cero)
    return {g: (tuple((p.min(0) + suma).tolist()), tuple((p.max(0) + suma).tolist())) for g, (p, _) in mallas(modelo, filas, cero).items()}


ABIERTA, CERRADA, PERFECTA = 0, 1, 2


def _cuerpo(np, malla) -> tuple[int, float]:
    """Si la malla encierra un volumen, y cuanto (m3). En una superficie cerrada, la suma de cada punto por la
    normal de su cara da el volumen en los tres ejes y nada en los cruzados: a una lamina, a un tubo sin tapas
    o a una caja sin fondo no les sale. Y aguanta las costuras mal casadas, que son corrientes en un IFC."""
    p, caras = malla
    a, b, c = (p[caras[:, i]] - p.mean(0) for i in range(3))
    normal = np.cross(b - a, c - a) / 2
    suma = ((a + b + c) / 3).T @ normal
    volumen = float(np.trace(suma)) / 3
    talla = float(np.linalg.norm(normal, axis=1).sum()) * float(np.linalg.norm(p.max(0) - p.min(0)))
    if talla <= 0 or abs(volumen) < 1e-9 or float(np.abs(suma - volumen * np.eye(3)).max()) > max(1e-6 * talla, 1e-3 * abs(volumen)):
        return ABIERTA, 0.0
    return (PERFECTA if _casada(np, malla) else CERRADA), abs(volumen)


def _casada(np, malla) -> bool:
    """Cada canto lo comparten justo dos caras, una en cada sentido: lo que pide el motor de mallas."""
    caras = malla[1]
    cantos = np.concatenate([caras[:, [0, 1]], caras[:, [1, 2]], caras[:, [2, 0]]])
    n = int(caras.max()) + 1
    ida, vuelta = cantos[:, 0] * n + cantos[:, 1], cantos[:, 1] * n + cantos[:, 0]
    unicos, veces = np.unique(ida, return_counts=True)
    return bool((veces == 1).all() and len(unicos) == len(np.unique(vuelta)) and np.array_equal(unicos, np.unique(vuelta)))


# ───── Un par ──────────────────────────────────────────────────────

def _trozos(np, puntos, caras) -> list:
    """Las partes sueltas de una malla: un ducto puede cortar una viga por dos sitios."""
    padre = list(range(len(puntos)))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i
    # Dos puntos en el mismo sitio son el mismo, aunque la malla los repita.
    _, junto = np.unique(np.round(puntos, 6), axis=0, return_inverse=True)
    primero = {}
    for i, j in enumerate(np.ravel(junto).tolist()):
        padre[raiz(i)] = raiz(primero.setdefault(j, i))
    for a, b, c in caras.tolist():
        padre[raiz(a)] = raiz(b)
        padre[raiz(b)] = raiz(c)
    de = np.array([raiz(i) for i in caras[:, 0].tolist()])
    return [caras[de == r] for r in np.unique(de)]


def _estrecho(np, puntos, caras) -> float:
    """Lo mas estrecho de un cuerpo, mirado de frente a cada una de sus caras: cuanto se mete uno en otro."""
    a, b, c = (puntos[caras[:, i]] for i in range(3))
    normal = np.cross(b - a, c - a)
    largo = np.linalg.norm(normal, axis=1)
    buenas = largo > max(1e-12, float(largo.max()) * 1e-6)
    if not buenas.any():
        return 0.0
    suyas = normal[buenas] / largo[buenas][:, None]
    suyas = np.unique(np.round(suyas * np.where(suyas[:, [0]] + 1e-3 * suyas[:, [1]] + 1e-6 * suyas[:, [2]] < 0, -1, 1), 4), axis=0)[:3000]
    p = puntos[np.unique(caras)]
    lejos = p @ (suyas / np.linalg.norm(suyas, axis=1)[:, None]).T
    return float((lejos.max(0) - lejos.min(0)).min())


def _se_cortan(np, a, b) -> bool:
    """Si se cruzan las superficies de dos mallas. Para lo que no es un cuerpo cerrado. Un canto que cae justo en
    el borde de una cara no se ve cruzar: se prueba tambien moviendo una de las dos un pelo a cada lado. Las
    que solo se tocan se cruzan hacia un lado y no hacia el otro; las que se cruzan, hacia los dos."""
    pelo = np.array([1.1e-4, 1.7e-4, 1.3e-4])
    return _cruzan(np, a, b) or (_cruzan(np, (a[0] + pelo, a[1]), b) and _cruzan(np, (a[0] - pelo, a[1]), b))


def _cruzan(np, a, b) -> bool:
    abajo, arriba = np.maximum(a[0].min(0), b[0].min(0)) - 1e-6, np.minimum(a[0].max(0), b[0].max(0)) + 1e-6

    def cerca(m):
        t = m[0][m[1]]
        return t[np.all((t.min(1) <= arriba) & (t.max(1) >= abajo), axis=1)]
    ta, tb = cerca(a), cerca(b)
    for unos, otros in ((ta, tb), (tb, ta)):
        if not len(unos) or not len(otros):
            return False
        de = np.concatenate([unos[:, 0], unos[:, 1], unos[:, 2]])
        hasta = np.concatenate([unos[:, 1], unos[:, 2], unos[:, 0]])
        v0, e1, e2 = otros[:, 0], otros[:, 1] - otros[:, 0], otros[:, 2] - otros[:, 0]
        paso = max(1, 400_000 // max(1, len(otros)))
        for i in range(0, len(de), paso):
            o, d = de[i:i + paso][:, None], (hasta - de)[i:i + paso][:, None]
            h = np.cross(d, e2[None])
            det = (e1[None] * h).sum(-1)
            with np.errstate(divide="ignore", invalid="ignore"):
                f = 1.0 / det
                s = o - v0[None]
                u = f * (s * h).sum(-1)
                q = np.cross(s, e1[None])
                v = f * (np.broadcast_to(d, q.shape) * q).sum(-1)
                t = f * (e2[None] * q).sum(-1)
                if ((np.abs(det) > 1e-14) & (u > 1e-9) & (v > 1e-9) & (u + v < 1 - 1e-9) & (t > 1e-6) & (t < 1 - 1e-6)).any():
                    return True
    return False


class Medidor:
    """Corta pares de elementos de dos modelos. Guarda los solidos ya hechos."""

    def __init__(self, a, b, cero):
        self.a, self.b, self.cero = a, b, cero
        self.geom, _, self.np = _motor()
        self.ajustes = _ajustes(cero, solido=True)
        self._hechos: dict = {}
        self._cuerpos: dict = {}

    def _cuerpo(self, modelo, guid) -> tuple[int, float]:
        clave = (id(modelo), guid)
        if clave not in self._cuerpos:
            self._cuerpos[clave] = _cuerpo(self.np, modelo.mallas[(self.cero, guid)])
        return self._cuerpos[clave]

    def _solido(self, modelo, guid, motor):
        clave = (id(modelo), guid, motor)
        if clave not in self._hechos:
            if len(self._hechos) > 20_000:
                self._hechos.clear()
            cuerpo = self.geom.create_shape(self.ajustes, modelo.fila(guid)["e"], geometry_library=motor).geometry
            suyos = [cuerpo.item(i) for i in range(cuerpo.size())]
            if self._cuerpo(modelo, guid)[0] != PERFECTA:       # con costuras sueltas, el motor puede no haber hecho un solido
                tiene, deberia = sum(_volumen(x) for x in suyos), self._cuerpo(modelo, guid)[1]
                if abs(tiene - deberia) > 0.02 * deberia:
                    suyos = None
            self._hechos[clave] = suyos
        if self._hechos[clave] is None:
            raise ValueError("no es un solido")
        return self._hechos[clave]

    def _comun(self, ga, gb, motor) -> list:
        """Las partes comunes: (volumen en m3, puntos, caras)."""
        sale = []
        for x in self._solido(self.a, ga, motor):
            for y in self._solido(self.b, gb, motor):
                corte = x.intersect(y)
                volumen = _volumen(corte)
                if volumen <= SIN_CORTE:
                    continue
                malla = corte.triangulate(self.geom.settings())
                puntos = self.np.array(malla.verts, dtype=float).reshape(-1, 3)
                caras = self.np.array(malla.faces, dtype=self.np.int64).reshape(-1, 3)
                if len(caras):
                    sale.append((volumen, puntos, caras))
        return sale

    def mide(self, ga, gb) -> dict | None:
        """El choque de dos elementos, o None si no se meten uno en otro."""
        np, ma, mb = self.np, self.a.mallas[(self.cero, ga)], self.b.mallas[(self.cero, gb)]
        caras = len(ma[1]) + len(mb[1])
        (como_a, va), (como_b, vb) = self._cuerpo(self.a, ga), self._cuerpo(self.b, gb)
        cerradas, perfectas = bool(como_a and como_b), como_a == como_b == PERFECTA
        abajo, arriba = np.maximum(ma[0].min(0), mb[0].min(0)), np.minimum(ma[0].max(0), mb[0].max(0))
        # El motor de mallas es exacto y mucho mas rapido con piezas de muchas caras, pero con una malla abierta
        # se cae: solo entra si las dos son cuerpos enteros.
        motores = (["manifold"] if perfectas and caras > DENSA else []) + (["opencascade"] if cerradas and caras <= CARAS else [])
        partes, medido = [], False
        for motor in motores:
            try:
                partes = self._comun(ga, gb, motor)
                # La parte comun cabe en los dos. Si el motor dice otra cosa, se ha equivocado y no vale.
                if any((p.min(0) < abajo - 1e-3).any() or (p.max(0) > arriba + 1e-3).any() for _, p, _ in partes) \
                        or sum(p[0] for p in partes) > min(va, vb) * 1.01 + SIN_CORTE:
                    partes = []
                    continue
                medido = True
                break
            except Exception:                     # noqa: BLE001 - ese motor no puede con el par
                continue
        if partes:
            trozos = [(puntos, t) for _, puntos, cs in partes for t in _trozos(np, puntos, cs)]
            zonas = sorted(((_estrecho(np, p, t), p[np.unique(t)]) for p, t in trozos), key=lambda z: -z[0])
            todos = zonas[0][1]
            return {"mm": round(zonas[0][0] * 1000, 1), "dm3": round(sum(p[0] for p in partes) * 1000, 3), "sitios": len(zonas),
                    "zona": [todos.min(0).tolist(), todos.max(0).tolist()]}
        if medido:
            return None
        # Una superficie abierta no tiene dentro: solo se sabe si se cruza con la otra, o si esta metida en ella.
        if not _se_cortan(np, ma, mb) and not (como_b and _dentro(np, ma, mb)) and not (como_a and _dentro(np, mb, ma)):
            return None
        return {"mm": None, "por": "uno de los dos no es un cuerpo cerrado" if not cerradas else "el motor no ha podido cortarlos",
                "sitios": 1, "zona": [abajo.tolist(), arriba.tolist()]}


def _volumen(cuerpo) -> float:
    v = cuerpo.volume()
    return abs(float(v.to_double() if hasattr(v, "to_double") else v))


def _dentro(np, de, cuerpo) -> bool:
    """Si un punto de la primera malla cae dentro de la segunda: cuantas veces sale un rayo de ella."""
    p, (q, caras) = de[0][de[1][0]].mean(0), cuerpo
    if (p < q.min(0)).any() or (p > q.max(0)).any():
        return False
    v0, e1, e2 = q[caras[:, 0]], q[caras[:, 1]] - q[caras[:, 0]], q[caras[:, 2]] - q[caras[:, 0]]
    rayo = np.array([0.5257311, 0.3090170, 0.7925])            # torcido, para no ir a lo largo de una cara
    h = np.cross(rayo[None], e2)
    det = (e1 * h).sum(-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = p - v0
        u = (s * h).sum(-1) / det
        g = np.cross(s, e1)
        v = (g @ rayo) / det
        t = (e2 * g).sum(-1) / det
    return bool(((np.abs(det) > 1e-14) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)).sum() % 2)


# ───── El trabajo entero (en su proceso) ────────────────────────────────────

def _unidos(modelo, filas) -> set:
    """Pares que se tocan porque van conectados, o porque uno es parte del otro: no son choques."""
    util, sale = openbim._biblioteca().util.element, set()
    for f in filas:
        for guid in modelo.uniones.get(f["guid"], set()) | {getattr(p, "GlobalId", "") for p in util.get_parts(f["e"]) or []}:
            sale |= {(f["guid"], guid), (guid, f["guid"])}
    return sale


def _mapa(modelo) -> tuple:
    """Donde dice el archivo que esta su cero en el mapa."""
    for m in openbim._de_clase(modelo.ifc, "IfcMapConversion"):
        return tuple(round(float(getattr(m, c) or 0), 3) for c in ("Eastings", "Northings", "OrthogonalHeight"))
    return ()


def busca(pedido: dict, di) -> None:
    """Los choques de lo que se pide. `di` recibe cada novedad: el obrero la escribe y quien lo vigila la lee."""
    _, _, np = _motor()
    a = openbim.abre(pedido["a"]["archivo"])
    b = openbim.abre(pedido["b"]["archivo"])
    minimo, holgura = float(pedido["minimo_mm"]), float(pedido.get("holgura_mm") or 0)
    fa, fb = (con_partes(m, openbim.elige(m, pedido[c].get("cuales"))) for m, c in ((a, "a"), (b, "b")))
    for m, f, c in ((a, fa, "a"), (b, fb, "b")):
        if not f:
            raise Fallo(f"En «{m.nombre}» no hay elementos que cumplan lo que has pedido"
                        + (f" ({pedido[c]['cuales']})" if pedido[c].get("cuales") else "") + ".", "OPENBIM_NADA", 404)
    cero = tuple(pedido.get("cero") or origen(a))
    di({"cero": cero, "fase": "geometria"})
    ga = mallas(a, fa, cero, lambda n: di({"va": n // 2}))
    gb = mallas(b, fb, cero, lambda n: di({"va": 50 + n // 2}))
    ojo = []
    mapas = _mapa(a), _mapa(b)
    if a is not b and all(mapas) and mapas[0] != mapas[1]:
        ojo.append(f"Los dos modelos dicen tener el origen en sitios distintos del mapa ({mapas[0]} y {mapas[1]}). Los comparo por sus coordenadas "
                   "propias: comprueba que comparten origen.")
    if not ga or not gb:
        raise Fallo("Ninguno de esos elementos tiene geometría que se pueda medir.", "OPENBIM_NADA", 404)
    ka, kb = sorted(ga), sorted(gb)
    a0, a1 = (np.array([getattr(ga[k][0], f)(0) for k in ka]) for f in ("min", "max"))
    b0, b1 = (np.array([getattr(gb[k][0], f)(0) for k in kb]) for f in ("min", "max"))
    aparte = np.maximum(0, np.maximum(b0.min(0) - a1.max(0), a0.min(0) - b1.max(0)))
    if float(np.linalg.norm(aparte)) > 1:
        ojo.append(f"Los dos conjuntos están separados {np.linalg.norm(aparte):.0f} m: no pueden chocar. Si deberían coincidir, los modelos no "
                   "comparten origen.")
    unidos = _unidos(a, fa) if a is b else set()
    pares, conectados, margen = [], [], holgura / 1000
    propios = set(ka) & set(kb) if a is b else set()
    for i, x in enumerate(ka):
        for j in np.nonzero(np.all((a0[i] < b1 + margen) & (a1[i] > b0 - margen), axis=1))[0].tolist():
            y = kb[j]
            if a is b and (x == y or (x in propios and y in propios and y < x)):
                continue
            if (x, y) in unidos:
                conectados.append((x, y))
                continue
            solape = np.minimum(a1[i], b1[j]) - np.maximum(a0[i], b0[j])
            llanos = (a1[i] - a0[i] < 1e-6) | (b1[j] - b0[j] < 1e-6)      # una lamina no tiene grueso: por ahi no se mide
            if llanos.any() and not llanos.all() and (solape[llanos] >= 0).all():
                solape = solape[~llanos]
            hondo = float(solape.min())
            pares.append((x, y, hondo))
    if len(pares) > PARES:
        raise Fallo(f"Son {len(pares):,} pares por mirar: demasiados de una vez. Acótalo por planta, por sistema o por clase.".replace(",", "."),
                    "OPENBIM_MUCHO", 413)
    di({"pares": len(pares), "conectados": len(conectados), "van_unidos": conectados[:GUARDA], "ojo": ojo, "miro": [len(fa), len(fb)],
        "sin_geometria": [[f["guid"] for f in fa if f["guid"] not in ga][:200], [f["guid"] for f in fb if f["guid"] not in gb][:200]],
        "faltan": [len(fa) - len(ga), len(fb) - len(gb)], "fase": "pares",
        "cajas": {m: {k: np.round(np.concatenate([g[k][0].min(0), g[k][0].max(0)]), 3).tolist() for k in ks}
                  for m, g, ks in (("a", ga, ka), ("b", gb, kb))}})
    medidor, cerca, vistos = Medidor(a, b, cero), [], {tuple(p) for p in pedido.get("vistos") or []}
    for n, (x, y, hondo) in enumerate(pares):
        if n < int(pedido.get("desde") or 0):     # medido antes de una caida: si no se tocaba, falta mirar a cuanto queda
            if holgura and (x, y) not in vistos:
                cerca.append((x, y))
            continue
        if hondo <= PEGADO:
            cerca.append((x, y))
            continue
        di({"par": n, "de": [x, y]})
        dicho = medidor.mide(x, y)
        if dicho is None:
            if holgura:
                cerca.append((x, y))
        elif (dicho["mm"] if dicho["mm"] is not None else hondo * 1000) < minimo - RUIDO:
            # Sin medida (una malla abierta) vale lo que se meten sus cajas: mas que eso no puede ser.
            di({"roce": [x, y, dicho["mm"]], **_pegados(a, b, cero, x, y, holgura, dicho["mm"] or hondo * 1000)})
        else:
            di({"choque": {"a": x, "b": y, **dicho}})
    if holgura and cerca:
        di({"fase": "holguras"})
        for x, y, metros, punto in _separacion(a, b, cero, cerca, margen):
            di({"cerca": {"a": x, "b": y, "separacion_mm": round(metros * 1000, 1), "zona": [punto, punto]}})
    di({"fin": True})


def _pegados(a, b, cero, x, y, holgura, mm) -> dict:
    """Un roce, si lo que se busca es separacion: no la hay, y se dice cuanto se meten."""
    if not holgura:
        return {}
    np, p, q = _motor()[2], a.mallas[(cero, x)][0], b.mallas[(cero, y)][0]
    medio = ((np.maximum(p.min(0), q.min(0)) + np.minimum(p.max(0), q.max(0))) / 2).tolist()
    return {"cerca": {"a": x, "b": y, "separacion_mm": 0.0, "mm": round(mm, 1), "zona": [medio, medio]}}


def _separacion(a, b, cero, pares, margen):
    """Los pares que no llegan a chocar pero quedan a menos de lo pedido."""
    geom, _, np = _motor()
    arbol = geom.tree(backend="opencascade.trianglebvh")
    for m, guids in ((a, {x for x, _ in pares}), (b, {y for _, y in pares})):
        suyos = [m.fila(g)["e"] for g in sorted(guids)]
        vuelta = geom.iterator(_ajustes(cero), m.ifc, 1, include=suyos)
        if vuelta.initialize():
            while True:
                arbol.add_element(vuelta.get())
                if not vuelta.next():
                    break
    por: dict = {}
    for x, y in pares:
        por.setdefault(x, []).append(y)
    for x, suyos in por.items():
        mejor: dict = {}
        for c in arbol.clash_clearance_many([a.fila(x)["e"]], [b.fila(y)["e"] for y in suyos], clearance=margen, check_all=True):
            otro = next((g for g in (c.b.GlobalId, c.a.GlobalId) if g != x or a is not b), "")
            if otro not in suyos:
                otro = c.a.GlobalId
            metros = float(np.linalg.norm(np.array(list(c.p1)) - np.array(list(c.p2))))
            if metros <= margen and (otro not in mejor or metros < mejor[otro][0]):
                mejor[otro] = metros, [round(float(v), 4) for v in c.p1]
        for y, (metros, punto) in sorted(mejor.items()):
            yield x, y, metros, punto


def obrero() -> None:
    """El proceso que mide: lee el pedido y va escribiendo lineas de JSON."""
    sale = sys.stdout.buffer

    def di(cosa: dict) -> None:
        sale.write(json.dumps(cosa, ensure_ascii=True).encode("ascii") + b"\n")
        sale.flush()
    try:
        busca(json.loads(sys.stdin.buffer.read()), di)
    except Fallo as fallo:
        di({"fallo": [str(fallo), fallo.code, fallo.status]})
    except MemoryError:
        di({"fallo": ["No hay memoria para esos modelos. Acótalo por planta o por sistema.", "OPENBIM_MEMORIA", 507]})


# ───── Quien lo vigila ───────────────────────────────────────────────

ARRANCA = ("import sys; n = int(sys.argv[1]); sys.path[:0] = sys.argv[2:2 + n]; sys.argv = sys.argv[:1]; "
           "from nucleo.choques import obrero; obrero()")


SIN_HOLGURAS = "Los que quedan demasiado cerca sin tocarse no se han podido mirar: el motor de geometría se ha caído al medirlos. Prueba por planta."


def carpeta() -> Path:
    return lugar.AGENTE / "choques"


class Trabajo:
    """Una busqueda de choques en marcha. Se puede preguntar como va, y pararla."""

    def __init__(self, pedido: dict):
        self.pedido, self.fallo, self.fase = dict(pedido), None, "abriendo los modelos"
        self.van = self.pares = 0
        self.dicho: dict = {"choques": [], "cerca": [], "roces": 0, "rozan": [], "sin_medir": [], "ojo": []}
        self.empezado, self.acabado = time.monotonic(), threading.Event()
        self._proceso: subprocess.Popen | None = None
        self._parado = False
        self._hilo = threading.Thread(target=self._corre, daemon=True, name="choques")
        self._hilo.start()

    def como_va(self) -> str:
        if self.fase == "pares" and self.pares:
            return f"midiendo: {self.van} de {self.pares} pares, {len(self.dicho['choques'])} choques hasta ahora"
        return {"geometria": f"preparando la geometría ({self.van} %)", "holguras": "midiendo las separaciones"}.get(self.fase, self.fase)

    def para(self) -> None:
        self._parado = True
        if self._proceso:
            self._proceso.kill()

    def _corre(self) -> None:
        try:
            for _ in range(CAIDAS + 1):
                par = self._vuelta()
                if par is None:
                    break
                self.dicho["sin_medir"].append(par[1])
                self.pedido["desde"] = par[0] + 1
                if self.pedido.get("holgura_mm"):
                    self.pedido["vistos"] = [[c["a"], c["b"]] for c in self.dicho["choques"] + self.dicho["cerca"]] + self.dicho["sin_medir"]
            else:
                self.dicho["ojo"].append(f"El motor de geometría se ha caído {CAIDAS + 1} veces con estos modelos y lo he dejado ahí: "
                                         f"quedan {max(0, self.pares - self.van)} pares sin mirar.")
                self.dicho["a_medias"] = True
                if self.pedido.get("holgura_mm"):
                    self.dicho["ojo"].append(SIN_HOLGURAS)
        except Fallo as fallo:
            self.fallo = fallo
        except Exception as exc:                  # noqa: BLE001 - lo que falle se cuenta
            self.fallo = Fallo(f"No he podido buscar los choques ({type(exc).__name__}).", "OPENBIM_CHOQUES", 500)
        finally:
            self.acabado.set()

    def _vuelta(self):
        """Un obrero, de principio a fin. Si se cae a mitad de un par, devuelve cual."""
        rutas = [p for p in dict.fromkeys(sys.path) if p]
        proceso = self._proceso = subprocess.Popen(
            [sys.executable, "-E", "-s", "-B", "-c", ARRANCA, str(len(rutas)), *rutas], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, creationflags=pc.SIN_VENTANA)
        habla = [time.monotonic()]

        def vigila():                             # atascado en un par: se corta y se sigue por el siguiente
            while proceso.poll() is None:
                if time.monotonic() - habla[0] > (MUDO if self.fase == "pares" else MUDO * 9):
                    proceso.kill()
                time.sleep(0.5)
        try:
            proceso.stdin.write(json.dumps(self.pedido).encode())
            proceso.stdin.close()
            threading.Thread(target=vigila, daemon=True, name="choques-vigila").start()
            ultimo, fin = None, False
            for linea in proceso.stdout:
                habla[0] = time.monotonic()
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue
                if "fallo" in d:
                    raise Fallo(*d["fallo"])
                self.fase = d.get("fase", self.fase)
                if "va" in d:
                    self.van = d["va"]
                if "cero" in d:
                    self.pedido["cero"] = self.dicho["cero"] = d["cero"]
                if "pares" in d:
                    self.pares, self.van = d["pares"], int(self.pedido.get("desde") or 0)
                    if "miro" not in self.dicho:
                        self.dicho["ojo"] += d["ojo"]
                    self.dicho.update({k: d[k] for k in ("miro", "conectados", "van_unidos", "faltan", "sin_geometria", "cajas")})
                if "par" in d:
                    ultimo, self.van = (d["par"], d["de"]), d["par"]
                if "roce" in d:
                    self.dicho["roces"] += 1
                    if len(self.dicho["rozan"]) < GUARDA:
                        self.dicho["rozan"].append(d["roce"])
                for cual, donde in (("choque", "choques"), ("cerca", "cerca")):
                    if cual in d:
                        self.dicho[donde].append(d[cual])
                fin = fin or bool(d.get("fin"))
            proceso.wait(30)
        finally:
            if proceso.poll() is None:
                proceso.kill()
            proceso.stdout.close()
            proceso.wait(10)
        if self._parado:
            raise Fallo("Has parado la búsqueda de choques.", "OPENBIM_PARADO", 409)
        if fin:
            return None
        if self.fase == "holguras":               # los choques ya estan medidos: no se tiran por esto
            self.dicho["ojo"].append(SIN_HOLGURAS)
            return None
        if ultimo is None or self.fase != "pares":
            raise Fallo("El motor de geometría se ha caído al preparar esos modelos: alguno lleva geometría estropeada. Prueba a acotar por planta o "
                        "por sistema para dar con el sitio.", "OPENBIM_CAIDO", 500)
        return ultimo


# ───── Lo que se cuenta ───────────────────────────────────────────────

def cuenta(trabajo: Trabajo, a, b) -> dict:
    """El resultado, con nombres: que choca con que, donde y cuanto. Se guarda con su numero."""
    d, cero = trabajo.dicho, trabajo.dicho.get("cero") or (0, 0, 0)

    def fila(c: dict) -> dict:
        x, y = a.fila(c["a"]), b.fila(c["b"])
        bajo, alto = c["zona"]
        sale = {"a": openbim.corta(x), "b": openbim.corta(y), "planta": x["planta"] or y["planta"],
                "punto_m": [round((p + q) / 2 + o, 3) for p, q, o in zip(bajo, alto, cero)]}
        if "separacion_mm" in c:
            return {**sale, "separacion_mm": c["separacion_mm"], **({"se_meten_mm": c["mm"]} if c.get("mm") else {})}
        sale["zona_mm"] = [round((q - p) * 1000) for p, q in zip(bajo, alto)]
        if c["mm"] is None:
            return {**sale, "se_meten_mm": None, "por": c["por"]}
        return {**sale, "se_meten_mm": c["mm"], "volumen_dm3": c["dm3"], **({"sitios": c["sitios"]} if c["sitios"] > 1 else {})}
    choques = sorted((fila(c) for c in d["choques"]), key=lambda c: (c["planta"], -(c["se_meten_mm"] if c["se_meten_mm"] is not None else 0),
                                                                     c["a"]["guid"], c["b"]["guid"]))
    for n, c in enumerate(choques, 1):
        c["n"] = n
    cerca = sorted((fila(c) for c in d["cerca"]), key=lambda c: (c["separacion_mm"], c["a"]["guid"], c["b"]["guid"]))
    for n, c in enumerate(cerca, len(choques) + 1):
        c["n"] = n
    pedido = trabajo.pedido
    return {"cuando": time.strftime("%Y-%m-%dT%H:%M:%S"), "a": {"archivo": str(a.ruta), "nombre": a.nombre, "sello": list(a.sello), **_solo(pedido["a"])},
            "b": {"archivo": str(b.ruta), "nombre": b.nombre, "sello": list(b.sello), **_solo(pedido["b"])}, "minimo_mm": pedido["minimo_mm"],
            "holgura_mm": pedido.get("holgura_mm") or 0, "cero": list(cero), "miro": d.get("miro"), "conectados": d.get("conectados", 0),
            "roces": d["roces"], "rozan": d["rozan"], "van_unidos": d.get("van_unidos") or [], "faltan": d.get("faltan"), "sin_geometria": d.get("sin_geometria"), "sin_medir": d["sin_medir"], "ojo": d["ojo"],
            "a_medias": bool(d.get("a_medias")), "choques": choques, "cerca": cerca, "cajas": d.get("cajas") or {}}


def _solo(parte: dict) -> dict:
    return {"cuales": parte["cuales"]} if parte.get("cuales") else {}


def resumen(hecho: dict, tope: int = 30) -> dict:
    """Lo que se le cuenta a la persona: cuantos, donde, los peores y lo que no se ha podido mirar."""
    todos, dicho = hecho["choques"], {"busqueda": hecho.get("numero"), "a": hecho["a"]["nombre"], "b": hecho["b"]["nombre"]}
    dicho["he_mirado"] = f"{hecho['miro'][0]} elementos contra {hecho['miro'][1]}" if hecho.get("miro") else ""
    dicho["choques"] = len(todos)
    if todos:
        dicho["por_planta"] = dict(Counter(c["planta"] or "(sin planta)" for c in todos).most_common(30))
        dicho["por_clase"] = dict(Counter(f"{c['a']['clase']} con {c['b']['clase']}" for c in todos).most_common(15))
        repiten = Counter(c["b"]["guid"] for c in todos).most_common(5)
        nombres = {c["b"]["guid"]: c["b"] for c in todos}
        dicho["los_que_mas_se_repiten"] = [f"{nombres[g].get('nombre') or nombres[g]['clase']} ({g}): {n} choques" for g, n in repiten if n > 1]
    peores = sorted(todos, key=lambda c: -(c["se_meten_mm"] if c["se_meten_mm"] is not None else 1e9))
    dicho["los_peores"] = peores[:tope]
    if len(todos) > tope:
        dicho["quedan"] = f"{len(todos) - tope} choques más: pídelos con `ver_choques`."
    if hecho["holgura_mm"]:
        dicho["demasiado_cerca"] = {"menos_de_mm": hecho["holgura_mm"], "cuantos": len(hecho["cerca"]), "los_mas_justos": hecho["cerca"][:10]}
    sin = {"roces de menos de " + f"{hecho['minimo_mm']:g} mm, que no cuento": hecho["roces"],
           "pares que se tocan porque van conectados": hecho["conectados"],
           "elementos sin geometría, que no he podido mirar": sum(hecho.get("faltan") or [0]),
           "pares en los que el motor ha fallado, sin medir": len(hecho["sin_medir"]),
           "choques que veo pero no puedo medir (malla abierta)": sum(c["se_meten_mm"] is None for c in todos)}
    dicho["lo_que_no_cuento"] = {k: v for k, v in sin.items() if v}
    if hecho["ojo"]:
        dicho["ojo"] = hecho["ojo"]
    return {k: v for k, v in dicho.items() if v not in (None, "", [], {})}


def guarda(hecho: dict) -> int:
    """Se queda guardado con su numero: de ahi salen luego las vistas y el BCF."""
    sitio = carpeta()
    sitio.mkdir(parents=True, exist_ok=True)
    viejos = sorted((int(p.stem) for p in sitio.glob("*.json") if p.stem.isdigit()), reverse=True)
    numero = (viejos[0] if viejos else 0) + 1
    hecho["numero"] = numero
    lugar.guarda(sitio / f"{numero}.json", hecho)
    for viejo in viejos[29:]:
        (sitio / f"{viejo}.json").unlink(missing_ok=True)
    return numero


def recuerda(numero) -> dict:
    try:
        n = int(str(numero).strip().lstrip("#"))
    except ValueError:
        raise Fallo("Las búsquedas de choques van por su número.", "OPENBIM_BUSQUEDA", 400) from None
    hecho = lugar.lee(carpeta() / f"{n}.json", None)
    if not isinstance(hecho, dict):
        raise Fallo(f"No tengo ninguna búsqueda de choques con el número {n}.", "OPENBIM_BUSQUEDA", 404)
    return hecho


def el_choque(hecho: dict, n) -> dict:
    suyo = next((c for c in hecho["choques"] + hecho["cerca"] if str(c["n"]) == str(n).strip()), None)
    if suyo is None:
        raise Fallo(f"En la búsqueda {hecho.get('numero')} no hay ningún choque {str(n)[:12]}.", "OPENBIM_BUSQUEDA", 404)
    return suyo
