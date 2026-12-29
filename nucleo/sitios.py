"""En que programa se escribe un cambio, y como se llama alli lo que se cambia: en AutoCAD, un dibujo; en Revit, un modelo; en Monday,
una tarea, o el tablero si se crea algo.

El control de los cambios es el mismo para todos. Lo que cambia son las palabras, el programa que hay que mirar y quien sabe
hablar con el: eso esta aqui o cuelga de aqui.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Sitio:
    id: str
    nombre: str
    exe: str
    cosa: str                                     # como se llama lo abierto: «este dibujo», «este modelo»
    lugar: str                                    # como lo dice la persona: «mira el plano», «mira el modelo»
    ella: bool = False                            # «la tarea»: se dice en femenino

    @property
    def este(self) -> str:
        return ("esta " if self.ella else "este ") + self.cosa

    @property
    def ese(self) -> str:
        return ("esa " if self.ella else "ese ") + self.cosa

    @property
    def el(self) -> str:
        return ("la " if self.ella else "el ") + self.lugar

    @property
    def en_este(self) -> str:
        return ("esta " if self.ella else "este ") + self.lugar

    @property
    def en_ese(self) -> str:
        return ("esa " if self.ella else "ese ") + self.lugar


# Monday no es un programa de este PC (`exe` vacio): cuando deja de contestar, no sigue trabajando para nadie.
SITIOS = {s.id: s for s in (Sitio("autocad", "AutoCAD", "acad.exe", "dibujo", "plano"), Sitio("revit", "Revit", "revit.exe", "modelo", "modelo"),
                            Sitio("monday", "Monday", "", "tarea", "tarea", True), Sitio("tablero", "Monday", "", "tablero", "tablero"))}
MONDAY = ("monday", "tablero")
PRUEBA = "LIV · Prueba"                           # el tablero del ensayo de Monday: lo que se hace en el no sale en la lista de cambios


def de(que) -> Sitio:
    """El programa de un destino escrito («revit:<pid>:<modelo>») o de un dibujo por hacer."""
    cual = que.split(":", 1)[0] if isinstance(que, str) else (que or {}).get("programa")
    return SITIOS.get(cual or "autocad", SITIOS["autocad"])


def destino(dibujo: dict) -> str:
    return f"{de(dibujo).id}:{dibujo.get('pid') or ''}:{dibujo.get('id') or ''}"


def partes(sitio: str) -> tuple[str, str]:
    """De un destino, el numero del programa abierto y lo que tenia delante."""
    trozos = (sitio.split(":", 2) + ["", ""])[:3]
    return trozos[1], trozos[2]
