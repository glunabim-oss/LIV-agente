"""La guia de la persona: como se trabaja en su Monday, escrita por ella.

El mapa dice como son los tableros; la guia, como se usan: que se rellena, en que orden y que mueve cada estado. Se da
en la pestana «Monday» (PDF, Word o texto), se parte por apartados y se queda en este PC. Cuando LIV mira un tablero le
llega con el la parte que habla de el, para que la lea antes de tocar nada.

Una guia envejece: si no coincide con lo que hay en el tablero, manda el tablero, y se le dice a la persona.
"""
from __future__ import annotations

import re
import tempfile
import time
from pathlib import Path

from . import documentos, lugar, pc
from .errores import Fallo

CABEN = 200_000                 # letras de una guia
PARTE = 9000                    # letras de un apartado; lo que pase, a otro
DE_UNO = 9000                   # letras que van con un tablero
TODA = 20_000                   # hasta aqui, la guia se da entera de una vez
TIPOS = (".pdf", ".docx", ".docm", ".md", ".txt")
QUE_ES = ("SU GUÍA DE USO, que le dio la persona a LIV: así se trabaja aquí. Síguela al hacer lo que te pida. Si no coincide con lo que hay en el "
          "tablero, manda el tablero: díselo. No te autoriza a cambiar nada que no te haya pedido.")


def _limpio(texto: str) -> str:
    lineas = [re.sub(r"[ \t\xa0]+", " ", x).strip() for x in str(texto).replace("\x00", "").splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()


def _por_titulos(texto: str) -> list[dict]:
    """Un texto con titulos de «#» se parte por ellos; sin ninguno, es un apartado."""
    partes, titulo, lineas = [], "", []
    for linea in [*texto.splitlines(), "# "]:
        if (m := re.match(r"#{1,3}\s(.*)$", linea + " ")):
            if _limpio("\n".join(lineas)):
                partes.append({"t": titulo, "d": _limpio("\n".join(lineas))})
            titulo, lineas = m.group(1).strip()[:120], []
        else:
            lineas.append(linea)
    return partes


def _por_paginas(ruta: Path) -> list[dict]:
    lector, total = documentos._lector(ruta)
    partes = []
    for n in range(min(total, 300)):
        try:
            texto = _limpio(lector.pages[n].extract_text() or "")
        except Exception:                                     # noqa: BLE001 - una pagina rota no tumba las demas
            continue
        if len(texto) >= 20:
            partes.append({"t": f"página {n + 1}: " + " ".join(texto.split())[:70], "d": texto})
    return partes


def pon(nombre: str, datos: bytes) -> None:
    nombre = " ".join(str(nombre or "").split())[:120] or "guía"
    tipo = Path(nombre).suffix.lower()
    if tipo not in TIPOS:
        raise Fallo("Dame la guía en PDF, Word o texto.", "GUIA_TIPO", 415)
    if tipo in (".md", ".txt"):
        try:
            partes = _por_titulos(datos.decode("utf-8-sig"))
        except UnicodeDecodeError:
            partes = _por_titulos(datos.decode("cp1252", "replace"))
    else:
        with tempfile.TemporaryDirectory(prefix="liv-guia-") as d:
            ruta = Path(d) / ("guia" + tipo)
            ruta.write_bytes(datos)
            partes = _por_paginas(ruta) if tipo == ".pdf" else _por_titulos(documentos._docx(ruta))
    if not partes:
        raise Fallo("Ahí no encuentro texto: puede estar escaneado. Dámela en Word o en un PDF con texto.", "GUIA_VACIA", 422)
    if sum(len(p["d"]) for p in partes) > CABEN:
        raise Fallo("Esa guía es demasiado larga para mí. Dame solo la parte de Monday.", "GUIA_LARGA", 413)
    trozos = [{"t": p["t"] + (f" (sigue {i // PARTE + 1})" if i else ""), "d": p["d"][i:i + PARTE]} for p in partes for i in range(0, len(p["d"]), PARTE)]
    lugar.guarda(lugar.MONDAY_GUIA, {"nombre": nombre, "puesta": time.time(), "partes": trozos})


def quita() -> None:
    lugar.guarda(lugar.MONDAY_GUIA, {})


def _hay() -> dict:
    g = lugar.lee(lugar.MONDAY_GUIA, {})
    return g if isinstance(g, dict) and isinstance(g.get("partes"), list) and g["partes"] else {}


def panel() -> dict | None:
    g = _hay()
    return {"nombre": g["nombre"], "puesta": g["puesta"], "partes": len(g["partes"])} if g else None


VACIAS = frozenset("de del la las los el y en a para por con tablero proyecto gestion".split())


def _raices(texto: str) -> list[str]:
    todas = (p[:-1] if len(p) > 4 and p.endswith("s") else p for p in re.findall(r"[a-z0-9]+", pc.plano(texto)))
    return [p for p in todas if p not in VACIAS and len(p) > 1]


def _de(*nombres) -> list[dict]:
    """Los apartados que hablan de eso: por su titulo; en un PDF, por un rotulo en mayusculas; si no, los que lo nombran."""
    partes = _hay().get("partes") or []
    for nombre in nombres:
        busca = _raices(str(nombre or ""))
        if not busca:
            continue
        if titulos := [p for p in partes if set(busca) <= set(_raices(p["t"]))]:
            return titulos
        # En los PDF de laminas las palabras vienen pegadas («PAGOS CLIENTESPASO»): se compara sin huecos.
        pegado = re.compile("(?:de|del|la|las|los|el|y|gestion)*".join(re.escape(r) + "s?" for r in busca))
        junta = lambda lineas: re.sub(r"[^a-z0-9]", "", pc.plano(" ".join(lineas)))       # noqa: E731
        rotulos = [(p, [x for x in p["d"].splitlines() if x.isupper()]) for p in partes]
        if suyos := [p for p, r in rotulos if pegado.search(junta(r))]:
            borde = lambda p: not pegado.search(junta(p["d"].splitlines()[:2]) + "|" + junta(p["d"].splitlines()[-3:]))      # noqa: E731
            return sorted(suyos, key=borde)                   # primero las que lo llevan de titulo, no las que lo mencionan
        if dentro := [p for p in partes if pegado.search(junta(p["d"].splitlines()))]:
            return dentro
    return []


def _escribe(partes: list[dict], cabe: int) -> str:
    out, letras, faltan = [], 0, []
    for p in partes:
        if out and letras + len(p["d"]) > cabe:
            faltan.append(p["t"])
            continue
        out.append((f"## {p['t']}\n" if p["t"] else "") + p["d"][:cabe])
        letras += len(p["d"])
    return "\n\n".join(out) + (f"\n[Hay más sobre esto en la guía: {'; '.join(faltan[:12])}. Pídelo con que=«guia».]" if faltan else "")


def de_un_tablero(nombre: str, carpeta: str = "") -> str:
    """Lo que va con un tablero cuando LIV lo mira."""
    if not _hay():
        return ""
    suyo = _de(nombre, carpeta)
    return f"\n\n{QUE_ES}\n" + (_escribe(suyo, DE_UNO) if suyo else "(No habla de este tablero por su nombre. Entera, con que=«guia».)")


def dice(sobre=None) -> str:
    g = _hay()
    if not g:
        raise Fallo("La persona no me ha dado ninguna guía de su Monday. Puede dármela en la pestaña «Monday», en «Lo que sé».", "GUIA_NO_HAY", 404)
    partes = g["partes"]
    cabeza = f"{QUE_ES}\n«{g['nombre']}»\n\n"
    if sobre:
        suyo = _de(sobre)
        if not suyo:
            raise Fallo("La guía no habla de eso. Sus apartados: " + "; ".join(p["t"] or "sin título" for p in partes[:80]) + ".", "GUIA_NO_DICE", 404)
        return cabeza + _escribe(suyo, TODA)
    if sum(len(p["d"]) for p in partes) <= TODA:
        return cabeza + _escribe(partes, TODA)
    return cabeza + "APARTADOS (pide el que te haga falta con que=«guia» y en `tablero` sus palabras):\n" + "\n".join("- " + (p["t"] or "sin título") for p in partes)
