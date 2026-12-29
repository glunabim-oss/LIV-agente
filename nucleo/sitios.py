"""En que programa se escribe un cambio, y como se llama alli lo que se cambia: en AutoCAD, un dibujo; en Revit, un modelo.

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


SITIOS = {s.id: s for s in (Sitio("autocad", "AutoCAD", "acad.exe", "dibujo", "plano"), Sitio("revit", "Revit", "revit.exe", "modelo", "modelo"))}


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
