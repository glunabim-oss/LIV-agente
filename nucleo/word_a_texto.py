"""Un Word de vuelta a Markdown sencillo: titulos, listas, negritas y tablas.

Sirve para los informes: la persona corrige en Word y lo suyo vuelve al borrador. Los estilos se miran por su nombre y no
por su clave, que Word traduce al guardar («Heading1» pasa a «Ttulo1»). Las imagenes vuelven como `![Pie](word:1)`, con
sus datos aparte. Lo que un borrador no puede llevar (un dibujo de Word, una nota al pie) no se calla: se dice que esta.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .documentos import CALLA, _abre, _local, _pieza, _rels, _suyos
from .errores import Fallo

CABECERA = re.compile(r"heading ([1-9])$", re.I)
NUMERADA = re.compile(r"^(?:Figura|Fig\.|Ilustraci[oó]n|Imagen)\s*\d+\s*[.:)–-]*\s*", re.I)


def _val(elemento, *camino) -> str:
    """El `val` de un hijo, bajando por esos nombres. Vacio si no esta."""
    for nombre in camino:
        elemento = next((h for h in elemento if _local(h.tag) == nombre), None)
        if elemento is None:
            return ""
    return next((v for k, v in elemento.attrib.items() if _local(k) == "val"), "si")


def _estilos(paquete) -> dict:
    try:
        raiz = ET.fromstring(_pieza(paquete, "word/styles.xml"))
    except KeyError:
        return {}
    return {next((v for k, v in e.attrib.items() if _local(k) == "styleId"), ""): _val(e, "name").lower() for e in raiz if _local(e.tag) == "style"}


def _listas(paquete) -> set:
    """Las listas que van numeradas: (numId, nivel)."""
    try:
        raiz = ET.fromstring(_pieza(paquete, "word/numbering.xml"))
    except KeyError:
        return set()
    de = lambda e, que: next((v for k, v in e.attrib.items() if _local(k) == que), "")      # noqa: E731
    modelos = {de(a, "abstractNumId"): {de(n, "ilvl") for n in a if _local(n.tag) == "lvl" and _val(n, "numFmt") not in ("bullet", "none", "")}
               for a in raiz if _local(a.tag) == "abstractNum"}
    return {(de(n, "numId"), nivel) for n in raiz if _local(n.tag) == "num" for nivel in modelos.get(_val(n, "abstractNumId"), ())}


def _dicho(parrafo, negritas: bool) -> str:
    """Lo escrito en un parrafo, con sus negritas marcadas."""
    trozos: list[list] = []

    def baja(elemento, gorda):
        for hijo in elemento:
            clase = _local(hijo.tag)
            if clase == "r":
                marca = _val(hijo, "rPr", "b")
                baja(hijo, bool(marca) and marca not in ("0", "false"))
            elif clase in ("t", "tab", "br", "cr"):
                texto = hijo.text or "" if clase == "t" else " "
                if trozos and trozos[-1][1] == gorda:
                    trozos[-1][0] += texto
                else:
                    trozos.append([texto, gorda])
            elif clase not in CALLA:
                baja(hijo, gorda)
    baja(parrafo, False)
    out = ""
    for texto, gorda in trozos:
        dentro = texto.strip()
        if gorda and negritas and dentro and "*" not in dentro:
            izq, der = texto[:len(texto) - len(texto.lstrip())], texto[len(texto.rstrip()):]
            out += f"{izq}**{dentro}**{der}"
        else:
            out += texto
    return re.sub(r"[ \t]+", " ", out).strip()


def _vivos(elemento):
    """Lo que se ve de un elemento, a cualquier fondo: ni lo borrado con el control de cambios ni la copia para Word viejos."""
    for hijo in elemento:
        if _local(hijo.tag) not in CALLA:
            yield hijo
            yield from _vivos(hijo)


def lee(ruta: Path) -> dict:
    """{titulo, resumen, texto, fotos, fuera}: `fotos` es numero -> (datos, nombre que lleva dentro del Word), y `fuera`
    dice lo que hay en el Word y no cabe en un borrador."""
    try:
        with _abre(ruta, "Word") as paquete:
            raiz, estilos, numeradas = ET.fromstring(_pieza(paquete, "word/document.xml")), _estilos(paquete), _listas(paquete)
            rels = _rels(paquete, "word/document.xml")
            medios = {rid: _pieza(paquete, donde) for rid, (clase, donde) in rels.items() if clase == "image" and donde in paquete.namelist()}
    except (KeyError, ET.ParseError, zipfile.BadZipFile, OSError) as exc:
        raise Fallo("Ese Word no se deja leer. Si lo tienes abierto, guárdalo y ciérralo.", "LEER_FALLO", 422) from exc
    sale = {"titulo": "", "resumen": "", "texto": "", "fotos": {}, "fuera": []}
    lineas: list[str] = []
    cuentas: dict = {}
    sin_pie: list[int] = []                       # los renglones de las imagenes recien puestas: su pie es el parrafo que sigue

    def no_cabe(que):
        if que not in sale["fuera"]:
            sale["fuera"].append(que)

    def imagenes(p):
        sin_pie.clear()
        vistas = set()                            # un cuadro de texto puede llevar otra imagen dentro: una vez cada una
        for caja in _vivos(p):
            if _local(caja.tag) != "drawing" or id(caja) in vistas:
                continue
            dentro = list(_vivos(caja))
            vistas |= {id(e) for e in dentro}
            nombre = next((e.get("name", "") for e in dentro if _local(e.tag) == "docPr"), "")
            datos = [medios.get(next((v for k, v in e.attrib.items() if k.endswith("}embed")), "")) for e in dentro if _local(e.tag) == "blip"]
            if not datos or None in datos:
                no_cabe("dibujos o imágenes enlazadas")
            if any(_local(e.tag) == "srcRect" and any(v not in ("", "0") for v in e.attrib.values()) for e in dentro):
                no_cabe("recortes de imagen")
            for dato in filter(None, datos):
                n = len(sale["fotos"]) + 1
                sale["fotos"][n] = (dato, nombre)
                lineas.append("")
                sin_pie.append(len(lineas))
                lineas.extend([f"![](word:{n})", ""])

    def recorre(elemento):
        for hijo in elemento:
            clase = _local(hijo.tag)
            if clase == "p":
                parrafo(hijo)
            elif clase == "tbl":
                tabla(hijo)
            elif clase not in CALLA and clase != "sectPr":
                recorre(hijo)

    def parrafo(p):
        estilo = estilos.get(_val(p, "pPr", "pStyle"), "")
        titulo = CABECERA.match(estilo)
        texto = _dicho(p, not titulo and estilo not in ("title", "caption"))
        if texto and estilo == "caption" and sin_pie:
            pie = re.sub(r"[\[\]]", " ", NUMERADA.sub("", texto)).strip()
            for k in sin_pie:
                lineas[k] = lineas[k].replace("![]", f"![{pie}]", 1)
            sin_pie.clear()
            return
        if texto:
            escrito(p, estilo, titulo, texto)
        imagenes(p)

    def escrito(p, estilo, titulo, texto):
        numero, nivel = _val(p, "pPr", "numPr", "numId"), _val(p, "pPr", "numPr", "ilvl") or "0"
        if estilo in ("title", "subtitle") and not sale["titulo" if estilo == "title" else "resumen"]:
            sale["titulo" if estilo == "title" else "resumen"] = texto
        elif titulo:
            lineas.extend(["", "#" * min(3, int(titulo[1])) + " " + texto, ""])
        elif numero and numero != "0":
            sangria = "   " * min(2, int(nivel) if nivel.isdigit() else 0)
            if (numero, nivel) in numeradas:
                # Un renglon numerado pegado a otro es de la misma lista, aunque quien lo guardo le haya puesto otra.
                previo = re.match(rf"{sangria}(\d+)\. ", lineas[-1]) if lineas else None
                cuentas[numero, nivel] = max(cuentas.get((numero, nivel), 0), int(previo[1]) if previo else 0) + 1
                lineas.append(f"{sangria}{cuentas[numero, nivel]}. {texto}")
            else:
                lineas.append(f"{sangria}- {texto}")
        else:
            lineas.extend(["", texto, ""])

    def tabla(t):
        if any(_local(e.tag) == "blip" for e in _vivos(t)):
            no_cabe("imágenes dentro de una tabla")
        filas = [[" ".join(_dicho(p, False) for p in celda.iter() if _local(p.tag) == "p").strip().replace("|", "\\|") for celda in _suyos(fila, "tc")]
                 for fila in _suyos(t, "tr")]
        filas = [f for f in filas if f]
        if filas:
            ancho = max(map(len, filas))
            filas = [f + [""] * (ancho - len(f)) for f in filas]
            lineas.extend(["", "| " + " | ".join(filas[0]) + " |", "|" + " --- |" * ancho, *("| " + " | ".join(f) + " |" for f in filas[1:]), ""])

    cuerpo = next((h for h in raiz if _local(h.tag) == "body"), raiz)
    recorre(cuerpo)
    sale["texto"] = re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()
    clases = {_local(e.tag) for e in cuerpo.iter()}
    if any(_local(e.tag) in ("pict", "object") for e in _vivos(cuerpo)):
        no_cabe("dibujos o imágenes enlazadas")
    if clases & {"footnoteReference", "endnoteReference"}:
        sale["fuera"].append("notas al pie")
    return sale
