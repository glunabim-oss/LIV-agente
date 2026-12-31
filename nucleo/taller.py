"""El sitio de trabajo: con que programa se esta y las imagenes que la persona le manda a LIV.

Las imagenes las pega o las arrastra ella en la ventana, y van con lo siguiente que diga, hablando o
escribiendo. Hasta entonces viven en memoria. Las que van con un encargo de «Trabajar» se guardan con el
mientras no acaba (nucleo/cola.py), y con su chat hasta que se borre (nucleo/figuras.py); las de hablar con ella, no. A Claude le llegan antes que sus palabras.

El programa elegido se le dice a Claude una vez, y otra si cambia: asi «mueve ese ducto» no necesita
decir en cual.
"""
from __future__ import annotations

import base64
import contextlib
import threading
import time
from pathlib import Path

from . import fichas, hilo, historial, informes, lugar, procesos, programas, trabajos, trabajos_vista
from .correo import PELIGROSOS
from .documentos import PESO_FOTO, _clase, a_medida
from .errores import Fallo

CUANTAS = 6
# Con los que se trabaja, por orden. Gmail y Calendar tienen su propio panel.
OFICIO = ("revit", "autocad", "sketchup", "blender", "openbim", "cype", "edificius", "gela", "monday", "dalux", "bimcollab")
_PUESTAS: list[dict] = []
_NUMERO = [0]
_ULTIMAS: dict = {}                              # las del ultimo turno que trajo alguna: «subela a Monday»
DURAN = 30 * 60
_CERROJO = threading.Lock()


# ───── Las imagenes ───────────────────────────────────────────────────────

def pon(datos: bytes, nombre: str = "") -> int:
    datos = bytes(datos or b"")
    clase = _clase(datos)
    if clase is None:
        raise Fallo("Eso no es una imagen que pueda mirar: vale PNG, JPG, WEBP o GIF.", "IMAGEN_TIPO", 415)
    if len(datos) > PESO_FOTO or max(clase[1], clase[2]) > 8000:
        raise Fallo("Esa imagen es demasiado grande.", "IMAGEN_GRANDE", 413)
    nombre = " ".join("".join(c if c.isprintable() else " " for c in str(nombre or "")).split())[:80] or "imagen"
    with _CERROJO:
        if len(_PUESTAS) >= CUANTAS:
            raise Fallo(f"Caben {CUANTAS} imágenes de una vez.", "IMAGEN_MUCHAS", 409)
        _NUMERO[0] += 1
        _PUESTAS.append({"n": _NUMERO[0], "nombre": nombre, "tipo": clase[0], "datos": datos})
        return _NUMERO[0]


def quita(n=None) -> None:
    """Una, por su numero; sin numero, todas."""
    with _CERROJO:
        _PUESTAS[:] = [] if n is None else [f for f in _PUESTAS if str(f["n"]) != str(n)]


def puestas() -> list[dict]:
    with _CERROJO:
        return [{"n": f["n"], "nombre": f["nombre"]} for f in _PUESTAS]


def toma() -> list[dict]:
    """Las que van con este turno. Dejan de estar puestas."""
    with _CERROJO:
        van, _PUESTAS[:] = list(_PUESTAS), []
        if van:
            _ULTIMAS.update(cuando=time.monotonic(), van=van)
        return van


def ultimas() -> list[dict]:
    """Las ultimas que mando, mientras siga siendo de lo que se habla."""
    with _CERROJO:
        return list(_ULTIMAS["van"]) if _ULTIMAS and time.monotonic() - _ULTIMAS["cuando"] < DURAN else []


def devuelve(van: list[dict]) -> None:
    """El turno ha fallado: siguen puestas, para no tener que volver a pegarlas."""
    with _CERROJO:
        _PUESTAS[:0] = van


# ───── Los archivos ─────
# Un Word, un Excel o un PDF que la persona deja en el chat: se guarda en Documentos\\LIV\\Recibidos y a Claude se le dice donde esta. No lo
# lee solo: lo abre si hace falta, como cualquier otro del PC.

_ARCHIVOS: list[dict] = []


def pon_archivo(datos: bytes, nombre: str) -> int:
    from . import archivos
    if lugar.nube():
        raise Fallo("Los documentos se mandan en la LIV de tu PC. Aquí, imágenes.", "SOLO_EN_EL_PC", 409)
    nombre = " ".join(str(nombre or "").replace("\\", "/").split("/")[-1].split())[:120]
    clase = Path(nombre).suffix.lower()
    if not clase or clase.lstrip(".") in PELIGROSOS:
        raise Fallo(f"«{nombre or 'Eso'}» no lo guardo: ese tipo de archivo puede traer un programa dentro." if clase else "Ese archivo no dice de qué tipo es.", "TALLER_ARCHIVO", 415)
    with _CERROJO:
        if len(_ARCHIVOS) >= CUANTAS:
            raise Fallo(f"Caben {CUANTAS} archivos de una vez.", "IMAGEN_MUCHAS", 409)
    ruta = archivos.nuevo("Recibidos", Path(nombre).stem, clase, bytes(datos or b""))
    with _CERROJO:
        _NUMERO[0] += 1
        _ARCHIVOS.append({"n": _NUMERO[0], "nombre": nombre, "ruta": ruta})
        return _NUMERO[0]


def quita_archivo(n) -> None:
    """Se ha arrepentido antes de mandarlo: fuera tambien la copia que se acaba de hacer."""
    with _CERROJO:
        van = [f for f in _ARCHIVOS if str(f["n"]) == str(n)]
        _ARCHIVOS[:] = [f for f in _ARCHIVOS if f not in van]
    for f in van:
        with contextlib.suppress(OSError):
            Path(f["ruta"]).unlink(missing_ok=True)


def toma_archivos() -> list[dict]:
    with _CERROJO:
        van, _ARCHIVOS[:] = list(_ARCHIVOS), []
        return van


def devuelve_archivos(van: list[dict]) -> None:
    with _CERROJO:
        _ARCHIVOS[:0] = van


def con_archivos(dicho: str, van: list[dict]) -> str:
    if not van:
        return dicho
    return f"{dicho}\n\n[Archivo{'s' if len(van) > 1 else ''} que manda, ya en su PC: {'; '.join(f['ruta'] for f in van)}]"


def bloques(van: list[dict]) -> list[dict]:
    return a_medida([{"type": "document" if f["tipo"] == "application/pdf" else "image",
             "source": {"type": "base64", "media_type": f["tipo"], "data": base64.b64encode(f["datos"]).decode("ascii")}} for f in van])


def dichas(van: list[dict]) -> str:
    return ("[Te manda " + ("esta imagen" if len(van) == 1 else f"estas {len(van)} imágenes") + ": "
            + ", ".join(f["nombre"] for f in van) + "]") if van else ""


# ───── El programa ────────────────────────────────────────────────────────

def elegido() -> str:
    """El de este chat; fuera de uno, el ultimo que se eligio, que es con el que empezara el siguiente."""
    cual = trabajos.programa(hilo.en()) if hilo.en() else str(lugar.ajustes().get("trabajo") or "")
    return cual if cual in OFICIO else ""


def elige(cual) -> str:
    cual = str(cual or "")
    if cual and cual not in OFICIO:
        raise Fallo("Con ese programa no se trabaja desde aquí.", "TALLER_PROGRAMA", 400)
    if hilo.en():
        trabajos.pon_programa(hilo.en(), cual)
    else:
        lugar.ajusta(trabajo=cual)
    return cual


def nota() -> str:
    """Lo que se le cuenta a Claude de donde esta trabajando la persona. Vacio si no ha elegido programa."""
    cual = elegido()
    if not cual:
        return ""
    fila = programas._fila(programas.POR_ID[cual])
    nombre = fila["nombre"]
    if fila["estado"] != "puesta":
        return (f"[Está trabajando con {nombre}, que aún no está conectado a LIV. Si pide algo de ahí, dile que lo conecte con el "
                "botón «Conectar», a la derecha.]")
    if fila.get("cerrado"):
        return (f"[Está trabajando con {nombre}. Está conectado, pero ahora no contesta: hay que tenerlo abierto con un archivo."
                + (" Si pide modelar un equipo, no esperes por eso: encárgalo con `modelar_aparte`, que no lo necesita."
                   if cual == "sketchup" else "") + "]")
    return (f"[Está trabajando con {nombre}, que está conectado. Lo que pida sin decir dónde es ahí: míralo y hazlo con "
            "`programas` y `usar_programa`."
            + (" Si es modelar un equipo o una pieza de verdad, encárgalo con `modelar_aparte`; un retoque o un volumen sencillo, hazlo tú. Para revisar u ordenar su "
               "modelo, o si pregunta cómo se hace algo, carga la habilidad `trabajar-en-sketchup`." if cual == "sketchup"
               else " Si es modelar un equipo o una pieza, carga antes la habilidad `modelar-equipo`." if cual in ("blender", "revit", "autocad") else "")
            + (" Limpiar el plano, escalarlo, centrarlo u ordenar sus capas: `plano_autocad`, con todo junto. Qué le hiciste a un plano: `cambios_en_planos`. Qué cambió entre dos revisiones, lo cambiara quien lo cambiara: `comparar_documentos`." if cual == "autocad" else "")
            + "]")


def _actos(cual: str) -> list:
    """Lo ultimo hecho en los programas: en un chat, lo suyo, sea en el programa que sea; fuera, lo del programa elegido."""
    chat = hilo.en()
    return [(a, str(a.get("programa") or "")) for a in (programas.actos(8, chat=chat) if chat else programas.actos(8, cual) if cual else [])]


EXE = {"autocad": "acad.exe", "revit": "revit.exe", "sketchup": "sketchup.exe", "blender": "blender.exe"}


def mira_sketchup(desde: str) -> None:
    """Una foto de su modelo de SketchUp, para el panel. Con varios abiertos, el que tenga un modelo."""
    from . import sketchup_mcp
    abiertos = sketchup_mcp.ventanas(programas._buzon_su())
    suyo = next((v for v in abiertos if v.get("modelo") is not None), None)
    if suyo is None:
        raise Fallo("SketchUp está abierto, pero sin ningún modelo. Abre uno y vuelve a mirar." if abiertos else "SketchUp no está abierto.", "PROGRAMA_CERRADO", 409)
    try:
        programas.usa({"programa": "sketchup", "herramienta": "ver", "datos": {"desde": str(desde), "ventana": suyo["proceso"]}})
    except Fallo as exc:
        raise Fallo(getattr(exc, "claro", "") or programas._suyo(str(exc)), exc.code, 409) from None


def panel() -> dict:
    cual = elegido()
    filas = [programas._fila(programas.POR_ID[p]) for p in OFICIO]
    vista = programas._VISTAS.get(hilo.en()) if hilo.en() else programas._VISTA
    nombre = programas.POR_ID[cual].nombre if cual else ""
    return {"programas": [{k: f[k] for k in ("id", "nombre", "estado", "dice", "cerrado") if k in f} for f in filas],
            "elegido": cual, "imagenes": puestas(), "caben": CUANTAS,
            "abierto": procesos.nombre_abierto(EXE[cual]) if cual in EXE else "",
            "chat": trabajos_vista.resumen(hilo.en()) if hilo.en() else None,
            "vista": {k: vista[k] for k in ("n", "programa", "accion")} if vista and (hilo.en() or vista["programa"] == nombre) else None,
            "informe": informes.vista(hilo.en()),
            "planos": historial.breve(programa=cual) if cual in ("", "autocad", "revit") else {"filas": [], "total": 0},
            "actos": [{"cuando": str(a.get("cuando") or "")[11:16], "accion": fichas.HACE.get(de, {}).get(str(a.get("accion") or ""), str(a.get("accion") or "")), "como": a.get("como"),
                       "bien": a.get("bien") is True} for a, de in _actos(cual)]}
