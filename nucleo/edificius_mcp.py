"""El servidor MCP de Edificius (ACCA): redes de ductos y tuberias de ida y vuelta, por IFC, para LIV.

    estado                 si esta en este PC, que se puede hacer y que esta bloqueado
    revisar_exportacion    si el IFC que ha sacado Edificius trae la red entera, con sus bocas y sus unidades
    datos_red              cada tramo con su seccion, su largo y su caudal
    comprobar_vuelta       lo que se envio contra lo que ha vuelto: que se ha perdido por el camino
    preparar_ifc           una red nueva en IFC 2x3, para meterla en Edificius (pide permiso en LIV)

El modelado nativo (abrir un proyecto EDF, crear ductos editables, guardar) esta bloqueado: no se ha encontrado ninguna
API ni SDK publico de ACCA para Edificius, y el formato EDF es suyo y cerrado. Aqui no se toca un EDF ni se maneja su
ventana a ciegas. Se dice en `estado`, y no hay ninguna herramienta que lo aparente.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from . import openbim, openbim_mcp, redes
from .errores import Fallo

BLOQUEADO = {
    "que": ["abrir o guardar un proyecto EDF", "crear ductos, tuberías o equipos nativos y editables", "unir o cambiar elementos dentro de Edificius"],
    "por_que": "No hay ninguna API ni SDK público de ACCA para Edificius, y el formato EDF es cerrado. Un objeto que entra por IFC no es un ducto nativo de Edificius.",
    "se_desbloquea": "Si ACCA ofrece un SDK o un permiso por escrito, o con una prueba en un EDF de laboratorio."}
PASOS = ["En Edificius, usa la función «Objeto IFC» (en inglés, «IFC Object») y elige este archivo: entra como un solo bloque que puedes colocar y borrar.",
         "«Nuevo desde IFC» no sirve para esto: solo hace nativos muros, forjados, cubiertas, puertas y ventanas; el resto queda como objeto genérico sin editar.",
         "Úsalo de referencia para trazar encima la red nativa. Cuando la exportes a IFC, pásamela y compruebo que ha vuelto entera."]


def instalado() -> str:
    """La carpeta de Edificius, si esta donde suele. No encontrarla no quiere decir que no este."""
    for raiz, siempre in (("ProgramFiles", r"C:\Program Files"), ("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        base = Path(os.environ.get(raiz) or siempre)
        try:
            hay = sorted(d.name for patron in ("ACCA*/Edificius*", "Edificius*") for d in base.glob(patron) if d.is_dir())
        except OSError:
            hay = []
        if hay:
            return hay[-1]
    return ""


def estado() -> dict:
    motor = openbim_mcp.estado()
    return {"listo": True, "ifcopenshell": motor["ifcopenshell"], "edificius_en_este_pc": instalado() or "no lo encuentro en su carpeta de siempre",
            "se_puede": ["revisar un IFC exportado de Edificius", "preparar una red en IFC para usarla de referencia", "comprobar qué se pierde a la ida y a la vuelta"],
            "bloqueado": BLOQUEADO}


def revisar_exportacion(archivo: str, cuales=None) -> dict:
    modelo = openbim.abre(archivo)
    ficha = openbim.ficha(modelo)
    genericos = sum(f["clase"] == "IfcBuildingElementProxy" for f in modelo.filas)
    dicho = {"programa": ficha["programa"], "exportado": ficha["exportado"], **redes.revisa(modelo, cuales)}
    if "edificius" not in ficha["programa"].lower() and "acca" not in ficha["programa"].lower():
        dicho["aviso"] = "Este archivo no dice que venga de Edificius."
    if genericos:
        dicho["objetos_genericos"] = f"{genericos}: han salido sin clase, así que otros programas no sabrán si son ductos o equipos."
    return dicho


def comprobar_vuelta(enviado: str, devuelto: str) -> dict:
    return redes.vuelta(openbim.abre(enviado), openbim.abre(devuelto))


def preparar_ifc(nombre: str, tramos, equipos=None, sistema="", uso="", plantas=None, referencia="", proyecto="", radio_ancho=1.0) -> dict:
    # IFC 2x3 es lo que ACCA dice tener certificado
    dicho = openbim_mcp.crear_red(nombre, tramos, equipos, sistema, uso, plantas, referencia, proyecto, "IFC2X3", radio_ancho, "Edificius")
    return {**dicho, "como_se_mete": PASOS}


# ───── El servidor ────────────────────────────────────────────────────────

def servidor():
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira, escribe = ToolAnnotations(read_only_hint=True), ToolAnnotations(read_only_hint=False, destructive_hint=False)
    su = MCPServer("Edificius", version="1.0")

    def dice(que, *args) -> str:
        try:
            return json.dumps(que(*args), ensure_ascii=False)
        except Fallo as fallo:
            raise ToolError(f"{fallo} [{fallo.code}]") from None
        except (TypeError, ValueError) as exc:
            raise ToolError(f"Algún dato no vale ({str(exc)[:160]}). [EDIFICIUS_DATO]") from None

    @su.tool(name="estado", annotations=mira, description="Si Edificius está en este PC, qué se puede hacer con él y qué está bloqueado y por qué.")
    def _estado() -> str:
        return dice(estado)

    @su.tool(name="revisar_exportacion", annotations=mira, description=(
        "Si el IFC que ha exportado Edificius trae la red de ductos o tuberías entera: bocas unidas, extremos abiertos, saltos de sección, unidades declaradas y objetos "
        "sin clase. `cuales` acota: {clase, planta, sistema, nombre, guids}."))
    def _revisar(archivo: str, cuales: dict[str, Any] | None = None) -> str:
        return dice(revisar_exportacion, archivo, cuales)

    @su.tool(name="datos_red", annotations=mira, description=openbim_mcp.DATOS_RED + " `cuales` acota: {clase, planta, sistema, nombre, guids}.")
    def _datos(archivo: str, cuales: dict[str, Any] | None = None, campos: dict[str, str] | None = None, desde: int = 1, cuantos: int = 40) -> str:
        return dice(openbim_mcp.datos_red, archivo, cuales, campos, desde, cuantos)

    @su.tool(name="comprobar_vuelta", annotations=mira, description=(
        "Compara la red que se envió a Edificius con la que ha vuelto en otro IFC: elementos perdidos, los que vuelven como objeto genérico, medidas y caudales que cambian y "
        "uniones rotas. `enviado` y `devuelto`: las dos rutas."))
    def _vuelta(enviado: str, devuelto: str) -> str:
        return dice(comprobar_vuelta, enviado, devuelto)

    @su.tool(name="preparar_ifc", annotations=escribe, description=(
        "Dibuja una red nueva de ductos o tuberías en un IFC 2x3, para usarla de referencia en Edificius. " + openbim_mcp.CREAR_RED))
    def _preparar(nombre: str, tramos: list[dict[str, Any]], equipos: list[dict[str, Any]] | None = None, sistema: str = "", uso: str = "",
                  plantas: list[dict[str, Any]] | None = None, referencia: str = "", proyecto: str = "", radio_ancho: float = 1.0) -> str:
        return dice(preparar_ifc, nombre, tramos, equipos, sistema, uso, plantas, referencia, proyecto, radio_ancho)
    return su


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
