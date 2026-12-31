"""El contrato de quien emite o consulta boletas de honorarios por LIV: que sabe hacer, como se le pide y como se entiende lo que dice.

Hay dos: el SII de practica (`sii_simulado`) y uno de fuera (`sii_externo`), apagado. Ninguno decide ni aprueba nada: reciben una boleta ya
aprobada, hacen UNA llamada y dicen lo que saben. Ninguno reintenta lo que escribe: de una emision que no contesta no se sabe si salio.
Lo que no este declarado en `Sabe` no se ofrece. Presentar un F29 no lo sabe hacer ninguno.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .errores import Fallo


@dataclass(frozen=True)
class Sabe:
    consulta: bool = False
    emite: bool = False
    anula: bool = False
    pdf: bool = False
    f29_consulta: bool = False
    f29_prepara: bool = False
    f29_presenta: bool = False


class Conector(Protocol):
    id: str                                       # el de su sitio (`sitios`)
    nombre: str
    real: bool                                    # si lo que emite existe en el SII
    sabe: Sabe

    def falta(self) -> list[str]: ...             # lo que falta para poder usarlo; vacio, se puede
    def lista(self, periodo: str) -> list[dict]: ...                       # las emitidas ese mes, como las da `boletas_informe`
    def emite(self, boleta: dict, intento: str) -> dict: ...               # la fila oficial, con `pdf` si lo da
    def anula(self, folio: int, periodo: str, causa: int, intento: str) -> str: ...      # el estado en que queda
    def consumo(self) -> dict: ...                # lo que el proveedor diga: {"usadas": n, "quedan": n}


# Lo que consta que NO llego a hacerse. Cualquier otro fallo al emitir o anular deja la duda.
NO_LLEGO = {"SII_APAGADO": "el conector está apagado", "SII_CREDENCIAL": "no aceptó la credencial", "SII_LIMITE": "se acabó el cupo de consultas", "SII_RECHAZADO": "rechazó los datos",
            "SII_SIN_SALIR": "no se pudo conectar"}
DUDA = {"SII_CORTE": "se cortó la conexión", "SII_CAIDO": "dio un error interno", "SII_RARO": "contestó algo que no se entiende"}
CAUSAS = {1: "No se pagó", 2: "No se hizo el trabajo", 3: "Error al escribirla"}


def fallo(codigo: str, mas: str = "") -> Fallo:
    """Uno de los de arriba, en palabras. `mas` lo escribe LIV: lo que conteste el proveedor puede llevar datos y no se copia."""
    return Fallo(f"El SII o su conector {NO_LLEGO.get(codigo) or DUDA[codigo]}." + (f" {mas}" if mas else ""), codigo, 502)


def exige(c: Conector, que: str) -> None:
    if not getattr(c.sabe, que):
        raise Fallo(f"{c.nombre} no sabe hacer eso.", "SII_NO_SABE", 409)
    if falta := c.falta():
        raise Fallo("El conector está apagado: falta " + "; ".join(falta) + ".", "SII_APAGADO", 409)
