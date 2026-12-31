"""En que programa se escribe un cambio, y como se llama alli lo que se cambia: en AutoCAD, un dibujo; en Revit, un modelo; en Monday,
una tarea, o el tablero si se crea algo; al enviar, un correo; en el SII, una boleta de honorarios.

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
    def remoto(self) -> bool:
        """Un servicio de internet, no un programa de este PC. No se puede mirar si ha acabado: perder su respuesta no cancela lo que
        se le mando, y que aun no se vea no prueba que no vaya a llegar."""
        return not self.exe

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


SITIOS = {s.id: s for s in (Sitio("autocad", "AutoCAD", "acad.exe", "dibujo", "plano"), Sitio("revit", "Revit", "revit.exe", "modelo", "modelo"),
                            Sitio("monday", "Monday", "", "tarea", "tarea", True), Sitio("tablero", "Monday", "", "tablero", "tablero"),
                            Sitio("correo", "Tu servidor de correo", "", "correo", "correo"),
                            Sitio("sii", "El SII", "", "boleta", "boleta", True), Sitio("sii_prueba", "El SII de práctica", "", "boleta", "boleta", True))}
MONDAY = ("monday", "tablero")
PRUEBA = "LIV · Prueba"                           # el tablero del ensayo de Monday: lo que se hace en el no sale en la lista de cambios


def de(que) -> Sitio:
    """El programa de un destino escrito («revit:<pid>:<modelo>») o de un dibujo por hacer."""
    cual = que.split(":", 1)[0] if isinstance(que, str) else (que or {}).get("programa")
    return SITIOS.get(cual or "autocad", SITIOS["autocad"])


def destino(dibujo: dict) -> str:
    return f"{de(dibujo).id}:{dibujo.get('pid') or ''}:{dibujo.get('id') or ''}"


# ───── Que ocupa cada cambio ─────
# Un cambio puede tocar mas de una cosa: diez tareas, o la columna de un tablero, que es de todas las suyas. Cada recurso es un
# nombre. Con «~» delante, compartido: «estoy dentro de este tablero», que convive con otros iguales pero no con quien lo coge entero.
ENTERO = "~"


def recursos(dibujo: dict) -> tuple[str, ...]:
    return tuple(dibujo.get("recursos") or (destino(dibujo),))


def recursos_de(sitio: str, alcance: dict | None) -> tuple[str, ...]:
    """Los de un cambio guardado. Los de antes de la 0.91.0 no los llevan: si era de varias tareas, no se sabe cuales, y cuenta el tablero."""
    suyos = (alcance or {}).get("recursos")
    if isinstance(suyos, list) and suyos:
        return tuple(map(str, suyos))
    return (sitio, todo_el_tablero(partes(sitio)[1])) if de(sitio).id == "tablero" else (sitio,)


def todo_el_tablero(cual: str) -> str:
    return f"tablero::{cual}:todo"


def chocan(unos, otros) -> bool:
    """Si dos cambios no pueden estar a la vez."""
    unos, otros = set(unos), set(otros)
    return any(not x.startswith(ENTERO) and (x in otros or ENTERO + x in otros) for x in unos) or any(not y.startswith(ENTERO) and ENTERO + y in unos for y in otros)


def choca_rota(sitio: str, con) -> bool:
    """De un cambio que no se puede leer solo se sabe donde era. En Monday podia tocar mas tareas: no saberlo no es estar libre."""
    return sitio in con or de(sitio).id in MONDAY and any(x.lstrip(ENTERO).startswith(tuple(m + ":" for m in MONDAY)) for x in con)


def partes(sitio: str) -> tuple[str, str]:
    """De un destino, el numero del programa abierto y lo que tenia delante."""
    trozos = (sitio.split(":", 2) + ["", ""])[:3]
    return trozos[1], trozos[2]
