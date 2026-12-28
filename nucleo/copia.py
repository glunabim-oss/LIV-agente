"""La copia de seguridad de lo que LIV sabe: una al dia, sola, en Documentos\\LIV\\Copias.

Lleva la agenda, las tareas, los contactos, los proyectos, las actas, lo hablado y los ajustes. NO lleva ninguna
clave ni contrasena, ni el audio de las reuniones, ni lo que se puede volver a bajar. Que entra y que no esta
escrito aqui abajo, archivo por archivo, y una prueba vigila que no quede ninguno sin decidir.

Recuperar una copia se hace al arrancar, antes de cargar nada, y guardando antes lo que habia.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import platform
import re
import threading
import time
import zipfile
from pathlib import Path

from . import archivos, lugar, pc
from .errores import Fallo

ENTRAN = ("MEMORIA", "AVISOS", "AJUSTES", "GASTO", "DIARIO", "RUTINAS", "CORREO", "FIRMA", "AGENDA", "TAREAS", "CONTACTOS",
          "PROYECTOS", "REUNIONES", "REVISIONES", "PERSONALIDAD", "MONDAY", "MONDAY_GUIA", "MONDAY_AGENTES", "MONDAY_PROYECTOS",
          "MONDAY_SISTEMA", "MONDAY_ESTADO", "ACTOS", "TABLERO", "COBROS", "PEDIDOS")
NO_ENTRAN = {"CLAVE": "es una clave", "CLAVE_VOZ": "es una clave", "CONEXIONES": "lleva las llaves de los programas",
             "BIMCOLLAB": "es un permiso de entrada", "MCP": "puede llevar claves escritas a mano",
             "INICIATIVA": "solo dice que se ha contado ya", "COBROS_HOJAS": "siguen en el correo",
             "TURNOS": "solo sirve para buscar averias", "PROGRAMAS": "se vuelven a instalar", "PAQUETES": "se vuelven a bajar",
             "CAPTURAS": "son de usar y tirar", "VENTANA": "es del navegador"}
CARPETAS = {"HABILIDADES": ("*",), "SALA": ("*.txt",)}       # de las reuniones, lo escrito y no el audio
FIRMA_FOTO = re.compile(r"firma\.(png|jpe?g|gif|webp)")
SECRETOS = {"CORREO": ("secreto",)}                          # campos que se quitan antes de guardar
GUARDA = 14                                                  # copias que se conservan de cada PC
PESA = 200_000_000
CERROJO = threading.Lock()
_MIRADO = [0.0]
_MAL = [""]


def carpeta() -> Path:
    return (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "Copias"


def _este_pc() -> str:
    return re.sub(r"[^\w-]", "", platform.node())[:30] or "PC"


def _dentro() -> dict[str, bytes]:
    """Lo que se guarda, leido de una vez para que sea todo del mismo momento. Un archivo que esta pero no se
    deja leer detiene la copia: mejor ninguna que una a medias."""
    out: dict[str, bytes] = {}
    with lugar._ESCRIBE:
        for nombre in ENTRAN:
            ruta: Path = getattr(lugar, nombre)
            if not ruta.is_file():
                continue
            crudo = lugar.insiste(ruta.read_bytes)
            if nombre in SECRETOS:
                dato = json.loads(crudo)
                crudo = json.dumps({k: v for k, v in dato.items() if k not in SECRETOS[nombre]}, ensure_ascii=False).encode()
            out[ruta.name] = crudo
        for ruta in sorted(lugar.AGENTE.glob("firma.*")):
            if FIRMA_FOTO.fullmatch(ruta.name):
                out[ruta.name] = lugar.insiste(ruta.read_bytes)
        for nombre, cuales in CARPETAS.items():
            raiz: Path = getattr(lugar, nombre)
            for cual in cuales:
                for ruta in sorted(raiz.rglob(cual)) if raiz.is_dir() else ():
                    if ruta.is_file() and not ruta.is_symlink():
                        out[f"{raiz.name}/{ruta.relative_to(raiz).as_posix()}"] = lugar.insiste(ruta.read_bytes)
    return out


def _escribe(nombre: str) -> Path:
    datos = _dentro()
    if not datos:
        raise Fallo("Todavía no hay nada que copiar.", "COPIA_NADA", 409)
    destino = carpeta() / nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    nuevo = destino.with_suffix(".nuevo")
    with zipfile.ZipFile(nuevo, "w", zipfile.ZIP_DEFLATED) as z:
        for que, crudo in datos.items():
            z.writestr(que, crudo)
    lugar.insiste(lambda: os.replace(nuevo, destino))
    return destino


def haz() -> Path:
    """La copia de hoy. Si ya habia una de hoy, la nueva ocupa su sitio."""
    with CERROJO:
        try:
            hecha = _escribe(f"LIV {_este_pc()} {dt.date.today().isoformat()}.zip")
        except (OSError, ValueError) as exc:
            _MAL[0] = "No he podido guardar la copia de seguridad en " + str(carpeta()) + "."
            raise Fallo(_MAL[0], "COPIA_NO", 500) from exc
        _MAL[0] = ""
        for vieja in _mias()[GUARDA:]:
            try:
                vieja.unlink()
            except OSError:
                pass
        return hecha


def _mias() -> list[Path]:
    """Las diarias de este PC, la mas nueva primero. Las de otro PC que comparta la carpeta no se tocan."""
    suya = re.compile(re.escape(f"LIV {_este_pc()} ") + r"\d{4}-\d\d-\d\d\.zip")
    try:
        return sorted((r for r in carpeta().iterdir() if suya.fullmatch(r.name)), key=lambda r: r.name, reverse=True)
    except OSError:
        return []


def con_el_pulso() -> None:
    """Una al dia, aparte."""
    if _MIRADO[0] and time.monotonic() - _MIRADO[0] < 900:
        return
    _MIRADO[0] = time.monotonic()
    if lugar.AGENDA.is_file() or lugar.AJUSTES.is_file():
        if not (carpeta() / f"LIV {_este_pc()} {dt.date.today().isoformat()}.zip").is_file():
            threading.Thread(target=_callada, daemon=True, name="liv-copia").start()


def _callada() -> None:
    try:
        haz()
    except Fallo:
        pass                                       # queda dicho en el panel


# ───── Recuperar ─────────────────────────────────────────────────────────

def _todas() -> list[Path]:
    try:
        return sorted((r for r in carpeta().glob("LIV *.zip") if r.is_file()), key=lambda r: r.stat().st_mtime, reverse=True)[:60]
    except OSError:
        return []


def _vale(ruta: Path) -> dict[str, bytes]:
    """Lo que trae una copia, solo si es una copia de LIV entera. Lo que no se guarda tampoco se recupera."""
    nombres = {getattr(lugar, n).name for n in ENTRAN}
    out = {}
    with zipfile.ZipFile(ruta) as z:
        if sum(i.file_size for i in z.infolist()) > PESA:
            raise ValueError("pesa demasiado")
        for i in z.infolist():
            partes = i.filename.split("/")
            suelto = len(partes) == 1 and (i.filename in nombres or FIRMA_FOTO.fullmatch(i.filename))
            en_carpeta = len(partes) > 1 and partes[0] in {getattr(lugar, n).name for n in CARPETAS} \
                and not any(p in ("", ".", "..") or re.search(r'[\\:]', p) for p in partes)
            if not (suelto or en_carpeta):
                raise ValueError("no es una copia de LIV")
            crudo = z.read(i)
            if suelto and i.filename.endswith(".json"):
                json.loads(crudo)
            out[i.filename] = crudo
    if not out:
        raise ValueError("vacia")
    return out


def pide_recuperar(nombre) -> None:
    """Dejar elegida una copia. Se pone al arrancar, antes de cargar nada."""
    from . import actualiza
    ruta = next((r for r in _todas() if r.name == str(nombre or "")), None)
    if ruta is None:
        raise Fallo("Esa copia ya no está.", "COPIA_FALTA", 404)
    if not actualiza.se_puede():
        raise Fallo("Para recuperar una copia, abre LIV con INICIAR_LIV.cmd.", "COPIA_INICIA", 409)
    actualiza._libre()
    try:
        archivos.baja(ruta)
        _vale(ruta)
        pendiente = lugar.AGENTE / "recupera.zip"
        pendiente.write_bytes(ruta.read_bytes())
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise Fallo("Esa copia está dañada. Prueba con otra.", "COPIA_ROTA", 409) from exc


def pon_pendiente() -> str:
    """Al arrancar: si se eligio recuperar una copia, se guarda lo que hay y se pone la elegida. Lo que decir."""
    pendiente = lugar.AGENTE / "recupera.zip"
    if not pendiente.is_file():
        return ""
    try:
        datos = _vale(pendiente)
        # Primero, a salvo lo que hay: si se eligio mal, se vuelve.
        with CERROJO:
            try:
                _escribe(f"LIV {_este_pc()} antes de recuperar {time.strftime('%Y-%m-%d %H%M%S')}.zip")
            except Fallo:
                pass                               # un PC nuevo: no habia nada que guardar
        ahora = lugar.lee(lugar.CORREO, {})
        for nombre, crudo in datos.items():
            if nombre == lugar.CORREO.name:
                # La contrasena no va en la copia: si la cuenta es la misma, se conserva la que hay.
                dato = json.loads(crudo)
                if not isinstance(ahora, dict) or ahora.get("direccion") != dato.get("direccion") or not ahora.get("secreto"):
                    continue                       # sin contrasena no hay cuenta: la persona la pone otra vez
                crudo = json.dumps({**dato, "secreto": ahora["secreto"]}, ensure_ascii=False).encode()
            ruta = lugar.AGENTE / nombre
            ruta.parent.mkdir(parents=True, exist_ok=True)
            nuevo = ruta.with_name(ruta.name + ".nuevo")
            nuevo.write_bytes(crudo)
            lugar.insiste(lambda n=nuevo, r=ruta: os.replace(n, r))
        return "He recuperado la copia. Lo que había antes está guardado en Documentos, en LIV, Copias."
    except (OSError, ValueError, zipfile.BadZipFile):
        return "No he podido recuperar la copia. Lo que tenías sigue aquí; prueba con otra copia."
    finally:
        try:
            pendiente.unlink()
        except OSError:
            pass


def _en_nube(ruta: Path) -> bool:
    return any(n == ruta or n in ruta.parents for n in pc.nubes())


def estado() -> dict:
    todas = _todas()
    return {"carpeta": str(carpeta()), "en_nube": _en_nube(carpeta()), "mal": _MAL[0],
            "ultima": int(_mias()[0].stat().st_mtime) if _mias() else 0,
            "copias": [{"nombre": r.name, "cuando": int(r.stat().st_mtime)} for r in todas]}
