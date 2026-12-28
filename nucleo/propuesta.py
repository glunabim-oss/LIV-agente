"""Lo que se le ha ensenado a la persona para que lo apruebe: una copia que ya nadie cambia.

Cada permiso guarda la suya. Con ella se dibuja la tarjeta y con ella se hace: con dos tarjetas en pantalla, aprobar
una nunca hace lo de la otra. Por eso no vive en ninguna variable compartida: la lleva quien espera el clic.
"""
from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Propuesta:
    detalle: str                                  # el texto entero que ha visto la persona
    crudo: str = "{}"                             # lo demas, escrito: asi no se puede cambiar sin querer

    @classmethod
    def de(cls, detalle: str, **datos) -> "Propuesta":
        return cls(detalle, json.dumps(datos, ensure_ascii=False))

    @property
    def datos(self) -> dict:
        """Una copia nueva cada vez: quien la cambie no cambia lo aprobado."""
        return json.loads(self.crudo)

    @property
    def dibujo(self) -> dict:
        return self.datos.get("dibujo") or {}


def igual(uno, otro) -> bool:
    """Si dos cosas son la misma una vez escritas: una lista y una tupla con lo mismo lo son."""
    return json.loads(json.dumps(uno)) == json.loads(json.dumps(otro))
