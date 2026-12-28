"""Dejar SketchUp listo para poner algo: que haya un modelo abierto y que el complemento de LIV conteste.

SketchUp no carga los complementos hasta que hay un modelo: en su pantalla de bienvenida no puede contestar. Por eso
aqui no se espera a que la persona elija una plantilla: se copia una de las que trae SketchUp y se abre la copia, que
entra directa. Su clic en «Ponerlo en SketchUp» es lo que pone esto en marcha.

Si ya tiene un modelo abierto, se usa ese. Nunca se cierra nada ni se abre otro al lado de uno suyo que no contesta.
"""
from __future__ import annotations

import csv
import ctypes
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import archivos, pc, programas, sketchup_mcp
from .errores import Fallo

ESPERA = 100                    # segundos: SketchUp tarda en arrancar, y la primera vez del dia mas
CARGANDO = 8                    # uno que ya se ve con su modelo puede estar acabando de cargar
CON_MODELO = re.compile(r" - SketchUp\b", re.I)            # «Sin titulo - SketchUp Pro 2024»; la bienvenida no se llama asi
_UNO = threading.Lock()


# ───── Lo que hay abierto ─────────────────────────────────────

def _procesos() -> set[int]:
    if os.name != "nt":
        return set()
    try:
        dicho = subprocess.run(["tasklist", "/FI", "IMAGENAME eq SketchUp.exe", "/NH", "/FO", "CSV"], capture_output=True,
                               timeout=10, creationflags=pc.SIN_VENTANA).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return set()
    return {int(f[1]) for f in csv.reader(dicho.splitlines()) if len(f) > 1 and f[0].lower() == "sketchup.exe" and f[1].isdigit()}


def _a_la_vista() -> list[tuple[int, str]]:
    """Las ventanas de SketchUp, la de delante primero: proceso y titulo. El titulo no sale de aqui."""
    suyos = _procesos()
    if not suyos:
        return []
    user32, salen = ctypes.WinDLL("user32"), []
    firma = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    user32.EnumWindows.argtypes = [firma, ctypes.c_void_p]

    def una(ventana, _):
        de = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ventana, ctypes.byref(de))
        if de.value in suyos and user32.IsWindowVisible(ventana):
            texto = ctypes.create_unicode_buffer(400)
            user32.GetWindowTextW(ventana, texto, 400)
            salen.append((de.value, texto.value))
        return True
    user32.EnumWindows(firma(una), None)
    return salen


def _listos() -> list[dict]:
    """Los que contestan y tienen un modelo, el de delante primero."""
    hay = [v for v in sketchup_mcp.ventanas(programas._buzon_su()) if v.get("modelo") is not None]
    if len(hay) > 1:
        orden = [p for p, _ in _a_la_vista()]
        hay.sort(key=lambda v: orden.index(v["proceso"]) if v["proceso"] in orden else len(orden))
    return hay


def con_modelo_mudo() -> bool:
    """Si hay un modelo a la vista en SketchUp. Se pregunta cuando ninguno contesta."""
    return any(CON_MODELO.search(t) for _, t in _a_la_vista())


# ───── Que abrir ──────────────────────────────────────────────

def _programa() -> Path | None:
    """El SketchUp de escritorio mas nuevo de los que ya se han abierto alguna vez (ahi esta puesto el complemento)."""
    usados = {c.parents[1].name for c in programas._complemento_su()}
    salen = []
    for var in ("ProgramW6432", "ProgramFiles"):
        base = os.environ.get(var)
        if base:
            for forma in ("SketchUp/SketchUp 20*/SketchUp.exe", "SketchUp/SketchUp 20*/SketchUp/SketchUp.exe"):
                salen += [r for r in Path(base).glob(forma) if any(p.name in usados for p in r.parents)]
    return max(salen, key=lambda r: next(p.name for p in r.parents if p.name in usados)) if salen else None


def _gusta(ruta: Path) -> tuple:
    """La que menos trae y en metrico: las «b» de SketchUp lo son."""
    nombre, idioma = ruta.name.lower(), ruta.parent.parent.name.lower()
    return (not re.match(r"temp\d+b\b", nombre), "simple" not in nombre, not idioma.startswith("es"), not idioma.startswith("en"), nombre)


def _plantilla(programa: Path) -> Path | None:
    hay = [r for r in programa.parent.glob("Resources/*/Templates/*.skp") if r.is_file()]
    return min(hay, key=_gusta) if hay else None


def _en_blanco(plantilla: Path, nombre: str) -> Path:
    """Una copia con el nombre del equipo, en Documentos\\LIV\\SketchUp y nunca encima de otra."""
    base = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nombre).split()).strip(" .")[:80] or "Modelo"
    carpeta = (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "SketchUp"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta, n = carpeta / f"{base}.skp", 1
    while ruta.exists():
        n += 1
        ruta = carpeta / f"{base} ({n}).skp"
    shutil.copyfile(plantilla, ruta)                          # copyfile: sin el «solo lectura» de la de fabrica
    return ruta


def _lanza(programa: Path, archivo: Path) -> None:
    os.startfile(str(programa), "open", f'"{archivo}"', str(programa.parent))       # noqa: S606


# ───── Dejarlo listo ─────────────────────────────────────────

def _espera(segundos: float, vale=lambda v: True) -> dict | None:
    fin = time.monotonic() + segundos
    while True:
        v = next((v for v in _listos() if vale(v)), None)
        if v or time.monotonic() >= fin:
            return v
        time.sleep(0.3)


MUDO = ("Tienes un modelo abierto en SketchUp, pero no me contesta: tiene un cuadro abierto, o se abrió antes de poner al día el "
        "conector. Cierra el cuadro; si sigue igual, guarda tu modelo, cierra SketchUp y vuelve a pulsar, que lo abro yo.")


def prepara(nombre: str, en_el_suyo: bool = False) -> dict:
    """Un SketchUp con modelo que contesta: {proceso, modelo, nuevo}. Con `en_el_suyo` no vale uno en blanco."""
    with _UNO:
        v = _espera(0)
        if v is None and con_modelo_mudo():
            v = _espera(CARGANDO)
            if v is None:
                raise Fallo(MUDO, "PROGRAMA_CERRADO", 409)
        if v:
            return {"proceso": v["proceso"], "modelo": v.get("modelo") or "", "nuevo": False}
        if en_el_suyo:
            raise Fallo("Esto cambia un equipo que ya está en un modelo tuyo: ábrelo en SketchUp y vuelve a pulsar.", "PROGRAMA_CERRADO", 409)
        programas._pon_complemento_su(programas._de_sketchup())
        programa = _programa()
        plantilla = _plantilla(programa) if programa else None
        if plantilla is None:
            raise Fallo("No encuentro cómo abrir SketchUp yo sola en este PC. Ábrelo con cualquier plantilla y vuelve a pulsar.", "PROGRAMA_CERRADO", 409)
        try:
            archivo = _en_blanco(plantilla, nombre)
            _lanza(programa, archivo)
        except OSError as exc:
            raise Fallo("Windows no me ha dejado abrir SketchUp. Ábrelo con cualquier plantilla y vuelve a pulsar.", "PROGRAMA_CERRADO", 409) from exc
        suyo = str(archivo).replace("\\", "/").lower()
        v = _espera(ESPERA, lambda v: str(v.get("ruta") or "").replace("\\", "/").lower() == suyo)
        if v:
            return {"proceso": v["proceso"], "modelo": archivo.stem, "nuevo": True}
        if con_modelo_mudo():
            raise Fallo("He abierto SketchUp, pero no carga el conector de LIV. En SketchUp, en «Extensiones», abre el administrador de extensiones "
                        "y comprueba que «LIV» está activada; luego vuelve a pulsar.", "PROGRAMA_CERRADO", 409)
        raise Fallo("He abierto SketchUp, pero aún no está listo: puede estar pidiéndote la cuenta o tener un aviso abierto. "
                    "Cuando veas el modelo, vuelve a pulsar.", "PROGRAMA_CERRADO", 409)
