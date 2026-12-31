"""Los documentos que LIV deja en un chat, para verlos ahi mismo: un Word, un Excel o un PDF, como salen en papel.

La vista es el PDF que hace el propio Word o Excel del PC, en una carpeta de LIV y sin dejar nada al lado del documento. Se guarda
hasta que el documento cambia. Pasarlo a PDF de verdad, abrirlo o ir a su carpeta son clics de la persona, y la ventana los pide
por una clave: la ruta no sale de aqui.
"""
from __future__ import annotations

import hashlib
import re
import tempfile
import threading
import time
from pathlib import Path

from . import archivos, coteja, cuenta_obra, edita, hilo, lugar, miniatura, pc
from .errores import Fallo

ES = re.compile(r"d_[0-9a-f]{12}")
CLASES = {**dict.fromkeys(edita.WORD, "Word"), **dict.fromkeys(edita.EXCEL, "Excel"), ".pdf": "PDF"}
GUARDA = 300                    # los que se recuerdan
VISTAS = 25                     # y de los que se conserva la vista
POR_TURNO = 3                   # los que se ensenan de una vez
CERROJO = threading.RLock()
_HACE = threading.Lock()        # una conversion cada vez: cada una arranca un Word
_DEJADOS: dict[str, dict] = {}  # de cada turno en marcha, lo que ha dejado: {ruta: None}


def _todos() -> dict:
    hay = lugar.lee(lugar.PAPELES, {})
    return {k: v for k, v in hay.items() if ES.fullmatch(k) and isinstance(v, dict) and v.get("ruta")} if isinstance(hay, dict) else {}


def _uno(cual) -> dict:
    x = _todos().get(str(cual or ""))
    if x is None:
        raise Fallo("Ese documento ya no lo tengo apuntado. Búscalo en «Archivos».", "PAPEL_CUAL", 404)
    return x


def _real(x: dict) -> Path:
    real = archivos._dentro(Path(x["ruta"]))
    if not real.is_file():
        raise Fallo(f"«{real.name}» ya no está donde estaba.", "PAPEL_NADA", 404)
    return real


def dejado(ruta, que: str = "escrito") -> None:
    """Una herramienta acaba de dejar un archivo. Si es de los que se ven, se ensena al acabar el turno."""
    ruta = Path(ruta)
    if que != "escrito" or ruta.suffix.lower() not in CLASES or not hilo.turno():
        return
    with CERROJO:
        suyos = _DEJADOS.setdefault(hilo.turno(), {})
        suyos.pop(str(ruta), None)
        suyos[str(ruta)] = None                   # el ultimo tocado, el ultimo
        while len(_DEJADOS) > 40:                 # los de encargos aparte, que nadie recoge
            _DEJADOS.pop(next(iter(_DEJADOS)))


def deja(ruta, chat: str) -> dict | None:
    """Uno que ha hecho la persona con un clic, sin turno: a la vista ya, en ese sitio de la conversacion."""
    turno = "clic_" + hashlib.sha1(str(ruta).encode("utf-8")).hexdigest()[:12]
    with CERROJO:
        _DEJADOS[turno] = {str(ruta): None}
    return next(iter(del_turno(turno, chat)), None)


def del_turno(turno: str, chat: str) -> list[dict]:
    """Al acabar el turno: lo que ha dejado, para verlo. Si hizo un documento y su PDF, basta con el documento."""
    with CERROJO:
        suyos = [Path(r) for r in _DEJADOS.pop(turno, {})]
        suyos = [r for r in suyos if r.suffix.lower() != ".pdf" or not any(o.stem == r.stem and o != r for o in suyos)][-POR_TURNO:]
        if not suyos:
            return []
        todos, out = _todos(), []
        for ruta in suyos:
            cual = "d_" + hashlib.sha1(f"{chat}|{ruta}".encode("utf-8")).hexdigest()[:12]
            raiz = edita._revision(ruta.stem)[0]
            for k, v in todos.items():            # la revision de antes, en este chat, deja sitio a esta
                otra = Path(v["ruta"])
                if v.get("chat") == chat and k != cual and otra.parent == ruta.parent and otra.suffix == ruta.suffix and edita._revision(otra.stem)[0] == raiz and raiz != ruta.stem:
                    v["cerrado"] = True
            todos.pop(cual, None)
            todos[cual] = {"chat": chat, "ruta": str(ruta), "t": round(time.time())}
            out.append({"id": cual, "nombre": ruta.name, "clase": CLASES[ruta.suffix.lower()]})
        try:
            lugar.guarda(lugar.PAPELES, dict(list(todos.items())[-GUARDA:]))
        except OSError:
            return []                             # sin sitio en el disco no hay clave que valga: el archivo esta, y LIV ya ha dicho donde
    return out


def _sello(real: Path) -> str:
    e = real.stat()
    return f"{e.st_mtime_ns:x}-{e.st_size:x}"


def _vista(cual: str, real: Path) -> Path:
    return real if real.suffix.lower() == ".pdf" else lugar.PAPEL / f"{cual}-{_sello(real)}.pdf"


def lee(cual: str) -> dict:
    """Como esta ahora, sin hacer nada: si sigue, si ha cambiado y si su vista ya esta hecha."""
    x = _uno(cual)
    if x.get("cerrado"):
        return {"id": cual, "cerrado": True}
    real = _real(x)
    return {"id": cual, "nombre": real.name, "coteja": coteja.mira(real), "cuenta": cuenta_obra.estado(real), "clase": CLASES[real.suffix.lower()], "carpeta": real.parent.name, "sello": _sello(real),
            "lista": _vista(cual, real).is_file(), "abierto": edita._abierto(real)}


def _prepara(cual: str) -> Path:
    real = _real(_uno(cual))
    vista = _vista(cual, real)
    if vista.is_file():
        return vista
    with _HACE:
        vista = _vista(cual, real)
        if vista.is_file():                       # la ha hecho otro mientras se esperaba
            return vista
        archivos.baja(real)
        with tempfile.TemporaryDirectory(prefix="liv-vista-", ignore_cleanup_errors=True) as carpeta:
            datos = edita._a_pdf(real, Path(carpeta)).read_bytes()
        if not datos.startswith(b"%PDF"):
            raise Fallo("No he podido preparar la vista.", "PAPEL_VISTA", 502)
        lugar.PAPEL.mkdir(parents=True, exist_ok=True)
        for vieja in lugar.PAPEL.glob(f"{cual}-*.pdf"):
            _fuera(vieja)
        lugar.pon(vista, datos)
        for vieja in sorted(lugar.PAPEL.glob("d_*.pdf"), key=lambda r: r.stat().st_mtime, reverse=True)[VISTAS:]:
            _fuera(vieja)
    return vista


def _fuera(ruta: Path) -> None:
    try:
        ruta.unlink()
    except OSError:
        pass                                      # la esta leyendo alguien: se quitara otra vez


def mira(cual: str) -> dict:
    """La vista, hecha si hace falta, y cuantas paginas tiene."""
    ahora = lee(cual)
    if ahora.get("cerrado"):
        return ahora
    vista = _prepara(cual)
    return {**ahora, "lista": True, "paginas": miniatura.saca(vista, 1)[1]}


def imagen(cual: str, pagina) -> bytes:
    n = pagina if isinstance(pagina, int) and not isinstance(pagina, bool) and pagina > 0 else 1
    return miniatura.saca(_prepara(cual), n)[0]


def _cierra(cual: str) -> None:
    with CERROJO:
        todos = _todos()
        if cual in todos:
            todos[cual]["cerrado"] = True
            lugar.guarda(lugar.PAPELES, todos)


def a_pdf(cual: str, al_tocar=None) -> dict:
    """El clic de «Guardar en PDF»: al lado del documento, y abierto para verlo."""
    real = _real(_uno(cual))
    if real.suffix.lower() == ".pdf":
        raise Fallo("Ya es un PDF.", "PAPEL_YA_PDF", 409)
    hecho = edita.hace_pdf(real, al_tocar, _prepara(cual).read_bytes())
    pc._lanza(str(hecho), hecho.name)
    return {**lee(cual), "dice": f"Guardado como «{hecho.name}», en la misma carpeta. Te lo abro."}


def desde_ventana(dato: dict, al_tocar=None) -> dict:
    """Los botones de su tarjeta."""
    cual, hace = str(dato.get("id") or ""), dato.get("hace")
    if hace == "lee":
        return lee(cual)
    if hace == "mira":
        return mira(cual)
    if hace == "pdf":
        return a_pdf(cual, al_tocar)
    if hace in ("abre", "carpeta"):
        real = _real(_uno(cual))
        pc._lanza(str(real if hace == "abre" else real.parent), real.name if hace == "abre" else "la carpeta")
        return {**lee(cual), "dice": ""}
    if hace == "bien":                            # un dato marcado que si es de este documento, o que va siempre igual
        coteja.bien(_real(_uno(cual)), dato.get("dato"), dato.get("siempre") is True)
        return lee(cual)
    if hace == "no_cobra":                        # ese estado de pago al final no se cobra
        cuenta_obra.quita_de_ruta(_real(_uno(cual)))
        return lee(cual)
    if hace == "cierra":
        _uno(cual)
        _cierra(cual)
        return {"id": cual, "cerrado": True}
    raise Fallo("Con un documento no se puede hacer eso.", "PAPEL_HACE", 400)


def borra_chat(chat: str) -> None:
    """Se borra el chat: se olvidan sus tarjetas y sus vistas. Los documentos se quedan donde estan."""
    with CERROJO:
        todos = _todos()
        suyos = [k for k, v in todos.items() if v.get("chat") == chat]
        if suyos:
            lugar.guarda(lugar.PAPELES, {k: v for k, v in todos.items() if k not in suyos})
    for k in suyos:
        for vista in lugar.PAPEL.glob(f"{k}-*.pdf"):
            _fuera(vista)
