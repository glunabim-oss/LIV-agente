"""El servidor MCP de CYPE: los proyectos y los resultados de CYPEHVAC, CYPETHERM y los demas, para LIV.

    estado              que hay de CYPE en este PC, que se puede hacer y que no
    proyectos           las obras de BIMserver.center que CYPE ha dejado en la carpeta elegida
    proyecto            los archivos de una
    resultados          los tramos (seccion, caudal, velocidad, perdida) o los recintos de un IFC exportado
    contrastar          cada tramo, vuelto a calcular con el motor de GELA y comparado
    guardar_contraste   la comparacion en un Excel (pide permiso en LIV)

CYPE no publica ninguna forma de lanzar sus calculos desde fuera: ni API, ni linea de comandos. Aqui no hay ninguna
herramienta que lo aparente. Lo que si hace es dejar en el PC los archivos que comparte con otros programas (IFC, PDF…),
en una carpeta que la persona puede elegir en los ajustes de CYPE. De ahi se lee. No se escribe nada en ella.

Aqui no hay ni una formula: lo que se compara lo ha calculado CYPE por un lado y el motor de GELA por otro.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import archivos, gela_mcp, llaves, medida, openbim, openbim_mcp, redes
from .errores import Fallo

NO_SE_PUEDE = ("CYPE no ofrece ninguna forma pública de abrir una obra, cambiar sus datos o lanzar su cálculo desde otro programa. Eso lo hace la persona "
               "en CYPE; LIV lee lo que exporta y lo contrasta.")
COMO_CARPETA = ("En CYPE Menu, pulsa el nombre de tu cuenta de BIMserver.center, luego «Ajustes», y en «Directorio de ficheros almacenados en caché local» "
                "pon una carpeta tuya, por ejemplo una dentro de Documentos. Después elígela en LIV, en «Conexiones» → CYPE.")
OBRAS, ARCHIVOS, FONDO = 60, 400, 5
UTILES = (".ifc", ".ifczip", ".pdf", ".docx", ".xlsx", ".txt", ".html", ".rtf", ".xml", ".csv", ".dxf", ".dwg", ".bc3")
VEZ = 40                          # tramos que se contrastan de una vez
PLAZO = 80                        # segundos: algo menos de lo que LIV espera (enlaces.llama)
DE_RECINTO = re.compile(r"\b(carga|potencia|load|power|caudal|flow|superficie|area|volumen|volume|temperatura|temperature|ocupacion|occupancy|humedad|humidity|"
                        r"refrigeracion|calefaccion|cooling|heating|ventilacion|ventilation)s?\b")
_HECHOS: dict[int, dict] = {}


# ───── Que hay en este PC ─────────────────────────────────────────────────

def instalados() -> dict[str, list[str]]:
    """Las versiones de CYPE de este PC y los programas de cada una, por las carpetas de su instalador."""
    base = Path(os.environ.get("SystemDrive") or "C:") / os.sep / "CYPE Ingenieros"
    try:
        versiones = sorted(d for d in base.glob("Versi*") if d.is_dir())
        return {v.name: sorted(p.name for p in v.iterdir() if p.is_dir())[:60] for v in versiones[-4:]}
    except OSError:
        return {}


def _carpeta() -> Path | None:
    dicha = str(llaves.lee("cype").get("carpeta") or "")
    if not dicha:
        return None
    ruta = archivos._dentro(Path(dicha))
    if not ruta.is_dir():
        raise Fallo(f"La carpeta de CYPE que elegiste, «{ruta.name}», ya no está. Elígela otra vez en «Conexiones».", "CYPE_CARPETA", 404)
    return ruta


def _entorno_gela() -> dict:
    """Lo que hace falta para preguntar al motor de GELA, si la persona lo tiene conectado."""
    from . import programas
    p = programas.POR_ID["gela"]
    if llaves.lee("gela").get("puesta") is not True or programas.falta(p):
        raise Fallo("Para contrastar hace falta el motor de GELA, y no está conectado. Se hace en «Conexiones» → GELA.", "CYPE_GELA", 409)
    return programas._receta(p)["env"]


def estado() -> dict:
    motor = openbim_mcp.estado()                  # si el motor de IFC no abre, no hay nada que hacer
    try:
        carpeta = _carpeta()
        dice = str(carpeta) if carpeta else "sin elegir"
    except Fallo as fallo:
        dice = str(fallo)
    try:
        _entorno_gela()
        gela = True
    except Fallo:
        gela = False
    hay = instalados()
    return {"listo": True, "ifcopenshell": motor["ifcopenshell"], "cype_en_este_pc": hay or "no lo encuentro en su carpeta de siempre (C:\\CYPE Ingenieros)",
            "carpeta_de_proyectos": dice, **({"como_se_elige": COMO_CARPETA} if dice == "sin elegir" else {}), "gela_conectado": gela, "no_se_puede": NO_SE_PUEDE}


# ───── Los proyectos ──────────────────────────────────────────────────────

def _claro(texto: str) -> str:
    """El texto de una cabecera de IFC: lleva las tildes escritas en clave."""
    def largo(m):
        try:
            return bytes.fromhex(m[1]).decode("utf-16-be")
        except ValueError:
            return ""
    texto = re.sub(r"\\X2\\([0-9A-Fa-f]+)\\X0\\", largo, texto)
    texto = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda m: bytes.fromhex(m[1]).decode("latin-1"), texto)
    return " ".join(re.sub(r"\\S\\(.)", lambda m: chr(ord(m[1]) + 128), texto).replace("''", "'").split())[:120]


def _cabecera(ruta: Path) -> dict:
    """Con que programa se hizo un IFC y cuando, sin abrirlo entero."""
    try:
        with ruta.open("rb") as papel:
            crudo = papel.read(6000).decode("utf-8", "replace")
    except OSError:
        return {}
    m = re.search(r"FILE_NAME\s*\((.*?)\)\s*;", crudo, re.S)
    textos = re.findall(r"'((?:[^']|'')*)'", re.sub(r"\([^()]*\)", "", m[1])) if m else []
    esquema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", crudo)
    return {k: v for k, v in (("programa", _claro(textos[3]) if len(textos) > 3 else ""), ("exportado", textos[1][:16].replace("T", " ") if len(textos) > 1 else ""),
                              ("esquema", esquema[1] if esquema else "")) if v}


def _dentro(carpeta: Path) -> list[Path]:
    """Los archivos utiles de una carpeta, sin seguir enlaces."""
    sale, pila = [], [(carpeta, 0)]
    while pila and len(sale) < ARCHIVOS:
        donde, fondo = pila.pop()
        try:
            with os.scandir(donde) as hay:
                for a in sorted(hay, key=lambda a: a.name.lower()):
                    if a.is_dir(follow_symlinks=False) and not getattr(a, "is_junction", bool)():
                        if fondo < FONDO:
                            pila.append((Path(a.path), fondo + 1))
                    elif a.is_file(follow_symlinks=False) and a.name.lower().endswith(UTILES):
                        sale.append(Path(a.path))
        except OSError:
            continue
    return sale


def _cuando(ruta: Path) -> str:
    try:
        return dt.datetime.fromtimestamp(ruta.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        return ""


def _obras() -> list[Path]:
    """Cada obra es una carpeta «proy_…», dentro de la de su usuario. Si no hay ninguna, las que lleven un IFC."""
    base = _carpeta()
    if base is None:
        raise Fallo("Todavía no has elegido la carpeta de proyectos de CYPE. " + COMO_CARPETA, "CYPE_CARPETA", 409)
    try:
        suyas = [d for patron in ("proy_*", "*/proy_*", "*/*/proy_*") for d in base.glob(patron) if d.is_dir() and not d.is_symlink()]
        return suyas or [d for d in base.iterdir() if d.is_dir() and not d.is_symlink() and any(f.suffix.lower() in openbim.EXTENSIONES for f in _dentro(d))]
    except OSError as exc:
        raise Fallo(f"No puedo leer la carpeta de proyectos de CYPE ({type(exc).__name__}).", "CYPE_CARPETA", 500) from exc


def _ficha(obra: Path) -> dict:
    todos = _dentro(obra)
    ifcs = [f for f in todos if f.suffix.lower() in openbim.EXTENSIONES]
    return {"obra": obra.name, "modelos": [f.stem for f in ifcs][:12], "otros_archivos": len(todos) - len(ifcs), "ultimo_cambio": max(map(_cuando, todos), default="")}


def proyectos() -> dict:
    fichas = sorted((_ficha(o) for o in _obras()[:OBRAS]), key=lambda f: f["ultimo_cambio"], reverse=True)
    base = {"carpeta": str(_carpeta()), "cuantas": len(fichas), "ojo": "CYPE nombra estas carpetas con el número de la obra, no con su nombre: se reconocen por sus modelos."}
    return {**base, "obras": fichas[:medida.caben(fichas, base, OBRAS)]}


def proyecto(cual: str) -> dict:
    dicho = str(cual or "").strip().lower()
    obra = next((o for o in _obras() if o.name.lower() == dicho or (dicho and o.name.lower() == "proy_" + dicho)), None)
    if obra is None:
        raise Fallo(f"No hay ninguna obra «{str(cual)[:60]}» en esa carpeta. Míralas con `proyectos`.", "CYPE_OBRA", 404)
    filas = []
    for f in _dentro(obra):
        try:
            fila = {"archivo": str(f), "cambiado": _cuando(f), "kb": max(1, f.stat().st_size // 1024)}
        except OSError:                           # CYPE lo acaba de quitar
            continue
        filas.append({**fila, **(_cabecera(f) if f.suffix.lower() == ".ifc" else {})})
    filas.sort(key=lambda f: (not f["archivo"].lower().endswith(openbim.EXTENSIONES), f["archivo"].lower()))
    base = {"obra": obra.name, "cuantos": len(filas)}
    caben = medida.caben(filas, base, ARCHIVOS)
    return {**base, **({"no_caben": len(filas) - caben} if caben < len(filas) else {}), "archivos": filas[:caben]}


# ───── Los resultados ─────────────────────────────────────────────────────

def _recintos(modelo) -> tuple[list[dict], dict]:
    """Cada recinto con lo que el archivo dice de el, con el nombre y la unidad que trae. Sin convertir ni sumar nada."""
    sale = []
    for f in openbim.elige(modelo, {"clase": "IfcSpace"}):
        suyos = {f"{g}.{n}": v for g, d in openbim.propiedades(modelo, f["e"]).items() for n, v in d.items() if DE_RECINTO.search(redes._llano(n))}
        sale.append({**openbim.corta(f), "datos": dict(list(suyos.items())[:24]), **({"mas_datos": len(suyos) - 24} if len(suyos) > 24 else {})})
    return sale, {"modelo": modelo.nombre, "programa": openbim._texto(modelo.ifc.header.file_name.originating_system), "cuantos": len(sale),
                  "sin_datos": sum(not f["datos"] for f in sale)}


def resultados(archivo: str, que: str = "tramos", cuales=None, campos=None, desde: int = 1, cuantos: int = 40) -> dict:
    modelo = openbim.abre(archivo)
    if que == "recintos":
        filas, base = _recintos(modelo)
    elif que == "tramos":
        filas, base = redes.datos(modelo, cuales, campos)
    else:
        raise Fallo("`que` puede ser tramos o recintos.", "CYPE_QUE", 400)
    if not filas:
        raise Fallo(f"«{modelo.nombre}» no trae {'recintos' if que == 'recintos' else 'tramos de ducto ni de tubería'}. Mira qué lleva con OpenBIM, `ver_modelo`.",
                    "CYPE_NADA", 404)
    return openbim_mcp._hasta_donde_cabe(filas, base, desde, cuantos)


# ───── Contrastar con GELA ────────────────────────────────────────────────

COMPARA = ("velocidad_m_s", "perdida_pa", "perdida_pa_m")
SUYOS = ("id", "ancho_mm", "alto_mm", "diametro_mm", "largo_m", "caudal_m3h", "velocidad_m_s", "perdida_pa", "perdida_pa_m")


def _a_mano(tramos) -> list[dict]:
    """Tramos leidos de un listado de CYPE, no de un IFC."""
    sale = []
    for n, t in enumerate(tramos, 1):
        quien = f"El tramo {n}"
        redes._campos_de(t, SUYOS, quien)
        sale.append({"nombre": str(t.get("id") or quien)[:80],
                     **{c: redes._num(t, c, quien, 0, 5_000_000) for c in SUYOS[1:] if t.get(c) is not None}})
    return sale


def _pide(f: dict, rugosidad: float, aire: dict) -> tuple[dict | None, str]:
    """Lo que hay que preguntarle a GELA de un tramo, o que falta para poder."""
    falta = [n for n, c in (("caudal", "caudal_m3h"), ("largo", "largo_m")) if not f.get(c)] + ([] if redes.seccion(f) else ["sección"])
    if falta:
        return None, "falta " + ", ".join(falta)
    if f.get("clase") == "IfcPipeSegment":
        return None, "es una tubería, y GELA calcula aire"
    if not any(c in f for c in COMPARA):
        return None, "el archivo no trae ni su velocidad ni su pérdida: no hay con qué comparar"
    lados = {"diametro_mm": f["diametro_mm"]} if f.get("diametro_mm") else {"ancho_mm": f["ancho_mm"], "alto_mm": f["alto_mm"]}
    datos = {"caudal_m3h": f["caudal_m3h"], "largo_m": f["largo_m"], **lados}
    return {**{k: round(v, 4) for k, v in datos.items()}, "rugosidad_mm": rugosidad, **aire}, ""


def _dif(cype: float, gela: float) -> float | None:
    return round((cype - gela) / gela * 100, 1) if gela else None


def contrastar(archivo: str = "", cuales=None, campos=None, tramos=None, rugosidad_mm=None, tolerancia_pct: float = 5, densidad_kg_m3=None, desde: int = 1) -> dict:
    if rugosidad_mm is None:
        raise Fallo("Falta la rugosidad del ducto en mm (`rugosidad_mm`): la misma que se puso en CYPE. No la supongo.", "CYPE_RUGOSIDAD", 422)
    rugosidad = redes._num({"rugosidad_mm": rugosidad_mm}, "rugosidad_mm", "El contraste", 0, 10)
    tolerancia = redes._num({"tolerancia_pct": tolerancia_pct}, "tolerancia_pct", "El contraste", 0.1, 100)
    aire = {"densidad_kg_m3": redes._num({"densidad_kg_m3": densidad_kg_m3}, "densidad_kg_m3", "El contraste", 0.5, 2)} if densidad_kg_m3 is not None else {}
    if bool(archivo) == bool(tramos):
        raise Fallo("Di un `archivo` IFC o unos `tramos`, una de las dos cosas.", "CYPE_QUE", 400)
    if archivo:
        modelo = openbim.abre(archivo)
        todas, de = redes.filas(modelo, cuales, campos)
        origen = {"archivo": modelo.nombre, **_cabecera(modelo.ruta)}
    else:
        todas, de, origen = _a_mano(tramos), {}, {"archivo": "un listado, pasado a mano"}
    if not todas:
        raise Fallo("Ahí no hay ningún tramo que contrastar.", "CYPE_NADA", 404)
    os.environ.update(_entorno_gela())
    desde = max(1, int(desde or 1))
    suyas, empezo = todas[desde - 1:desde - 1 + VEZ], time.monotonic()
    if not suyas:
        raise Fallo(f"Solo hay {len(todas)} tramos.", "CYPE_NADA", 404)
    preguntas = [_pide(f, rugosidad, aire) for f in suyas]
    version = gela_mcp._version() if any(p for p, _q in preguntas) else ""
    supuestos: list[str] = []

    def uno(par):
        f, (pide, falta) = par
        fila = {"tramo": f.get("nombre") or f.get("guid", ""), **({"guid": f["guid"]} if f.get("guid") else {}), "seccion": redes.seccion(f)}
        if pide is None:
            return {**fila, "sin_comparar": falta}
        if time.monotonic() - empezo > PLAZO:
            return None
        try:
            dicho = gela_mcp.calcula("tramo", pide)
        except Fallo as fallo:
            return {**fila, "sin_comparar": f"GELA no lo ha calculado: {fallo}"}
        if dicho["status"] != "preview":
            return {**fila, "sin_comparar": "GELA no da por bueno ese cálculo: " + "; ".join(dicho["warnings"])[:200]}
        supuestos[:] = dicho["assumptions"]
        suyo, difs = dicho["result"], {}
        fila.update({c: round(f[c], 2) for c in ("caudal_m3h", "largo_m")})
        for campo in COMPARA:
            if campo in f and isinstance(suyo.get(campo), (int, float)):
                fila[campo] = {"cype": round(f[campo], 3), "gela": round(suyo[campo], 3)}
                difs[campo] = _dif(f[campo], suyo[campo])
        if not any(d is not None for d in difs.values()):
            return {**fila, "sin_comparar": "no hay ningún número que comparar"}
        return {**fila, "diferencia_pct": difs, "coincide": all(abs(d) <= tolerancia for d in difs.values() if d is not None), **({"avisos": dicho["warnings"][:3]} if
                                                                                                                                dicho["warnings"] else {})}
    with ThreadPoolExecutor(4) as manos:
        filas = list(manos.map(uno, zip(suyas, preguntas)))
    hechas = next((n for n, f in enumerate(filas) if f is None), len(filas))
    filas = filas[:hechas]
    if not filas:
        raise Fallo("El motor de GELA tarda demasiado en contestar. Prueba con menos tramos.", "CYPE_LENTO", 504)
    numero = max(_HECHOS, default=0) + 1
    _HECHOS[numero] = {"origen": origen, "de": de, "version": version, "rugosidad": rugosidad, "tolerancia": tolerancia, "supuestos": list(supuestos), "filas": filas,
                       "cuando": time.strftime("%Y-%m-%d %H:%M")}
    while len(_HECHOS) > 8:
        _HECHOS.pop(min(_HECHOS))
    comparadas = [f for f in filas if "coincide" in f]
    quedan = len(todas) - (desde - 1) - len(filas)
    base = {"contraste": numero, "origen": origen, "motor_gela": version, "tramos": len(todas), "comparados": len(comparadas), "coinciden": sum(f["coincide"] for f in comparadas),
            "difieren": sum(not f["coincide"] for f in comparadas), "sin_comparar": len(filas) - len(comparadas), "tolerancia_pct": tolerancia, "rugosidad_mm": rugosidad,
            "supuestos_de_gela": list(supuestos), **de,
            **({"faltan_por_contrastar": quedan, "sigue_en": f"desde: {desde + len(filas)}"} if quedan > 0 else {}),
            "ojo": "GELA calcula solo el tramo recto. Si CYPE suma en el tramo sus codos y piezas, su pérdida sale mayor sin que nada esté mal."}
    orden = sorted(filas, key=lambda f: ("coincide" not in f, f.get("coincide", False), -max((abs(d) for d in (f.get("diferencia_pct") or {}).values() if d is not None), default=0)))
    caben = medida.caben(orden, base, len(orden))
    return {**base, **({"no_caben_aqui": len(orden) - caben} if caben < len(orden) else {}), "lista": orden[:caben]}


def guardar_contraste(contraste, nombre: str = "") -> dict:
    """La comparacion entera, con lo que hace falta para repetirla."""
    hecho = _HECHOS.get(contraste if isinstance(contraste, int) else -1)
    if hecho is None:
        raise Fallo("No recuerdo ese contraste. Vuelve a hacerlo y guárdalo después.", "CYPE_CONTRASTE", 404)
    filas = [["Tramo", "GUID", "Sección", "Caudal (m³/h)", "Largo (m)", "Velocidad CYPE (m/s)", "Velocidad GELA (m/s)", "Dif. velocidad (%)", "Pérdida CYPE (Pa)",
              "Pérdida GELA (Pa)", "Dif. pérdida (%)", "Pérdida CYPE (Pa/m)", "Pérdida GELA (Pa/m)", "Dif. por metro (%)", "Resultado"]]
    for f in hecho["filas"]:
        v, p, d = f.get("velocidad_m_s") or {}, f.get("perdida_pa") or {}, f.get("diferencia_pct") or {}
        m = f.get("perdida_pa_m") or {}
        filas.append([f["tramo"], f.get("guid"), f["seccion"], f.get("caudal_m3h"), f.get("largo_m"), v.get("cype"), v.get("gela"), d.get("velocidad_m_s"),
                      p.get("cype"), p.get("gela"), d.get("perdida_pa"), m.get("cype"), m.get("gela"), d.get("perdida_pa_m"),
                      "Coincide" if f.get("coincide") else "Difiere" if "coincide" in f else f["sin_comparar"]])
    o = hecho["origen"]
    pie = [("Archivo", o.get("archivo")), ("Exportado con", o.get("programa")), ("Fecha del archivo", o.get("exportado")), ("Motor de GELA", hecho["version"]),
           ("Contrastado", hecho["cuando"]), ("Rugosidad (mm)", hecho["rugosidad"]), ("Tolerancia (%)", hecho["tolerancia"])]
    pie += [("Dato leído de", f"{c}: {n}") for c, n in (hecho["de"].get("campos_usados") or {}).items()] + [("Hipótesis de GELA", s) for s in hecho["supuestos"]]
    pie.append(("Revisión", "Pendiente: tiene que revisarlo un ingeniero."))
    filas += [[""]] + [[a, b] for a, b in pie if b not in (None, "")]
    donde = archivos.nuevo("CYPE", nombre or f"Contraste CYPE-GELA {Path(str(o.get('archivo') or '')).stem} {time.strftime('%Y-%m-%d')}", ".xlsx", openbim_mcp.excel(filas))
    return {"guardado_en": donde, "tramos": len(hecho["filas"])}


# ───── El servidor ────────────────────────────────────────────────────────

def servidor():
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira, escribe = ToolAnnotations(read_only_hint=True), ToolAnnotations(read_only_hint=False, destructive_hint=False)
    su = MCPServer("CYPE", version="1.0")

    def dice(que, *args) -> str:
        try:
            return json.dumps(que(*args), ensure_ascii=False)
        except Fallo as fallo:
            raise ToolError(f"{fallo} [{fallo.code}]") from None
        except (TypeError, ValueError) as exc:
            raise ToolError(f"Algún dato no vale ({str(exc)[:160]}). [CYPE_DATO]") from None

    @su.tool(name="estado", annotations=mira, description="Qué versiones y programas de CYPE hay en este PC, qué carpeta de proyectos se ha elegido y qué no se puede hacer.")
    def _estado() -> str:
        return dice(estado)

    @su.tool(name="proyectos", annotations=mira, description=(
        "Las obras de BIMserver.center que CYPE guarda en este PC, en la carpeta que ha elegido la persona, con sus modelos y su último cambio."))
    def _proyectos() -> str:
        return dice(proyectos)

    @su.tool(name="proyecto", annotations=mira, description="Los archivos de una obra: modelos IFC (con qué programa y cuándo) y documentos. `cual`: su nombre en `proyectos`.")
    def _proyecto(cual: str) -> str:
        return dice(proyecto, cual)

    @su.tool(name="resultados", annotations=mira, description=(
        "Lo que CYPE ha dejado en un IFC. `que`: «tramos» (ductos y tuberías) o «recintos» (cada recinto con sus cargas, caudales y superficies, con el nombre y la "
        "unidad del archivo). " + openbim_mcp.DATOS_RED + " `cuales` acota: {clase, planta, sistema, nombre, guids}."))
    def _resultados(archivo: str, que: str = "tramos", cuales: dict[str, Any] | None = None, campos: dict[str, str] | None = None, desde: int = 1,
                    cuantos: int = 40) -> str:
        return dice(resultados, archivo, que, cuales, campos, desde, cuantos)

    @su.tool(name="contrastar", annotations=mira, description=(
        "Vuelve a calcular cada tramo recto con el motor de GELA y lo compara con lo que dice CYPE (velocidad y pérdida). De un `archivo` IFC, acotado con `cuales` y con "
        "`campos` si hay que decir de dónde sale un dato; o de unos `tramos` leídos de un listado: [{id, ancho_mm y alto_mm o diametro_mm, largo_m, caudal_m3h, "
        "velocidad_m_s, perdida_pa (total) o perdida_pa_m (por metro)}]. `rugosidad_mm`: la que se puso en CYPE; pídesela a la persona, no la supongas. `tolerancia_pct`: hasta cuánto se da por igual. "
        "Van de 40 en 40: sigue con `desde`. Los que no se pueden comparar salen con su porqué."))
    def _contrastar(rugosidad_mm: float | None = None, archivo: str = "", cuales: dict[str, Any] | None = None, campos: dict[str, str] | None = None,
                    tramos: list[dict[str, Any]] | None = None, tolerancia_pct: float = 5, densidad_kg_m3: float | None = None, desde: int = 1) -> str:
        return dice(contrastar, archivo, cuales, campos, tramos, rugosidad_mm, tolerancia_pct, densidad_kg_m3, desde)

    @su.tool(name="guardar_contraste", annotations=escribe, description=(
        "Guarda un contraste en un Excel, con versiones, hipótesis y unidades. `contraste`: su número."))
    def _guardar(contraste: int, nombre: str = "") -> str:
        return dice(guardar_contraste, contraste, nombre)
    return su


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
