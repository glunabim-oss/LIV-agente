"""Cambiar celdas de un Excel que ya existe, sin abrir Excel ni estropear lo demas.

Se escriben valores y formulas en las celdas que se digan. Las protegidas, las de una matriz, las
tapadas por una combinacion y las cabeceras de una tabla no se tocan: se dice por que. Al acabar se
rehacen las cuentas que dependen de lo cambiado; las que aqui no se saben hacer las hace Excel al
abrir el archivo, y se dice cuales son en vez de dejar a la vista un numero viejo.
"""
from __future__ import annotations

import re
from datetime import date

from . import cuentas, documentos, hechura_excel, redacta
from .cirugia import Nodo, Paquete, Pieza, x
from .cuentas import Mal, NoSe, Rango, letras
from .errores import Fallo

S = ("http://schemas.openxmlformats.org/spreadsheetml/2006/main", "http://purl.oclc.org/ooxml/spreadsheetml/main")
CAMBIOS = 400                      # celdas de una vez
LETRAS = 32_000                    # lo que cabe en una celda de Excel
CUENTA_HASTA = 30_000_000          # bytes de hojas: mas alla, las cuentas las hace Excel
FORMULAS = 20_000
CELDA = re.compile(r"\s*(?:(?:'((?:[^']|'')+)'|([^!']+))!)?\s*\$?([A-Za-z]{1,3})\$?([1-9]\d{0,6})\s*")
DUDOSO = re.compile(r"-?[1-9]\d{0,2}(?:([.,])\d{3})(?:\1\d{3})*")      # 4.650: ¿cuatro mil o cuatro con seis?


def _corto(texto, largo=60) -> str:
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= largo else texto[:largo - 1] + "…"


class Hoja:
    def __init__(self, libro: "Libro", nombre: str, parte: str):
        self.libro, self.nombre, self.parte = libro, nombre, parte
        self.pieza = Pieza(libro.paquete.lee(parte), S)
        raiz = self.pieza.raiz
        self.datos = raiz.hijo("sheetData")
        if self.datos is None:
            raise Fallo(f"«{nombre}» no es una hoja de celdas (será un gráfico).", "EDITA_HOJA", 409)
        self.filas: dict[int, Nodo] = {}
        self.celdas: dict[tuple[int, int], Nodo] = {}
        for fila in self.datos.hijos:
            if fila.nombre != "row":
                continue
            if "r" not in fila.attrs or any("r" not in c.attrs for c in fila.hijos if c.nombre == "c"):
                raise Fallo("Ese Excel está escrito de una forma que no sé cambiar sin riesgo.", "EDITA_RARO", 422)
            n = int(fila.attrs["r"])
            self.filas[n] = fila
            for c in fila.hijos:
                if c.nombre == "c":
                    self.celdas[n, documentos._columna(c.attrs["r"])] = c
        self.ultima = max(self.filas, default=0)
        self.ancha = max((c for _, c in self.celdas), default=0)
        proteccion = raiz.hijo("sheetProtection")
        self.protegida = proteccion is not None and proteccion.attrs.get("sheet") in ("1", "true")
        zona = raiz.hijo("mergeCells")
        self.unidas = [_zona(m.attrs.get("ref", "")) for m in zona.hijos if m.nombre == "mergeCell"] if zona is not None else []
        self.formulas: dict[tuple[int, int], str] = {}        # las normales y las compartidas, cada una con su texto
        self.matrices: list[tuple[int, int, int, int]] = []
        self.maestras: dict[str, tuple[int, int, str]] = {}
        sueltas = []
        for sitio, celda in self.celdas.items():
            f = celda.hijo("f")
            if f is None:
                continue
            clase, texto = f.attrs.get("t", "normal"), self.pieza.texto(f)
            if clase in ("array", "dataTable"):
                self.matrices.append(_zona(f.attrs.get("ref") or celda.attrs["r"]))
            elif clase == "shared" and not texto:
                sueltas.append((sitio, f.attrs.get("si", "")))
            else:
                self.formulas[sitio] = texto
                if clase == "shared":
                    self.maestras[f.attrs.get("si", "")] = (*sitio, texto)
        self.seguidoras: dict[str, list[tuple[int, int]]] = {}
        for sitio, si in sueltas:
            self.seguidoras.setdefault(si, []).append(sitio)
            if si in self.maestras:
                f0, c0, texto = self.maestras[si]
                try:
                    self.formulas[sitio] = cuentas.desplaza(texto, sitio[0] - f0, sitio[1] - c0)
                except NoSe:
                    self.formulas[sitio] = ""     # hay formula, pero aqui no se sabe cual
        self._valores: dict = {}

    def valor(self, f: int, c: int):
        """Lo que hay guardado en esa celda: None, numero, texto, verdadero o falso, o un error (Mal)."""
        if (f, c) in self._valores:
            return self._valores[f, c]
        celda, v = self.celdas.get((f, c)), None
        if celda is not None:
            dicho, clase = celda.hijo("v"), celda.attrs.get("t", "n")
            crudo = self.pieza.texto(dicho) if dicho is not None else None
            if clase == "inlineStr":
                dentro = celda.hijo("is")
                v = "".join(self.pieza.texto(t) for t in dentro.todos("t", sin=("rPh",))) if dentro is not None else None
            elif crudo is None:
                v = None
            elif clase == "s":
                v = self.libro.texto(crudo)
            elif clase == "b":
                v = crudo.strip() in ("1", "true")
            elif clase == "e":
                v = Mal(crudo)
            elif clase in ("str", "d"):
                v = crudo
            elif crudo.strip():
                try:
                    v = float(crudo)
                except ValueError:
                    v = crudo
        self._valores[f, c] = v
        return v


def _zona(dicho: str) -> tuple[int, int, int, int]:
    a, _, b = dicho.replace("$", "").partition(":")
    ma, mb = re.fullmatch(r"([A-Za-z]+)(\d+)", a), re.fullmatch(r"([A-Za-z]+)(\d+)", b or a)
    if not ma or not mb:
        return 0, 0, 0, 0
    return int(ma.group(2)), cuentas.columna(ma.group(1)), int(mb.group(2)), cuentas.columna(mb.group(1))


def _en(zona, f, c) -> bool:
    return zona[0] <= f <= zona[2] and zona[1] <= c <= zona[3]


class Libro:
    def __init__(self, paquete: Paquete):
        self.paquete, self.notas = paquete, []
        self.parte = next((d for clase, d in paquete.enlaces("").values() if clase == "officeDocument"), "xl/workbook.xml")
        self.pieza = Pieza(paquete.lee(self.parte), S)
        self.enlaces = paquete.enlaces(self.parte)
        self.sueltos = {c: d for c, d in self.enlaces.values()}
        raiz = self.pieza.raiz
        self.nombres_hojas: list[tuple[str, str]] = []
        for n in (raiz.hijo("sheets") or raiz).hijos:
            if n.nombre == "sheet":
                rid = next((v for k, v in n.attrs.items() if k.endswith(":id")), "")
                self.nombres_hojas.append((n.attrs.get("name", ""), self.enlaces.get(rid, ("", ""))[1]))
        propio = raiz.hijo("workbookPr")
        self.desde1904 = propio is not None and propio.attrs.get("date1904") in ("1", "true")
        self.nombres = {}
        for n in (raiz.hijo("definedNames") or raiz).hijos:
            if n.nombre == "definedName" and "localSheetId" not in n.attrs:
                self.nombres[n.attrs.get("name", "").lower()] = self.pieza.texto(n)
        self._hojas: dict[str, Hoja] = {}
        self._textos = None
        self._estilos_leidos = None
        self.estilos_nuevos: dict[tuple[int, int], int] = {}
        self.sin_valor, self.dependen = set(), set()

    def texto(self, crudo: str) -> str:
        if self._textos is None:
            self._textos = documentos._textos(self.paquete.zip)
        try:
            return self._textos[int(crudo)]
        except (ValueError, IndexError):
            return ""

    def hoja(self, nombre: str) -> Hoja:
        if nombre not in self._hojas:
            self._hojas[nombre] = Hoja(self, nombre, dict(self.nombres_hojas)[nombre])
        return self._hojas[nombre]

    def cual(self, dicho: str) -> str:
        """El nombre exacto de la hoja que se dice."""
        dicho = str(dicho or "").strip()
        nombres = [n for n, _ in self.nombres_hojas]
        if not dicho and len(nombres) == 1:
            return nombres[0]
        llano = lambda t: " ".join(t.casefold().split())
        suyas = [n for n in nombres if llano(n) == llano(dicho)] or ([nombres[int(dicho) - 1]] if dicho.isdigit() and 1 <= int(dicho) <= len(nombres) else [])
        if not suyas:
            lista = ", ".join(f"«{n}»" for n in nombres[:20])
            raise Fallo(f"No hay ninguna hoja «{_corto(dicho, 40)}». Las hojas son: {lista}." if dicho else
                        f"Ese Excel tiene varias hojas: di en cuál ({lista}).", "EDITA_HOJA", 404)
        return suyas[0]

    # ───── Estilos: si una celda esta bloqueada, es fecha o es porcentaje ─────

    def _estilos(self):
        if self._estilos_leidos is None:
            sueltas, formatos = set(), []
            donde = self.sueltos.get("styles", "")
            if donde and self.paquete.hay(donde):
                xfs = Pieza(self.paquete.lee(donde), S).raiz.hijo("cellXfs")
                for n, xf in enumerate(h for h in (xfs.hijos if xfs is not None else []) if h.nombre == "xf"):
                    suya = xf.hijo("protection")
                    if suya is not None and suya.attrs.get("locked") in ("0", "false"):
                        sueltas.add(n)
                    formatos.append(xf.attrs.get("numFmtId", "0"))
            fechas, porcientos = documentos._estilos(self.paquete.zip)
            self._estilos_leidos = (sueltas, fechas, porcientos, formatos)
        return self._estilos_leidos

    def con_formato(self, estilo: int, formato: int) -> int:
        """El mismo aspecto con otro formato de numero (una fecha, un porcentaje). Si no existe, se anade."""
        if (estilo, formato) not in self.estilos_nuevos:
            self.estilos_nuevos[estilo, formato] = len(self._estilos()[3]) + len(self.estilos_nuevos)
        return self.estilos_nuevos[estilo, formato]

    def _guarda_estilos(self):
        if not self.estilos_nuevos:
            return
        donde = self.sueltos.get("styles", "")
        if not donde or not self.paquete.hay(donde):
            raise Fallo("Ese Excel no lleva estilos: no puedo ponerle una fecha ni un porcentaje.", "EDITA_RARO", 422)
        pieza = Pieza(self.paquete.lee(donde), S)
        xfs = pieza.raiz.hijo("cellXfs")
        suyos = [h for h in xfs.hijos if h.nombre == "xf"]
        nuevos = []
        for (estilo, formato), _ in sorted(self.estilos_nuevos.items(), key=lambda p: p[1]):
            crudo = pieza.bytes_de(suyos[estilo if estilo < len(suyos) else 0])
            cabeza, resto = crudo[:crudo.index(b">")], crudo[crudo.index(b">"):]
            cabeza = re.sub(rb'\s(?:numFmtId|applyNumberFormat)="[^"]*"', b"", cabeza)
            cierra = b"/" if cabeza.endswith(b"/") else b""
            nuevos.append(cabeza.rstrip(b"/").rstrip() + f' numFmtId="{formato}" applyNumberFormat="1"'.encode() + cierra + resto)
        pieza.cambia(xfs.cierra, xfs.cierra, b"".join(nuevos))
        cuenta = re.search(rb'\scount="\d+"', pieza.crudo[xfs.ini:xfs.dentro])
        if cuenta:
            pieza.cambia(xfs.ini + cuenta.start(), xfs.ini + cuenta.end(), f' count="{len(suyos) + len(nuevos)}"')
        self.paquete.pon(donde, pieza.hecha())

    # ───── Lo que se pide para una celda ─────────────────────────

    def prepara(self, cambio: dict) -> dict:
        m = CELDA.fullmatch(str(cambio.get("celda") or ""))
        if not m:
            raise Fallo(f"«{_corto(cambio.get('celda') or '', 30)}» no es una celda: se dice como B4.", "EDITA_CELDA", 400)
        nombre = self.cual(cambio.get("hoja") or (m.group(1) or "").replace("''", "'") or m.group(2) or "")
        f, c = int(m.group(4)), cuentas.columna(m.group(3))
        if f > cuentas.FILAS or c > cuentas.COLUMNAS:
            raise Fallo("Esa celda se sale de la hoja.", "EDITA_CELDA", 400)
        hoja, sitio = self.hoja(nombre), f"{letras(c)}{f}"
        aqui = f"{nombre}!{sitio}" if len(self.nombres_hojas) > 1 else sitio
        estilo = self._estilo_de(hoja, f, c)
        self._deja(hoja, f, c, estilo, aqui)
        if (f, c) in hoja.formulas and not cambio.get("sobre_formula") and "_estilo" not in cambio:
            raise Fallo(f"En {aqui} hay una fórmula (={_corto(hoja.formulas[f, c] or '…', 80)}): si escribo encima, se pierde. Cambia los "
                        "datos que usa, o di `sobre_formula` si de verdad hay que quitarla.", "EDITA_FORMULA", 409)
        dicho = redacta.RARAS.sub("", str(cambio.get("pon") if cambio.get("pon") is not None else "")).strip()
        if len(dicho) > LETRAS:
            raise Fallo("Ese texto no cabe en una celda.", "EDITA_LARGO", 413)
        antes = hoja.valor(f, c)
        nuevo = {"hoja": nombre, "f": f, "c": c, "aqui": aqui, "estilo": estilo, "valor": None, "formula": "",
                 "antes": self._dice(hoja, f, c, antes)}
        if "_estilo" in cambio:                   # lo que se copia o se ordena llega ya leido: con su aspecto, y sin volver a entenderlo
            nuevo["estilo"], nuevo["valor"], nuevo["formula"] = cambio["_estilo"], cambio.get("_valor"), cambio.get("_formula", "")
            return nuevo
        self._entiende(nuevo, dicho, aqui, estilo)
        if isinstance(antes, float) and isinstance(nuevo["valor"], str) and nuevo["valor"]:
            self.notas.append(f"En {aqui} había un número y ahora hay un texto: las cuentas no lo suman.")
        if not nuevo["formula"]:
            self._de_la_lista(hoja, f, c, nuevo["valor"], aqui)
        return nuevo

    def _estilo_de(self, hoja: Hoja, f: int, c: int) -> int | None:
        """El estilo de la celda; si esta sin estrenar, el de la de arriba o la de abajo, el de su fila o el de su columna."""
        for sitio in ((f, c), (f - 1, c), (f + 1, c)):
            if sitio in hoja.celdas:
                suyo = hoja.celdas[sitio].attrs.get("s", "0")
                return int(suyo) if suyo.isdigit() else 0
        if f in hoja.filas and hoja.filas[f].attrs.get("customFormat") in ("1", "true"):
            return int(hoja.filas[f].attrs.get("s") or 0)
        for col in (hoja.pieza.raiz.hijo("cols") or hoja.datos).hijos:
            if col.nombre == "col" and int(col.attrs.get("min", 0)) <= c <= int(col.attrs.get("max", 0)):
                return int(col.attrs.get("style") or 0)
        return 0

    def _deja(self, hoja: Hoja, f: int, c: int, estilo: int, aqui: str):
        """Si esa celda se puede tocar. Si no, por que."""
        if hoja.protegida:
            suyo = hoja.celdas.get((f, c))
            suyo = int(suyo.attrs.get("s") or 0) if suyo is not None else 0
            if suyo not in self._estilos()[0]:
                raise Fallo(f"{aqui} está protegida: la hoja solo deja escribir en algunas celdas. Quita la protección en Excel "
                            "(Revisar) si hay que cambiarla.", "EDITA_PROTEGIDO", 409)
        for zona in hoja.unidas:
            if _en(zona, f, c) and (f, c) != zona[:2]:
                raise Fallo(f"{aqui} está dentro de una combinación de celdas: se escribe en {letras(zona[1])}{zona[0]}.", "EDITA_UNIDAS", 409)
        if any(_en(zona, f, c) for zona in hoja.matrices):
            raise Fallo(f"{aqui} es parte de una fórmula de matriz: cámbiala en Excel.", "EDITA_MATRIZ", 409)
        for clase, parte in self.paquete.enlaces(hoja.parte).values():
            if clase == "table" and self.paquete.hay(parte):
                tabla = Pieza(self.paquete.lee(parte), S).raiz
                zona = _zona(tabla.attrs.get("ref", ""))
                if _en(zona, f, c) and f == zona[0] and tabla.attrs.get("headerRowCount", "1") != "0":
                    raise Fallo(f"{aqui} es la cabecera de una tabla de Excel, y las fórmulas la usan por su nombre: cámbiala en Excel.",
                                "EDITA_CABECERA", 409)

    def _entiende(self, nuevo: dict, dicho: str, aqui: str, estilo: int):
        _, fechas, porcientos, formatos = self._estilos()
        if dicho.startswith("'"):
            nuevo["valor"] = dicho[1:]
            return
        if dicho.startswith("=") and len(dicho) > 1:
            limpia = redacta.formula(dicho)
            if limpia is None:
                raise Fallo(f"No pongo esa fórmula en {aqui}: o no está bien escrita, o usa algo que no está en la lista de lo que "
                            "se puede poner (operaciones y funciones corrientes, sin otros libros).", "EDITA_FORMULA", 422)
            for hallada in re.finditer(r"(?:'((?:[^']|'')+)'|([^\W\d][\w.]*))!", re.sub(r'"[^"]*"', "", limpia)):
                self.cual((hallada.group(1) or "").replace("''", "'") or hallada.group(2))
            nuevo["formula"] = limpia
            return
        if not dicho:
            return
        if DUDOSO.fullmatch(dicho):
            sin_miles, con_coma = re.sub(r"[.,]", "", dicho), dicho.replace(",", ".") if dicho.count(".") + dicho.count(",") == 1 else ""
            raise Fallo(f"No sé si «{dicho}» en {aqui} es {sin_miles}" + (f" o {con_coma.rstrip('0')} con decimales" if con_coma else "") +
                        f". Escríbelo sin separador de miles: {sin_miles}" + (f", o {con_coma}0 si son decimales." if con_coma else "."),
                        "EDITA_DUDOSO", 422)
        if redacta.ENTERO.fullmatch(dicho) or redacta.DECIMAL.fullmatch(dicho):
            v = float(dicho.replace(",", "."))
            # Como al teclearlo en Excel: en una celda de porcentaje, 15 es 15 %.
            nuevo["valor"] = v / 100 if estilo in porcientos and abs(v) >= 1 else v
            return
        ciento = redacta.PORCIENTO.fullmatch(dicho)
        if ciento:
            numero = ciento.group(1).replace(",", ".")
            nuevo["valor"] = round(float(numero) / 100, 12)
            if estilo not in porcientos:
                nuevo["estilo"] = self.con_formato(estilo, 10 if "." in numero else 9)
            return
        dia = redacta.DIA.fullmatch(dicho)
        if dia:
            a, m, d, d2, m2, a2 = dia.groups()
            try:
                cuando = date(int(a or a2), int(m or m2), int(d or d2))
            except ValueError as exc:
                raise Fallo(f"«{dicho}» no es un día que exista.", "EDITA_DIA", 422) from exc
            nuevo["valor"] = float((cuando - (date(1904, 1, 1) if self.desde1904 else date(1899, 12, 30))).days)
            if estilo not in fechas:
                nuevo["estilo"] = self.con_formato(estilo, 14)
            return
        if dicho.upper() in ("VERDADERO", "TRUE", "FALSO", "FALSE"):
            nuevo["valor"] = dicho.upper() in ("VERDADERO", "TRUE")
            return
        nuevo["valor"] = dicho

    def _de_la_lista(self, hoja: Hoja, f: int, c: int, valor, aqui: str):
        """Si la celda solo admite unos valores (un desplegable), que sea uno de ellos."""
        reglas = hoja.pieza.raiz.hijo("dataValidations")
        if reglas is None or valor in (None, ""):
            return
        for regla in reglas.hijos:
            if regla.attrs.get("type") != "list" or not any(_en(_zona(z), f, c) for z in regla.attrs.get("sqref", "").split()):
                continue
            dicha = self.pieza_texto(hoja, regla.hijo("formula1"))
            try:
                if dicha.startswith('"'):
                    vale = [v.strip() for v in dicha.strip('"').split(",")]
                else:
                    nodo = cuentas.arbol(dicha, hoja.nombre, self.nombres)
                    if nodo[0] != "sitio":
                        return
                    vale = [v for fila in self.mira(nodo[1]) for v in fila if v is not None]
            except (NoSe, Mal, Fallo):
                return
            llano = {str(documentos._numero(v) if isinstance(v, float) else v).casefold() for v in vale}
            if str(documentos._numero(valor) if isinstance(valor, float) else valor).casefold() not in llano:
                raise Fallo(f"{aqui} solo admite valores de su lista: {_corto(', '.join(str(v) for v in vale), 200)}.", "EDITA_LISTA", 422)

    @staticmethod
    def pieza_texto(hoja: Hoja, nodo) -> str:
        return hoja.pieza.texto(nodo).strip() if nodo is not None else ""

    def _dice(self, hoja: Hoja, f: int, c: int, v, estilo: int | None = None) -> str:
        if v is None or v == "":
            return "vacía"
        if isinstance(v, Mal):
            return str(v)
        if isinstance(v, bool):
            return "VERDADERO" if v else "FALSO"
        if isinstance(v, str):
            return f"«{_corto(v)}»"
        _, fechas, porcientos, _ = self._estilos()
        if estilo is None:
            celda = hoja.celdas.get((f, c))
            estilo = int(celda.attrs.get("s") or 0) if celda is not None else 0
        formato = next((k[1] for k, n in self.estilos_nuevos.items() if n == estilo), None)
        if estilo in fechas or formato == 14:
            return documentos._fecha(v, self.desde1904)
        if estilo in porcientos or formato in (9, 10):
            return documentos._numero(round(v * 100, 10)) + " %"
        return documentos._numero(round(v, 6) if abs(v) < 1e9 else v)

    # ───── Las celdas de un rango, con lo nuevo encima ───────────

    nuevos: dict = {}

    def mira(self, r: Rango, de_antes: bool = True):
        if all(r.hoja != n for n, _ in self.nombres_hojas):
            raise NoSe("otra hoja")
        hoja = self.hoja(r.hoja)
        f2, c2 = r.f2, r.c2
        if not r.una and (f2 - r.f1 + 1) * (c2 - r.c1 + 1) > 200_000:       # B:B: hasta donde hay algo
            f2 = max(r.f1, min(f2, max(hoja.ultima, max((f for h, f, _ in self.nuevos if h == r.hoja), default=0))))
            c2 = max(r.c1, min(c2, max(hoja.ancha, max((c for h, _, c in self.nuevos if h == r.hoja), default=0))))
            if (f2 - r.f1 + 1) * (c2 - r.c1 + 1) > 2_000_000:
                raise NoSe("demasiadas celdas")
        filas = []
        for f in range(r.f1, f2 + 1):
            fila = []
            for c in range(r.c1, c2 + 1):
                v = hoja.valor(f, c) if de_antes or (r.hoja, f, c) not in self.nuevos else self.nuevos[r.hoja, f, c]
                if isinstance(v, (Mal, NoSe)):
                    raise v
                fila.append(v)
            filas.append(fila)
        return filas


# ───── Rehacer las cuentas ──────────────────────────────────────

def _cuenta(libro: Libro, cambios: list[dict]):
    """Los nuevos valores de lo que depende de lo cambiado: ({sitio: valor o NoSe}, si se ha podido mirar todo)."""
    libro.nuevos = {(k["hoja"], k["f"], k["c"]): k["valor"] for k in cambios}
    pesan = sum(libro.paquete.zip.getinfo(p).file_size for _, p in libro.nombres_hojas if libro.paquete.hay(p) and "worksheets" in p)
    if pesan > CUENTA_HASTA:
        return {}, False
    formulas = {}
    for nombre, parte in libro.nombres_hojas:
        if "worksheets" not in parte or not libro.paquete.hay(parte):
            continue
        for (f, c), texto in libro.hoja(nombre).formulas.items():
            formulas[nombre, f, c] = texto
    for k in cambios:
        formulas.pop((k["hoja"], k["f"], k["c"]), None)
        if k["formula"]:
            formulas[k["hoja"], k["f"], k["c"]] = k["formula"]
    if len(formulas) > FORMULAS:
        return {}, False
    arboles, usan, zonas, de_arbol = {}, {}, [], {}
    exacto = {n.casefold(): n for n, _ in libro.nombres_hojas}
    for sitio, texto in formulas.items():
        try:
            nodo = de_arbol.get((sitio[0], texto)) or cuentas.arbol(texto, sitio[0], libro.nombres)
            de_arbol[sitio[0], texto] = nodo
        except NoSe:
            arboles[sitio] = None
            # No se sabe leer entera, pero las celdas que nombra si: para saber si le afecta el cambio.
            nodo = ("lista", _nombradas(texto, sitio[0]))
        else:
            arboles[sitio] = nodo
        for r in cuentas.sitios(nodo):
            r.hoja = exacto.get(r.hoja.casefold(), r.hoja)
            if r.una:
                usan.setdefault((r.hoja, r.f1, r.c1), []).append(sitio)
            else:
                zonas.append((r.hoja, r.f1, r.c1, r.f2, r.c2, sitio))
    # Las que dependen de lo cambiado, y las que dependen de esas.
    tocadas = {(k["hoja"], k["f"], k["c"]) for k in cambios if k["formula"]}
    cola, vistas, trabajo = [(k["hoja"], k["f"], k["c"]) for k in cambios], set(), 0
    while cola:
        h, f, c = cola.pop()
        if (h, f, c) in vistas:
            continue
        vistas.add((h, f, c))
        trabajo += len(zonas)
        if trabajo > 30_000_000:
            return {}, False
        for sitio in [*usan.get((h, f, c), ()), *(z[5] for z in zonas if z[0] == h and z[1] <= f <= z[3] and z[2] <= c <= z[4])]:
            if sitio not in vistas:
                tocadas.add(sitio)
                cola.append(sitio)
    puestas = {(k["hoja"], k["f"], k["c"]) for k in cambios}
    # Las que nadie ha calculado aun (un libro recien escrito, unas filas copiadas): no tienen numero de antes con que comparar.
    libro.sin_valor = {s for s in arboles if s not in puestas and libro.hoja(s[0]).valor(s[1], s[2]) is None}
    libro.dependen = set(tocadas)
    tocadas |= libro.sin_valor
    hechas, haciendo = {}, set()

    def nuevo(sitio):
        if sitio in hechas:
            return hechas[sitio]
        if sitio in haciendo:
            raise Fallo(f"Esa fórmula se usaría a sí misma ({letras(sitio[2])}{sitio[1]}): Excel no la podría calcular.", "EDITA_CIRCULO", 422)
        haciendo.add(sitio)
        try:
            v = _una(sitio)
        except NoSe as nada:
            v = nada
        except Mal as mal:
            v = mal
        haciendo.discard(sitio)
        hechas[sitio] = libro.nuevos[sitio] = v
        return v

    def _una(sitio):
        nodo = arboles[sitio]
        if nodo is None:
            raise NoSe("esa formula")
        if sitio not in puestas and sitio not in libro.sin_valor:      # solo se fia si con los datos de antes da lo que guardo Excel
            guardado = libro.hoja(sitio[0]).valor(sitio[1], sitio[2])
            try:
                antes = cuentas._una(cuentas.calcula(nodo, libro.mira))
            except Mal as mal:
                antes = mal
            if not _igual(antes, guardado):
                raise NoSe("no da lo mismo que Excel")
        for r in cuentas.sitios(nodo):            # primero, aquellas de las que depende
            for otra in ([(r.hoja, r.f1, r.c1)] if r.una else [t for t in tocadas if t[0] == r.hoja and _en((r.f1, r.c1, r.f2, r.c2), *t[1:])]):
                if otra in tocadas:
                    nuevo(otra)
        return cuentas._una(cuentas.calcula(nodo, lambda r: libro.mira(r, de_antes=False)))

    try:
        for sitio in tocadas:
            nuevo(sitio)
    except RecursionError:
        return {}, False
    return hechas, True


def _nombradas(texto: str, hoja: str) -> list:
    """Las celdas que nombra una formula que no se sabe leer entera."""
    sale = []
    for m in re.finditer(r"(?:(?:'(?:[^']|'')+'|[^\W\d][\w.]*)!)?\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6}(?::\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6})?(?![\w(!])",
                         re.sub(r'"[^"]*"', "", texto)):
        try:
            sale.append(("sitio", cuentas._sitio(m.group(0), hoja)))
        except AttributeError:
            continue
    return sale


def _igual(a, b) -> bool:
    if isinstance(a, Mal) or isinstance(b, Mal):
        return isinstance(a, Mal) and isinstance(b, Mal) and str(a) == str(b)
    if isinstance(a, float) and isinstance(b, float) and not isinstance(a, bool):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    return type(a) is type(b) and a == b


# ───── Escribirlo ───────────────────────────────────────────────

def _celda(p: str, sitio: str, estilo, valor, formula: bytes = b"") -> bytes:
    s = f' s="{estilo}"' if estilo else ""
    if isinstance(valor, NoSe):                   # la formula sin su numero: lo pone Excel al abrir
        return f'<{p}c r="{sitio}"{s}>'.encode() + formula + f"</{p}c>".encode()
    if valor is None and not formula:
        return f'<{p}c r="{sitio}"{s}/>'.encode()
    if isinstance(valor, bool):
        clase, dicho = ' t="b"', str(int(valor))
    elif isinstance(valor, Mal):
        clase, dicho = ' t="e"', x(str(valor))
    elif isinstance(valor, str) and formula:
        clase, dicho = ' t="str"', x(valor)
    elif isinstance(valor, str):
        return f'<{p}c r="{sitio}"{s} t="inlineStr"><{p}is><{p}t xml:space="preserve">{x(valor)}</{p}t></{p}is></{p}c>'.encode()
    else:
        clase, dicho = "", repr(valor if valor != int(valor) or abs(valor) >= 1e15 else int(valor)) if valor is not None else ""
    return f'<{p}c r="{sitio}"{s}{clase}>'.encode() + formula + f"<{p}v>{dicho}</{p}v></{p}c>".encode()


def _escribe(hoja: Hoja, cambios: list[dict], hechas: dict):
    pieza, p = hoja.pieza, hoja.pieza.prefijo
    nuevas: dict[tuple[int, int], bytes] = {}
    for k in cambios:
        sitio, valor = (k["f"], k["c"]), k["valor"]
        formula = b""
        if k["formula"]:
            formula = f"<{p}f>{x(k['formula'])}</{p}f>".encode()
            valor = hechas.get((hoja.nombre, *sitio), NoSe())
        nuevas[sitio] = _celda(p, f"{letras(k['c'])}{k['f']}", k["estilo"], valor, formula)
        # Si la celda era la que llevaba el texto de una formula compartida, las demas se quedan con la suya.
        for si, (f0, c0, _) in hoja.maestras.items():
            if (f0, c0) == sitio:
                for otra in hoja.seguidoras.get(si, []):
                    if not hoja.formulas.get(otra):
                        raise Fallo(f"De la fórmula de {letras(c0)}{f0} cuelgan otras que no sé rehacer: cámbiala en Excel.", "EDITA_FORMULA", 409)
                    celda = hoja.celdas[otra]
                    nuevas.setdefault(otra, _celda(p, celda.attrs["r"], celda.attrs.get("s"), hechas.get((hoja.nombre, *otra), hoja.valor(*otra)),
                                                   f"<{p}f>{x(hoja.formulas[otra])}</{p}f>".encode()))
    for (nombre, f, c), valor in hechas.items():
        if nombre == hoja.nombre and (f, c) not in nuevas:
            celda = hoja.celdas[f, c]
            nuevas[f, c] = _celda(p, celda.attrs["r"], celda.attrs.get("s"), valor, pieza.bytes_de(celda.hijo("f")))
    _coloca(hoja, nuevas)


def _coloca(hoja: Hoja, nuevas: dict[tuple[int, int], bytes]):
    """Esas celdas, ya escritas, en su sitio: en lugar de la que hubiera, en su fila, o en una fila nueva."""
    pieza, p = hoja.pieza, hoja.pieza.prefijo
    por_fila: dict[int, list] = {}
    for (f, c), crudo in sorted(nuevas.items()):
        por_fila.setdefault(f, []).append((c, crudo))
    sueltas, dentro_de_nada = [], hoja.datos.cierra == hoja.datos.dentro == hoja.datos.fin
    for f, suyas in por_fila.items():
        fila = hoja.filas.get(f)
        if fila is None:
            suyas = [crudo for c, crudo in suyas]
            sitio = next((hoja.filas[n].ini for n in sorted(hoja.filas) if n > f), hoja.datos.cierra)
            sueltas.append((sitio, f'<{p}row r="{f}">'.encode() + b"".join(suyas) + f"</{p}row>".encode()))
            continue
        vacia = fila.cierra == fila.fin
        meter = []
        for c, crudo in suyas:
            if (f, c) in hoja.celdas:
                pieza.cambia(hoja.celdas[f, c].ini, hoja.celdas[f, c].fin, crudo)
            else:
                meter.append((next((h.ini for h in fila.hijos if h.nombre == "c" and documentos._columna(h.attrs["r"]) > c),
                                   next((h.ini for h in fila.hijos if h.nombre != "c"), fila.cierra)), crudo))
        abre = pieza.crudo[fila.ini:fila.dentro]
        if vacia and meter:
            abre = re.sub(rb'\sspans="[^"]*"', b"", abre).rstrip(b"/>").rstrip() + b">"
            pieza.cambia(fila.ini, fila.fin, abre + b"".join(crudo for _, crudo in meter) + f"</{p}row>".encode())
        elif meter:
            if b" spans=" in abre:
                pieza.cambia(fila.ini, fila.dentro, re.sub(rb'\sspans="[^"]*"', b"", abre))
            for sitio, crudo in meter:
                pieza.cambia(sitio, sitio, crudo)
    if dentro_de_nada and sueltas:
        pieza.cambia(hoja.datos.ini, hoja.datos.fin, f"<{p}sheetData>".encode() + b"".join(c for _, c in sueltas) + f"</{p}sheetData>".encode())
    else:
        for sitio, crudo in sueltas:
            pieza.cambia(sitio, sitio, crudo)
    marco = pieza.raiz.hijo("dimension")
    if marco is not None and marco.attrs.get("ref"):
        a = _zona(marco.attrs["ref"])
        todas = [*nuevas, (a[0], a[1]), (a[2], a[3])] if any(a) and hoja.celdas else [*nuevas]
        b = (min(f for f, _ in todas), min(c for _, c in todas), max(f for f, _ in todas), max(c for _, c in todas))
        if b != a:
            pieza.cambia(marco.ini, marco.fin, f'<{p}dimension ref="{letras(b[1])}{b[0]}:{letras(b[3])}{b[2]}"/>')
    hoja.libro.paquete.pon(hoja.parte, pieza.hecha())


def _al_abrir(libro: Libro):
    """Que Excel rehaga todas las cuentas al abrirlo, y sin la lista vieja de en que orden se hacian."""
    paquete, pieza = libro.paquete, libro.pieza
    p, pr = pieza.prefijo, pieza.raiz.hijo("calcPr")
    if pr is not None:
        abre = re.sub(rb'\sfullCalcOnLoad="[^"]*"', b"", pieza.crudo[pr.ini:pr.dentro])
        fin = b"/>" if abre.endswith(b"/>") else b">"
        pieza.cambia(pr.ini, pr.dentro, abre[:-len(fin)].rstrip() + b' fullCalcOnLoad="1"' + fin)
    else:                                         # su sitio: detras de los nombres definidos
        detras = next((n for n in (pieza.raiz.hijo(k) for k in ("definedNames", "externalReferences", "functionGroups", "sheets")) if n is not None), None)
        if detras is not None:
            pieza.cambia(detras.fin, detras.fin, f'<{p}calcPr fullCalcOnLoad="1"/>')
    paquete.pon(libro.parte, pieza.hecha())
    cadena = libro.sueltos.get("calcChain")
    if cadena and paquete.hay(cadena):
        paquete.quita(cadena)
        carpeta, _, nombre = libro.parte.rpartition("/")
        donde = f"{carpeta}/_rels/{nombre}.rels" if carpeta else f"_rels/{nombre}.rels"
        paquete.pon(donde, re.sub(rb'<Relationship\b[^>]*relationships/calcChain"[^>]*/>', b"", paquete.lee(donde)))
        tipos = "[Content_Types].xml"
        paquete.pon(tipos, re.sub(rb'<Override\b[^>]*PartName="/' + re.escape(cadena.encode()) + rb'"[^>]*/>', b"", paquete.lee(tipos)))


def _totales_cortos(libro: Libro, cambios: list[dict]):
    """Un numero puesto justo debajo de lo que suma un total no entra en la suma: se avisa."""
    for k in cambios:
        if not isinstance(k["valor"], float) or k["antes"] != "vacía":
            continue
        for (f, c), texto in libro.hoja(k["hoja"]).formulas.items():
            for m in re.finditer(r"(?<![!\w])\$?([A-Za-z]{1,3})\$?(\d+):\$?([A-Za-z]{1,3})\$?(\d+)", texto):
                if m.group(1).upper() == m.group(3).upper() == letras(k["c"]) and k["f"] == int(m.group(4)) + 1 and (f, c) != (k["f"], k["c"]):
                    libro.notas.append(f"Ojo: {letras(c)}{f} (={_corto(texto, 50)}) llega hasta la fila {m.group(4)} y no cuenta lo que he puesto en {k['aqui']}.")
                    return


def edita(paquete: Paquete, cambios: list) -> tuple[bytes, list[str], list[str]]:
    """El Excel cambiado, lo que se ha hecho y lo que conviene saber. En orden: las celdas seguidas van juntas (un solo repaso de las cuentas)."""
    cambios = [{k: v for k, v in c.items() if not str(k).startswith("_")} if isinstance(c, dict) else {} for c in cambios]
    grupos: list[list] = []
    for n, c in enumerate(cambios, 1):
        de_celda = str(c.get("que") or "celda") == "celda"
        if not de_celda and c["que"] not in hechura_excel.QUE:
            raise Fallo(f"No sé hacer «{_corto(c['que'], 30)}». Lo que se puede: celda, {', '.join(hechura_excel.QUE)}.", "EDITA_QUE", 400)
        if de_celda and grupos and grupos[-1][0]:
            grupos[-1][2].append(c)
        else:
            grupos.append([de_celda, n, [c]])
    hechos, notas, datos = [], [], b""
    for vuelta, (de_celda, n, suyos) in enumerate(grupos):
        try:
            if de_celda:
                datos, dichos, mas = _celdas(paquete, suyos)
            else:
                datos, dichos, mas = _forma(paquete, suyos[0])
        except Fallo as fallo:
            if len(grupos) > 1:
                raise Fallo(f"No he cambiado nada. El cambio {n}{'' if len(suyos) == 1 else ' o uno de los siguientes'} no se puede hacer: {str(fallo).removeprefix('No he cambiado nada. ')}", fallo.code, fallo.status) from fallo
            raise
        hechos += dichos
        notas += mas
        if vuelta < len(grupos) - 1:
            paquete = Paquete(datos, "Excel")
    return datos, hechos, list(dict.fromkeys(notas))


def _forma(paquete: Paquete, c: dict) -> tuple[bytes, list[str], list[str]]:
    """Un cambio de aspecto o de estructura."""
    libro = Libro(paquete)
    forma = hechura_excel.Hechura(libro)
    if c["que"] in ("copiar", "ordenar"):
        celdas, dicho = getattr(forma, c["que"])(c)
        if not celdas:
            return paquete.crudo, [dicho + " (ya estaba así)"], libro.notas
        datos, dichos, notas = _celdas(paquete, celdas)
        return datos, [dicho, *(d for d in dichos if d.startswith("Cuentas que cambian"))], [*libro.notas, *notas]
    dicho = forma.hace(c)
    libro = Libro(paquete)                        # el libro ya cambiado: que Excel lo repase entero al abrirlo
    _al_abrir(libro)
    if paquete.firmado():
        forma.notas.append("El original lleva firma digital. La copia no: hay que volver a firmarla.")
    return paquete.hecho(), [dicho], forma.notas


def _celdas(paquete: Paquete, cambios: list) -> tuple[bytes, list[str], list[str]]:
    """Unas celdas, y las cuentas que dependen de ellas."""
    libro = Libro(paquete)
    listos = []
    for n, cambio in enumerate(cambios, 1):
        try:
            listo = libro.prepara(cambio if isinstance(cambio, dict) else {})
            if any((k["hoja"], k["f"], k["c"]) == (listo["hoja"], listo["f"], listo["c"]) for k in listos):
                raise Fallo(f"{listo['aqui']} sale dos veces.", "EDITA_CHOCAN", 409)
            listos.append(listo)
        except Fallo as fallo:
            if len(cambios) > 1:
                raise Fallo(f"No he cambiado nada. El cambio {n} no se puede hacer: {fallo}", fallo.code, fallo.status) from fallo
            raise
    hechas, todo = _cuenta(libro, listos)
    puestas = {(k["hoja"], k["f"], k["c"]) for k in listos}
    dichos = []
    for k in listos:
        hoja, formula = libro.hoja(k["hoja"]), k["formula"]
        v = hechas.get((k["hoja"], k["f"], k["c"]), NoSe()) if formula else k["valor"]
        ahora = "la calcula Excel al abrirlo" if isinstance(v, NoSe) else libro._dice(hoja, k["f"], k["c"], v, k["estilo"])
        dichos.append(f"{k['aqui']}: {k['antes']} → " + (f"={_corto(formula, 80)} ({ahora})" if formula else ahora))
    _totales_cortos(libro, listos)
    cambian, sin_hacer = [], []
    for sitio in sorted(hechas):
        if sitio in puestas or sitio not in libro.dependen:
            continue
        nombre, f, c = sitio
        hoja, v = libro.hoja(nombre), hechas[sitio]
        aqui = (f"{nombre}!" if len(libro.nombres_hojas) > 1 else "") + f"{letras(c)}{f}"
        if isinstance(v, NoSe):
            sin_hacer.append(aqui)
        elif not _igual(v, hoja.valor(f, c)):
            cambian.append(f"{aqui}: {libro._dice(hoja, f, c, hoja.valor(f, c))} → {libro._dice(hoja, f, c, v)}")
    if cambian:
        mas = f" (y {len(cambian) - 15} más)" if len(cambian) > 15 else ""
        dichos.append("Cuentas que cambian: " + "; ".join(cambian[:15]) + mas)
    if sin_hacer:
        libro.notas.append(f"Estas las calcula Excel al abrirlo, aquí no sé su resultado: {', '.join(sin_hacer[:12])}" +
                           (f" y {len(sin_hacer) - 12} más." if len(sin_hacer) > 12 else "."))
    if not todo:
        libro.notas.append("Es un libro muy grande: las cuentas que dependan de esto las hace Excel al abrirlo; hasta entonces se ven las de antes.")
    for nombre in {k["hoja"] for k in listos} | {s[0] for s in hechas}:
        _escribe(libro.hoja(nombre), [k for k in listos if k["hoja"] == nombre], hechas)
    libro._guarda_estilos()
    _al_abrir(libro)
    if any("pivotTable" in n or "pivotCache" in n for n in paquete.nombres):
        libro.notas.append("Lleva tablas dinámicas: se ponen al día en Excel, con «Actualizar todo».")
    if paquete.firmado():
        libro.notas.append("El original lleva firma digital. La copia no: hay que volver a firmarla.")
    return paquete.hecho(), dichos, libro.notas
