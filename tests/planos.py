"""Planos de mentira para las pruebas: lo que contestan los dos guiones que leen un archivo, hecho en Python.

    P = Planos(); P[ruta] = [texto("T1", 10, 10, "BOX 3"), linea("L1", 0, 0, 5, 0)]
    with P.puesto(): coteja_plano.dos(antes, ahora)
"""
import base64
import contextlib
import gzip
import struct
from pathlib import Path
from unittest import mock

from nucleo import autocad, guion_cad, programas
from nucleo.errores import Fallo

ASPECTO = "256 ByLayer"


def fila(h, tipo, x, y, caja, capa="0", valor="", n=1, forma="f", texto="", nombre="", hoja="", pinta=ASPECTO):
    return [h, tipo, capa, hoja, x, y, *caja, valor, n, forma, texto, nombre, pinta]


def texto(h, x, y, dice, capa="TEXTOS", **mas):
    return fila(h, "DBText", x, y, (x, y, x + len(dice) * .2, y + .3), capa, texto=dice, **mas)


def linea(h, x, y, x2, y2, capa="MUROS", **mas):
    return fila(h, "Line", x, y, (min(x, x2), min(y, y2), max(x, x2), max(y, y2)), capa, ((x2 - x) ** 2 + (y2 - y) ** 2) ** .5, 2, f"{round(x2 - x, 4)} {round(y2 - y, 4)}", **mas)


def bloque(h, x, y, nombre, capa="EQUIPOS", talla=1.0, giro=0, **datos):
    return fila(h, "BlockReference", x, y, (x, y, x + talla, y + talla), capa, forma=f"{nombre} {giro} {talla}", texto="\n".join(f"{k}={v}" for k, v in datos.items()), nombre=nombre)


def cota(h, x, y, mide, capa="COTAS", dice=""):
    return fila(h, "RotatedDimension", x, y, (x, y, x + mide, y + .5), capa, mide, 2, f"c{mide}", dice)


def planta(ancho=30, alto=20):
    """Unos muros, para que haya plano alrededor de lo que se prueba."""
    return [linea(f"{0xA00 + i:X}", i * ancho / 10, 0, i * ancho / 10, alto) for i in range(11)] + [linea(f"{0xB00 + i:X}", 0, i * alto / 5, ancho, i * alto / 5) for i in range(6)]


class Planos(dict):
    """Los archivos que «AutoCAD» sabe leer: {ruta: objetos}."""

    def __init__(self, parte=7):
        super().__init__()
        self.vez = 0
        self.parte, self.pedido, self.bloques, self.fuera, self.ocultas, self.abiertos = parte, [], {}, {}, [], []
        self.unidad, self.sin_lineas, self.al_leer = "Meters", False, lambda ruta: None

    def __setitem__(self, ruta, objetos):
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self.vez += 1
        ruta.write_bytes(b"AC1032 " + str(self.vez).encode())       # otro contenido: guardado de nuevo
        super().__setitem__(str(ruta), objetos)

    def censo(self, archivo, desde, tope, plazo_ms):
        if archivo not in self:
            return {"resultado": "NO_SE_ABRE", "porque": "eBadDwgFile"}
        self.al_leer(archivo)
        todos = self[archivo]
        van, sigue = todos[desde:desde + self.parte], desde + self.parte
        crudo = "".join("\x1f".join(str(v) for v in f) + "\x1e" for f in van)
        sale = {"resultado": "LEIDO", "total": len(todos), "sigue": sigue if sigue < len(todos) else -1, "sin": 0, "datos": base64.b64encode(gzip.compress(crudo.encode())).decode()}
        return sale | ({"bloques": self.bloques.get(archivo, {}), "bloques_enteros": True, "fuera": self.fuera.get(archivo, {}), "ocultas": self.ocultas, "unidad": self.unidad} if not desde else {})

    def trazos(self, archivo, marco, desde, tope, plazo_ms):
        if self.sin_lineas:
            raise Fallo("SCRIPT_ERROR: no", "MCP_FALLO", 502)
        pasa, crudo = 32767 / max(marco[2] - marco[0], marco[3] - marco[1]), b""
        for f in self[archivo]:
            h, tipo, _capa, hoja, *_xy, x0, y0, x1, y1 = f[:10]
            if hoja:
                continue
            a, b, c, d = (round(v) for v in ((x0 - marco[0]) * pasa, (y0 - marco[1]) * pasa, (x1 - marco[0]) * pasa, (y1 - marco[1]) * pasa))
            if min(a, b) < 0 or max(c, d) > 32767:
                continue
            crudo += struct.pack("<qHBH4H", int(h, 16), 1, 1, 2, a, b, c, d) if tipo == "Line" else struct.pack("<qHBH10H", int(h, 16), 1, 2, 5, a, b, c, b, c, d, a, d, a, b)
        return {"resultado": "TRAZADO", "datos": base64.b64encode(gzip.compress(crudo)).decode(), "sigue": -1, "puntos": 10, "fuera": 0, "corto": False}

    def pide(self, herramienta, datos=None, plazo=60):
        self.pedido.append(herramienta)
        assert herramienta == "dwg_send_code", herramienta
        cual = {guion_cad.CENSO: self.censo, guion_cad.TRAZOS_ARCHIVO: self.trazos}[datos["code"]]
        return {"ok": True, "executed": True, "result": cual(**datos["data"])}

    @contextlib.contextmanager
    def puesto(self, scripts=True):
        with mock.patch.object(autocad, "pide", self.pide), mock.patch.object(autocad, "abre"), mock.patch.object(autocad, "confirma"), \
                mock.patch.object(autocad, "pregunta", lambda *a, **k: {"documents": self.abiertos}), mock.patch.object(programas, "con_scripts", return_value=scripts):
            yield self
