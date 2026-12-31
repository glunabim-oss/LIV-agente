"""El informe de un chat de «Trabajar»: un borrador que se ve y se corrige en la ventana, y sale en Word y en PDF.

Tres reglas. Lo que falta por saber va marcado en el propio texto, `[[asi]]`: la lista de lo que hay que confirmar sale de
ahi y no puede decir otra cosa que el informe. Los antecedentes son los archivos que LIV ha leido en ese chat, no los que
diga que ha usado. Y lo que la persona corrige en Word no se pierde: si su Word ha cambiado, antes de tocar el borrador se
trae.

Un chat, un informe: un JSON con el texto en Markdown sencillo, sus versiones de antes y donde estan su Word y su PDF. El
Word y el PDF van a Documentos, LIV, Informes, y nunca encima de otro.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

from . import archivos, edita, figuras, hilo, hoja, lugar, pc, redacta, trabajos, word_a_texto
from .cirugia import Paquete
from .errores import Fallo

LARGO = 200_000            # letras de un informe
ANTES = 12                 # versiones a las que se puede volver
LEIDOS = 40
DONDE = "Documentos, LIV, Informes"
MARCA = re.compile(r"\[\[([^\[\]|#\n]{1,80})\]\]")
_MARCA = re.compile(r"\[\[([^\[\]\n]*)\]\]")
EN_WORD = re.compile(r"\[Por confirmar: ([^\[\]\n]+)\]")
CERROJO = threading.RLock()
_SUELTOS: list[str] = []   # lo leido hablando con ella, por si de ahi sale un informe
PIDE = re.compile(r"(?i)\b(?:redact|prepar|escrib|elabor|gener|haz|hac|hag|arma|confeccion)\w*\b[^.\n]{0,60}?\b(?:informes?|memorias? (?:tecnica|de calculo|descriptiva)|reportes?)\b")


def pide(dicho: str) -> bool:
    """Si lo que se pide es redactar un informe."""
    return bool(PIDE.search(str(dicho or "").translate(str.maketrans("áéíóúÁÉÍÓÚ", "aeiouAEIOU"))))


# ───── En el disco ─────

def _hoja(chat: str) -> Path:
    if not hoja.ES.fullmatch(str(chat or "")):
        raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
    return lugar.INFORMES / f"{chat}.json"


def _lee(chat: str) -> dict:
    try:
        d = json.loads(lugar.insiste(lambda: _hoja(chat).read_text(encoding="utf-8")))
        if not isinstance(d, dict):
            raise ValueError("no es un informe")
        return d
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise Fallo("El borrador de este informe está dañado en el disco y no lo puedo leer. No escribo encima.", "INFORME_ILEGIBLE", 500) from exc


def guarda_hoja(chat: str, d: dict) -> None:
    try:
        lugar.guarda(_hoja(chat), d)
    except OSError:
        raise Fallo("No he podido guardar el informe en el disco.", "INFORME_DISCO", 500) from None


def borra(chat: str) -> None:
    """Se borra su chat. El Word y el PDF que se hayan hecho se quedan donde estan."""
    lugar.insiste(lambda: _hoja(chat).unlink(missing_ok=True))
    figuras.borra(chat)


def leido(ruta) -> None:
    """LIV acaba de leer un archivo: queda como antecedente del chat donde esta. No falla nunca."""
    ruta, chat = str(ruta), hilo.en()
    try:
        if not chat:
            _SUELTOS[:] = [*[r for r in _SUELTOS if r != ruta], ruta][-LEIDOS:]
            return
        with CERROJO:
            d = _lee(chat)
            if ruta not in d.get("leidos", []):
                d["leidos"] = [*d.get("leidos", []), ruta][-LEIDOS:]
                guarda_hoja(chat, d)
    except Fallo:
        pass


def de_chat(chat: str) -> list[tuple[str, bool]]:
    """Los de ese chat por su nombre: los que se hicieron en el (True) y los que se leyeron, el ultimo primero."""
    try:
        d = _lee(chat)
    except Fallo:
        return []
    nombre = lambda r: re.split(r"[\\/]", str(r))[-1]                                                     # noqa: E731
    return [(nombre(d[k]["ruta"]), True) for k in ("word", "pdf") if (d.get(k) or {}).get("ruta")] + [(nombre(r), False) for r in reversed(d.get("leidos", []))]


def hereda() -> None:
    """Lo que se hablaba con ella acaba de pasar a su chat: lo que leyo antes es de este trabajo."""
    sueltos, _SUELTOS[:] = list(_SUELTOS), []
    for ruta in sueltos:
        leido(ruta)
    figuras.hereda(hilo.en())


# ───── El texto ─────

def _limpia(texto) -> str:
    """Lo que se ve igual en la ventana y en Word. Fuera lo que uno de los dos no sabria pintar."""
    texto = str(texto or "").replace("\r\n", "\n").replace("\r", "\n")
    if len(texto) > LARGO:
        raise Fallo("Es demasiado largo para un informe. Pártelo en dos.", "INFORME_LARGO", 413)
    texto = _MARCA.sub(lambda m: f"[[{_etiqueta(m[1])}]]" if _etiqueta(m[1]) else "", texto)
    texto = "\n".join(linea if figuras.FIGURA.match(linea) else figuras.IMAGEN.sub(r"\1", linea) for linea in texto.split("\n"))
    texto = re.sub(r"(?m)^[ \t]*(?:```.*|-{3,}|\*{3,}|_{3,})[ \t]*$\n?", "", texto)
    return re.sub(r"(?<![\w*])\*(?![\s*])([^*\n]+?)(?<![\s*])\*(?![\w*])", r"\1", texto).strip()


def _etiqueta(dicho) -> str:
    return " ".join(re.sub(r"[|#\[\]]", " ", str(dicho or "")).split())[:80].strip()


def _renglon(dicho, tope: int) -> str:
    return " ".join(_limpia(figuras.IMAGEN.sub(r"\1", str(dicho or ""))).split())[:tope].strip()


def pendientes(d: dict) -> list[str]:
    return list(dict.fromkeys(m.strip() for m in MARCA.findall(f"{d.get('resumen', '')}\n{d.get('texto', '')}")))


def _nueva(d: dict, **lo) -> None:
    """Otra version del borrador; la de antes se guarda para poder volver."""
    if d.get("texto"):
        d["antes"] = [*d.get("antes", []), {k: d.get(k, "") for k in ("titulo", "resumen", "proyecto", "texto")}][-ANTES:]
    d.update(lo, version=int(d.get("version") or 0) + 1, cuando=int(time.time()))


def con_informe(chat: str) -> dict:
    d = _lee(chat)
    if not d.get("texto"):
        raise Fallo("En este chat todavía no hay ningún informe.", "INFORME_NADA", 404)
    return d


# ───── Su Word ─────

def _huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def como_word(d: dict) -> str:
    """Como esta el ultimo Word: "" (no hay), falta, igual que lo dejo LIV, tuyo si la persona lo ha cambiado, o desconocido si
    no se deja leer: entonces no se hace nada que dependa de lo que lleve dentro."""
    w = d.get("word") or {}
    if not w:
        return ""
    try:
        ruta = Path(w["ruta"])
        s = ruta.stat()
        if [s.st_size, s.st_mtime_ns] == w.get("sello"):
            return "igual"
        return "igual" if _huella(ruta.read_bytes()) == w["huella"] else "tuyo"
    except FileNotFoundError:
        return "falta"
    except OSError:
        return "desconocido"                      # otro programa lo tiene cogido


def se_sabe(d: dict) -> str:
    """Como esta su Word, para hacer algo que depende de ello. Si no se sabe, no se hace."""
    como = como_word(d)
    if como == "desconocido":
        raise Fallo("No puedo leer el Word de este informe: otro programa lo tiene cogido, y no sé si lo has cambiado. Ciérralo, o espera a que OneDrive "
                    "acabe, y vuelve a probar.", "INFORME_WORD_NO_SE", 409)
    return como


def _apunta_word(d: dict, ruta: Path, rev: int) -> None:
    s = ruta.stat()
    d["word"] = {"ruta": str(ruta), "huella": _huella(ruta.read_bytes()), "sello": [s.st_size, s.st_mtime_ns], "version": d["version"], "rev": rev, "titulo": d["titulo"]}


def esta_al_dia(d: dict) -> bool:
    """Si el ultimo Word es de esta version del borrador, con lo que la persona le haya cambiado."""
    w, a = d.get("word") or {}, d.get("archivado") or {}
    if not w or w.get("version") != d["version"] or w.get("rev", 0) < d.get("minimo", 0) or como_word(d) == "falta":
        return False
    # Una revision archivada esta cerrada: lo que se le cambio despues en Word, ya traido al borrador, va en otra.
    return a.get("rev") != f"R{w['rev']:02d}" or w["huella"] in (a.get("huella"), a.get("base"))


def rev(d: dict) -> str:
    w = d.get("word") or {}
    return f"R{(w['rev'] if esta_al_dia(d) else max(w.get('rev', 0) + 1, d.get('minimo', 0))):02d}"


def huella_word(d: dict) -> str:
    """La de su Word tal como esta ahora, con lo que la persona le haya cambiado."""
    if se_sabe(d) == "igual":
        return d["word"]["huella"]
    try:
        return _huella(Path(d["word"]["ruta"]).read_bytes())
    except FileNotFoundError:
        raise
    except OSError:
        raise Fallo("No puedo leer el Word de este informe: otro programa lo tiene cogido. Ciérralo y vuelve a probar.", "INFORME_WORD_NO_SE", 409) from None


def nombre_de(d: dict) -> str:
    """Como se llaman sus archivos, sin la revision."""
    w = d.get("word") or {}
    hecho = re.sub(r" - R\d{2,}(?: \(\d+\))?$", "", Path(w["ruta"]).stem) if w and w.get("titulo") == d["titulo"] else ""
    return hecho or archivos.limpio(d["titulo"][:70], "Informe")


def pdf_vigente(d: dict) -> Path | None:
    """El ultimo PDF, si sigue siendo el de este borrador y de este Word."""
    p = d.get("pdf") or {}
    try:
        ruta = Path(p["ruta"])
        return ruta if p.get("version") == d["version"] and esta_al_dia(d) and p["de"] == huella_word(d) and _huella(ruta.read_bytes()) == p["huella"] else None
    except (KeyError, OSError, Fallo):
        return None


def _sin_perder(d: dict) -> None:
    if se_sabe(d) == "tuyo":
        raise Fallo("La persona ha cambiado el Word de este informe y eso no está en el borrador. Tráelo antes con que=trae_word y sigue desde ahí.",
                    "INFORME_WORD_SUYO", 409)


def _fotos(chat: str, d: dict) -> dict:
    """Las figuras que usa el texto, para el Word. La que ya no esta en el disco falta, y ahi se dice."""
    sale = {}
    for n in figuras.usadas(d["texto"]):
        try:
            f = d["figuras"][str(n)]
            sale[n] = (figuras.saca(chat, d, n)[0], f["clase"], f["ancho"], f["alto"])
        except (Fallo, KeyError):
            continue
    return sale


def membrete_de(chat: str, d: dict) -> dict | None:
    """El de la empresa de su proyecto. Sin empresas puestas, o si no va de un proyecto apuntado, el logo de GELA, como siempre. Ninguno si el proyecto
    no se sabe de quien es: mejor sin logo que con el de otra."""
    from . import membrete
    suya, como = membrete.cual(d.get("proyecto"), chat=chat)
    if como == "sin_proyecto" and d.get("proyecto"):
        suya, como = membrete.cual(chat=chat)
    return membrete.de(suya) if suya else None if como == "sin_empresa" else membrete.casa()


def _al_dia_el_membrete(chat: str, d: dict) -> str:
    """Si la persona ha cambiado el logo o los textos desde que se hizo el Word, sale otro con los de ahora. Lo archivado y lo que ella haya
    tocado en Word no se rehace. Devuelve lo que haya que decir."""
    from . import membrete
    w = d.get("word") or {}
    if "membrete" not in w or not d.get("logo", True) or not esta_al_dia(d) or (d.get("archivado") or {}).get("rev") == f"R{w['rev']:02d}" \
            or w["membrete"] == membrete.sello(membrete_de(chat, d)):
        return ""
    if como_word(d) != "igual":
        return " El membrete ha cambiado desde que se hizo; como has cambiado el Word, lo dejo como lo tienes."
    d["version"] += 1
    return ""


def _haz_word(chat: str, d: dict) -> Path:
    """El Word de esta version. Si ya esta hecho, ese mismo, con lo que la persona le haya puesto."""
    if esta_al_dia(d):
        return Path(d["word"]["ruta"])
    cual = rev(d)
    marca = lambda t: MARCA.sub(lambda m: f"{redacta.ABRE}[Por confirmar: {m[1].strip()}]{redacta.CIERRA}", t)      # noqa: E731
    from . import membrete
    suyo = membrete_de(chat, d) if d.get("logo", True) else None
    datos = redacta.informe(marca(d["texto"]), d["titulo"], marca(d.get("resumen", "")),
                            " / ".join(x for x in (d.get("proyecto"), cual, "Borrador" if pendientes(d) else "") if x), bool(suyo) and not suyo["id"], _fotos(chat, d))
    if suyo and suyo["id"] and not membrete.vacio(suyo):
        datos = edita.edita_word.edita(Paquete(datos, "Word"), [{"que": "membrete", "membrete": suyo, "raya": False}])[0]
    ruta = Path(archivos.nuevo("Informes", f"{d['titulo'][:70]} - {cual}", ".docx", datos))
    _apunta_word(d, ruta, int(cual[1:]))
    d["word"]["membrete"] = membrete.sello(membrete_de(chat, d))
    return ruta


def _trae(chat: str, d: dict) -> str:
    """Lo que la persona ha corregido en Word, al borrador."""
    if se_sabe(d) != "tuyo":
        raise Fallo("El Word de este informe no tiene cambios que traer.", "INFORME_WORD_IGUAL", 409)
    ruta = Path(d["word"]["ruta"])
    hay = word_a_texto.lee(ruta)
    if not hay["texto"].strip():
        raise Fallo("Ese Word está vacío. No toco el borrador.", "INFORME_VACIO", 409)
    vuelve = lambda t: _limpia(EN_WORD.sub(r"[[\1]]", t))        # noqa: E731

    def de_word(origen):
        """Una imagen del Word: la nuestra si no la ha tocado; si no, una nueva."""
        datos, nombre = hay["fotos"][int(origen.removeprefix("word:"))]
        n = nombre.removeprefix("fig:")
        suya = d.get("figuras", {}).get(n)
        if suya and _huella(datos) == suya["huella"]:
            return datos, suya["nombre"]
        return datos, "puesta en Word"
    texto, malas = figuras.coloca(chat, d, EN_WORD.sub(r"[[\1]]", hay["texto"]), de_word)
    if malas:
        hay["fuera"].append("imágenes de un tipo que no sé llevar")
    _nueva(d, texto=_limpia(texto), titulo=_renglon(hay["titulo"], 120) or d["titulo"], resumen=" ".join(vuelve(hay["resumen"]).split())[:400])
    _apunta_word(d, ruta, d["word"]["rev"])
    return ("He traído al borrador lo que cambiaste en Word." + (f" En el Word hay {' y '.join(hay['fuera'])} que el borrador no puede llevar: siguen en ese "
            "archivo, pero si cambio el borrador, el Word siguiente saldrá sin ello." if hay["fuera"] else ""))


# ───── El PDF ─────

def que_falta(d: dict) -> list[str]:
    """Lo que sigue sin confirmar en lo que va a salir: si la persona lo ha puesto a mano en Word, ya no falta."""
    if esta_al_dia(d) and como_word(d) == "tuyo":
        return list(dict.fromkeys(EN_WORD.findall(word_a_texto.lee(Path(d["word"]["ruta"]))["texto"])))
    return pendientes(d)


def exporta(chat: str, que: str, aunque: bool = False, al_tocar=None) -> dict:
    """El Word o el PDF de lo que hay. El PDF sale del Word, asi que lleva lo que la persona haya corregido y guardado en el."""
    with CERROJO:
        d = con_informe(chat)
        if que == "pdf":
            se_sabe(d)                           # el PDF sale de ese Word
        if que == "pdf" and not aunque and (faltan := que_falta(d)):
            return {"faltan": faltan, "ruta": ""}
        aparte = _al_dia_el_membrete(chat, d)
        a = d.get("archivado") or {}
        if que == "pdf" and como_word(d) == "tuyo" and a.get("rev") == rev(d) and huella_word(d) != a.get("huella"):
            raise Fallo(f"El {a['rev']} ya está archivado y después has cambiado el Word. Pulsa «Traer mis cambios de Word» y sale como el siguiente.",
                        "INFORME_ARCHIVADO", 409)
        if que == "pdf" and (hecho := pdf_vigente(d)):
            return {"ruta": str(hecho), "dice": f"El PDF está en {DONDE}: «{hecho.name}»." + aparte}
        ruta = _haz_word(chat, d)
        guarda_hoja(chat, d)
        version, de = d["version"], huella_word(d) if que == "pdf" else ""
    if al_tocar:
        al_tocar(ruta, "escrito")
    if que == "word":
        return {"ruta": str(ruta), "dice": f"El Word está en {DONDE}: «{ruta.name}»." + aparte}
    abierto = edita._abierto(ruta)
    pdf = edita.hace_pdf(ruta, al_tocar)
    with CERROJO:
        d = _lee(chat)
        d["pdf"] = {"ruta": str(pdf), "version": version, "cuando": int(time.time()), "de": de, "huella": _huella(pdf.read_bytes())}
        guarda_hoja(chat, d)
    return {"ruta": str(pdf), "dice": f"El PDF está en {DONDE}: «{pdf.name}»."
            + (" Tienes el Word abierto: si has cambiado algo y no lo has guardado, eso no ha salido." if abierto else "") + aparte}


# ───── Lo que hace la persona en la ventana ─────

def confirma(chat: str, marca, valor) -> str:
    """El dato que faltaba, puesto en todos los sitios donde se esperaba. No pasa por Claude."""
    marca, valor = _etiqueta(marca), " ".join(str(valor or "").replace("[[", "[").replace("]]", "]").split())[:300]
    if not valor:
        raise Fallo("Escribe el dato.", "INFORME_SIN_DATO", 400)
    if marca.startswith(figuras.FALTA):
        raise Fallo("Ahí va una imagen: elígela.", "INFORME_IMAGEN", 400)
    with CERROJO:
        d = con_informe(chat)
        _para_ella(d)
        if marca not in pendientes(d):
            raise Fallo("Ese dato ya no está pendiente.", "INFORME_CONFIRMADO", 409)

        def pon(texto: str) -> str:
            return "\n".join(MARCA.sub(lambda m: (valor.replace("|", "\\|") if linea.lstrip().startswith("|") else valor) if m[1].strip() == marca else m[0], linea)
                             for linea in texto.split("\n"))
        _nueva(d, texto=pon(d["texto"]), resumen=pon(d.get("resumen", "")))
        d["suyo"] = [*d.get("suyo", []), f"«{marca}» = «{valor}»"][-20:]
        guarda_hoja(chat, d)
    return ""


def pon_imagen(chat: str, marca, datos: bytes, nombre: str = "") -> dict:
    """La imagen que la persona ha elegido para un hueco. Con su pie, que es lo que decia el hueco."""
    marca = _etiqueta(marca)
    with CERROJO:
        d = con_informe(chat)
        _para_ella(d)
        if not marca.startswith(figuras.FALTA) or marca not in pendientes(d):
            raise Fallo("Ese hueco ya no está en el informe.", "INFORME_CONFIRMADO", 409)
        try:
            n = figuras.guarda(chat, d, datos, nombre or "elegida en la ventana")
        except Fallo as fallo:
            raise Fallo(f"No he podido poner esa imagen: {fallo}.", fallo.code, fallo.status) from fallo
        dicho = marca.removeprefix(figuras.FALTA)
        texto = MARCA.sub(lambda m: f"![{dicho}](fig:{n})" if m[1].strip() == marca else m[0], d["texto"])
        _nueva(d, texto=_limpia(figuras.aparta(texto)))
        d["suyo"] = [*d.get("suyo", []), f"ha puesto la imagen «{dicho}»"][-20:]
        guarda_hoja(chat, d)
    return {**vista(chat), "dice": ""}


def _quita_imagen(chat: str, d: dict, dato: dict) -> None:
    """Fuera una figura, o el hueco de una que no se va a poner."""
    marca, n, cual = _etiqueta(dato.get("marca")), dato.get("n"), dato.get("cual")
    quedan, fuera, van = [], "", 0                # `cual`: la primera, la segunda... la misma foto puede salir dos veces
    for linea in d["texto"].split("\n"):
        foto = figuras.FIGURA.match(linea)
        van += bool(foto)
        if foto and marca == "" and type(n) is int and int(foto[2]) == n and cual == van:
            fuera = foto[1] or "sin pie"
        elif marca.startswith(figuras.FALTA) and any(m.strip() == marca for m in MARCA.findall(linea)):
            fuera = marca.removeprefix(figuras.FALTA)
            resto = MARCA.sub(lambda m: "" if m[1].strip() == marca else m[0], linea)
            quedan += [resto] if re.search(r"\w", resto) else []
        else:
            quedan.append(linea)
    if not fuera:
        raise Fallo("Esa imagen ya no está en el informe.", "INFORME_CONFIRMADO", 409)
    _nueva(d, texto=_limpia(re.sub(r"\n{3,}", "\n\n", "\n".join(quedan))))
    d["suyo"] = [*d.get("suyo", []), f"ha quitado la imagen «{fuera}»"][-20:]


def foto(chat: str, n) -> tuple[bytes, str]:
    return figuras.saca(chat, con_informe(chat), n)


def _para_ella(d: dict) -> None:
    if se_sabe(d) == "tuyo":
        raise Fallo("Has cambiado el Word de este informe. Pulsa antes «Traer mis cambios de Word»: si no, se quedarían fuera.", "INFORME_WORD_TUYO", 409)


def haz(chat: str, dato: dict, al_tocar=None) -> dict:
    """Un boton de la ventana. Devuelve el informe como queda y lo que haya que decir."""
    que, dice, mas = dato.get("hace"), "", {}
    if que == "confirma":
        confirma(chat, dato.get("marca"), dato.get("valor"))
    elif que in ("word", "pdf"):
        hay = exporta(chat, que, dato.get("aunque") is True, al_tocar)
        if hay["ruta"]:
            pc._lanza(hay["ruta"], Path(hay["ruta"]).name)
            dice = hay["dice"]
        else:
            mas["faltan"] = hay["faltan"]
    elif que in ("trae", "deshaz", "logo", "quita"):
        with CERROJO:
            d = con_informe(chat)
            if que == "trae":
                dice = _trae(chat, d)
                d["suyo"] = [*d.get("suyo", []), "ha corregido el texto en Word"][-20:]
            elif que == "quita":
                _para_ella(d)
                _quita_imagen(chat, d, dato)
            elif que == "logo":
                _para_ella(d)
                if d.get("logo", True) != (dato.get("pon") is not False):
                    _nueva(d, logo=dato.get("pon") is not False)
            else:
                _para_ella(d)
                if not d.get("antes"):
                    raise Fallo("No hay ningún cambio que deshacer.", "INFORME_NADA_ANTES", 409)
                quedan = d["antes"][:-1]
                d.update(d["antes"][-1], version=d["version"] + 1, cuando=int(time.time()), antes=quedan)
                d["suyo"] = [*d.get("suyo", []), "ha deshecho el último cambio"][-20:]
            guarda_hoja(chat, d)
    elif que == "abre":
        d = con_informe(chat)
        leidos, n = d.get("leidos", []), dato.get("n")
        if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(leidos):
            raise Fallo("Ese antecedente ya no está.", "INFORME_ANTECEDENTE", 404)
        real = archivos._dentro(Path(leidos[n]))
        if not real.is_file():
            raise Fallo(f"«{real.name}» ya no está donde estaba.", "INFORME_ANTECEDENTE", 404)
        pc._lanza(str(real), real.name)
    elif que:
        raise Fallo("Eso no se puede hacer con un informe.", "INFORME_QUE", 400)
    return {**vista(chat), **mas, "dice": dice}


def como_archivado(d: dict) -> dict:
    a = d.get("archivado")
    if not a:
        return {}
    try:
        al_dia = a["version"] == d["version"] and (como_word(d) == "falta" or huella_word(d) == a["huella"])
    except (Fallo, OSError):
        al_dia = False
    return {"rev": a["rev"], "nombre": a["nombre"], "donde": a["donde"], "al_dia": al_dia}


def vista(chat: str) -> dict:
    """Lo que pinta la ventana. Los archivos van por su numero y su nombre, nunca por su ruta."""
    try:
        d = _lee(chat) if chat else {}
    except Fallo as fallo:
        return {"hay": False, "mal": str(fallo)}
    if not d.get("texto"):
        return {"hay": False}
    pdf = d.get("pdf") or {}
    return {"hay": True, "membrete": _membrete_visto(chat, d), "version": d["version"], "titulo": d["titulo"], "resumen": d.get("resumen", ""), "proyecto": d.get("proyecto", ""), "rev": rev(d),
            "logo": d.get("logo", True), "texto": d["texto"], "figuras": {n: [f["ancho"], f["alto"]] for n, f in d.get("figuras", {}).items()}, "pendientes": pendientes(d), "deshacer": bool(d.get("antes")),
            "antecedentes": [{"n": i, "nombre": re.split(r"[\\/]", r)[-1]} for i, r in enumerate(d.get("leidos", []))],
            "word": {"como": como_word(d), "al_dia": esta_al_dia(d)}, "archivado": como_archivado(d),
            "pdf": Path(pdf["ruta"]).name if pdf.get("version") == d["version"] and Path(pdf["ruta"]).is_file() else ""}


def _membrete_visto(chat: str, d: dict) -> dict:
    m = membrete_de(chat, d)
    if m is None:
        return {"falta": True, "id": "", "nombre": "", "logo": "", "casa": False, "cabecera": "", "pie": ""}
    huella = m["logo"]["huella"] if m["logo"] else ""
    return {"falta": False, "id": m["id"], "nombre": m["nombre"], "logo": huella[:12], "casa": huella == figuras.logo_de_casa()["huella"], "cabecera": m["cabecera"], "pie": m["pie"]}


def nota(chat: str) -> str:
    """Lo que se le cuenta a Claude al hablar en un chat que lleva un informe."""
    try:
        d = _lee(chat)
    except Fallo:
        return ""
    if not d.get("texto"):
        return ""
    return (f"[Este chat lleva un informe en borrador: «{d['titulo']}». Para cambiarlo usa `informe`: primero que=lee, y luego cambia."
            + (" Desde tu última versión, la persona, en la ventana: " + "; ".join(d["suyo"]) + "." if d.get("suyo") else "") + "]")


# ───── Lo que hace LIV ─────

def _cambios(texto: str, cambios) -> str:
    """Todos o ninguno. Cada trozo tiene que estar una sola vez: si no, no se sabe cual es."""
    if not isinstance(cambios, list) or not cambios:
        raise Fallo("Faltan los cambios: una lista de {busca, pon}.", "INFORME_CAMBIOS", 400)
    for n, c in enumerate(cambios, 1):
        busca, pon = (str(c.get("busca") or ""), str(c.get("pon") or "")) if isinstance(c, dict) else ("", "")
        veces = texto.count(busca) if busca.strip() else 0
        if veces != 1:
            raise Fallo(f"No he cambiado nada. El trozo del cambio {n} " + ("no está tal cual en el borrador: léelo con que=lee." if not veces else
                        f"está {veces} veces: pon más texto alrededor para que solo haya uno."), "INFORME_CAMBIOS", 409)
        texto = texto.replace(busca, pon)
    return texto


def _con_figuras(chat: str, d: dict) -> str:
    """Las que lleva y las que se podrian poner."""
    puestas = [f"fig:{n} ({d['figuras'][str(n)]['nombre']})" for n in figuras.usadas(d["texto"]) if str(n) in d.get("figuras", {})]
    mandadas = figuras.nombres(chat)
    return (" Imágenes puestas: " + "; ".join(puestas) + "." if puestas else "") + (" Mandadas en este chat: " + "; ".join("enviada:" + m for m in mandadas) + "." if mandadas else "")


def _dice(d: dict) -> str:
    faltan, leidos = pendientes(d), [re.split(r"[\\/]", r)[-1] for r in d.get("leidos", [])]
    return (("Por confirmar: " + "; ".join(faltan) + "." if faltan else "No queda nada marcado por confirmar.")
            + (" Antecedentes leídos en este chat: " + "; ".join(leidos) + "." if leidos else " En este chat no has leído ningún archivo."))


def usa(args: dict, al_tocar=None) -> str:
    chat, que = hilo.en(), str(args.get("que") or "")
    if not chat:
        raise Fallo("Un informe va en su propio chat de «Trabajar», y ahora no le he podido hacer uno. Dile que abra «Trabajar» y lo pida allí.", "INFORME_SIN_CHAT", 409)
    if que in ("word", "pdf"):
        hay = exporta(chat, que, args.get("aunque_falten") is True, al_tocar)
        if not hay["ruta"]:
            raise Fallo("No he hecho el PDF: falta por confirmar " + "; ".join(hay["faltan"]) + ". Díselo. Si aun así lo quiere, repítelo con aunque_falten.",
                        "INFORME_FALTAN", 409)
        return hay["dice"]
    with CERROJO:
        d = _lee(chat) if que == "escribe" else con_informe(chat)
        if que == "lee":
            if d.pop("suyo", None):
                guarda_hoja(chat, d)
            return (f"Título: {d['titulo']}\nResumen: {d.get('resumen') or '(sin resumen)'}\nProyecto: {d.get('proyecto') or '(ninguno)'}\n" + _dice(d) + _con_figuras(chat, d)
                    + ("\nOJO: la persona ha cambiado el Word y eso no está aquí. Tráelo con que=trae_word." if como_word(d) == "tuyo"
                       else "\nOJO: no puedo leer su Word, otro programa lo tiene cogido: no sé si lo ha cambiado." if como_word(d) == "desconocido" else "") + f"\n\n{d['texto']}")
        if que == "trae_word":
            dice = _trae(chat, d)
            d.pop("suyo", None)
            guarda_hoja(chat, d)
            return dice + " Léelo con que=lee antes de cambiarlo."
        if que not in ("escribe", "cambia"):
            raise Fallo("`que` es: escribe, cambia, lee, trae_word, word o pdf.", "INFORME_QUE", 400)
        _sin_perder(d)
        malas: list[str] = []
        if que == "escribe":
            texto, malas = figuras.coloca(chat, d, args.get("texto"))
            texto = _limpia(texto)
        elif args.get("cambios") or not any(args.get(k) for k in ("titulo", "resumen", "proyecto")):
            texto, malas = figuras.coloca(chat, d, _cambios(d["texto"], args.get("cambios")))
            texto = _limpia(texto)
        else:
            texto = d["texto"]                    # solo el titulo o la cabecera
        titulo = _renglon(args.get("titulo"), 120) or d.get("titulo", "")
        if not texto or not titulo:
            raise Fallo("A un informe le hacen falta su título y su texto.", "INFORME_VACIO", 400)
        # El titulo ya va arriba: si el texto lo repite, saldria dos veces.
        texto = re.sub(rf"\A#+\s*{re.escape(titulo)}\s*\n+", "", texto, flags=re.I)
        _nueva(d, texto=texto, titulo=titulo, resumen=_renglon(args["resumen"], 400) if args.get("resumen") else d.get("resumen", ""),
               proyecto=_renglon(args["proyecto"], 80) if args.get("proyecto") else d.get("proyecto") or _del_chat(chat))
        d.pop("suyo", None)
        guarda_hoja(chat, d)
    return ("Guardado: la persona tiene el borrador delante, no se lo leas. " + _dice(d)
            + (" NO he podido poner estas imágenes, y su sitio queda por confirmar: " + "; ".join(malas) + "." if malas else ""))


def _del_chat(chat: str) -> str:
    """El proyecto de la carpeta donde esta el chat, si es la de uno."""
    todo = trabajos._todo()
    suya = next((c.get("carpeta") for c in todo["chats"] if c["id"] == chat), "")
    return next((c["nombre"] for c in todo["carpetas"] if c["id"] == suya and c.get("proyecto")), "")


def ve(args: dict) -> str:
    que = {"escribe": "escribir el borrador", "cambia": "cambiar el borrador", "lee": "releer el borrador", "trae_word": "traer lo cambiado en Word",
           "word": "hacer el Word", "pdf": "hacer el PDF", "archiva": "archivar en su proyecto"}.get(str(args.get("que")), "informe")
    return "informe · " + que
