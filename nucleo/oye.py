"""«Oye LIV»: que se despierte al oir su nombre.

Se escucha AQUI, en este PC, con un modelo pequeno que solo sabe reconocer esa frase: hasta que la oye, lo que
entra por el microfono no sale a ninguna parte ni se guarda. Viene apagado y lo enciende la persona.

El modelo (`modelos/oye_liv.onnx`) esta hecho para LIV a partir del codificador libre de LiveKit WakeWord
(Apache-2.0; ver modelos/LICENCIA.txt). Lo que lo ejecuta, onnxruntime, se instala al encenderlo por primera vez.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

from . import lugar, paquetes
from .errores import Fallo

MODELO = Path(__file__).resolve().parent / "modelos" / "oye_liv.onnx"
PIDE = ("onnxruntime==1.32.0", "numpy==2.5.5")
TROZO = 1280                   # 80 ms a 16 kHz: lo que come el modelo cada vez
CALLADA = 2.5                  # segundos: tras oir su nombre, no se vuelve a contar enseguida
CABE = 16_000 * 2 * 20         # veinte segundos de una vez, como mucho
# Lo que tiene que valer para darlo por dicho. Medido con voces que el modelo no habia oido.
SENSIBLE = {"prudente": 0.75, "normal": 0.5, "atenta": 0.3}
_CERROJO = threading.RLock()
_OREJA: list = [None]


def _sitio() -> Path:
    return lugar.PROGRAMAS / "oye"


def listo() -> bool:
    """Si esta puesto lo que hace falta, y es lo de esta version de LIV."""
    return lugar.lee(_sitio() / "liv.json", None) == {"paquetes": list(PIDE)}


def puesto() -> bool:
    return bool(lugar.ajustes().get("oye"))


def sensible() -> str:
    cual = lugar.ajustes().get("oye_sensible")
    return cual if cual in SENSIBLE else "normal"


def estado() -> dict:
    return {"puesto": puesto() and MODELO.is_file(), "listo": listo(), "hay": MODELO.is_file(), "sensible": sensible()}


class Oreja:
    """El modelo, con lo que recuerda de lo ultimo que ha oido."""

    def __init__(self, ruta=MODELO):
        sitio = str(_sitio())
        if sitio not in sys.path and os.path.isdir(sitio):
            sys.path.append(sitio)
        try:
            import numpy
            import onnxruntime
        except ImportError as exc:
            raise Fallo("Falta lo que reconoce «Oye LIV»: apágalo y enciéndelo otra vez, con internet.", "OYE_FALTA", 409) from exc
        except Exception as exc:                  # noqa: BLE001 - una DLL que no carga da de todo
            raise Fallo(f"Lo que reconoce «Oye LIV» no arranca en este PC ({type(exc).__name__}).", "OYE_NO_VA", 500) from exc
        self.np = numpy
        opciones = onnxruntime.SessionOptions()
        opciones.intra_op_num_threads = opciones.inter_op_num_threads = 1
        opciones.log_severity_level = 3
        self.sesion = onnxruntime.InferenceSession(str(ruta), opciones, providers=["CPUExecutionProvider"])
        self.salen = [o.name.removesuffix("_out") for o in self.sesion.get_outputs()[1:]]
        self.memoria = {i.name: numpy.zeros(i.shape, numpy.int64 if "int64" in i.type else numpy.float32)
                        for i in self.sesion.get_inputs() if i.name != "chunk"}
        for _ in range(25):                       # dos segundos de silencio: asi empezo siempre al aprender
            self._paso(numpy.zeros((1, TROZO), numpy.float32))
        self.fria, self.queda = self.memoria, numpy.zeros(0, numpy.float32)

    def _paso(self, trozo) -> float:
        sale = self.sesion.run(None, {"chunk": trozo, **self.memoria})
        self.memoria = dict(zip(self.salen, sale[1:]))
        return float(self.np.asarray(sale[0]).reshape(-1)[0])

    def olvida(self) -> None:
        self.memoria, self.queda = self.fria, self.np.zeros(0, self.np.float32)

    def oye(self, pcm: bytes) -> float:
        """Lo mas que se ha parecido a «oye LIV» lo que hay en este trozo (0 a 1). PCM de 16 bits a 16 kHz."""
        np = self.np
        self.queda = np.concatenate([self.queda, np.frombuffer(pcm[:len(pcm) // 2 * 2], "<i2").astype(np.float32) / 32768])
        mejor = 0.0
        while len(self.queda) >= TROZO:
            mejor = max(mejor, self._paso(self.queda[None, :TROZO]))
            self.queda = self.queda[TROZO:]
        return mejor


def _oreja() -> Oreja:
    with _CERROJO:
        if _OREJA[0] is None:
            _OREJA[0] = Oreja()
            _OREJA[0].hasta = 0.0
        return _OREJA[0]


def escucha(pcm: bytes, empieza: bool = False) -> dict:
    """Un trozo de lo que oye el microfono. `empieza`: venia de un silencio, y lo de antes ya no cuenta."""
    if not puesto():
        raise Fallo("«Oye LIV» está apagado.", "OYE_APAGADO", 409)
    if len(pcm) > CABE:
        raise Fallo("Ese trozo es demasiado largo.", "OYE_LARGO", 413)
    with _CERROJO:
        oreja = _oreja()
        if empieza:
            oreja.olvida()
        vale = oreja.oye(pcm)
        ahora = time.monotonic()
        llama = vale >= SENSIBLE[sensible()] and ahora >= oreja.hasta
        if llama:
            oreja.hasta = ahora + CALLADA
            oreja.olvida()
    return {"llama": llama, "vale": round(vale, 3)}


def _instala() -> None:
    lugar.PROGRAMAS.mkdir(parents=True, exist_ok=True)
    paquetes.cambia(_sitio(), ["--no-deps", "--only-binary=:all:", *PIDE], "onnxruntime")
    lugar.guarda(_sitio() / "liv.json", {"paquetes": list(PIDE)})


def desde_ventana(dato: dict) -> dict:
    """Encenderlo, apagarlo o decir como de atenta. La primera vez instala lo que falta: unos 40 MB."""
    if dato.get("sensible") is not None:
        if dato["sensible"] not in SENSIBLE:
            raise Fallo("Esa sensibilidad no existe.", "OYE_RARO", 400)
        lugar.ajusta(oye_sensible=dato["sensible"])
    if dato.get("puesto") is not None:
        if dato["puesto"]:
            if not MODELO.is_file():
                raise Fallo("A esta copia de LIV le falta el modelo de «Oye LIV».", "OYE_SIN_MODELO", 409)
            with _CERROJO:
                if not listo():
                    _instala()
                _oreja()                          # que falle ahora, y no cuando la llame
        lugar.ajusta(oye=bool(dato["puesto"]))
        if not dato["puesto"]:
            with _CERROJO:
                _OREJA[0] = None
    return estado()
