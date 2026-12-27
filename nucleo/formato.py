"""Un correo con su formato, sin dejar que quien lo escribio mande nada en la ventana.

El HTML de un correo no llega nunca a la ventana. Aqui se lee y se rehace como una lista de
trozos de una clase conocida (un parrafo, unas negritas, una tabla, una imagen), y la ventana
los pinta uno a uno, con el texto siempre como texto. Lo que no esta en la lista no pasa: ni
guiones, ni estilos, ni formularios, ni marcos, ni nada escondido a la vista.

Un trozo es un texto o una lista: [clase, lo de dentro] o [clase, lo de dentro, datos].
Las imagenes que viajan dentro del correo van por su numero; las que estan en internet se
apuntan aparte y no se piden hasta que la persona lo dice: pedirlas le cuenta al remitente
que lo has abierto.
"""
from __future__ import annotations

import html.parser
import re

TROZOS = 6000                     # trozos de un correo que se pintan, como mucho
LETRAS = 80_000                   # y letras
HONDO = 40                        # uno dentro de otro
REMOTAS = 30                      # imagenes de internet que se ofrecen
ENLACES = 300
DIRECCION = 2000                  # letras de una direccion web

CLASES = {"p": "p", "div": "div", "center": "div", "section": "div", "article": "div", "address": "div", "dd": "div", "dt": "div",
          "header": "div", "footer": "div", "b": "b", "strong": "b", "i": "i", "em": "i", "cite": "i", "u": "u", "ins": "u",
          "s": "s", "strike": "s", "del": "s", "ul": "ul", "ol": "ol", "li": "li", "table": "table", "tr": "tr",
          "td": "td", "th": "td", "blockquote": "cita", "pre": "pre", "h1": "h", "h2": "h", "h3": "h", "h4": "h", "h5": "h",
          "h6": "h", "span": "span", "font": "span", "small": "span", "a": "a"}
VACIAS = {"br", "img", "hr", "meta", "link", "input", "area", "base", "col", "embed", "source", "track", "wbr"}
MUDAS = {"script", "style", "head", "title", "noscript", "template", "svg", "math", "object", "iframe", "select", "textarea",
         "button", "audio", "video", "canvas", "map"}
# Lo que se cierra solo al abrir otro igual, y donde deja de mirarse.
CIERRA = {"p": {"p"}, "li": {"li", "p"}, "tr": {"tr", "td", "th", "p"}, "td": {"td", "th", "p"}, "th": {"td", "th", "p"}}
FRENA = {"p": {"td", "th", "li", "div", "table", "blockquote"}, "li": {"ul", "ol", "table"}, "tr": {"table"}, "td": {"tr", "table"},
         "th": {"tr", "table"}}
ESCONDE = re.compile(r"display:none|visibility:hidden|mso-hide:all|(?:font-size|opacity|max-height|"
                     r"max-width|line-height):0(?:px|pt|em|rem|%)?(?:;|!|$)")
INVISIBLES = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0"
                        "\U000e0000-\U000e007f\x00-\x08\x0b\x0c\x0e-\x1f]")
NOMBRES = {"red": "ff0000", "blue": "0000ff", "green": "008000", "navy": "000080", "maroon": "800000", "purple": "800080",
           "teal": "008080", "gray": "808080", "grey": "808080", "orange": "ffa500", "olive": "808000", "darkblue": "00008b",
           "darkred": "8b0000", "darkgreen": "006400"}


def _color(dicho: str) -> str:
    """Un color de letra que se lea sobre blanco, como «#1a2b3c»; o nada. Asi no hay letra escondida."""
    plano = dicho.strip().lower()
    if plano in NOMBRES:
        plano = "#" + NOMBRES[plano]
    corto = re.fullmatch(r"#([0-9a-f])([0-9a-f])([0-9a-f])", plano)
    if corto:
        plano = "#" + "".join(c * 2 for c in corto.groups())
    trio = re.fullmatch(r"rgba?\((\d{1,3}),(\d{1,3}),(\d{1,3})(?:,1(?:\.0+)?)?\)", re.sub(r"\s", "", plano))
    if trio and all(int(n) < 256 for n in trio.groups()):
        plano = "#" + "".join(f"{int(n):02x}" for n in trio.groups())
    if not re.fullmatch(r"#[0-9a-f]{6}", plano):
        return ""
    luz = 0.0
    for i, peso in ((1, 0.2126), (3, 0.7152), (5, 0.0722)):
        c = int(plano[i:i + 2], 16) / 255
        luz += peso * (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    contraste = 1.05 / (luz + 0.05)
    return "" if contraste < 3 or contraste > 17 else plano         # el casi negro es la letra de siempre


def _talla(dicho: str) -> str:
    medida = re.fullmatch(r"(\d+(?:\.\d+)?)(px|pt)", dicho)
    if not medida:
        return ""
    puntos = float(medida[1]) * (0.75 if medida[2] == "px" else 1)
    return "chica" if puntos < 9.5 else "grande" if puntos >= 15 else ""


def _numero(dicho) -> int:
    hallado = re.match(r"\s*(\d{1,4})", str(dicho or ""))
    return int(hallado[1]) if hallado else 0


class _Lector(html.parser.HTMLParser):
    def __init__(self, metidas: dict[str, int]):
        super().__init__(convert_charrefs=True)
        self.metidas = metidas
        self.raiz: list = ["div", []]
        self.pila: list[tuple[str, bool, list]] = []      # (etiqueta, escondida, el trozo donde se escribe)
        self.enlaces: list[str] = []
        self.remotas: list[dict] = []
        self.usadas: set[int] = set()
        self.van = self.letras = 0
        self.cortado = False

    def _donde(self) -> list:
        return self.pila[-1][2] if self.pila else self.raiz

    def _oculto(self) -> bool:
        return bool(self.pila) and self.pila[-1][1]

    def _pon(self, trozo) -> bool:
        if self.van >= TROZOS:
            self.cortado = True
            return False
        self.van += 1
        self._donde()[1].append(trozo)
        return True

    def handle_starttag(self, tag, attrs):
        datos = {k: str(v or "") for k, v in attrs}
        estilo = {}
        crudo = re.sub(r"\s+", "", datos.get("style", "").lower())
        for trozo in crudo.split(";"):
            clave, _, valor = trozo.partition(":")
            estilo[clave] = valor.removesuffix("!important")
        if tag in VACIAS:
            if not self._oculto() and not ESCONDE.search(crudo):
                self._suelta(tag, datos, estilo)
            return
        for i in range(len(self.pila) - 1, -1, -1):       # <p> uno, <p> dos: el segundo cierra el primero
            if self.pila[i][0] in CIERRA.get(tag, ()):
                del self.pila[i:]
            elif self.pila[i][0] in FRENA.get(tag, ()):
                break
        oculto = self._oculto() or tag in MUDAS or "hidden" in datos or bool(ESCONDE.search(crudo))
        clase, sitio = CLASES.get(tag), self._donde()
        if oculto or not clase or len(self.pila) >= HONDO:
            self.pila.append((tag, oculto, sitio))
            return
        mas: dict = {}
        color = _color(estilo.get("color") or (datos.get("color", "") if tag == "font" else ""))
        talla = _talla(estilo.get("font-size", "")) or ("chica" if tag == "small" else "")
        if color:
            mas["color"] = color
        if talla:
            mas["talla"] = talla
        if estilo.get("font-weight") in ("bold", "bolder", "600", "700", "800", "900") and clase not in ("b", "h"):
            mas["negra"] = 1
        if estilo.get("font-style") == "italic" and clase != "i":
            mas["cursiva"] = 1
        if tag == "center" or estilo.get("text-align") == "center" or datos.get("align", "").lower() == "center" and clase != "table":
            mas["centro"] = 1
        if clase == "a":
            destino = INVISIBLES.sub("", datos.get("href", "")).strip()
            if destino.lower().startswith(("http://", "https://")) and len(destino) <= DIRECCION and len(self.enlaces) < ENLACES:
                mas["k"], mas["va"] = len(self.enlaces), destino
                self.enlaces.append(destino)
            elif destino.lower().startswith("mailto:"):
                mas["correo"] = destino[7:].split("?")[0][:200]
            else:
                clase = "span"
        if clase == "td":
            for nombre, clave in (("colspan", "ancho"), ("rowspan", "alto")):
                if 1 < _numero(datos.get(nombre)) <= 50:
                    mas[clave] = _numero(datos.get(nombre))
        if clase == "table" and _numero(datos.get("border")):
            mas["raya"] = 1
        if clase == "span" and not mas:                   # no anade nada: lo de dentro va donde estaba
            self.pila.append((tag, oculto, sitio))
            return
        trozo = [clase, [], mas] if mas else [clase, []]
        if self._pon(trozo):
            sitio = trozo
        self.pila.append((tag, oculto, sitio))

    def _suelta(self, tag, datos, estilo):
        if tag in ("br", "hr"):
            self._pon([tag, []])
        elif tag == "img":
            ancho = _numero(datos.get("width")) or _numero(estilo.get("width")) if "%" not in datos.get("width", "") else 0
            alto = _numero(datos.get("height")) or _numero(estilo.get("height")) if "%" not in datos.get("height", "") else 0
            if 0 < ancho <= 3 or 0 < alto <= 3:
                return                                     # el punto que avisa de que se ha abierto
            mide = {k: v for k, v in (("w", ancho), ("h", alto)) if v}
            pide = INVISIBLES.sub("", datos.get("src", "")).strip()
            que = " ".join(INVISIBLES.sub("", datos.get("alt", "")).split())[:120]
            if pide.lower().startswith("cid:"):
                k = self.metidas.get(pide[4:].strip("<> ").lower())
                if k is not None and self._pon(["img", [], {"k": k, "dice": que, **mide}]):
                    self.usadas.add(k)
            elif pide.lower().startswith(("https://", "http://")) and len(pide) <= DIRECCION and len(self.remotas) < REMOTAS:
                if self._pon(["img", [], {"r": len(self.remotas), "dice": que, **mide}]):
                    self.remotas.append({"va": pide, "w": ancho, "h": alto})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VACIAS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.pila) - 1, -1, -1):
            if self.pila[i][0] == tag:
                del self.pila[i:]
                return
            if self.pila[i][0] in ("td", "th", "table") and tag not in ("table", "tr", "td", "th", "tbody", "thead"):
                return                                     # un cierre suelto dentro de una celda no cierra la tabla

    def handle_data(self, data):
        if self._oculto():
            return
        texto = INVISIBLES.sub("", data)
        if not any(e[0] == "pre" for e in self.pila):
            texto = re.sub(r"[ \t\r\n\f]+", " ", texto)
        if self._donde()[0] in ("table", "tr", "ul", "ol") and not texto.strip():
            return
        if self.letras + len(texto) > LETRAS:
            texto, self.cortado = texto[:max(0, LETRAS - self.letras)], True
        self.letras += len(texto)
        if texto:
            self._pon(texto)


def _dice(trozos: list) -> str:
    return "".join(t if isinstance(t, str) else _dice(t[1]) for t in trozos)


def _hay(trozo) -> bool:
    if isinstance(trozo, str):
        return bool(trozo.replace("\xa0", " ").strip())
    return trozo[0] in ("img", "hr") or any(_hay(t) for t in trozo[1])


def _poda(trozos: list, seguidos: list | None = None) -> list:
    """Sin cajas vacias y sin mas de un hueco seguido: hay correos que son medio metro de parrafos en blanco."""
    out, hueco = [], False
    for t in trozos:
        if not isinstance(t, str) and t[0] not in ("br", "img", "hr"):
            t[1] = _poda(t[1])
            if not _hay(t) and t[0] not in ("td", "tr"):
                if hueco or t[0] not in ("p", "div"):
                    continue
                t, hueco = ["br", []], True
                out.append(t)
                continue
        if isinstance(t, str) and not t.strip() and not out:
            continue
        hueco = False if _hay(t) else hueco
        out.append(t)
    while out and not _hay(out[-1]) and not isinstance(out[-1], str):
        out.pop()
    return out


def _avisa(trozos: list) -> None:
    """Un enlace que dice una direccion y lleva a otra lo dice a su lado."""
    sin = lambda t: re.sub(r"^https?://(www\.)?", "", t.strip().lower()).rstrip("/")          # noqa: E731
    for t in trozos:
        if isinstance(t, str):
            continue
        if t[0] == "a" and "va" in t[2]:
            visto, va = _dice(t[1]).strip(), sin(t[2]["va"])
            parece = re.match(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", visto.lower())
            if parece and "@" not in visto and va.split("/")[0].split("?")[0] != parece[1]:
                t[2]["ojo"] = va.split("/")[0][:80]
        _avisa(t[1])


def lee(fuente: str, metidas: dict[str, int] | None = None) -> dict | None:
    """El correo en trozos, sus enlaces y sus imagenes de internet. None si no hay nada que ensenar."""
    lector = _Lector(metidas or {})
    try:
        lector.feed(fuente)
        lector.close()
    except Exception:                             # noqa: BLE001 - un HTML roto da lo que se haya leido
        lector.cortado = True
    trozos = _poda(lector.raiz[1])
    if not any(_hay(t) for t in trozos):
        return None
    _avisa(trozos)
    return {"trozos": trozos, "enlaces": lector.enlaces, "remotas": lector.remotas, "usadas": sorted(lector.usadas),
            "cortado": lector.cortado}


# ───── Al reves: escribir un correo con su formato ────────────────────────

ETIQUETAS = {"p": "p", "div": "div", "b": "b", "i": "i", "u": "u", "s": "s", "ul": "ul", "ol": "ol", "li": "li", "h": "h3",
             "cita": "blockquote", "pre": "pre", "span": "span", "table": "table", "tr": "tr", "td": "td"}
TALLAS = {"chica": "9pt", "grande": "15pt"}


def escribe(trozos: list, texto) -> str:
    """Las piezas de `lee` otra vez como pagina, para enviarla. Solo salen las etiquetas y los estilos de
    aqui; `texto` escapa cada texto."""
    out = []
    for trozo in trozos:
        if isinstance(trozo, str):
            out.append(texto(trozo))
            continue
        clase, dentro = trozo[0], trozo[1] if len(trozo) > 1 else []
        mas = trozo[2] if len(trozo) > 2 else {}
        if clase in ("br", "hr"):
            out.append(f"<{clase}>")
            continue
        tag = ETIQUETAS.get(clase)
        if tag is None:                           # una imagen o un enlace pegado: queda lo que dice
            out.append(escribe(dentro or [], texto))
            continue
        estilo = [f"color:{mas['color']}"] if re.fullmatch(r"#[0-9a-f]{6}", str(mas.get("color") or "")) else []
        estilo += [f"font-size:{TALLAS[mas['talla']]}"] if mas.get("talla") in TALLAS else []
        estilo += [que for clave, que in (("negra", "font-weight:bold"), ("cursiva", "font-style:italic"),
                                          ("centro", "text-align:center")) if mas.get(clave)]
        estilo += ["margin:0 0 8pt"] if tag == "p" else []
        dicho = escribe(dentro or [], texto)
        out.append(f"<{tag}" + (f' style="{";".join(estilo)}"' if estilo else "") + f">{dicho}</{tag}>")
    return "".join(out)
