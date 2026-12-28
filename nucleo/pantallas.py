"""Colocar las ventanas de los programas: a la otra pantalla, a pantalla completa, a un lado.

No pide permiso: no escribe, no pulsa ni cierra nada dentro del programa, y se deshace igual de facil. Por eso no pasa por
las manos (manejo.py), que cogen el raton y ven la pantalla; aqui se le pide a Windows y ya esta, sin gastar en Claude.
"""
from __future__ import annotations

import re

from . import pc
from .errores import Fallo

COMO = ("igual", "completa", "izquierda", "derecha", "minimizada")
_NOMBRES = {"powerpnt.exe": "powerpoint", "winword.exe": "word", "acad.exe": "autocad", "msedge.exe": "edge navegador", "chrome.exe": "chrome navegador", "explorer.exe": "explorador carpeta"}


def elige(ventanas: list[dict], dicho: str) -> dict:
    """La ventana de la que habla la persona: por el programa o por una parte del titulo. Van de delante atras."""
    busca = pc.plano(dicho)
    if not busca:
        raise Fallo("Dime qué programa.", "VENTANA_CUAL", 400)
    def es(q):
        programa = q["programa"].lower()
        nombres = pc.plano(re.sub(r"\.exe$", "", programa) + " " + _NOMBRES.get(programa, ""))
        return 2 * (busca in nombres.split() or busca == nombres) + (busca in pc.plano(q["titulo"])) + (busca in nombres)
    hay = sorted((q for q in ventanas if es(q)), key=lambda q: -es(q))          # a igualdad, la que esta mas delante
    if not hay:
        abiertas = "; ".join(f"«{q['titulo'][:60]}»" for q in ventanas[:12]) or "ninguna"
        raise Fallo(f"No veo abierto «{dicho[:60]}». Lo que hay abierto: {abiertas}.", "VENTANA_NO", 404)
    return hay[0]


def destino(pantallas: list[dict], donde: int, pide: str) -> int:
    """A cual va. `pantallas`, de izquierda a derecha; `donde`, en la que esta ahora."""
    pide = pc.plano(pide or "")
    if not pide or pide in ("la misma", "misma", "igual"):
        return donde
    if pide in ("principal", "la principal"):
        return next((i for i, p in enumerate(pantallas) if p["principal"]), 0)
    if pide.isdigit():
        if not 1 <= int(pide) <= len(pantallas):
            raise Fallo(f"Solo veo {len(pantallas)} pantalla{'s' if len(pantallas) != 1 else ''}.", "PANTALLA_NO", 404)
        return int(pide) - 1
    if len(pantallas) < 2:
        raise Fallo("Solo veo una pantalla conectada.", "PANTALLA_UNA", 409)
    if "izquierda" in pide or "derecha" in pide:
        va = donde + (1 if "derecha" in pide else -1)
        if not 0 <= va < len(pantallas):
            raise Fallo(f"No hay otra pantalla más a la {'derecha' if 'derecha' in pide else 'izquierda'}.", "PANTALLA_NO", 404)
        return va
    return (donde + 1) % len(pantallas)              # «otra», «segunda», «la de al lado»


def sitio(de: tuple, a: tuple, r: tuple, como: str) -> tuple[int, int, int, int]:
    """Donde queda: (izquierda, arriba, derecha, abajo). `de` y `a` son lo util de cada pantalla; `r`, la ventana ahora."""
    ancho, alto = a[2] - a[0], a[3] - a[1]
    if como == "izquierda":
        return a[0], a[1], a[0] + ancho // 2, a[3]
    if como == "derecha":
        return a[0] + ancho // 2, a[1], a[2], a[3]
    # El mismo hueco en proporcion, sin que se salga: una pantalla puede ser mas pequena que la otra.
    kx, ky = ancho / max(1, de[2] - de[0]), alto / max(1, de[3] - de[1])
    w, h = min(ancho, max(200, round((r[2] - r[0]) * kx))), min(alto, max(150, round((r[3] - r[1]) * ky)))
    x = min(max(a[0], a[0] + round((r[0] - de[0]) * kx)), a[2] - w)
    y = min(max(a[1], a[1] + round((r[1] - de[1]) * ky)), a[3] - h)
    return x, y, x + w, y + h


def coloca(dicho: str, pantalla: str = "", como: str = "") -> str:
    """Lo que hace la herramienta: moverla y decir donde ha quedado."""
    from . import mesa                                       # aqui: carga las funciones de Windows
    como = pc.plano(como or "igual")
    if como not in COMO:
        raise Fallo("Puede quedar: " + ", ".join(COMO) + ".", "VENTANA_COMO", 400)
    m = mesa.Mesa()
    try:
        q = elige(m.ventanas(), dicho)
        if q["admin"]:
            raise Fallo("Ese programa está abierto como administrador: Windows no deja que LIV lo mueva.", "VENTANA_ADMIN", 403)
        pantallas = m.pantallas()
        donde = next((i for i, p in enumerate(pantallas) if p["asa"] == m.en_pantalla(q["asa"])), 0)
        va = destino(pantallas, donde, pantalla)
        nombre = q["titulo"][:60]
        if como == "minimizada":
            m.aparta(q["asa"])
            return f"«{nombre}», minimizada."
        if not m.coloca(q["asa"], lambda r: sitio(pantallas[donde]["util"], pantallas[va]["util"], r, como), {"completa": True, "igual": None}.get(como, False)):
            raise Fallo("Windows no ha dejado mover esa ventana.", "VENTANA_NO_DEJA", 502)
        if m.en_pantalla(q["asa"]) != pantallas[va]["asa"]:
            raise Fallo("Se lo he pedido a Windows, pero la ventana no se ha movido.", "VENTANA_NO_DEJA", 502)
        cual = f"en la pantalla {va + 1} de {len(pantallas)}" + (" (la principal)" if pantallas[va]["principal"] else "") if len(pantallas) > 1 else "colocada"
        return f"«{nombre}», {cual}" + {"completa": ", a pantalla completa", "izquierda": ", en la mitad izquierda", "derecha": ", en la mitad derecha"}.get(como, "") + "."
    finally:
        m.cierra()
