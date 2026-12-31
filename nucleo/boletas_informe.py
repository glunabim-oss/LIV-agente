"""El informe de boletas emitidas que se descarga del SII, o lo copiado de su pagina: que dice cada fila.

El SII lo da con extension de Excel, pero dentro suele ir una pagina; tambien vale un Excel de verdad, un CSV o el texto pegado. Las
columnas se reconocen por su titulo, no por su sitio. No se adivina: lo que no se entiende se dice y no se guarda, y con una sola fila
asi el mes no se da por completo. Es un archivo de fuera: solo se leen sus celdas.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

from . import documentos, honorarios as h
from .errores import Fallo

PESA = 6 * 1024 * 1024
FILAS, COLUMNAS = 3000, 60
VIGENTE, ANULADA, PENDIENTE = "vigente", "anulada", "anulacion_pendiente"
FORMAS = "Vale lo que descargas del SII en «Informe mensual de boletas emitidas» (su planilla), un Excel, un CSV o la tabla copiada con sus títulos."


@dataclass
class Informe:
    filas: list = field(default_factory=list)
    malas: list = field(default_factory=list)     # [{"fila": n, "dice": …}]
    avisos: list = field(default_factory=list)
    emisor: str = ""


# ───── De archivo a celdas ─────

class _Tablas(HTMLParser):
    """Las tablas de una pagina, con lo que ocupa mas de una celda repetido en todas: asi «Honorarios» queda encima de cada una de las suyas."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.filas, self._abiertas, self._baja = [], [], {}

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._abiertas.append(None)
            self._baja = {}
        elif tag == "tr":
            self._acaba()
            self._abre()
        elif tag in ("td", "th") and self._abiertas:
            if self._abiertas[-1] is None:
                self._abre()
            self._celda_acaba()
            d = dict(attrs)
            n = lambda k: min(COLUMNAS, max(1, int(d[k]))) if str(d.get(k) or "").isdigit() else 1       # noqa: E731
            self._abiertas[-1]["celda"] = ([], n("colspan"), n("rowspan"))
        elif tag == "br":
            self.handle_data(" ")

    def _abre(self):
        if self._abiertas:
            self._abiertas[-1] = {"fila": {}, "celda": None}

    def _celda_acaba(self):
        t = self._abiertas[-1] if self._abiertas else None
        if not t or not t["celda"]:
            return
        letras, ancho, alto = t["celda"]
        t["celda"], dice, c = None, " ".join("".join(letras).split()), 0
        while c in t["fila"] or self._baja.get(c, ("", 0))[1] > 0:
            if c not in t["fila"]:
                t["fila"][c] = self._baja[c][0]
            c += 1
        for i in range(c, min(c + ancho, COLUMNAS)):
            t["fila"][i] = dice
            if alto > 1:
                self._baja[i] = (dice, alto)

    def _acaba(self):
        self._celda_acaba()
        t = self._abiertas[-1] if self._abiertas else None
        if t:
            for c, (dice, quedan) in list(self._baja.items()):
                if quedan > 0:
                    t["fila"].setdefault(c, dice)
                    self._baja[c] = (dice, quedan - 1)
            if t["fila"] and len(self.filas) <= FILAS:
                self.filas.append([t["fila"].get(c, "") for c in range(max(t["fila"]) + 1)])
            self._abiertas[-1] = None

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self._celda_acaba()
        elif tag == "tr":
            self._acaba()
        elif tag == "table" and self._abiertas:
            self._acaba()
            self._abiertas.pop()

    def handle_data(self, data):
        t = self._abiertas[-1] if self._abiertas else None
        if t and t["celda"]:
            t["celda"][0].append(data)


def _texto(datos: bytes) -> str:
    if datos[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return datos.decode("utf-16", "replace")
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return datos.decode("cp1252", "replace")


def _celdas(datos: bytes) -> list[list[str]]:
    if not datos.strip():
        raise Fallo("Ahí no hay nada. " + FORMAS, "BOLETA_INFORME", 400)
    if len(datos) > PESA:
        raise Fallo("Ese archivo es demasiado grande para ser un informe de boletas.", "BOLETA_INFORME", 413)
    if datos[:4] == b"PK\x03\x04":
        return documentos.tabla(datos)
    if datos[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise Fallo("Ese es un Excel antiguo (.xls). Ábrelo, guárdalo como .xlsx y dámelo otra vez.", "BOLETA_INFORME", 415)
    if datos[:5] == b"%PDF-":
        raise Fallo("De un PDF no saco las cifras: podría leer mal una. " + FORMAS, "BOLETA_INFORME", 415)
    texto = _texto(datos)
    if re.search(r"<\s*t(able|r|d)\b", texto[:200_000], re.I):
        lector = _Tablas()
        lector.feed(texto)
        lector.close()
        lector._acaba()
        return lector.filas
    lineas = [x for x in texto.splitlines() if x.strip()]
    raya = max("\t;,", key=lambda c: sum(x.count(c) for x in lineas[:40]) if c != "," else sum(x.count(c) for x in lineas[:40]) / 100)
    return [[" ".join(c.split()) for c in fila] for fila in csv.reader(io.StringIO("\n".join(lineas)), delimiter=raya)]


# ───── De celdas a columnas ─────

def _plano(dicho) -> str:
    sin = "".join(c for c in unicodedata.normalize("NFD", str(dicho or "").lower().replace("º", "°")) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9°#]+", " ", sin).split())


def _campo(titulo: str) -> str:
    """Que columna es, por su titulo (con el de encima delante, si lo tiene)."""
    t, tiene = _plano(titulo), lambda patron: re.search(patron, _plano(titulo)) is not None
    if not t or len(t) > 90:
        return ""
    if tiene(r"\b(fecha|fec)\b"):
        return "anulada" if tiene(r"anul") else "emitida" if tiene(r"emision|emitid|generac") else "fecha"
    if tiene(r"\b(estado)\b"):
        return "estado"
    if tiene(r"\b(rut)\b"):
        return "" if tiene(r"emisor|usuario") else "rut"
    if tiene(r"\bdv\b"):
        return "dv"
    if tiene(r"retenc|retenid|\bret\b|\bppm\b"):
        return "ret_emisor" if tiene(r"emisor|contribuyente|ppm") else "ret_receptor" if tiene(r"receptor|tercero") else "retenido"
    if tiene(r"brut|total (de )?honorario"):
        return "bruto"
    if tiene(r"liquid|pagad|a pagar"):
        return "liquido"
    if tiene(r"usuario|soc(iedad)? ?prof"):
        return ""
    if tiene(r"nombre|razon social|destinatario|cliente") or t == "receptor":
        return "nombre"
    if tiene(r"\b(folio|numero|nro|n|no|num)\b|n ?°|°"):
        return "folio"
    return ""


def _columnas(titulos: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i, t in enumerate(titulos):
        c = _campo(t)
        if c and c not in out:
            out[c] = i
    return out


def _cabecera(filas: list[list[str]]) -> tuple[int, dict[str, int]]:
    """La fila de los titulos: la primera en que se reconoce lo imprescindible, sola o con la de encima."""
    vale = lambda c: "folio" in c and "bruto" in c and ("fecha" in c or "emitida" in c) and ("rut" in c or "nombre" in c)      # noqa: E731
    for i, fila in enumerate(filas[:60]):
        encima = filas[i - 1] if i else []
        juntos = [" ".join(dict.fromkeys(x for x in (encima[k] if k < len(encima) else "", t) if x)) for k, t in enumerate(fila)]
        # Con la de encima primero: «Honorarios / Emisor» y «Fecha» debajo de «Emision» solo se entienden juntas. Una fila de datos encima estropearia los titulos.
        grupos = len({x for x in encima if x}) > 1 and not any(re.search(r"\d{5}", x) for x in encima)      # uno solo es el titulo del informe
        for prueba in ((juntos, fila) if grupos else (fila,)):
            columnas = _columnas(prueba)
            if vale(columnas):
                return i, columnas
    raise Fallo("No reconozco las columnas: me hacen falta al menos el número, la fecha, el receptor y el monto bruto. " + FORMAS, "BOLETA_COLUMNAS", 422)


def _estado(dicho: str) -> str:
    t = _plano(dicho)
    if not t:
        return ""
    if re.search(r"pendiente|solicitud|\bvca\b|por confirmar", t):
        return PENDIENTE
    if re.search(r"\banul|\bnula?\b", t):
        return ANULADA
    return VIGENTE if re.match(r"vig", t) else "?"


def _fila(celda, hay: set, dia_de: str) -> dict:
    """Una boleta, o un fallo que dice que no se entiende de ella."""
    folio = re.sub(r"\D", "", celda("folio"))
    if not folio or int(folio) < 1:
        raise Fallo("no tiene número", "BOLETA_FILA", 422)
    r = h.rut(celda("rut") + ("-" + celda("dv") if "dv" in hay and "-" not in celda("rut") else ""), "RUT del receptor") if celda("rut") else ""
    estado = _estado(celda("estado"))
    if estado == "?":
        raise Fallo(f"no conozco el estado «{celda('estado')[:30]}»", "BOLETA_FILA", 422)
    if not estado:
        estado = ANULADA if celda("anulada").strip(" -") else VIGENTE
    n = {c: h.pesos(celda(c) or 0, c) if c in hay else None for c in ("bruto", "ret_emisor", "ret_receptor", "retenido", "liquido")}
    if not n["bruto"]:
        raise Fallo("no tiene monto bruto", "BOLETA_FILA", 422)
    dia = h.fecha(celda(dia_de), "fecha de la boleta")
    if n["ret_emisor"] is None and n["ret_receptor"] is None:
        # Una sola columna de retencion no dice de quien es: lo dice lo que quedo por pagar.
        if n["retenido"] and n["liquido"] == n["bruto"] - n["retenido"]:
            n["ret_receptor"] = n["retenido"]
        elif n["retenido"] and n["liquido"] == n["bruto"]:
            n["ret_emisor"] = n["retenido"]
    rr, re_ = n["ret_receptor"] or 0, n["ret_emisor"] or 0
    if rr and re_:
        raise Fallo("trae retención de los dos", "BOLETA_FILA", 422)
    if rr >= n["bruto"] or re_ >= n["bruto"]:
        raise Fallo("la retención es mayor que el bruto", "BOLETA_FILA", 422)
    if n["liquido"] and rr and n["liquido"] != n["bruto"] - rr:
        raise Fallo("el líquido no es el bruto menos la retención", "BOLETA_FILA", 422)
    emitida, anulada = celda("emitida").strip(" -"), celda("anulada").strip(" -")
    return {"folio": int(folio), "fecha": dia, "emitida": h.fecha(emitida, "fecha de emisión") if emitida else "", "rut": r, "nombre": celda("nombre")[:120], "bruto": n["bruto"],
            "ret_receptor": rr, "ret_emisor": re_, "liquido": n["bruto"] - rr, "modalidad": h.RECEPTOR if rr else h.EMISOR if re_ else "", "estado": estado,
            "anulada": h.fecha(anulada, "fecha de anulación") if anulada else ""}


def lee(datos: bytes) -> Informe:
    """Lo que dice ese informe. No guarda nada."""
    filas = _celdas(datos)
    if len(filas) > FILAS:
        raise Fallo("Son demasiadas filas para ser tus boletas.", "BOLETA_INFORME", 413)
    i, columnas = _cabecera(filas)
    out, vistos = Informe(), {}
    for fila in filas[:i]:                        # arriba suele decir de quien es
        for m in re.finditer(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s*-\s*[\dkK]\b", " ".join(fila)):
            try:
                out.emisor = out.emisor or h.rut(m[0])
            except Fallo:
                pass
    dia_de = "fecha" if "fecha" in columnas else "emitida"
    if dia_de == "emitida":
        out.avisos.append("Este informe solo trae la fecha de emisión. El mes del impuesto es el de la fecha de la boleta: si alguna la emitiste con otra fecha, corrígela.")
    if "estado" not in columnas and "anulada" not in columnas:
        out.avisos.append("No dice cuáles están anuladas: las tomo todas por vigentes.")
    for n, fila in enumerate(filas[i + 1:], i + 2):
        celda = lambda c, f=fila: f[columnas[c]].strip() if c in columnas and columnas[c] < len(f) else ""        # noqa: E731
        if not any(x.strip() for x in fila) or not re.search(r"\d", celda("folio")):
            continue                              # vacia, un subtitulo o los totales
        try:
            una = _fila(celda, set(columnas), dia_de)
        except Fallo as fallo:
            out.malas.append({"fila": n, "dice": f"Fila {n}" + (f" (n.º {celda('folio')[:12]})" if celda("folio") else "") + f": {fallo}"})
            continue
        if una["folio"] in vistos:
            if vistos[una["folio"]] != una:
                out.malas.append({"fila": n, "dice": f"Fila {n}: la n.º {una['folio']} sale dos veces y no dice lo mismo."})
            continue
        vistos[una["folio"]] = una
        out.filas.append(una)
    if not out.filas and not out.malas and not any(re.search(r"\bno\b.*(boleta|registro|informaci)|sin (boleta|movimiento|registro)", _plano(" ".join(f))) for f in filas):
        out.avisos.append("No trae ninguna boleta.")
    if any(not f["modalidad"] and f["estado"] != ANULADA for f in out.filas):
        out.avisos.append("De alguna no dice quién paga el impuesto. La dejo marcada para que lo digas tú.")
    return out
