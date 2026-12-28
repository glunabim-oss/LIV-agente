"""La pantalla, el raton y el teclado de este PC: lo que hace falta para manejar un programa cualquiera.

Son llamadas a Windows, sin dependencias. Aqui no se decide nada: que se puede tocar y cuando se para lo
dice nucleo/manejo.py. Todas las medidas de fuera son puntos de la FOTO que se ensena; aqui se pasan a los
de la pantalla, que puede ser mas grande.
"""
from __future__ import annotations

import ctypes
import os
import struct
import sys
import threading
import time
import zlib

from .errores import Fallo

WINDOWS = sys.platform == "win32"
LADO_ANCHO, LADO_ALTO = 1920, 1080      # con muchas fotos en la conversacion, la API no las admite mayores
PESA = 1_600_000                        # bytes: una foto mas pesada se guarda con menos colores
RATO = 0.35                             # segundos para que el programa reaccione a un clic
ESTORBO = 24                            # puntos: si el raton no esta donde lo dejo LIV, lo ha movido la persona

# Las teclas por el nombre que les da Claude (los de X11), con lo que se le puede escapar.
TECLAS = {
    "return": 0x0D, "enter": 0x0D, "kp_enter": 0x0D, "tab": 0x09, "escape": 0x1B, "esc": 0x1B, "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "space": 0x20, "home": 0x24, "end": 0x23, "page_up": 0x21,
    "pageup": 0x21, "prior": 0x21, "page_down": 0x22, "pagedown": 0x22, "next": 0x22, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28, "menu": 0x5D, "print": 0x2C, "caps_lock": 0x14, "plus": 0xBB, "minus": 0xBD,
    "equal": 0xBB, "comma": 0xBC, "period": 0xBE,
    "ctrl": 0x11, "control": 0x11, "control_l": 0x11, "control_r": 0x11, "alt": 0x12, "alt_l": 0x12, "alt_r": 0x12,
    "shift": 0x10, "shift_l": 0x10, "shift_r": 0x10, "super": 0x5B, "super_l": 0x5B, "win": 0x5B, "meta": 0x5B, "cmd": 0x5B,
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
    **{f"kp_{n}": 0x60 + n for n in range(10)},
}
MODIFICADORES = (0x11, 0x12, 0x10, 0x5B)
_LARGAS = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x5D}    # las del bloque aparte


def png(ancho: int, alto: int, bgra: bytes) -> bytes:
    """Una foto en PNG, desde los puntos como los da Windows (azul, verde, rojo y nada, de arriba abajo)."""
    if len(bgra) != ancho * alto * 4:
        raise ValueError("la foto no mide lo que dice")
    rgb = bytearray(ancho * alto * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]

    def trozo(clase, dato):
        return struct.pack(">I", len(dato)) + clase + dato + struct.pack(">I", zlib.crc32(clase + dato))

    def entera(puntos):
        paso = ancho * 3
        filas = b"".join(b"\0" + puntos[i:i + paso] for i in range(0, len(puntos), paso))
        return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
                + trozo(b"IDAT", zlib.compress(filas, 4)) + trozo(b"IEND", b""))
    sale = entera(bytes(rgb))
    if len(sale) > PESA:                           # una foto o un video de fondo: con menos colores se lee igual
        sale = entera(bytes(rgb).translate(bytes(min(255, (v & 0xE0) + 16) for v in range(256))))
    return sale


def cabe(ancho: int, alto: int, tope=(LADO_ANCHO, LADO_ALTO)) -> tuple[int, int]:
    """Lo que mide la foto de una pantalla: lo mismo, o menos si no cabe, sin deformarla."""
    k = min(1.0, tope[0] / max(1, ancho), tope[1] / max(1, alto))
    return max(1, round(ancho * k)), max(1, round(alto * k))


def combinacion(texto: str, suelta=None) -> list[int]:
    """«ctrl+shift+s» en codigos de tecla. `suelta` dice el de una letra segun el teclado puesto."""
    crudo = str(texto or "").strip()
    partes = ["+"] if crudo == "+" else [p for p in crudo.replace("++", "+plus").split("+") if p]
    codigos = []
    for parte in partes:
        clave = parte.strip().lower()
        if clave in TECLAS:
            codigos.append(TECLAS[clave])
        elif len(clave) == 1:
            codigos.extend(suelta(clave) if suelta else [ord(clave.upper())])
        else:
            raise Fallo(f"No conozco la tecla «{parte[:20]}».", "MESA_TECLA", 400)
    if not codigos:
        raise Fallo("No dice qué tecla.", "MESA_TECLA", 400)
    vistos = []
    for c in codigos:
        if c not in vistos:
            vistos.append(c)
    return vistos


if WINDOWS:
    from ctypes import wintypes as w

    class _Raton(ctypes.Structure):
        _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("dato", w.DWORD), ("que", w.DWORD), ("t", w.DWORD), ("mas", ctypes.c_size_t)]

    class _Tecla(ctypes.Structure):
        _fields_ = [("vk", w.WORD), ("letra", w.WORD), ("que", w.DWORD), ("t", w.DWORD), ("mas", ctypes.c_size_t)]

    class _Uno(ctypes.Union):
        _fields_ = [("raton", _Raton), ("tecla", _Tecla)]

    class _Entra(ctypes.Structure):
        _fields_ = [("clase", w.DWORD), ("u", _Uno)]

    class _Monitor(ctypes.Structure):
        _fields_ = [("mide", w.DWORD), ("todo", w.RECT), ("util", w.RECT), ("que", w.DWORD)]

    class _Mapa(ctypes.Structure):
        _fields_ = [("mide", w.DWORD), ("ancho", w.LONG), ("alto", w.LONG), ("planos", w.WORD), ("bits", w.WORD),
                    ("comprime", w.DWORD), ("pesa", w.DWORD), ("x", w.LONG), ("y", w.LONG), ("usa", w.DWORD), ("importa", w.DWORD)]

    _PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class _Clase(ctypes.Structure):
        _fields_ = [("estilo", w.UINT), ("proc", _PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", w.HINSTANCE),
                    ("icono", w.HICON), ("cursor", w.HANDLE), ("fondo", w.HBRUSH), ("menu", w.LPCWSTR), ("nombre", w.LPCWSTR)]

    class _Pinta(ctypes.Structure):
        _fields_ = [("dc", w.HDC), ("borra", w.BOOL), ("r", w.RECT), ("c", w.BOOL), ("d", w.BOOL), ("e", ctypes.c_byte * 32)]

    _VENTANA = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    _PANTALLA = ctypes.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)

    def _firma(dll, nombre, vuelve, *pide):
        f = getattr(dll, nombre)
        f.restype, f.argtypes = vuelve, list(pide)
        return f

    _u, _g, _k, _a = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "gdi32", "kernel32", "advapi32"))
    P = ctypes.POINTER
    for dll, cosas in ((_u, {
        "GetDC": (w.HDC, w.HWND), "ReleaseDC": (ctypes.c_int, w.HWND, w.HDC), "SetCursorPos": (w.BOOL, ctypes.c_int, ctypes.c_int),
        "GetCursorPos": (w.BOOL, P(w.POINT)), "SendInput": (w.UINT, w.UINT, P(_Entra), ctypes.c_int),
        "GetForegroundWindow": (w.HWND,), "EnumDisplayMonitors": (w.BOOL, w.HDC, P(w.RECT), _PANTALLA, w.LPARAM), "IsZoomed": (w.BOOL, w.HWND),
        "GetWindowRect": (w.BOOL, w.HWND, P(w.RECT)), "SetWindowPos": (w.BOOL, w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT),
        "WindowFromPoint": (w.HWND, w.POINT), "GetAncestor": (w.HWND, w.HWND, w.UINT),
        "GetWindowTextW": (ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int), "GetClassNameW": (ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int),
        "GetWindowThreadProcessId": (w.DWORD, w.HWND, P(w.DWORD)), "MonitorFromWindow": (w.HANDLE, w.HWND, w.DWORD),
        "GetMonitorInfoW": (w.BOOL, w.HANDLE, P(_Monitor)), "GetAsyncKeyState": (w.SHORT, ctypes.c_int),
        "VkKeyScanW": (w.SHORT, w.WCHAR), "MapVirtualKeyW": (w.UINT, w.UINT, w.UINT), "ShowWindow": (w.BOOL, w.HWND, ctypes.c_int),
        "SetForegroundWindow": (w.BOOL, w.HWND), "IsWindowVisible": (w.BOOL, w.HWND), "IsIconic": (w.BOOL, w.HWND),
        "GetWindow": (w.HWND, w.HWND, w.UINT), "EnumWindows": (w.BOOL, _VENTANA, w.LPARAM), "GetSystemMetrics": (ctypes.c_int, ctypes.c_int),
        "DefWindowProcW": (ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM), "RegisterClassW": (w.ATOM, P(_Clase)),
        "CreateWindowExW": (w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                            w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID),
        "GetMessageW": (w.BOOL, P(w.MSG), w.HWND, w.UINT, w.UINT), "DispatchMessageW": (ctypes.c_ssize_t, P(w.MSG)),
        "PostMessageW": (w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM), "DestroyWindow": (w.BOOL, w.HWND), "PostQuitMessage": (None, ctypes.c_int),
        "BeginPaint": (w.HDC, w.HWND, P(_Pinta)), "EndPaint": (w.BOOL, w.HWND, P(_Pinta)), "FillRect": (ctypes.c_int, w.HDC, P(w.RECT), w.HBRUSH),
        "DrawTextW": (ctypes.c_int, w.HDC, w.LPCWSTR, ctypes.c_int, P(w.RECT), w.UINT), "GetClientRect": (w.BOOL, w.HWND, P(w.RECT)),
        "SetWindowRgn": (ctypes.c_int, w.HWND, w.HANDLE, w.BOOL),
        "SetLayeredWindowAttributes": (w.BOOL, w.HWND, w.COLORREF, ctypes.c_ubyte, w.DWORD),
    }), (_g, {
        "CreateCompatibleDC": (w.HDC, w.HDC), "CreateCompatibleBitmap": (w.HBITMAP, w.HDC, ctypes.c_int, ctypes.c_int),
        "SelectObject": (w.HGDIOBJ, w.HDC, w.HGDIOBJ), "DeleteObject": (w.BOOL, w.HGDIOBJ), "DeleteDC": (w.BOOL, w.HDC),
        "SetStretchBltMode": (ctypes.c_int, w.HDC, ctypes.c_int),
        "StretchBlt": (w.BOOL, w.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HDC, ctypes.c_int, ctypes.c_int,
                       ctypes.c_int, ctypes.c_int, w.DWORD),
        "GetDIBits": (ctypes.c_int, w.HDC, w.HBITMAP, w.UINT, w.UINT, w.LPVOID, P(_Mapa), w.UINT),
        "CreateSolidBrush": (w.HBRUSH, w.COLORREF), "SetTextColor": (w.COLORREF, w.HDC, w.COLORREF), "SetBkMode": (ctypes.c_int, w.HDC, ctypes.c_int),
        "CreateFontW": (w.HFONT, *([ctypes.c_int] * 5), *([w.DWORD] * 8), w.LPCWSTR),
        "CreateRoundRectRgn": (w.HANDLE, *([ctypes.c_int] * 6)),
    }), (_k, {
        "OpenProcess": (w.HANDLE, w.DWORD, w.BOOL, w.DWORD), "CloseHandle": (w.BOOL, w.HANDLE), "GetModuleHandleW": (w.HMODULE, w.LPCWSTR),
        "QueryFullProcessImageNameW": (w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, P(w.DWORD)), "GetCurrentProcessId": (w.DWORD,),
    }), (_a, {"OpenProcessToken": (w.BOOL, w.HANDLE, w.DWORD, P(w.HANDLE))})):
        for nombre, firma in cosas.items():
            _firma(dll, nombre, *firma)


def _bien(si, dice, code):
    if not si:
        raise Fallo(dice, code, 502)


class Mesa:
    """Una pantalla y sus mandos. Se abre al empezar una tarea y se cierra al acabar, en el mismo hilo."""

    def __init__(self):
        if not WINDOWS:
            raise Fallo("Manejar el PC solo funciona en Windows.", "SOLO_WINDOWS", 501)
        # Sin esto, con la pantalla al 125 % Windows engana con las medidas y los clics caen al lado.
        self._antes = None
        try:
            _u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            _u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            self._antes = _u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            pass
        self._raton = None                     # donde lo dejo LIV
        self.mira()

    def mira(self) -> None:
        """Quedarse con la pantalla de la ventana que esta delante."""
        info = _Monitor(mide=ctypes.sizeof(_Monitor))
        _bien(_u.GetMonitorInfoW(_u.MonitorFromWindow(_u.GetForegroundWindow(), 1), ctypes.byref(info)),
              "Windows no dice cómo es la pantalla.", "MESA_PANTALLA")
        r = info.todo
        self.x, self.y, self.w, self.h = r.left, r.top, r.right - r.left, r.bottom - r.top
        self.ancho, self.alto = cabe(self.w, self.h)

    def cierra(self) -> None:
        for vk in MODIFICADORES:               # que no se quede ninguna pisada
            if _u.GetAsyncKeyState(vk) & 0x8000:
                self._teclea(vk, 2)
        if self._antes:
            _u.SetThreadDpiAwarenessContext(ctypes.c_void_p(self._antes))

    # ───── Ver ────────────────────────────────────────────────────────────

    def foto(self, region=None) -> bytes:
        """La pantalla, en PNG. Con `region` (en puntos de la foto), solo ese trozo y con todo su detalle."""
        if region:
            x0, y0, x1, y1 = (float(v) for v in region)
            if not (0 <= x0 < x1 <= self.ancho and 0 <= y0 < y1 <= self.alto):
                raise Fallo("Ese trozo se sale de la pantalla.", "MESA_FUERA", 400)
            a, b = self._real(x0, y0)
            ancho, alto = max(1, round((x1 - x0) * self.w / self.ancho)), max(1, round((y1 - y0) * self.h / self.alto))
            sale = cabe(ancho, alto)
            k = min(3.0, self.ancho / sale[0], self.alto / sale[1])        # un trozo pequeno, ampliado
            sale = (max(1, int(sale[0] * k)), max(1, int(sale[1] * k)))
        else:
            a, b, ancho, alto, sale = self.x, self.y, self.w, self.h, (self.ancho, self.alto)
        dc = _u.GetDC(None)
        mem = mapa = None
        try:
            mem = _g.CreateCompatibleDC(dc)
            mapa = _g.CreateCompatibleBitmap(dc, *sale)
            previo = _g.SelectObject(mem, mapa)
            _g.SetStretchBltMode(mem, 4)
            hecho = _g.StretchBlt(mem, 0, 0, *sale, dc, a, b, ancho, alto, 0x00CC0020 | 0x40000000)
            _g.SelectObject(mem, previo)
            _bien(hecho, "Windows no deja ver la pantalla: puede estar bloqueada.", "MESA_FOTO")
            info = _Mapa(ctypes.sizeof(_Mapa), sale[0], -sale[1], 1, 32, 0, 0, 0, 0, 0, 0)
            crudo = ctypes.create_string_buffer(sale[0] * sale[1] * 4)
            _bien(_g.GetDIBits(mem, mapa, 0, sale[1], crudo, ctypes.byref(info), 0) == sale[1],
                  "La foto de la pantalla no ha salido.", "MESA_FOTO")
        finally:
            if mapa:
                _g.DeleteObject(mapa)
            if mem:
                _g.DeleteDC(mem)
            _u.ReleaseDC(None, dc)
        return png(*sale, crudo.raw)

    def _real(self, x, y) -> tuple[int, int]:
        x, y = float(x), float(y)
        if not (0 <= x <= self.ancho and 0 <= y <= self.alto):
            raise Fallo(f"Ese punto ({x:.0f}, {y:.0f}) se sale de la pantalla, que mide {self.ancho} por {self.alto}.", "MESA_FUERA", 400)
        return (self.x + min(self.w - 1, int(x * self.w / self.ancho + self.w / self.ancho / 2)),
                self.y + min(self.h - 1, int(y * self.h / self.alto + self.h / self.alto / 2)))

    def _aqui(self) -> tuple[int, int]:
        p = w.POINT()
        _u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def donde(self) -> tuple[int, int]:
        x, y = self._aqui()
        return round((x - self.x) * self.ancho / self.w), round((y - self.y) * self.alto / self.h)

    # ───── Que hay debajo ─────────────────────────────────────────────────

    def _quien(self, ventana) -> dict:
        """El programa y el titulo de una ventana. `admin` si va con mas permisos que LIV: a esa Windows no le deja llegar."""
        raiz = _u.GetAncestor(ventana, 2) or ventana
        if not raiz:
            return {"programa": "", "titulo": "", "clase": "", "admin": False, "asa": 0}
        texto, clase = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(120)
        _u.GetWindowTextW(raiz, texto, 300)
        _u.GetClassNameW(raiz, clase, 120)
        pid, nombre, admin = w.DWORD(0), "", False
        _u.GetWindowThreadProcessId(raiz, ctypes.byref(pid))
        asa = _k.OpenProcess(0x1000, False, pid.value)
        if asa:
            largo, ruta = w.DWORD(1000), ctypes.create_unicode_buffer(1000)
            if _k.QueryFullProcessImageNameW(asa, 0, ruta, ctypes.byref(largo)):
                nombre = os.path.basename(ruta.value).lower()
            ficha = w.HANDLE()
            if _a.OpenProcessToken(asa, 0x0008, ctypes.byref(ficha)):
                _k.CloseHandle(ficha)
            else:
                admin = ctypes.get_last_error() == 5
            _k.CloseHandle(asa)
        else:
            admin = ctypes.get_last_error() == 5
        return {"programa": nombre, "titulo": texto.value, "clase": clase.value, "admin": admin, "asa": raiz}

    def delante(self) -> dict:
        return self._quien(_u.GetForegroundWindow())

    def debajo(self, x=None, y=None) -> dict:
        a, b = self._aqui() if x is None else self._real(x, y)
        return self._quien(_u.WindowFromPoint(w.POINT(a, b)))

    def ventanas(self) -> list[dict]:
        halladas = []

        def una(ventana, _):
            if _u.IsWindowVisible(ventana) and not _u.GetWindow(ventana, 4):
                q = self._quien(ventana)
                if q["titulo"] and q["titulo"] != "Program Manager":
                    halladas.append(q)
            return len(halladas) < 40
        _u.EnumWindows(_VENTANA(una), 0)
        return halladas

    def trae(self, asa) -> bool:
        """Poner una ventana delante."""
        if _u.IsIconic(asa):
            _u.ShowWindow(asa, 9)
        # Windows solo deja traer una ventana a quien acaba de tocar algo: una tecla de nada vale.
        self._teclea(0x12, 0)
        self._teclea(0x12, 2)
        _u.SetForegroundWindow(asa)
        time.sleep(RATO)
        self.mira()
        return _u.GetForegroundWindow() == asa

    def aparta(self, asa) -> None:
        _u.ShowWindow(asa, 6)

    # ───── Colocar una ventana (pantallas.py) ─────────────────────────────

    def pantallas(self) -> list[dict]:
        """Las que hay, de izquierda a derecha."""
        out = []

        def una(asa, _dc, _r, _l):
            info = _Monitor(mide=ctypes.sizeof(_Monitor))
            if _u.GetMonitorInfoW(asa, ctypes.byref(info)):
                u = info.util
                out.append({"asa": asa, "util": (u.left, u.top, u.right, u.bottom), "principal": bool(info.que & 1)})
            return True
        _u.EnumDisplayMonitors(None, None, _PANTALLA(una), 0)
        return sorted(out, key=lambda p: (p["util"][0], p["util"][1]))

    def en_pantalla(self, asa):
        return _u.MonitorFromWindow(asa, 2)

    def coloca(self, asa, donde, entera=None) -> bool:
        """Llevar una ventana a `donde(como esta ahora)`. `entera`: a pantalla completa, o como estuviera si es None."""
        llena = bool(_u.IsZoomed(asa))
        if llena or _u.IsIconic(asa):
            _u.ShowWindow(asa, 9)                             # una ventana a pantalla completa no se mueve: primero se suelta
            time.sleep(RATO)
        r = w.RECT()
        if not _u.GetWindowRect(asa, ctypes.byref(r)):
            return False
        x0, y0, x1, y1 = donde((r.left, r.top, r.right, r.bottom))
        # Dos veces: al pasar a una pantalla con otro aumento, Windows le cambia el tamano por el camino.
        for _ in range(2):
            if not _u.SetWindowPos(asa, None, x0, y0, x1 - x0, y1 - y0, 0x0004 | 0x0010):
                return False
        if entera or (entera is None and llena):
            _u.ShowWindow(asa, 3)
        time.sleep(RATO)
        return True

    # ───── Quien lleva los mandos ─────────────────────────────────────────

    def tocada(self) -> str:
        """Si la persona ha cogido los mandos: que ha hecho. Vacio, si no."""
        if _u.GetAsyncKeyState(0x1B) & 0x8001:
            return "has pulsado Esc"
        if self._raton:
            x, y = self._aqui()
            if abs(x - self._raton[0]) > ESTORBO or abs(y - self._raton[1]) > ESTORBO:
                return "has movido el ratón"
        return ""

    def _dejo(self) -> None:
        self._raton = self._aqui()
        _u.GetAsyncKeyState(0x1B)              # el Esc que haya pulsado LIV no cuenta

    # ───── Tocar ──────────────────────────────────────────────────────────

    def _manda(self, *cosas) -> None:
        lote = (_Entra * len(cosas))(*cosas)
        _bien(_u.SendInput(len(cosas), lote, ctypes.sizeof(_Entra)) == len(cosas),
              "Windows no ha dejado usar el ratón o el teclado.", "MESA_NO_DEJA")

    def _pulsa(self, que, dato=0) -> None:
        self._manda(_Entra(0, _Uno(raton=_Raton(0, 0, dato & 0xFFFFFFFF, que, 0, 0))))

    def _teclea(self, vk, que) -> None:
        largo = 1 if vk in _LARGAS else 0
        self._manda(_Entra(1, _Uno(tecla=_Tecla(vk, _u.MapVirtualKeyW(vk, 0), que | largo, 0, 0))))

    def _letra(self, letra) -> list[int]:
        dicho = _u.VkKeyScanW(letra)
        if dicho == -1:
            raise Fallo(f"No hay tecla para «{letra}».", "MESA_TECLA", 400)
        mas = (dicho >> 8) & 0xFF
        return [vk for bit, vk in ((2, 0x11), (4, 0x12), (1, 0x10)) if mas & bit] + [dicho & 0xFF]

    def _con(self, mods, hace) -> None:
        pisadas = combinacion(mods) if mods else []
        try:
            for vk in pisadas:
                self._teclea(vk, 0)
            hace()
        finally:
            for vk in reversed(pisadas):
                self._teclea(vk, 2)

    def mueve(self, x, y) -> None:
        _bien(_u.SetCursorPos(*self._real(x, y)), "No he podido mover el ratón.", "MESA_NO_DEJA")
        time.sleep(0.04)
        self._dejo()

    def clic(self, x=None, y=None, boton="left", veces=1, mods="") -> None:
        if x is not None:
            self.mueve(x, y)
        baja, sube = {"left": (2, 4), "right": (8, 16), "middle": (32, 64)}[boton]

        def hace():
            for _ in range(veces):
                self._pulsa(baja)
                time.sleep(0.02)
                self._pulsa(sube)
                time.sleep(0.04)
        self._con(mods, hace)
        time.sleep(RATO)
        self._dejo()

    def boton(self, abajo: bool) -> None:
        self._pulsa(2 if abajo else 4)
        time.sleep(0.08)
        self._dejo()

    def arrastra(self, x0, y0, x1, y1, mods="") -> None:
        self.mueve(x0, y0)

        def hace():
            self._pulsa(2)
            try:
                for n in range(1, 13):              # a trozos: de un salto, muchos programas no lo ven
                    self.mueve(x0 + (x1 - x0) * n / 12, y0 + (y1 - y0) * n / 12)
            finally:
                self._pulsa(4)
        self._con(mods, hace)
        time.sleep(RATO)
        self._dejo()

    def rueda(self, hacia, cuanto, x=None, y=None, mods="") -> None:
        if x is not None:
            self.mueve(x, y)
        que, signo = {"up": (0x0800, 1), "down": (0x0800, -1), "right": (0x1000, 1), "left": (0x1000, -1)}[hacia]

        def hace():
            for _ in range(max(1, min(int(cuanto), 50))):
                self._pulsa(que, 120 * signo)
                time.sleep(0.02)
        self._con(mods, hace)
        time.sleep(RATO)
        self._dejo()

    def escribe(self, texto, para=None) -> None:
        """El texto tal cual, con sus tildes, tenga el teclado que tenga. `para` se mira a ratos: si dice algo, se deja."""
        for n, letra in enumerate(str(texto).replace("\r\n", "\n")):
            if para and n % 20 == 19 and para():
                return
            if letra in "\n\t":
                vk = 0x0D if letra == "\n" else 0x09
                self._teclea(vk, 0)
                self._teclea(vk, 2)
            else:
                crudo = letra.encode("utf-16-le")
                for i in range(0, len(crudo), 2):
                    n = int.from_bytes(crudo[i:i + 2], "little")
                    self._manda(_Entra(1, _Uno(tecla=_Tecla(0, n, 4, 0, 0))), _Entra(1, _Uno(tecla=_Tecla(0, n, 6, 0, 0))))
            time.sleep(0.004)
        time.sleep(RATO)
        self._dejo()

    def teclas(self, texto, veces=1, aguanta=0.0) -> None:
        codigos = combinacion(texto, self._letra)
        for _ in range(max(1, min(int(veces), 100))):
            pisadas = []
            try:
                for vk in codigos:
                    self._teclea(vk, 0)
                    pisadas.append(vk)
                time.sleep(max(0.02, min(float(aguanta), 20)))
            finally:
                for vk in reversed(pisadas):
                    self._teclea(vk, 2)
            time.sleep(0.03)
        time.sleep(RATO)
        self._dejo()


# ───── El cartel ──────────────────────────────────────────────────────────

class Cartel:
    """Una tira arriba del todo, siempre a la vista: que LIV lleva los mandos y como se le quitan. No sale en
    las fotos que ve Claude ni se puede pulsar: los clics la atraviesan."""

    def __init__(self, texto: str):
        self._asa, self._lista = None, threading.Event()
        if WINDOWS:
            threading.Thread(target=self._vive, args=(texto,), daemon=True, name="liv-cartel").start()
            self._lista.wait(3)

    def _vive(self, texto) -> None:
        try:
            try:
                _u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
            except (AttributeError, ctypes.ArgumentError):
                pass
            alto = max(34, _u.GetSystemMetrics(1) // 30)
            letra = _g.CreateFontW(-alto * 9 // 20, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
            fondo = _g.CreateSolidBrush(0x6E3A12)              # el marino de GELA, como lo quiere Windows (azul, verde, rojo)

            def proc(asa, que, uno, dos):
                if que == 0x000F:                               # pintarse
                    p, r = _Pinta(), w.RECT()
                    dc = _u.BeginPaint(asa, ctypes.byref(p))
                    _u.GetClientRect(asa, ctypes.byref(r))
                    _u.FillRect(dc, ctypes.byref(r), fondo)
                    previa = _g.SelectObject(dc, letra)
                    _g.SetBkMode(dc, 1)
                    _g.SetTextColor(dc, 0xFFFFFF)
                    _u.DrawTextW(dc, texto, -1, ctypes.byref(r), 0x25)
                    _g.SelectObject(dc, previa)
                    _u.EndPaint(asa, ctypes.byref(p))
                    return 0
                if que == 0x0010:                               # cerrarse
                    _u.DestroyWindow(asa)
                    return 0
                if que == 0x0002:
                    _u.PostQuitMessage(0)
                    return 0
                return _u.DefWindowProcW(asa, que, uno, dos)
            self._proc = _PROC(proc)                            # que no se la lleve el recolector
            clase = _Clase(proc=self._proc, inst=_k.GetModuleHandleW(None), nombre=f"LivCartel{threading.get_ident()}")
            _u.RegisterClassW(ctypes.byref(clase))
            ancho = min(_u.GetSystemMetrics(0) - 40, len(texto) * alto // 4 + alto * 2)
            # Siempre encima, sin boton en la barra, sin coger el foco y transparente a los clics.
            self._asa = _u.CreateWindowExW(0x8 | 0x80 | 0x08000000 | 0x20 | 0x80000, clase.nombre, "LIV", 0x80000000,
                                           (_u.GetSystemMetrics(0) - ancho) // 2, 10, ancho, alto, None, None, clase.inst, None)
            if self._asa:
                _u.SetLayeredWindowAttributes(self._asa, 0, 238, 2)
                _u.SetWindowRgn(self._asa, _g.CreateRoundRectRgn(0, 0, ancho + 1, alto + 1, alto, alto), True)
                try:
                    _u.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
                    _u.SetWindowDisplayAffinity(self._asa, 0x11)   # fuera de las fotos
                except AttributeError:
                    pass
                _u.ShowWindow(self._asa, 4)                        # verse sin coger el foco
            self._lista.set()
            m = w.MSG()
            while self._asa and _u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
                _u.DispatchMessageW(ctypes.byref(m))
            _g.DeleteObject(letra)
            _g.DeleteObject(fondo)
        except Exception:                                          # noqa: BLE001 - sin cartel se trabaja igual
            pass
        finally:
            self._lista.set()

    def quita(self) -> None:
        if self._asa:
            _u.PostMessageW(self._asa, 0x0010, 0, 0)
            self._asa = None
