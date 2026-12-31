"""Lo que no tiene orden propia: ver por dentro un Word o un Excel, y cambiar un trozo de su XML.

Es la salida para lo raro (una forma, una marca de agua, un estilo). Se cambia un trozo exacto de una pieza conocida, no entra
nada que traiga cosas de fuera ni que lance nada, y el archivo solo se guarda si el Word o el Excel de verdad lo abre.
"""
from __future__ import annotations

import re
from xml.parsers import expat

from . import redacta
from .cirugia import Paquete, Pieza
from .errores import Fallo

ENSENA = 9000                      # letras de una pieza de una vez
CABE = 120_000                     # y lo que se puede poner
PIEZAS = re.compile(r"(?:word|xl)/(?:[\w-]+/)?[\w.-]+\.xml", re.I)
CERRADAS = re.compile(r"/(?:externalLinks|activeX|ctrlProps|embeddings|webExtensions|queryTables|customXml|persons)/|/(?:connections|vba\w*|externalLink\w*)\.xml$", re.I)
# Lo que trae algo de otro sitio o lanza algo: se puede quedar lo que hubiera, pero no entra nada nuevo.
NUNCA = {"altChunk", "OLEObject", "oleObject", "object", "control", "attachedTemplate", "mailMerge", "ddeLink", "oleLink", "externalReference", "externalReferences", "subDoc",
         "webPublishItem", "saveThroughXslt", "script", "customXml", "dataBinding", "movie", "videoFile", "audioFile", "fileRecoveryPr", "documentProtection", "sheetProtection",
         "workbookProtection", "permStart", "imagedata"}
CAMPOS = re.compile(r"\b(INCLUDE\w*|IMPORT|DDE\w*|LINK|QUOTE|AUTOTEXT\w*|DATABASE|MACROBUTTON|EMBED|CONTROL|RD|ASK|FILLIN|MERGEFIELD|NEXTIF|SKIPIF|HTMLACTIVEX|GOTOBUTTON|PRINT|ADVANCE|SET)\b", re.I)
DE_CUENTAS = ("f", "formula", "formula1", "formula2", "definedName", "calculatedColumnFormula", "totalsRowFormula")
CON_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _parte(paquete: Paquete, dicha) -> str:
    parte = str(dicha or "").strip().lstrip("/")
    if not PIEZAS.fullmatch(parte) or CERRADAS.search("/" + parte) or not paquete.hay(parte):
        raise Fallo("Esa pieza no existe o no se toca. Míralas con leer_archivo y `por_dentro`: «piezas».", "FONDO_PARTE", 404)
    return parte


def piezas(paquete: Paquete) -> list[str]:
    todas = dict.fromkeys([*paquete.nombres, *paquete.nuevas])
    return [n for n in todas if PIEZAS.fullmatch(n) and not CERRADAS.search("/" + n) and paquete.hay(n)]


def ve(paquete: Paquete, cual, busca="") -> str:
    """La lista de piezas, o un trozo de una: alrededor de lo que se busca, o el principio."""
    if str(cual or "").strip().lower() in ("", "piezas"):
        return "Piezas que se pueden mirar y cambiar:\n" + "\n".join(f"- {n} ({len(paquete.lee(n)):,} letras)".replace(",", ".") for n in piezas(paquete))
    parte = _parte(paquete, cual)
    crudo, busca = paquete.lee(parte).decode("utf-8", "replace"), str(busca or "")
    if not busca:
        return f"[{parte}, {len(crudo)} letras]\n{crudo[:ENSENA]}" + ("\n[Sigue: di en `busca` qué trozo quieres ver.]" if len(crudo) > ENSENA else "")
    sitios = [m.start() for m in re.finditer(re.escape(busca), crudo)]
    if not sitios:
        raise Fallo(f"En {parte} no sale «{busca[:80]}». Ojo: un texto puede estar partido en varios trozos.", "FONDO_NADA", 404)
    desde = max(0, sitios[0] - ENSENA // 3)
    return f"[{parte}, {len(crudo)} letras; sale {len(sitios)} {'vez' if len(sitios) == 1 else 'veces'}. Trozo desde la {desde}]\n{crudo[desde:desde + ENSENA]}"


def _repasa(crudo: bytes, parte: str) -> dict:
    """Lo que lleva una pieza, contado: para ver que lo nuevo no trae nada que no deba."""
    lleva = {"nombres": {}, "ids": set(), "cuentas": [], "raiz": ""}
    campos, pila = [], []
    lector = expat.ParserCreate(namespace_separator="|")      # un prefijo sin declarar es un error, como en Word

    def abre(nombre, attrs):
        solo = nombre.rpartition("|")[2]
        lleva["raiz"] = lleva["raiz"] or nombre
        lleva["nombres"][solo] = lleva["nombres"].get(solo, 0) + 1
        lleva["ids"] |= {v for k, v in attrs.items() if k.startswith(CON_R + "|")}
        if solo == "fldSimple":
            campos.extend(v + "\n" for k, v in attrs.items() if k.rpartition("|")[2] == "instr")
        pila.append([solo, ""])

    def dice(texto):
        if pila:
            pila[-1][1] += texto

    def cierra(_nombre):
        solo, texto = pila.pop()
        if solo in ("instrText", "delInstrText"):
            campos.append(texto)                  # sin separar: un campo puede venir partido en varios trozos
        elif solo in DE_CUENTAS and texto.strip():
            lleva["cuentas"].append(texto.strip())
        elif solo == "p":
            campos.append("\n")
    lector.StartElementHandler, lector.CharacterDataHandler, lector.EndElementHandler = abre, dice, cierra
    try:
        lector.Parse(crudo, True)
    except expat.ExpatError as exc:
        raise Fallo(f"Con ese cambio {parte} deja de ser un XML bien escrito ({exc}). No he guardado nada.", "FONDO_XML", 422) from exc
    lleva["campos"] = "".join(campos)
    return lleva


def cambia(paquete: Paquete, c: dict) -> str:
    """Un trozo exacto de una pieza por otro."""
    parte = _parte(paquete, c.get("parte"))
    busca, pon = str(c.get("busca") or ""), str(c.get("pon") or "")
    if not busca.strip() or len(pon) > CABE:
        raise Fallo("Hace falta el trozo exacto de XML en `busca`, y lo que va en su lugar en `pon`.", "EDITA_TEXTO", 400)
    crudo = paquete.lee(parte)
    if b"<!DOCTYPE" in pon.encode() or b"<!ENTITY" in pon.encode():
        raise Fallo("Eso no puede ir en un documento.", "FONDO_NUNCA", 422)
    if re.search(rb"<(\w+:)?(sheetProtection|workbookProtection|documentProtection)\b", crudo):
        raise Fallo("Está protegido: quita la protección en Word o en Excel (Revisar) y lo hago.", "EDITA_PROTEGIDO", 409)
    veces = crudo.count(busca.encode())
    if veces != 1:
        raise Fallo(f"Ese trozo sale {veces} veces en {parte}: tiene que salir una sola. " + ("Cópialo tal cual de leer_archivo con `por_dentro`." if not veces else "Copia algo más de lo de alrededor."),
                    "FONDO_VECES", 409)
    nuevo = crudo.replace(busca.encode(), pon.encode(), 1)
    antes, queda = _repasa(crudo, parte), _repasa(nuevo, parte)
    if antes["raiz"] != queda["raiz"]:
        raise Fallo("Eso cambia la pieza por otra cosa.", "FONDO_NUNCA", 422)
    traidos = [n for n in NUNCA if queda["nombres"].get(n, 0) > antes["nombres"].get(n, 0)]
    if traidos or len(CAMPOS.findall(queda["campos"])) > len(CAMPOS.findall(antes["campos"])):
        raise Fallo("Eso traería al documento algo de fuera, o que se ejecuta solo: no lo pongo" + (f" ({', '.join(traidos)})." if traidos else "."), "FONDO_NUNCA", 422)
    if sueltos := queda["ids"] - antes["ids"] - set(paquete.enlaces(parte)):
        raise Fallo(f"Ahí se nombra algo que el documento no tiene ({', '.join(sorted(sueltos)[:3])}). Las imágenes y los enlaces se ponen con su propia orden.", "FONDO_ENLACE", 422)
    if parte.startswith("xl/"):
        suyas = set(antes["cuentas"])
        for t in queda["cuentas"]:
            if t not in suyas and redacta.formula("=" + t) is None:
                raise Fallo(f"Esa fórmula no la puedo poner: «{t[:80]}».", "EDITA_FORMULA", 422)
    Pieza(nuevo, ())                              # con la misma lectura que usan las demas ordenes
    paquete.pon(parte, nuevo)
    return f"cambiado por dentro un trozo de {parte}"
