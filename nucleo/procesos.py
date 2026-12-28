"""Lo que esta abierto en este PC y cuanto gasta: por programa, no proceso a proceso.

Se le pregunta a Windows, sin dependencias y sin permisos de administrador: el procesador y la memoria de cada proceso
y, si los da, lo que usa de la grafica. Los titulos de las ventanas se leen y se ensenan aqui: no van a Claude, ni a
internet, ni se guardan. Desde el panel se puede ir a una ventana; cerrar programas no, que puede haber trabajo sin guardar.
"""
from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
import time

from . import pc                                                # los paneles, dentro de quien los usa: `vive` no los necesita
from .errores import Fallo

WINDOWS = sys.platform == "win32"
MB = 1024 ** 2
FONDO = 40                       # procesos en segundo plano que se ensenan
CERROJO = threading.Lock()
_ANTES: dict = {}                # pid -> (nacio, tiempo de procesador), de la vez anterior
_RELOJ = {"cuando": 0.0}
_NOMBRES: dict = {}              # ruta del programa -> como se llama
_GPU = {"pide": None, "cuentas": [], "falla": False}

# Los que Windows no deja mirar por dentro, o que se llaman de una forma que no dice nada.
SABIDOS = {"explorer.exe": "Explorador de archivos", "memcompression": "Memoria comprimida", "memory compression": "Memoria comprimida",
           "system": "Windows", "msmpeng.exe": "Antivirus de Windows", "dwm.exe": "Escritorio de Windows", "svchost.exe": "Servicios de Windows",
           "acad.exe": "AutoCAD", "revit.exe": "Revit", "winword.exe": "Word", "excel.exe": "Excel", "powerpnt.exe": "PowerPoint",
           "outlook.exe": "Outlook", "olk.exe": "Outlook", "sketchup.exe": "SketchUp", "msedge.exe": "Microsoft Edge", "chrome.exe": "Google Chrome",
           "opera.exe": "Opera", "searchhost.exe": "Buscador de Windows", "applicationframehost.exe": "Aplicaciones de Windows"}
# De que tipo es el archivo que tiene abierto cada programa: su titulo a veces no lleva la extension.
ABRE = {"revit.exe": (".rvt", ".rfa"), "acad.exe": (".dwg",), "sketchup.exe": (".skp",), "winword.exe": (".docx", ".doc"),
        "excel.exe": (".xlsx", ".xlsm", ".xls"), "powerpnt.exe": (".pptx", ".ppt")}


if WINDOWS:
    from ctypes import wintypes as w

    class _Uno(ctypes.Structure):
        _fields_ = [("mide", w.DWORD), ("usa", w.DWORD), ("pid", w.DWORD), ("monton", ctypes.c_size_t), ("modulo", w.DWORD),
                    ("hilos", w.DWORD), ("padre", w.DWORD), ("base", w.LONG), ("que", w.DWORD), ("exe", w.WCHAR * 260)]

    class _Pesa(ctypes.Structure):
        _fields_ = [("mide", w.DWORD), ("fallos", w.DWORD)] + [(n, ctypes.c_size_t) for n in (
            "pico", "trabajo", "pico_pag", "pag", "pico_no", "no_pag", "archivo", "pico_archivo", "privada", "trabajo_privado", "compartida")]

    class _Valor(ctypes.Structure):
        _fields_ = [("estado", w.DWORD), ("relleno", w.DWORD), ("doble", ctypes.c_double)]

    class _Cuenta(ctypes.Structure):
        _fields_ = [("nombre", w.LPWSTR), ("valor", _Valor)]

    class _Idioma(ctypes.Structure):
        _fields_ = [("lengua", w.WORD), ("pagina", w.WORD)]

    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _k.CreateToolhelp32Snapshot.argtypes, _k.CreateToolhelp32Snapshot.restype = [w.DWORD, w.DWORD], w.HANDLE
    _k.Process32FirstW.argtypes = _k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(_Uno)]
    _k.OpenProcess.argtypes, _k.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
    _k.CloseHandle.argtypes = [w.HANDLE]
    _k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
    _k.K32GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]
    _k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    _INVALIDA = ctypes.c_void_p(-1).value


def _tiempo(f) -> int:
    return (f.dwHighDateTime << 32) | f.dwLowDateTime


def _crudos() -> list[dict]:
    """Cada proceso: {pid, exe, ruta, nacio, tarda (centenas de nanosegundo), pesa (bytes)}. De los que no se dejan mirar, 0."""
    foto = _k.CreateToolhelp32Snapshot(2, 0)
    if not foto or foto == _INVALIDA:
        return []
    out, uno = [], _Uno(mide=ctypes.sizeof(_Uno))
    try:
        sigue = _k.Process32FirstW(foto, ctypes.byref(uno))
        while sigue and len(out) < 2000:
            if uno.pid:                                            # el 0 es «nada que hacer»: no gasta, descansa
                out.append({"pid": uno.pid, "exe": uno.exe, **_por_dentro(uno.pid)})
            sigue = _k.Process32NextW(foto, ctypes.byref(uno))
    finally:
        _k.CloseHandle(foto)
    return out


def vive(exe: str, pid: str = "") -> bool | None:
    """Si ese programa sigue abierto; con `pid`, si sigue ese y no otro. None si no se puede saber."""
    hay = _crudos() if WINDOWS else []
    if not hay:
        return None
    return any(u["exe"].lower() == exe.lower() and pid in ("", str(u["pid"])) for u in hay)


def _por_dentro(pid: int) -> dict:
    sale = {"ruta": "", "nacio": 0, "tarda": 0, "pesa": 0}
    asa = _k.OpenProcess(0x1000, False, pid)                       # solo lo que Windows deja saber a cualquiera
    if not asa:
        return sale
    try:
        nace, muere, nucleo, suyo = (w.FILETIME() for _ in range(4))
        if _k.GetProcessTimes(asa, *(ctypes.byref(t) for t in (nace, muere, nucleo, suyo))):
            sale.update(nacio=_tiempo(nace), tarda=_tiempo(nucleo) + _tiempo(suyo))
        # La memoria que es solo suya, como la dice el Administrador de tareas. En un Windows mas viejo, toda la que usa.
        for mide, cual in ((ctypes.sizeof(_Pesa), "trabajo_privado"), (_Pesa.trabajo_privado.offset, "trabajo")):
            p = _Pesa(mide=mide)
            if _k.K32GetProcessMemoryInfo(asa, ctypes.byref(p), mide):
                sale["pesa"] = getattr(p, cual)
                break
        largo, ruta = w.DWORD(1000), ctypes.create_unicode_buffer(1000)
        if _k.QueryFullProcessImageNameW(asa, 0, ruta, ctypes.byref(largo)):
            sale["ruta"] = ruta.value
    finally:
        _k.CloseHandle(asa)
    return sale


def _descripcion(ruta: str) -> str:
    """Como dice el propio programa que se llama: «Autodesk Revit», «Google Chrome»."""
    v = ctypes.WinDLL("version")
    mide = v.GetFileVersionInfoSizeW(ctypes.c_wchar_p(ruta), None)
    if not mide:
        return ""
    dato, donde, largo = ctypes.create_string_buffer(mide), ctypes.c_void_p(), ctypes.c_uint()
    if not v.GetFileVersionInfoW(ctypes.c_wchar_p(ruta), 0, mide, dato):
        return ""
    if not v.VerQueryValueW(dato, ctypes.c_wchar_p("\\VarFileInfo\\Translation"), ctypes.byref(donde), ctypes.byref(largo)) or largo.value < 4:
        return ""
    i = ctypes.cast(donde, ctypes.POINTER(_Idioma)).contents
    que = f"\\StringFileInfo\\{i.lengua:04x}{i.pagina:04x}\\FileDescription"
    if not v.VerQueryValueW(dato, ctypes.c_wchar_p(que), ctypes.byref(donde), ctypes.byref(largo)) or not largo.value:
        return ""
    return " ".join(ctypes.wstring_at(donde.value, largo.value).split("\0")[0].split())


def nombre(exe: str, ruta: str = "") -> str:
    from . import tablero
    exe = exe.lower()
    if exe in SABIDOS:
        return SABIDOS[exe]
    if ruta and ruta not in _NOMBRES:
        _NOMBRES[ruta] = (tablero._seguro(lambda: _descripcion(ruta)) if WINDOWS else "") or ""
    dicho = _NOMBRES.get(ruta, "")
    if 2 < len(dicho) <= 60:
        return dicho
    corto = re.sub(r"\.exe$", "", exe)
    return corto[:1].upper() + corto[1:]


# ───── La grafica, por proceso ───────────────────────────────────────────

def _graficas() -> dict | None:
    """pid -> tanto por ciento de la grafica. None si este Windows no lo cuenta (o la primera vez, que no hay con que comparar)."""
    from . import tablero
    if _GPU["falla"]:
        return None
    try:
        p = ctypes.WinDLL("pdh")
        if _GPU["pide"] is None:
            pide, cuenta = ctypes.c_void_p(), ctypes.c_void_p()
            if p.PdhOpenQueryW(None, ctypes.c_size_t(0), ctypes.byref(pide)):
                raise OSError("PDH")
            if p.PdhAddEnglishCounterW(pide, ctypes.c_wchar_p("\\GPU Engine(*)\\Utilization Percentage"), ctypes.c_size_t(0), ctypes.byref(cuenta)):
                p.PdhCloseQuery(pide)
                raise OSError("PDH")
            _GPU.update(pide=pide, cuentas=[cuenta])
            p.PdhCollectQueryData(pide)
            return None
        if p.PdhCollectQueryData(_GPU["pide"]):
            return None
        mide, cuantos = w.DWORD(0), w.DWORD(0)
        p.PdhGetFormattedCounterArrayW(_GPU["cuentas"][0], 0x200, ctypes.byref(mide), ctypes.byref(cuantos), None)
        if not mide.value:
            return None
        caja = ctypes.create_string_buffer(mide.value)
        if p.PdhGetFormattedCounterArrayW(_GPU["cuentas"][0], 0x200, ctypes.byref(mide), ctypes.byref(cuantos), caja):
            return None
        filas = ctypes.cast(caja, ctypes.POINTER(_Cuenta))
        return suma_graficas([(filas[i].nombre, filas[i].valor.doble) for i in range(cuantos.value) if filas[i].valor.estado in (0, 1)])
    except tablero.FALLOS:
        _GPU["falla"] = True
        return None


def suma_graficas(filas: list) -> dict:
    """La grafica tiene varios motores (3D, video, copia...). Como hace Windows, de cada proceso cuenta el que mas usa."""
    por = {}
    for instancia, valor in filas:
        m = re.match(r"pid_(\d+)_.*?_eng_(\d+)", str(instancia))
        if m and valor > 0:
            por.setdefault(int(m[1]), {}).setdefault(m[2], 0.0)
            por[int(m[1])][m[2]] += valor
    return {pid: min(100.0, max(motores.values())) for pid, motores in por.items()}


# ───── Las ventanas ──────────────────────────────────────────────────────

def de_pid(pid: int) -> tuple[str, str]:
    """El programa de una ventana: (exe en minusculas, ruta). («», «») si Windows no lo dice."""
    ruta = _por_dentro(pid)["ruta"] if WINDOWS and pid else ""
    return re.split(r"[\\/]", ruta)[-1].lower(), ruta


def agrupa(abiertas: list[dict]) -> list[dict]:
    """Las ventanas por programa, el de delante primero: [{exe, nombre, ventanas: [{asa, titulo}]}]."""
    por: dict = {}
    for v in abiertas:
        exe, ruta = de_pid(v["pid"])
        # Las aplicaciones de la tienda van todas dentro de un mismo programa de Windows: se llaman por su titulo.
        propia = exe and exe != "applicationframehost.exe"
        uno = por.setdefault(exe if propia else v["titulo"], {"exe": exe, "nombre": nombre(exe, ruta) if propia else v["titulo"], "ventanas": []})
        uno["ventanas"].append({"asa": str(v["asa"]), "titulo": v["titulo"]})
    return list(por.values())


def ve(asa) -> str:
    """Poner delante una ventana que este PC tiene abierta ahora mismo. No se abre ni se cierra nada."""
    from . import tablero
    una = next((v for v in tablero.abiertas() if str(v["asa"]) == str(asa)), None)
    if una is None:
        raise Fallo("Esa ventana ya no está abierta.", "VENTANA_NO", 404)
    from . import mesa                                       # aqui: carga las funciones de Windows
    if not mesa.Mesa().trae(una["asa"]):
        raise Fallo("Windows no ha dejado traerla delante. Búscala en la barra de tareas.", "VENTANA_NO_DEJA", 502)
    return f"«{una['titulo'][:60]}», delante."


def archivo_de(exe: str, titulo: str) -> list[str]:
    """Como se puede llamar el archivo que tiene abierto, segun el titulo de su ventana."""
    out = []
    dentro = re.search(r"\[(.+)\]", titulo)
    trozos = [dentro[1]] if dentro else []
    trozos += re.split(r"\s+[-–—]\s+", (dentro[1] if dentro else titulo))
    for t in trozos:
        t = t.strip().lstrip("*").strip()
        t = re.split(r"[\\/]", t)[-1]
        if re.search(r"\.(rvt|rfa|dwg|skp|docx?|xls[xm]?|pptx?|pdf|ifc)$", t, re.I):
            out.insert(0, t)
        elif 2 < len(t) <= 150:
            out += [t + e for e in ABRE.get(exe.lower(), ())]
    return list(dict.fromkeys(out))


def nombre_abierto(exe: str) -> str:
    """El archivo que ese programa tiene delante, tal como lo dice el titulo de su ventana. Vacio si no se sabe, o si la persona
    no deja mirar las ventanas. Es para ensenarlo en la de LIV: de ahi no sale."""
    from . import tablero
    suya = next((v for v in tablero.abiertas() if de_pid(v["pid"])[0] == exe), None)
    if suya is None:
        return ""
    dentro = re.search(r"\[(.+)\]", suya["titulo"])
    texto = dentro[1] if dentro else re.sub(r"^Autodesk AutoCAD\b[^-–—\\/:]*\s[-–—]\s", "", suya["titulo"])
    con_letra = re.match(r"(.+?\.(?:rvt|rfa|dwg|dxf|skp|blend))\b", texto, re.I)
    if con_letra:
        nombre_ = con_letra[1]
    elif dentro:                                  # Revit no dice la extension: «proyecto - tipo de vista: vista»
        antes, dos, _ = texto.partition(":")
        nombre_ = (antes if dos else texto).rpartition(" - ")[0] or texto
    else:
        return ""
    return re.split(r"[\\/]", nombre_)[-1].strip(" *")[:120]


def _su_archivo(uno: dict) -> dict | None:
    """El archivo que tiene delante ese programa, si esta en las carpetas que LIV mira: con el se va a su carpeta."""
    from . import estante, tablero
    if uno["exe"] not in ABRE:
        return None
    hay = {}
    estante.calienta()
    for a in tablero._seguro(estante.para_buscar) or []:
        hay.setdefault(pc.plano(a["nombre"]), a)                   # van de lo ultimo a lo mas viejo
    for posible in archivo_de(uno["exe"], uno["ventanas"][0]["titulo"]):
        a = hay.get(pc.plano(posible))
        if a:
            return {"id": estante._clave(a["ruta"]), "nombre": a["nombre"], "donde": a["donde"]}
    return None


# ───── Todo junto ────────────────────────────────────────────────────────

def lista() -> dict | None:
    """Los programas, del que mas memoria usa al que menos. None donde no se sabe mirar."""
    from . import tablero
    if not WINDOWS:
        return None
    with CERROJO:
        crudos, ahora = _crudos(), time.perf_counter()
        pasa = ahora - _RELOJ["cuando"] if _RELOJ["cuando"] else 0
        antes = _ANTES if 0.2 < pasa < 60 else {}                  # de hace mucho no vale: saldria una media, no lo de ahora
        gpu = _graficas()
        for p in crudos:
            nacio, tarda = antes.get(p["pid"], (None, 0))
            seguido = nacio == p["nacio"] and p["tarda"] >= tarda  # Windows repite los numeros: ha de ser el mismo
            p["cpu"] = (p["tarda"] - tarda) / 1e7 / pasa / (os.cpu_count() or 1) * 100 if antes and seguido else 0.0
        _ANTES.clear()
        _ANTES.update({p["pid"]: (p["nacio"], p["tarda"]) for p in crudos})
        _RELOJ["cuando"] = ahora
    return reune(crudos, gpu, agrupa(tablero.abiertas()), tablero.ver_ventanas()) | {"midiendo": not antes}


def reune(crudos: list[dict], gpu: dict | None, con_ventana: list[dict], ver: bool) -> dict:
    por: dict = {}
    for p in crudos:
        exe = p["exe"].lower()
        uno = por.setdefault(exe, {"exe": exe, "nombre": "", "cuantos": 0, "cpu": 0.0, "mem": 0.0, "gpu": 0.0, "ventanas": []})
        uno["cuantos"] += 1
        uno["cpu"] += p.get("cpu", 0.0)
        uno["mem"] += p["pesa"] / MB
        uno["gpu"] = min(100.0, uno["gpu"] + (gpu or {}).get(p["pid"], 0.0))
        uno["nombre"] = uno["nombre"] or (nombre(exe, p["ruta"]) if p["ruta"] or exe in SABIDOS else "")
    for v in con_ventana:
        if v["exe"] in por:
            por[v["exe"]]["ventanas"] = v["ventanas"]
    filas = sorted(por.values(), key=lambda u: -u["mem"])
    for u in filas:
        u["nombre"] = u["nombre"] or nombre(u["exe"])
        u.update(cpu=round(min(100.0, u["cpu"]), 1), mem=round(u["mem"], 1), gpu=round(u["gpu"], 1) if gpu is not None else None)
        if u["ventanas"]:
            u["archivo"] = _su_archivo(u)
    apps = [u for u in filas if u["ventanas"]]
    fondo = [u for u in filas if not u["ventanas"]]
    return {"apps": apps, "fondo": fondo[:FONDO], "mas": max(0, len(fondo) - FONDO), "ver": ver, "con_gpu": gpu is not None}


def desde_ventana(dato: dict) -> dict:
    if dato.get("ve") is not None:
        return {"dice": ve(dato["ve"])}
    return lista() or {"apps": [], "fondo": [], "mas": 0, "ver": False, "con_gpu": False, "midiendo": False, "nada": "Los procesos solo los sé mirar en Windows."}
