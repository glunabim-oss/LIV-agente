"""Redes de ductos y tuberias en IFC: que lleva cada tramo, si todo esta conectado, y dibujar una red nueva.

    datos      cada tramo con su seccion, su largo, su caudal y su perdida, en unidades conocidas
    revisa     bocas sueltas, piezas mal puestas, saltos de seccion, redes partidas
    crea       una red nueva en IFC: tramos, codos, reducciones, derivaciones y equipos, unidos por sus bocas
    vuelta     que ha sobrevivido de una red al pasar por otro programa

Tres cuidados:

- Cada programa llama a sus datos como quiere. Aqui se buscan por su nombre y se dice cual se ha usado. Un numero
  sin unidad no se convierte ni se compara: se dice que falta.
- Aqui no se calcula nada de ventilacion. Un caudal o una perdida salen del archivo o de quien los pide.
- «Continua» quiere decir que habia bocas que mirar y estaban unidas. Un archivo sin bocas no se puede comprobar.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from collections import Counter

from . import openbim, pc
from .errores import Fallo

TRAMOS = ("IfcDuctSegment", "IfcPipeSegment", "IfcFlowSegment")
PIEZAS = ("IfcDuctFitting", "IfcPipeFitting", "IfcFlowFitting")
JUNTAS = 1.0                      # mm: dos extremos a menos de esto son el mismo punto
TOPE = 400                        # tramos que se dibujan de una vez
ANGULO = 1.0                      # grados: menos que esto es seguir recto

# ───── Leer los datos de cada tramo ───────────────────────────────────────

# Que se busca: el nombre que le puede dar un programa, sus dimensiones SI (m, kg, s) y por cuanto se multiplica el SI.
CAMPOS = {
    "caudal_m3h": (r"\b(caudal|air ?flow|flow ?rate|volumetric flow|flow)\b", (3, 0, -1), 3600.0),
    "velocidad_m_s": (r"\b(velocidad|velocity)\b", (1, 0, -1), 1.0),
    "perdida_pa": (r"\b(perdida|caida)s? (total )?de (carga|presion)\b|\bpressure (drop|loss)\b", (-1, 1, -2), 1.0),
    "perdida_pa_m": (r"\b(perdida|caida)s? .*(lineal|unitaria|por metro)\b|\b(pressure (drop|loss)|friction).* per (metre|meter|length)\b|\bfriction (rate|loss)\b",
                     (-2, 1, -2), 1.0),
    "largo_m": (r"^(length|longitud|largo)$", (1, 0, 0), 1.0),
    "ancho_mm": (r"^(nominal |overall )?(width|ancho|anchura)( nominal)?$", (1, 0, 0), 1000.0),
    "alto_mm": (r"^(nominal |overall )?(height|alto|altura)( nominal)?$", (1, 0, 0), 1000.0),
    "diametro_mm": (r"^(nominal |inner |inside )?(diameter|diametro)( nominal| interior)?$", (1, 0, 0), 1000.0),
}
# Unidades escritas a mano, en el valor o en el nombre: sus dimensiones y cuanto valen en SI.
ESCRITAS = {
    "m3/h": ((3, 0, -1), 1 / 3600), "m3/s": ((3, 0, -1), 1.0), "l/s": ((3, 0, -1), 1e-3), "l/h": ((3, 0, -1), 1e-3 / 3600),
    "l/min": ((3, 0, -1), 1e-3 / 60), "cfm": ((3, 0, -1), 0.028316846592 / 60), "m/s": ((1, 0, -1), 1.0), "pa": ((-1, 1, -2), 1.0),
    "kpa": ((-1, 1, -2), 1e3), "mmca": ((-1, 1, -2), 9.80665), "mm.c.a.": ((-1, 1, -2), 9.80665), "pa/m": ((-2, 1, -2), 1.0),
    "mmca/m": ((-2, 1, -2), 9.80665), "mm": ((1, 0, 0), 1e-3), "cm": ((1, 0, 0), 1e-2), "m": ((1, 0, 0), 1.0),
    "w": ((2, 1, -3), 1.0), "kw": ((2, 1, -3), 1e3), "kcal/h": ((2, 1, -3), 1.163),
}
_NUMERO = re.compile(r"^\s*([-+]?[\d.,\s]*\d)\s*(\S.*)?$")


def _llano(nombre) -> str:
    """«PressureDrop (Pa)» -> «pressure drop (pa)»."""
    return " ".join(pc.plano(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(nombre)).replace("_", " ")).split())


def _escrita(texto) -> tuple | None:
    limpia = str(texto or "").strip().strip("()[]").replace("³", "3").replace("²", "2").replace(" ", "").lower()
    return ESCRITAS.get(limpia)


def numero(texto: str) -> float | None:
    """Un numero escrito por una persona. «4.200» puede ser cuatro mil o cuatro con dos: si no se sabe, None."""
    t = re.sub(r"\s", "", str(texto))
    if "." in t and "," in t:                     # el ultimo es el de los decimales
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif t.count(",") > 1 or t.count(".") > 1:
        t = t.replace(",", "").replace(".", "")
    elif re.fullmatch(r"[-+]?[1-9]\d{0,2}[.,]\d{3}", t):
        return None
    try:
        return float(t.replace(",", "."))
    except ValueError:
        return None


def _del_archivo(modelo, medida) -> tuple | None:
    """La unidad que declara el archivo para un dato: (dimensiones, cuanto vale en SI)."""
    util = openbim._biblioteca().util.unit
    try:
        unidad = util.get_property_unit(modelo.ifc.by_id(int(medida)), modelo.ifc)
        return _de_unidad(unidad) if unidad is not None else None
    except Exception:                             # noqa: BLE001 - sin unidad clara no se convierte
        return None


_SI = {"METRE": (1, 0, 0), "SQUARE_METRE": (2, 0, 0), "CUBIC_METRE": (3, 0, 0), "GRAM": (0, 1, 0), "SECOND": (0, 0, 1), "PASCAL": (-1, 1, -2),
       "WATT": (2, 1, -3), "NEWTON": (1, 1, -2), "JOULE": (2, 1, -2)}
_PREFIJO = {"GIGA": 1e9, "MEGA": 1e6, "KILO": 1e3, "HECTO": 1e2, "DECA": 1e1, "DECI": 1e-1, "CENTI": 1e-2, "MILLI": 1e-3, "MICRO": 1e-6}


def _de_unidad(u) -> tuple | None:
    if u.is_a("IfcDerivedUnit"):
        dimension, factor = [0, 0, 0], 1.0
        for parte in u.Elements:
            suya = _de_unidad(parte.Unit)
            if suya is None:
                return None
            dimension = [a + b * parte.Exponent for a, b in zip(dimension, suya[0])]
            factor *= suya[1] ** parte.Exponent
        return tuple(dimension), factor
    if u.is_a("IfcConversionBasedUnit"):
        base = _de_unidad(u.ConversionFactor.UnitComponent)
        return (base[0], base[1] * float(u.ConversionFactor.ValueComponent.wrappedValue)) if base else None
    if u.is_a("IfcSIUnit") and u.Name in _SI:
        suya = _SI[u.Name]
        veces = suya[0] if u.Name.endswith("_METRE") else 1
        return suya, _PREFIJO.get(u.Prefix, 1.0) ** veces * (1e-3 if u.Name == "GRAM" else 1.0)
    return None


_CLAROS = {"m3/h": "m³/h", "m3/s": "m³/s", "l/s": "l/s", "l/h": "l/h", "l/min": "l/min", "cfm": "cfm", "m/s": "m/s", "pa/m": "Pa/m"}


def simbolo(u) -> str:
    """El nombre corriente de una unidad compuesta: la biblioteca no sabe decir las que llevan horas o minutos."""
    suya = _de_unidad(u)
    for nombre, claro in _CLAROS.items() if suya else ():
        dimension, factor = ESCRITAS[nombre]
        if tuple(suya[0]) == dimension and math.isclose(suya[1], factor, rel_tol=1e-4):
            return claro
    return ""


def _lee(modelo, nombre: str, d: dict, campo: str, forzada=None) -> tuple[float | None, str]:
    """Un dato en la unidad de su campo. Si no se puede, por que."""
    _patron, dimension, veces = CAMPOS[campo]
    crudo = d.get("value")
    if isinstance(crudo, bool) or crudo in (None, ""):
        return None, ""
    unidad = forzada
    if isinstance(crudo, str):
        parte = _NUMERO.match(crudo)
        valor = numero(parte[1]) if parte else None
        if valor is None:
            return None, f"«{nombre}» dice «{crudo[:30]}», y no sé leerlo como número"
        unidad = unidad or _escrita(parte[2])
    elif isinstance(crudo, (int, float)) and math.isfinite(crudo):
        valor = float(crudo)
        unidad = unidad or _del_archivo(modelo, d.get("id") or 0)
    else:
        return None, ""
    if unidad is None:
        dentro = re.search(r"[(\[]([^)\]]+)[)\]]", nombre)
        unidad = _escrita(dentro[1]) if dentro else None
    if unidad is None:
        return None, f"«{nombre}» no dice en qué unidad está"
    if tuple(unidad[0]) != dimension:
        return None, f"«{nombre}» no está en una unidad de {campo.split('_')[0]}"
    return valor * unidad[1] * veces, ""


def _pedidos(campos) -> dict[str, tuple[str, tuple | None]]:
    """Lo que dice quien pregunta: {caudal_m3h: «Grupo.Nombre»} o {caudal_m3h: «Grupo.Nombre [m3/h]»}."""
    sale = {}
    for campo, cual in (campos or {}).items():
        if campo not in CAMPOS:
            raise Fallo(f"No conozco el dato «{str(campo)[:30]}». Los que hay: {', '.join(CAMPOS)}.", "RED_CAMPO", 400)
        parte = re.match(r"^(.*?)(?:\s*\[([^\]]+)\])?$", str(cual).strip())
        unidad = _escrita(parte[2]) if parte[2] else None
        if parte[2] and (unidad is None or unidad[0] != CAMPOS[campo][1]):
            raise Fallo(f"«{parte[2]}» no es una unidad que sepa usar para {campo}.", "RED_UNIDAD", 400)
        sale[campo] = (_llano(parte[1]), unidad)
    return sale


def _cuadro(e) -> dict[str, tuple[str, dict]]:
    """Las propiedades de un elemento, por su nombre entero en llano."""
    sale = {}
    for grupo, dentro in openbim._biblioteca().util.element.get_psets(e, verbose=True).items():
        for nombre, d in dentro.items():
            if nombre != "id" and isinstance(d, dict) and d.get("value") not in (None, ""):
                sale[f"{_llano(grupo)}.{_llano(nombre)}"] = (f"{grupo}.{nombre}", d)
    return sale


def _elige_nombres(cuadros: list[dict], pedidos: dict) -> tuple[dict, dict]:
    """Con que propiedad se queda cada dato: la que mas elementos traen. Y las otras que tambien podrian ser."""
    usa, otras = {}, {}
    for campo, (patron, _d, _v) in CAMPOS.items():
        cuenta: Counter = Counter()
        for cuadro in cuadros:
            for clave in cuadro:
                nombre = re.sub(r"\s*[(\[].*$", "", clave.split(".", 1)[-1])
                if campo in pedidos:
                    dicho = pedidos[campo][0]
                    if dicho in (clave, clave.split(".", 1)[-1], nombre):
                        cuenta[clave] += 1
                elif re.search(patron, nombre) and not (campo == "perdida_pa" and re.search(CAMPOS["perdida_pa_m"][0], nombre)):
                    cuenta[clave] += 1
        if campo in pedidos and not cuenta:
            raise Fallo(f"Ningún elemento trae «{pedidos[campo][0]}».", "RED_CAMPO", 404)
        orden = sorted(cuenta, key=lambda c: (-cuenta[c], c))
        if orden:
            usa[campo] = orden[0]
            if len(orden) > 1:
                otras[campo] = orden[1:5]
    return usa, otras


def _a_lo_largo(modelo, e, hacia) -> bool:
    import numpy as np
    sitios = [np.array(b["sitio"]) for b in _bocas(modelo)[0].get(e.GlobalId, {}).values() if b["sitio"]]
    if hacia is None or len(sitios) != 2:
        return False
    eje = sitios[1] - sitios[0]
    largos = float(np.linalg.norm(eje)) * float(np.linalg.norm(hacia))
    return largos > 1e-6 and abs(float(eje @ hacia)) / largos > 0.98


def _dibujo(modelo, e, escala: float) -> dict:
    """La seccion y el largo que tiene dibujados, si es un perfil estirado: sirve cuando no lo dice con palabras."""
    import numpy as np
    util = openbim._biblioteca().util.placement
    cuerpos = [r for r in (getattr(e.Representation, "Representations", None) or ()) if r.RepresentationIdentifier in ("Body", None)] if e.Representation else []
    piezas = [i for r in cuerpos for i in r.Items]
    while len(piezas) == 1 and piezas[0].is_a("IfcMappedItem"):
        piezas = list(piezas[0].MappingSource.MappedRepresentation.Items)
    if len(piezas) != 1 or not piezas[0].is_a("IfcExtrudedAreaSolid"):
        return {}
    s, perfil = piezas[0], piezas[0].SweptArea
    pared = 2 * float(getattr(perfil, "WallThickness", None) or 0)
    sale = {"largo_m": float(s.Depth) * escala}
    if perfil.is_a("IfcCircleProfileDef"):
        sale["diametro_mm"] = (2 * float(perfil.Radius) - pared) * escala * 1000
    elif perfil.is_a("IfcRectangleProfileDef"):
        x, y = (float(perfil.XDim) - pared) * escala * 1000, (float(perfil.YDim) - pared) * escala * 1000
        try:                                      # cual de los dos lados es el alto
            m = util.get_local_placement(e.ObjectPlacement) @ (util.get_axis2placement(s.Position) if s.Position else np.eye(4))
            giro = perfil.Position.RefDirection.DirectionRatios if perfil.Position and perfil.Position.RefDirection else (1.0, 0.0)
            if abs((m[:3, :3] @ np.array([giro[0], giro[1], 0.0]))[2]) > 0.7:
                x, y = y, x
            hacia = m[:3, :3] @ np.array(s.ExtrudedDirection.DirectionRatios, dtype=float)
        except Exception:                         # noqa: BLE001 - sin saberlo, tal como viene
            hacia = None
        # Hay programas que dibujan el ducto de abajo arriba: entonces el perfil es su planta, no su seccion. Si es mas
        # corto que ancho solo se da por bueno cuando sus dos bocas estan en la direccion en que se estira.
        if sale["largo_m"] * 1000 < max(x, y) and not _a_lo_largo(modelo, e, hacia):
            return {}
        sale.update(ancho_mm=x, alto_mm=y)
    else:
        return {}
    return sale


def filas(modelo, cuales=None, campos=None) -> tuple[list[dict], dict]:
    """Cada tramo con lo que se sabe de el, en numeros. Y de donde ha salido cada cosa."""
    cuales = dict(cuales or {})
    suyas = openbim.elige(modelo, cuales)
    if not cuales.get("clase") and not cuales.get("guids"):
        suyas = [f for f in suyas if f["clase"] in TRAMOS]
    pedidos, escala = _pedidos(campos), openbim._biblioteca().util.unit.calculate_unit_scale(modelo.ifc)
    cuadros = [_cuadro(f["e"]) for f in suyas]
    usa, otras = _elige_nombres(cuadros, pedidos)
    dudas: Counter = Counter()
    sale, dibujadas = [], 0
    for f, cuadro in zip(suyas, cuadros):
        fila = {k: v for k, v in openbim.corta(f).items()}
        for campo, clave in usa.items():
            if clave not in cuadro:
                continue
            nombre, d = cuadro[clave]
            valor, pega = _lee(modelo, nombre, d, campo, pedidos.get(campo, ("", None))[1])
            if pega:
                dudas[pega] += 1
            elif valor is not None:
                fila[campo] = valor
        if not ("diametro_mm" in fila or {"ancho_mm", "alto_mm"} <= set(fila)):
            for c in ("ancho_mm", "alto_mm"):
                fila.pop(c, None)
            suyo = _dibujo(modelo, f["e"], escala)
            dibujadas += bool({"diametro_mm", "ancho_mm"} & set(suyo))
            for c, v in suyo.items():
                fila.setdefault(c, v)
        elif "largo_m" not in fila:
            fila.update({c: v for c, v in _dibujo(modelo, f["e"], escala).items() if c == "largo_m"})
        sale.append(fila)
    de = {"campos_usados": {c: next(q[k][0] for q in cuadros if k in q) for c, k in usa.items()},
          "tambien_podrian_ser": {c: [next(q[k][0] for q in cuadros if k in q) for k in ks] for c, ks in otras.items()},
          "secciones_medidas_en_el_dibujo": dibujadas, "sin_convertir": [f"{q} ({n})" for q, n in dudas.most_common(8)]}
    return sale, {k: v for k, v in de.items() if v}


def seccion(f: dict) -> str:
    if f.get("diametro_mm"):
        return f"Ø {f['diametro_mm']:.0f} mm"
    return f"{f['ancho_mm']:.0f} × {f['alto_mm']:.0f} mm" if f.get("ancho_mm") and f.get("alto_mm") else ""


def _redonda(f: dict) -> dict:
    return {k: (float(f"{v:.5g}") if isinstance(v, float) else v) for k, v in f.items()}


def datos(modelo, cuales=None, campos=None) -> tuple[list[dict], dict]:
    """Lo mismo, para leer: redondeado y con lo que falta."""
    todas, de = filas(modelo, cuales, campos)
    falta = {c: sum(c not in f for f in todas) for c in ("caudal_m3h", "velocidad_m_s", "perdida_pa", "largo_m")}
    falta["sección"] = sum(not seccion(f) for f in todas)
    base = {"modelo": modelo.nombre, "programa": openbim._texto(modelo.ifc.header.file_name.originating_system), "cuantos": len(todas), **de,
            "falta": {c: f"en {n} de {len(todas)}" for c, n in falta.items() if n}}
    return [_redonda(f) for f in todas], base


# ───── Revisar si la red esta entera ──────────────────────────────────────

def _bocas(modelo) -> tuple[dict, list]:
    """Las bocas de cada elemento con su sitio en mm, y las parejas de bocas unidas."""
    hay = getattr(modelo, "bocas", None)
    if hay is not None:
        return hay
    util, ifc = openbim._biblioteca().util, modelo.ifc
    escala, de, suyas = util.unit.calculate_unit_scale(ifc) * 1000, {}, {}
    for r in openbim._de_clase(ifc, "IfcRelConnectsPortToElement"):
        de[r.RelatingPort.id()] = (r.RelatingPort, r.RelatedElement)
    for r in openbim._de_clase(ifc, "IfcRelNests"):
        de.update({p.id(): (p, r.RelatingObject) for p in r.RelatedObjects or () if p.is_a("IfcPort")})
    de = {n: (boca, e) for n, (boca, e) in de.items() if e is not None and getattr(e, "GlobalId", None)}      # hay bocas que se quedan sin su pieza
    for n, (boca, e) in de.items():
        try:
            sitio = [float(v) * escala for v in util.placement.get_local_placement(boca.ObjectPlacement)[:3, 3]] if boca.ObjectPlacement else None
        except Exception:                         # noqa: BLE001 - una boca sin sitio sigue siendo una boca
            sitio = None
        suyas.setdefault(e.GlobalId, {})[n] = {"sitio": sitio, "sentido": getattr(boca, "FlowDirection", None), "con": None}
    parejas = []
    for r in openbim._de_clase(ifc, "IfcRelConnectsPorts"):
        a, b = r.RelatingPort.id(), r.RelatedPort.id()
        if a in de and b in de:
            ga, gb = de[a][1].GlobalId, de[b][1].GlobalId
            suyas[ga][a]["con"], suyas[gb][b]["con"] = gb, ga
            parejas.append((ga, a, gb, b))
    modelo.bocas = (suyas, parejas)
    return modelo.bocas


def _de_red(e) -> bool:
    return e.is_a("IfcDistributionFlowElement")


def _uno(modelo, guid: str) -> str:
    f = modelo.fila(guid)
    return f"{f['nombre'] or f['tipo'] or f['clase']} ({guid})"


def revisa(modelo, cuales=None, tolerancia_mm: float = 5) -> dict:
    """Si la red esta entera: lo que no tiene bocas, lo suelto, lo mal puesto y en cuantos trozos esta."""
    elegidas = [f for f in openbim.elige(modelo, cuales) if _de_red(f["e"])]
    if not elegidas:
        raise Fallo("Ahí no hay ductos, tuberías ni equipos que revisar.", "RED_NADA", 404)
    todas, parejas = _bocas(modelo)
    dentro = {f["guid"]: f for f in elegidas}
    sin = [g for g in dentro if not todas.get(g)]
    con = [g for g in dentro if todas.get(g)]
    sueltos = [g for g in con if all(b["con"] is None for b in todas[g].values())]
    abiertos = [g for g in con if g not in sueltos and dentro[g]["clase"] in TRAMOS + PIEZAS and any(b["con"] is None for b in todas[g].values())]
    lejos, choque_sentido, saltos = [], [], []
    medidas = {f["guid"]: f for f in filas(modelo, {"guids": [g for g in dentro if dentro[g]["clase"] in TRAMOS]})[0]} if any(
        dentro[g]["clase"] in TRAMOS for g in dentro) else {}
    vecinos: dict[str, set] = {g: set() for g in dentro}
    for ga, a, gb, b in parejas:
        if ga not in dentro or gb not in dentro:
            continue
        vecinos[ga].add(gb)
        vecinos[gb].add(ga)
        pa, pb = todas[ga][a], todas[gb][b]
        if pa["sitio"] and pb["sitio"] and math.dist(pa["sitio"], pb["sitio"]) > tolerancia_mm:
            lejos.append({"entre": [_uno(modelo, ga), _uno(modelo, gb)], "mm": round(math.dist(pa["sitio"], pb["sitio"]), 1)})
        if pa["sentido"] in ("SOURCE", "SINK") and pa["sentido"] == pb["sentido"]:
            choque_sentido.append([_uno(modelo, ga), _uno(modelo, gb)])
        if ga in medidas and gb in medidas and seccion(medidas[ga]) and seccion(medidas[gb]):
            x, y = ([m.get("diametro_mm")] if m.get("diametro_mm") else sorted((m["ancho_mm"], m["alto_mm"])) for m in (medidas[ga], medidas[gb]))
            if len(x) != len(y) or any(abs(p - q) > 1 for p, q in zip(x, y)):
                saltos.append({"entre": [_uno(modelo, ga), _uno(modelo, gb)], "secciones": [seccion(medidas[ga]), seccion(medidas[gb])]})
    trozos, vistos = [], set()
    for g in con:
        if g in vistos:
            continue
        pila, este = [g], []
        vistos.add(g)
        while pila:
            uno = pila.pop()
            este.append(uno)
            for otro in vecinos[uno] - vistos:
                vistos.add(otro)
                pila.append(otro)
        trozos.append(este)
    trozos.sort(key=len, reverse=True)
    redes = []
    for este in trozos[:15]:
        suyos = [dentro[g] for g in este]
        redes.append({"elementos": len(este), "sistemas": sorted({s for f in suyos for s in f["sistemas"]})[:6],
                      "plantas": sorted({f["planta"] for f in suyos if f["planta"]})[:8],
                      "equipos": [f["nombre"] or f["clase"] for f in suyos if f["clase"] not in TRAMOS + PIEZAS][:6]})
    fallos = {"sin_bocas": sin, "sueltos": sueltos, "con_un_extremo_abierto": abiertos}
    entera = None if not con else not (sin or sueltos or abiertos or lejos or saltos or choque_sentido) and len(trozos) == 1
    dicho = {"modelo": modelo.nombre, "esquema": modelo.esquema, "revisados": len(dentro),
             "continua": {None: "no se puede saber: el archivo no trae bocas", True: "sí", False: "no"}[entera],
             "uniones": sum(len(v) for v in vecinos.values()) // 2, "redes_separadas": len(trozos),
             **{k: {"cuantos": len(v), "cuales": [_uno(modelo, g) for g in v[:12]]} for k, v in fallos.items() if v},
             **({"bocas_que_no_coinciden": lejos[:12]} if lejos else {}), **({"saltos_de_seccion_sin_pieza": saltos[:12]} if saltos else {}),
             **({"sentidos_encontrados": choque_sentido[:12]} if choque_sentido else {}), "redes": redes,
             "sin_sistema": sum(not f["sistemas"] for f in elegidas), "unidades": _unidades(modelo)}
    if any(len(r["sistemas"]) > 1 for r in redes):
        dicho["ojo"] = "Hay redes unidas que mezclan sistemas distintos."
    return dicho


def _unidades(modelo) -> dict:
    """En que esta cada cosa, segun el archivo. Lo que no declara, se dice."""
    util, sale = openbim._biblioteca().util.unit, {}
    for que, tipo in (("largo", "LENGTHUNIT"), ("caudal", "VOLUMETRICFLOWRATEUNIT"), ("presión", "PRESSUREUNIT"), ("velocidad", "LINEARVELOCITYUNIT")):
        try:
            u = util.get_project_unit(modelo.ifc, tipo)
            dicho = util.get_unit_symbol(u) if u is not None else ""
            dicho = openbim.UNIDADES.get(dicho, "" if "?" in dicho else dicho) or (simbolo(u) if u is not None else "")
        except Exception:                         # noqa: BLE001
            dicho = ""
        sale[que] = dicho or "no la declara"
    return sale


# ───── Que sobrevive al pasar por otro programa ───────────────────────────

def vuelta(antes, ahora) -> dict:
    """Lo que se envio contra lo que ha vuelto: elementos, clases, medidas y uniones."""
    idos = [f for f in antes.filas if _de_red(f["e"])]
    if not idos:
        raise Fallo(f"En «{antes.nombre}» no hay ninguna red.", "RED_NADA", 404)
    por_guid = {f["guid"]: f for f in ahora.filas}
    nombres = Counter(f["nombre"] for f in ahora.filas)
    por_nombre = {f["nombre"]: f for f in ahora.filas if f["nombre"] and nombres[f["nombre"]] == 1}
    propios = Counter(f["nombre"] for f in idos)
    pareja, por_que = {}, Counter()
    for f in idos:
        suya = por_guid.get(f["guid"])
        por_que["identificador"] += suya is not None
        if suya is None and f["nombre"] and propios[f["nombre"]] == 1:
            suya = por_nombre.get(f["nombre"])
            por_que["nombre"] += suya is not None
        if suya is not None:
            pareja[f["guid"]] = suya
    perdidos = [f for f in idos if f["guid"] not in pareja]
    genericos = [f for f in idos if f["guid"] in pareja and not _de_red(pareja[f["guid"]]["e"])]
    otra_clase = [f"{f['nombre']}: {f['clase']} → {pareja[f['guid']]['clase']}" for f in idos
                  if f["guid"] in pareja and f not in genericos and pareja[f["guid"]]["clase"] != f["clase"]]
    tramos = [f["guid"] for f in idos if f["clase"] in TRAMOS and f["guid"] in pareja and f not in genericos]
    cambian, sin_dato = [], Counter()
    if tramos:
        a = {f["guid"]: f for f in filas(antes, {"guids": tramos})[0]}
        b = {f["guid"]: f for f in filas(ahora, {"guids": [pareja[g]["guid"] for g in tramos]})[0]}
        for g in tramos:
            x, y = a[g], b[pareja[g]["guid"]]
            if seccion(x) and not seccion(y):
                sin_dato["sección"] += 1
            elif seccion(x) != seccion(y):
                cambian.append(f"{x.get('nombre')}: sección {seccion(x)} → {seccion(y)}")
            for campo, como in (("largo_m", 0.002), ("caudal_m3h", 0.5)):
                if campo in x and campo not in y:
                    sin_dato[campo] += 1
                elif campo in x and abs(x[campo] - y[campo]) > como:
                    cambian.append(f"{x.get('nombre')}: {campo} {x[campo]:.5g} → {y[campo]:.5g}")
    ida = {frozenset((ga, gb)) for ga, _a, gb, _b in _bocas(antes)[1]}
    venida = {frozenset((ga, gb)) for ga, _a, gb, _b in _bocas(ahora)[1]}
    rotas = [p for p in ida if len(p) == 2 and not all(g in pareja for g in p) or frozenset(pareja[g]["guid"] for g in p if g in pareja) not in venida]
    bien = not (perdidos or genericos or cambian or rotas or sin_dato)
    return {"enviado": antes.nombre, "devuelto": ahora.nombre, "programa_que_devuelve": openbim._texto(ahora.ifc.header.file_name.originating_system),
            "esquema_devuelto": ahora.esquema, "enviados": len(idos), "reconocidos": len(pareja), "reconocidos_por": {k: v for k, v in por_que.items() if v},
            "perdidos": [f["nombre"] or f["guid"] for f in perdidos][:20], "vuelven_como_objeto_generico": [f["nombre"] or f["guid"] for f in genericos][:20],
            "cambian_de_clase": otra_clase[:12], "cambian_de_medida": cambian[:20], "pierden_el_dato": dict(sin_dato),
            "uniones": {"enviadas": len(ida), "conservadas": len(ida) - len(rotas)},
            "conclusion": "La red ha vuelto entera." if bien else "La red no ha vuelto entera: mira lo que falta antes de seguir con ella."}


# ───── Dibujar una red nueva ──────────────────────────────────────────────

# Lo que se puede poner: su clase en IFC 4, la que lleva en IFC 2x3 y cuantas bocas tiene.
EQUIPOS = {
    "ventilador": ("IfcFan", "IfcFlowMovingDevice", 2), "extractor": ("IfcFan", "IfcFlowMovingDevice", 2),
    "compuerta": ("IfcDamper", "IfcFlowController", 2), "silenciador": ("IfcDuctSilencer", "IfcFlowTreatmentDevice", 2),
    "filtro": ("IfcFilter", "IfcFlowTreatmentDevice", 2), "bateria": ("IfcCoil", "IfcEnergyConversionDevice", 2),
    "uma": ("IfcUnitaryEquipment", "IfcEnergyConversionDevice", 2), "caja vav": ("IfcAirTerminalBox", "IfcFlowController", 2),
    "bomba": ("IfcPump", "IfcFlowMovingDevice", 2), "valvula": ("IfcValve", "IfcFlowController", 2),
    "difusor": ("IfcAirTerminal", "IfcFlowTerminal", 1), "rejilla": ("IfcAirTerminal", "IfcFlowTerminal", 1),
}
USOS = {"impulsion": "AIRCONDITIONING", "retorno": "AIRCONDITIONING", "extraccion": "EXHAUST", "ventilacion": "VENTILATION",
        "agua fria": "CHILLEDWATER", "agua caliente": "HEATING", "condensacion": "CONDENSERWATER"}
CON_TILDE = {"impulsion": "impulsión", "extraccion": "extracción", "ventilacion": "ventilación", "agua fria": "agua fría", "condensacion": "condensación"}
DE_AGUA = ("agua fria", "agua caliente", "condensacion")
DATOS = {"caudal_m3h": ("Caudal", "IfcVolumetricFlowRateMeasure"), "velocidad_m_s": ("Velocidad", "IfcLinearVelocityMeasure"),
         "perdida_pa": ("Pérdida de carga", "IfcPressureMeasure")}
DE_TRAMO = ("id", "desde", "hasta", "ancho_mm", "alto_mm", "diametro_mm", "caudal_m3h", "velocidad_m_s", "perdida_pa", "material", "planta", "ancho_hacia")
DE_EQUIPO = ("id", "tipo", "en", "hacia", "medidas_mm", "caudal_m3h", "perdida_pa", "planta", "modelo")


def _v(*c):
    import numpy as np
    return np.array(c, dtype=float)


def _largo(v) -> float:
    return math.sqrt(float(v @ v))


def _unidad(v):
    return v / _largo(v)


def _num(d: dict, campo: str, quien: str, menos: float, mas: float, obliga: bool = True):
    x = d.get(campo)
    if x is None and not obliga:
        return None
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not menos <= x <= mas:
        raise Fallo(f"{quien}: `{campo}` tiene que ser un número entre {menos:g} y {mas:g}.", "RED_DATO", 400)
    return float(x)


def _punto(dicho, quien: str, campo: str, veces: float = 1000.0):
    if not isinstance(dicho, (list, tuple)) or len(dicho) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or
                                                                       abs(x) > 100_000 for x in dicho):
        raise Fallo(f"{quien}: `{campo}` son tres números, [x, y, z]" + (", en metros." if veces != 1 else "."), "RED_DATO", 400)
    return _v(*dicho) * veces


def _marco(d, ancho_hacia=None):
    """Hacia donde va el ancho y hacia donde el alto de un tramo que corre en la direccion `d`."""
    import numpy as np
    if ancho_hacia is not None:
        u = ancho_hacia - (ancho_hacia @ d) * d
        if _largo(u) > 1e-6:
            u = _unidad(u)
            return u, np.cross(d, u)
    u = np.cross(_v(0, 0, 1), d)
    u = _unidad(u) if _largo(u) > 1e-3 else _v(1, 0, 0)
    return u, np.cross(d, u)


def _campos_de(d, tiene: tuple, quien: str) -> None:
    if not isinstance(d, dict):
        raise Fallo(f"{quien} tiene que ser un objeto con sus campos: {', '.join(tiene)}.", "RED_DATO", 400)
    sobran = [k for k in d if k not in tiene]
    if sobran:
        raise Fallo(f"{quien}: no conozco «{str(sobran[0])[:30]}». Puede llevar: {', '.join(tiene)}.", "RED_DATO", 400)


def _lee_tramos(tramos) -> list[dict]:
    if not isinstance(tramos, (list, tuple)) or not tramos:
        raise Fallo("Hace falta al menos un tramo.", "RED_DATO", 400)
    if len(tramos) > TOPE:
        raise Fallo(f"Son {len(tramos)} tramos. Hazlo por partes, de {TOPE} como mucho.", "RED_GRANDE", 413)
    sale, vistos = [], set()
    for n, t in enumerate(tramos, 1):
        nombre = str((t.get("id") if isinstance(t, dict) else "") or f"Tramo {n}").strip()[:80]
        quien = f"El tramo «{nombre}»"
        _campos_de(t, DE_TRAMO, quien)
        if nombre in vistos:
            raise Fallo(f"Hay dos tramos llamados «{nombre}».", "RED_DATO", 400)
        vistos.add(nombre)
        a, b = _punto(t.get("desde"), quien, "desde"), _punto(t.get("hasta"), quien, "hasta")
        if _largo(b - a) < 20:
            raise Fallo(f"{quien} empieza y acaba en el mismo sitio.", "RED_DATO", 400)
        redondo = t.get("diametro_mm") is not None
        if redondo == (t.get("ancho_mm") is not None or t.get("alto_mm") is not None):
            raise Fallo(f"{quien} necesita su sección: `diametro_mm`, o `ancho_mm` y `alto_mm`.", "RED_DATO", 400)
        d = _unidad(b - a)
        suyo = {"id": nombre, "a": a, "b": b, "d": d, "planta": str(t.get("planta") or ""), "material": str(t.get("material") or "")[:80],
                "seccion": (_num(t, "diametro_mm", quien, 10, 5000),) if redondo else (_num(t, "ancho_mm", quien, 20, 5000), _num(t, "alto_mm", quien, 20, 5000)),
                "dicho_ancho": _punto(t["ancho_hacia"], quien, "ancho_hacia", 1) if t.get("ancho_hacia") is not None else None, "recorta": [0.0, 0.0],
                "datos": {c: _num(t, c, quien, 0, 5_000_000) for c in DATOS if t.get(c) is not None}}
        suyo["u"], suyo["v"] = _marco(d, suyo["dicho_ancho"])
        sale.append(suyo)
    return sale


def _lee_equipos(equipos) -> list[dict]:
    sale, vistos = [], set()
    for n, q in enumerate(equipos or [], 1):
        nombre = str((q.get("id") if isinstance(q, dict) else "") or f"Equipo {n}").strip()[:80]
        quien = f"El equipo «{nombre}»"
        _campos_de(q, DE_EQUIPO, quien)
        if nombre in vistos:
            raise Fallo(f"Hay dos equipos llamados «{nombre}».", "RED_DATO", 400)
        vistos.add(nombre)
        tipo = pc.plano(str(q.get("tipo") or "")).strip()
        if tipo not in EQUIPOS:
            raise Fallo(f"{quien}: no conozco el tipo «{str(q.get('tipo'))[:30]}». Los que hay: {', '.join(EQUIPOS)}.", "RED_DATO", 400)
        medidas = q.get("medidas_mm")
        if not isinstance(medidas, (list, tuple)) or len(medidas) != 3:
            raise Fallo(f"{quien}: `medidas_mm` son tres números: largo en el sentido del aire, ancho y alto.", "RED_DATO", 400)
        medidas = [_num({"medidas_mm": m}, "medidas_mm", quien, 10, 20_000) for m in medidas]
        bocas = EQUIPOS[tipo][2]
        hacia = _punto(q["hacia"], quien, "hacia", 1) if q.get("hacia") is not None else None
        if bocas == 2 and (hacia is None or _largo(hacia) < 1e-6):
            raise Fallo(f"{quien}: falta `hacia`, la dirección en que sale el aire, p. ej. [1, 0, 0].", "RED_DATO", 400)
        sale.append({"id": nombre, "tipo": tipo, "bocas": bocas, "en": _punto(q.get("en"), quien, "en"), "medidas": medidas, "d": _unidad(hacia) if bocas == 2 else None,
                     "planta": str(q.get("planta") or ""), "modelo": str(q.get("modelo") or "")[:80],
                     "datos": {c: _num(q, c, quien, 0, 5_000_000) for c in DATOS if q.get(c) is not None}})
    return sale


def _nudos(tramos: list[dict], equipos: list[dict]) -> list[dict]:
    """Los puntos donde se junta algo: que extremos de tramo y que boca de equipo."""
    nudos: list[dict] = []

    def en(p):
        for n in nudos:
            if _largo(n["p"] - p) <= JUNTAS:
                return n
        nudos.append({"p": p, "brazos": [], "equipo": None})
        return nudos[-1]
    for t in tramos:
        for extremo, p in enumerate((t["a"], t["b"])):
            # `sale`: hacia donde se aleja el tramo de este punto
            en(p)["brazos"].append({"t": t, "extremo": extremo, "sale": t["d"] if extremo == 0 else -t["d"]})
    for q in equipos:
        sitios = [q["en"]] if q["bocas"] == 1 else [q["en"] - q["d"] * q["medidas"][0] / 2, q["en"] + q["d"] * q["medidas"][0] / 2]
        for boca, p in enumerate(sitios):
            n = en(p)
            if n["equipo"]:
                raise Fallo(f"«{q['id']}» y «{n['equipo'][0]['id']}» tienen la boca en el mismo punto. Une los equipos con un tramo.", "RED_NUDO", 400)
            n["equipo"] = (q, boca)
    return nudos


def _donde(p) -> str:
    return "[" + ", ".join(f"{x / 1000:.3f}" for x in p) + "] m"


def _toca_en_medio(tramos: list[dict], nudos: list[dict]) -> None:
    """Un ramal que muere a mitad de otro tramo no queda unido: hay que partir el tramo ahi."""
    for n in nudos:
        suyos = {id(b["t"]) for b in n["brazos"]}
        for t in tramos:
            if id(t) in suyos:
                continue
            s = float((n["p"] - t["a"]) @ t["d"])
            if JUNTAS < s < _largo(t["b"] - t["a"]) - JUNTAS and _largo(t["a"] + t["d"] * s - n["p"]) <= JUNTAS:
                quien = n["brazos"][0]["t"]["id"] if n["brazos"] else n["equipo"][0]["id"]
                raise Fallo(f"«{quien}» llega a mitad de «{t['id']}», en {_donde(n['p'])}. Parte «{t['id']}» en dos tramos en ese punto: así cada uno "
                            "lleva su caudal y la derivación queda unida.", "RED_NUDO", 400)


def _gira_marco(nudos: list[dict]) -> None:
    """Un tramo vertical no tiene ancho ni alto propios: los toma del tramo con que hace codo."""
    for _vez in range(3):
        for n in nudos:
            if len(n["brazos"]) != 2:
                continue
            x, y = (b["t"] for b in n["brazos"])
            for uno, otro in ((x, y), (y, x)):
                if abs(uno["d"][2]) > 0.999 and uno["dicho_ancho"] is None and not uno.get("puesto") and len(uno["seccion"]) == 2 and len(otro["seccion"]) == 2 \
                        and (abs(otro["d"][2]) <= 0.999 or otro.get("puesto")):
                    uno["u"], uno["v"] = _marco(uno["d"], otro["u"])
                    uno["puesto"] = True


def _media(t: dict, hacia) -> float:
    """Media anchura de la seccion de un tramo, medida en una direccion."""
    if len(t["seccion"]) == 1:
        return t["seccion"][0] / 2 * math.sqrt(max(0.0, 1 - float(hacia @ t["d"]) ** 2))
    return abs(float(hacia @ t["u"])) * t["seccion"][0] / 2 + abs(float(hacia @ t["v"])) * t["seccion"][1] / 2


def _misma(a: dict, b: dict) -> bool:
    """Si dos tramos seguidos tienen la misma seccion, y puesta igual."""
    if a["seccion"] != b["seccion"]:
        ancho_alto = len(a["seccion"]) == len(b["seccion"]) == 2 and a["seccion"] == b["seccion"][::-1]
        return ancho_alto and abs(float(a["u"] @ b["v"])) > 0.999
    return len(a["seccion"]) == 1 or abs(float(a["u"] @ b["u"])) > 0.999 or a["seccion"][0] == a["seccion"][1] and abs(float(a["u"] @ b["v"])) > 0.999


def _resuelve(nudos: list[dict], radio: float) -> list[dict]:
    """Que pieza va en cada nudo, y cuanto hay que recortar los tramos para que quepa."""
    import numpy as np
    piezas = []
    for n in nudos:
        brazos, equipo = n["brazos"], n["equipo"]
        if equipo:
            if len(brazos) > 1:
                raise Fallo(f"A la boca de «{equipo[0]['id']}» en {_donde(n['p'])} llegan {len(brazos)} tramos. Tiene que llegar uno: junta antes los demás.",
                            "RED_NUDO", 400)
            if brazos and equipo[0]["d"] is not None:
                fuera = equipo[0]["d"] * (1 if equipo[1] else -1)
                if float(brazos[0]["sale"] @ fuera) < 0.996:
                    raise Fallo(f"«{brazos[0]['t']['id']}» no sale recto de la boca de «{equipo[0]['id']}»: esa boca mira hacia "
                                f"[{', '.join(f'{x:g}' for x in np.round(fuera, 3) + 0.0)}]. Pon un tramo recto y luego el codo.", "RED_NUDO", 400)
            continue
        if len(brazos) < 2:
            continue
        if len(brazos) == 2:
            x, y = brazos
            entra, sale = -x["sale"], y["sale"]
            angulo = math.degrees(math.acos(max(-1.0, min(1.0, float(entra @ sale)))))
            if angulo < ANGULO:
                if _misma(x["t"], y["t"]):
                    continue
                salto = max(abs(_media(x["t"], e) - _media(y["t"], e)) for e in (x["t"]["u"], x["t"]["v"]))
                largo = max(150.0, salto / math.tan(math.radians(15)))
                for b in brazos:
                    b["recorta"] = largo / 2
                piezas.append({"clase": "TRANSITION", "n": n})
                continue
            if angulo > 150:
                raise Fallo(f"«{x['t']['id']}» y «{y['t']['id']}» se doblan casi sobre sí mismos en {_donde(n['p'])}.", "RED_NUDO", 400)
            eje = _unidad(np.cross(entra, sale))
            plano = [e for e in range(2) if abs(float(eje @ (x["t"]["v"], x["t"]["u"])[e])) > 0.999]
            if len(x["t"]["seccion"]) == 2 and not plano:
                raise Fallo(f"El codo entre «{x['t']['id']}» y «{y['t']['id']}» gira en diagonal respecto a la sección rectangular. Hazlo con dos codos.",
                            "RED_NUDO", 400)
            g = math.radians(angulo)

            def rueda(w, eje=eje, g=g):
                return w * math.cos(g) + np.cross(eje, w) * math.sin(g) + eje * float(eje @ w) * (1 - math.cos(g))
            girado = {**x["t"], "u": rueda(x["t"]["u"]), "v": rueda(x["t"]["v"])}
            if not _misma(girado, y["t"]):
                raise Fallo(f"Entre «{x['t']['id']}» y «{y['t']['id']}» cambia la sección justo en el codo, en {_donde(n['p'])}. Haz el codo con una sección "
                            "y pon la reducción en un tramo recto (o di `ancho_hacia` si solo cambia cómo está girada).", "RED_NUDO", 400)
            ancho = x["t"]["seccion"][plano[0] if len(x["t"]["seccion"]) == 2 else 0]
            r = radio * ancho
            for b in brazos:
                b["recorta"] = r * math.tan(g / 2)
            piezas.append({"clase": "BEND", "n": n, "eje": eje, "radio": r, "angulo": g})
            continue
        for i, x in enumerate(brazos):
            pide = 0.0
            for j, y in enumerate(brazos):
                coseno = max(-1.0, min(1.0, float(x["sale"] @ y["sale"])))
                seno = math.sqrt(1 - coseno * coseno)
                if i == j or coseno < -0.9998:
                    continue
                if seno < 0.17:
                    raise Fallo(f"«{x['t']['id']}» y «{y['t']['id']}» salen casi en la misma dirección en {_donde(n['p'])}: se pisarían.", "RED_NUDO", 400)
                de_x, de_y = _unidad(y["sale"] - x["sale"] * coseno), _unidad(x["sale"] - y["sale"] * coseno)
                pide = max(pide, (_media(y["t"], de_y) + _media(x["t"], de_x) * coseno) / seno)
            x["recorta"] = pide + 100
        piezas.append({"clase": "JUNCTION", "n": n})
    for n in nudos:
        for b in n["brazos"]:
            b["t"]["recorta"][b["extremo"]] = b.get("recorta", 0.0)
    for n in nudos:
        for b in n["brazos"]:
            t = b["t"]
            queda = _largo(t["b"] - t["a"]) - sum(t["recorta"])
            if queda < 20:
                raise Fallo(f"«{t['id']}» mide {_largo(t['b'] - t['a']) / 1000:.2f} m y sus piezas de los extremos ocupan {sum(t['recorta']) / 1000:.2f} m. "
                            "Alárgalo o junta los nudos.", "RED_CORTO", 400)
    return piezas


def _cuentas(nudos: list[dict]) -> list[str]:
    """En cada nudo, lo que entra tiene que ser lo que sale. Es sumar, no calcular."""
    avisos = []
    for n in nudos:
        if len(n["brazos"]) < 2 or any("caudal_m3h" not in b["t"]["datos"] for b in n["brazos"]):
            continue
        entra = sum(b["t"]["datos"]["caudal_m3h"] for b in n["brazos"] if b["extremo"] == 1)
        sale = sum(b["t"]["datos"]["caudal_m3h"] for b in n["brazos"] if b["extremo"] == 0)
        if abs(entra - sale) > max(1.0, 0.01 * max(entra, sale)):
            avisos.append(f"En {_donde(n['p'])} ({', '.join(b['t']['id'] for b in n['brazos'])}) entran {entra:g} m³/h y salen {sale:g} m³/h.")
    return avisos


class _Pluma:
    """El IFC que se va escribiendo, en mm."""

    def __init__(self, esquema: str, proyecto: str, sistema: str, uso: str, plantas: list[tuple[str, float]], version: str):
        import ifcopenshell
        import ifcopenshell.guid
        self.nuevo, self.esquema, self.viejo = ifcopenshell.guid.new, esquema, esquema == "IFC2X3"
        self.m, self.version = ifcopenshell.file(schema=esquema), version
        m = self.m
        self.agua = uso in DE_AGUA
        self.de = "Pipe" if self.agua else "Duct"
        self.duenio = None
        if self.viejo:
            empresa = m.create_entity("IfcOrganization", Name="GELA Engineering Lab")
            quien = m.create_entity("IfcPersonAndOrganization", m.create_entity("IfcPerson", FamilyName="LIV"), empresa)
            self.duenio = m.create_entity("IfcOwnerHistory", quien, m.create_entity("IfcApplication", empresa, version, "LIV", "LIV"), None, "ADDED", None, None, None,
                                          int(dt.datetime.now().timestamp()))
        self.contexto = m.create_entity("IfcGeometricRepresentationContext", None, "Model", 3, 1e-5, self.ejes(_v(0, 0, 0)), None)
        si = lambda tipo, nombre, prefijo=None: m.create_entity("IfcSIUnit", None, tipo, prefijo, nombre)     # noqa: E731
        metro, cubo, segundo = si("LENGTHUNIT", "METRE"), si("VOLUMEUNIT", "CUBIC_METRE"), si("TIMEUNIT", "SECOND")
        hora = m.create_entity("IfcConversionBasedUnit", m.create_entity("IfcDimensionalExponents", 0, 0, 1, 0, 0, 0, 0), "TIMEUNIT", "HOUR",
                               m.create_entity("IfcMeasureWithUnit", m.create_entity("IfcTimeMeasure", 3600.0), segundo))
        parte = lambda u, n: m.create_entity("IfcDerivedUnitElement", u, n)                                   # noqa: E731
        unidades = [si("LENGTHUNIT", "METRE", "MILLI"), si("AREAUNIT", "SQUARE_METRE"), cubo, si("PLANEANGLEUNIT", "RADIAN"), si("PRESSUREUNIT", "PASCAL"),
                    m.create_entity("IfcDerivedUnit", [parte(cubo, 1), parte(hora, -1)], "VOLUMETRICFLOWRATEUNIT", None),
                    m.create_entity("IfcDerivedUnit", [parte(metro, 1), parte(segundo, -1)], "LINEARVELOCITYUNIT", None)]
        self.proyecto = m.create_entity("IfcProject", self.nuevo(), self.duenio, proyecto, None, None, None, None, [self.contexto],
                                        m.create_entity("IfcUnitAssignment", unidades))
        sitio = self.lugar("IfcSite", "Terreno", None, _v(0, 0, 0))
        edificio = self.lugar("IfcBuilding", "Edificio", sitio, _v(0, 0, 0))
        self.plantas = [(n, c, self.lugar("IfcBuildingStorey", n, edificio, _v(0, 0, c), Elevation=float(c))) for n, c in plantas]
        self.junta(self.proyecto, [sitio])
        self.junta(sitio, [edificio])
        self.junta(edificio, [p[2] for p in self.plantas])
        datos = {} if self.viejo else {"PredefinedType": USOS[uso]}
        self.sistema = m.create_entity("IfcSystem" if self.viejo else "IfcDistributionSystem", GlobalId=self.nuevo(), OwnerHistory=self.duenio, Name=sistema, **datos)
        self.dentro: dict[int, list] = {}
        self.todos, self.tipos, self.materiales = [], {}, {}

    def punto(self, p):
        return self.m.create_entity("IfcCartesianPoint", tuple(float(x) for x in p))

    def dire(self, p):
        return self.m.create_entity("IfcDirection", tuple(float(x) for x in p))

    def ejes(self, p, z=None, x=None):
        return self.m.create_entity("IfcAxis2Placement3D", self.punto(p), self.dire(z) if z is not None else None, self.dire(x) if x is not None else None)

    def lugar(self, clase, nombre, padre, p, **mas):
        sitio = self.m.create_entity("IfcLocalPlacement", padre.ObjectPlacement if padre else None, self.ejes(p))
        return self.m.create_entity(clase, GlobalId=self.nuevo(), OwnerHistory=self.duenio, Name=nombre, ObjectPlacement=sitio, CompositionType="ELEMENT", **mas)

    def junta(self, padre, hijos):
        self.m.create_entity("IfcRelAggregates", self.nuevo(), self.duenio, None, None, padre, hijos)

    def planta(self, dicha: str, z: float) -> int:
        if dicha:
            for n, (nombre, _c, _e) in enumerate(self.plantas):
                if pc.plano(nombre) == pc.plano(dicha):
                    return n
            raise Fallo(f"No hay ninguna planta «{dicha[:40]}». Las que hay: {', '.join(p[0] for p in self.plantas)}.", "RED_PLANTA", 404)
        debajo = [n for n, (_n, c, _e) in enumerate(self.plantas) if c <= z + 10]
        return max(debajo, key=lambda n: self.plantas[n][1]) if debajo else min(range(len(self.plantas)), key=lambda n: self.plantas[n][1])

    def perfil(self, seccion):
        plano = self.m.create_entity("IfcAxis2Placement2D", self.punto((0, 0)), self.dire((1, 0)))
        if len(seccion) == 1:
            return self.m.create_entity("IfcCircleProfileDef", "AREA", None, plano, seccion[0] / 2)
        return self.m.create_entity("IfcRectangleProfileDef", "AREA", None, plano, *map(float, seccion))

    def estira(self, seccion, largo, ejes=None):
        return self.m.create_entity("IfcExtrudedAreaSolid", self.perfil(seccion), ejes or self.ejes(_v(0, 0, 0)), self.dire((0, 0, 1)), float(largo))

    def elemento(self, clase, vieja, tipo, nombre, origen, z, x, cuerpo, que, planta, clase_tipo, datos=None, cantidades=None, material="", modelo=""):
        """Un elemento con su sitio, su dibujo, su tipo, su sistema y sus datos."""
        m, n = self.m, self.planta(planta, float(origen[2]))
        casa = self.plantas[n]
        sitio = m.create_entity("IfcLocalPlacement", casa[2].ObjectPlacement, self.ejes(origen - _v(0, 0, casa[1]), z, x))
        dibujo = m.create_entity("IfcProductDefinitionShape", None, None, [m.create_entity("IfcShapeRepresentation", self.contexto, "Body", que, cuerpo)])
        e = m.create_entity(vieja if self.viejo else clase, GlobalId=self.nuevo(), OwnerHistory=self.duenio, Name=nombre, ObjectPlacement=sitio,
                            Representation=dibujo, Tag=nombre)
        self.dentro.setdefault(n, []).append(e)
        self.todos.append(e)
        clave = (clase, tipo, clase_tipo)
        if clave not in self.tipos:
            self.tipos[clave] = (m.create_entity(clase + "Type", GlobalId=self.nuevo(), OwnerHistory=self.duenio, Name=tipo, PredefinedType=clase_tipo), [])
        self.tipos[clave][1].append(e)
        suyos = [m.create_entity("IfcPropertySingleValue", DATOS[c][0], None, m.create_entity(DATOS[c][1], float(v)), None) for c, v in (datos or {}).items()]
        if modelo:
            suyos.append(m.create_entity("IfcPropertySingleValue", "Modelo", None, m.create_entity("IfcLabel", modelo), None))
        if suyos:
            self.define(e, m.create_entity("IfcPropertySet", self.nuevo(), self.duenio, "GELA_Red", None, suyos))
        if cantidades:
            grupo = "BaseQuantities" if self.viejo else f"Qto_{self.de}SegmentBaseQuantities"
            self.define(e, m.create_entity("IfcElementQuantity", self.nuevo(), self.duenio, grupo, None, None, [
                m.create_entity("IfcQuantityLength", c, None, None, float(v)) for c, v in cantidades.items()]))
        if material:
            self.materiales.setdefault(material, []).append(e)
        return e

    def define(self, e, juego):
        self.m.create_entity("IfcRelDefinesByProperties", self.nuevo(), self.duenio, None, None, [e], juego)

    def boca(self, e, nombre, p, hacia, sentido):
        """Una boca, con su eje hacia fuera del elemento."""
        import numpy as np
        m = self.m
        dentro = np.linalg.inv(openbim._biblioteca().util.placement.get_local_placement(e.ObjectPlacement))
        local, eje = (dentro @ np.append(p, 1.0))[:3], dentro[:3, :3] @ hacia
        lado = _marco(eje)[0]
        mas = {} if self.viejo else {"PredefinedType": self.de.upper(), "SystemType": self.sistema.PredefinedType}
        b = m.create_entity("IfcDistributionPort", GlobalId=self.nuevo(), OwnerHistory=self.duenio, Name=nombre, FlowDirection=sentido,
                            ObjectPlacement=m.create_entity("IfcLocalPlacement", e.ObjectPlacement, self.ejes(np.round(local, 6) + 0.0, eje, lado)), **mas)
        if self.viejo:
            m.create_entity("IfcRelConnectsPortToElement", self.nuevo(), self.duenio, None, None, b, e)
        else:
            m.create_entity("IfcRelNests", self.nuevo(), self.duenio, None, None, e, [b])
        return b

    def une(self, a, b):
        if a.FlowDirection == "SINK":
            a, b = b, a
        self.m.create_entity("IfcRelConnectsPorts", self.nuevo(), self.duenio, None, None, a, b, None)

    def cierra(self) -> bytes:
        m = self.m
        for n, suyos in self.dentro.items():
            m.create_entity("IfcRelContainedInSpatialStructure", self.nuevo(), self.duenio, None, None, suyos, self.plantas[n][2])
        m.create_entity("IfcRelAssignsToGroup", self.nuevo(), self.duenio, None, None, self.todos, None, self.sistema)
        m.create_entity("IfcRelServicesBuildings", self.nuevo(), self.duenio, None, None, self.sistema, m.by_type("IfcBuilding"))
        for tipo, suyos in self.tipos.values():
            m.create_entity("IfcRelDefinesByType", self.nuevo(), self.duenio, None, None, suyos, tipo)
        for nombre, suyos in self.materiales.items():
            m.create_entity("IfcRelAssociatesMaterial", self.nuevo(), self.duenio, None, None, suyos, m.create_entity("IfcMaterial", nombre))
        cabeza = m.header.file_name
        cabeza.name, cabeza.originating_system = "red.ifc", f"LIV {self.version}"
        return m.to_string().encode("utf-8")


def _contorno(t: dict, u, v, angulos) -> list[tuple[float, float]]:
    """El borde de una seccion visto desde su eje, en cada angulo."""
    sale = []
    for a in angulos:
        d = u * math.cos(a) + v * math.sin(a)
        if len(t["seccion"]) == 1:
            r = t["seccion"][0] / 2
        else:
            x, y = abs(float(d @ t["u"])), abs(float(d @ t["v"]))
            r = min(t["seccion"][0] / 2 / x if x > 1e-9 else math.inf, t["seccion"][1] / 2 / y if y > 1e-9 else math.inf)
        sale.append((r * math.cos(a), r * math.sin(a)))
    return sale


def _reduccion(pluma: _Pluma, x: dict, y: dict, largo: float) -> list:
    """El cuerpo que va de una seccion a otra, en caras planas."""
    u, v = x["u"], x["v"]
    angulos = {k * math.pi / 12 for k in range(24)} if 1 in (len(x["seccion"]), len(y["seccion"])) else set()
    for t in (x, y):
        if len(t["seccion"]) == 2:
            for sx in (1, -1):
                for sy in (1, -1):
                    esquina = t["u"] * sx * t["seccion"][0] + t["v"] * sy * t["seccion"][1]
                    angulos.add(math.atan2(float(esquina @ v), float(esquina @ u)) % (2 * math.pi))
    orden = []
    for a in sorted(angulos):
        if not orden or a - orden[-1] > 1e-6:
            orden.append(a)
    m, n = pluma.m, len(orden)
    abajo = [pluma.punto((a, b, 0)) for a, b in _contorno(x, u, v, orden)]
    arriba = [pluma.punto((a, b, largo)) for a, b in _contorno(y, u, v, orden)]
    caras = [abajo[::-1], arriba]
    for i in range(n):
        j = (i + 1) % n
        caras += [[abajo[i], abajo[j], arriba[j]], [abajo[i], arriba[j], arriba[i]]]
    return [m.create_entity("IfcFacetedBrep", m.create_entity("IfcClosedShell", [
        m.create_entity("IfcFace", [m.create_entity("IfcFaceOuterBound", m.create_entity("IfcPolyLoop", c), True)]) for c in caras]))]


def _que(seccion) -> str:
    return f"Ø {seccion[0]:g}" if len(seccion) == 1 else f"{seccion[0]:g} × {seccion[1]:g}"


def _lee_plantas(plantas, referencia) -> list[tuple[str, float]]:
    if referencia is not None:
        escala = openbim._biblioteca().util.unit.calculate_unit_scale(referencia.ifc) * 1000
        util = openbim._biblioteca().util.placement
        sale = []
        for s in openbim._de_clase(referencia.ifc, "IfcBuildingStorey"):
            # la cota de verdad es donde esta puesta la planta; lo que dice en Elevation a veces es otra cosa
            z = float(util.get_local_placement(s.ObjectPlacement)[2, 3]) if s.ObjectPlacement else float(s.Elevation or 0)
            sale.append((s.Name or f"Cota {z * escala / 1000:g}", z * escala))
        if sale:
            return sorted(sale, key=lambda p: p[1])
    sale = []
    for n, p in enumerate(plantas or [], 1):
        _campos_de(p, ("nombre", "cota_m"), f"La planta {n}")
        sale.append((str(p.get("nombre") or f"Nivel {n}")[:80], _num(p, "cota_m", f"La planta {n}", -1000, 10_000) * 1000))
    if len({pc.plano(p[0]) for p in sale}) != len(sale):
        raise Fallo("Hay dos plantas con el mismo nombre.", "RED_PLANTA", 400)
    return sorted(sale, key=lambda p: p[1]) or [("Nivel 1", 0.0)]


def crea(tramos, equipos=None, *, sistema="", uso="", plantas=None, referencia=None, proyecto="", esquema="IFC4", radio_ancho=1.0, version="1") -> tuple[bytes, dict]:
    """El IFC de una red y lo que hay que saber de el. Medidas en metros, secciones en mm."""
    uso = pc.plano(str(uso or "impulsión")).strip()
    if uso not in USOS:
        raise Fallo(f"No conozco el uso «{uso[:30]}». Los que hay: {', '.join(CON_TILDE.get(u, u) for u in USOS)}.", "RED_DATO", 400)
    if esquema not in ("IFC2X3", "IFC4"):
        raise Fallo("El esquema puede ser IFC2X3 o IFC4.", "RED_DATO", 400)
    radio = _num({"radio_ancho": radio_ancho}, "radio_ancho", "Los codos", 0.6, 5)
    piezas_t, piezas_q = _lee_tramos(tramos), _lee_equipos(equipos)
    nudos = _nudos(piezas_t, piezas_q)
    _toca_en_medio(piezas_t, nudos)
    _gira_marco(nudos)
    uniones = _resuelve(nudos, radio)
    avisos = _cuentas(nudos)
    if referencia is not None and openbim._de_clase(referencia.ifc, "IfcMapConversion"):
        avisos.append("El modelo de referencia lleva coordenadas de terreno: la red va en las coordenadas del edificio, sin ellas.")
    pluma = _Pluma(esquema, str(proyecto or "Red de LIV")[:120], str(sistema or CON_TILDE.get(uso, uso).capitalize())[:120], uso, _lee_plantas(plantas, referencia), version)
    de, extremo = pluma.de, {}
    for t in piezas_t:
        a, b = t["a"] + t["d"] * t["recorta"][0], t["b"] - t["d"] * t["recorta"][1]
        largo = _largo(b - a)
        e = pluma.elemento(f"Ifc{de}Segment", "IfcFlowSegment", f"{'Tubería' if pluma.agua else 'Ducto'} {_que(t['seccion'])}", t["id"], a, t["d"], t["u"],
                           [pluma.estira(t["seccion"], largo)], "SweptSolid", t["planta"], "RIGIDSEGMENT", t["datos"], {"Length": largo}, t["material"])
        extremo[(id(t), 0)] = pluma.boca(e, "Entrada", a, -t["d"], "SINK")
        extremo[(id(t), 1)] = pluma.boca(e, "Salida", b, t["d"], "SOURCE")
    cuenta: Counter = Counter()
    con_pieza = {id(p["n"]) for p in uniones}
    for p in uniones:
        n, brazos = p["n"], p["n"]["brazos"]
        x = brazos[0]
        cuenta[p["clase"]] += 1
        if p["clase"] == "BEND":
            import numpy as np
            entra, desde = -x["sale"], n["p"] + x["sale"] * x["recorta"]
            centro = np.cross(p["eje"], entra) * p["radio"]
            u, v = x["t"]["u"], np.cross(entra, x["t"]["u"])
            eje = pluma.m.create_entity("IfcAxis1Placement", pluma.punto((centro @ u, centro @ v, 0)), pluma.dire((p["eje"] @ u, p["eje"] @ v, 0)))
            cuerpo, que = [pluma.m.create_entity("IfcRevolvedAreaSolid", pluma.perfil(x["t"]["seccion"]), pluma.ejes(_v(0, 0, 0)), eje, p["angulo"])], "SweptSolid"
            nombre, tipo, z = f"Codo {cuenta['BEND']}", f"Codo {math.degrees(p['angulo']):.0f}° {_que(x['t']['seccion'])}", entra
        elif p["clase"] == "TRANSITION":
            y = brazos[1]
            z, desde, u = -x["sale"], n["p"] + x["sale"] * x["recorta"], x["t"]["u"]
            import numpy as np
            derecho = {**x["t"], "v": np.cross(z, u)}
            cuerpo, que = _reduccion(pluma, derecho, y["t"], x["recorta"] + y["recorta"]), "Brep"
            nombre, tipo = f"Reducción {cuenta['TRANSITION']}", f"Reducción {_que(x['t']['seccion'])} a {_que(y['t']['seccion'])}"
        else:
            desde, z, u = n["p"], _v(0, 0, 1), _v(1, 0, 0)
            cuerpo, que = [pluma.estira(b["t"]["seccion"], b["recorta"], pluma.ejes(_v(0, 0, 0), b["sale"], b["t"]["u"])) for b in brazos], "SweptSolid"
            nombre, tipo = f"Derivación {cuenta['JUNCTION']}", "Derivación " + " / ".join(_que(b["t"]["seccion"]) for b in brazos)
        e = pluma.elemento(f"Ifc{de}Fitting", "IfcFlowFitting", tipo, nombre, desde, z, u, cuerpo, que, x["t"]["planta"], p["clase"])
        for k, b in enumerate(brazos, 1):
            boca = pluma.boca(e, f"Boca {k}", n["p"] + b["sale"] * b["recorta"], b["sale"], "SINK" if b["extremo"] else "SOURCE")
            pluma.une(extremo[(id(b["t"]), b["extremo"])], boca)
    sueltos = []
    for n in nudos:
        if id(n) in con_pieza or n["equipo"]:
            continue
        if len(n["brazos"]) == 2:                 # siguen rectos con la misma seccion: se tocan sin pieza
            x, y = n["brazos"]
            if x["extremo"] == y["extremo"]:
                avisos.append(f"«{x['t']['id']}» y «{y['t']['id']}» llevan el aire en sentidos contrarios en {_donde(n['p'])}.")
            pluma.une(extremo[(id(x["t"]), x["extremo"])], extremo[(id(y["t"]), y["extremo"])])
        else:
            sueltos.append(f"«{n['brazos'][0]['t']['id']}» en {_donde(n['p'])}")
    for q in piezas_q:
        suyos = [n for n in nudos if n["equipo"] and n["equipo"][0] is q]
        if q["bocas"] == 1:
            brazo = suyos[0]["brazos"][0] if suyos[0]["brazos"] else None
            q["d"] = -brazo["sale"] if brazo else _v(0, 0, -1)
        u, _v2 = _marco(q["d"], suyos[0]["brazos"][0]["t"]["u"] if suyos[0]["brazos"] else None)
        largo, ancho, alto = q["medidas"]
        nueva, vieja, _n = EQUIPOS[q["tipo"]]
        origen = q["en"] - q["d"] * (largo / 2 if q["bocas"] == 2 else 0)
        e = pluma.elemento(nueva, vieja, q["modelo"] or q["tipo"].capitalize(), q["id"], origen, q["d"], u, [pluma.estira((ancho, alto), largo)], "SweptSolid", q["planta"],
                           "NOTDEFINED", q["datos"], modelo=q["modelo"])
        for n in suyos:
            boca, brazo = n["equipo"][1], n["brazos"][0] if n["brazos"] else None
            fuera = q["d"] * (1 if boca else -1)
            sentido = ("SOURCE" if boca else "SINK") if q["bocas"] == 2 else ("SOURCE" if brazo and brazo["extremo"] == 0 else "SINK")
            b = pluma.boca(e, ("Entrada", "Salida")[boca] if q["bocas"] == 2 else "Boca", n["p"], fuera, sentido)
            if brazo is None:
                sueltos.append(f"la boca de {'salida' if boca else 'entrada'} de «{q['id']}»" if q["bocas"] == 2 else f"«{q['id']}»")
                continue
            if q["bocas"] == 2 and (sentido == "SOURCE") == (brazo["extremo"] == 1):
                avisos.append(f"«{brazo['t']['id']}» lleva el aire al revés que «{q['id']}».")
            pluma.une(extremo[(id(brazo["t"]), brazo["extremo"])], b)
    dato = pluma.cierra()
    dicho = {"esquema": esquema, "tramos": len(piezas_t), "equipos": len(piezas_q),
             "piezas": {n: cuenta[c] for n, c in (("codos", "BEND"), ("reducciones", "TRANSITION"), ("derivaciones", "JUNCTION")) if cuenta[c]},
             "plantas": [f"{n} ({c / 1000:g} m)" for n, c, _e in pluma.plantas][:30]}
    if cuenta["BEND"]:
        dicho["radio_de_los_codos"] = f"{radio:g} veces la medida de la sección en el plano del giro, en el eje"
    if sueltos:
        dicho["sin_conectar"] = sueltos[:20]
    if avisos:
        dicho["avisos"] = avisos[:20]
    return dato, dicho
