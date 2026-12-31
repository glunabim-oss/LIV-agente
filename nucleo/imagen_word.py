"""Las imagenes de un Word que ya existe: ponerlas, cambiar una por otra y quitarlas.

Van en el cuerpo, en una celda, o en el encabezado o el pie de todas las paginas. Como en `edita_word`, se toca solo el trozo que
cambia: la foto entra como una pieza nueva del paquete, con su enlace, y lo demas sale igual que entro. Una imagen se nombra por su
numero, que es el que ensena `leer_archivo`.
"""
from __future__ import annotations

import posixpath
import re

from . import redacta
from .cirugia import Nodo, Pieza
from .errores import Fallo

CM = redacta.CM
HOJA = 16.0                        # cm de texto a lo ancho, si el documento no lo dice
ALTO, EN_MARGEN = 22.0, (4.5, 2.2)  # lo mas alto en el cuerpo; y en el encabezado, ancho y alto si no se pide otra cosa
JC = {"izquierda": "left", "centro": "center", "derecha": "right"}
MARGEN = {"encabezado": "header", "pie": "footer"}
DONDE = (*MARGEN, "principio", "final")
FUERA = ("Fallback", "mc:Fallback", "sectPrChange")
DETRAS_DE_JC = ("textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange")
SUYO = "Membrete de LIV"           # como se llaman las tablas del membrete, para cambiarlo sin que se junten dos
WORDML = "application/vnd.openxmlformats-officedocument.wordprocessingml."


def _local(n: Nodo) -> str:
    return n.crudo.split(":")[-1]


def _dentro(n: Nodo, local: str) -> list[Nodo]:
    """Los de ese nombre que cuelgan de `n`, con el prefijo que sea."""
    sale, pila = [], list(reversed(n.hijos))
    while pila:
        h = pila.pop()
        if _local(h) == local:
            sale.append(h)
        if h.nombre not in FUERA:
            pila.extend(reversed(h.hijos))
    return sale


def _dato(n: Nodo | None, nombre: str) -> str:
    return next((v for k, v in n.attrs.items() if k.split(":")[-1] == nombre), "") if n is not None else ""


def _cifra(x) -> float:
    try:
        return float(str(x).replace(",", ".").strip())
    except ValueError:
        return 0.0


def _cm(x: float) -> str:
    return f"{x:.1f}".replace(".", ",").removesuffix(",0")


class Imagenes:
    def __init__(self, doc, trae):
        self.doc, self.paquete, self.trae = doc, doc.paquete, trae
        self._puestas: dict[str, str] = {}        # huella -> su pieza: la misma foto dos veces no pesa dos

    # ───── Verlas ─────

    def lista(self) -> list[dict]:
        """Todas, en orden: las del encabezado, las del cuerpo y las del pie. Las que son solo formas o graficos no cuentan."""
        sale = []
        clase = {d: c for c, d in self.paquete.enlaces(self.doc.parte).values()}
        suyas = [(p, clase.get(p, "")) for p in self.doc.margenes]
        for parte, donde in [*((p, "encabezado") for p, c in suyas if c == "header"), (self.doc.parte, "cuerpo"), *((p, "pie") for p, c in suyas if c == "footer")]:
            if not self.paquete.hay(parte) or b"drawing" not in (crudo := self.paquete.lee(parte)) or b"blip" not in crudo:
                continue
            pieza = self.doc.pieza(parte)
            for k, d in enumerate(pieza.raiz.todos("drawing", sin=FUERA)):
                blips = _dentro(d, "blip")
                if not blips:
                    continue
                mide, dice = next(iter(_dentro(d, "extent")), None), next(iter(_dentro(d, "docPr")), None)
                sale.append({"n": len(sale) + 1, "parte": parte, "k": k, "donde": donde, "cuantas": len(blips), "ancho": _cifra(_dato(mide, "cx")) / CM,
                             "alto": _cifra(_dato(mide, "cy")) / CM, "dice": " ".join((_dato(dice, "descr") or _dato(dice, "name")).split())[:60]})
        return sale

    def _una(self, c) -> dict:
        todas = self.lista()
        n = int(_cifra(c.get("numero"))) or (1 if len(todas) == 1 else 0)
        if not todas:
            raise Fallo("Ese Word no tiene imágenes que pueda cambiar.", "IMAGEN_NADA", 404)
        if not 1 <= n <= len(todas):
            raise Fallo(f"Hay {len(todas)}: " + "; ".join(dicha(i) for i in todas[:12]) + ". Di cuál en `numero`.", "IMAGEN_CUAL", 409)
        return todas[n - 1]

    # ───── Meter la foto en el paquete ─────

    def _foto(self, origen) -> dict:
        if not str(origen or "").strip():
            raise Fallo("Hace falta la imagen, en `imagen`: su ruta, «enviada:nombre» o «logo GELA».", "IMAGEN_CUAL", 400)
        if self.trae is None:
            raise Fallo("Aquí no puedo poner imágenes.", "IMAGEN_NO", 409)
        return self.trae(str(origen))

    def _enlace(self, parte: str, foto: dict) -> str:
        """El id con que esa parte llama a la foto."""
        suya = self._puestas.get(foto["huella"])
        if suya is None:
            clase, n = foto["tipo"].split("/")[1], 1
            while self.paquete.hay(suya := posixpath.join(posixpath.dirname(self.doc.parte), "media", f"liv{n}.{clase}")):
                n += 1
            self.paquete.pon(suya, foto["datos"])
            self.paquete.tipo(clase, foto["tipo"])
            self._puestas[foto["huella"]] = suya
        return self.paquete.enlaza(parte, "image", suya)

    def _numero(self) -> int:
        """Cada dibujo lleva un numero, y Word se queja si se repite."""
        return 1 + max((int(n) for p in {self.doc.parte, *self.doc.margenes} if self.paquete.hay(p)
                        for n in re.findall(rb'docPr\b[^>]*?\bid="(\d{1,9})"', self.paquete.lee(p))), default=0)

    def _run(self, pieza: Pieza, parte: str, foto: dict, mide: tuple[float, float], dice: str) -> bytes:
        if not pieza.prefijo or any("purl.oclc.org" in v for v in pieza.raiz.attrs.values()):
            raise Fallo("En ese documento no sé poner imágenes sin riesgo: ábrelo en Word, guárdalo como «Documento de Word (.docx)» y lo hago.", "EDITA_RARO", 422)
        n = self._numero()
        ancho, alto = (max(1, round(x * CM)) for x in mide)
        crudo = redacta._dibujo(self._enlace(parte, foto), (ancho, alto), n, f"Imagen {n}", dice or foto["nombre"])
        return crudo.replace("<w:", "<" + pieza.prefijo).replace("</w:", "</" + pieza.prefijo).encode()

    @staticmethod
    def _mide(foto: dict, pedido, ancho: float, alto: float) -> tuple[float, float]:
        """Lo que ocupa, en cm. Sin pedir nada, su tamano hasta donde cabe; una pequena no se estira."""
        pide = _cifra(pedido) or foto.get("cm", 0)
        if pide < 0 or pide > 60:
            raise Fallo("El ancho va en centímetros, por ejemplo 4.", "IMAGEN_ANCHO", 400)
        k = min((pide or 1e9) / foto["ancho"], ancho / foto["ancho"], alto / foto["alto"], 1e9 if pide else 1 / 40)
        return foto["ancho"] * k, foto["alto"] * k

    def _ancho_hoja(self, pieza: Pieza) -> float:
        seccion = next(iter(reversed(list(pieza.raiz.todos("sectPr", sin=FUERA)))), None)
        hoja, orillas = (seccion.hijo("pgSz"), seccion.hijo("pgMar")) if seccion is not None else (None, None)
        libre = (_cifra(_dato(hoja, "w")) - _cifra(_dato(orillas, "left")) - _cifra(_dato(orillas, "right"))) / 567
        return libre if 3 < libre < 60 else HOJA

    # ───── Donde va ─────

    def pon(self, c) -> str:
        foto, donde = self._foto(c.get("imagen")), str(c.get("donde") or "").strip().lower()
        if donde and donde not in DONDE:
            raise Fallo(f"No sé dónde es «{donde[:30]}». Puede ser: {', '.join(DONDE)}; o di `busca`, o la celda.", "IMAGEN_DONDE", 400)
        alinea = str(c.get("alinea") or "").strip().lower()
        if alinea and alinea not in JC:
            raise Fallo("Se alinea a la izquierda, centro o derecha.", "IMAGEN_ALINEA", 400)
        if donde in MARGEN:
            return self._en_margen(c, foto, donde, alinea)
        if not donde and (c.get("fila") or c.get("columna")):
            return self._en_celda(c, foto, alinea)
        parte = self.doc.parte
        pieza = self.doc.pieza(parte)
        sitio, dicho = self.sitio(pieza, c, donde)
        bloque, mide = self.bloque(pieza, parte, foto, c.get("pie"), c.get("ancho"), alinea)
        pieza.cambia(sitio, sitio, bloque)
        self.doc._guarda(parte, pieza)
        return self._hecho(foto, dicho, mide)

    def sitio(self, pieza: Pieza, c, donde: str = "") -> tuple[int, str]:
        """Donde va un parrafo nuevo del cuerpo: al principio, al final o detras del que se dice."""
        cuerpo = pieza.raiz.hijo("body")
        if cuerpo is None:
            raise Fallo("Ese Word no tiene un cuerpo donde escribir.", "EDITA_ROTO", 422)
        if donde == "principio":
            sitio, dicho = cuerpo.dentro, "al principio"
        elif donde == "final" or not str(c.get("busca") or "").strip():
            seccion = next((h for h in reversed(cuerpo.hijos) if h.nombre == "sectPr"), None)
            sitio, dicho = seccion.ini if seccion is not None else cuerpo.cierra, "al final"
        else:
            p, texto = self.doc._un_parrafo(pieza, str(c["busca"]))
            self.doc._libre(p)
            pr = p.hijo("pPr")
            if pr is not None and pr.hijo("sectPr") is not None:
                raise Fallo("Ese párrafo cierra una sección: ponla detrás de otro.", "EDITA_SECCION", 409)
            sitio, dicho = p.fin, f"detrás de «{' '.join(texto.split())[:50]}»"
        return sitio, dicho

    @staticmethod
    def _hecho(foto, dicho, mide) -> str:
        return f"imagen «{foto['nombre']}» puesta {dicho} ({_cm(mide[0])} × {_cm(mide[1])} cm)"

    def bloque(self, pieza: Pieza, parte: str, foto: dict, pie="", ancho=None, alinea: str = "") -> tuple[bytes, tuple]:
        """Su parrafo, y el de su pie si lo lleva."""
        p, pie = pieza.prefijo, " ".join(str(pie or "").split())[:300]
        mide = self._mide(foto, ancho, self._ancho_hoja(pieza), ALTO)
        run = self._run(pieza, parte, foto, mide, pie)
        jc = f'<{p}jc {p}val="{JC[alinea or "centro"]}"/>'
        sale = f'<{p}p><{p}pPr>{f"<{p}keepNext/>" if pie else ""}<{p}spacing {p}before="120" {p}after="{60 if pie else 120}"/>{jc}</{p}pPr>'.encode() + run + f"</{p}p>".encode()
        if pie:
            estilo = self.doc.estilos().get("caption", "")
            pr = (f'<{p}pPr>' + (f'<{p}pStyle {p}val="{redacta._x(estilo)}"/>' if estilo else "") + f'{jc}</{p}pPr>').encode()
            sale += self.doc._parrafo(p, pr, b"", pie if estilo else f"*{pie.replace('*', '')}*")
        return sale, mide

    def _en_celda(self, c, foto, alinea) -> str:
        parte = self.doc.parte
        pieza = self.doc.pieza(parte)
        n, f, k, celda, _filas = self.doc._una_celda(pieza, c)
        self.doc._libre(celda)
        ancho_celda = celda.hijo("tcPr") and celda.hijo("tcPr").hijo("tcW")
        libre = _cifra(_dato(ancho_celda, "w")) / 567 - 0.4 if ancho_celda and _dato(ancho_celda, "type") == "dxa" else 0
        libre = libre if libre > 0.5 else self._ancho_hoja(pieza) / max(1, len(self.doc._celdas(celda.padre))) - 0.4
        mide = self._mide(foto, c.get("ancho"), max(0.5, libre), ALTO)
        run, p = self._run(pieza, parte, foto, mide, ""), pieza.prefijo
        vacio = celda.hijo("p") if not self.doc._dice_celda(pieza, celda) and not any(_local(h) in ("tbl", "sdt") for h in celda.hijos) and not _dentro(celda, "drawing") else None
        pr = vacio.hijo("pPr") if vacio is not None else None
        nuevo = f"<{p}p>".encode() + self._con_jc(p, pieza.bytes_de(pr) if pr is not None else b"", alinea) + run + f"</{p}p>".encode()
        if vacio is not None:
            pieza.cambia(vacio.ini, vacio.fin, nuevo)
        else:
            pieza.cambia(celda.cierra, celda.cierra, nuevo)
        self.doc._guarda(parte, pieza)
        return self._hecho(foto, f"en la tabla {n}, fila {f}, columna {k}", mide)

    @staticmethod
    def _con_jc(p: str, pr: bytes, alinea: str) -> bytes:
        """Esas propiedades de parrafo con otra alineacion. El orden de los elementos importa a Word."""
        if not alinea:
            return pr
        jc = f'<{p}jc {p}val="{JC[alinea]}"/>'.encode()
        if not pr or pr.endswith(b"/>") and pr.count(b"<") == 1:
            return f"<{p}pPr>".encode() + jc + f"</{p}pPr>".encode()
        pr = re.sub(rb"<" + p.encode() + rb"jc\b[^>]*/>", b"", pr)
        sitios = [m.start() for n in DETRAS_DE_JC if (m := re.search(rb"<" + (p + n).encode() + rb"[\s/>]", pr))]
        sitio = min(sitios) if sitios else pr.rindex(b"</")
        return pr[:sitio] + jc + pr[sitio:]

    # ───── El encabezado y el pie ─────

    def _en_margen(self, c, foto, donde, alinea) -> str:
        ya = [i for i in self.lista() if i["donde"] == donde]
        partes = self._partes(MARGEN[donde])
        mide = (0.0, 0.0)
        for parte in partes:
            pieza = self.doc.pieza(parte)
            p = pieza.prefijo
            mide = self._mide(foto, c.get("ancho"), *(EN_MARGEN if not _cifra(c.get("ancho")) else (HOJA, 6.0)))
            run = self._run(pieza, parte, foto, mide, "")
            solo = pieza.raiz.hijos[0] if len(pieza.raiz.hijos) == 1 and pieza.raiz.hijos[0].nombre == "p" else None
            if solo is not None and (_dentro(solo, "t") or _dentro(solo, "drawing") or _dentro(solo, "pict") or _dentro(solo, "fldChar")):
                solo = None
            pr = solo.hijo("pPr") if solo is not None else None
            nuevo = f"<{p}p>".encode() + self._con_jc(p, pieza.bytes_de(pr) if pr is not None else b"", alinea or ("" if pr is not None else "izquierda")) + run + f"</{p}p>".encode()
            if solo is not None:
                pieza.cambia(solo.ini, solo.fin, nuevo)
            else:
                pieza.cambia(pieza.raiz.dentro, pieza.raiz.dentro, nuevo)
            self.doc._guarda(parte, pieza)
        if ya:
            self.doc.notas.append(f"El {donde} ya llevaba {'una imagen' if len(ya) == 1 else 'imágenes'}, y sigue ahí: si la nueva era para sustituirla, "
                                  "es «cambiar_imagen».")
        return self._hecho(foto, f"en el {donde} de todas las páginas", mide)

    # ───── El membrete de una empresa ─────

    def membrete(self, m: dict, raya: bool = True) -> str:
        """Su logo y sus textos, arriba y abajo de todas las paginas. Se va el que hubiera puesto LIV y, si este trae logo, los que haya arriba."""
        clase_de = {d: c for c, d in self.paquete.enlaces(self.doc.parte).values()}
        queda = False
        for donde, clase in MARGEN.items():
            foto, renglones = (m["logo"] if donde == "encabezado" else None), [r for r in m["cabecera" if donde == "encabezado" else "pie"].split("\n") if r]
            for parte in self._partes(clase) if foto or renglones else [p for p in self.doc.margenes if clase_de.get(p) == clase and self.paquete.hay(p)]:
                self._sin_el_de_antes(parte)
                if foto:
                    queda |= self._sin_logos(parte)
                if foto or renglones:
                    pieza = self.doc.pieza(parte)
                    pieza.cambia(pieza.raiz.dentro, pieza.raiz.dentro, self._tabla(pieza, parte, foto, renglones, donde == "encabezado", raya))
                    self.doc._guarda(parte, pieza)
        if queda:
            self.doc.notas.append("Arriba había una imagen agrupada que no he podido quitar: mira que no sea el logo de otra empresa, y quítala en Word.")
        if any(self._escrito_antes(self.doc.pieza(p)) for p in self.doc.margenes if clase_de.get(p) == "header" and self.paquete.hay(p)):
            self.doc.notas.append("El encabezado ya llevaba algo escrito, y sigue ahí: léelo, y si es de otra empresa cámbialo.")
        return f"membrete de {m['nombre']} puesto en todas las páginas" + ("" if m["logo"] else ", sin logo")

    @staticmethod
    def _es_suya(t: Nodo) -> bool:
        pr = t.hijo("tblPr")
        return pr is not None and _dato(pr.hijo("tblCaption"), "val") == SUYO

    def _escrito_antes(self, pieza: Pieza) -> bool:
        return any(_dentro(h, "t") for h in pieza.raiz.hijos if not (h.nombre == "tbl" and self._es_suya(h)))

    def _sin_el_de_antes(self, parte: str) -> None:
        pieza = self.doc.pieza(parte)
        for t in [h for h in pieza.raiz.hijos if h.nombre == "tbl" and self._es_suya(h)]:
            pieza.cambia(t.ini, t.fin, b"")
        self.doc._guarda(parte, pieza)

    def _sin_logos(self, parte: str) -> bool:
        """Fuera las imagenes de arriba. Devuelve si queda alguna que no se deja."""
        while una := next((i for i in self.lista() if i["parte"] == parte and i["cuantas"] == 1), None):
            self.quita({"numero": una["n"]})
        return any(i["parte"] == parte for i in self.lista())

    def _tabla(self, pieza: Pieza, parte: str, foto: dict | None, renglones: list[str], arriba: bool, raya: bool) -> bytes:
        """El logo a un lado y los textos al otro. El orden de los elementos importa a Word."""
        p, total = pieza.prefijo, round(self._ancho_hoja(self.doc.pieza(self.doc.parte)) * 567)
        if not p:
            raise Fallo("En ese documento no sé poner un membrete sin riesgo: ábrelo en Word, guárdalo como «Documento de Word (.docx)» y lo hago.", "EDITA_RARO", 422)
        lado = "right" if foto else "left" if arriba else "center"
        celdas = []
        if foto:
            mide = self._mide(foto, foto["cm"], HOJA, 4.0)
            solo = total if not renglones else min(round((mide[0] + 0.4) * 567), total - 1700)
            celdas.append((solo, f'<{p}p><{p}pPr><{p}spacing {p}before="0" {p}after="80"/></{p}pPr>'.encode() + self._run(pieza, parte, foto, mide, foto["nombre"]) + f"</{p}p>".encode()))
        if renglones:
            letra = lambda n: (f'<{p}b/><{p}color {p}val="002047"/><{p}sz {p}val="18"/>' if arriba and n == 0 else f'<{p}color {p}val="50627A"/><{p}sz {p}val="16"/>')      # noqa: E731
            celdas.append((total - sum(c[0] for c in celdas), "".join(
                f'<{p}p><{p}pPr><{p}spacing {p}before="{0 if arriba or n else 60}" {p}after="{80 if n == len(renglones) - 1 else 0}"/><{p}jc {p}val="{lado}"/></{p}pPr>'
                f'<{p}r><{p}rPr>{letra(n)}</{p}rPr><{p}t xml:space="preserve">{redacta._x(r)}</{p}t></{p}r></{p}p>' for n, r in enumerate(renglones)).encode()))
        linea = f'<{p}tblBorders><{p}{"bottom" if arriba else "top"} {p}val="single" {p}sz="6" {p}space="0" {p}color="C9D6E6"/></{p}tblBorders>' if raya else ""
        return (f'<{p}tbl><{p}tblPr><{p}tblW {p}w="{total}" {p}type="dxa"/>{linea}<{p}tblLayout {p}type="fixed"/><{p}tblCellMar><{p}left {p}w="0" {p}type="dxa"/>'
                f'<{p}right {p}w="0" {p}type="dxa"/></{p}tblCellMar><{p}tblCaption {p}val="{SUYO}"/></{p}tblPr><{p}tblGrid>'
                + "".join(f'<{p}gridCol {p}w="{ancho}"/>' for ancho, _ in celdas) + f"</{p}tblGrid><{p}tr>").encode() + b"".join(
                f'<{p}tc><{p}tcPr><{p}tcW {p}w="{ancho}" {p}type="dxa"/><{p}vAlign {p}val="bottom"/></{p}tcPr>'.encode() + dentro + f"</{p}tc>".encode() for ancho, dentro in celdas) + f"</{p}tr></{p}tbl>".encode()

    def _partes(self, clase: str) -> list[str]:
        """Los encabezados (o pies) que se ven, sin que falte ninguna pagina: los que no hay, se hacen vacios."""
        ajustes = self.doc.sueltos.get("settings")
        pares = bool(ajustes and self.paquete.hay(ajustes) and self._si(self.doc.pieza(ajustes).raiz.hijo("evenAndOddHeaders")))
        salen = []
        for tipo in ("default", "first", *(("even",) if pares else ())):
            for vuelta in range(3):                # hacer la seccion si no la hay, el encabezado si no lo hay, y leerlo
                pieza = self.doc.pieza(self.doc.parte)
                secciones = sorted(pieza.raiz.todos("sectPr", sin=FUERA), key=lambda s: s.ini)
                if not secciones:
                    cuerpo, p = pieza.raiz.hijo("body"), pieza.prefijo
                    if cuerpo is None or not p:
                        raise Fallo("Ese Word no tiene un cuerpo donde escribir.", "EDITA_ROTO", 422)
                    pieza.cambia(cuerpo.cierra, cuerpo.cierra, f"<{p}sectPr></{p}sectPr>")
                    self.doc._guarda(self.doc.parte, pieza)
                    continue
                que = [s for s in secciones if self._si(s.hijo("titlePg"))] if tipo == "first" else secciones
                if not que:
                    break
                suyos = {s.ini: [_dato(h, "id") for h in s.hijos if h.nombre == clase + "Reference" and (_dato(h, "type") or "default") == tipo] for s in secciones}
                if any(suyos[s.ini] for s in secciones if s.ini <= que[0].ini) or vuelta == 2:
                    destinos = {i: d for i, (_c, d) in self.paquete.enlaces(self.doc.parte).items()}
                    salen += [destinos[i] for ids in suyos.values() for i in ids if i in destinos and destinos[i] not in salen]
                    break
                self._crea(clase, tipo, pieza, que[0])
        return salen

    @staticmethod
    def _si(n: Nodo | None) -> bool:
        return n is not None and _dato(n, "val") not in ("0", "false", "off")

    def _crea(self, clase: str, tipo: str, pieza: Pieza, seccion: Nodo) -> None:
        n, p = 1, pieza.prefijo
        while self.paquete.hay(parte := posixpath.join(posixpath.dirname(self.doc.parte), f"{clase}_liv{n}.xml")):
            n += 1
        raiz = "hdr" if clase == "header" else "ftr"
        self.paquete.pon(parte, f'{redacta.CABEZA}<w:{raiz} xmlns:w="{redacta.W}"><w:p><w:pPr><w:spacing w:after="0"/></w:pPr></w:p></w:{raiz}>'.encode())
        self.paquete.tipo_de("/" + parte, WORDML + clase + "+xml")
        rel = self.paquete.enlaza(self.doc.parte, clase, parte)
        mas = f'<{p}{clase}Reference xmlns:r="{redacta.OFICINA}" {p}type="{tipo}" r:id="{rel}"/>'
        if seccion.dentro == seccion.fin:         # <w:sectPr/>: se abre
            pieza.cambia(seccion.ini, seccion.fin, pieza.crudo[seccion.ini:seccion.fin - 2] + f">{mas}</{p}sectPr>".encode())
        else:
            pieza.cambia(seccion.dentro, seccion.dentro, mas)
        self.doc._guarda(self.doc.parte, pieza)
        self.doc.margenes = sorted({*self.doc.margenes, parte})

    # ───── Cambiar una y quitarla ─────

    def _dibujo(self, una: dict) -> tuple[Pieza, Nodo]:
        pieza = self.doc.pieza(una["parte"])
        d = list(pieza.raiz.todos("drawing", sin=FUERA))[una["k"]]
        self.doc._libre(d)
        return pieza, d

    def cambia(self, c) -> str:
        """La nueva ocupa el sitio de la que habia, sin deformarse."""
        foto, una = self._foto(c.get("imagen")), self._una(c)
        pieza, d = self._dibujo(una)
        if una["cuantas"] != 1:
            raise Fallo("Esa imagen es un grupo de varias: cámbiala en Word.", "IMAGEN_GRUPO", 409)
        ancho = _cifra(c.get("ancho"))
        k = ancho / foto["ancho"] if ancho else min(una["ancho"] / foto["ancho"], una["alto"] / foto["alto"]) if una["ancho"] and una["alto"] else 1 / 40
        cx, cy = (max(1, round(foto[x] * k * CM)) for x in ("ancho", "alto"))
        a, relleno = _dentro(d, "blip")[0], next(iter(_dentro(d, "srcRect")), None)
        pieza.cambia(a.ini, a.fin, f'<{a.crudo} xmlns:r="{redacta.OFICINA}" r:embed="{self._enlace(una["parte"], foto)}"/>')
        if relleno is not None:                    # el recorte era de la otra
            pieza.cambia(relleno.ini, relleno.fin, b"")
        for n in [*_dentro(d, "extent")[:1], *(e for x in _dentro(d, "xfrm")[:1] for e in x.hijos if _local(e) == "ext")]:
            abre = pieza.crudo[n.ini:n.dentro]
            pieza.cambia(n.ini, n.dentro, re.sub(rb'\bcy="[^"]*"', b'cy="%d"' % cy, re.sub(rb'\bcx="[^"]*"', b'cx="%d"' % cx, abre)))
        for n in _dentro(d, "docPr")[:1]:
            abre = re.sub(rb'\s(?:descr|title)="[^"]*"', b"", pieza.crudo[n.ini:n.dentro])
            fin = -2 if abre.endswith(b"/>") else -1
            pieza.cambia(n.ini, n.dentro, abre[:fin] + f' descr="{redacta._x(foto["nombre"])}"'.encode() + abre[fin:])
        self.doc._guarda(una["parte"], pieza)
        return f"imagen {una['n']} ({_lugar(una)}) cambiada por «{foto['nombre']}» ({_cm(cx / CM)} × {_cm(cy / CM)} cm)"

    def quita(self, c) -> str:
        una = self._una(c)
        pieza, d = self._dibujo(una)
        fuera, n = d, d.padre
        while n is not None and n.nombre not in ("p", "body"):
            if _local(n) == "AlternateContent" or n.nombre == "r" and not [h for h in n.hijos if h is not fuera and h.nombre != "rPr"]:
                fuera = n
            n = n.padre
        pieza.cambia(fuera.ini, fuera.fin, b"")
        self.doc._guarda(una["parte"], pieza)
        return f"quitada la imagen {una['n']} ({_lugar(una)})"


def _lugar(una: dict) -> str:
    return {"encabezado": "encabezado", "pie": "pie de página"}.get(una["donde"], "cuerpo")


def dicha(una: dict) -> str:
    return f"{una['n']}, {_lugar(una)}, {_cm(una['ancho'])} × {_cm(una['alto'])} cm" + (f" «{una['dice']}»" if una["dice"] else "")
