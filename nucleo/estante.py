"""El panel de archivos: lo ultimo de tus carpetas y de las de tus proyectos, buscarlo, verlo por dentro y llevarlo a
donde haga falta (un correo, la carpeta de un proyecto, una tarea de Monday).

Se mira en este PC y no gasta ni pasa por Claude. La ventana no dice nunca una ruta: dice la clave de un archivo que se
le ha ensenado antes, y de esa clave sale la ruta aqui. Los limites son los de archivos.py: tu carpeta de usuario, y
nunca donde viven las claves. Nada se mueve ni se borra; llevar un archivo a un proyecto es dejar alli una copia.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import archivos, correo, despacho, documentos, lugar, miniatura, monday, monday_tablero, pc, proyectos, tablero
from .errores import Fallo

SITIOS = (("descargas", "Descargas"), ("escritorio", "Escritorio"), ("documentos", "Documentos"))
VALE = 60.0                      # segundos que vale lo mirado
RANCIO = 300.0                   # y para el buscador de arriba, que no puede esperar
ENSENA = 60                      # archivos que se ensenan de una vez
CLAVES = 8000                    # claves que se recuerdan
FAVORITOS = 100
LETRAS = 6000                    # de un documento, en la vista previa
PESA = 15 * 1024 * 1024          # una foto mayor se ensena reducida
FONDO_BUSCA = 6.0                # segundos de la busqueda a fondo
CLASES = {
    "pdf": {".pdf"},
    "planos": {".dwg", ".dxf", ".rvt", ".rfa", ".rte", ".ifc", ".skp", ".edf", ".nwc", ".nwd", ".nwf", ".bcf", ".bcfzip", ".dwf", ".dwfx", ".3dm", ".blend", ".step", ".stp"},
    "word": {".docx", ".doc", ".docm", ".odt", ".rtf", ".txt", ".md"},
    "excel": {".xlsx", ".xls", ".xlsm", ".xlsb", ".csv", ".ods"},
    "fotos": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic"},
}
FIRMAS = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif"))
SE_LEE = documentos.LEE - {".pdf"} | {".txt", ".md", ".csv", ".log", ".json", ".xml", ".ini", ".yaml", ".yml"}
_CERROJO = threading.Lock()
_MIRANDO = threading.Lock()
_VISTO: dict = {}                                # {"cuando", "hay", "completo"}
_DADOS: OrderedDict = OrderedDict()              # clave -> ruta


# ───── Las claves ───────────────────────────────────────────────

def _clave(ruta) -> str:
    dicha = str(ruta)
    clave = hashlib.sha1(os.path.normcase(dicha).encode("utf-8", "replace")).hexdigest()[:16]
    with _CERROJO:
        _DADOS[clave] = dicha
        _DADOS.move_to_end(clave)
        while len(_DADOS) > CLAVES:
            _DADOS.popitem(last=False)
    return clave


def _ruta(clave) -> Path:
    """El archivo de una clave que se ha dado antes, comprobado otra vez."""
    with _CERROJO:
        dicha = _DADOS.get(str(clave or ""))
    if not dicha:
        raise Fallo("Ese archivo ya no está en la lista. Actualízala.", "ARCHIVO_NADA", 404)
    real = archivos._dentro(Path(dicha))
    if not real.is_file():
        raise Fallo("Ese archivo ya no está donde estaba.", "ARCHIVO_NADA", 404)
    return real


# ───── Lo que hay ───────────────────────────────────────────────

def _carpetas() -> list[dict]:
    """Donde se mira: las de los proyectos sin cerrar y las tres de siempre. Las de proyecto van antes: lo suyo es suyo."""
    out = []
    for p in proyectos._todo()["proyectos"]:
        if p["estado"] != "cerrado" and p["carpeta"]:
            base, _ = proyectos._carpeta(p)
            if base is not None:
                out.append({"base": base, "nombre": p["nombre"], "proyecto": p["id"]})
    for clave, nombre in SITIOS:
        sitio = pc.carpeta(clave)
        if sitio is not None:
            try:
                out.append({"base": archivos._dentro(sitio), "nombre": nombre, "proyecto": 0})
            except Fallo:
                continue
    return out


def _uno(c: dict, a: dict) -> dict:
    ruta = c["base"] / a["rel"]
    return {"ruta": str(ruta), "nombre": a["nombre"], "cuando": a["cuando"], "kb": a["kb"], "proyecto": c["proyecto"],
            "donde": " / ".join([c["nombre"], *(p for p in re.split(r"[\\/]", a["donde"]) if p)])}


def _mira() -> dict:
    """Todo lo que se ha podido mirar, lo ultimo primero. Se guarda un momento."""
    with _MIRANDO:
        if _VISTO and time.monotonic() - _VISTO["cuando"] < VALE:
            return _VISTO
        sitios = _carpetas()
        with ThreadPoolExecutor(6) as manos:
            traidos = list(manos.map(lambda c: proyectos._recientes(c["base"], proyectos.MIRA), sitios))
        hay, completo = {}, True
        for c, (suyos, entera) in zip(sitios, traidos):
            completo = completo and entera
            for a in suyos:
                uno = _uno(c, a)
                hay.setdefault(os.path.normcase(uno["ruta"]), uno)       # el proyecto gana a «Documentos»
        _VISTO.clear()
        _VISTO.update(cuando=time.monotonic(), completo=completo, hay=sorted(hay.values(), key=lambda a: -a["cuando"]))
        return _VISTO


def olvida() -> None:
    with _MIRANDO:
        _VISTO.clear()


def _suelto(ruta) -> dict | None:
    """Uno que no ha salido de las carpetas: un favorito, lo que abrio LIV, lo hallado a fondo."""
    try:
        real = archivos._dentro(Path(str(ruta)))
        dato = real.stat()
        if not real.is_file():
            return None
    except (Fallo, OSError):
        return None
    for c in _carpetas():
        if c["base"] in real.parents:
            rel = real.relative_to(c["base"])
            return _uno(c, {"rel": rel.as_posix(), "nombre": real.name, "cuando": dato.st_mtime, "kb": max(1, dato.st_size // 1024),
                            "donde": str(rel.parent) if rel.parent != Path(".") else ""})
    partes = real.parent.relative_to(archivos.casa()).parts
    return {"ruta": str(real), "nombre": real.name, "cuando": dato.st_mtime, "kb": max(1, dato.st_size // 1024), "proyecto": 0,
            "donde": " / ".join(partes) or "Tu carpeta"}


# ───── Los favoritos ────────────────────────────────────────────

def _favoritos() -> list[str]:
    return [str(r) for r in tablero._guardado()["favoritos"]]


def estrella(clave, si) -> None:
    ruta = str(_ruta(clave))
    with tablero.DISCO:
        todo = tablero._guardado()
        otros = [r for r in todo["favoritos"] if os.path.normcase(r) != os.path.normcase(ruta)]
        if si and len(otros) >= FAVORITOS:
            raise Fallo(f"Caben {FAVORITOS} favoritos: quita alguno.", "FAVORITOS_LLENO", 409)
        todo["favoritos"] = ([ruta] if si else []) + otros
        lugar.guarda(lugar.TABLERO, todo)


# ───── La lista ─────────────────────────────────────────────────

def _de_clase(clase: str, nombre: str) -> bool:
    return not clase or Path(nombre).suffix.lower() in CLASES.get(clase, ())


def _encaja(palabras: list[str], a: dict) -> bool:
    texto = pc.plano(a["donde"] + " " + a["nombre"])
    return all(p in texto for p in palabras)


def _fila(a: dict, estrellas: set) -> dict:
    return {"id": _clave(a["ruta"]), "nombre": a["nombre"], "donde": a["donde"], "cuando": a["cuando"], "proyecto": a["proyecto"],
            "favorito": os.path.normcase(a["ruta"]) in estrellas}


def panel(dato: dict) -> dict:
    """Lo que pinta el panel, segun lo que se este mirando."""
    ver, clase = str(dato.get("ver") or "recientes"), str(dato.get("clase") or "")
    palabras = pc.plano(str(dato.get("busca") or "")[:80]).split()
    if dato.get("refresca"):
        olvida()
    visto, suyos = _mira(), _favoritos()
    estrellas, tarde = {os.path.normcase(r) for r in suyos}, False
    if ver == "favoritos":
        hay = [a for a in map(_suelto, suyos) if a]
    elif palabras and dato.get("fondo"):
        rutas, _cortado, tarde = archivos.anda(palabras, archivos.raices(), 400, FONDO_BUSCA)
        hay = sorted((a for a in map(_suelto, rutas) if a), key=lambda a: -a["cuando"])
    else:
        hay = visto["hay"]
    proyecto = int(dato["proyecto"]) if str(dato.get("proyecto") or "").isdigit() else 0
    if ver == "proyecto" and proyecto:
        hay = [a for a in hay if a["proyecto"] == proyecto]
    elif ver == "proyecto":
        hay = [a for a in hay if a["proyecto"]]
    hay = [a for a in hay if _de_clase(clase, a["nombre"]) and _encaja([] if dato.get("fondo") else palabras, a)]
    cuantos: dict = {}
    for a in visto["hay"]:
        cuantos[a["proyecto"]] = cuantos.get(a["proyecto"], 0) + 1
    vivos = sorted((p for p in proyectos._todo()["proyectos"] if p["estado"] != "cerrado"), key=lambda p: pc.plano(p["nombre"]))
    con = [{"n": c["proyecto"], "nombre": c["nombre"], "carpeta": c["base"].name, "hay": cuantos.get(c["proyecto"], 0)} for c in _carpetas() if c["proyecto"]]
    ya = {p["n"] for p in con}
    return {"archivos": [_fila(a, estrellas) for a in hay[:ENSENA]], "mas": max(0, len(hay) - ENSENA), "completo": visto["completo"] and not tarde,
            "proyectos": sorted(con, key=lambda p: pc.plano(p["nombre"])), "sin_carpeta": [{"n": p["id"], "nombre": p["nombre"]} for p in vivos if p["id"] not in ya],
            "carpetas": [{"que": k, "nombre": n} for k, n in SITIOS if pc.carpeta(k) is not None], "favoritos": len(suyos), "monday": monday.conectado()}


def para_buscar() -> list[dict]:
    """Lo que se sabe ahora mismo, para el buscador de arriba: contesta al momento, asi que aqui no se mira el disco."""
    hay = list(_VISTO.get("hay") or [])
    if not hay:
        hay = [a for a in (_suelto(a["ruta"]) for a in tablero._recientes()) if a]
    return hay


def calienta() -> None:
    """Ir mirando las carpetas aparte cuando se empieza a buscar arriba: a la letra siguiente ya salen sus archivos."""
    if not _MIRANDO.locked() and (not _VISTO or time.monotonic() - _VISTO.get("cuando", 0) > RANCIO):
        threading.Thread(target=lambda: tablero._seguro(_mira), daemon=True, name="estante").start()


# ───── Uno por dentro ───────────────────────────────────────────

def _fecha(cuando: float) -> str:
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(cuando))


def _revisiones(real: Path, raiz: str) -> list[dict]:
    """Las otras revisiones del mismo documento, segun el nombre: de su carpeta y de las que se han mirado."""
    hay = {os.path.normcase(a["ruta"]): a for a in _mira()["hay"]}
    try:
        for hijo in real.parent.iterdir():
            if os.path.normcase(str(hijo)) not in hay and hijo.suffix.lower() == real.suffix.lower() and (a := _suelto(hijo)):
                hay[os.path.normcase(a["ruta"])] = a
    except OSError:
        pass
    out = []
    for llave, a in hay.items():
        if llave != os.path.normcase(str(real)) and Path(a["nombre"]).suffix.lower() == real.suffix.lower():
            suya, rev = despacho.revision(a["nombre"])
            if suya == raiz and rev:
                out.append(a | {"rev": rev})
    out.sort(key=lambda a: (a["rev"].isdigit(), int(a["rev"]) if a["rev"].isdigit() else 0, a["rev"], a["cuando"]), reverse=True)
    return out[:8]


def ficha(clave) -> dict:
    real = _ruta(clave)
    a, tipo = _suelto(real), real.suffix.lower()
    if a is None:
        raise Fallo("Ese archivo ya no está donde estaba.", "ARCHIVO_NADA", 404)
    raiz, rev = despacho.revision(real.name)
    otras = _revisiones(real, raiz) if rev else []
    nueva = next((o for o in otras if despacho._mayor(o["rev"], rev)), None)
    p = next((p for p in proyectos._todo()["proyectos"] if p["id"] == a["proyecto"]), None) if a["proyecto"] else None
    peligro, nube = correo._clase(real.name) in correo.PELIGROSOS, pc.sin_bajar(real)
    out = {"id": _clave(real), "nombre": real.name, "donde": a["donde"], "fecha": _fecha(a["cuando"]), "peso": correo._peso(real.stat().st_size),
           "revision": rev, "otras": [{"id": _clave(o["ruta"]), "nombre": o["nombre"], "donde": o["donde"], "rev": o["rev"]} for o in otras],
           "nueva": {"id": _clave(nueva["ruta"]), "nombre": nueva["nombre"]} if nueva else None,
           "proyecto": {"n": p["id"], "nombre": p["nombre"]} if p else None, "abre": not peligro,
           "favorito": os.path.normcase(str(real)) in {os.path.normcase(r) for r in _favoritos()}, "vista": "foto", "texto": "", "porque": ""}
    if peligro:
        out |= {"vista": "", "porque": "Este archivo puede ejecutar cosas: ábrelo tú desde su carpeta."}
    elif nube:
        out |= {"vista": "", "porque": "Está solo en la nube. Al abrirlo, OneDrive lo baja."}
    elif tipo in SE_LEE:
        try:
            texto = archivos.leer(str(real))
            if tipo in documentos.LEE:                      # las almohadillas de los titulos son para Claude
                texto = re.sub(r"(?m)^#{1,6} ", "", texto)
            out |= {"vista": "texto", "texto": texto[:LETRAS] + ("\n…" if len(texto) > LETRAS else "")}
        except Fallo as fallo:
            out |= {"vista": "", "porque": str(fallo)}
    return out


def vista(clave, pagina=1) -> tuple[bytes, str, int]:
    """La imagen de la vista previa: (datos, tipo, paginas)."""
    real = _ruta(clave)
    if correo._clase(real.name) in correo.PELIGROSOS or pc.sin_bajar(real):
        raise Fallo("De este archivo no hay vista previa.", "VISTA_NADA", 415)
    try:
        if real.suffix.lower() in CLASES["fotos"] and real.stat().st_size <= PESA:
            datos = real.read_bytes()
            tipo = next((t for f, t in FIRMAS if datos.startswith(f)), "image/webp" if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP" else "")
            if tipo:
                return datos, tipo, 1
        n = int(pagina) if str(pagina).isdigit() else 1
        return (lambda x: (x[0], "image/png", x[1]))(miniatura.saca(real, max(1, min(n, 5000))))
    except OSError as exc:
        raise Fallo(f"No puedo leer ese archivo ({type(exc).__name__}).", "VISTA_LEER", 502) from exc


# ───── Lo que se hace con el ────────────────────────────────────

def abre(clave) -> str:
    real = _ruta(clave)
    if correo._clase(real.name) in correo.PELIGROSOS:
        raise Fallo("Eso puede ejecutar cosas: ábrelo tú desde su carpeta.", "ARCHIVO_PELIGRO", 403)
    pc._lanza(str(real), real.name)
    tablero.anota_archivo(real, "abierto")
    return f"Abierto {real.name}."


def abre_carpeta(dato: dict) -> str:
    """La carpeta de un archivo, la de un proyecto o una de las de siempre, en el Explorador."""
    if dato.get("id"):
        real = _ruta(dato["id"]).parent
        pc._lanza(str(real), "la carpeta")
        return f"Abierta la carpeta {real.name}."
    if dato.get("proyecto"):
        return proyectos.abre(proyectos._solo_numero(dato["proyecto"]))
    que = str(dato.get("carpeta") or "")
    sitio = pc.carpeta(que) if que in dict(SITIOS) else None
    if sitio is None:
        raise Fallo("Esa carpeta no está.", "CARPETA_NADA", 404)
    pc._lanza(str(sitio), "la carpeta")
    return f"Abierta la carpeta {dict(SITIOS)[que]}."


def copia(clave, proyecto) -> dict:
    """Dejar una copia en la carpeta de un proyecto. El original no se toca y nunca se pisa otro."""
    real = _ruta(clave)
    p, base = despacho._con_carpeta(proyecto)
    if base in real.parents:
        raise Fallo(f"Ya está en la carpeta de «{p['nombre']}».", "ARCHIVO_YA", 409)
    archivos.baja(real)
    n = 1
    try:
        while True:
            destino = base / (real.stem + (f" ({n})" if n > 1 else "") + real.suffix)
            try:
                with real.open("rb") as de, open(destino, "xb") as a:
                    shutil.copyfileobj(de, a, 1024 * 1024)
                break
            except FileExistsError:
                n += 1
        shutil.copystat(real, destino)
    except OSError as exc:
        raise Fallo(f"No he podido copiarlo ({type(exc).__name__}).", "ARCHIVO_COPIA", 502) from exc
    olvida()
    tablero.anota_archivo(destino, "copiado")
    return {"dice": f"Copiado en la carpeta de «{p['nombre']}»" + (f" como «{destino.name}»" if n > 1 else "") + ". El original sigue donde estaba.", "id": _clave(destino)}


_PLAN: dict = {}                                  # lo ultimo que se ha ensenado para subir a Monday


def a_monday(clave, dato: dict) -> dict:
    """Subirlo a una tarea de Monday: primero se ensena que se va a hacer y, con el segundo clic, se hace."""
    args = {"tablero": str(dato.get("tablero") or ""), "tarea": str(dato.get("tarea") or ""), "archivo": str(_ruta(clave))}
    if dato.get("hazlo") is True:                 # vale para lo que se le acaba de ensenar, y una vez
        visto = _PLAN.pop("propuesta", None) if _PLAN.get("args") == args else None
        if visto is None:
            raise Fallo("Vuelve a mirar lo que se va a subir antes de confirmarlo.", "ARCHIVO_PLAN", 409)
        return {"dice": monday_tablero.sube(args, visto)}
    _PLAN.update(args=args, propuesta=monday_tablero.propone(args))
    return {"plan": _PLAN["propuesta"].detalle}


def desde_ventana(dato: dict) -> dict:
    """Un clic en el panel de archivos."""
    hace, clave = str(dato.get("hace") or ""), dato.get("id")
    if not hace:
        return panel(dato)
    if hace == "ficha":
        return ficha(clave)
    if hace == "abre":
        return {"dice": abre(clave)}
    if hace == "carpeta":
        return {"dice": abre_carpeta(dato)}
    if hace == "estrella":
        estrella(clave, dato.get("si") is True)
        return ficha(clave)
    if hace == "copia":
        return copia(clave, dato.get("proyecto"))
    if hace == "correo":
        return despacho.adjunta(_ruta(clave))
    if hace == "monday":
        return a_monday(clave, dato)
    raise Fallo("Eso no se puede hacer desde aquí.", "ARCHIVO_QUE", 400)
