"""El correo y los proyectos: de que proyecto es un correo, los archivos de su carpeta que se le adjuntan, y lo que
conviene mirar antes de enviarlo.

Todo se mira en este PC y no gasta. Nada se envia ni se adjunta solo: cada cosa sale de un clic de la persona, y el
modelo no llega aqui. Un aviso no impide enviar: lo que se manda lo decide ella.
"""
import re
import threading
import time
import zipfile
from pathlib import Path

from . import archivos, contactos, correo, entregado, pc, proyectos, vinculos
from .errores import Fallo
from .numera import mayor as _mayor, revision

POR = {"elegido": "Lo dijiste tú.", "asunto": "Lo nombra el asunto.", "gente": "Es el único en marcha de quien escribe."}
RECIBIDOS = entregado.RECIBIDOS                  # donde quedan, en la carpeta del proyecto, los adjuntos que se guardan en el
HALLA = 20                                       # archivos que se ensenan al buscar en la carpeta
VALE = 45.0                                      # segundos que vale lo mirado de una carpeta
DICHA = re.compile(r"(?i)\b(?:rev(?:isi[oó]n)?\.?[ _-]*0*(\d{1,3}|[a-y])|r0*(\d{1,3}))\b")
ADJUNTA = re.compile(r"(?i)\b(adjunt[oae]\w*|anex[oa]s?)\b")
FALTA = re.compile(r"(?i)\[[^\[\]]{0,60}por confirmar\]")      # lo que LIV deja sin decir en un documento, a la espera de la persona
RESPONDE = re.compile(r"(?i)\bobservaciones\b")   # la revision de una respuesta es la suya, no la de los planos de los que habla
_FALTAN: dict = {}
_VISTO: dict = {}
_CERROJO = threading.Lock()


# ───── De que proyecto es ───────────────────────────────────────

def _con_carpeta(numero) -> tuple[dict, Path]:
    """Un proyecto por su numero, con su carpeta comprobada."""
    p = proyectos.uno(proyectos._solo_numero(numero))
    base, porque = proyectos._carpeta(p)
    if base is None:
        raise Fallo(porque or f"«{p['nombre']}» no tiene carpeta: pónsela en Proyectos.", "PROYECTO_CARPETA", 409)
    return p, base


def lista() -> list[dict]:
    """Los proyectos sin cerrar que tienen carpeta, para elegir uno."""
    vivos = [p for p in proyectos._todo()["proyectos"] if p["estado"] != "cerrado" and p["carpeta"]]
    return [{"id": p["id"], "nombre": p["nombre"]} for p in sorted(vivos, key=lambda p: pc.plano(p["nombre"]))]


def _de_gente(direcciones) -> int:
    """El unico proyecto en marcha de quien escribe. Con varios, ninguno."""
    dichas = {str(d).lower() for d in direcciones if d}
    gente = {c["id"] for c in contactos._todo()["contactos"] if str(c["correo"]).lower() in dichas}
    son = [p["id"] for p in proyectos._todo()["proyectos"] if p["estado"] == "activo" and gente & set(p["gente"])]
    return son[0] if len(son) == 1 else 0


def obra_de(hilo: str, asunto, direcciones, rutas=(), elegido=None) -> tuple[int | None, str]:
    """De que proyecto es un correo que se manda: el que elige la persona, el que dijo de esa conversacion, el de la carpeta de la
    que salen los archivos, el que nombra el asunto o el unico de esa gente. None: no se sabe; 0: ha dicho que de ninguno."""
    if elegido is not None:
        return proyectos._solo_numero(elegido) if elegido else 0, "elegido"
    n, como = vinculos.de_correo(hilo or "", asunto)
    if como == "elegido":
        return n, como
    son = {p["id"] for r in rutas if r and (p := proyectos.de_ruta(r, proyectos._todo()["proyectos"]))}
    if len(son) == 1:
        return son.pop(), "carpeta"
    n = n or _de_gente(direcciones)
    return n or None, como or ("gente" if n else "")


def donde_esta(n: int, d: dict) -> dict:
    """Un documento que la persona solto en la ventana, con el sitio que tiene en la carpeta de su proyecto si alli esta el mismo."""
    try:
        p, base = _con_carpeta(n)
        for a in _todos(p, base):
            if a["nombre"].lower() == d["nombre"].lower():
                real = archivos._dentro(base / a["rel"])
                ve = real.stat()
                if ve.st_size == d["pesa"] and not pc.sin_bajar(real) and entregado.huella(real.read_bytes()) == d["huella"]:
                    return {**d, "ruta": str(real), "tocado": ve.st_mtime}
    except (Fallo, OSError):
        pass
    return d


def del_abierto(abierto) -> dict | None:
    if not abierto:
        return None
    escribe = contactos.remitente(abierto) or {}
    n, como = vinculos.de_correo(abierto.get("hilo") or "", abierto.get("asunto"), lambda: _de_gente([escribe.get("correo")]))
    p = next((x for x in proyectos._todo()["proyectos"] if x["id"] == n), None)
    return {"id": p["id"], "nombre": p["nombre"], "carpeta": bool(p["carpeta"]), "como": como, "dice": POR[como]} if p else None


def elegibles() -> list[dict]:
    """Los proyectos sin cerrar, para decir de cual es un correo."""
    return [{"id": p["id"], "nombre": p["nombre"]} for p in sorted(proyectos._todo()["proyectos"], key=lambda p: pc.plano(p["nombre"])) if p["estado"] != "cerrado"]


def es_de(dato: dict) -> dict:
    """La persona dice de que proyecto es el correo que tiene abierto. Vale para toda su conversacion."""
    abierto = correo.visto().get("abierto")
    if not abierto or str(abierto["n"]) != str(dato.get("correo")) or abierto["carpeta"] != str(dato.get("carpeta") or ""):
        raise Fallo("Ese correo ya no es el que está abierto. Ábrelo otra vez.", "CORREO_OTRO", 409)
    vinculos.pon_correo(abierto, dato.get("n"))
    return {"proyecto": del_abierto(abierto)}


# ───── Los archivos de su carpeta ───────────────────────────────

def _todos(p: dict, base: Path) -> list[dict]:
    """Lo que hay en la carpeta, lo ultimo primero. Se guarda un momento: se pregunta a cada letra."""
    llave = (p["id"], str(base))
    with _CERROJO:
        visto = _VISTO.get(llave)
    if visto and time.monotonic() - visto[0] < VALE:
        return visto[1]
    hay, _entera = proyectos._recientes(base, proyectos.MIRA)
    with _CERROJO:
        _VISTO.clear()
        _VISTO[llave] = (time.monotonic(), hay)
    return hay


def olvida() -> None:
    """Volver a mirar las carpetas: lo que se acaba de guardar cuenta ya."""
    with _CERROJO:
        _VISTO.clear()


def halla(numero, texto="") -> dict:
    """Los archivos de la carpeta de un proyecto que encajan con lo escrito, para adjuntarlos."""
    p, base = _con_carpeta(numero)
    palabras = pc.plano(str(texto or "")[:80]).split()
    hay = [a for a in _todos(p, base) if correo._clase(a["nombre"]) not in correo.PELIGROSOS
           and all(w in pc.plano(a["rel"]) for w in palabras)]
    return {"archivos": [{"nombre": a["nombre"], "donde": a["donde"], "rel": a["rel"], "fecha": a["fecha"],
                          "peso": correo._peso(a["kb"] * 1024)} for a in hay[:HALLA]], "mas": max(0, len(hay) - HALLA)}


def pon(numero, rel) -> dict:
    """Adjuntar al proximo correo un archivo de la carpeta del proyecto. Lo hace la persona, con un clic."""
    _p, base = _con_carpeta(numero)
    real = archivos._dentro(base / str(rel or ""))
    if not real.is_relative_to(base) or not real.is_file():
        raise Fallo("Ese archivo ya no está en la carpeta del proyecto.", "ADJUNTO_NADA", 404)
    return adjunta(real)


def adjunta(real: Path) -> dict:
    """Poner un archivo de este PC, ya comprobado, para el proximo correo."""
    if correo._clase(real.name) in correo.PELIGROSOS:
        raise Fallo(f"«{real.name}» puede ejecutar cosas: no se adjunta desde aquí.", "ADJUNTO_PELIGRO", 403)
    try:
        pesa = real.stat().st_size
        if pesa > correo.ENVIA:
            raise Fallo(f"«{real.name}» pesa {correo._peso(pesa)} y por correo caben {correo._peso(correo.ENVIA)}.",
                        "ADJUNTO_GRANDE", 413)
        archivos.baja(real)                       # si solo esta en la nube, se trae
        datos = real.read_bytes()
    except OSError as exc:
        raise Fallo(f"No puedo leer «{real.name}» ({type(exc).__name__}).", "ADJUNTO_DISCO", 502) from exc
    return correo.adjunta(real.name, datos, real)


def guarda(numero_correo, carpeta, adjunto, proyecto, al_tocar=None) -> dict:
    """Dejar un adjunto de un correo en la carpeta del proyecto, en «Recibidos por correo»."""
    _p, base = _con_carpeta(proyecto)
    with _CERROJO:
        _VISTO.clear()
    return correo.guarda_pieza(numero_correo, carpeta, adjunto, al_tocar=al_tocar, base=base / RECIBIDOS)


# ───── Antes de enviar ──────────────────────────────────────────

def _faltan(a: dict) -> int:
    """Cuantas cosas quedan por confirmar en un Word que se va a enviar, o en el Word del que salio ese PDF."""
    ruta = Path(str(a["ruta"] or ""))
    if ruta.suffix.lower() not in (".docx", ".pdf"):
        return 0
    try:
        word = ruta.with_suffix(".docx")
        e = word.stat()
        clave = (str(word), e.st_mtime_ns, e.st_size)
        if clave not in _FALTAN:
            with zipfile.ZipFile(word) as z:
                pieza = z.getinfo("word/document.xml")
                texto = z.read(pieza).decode("utf-8", "replace") if pieza.file_size < 20_000_000 else ""
            _FALTAN.clear()
            _FALTAN[clave] = sum(len(FALTA.findall(re.sub(r"<[^>]+>", "", p))) for p in texto.split("</w:p>"))
        return _FALTAN[clave]
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return 0


def antes(dato: dict) -> dict:
    """Lo que conviene mirar antes de enviar lo que hay escrito. Sale de los nombres de los archivos, y asi se dice."""
    asunto, texto = str(dato.get("asunto") or "")[:300], str(dato.get("texto") or "")[:20_000]
    bandeja = correo.puestos()
    puestos = [a["nombre"] for a in bandeja]
    hay = lista()
    direcciones = re.findall(r"[\w.+-]+@[\w.-]+", str(dato.get("para") or ""))[:20]
    if dato.get("proyecto") is None:
        # Si se contesta al correo abierto, manda lo que se sabe de su conversacion.
        abierto = correo.visto().get("abierto") or {}
        hilo = abierto.get("hilo") if dato.get("responde_a") and str(dato["responde_a"]) == str(abierto.get("n")) and str(dato.get("carpeta") or "") == abierto.get("carpeta") else ""
        n = obra_de(hilo or "", asunto, direcciones, [a["ruta"] for a in bandeja])[0] or 0
    else:
        n = proyectos._solo_numero(dato["proyecto"]) if dato["proyecto"] else 0
    tienen = entregado.contra(bandeja, [entregado.persona("", d) for d in direcciones], n)
    n = n if any(p["id"] == n for p in hay) else 0
    suyos, avisos, carpeta = [], [], ""
    if n:
        try:
            p, base = _con_carpeta(n)
            suyos, carpeta = _todos(p, base), base.name
        except Fallo as exc:
            avisos.append({"que": "Sin su carpeta", "dice": str(exc)})
    if m := FALTA.search(texto):
        avisos.append({"que": "Queda algo por confirmar", "dice": f"El correo todavía pone «{m[0]}»."})
    if not puestos and ADJUNTA.search(texto):
        avisos.append({"que": "Falta el adjunto", "dice": "El texto habla de algo adjunto y no hay ningún archivo puesto."})
    for a in bandeja:
        if n_faltan := _faltan(a):
            avisos.append({"que": "Queda algo por confirmar", "dice": f"En «{a['nombre']}» {'hay un sitio que pone' if n_faltan == 1 else f'hay {n_faltan} sitios que ponen'} «por confirmar»."})
    con = [(nombre, *revision(nombre)) for nombre in puestos]
    todas = [(nombre, raiz, rev) for nombre, raiz, rev in con if rev]
    con_rev = [x for x in todas if not RESPONDE.search(x[0])]
    if len({rev for _, _, rev in con_rev}) > 1:
        avisos.append({"que": "Revisiones distintas", "dice": "Los adjuntos no van todos en la misma revisión: "
                       + " · ".join(f"«{nombre}»" for nombre, _, _ in con_rev[:4]) + "."})
    dichas = {(m[1] or m[2]).lstrip("0").upper() or "0" for m in DICHA.finditer(asunto + "\n" + texto)}
    # Al responder unas observaciones se habla de la revision que observaron y se manda la siguiente: eso no es un despiste.
    corrige = len(dichas) == 1 and any(RESPONDE.search(x) for x in puestos) and all(_mayor(rev, next(iter(dichas))) for _, _, rev in con_rev)
    if len(dichas) == 1 and con_rev and not corrige and not dichas & {rev for _, _, rev in con_rev}:
        avisos.append({"que": "La revisión no coincide", "dice": f"El correo habla de la revisión {next(iter(dichas))} y lo adjunto es "
                       + " · ".join(f"«{nombre}»" for nombre, _, _ in con_rev[:3]) + "."})
    for nombre, raiz, rev in todas:
        nuevas = [a for a in suyos if Path(a["nombre"]).suffix.lower() == Path(nombre).suffix.lower()
                  for r in [revision(a["nombre"])] if r[0] == raiz and r[1] and _mayor(r[1], rev)]
        if nuevas:
            ultima = nuevas[0]
            for a in nuevas[1:]:
                if _mayor(revision(a["nombre"])[1], revision(ultima["nombre"])[1]):
                    ultima = a
            avisos.append({"que": "Hay una más nueva", "dice": f"En la carpeta está «{ultima['nombre']}», y vas a enviar «{nombre}».",
                           "rel": ultima["rel"], "nombre": ultima["nombre"], "en_vez_de": nombre})
    avisos = [{"que": a["que"], "dice": a["dice"]} for a in tienen if a["ojo"]] + avisos
    return {"proyecto": n, "carpeta": carpeta, "proyectos": hay, "avisos": avisos[:6], "tienen": [{"que": a["que"], "dice": a["dice"]} for a in tienen if not a["ojo"]], "adjuntos": len(puestos),
            "con_revision": len(con_rev)}
