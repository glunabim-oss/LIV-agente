"""Cambiar un Word que ya existe: un texto, una celda, una fila, parrafos nuevos. Lo demas queda igual.

Cada cambio mira el documento, encuentra el sitio y toca solo ese trozo (ver `cirugia`). Lo nuevo
copia el aspecto de lo que tiene al lado: la letra, la sangria, la vineta, el borde de la tabla.
Ante algo que no se puede tocar sin riesgo (un campo, un control bloqueado, un dibujo) se dice y no
se toca.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from . import hechura_word, imagen_word, redacta
from .cirugia import Nodo, Paquete, Pieza, sin, x
from .errores import Fallo

W = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main", "http://purl.oclc.org/ooxml/wordprocessingml/main")
CAMBIOS = 60                       # los que se hacen de una vez
TEXTO = 20_000                     # letras que se ponen en un cambio
CALLA = ("del", "moveFrom", "txbxContent", "Fallback", "pPr", "rPr")    # lo que no es texto a la vista de este parrafo
IGUALES = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2009": " ", "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
                         "‘": "'", "’": "'", "–": "-", "—": "-", "\u2011": "-", "\t": " ", "\n": " "})
QUE = ("cambiar", "poner_detras", "poner_al_final", "celda", "fila", "quitar", "imagen", "cambiar_imagen", "quitar_imagen", "membrete", *hechura_word.QUE)
IMAGEN = re.compile(r"^\s*!\[([^\]\n]*)\]\(((?:[^()\n]|\([^()\n]*\))+)\)\s*$")


def _corto(texto: str, largo: int = 90) -> str:
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= largo else texto[:largo - 1] + "…"


# ───── Leer un parrafo letra a letra ────────────────────────────

class Letras:
    """El texto de un parrafo, sabiendo de que trozo del XML sale cada letra."""

    def __init__(self, pieza: Pieza, parrafo: Nodo):
        self.texto, self.de = [], []              # de[i] = (nodo, sitio dentro del nodo)
        self._baja(pieza, parrafo)
        self.texto = "".join(self.texto)

    def _baja(self, pieza, nodo):
        for h in nodo.hijos:
            if h.nombre in CALLA or h.nombre == "p":
                continue
            if h.nombre == "t":
                dicho = pieza.texto(h)
                self.texto.append(dicho)
                self.de += [(h, i) for i in range(len(dicho))]
            elif h.nombre in ("tab", "br", "cr", "noBreakHyphen") and h.padre.nombre == "r":
                self.texto.append({"tab": "\t", "noBreakHyphen": "-"}.get(h.nombre, "\n"))
                self.de.append((h, 0))
            elif h.nombre != "AlternateContent" and h.nombre != "mc:AlternateContent":
                self._baja(pieza, h)


def _busca(texto: str, que: str) -> list[tuple[int, int]]:
    """Donde esta, contando como iguales las comillas, los guiones y los espacios de cada programa."""
    if not que:
        return []
    llano, sitio, blanco = [], [], False
    for i, letra in enumerate(texto.translate(IGUALES)):
        if letra == " " and blanco:
            continue
        blanco = letra == " "
        llano.append(letra)
        sitio.append(i)
    llano = "".join(llano)
    que = re.sub(r" +", " ", que.translate(IGUALES)).strip()
    if not que:
        return []
    for igual in (lambda t: t, str.casefold):
        a, b = igual(llano), igual(que)
        if len(a) != len(llano):
            continue
        hallados, desde = [], a.find(b)
        while desde >= 0:
            hasta = desde + len(b) - 1
            hallados.append((sitio[desde], sitio[hasta] + 1))
            desde = a.find(b, desde + len(b))
        if hallados:
            return hallados
    return []


def _retoques(viejo: str, nuevo: str) -> list[tuple[int, int, str]]:
    """Lo que de verdad cambia entre dos textos: (desde, hasta, lo nuevo). Asi «el **caudal** es 300» conserva su
    negrita al pasar a 350, y las comillas del documento no pasan a ser las del modelo."""
    trozos = lambda t: re.findall(r"\w+|\s|[^\w\s]", t)
    a, b = trozos(viejo), trozos(nuevo)
    iguales = SequenceMatcher(None, [t.translate(IGUALES) for t in a], [t.translate(IGUALES) for t in b], autojunk=False)
    if iguales.ratio() < 0.35:
        return [(0, len(viejo), nuevo)]
    sitio = [0]
    for t in a:
        sitio.append(sitio[-1] + len(t))
    return [(sitio[i], sitio[j], "".join(b[k:m])) for que, i, j, k, m in iguales.get_opcodes() if que != "equal"]


def _sin_adorno(que: str) -> str:
    """Lo que `leer_archivo` pone delante al ensenarlo (# titulo, - lista) no esta en el documento."""
    return re.sub(r"^\s*(?:#{1,6}\s+|[-•]\s+|\d{1,3}[.)]\s+)", "", que)


# ───── El documento ─────────────────────────────────────────────

class Word:
    def __init__(self, paquete: Paquete, trae=None, proteje: bool = True):
        self.paquete = paquete
        self.imagenes = imagen_word.Imagenes(self, trae)
        self.hechura = hechura_word.Hechura(self)
        principal = next((d for clase, d in paquete.enlaces("").values() if clase == "officeDocument"), "word/document.xml")
        self.parte = principal
        self.notas: list[str] = []
        self.sueltos = {c: d for c, d in paquete.enlaces(principal).values() if c in ("settings", "styles", "numbering")}
        self.margenes = sorted({d for c, d in paquete.enlaces(principal).values() if c in ("header", "footer")})
        self._estilos = None
        if proteje:
            self._protegido()

    def pieza(self, parte: str) -> Pieza:
        return Pieza(self.paquete.lee(parte), W)

    def _protegido(self):
        donde = self.sueltos.get("settings")
        if not donde or not self.paquete.hay(donde):
            return
        for n in self.pieza(donde).raiz.hijos:
            if n.nombre == "documentProtection" and _dato(n, "enforcement") in ("1", "true", "on"):
                if _dato(n, "edit") != "trackedChanges":
                    raise Fallo("Ese Word está protegido contra cambios. Quita la protección en Word (Revisar, Restringir "
                                "edición) y lo cambio.", "EDITA_PROTEGIDO", 409)
                self.notas.append("El documento pide que los cambios queden marcados; los míos no llevan marca de revisión.")
            elif n.nombre == "trackRevisions" and _dato(n, "val") not in ("0", "false", "off"):
                self.notas.append("Tiene puesto el control de cambios; los míos no llevan marca de revisión.")

    # ───── Los estilos de titulo que trae ────────────────────────

    def estilos(self) -> dict[str, str]:
        """Los estilos de parrafo: su nombre de siempre («heading 1», aunque Word diga «Titulo 1») y el interno.
        De paso, cuales son de lista de puntos."""
        if self._estilos is None:
            self._estilos, self._de_punto = {}, []
            donde = self.sueltos.get("styles")
            if donde and self.paquete.hay(donde):
                puntos = self._numeros_de_punto()
                for n in self.pieza(donde).raiz.hijos:
                    nombre = n.hijo("name")
                    if n.nombre != "style" or nombre is None or _dato(n, "type") != "paragraph":
                        continue
                    self._estilos[_dato(nombre, "val").lower()] = _dato(n, "styleId")
                    num = n.hijo("pPr") and n.hijo("pPr").hijo("numPr")
                    if num and num.hijo("numId") is not None and _dato(num.hijo("numId"), "val") in puntos:
                        self._de_punto.append(_dato(n, "styleId"))
        return self._estilos

    def titulo(self, nivel: int) -> str:
        """El nombre interno del estilo de ese titulo, o vacio si el documento no lo tiene."""
        return self.estilos().get(f"heading {nivel}", "")

    # ───── Un cambio ─────────────────────────────────────────────

    def hace(self, cambio: dict) -> str:
        que = str(cambio.get("que") or "").strip()
        if que not in QUE:
            raise Fallo(f"No sé hacer «{_corto(que, 30)}». Lo que se puede: {', '.join(QUE)}.", "EDITA_QUE", 400)
        if len(str(cambio.get("pon") or "")) > TEXTO:
            raise Fallo("Ese texto es demasiado largo para ponerlo de una vez.", "EDITA_LARGO", 413)
        return self.hechura.hace(que, cambio) if que in hechura_word.QUE else getattr(self, "_" + que)(cambio)

    def _imagen(self, c) -> str:
        return self.imagenes.pon(c)

    def _cambiar_imagen(self, c) -> str:
        return self.imagenes.cambia(c)

    def _quitar_imagen(self, c) -> str:
        return self.imagenes.quita(c)

    def _membrete(self, c) -> str:
        """El logo y los textos de una empresa: los trae `edita`, ya resueltos. El modelo solo dice de cual."""
        return self.imagenes.membrete(c["membrete"], c.get("raya", True))

    def _guarda(self, parte: str, pieza: Pieza):
        self.paquete.pon(parte, pieza.hecha())

    def _parrafos(self, pieza: Pieza):
        cuerpo = pieza.raiz.hijo("body") or pieza.raiz
        yield from cuerpo.todos("p", sin=("del", "moveFrom", "Fallback", "mc:Fallback"))

    def _libre(self, nodo: Nodo):
        """Que no este dentro de algo que Word no deja tocar o que se rellena solo."""
        n = nodo
        while n is not None:
            if n.nombre == "sdt":
                pr = n.hijo("sdtPr")
                if pr is not None:
                    cierre = pr.hijo("lock")
                    if cierre is not None and any("ontentLocked" in v for v in cierre.attrs.values()):
                        raise Fallo("Ese texto está en un campo bloqueado de la plantilla: hay que cambiarlo en Word.", "EDITA_CAMPO", 409)
                    if pr.hijo("dataBinding") is not None:
                        raise Fallo("Ese texto sale de las propiedades del documento y Word lo volvería a poner: cámbialo en "
                                    "Word (Archivo, Información).", "EDITA_CAMPO", 409)
            n = n.padre

    # ── cambiar un texto por otro

    def _cambiar(self, c) -> str:
        busca, pon = str(c.get("busca") or ""), str(c.get("pon") or "")
        if not busca.strip():
            raise Fallo("Hace falta el texto que hay que cambiar, en `busca`.", "EDITA_BUSCA", 400)
        for dicho in dict.fromkeys((busca, _sin_adorno(busca))):
            for partes in ([self.parte], self.margenes):
                sitios = [(p, n, a, b) for p in partes for n, a, b in self._sitios(p, dicho)]
                if c.get("todas") and partes == [self.parte] and sitios:
                    sitios += [(p, n, a, b) for p in self.margenes for n, a, b in self._sitios(p, dicho)]
                if sitios:
                    resto = self._lo_que_sigue(sitios, pon)
                    hecho = self._pone_en(sitios, dicho, pon.split("\n")[0] if resto else pon, bool(c.get("todas")))
                    if resto:                          # lo de abajo son parrafos suyos, no lineas pegadas al que se cambia
                        pieza = self.pieza(self.parte)
                        p = list(self._parrafos(pieza))[sitios[0][1]]
                        pieza.cambia(p.fin, p.fin, self._bloques(pieza, resto, p, como=p))
                        self._guarda(self.parte, pieza)
                        hecho += f", y debajo: «{_corto(resto)}»"
                    return hecho
        raise self._no_esta(busca)

    def _lo_que_sigue(self, sitios, pon: str) -> str:
        """Si lo nuevo trae varias lineas y lo que se cambia llega al final de su parrafo, las de despues de la primera."""
        primera, _, resto = pon.replace("\r\n", "\n").partition("\n")
        if not (primera.strip() and resto.strip()) or len(sitios) != 1 or sitios[0][0] != self.parte:
            return ""
        pieza = self.pieza(self.parte)
        p = list(self._parrafos(pieza))[sitios[0][1]]
        pr = p.hijo("pPr")
        if pr is not None and pr.hijo("sectPr") is not None:
            return ""
        return resto if sitios[0][3] >= len(Letras(pieza, p).texto.rstrip()) else ""

    def _sitios(self, parte: str, busca: str):
        if not self.paquete.hay(parte):
            return []
        pieza = self.pieza(parte)
        return [(i, a, b) for i, p in enumerate(self._parrafos(pieza)) for a, b in _busca(Letras(pieza, p).texto, busca)]

    def _no_esta(self, busca: str) -> Fallo:
        pista = ""
        if " | " in busca or "\t" in busca:
            pista = " Eso son varias celdas de una tabla: usa «celda», con el número de tabla, fila y columna."
        elif "\n" in busca.strip():
            pista = " Va en varios párrafos: cámbialos de uno en uno."
        return Fallo(f"En el documento no está «{_corto(busca)}» tal cual.{pista or ' Léelo antes y copia el texto exacto.'}", "EDITA_NADA", 404)

    def _pone_en(self, sitios, busca, pon, todas) -> str:
        if len(sitios) > 1 and not todas:
            trozos = []
            for parte, i, a, b in sitios[:4]:
                pieza = self.pieza(parte)
                texto = Letras(pieza, list(self._parrafos(pieza))[i]).texto
                trozos.append(f"«…{_corto(texto[max(0, a - 35):b + 35], 90)}…»")
            raise Fallo(f"«{_corto(busca, 50)}» sale {len(sitios)} veces: {'; '.join(trozos)}. Di más texto de alrededor, o "
                        "`todas` si hay que cambiarlo en todas.", "EDITA_VARIOS", 409)
        por_parte: dict[str, list] = {}
        for parte, i, a, b in sitios:
            por_parte.setdefault(parte, []).append((i, a, b))
        for parte, suyos in por_parte.items():
            # De atras adelante y una a una: dos cambios en la misma frase no se pisan.
            for i, a, b in sorted(suyos, reverse=True):
                pieza = self.pieza(parte)
                viejo = Letras(pieza, list(self._parrafos(pieza))[i]).texto[a:b]
                for desde, hasta, nuevo in reversed(_retoques(viejo, pon)):
                    pieza = self.pieza(parte)
                    self._sustituye(pieza, list(self._parrafos(pieza))[i], a + desde, a + hasta, nuevo)
                    self._guarda(parte, pieza)
        donde = "" if set(por_parte) == {self.parte} else " (en el encabezado o el pie)" if self.parte not in por_parte else " (y en el encabezado o el pie)"
        veces = f" · {len(sitios)} veces" if len(sitios) > 1 else ""
        return f"«{_corto(busca)}» → «{_corto(pon)}»{veces}{donde}" if pon.strip() else f"quitado «{_corto(busca)}»{veces}{donde}"

    def _sustituye(self, pieza: Pieza, parrafo: Nodo, a: int, b: int, pon: str):
        letras = Letras(pieza, parrafo)
        tocadas = letras.de[a:b]
        for nodo, _ in tocadas or letras.de[max(0, a - 1):a]:
            self._libre(nodo)
        # Donde se escribe: en el primer texto que se toca; si solo se anade, en la letra de antes (o la de despues).
        ancla = next((d for d in tocadas if d[0].nombre == "t"), None)
        if ancla is None:
            vecinas = [d for d in (letras.de[a - 1:a] if a else []) if d[0].nombre == "t"] + [d for d in letras.de[b:b + 1] if d[0].nombre == "t"]
            if not vecinas:
                raise Fallo("Ahí no hay letras a las que copiar el aspecto. Cambia un trozo más largo.", "EDITA_SITIO", 422)
            nodo, i = vecinas[0]
            ancla = (nodo, i + 1) if a and vecinas[0] == letras.de[a - 1] else (nodo, i)
        nodos: dict[int, tuple[Nodo, set]] = {}
        for nodo, i in tocadas:
            nodos.setdefault(nodo.ini, (nodo, set()))[1].add(i)
        nodos.setdefault(ancla[0].ini, (ancla[0], set()))
        for nodo, fuera in nodos.values():
            if nodo.nombre != "t":
                pieza.cambia(nodo.ini, nodo.fin, b"")
                continue
            texto = pieza.texto(nodo)
            nuevo = []
            for i in range(len(texto) + 1):
                if nodo is ancla[0] and i == ancla[1]:
                    nuevo.append(pon)
                if i < len(texto) and i not in fuera:
                    nuevo.append(texto[i])
            pieza.cambia(nodo.ini, nodo.fin, _letra(pieza.prefijo, "".join(nuevo)))
        # Un hueco de plantilla («Haga clic aqui») deja de serlo al escribir en el.
        caja = ancla[0].sube("sdt")
        muestra = caja and caja.hijo("sdtPr") and caja.hijo("sdtPr").hijo("showingPlcHdr")
        if muestra:
            pieza.cambia(muestra.ini, muestra.fin, b"")

    # ── parrafos nuevos

    def _poner_detras(self, c) -> str:
        busca = str(c.get("busca") or "")
        if not busca.strip():
            raise Fallo("Hace falta un texto del párrafo que va antes, en `busca`.", "EDITA_BUSCA", 400)
        pieza = self.pieza(self.parte)
        p, texto = self._un_parrafo(pieza, busca)
        self._libre(p)
        pr = p.hijo("pPr")
        if pr is not None and pr.hijo("sectPr") is not None:
            raise Fallo("Ese párrafo cierra una sección: ponlo detrás de otro.", "EDITA_SECCION", 409)
        pieza.cambia(p.fin, p.fin, self._bloques(pieza, str(c.get("pon") or ""), p))
        self._guarda(self.parte, pieza)
        return f"puesto detrás de «{_corto(texto, 50)}»: «{_corto(c.get('pon') or '')}»"

    def _poner_al_final(self, c) -> str:
        pieza = self.pieza(self.parte)
        cuerpo = pieza.raiz.hijo("body")
        if cuerpo is None:
            raise Fallo("Ese Word no tiene un cuerpo donde escribir.", "EDITA_ROTO", 422)
        seccion = next((h for h in reversed(cuerpo.hijos) if h.nombre == "sectPr"), None)
        sitio = seccion.ini if seccion is not None else cuerpo.cierra
        pieza.cambia(sitio, sitio, self._bloques(pieza, str(c.get("pon") or ""), None))
        self._guarda(self.parte, pieza)
        return f"puesto al final: «{_corto(c.get('pon') or '')}»"

    def rehace(self, texto: str) -> None:
        """El cuerpo entero, otro, con los estilos de este: queda la hoja, el encabezado y el pie. Es para `formatos`; no es un cambio que se pida."""
        pieza = self.pieza(self.parte)
        cuerpo = pieza.raiz.hijo("body")
        if cuerpo is None:
            raise Fallo("Ese Word no tiene un cuerpo donde escribir.", "EDITA_ROTO", 422)
        ultima = next((h for h in reversed(cuerpo.hijos) if h.nombre == "sectPr"), None)
        # Si el encabezado cuelga de una seccion de antes, la ultima lo heredaba: al irse aquella, se lo queda esta.
        clave = lambda h: (h.nombre, _dato(h, "type") or "default")                                       # noqa: E731
        suyos = {clave(h) for h in ultima.hijos if h.nombre.endswith("Reference")} if ultima is not None else set()
        faltan = {}
        for s in sorted((s for s in cuerpo.todos("sectPr", sin=("sectPrChange",)) if s is not ultima), key=lambda s: s.ini):
            faltan.update({clave(h): pieza.bytes_de(h) for h in s.hijos if h.nombre.endswith("Reference") and clave(h) not in suyos})
        nuevo = self._bloques(pieza, texto, None)
        pieza.cambia(cuerpo.dentro, ultima.ini if ultima is not None else cuerpo.cierra, nuevo)
        if faltan and ultima is not None and ultima.dentro != ultima.fin:
            pieza.cambia(ultima.dentro, ultima.dentro, b"".join(faltan.values()))
        self._guarda(self.parte, pieza)

    def _un_parrafo(self, pieza: Pieza, busca: str):
        """El parrafo que lleva ese texto. Si hay varios, el que es justo eso; si no, se pregunta."""
        todos = [(p, Letras(pieza, p).texto) for p in self._parrafos(pieza)]
        for dicho in dict.fromkeys((busca, _sin_adorno(busca))):
            hallados = [(p, t) for p, t in todos if _busca(t, dicho)]
            if len(hallados) > 1:
                justos = [(p, t) for p, t in hallados if _busca(t, dicho)[0] == (len(t) - len(t.lstrip()), len(t.rstrip()))]
                hallados = justos if len(justos) == 1 else hallados
            if len(hallados) > 1:
                raise Fallo(f"Hay {len(hallados)} párrafos con «{_corto(dicho, 50)}»: " +
                            "; ".join(f"«{_corto(t, 60)}»" for _, t in hallados[:4]) + ". Di más texto del que quieres.", "EDITA_VARIOS", 409)
            if hallados:
                return hallados[0]
        raise self._no_esta(busca)

    def _aspecto(self, pieza: Pieza, ancla: Nodo | None):
        """Como son los parrafos normales de por ahi: (propiedades del parrafo, de la letra)."""
        todos = list(self._parrafos(pieza))
        en_tabla = ancla is not None and ancla.sube("tc") is not None
        if en_tabla:
            todos = [p for p in todos if p.sube("tc") is ancla.sube("tc")]
        else:
            todos = [p for p in todos if p.sube("tc", "txbxContent") is None]
        desde = next((i for i, p in enumerate(todos) if p is ancla), len(todos) - 1)
        for p in [*todos[desde:desde + 1], *todos[desde + 1:desde + 30], *reversed(todos[max(0, desde - 60):desde])]:
            if self._normal(pieza, p):
                return _copia_pr(pieza, p), self._letra_de(pieza, p)
        return b"", b""

    def _normal(self, pieza: Pieza, p: Nodo) -> bool:
        if len(Letras(pieza, p).texto.strip()) < 25 and p.sube("tc") is None:
            return False
        pr = p.hijo("pPr")
        if pr is None:
            return True
        if pr.hijo("numPr") is not None or pr.hijo("outlineLvl") is not None:
            return False
        nombre = _dato(pr.hijo("pStyle"), "val")
        return not any(dentro == nombre and re.match(r"heading|title|subtitle|toc|caption|list", clave)
                       for clave, dentro in self.estilos().items())

    def _letra_de(self, pieza: Pieza, p: Nodo) -> bytes:
        """El aspecto de la letra que mas sale en ese parrafo."""
        mejor, largo = b"", -1
        for r in p.todos("r", sin=("p", "del", "moveFrom")):
            n = sum(len(pieza.texto(t)) for t in r.hijos if t.nombre == "t")
            if n > largo:
                pr = r.hijo("rPr")
                mejor, largo = (pieza.bytes_de(pr) if pr is not None else b""), n
        return _limpia_letra(mejor, pieza.prefijo)

    def _vineta(self, pieza: Pieza, ancla: Nodo | None) -> bytes:
        """Las propiedades de una lista de puntos que ya haya en el documento, la mas cercana; si no hay
        ninguna, las del estilo de lista que traiga la plantilla."""
        puntos = self._numeros_de_punto()
        self.estilos()
        todos = [p for p in self._parrafos(pieza) if p.sube("tc", "txbxContent") is None or p is ancla]
        desde = next((i for i, p in enumerate(todos) if p is ancla), len(todos))
        for p in [*reversed(todos[:desde + 1]), *todos[desde + 1:]]:
            pr = p.hijo("pPr")
            num = pr.hijo("numPr") if pr is not None else None
            if num is not None and _dato(num.hijo("numId"), "val") in puntos:
                return _copia_pr(pieza, p)
            if num is None and pr is not None and _dato(pr.hijo("pStyle"), "val") in self._de_punto:
                return _copia_pr(pieza, p)
        suyo = self.estilos().get("list bullet")
        if suyo in self._de_punto:
            return f'<{pieza.prefijo}pPr><{pieza.prefijo}pStyle {pieza.prefijo or "w:"}val="{x(suyo)}"/></{pieza.prefijo}pPr>'.encode()
        return b""

    def _numeros_de_punto(self) -> set[str]:
        donde = self.sueltos.get("numbering")
        if not donde or not self.paquete.hay(donde):
            return set()
        clase, sale = {}, set()
        for n in self.pieza(donde).raiz.hijos:
            if n.nombre == "abstractNum":
                clase[_dato(n, "abstractNumId")] = _dato(n.hijo("lvl") and n.hijo("lvl").hijo("numFmt"), "val")
            elif n.nombre == "num" and clase.get(_dato(n.hijo("abstractNumId"), "val")) == "bullet":
                sale.add(_dato(n, "numId"))
        return sale

    def _bloques(self, pieza: Pieza, texto: str, ancla: Nodo | None, como: Nodo | None = None) -> bytes:
        """Markdown sencillo, con el aspecto del documento; o con el de ese parrafo, si se dice `como`."""
        lineas = redacta.RARAS.sub("", texto.replace("\r\n", "\n")).split("\n")
        if not any(linea.strip() for linea in lineas):
            raise Fallo("Hace falta el texto que hay que poner, en `pon`.", "EDITA_TEXTO", 400)
        p = pieza.prefijo
        pr, letra = (_copia_pr(pieza, como), self._letra_de(pieza, como)) if como is not None else self._aspecto(pieza, ancla)
        sale, i, cuenta = [], 0, 0
        while i < len(lineas):
            linea = lineas[i].strip()
            i += 1
            if not linea:
                continue
            if foto := IMAGEN.match(linea):
                sale.append(self.imagenes.bloque(pieza, self.parte, self.imagenes._foto(foto[2]), foto[1])[0])
                continue
            if redacta.FILA.match(linea):
                filas = [linea]
                while i < len(lineas) and redacta.FILA.match(lineas[i].strip()):
                    filas.append(lineas[i].strip())
                    i += 1
                filas = [redacta._celdas(f) for f in filas if not redacta.RAYA.match(f)]
                sale.append(redacta._tabla(filas).encode("utf-8").replace(b"<w:", b"<" + p.encode()).replace(b"</w:", b"</" + p.encode())
                            .replace(b" w:", b" " + p.encode()) if p != "w:" and p else redacta._tabla(filas).encode("utf-8"))
                if not p:
                    raise Fallo("En ese documento no sé poner una tabla nueva sin riesgo.", "EDITA_TABLA", 422)
                continue
            titulo, punto, numero = redacta.TITULO.match(linea), redacta.VINETA.match(linea), redacta.NUMERO.match(linea)
            if titulo:
                nivel = len(titulo.group(1))
                estilo = self.titulo(nivel)
                suyo = f'<{p}pPr><{p}pStyle {p or "w:"}val="{x(estilo)}"/></{p}pPr>'.encode() if estilo else pr
                sale.append(self._parrafo(p, suyo, b"" if estilo else letra, titulo.group(2), negrita=not estilo))
                self.titulos = True
            elif numero and (cuenta := cuenta if cuenta and int(numero.group(2)) != 1 else self._otra_cuenta(p)):
                suyo = f'<{p}pPr><{p}numPr><{p}ilvl {p or "w:"}val="0"/><{p}numId {p or "w:"}val="{cuenta}"/></{p}numPr></{p}pPr>'.encode()
                sale.append(self._parrafo(p, suyo, letra, numero.group(3)))
            elif punto:
                vineta = self._vineta(pieza, ancla)
                sale.append(self._parrafo(p, vineta or pr, letra, punto.group(2) if vineta else "– " + punto.group(2)))
            else:
                sale.append(self._parrafo(p, pr, letra, linea))
        return b"".join(sale)

    def _otra_cuenta(self, p: str) -> int:
        """Una lista numerada nueva, que empieza en 1. Devuelve su numero."""
        donde = self.sueltos.get("numbering")
        if not donde or not self.paquete.hay(donde):
            carpeta = self.parte.rpartition("/")[0]
            donde = f"{carpeta}/numbering.xml" if carpeta else "numbering.xml"
            self.paquete.pon(donde, f'{redacta.CABEZA}<w:numbering xmlns:w="{redacta.W}"></w:numbering>'.encode())
            self.paquete.tipo_de("/" + donde, imagen_word.WORDML + "numbering+xml")
            self.paquete.enlaza(self.parte, "numbering", donde)
            self.sueltos["numbering"] = donde
        pieza = self.pieza(donde)
        q = pieza.prefijo
        if not q:
            return 0
        ids = lambda clase, dato: [int(v) for n in pieza.raiz.hijos if n.nombre == clase and (v := _dato(n, dato)).isdigit()]      # noqa: E731
        una, otra = max(ids("abstractNum", "abstractNumId"), default=-1) + 1, max(ids("num", "numId"), default=0) + 1
        niveles = redacta._niveles("numero").replace("<w:", "<" + q).replace("</w:", "</" + q).replace(" w:", " " + q)
        nums = [n for n in pieza.raiz.hijos if n.nombre == "num"]
        vale = lambda n: n.nombre in ("abstractNum", "numPicBullet")      # noqa: E731
        sitio = nums[0].ini if nums else next((n.fin for n in reversed(pieza.raiz.hijos) if vale(n)), pieza.raiz.dentro if pieza.raiz.dentro != pieza.raiz.fin else None)
        abstracta = f'<{q}abstractNum {q}abstractNumId="{una}"><{q}multiLevelType {q}val="hybridMultilevel"/>{niveles}</{q}abstractNum>'
        suya = f'<{q}num {q}numId="{otra}"><{q}abstractNumId {q}val="{una}"/></{q}num>'
        if sitio is None:                         # <w:numbering/>: se abre
            pieza.cambia(pieza.raiz.ini, pieza.raiz.fin, pieza.crudo[pieza.raiz.ini:pieza.raiz.fin - 2] + f">{abstracta}{suya}</{pieza.raiz.crudo}>".encode())
        else:
            pieza.cambia(sitio, sitio, abstracta)
            pieza.cambia(nums[-1].fin if nums else sitio, nums[-1].fin if nums else sitio, suya)
        self._guarda(donde, pieza)
        return otra

    titulos = False

    @staticmethod
    def _parrafo(p: str, pr: bytes, letra: bytes, texto: str, negrita: bool = False) -> bytes:
        trozos = []
        for trozo in redacta.TROZO.split(texto):
            if not trozo:
                continue
            suya, fuerte, cursiva = trozo, negrita, False
            if len(trozo) > 4 and trozo.startswith("**") and trozo.endswith("**"):
                suya, fuerte = trozo[2:-2], True
            elif len(trozo) > 2 and trozo[0] == trozo[-1] == "*" and redacta.TROZO.fullmatch(trozo):
                suya, cursiva = trozo[1:-1], True
            elif len(trozo) > 2 and trozo[0] == trozo[-1] == "`":
                suya = trozo[1:-1]
            trozos.append(f"<{p}r>".encode() + _mas_letra(letra, p, fuerte, cursiva) + _letra(p, suya) + f"</{p}r>".encode())
        return f"<{p}p>".encode() + pr + b"".join(trozos) + f"</{p}p>".encode()

    # ── tablas

    def _tabla(self, pieza: Pieza, c):
        cuerpo = pieza.raiz.hijo("body") or pieza.raiz
        tablas = list(cuerpo.todos("tbl", sin=("tbl", "p", "del")))
        if not tablas:
            raise Fallo("Ese Word no tiene tablas.", "EDITA_TABLA", 404)
        n = _entero(c.get("tabla"), 1 if len(tablas) == 1 else 0)
        if not 1 <= n <= len(tablas):
            raise Fallo(f"Hay {len(tablas)} tablas: di cuál en `tabla`, contando desde 1.", "EDITA_TABLA", 404)
        filas = [f for f in tablas[n - 1].todos("tr", sin=("tbl", "tr"))]
        return n, tablas[n - 1], filas

    @staticmethod
    def _celdas(fila: Nodo) -> list[Nodo]:
        return list(fila.todos("tc", sin=("tbl", "tc")))

    def _dice_celda(self, pieza: Pieza, celda: Nodo) -> str:
        return " ".join(" ".join(Letras(pieza, p).texto for p in celda.todos("p", sin=("p",))).split())

    def _una_celda(self, pieza: Pieza, c):
        n, _, filas = self._tabla(pieza, c)
        f, k = _entero(c.get("fila")), _entero(c.get("columna"))
        if not 1 <= f <= len(filas):
            raise Fallo(f"La tabla {n} tiene {len(filas)} filas, contando la cabecera.", "EDITA_FILA", 404)
        celdas = self._celdas(filas[f - 1])
        if not 1 <= k <= len(celdas):
            raise Fallo(f"Esa fila tiene {len(celdas)} celdas.", "EDITA_COLUMNA", 404)
        return n, f, k, celdas[k - 1], filas

    def _celda(self, c) -> str:
        pieza = self.pieza(self.parte)
        n, f, k, celda, filas = self._una_celda(pieza, c)
        antes = self._dice_celda(pieza, celda)
        self._libre(celda)
        pieza.cambia(celda.ini, celda.fin, self._celda_con(pieza, celda, str(c.get("pon") or ""), filas))
        self._guarda(self.parte, pieza)
        return f"tabla {n}, fila {f}, columna {k}: «{_corto(antes, 60)}» → «{_corto(c.get('pon') or '', 60)}»"

    def _celda_con(self, pieza: Pieza, celda: Nodo, texto: str, filas: list[Nodo], limpia: bool = False) -> bytes:
        """Esa celda con otro texto dentro: conserva su ancho, su borde, su alineacion y su letra."""
        p = pieza.prefijo
        if any(True for nombre in ("tbl", "drawing", "pict", "object", "sdt", "fldChar", "fldSimple") for _ in celda.todos(nombre)):
            if limpia and not any(True for nombre in ("tbl", "sdt") for _ in celda.todos(nombre)):
                pass                              # en una fila copiada, el dibujo o el campo de la de arriba sobra
            else:
                raise Fallo("En esa celda hay algo más que texto (un dibujo, un campo u otra tabla): hay que cambiarla en Word.", "EDITA_CELDA", 409)
        suyo = celda.hijo("p")
        letra = self._letra_de(pieza, suyo) if suyo is not None else b""
        if not letra and suyo is not None and suyo.hijo("pPr") is not None and suyo.hijo("pPr").hijo("rPr") is not None:
            letra = _limpia_letra(pieza.bytes_de(suyo.hijo("pPr").hijo("rPr")), p)
        if not letra and suyo is not None and not Letras(pieza, suyo).texto:
            letra = self._letra_vecina(pieza, celda, filas)
        cabeza = suyo.hijo("pPr") if suyo is not None else None
        pr = sin(pieza.bytes_de(cabeza), p, "sectPr", "pPrChange") if cabeza is not None else b""
        propia = celda.hijo("tcPr")
        abre = pieza.crudo[celda.ini:celda.dentro] if celda.cierra != celda.dentro or celda.hijos else f"<{p}tc>".encode()
        lineas = texto.replace("\r\n", "\n").split("\n") or [""]
        dentro = b"".join(self._parrafo(p, pr, letra, linea) for linea in lineas)
        return abre + (pieza.bytes_de(propia) if propia is not None else b"") + dentro + f"</{p}tc>".encode()

    def _letra_vecina(self, pieza: Pieza, celda: Nodo, filas: list[Nodo]) -> bytes:
        """Una celda vacia no dice con que letra se escribe en ella: se mira la de su columna y la de su fila."""
        for fila in filas:
            suyas = self._celdas(fila)
            if celda in suyas:
                k = suyas.index(celda)
                i = filas.index(fila)
                for otra in [*reversed(filas[1:i]), *filas[i + 1:]]:
                    celdas = self._celdas(otra)
                    parrafo = celdas[k].hijo("p") if k < len(celdas) else None
                    if parrafo is not None and Letras(pieza, parrafo).texto.strip():
                        return self._letra_de(pieza, parrafo)
        return b""

    def _fila(self, c) -> str:
        pieza = self.pieza(self.parte)
        n, tabla, filas = self._tabla(pieza, c)
        valores = c.get("valores") or [v.strip() for v in str(c.get("pon") or "").strip().strip("|").split("|") if str(c.get("pon") or "").strip()]
        if not isinstance(valores, list) or not valores:
            raise Fallo("Hace falta lo que va en cada celda de la fila, en `valores`.", "EDITA_VALORES", 400)
        if not filas:
            raise Fallo("Esa tabla no tiene filas de las que copiar el aspecto.", "EDITA_FILA", 422)
        total = ""
        detras = _entero(c.get("fila"), 0)
        if detras:
            if not 1 <= detras <= len(filas):
                raise Fallo(f"La tabla {n} tiene {len(filas)} filas, contando la cabecera.", "EDITA_FILA", 404)
        else:
            detras = len(filas)
            ultima = next((t for t in (self._dice_celda(pieza, k) for k in self._celdas(filas[-1])) if t), "")
            if len(filas) > 2 and re.match(r"(?i)\s*(sub)?total|suma\b", ultima):
                detras, total = detras - 1, f", encima de «{_corto(ultima, 30)}»: revisa el total, que en Word no se recalcula solo"
        modelo = filas[detras - 1] if detras > 1 or len(filas) == 1 else filas[1]
        celdas = self._celdas(modelo)
        valores = [str(v if v is not None else "") for v in valores]
        if len(valores) > len(celdas):
            raise Fallo(f"Esa tabla tiene {len(celdas)} columnas y me das {len(valores)} valores.", "EDITA_VALORES", 400)
        self._libre(modelo)
        p, trozos, desde = pieza.prefijo, [], modelo.ini
        for k, celda in enumerate(celdas):
            pr = celda.hijo("tcPr")
            if pr is not None and pr.hijo("vMerge") is not None:
                raise Fallo("Esa fila tiene celdas unidas con las de arriba o abajo: añádela en Word.", "EDITA_UNIDAS", 409)
            trozos += [pieza.crudo[desde:celda.ini], self._celda_con(pieza, celda, valores[k] if k < len(valores) else "", filas, limpia=True)]
            desde = celda.fin
        trozos.append(pieza.crudo[desde:modelo.fin])
        nueva = sin(b"".join(trozos), p, "tblHeader", "bookmarkStart", "bookmarkEnd", "trPrChange")
        nueva = re.sub(rb'\s[\w]+:(?:paraId|textId)="[^"]*"', b"", nueva)
        pieza.cambia(filas[detras - 1].fin, filas[detras - 1].fin, nueva)
        self._guarda(self.parte, pieza)
        return f"tabla {n}: fila nueva «{_corto(' | '.join(valores), 80)}»{total}"

    # ── quitar

    def _quitar(self, c) -> str:
        pieza = self.pieza(self.parte)
        if c.get("fila") not in (None, "", 0):
            n, tabla, filas = self._tabla(pieza, c)
            f = _entero(c.get("fila"))
            if not 1 <= f <= len(filas):
                raise Fallo(f"La tabla {n} tiene {len(filas)} filas, contando la cabecera.", "EDITA_FILA", 404)
            if len(filas) == 1:
                raise Fallo("Es la única fila de esa tabla: quita la tabla en Word.", "EDITA_FILA", 409)
            fila = filas[f - 1]
            if any(k.hijo("tcPr") is not None and k.hijo("tcPr").hijo("vMerge") is not None for k in self._celdas(fila)):
                raise Fallo("Esa fila tiene celdas unidas con las de arriba o abajo: quítala en Word.", "EDITA_UNIDAS", 409)
            self._libre(fila)
            dicho = " | ".join(self._dice_celda(pieza, k) for k in self._celdas(fila))
            pieza.cambia(fila.ini, fila.fin, b"")
            self._guarda(self.parte, pieza)
            return f"tabla {n}: quitada la fila «{_corto(dicho, 80)}»"
        busca = str(c.get("busca") or "")
        if not busca.strip():
            raise Fallo("Hace falta un texto del párrafo que hay que quitar, en `busca`.", "EDITA_BUSCA", 400)
        if c.get("hasta") or c.get("apartado"):
            desde, fin, cuantos = self.hechura.tramo(pieza, c)
            pieza.cambia(desde, fin, b"")
            self._guarda(self.parte, pieza)
            self.hechura._a_mano()
            return f"quitado desde «{_corto(busca, 50)}»" + (f" hasta «{_corto(c['hasta'], 50)}»" if c.get("hasta") else ", con todo su apartado") + f" ({cuantos} bloques)"
        p, texto = self._un_parrafo(pieza, busca)
        self._libre(p)
        pr = p.hijo("pPr")
        if pr is not None and pr.hijo("sectPr") is not None:
            raise Fallo("Ese párrafo cierra una sección del documento: quítalo en Word.", "EDITA_SECCION", 409)
        if any(True for nombre in ("drawing", "pict", "object") for _ in p.todos(nombre)):
            raise Fallo("Ese párrafo lleva una imagen: quítalo en Word.", "EDITA_DIBUJO", 409)
        campos = [_dato(f, "fldCharType") for f in p.todos("fldChar")]
        if campos.count("begin") != campos.count("end"):
            raise Fallo("Ese párrafo es parte de un campo (un índice, por ejemplo): quítalo en Word.", "EDITA_CAMPO", 409)
        if p.padre.nombre == "tc" and sum(h.nombre == "p" for h in p.padre.hijos) == 1:
            queda = f"<{pieza.prefijo}p>".encode() + (pieza.bytes_de(pr) if pr is not None else b"") + f"</{pieza.prefijo}p>".encode()
        else:                                     # las marcas que abren o cierran algo de fuera se quedan
            queda = b"".join(pieza.bytes_de(m) for nombre in ("bookmarkStart", "bookmarkEnd", "commentRangeStart", "commentRangeEnd",
                                                             "permStart", "permEnd") for m in p.todos(nombre))
        pieza.cambia(p.ini, p.fin, queda)
        self._guarda(self.parte, pieza)
        return f"quitado el párrafo «{_corto(texto)}»"


def con_paginas(datos: bytes, a_pdf) -> bytes:
    """Ese Word, con las paginas de su indice: se monta, se mira en que pagina cae cada titulo y se apunta. Para mirarlo, el
    indice va con sus letras tapadas: asi cada titulo sale una sola vez, donde esta de verdad."""
    doc = Word(Paquete(datos, "Word"), proteje=False)
    crudo = doc.paquete.lee(doc.parte)
    niveles = re.search(rb'"liv-indice".*?TOC \\o "1-(\d)"', crudo, re.S)
    nivel = int(niveles[1]) if niveles else 3
    titulos = [t for n, t in doc.hechura.sus_titulos() if n <= nivel]
    doc.hechura._indice({"nivel": nivel}, tapado=True)
    paginas = _paginas(titulos, a_pdf(doc.paquete.hecho()))
    if not all(paginas):
        raise Fallo("No todos los títulos salen en las páginas.", "HECHURA_INDICE", 422)
    doc = Word(Paquete(datos, "Word"), proteje=False)
    doc.hechura._indice({"nivel": nivel}, paginas)
    return doc.paquete.hecho()


def _paginas(titulos: list[str], textos: list[str]) -> list[int]:
    """En que pagina sale cada titulo, en orden: el renglon que es ese titulo o, si es largo, el que empieza por el."""
    llano = lambda t: re.sub(r"\s+", "", t.translate(IGUALES))      # noqa: E731
    renglones = [(n, llano(r)) for n, t in enumerate(textos, 1) for r in t.split("\n") if r.strip()]
    sale, desde = [], 0
    for titulo in map(llano, titulos):
        es = lambda r: r == titulo or r.endswith(titulo) and len(r) - len(titulo) < 9 or len(r) > 14 and titulo.startswith(r)      # noqa: E731, B023
        k = next((k for k in range(desde, len(renglones)) if es(renglones[k][1])), None)
        sale.append(renglones[k][0] if k is not None else 0)
        desde = k + 1 if k is not None else desde
    return sale


# ───── Trozos de XML ────────────────────────────────────────────

def _dato(n: Nodo | None, nombre: str) -> str:
    """Un atributo por su nombre, lleve el prefijo que lleve."""
    return next((v for k, v in n.attrs.items() if k.split(":")[-1] == nombre), "") if n is not None else ""


def _entero(dicho, defecto: int = 0) -> int:
    try:
        return int(str(dicho).strip())
    except (TypeError, ValueError):
        return defecto


def _letra(p: str, texto: str) -> bytes:
    """Un <w:t> con ese texto; los saltos y tabuladores son elementos suyos."""
    if not re.search(r"[\n\t]", texto):
        return f'<{p}t xml:space="preserve">{x(texto)}</{p}t>'.encode()
    sale = []
    for trozo in re.split(r"([\n\t])", texto):
        sale.append(f"<{p}br/>" if trozo == "\n" else f"<{p}tab/>" if trozo == "\t" else
                    f'<{p}t xml:space="preserve">{x(trozo)}</{p}t>' if trozo else "")
    return "".join(sale).encode()


def _limpia_letra(crudo: bytes, p: str) -> bytes:
    return sin(crudo, p, "rPrChange", "ins", "del", "moveFrom", "moveTo", "rStyle") if crudo else b""


def _mas_letra(letra: bytes, p: str, negrita: bool, cursiva: bool) -> bytes:
    """El aspecto de la letra, con negrita o cursiva ademas. El orden de los elementos importa a Word."""
    if not (negrita or cursiva):
        return letra
    suyo = letra or f"<{p}rPr></{p}rPr>".encode()
    if suyo.endswith(b"/>") and suyo.count(b"<") == 1:
        suyo = f"<{p}rPr></{p}rPr>".encode()
    quita = (["b"] if negrita else []) + (["i"] if cursiva else [])
    suyo = sin(suyo, p, *quita)
    mas = (f"<{p}b/>" if negrita else "") + (f"<{p}i/>" if cursiva else "")
    # Van detras de la fuente (rStyle, rFonts) y delante de todo lo demas; <w:b> de antes, delante de <w:i>.
    sitio = suyo.index(b">") + 1
    delante = [rb"<" + re.escape((p + n).encode()) + rb"(?:\s[^>]*)?(?:/>|>.*?</" + re.escape((p + n).encode()) + rb">)"
               for n in ("rStyle", "rFonts", *(() if negrita else ("b", "bCs")))]
    for patron in delante:
        visto = re.match(patron, suyo[sitio:], re.S)
        if visto:
            sitio += visto.end()
    return suyo[:sitio] + mas.encode() + suyo[sitio:]


def _copia_pr(pieza: Pieza, p: Nodo) -> bytes:
    """Las propiedades de un parrafo para otro nuevo: sin saltos de seccion ni marcas de revision."""
    pr = p.hijo("pPr")
    if pr is None:
        return b""
    return sin(pieza.bytes_de(pr), pieza.prefijo, "sectPr", "pPrChange", "rPr", "pageBreakBefore", "framePr")


def edita(crudo_paquete: Paquete, cambios: list, trae=None) -> tuple[bytes, list[str], list[str]]:
    """El Word cambiado, lo que se ha hecho y lo que conviene saber. `trae` da la imagen que se nombra: {datos, tipo, ancho, alto, nombre, huella}."""
    doc = Word(crudo_paquete, trae)
    hechos, antes = [], doc.hechura.sus_titulos()
    for n, cambio in enumerate(cambios, 1):
        try:
            hechos.append(doc.hace(cambio if isinstance(cambio, dict) else {}))
        except Fallo as fallo:
            if len(cambios) > 1:
                raise Fallo(f"No he cambiado nada. El cambio {n} no se puede hacer: {fallo}", fallo.code, fallo.status) from fallo
            raise
    indice = doc.hechura.al_dia(antes)
    if (doc.titulos or indice is None) and b"TOC \\" in doc.paquete.lee(doc.parte) and not indice:
        doc.notas.append("El documento tiene índice: en Word, botón derecho sobre él y «Actualizar campos».")
    if doc.paquete.firmado():
        doc.notas.append("El original lleva firma digital. La copia no: hay que volver a firmarla.")
    return doc.paquete.hecho(), hechos, doc.notas
