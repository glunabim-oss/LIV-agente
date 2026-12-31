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

from . import almacen, archivos, lote, lugar, pc, por_acabar
from .errores import Fallo

ENTRAN = ("MEMORIA", "APRENDIDO", "AVISOS", "AJUSTES", "GASTO", "DIARIO", "RUTINAS", "CORREO", "FIRMA", "FIRMAS", "AGENDA", "TAREAS", "CONTACTOS",
          "PROYECTOS", "VINCULOS", "EMPRESAS", "MEMBRETES", "FORMATOS", "CUENTAS", "BOLETAS", "REUNIONES", "ACUERDOS", "POR_ACABAR", "ENTREGADO", "PAGADO", "REVISIONES", "PERSONALIDAD", "MONDAY", "MONDAY_GUIA", "MONDAY_AGENTES", "MONDAY_PROYECTOS",
          "MONDAY_SISTEMA", "MONDAY_ENSAYO", "MONDAY_ESTADO", "ACTOS", "TABLERO", "COBROS", "PEDIDOS", "OPERACIONES", "TRABAJOS")
NO_ENTRAN = {"CORREOS": "llevan su contraseña: se vuelven a poner", "MANDADAS": "son las imagenes de tus chats, y pesan", "ENSAYO": "copias de un plano para ensayar", "CLAVE": "es una clave", "CLAVE_VOZ": "es una clave", "CONEXIONES": "lleva las llaves de los programas",
             "BIMCOLLAB": "es un permiso de entrada", "MCP": "puede llevar claves escritas a mano",
             "INICIATIVA": "solo dice que se ha contado ya", "COBROS_HOJAS": "siguen en el correo", "PAGADO_PAPELES": "estan subidos a Monday",
             "REVISAR": "es de lo que pasó en este PC", "A_MEDIAS": "solo vale hasta que acaba", "COLA": "solo vale hasta que empieza",
             "TURNOS": "solo sirve para buscar averias", "AVERIAS": "es de lo que pasó en este PC", "ENCARGOS": "solo vale hasta que se cuentan", "RECADOS": "solo vale hasta que se cuenta", "LLEGADO": "solo dice hasta que correo se ha avisado", "PROGRAMAS": "se vuelven a instalar", "PAQUETES": "se vuelven a bajar",
             "CAPTURAS": "son de usar y tirar", "PAPELES": "son sitios de este PC", "COTEJOS": "son de documentos de este PC", "BOLETAS_PRUEBA": "son boletas de mentira", "PAPEL": "se vuelven a hacer", "OBSERVADO": "es de copias que están en este PC", "PLANOS_VISTOS": "son dibujos de cambios ya hechos: lo que cuenta es el historial", "VENTANA": "es del navegador",
             "ENLACE": "lleva la llave de tu servidor", "APARATOS": "es de quien puede entrar en ese servidor", "GEMELA": "se rehace al hablar con el servidor", "JUNTANDO": "es de un momento", "JUNTA_DE": "es de un momento", "PARA_PC": "uno de otro día se haría dos veces", "PARA_PC_FOTOS": "solo valen hasta que el PC lo empieza", "APP_FIRMA": "es la firma de ese servidor", "EMPUJA": "lleva la llave con que firma ese servidor",
             "DANADOS": "son los archivos rotos", "PESTILLO": "es el PIN de este PC"}
CARPETAS = {"HABILIDADES": ("*",), "SALA": ("*.txt",), "CHATS": ("*.jsonl",), "INFORMES": ("*.json",), "MAQUETAS": ("m_*.json",), "FORMATOS_HOJAS": ("f_*.*",), "BOLETAS_DOCS": ("d_*.*",)}       # de las reuniones, lo escrito y no el audio
FIRMA_FOTO = re.compile(r"firma\.(png|jpe?g|gif|webp)")
SECRETOS = {"CORREO": ("secreto",)}                          # campos que se quitan antes de guardar
DEL_MOMENTO = ("POR_ACABAR",)                                # va en la copia entera, con lo de ese dia; suelto y en otro dia, repetiria algo viejo
GUARDA = 14                                                  # copias que se conservan de cada PC
PESA = 200_000_000
CERROJO = threading.Lock()
_MIRADO = [0.0]
_MAL = [""]


def carpeta() -> Path:
    return (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "Copias"


def _este_pc() -> str:
    return re.sub(r"[^\w-]", "", platform.node())[:30] or "PC"


def _dentro() -> tuple[dict[str, bytes], dict[str, tuple]]:
    """Lo que se guarda, leido de una vez para que sea todo del mismo momento. Un archivo que esta pero no se
    deja leer detiene la copia: mejor ninguna que una a medias. De uno roto va lo ultimo bueno que haya en las copias,
    con su fecha: asi la de hoy nunca pisa lo unico que servia para recuperarlo."""
    out: dict[str, bytes] = {}
    fechas: dict[str, tuple] = {}
    with lugar._ESCRIBE:
        for nombre in ENTRAN:
            ruta: Path = getattr(lugar, nombre)
            if not lugar.existe(ruta):
                continue
            crudo = almacen.entera() if nombre == "OPERACIONES" else lugar.crudo(ruta)
            if crudo is None:
                continue
            if nombre in SECRETOS:
                dato = json.loads(crudo)
                crudo = json.dumps({k: v for k, v in dato.items() if k not in SECRETOS[nombre]}, ensure_ascii=False).encode()
            elif ruta.suffix == ".json":
                try:
                    lugar.entiende(nombre, crudo)
                except ValueError:
                    buena = _buena(nombre)
                    if buena is None:
                        continue
                    crudo, fechas[ruta.name] = buena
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
    return out, fechas


def _escribe(nombre: str) -> Path:
    datos, fechas = _dentro()
    if not datos:
        raise Fallo("Todavía no hay nada que copiar.", "COPIA_NADA", 409)
    destino = carpeta() / nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    nuevo = destino.with_suffix(".nuevo")
    with zipfile.ZipFile(nuevo, "w", zipfile.ZIP_DEFLATED) as z:
        for que, crudo in datos.items():
            z.writestr(zipfile.ZipInfo(que, fechas[que]) if que in fechas else que, crudo, zipfile.ZIP_DEFLATED)
    lugar.insiste(lambda: os.replace(nuevo, destino))
    return destino


def haz() -> Path:
    """La copia de hoy. Si ya habia una de hoy, la nueva ocupa su sitio. Con un cambio de varios archivos sin reparar (nucleo/lote.py) lo
    dice su nombre, y no ocupa el de una buena."""
    with CERROJO:
        try:
            hecha = _escribe(f"LIV {_este_pc()} {dt.date.today().isoformat()}{' (con un cambio a medias)' if lote.a_reparar() is not None else ''}.zip")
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


# ───── Un solo archivo que ha aparecido roto ──────────────────────

def _buena(nombre: str) -> tuple[bytes, tuple] | None:
    """Lo ultimo bueno de ese archivo en las copias de ESTE PC, y de cuando es."""
    if nombre in DEL_MOMENTO:
        return None
    suyo = getattr(lugar, nombre).name
    for ruta in [r for r in _todas() if r.name.startswith(f"LIV {_este_pc()} ")]:
        try:
            with zipfile.ZipFile(ruta) as z:
                crudo = z.read(suyo)
                lugar.entiende(nombre, crudo)
                return crudo, z.getinfo(suyo).date_time
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            continue                              # esa no lo trae, o no vale: la anterior
    return None


def _a_medias(aparte: str) -> list[str]:
    """Lo que se puede leer aun de lo que estaba a medias, por su nombre."""
    try:
        son = dict.fromkeys(por_acabar.cuales((lugar.DANADOS / aparte).read_bytes())) if aparte else {}
    except OSError:
        return []
    out = []
    for clase, n in son:
        de, titulo, que = (lugar.REUNIONES, "titulo", "La reunión") if clase.startswith("reunion") else (lugar.PROYECTOS, "nombre", "El proyecto")
        hay = lugar.lee(de, {}).get("reuniones" if que == "La reunión" else "proyectos")
        uno = next((x for x in hay if isinstance(x, dict) and x.get("id") == n), None) if isinstance(hay, list) else None
        hacia = {"reunion_muda": "pasarla a otro proyecto, con sus tareas", "reunion_aprueba": "aprobar lo suyo y pasarlo a tus tareas", "reunion_anota": "dejar sus acuerdos en la bitácora",
                 "proyecto_nombre": "cambiarle el nombre, también en sus tareas"}.get(clase, "un cambio")
        out.append(f"{que} {'«' + str(uno.get(titulo) or '')[:80] + '»' if uno else 'n.º ' + str(n)}: {hacia}.")
    return out[:6]


def danados() -> list[dict]:
    """Lo roto que espera a la persona, y si hay copia de donde recuperarlo."""
    out = []
    for d in lugar.danados():
        buena = None if d["nombre"] in SECRETOS or d["nombre"] not in ENTRAN else _buena(d["nombre"])
        out.append({**d, "copia": int(dt.datetime(*buena[1]).timestamp()) if buena else 0, **({"medias": _a_medias(d["aparte"])} if d["nombre"] in DEL_MOMENTO else {})})
    return out


def _roto(nombre) -> dict:
    uno = next((d for d in lugar.danados() if d["nombre"] == nombre), None)
    if uno is None:
        raise Fallo("Eso ya está resuelto.", "DANADO_NADA", 404)
    return uno


def recupera_uno(nombre) -> None:
    """Poner lo ultimo bueno de un archivo roto, y solo de ese. El original sigue apartado."""
    d = _roto(nombre)
    with lugar._ESCRIBE:
        buena = None if d["nombre"] in SECRETOS or d["nombre"] not in ENTRAN else _buena(d["nombre"])
        if buena is None:
            raise Fallo("No tengo ninguna copia buena de eso.", "DANADO_SIN_COPIA", 404)
        _a_salvo(d)
        try:
            lugar.pon(getattr(lugar, d["nombre"]), buena[0])
        except OSError as exc:
            raise Fallo("No he podido recuperarlo: el disco no deja escribir. No se ha perdido nada; vuelve a probar.", "DANADO_DISCO", 500) from exc
        lugar.resuelto(d["nombre"])


def de_cero(nombre) -> None:
    """La persona prefiere empezar ese archivo de nuevo. El original se queda apartado, por si acaso."""
    d = _roto(nombre)
    with lugar._ESCRIBE:
        if d["espera"]:
            _a_salvo(d)
            try:
                lugar.insiste(lambda: getattr(lugar, d["nombre"]).unlink(missing_ok=True))
            except OSError as exc:
                raise Fallo("No he podido empezar de cero: otro programa tiene ese archivo. Vuelve a probar.", "DANADO_DISCO", 500) from exc
        lugar.resuelto(d["nombre"])


def _a_salvo(d: dict) -> None:
    """Antes de quitar un original roto, que haya otro igual guardado aparte."""
    ruta = getattr(lugar, d["nombre"])
    if not d["espera"] or not ruta.is_file():
        return
    try:
        if d["aparte"] and (lugar.DANADOS / d["aparte"]).read_bytes() == ruta.read_bytes():
            return
    except OSError:
        pass
    raise Fallo("No he podido guardar aparte el original, así que no lo toco. Mira si queda sitio en el disco y vuelve a abrir LIV.", "DANADO_DISCO", 500)


# ───── Una copia entera ──────────────────────────────────────────

def pide_recuperar(nombre) -> None:
    """Dejar elegida una copia. Se pone al arrancar, antes de cargar nada."""
    from . import actualiza
    ruta = next((r for r in _todas() if r.name == str(nombre or "")), None)
    if ruta is None:
        raise Fallo("Esa copia ya no está.", "COPIA_FALTA", 404)
    if not actualiza.se_puede():
        raise Fallo("Para recuperar una copia, abre LIV con su icono o con INICIAR_LIV.cmd.", "COPIA_INICIA", 409)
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
        lugar.revisa()                             # si lo de ahora esta roto, el original se aparta antes de cambiarlo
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
            if nombre == lugar.OPERACIONES.name:
                try:
                    almacen.pon(crudo)
                except (ValueError, OSError):
                    pass                           # el historial roto no impide recuperar lo demas: se queda el que hay
                continue
            lugar.pon(lugar.AGENTE / nombre, crudo)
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
            "danados": danados(), "copias": [{"nombre": r.name, "cuando": int(r.stat().st_mtime)} for r in todas]}
