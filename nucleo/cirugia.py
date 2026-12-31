"""Cambiar un trozo de un Word o un Excel sin tocar el resto.

Un .docx y un .xlsx son un ZIP con XML dentro. Leer ese XML con una biblioteca y volver a
escribirlo entero lo estropea por el camino: se pierden prefijos, extensiones y cosas que LIV no
conoce, y Word acaba diciendo que el archivo esta danado. Aqui se mira donde empieza y donde
acaba cada elemento, en bytes, y se cambian solo esos bytes. Lo demas sale igual que entro.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape

from .errores import Fallo

PIEZA = 60_000_000                 # bytes de una pieza del paquete, ya descomprimida
PAQUETE = 400_000_000              # y de todas juntas: un ZIP trampa no llena la memoria
RARAS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")      # lo que un XML no admite


def x(texto) -> str:
    """Texto listo para ir dentro de un XML."""
    return escape(RARAS.sub("", str(texto)), {'"': "&quot;"})


class Nodo:
    """Un elemento y su sitio exacto. `nombre` va sin prefijo si es del espacio principal."""
    __slots__ = ("nombre", "crudo", "attrs", "ini", "dentro", "cierra", "fin", "hijos", "padre")

    def __init__(self, nombre, crudo, attrs, ini, padre):
        self.nombre, self.crudo, self.attrs, self.ini, self.padre = nombre, crudo, attrs, ini, padre
        self.dentro = self.cierra = self.fin = ini
        self.hijos: list[Nodo] = []

    def hijo(self, nombre: str):
        return next((h for h in self.hijos if h.nombre == nombre), None)

    def todos(self, nombre: str, sin=()):
        """Los de ese nombre que cuelgan de este, sin bajar por los de `sin`."""
        pila = list(reversed(self.hijos))
        while pila:
            n = pila.pop()
            if n.nombre == nombre:
                yield n
            if n.nombre not in sin:
                pila.extend(reversed(n.hijos))

    def sube(self, *nombres):
        n = self.padre
        while n is not None and n.nombre not in nombres:
            n = n.padre
        return n


class Pieza:
    """Un XML con el sitio de cada elemento, y los cambios pendientes."""

    def __init__(self, crudo: bytes, espacios: tuple[str, ...], hondo: int = 400):
        if crudo[:3] == b"\xef\xbb\xbf":
            crudo = crudo[3:]
        cabeza = re.match(rb"<\?xml[^>]*encoding\s*=\s*[\"']([\w-]+)", crudo[:200])
        if crudo[:2] in (b"\xff\xfe", b"\xfe\xff") or (cabeza and cabeza.group(1).lower() not in (b"utf-8", b"us-ascii")):
            raise Fallo("Ese archivo está escrito de una forma que no sé cambiar sin riesgo.", "EDITA_RARO", 422)
        if b"<!DOCTYPE" in crudo[:2000]:
            raise Fallo("Ese archivo trae algo que no es de Word ni de Excel: no lo toco.", "EDITA_RARO", 422)
        self.crudo, self.cambios, self.raiz = crudo, [], None
        self.prefijo = ""                         # el que usa este archivo para su espacio principal: «w:», «x:» o nada
        self._pila: list[Nodo] = []
        self._sabidos: dict[str, str] = {}
        self._hondo = hondo
        lector = expat.ParserCreate()
        lector.buffer_text = False
        lector.StartElementHandler = lambda n, a: self._abre(lector, n, a, espacios)
        lector.EndElementHandler = lambda n: self._cierra(lector)
        try:
            lector.Parse(crudo, True)
        except expat.ExpatError as exc:
            raise Fallo("Ese archivo está dañado por dentro: no se deja leer.", "EDITA_ROTO", 422) from exc

    def _abre(self, lector, crudo, attrs, espacios):
        if len(self._pila) > self._hondo:
            raise Fallo("Ese archivo tiene una forma demasiado rara.", "EDITA_RARO", 422)
        if self.raiz is None:
            for clave, valor in attrs.items():
                if valor in espacios and (clave == "xmlns" or clave.startswith("xmlns:")):
                    self.prefijo = clave[6:] + ":" if clave != "xmlns" else ""
                    break
        nombre = self._sabidos.get(crudo)
        if nombre is None:
            nombre = crudo[len(self.prefijo):] if self.prefijo and crudo.startswith(self.prefijo) else crudo
            self._sabidos[crudo] = nombre
        padre = self._pila[-1] if self._pila else None
        n = Nodo(nombre, crudo, attrs, lector.CurrentByteIndex, padre)
        if padre is None:
            self.raiz = n
        else:
            padre.hijos.append(n)
        # Donde acaba la etiqueta de apertura: el primer > que no va entre comillas.
        i, comilla = n.ini, 0
        crudos = self.crudo
        while True:
            c = crudos[i]
            if comilla:
                comilla = 0 if c == comilla else comilla
            elif c in (34, 39):
                comilla = c
            elif c == 62:
                break
            i += 1
        n.dentro = i + 1
        self._pila.append(n)

    def _cierra(self, lector):
        n = self._pila.pop()
        if self.crudo[n.dentro - 2] == 47:        # <w:p/>: sin nada dentro
            n.cierra = n.fin = n.dentro
        else:
            n.cierra = lector.CurrentByteIndex
            n.fin = self.crudo.index(b">", n.cierra) + 1

    # ───── Leer ──────────────────────────────────────────────────────────

    def bytes_de(self, n: Nodo) -> bytes:
        return self.crudo[n.ini:n.fin]

    def texto(self, n: Nodo) -> str:
        """El texto que hay directamente dentro (de un <w:t>, de un <v>)."""
        trozos, desde = [], n.dentro
        for h in n.hijos:
            trozos.append(self.crudo[desde:h.ini])
            desde = h.fin
        trozos.append(self.crudo[desde:n.cierra])
        crudo = b"".join(trozos).decode("utf-8")
        if "&" not in crudo and "<" not in crudo:
            return crudo
        crudo = re.sub(r"<!--.*?-->|<\?.*?\?>", "", crudo, flags=re.S)
        crudo = re.sub(r"<!\[CDATA\[(.*?)\]\]>", lambda m: m.group(1).replace("&", "&amp;"), crudo, flags=re.S)

        def suelta(m):
            que = m.group(1)
            if que[0] == "#":
                return chr(int(que[2:], 16) if que[1] in "xX" else int(que[1:]))
            return {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}.get(que, m.group(0))
        return re.sub(r"&(#[xX]?[0-9a-fA-F]+|\w+);", suelta, crudo)

    # ───── Cambiar ───────────────────────────────────────────────────────

    def cambia(self, desde: int, hasta: int, nuevo) -> None:
        self.cambios.append((desde, hasta, len(self.cambios), nuevo if isinstance(nuevo, bytes) else nuevo.encode("utf-8")))

    def hecha(self) -> bytes:
        """El XML con los cambios. Dos cambios sobre el mismo trozo no se mezclan: se dice."""
        sale, sigue = [], 0
        for desde, hasta, _, nuevo in sorted(self.cambios, key=lambda c: (c[0], c[1], c[2])):
            if desde < sigue:
                raise Fallo("Dos de los cambios tocan lo mismo. Pídelos de uno en uno.", "EDITA_CHOCAN", 409)
            sale += [self.crudo[sigue:desde], nuevo]
            sigue = hasta
        sale.append(self.crudo[sigue:])
        return b"".join(sale)


def sin(crudo: bytes, prefijo: str, *nombres: str) -> bytes:
    """Un trozo de XML sin ciertos elementos vacios o enteros (marcadores que no se pueden repetir)."""
    for nombre in nombres:
        p = re.escape((prefijo + nombre).encode())
        crudo = re.sub(rb"<" + p + rb"(?:\s[^>]*)?/>", b"", crudo)
        crudo = re.sub(rb"<" + p + rb"(?:\s[^>]*)?>.*?</" + p + rb">", b"", crudo, flags=re.S)
    return crudo


# ───── El paquete ─────────────────────────────────────────────────────────

class Paquete:
    """El ZIP: se leen las piezas que hacen falta y las demas pasan tal cual."""

    def __init__(self, ruta: Path | bytes, que: str):
        try:
            self.crudo = ruta if isinstance(ruta, bytes) else Path(ruta).read_bytes()
            self.zip = zipfile.ZipFile(io.BytesIO(self.crudo))
            infos = self.zip.infolist()
        except (OSError, zipfile.BadZipFile) as exc:
            clave = self.crudo[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" if hasattr(self, "crudo") else False
            raise Fallo(f"Ese {que} está protegido con contraseña, o es del formato antiguo: no puedo cambiarlo."
                        if clave else f"Ese {que} no se deja abrir.", "EDITA_ABRIR", 422) from exc
        if any(i.file_size > PIEZA for i in infos) or sum(i.file_size for i in infos) > PAQUETE:
            raise Fallo(f"Ese {que} es demasiado grande para cambiarlo sin abrirlo.", "EDITA_GRANDE", 413)
        self.nombres = [i.filename for i in infos]
        self.nuevas: dict[str, bytes | None] = {}

    def lee(self, nombre: str) -> bytes:
        if self.nuevas.get(nombre) is not None:
            return self.nuevas[nombre]
        try:
            return self.zip.read(nombre)
        except (KeyError, zipfile.BadZipFile, RuntimeError, OSError) as exc:
            raise Fallo("Ese archivo no tiene las piezas que tendría que tener.", "EDITA_ROTO", 422) from exc

    def hay(self, nombre: str) -> bool:
        return self.nuevas[nombre] is not None if nombre in self.nuevas else nombre in self.nombres

    def pon(self, nombre: str, crudo: bytes) -> None:
        self.nuevas[nombre] = crudo

    def quita(self, nombre: str) -> None:
        self.nuevas[nombre] = None

    def firmado(self) -> bool:
        return any(n.lower().startswith("_xmlsignatures/") for n in self.nombres)

    def hecho(self) -> bytes:
        """El paquete nuevo, con las piezas en su orden. Una firma digital no vale para otro contenido: no se copia."""
        firma = self.firmado()
        saco = io.BytesIO()
        with zipfile.ZipFile(saco, "w", zipfile.ZIP_DEFLATED) as sale:
            for info in self.zip.infolist():
                nombre = info.filename
                if self.nuevas.get(nombre, b"") is None or (firma and nombre.lower().startswith("_xmlsignatures/")):
                    continue
                crudo = self.lee(nombre)
                if firma and nombre == "[Content_Types].xml":
                    crudo = re.sub(rb'<Override\b[^>]*PartName="/_xmlsignatures/[^>]*/>', b"", crudo, flags=re.I)
                    crudo = re.sub(rb'<Default\b[^>]*Extension="sigs"[^>]*/>', b"", crudo, flags=re.I)
                if firma and nombre == "_rels/.rels":
                    crudo = re.sub(rb'<Relationship\b[^>]*digital-signature/origin"[^>]*/>', b"", crudo)
                nueva = zipfile.ZipInfo(nombre, info.date_time)
                nueva.compress_type = info.compress_type if info.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED
                nueva.external_attr = info.external_attr
                sale.writestr(nueva, crudo)
            for nombre, crudo in self.nuevas.items():          # las que no estaban
                if crudo is not None and nombre not in self.nombres:
                    nueva = zipfile.ZipInfo(nombre, (1980, 1, 1, 0, 0, 0))
                    nueva.compress_type, nueva.external_attr = zipfile.ZIP_DEFLATED, 0o600 << 16
                    sale.writestr(nueva, crudo)
        return saco.getvalue()

    # ───── Piezas nuevas ─────

    def tipo(self, terminacion: str, clase: str) -> None:
        """Que el paquete sepa que son los archivos con esa terminacion."""
        self._tipos(rb'<Default\b[^>]*Extension="' + re.escape(terminacion.encode()) + rb'"', f'Default Extension="{terminacion}" ContentType="{clase}"')

    def tipo_de(self, parte: str, clase: str) -> None:
        self._tipos(rb'<Override\b[^>]*PartName="' + re.escape(parte.encode()) + rb'"', f'Override PartName="{parte}" ContentType="{clase}"')

    def _tipos(self, ya: bytes, nuevo: str) -> None:
        crudo = self.lee("[Content_Types].xml")
        if re.search(ya, crudo, re.I):
            return
        raiz = Pieza(crudo, ("http://schemas.openxmlformats.org/package/2006/content-types",))
        raiz.cambia(raiz.raiz.dentro, raiz.raiz.dentro, f"<{raiz.prefijo}{nuevo}/>")
        self.pon("[Content_Types].xml", raiz.hecha())

    def enlaza(self, parte: str, clase: str, destino: str, fuera: bool = False) -> str:
        """Un enlace de una pieza a otra, y el id con que se la llama. Si ya lo habia, el suyo."""
        import posixpath
        for uno, (suya, a) in self.enlaces(parte).items() if not fuera else ():
            if (suya, a) == (clase, destino):
                return uno
        carpeta, _, nombre = parte.rpartition("/")
        donde = (carpeta + "/" if carpeta else "") + "_rels/" + nombre + ".rels"
        if not self.hay(donde):
            self.pon(donde, b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>')
        p = Pieza(self.lee(donde), ("http://schemas.openxmlformats.org/package/2006/relationships",))
        usados = {n.attrs.get("Id", "").lower() for n in p.raiz.hijos}
        n = next(n for n in range(1, 100_000) if f"rid{n}" not in usados)
        uno = (f'<{p.prefijo}Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{clase}" '
               + (f'Target="{x(destino)}" TargetMode="External"/>' if fuera else f'Target="{x(posixpath.relpath(destino, carpeta or "."))}"/>'))
        if p.raiz.dentro == p.raiz.fin:            # <Relationships/>: se abre
            p.cambia(p.raiz.ini, p.raiz.fin, p.crudo[p.raiz.ini:p.raiz.fin - 2] + f">{uno}</{p.raiz.crudo}>".encode())
        else:
            p.cambia(p.raiz.cierra, p.raiz.cierra, uno)
        self.pon(donde, p.hecha())
        return f"rId{n}"

    def enlaces(self, parte: str) -> dict[str, tuple[str, str]]:
        """Los enlaces de una pieza: id -> (clase, destino)."""
        carpeta, _, nombre = parte.rpartition("/")
        donde = (carpeta + "/" if carpeta else "") + "_rels/" + nombre + ".rels"
        if not self.hay(donde):
            return {}
        import posixpath
        sale = {}
        for n in Pieza(self.lee(donde), ("http://schemas.openxmlformats.org/package/2006/relationships",)).raiz.hijos:
            if n.nombre == "Relationship" and n.attrs.get("TargetMode") != "External":
                destino = n.attrs.get("Target", "")
                destino = destino[1:] if destino.startswith("/") else posixpath.normpath(posixpath.join(carpeta, destino))
                sale[n.attrs.get("Id", "")] = (n.attrs.get("Type", "").rsplit("/", 1)[-1], destino)
        return sale
