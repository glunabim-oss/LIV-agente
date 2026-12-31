"""La forma de un Word: colores, letra, parrafos, columnas y celdas de una tabla, la pagina, el indice, las notas.

`edita_word` cambia lo que dice el documento; esto, como se ve y como esta montado. Las reglas son las mismas: se toca
solo el trozo que se pide, cada elemento va en su orden, y ante algo que no se puede hacer sin riesgo se dice.
"""
from __future__ import annotations

import re

from . import grafico, hechura, imagen_word, redacta
from .cirugia import Nodo, Pieza, x
from .errores import Fallo
from .hechura import cifra, color, con

QUE = ("aspecto", "columna", "quitar_columna", "quitar_tabla", "unir", "mover", "salto", "pagina", "margen", "indice", "enlace", "nota", "comentario", "grafico", "quitar_grafico")
EN = ("coloreadas", "tablas", "cabeceras", "titulos", "texto", "documento")
JC = {"izquierda": "left", "centro": "center", "derecha": "right", "justificado": "both"}
ALTURA = {"arriba": "top", "centro": "center", "abajo": "bottom"}
PAPEL = {"a4": (11906, 16838), "a3": (16838, 23811), "carta": (12240, 15840), "oficio": (12240, 18720)}
CM = 567                           # veinteavos de punto en un centimetro

ORDEN_RPR = tuple("ins del moveFrom moveTo rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color "
                  "spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange".split())
ORDEN_PPR = tuple("pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct "
                  "topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection "
                  "textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange".split())
ORDEN_TCPR = tuple("cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark cellIns cellDel cellMerge tcPrChange".split())
ORDEN_TRPR = tuple("cnfStyle divId gridBefore gridAfter wBefore wAfter cantSplit trHeight tblHeader tblCellSpacing jc hidden ins del trPrChange".split())
ORDEN_TBLPR = tuple("tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook "
                    "tblCaption tblDescription tblPrChange".split())
ORDEN_SECT = tuple("headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg "
                   "textDirection bidi rtlGutter docGrid printerSettings sectPrChange".split())
LADOS = ("top", "left", "bottom", "right", "insideH", "insideV")
LETRA = ("color", "letra", "tamano", "negrita", "cursiva", "subrayado", "tachado", "resaltado")
PARRAFO = ("alinea", "interlineado", "antes", "despues", "sangria")
CELDA = ("fondo", "vertical")
TABLA = ("bordes", "ancho", "repite_cabecera")


def _dato(n: Nodo | None, nombre: str) -> str:
    return next((v for k, v in n.attrs.items() if k.split(":")[-1] == nombre), "") if n is not None else ""


def _entero(dicho, defecto: int = 0) -> int:
    try:
        return int(str(dicho).strip())
    except (TypeError, ValueError):
        return defecto


def _si(n: Nodo | None) -> bool:
    return n is not None and _dato(n, "val") not in ("0", "false", "off", "none")


def _colorido(shd: Nodo | None) -> str:
    """El fondo de una celda, o vacio si no tiene ninguno que se vea."""
    if shd is None:
        return ""
    fondo, trama = _dato(shd, "fill").upper(), _dato(shd, "val")
    if re.fullmatch(r"[0-9A-F]{6}", fondo) and fondo != "FFFFFF":
        return fondo
    return "D9D9D9" if trama.startswith(("pct", "solid")) and fondo != "FFFFFF" else ""


class Hechura:
    def __init__(self, doc):
        self.doc, self.paquete = doc, doc.paquete
        self.con_indice = False

    def hace(self, que: str, c: dict) -> str:
        return getattr(self, "_" + que)(c)

    # ───── De que se habla ───────────────────────────────────────

    def _tablas(self, pieza: Pieza) -> list[Nodo]:
        return list((pieza.raiz.hijo("body") or pieza.raiz).todos("tbl", sin=("tbl", "p", "del")))

    def _elige(self, pieza: Pieza, c) -> list[tuple[int, Nodo]]:
        """Las tablas que se dicen: una por su numero, o todas."""
        todas = self._tablas(pieza)
        if not todas:
            raise Fallo("Ese Word no tiene tablas.", "EDITA_TABLA", 404)
        n = _entero(c.get("tabla"))
        if n and not 1 <= n <= len(todas):
            raise Fallo(f"Hay {len(todas)} tablas: di cuál en `tabla`, contando desde 1.", "EDITA_TABLA", 404)
        return [(n, todas[n - 1])] if n else list(enumerate(todas, 1))

    @staticmethod
    def _filas(tabla: Nodo) -> list[Nodo]:
        return list(tabla.todos("tr", sin=("tbl", "tr")))

    @staticmethod
    def _rejilla(fila: Nodo) -> list[tuple[Nodo, int, int]]:
        """Sus celdas, con la columna en que empieza cada una y cuantas ocupa."""
        pr, k, sale = fila.hijo("trPr"), 1, []
        if pr is not None:
            k += _entero(_dato(pr.hijo("gridBefore"), "val"))
        for celda in fila.todos("tc", sin=("tbl", "tc")):
            suya = celda.hijo("tcPr")
            ocupa = max(1, _entero(_dato(suya.hijo("gridSpan"), "val"), 1)) if suya is not None else 1
            sale.append((celda, k, ocupa))
            k += ocupa
        return sale

    def _es_titulo(self, p: Nodo) -> int:
        """El nivel del titulo, 0 si es el del documento, o -1 si no es titulo."""
        pr = p.hijo("pPr")
        if pr is None:
            return -1
        suyo = _dato(pr.hijo("pStyle"), "val")
        nombre = next((n for n, dentro in self.doc.estilos().items() if dentro == suyo), "") if suyo else ""
        if m := re.fullmatch(r"heading (\d)", nombre):
            return int(m[1])
        if nombre == "title":
            return 0
        nivel = _dato(pr.hijo("outlineLvl"), "val")
        return int(nivel) + 1 if nivel.isdigit() and int(nivel) < 9 else -1

    # ───── Aspecto ───────────────────────────────────────────────

    def _aspecto(self, c) -> str:
        pide = [k for k in (*LETRA, *PARRAFO, *CELDA, *TABLA) if c.get(k) not in (None, "")]
        if not pide:
            raise Fallo("Hace falta qué aspecto: " + ", ".join((*CELDA, *LETRA, *PARRAFO, *TABLA)) + ".", "HECHURA_NADA", 400)
        en = str(c.get("en") or "").strip().lower()
        if en and en not in EN:
            raise Fallo(f"`en` es una de estas: {', '.join(EN)}.", "HECHURA_EN", 400)
        if c.get("busca"):
            return self._de_un_texto(c, pide)
        if not en:
            en = "tablas" if c.get("tabla") or c.get("fila") or c.get("columna") or set(pide) <= {*CELDA, *TABLA} else ""
        if not en:
            raise Fallo("Di a qué: `busca` con el texto, o `en` (" + ", ".join(EN) + ").", "HECHURA_EN", 400)
        if en in ("coloreadas", "tablas", "cabeceras"):
            return self._de_tablas(c, en, pide)
        if set(pide) & {*CELDA, *TABLA}:
            raise Fallo("`fondo`, `vertical`, `bordes`, `ancho` y `repite_cabecera` son de las tablas.", "HECHURA_EN", 400)
        nivel, hechos = _entero(c.get("nivel"), -1), 0
        for parte in [self.doc.parte, *(self.doc.margenes if en == "documento" else [])]:
            if not self.paquete.hay(parte):
                continue
            pieza = self.doc.pieza(parte)
            for p in list(self.doc._parrafos(pieza)):
                suyo = self._es_titulo(p) if parte == self.doc.parte else -1
                if en == "titulos" and (suyo < 0 or nivel >= 0 and suyo != nivel) or en == "texto" and (suyo >= 0 or p.sube("tbl") is not None):
                    continue
                self._viste(pieza, p, c)
                hechos += 1
            self.doc._guarda(parte, pieza)
        if not hechos:
            raise Fallo("Ese Word no tiene títulos con su estilo: di el texto de cada uno en `busca`." if en == "titulos" else "Ahí no hay texto.", "HECHURA_NADA", 404)
        dicho = {"titulos": "los títulos", "texto": "el texto", "documento": "todo el documento"}[en]
        return f"{self._dice(c, pide)}: {dicho} ({hechos} {'párrafo' if hechos == 1 else 'párrafos'})"

    @staticmethod
    def _dice(c, pide) -> str:
        nombres = {"color": "letra de color", "letra": "tipo de letra", "tamano": "tamaño", "alinea": "alineado", "despues": "espacio después", "antes": "espacio antes", "sangria": "sangría",
                   "repite_cabecera": "cabecera repetida en cada página"}
        return ", ".join(f"{nombres.get(k, k)} {'sí' if c[k] is True else 'no' if c[k] is False else c[k]}" for k in pide)

    def _propiedades(self, pieza: Pieza, c) -> dict:
        """Lo que se pide de la letra, en el lenguaje de Word."""
        p, sale = pieza.prefijo, {}
        a = p or "w:"
        if (tono := color(c.get("color"))) is not None:
            sale["color"] = f'<{p}color {a}val="{tono or "auto"}"/>'
        if c.get("letra"):
            letra = " ".join(str(c["letra"]).split())
            if not re.fullmatch(r"[\w .\-]{1,40}", letra):
                raise Fallo("Ese no es el nombre de un tipo de letra.", "HECHURA_LETRA", 400)
            sale["rFonts"] = f'<{p}rFonts {a}ascii="{x(letra)}" {a}hAnsi="{x(letra)}" {a}eastAsia="{x(letra)}" {a}cs="{x(letra)}"/>'
        if (mide := cifra(c.get("tamano"), "tamano", 4, 200)) is not None:
            sale["sz"], sale["szCs"] = (f'<{p}{n} {a}val="{round(mide * 2)}"/>' for n in ("sz", "szCs"))
        for clave, nombres in (("negrita", ("b", "bCs")), ("cursiva", ("i", "iCs")), ("tachado", ("strike",))):
            if isinstance(c.get(clave), bool):
                sale.update({n: f"<{p}{n}/>" if c[clave] else f'<{p}{n} {a}val="0"/>' for n in nombres})
        if isinstance(c.get("subrayado"), bool):
            sale["u"] = f'<{p}u {a}val="{"single" if c["subrayado"] else "none"}"/>'
        if (fondo := color(c.get("resaltado"), "resaltado")) is not None:
            sale["shd"], sale["highlight"] = f'<{p}shd {a}val="clear" {a}color="auto" {a}fill="{fondo}"/>' if fondo else None, None
        return {k: v.encode() if v is not None else None for k, v in sale.items()}

    def _del_parrafo(self, pieza: Pieza, pr: Nodo | None, c) -> dict:
        p, sale = pieza.prefijo, {}
        a = p or "w:"
        if c.get("alinea"):
            suyo = str(c["alinea"]).strip().lower()
            if suyo not in JC:
                raise Fallo("Se alinea a la izquierda, centro, derecha o justificado.", "IMAGEN_ALINEA", 400)
            sale["jc"] = f'<{p}jc {a}val="{JC[suyo]}"/>'.encode()
        lineas, antes, despues = cifra(c.get("interlineado"), "interlineado", 0.7, 4), cifra(c.get("antes"), "antes", 0, 200), cifra(c.get("despues"), "despues", 0, 200)
        if any(v is not None for v in (lineas, antes, despues)):
            hay = {k.split(":")[-1]: v for k, v in (pr.hijo("spacing").attrs if pr is not None and pr.hijo("spacing") is not None else {}).items()}
            if lineas is not None:
                hay |= {"line": str(round(lineas * 240)), "lineRule": "auto"}
            for clave, valor in (("before", antes), ("after", despues)):
                if valor is not None:
                    hay[clave] = str(round(valor * 20))
                    hay.pop(clave + "Autospacing", None)
                    hay.pop(clave + "Lines", None)
            sale["spacing"] = (f"<{p}spacing " + " ".join(f'{a}{k}="{x(v)}"' for k, v in hay.items()) + "/>").encode()
        if (sangria := cifra(c.get("sangria"), "sangria", 0, 15)) is not None:
            hay = {k.split(":")[-1]: v for k, v in (pr.hijo("ind").attrs if pr is not None and pr.hijo("ind") is not None else {}).items()}
            hay.pop("start", None)
            hay["left"] = str(round(sangria * CM))
            sale["ind"] = (f"<{p}ind " + " ".join(f'{a}{k}="{x(v)}"' for k, v in hay.items()) + "/>").encode()
        return sale

    def _runs(self, p: Nodo):
        return p.todos("r", sin=("p", "del", "moveFrom", "Fallback", "mc:Fallback", "txbxContent"))

    def _viste(self, pieza: Pieza, p: Nodo, c, fuerza: str = "") -> None:
        """Un parrafo entero: sus letras, su marca (de ahi sale el color del numero o la vineta) y como va puesto."""
        letra = self._propiedades(pieza, c)
        if fuerza:
            letra["color"] = f'<{pieza.prefijo}color {pieza.prefijo or "w:"}val="{fuerza}"/>'.encode()
        pr = p.hijo("pPr")
        suyo = self._del_parrafo(pieza, pr, c)
        if letra:
            suyo["rPr"] = con(pieza, pr.hijo("rPr") if pr is not None else None, "rPr", ORDEN_RPR, letra)
            for r in self._runs(p):
                self._pinta(pieza, r, letra)
        if suyo:
            nuevo = con(pieza, pr, "pPr", ORDEN_PPR, suyo)
            if pr is not None:
                pieza.cambia(pr.ini, pr.fin, nuevo)
            elif p.dentro == p.fin:
                pieza.cambia(p.ini, p.fin, pieza.crudo[p.ini:p.fin - 2].rstrip() + b">" + nuevo + f"</{p.crudo}>".encode())
            else:
                pieza.cambia(p.dentro, p.dentro, nuevo)

    def _pinta(self, pieza: Pieza, r: Nodo, letra: dict) -> None:
        if r.dentro == r.fin:
            return
        pr = r.hijo("rPr")
        nuevo = con(pieza, pr, "rPr", ORDEN_RPR, letra)
        pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (r.dentro, r.dentro)), nuevo)

    # ── un trozo de texto

    def _trozos(self, pieza: Pieza, p: Nodo, a: int, b: int, hace) -> None:
        """Los tramos de letra de [a, b), partidos justo ahi. `hace(run, crudo)` devuelve el de dentro, cambiado."""
        from .edita_word import Letras
        letras = Letras(pieza, p)
        dentro: dict[int, set] = {}
        runs: dict[int, Nodo] = {}
        for nodo, i in letras.de[a:b]:
            self.doc._libre(nodo)
            r = nodo.sube("r")
            runs[r.ini] = r
            dentro.setdefault(nodo.ini, set()).add(i)
        for r in runs.values():
            abre, pr = pieza.crudo[r.ini:r.dentro], r.hijo("rPr")
            propio, grupos = pieza.bytes_de(pr) if pr is not None else b"", []

            def mete(va: bool, crudo: bytes):
                if grupos and grupos[-1][0] == va:
                    grupos[-1][1].append(crudo)
                else:
                    grupos.append((va, [crudo]))
            for h in r.hijos:
                if h is pr:
                    continue
                if h.nombre != "t" or h.ini not in dentro:
                    mete(h.ini in dentro, pieza.bytes_de(h))
                    continue
                texto, i = pieza.texto(h), 0
                while i < len(texto):
                    va, j = i in dentro[h.ini], i
                    while j < len(texto) and (j in dentro[h.ini]) == va:
                        j += 1
                    mete(va, f'<{pieza.prefijo}t xml:space="preserve">{x(texto[i:j])}</{pieza.prefijo}t>'.encode())
                    i = j
            cierra = f"</{r.crudo}>".encode()
            pieza.cambia(r.ini, r.fin, b"".join(hace(pr, abre, b"".join(t), cierra) if va else abre + propio + b"".join(t) + cierra for va, t in grupos))

    def _hallados(self, c):
        """Donde sale lo que se busca: (parte, numero de parrafo, desde, hasta). En el cuerpo; si no esta, arriba o abajo."""
        from .edita_word import _corto, _sin_adorno
        busca = str(c.get("busca") or "")
        for dicho in dict.fromkeys((busca, _sin_adorno(busca))):
            for partes in ([self.doc.parte], self.doc.margenes):
                sitios = [(p, *s) for p in partes for s in self.doc._sitios(p, dicho)]
                if len(sitios) > 1 and not c.get("todas"):
                    raise Fallo(f"«{_corto(busca, 50)}» sale {len(sitios)} veces: di más texto de alrededor, o `todas`.", "EDITA_VARIOS", 409)
                if sitios:
                    return sitios
        raise self.doc._no_esta(busca)

    def _de_un_texto(self, c, pide) -> str:
        from .edita_word import _corto, Letras
        if "fondo" in pide:                                    # en un texto, el fondo es resaltarlo
            c, pide = {**c, "resaltado": c["fondo"]}, [k if k != "fondo" else "resaltado" for k in pide]
        if set(pide) & {*CELDA, *TABLA}:
            raise Fallo("`vertical`, `bordes`, `ancho` y `repite_cabecera` son de una tabla: di cuál en `tabla`.", "HECHURA_EN", 400)
        sitios = self._hallados(c)
        solo_letra = {k: v for k, v in c.items() if k in LETRA}
        for parte in {s[0] for s in sitios}:
            for i in sorted({s[1] for s in sitios if s[0] == parte}):
                pieza = self.doc.pieza(parte)
                p = list(self.doc._parrafos(pieza))[i]
                tramos = sorted((a, b) for pa, j, a, b in sitios if (pa, j) == (parte, i))
                largo = len(Letras(pieza, p).texto)
                pr = p.hijo("pPr")
                if (suyo := self._del_parrafo(pieza, pr, c)) or tramos == [(0, largo)] and set(pide) & set(LETRA):
                    if tramos == [(0, largo)]:                 # el parrafo entero: tambien su marca
                        self._viste(pieza, p, c)
                        self.doc._guarda(parte, pieza)
                        continue
                    nuevo = con(pieza, pr, "pPr", ORDEN_PPR, suyo)
                    pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (p.dentro, p.dentro)), nuevo)
                    self.doc._guarda(parte, pieza)
                    if not solo_letra:
                        continue
                for a, b in reversed(tramos):                  # de atras adelante: cada uno sobre el documento ya cambiado
                    pieza = self.doc.pieza(parte)
                    p = list(self.doc._parrafos(pieza))[i]
                    letra = self._propiedades(pieza, solo_letra)
                    self._trozos(pieza, p, a, b, lambda pr, abre, dentro, cierra: abre + con(pieza, pr, "rPr", ORDEN_RPR, letra) + dentro + cierra)      # noqa: B023
                    self.doc._guarda(parte, pieza)
        return f"{self._dice(c, pide)}: «{_corto(c['busca'], 60)}»" + (f" · {len(sitios)} veces" if len(sitios) > 1 else "")

    # ── tablas

    def _del_estilo(self, tabla: Nodo):
        """Lo que el estilo de la tabla pinta en cada celda: (fila, columna, filas, columnas) -> (fondo, letra)."""
        pr = tabla.hijo("tblPr")
        suyo = _dato(pr.hijo("tblStyle"), "val") if pr is not None else ""
        donde = self.doc.sueltos.get("styles")
        if not suyo or not donde or not self.paquete.hay(donde):
            return lambda *_: ("", "")
        if not hasattr(self, "_de_tabla"):
            self._de_tabla = {_dato(n, "styleId"): n for n in self.doc.pieza(donde).raiz.hijos if n.nombre == "style" and _dato(n, "type") == "table"}
        fondos, letras, vistos = {}, {}, set()
        while suyo in self._de_tabla and suyo not in vistos:
            vistos.add(suyo)
            estilo = self._de_tabla[suyo]
            for cual, n in [("wholeTable", estilo), *((_dato(h, "type"), h) for h in estilo.hijos if h.nombre == "tblStylePr")]:
                if (tc := n.hijo("tcPr")) is not None and tc.hijo("shd") is not None:
                    fondos.setdefault(cual, _colorido(tc.hijo("shd")))
                if (r := n.hijo("rPr")) is not None and re.fullmatch(r"[0-9A-Fa-f]{6}", _dato(r.hijo("color"), "val")):
                    letras.setdefault(cual, _dato(r.hijo("color"), "val").upper())
            suyo = _dato(estilo.hijo("basedOn"), "val")
        mira = pr.hijo("tblLook")
        bits = _dato(mira, "val")
        bits = int(bits, 16) if re.fullmatch(r"[0-9A-Fa-f]{1,4}", bits) else 0x04A0 if mira is None else 0
        si = lambda nombre, bit: _dato(mira, nombre) in ("1", "true", "on") if _dato(mira, nombre) else bool(bits & bit)      # noqa: E731
        fila1, ultima, col1, colu, sin_h = si("firstRow", 0x20), si("lastRow", 0x40), si("firstColumn", 0x80), si("lastColumn", 0x100), si("noHBand", 0x200)

        def pinta(f, k, filas, columnas):
            va = [*(["firstRow"] if fila1 and f == 1 else []), *(["lastRow"] if ultima and f == filas else []), *(["firstCol"] if col1 and k == 1 else []),
                  *(["lastCol"] if colu and k == columnas else []),
                  *([] if sin_h or fila1 and f == 1 else ["band1Horz" if (f - 1 - fila1) % 2 == 0 else "band2Horz"]), "wholeTable"]
            return next((fondos[v] for v in va if v in fondos), ""), next((letras[v] for v in va if v in letras), "")
        return pinta

    def _de_tablas(self, c, en: str, pide) -> str:
        if set(pide) & set(TABLA) and set(pide) - set(TABLA):          # lo de la tabla entera y lo de sus celdas, uno detras de otro
            return "; ".join(self._de_tablas({k: v for k, v in c.items() if k not in fuera}, en, [k for k in pide if k not in fuera])
                             for fuera in ({*LETRA, *PARRAFO, *CELDA}, set(TABLA)))
        pieza = self.doc.pieza(self.doc.parte)
        tablas = self._elige(pieza, c)
        fondo, viejo = color(c.get("fondo"), "fondo"), str(c.get("en_lugar_de") or "").strip()
        viejo_color = color(viejo, "en_lugar_de") if viejo.lower() not in ("", "todos", "todas") else None
        elegidas, coloridas = [], {}
        for n, tabla in tablas:
            filas, pinta = self._filas(tabla), self._del_estilo(tabla)
            ancho = max((k + o - 1 for f in filas for _, k, o in self._rejilla(f)), default=0)
            for f, fila in enumerate(filas, 1):
                es_cabeza = f == 1 or fila.hijo("trPr") is not None and _si(fila.hijo("trPr").hijo("tblHeader"))
                for celda, k, ocupa in self._rejilla(fila):
                    pr = celda.hijo("tcPr")
                    suyo = pr.hijo("shd") if pr is not None else None
                    de_estilo, letra = pinta(f, k, len(filas), ancho)
                    ahora = _colorido(suyo) if suyo is not None else de_estilo
                    if _entero(c.get("fila")) and f != (_entero(c["fila"]) if _entero(c["fila"]) > 0 else len(filas) + 1 + _entero(c["fila"])):
                        continue
                    if _entero(c.get("columna")) and not k <= _entero(c["columna"]) < k + ocupa:
                        continue
                    if en == "cabeceras" and not es_cabeza or en == "coloreadas" and not ahora or viejo_color and ahora != viejo_color:
                        continue
                    elegidas.append((n, celda, ahora, letra))
                    if ahora:
                        coloridas[ahora] = coloridas.get(ahora, 0) + 1
        if not elegidas and not (set(pide) <= set(TABLA)):
            raise Fallo("En esas tablas no hay ninguna celda con ese color de fondo." if viejo_color else "Esas tablas no tienen ninguna celda con color de fondo: di `en`: «cabeceras» o «tablas»."
                        if en == "coloreadas" else "Esa fila o esa columna no existe en la tabla.", "EDITA_FILA", 404)
        if en == "coloreadas" and fondo is not None and len(coloridas) > 1 and not viejo:
            raise Fallo("Esas tablas tienen celdas de varios colores: " + ", ".join(f"{k} ({n} celdas)" for k, n in coloridas.items()) +
                        ". Di cuál se cambia en `en_lugar_de`, o «todos».", "EDITA_VARIOS", 409)
        legible = 0
        for _, celda, ahora, letra in elegidas:
            suyo = {}
            p = pieza.prefijo
            a = p or "w:"
            if fondo is not None:
                suyo["shd"] = f'<{p}shd {a}val="clear" {a}color="auto" {a}fill="{fondo or "auto"}"/>'.encode()
            if c.get("vertical"):
                if str(c["vertical"]).lower() not in ALTURA:
                    raise Fallo("`vertical` es arriba, centro o abajo.", "HECHURA_EN", 400)
                suyo["vAlign"] = f'<{p}vAlign {a}val="{ALTURA[str(c["vertical"]).lower()]}"/>'.encode()
            if suyo:
                pr = celda.hijo("tcPr")
                pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (celda.dentro, celda.dentro)), con(pieza, pr, "tcPr", ORDEN_TCPR, suyo))
            fuerza = ""
            if fondo is not None and color(c.get("color")) is None:
                fuerza = self._ilegible(celda, letra, fondo)
                legible += bool(fuerza)
            if fuerza or set(pide) & {*LETRA, *PARRAFO}:
                for parrafo in celda.todos("p", sin=("tbl", "p")):
                    self._viste(pieza, parrafo, c, fuerza)
        cuales = {n for n, *_ in elegidas} or {n for n, _ in tablas}
        for n, tabla in tablas:
            if set(pide) & set(TABLA) and n in cuales:
                self._tabla_entera(pieza, tabla, c)
        self.doc._guarda(self.doc.parte, pieza)
        antes = f" (antes {', '.join(coloridas)})" if fondo is not None and coloridas else ""
        numeros = [str(n) for n in sorted(cuales)]
        donde = f"tabla {numeros[0]}" if len(numeros) == 1 else f"tablas {', '.join(numeros[:-1])} y {numeros[-1]}" if len(numeros) < 6 else f"{len(numeros)} tablas"
        return (f"{self._dice(c, pide)}{antes}: {donde}" + (f" ({len(elegidas)} {'celda' if len(elegidas) == 1 else 'celdas'})" if set(pide) - set(TABLA) else "") +
                (f". En {legible} he cambiado también el color de la letra, que no se leía" if legible else ""))

    def _ilegible(self, celda: Nodo, del_estilo: str, fondo: str) -> str:
        """El color que tiene que llevar la letra si el suyo no se lee sobre ese fondo; vacio si se lee, o si es automatico (lo elige Word)."""
        for p in celda.todos("p", sin=("tbl", "p")):
            for r in self._runs(p):
                pr = r.hijo("rPr")
                suyo = _dato(pr.hijo("color"), "val") if pr is not None and pr.hijo("color") is not None else del_estilo
                if re.fullmatch(r"[0-9A-Fa-f]{6}", suyo or "") and not hechura.se_lee(suyo, fondo):
                    return hechura.que_se_lea(fondo)
        return ""

    def _tabla_entera(self, pieza: Pieza, tabla: Nodo, c) -> None:
        p, suyo, pr = pieza.prefijo, {}, tabla.hijo("tblPr")
        a = p or "w:"
        tono = color(c.get("bordes"), "bordes")
        filas = self._filas(tabla)
        if tono is not None:
            lado = (lambda n: f'<{p}{n} {a}val="single" {a}sz="4" {a}space="0" {a}color="{tono}"/>') if tono else (lambda n: f'<{p}{n} {a}val="nil"/>')
            suyo["tblBorders"] = (f"<{p}tblBorders>" + "".join(map(lado, LADOS)) + f"</{p}tblBorders>").encode()
            for fila in filas:                                 # el borde propio de una celda manda sobre el de la tabla: se va
                for celda, *_ in self._rejilla(fila):
                    if b := celda.hijo("tcPr") and celda.hijo("tcPr").hijo("tcBorders"):
                        pieza.cambia(b.ini, b.fin, b"")
        if (ancho := cifra(c.get("ancho"), "ancho", 0.5, 50)) is not None:
            anchos = self._anchos(tabla)
            k = _entero(c.get("columna"))
            if k:
                if k > len(anchos):
                    raise Fallo(f"Esa tabla tiene {len(anchos)} columnas.", "EDITA_COLUMNA", 404)
                anchos[k - 1] = round(ancho * CM)
            else:
                total = sum(anchos)
                anchos = [max(100, round(v * ancho * CM / total)) for v in anchos]
            self._pon_anchos(pieza, tabla, anchos, suyo)
        if suyo:
            pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (tabla.dentro, tabla.dentro)), con(pieza, pr, "tblPr", ORDEN_TBLPR, suyo))
        if isinstance(c.get("repite_cabecera"), bool) and filas:
            suya = filas[0].hijo("trPr")
            nuevo = con(pieza, suya, "trPr", ORDEN_TRPR, {"tblHeader": f"<{p}tblHeader/>".encode() if c["repite_cabecera"] else None})
            antes = filas[0].hijo("tblPrEx")
            pieza.cambia(*((suya.ini, suya.fin) if suya is not None else (antes.fin, antes.fin) if antes is not None else (filas[0].dentro, filas[0].dentro)), nuevo)

    def _anchos(self, tabla: Nodo) -> list[int]:
        rejilla = tabla.hijo("tblGrid")
        anchos = [_entero(_dato(g, "w")) for g in rejilla.hijos if g.nombre == "gridCol"] if rejilla is not None else []
        cuantas = max((k + o - 1 for f in self._filas(tabla) for _, k, o in self._rejilla(f)), default=0)
        medio = sum(anchos) // len(anchos) if sum(anchos) else 9000 // max(1, cuantas)
        return [v or medio for v in anchos[:cuantas]] + [medio] * (cuantas - len(anchos))

    def _pon_anchos(self, pieza: Pieza, tabla: Nodo, anchos: list[int], de_tabla: dict, ya=()) -> None:
        p = pieza.prefijo
        a = p or "w:"
        rejilla = tabla.hijo("tblGrid")
        nueva = (f"<{p}tblGrid>" + "".join(f'<{p}gridCol {a}w="{v}"/>' for v in anchos) + f"</{p}tblGrid>").encode()
        if rejilla is not None:
            pieza.cambia(rejilla.ini, rejilla.fin, nueva)
        else:
            sitio = tabla.hijo("tblPr").fin if tabla.hijo("tblPr") is not None else tabla.dentro
            pieza.cambia(sitio, sitio, nueva)
        de_tabla["tblW"] = f'<{p}tblW {a}w="{sum(anchos)}" {a}type="dxa"/>'.encode()
        for fila in self._filas(tabla):
            for celda, k, ocupa in self._rejilla(fila):
                if celda.ini in ya:
                    continue
                pr = celda.hijo("tcPr")
                w = pr.hijo("tcW") if pr is not None else None
                suyo = f'<{p}tcW {a}w="{sum(anchos[k - 1:k - 1 + ocupa])}" {a}type="dxa"/>'.encode()
                if w is not None and not any(d <= w.ini < h for d, h, *_ in pieza.cambios if h > d):
                    pieza.cambia(w.ini, w.fin, suyo)
                elif pr is None and not any(d == h == celda.dentro for d, h, *_ in pieza.cambios):
                    pieza.cambia(celda.dentro, celda.dentro, f"<{p}tcPr>".encode() + suyo + f"</{p}tcPr>".encode())

    # ───── Columnas, celdas unidas, quitar una tabla ─────────────

    def _una_tabla(self, pieza: Pieza, c) -> tuple[int, Nodo]:
        elegidas = self._elige(pieza, c)
        if len(elegidas) > 1:
            raise Fallo(f"Hay {len(elegidas)} tablas: di cuál en `tabla`, contando desde 1.", "EDITA_TABLA", 404)
        return elegidas[0]

    def _columna(self, c) -> str:
        """Una columna nueva detras de la que se dice; sin decirla, la ultima. Copia el aspecto de la de al lado."""
        pieza = self.doc.pieza(self.doc.parte)
        n, tabla = self._una_tabla(pieza, c)
        filas, anchos = self._filas(tabla), self._anchos(tabla)
        detras = _entero(c.get("columna"), len(anchos)) if c.get("columna") not in (None, "") else len(anchos)
        if not 0 <= detras <= len(anchos):
            raise Fallo(f"Esa tabla tiene {len(anchos)} columnas.", "EDITA_COLUMNA", 404)
        valores = [str(v if v is not None else "") for v in c.get("valores") or []]
        if len(valores) > len(filas):
            raise Fallo(f"Esa tabla tiene {len(filas)} filas, contando la cabecera, y me das {len(valores)} valores.", "EDITA_VALORES", 400)
        total = sum(anchos)
        nueva = total // (len(anchos) + 1)
        anchos = [round(v * (total - nueva) / total) for v in anchos]
        anchos.insert(detras, nueva)
        p, de_tabla = pieza.prefijo, {}
        a = p or "w:"
        for f, fila in enumerate(filas):
            celdas = self._rejilla(fila)
            if not celdas:
                continue
            valor, sitio = valores[f] if f < len(valores) else "", None
            for celda, k, ocupa in celdas:
                pr = celda.hijo("tcPr")
                desde, extra = k + (k > detras), ocupa
                if k <= detras < k + ocupa - 1:                # la nueva cae dentro de una celda unida: la unida crece
                    extra, sitio = ocupa + 1, False
                suyo = {"tcW": f'<{p}tcW {a}w="{sum(anchos[desde - 1:desde - 1 + extra])}" {a}type="dxa"/>'.encode()}
                if extra != ocupa:
                    suyo["gridSpan"] = f'<{p}gridSpan {a}val="{extra}"/>'.encode()
                pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (celda.dentro, celda.dentro)), con(pieza, pr, "tcPr", ORDEN_TCPR, suyo))
            if sitio is False:
                if valor:
                    raise Fallo(f"En la fila {f + 1} hay celdas unidas justo ahí: deja su valor vacío.", "EDITA_UNIDAS", 409)
                continue
            modelo = next((celda for celda, k, o in reversed(celdas) if k + o - 1 <= detras), celdas[0][0])
            crudo = self.doc._celda_con(pieza, modelo, valor, filas, limpia=True)
            suelta = Pieza(self._suelto(pieza, crudo), (self._espacio(pieza),))
            celda = suelta.raiz.hijos[0]
            pr = celda.hijo("tcPr")
            mas = con(suelta, pr, "tcPr", ORDEN_TCPR, {"tcW": f'<{p}tcW {a}w="{nueva}" {a}type="dxa"/>'.encode(), "gridSpan": None, "vMerge": None, "hMerge": None})
            crudo = suelta.crudo[celda.ini:celda.dentro] + mas + suelta.crudo[pr.fin if pr is not None else celda.dentro:celda.fin]
            sitio = next((celda.ini for celda, k, _ in celdas if k > detras), celdas[-1][0].fin)
            pieza.cambia(sitio, sitio, crudo)
        self._pon_anchos(pieza, tabla, anchos, de_tabla, ya={celda.ini for fila in filas for celda, *_ in self._rejilla(fila)})
        pr = tabla.hijo("tblPr")
        pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (tabla.dentro, tabla.dentro)), con(pieza, pr, "tblPr", ORDEN_TBLPR, de_tabla))
        self.doc._guarda(self.doc.parte, pieza)
        return f"tabla {n}: columna nueva" + (f" «{valores[0][:40]}»" if valores else "") + (f" detrás de la {detras}" if 0 < detras < len(anchos) - 1 else " al principio" if not detras else " al final")

    @staticmethod
    def _espacio(pieza: Pieza) -> str:
        return next(v for k, v in pieza.raiz.attrs.items() if k in ("xmlns", "xmlns:" + pieza.prefijo[:-1]) and "wordprocessingml" in v)

    def _suelto(self, pieza: Pieza, crudo: bytes) -> bytes:
        """Un trozo del documento, con los nombres que usa, para poder leerlo solo."""
        nombres = " ".join(f'{k}="{x(v)}"' for k, v in pieza.raiz.attrs.items() if k.startswith("xmlns"))
        return f"<{pieza.prefijo}trozo {nombres}>".encode() + crudo + f"</{pieza.prefijo}trozo>".encode()

    def _quitar_columna(self, c) -> str:
        pieza = self.doc.pieza(self.doc.parte)
        n, tabla = self._una_tabla(pieza, c)
        anchos, cual = self._anchos(tabla), _entero(c.get("columna"))
        if not 1 <= cual <= len(anchos):
            raise Fallo(f"Esa tabla tiene {len(anchos)} columnas: di cuál en `columna`.", "EDITA_COLUMNA", 404)
        if len(anchos) == 1:
            raise Fallo("Es la única columna: para quitar la tabla entera, «quitar_tabla».", "EDITA_COLUMNA", 409)
        total = sum(anchos)
        quedan = anchos[:cual - 1] + anchos[cual:]
        quedan = [round(v * total / sum(quedan)) for v in quedan]
        p, dicho = pieza.prefijo, []
        a = p or "w:"
        for fila in self._filas(tabla):
            celdas = self._rejilla(fila)
            for celda, k, ocupa in celdas:
                if k == cual and ocupa == 1:
                    dicho.append(self.doc._dice_celda(pieza, celda))
                    self.doc._libre(celda)
                    if len(celdas) == 1:
                        pieza.cambia(fila.ini, fila.fin, b"")
                    else:
                        pieza.cambia(celda.ini, celda.fin, b"")
                    continue
                menos = k <= cual < k + ocupa
                desde = k - (k > cual)
                suyo = {"tcW": f'<{p}tcW {a}w="{sum(quedan[desde - 1:desde - 1 + ocupa - menos])}" {a}type="dxa"/>'.encode()}
                if menos:
                    suyo["gridSpan"] = f'<{p}gridSpan {a}val="{ocupa - 1}"/>'.encode() if ocupa > 2 else None
                pr = celda.hijo("tcPr")
                pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (celda.dentro, celda.dentro)), con(pieza, pr, "tcPr", ORDEN_TCPR, suyo))
        de_tabla, pr = {}, tabla.hijo("tblPr")
        self._pon_anchos(pieza, tabla, quedan, de_tabla, ya={celda.ini for fila in self._filas(tabla) for celda, *_ in self._rejilla(fila)})
        pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (tabla.dentro, tabla.dentro)), con(pieza, pr, "tblPr", ORDEN_TBLPR, de_tabla))
        self.doc._guarda(self.doc.parte, pieza)
        return f"tabla {n}: quitada la columna {cual} «{' | '.join(d for d in dicho if d)[:80]}»"

    def _quitar_tabla(self, c) -> str:
        pieza = self.doc.pieza(self.doc.parte)
        n, tabla = self._una_tabla(pieza, c)
        self.doc._libre(tabla)
        filas = self._filas(tabla)
        dicho = " | ".join(self.doc._dice_celda(pieza, k) for k in self.doc._celdas(filas[0])) if filas else ""
        # Una celda o un documento no pueden acabar en tabla: si lo de antes y lo de despues tambien son tablas, queda un parrafo entre ellas.
        hermanos = tabla.padre.hijos
        k = hermanos.index(tabla)
        hueco = 0 < k < len(hermanos) - 1 and hermanos[k - 1].nombre == hermanos[k + 1].nombre == "tbl"
        pieza.cambia(tabla.ini, tabla.fin, f"<{pieza.prefijo}p/>".encode() if hueco else b"")
        self.doc._guarda(self.doc.parte, pieza)
        return f"quitada la tabla {n} («{dicho[:70]}», {len(filas)} filas)"

    def _unir(self, c) -> str:
        """Varias celdas en una. Lo que dijeran las demas se junta en la primera."""
        pieza = self.doc.pieza(self.doc.parte)
        n, tabla = self._una_tabla(pieza, c)
        filas = self._filas(tabla)
        f1, k1 = _entero(c.get("fila")), _entero(c.get("columna"))
        f2, k2 = _entero(c.get("hasta_fila"), f1) or f1, _entero(c.get("hasta_columna"), k1) or k1
        if not (1 <= f1 <= f2 <= len(filas) and 1 <= k1 <= k2 <= len(self._anchos(tabla))) or (f1, k1) == (f2, k2):
            raise Fallo("Di la primera celda (`fila`, `columna`) y la última (`hasta_fila`, `hasta_columna`).", "EDITA_FILA", 400)
        p, dichos, primera = pieza.prefijo, [], None
        a = p or "w:"
        anchos = self._anchos(tabla)
        for f in range(f1, f2 + 1):
            suyas = [(celda, k, o) for celda, k, o in self._rejilla(filas[f - 1]) if k1 <= k <= k2]
            if not suyas or suyas[0][1] != k1 or suyas[-1][1] + suyas[-1][2] - 1 != k2:
                raise Fallo("Ahí ya hay celdas unidas que se salen de ese trozo.", "EDITA_UNIDAS", 409)
            for celda, *_ in suyas:
                self.doc._libre(celda)
                pr = celda.hijo("tcPr")
                if pr is not None and pr.hijo("vMerge") is not None:
                    raise Fallo("Ahí ya hay celdas unidas con las de arriba o abajo.", "EDITA_UNIDAS", 409)
                if (dicho := self.doc._dice_celda(pieza, celda)):
                    dichos.append((celda, dicho))
            guia = suyas[0][0]
            suyo = {"tcW": f'<{p}tcW {a}w="{sum(anchos[k1 - 1:k2])}" {a}type="dxa"/>'.encode(), "gridSpan": f'<{p}gridSpan {a}val="{k2 - k1 + 1}"/>'.encode() if k2 > k1 else None}
            if f2 > f1:
                suyo["vMerge"] = f'<{p}vMerge {a}val="restart"/>'.encode() if f == f1 else f"<{p}vMerge/>".encode()
            pr = guia.hijo("tcPr")
            nuevo = con(pieza, pr, "tcPr", ORDEN_TCPR, suyo)
            if f == f1:
                primera = guia
                pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (guia.dentro, guia.dentro)), nuevo)
            else:
                pieza.cambia(guia.ini, guia.fin, f"<{p}tc>".encode() + nuevo + f"<{p}p/></{p}tc>".encode())
            for celda, *_ in suyas[1:]:
                pieza.cambia(celda.ini, celda.fin, b"")
        suyos = [celda for celda, _ in dichos]
        traidos = b"".join(pieza.crudo[(k.hijo("tcPr").fin if k.hijo("tcPr") is not None else k.dentro):k.cierra] for k in suyos if k is not primera)
        if traidos:
            vacia = primera not in suyos
            desde = (primera.hijo("tcPr").fin if primera.hijo("tcPr") is not None else primera.dentro) if vacia else primera.cierra
            pieza.cambia(desde, primera.cierra, traidos)
        self.doc._guarda(self.doc.parte, pieza)
        return f"tabla {n}: unidas las celdas de la fila {f1}, columna {k1}, a la fila {f2}, columna {k2}"

    # ───── Graficos ─────

    @staticmethod
    def _numero(dicho: str) -> str:
        """«2.400 W» es 2400 y «1,5» es 1.5: como se escriben aqui. Lo que no es una cifra se queda como texto."""
        m = re.fullmatch(r"[^\d\-−]{0,4}([\-−]?\d[\d.,\s]*)\s*(?:%|[^\d]{0,10})", dicho.strip())
        if not m:
            return dicho.strip()
        llano = re.sub(r"\s", "", m[1]).replace("−", "-").rstrip(".,")
        if "," in llano and "." in llano:
            miles = "." if llano.rfind(",") > llano.rfind(".") else ","
            llano = llano.replace(miles, "").replace(",", ".")
        elif re.fullmatch(r"-?[1-9]\d{0,2}([.,]\d{3})+", llano) and llano.count(",") != 1:
            llano = re.sub(r"[.,]", "", llano)
        else:
            llano = llano.replace(",", ".")
        return llano if re.fullmatch(r"-?\d+(\.\d+)?", llano) else dicho.strip()

    def _grafico(self, c) -> str:
        """Un grafico de los que Word deja cambiar: lleva dentro su hoja de Excel. Los datos, de una tabla del documento o dichos."""
        from .cirugia import Paquete
        from .edita_excel import Libro
        from .hechura_excel import datos_de_grafico
        pieza = self.doc.pieza(self.doc.parte)
        tabla, n = None, 0
        if str(c.get("pon") or "").strip():
            filas = [[k.strip() for k in f.strip().strip("|").split("|")] for f in str(c["pon"]).splitlines() if f.strip() and not re.fullmatch(r"[\s|:\-]+", f)]
        else:
            n, tabla = self._una_tabla(pieza, c)
            filas = [[self.doc._dice_celda(pieza, k) for k in self.doc._celdas(f)] for f in self._filas(tabla)]
            if len(filas) > 2 and re.match(r"(?i)\s*(sub)?total", filas[-1][0] if filas[-1] else ""):
                filas.pop()                       # el total no es una barra mas
        if len(filas) < 2 or len(filas[0]) < 2:
            raise Fallo("Hacen falta los datos: en `pon`, una fila por línea (Recinto | Carga, y debajo sus valores), o el número de una `tabla`.", "GRAFICO_NADA", 400)
        ancha = max(map(len, filas))
        quiere = [k.strip().casefold() for k in c.get("valores") or [] if str(k).strip()]      # que columnas, por su nombre
        quedan = [0, *(k for k in range(1, ancha) if not quiere or (filas[0][k] if k < len(filas[0]) else "").strip().casefold() in quiere)]
        limpias = [[(f[k] if k < len(f) else "").replace("|", "/") if k == 0 or i == 0 else self._numero(f[k] if k < len(f) else "") for k in quedan] for i, f in enumerate(filas)]
        libro_crudo = redacta.excel("## Datos\n" + "\n".join(" | ".join(v or " " for v in f) for f in limpias))[0]
        libro = Libro(Paquete(libro_crudo, "Excel"))
        hoja = libro.hoja(libro.nombres_hojas[0][0])
        cats, series = datos_de_grafico(libro, hoja, (1, 1, len(limpias), len(quedan)), str(c.get("clase") or "columnas"))
        paquete, carpeta = self.doc.paquete, self.doc.parte.rpartition("/")[0]
        k = 1
        while paquete.hay(suyo := f"{carpeta}/charts/chart{k}.xml") or paquete.hay(dentro := f"{carpeta}/embeddings/Microsoft_Excel_Sheet{k}.xlsx"):
            k += 1
        paquete.pon(dentro, libro_crudo)
        paquete.tipo("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        paquete.pon(suyo, b"")
        rid = paquete.enlaza(suyo, "package", dentro)
        tonos = [t for t in (color(v, "colores") for v in c.get("colores") or []) if t]
        paquete.pon(suyo, grafico.xml(str(c.get("clase") or "columnas"), str(c.get("titulo") or "").strip()[:200], cats, series, (str(c.get("eje_x") or "")[:80], str(c.get("eje_y") or "")[:80]),
                                      c.get("etiquetas") is True, tonos, rid))
        paquete.tipo_de("/" + suyo, grafico.TIPO)
        rid = paquete.enlaza(self.doc.parte, "chart", suyo)
        hueco = self.doc.imagenes._ancho_hoja(pieza)
        ancho = min(hueco, cifra(c.get("ancho"), "ancho", 3, 60) or 15)
        alto, num = min(24.0, cifra(c.get("alto"), "alto", 2, 50) or ancho * 0.55), self.doc.imagenes._numero()
        if c.get("busca") or tabla is None:
            sitio, dicho = self.doc.imagenes.sitio(pieza, c)
        else:
            sitio, dicho = tabla.fin, f"debajo de la tabla {n}"
        p = pieza.prefijo
        dibujo = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
        pieza.cambia(sitio, sitio, f'<{p}p><{p}pPr><{p}spacing {p}before="120" {p}after="120"/><{p}jc {p}val="center"/></{p}pPr><{p}r><{p}drawing><wp:inline xmlns:wp="{dibujo}" distT="0" distB="0" distL="0" distR="0">'
                     f'<wp:extent cx="{round(ancho * imagen_word.CM)}" cy="{round(alto * imagen_word.CM)}"/><wp:docPr id="{num}" name="Gráfico {num}" descr="{x(str(c.get("titulo") or "Gráfico"))}"/><wp:cNvGraphicFramePr/>'
                     f'<a:graphic xmlns:a="{grafico.A}"><a:graphicData uri="{grafico.C}"><c:chart xmlns:c="{grafico.C}" xmlns:r="{grafico.R}" r:id="{rid}"/></a:graphicData></a:graphic></wp:inline></{p}drawing></{p}r></{p}p>')
        self.doc._guarda(self.doc.parte, pieza)
        return f"{grafico.dicho(c)} {dicho}, con {len(series)} {'serie' if len(series) == 1 else 'series'} de {len(limpias) - 1} datos"

    def _quitar_grafico(self, c) -> str:
        pieza = self.doc.pieza(self.doc.parte)
        suyos = [d for d in pieza.raiz.todos("drawing", sin=imagen_word.FUERA) if grafico.C.encode() in pieza.bytes_de(d)]
        cual = _entero(c.get("numero"), 1) or 1
        if not 1 <= cual <= len(suyos):
            raise Fallo(f"Ese documento tiene {len(suyos)} gráficos: di cuál en `numero`." if suyos else "Ese documento no tiene gráficos.", "GRAFICO_NADA", 404)
        d = suyos[cual - 1]
        self.doc._libre(d)
        r = d.padre
        p = r.padre if r is not None else None
        solo = p is not None and p.nombre == "p" and not any(True for _ in p.todos("t")) and len(list(p.todos("drawing"))) == 1 and not any(True for _ in p.todos("sectPr"))
        fuera = p if solo and len(p.padre.hijos) > 1 else d
        pieza.cambia(fuera.ini, fuera.fin, b"")
        self.doc._guarda(self.doc.parte, pieza)
        return f"quitado el gráfico {cual}"

    # ───── Bloques: mover, y quitar un apartado entero ───────────

    def _bloque(self, pieza: Pieza, busca) -> tuple[list[Nodo], int]:
        cuerpo = pieza.raiz.hijo("body")
        p, _ = self.doc._un_parrafo(pieza, str(busca or ""))
        while p.padre is not cuerpo:
            p = p.padre
            if p is None:
                raise Fallo("Eso no está en el cuerpo del documento.", "EDITA_SITIO", 409)
        return cuerpo.hijos, cuerpo.hijos.index(p)

    def tramo(self, pieza: Pieza, c) -> tuple[int, int, int]:
        """(desde, hasta, cuantos bloques): el parrafo que se dice, hasta otro, o el apartado entero con todo lo que lleva debajo."""
        hijos, i = self._bloque(pieza, c.get("busca"))
        j = i
        if c.get("apartado"):
            nivel = self._es_titulo(hijos[i])
            if nivel < 1:
                raise Fallo("Ese párrafo no es un título con su estilo: di hasta dónde llega, en `hasta`.", "EDITA_SITIO", 409)
            while j + 1 < len(hijos) and hijos[j + 1].nombre != "sectPr" and not 0 <= self._es_titulo(hijos[j + 1]) <= nivel:
                j += 1
        elif c.get("hasta"):
            _, j = self._bloque(pieza, c["hasta"])
            if j < i:
                raise Fallo("`hasta` va antes que `busca`.", "EDITA_SITIO", 400)
        for h in hijos[i:j + 1]:
            self.doc._libre(h)
            if any(True for _ in h.todos("sectPr", sin=("sectPrChange",))):
                raise Fallo("Ahí en medio cambia la sección del documento (otra orientación u otros encabezados): hazlo por partes.", "EDITA_SECCION", 409)
        crudo = pieza.crudo[hijos[i].ini:hijos[j].fin]
        if crudo.count(b'fldCharType="begin"') != crudo.count(b'fldCharType="end"'):
            raise Fallo("Ese trozo corta un campo (un índice, por ejemplo).", "EDITA_CAMPO", 409)
        return hijos[i].ini, hijos[j].fin, j - i + 1

    def _mover(self, c) -> str:
        from .edita_word import _corto
        pieza = self.doc.pieza(self.doc.parte)
        desde, hasta, cuantos = self.tramo(pieza, c)
        if c.get("detras_de"):
            hijos, k = self._bloque(pieza, c["detras_de"])
            if c.get("detras_del_apartado"):
                nivel = self._es_titulo(hijos[k])
                while nivel >= 1 and k + 1 < len(hijos) and hijos[k + 1].nombre != "sectPr" and not 0 <= self._es_titulo(hijos[k + 1]) <= nivel:
                    k += 1
            sitio = hijos[k].fin
        elif c.get("delante_de"):
            hijos, k = self._bloque(pieza, c["delante_de"])
            sitio = hijos[k].ini
        else:
            raise Fallo("Di a dónde va, en `detras_de` o `delante_de`.", "EDITA_SITIO", 400)
        if desde < sitio < hasta:
            raise Fallo("Ese sitio está dentro de lo que hay que mover.", "EDITA_SITIO", 409)
        crudo = pieza.crudo[desde:hasta]
        pieza.cambia(desde, hasta, b"")
        pieza.cambia(sitio, sitio, crudo)
        self.doc._guarda(self.doc.parte, pieza)
        self._a_mano()
        return f"movido «{_corto(c['busca'], 50)}»" + (f" y lo suyo ({cuantos} bloques)" if cuantos > 1 else "") + f", {'detrás' if c.get('detras_de') else 'delante'} de «{_corto(c.get('detras_de') or c['delante_de'], 50)}»"

    def _a_mano(self) -> None:
        if any(re.match(r"\d+(\.\d+)*[.)]?\s", dicho) for _, dicho, _ in self.titulos(self.doc.pieza(self.doc.parte), 6)):
            self.doc.notas.append("Los números de los apartados están escritos a mano: si ya no van seguidos, cámbialos.")

    # ───── La pagina ─────────────────────────────────────────────

    def _salto(self, c) -> str:
        from .edita_word import _corto
        pieza = self.doc.pieza(self.doc.parte)
        hijos, i = self._bloque(pieza, c.get("busca"))
        if hijos[i].nombre != "p":
            raise Fallo("Eso está en una tabla: di el párrafo que va antes de ella.", "EDITA_SITIO", 409)
        pr, p, quita = hijos[i].hijo("pPr"), pieza.prefijo, c.get("quita") is True
        nuevo = con(pieza, pr, "pPr", ORDEN_PPR, {"pageBreakBefore": None if quita else f"<{p}pageBreakBefore/>".encode()})
        pieza.cambia(*((pr.ini, pr.fin) if pr is not None else (hijos[i].dentro, hijos[i].dentro)), nuevo)
        self.doc._guarda(self.doc.parte, pieza)
        return f"«{_corto(c['busca'], 60)}» " + ("ya no empieza página" if quita else "empieza en página nueva")

    def _pagina(self, c) -> str:
        """La hoja: tamano, orientacion y margenes. Con `tabla`, solo la hoja donde va esa tabla."""
        gira, papel = str(c.get("orientacion") or "").strip().lower(), str(c.get("papel") or "").strip().lower()
        margenes = c.get("margenes")
        if gira and gira not in ("vertical", "horizontal"):
            raise Fallo("`orientacion` es vertical u horizontal.", "HECHURA_EN", 400)
        if papel and papel not in PAPEL:
            raise Fallo(f"`papel` es uno de estos: {', '.join(PAPEL)}.", "HECHURA_EN", 400)
        if margenes not in (None, "", []):
            margenes = margenes if isinstance(margenes, list) else [margenes]
            margenes = [cifra(m, "margenes", 0, 15) for m in margenes]
            margenes = margenes * 4 if len(margenes) == 1 else margenes
            if len(margenes) != 4 or None in margenes:
                raise Fallo("`margenes` son cuatro, en cm: arriba, derecha, abajo, izquierda. O uno para los cuatro.", "HECHURA_CIFRA", 400)
        else:
            margenes = None
        if not (gira or papel or margenes):
            raise Fallo("Di `orientacion`, `papel` o `margenes`.", "HECHURA_NADA", 400)
        pieza = self.doc.pieza(self.doc.parte)
        cuerpo = pieza.raiz.hijo("body")
        secciones = sorted(cuerpo.todos("sectPr", sin=("sectPrChange",)), key=lambda s: s.ini)
        if not secciones or secciones[-1].padre is not cuerpo:
            raise Fallo("Ese Word no dice cómo es su página: ábrelo en Word, guárdalo y lo hago.", "EDITA_RARO", 422)
        dicho = ", ".join(t for t in (f"papel {papel.upper() if len(papel) == 2 else papel}" if papel else "", gira, "márgenes " + " / ".join(f"{m:g}".replace(".", ",") for m in margenes) + " cm" if margenes else "") if t)
        if c.get("tabla") in (None, "", 0):
            for s in secciones:
                pieza.cambia(s.ini, s.fin, self._hoja(pieza, s, gira, papel, margenes))
            self.doc._guarda(self.doc.parte, pieza)
            return "página: " + dicho
        n, tabla = self._una_tabla(pieza, c)
        if tabla.padre is not cuerpo:
            raise Fallo("Esa tabla está dentro de otra cosa.", "EDITA_SITIO", 409)
        suya = next(s for s in secciones if s.ini > tabla.ini)
        p, hijos = pieza.prefijo, cuerpo.hijos
        k = hijos.index(tabla)
        # El titulo o el pie que va pegado a la tabla se va con ella.
        while k > 0 and hijos[k - 1].nombre == "p" and hijos[k - 1].hijo("pPr") is not None and _si(hijos[k - 1].hijo("pPr").hijo("keepNext") ) and hijos[k - 1].hijo("pPr").hijo("sectPr") is None:
            k -= 1
        corta = lambda seccion: f"<{p}p><{p}pPr>".encode() + seccion + f"</{p}pPr></{p}p>".encode()      # noqa: E731
        if any(h.ini < tabla.ini and (h.hijo("pPr") is None or h.hijo("pPr").hijo("sectPr") is None) for h in hijos[max(0, k - 1):k]):
            pieza.cambia(hijos[k].ini, hijos[k].ini, corta(pieza.bytes_de(suya)))
        tras = [h for h in hijos if h.ini >= tabla.fin and h is not suya]
        if suya.padre is cuerpo and all(h.nombre == "p" and not any(True for t in ("t", "drawing", "pict", "object", "fldChar") for _ in h.todos(t)) for h in tras):
            pieza.cambia(suya.ini, suya.fin, self._hoja(pieza, suya, gira, papel, margenes))          # detras no hay nada: sin hoja en blanco al final
        else:
            pieza.cambia(tabla.fin, tabla.fin, corta(self._hoja(pieza, suya, gira, papel, margenes)))
        self.doc._guarda(self.doc.parte, pieza)
        return f"la tabla {n}, en su propia hoja: {dicho}"

    @staticmethod
    def _hoja(pieza: Pieza, s: Nodo, gira: str, papel: str, margenes) -> bytes:
        p = pieza.prefijo
        a = p or "w:"
        mide, tiene = s.hijo("pgSz"), s.hijo("pgMar")
        ancho, alto = _entero(_dato(mide, "w"), 11906) or 11906, _entero(_dato(mide, "h"), 16838) or 16838
        tumbada = gira == "horizontal" if gira else ancho > alto
        if papel:
            ancho, alto = PAPEL[papel]
        ancho, alto = (max(ancho, alto), min(ancho, alto)) if tumbada else (min(ancho, alto), max(ancho, alto))
        suyo = {"pgSz": (f'<{p}pgSz {a}w="{ancho}" {a}h="{alto}"' + (f' {a}orient="landscape"' if tumbada else "") + "/>").encode()}
        if margenes:
            hay = {"header": "708", "footer": "708", "gutter": "0", **{k.split(":")[-1]: v for k, v in (tiene.attrs if tiene is not None else {}).items()}}
            hay |= {lado: str(round(m * CM)) for lado, m in zip(("top", "right", "bottom", "left"), margenes)}
            suyo["pgMar"] = (f"<{p}pgMar " + " ".join(f'{a}{k}="{hay[k]}"' for k in ("top", "right", "bottom", "left", "header", "footer", "gutter")) + "/>").encode()
        return con(pieza, s, "sectPr", ORDEN_SECT, suyo)

    def _margen(self, c) -> str:
        """Un renglon arriba o abajo de todas las paginas: un texto, el numero de pagina."""
        donde = str(c.get("donde") or "pie").strip().lower()
        if donde not in imagen_word.MARGEN:
            raise Fallo("`donde` es encabezado o pie.", "HECHURA_EN", 400)
        dicho = " ".join(str(c.get("pon") or "").split())
        if not dicho:
            raise Fallo("Hace falta el texto, en `pon`. El número de página es {pagina} y el total {paginas}: «Página {pagina} de {paginas}».", "EDITA_TEXTO", 400)
        alinea = str(c.get("alinea") or ("derecha" if "{pagina" in dicho else "izquierda")).lower()
        if alinea not in JC:
            raise Fallo("Se alinea a la izquierda, centro, derecha o justificado.", "IMAGEN_ALINEA", 400)
        from .edita_word import Letras
        ya = False
        for parte in self.doc.imagenes._partes(imagen_word.MARGEN[donde]):
            pieza = self.doc.pieza(parte)
            p = pieza.prefijo
            a = p or "w:"
            propias = self._propiedades(pieza, c)
            letra = con(pieza, None, "rPr", ORDEN_RPR, propias) if propias else b""
            run = lambda t: f"<{p}r>".encode() + letra + f'<{p}t xml:space="preserve">{x(t)}</{p}t></{p}r>'.encode()      # noqa: E731, B023
            campo = lambda que: f'<{p}fldSimple {a}instr=" {que} ">'.encode() + run("1") + f"</{p}fldSimple>".encode()      # noqa: E731, B023
            trozos = [campo("PAGE") if t == "{pagina}" else campo("NUMPAGES") if t == "{paginas}" else run(t) for t in re.split(r"(\{paginas?\})", dicho) if t]
            nuevo = f'<{p}p><{p}pPr><{p}spacing {a}after="0"/><{p}jc {a}val="{JC[alinea]}"/></{p}pPr>'.encode() + b"".join(trozos) + f"</{p}p>".encode()
            vacios = [h for h in pieza.raiz.hijos if h.nombre == "p" and not any(True for t in ("t", "drawing", "pict", "fldSimple", "fldChar", "object") for _ in h.todos(t))]
            numera = [h for h in pieza.raiz.hijos if "{pagina}" in dicho and h.nombre == "p" and re.search(rb"[\s\"]PAGE[\s\"]", pieza.bytes_de(h))
                      and re.fullmatch(r"(?i)\W*(p[áa]g(ina|\.)?)?\W*\d*\W*(de|/)?\W*\d*\W*", Letras(pieza, h).texto)]
            if len(vacios) == len(pieza.raiz.hijos) and vacios:
                pieza.cambia(vacios[0].ini, vacios[-1].fin, nuevo)
            elif numera:                                      # ya habia un numero de pagina solo: el nuevo va en su lugar
                pieza.cambia(numera[0].ini, numera[0].fin, nuevo)
            else:
                ya = ya or len(pieza.raiz.hijos) > 0
                pieza.cambia(pieza.raiz.cierra, pieza.raiz.cierra, nuevo)
            self.doc._guarda(parte, pieza)
        if ya:
            self.doc.notas.append(f"El {donde} ya llevaba algo, y sigue ahí: lo nuevo va debajo.")
        return f"en el {donde} de todas las páginas: «{dicho}»"

    # ───── Indice ────────────────────────────────────────────────

    def titulos(self, pieza: Pieza, hasta: int = 3) -> list[tuple[int, str, Nodo]]:
        from .edita_word import Letras
        sale = []
        for p in self.doc._parrafos(pieza):
            nivel = self._es_titulo(p)
            if 1 <= nivel <= hasta and p.sube("tbl", "txbxContent") is None and (dicho := " ".join(Letras(pieza, p).texto.split())):
                sale.append((nivel, dicho, p))
        return sale

    def sus_titulos(self) -> list:
        return [(n, dicho) for n, dicho, _ in self.titulos(self.doc.pieza(self.doc.parte), 6)]

    def al_dia(self, antes: list) -> bool:
        """El indice que puso LIV se rehace si han cambiado los titulos. Devuelve si el documento lleva uno suyo ya al dia."""
        suyo = b'"liv-indice"' in self.doc.paquete.lee(self.doc.parte)
        if suyo and not self.con_indice and self.sus_titulos() != antes:
            pieza = self.doc.pieza(self.doc.parte)
            sdt = next(h for h in pieza.raiz.hijo("body").hijos if h.nombre == "sdt" and b'"liv-indice"' in pieza.bytes_de(h))
            niveles = re.search(rb'TOC \\o "1-(\d)"', pieza.bytes_de(sdt))
            self._indice({"nivel": int(niveles[1]) if niveles else 3})
        return suyo

    def _indice(self, c, paginas: list | None = None, tapado: bool = False) -> str:
        """Un indice de verdad, de los que Word pone al dia. Las paginas las rellena `edita` al ver el documento montado."""
        from .edita_word import Letras
        pieza = self.doc.pieza(self.doc.parte)
        p = pieza.prefijo
        a = p or "w:"
        hasta = min(6, max(1, _entero(c.get("nivel"), 3) or 3))
        titulos = self.titulos(pieza, hasta)
        if not titulos:
            raise Fallo("Ese Word no tiene títulos con su estilo: sin ellos no sale un índice.", "HECHURA_NADA", 404)
        cuerpo = pieza.raiz.hijo("body")
        viejo = [h for h in cuerpo.hijos if h.nombre == "sdt" and _dato(h.hijo("sdtPr") and h.hijo("sdtPr").hijo("tag"), "val") == "liv-indice"]
        if not viejo and b"TOC \\" in pieza.crudo:
            raise Fallo("Ese documento ya lleva un índice suyo: se pone al día en Word, con el botón derecho y «Actualizar campos».", "HECHURA_YA", 409)
        ancho = round(self.doc.imagenes._ancho_hoja(pieza) * CM)
        usados = [int(i) for i in re.findall(rb"bookmarkStart\b[^>]*?\bid=\"(\d{1,9})\"", pieza.crudo)]
        siguiente, marcas = max(usados, default=0) + 1, []
        for k, (_, _, titulo) in enumerate(titulos):
            suya = next((_dato(h, "name") for h in titulo.hijos if h.nombre == "bookmarkStart" and _dato(h, "name").startswith("_Toc")), "")
            if not suya:
                suya = f"_Toc9{siguiente + k:07d}"
                pr = titulo.hijo("pPr")
                desde = pr.fin if pr is not None else titulo.dentro
                pieza.cambia(desde, desde, f'<{p}bookmarkStart {a}id="{siguiente + k}" {a}name="{suya}"/>')
                pieza.cambia(titulo.cierra, titulo.cierra, f'<{p}bookmarkEnd {a}id="{siguiente + k}"/>')
            marcas.append(suya)
        campo = lambda t: f'<{p}r><{p}fldChar {a}fldCharType="{t}"/></{p}r>'      # noqa: E731
        orden = lambda t: f'<{p}r><{p}instrText xml:space="preserve"> {t} </{p}instrText></{p}r>'      # noqa: E731
        dice = lambda t: f'<{p}r><{p}t xml:space="preserve">{x(t)}</{p}t></{p}r>'      # noqa: E731
        renglones, minimo = [], min(n for n, *_ in titulos)
        for k, (nivel, dicho, _) in enumerate(titulos):
            estilo = self.doc.estilos().get(f"toc {nivel}", "")
            pagina = str(paginas[k]) if paginas and k < len(paginas) else ""
            renglones.append(f"<{p}p><{p}pPr>" + (f'<{p}pStyle {a}val="{x(estilo)}"/>' if estilo else "") +
                             f'<{p}tabs><{p}tab {a}val="right" {a}leader="dot" {a}pos="{ancho}"/></{p}tabs><{p}spacing {a}after="60"/>' +
                             (f'<{p}ind {a}left="{(nivel - minimo) * 284}"/>' if not estilo else "") + f"</{p}pPr>" +
                             (campo("begin") + orden(f'TOC \\o "1-{hasta}" \\h \\z \\u') + campo("separate") if k == 0 else "") +
                             f'<{p}hyperlink {a}anchor="{marcas[k]}" {a}history="1">' + dice(re.sub(r"\w", "x", dicho) if tapado else dicho) + f"<{p}r><{p}tab/></{p}r>" +
                             campo("begin") + orden(f"PAGEREF {marcas[k]} \\h") + campo("separate") + dice(pagina or "–") + campo("end") + f"</{p}hyperlink>" +
                             (campo("end") if k == len(titulos) - 1 else "") + f"</{p}p>")
        cabeza = c.get("pon")
        if cabeza is None and viejo:                          # rehecho: con el rotulo que tuviera
            cabeza = next((Letras(pieza, h).texto for h in viejo[0].todos("p") if h.todos and b"TOC " not in pieza.bytes_de(h) and b"PAGEREF" not in pieza.bytes_de(h)), "")
        cabeza = str(cabeza if cabeza is not None else "Índice").strip()
        cabeza = f'<{p}p><{p}pPr><{p}keepNext/><{p}spacing {a}after="120"/></{p}pPr><{p}r><{p}rPr><{p}b/><{p}sz {a}val="28"/></{p}rPr><{p}t>{x(cabeza)}</{p}t></{p}r></{p}p>' if cabeza else ""
        nuevo = f'<{p}sdt><{p}sdtPr><{p}tag {a}val="liv-indice"/></{p}sdtPr><{p}sdtContent>{cabeza}{"".join(renglones)}</{p}sdtContent></{p}sdt>'.encode()
        if viejo:
            pieza.cambia(viejo[0].ini, viejo[0].fin, nuevo)
            donde = "en su sitio"
        elif c.get("busca"):
            hijos, i = self._bloque(pieza, c["busca"])
            pieza.cambia(hijos[i].fin, hijos[i].fin, nuevo)
            donde = "detrás de «" + " ".join(str(c["busca"]).split())[:50] + "»"
        else:                                                 # antes del primer titulo: detras de la portada
            primero = titulos[0][2]
            while primero.padre is not cuerpo:
                primero = primero.padre
            pieza.cambia(primero.ini, primero.ini, nuevo)
            donde = "antes del primer apartado"
        self.doc._guarda(self.doc.parte, pieza)
        self.con_indice = True
        return f"índice con {len(titulos)} apartados, {donde}"

    # ───── Enlaces, notas al pie y comentarios ───────────────────

    def _enlace(self, c) -> str:
        from .edita_word import _corto
        sitio = str(c.get("direccion") or "").strip()
        if re.fullmatch(r"[^\s@/:]+@[^\s@/:]+\.[^\s@/:]+", sitio):
            sitio = "mailto:" + sitio
        if not re.fullmatch(r"(?:https?://|mailto:)[^\s<>\"]{3,1500}", sitio):
            raise Fallo("`direccion` es una página (https://…) o un correo.", "HECHURA_ENLACE", 400)
        parte, i, a, b = self._hallados({**c, "todas": False})[0]
        rid = self.paquete.enlaza(parte, "hyperlink", sitio, fuera=True)
        pieza = self.doc.pieza(parte)
        p = list(self.doc._parrafos(pieza))[i]
        from .edita_word import Letras
        if any(n.sube("hyperlink") is not None for n, _ in Letras(pieza, p).de[a:b]):
            raise Fallo("Ese texto ya es un enlace.", "HECHURA_YA", 409)
        q = pieza.prefijo
        w = q or "w:"
        letra = {"color": f'<{q}color {w}val="0563C1"/>'.encode(), "u": f'<{q}u {w}val="single"/>'.encode()}
        r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        self._trozos(pieza, p, a, b, lambda pr, abre, dentro, cierra: f'<{q}hyperlink xmlns:rl="{r}" rl:id="{rid}">'.encode() + abre + con(pieza, pr, "rPr", ORDEN_RPR, letra) + dentro + cierra
                     + f"</{q}hyperlink>".encode())
        self.doc._guarda(parte, pieza)
        return f"«{_corto(c['busca'], 50)}» lleva a {sitio.removeprefix('mailto:')}"

    def _detras(self, pieza: Pieza, i: int, b: int, crudo: bytes) -> None:
        """Un tramo nuevo justo detras de la letra `b` del parrafo `i`."""
        from .edita_word import Letras
        p = list(self.doc._parrafos(pieza))[i]
        nodo, k = Letras(pieza, p).de[b - 1]
        r = nodo.sube("r")
        fuera = r.sube("hyperlink")
        if nodo.nombre == "t" and k + 1 < len(pieza.texto(nodo)) and fuera is None:
            pr, texto = r.hijo("rPr"), pieza.texto(nodo)
            propio = pieza.bytes_de(pr) if pr is not None else b""
            t = lambda s: f'<{pieza.prefijo}t xml:space="preserve">{x(s)}</{pieza.prefijo}t>'.encode()      # noqa: E731
            pieza.cambia(nodo.ini, nodo.fin, t(texto[:k + 1]) + f"</{r.crudo}>".encode() + crudo + pieza.crudo[r.ini:r.dentro] + propio + t(texto[k + 1:]))
        else:
            sitio = (fuera or r).fin
            pieza.cambia(sitio, sitio, crudo)

    def _pieza_de_notas(self, clase: str, raiz: str, vacia: str) -> str:
        suya = next((d for k, d in self.paquete.enlaces(self.doc.parte).values() if k == clase), "")
        if suya and self.paquete.hay(suya):
            return suya
        carpeta = self.doc.parte.rpartition("/")[0]
        suya = f"{carpeta}/{clase}.xml" if carpeta else clase + ".xml"
        self.paquete.pon(suya, ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + f'<w:{raiz} xmlns:w="{redacta.W}">{vacia}</w:{raiz}>').encode())
        self.paquete.tipo_de("/" + suya, imagen_word.WORDML + clase + "+xml")
        self.paquete.enlaza(self.doc.parte, clase, suya)
        return suya

    def _nota(self, c) -> str:
        """Una nota al pie, detras del texto que se dice."""
        from .edita_word import _corto
        dicho = " ".join(str(c.get("pon") or "").split())
        if not dicho:
            raise Fallo("Hace falta lo que dice la nota, en `pon`.", "EDITA_TEXTO", 400)
        parte, i, _, b = self._hallados({**c, "todas": False})[0]
        if parte != self.doc.parte:
            raise Fallo("Una nota al pie va en el cuerpo del documento.", "EDITA_SITIO", 409)
        raya = lambda n, clase, dentro: f'<w:footnote w:type="{clase}" w:id="{n}"><w:p><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:r><w:{dentro}/></w:r></w:p></w:footnote>'      # noqa: E731
        suya = self._pieza_de_notas("footnotes", "footnotes", raya(-1, "separator", "separator") + raya(0, "continuationSeparator", "continuationSeparator"))
        notas = self.doc.pieza(suya)
        n = 1 + max([0, *(_entero(_dato(h, "id")) for h in notas.raiz.hijos)])
        q = notas.prefijo
        w = q or "w:"
        alta = lambda q, w: f'<{q}rPr><{q}vertAlign {w}val="superscript"/></{q}rPr>'      # noqa: E731
        notas.cambia(notas.raiz.cierra, notas.raiz.cierra, f'<{q}footnote {w}id="{n}"><{q}p><{q}pPr><{q}spacing {w}after="0" {w}line="240" {w}lineRule="auto"/></{q}pPr><{q}r>{alta(q, w)}<{q}footnoteRef/></{q}r>'
                     f'<{q}r><{q}rPr><{q}sz {w}val="18"/></{q}rPr><{q}t xml:space="preserve"> {x(dicho)}</{q}t></{q}r></{q}p></{q}footnote>')
        self.doc._guarda(suya, notas)
        pieza = self.doc.pieza(parte)
        p = pieza.prefijo
        self._detras(pieza, i, b, f'<{p}r>{alta(p, p or "w:")}<{p}footnoteReference {p or "w:"}id="{n}"/></{p}r>'.encode())
        self.doc._guarda(parte, pieza)
        return f"nota al pie en «{_corto(c['busca'], 40)}»: «{_corto(dicho, 80)}»"

    def _comentario(self, c) -> str:
        """Un comentario al margen, como los de revisar."""
        from datetime import datetime
        from .edita_word import _corto, Letras
        dicho = str(c.get("pon") or "").strip()
        if not dicho:
            raise Fallo("Hace falta lo que dice el comentario, en `pon`.", "EDITA_TEXTO", 400)
        parte, i, a, b = self._hallados({**c, "todas": False})[0]
        if parte != self.doc.parte:
            raise Fallo("Un comentario va en el cuerpo del documento.", "EDITA_SITIO", 409)
        suya = self._pieza_de_notas("comments", "comments", "")
        notas = self.doc.pieza(suya)
        n = 1 + max([-1, *(_entero(_dato(h, "id")) for h in notas.raiz.hijos)])
        q = notas.prefijo
        w = q or "w:"
        parrafos = "".join(f'<{q}p><{q}r><{q}t xml:space="preserve">{x(t)}</{q}t></{q}r></{q}p>' for t in dicho.split("\n") if t.strip())
        nuevo = f'<{q}comment {w}id="{n}" {w}author="LIV" {w}initials="L" {w}date="{datetime.now():%Y-%m-%dT%H:%M:%S}">{parrafos}</{q}comment>'
        if notas.raiz.dentro == notas.raiz.fin:
            notas.cambia(notas.raiz.ini, notas.raiz.fin, notas.crudo[notas.raiz.ini:notas.raiz.fin - 2] + f">{nuevo}</{notas.raiz.crudo}>".encode())
        else:
            notas.cambia(notas.raiz.cierra, notas.raiz.cierra, nuevo)
        self.doc._guarda(suya, notas)
        pieza = self.doc.pieza(parte)
        p = pieza.prefijo
        w = p or "w:"
        self._detras(pieza, i, b, f'<{p}commentRangeEnd {w}id="{n}"/><{p}r><{p}commentReference {w}id="{n}"/></{p}r>'.encode())
        self.doc._guarda(parte, pieza)
        pieza = self.doc.pieza(parte)
        nodo, _ = Letras(pieza, list(self.doc._parrafos(pieza))[i]).de[a]
        r = nodo.sube("r")
        sitio = (r.sube("hyperlink") or r).ini
        pieza.cambia(sitio, sitio, f'<{p}commentRangeStart {w}id="{n}"/>')
        self.doc._guarda(parte, pieza)
        return f"comentario en «{_corto(c['busca'], 40)}»: «{_corto(dicho, 80)}»"
