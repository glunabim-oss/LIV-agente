"""La forma de un Excel: colores, letra, bordes, formatos, filas, columnas, hojas, graficos, filtros, listas y como se imprime.

`edita_excel` cambia lo que hay en las celdas; esto, todo lo demas. Se escribe solo lo que se pide, en el orden que Excel
espera, y las formulas de todo el libro siguen nombrando lo que nombraban.
"""
from __future__ import annotations

import posixpath
import re

from . import cuentas, filas_excel, grafico, hechura
from .cirugia import Nodo, Pieza, x
from .cuentas import letras
from .errores import Fallo
from .filas_excel import _atributos
from .hechura import cifra, color, con

QUE = ("aspecto", "insertar_filas", "quitar_filas", "insertar_columnas", "quitar_columnas", "medida", "ocultar", "unir", "separar", "inmovilizar", "filtro", "condicional", "lista",
       "copiar", "ordenar", "hoja_nueva", "hoja_copia", "hoja_nombre", "hoja_quitar", "hoja_mover", "hoja_ocultar", "grafico", "quitar_grafico", "imprimir")
JC = {"izquierda": "left", "centro": "center", "derecha": "right"}
ALTURA = {"arriba": "top", "centro": "center", "abajo": "bottom"}
FORMATOS = {"numero": "#,##0.00", "entero": "#,##0", "moneda": '"$" #,##0', "porcentaje": "0%", "porcentaje2": "0.00%", "fecha": "dd/mm/yyyy", "texto": "@", "general": "General"}
SI = {"mayor": "greaterThan", "menor": "lessThan", "mayor_igual": "greaterThanOrEqual", "menor_igual": "lessThanOrEqual", "igual": "equal", "distinto": "notEqual", "entre": "between"}
PAPEL = {"carta": 1, "oficio": 5, "a3": 8, "a4": 9}
CELDAS = 60_000
CM = 360_000
LIBRE = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
OFICINA = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
ORDEN_HOJA = tuple("sheetPr dimension sheetViews sheetFormatPr cols sheetData sheetCalcPr sheetProtection protectedRanges scenarios autoFilter sortState dataConsolidate customSheetViews "
                   "mergeCells phoneticPr conditionalFormatting dataValidations hyperlinks printOptions pageMargins pageSetup headerFooter rowBreaks colBreaks customProperties cellWatches "
                   "ignoredErrors smartTags drawing legacyDrawing legacyDrawingHF picture oleObjects controls webPublishItems tableParts extLst".split())
ORDEN_ESTILOS = tuple("numFmts fonts fills borders cellStyleXfs cellXfs cellStyles dxfs tableStyles colors extLst".split())
ORDEN_FONT = tuple("b i strike condense extend outline shadow u vertAlign sz color name family charset scheme".split())
ORDEN_LIBRO = tuple("fileVersion fileSharing workbookPr workbookProtection bookViews sheets functionGroups externalReferences definedNames calcPr".split())


def _entero(dicho, defecto: int = 0) -> int:
    try:
        return int(str(dicho).strip())
    except (TypeError, ValueError):
        return defecto


def zona(dicho, hoja=None, que: str = "rango") -> tuple[int, int, int, int]:
    """B2:D9, B4, D:F o 3:5. Las filas o columnas enteras llegan hasta donde hay datos."""
    llano = str(dicho or "").replace("$", "").strip().upper()
    a, _, b = llano.partition(":")
    b = b or a
    if (ma := re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", a)) and (mb := re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", b)):
        z = int(ma[2]), cuentas.columna(ma[1]), int(mb[2]), cuentas.columna(mb[1])
    elif re.fullmatch(r"[A-Z]{1,3}", a) and re.fullmatch(r"[A-Z]{1,3}", b):
        z = 1, cuentas.columna(a), max(1, hoja.ultima if hoja else 1), cuentas.columna(b)
    elif re.fullmatch(r"[1-9]\d{0,6}", a) and re.fullmatch(r"[1-9]\d{0,6}", b):
        z = int(a), 1, int(b), max(1, hoja.ancha if hoja else 1)
    else:
        raise Fallo(f"«{llano[:30]}» no es un sitio de la hoja en `{que}`: se dice como B2:D9, D:F o 3:5.", "EDITA_CELDA", 400)
    z = min(z[0], z[2]), min(z[1], z[3]), max(z[0], z[2]), max(z[1], z[3])
    if z[2] > cuentas.FILAS or z[3] > cuentas.COLUMNAS:
        raise Fallo("Eso se sale de la hoja.", "EDITA_CELDA", 400)
    return z


def dicha(z) -> str:
    return f"{letras(z[1])}{z[0]}" + ("" if z[:2] == z[2:] else f":{letras(z[3])}{z[2]}")


def _con_hoja(nombre: str, sitio: str) -> str:
    return "'" + nombre.replace("'", "''") + "'!" + sitio


def _fija(z) -> str:
    uno = lambda f, c: f"${letras(c)}${f}"      # noqa: E731
    return uno(z[0], z[1]) + ("" if z[:2] == z[2:] else ":" + uno(z[2], z[3]))


def datos_de_grafico(libro, hoja, z, clase: str, cabecera: bool = True, aparte: int = 0) -> tuple[tuple[list, str], list[dict]]:
    """De un rango: los nombres y las series, con la celda de donde sale cada cosa. `aparte`: la columna de los nombres, si no es la primera."""
    lee = lambda f, k: hoja.valor(f, k)      # noqa: E731
    numero = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)      # noqa: E731
    con_cabeza = cabecera and not all(numero(lee(z[0], k)) for k in range(z[1] + (z[3] > z[1]), z[3] + 1))
    f1 = z[0] + con_cabeza
    con_nombres = z[3] > z[1] and (clase == "puntos" or not all(numero(lee(f, z[1])) for f in range(f1, z[2] + 1)) or con_cabeza and lee(z[0], z[1]) in (None, ""))
    if aparte:                                # los nombres, de otra columna: no hace falta que este al lado
        con_nombres = False
    if f1 > z[2]:
        raise Fallo("En ese rango no hay filas de datos.", "GRAFICO_NADA", 404)
    aqui = lambda a, b, f, d: _con_hoja(hoja.nombre, _fija((a, b, f, d)))      # noqa: E731
    de_ahi = aparte or z[1]
    cats = [lee(f, de_ahi) for f in range(f1, z[2] + 1)] if con_nombres or aparte else []
    if clase != "puntos":
        cats = [libro._dice(hoja, f, de_ahi, v).strip("«»") if numero(v) else v for f, v in zip(range(f1, z[2] + 1), cats)]
    series = []
    for k in range(z[1] + con_nombres, z[3] + 1):
        valores = [v if numero(v := lee(f, k)) else None for f in range(f1, z[2] + 1)]
        if any(v is not None for v in valores):
            series.append({"nombre": str(lee(z[0], k) or "") if con_cabeza else "", "de": aqui(z[0], k, z[0], k) if con_cabeza and lee(z[0], k) not in (None, "") else "", "valores": valores, "donde": aqui(f1, k, z[2], k)})
    return (cats, aqui(f1, de_ahi, z[2], de_ahi) if cats else ""), series


class Estilos:
    """Los estilos del libro: de cada celda, el mismo con lo que se le cambie. Cada combinacion se escribe una sola vez."""

    def __init__(self, libro):
        self.paquete, self.libro = libro.paquete, libro
        self.donde = libro.sueltos.get("styles", "")
        if not self.donde or not self.paquete.hay(self.donde):
            carpeta = libro.parte.rpartition("/")[0]
            self.donde = f"{carpeta}/styles.xml" if carpeta else "styles.xml"
            self.paquete.pon(self.donde, f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="{filas_excel._S()[0]}"></styleSheet>'.encode())
            self.paquete.tipo_de("/" + self.donde, "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml")
            self.paquete.enlaza(libro.parte, "styles", self.donde)
            libro.sueltos["styles"] = self.donde
        self.pieza = Pieza(self.paquete.lee(self.donde), filas_excel._S())
        self.p = self.pieza.prefijo
        hijos = lambda grupo, uno: [self.pieza.bytes_de(h) for h in (self.pieza.raiz.hijo(grupo).hijos if self.pieza.raiz.hijo(grupo) is not None else []) if h.nombre == uno]      # noqa: E731
        q = self.p
        self.fonts = hijos("fonts", "font") or [f'<{q}font><{q}sz val="11"/><{q}name val="Calibri"/></{q}font>'.encode()]
        self.fills = hijos("fills", "fill") or [f'<{q}fill><{q}patternFill patternType="{t}"/></{q}fill>'.encode() for t in ("none", "gray125")]
        self.borders = hijos("borders", "border") or [f"<{q}border><{q}left/><{q}right/><{q}top/><{q}bottom/><{q}diagonal/></{q}border>".encode()]
        self.xfs = hijos("cellXfs", "xf") or [f'<{q}xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'.encode()]
        self.dxfs = hijos("dxfs", "dxf")
        self.formatos = {h.attrs.get("formatCode"): int(h.attrs.get("numFmtId", 0)) for h in (self.pieza.raiz.hijo("numFmts").hijos if self.pieza.raiz.hijo("numFmts") is not None else [])}
        self.nuevos_formatos: list[tuple[int, str]] = []
        self._hechos: dict = {}

    def _suelto(self, crudo: bytes) -> tuple[Pieza, Nodo]:
        nombres = " ".join(f'{k}="{x(v)}"' for k, v in self.pieza.raiz.attrs.items() if k.startswith("xmlns"))
        pieza = Pieza(f"<{self.p}trozo {nombres}>".encode() + crudo + f"</{self.p}trozo>".encode(), filas_excel._S())
        return pieza, pieza.raiz.hijos[0]

    def _uno(self, estilo: int) -> dict:
        crudo = self.xfs[estilo if estilo < len(self.xfs) else 0]
        return self._suelto(crudo)[1].attrs

    @staticmethod
    def _tono(n: Nodo | None) -> str:
        """Un color escrito: sus seis cifras, «tema 4», o nada."""
        if n is None:
            return ""
        if (rgb := n.attrs.get("rgb", "")) and len(rgb) in (6, 8):
            return rgb[-6:].upper()
        if n.attrs.get("theme", "").isdigit():
            return {"0": "FFFFFF", "1": "000000"}.get(n.attrs["theme"], "tema " + n.attrs["theme"]) if not n.attrs.get("tint") else f"tema {n.attrs['theme']} ({float(n.attrs['tint']):+.0%})"
        return "color " + n.attrs["indexed"] if n.attrs.get("indexed", "").isdigit() and n.attrs["indexed"] not in ("64", "65") else ""

    def fondo(self, estilo: int) -> str:
        n = _entero(self._uno(estilo).get("fillId"))
        if n >= len(self.fills):
            return ""
        trama = self._suelto(self.fills[n])[1].hijo("patternFill")
        if trama is None or trama.attrs.get("patternType", "none") in ("none", "gray125"):
            return ""
        tono = self._tono(trama.hijo("fgColor"))
        return "" if tono == "FFFFFF" else tono or "de trama"

    def letra(self, estilo: int) -> str:
        n = _entero(self._uno(estilo).get("fontId"))
        return self._tono(self._suelto(self.fonts[n])[1].hijo("color")) if n < len(self.fonts) else ""

    @staticmethod
    def _mete(lista: list[bytes], crudo: bytes) -> int:
        if crudo not in lista:
            lista.append(crudo)
        return lista.index(crudo)

    def fuente(self, base: bytes | None, c: dict) -> bytes:
        q, suyo = self.p, {}
        for clave, n in (("negrita", "b"), ("cursiva", "i"), ("tachado", "strike"), ("subrayado", "u")):
            if isinstance(c.get(clave), bool):
                suyo[n] = f"<{q}{n}/>".encode() if c[clave] else None
        if (tono := color(c.get("color"))) is not None:
            suyo["color"] = f'<{q}color rgb="FF{tono}"/>'.encode() if tono else None
        if (mide := cifra(c.get("tamano"), "tamano", 4, 200)) is not None:
            suyo["sz"] = f'<{q}sz val="{mide:g}"/>'.encode()
        if c.get("letra"):
            nombre = " ".join(str(c["letra"]).split())
            if not re.fullmatch(r"[\w .\-]{1,40}", nombre):
                raise Fallo("Ese no es el nombre de un tipo de letra.", "HECHURA_LETRA", 400)
            suyo |= {"name": f'<{q}name val="{x(nombre)}"/>'.encode(), "scheme": None, "family": None, "charset": None}
        pieza, nodo = self._suelto(base) if base else (self.pieza, None)
        return con(pieza, nodo, "font", ORDEN_FONT, suyo)

    def relleno(self, tono: str, dentro: bool = False) -> bytes:
        q = self.p
        if dentro:                                # en un formato condicional el color va en el fondo de la trama
            return f'<{q}fill><{q}patternFill patternType="solid"><{q}fgColor rgb="FF{tono}"/><{q}bgColor rgb="FF{tono}"/></{q}patternFill></{q}fill>'.encode()
        return f'<{q}fill><{q}patternFill patternType="solid"><{q}fgColor rgb="FF{tono}"/><{q}bgColor indexed="64"/></{q}patternFill></{q}fill>'.encode() if tono else self.fills[0]

    def formato(self, dicho: str) -> int:
        codigo = FORMATOS.get(dicho.strip().lower(), dicho.strip())
        if not codigo or len(codigo) > 80 or re.search(r"[\x00-\x1f]", codigo):
            raise Fallo("Ese formato de número no vale. Por ejemplo: #,##0.00, 0.0%, dd/mm/yyyy.", "HECHURA_FORMATO", 400)
        de_casa = {"General": 0, "0": 1, "0.00": 2, "#,##0": 3, "#,##0.00": 4, "0%": 9, "0.00%": 10, "@": 49}
        if codigo in de_casa:
            return de_casa[codigo]
        if codigo not in self.formatos:
            self.formatos[codigo] = max([163, *self.formatos.values()]) + 1
            self.nuevos_formatos.append((self.formatos[codigo], codigo))
        return self.formatos[codigo]

    def con(self, estilo: int, c: dict) -> int:
        """Ese estilo, con lo que se pide cambiado."""
        clave = estilo, repr(sorted((k, repr(v)) for k, v in c.items()))
        if clave in self._hechos:
            return self._hechos[clave]
        crudo = self.xfs[estilo if estilo < len(self.xfs) else 0]
        pieza, nodo = self._suelto(crudo)
        attrs = dict(nodo.attrs)
        if any(c.get(k) not in (None, "") for k in ("negrita", "cursiva", "tachado", "subrayado", "color", "tamano", "letra")):
            n = _entero(attrs.get("fontId"))
            attrs["fontId"], attrs["applyFont"] = str(self._mete(self.fonts, self.fuente(self.fonts[n] if n < len(self.fonts) else None, c))), "1"
        if (tono := color(c.get("fondo"), "fondo")) is not None:
            attrs["fillId"], attrs["applyFill"] = str(self._mete(self.fills, self.relleno(tono))), "1"
        if (tono := color(c.get("bordes"), "bordes")) is not None:
            q = self.p
            lado = (lambda n: f'<{q}{n} style="thin"><{q}color rgb="FF{tono}"/></{q}{n}>') if tono else (lambda n: f"<{q}{n}/>")
            attrs["borderId"], attrs["applyBorder"] = str(self._mete(self.borders, (f"<{q}border>" + "".join(map(lado, ("left", "right", "top", "bottom"))) + f"<{q}diagonal/></{q}border>").encode())), "1"
        if c.get("formato"):
            attrs["numFmtId"], attrs["applyNumberFormat"] = str(self.formato(str(c["formato"]))), "1"
        dentro = {h.nombre: pieza.bytes_de(h) for h in nodo.hijos}
        va = dict(nodo.hijo("alignment").attrs) if nodo.hijo("alignment") is not None else {}
        antes = dict(va)
        if c.get("alinea"):
            if str(c["alinea"]).lower() not in JC:
                raise Fallo("Se alinea a la izquierda, centro o derecha.", "IMAGEN_ALINEA", 400)
            va["horizontal"] = JC[str(c["alinea"]).lower()]
        if c.get("vertical"):
            if str(c["vertical"]).lower() not in ALTURA:
                raise Fallo("`vertical` es arriba, centro o abajo.", "HECHURA_EN", 400)
            va["vertical"] = ALTURA[str(c["vertical"]).lower()]
        if isinstance(c.get("ajusta"), bool):
            va["wrapText"] = str(int(c["ajusta"]))
        if va != antes:
            dentro["alignment"], attrs["applyAlignment"] = (f"<{self.p}alignment " + " ".join(f'{k}="{x(v)}"' for k, v in va.items()) + "/>").encode(), "1"
        sale = (f"<{self.p}xf " + " ".join(f'{k}="{x(v)}"' for k, v in attrs.items())).encode()
        sale += b">" + b"".join(dentro[k] for k in ("alignment", "protection", "extLst") if k in dentro) + f"</{self.p}xf>".encode() if dentro else b"/>"
        self.xfs.append(sale)
        self._hechos[clave] = len(self.xfs) - 1
        return len(self.xfs) - 1

    def condicional(self, c: dict) -> int:
        """El aspecto de un formato condicional."""
        q = self.p
        fuente = self.fuente(None, {k: c.get(k) for k in ("negrita", "cursiva", "color")})
        tono = color(c.get("fondo"), "fondo")
        crudo = f"<{q}dxf>".encode() + (fuente if fuente.count(b"<") > 2 else b"") + (self.relleno(tono, True) if tono else b"") + f"</{q}dxf>".encode()
        if crudo.count(b"<") <= 2:
            raise Fallo("Di cómo se marca: `fondo`, `color` o `negrita`.", "HECHURA_NADA", 400)
        self.dxfs.append(crudo)
        return len(self.dxfs) - 1

    def guarda(self) -> None:
        q, suyo = self.p, {}
        for grupo, lista in (("fonts", self.fonts), ("fills", self.fills), ("borders", self.borders), ("cellXfs", self.xfs), ("dxfs", self.dxfs)):
            if lista:
                suyo[grupo] = f'<{q}{grupo} count="{len(lista)}">'.encode() + b"".join(lista) + f"</{q}{grupo}>".encode()
        if self.nuevos_formatos:
            viejo = self.pieza.raiz.hijo("numFmts")
            hay = b"".join(self.pieza.bytes_de(h) for h in viejo.hijos) if viejo is not None else b""
            hay += "".join(f'<{q}numFmt numFmtId="{n}" formatCode="{x(codigo)}"/>' for n, codigo in self.nuevos_formatos).encode()
            suyo["numFmts"] = f'<{q}numFmts count="{len(self.formatos)}">'.encode() + hay + f"</{q}numFmts>".encode()
        if self.pieza.raiz.hijo("cellStyleXfs") is None:
            suyo["cellStyleXfs"] = f'<{q}cellStyleXfs count="1"><{q}xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></{q}cellStyleXfs>'.encode()
        raiz = self.pieza.raiz
        self.paquete.pon(self.donde, self.pieza.crudo[:raiz.ini] + con(self.pieza, raiz, raiz.crudo.removeprefix(q), ORDEN_ESTILOS, suyo) + self.pieza.crudo[raiz.fin:])


class Hechura:
    """Un cambio sobre un libro recien leido. Al acabar, el paquete ya lo lleva."""

    def __init__(self, libro):
        self.libro, self.paquete, self.notas = libro, libro.paquete, libro.notas

    def hace(self, c: dict) -> str:
        que = str(c.get("que") or "")
        dicho = getattr(self, "_" + que)(c)
        return dicho

    # ───── Piezas ─────

    def _hoja(self, c, clave: str = "hoja", protegida: bool = True):
        hoja = self.libro.hoja(self.libro.cual(c.get(clave) or ""))
        if protegida and hoja.protegida:
            raise Fallo(f"La hoja «{hoja.nombre}» está protegida: quita la protección en Excel (Revisar) y lo hago.", "EDITA_PROTEGIDO", 409)
        return hoja

    def _aqui(self, hoja) -> str:
        return f"{hoja.nombre}: " if len(self.libro.nombres_hojas) > 1 else ""

    def _guarda(self, hoja, pieza: Pieza | None = None) -> None:
        self.paquete.pon(hoja.parte, (pieza or hoja.pieza).hecha())

    @staticmethod
    def _pon(pieza: Pieza, nombre: str, crudo, otro: bool = False) -> None:
        """Un elemento de la hoja en su sitio. `otro`: puede haber varios seguidos."""
        crudo = crudo if isinstance(crudo, bytes) or crudo is None else crudo.encode()
        suyo = pieza.raiz.hijo(nombre)
        if suyo is not None and not otro:
            pieza.cambia(suyo.ini, suyo.fin, crudo or b"")
            return
        if crudo is None:
            return
        orden = ORDEN_HOJA.index(nombre)
        sitio = next((h.ini for h in pieza.raiz.hijos if h.nombre in ORDEN_HOJA and ORDEN_HOJA.index(h.nombre) > orden), pieza.raiz.cierra)
        pieza.cambia(sitio, sitio, crudo)

    def _celdas(self, hoja, z):
        if (z[2] - z[0] + 1) * (z[3] - z[1] + 1) > CELDAS:
            raise Fallo(f"Son demasiadas celdas de una vez (más de {CELDAS}): di un trozo más pequeño.", "EDITA_GRANDE", 413)
        return ((f, c) for f in range(z[0], z[2] + 1) for c in range(z[1], z[3] + 1))

    # ───── Aspecto ─────

    def _aspecto(self, c) -> str:
        from .edita_excel import _coloca
        CUAL = ("fondo", "color", "letra", "tamano", "negrita", "cursiva", "subrayado", "tachado", "alinea", "vertical", "ajusta", "bordes", "formato")
        pide = [k for k in CUAL if c.get(k) not in (None, "")]
        if not pide:
            raise Fallo("Hace falta qué aspecto: " + ", ".join(CUAL) + ".", "HECHURA_NADA", 400)
        solo = c.get("en") == "coloreadas"
        if solo and not c.get("hoja") and not c.get("rango") and len(self.libro.nombres_hojas) > 1:      # en todo el libro
            hechas = []
            for nombre, parte in self.libro.nombres_hojas:
                try:
                    hechas += [self._aspecto({**c, "hoja": nombre})] if "worksheets" in parte else []
                except Fallo as fallo:
                    if fallo.code != "HECHURA_NADA":
                        raise
            if not hechas:
                raise Fallo("En ese libro no hay celdas con color de fondo: di `hoja` y `rango`.", "HECHURA_NADA", 404)
            return "; ".join(hechas)
        hoja = self._hoja(c)
        z = zona(c.get("rango") or (f"1:{max(1, hoja.ultima)}" if solo else ""), hoja)
        estilos, p, nuevas = Estilos(self.libro), hoja.pieza.prefijo, {}
        viejo = str(c.get("en_lugar_de") or "").strip()
        viejo_color = color(viejo, "en_lugar_de") if viejo.lower() not in ("", "todos", "todas") else None
        elegidas, antes = [], {}
        for sitio in self._celdas(hoja, z):
            celda = hoja.celdas.get(sitio)
            estilo = self.libro._estilo_de(hoja, *sitio) if celda is None else _entero(celda.attrs.get("s"))
            tono = estilos.fondo(estilo) if celda is not None or not solo else ""
            if solo and not tono or viejo_color and tono != viejo_color:
                continue
            if celda is None and not set(pide) & {"fondo", "bordes"} and (z[0], z[1]) != (z[2], z[3]) and len(elegidas) > 2000:
                continue
            elegidas.append((sitio, celda, 0 if celda is None and not c.get("_hereda") else estilo))
            if tono and celda is not None:
                antes[tono] = antes.get(tono, 0) + 1
        if not elegidas:
            raise Fallo("Ahí no hay ninguna celda con " + ("ese color." if viejo_color else "color de fondo: di en `rango` cuáles."), "HECHURA_NADA", 404)
        if solo and c.get("fondo") and len(antes) > 1 and not viejo:
            raise Fallo("Hay celdas de varios colores: " + ", ".join(f"{k} ({n} celdas)" for k, n in antes.items()) + ". Di un `rango`, o en `en_lugar_de` cuál se cambia, o «todos».", "EDITA_VARIOS", 409)
        fondo, legible = color(c.get("fondo"), "fondo"), 0
        suyo = {k: c[k] for k in pide}
        for sitio, celda, estilo in elegidas:
            mas = suyo
            if fondo is not None and "color" not in pide and re.fullmatch(r"[0-9A-F]{6}", tono := estilos.letra(estilo)) and not hechura.se_lee(tono, fondo):
                mas, legible = {**suyo, "color": hechura.que_se_lea(fondo)}, legible + 1
            elif fondo and "color" not in pide and not estilos.letra(estilo) and not hechura.se_lee("000000", fondo):
                mas, legible = {**suyo, "color": "FFFFFF"}, legible + 1
            s = estilos.con(estilo, mas)
            if celda is None:
                nuevas[sitio] = f'<{p}c r="{letras(sitio[1])}{sitio[0]}" s="{s}"/>'.encode()
            else:
                abre = re.sub(rb'\ss="[^"]*"', b"", hoja.pieza.crudo[celda.ini:celda.dentro])
                cierre = b"/>" if abre.endswith(b"/>") else b">"
                nuevas[sitio] = abre[:-len(cierre)].rstrip() + f' s="{s}"'.encode() + cierre + hoja.pieza.crudo[celda.dentro:celda.fin]
        estilos.guarda()
        _coloca(hoja, nuevas)
        dice = ", ".join(f"{k} {'sí' if c[k] is True else 'no' if c[k] is False else c[k]}" for k in pide)
        return (f"{self._aqui(hoja)}{dice} en {'las celdas con color' if solo else dicha(z)}" + (f" ({len(elegidas)})" if solo else "")
                + (f", antes {', '.join(antes)}" if fondo is not None and antes else "") + (f". En {legible} he cambiado también el color de la letra, que no se leía" if legible else ""))

    # ───── Filas y columnas ─────

    def _corre(self, c, filas: bool, quita: bool) -> str:
        hoja = self._hoja(c)
        que, dicho = ("fila", c.get("fila")) if filas else ("columna", c.get("columna"))
        z = zona(dicho, None, que) if str(dicho or "").strip() else None
        a, b = (z[0], z[2]) if z and filas else (z[1], z[3]) if z else (0, 0)
        if not a:
            raise Fallo(f"Di qué {que}, en `{que}`: " + ("5, o 5:8 si son varias." if filas else "C, o C:E si son varias."), "EDITA_FILA", 400)
        cuantas = max(1, _entero(c.get("cuantas"), b - a + 1)) if not quita else b - a + 1
        if cuantas > 5000:
            raise Fallo("Son demasiadas de una vez.", "EDITA_GRANDE", 413)
        perdido = []
        if quita:
            perdido = [d for (f, k) in sorted(hoja.celdas) if a <= (f if filas else k) <= b and (d := self.libro._dice(hoja, f, k, hoja.valor(f, k))) != "vacía"]
        filas_excel.mueve(self.libro, filas_excel.Corre(hoja.nombre, filas, a, -cuantas if quita else cuantas))
        if not filas:
            buscan = [f"{n}!{letras(k)}{f}" for n, parte in self.libro.nombres_hojas if "worksheets" in parte and self.paquete.hay(parte) for (f, k), t in self.libro.hoja(n).formulas.items()
                      if re.search(r"\b[VH]LOOKUP\(|\bINDEX\(|\bOFFSET\(", t) and filas_excel.reescribe(t, n, hoja.nombre, filas_excel.Corre(hoja.nombre, False, a, -cuantas if quita else cuantas).dicho) != t]
            if buscan:
                self.notas.append("OJO: " + ", ".join(buscan[:8]) + " dice el número de columna a mano (BUSCARV, INDICE…), y ese número no se mueve solo: compruébalo y corrígelo.")
        uno = (lambda n: str(n)) if filas else letras
        trozo = f"la {que} {uno(a)}" if cuantas == 1 else f"las {que}s {uno(a)} a {uno(a + cuantas - 1)}"
        if quita:
            from .edita_excel import Libro, _corto
            rotas = [f"{n}!{letras(k)}{f}" for n, parte in self.libro.nombres_hojas if "worksheets" in parte and self.paquete.hay(parte)
                     for (f, k), t in Libro(self.paquete).hoja(n).formulas.items() if "#REF!" in t][:8]
            if rotas:
                self.notas.append("Estas fórmulas usaban lo que se ha quitado y ahora dan error: " + ", ".join(rotas) + ".")
            return f"{self._aqui(hoja)}quitada{'s' if cuantas > 1 else ''} {trozo}" + (f" («{_corto(' | '.join(perdido), 90)}»)" if perdido else "")
        return f"{self._aqui(hoja)}metida{'s' if cuantas > 1 else ''} {trozo}, vacía{'s' if cuantas > 1 else ''}; lo que había baja" .replace("baja", "baja" if filas else "pasa a la derecha") + ", y las fórmulas lo siguen"

    def _insertar_filas(self, c) -> str:
        return self._corre(c, True, False)

    def _quitar_filas(self, c) -> str:
        return self._corre(c, True, True)

    def _insertar_columnas(self, c) -> str:
        return self._corre(c, False, False)

    def _quitar_columnas(self, c) -> str:
        return self._corre(c, False, True)

    def _tramos(self, hoja, a: int, b: int, nuevos: dict) -> None:
        """Las columnas de `a` a `b`, con esos atributos: los tramos que las cogian a medias se parten."""
        cols, p, sale = hoja.pieza.raiz.hijo("cols"), hoja.pieza.prefijo, {}
        for n in cols.hijos if cols is not None else []:
            for k in range(int(n.attrs.get("min", 1)), min(int(n.attrs.get("max", 1)), max(b, hoja.ancha, 1) + 1) + 1):
                sale[k] = {q: v for q, v in n.attrs.items() if q not in ("min", "max")}
            if int(n.attrs.get("max", 1)) > max(b, hoja.ancha, 1) + 1:
                sale["resto"] = (max(b, hoja.ancha, 1) + 2, int(n.attrs["max"]), {q: v for q, v in n.attrs.items() if q not in ("min", "max")})
        for k in range(a, b + 1):
            hay = {**sale.get(k, {}), **(nuevos(k) if callable(nuevos) else nuevos)}
            sale[k] = {q: v for q, v in hay.items() if v is not None}
            sale[k].setdefault("width", "9.140625")
        resto = sale.pop("resto", None)
        tramos = []
        for k in sorted(sale):
            if tramos and tramos[-1][1] == k - 1 and tramos[-1][2] == sale[k]:
                tramos[-1][1] = k
            else:
                tramos.append([k, k, sale[k]])
        tramos += [list(resto)] if resto else []
        self._pon(hoja.pieza, "cols", f"<{p}cols>" + "".join(f'<{p}col min="{i}" max="{j}" ' + " ".join(f'{q}="{x(v)}"' for q, v in d.items()) + "/>" for i, j, d in tramos) + f"</{p}cols>")

    def _medida(self, c) -> str:
        """El ancho de unas columnas (o el que pida lo que llevan) y el alto de unas filas."""
        hoja, dicho = self._hoja(c), []
        if c.get("columna") or c.get("ancho") not in (None, "") and not c.get("fila"):
            z = zona(c.get("columna") or f"A:{letras(max(1, hoja.ancha))}", hoja, "columna")
            solo = str(c.get("ancho") or "auto").strip().lower() in ("auto", "automatico", "automático", "ajustar")
            if solo:
                from .edita_excel import _en
                tapadas = {(f, k) for f, k in hoja.celdas for u in hoja.unidas if _en(u, f, k)}
                largos = {k: 0 for k in range(z[1], z[3] + 1)}
                for f, k in hoja.celdas:
                    if k in largos and (f, k) not in tapadas:
                        v = hoja.valor(f, k)
                        dice = "" if v is None else self.libro._dice(hoja, f, k, v).strip("«»")
                        largos[k] = max(largos[k], *(len(t) for t in (dice.split("\n") or [""])), 0)
                self._tramos(hoja, z[1], z[3], lambda k: {"width": f"{max(6, min(60, largos[k] * 1.12 + 2)):.2f}", "customWidth": "1"})
            else:
                self._tramos(hoja, z[1], z[3], {"width": f"{cifra(c['ancho'], 'ancho', 0.5, 250):g}", "customWidth": "1"})
            dicho.append(f"columnas {letras(z[1])} a {letras(z[3])}, " + ("a la medida de lo que llevan" if solo else f"ancho {c['ancho']}"))
        if c.get("fila"):
            z, alto = zona(c["fila"], None, "fila"), cifra(c.get("alto"), "alto", 1, 400)
            if alto is None:
                raise Fallo("Di el alto en puntos, en `alto` (lo normal es 15).", "HECHURA_CIFRA", 400)
            self._de_filas(hoja, z[0], z[2], {"ht": f"{alto:g}", "customHeight": "1"})
            dicho.append(f"filas {z[0]} a {z[2]}, alto {alto:g}")
        if not dicho:
            raise Fallo("Di qué `columna` y su `ancho`, o qué `fila` y su `alto`.", "HECHURA_NADA", 400)
        self._guarda(hoja)
        return self._aqui(hoja) + "; ".join(dicho)

    def _de_filas(self, hoja, a: int, b: int, nuevos: dict) -> None:
        if b - a > 5000:
            raise Fallo("Son demasiadas filas de una vez.", "EDITA_GRANDE", 413)
        p = hoja.pieza.prefijo
        for n in range(a, b + 1):
            if n in hoja.filas:
                _atributos(hoja.pieza, hoja.filas[n], nuevos)
            elif any(v is not None for v in nuevos.values()):
                if hoja.datos.cierra == hoja.datos.dentro == hoja.datos.fin:
                    raise Fallo("Esa hoja está vacía.", "HECHURA_NADA", 404)
                sitio = next((hoja.filas[k].ini for k in sorted(hoja.filas) if k > n), hoja.datos.cierra)
                hoja.pieza.cambia(sitio, sitio, f'<{p}row r="{n}"' + "".join(f' {k}="{v}"' for k, v in nuevos.items() if v is not None) + "/>")

    def _ocultar(self, c) -> str:
        hoja, ver = self._hoja(c), c.get("quita") is True
        if c.get("columna"):
            z = zona(c["columna"], hoja, "columna")
            self._tramos(hoja, z[1], z[3], {"hidden": None if ver else "1"})
            dicho = f"columnas {letras(z[1])} a {letras(z[3])}"
        elif c.get("fila"):
            z = zona(c["fila"], None, "fila")
            self._de_filas(hoja, z[0], z[2], {"hidden": None if ver else "1"})
            dicho = f"filas {z[0]} a {z[2]}"
        else:
            raise Fallo("Di qué `columna` o qué `fila`.", "HECHURA_NADA", 400)
        self._guarda(hoja)
        return f"{self._aqui(hoja)}{dicho}, {'a la vista' if ver else 'ocultas'}"

    def _unir(self, c) -> str:
        from .edita_excel import _coloca, _corto
        hoja, p = self._hoja(c), ""
        z, p = zona(c.get("rango"), hoja), hoja.pieza.prefijo
        if z[:2] == z[2:]:
            raise Fallo("Di más de una celda, como A1:D1.", "EDITA_CELDA", 400)
        if any(not (u[2] < z[0] or u[0] > z[2] or u[3] < z[1] or u[1] > z[3]) for u in hoja.unidas):
            raise Fallo("Ahí ya hay celdas combinadas: sepáralas antes.", "EDITA_UNIDAS", 409)
        fuera = [(f, k) for f, k in self._celdas(hoja, z) if (f, k) != z[:2] and hoja.valor(f, k) not in (None, "")]
        if fuera and not c.get("aunque_borre"):
            raise Fallo("Al combinar, Excel solo guarda la primera celda, y se perdería: " + _corto(", ".join(f"{letras(k)}{f} ({self.libro._dice(hoja, f, k, hoja.valor(f, k))})" for f, k in fuera[:6]), 200)
                        + ". Si da igual, `aunque_borre`.", "EDITA_UNIDAS", 409)
        if fuera:
            _coloca(hoja, {(f, k): f'<{p}c r="{letras(k)}{f}" s="{hoja.celdas[f, k].attrs.get("s", "0")}"/>'.encode() for f, k in fuera})
            hoja = type(hoja)(self.libro, hoja.nombre, hoja.parte)
        todas = [*hoja.unidas, z]
        self._pon(hoja.pieza, "mergeCells", f'<{p}mergeCells count="{len(todas)}">' + "".join(f'<{p}mergeCell ref="{dicha(u)}"/>' for u in todas) + f"</{p}mergeCells>")
        self._guarda(hoja)
        return f"{self._aqui(hoja)}combinadas {dicha(z)}"

    def _separar(self, c) -> str:
        hoja = self._hoja(c)
        z, p = zona(c.get("rango"), hoja), hoja.pieza.prefijo
        quedan = [u for u in hoja.unidas if u[2] < z[0] or u[0] > z[2] or u[3] < z[1] or u[1] > z[3]]
        if len(quedan) == len(hoja.unidas):
            raise Fallo("Ahí no hay celdas combinadas.", "HECHURA_NADA", 404)
        self._pon(hoja.pieza, "mergeCells", f'<{p}mergeCells count="{len(quedan)}">' + "".join(f'<{p}mergeCell ref="{dicha(u)}"/>' for u in quedan) + f"</{p}mergeCells>" if quedan else None)
        self._guarda(hoja)
        return f"{self._aqui(hoja)}separadas las celdas de {dicha(z)}"

    # ───── Ver y filtrar ─────

    def _inmovilizar(self, c) -> str:
        hoja = self._hoja(c, protegida=False)
        p, quita = hoja.pieza.prefijo, c.get("quita") is True
        f, k = (1, 1) if quita else zona(c.get("celda") or "A2", hoja, "celda")[:2]
        vistas = hoja.pieza.raiz.hijo("sheetViews")
        suya = vistas.hijo("sheetView") if vistas is not None else None
        propios = {k_: v for k_, v in (suya.attrs if suya is not None else {}).items() if k_ != "topLeftCell"} or {"workbookViewId": "0"}
        panel = ""
        if (f, k) != (1, 1):
            cual = "bottomRight" if f > 1 and k > 1 else "bottomLeft" if f > 1 else "topRight"
            panel = f'<{p}pane' + (f' xSplit="{k - 1}"' if k > 1 else "") + (f' ySplit="{f - 1}"' if f > 1 else "") + f' topLeftCell="{letras(k)}{f}" activePane="{cual}" state="frozen"/><{p}selection pane="{cual}"/>'
        self._pon(hoja.pieza, "sheetViews", f"<{p}sheetViews><{p}sheetView " + " ".join(f'{a}="{x(v)}"' for a, v in propios.items()) + (f">{panel}</{p}sheetView>" if panel else "/>") + f"</{p}sheetViews>")
        self._guarda(hoja)
        return self._aqui(hoja) + ("sin nada inmovilizado" if (f, k) == (1, 1) else "quedan fijas al bajar " + " y ".join(t for t in (("la fila 1" if f == 2 else f"las filas 1 a {f - 1}") if f > 1 else "",
                                   ("la columna A" if k == 2 else f"las columnas A a {letras(k - 1)}") if k > 1 else "") if t))

    def _filtro(self, c) -> str:
        hoja = self._hoja(c)
        p = hoja.pieza.prefijo
        if c.get("quita") is True:
            escondidas = [n for n, fila in hoja.filas.items() if fila.attrs.get("hidden") in ("1", "true")] if hoja.pieza.raiz.hijo("autoFilter") is not None else []
            for n in escondidas:
                _atributos(hoja.pieza, hoja.filas[n], {"hidden": None})
            self._pon(hoja.pieza, "autoFilter", None)
            self._guarda(hoja)
            self._nombre("_xlnm._FilterDatabase", hoja.nombre, None)
            return f"{self._aqui(hoja)}sin filtro"
        if any(clase == "table" for clase, _ in self.paquete.enlaces(hoja.parte).values()):
            raise Fallo("Esa hoja ya lleva una tabla de Excel, que trae sus propios filtros.", "HECHURA_YA", 409)
        z = zona(c.get("rango") or f"A1:{letras(max(1, hoja.ancha))}{max(1, hoja.ultima)}", hoja)
        self._pon(hoja.pieza, "autoFilter", f'<{p}autoFilter ref="{dicha(z)}"/>')
        self._guarda(hoja)
        self._nombre("_xlnm._FilterDatabase", hoja.nombre, _con_hoja(hoja.nombre, _fija(z)), oculto=True)
        return f"{self._aqui(hoja)}filtros en la fila {z[0]}, de {letras(z[1])} a {letras(z[3])}"

    def _condicional(self, c) -> str:
        from . import redacta
        hoja = self._hoja(c)
        si, p = str(c.get("si") or "").strip().lower(), hoja.pieza.prefijo
        z = zona(c.get("rango"), hoja)
        previas = [int(r.attrs.get("priority", 0)) for h in hoja.pieza.raiz.hijos if h.nombre == "conditionalFormatting" for r in h.hijos if r.attrs.get("priority", "").isdigit()]
        n, primera = max(previas, default=0) + 1, f"{letras(z[1])}{z[0]}"

        def valor(v):
            dicho = str(v if v is not None else "").strip()
            if not dicho:
                raise Fallo("Hace falta con qué se compara, en `valor`.", "EDITA_TEXTO", 400)
            if dicho.startswith("="):
                limpia = redacta.formula(dicho)
                if limpia is None:
                    raise Fallo("Esa fórmula no la puedo poner.", "EDITA_FORMULA", 422)
                return limpia
            llano = dicho.replace(",", ".") if re.fullmatch(r"-?\d+,\d+", dicho) else dicho
            return llano if re.fullmatch(r"-?\d+(\.\d+)?", llano) else '"' + dicho.replace('"', '""') + '"'
        if c.get("quita") is True:
            quitadas = [h for h in hoja.pieza.raiz.hijos if h.nombre == "conditionalFormatting" and any(self._toca(t, z, hoja) for t in h.attrs.get("sqref", "").split())]
            for h in quitadas:
                hoja.pieza.cambia(h.ini, h.fin, b"")
            self._guarda(hoja)
            return f"{self._aqui(hoja)}quitados {len(quitadas)} formatos condicionales de {dicha(z)}"
        if si in ("escala", "barras"):
            tono = color(c.get("fondo"), "fondo") or ("5B9BD5" if si == "barras" else "F8696B")
            limites = f'<{p}cfvo type="min"/><{p}cfvo type="max"/>'
            regla = (f'<{p}cfRule type="dataBar" priority="{n}"><{p}dataBar>{limites}<{p}color rgb="FF{tono}"/></{p}dataBar></{p}cfRule>' if si == "barras" else
                     f'<{p}cfRule type="colorScale" priority="{n}"><{p}colorScale>{limites}<{p}color rgb="FFFFFFFF"/><{p}color rgb="FF{tono}"/></{p}colorScale></{p}cfRule>')
        else:
            estilos = Estilos(self.libro)
            d = estilos.condicional(c)
            if si in SI:
                dos = f"<{p}formula>{x(valor(c.get('valor2')))}</{p}formula>" if si == "entre" else ""
                regla = f'<{p}cfRule type="cellIs" dxfId="{d}" priority="{n}" operator="{SI[si]}"><{p}formula>{x(valor(c.get("valor")))}</{p}formula>{dos}</{p}cfRule>'
            elif si == "contiene":
                dicho = str(c.get("valor") or "").strip().replace('"', '""')
                if not dicho:
                    raise Fallo("Hace falta el texto, en `valor`.", "EDITA_TEXTO", 400)
                regla = f'<{p}cfRule type="containsText" dxfId="{d}" priority="{n}" operator="containsText" text="{x(dicho)}"><{p}formula>{x(f"NOT(ISERROR(SEARCH({chr(34)}{dicho}{chr(34)},{primera})))")}</{p}formula></{p}cfRule>'
            elif si == "repetidos":
                regla = f'<{p}cfRule type="duplicateValues" dxfId="{d}" priority="{n}"/>'
            elif si == "vacia":
                regla = f'<{p}cfRule type="containsBlanks" dxfId="{d}" priority="{n}"><{p}formula>LEN(TRIM({primera}))=0</{p}formula></{p}cfRule>'
            elif si == "formula":
                limpia = redacta.formula("=" + str(c.get("valor") or "").strip().lstrip("="))
                if limpia is None:
                    raise Fallo(f"Esa fórmula no la puedo poner. Se escribe para la primera celda ({primera}), como =$D2>100.", "EDITA_FORMULA", 422)
                regla = f'<{p}cfRule type="expression" dxfId="{d}" priority="{n}"><{p}formula>{x(limpia)}</{p}formula></{p}cfRule>'
            else:
                raise Fallo("`si` es una de estas: " + ", ".join((*SI, "contiene", "repetidos", "vacia", "formula", "escala", "barras")) + ".", "HECHURA_EN", 400)
            estilos.guarda()
        self._pon(hoja.pieza, "conditionalFormatting", f'<{p}conditionalFormatting sqref="{dicha(z)}">{regla}</{p}conditionalFormatting>', otro=True)
        self._guarda(hoja)
        return f"{self._aqui(hoja)}{dicha(z)} se marca solo: {si.replace('_', ' o ')} {c.get('valor') or ''}".rstrip()

    @staticmethod
    def _toca(dicho: str, z, hoja) -> bool:
        u = zona(dicho, hoja)
        return not (u[2] < z[0] or u[0] > z[2] or u[3] < z[1] or u[1] > z[3])

    def _lista(self, c) -> str:
        """Un desplegable en unas celdas: con los valores que se digan, o los de un trozo del libro."""
        hoja = self._hoja(c)
        z, p = zona(c.get("rango"), hoja), hoja.pieza.prefijo
        suyas = hoja.pieza.raiz.hijo("dataValidations")
        quedan = [h for h in (suyas.hijos if suyas is not None else []) if h.nombre == "dataValidation" and not any(self._toca(t, z, hoja) for t in h.attrs.get("sqref", "").split())]
        hay = len([h for h in suyas.hijos if h.nombre == "dataValidation"]) if suyas is not None else 0
        crudo = b"".join(hoja.pieza.bytes_de(h) for h in quedan)
        if c.get("quita") is True:
            if len(quedan) == hay:
                raise Fallo("Ahí no hay ninguna lista.", "HECHURA_NADA", 404)
            dicho = f"sin lista en {dicha(z)}"
        else:
            valores = [str(v).strip() for v in c.get("valores") or [] if str(v).strip()]
            if c.get("de"):
                nombre, _, sitio = str(c["de"]).rpartition("!")
                otra = self.libro.hoja(self.libro.cual(nombre.strip("'"))) if nombre else hoja
                fuente = _con_hoja(otra.nombre, _fija(zona(sitio, otra, "de"))) if nombre else _fija(zona(sitio, otra, "de"))
            elif valores:
                if any("," in v for v in valores) or len(",".join(valores)) > 250:
                    raise Fallo("Con comas, o tan larga, la lista tiene que estar escrita en celdas: ponlas en una hoja y di cuáles en `de`.", "HECHURA_LISTA", 409)
                fuente = '"' + ",".join(valores).replace('"', '""') + '"'
            else:
                raise Fallo("Di los `valores`, o de qué celdas salen en `de`.", "EDITA_VALORES", 400)
            crudo += f'<{p}dataValidation type="list" allowBlank="1" showInputMessage="1" showErrorMessage="1" sqref="{dicha(z)}"><{p}formula1>{x(fuente)}</{p}formula1></{p}dataValidation>'.encode()
            quedan.append(None)
            dicho = f"desplegable en {dicha(z)}: {', '.join(valores[:8]) if valores else c['de']}"
        self._pon(hoja.pieza, "dataValidations", f'<{p}dataValidations count="{len(quedan)}">'.encode() + crudo + f"</{p}dataValidations>".encode() if quedan else None)
        self._guarda(hoja)
        return self._aqui(hoja) + dicho

    # ───── Copiar y ordenar: salen como cambios de celdas ─────

    def _una_copia(self, hoja, f: int, k: int, nf: int, nk: int, a_hoja: str) -> dict:
        sitio = {"hoja": a_hoja, "celda": f"{letras(nk)}{nf}", "_estilo": hoja.celdas[f, k].attrs.get("s", "0") if (f, k) in hoja.celdas else "0"}
        if (f, k) in hoja.formulas:
            try:
                return {**sitio, "_formula": cuentas.desplaza(hoja.formulas[f, k], nf - f, nk - k)}
            except cuentas.NoSe as exc:
                raise Fallo(f"La fórmula de {letras(k)}{f} no la sé copiar a otro sitio: hazlo en Excel.", "EDITA_FORMULA", 409) from exc
        v = hoja.valor(f, k)
        return {**sitio, "_valor": str(v) if isinstance(v, cuentas.Mal) else v}

    def copiar(self, c) -> tuple[list[dict], str]:
        hoja = self._hoja(c, protegida=False)
        a_hoja = self._hoja({"hoja": c.get("a_hoja") or hoja.nombre})
        z, d = zona(c.get("rango"), hoja), zona(c.get("a"), a_hoja, "a")
        alto, ancho = z[2] - z[0] + 1, z[3] - z[1] + 1
        filas, cols = max(alto, d[2] - d[0] + 1), max(ancho, d[3] - d[1] + 1)
        filas, cols = filas - filas % alto, cols - cols % ancho
        if filas * cols > 5000:
            raise Fallo("Son demasiadas celdas de una vez.", "EDITA_GRANDE", 413)
        if any(self._toca(dicha(u), (d[0], d[1], d[0] + filas - 1, d[1] + cols - 1), a_hoja) for u in a_hoja.unidas):
            raise Fallo("En el destino hay celdas combinadas: sepáralas antes.", "EDITA_UNIDAS", 409)
        sale = [self._una_copia(hoja, z[0] + i % alto, z[1] + j % ancho, d[0] + i, d[1] + j, a_hoja.nombre) for i in range(filas) for j in range(cols)
                if (a_hoja is not hoja or (z[0] + i % alto, z[1] + j % ancho) != (d[0] + i, d[1] + j))]
        return sale, f"{self._aqui(hoja)}copiado {dicha(z)} en {dicha((d[0], d[1], d[0] + filas - 1, d[1] + cols - 1))}" + (f" de «{a_hoja.nombre}»" if a_hoja is not hoja else "") + ", con sus fórmulas y su aspecto"

    def ordenar(self, c) -> tuple[list[dict], str]:
        hoja = self._hoja(c)
        z = zona(c.get("rango") or f"A1:{letras(max(1, hoja.ancha))}{max(1, hoja.ultima)}", hoja)
        k = zona(c.get("columna"), hoja, "columna")[1]
        if not z[1] <= k <= z[3]:
            raise Fallo("Esa columna está fuera de lo que se ordena.", "EDITA_COLUMNA", 400)
        desde = z[0] + (c.get("cabecera") is not False)
        ultima = hoja.valor(z[2], z[1])
        fin = z[2] - (isinstance(ultima, str) and re.match(r"(?i)\s*(sub)?total|suma\b", ultima) is not None)
        if fin <= desde:
            raise Fallo("Ahí no hay varias filas que ordenar.", "HECHURA_NADA", 404)
        if any(self._toca(dicha(u), (desde, z[1], fin, z[3]), hoja) for u in hoja.unidas):
            raise Fallo("Hay celdas combinadas en medio: así Excel tampoco ordena. Sepáralas antes.", "EDITA_UNIDAS", 409)

        def clave(f):
            v = hoja.valor(f, k)
            v = cuentas._texto(v) if isinstance(v, cuentas.Mal) else v
            return (0, v, "") if isinstance(v, (int, float)) and not isinstance(v, bool) else (1, 0, str(v).casefold())
        llenas, vacias = [f for f in range(desde, fin + 1) if hoja.valor(f, k) not in (None, "")], [f for f in range(desde, fin + 1) if hoja.valor(f, k) in (None, "")]
        orden = sorted(llenas, key=clave, reverse=c.get("descendente") is True) + vacias      # las vacias, siempre al final
        fuera = [f"{letras(cc)}{f}" for (f, cc), t in hoja.formulas.items() if not (desde <= f <= fin and z[1] <= cc <= z[3]) for m in filas_excel.TROZO.finditer(t)
                 if m["sitio"] and not m["hoja"] and ":" not in m["sitio"] and self._toca(m["sitio"], (desde, z[1], fin, z[3]), hoja)]
        if fuera:
            self.notas.append(f"{', '.join(dict.fromkeys(fuera[:6]))} usa{'n' if len(set(fuera)) > 1 else ''} una celda suelta de lo ordenado, y ahora ahí hay otro dato: compruébalo.")
        sale = [self._una_copia(hoja, f, cc, desde + i, cc, hoja.nombre) for i, f in enumerate(orden) if f != desde + i for cc in range(z[1], z[3] + 1)]
        if len(sale) > 20_000:
            raise Fallo("Son demasiadas celdas de una vez.", "EDITA_GRANDE", 413)
        return sale, f"{self._aqui(hoja)}ordenado {dicha((desde, z[1], fin, z[3]))} por la columna {letras(k)}" + (", de mayor a menor" if c.get("descendente") is True else "") + (f"; la fila {z[2]}, del total, se queda" if fin < z[2] else "")

    # ───── Hojas ─────

    def _nombre_libre(self, dicho, salvo: str = "") -> str:
        nombre = " ".join(str(dicho or "").split())
        if not nombre or len(nombre) > 31 or re.search(r"[\\/*?:\[\]]", nombre) or nombre[0] == "'" or nombre[-1] == "'":
            raise Fallo("El nombre de una hoja lleva hasta 31 letras, sin \\ / * ? : [ ].", "HOJA_NOMBRE", 400)
        if any(n.casefold() == nombre.casefold() and n != salvo for n, _ in self.libro.nombres_hojas):
            raise Fallo(f"Ya hay una hoja «{nombre}».", "HOJA_NOMBRE", 409)
        return nombre

    def _otra_parte(self, molde: str) -> str:
        n = 1
        while self.paquete.hay(parte := molde.format(n)):
            n += 1
        return parte

    def _de_libro(self, hojas: list[dict], viejas: list[str], cambia=None) -> None:
        """La lista de hojas, escrita otra vez; los nombres que son de una hoja la siguen por su numero."""
        pieza = Pieza(self.paquete.lee(self.libro.parte), filas_excel._S())
        p, caja = pieza.prefijo, pieza.raiz.hijo("sheets")
        pieza.cambia(caja.ini, caja.fin, f"<{p}sheets>" + "".join(f"<{p}sheet " + " ".join(f'{k}="{x(v)}"' for k, v in h.items()) + "/>" for h in hojas) + f"</{p}sheets>")
        nuevas = [h["name"] for h in hojas]
        for n in (pieza.raiz.hijo("definedNames") or pieza.raiz).hijos:
            if n.nombre != "definedName":
                continue
            suya = n.attrs.get("localSheetId", "")
            if suya.isdigit() and int(suya) < len(viejas):
                nombre = (cambia or {}).get(viejas[int(suya)], viejas[int(suya)])
                if nombre not in nuevas:
                    pieza.cambia(n.ini, n.fin, b"")
                    continue
                if str(nuevas.index(nombre)) != suya:
                    _atributos(pieza, n, {"localSheetId": str(nuevas.index(nombre))})
        for v in (pieza.raiz.hijo("bookViews") or pieza.raiz).hijos:
            if v.nombre == "workbookView" and (v.attrs.get("activeTab") or v.attrs.get("firstSheet")):
                _atributos(pieza, v, {"activeTab": "0", "firstSheet": "0"})
        self.paquete.pon(self.libro.parte, pieza.hecha())
        for i, (_, parte) in enumerate(self.libro.nombres_hojas):      # una sola queda marcada, o se escribiria en varias a la vez
            if "worksheets" in parte and self.paquete.hay(parte) and b"tabSelected" in self.paquete.lee(parte):
                hoja = Pieza(self.paquete.lee(parte), filas_excel._S())
                for v in (hoja.raiz.hijo("sheetViews") or hoja.raiz).hijos:
                    if v.nombre == "sheetView" and v.attrs.get("tabSelected"):
                        _atributos(hoja, v, {"tabSelected": None})
                self.paquete.pon(parte, hoja.hecha())

    def _lista_hojas(self) -> list[dict]:
        return [dict(n.attrs) for n in self.libro.pieza.raiz.hijo("sheets").hijos if n.nombre == "sheet"]

    def _anade(self, nombre: str, parte: str, detras: str | None) -> None:
        self.paquete.tipo_de("/" + parte, "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
        rid = self.paquete.enlaza(self.libro.parte, "worksheet", parte)
        hojas = self._lista_hojas()
        clave = next((k for h in hojas for k in h if k.endswith(":id")), "r:id")
        nueva = {"name": nombre, "sheetId": str(max(int(h.get("sheetId", 0)) for h in hojas) + 1), clave: rid}
        sitio = next((i + 1 for i, h in enumerate(hojas) if h["name"] == detras), len(hojas))
        self._de_libro([*hojas[:sitio], nueva, *hojas[sitio:]], [h["name"] for h in hojas])

    def _hoja_nueva(self, c) -> str:
        nombre = self._nombre_libre(c.get("nombre"))
        carpeta = self.libro.parte.rpartition("/")[0]
        parte = self._otra_parte((carpeta + "/" if carpeta else "") + "worksheets/sheet{}.xml")
        self.paquete.pon(parte, f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="{filas_excel._S()[0]}"><sheetData></sheetData></worksheet>'.encode())
        self._anade(nombre, parte, self.libro.cual(c["detras_de"]) if c.get("detras_de") else None)
        return f"hoja nueva «{nombre}»"

    def _hoja_nombre(self, c) -> str:
        hoja = self._hoja(c, protegida=False)
        nombre = self._nombre_libre(c.get("nombre"), hoja.nombre)
        self._renombra(hoja.nombre, nombre)
        hojas = self._lista_hojas()
        viejas = [h["name"] for h in hojas]
        self._de_libro([{**h, "name": nombre} if h["name"] == hoja.nombre else h for h in hojas], viejas, {hoja.nombre: nombre})
        return f"la hoja «{hoja.nombre}» ahora es «{nombre}», y las fórmulas la siguen"

    def _renombra(self, viejo: str, nuevo: str, partes=None) -> None:
        """En todas las formulas, el nombre de una hoja por otro."""
        def pon(texto):
            def una(m):
                if not m["sitio"] or not m["hoja"] or m["hoja"].startswith(("[", "'[")):
                    return m[0]
                llano = m["hoja"][1:-1].replace("''", "'") if m["hoja"].startswith("'") else m["hoja"]
                return _con_hoja(nuevo, m["sitio"]) if llano.casefold() == viejo.casefold() else m[0]
            return filas_excel.TROZO.sub(una, texto)
        for parte in partes or [p for p in dict.fromkeys([*self.paquete.nombres, *self.paquete.nuevas]) if p.endswith(".xml") and re.search(r"/(worksheets|charts|tables|chartsheets)/", p) or p == self.libro.parte]:
            if not self.paquete.hay(parte):
                continue
            pieza = Pieza(self.paquete.lee(parte), filas_excel._S())
            for n in filas_excel._todos(pieza.raiz):
                if filas_excel._local(n) in ("f", "formula", "formula1", "formula2", "definedName", "calculatedColumnFormula") and not n.hijos and n.dentro != n.fin:
                    texto = pieza.texto(n)
                    if (otro := pon(texto)) != texto:
                        filas_excel._texto_de(pieza, n, otro)
                elif filas_excel._local(n) == "hyperlink" and n.attrs.get("location") and (otro := pon(n.attrs["location"])) != n.attrs["location"]:
                    _atributos(pieza, n, {"location": otro})
            if pieza.cambios:
                self.paquete.pon(parte, pieza.hecha())
        if partes is None:
            for parte in [p for p in self.paquete.nombres if "/pivotCache/" in p and "Definition" in p and p.endswith(".xml")]:
                self.paquete.pon(parte, re.sub(rb'(<\w*:?worksheetSource\b[^>]*\bsheet=)"' + re.escape(x(viejo).encode()) + rb'"', lambda m: m[1] + b'"' + x(nuevo).encode() + b'"', self.paquete.lee(parte)))
            self.libro.pieza = Pieza(self.paquete.lee(self.libro.parte), filas_excel._S())

    def _hoja_copia(self, c) -> str:
        hoja = self._hoja(c, protegida=False)
        nombre = self._nombre_libre(c.get("nombre") or f"{hoja.nombre[:27]} (2)")
        lleva = self.paquete.enlaces(hoja.parte)
        if any(clase == "pivotTable" for clase, _ in lleva.values()):
            raise Fallo("Esa hoja lleva una tabla dinámica: cópiala en Excel.", "FILAS_DINAMICA", 409)
        suyas: list[str] = []
        parte = self._duplica(hoja.parte, suyas)
        self._renombra(hoja.nombre, nombre, suyas)      # lo que se nombraba a si mismo (un grafico suyo) mira ahora la copia
        self._anade(nombre, parte, hoja.nombre)
        return f"copiada la hoja «{hoja.nombre}» en «{nombre}»"

    def _duplica(self, parte: str, suyas: list[str]) -> str:
        """Una pieza y lo que cuelga solo de ella: sus dibujos, sus graficos, sus tablas. Las fotos se comparten."""
        crudo = self.paquete.lee(parte)
        raiz, clase = posixpath.splitext(parte)
        nueva = self._otra_parte(re.sub(r"\d+$", "", raiz).replace("{", "").replace("}", "") + "{}" + clase)
        self.paquete.pon(nueva, crudo)
        suyas.append(nueva)
        if (tipo := re.search(rb'<\w*:?Override\b[^>]*PartName="/' + re.escape(parte.encode()) + rb'"[^>]*>', self.paquete.lee("[Content_Types].xml"))) and (cual := re.search(rb'ContentType="([^"]+)"', tipo[0])):
            self.paquete.tipo_de("/" + nueva, cual[1].decode())
        carpeta, _, solo = parte.rpartition("/")
        rels = f"{carpeta}/_rels/{solo}.rels"
        if self.paquete.hay(rels):
            suyo = self.paquete.lee(rels)
            for _, (que, destino) in self.paquete.enlaces(parte).items():
                if que not in ("drawing", "chart", "table", "comments", "vmlDrawing", "chartStyle", "chartColorStyle") or not self.paquete.hay(destino):
                    continue
                otro = self._duplica(destino, suyas)
                if que == "table":
                    self._otra_tabla(otro)
                viejo, nuevo = posixpath.basename(destino).encode(), posixpath.basename(otro).encode()
                suyo = re.sub(rb'(Target="[^"]*?)' + re.escape(viejo) + rb'"', lambda m: m[1] + nuevo + b'"', suyo)      # noqa: B023
            self.paquete.pon(f"{carpeta}/_rels/{posixpath.basename(nueva)}.rels", suyo)
        return nueva

    def _otra_tabla(self, parte: str) -> None:
        todas = [Pieza(self.paquete.lee(p), filas_excel._S()).raiz.attrs for p in dict.fromkeys([*self.paquete.nombres, *self.paquete.nuevas]) if "/tables/" in p and p.endswith(".xml") and self.paquete.hay(p)]
        pieza, usados = Pieza(self.paquete.lee(parte), filas_excel._S()), {str(t.get("displayName") or t.get("name")).casefold() for t in todas}
        base, n = pieza.raiz.attrs.get("displayName") or pieza.raiz.attrs.get("name") or "Tabla", 2
        while f"{base}_{n}".casefold() in usados:
            n += 1
        _atributos(pieza, pieza.raiz, {"id": str(max(_entero(t.get("id")) for t in todas) + 1), "name": f"{base}_{n}", "displayName": f"{base}_{n}"})
        self.paquete.pon(parte, pieza.hecha())

    def _usan(self, nombre: str) -> list[str]:
        sale = []
        for otra, parte in self.libro.nombres_hojas:
            if otra != nombre and "worksheets" in parte and self.paquete.hay(parte):
                sale += [f"{otra}!{letras(k)}{f}" for (f, k), t in self.libro.hoja(otra).formulas.items() if filas_excel.reescribe(t, otra, nombre, lambda _s: "?") != t]
        return sale

    def _hoja_quitar(self, c) -> str:
        hoja = self._hoja(c, protegida=False)
        hojas = self._lista_hojas()
        if sum(h.get("state", "visible") == "visible" for h in hojas if h["name"] != hoja.nombre) < 1:
            raise Fallo("Es la única hoja a la vista: un Excel necesita una.", "HOJA_NOMBRE", 409)
        usan = self._usan(hoja.nombre)
        if usan and not c.get("aunque_borre"):
            raise Fallo(f"Hay fórmulas que usan esa hoja y darían error: {', '.join(usan[:8])}" + (f" y {len(usan) - 8} más" if len(usan) > 8 else "") + ". Si da igual, `aunque_borre`.", "HOJA_USADA", 409)
        for otra, parte in self.libro.nombres_hojas if usan else ():
            if otra == hoja.nombre or "worksheets" not in parte or not self.paquete.hay(parte):
                continue
            pieza = Pieza(self.paquete.lee(parte), filas_excel._S())
            for n in filas_excel._todos(pieza.raiz):
                if filas_excel._local(n) in ("f", "formula", "formula1", "formula2") and not n.hijos and n.dentro != n.fin and (t := pieza.texto(n)) != (o := filas_excel.reescribe(t, otra, hoja.nombre, lambda _s: "#REF!").replace(_con_hoja(hoja.nombre, "#REF!"), "#REF!").replace(hoja.nombre + "!#REF!", "#REF!")):
                    filas_excel._texto_de(pieza, n, o)
            if pieza.cambios:
                self.paquete.pon(parte, pieza.hecha())
        self._de_libro([h for h in hojas if h["name"] != hoja.nombre], [h["name"] for h in hojas])
        pieza = Pieza(self.paquete.lee(self.libro.parte), filas_excel._S())
        for n in (pieza.raiz.hijo("definedNames") or pieza.raiz).hijos:
            if n.nombre == "definedName" and filas_excel.reescribe(pieza.texto(n), "", hoja.nombre, lambda _s: "?") != pieza.texto(n):
                pieza.cambia(n.ini, n.fin, b"")
        self.paquete.pon(self.libro.parte, pieza.hecha())
        carpeta, _, solo = self.libro.parte.rpartition("/")
        rels = f"{carpeta}/_rels/{solo}.rels" if carpeta else f"_rels/{solo}.rels"
        suya = Pieza(self.paquete.lee(rels), ("http://schemas.openxmlformats.org/package/2006/relationships",))
        rid = next(i for i, (_, d) in self.paquete.enlaces(self.libro.parte).items() if d == hoja.parte)
        for n in suya.raiz.hijos:
            if n.attrs.get("Id") == rid:
                suya.cambia(n.ini, n.fin, b"")
        self.paquete.pon(rels, suya.hecha())
        self.paquete.quita(hoja.parte)
        suyos = f"{hoja.parte.rpartition('/')[0]}/_rels/{hoja.parte.rpartition('/')[2]}.rels"
        if self.paquete.hay(suyos):
            self.paquete.quita(suyos)
        self.paquete.pon("[Content_Types].xml", re.sub(rb'<\w*:?Override\b[^>]*PartName="/' + re.escape(hoja.parte.encode()) + rb'"[^>]*/>', b"", self.paquete.lee("[Content_Types].xml")))
        return f"quitada la hoja «{hoja.nombre}»" + (f"; dan error {len(usan)} fórmulas que la usaban" if usan else "")

    def _hoja_mover(self, c) -> str:
        hoja, hojas = self._hoja(c, protegida=False), self._lista_hojas()
        suya = next(h for h in hojas if h["name"] == hoja.nombre)
        resto = [h for h in hojas if h is not suya]
        if c.get("detras_de"):
            detras = self.libro.cual(c["detras_de"])
            sitio = next((i + 1 for i, h in enumerate(resto) if h["name"] == detras), len(resto))
        else:
            sitio = min(max(0, _entero(c.get("posicion"), 1) - 1), len(resto))
        self._de_libro([*resto[:sitio], suya, *resto[sitio:]], [h["name"] for h in hojas])
        return f"la hoja «{hoja.nombre}» va la {sitio + 1}.ª"

    def _hoja_ocultar(self, c) -> str:
        hoja, hojas, ver = self._hoja(c, protegida=False), self._lista_hojas(), c.get("quita") is True
        if not ver and sum(h.get("state", "visible") == "visible" for h in hojas if h["name"] != hoja.nombre) < 1:
            raise Fallo("Es la única hoja a la vista: un Excel necesita una.", "HOJA_NOMBRE", 409)
        nuevas = [{**{k: v for k, v in h.items() if k != "state"}, **({} if ver else {"state": "hidden"})} if h["name"] == hoja.nombre else h for h in hojas]
        orden = ("name", "sheetId", "state")
        self._de_libro([dict(sorted(h.items(), key=lambda kv: orden.index(kv[0]) if kv[0] in orden else 9)) for h in nuevas], [h["name"] for h in hojas])
        return f"la hoja «{hoja.nombre}», {'a la vista' if ver else 'oculta'}"

    # ───── Graficos e impresion ─────

    def _nombre(self, clave: str, hoja: str, vale: str | None, oculto: bool = False) -> None:
        """Un nombre de los que Excel guarda para si (area de impresion, titulos, filtro), de una hoja."""
        pieza = Pieza(self.paquete.lee(self.libro.parte), filas_excel._S())
        p, raiz, n = pieza.prefijo, pieza.raiz, [h for h, _ in self.libro.nombres_hojas].index(hoja)
        caja = raiz.hijo("definedNames")
        quedan = [pieza.bytes_de(h) for h in (caja.hijos if caja is not None else []) if h.nombre == "definedName" and not (h.attrs.get("name") == clave and h.attrs.get("localSheetId") == str(n))]
        if vale:
            quedan.append(f'<{p}definedName name="{clave}" localSheetId="{n}"{" hidden=" + chr(34) + "1" + chr(34) if oculto else ""}>{x(vale)}</{p}definedName>'.encode())
        nuevo = f"<{p}definedNames>".encode() + b"".join(quedan) + f"</{p}definedNames>".encode() if quedan else b""
        if caja is not None:
            pieza.cambia(caja.ini, caja.fin, nuevo)
        elif nuevo:
            detras = next(h for h in reversed(raiz.hijos) if h.nombre in ORDEN_LIBRO and ORDEN_LIBRO.index(h.nombre) < ORDEN_LIBRO.index("definedNames"))
            pieza.cambia(detras.fin, detras.fin, nuevo)
        self.paquete.pon(self.libro.parte, pieza.hecha())

    def _grafico(self, c) -> str:
        hoja = self._hoja(c, protegida=False)
        z = zona(c.get("rango"), hoja)
        aparte = zona(c["nombres"], hoja, "nombres")[1] if c.get("nombres") else 0
        cats, series = datos_de_grafico(self.libro, hoja, z, str(c.get("clase") or "columnas"), c.get("cabecera") is not False, aparte)
        crudo = grafico.xml(str(c.get("clase") or "columnas"), str(c.get("titulo") or "").strip()[:200], cats, series,
                            (str(c.get("eje_x") or "")[:80], str(c.get("eje_y") or "")[:80]), c.get("etiquetas") is True, [t for t in (color(v, "colores") for v in c.get("colores") or []) if t])
        carpeta = posixpath.dirname(posixpath.dirname(hoja.parte))
        suyo = self._otra_parte(posixpath.join(carpeta, "charts/chart{}.xml"))
        self.paquete.pon(suyo, crudo)
        self.paquete.tipo_de("/" + suyo, grafico.TIPO)
        en = self._hoja({"hoja": c.get("a_hoja") or hoja.nombre})
        donde = zona(c["celda"], en, "celda")[:2] if c.get("celda") else (z[0], z[3] + 2) if en.nombre == hoja.nombre else (2, 2)
        ancho, alto = cifra(c.get("ancho"), "ancho", 3, 60) or 15, cifra(c.get("alto"), "alto", 2, 50) or 8
        dibujo = next((d for clase, d in self.paquete.enlaces(en.parte).values() if clase == "drawing"), "")
        if not dibujo:
            dibujo = self._otra_parte(posixpath.join(carpeta, "drawings/drawing{}.xml"))
            self.paquete.pon(dibujo, f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<xdr:wsDr xmlns:xdr="{LIBRE}" xmlns:a="{grafico.A}"></xdr:wsDr>'.encode())
            self.paquete.tipo_de("/" + dibujo, "application/vnd.openxmlformats-officedocument.drawing+xml")
            rid = self.paquete.enlaza(en.parte, "drawing", dibujo)
            self._pon(en.pieza, "drawing", f'<{en.pieza.prefijo}drawing xmlns:r="{OFICINA}" r:id="{rid}"/>')
            self._guarda(en)
        rid = self.paquete.enlaza(dibujo, "chart", suyo)
        pieza = Pieza(self.paquete.lee(dibujo), (LIBRE,))
        n = 1 + max([1, *(int(v) for v in re.findall(rb'cNvPr\b[^>]*?\bid="(\d{1,8})"', pieza.crudo))])
        marco = (f'<xdr:oneCellAnchor xmlns:xdr="{LIBRE}" xmlns:a="{grafico.A}"><xdr:from><xdr:col>{donde[1] - 1}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{donde[0] - 1}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
                 f'<xdr:ext cx="{round(ancho * CM)}" cy="{round(alto * CM)}"/><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{n}" name="Gráfico {n}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
                 f'<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="{grafico.C}"><c:chart xmlns:c="{grafico.C}" xmlns:r="{OFICINA}" r:id="{rid}"/></a:graphicData></a:graphic></xdr:graphicFrame>'
                 '<xdr:clientData/></xdr:oneCellAnchor>')
        if pieza.raiz.dentro == pieza.raiz.fin:
            pieza.cambia(pieza.raiz.ini, pieza.raiz.fin, pieza.crudo[pieza.raiz.ini:pieza.raiz.fin - 2] + f">{marco}</{pieza.raiz.crudo}>".encode())
        else:
            pieza.cambia(pieza.raiz.cierra, pieza.raiz.cierra, marco)
        self.paquete.pon(dibujo, pieza.hecha())
        from .edita_excel import Libro
        otra = Hechura(Libro(self.paquete))
        if otra._hoja({"hoja": en.nombre}, protegida=False).pieza.raiz.hijo("pageSetup") is None:      # nadie habia decidido como se imprime: que no salga partido
            otra._imprimir({"hoja": en.nombre, "orientacion": "horizontal", "cabe_a_lo_ancho": True})
            self.notas.append(f"«{en.nombre}» se imprime ahora en horizontal y a lo ancho de una hoja, para que el gráfico no salga cortado.")
        return f"{self._aqui(en)}{grafico.dicho(c)} con {dicha(z)}" + (f" de «{hoja.nombre}»" if en.nombre != hoja.nombre else "") + f", en {letras(donde[1])}{donde[0]} ({len(series)} {'serie' if len(series) == 1 else 'series'})"

    def _quitar_grafico(self, c) -> str:
        hoja = self._hoja(c, protegida=False)
        dibujo = next((d for clase, d in self.paquete.enlaces(hoja.parte).values() if clase == "drawing"), "")
        pieza = Pieza(self.paquete.lee(dibujo), (LIBRE,)) if dibujo else None
        suyos = [n for n in pieza.raiz.hijos if grafico.C.encode() in pieza.bytes_de(n)] if pieza else []
        cual = _entero(c.get("numero"), 1) or 1
        if not 1 <= cual <= len(suyos):
            raise Fallo(f"Esa hoja tiene {len(suyos)} gráficos: di cuál en `numero`." if suyos else "Esa hoja no tiene gráficos.", "GRAFICO_NADA", 404)
        pieza.cambia(suyos[cual - 1].ini, suyos[cual - 1].fin, b"")
        self.paquete.pon(dibujo, pieza.hecha())
        return f"{self._aqui(hoja)}quitado el gráfico {cual}"

    def _imprimir(self, c) -> str:
        """Como sale en papel: la hoja, que quepa a lo ancho, que trozo, y que filas se repiten."""
        hoja, dicho = self._hoja(c, protegida=False), []
        p = hoja.pieza.prefijo
        gira, papel = str(c.get("orientacion") or "").strip().lower(), str(c.get("papel") or "").strip().lower()
        if gira and gira not in ("vertical", "horizontal") or papel and papel not in PAPEL:
            raise Fallo(f"`orientacion` es vertical u horizontal, y `papel` uno de estos: {', '.join(PAPEL)}.", "HECHURA_EN", 400)
        if c.get("margenes"):                     # antes que la hoja: es el orden en que Excel los quiere
            suyos = c["margenes"] if isinstance(c["margenes"], list) else [c["margenes"]]
            suyos = [cifra(m, "margenes", 0, 10) for m in suyos]
            suyos = suyos * 4 if len(suyos) == 1 else suyos
            if len(suyos) != 4 or None in suyos:
                raise Fallo("`margenes` son cuatro, en cm: arriba, derecha, abajo, izquierda. O uno para los cuatro.", "HECHURA_CIFRA", 400)
            t, r, b, i = (f"{m / 2.54:.4f}" for m in suyos)
            self._pon(hoja.pieza, "pageMargins", f'<{p}pageMargins left="{i}" right="{r}" top="{t}" bottom="{b}" header="0.3" footer="0.3"/>')
            dicho.append("márgenes cambiados")
        cabe = c.get("cabe_a_lo_ancho")
        if gira or papel or isinstance(cabe, bool):
            suyo = hoja.pieza.raiz.hijo("pageSetup")
            attrs = {k: v for k, v in (suyo.attrs if suyo is not None else {}).items() if not k.endswith(":id")}
            if gira:
                attrs["orientation"] = {"vertical": "portrait", "horizontal": "landscape"}[gira]
                dicho.append(gira)
            if papel:
                attrs["paperSize"] = str(PAPEL[papel])
                dicho.append("papel " + papel)
            if isinstance(cabe, bool):
                attrs = {k: v for k, v in attrs.items() if k not in ("scale", "fitToWidth", "fitToHeight")} | ({"fitToWidth": "1", "fitToHeight": "0"} if cabe else {})
                propio = hoja.pieza.raiz.hijo("sheetPr")
                self._pon(hoja.pieza, "sheetPr", con(hoja.pieza, propio, "sheetPr", ("tabColor", "outlinePr", "pageSetUpPr"), {"pageSetUpPr": f'<{p}pageSetUpPr fitToPage="1"/>'.encode() if cabe else None}))
                dicho.append("todas las columnas en una hoja de ancho" if cabe else "a su tamaño")
            self._pon(hoja.pieza, "pageSetup", f"<{p}pageSetup " + " ".join(f'{k}="{x(v)}"' for k, v in attrs.items()) + "/>")
        if hoja.pieza.cambios:
            self._guarda(hoja)
        if c.get("rango"):
            z = zona(c["rango"], hoja)
            self._nombre("_xlnm.Print_Area", hoja.nombre, _con_hoja(hoja.nombre, _fija(z)))
            dicho.append(f"solo {dicha(z)}")
        if c.get("fila"):
            z = zona(c["fila"], None, "fila")
            self._nombre("_xlnm.Print_Titles", hoja.nombre, _con_hoja(hoja.nombre, f"${z[0]}:${z[2]}"))
            dicho.append(f"la{'s filas' if z[2] > z[0] else ' fila'} {z[0]}{f' a {z[2]}' if z[2] > z[0] else ''} arriba de cada página")
        if not dicho:
            raise Fallo("Di `orientacion`, `papel`, `cabe_a_lo_ancho`, `margenes`, `rango` o la `fila` que se repite.", "HECHURA_NADA", 400)
        return f"{self._aqui(hoja)}al imprimir: " + ", ".join(dicho)
