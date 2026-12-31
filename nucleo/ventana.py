"""La ventana de LIV: el navegador del sistema en modo aplicacion, con su propio perfil."""
from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

NAVEGADORES = (
    ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
    ("ProgramFiles", "Microsoft/Edge/Application/msedge.exe"),
    ("LOCALAPPDATA", "Microsoft/Edge/Application/msedge.exe"),
    ("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
    ("ProgramFiles(x86)", "Google/Chrome/Application/chrome.exe"),
    ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe"),
)


def navegador() -> Path | None:
    """El primer navegador conocido que exista. Edge viene con Windows 11."""
    for clave, nombre in NAVEGADORES:
        base = os.environ.get(clave)
        if not base:
            continue
        programa = Path(base) / nombre
        try:
            if programa.is_file():
                return programa
        except OSError:
            continue
    return None


# Donde guarda el navegador, en el archivo de ajustes de un perfil, a que direcciones ha
# dejado usar el microfono. La clave de cada una es «direccion,*»; 1 es permitido y 2 bloqueado.
MICROFONO = ("profile", "content_settings", "exceptions", "media_stream_mic")
COPIADO = ("profile", "content_settings", "exceptions", "clipboard")      # leer lo copiado: el «Pegar» de su menu
AVISOS = ("profile", "content_settings", "exceptions", "notifications")  # las notificaciones de Windows
PERMITIDO, BLOQUEADO = 1, 2
_LOCAL = re.compile(r"^http://127\.0\.0\.1:\d+,\*$")


def origen(enlace: str) -> str:
    """La direccion de LIV sin la clave: «http://127.0.0.1:puerto». Vacia si no es la de LIV."""
    try:
        sitio = urllib.parse.urlsplit(str(enlace))
        puerto = sitio.port
    except ValueError:
        return ""
    if sitio.scheme != "http" or sitio.hostname != "127.0.0.1" or not puerto:
        return ""
    return f"http://127.0.0.1:{puerto}"


def concede_microfono(perfil: Path, direccion: str, cual: tuple = MICROFONO) -> str:
    """Deja el microfono (o lo que se diga en `cual`) permitido a la direccion de LIV en el perfil de su ventana.

    Sin esto el navegador lo pregunta, y con un puerto distinto en cada arranque lo
    preguntaba todas las veces. El perfil es solo de esta ventana: no es el navegador de la
    persona. Se permite a esa direccion exacta y a ninguna otra, y se retiran las de otros
    arranques. Si la persona lo bloqueo a mano en la ventana, se respeta.

    Devuelve «puesto», «estaba», «bloqueado» o «» si no se pudo: entonces el navegador
    pregunta, como siempre.
    """
    direccion = origen(direccion)
    if not direccion:
        return ""
    archivo = Path(perfil) / "Default" / "Preferences"
    try:
        dato = json.loads(archivo.read_text(encoding="utf-8")) if archivo.is_file() else {}
    except (OSError, ValueError):
        return ""                                  # ilegible: lo arregla el navegador, no LIV
    if not isinstance(dato, dict):
        return ""
    permisos = dato
    for parte in cual:
        if parte not in permisos:
            permisos[parte] = {}
        permisos = permisos[parte]
        if not isinstance(permisos, dict):
            return ""
    mia = direccion + ",*"
    antes = permisos.get(mia)
    if isinstance(antes, dict) and antes.get("setting") == BLOQUEADO:
        return "bloqueado"
    viejas = [clave for clave in permisos if clave != mia and _LOCAL.match(str(clave))]
    if isinstance(antes, dict) and antes.get("setting") == PERMITIDO and not viejas:
        return "estaba"
    for clave in viejas:
        del permisos[clave]
    permisos[mia] = {**(antes if isinstance(antes, dict) else {}), "setting": PERMITIDO}
    nuevo = archivo.with_name("Preferences.liv")
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        nuevo.write_text(json.dumps(dato, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(nuevo, archivo)                 # entero o nada: nunca medio archivo
    except OSError:
        try:
            nuevo.unlink()
        except OSError:
            pass
        return ""
    return "puesto"


# Como se llama LIV para la barra de tareas: el mismo nombre que llevan sus iconos (instalador/liv.iss).
NOMBRE = "GELA.LIV"
ICONO = Path(__file__).resolve().parent.parent / "LIV.exe"         # solo lo hay si se puso con el instalador


def _ventanas() -> list[int]:
    """Las ventanas de LIV: de Edge o Chrome, y que se llaman «LIV» a secas. Una pestana del navegador lleva algo detras."""
    user32 = ctypes.windll.user32
    firma, halladas = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p), []

    def mira(ventana, _):
        texto, clase = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(ctypes.c_void_p(ventana), texto, 64)
        user32.GetClassNameW(ctypes.c_void_p(ventana), clase, 64)
        if texto.value == "LIV" and clase.value == "Chrome_WidgetWin_1" and user32.IsWindowVisible(ctypes.c_void_p(ventana)):
            halladas.append(ventana)
        return True
    user32.EnumWindows(firma(mira), None)
    return halladas


class _Clave(ctypes.Structure):
    _fields_ = [("grupo", ctypes.c_ubyte * 16), ("cual", ctypes.c_ulong)]


class _Valor(ctypes.Structure):                    # PROPVARIANT con un texto dentro
    _fields_ = [("tipo", ctypes.c_ushort), ("nada", ctypes.c_ushort * 3), ("texto", ctypes.c_wchar_p), ("mas", ctypes.c_void_p)]


# {9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}, el grupo de System.AppUserModel, y {886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}, IPropertyStore.
_GRUPO = bytes.fromhex("55284c9f799f394ba8d0e1d42de1d5f3")
_ALMACEN = bytes.fromhex("eb8e6d88f28c46448d02cdba1dbdcf99")
_ORDEN, _DIBUJO, _LEE, _ES = 2, 3, 4, 5            # RelaunchCommand, RelaunchIconResource, RelaunchDisplayNameResource, ID


def _con_almacen(ventana: int, hace):
    """Abrir las propiedades de una ventana, usarlas y soltarlas. Los numeros son el orden de los metodos de IPropertyStore."""
    almacen = ctypes.c_void_p()
    ctypes.windll.ole32.CoInitialize(None)         # si ya lo estaba, no pasa nada
    pide = ctypes.windll.shell32.SHGetPropertyStoreForWindow
    pide.argtypes, pide.restype = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)], ctypes.c_long
    if pide(ventana, _ALMACEN, ctypes.byref(almacen)) != 0 or not almacen:
        return None
    tabla = ctypes.cast(almacen, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

    def metodo(cual, *tipos):
        f = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *tipos)(tabla[cual])
        return lambda *x: f(almacen, *x)
    try:
        return hace(metodo)
    finally:
        metodo(2)()                                # Release


def _clave(cual: int) -> _Clave:
    return _Clave((ctypes.c_ubyte * 16)(*_GRUPO), cual)


def marca() -> bool:
    """Que la barra de tareas sepa que esa ventana es LIV y no Edge: se junta con su icono, y si se ancla, al pulsarla abre LIV.
    True si ya no hay nada mas que hacer."""
    if os.name != "nt" or not ICONO.is_file():
        return True
    pares = ((_ORDEN, f'"{ICONO}"'), (_LEE, "LIV"), (_DIBUJO, f"{ICONO},0"), (_ES, NOMBRE))     # el nombre, el ultimo: asi lo pide Windows

    def pon(metodo):
        escribe = metodo(6, ctypes.POINTER(_Clave), ctypes.POINTER(_Valor))
        bien = [escribe(ctypes.byref(_clave(cual)), ctypes.byref(_Valor(31, (ctypes.c_ushort * 3)(), texto, None))) == 0 for cual, texto in pares]
        return all(bien)
    try:
        hechas = [_con_almacen(v, pon) for v in _ventanas()]
        return bool(hechas) and all(hechas)
    except (AttributeError, OSError, ValueError):
        return False


def marcada() -> list[str]:
    """El nombre que tiene puesto cada ventana de LIV. Para las comprobaciones."""
    def lee(metodo):
        valor = _Valor()
        metodo(5, ctypes.POINTER(_Clave), ctypes.POINTER(_Valor))(ctypes.byref(_clave(_ES)), ctypes.byref(valor))
        return valor.texto if valor.tipo == 31 else ""
    return [_con_almacen(v, lee) or "" for v in _ventanas()]


def llena() -> bool:
    """La ventana recien abierta, a todo lo que da la pantalla. El navegador no siempre hace caso de `--start-maximized` en una
    ventana de aplicacion, asi que se le pide a Windows. True si ya lo esta: hasta entonces se vuelve a pedir (`Vigia.agranda`), y
    despues no, para que si la persona la encoge se quede como ella diga."""
    if os.name != "nt":
        return True
    try:
        user32, todas = ctypes.windll.user32, _ventanas()
        hecho = bool(todas)
        for v in (ctypes.c_void_p(x) for x in todas):
            if not user32.IsZoomed(v) and not user32.IsIconic(v):
                user32.ShowWindowAsync(v, 3)       # SW_MAXIMIZE, sin quedarse esperando a que conteste
                hecho = False
        return hecho
    except (AttributeError, OSError):
        return True


def llenas() -> list[bool]:
    """Si esta a pantalla completa cada ventana de LIV. Para las comprobaciones."""
    return [bool(ctypes.windll.user32.IsZoomed(ctypes.c_void_p(v))) for v in _ventanas()]


def pregunta(texto: str) -> bool:
    """Un si o no de Windows, para cuando aun no hay ventana de LIV donde preguntar."""
    try:
        return ctypes.windll.user32.MessageBoxW(None, texto, "LIV", 0x4 | 0x30 | 0x10000) == 6       # si/no, aviso, delante
    except (AttributeError, OSError):
        return False


def abre(enlace: str, perfil: Path, medida: str = "1180,860"):
    """Abrir LIV en su ventana, a pantalla completa y con el microfono ya permitido. Devuelve el proceso, o None
    si no hay navegador. `medida` es a la que queda si la persona la encoge."""
    programa = navegador()
    if programa is None:
        return None
    try:
        perfil.mkdir(parents=True, exist_ok=True)
        concede_microfono(perfil, enlace)         # antes de abrir: el navegador lo lee al arrancar
        concede_microfono(perfil, enlace, COPIADO)
        concede_microfono(perfil, enlace, AVISOS)
        return subprocess.Popen(
            [str(programa), "--app=" + enlace, "--user-data-dir=" + str(perfil),
             "--start-maximized", "--window-size=" + medida, "--no-first-run", "--no-default-browser-check",
             "--disable-background-mode",
             # Con la ventana minimizada el navegador duerme los relojes de la
             # pagina: LIV dejaria de oir la tecla y de dar los avisos.
             "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
             "--disable-backgrounding-occluded-windows",
             # Que pueda sonar al llamarla con la tecla, sin haber hecho clic antes.
             "--autoplay-policy=no-user-gesture-required"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return None


class Vigia:
    """La ventana que se abre y no llega a cargar: el navegador se estaba poniendo al dia, o se ha quedado
    a medias. Se cierra y se abre otra vez, una sola; si tampoco, se dice como abrirla a mano."""

    PLAZO = 75.0                                  # un PC lento, la primera vez, puede tardar medio minuto

    def __init__(self, proceso, enlace: str, perfil: Path):
        self.proceso, self.enlace, self.perfil = proceso, enlace, perfil
        self.desde, self.veces = time.monotonic(), 1
        self.pide_grande = 90                     # veces que se le pide: un PC lento, la primera vez, tarda en ensenarla

    def agranda(self) -> None:
        """La ventana, a pantalla completa en cuanto se vea. Una vez conseguido no se insiste."""
        if self.pide_grande > 0:
            self.pide_grande = 0 if llena() else self.pide_grande - 1

    def mira(self) -> str:
        """Lo que hay que decir, o nada. Se llama mientras la ventana no haya respondido."""
        if self.proceso is None or time.monotonic() - self.desde < self.PLAZO:
            return ""
        if self.veces > 1:
            self.proceso = None
            return "La ventana sigue sin responder. Abre esta direccion en tu navegador:\n" + self.enlace
        try:                                      # la de antes, fuera: dos ventanas hablarian a la vez
            self.proceso.kill()
            self.proceso.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.veces, self.desde = 2, time.monotonic()
        self.proceso, self.pide_grande = abre(self.enlace, self.perfil), 90      # la nueva tambien, a pantalla completa
        return "La ventana no ha respondido. La abro otra vez."


def despide(proceso, espera: float = 3.0) -> None:
    """Al reiniciar LIV, la ventana de antes sobra: se le da un momento para cerrarse sola, y si no, se cierra."""
    if proceso is None:
        return
    try:
        proceso.wait(timeout=espera)
    except subprocess.TimeoutExpired:
        try:
            proceso.kill()
            proceso.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
    except OSError:
        pass


def minimiza_consola() -> None:
    """Apartar la consola negra: se queda abierta por si hay que leer un error."""
    try:
        consola = ctypes.windll.kernel32.GetConsoleWindow()
        if consola:
            ctypes.windll.user32.ShowWindow(consola, 6)          # SW_MINIMIZE
    except (AttributeError, OSError):
        pass
