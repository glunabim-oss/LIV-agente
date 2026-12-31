"""Meter o quitar filas y columnas en un Excel, y que todo lo que las nombraba siga nombrando lo mismo.

Una fila de mas mueve lo de abajo, y con ello las formulas de todas las hojas, los nombres, las celdas combinadas, los
colores que dependen de un valor, las listas, los filtros, las tablas, los graficos y los comentarios. Aqui se recorre todo eso.
Lo que no se sabe mover sin riesgo (una tabla dinamica debajo, una matriz partida en dos) se dice y no se toca nada.
"""
from __future__ import annotations

import re

from . import cuentas
from .cirugia import Nodo, Pieza, x
from .cuentas import letras
from .errores import Fallo

# Un texto entre comillas, una hoja con su nombre, una celda o un trozo, un nombre cualquiera, o algo entre corchetes.
TROZO = re.compile(r"""(?P<texto>"(?:[^"]|"")*")
    |(?:(?P<hoja>'(?:[^']|'')+'|[^\W\d][\w.]*(?::[^\W\d][\w.]*)?|\[[^\]]*\][\w. ]*)!)?
     (?P<sitio>\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6}(?::\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6})?(?![\w(!.])|\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}(?![\w(!.])|\$?[1-9]\d{0,6}:\$?[1-9]\d{0,6}(?![\w(!.]))
    |(?P<nada>'(?:[^']|'')+'!?|\#[A-Z/0!?]+|[\w.]+|\[(?:[^\[\]]|\[[^\]]*\])*\]|.)""", re.X | re.S)
ROTA = "#REF!"


class Corre:
    """Cuantas filas (o columnas) entran o salen, y donde queda cada una."""

    def __init__(self, hoja: str, filas: bool, desde: int, cuantas: int):
        self.hoja, self.filas, self.desde, self.cuantas = hoja, filas, desde, cuantas          # cuantas < 0: se quitan
        self.fin = desde - cuantas - 1 if cuantas < 0 else 0
        self.tope = cuentas.FILAS if filas else cuentas.COLUMNAS

    def uno(self, n: int) -> int | None:
        if n < self.desde:
            return n
        if self.cuantas < 0 and n <= self.fin:
            return None
        return n + self.cuantas

    def par(self, a: int, b: int) -> tuple[int, int] | None:
        """Un trozo: crece si se mete algo dentro, mengua si se quita, y desaparece si se quita entero."""
        if self.cuantas > 0:
            return a + self.cuantas * (a >= self.desde), min(self.tope, b + self.cuantas * (b >= self.desde))
        if a >= self.desde and b <= self.fin:
            return None
        return (self.desde if self.desde <= a <= self.fin else self.uno(a)), (self.desde - 1 if self.desde <= b <= self.fin else self.uno(b))

    def zona(self, f1, c1, f2, c2):
        """Una zona rectangular, en su sitio nuevo; None si ya no queda nada de ella."""
        ab = self.par(f1, f2) if self.filas else self.par(c1, c2)
        return None if ab is None else (ab[0], c1, ab[1], c2) if self.filas else (f1, ab[0], f2, ab[1])

    def dicho(self, sitio: str) -> str:
        """Una referencia escrita (B4, $A$1:C9, D:F, 3:5), con sus $."""
        a, _, b = sitio.partition(":")
        ma, mb = (re.fullmatch(r"(\$?)([A-Za-z]*)(\$?)(\d*)", t) for t in (a, b or a))
        eje = (lambda m: m[4]) if self.filas else (lambda m: m[2])
        if not eje(ma):                           # columnas enteras cuando se mueven filas, o al reves: no cambia
            return sitio
        va = (lambda m: int(m[4])) if self.filas else (lambda m: cuentas.columna(m[2]))
        n1, n2 = va(ma), va(mb)
        nuevo = self.par(min(n1, n2), max(n1, n2))
        if nuevo is None:
            return ROTA
        if n1 > n2:
            nuevo = nuevo[::-1]
        dice = lambda m, n: f"{m[1]}{m[2]}{m[3]}{n}" if self.filas else (f"{m[1]}{letras(n)}{m[3]}{m[4]}")      # noqa: E731
        return dice(ma, nuevo[0]) + (":" + dice(mb, nuevo[1]) if b else "")


def reescribe(formula: str, suya: str, hoja: str, cambia) -> str:
    """La formula (de la hoja `suya`), con las referencias a `hoja` pasadas por `cambia`. Lo demas, letra a letra igual."""
    def una(m):
        if not m["sitio"]:
            return m[0]
        nombre = m["hoja"]
        if nombre:
            if nombre.startswith("[") or nombre.startswith("'[") or re.match(r"'[^']*\[", nombre):
                return m[0]                       # de otro libro
            llano = nombre[1:-1].replace("''", "'") if nombre.startswith("'") else nombre
            if ":" in llano:
                raise Fallo("Hay fórmulas que suman varias hojas a la vez (Hoja1:Hoja3!A1): eso hay que hacerlo en Excel.", "FILAS_VARIAS", 409)
        else:
            llano = suya
        if llano.casefold() != hoja.casefold():
            return m[0]
        nuevo = cambia(m["sitio"])
        return ((nombre + "!") if nombre else "") + nuevo
    return TROZO.sub(una, formula)


def _local(n: Nodo) -> str:
    return n.crudo.split(":")[-1]


def _todos(n: Nodo):
    pila = [n]
    while pila:
        h = pila.pop()
        yield h
        pila.extend(h.hijos)


def _atributos(pieza: Pieza, n: Nodo, nuevos: dict) -> None:
    """La etiqueta que abre, con esos atributos cambiados (o quitados, con None)."""
    abre = pieza.crudo[n.ini:n.dentro]
    for k, v in nuevos.items():
        patron = rb'(\s' + re.escape(k.encode()) + rb'\s*=\s*)("[^"]*"|\'[^\']*\')'
        if v is None:
            abre = re.sub(patron, b"", abre)
        elif re.search(patron, abre):
            abre = re.sub(patron, lambda m: m[1] + b'"' + x(v).encode() + b'"', abre, count=1)      # noqa: B023
        else:
            cierre = b"/>" if abre.endswith(b"/>") else b">"
            abre = abre[:-len(cierre)].rstrip() + f' {k}="{x(v)}"'.encode() + cierre
    pieza.cambia(n.ini, n.dentro, abre)


def _texto_de(pieza: Pieza, n: Nodo, nuevo: str) -> None:
    if n.dentro == n.fin:
        return
    pieza.cambia(n.dentro, n.cierra, x(nuevo))


def _sqref(dicho: str, corre: Corre) -> str:
    sale = [corre.dicho(t) for t in dicho.split()]
    return " ".join(t for t in sale if t != ROTA)


def mueve(libro, corre: Corre) -> None:
    """Todo el libro, con esas filas o columnas metidas o quitadas."""
    paquete, hoja = libro.paquete, libro.hoja(corre.hoja)
    if hoja.protegida:
        raise Fallo(f"La hoja «{corre.hoja}» está protegida: quita la protección en Excel (Revisar) y lo hago.", "EDITA_PROTEGIDO", 409)
    lleva = paquete.enlaces(hoja.parte)
    for clase, parte in lleva.values():
        if clase == "pivotTable":
            raise Fallo("En esa hoja hay una tabla dinámica: mete o quita filas ahí desde Excel.", "FILAS_DINAMICA", 409)
        if clase == "table" and paquete.hay(parte):
            _mira_tabla(paquete, parte, corre)
    if corre.cuantas > 0 and (hoja.ultima if corre.filas else hoja.ancha) + corre.cuantas > corre.tope:
        raise Fallo("No cabe: la hoja llegaría a su final.", "EDITA_CELDA", 409)
    for m in hoja.matrices:
        a, b = (m[0], m[2]) if corre.filas else (m[1], m[3])
        if a != b and (a < corre.desde <= b or corre.cuantas < 0 and not (b < corre.desde or a > corre.fin) and not (a >= corre.desde and b <= corre.fin)):
            raise Fallo("Eso partiría una fórmula de matriz: hazlo en Excel.", "EDITA_MATRIZ", 409)
    for nombre, parte in libro.nombres_hojas:
        if "worksheets" in parte and paquete.hay(parte):
            _una_hoja(libro, nombre, parte, corre)
    _nombres(libro, corre)
    for parte in list(dict.fromkeys([*paquete.nombres, *paquete.nuevas])):
        if not paquete.hay(parte) or not parte.endswith(".xml"):
            continue
        if re.search(r"/charts/[^/]+\.xml$", parte) or re.search(r"/chartsheets/", parte):
            _formulas_de(paquete, parte, corre, ("f",))
        elif "/pivotCache/" in parte and "Definition" in parte:
            pieza = Pieza(paquete.lee(parte), _S())
            for n in _todos(pieza.raiz):
                if _local(n) == "worksheetSource" and n.attrs.get("sheet", "").casefold() == corre.hoja.casefold() and n.attrs.get("ref"):
                    _atributos(pieza, n, {"ref": corre.dicho(n.attrs["ref"])})
            paquete.pon(parte, pieza.hecha())
    for clase, parte in lleva.values():
        if not paquete.hay(parte):
            continue
        if clase == "table":
            pieza = Pieza(paquete.lee(parte), _S())
            for n in _todos(pieza.raiz):
                if n.attrs.get("ref"):
                    _atributos(pieza, n, {"ref": corre.dicho(n.attrs["ref"])})
                elif _local(n) in ("calculatedColumnFormula", "totalsRowFormula"):
                    _texto_de(pieza, n, reescribe(pieza.texto(n), corre.hoja, corre.hoja, corre.dicho))
            paquete.pon(parte, pieza.hecha())
        elif clase == "drawing":
            _dibujos(paquete, parte, corre)
        elif clase in ("comments", "threadedComment"):
            pieza = Pieza(paquete.lee(parte), _S())
            for n in _todos(pieza.raiz):
                if _local(n) in ("comment", "threadedComment") and n.attrs.get("ref"):
                    nuevo = corre.dicho(n.attrs["ref"])
                    if nuevo == ROTA:
                        pieza.cambia(n.ini, n.fin, b"")
                    else:
                        _atributos(pieza, n, {"ref": nuevo})
            paquete.pon(parte, pieza.hecha())
        elif clase == "vmlDrawing":
            _globos(paquete, parte, corre)


def _S():
    from .edita_excel import S
    return S


def _mira_tabla(paquete, parte: str, corre: Corre) -> None:
    from .edita_excel import _zona
    raiz = Pieza(paquete.lee(parte), _S()).raiz
    f1, c1, f2, c2 = _zona(raiz.attrs.get("ref", ""))
    if not corre.filas:
        if corre.cuantas > 0 and c1 < corre.desde <= c2 or corre.cuantas < 0 and not (c2 < corre.desde or c1 > corre.fin):
            raise Fallo("Eso cambia las columnas de una tabla de Excel: añádela o quítala desde Excel, que la rehace entera.", "FILAS_TABLA", 409)
    elif corre.cuantas < 0 and raiz.attrs.get("headerRowCount", "1") != "0" and corre.desde <= f1 <= corre.fin:
        raise Fallo("Ahí está la cabecera de una tabla de Excel: no se puede quitar.", "EDITA_CABECERA", 409)
    elif corre.cuantas < 0 and corre.desde <= f1 + 1 and corre.fin >= f2:
        raise Fallo("Eso dejaría una tabla de Excel sin filas.", "FILAS_TABLA", 409)


def _formulas_de(paquete, parte: str, corre: Corre, cuales: tuple) -> None:
    pieza = Pieza(paquete.lee(parte), _S())
    for n in _todos(pieza.raiz):
        if _local(n) in cuales and not n.hijos:
            texto = pieza.texto(n)
            nuevo = reescribe(texto, "", corre.hoja, corre.dicho)
            if nuevo != texto:
                _texto_de(pieza, n, nuevo)
    if pieza.cambios:
        paquete.pon(parte, pieza.hecha())


def _nombres(libro, corre: Corre) -> None:
    pieza = Pieza(libro.paquete.lee(libro.parte), _S())
    hojas = [n for n, _ in libro.nombres_hojas]
    for n in (pieza.raiz.hijo("definedNames") or pieza.raiz).hijos:
        if n.nombre == "definedName":
            texto, suya = pieza.texto(n), n.attrs.get("localSheetId", "")
            nuevo = reescribe(texto, hojas[int(suya)] if suya.isdigit() and int(suya) < len(hojas) else "", corre.hoja, corre.dicho)
            if nuevo != texto:
                _texto_de(pieza, n, nuevo)
    libro.paquete.pon(libro.parte, pieza.hecha())


def _una_hoja(libro, nombre: str, parte: str, corre: Corre) -> None:
    """Una hoja: sus formulas, y si es la que se mueve, sus celdas y todo lo que lleva puesto."""
    from .edita_excel import _zona
    hoja, suya = libro.hoja(nombre), nombre == corre.hoja
    pieza = Pieza(libro.paquete.lee(parte), _S())
    p, raiz = pieza.prefijo, pieza.raiz
    datos = raiz.hijo("sheetData")
    # Una formula compartida se escribe una vez para muchas celdas: si se mueve, cada una se queda con la suya.
    comunes = {si for si, (_, _, texto) in hoja.maestras.items() if suya or reescribe(texto, nombre, corre.hoja, lambda _s: "?") != texto}
    comunes |= {si for si, celdas in hoja.seguidoras.items() if si in hoja.maestras and any(reescribe(hoja.formulas[c], nombre, corre.hoja, lambda _s: "?") != hoja.formulas[c] for c in celdas)}
    for si in comunes:
        if any(not hoja.formulas.get(c) for c in hoja.seguidoras.get(si, [])):
            raise Fallo("Hay fórmulas compartidas que no sé rehacer: hazlo en Excel.", "EDITA_FORMULA", 409)
    for fila in datos.hijos:
        if fila.nombre != "row":
            continue
        n = int(fila.attrs["r"])
        nueva = corre.uno(n) if suya and corre.filas else n
        if nueva is None:
            pieza.cambia(fila.ini, fila.fin, b"")
            continue
        if suya and (nueva != n or not corre.filas):
            _atributos(pieza, fila, {"r": str(nueva), "spans": None})
        for celda in fila.hijos:
            if celda.nombre != "c":
                continue
            m = re.fullmatch(r"([A-Za-z]+)(\d+)", celda.attrs["r"])
            c = cuentas.columna(m[1])
            otra = corre.uno(c) if suya and not corre.filas else c
            if otra is None:
                pieza.cambia(celda.ini, celda.fin, b"")
                continue
            if (nueva, otra) != (n, c):
                _atributos(pieza, celda, {"r": f"{letras(otra)}{nueva}"})
            f = celda.hijo("f")
            if f is None:
                continue
            if f.attrs.get("t") == "shared" and f.attrs.get("si") in comunes:
                texto = reescribe(hoja.formulas[n, c], nombre, corre.hoja, corre.dicho)
                pieza.cambia(f.ini, f.fin, f"<{p}f>{x(texto)}</{p}f>")
                continue
            texto = pieza.texto(f)
            nuevo = reescribe(texto, nombre, corre.hoja, corre.dicho)
            if nuevo != texto:
                _texto_de(pieza, f, nuevo)
            if suya and f.attrs.get("ref"):
                _atributos(pieza, f, {"ref": corre.dicho(f.attrs["ref"])})
    if suya and corre.cuantas > 0:
        _nuevas(pieza, datos, hoja, corre)
    for h in raiz.hijos:
        if h is datos:
            continue
        if not suya:
            for n in _todos(h):
                if _local(n) in ("formula", "formula1", "formula2", "f") and not n.hijos:
                    texto = pieza.texto(n)
                    nuevo = reescribe(texto, nombre, corre.hoja, corre.dicho)
                    if nuevo != texto:
                        _texto_de(pieza, n, nuevo)
            continue
        if h.nombre == "cols" and not corre.filas:
            _columnas(pieza, h, corre)
        elif h.nombre in ("rowBreaks", "colBreaks"):
            if (h.nombre == "rowBreaks") == corre.filas:
                for b in h.hijos:
                    if b.attrs.get("id", "").isdigit():
                        _atributos(pieza, b, {"id": str(max(1, corre.uno(int(b.attrs["id"])) or corre.desde - 1))})
        elif h.nombre == "dimension":
            z = corre.zona(*_zona(h.attrs.get("ref", "A1")))
            _atributos(pieza, h, {"ref": f"{letras(z[1])}{z[0]}:{letras(z[3])}{z[2]}" if z else "A1"})
        elif h.nombre == "sheetViews":
            for n in _todos(h):
                if n.nombre == "selection":
                    _atributos(pieza, n, {"activeCell": None, "sqref": None})
        elif h.nombre == "mergeCells":
            quedan = []
            for m in h.hijos:
                z = corre.zona(*_zona(m.attrs.get("ref", "")))
                if z and z[:2] != z[2:]:
                    quedan.append(f'<{p}mergeCell ref="{letras(z[1])}{z[0]}:{letras(z[3])}{z[2]}"/>')
            pieza.cambia(h.ini, h.fin, f'<{p}mergeCells count="{len(quedan)}">{"".join(quedan)}</{p}mergeCells>' if quedan else b"")
        else:
            _lo_demas(pieza, h, nombre, corre)
    libro.paquete.pon(parte, pieza.hecha())


def _lo_demas(pieza: Pieza, h: Nodo, nombre: str, corre: Corre) -> None:
    """Colores que dependen de un valor, listas, enlaces, filtros y minigraficos: su zona y sus formulas."""
    quitados = []
    dentro = lambda n: any(a <= n.ini < b for a, b in quitados)      # noqa: E731
    for n in _todos(h):
        if dentro(n):
            continue
        zona = n.attrs.get("sqref") or (n.attrs.get("ref") if _local(n) in ("hyperlink", "autoFilter", "sortState", "sortCondition") else None)
        if zona:
            nuevo = _sqref(zona, corre)
            if not nuevo:
                quitados.append((n.ini, n.fin))
                pieza.cambios = [k for k in pieza.cambios if not n.ini <= k[0] < n.fin]
                pieza.cambia(n.ini, n.fin, b"")
                continue
            _atributos(pieza, n, {"sqref" if n.attrs.get("sqref") else "ref": nuevo})
    for n in _todos(h):
        if dentro(n) or n.hijos:
            continue
        if _local(n) == "sqref":
            _texto_de(pieza, n, _sqref(pieza.texto(n), corre) or "A1")
        elif _local(n) in ("formula", "formula1", "formula2", "f"):
            texto = pieza.texto(n)
            nuevo = reescribe(texto, nombre, corre.hoja, corre.dicho)
            if nuevo != texto:
                _texto_de(pieza, n, nuevo)
    if quitados and h.nombre in ("dataValidations", "hyperlinks") and len(quitados) >= len(h.hijos) and not any(a == h.ini for a, _ in quitados):
        pieza.cambios = [k for k in pieza.cambios if not h.ini <= k[0] < h.fin]
        pieza.cambia(h.ini, h.fin, b"")
    elif quitados and h.nombre == "dataValidations":
        _atributos(pieza, h, {"count": str(len(h.hijos) - len(quitados))})


def _nuevas(pieza: Pieza, datos: Nodo, hoja, corre: Corre) -> None:
    """Las filas (o celdas) que entran, vacias y con el aspecto de su vecina: la de arriba, salvo que sea la cabecera."""
    p = pieza.prefijo
    vecina = corre.desde - 1 if corre.desde > 2 or corre.desde > 1 and corre.desde not in (hoja.filas if corre.filas else {c for _, c in hoja.celdas}) else corre.desde
    if corre.filas:
        fila = hoja.filas.get(vecina)
        if fila is None:
            return
        propios = {k: v for k, v in fila.attrs.items() if k in ("s", "customFormat", "ht", "customHeight")}
        celdas = [(c, hoja.celdas[f, c].attrs.get("s")) for f, c in sorted(hoja.celdas) if f == vecina and hoja.celdas[f, c].attrs.get("s", "0") != "0"]
        sitio = next((hoja.filas[n].ini for n in sorted(hoja.filas) if n >= corre.desde), datos.cierra)
        sale = []
        for n in range(corre.desde, corre.desde + corre.cuantas):
            sale.append(f'<{p}row r="{n}"' + "".join(f' {k}="{x(v)}"' for k, v in propios.items()) + ">" + "".join(f'<{p}c r="{letras(c)}{n}" s="{s}"/>' for c, s in celdas) + f"</{p}row>")
        pieza.cambia(sitio, sitio, "".join(sale))
        return
    for f, fila in hoja.filas.items():
        suya = hoja.celdas.get((f, vecina))
        if suya is None or suya.attrs.get("s", "0") == "0":
            continue
        sitio = next((hoja.celdas[k].ini for k in sorted(k for k in hoja.celdas if k[0] == f) if k[1] >= corre.desde), fila.cierra)
        pieza.cambia(sitio, sitio, "".join(f'<{p}c r="{letras(c)}{f}" s="{suya.attrs["s"]}"/>' for c in range(corre.desde, corre.desde + corre.cuantas)))


def _columnas(pieza: Pieza, h: Nodo, corre: Corre) -> None:
    """Los anchos: cada tramo de columnas se corre, y las nuevas llevan el de su vecina."""
    p, sale = pieza.prefijo, []
    vecina = max(1, corre.desde - 1)
    for n in h.hijos:
        a, b = int(n.attrs.get("min", 0)), int(n.attrs.get("max", 0))
        demas = "".join(f' {k}="{x(v)}"' for k, v in n.attrs.items() if k not in ("min", "max"))
        if corre.cuantas > 0 and a <= vecina <= b:
            sale.append((a, min(b + corre.cuantas, corre.tope), demas))
            continue
        if ab := corre.par(a, b):
            sale.append((*ab, demas))
    sale = [t for t in sale if t[0] <= t[1]]
    pieza.cambia(h.ini, h.fin, f"<{p}cols>" + "".join(f'<{p}col min="{a}" max="{b}"{d}/>' for a, b, d in sale) + f"</{p}cols>" if sale else b"")


def _dibujos(paquete, parte: str, corre: Corre) -> None:
    pieza = Pieza(paquete.lee(parte), _S())
    eje = "row" if corre.filas else "col"
    for n in _todos(pieza.raiz):
        if _local(n) != eje or not pieza.texto(n).strip().isdigit():
            continue
        ahora = int(pieza.texto(n))
        nuevo = corre.uno(ahora + 1)
        nuevo = (nuevo if nuevo is not None else corre.desde) - 1
        if nuevo != ahora:
            _texto_de(pieza, n, str(nuevo))
    if pieza.cambios:
        paquete.pon(parte, pieza.hecha())


def _globos(paquete, parte: str, corre: Corre) -> None:
    """Los globos de los comentarios van aparte, en un formato viejo que no siempre es XML: se cambia solo su numero."""
    crudo, k = paquete.lee(parte), 1 if corre.filas else 0
    etiqueta = rb"Row" if corre.filas else rb"Column"

    def corrido(n: int) -> int:
        nuevo = corre.uno(n + 1)
        return (nuevo if nuevo is not None else corre.desde) - 1
    crudo = re.sub(rb"(<x:" + etiqueta + rb">)(\d+)(</x:)", lambda m: m[1] + str(corrido(int(m[2]))).encode() + m[3], crudo)

    def ancla(m):
        cifras = [t.strip() for t in m[2].split(b",")]
        if len(cifras) != 8 or not all(re.fullmatch(rb"-?\d+", t) for t in cifras):
            return m[0]
        for i in (2 * k, 4 + 2 * k):
            cifras[i] = str(corrido(int(cifras[i]))).encode()
        return m[1] + b", ".join(cifras) + m[3]
    paquete.pon(parte, re.sub(rb"(<x:Anchor>)([^<]*)(</x:Anchor>)", ancla, crudo))
