"""La copia de un plano antes de que LIV lo cambie: con ella se vuelve atras aunque AutoCAD no deshaga. Y la de los que
han observado, para saber despues que cambio (nucleo/observado.py).

Es el archivo tal como esta en el disco, sin pasar por AutoCAD: byte a byte, y se comprueba. Lo que la persona no haya
guardado no va, y se le dice antes de que apruebe. Se quedan las ultimas de cada plano.
"""
from __future__ import annotations

import hashlib
import os
import re
import stat
import time
from pathlib import Path

from . import archivos, lugar, pc
from .errores import Fallo

GUARDA = 10
ANTES, OBSERVADO = "antes de LIV", "observado"   # por que se hizo, en el nombre de la copia
ES = re.compile(r"(.+) · (antes de LIV|observado) (\d{4})-(\d\d)-(\d\d) \d{6}( \d+)?\.dwg")
DONDE = "Documentos, LIV, Copias de planos"


def carpeta() -> Path:
    return (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "Copias de planos"


def archivo(dibujo: dict, documentos: list, dicho: str = "") -> tuple[Path, bool | None]:
    """El archivo de ese dibujo, y si tiene cambios sin guardar (None: AutoCAD no lo dice). `dicho`: el que da el guion."""
    suyo = next((d for d in documentos if isinstance(d, dict) and str(d.get("document_id")) == dibujo["id"]), {})
    dice = dicho or str(suyo.get("path") or "")
    ruta = Path(dice)
    # Despues de un autoguardado, la ruta que da el conector puede ser la del temporal (.sv$): eso no es el plano.
    if dice and ruta.name.lower() != str(suyo.get("name") or "").lower():
        raise Fallo("AutoCAD no me dice bien cuál es el archivo de este dibujo, y sin él no puedo hacer la copia de antes. Que la persona lo guarde (Ctrl+S) y me lo "
                    "vuelva a pedir. No he tocado nada.", "PLANO_SIN_ARCHIVO", 409)
    if not dice or not ruta.is_file():
        raise Fallo("Este dibujo todavía no está guardado en un archivo, así que no puedo hacerle una copia antes de cambiarlo. Que la persona lo guarde "
                    "con un nombre (Ctrl+S) y me lo vuelva a pedir. No he tocado nada.", "PLANO_SIN_ARCHIVO", 409)
    sin = suyo.get("has_unsaved_changes")
    return ruta, sin if isinstance(sin, bool) else None


def _suma(ruta: Path) -> str:
    cuenta = hashlib.sha256()
    with open(ruta, "rb") as f:
        while trozo := f.read(1 << 20):
            cuenta.update(trozo)
    return cuenta.hexdigest()


def es(nombre: str) -> bool:
    return bool(ES.fullmatch(nombre))


def dice(ruta: Path) -> str:
    """Como se le llama a un plano al hablar de el: el de una copia, por su plano y su dia. Sin barras, que sigue siendo un nombre."""
    m = ES.fullmatch(ruta.name)
    return f"{m[1]} ({'antes de LIV,' if m[2] == ANTES else 'como estaba el'} {m[5]}-{m[4]}).dwg" if m else ruta.name


def _suyas(nombre: str, marca: str = ANTES) -> list[Path]:
    """Las de ese plano, la mas nueva primero. Solo las que ha hecho esto."""
    patron = re.compile(re.escape(nombre) + " · " + marca + r" \d{4}-\d\d-\d\d \d{6}( \d+)?\.dwg")
    return sorted((r for r in carpeta().iterdir() if patron.fullmatch(r.name)), key=lambda r: (r.stat().st_mtime_ns, r.name), reverse=True) if carpeta().is_dir() else []


def nombres() -> set[str]:
    """Las copias que siguen ahi."""
    try:
        return {r.name for r in carpeta().iterdir() if r.suffix.lower() == ".dwg"} if carpeta().is_dir() else set()
    except OSError:
        return set()


def abre(nombre: str) -> str:
    """Abrir una copia, en solo lectura: si se guardara encima se perderia el plano de antes."""
    if nombre not in nombres():
        raise Fallo(f"Esa copia ya no está en {DONDE}. Guardo las {GUARDA} últimas de cada plano.", "COPIA_NADA", 404)
    ruta = carpeta() / nombre
    try:
        os.chmod(ruta, stat.S_IREAD)
        fija = " Es de solo lectura, para que no se pierda: si quieres volver a ella, guárdala con otro nombre."
    except OSError:
        fija = " No la guardes encima: es tu plano de antes."
    pc._lanza(str(ruta), "la copia")
    return "Abierta." + fija


def abre_carpeta() -> str:
    if not carpeta().is_dir():
        raise Fallo("Todavía no hay ninguna copia.", "COPIA_NADA", 404)
    pc._lanza(str(carpeta()), "la carpeta de las copias")
    return "Abierta la carpeta de las copias."


def _borra(ruta: Path) -> None:
    os.chmod(ruta, stat.S_IREAD | stat.S_IWRITE)  # Windows no borra uno de solo lectura
    ruta.unlink()


def quita(nombre: str) -> None:
    """Una de las observadas que ya no hace falta. Las de antes de un cambio se quedan."""
    if (m := ES.fullmatch(nombre)) and m[2] == OBSERVADO:
        try:
            _borra(carpeta() / nombre)
        except OSError:
            pass                                  # ya no esta, o la tiene abierta


def haz(ruta: Path, marca: str = ANTES) -> str:
    """Copiarlo. Da el nombre de la copia; si no se puede, no se cambia el plano."""
    nuevo = None
    try:
        nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", ruta.stem)[:80].strip() or "plano"
        antes = lugar.insiste(lambda: _suma(ruta))
        suyas = _suyas(nombre, marca)
        if suyas and _suma(suyas[0]) == antes:
            return suyas[0].name                  # el archivo no ha cambiado desde la ultima: ya esta
        carpeta().mkdir(parents=True, exist_ok=True)
        base, n = f"{nombre} · {marca} {time.strftime('%Y-%m-%d %H%M%S')}", 1
        destino = carpeta() / f"{base}.dwg"
        while destino.exists():
            n += 1
            destino = carpeta() / f"{base} {n}.dwg"
        nuevo = destino.with_suffix(".nuevo")
        with open(ruta, "rb") as de, open(nuevo, "wb") as a:
            while trozo := de.read(1 << 20):
                a.write(trozo)
            a.flush()
            os.fsync(a.fileno())
        if _suma(nuevo) != antes:
            raise OSError("la copia no ha salido igual")
        lugar.insiste(lambda: os.replace(nuevo, destino))
    except OSError as exc:
        raise Fallo("No he podido hacer una copia del plano antes de cambiarlo, así que no lo he tocado. Mira si queda sitio en el disco.", "PLANO_SIN_COPIA", 507) from exc
    finally:
        if nuevo is not None:
            nuevo.unlink(missing_ok=True)
    for vieja in _suyas(nombre)[GUARDA:] if marca == ANTES else ():
        try:
            if vieja != destino:                  # la que se acaba de hacer, nunca
                _borra(vieja)
        except OSError:
            pass                                  # abierta en AutoCAD
    return destino.name
