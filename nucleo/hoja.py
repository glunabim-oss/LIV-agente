"""La hoja de cada chat de «Trabajar»: un archivo al que solo se anade, y en que punto quedo lo que se pidio, segun lo que hay en el.

Cada cosa se escribe antes de hacerla: lo pedido, cada clic y cada cambio; y al acabar, lo que paso. Asi, si LIV se cierra a
mitad, lo que falta en la hoja dice donde fue. Aqui se escribe y se entiende; con que palabras se cuenta, en trabajos_vista.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass

from . import lugar, sesion
from .errores import Fallo

LARGO = 20_000                     # letras que se guardan de una respuesta
ES = re.compile(r"t_[0-9a-f]{12}")
NO_EMPEZO = "No llegó a empezar. Pídelo otra vez."
CERROJO = threading.RLock()        # el mismo para la hoja y para la lista de chats (trabajos.py)


# ───── Escribir ───────────────────────────────────────────────────────────

def ruta(chat: str):
    if not ES.fullmatch(str(chat or "")):
        raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
    return lugar.CHATS / f"{chat}.jsonl"


def suma(chat: str, linea: dict, firme: bool = False) -> None:
    """`firme`: no se sigue hasta que este en el disco de verdad, por si se va la luz."""
    with CERROJO:
        hoja = ruta(chat)
        hoja.parent.mkdir(parents=True, exist_ok=True)
        with hoja.open("a", encoding="utf-8") as f:
            f.write(("" if _entera(hoja) else "\n") + json.dumps({"t": int(time.time()), **linea}, ensure_ascii=False) + "\n")
            if firme:
                f.flush()
                os.fsync(f.fileno())


def _entera(hoja) -> bool:
    """Si lo ultimo que hay acaba en su linea. Con el disco lleno puede quedar media: lo siguiente no se escribe pegado a ella."""
    try:
        with hoja.open("rb") as f:
            f.seek(-1, os.SEEK_END)
            return f.read(1) == b"\n"
    except OSError:                                # no esta, o vacia
        return True


def _esperan(filas) -> list[dict]:
    """Las propuestas que esperan un clic: cada una con su identificador y como se llama. Hasta la 0.79.0 solo iba el nombre."""
    return [{"id": str(x.get("id") or ""), "ve": str(x.get("ve") or "")[:400]} if isinstance(x, dict) else {"id": "", "ve": str(x)[:400]}
            for x in (filas if isinstance(filas, (list, tuple)) else ())]


def empieza(chat: str, turno: str, dicho: str, espera=()) -> None:
    """Lo pedido, antes de ponerse: si LIV se cierra a mitad, no se pierde. `espera`: las tarjetas que siguen delante."""
    try:
        suma(chat, {"turno": turno, "dicho": str(dicho or "")[:LARGO], **({"espera": _esperan(espera)} if espera else {})}, firme=True)
    except OSError:
        raise Fallo("No he podido guardar este chat en el disco, y no empiezo sin guardarlo.", "TRABAJOS_DISCO", 500) from None


def contesta(chat: str, turno: str, propuesta: dict, si: bool) -> None:
    """Lo que la persona ha pulsado en una tarjeta, antes de hacerlo: si LIV se cierra mientras se hace, no puede parecer que
    seguia esperando, ni que acabo. Es de esa propuesta y de ninguna mas: las otras siguen esperando."""
    try:
        suma(chat, {"turno": turno, "contesta": str(propuesta.get("ve") or "")[:400], "propuesta": str(propuesta.get("id") or ""), "si": bool(si)}, firme=True)
    except OSError:
        if si:                                     # un «no» vale aunque no se pueda apuntar
            raise Fallo("No he podido guardar en el disco que lo has aprobado, y no lo hago sin guardarlo.", "TRABAJOS_DISCO", 500) from None


def va(chat: str, turno: str, ve: str) -> None:
    """Lo que se va a cambiar ahora mismo, antes de hacerlo: si LIV se cierra ahi, consta que pudo llegar a hacerse."""
    try:
        suma(chat, {"turno": turno, "va": str(ve or "")[:400]}, firme=True)
    except OSError:
        raise Fallo(sesion.NO_LO_HAGO, "TRABAJOS_DISCO", 500) from None


def en_cola(chat: str, dicho: str) -> None:
    """Lo pedido, que empezara cuando quepa. Mientras no haya nada detras, es que no ha empezado; como esta, lo sabe la cola."""
    suma(chat, {"turno": "tu_cola", "dicho": str(dicho or "")[:LARGO], "ev": [{"t": "nota", "d": NO_EMPEZO}]})


def acaba(chat: str, turno: str, eventos: list, espera=()) -> None:
    """Lo que ha pasado en un turno. `espera`: lo que se queda esperando un clic. Vuelve cuando esta en el disco de verdad."""
    suma(chat, {"turno": turno, "ev": resume(eventos), **({"espera": _esperan(espera)} if espera else {})}, firme=True)


def resume(eventos: list) -> list:
    """Lo que hace falta para volver a verlo: sin audios, sin tarjetas (viven mientras esperan) y con el texto junto."""
    sale: list[dict] = []
    for ev in eventos:
        que = ev.get("t")
        if que == "texto":
            if sale and sale[-1]["t"] == "texto":
                sale[-1]["d"] = (sale[-1]["d"] + ev["d"])[:LARGO]
            else:
                sale.append({"t": "texto", "d": ev["d"][:LARGO]})
        elif que == "sigue":
            sale.append({"t": "sigue"})
        elif que == "mano":
            if sale and sale[-1]["t"] == "mano":
                sale.pop()
            sale.append({k: ev[k] for k in ("t", "paso", "d") if k in ev})
        elif que == "accion":
            sale.append({"t": "accion", "ve": str(ev.get("ve") or "")[:400], "ok": bool(ev.get("ok")),
                         **({"dice": str(ev["dice"])[:600]} if ev.get("dice") else {}), **({"sale": True} if ev.get("sale") else {}),
                         **({"plano": str(ev["plano"])} if ev.get("plano") else {})})
        elif que in ("nota", "fallo", "mientras", "con"):
            sale.append({k: v for k, v in ev.items() if k in ("t", "d", "codigo")})
        elif que == "parado":
            sale.append({"t": "parado"})
        elif que == "fin":
            sale.append({k: ev[k] for k in ("t", "como", "usd", "tokens", "tarea", "segundos", "tiempos", "con") if k in ev})
    # Un parrafo se cierra solo si detras viene otro.
    return [e for i, e in enumerate(sale) if e["t"] != "sigue" or (i + 1 < len(sale) and sale[i + 1]["t"] == "texto" and i and sale[i - 1]["t"] == "texto")]


# ───── Entender ───────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Quedo:
    """En que punto quedo el encargo de un chat, segun su hoja."""
    como: str
    espera: tuple[str, ...] = ()                   # las propuestas que esperaban un clic y siguen sin contestar
    no: tuple[str, ...] = ()                       # a las que la persona dijo que no en este encargo
    iba: str = ""                                  # lo ultimo que se fue a cambiar


def como_acabo(chat: str) -> str:
    """En que punto quedo lo ultimo que se le pidio a un chat: «espera» (en la cola, sin empezar), «cortado» (empezo y no
    consta que acabara), «fallo», «permiso» (termino el turno, pero lo que preparo esperaba un clic) o vacio si acabo. Lo
    pedido, y cada clic, se apuntan antes de hacer nada: por eso «espera» y «permiso» son seguros."""
    return como_quedo(chat).como


def como_quedo(chat: str) -> Quedo:
    try:
        return segun(lugar.insiste(lambda: ruta(chat).read_text(encoding="utf-8")))
    except FileNotFoundError:
        return Quedo("espera")
    except (OSError, UnicodeDecodeError):
        return Quedo("cortado")                    # no se sabe: que lo mire la persona


def segun(crudo: str) -> Quedo:
    """Contestar a una propuesta la cierra a ella. En que punto esta el encargo lo dicen las que quedan y como acabo su turno:
    un «no» no lo da por acabado si hay otra esperando, ni por bueno si habia fallado."""
    turno, como, espera, no, negado, iba = "", "espera", [], [], "", ""
    for linea in crudo.splitlines():
        try:
            dato = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(dato, dict) or not isinstance(dato.get("turno"), str):
            continue
        if dato.get("dicho"):
            no, iba = (no, iba) if como else ([], "")      # el encargo de antes habia acabado: este es otro
            turno, como, espera = dato["turno"], "espera" if dato["turno"] == "tu_cola" else "cortado", _esperan(dato.get("espera"))
        elif dato.get("va"):
            iba = str(dato["va"])
        elif dato.get("contesta"):
            suya = next((x for x in espera if (x["id"] == dato.get("propuesta") if dato.get("propuesta") and x["id"] else x["ve"] == dato["contesta"])), None)
            espera, turno = [x for x in espera if x is not suya], dato["turno"]
            if dato.get("si"):
                como = "cortado"
            else:
                no, negado = [*no, str(dato["contesta"])], turno
                como = como if como in ("cortado", "fallo") else "permiso" if espera else ""
        elif isinstance(dato.get("ev"), list) and (dato["turno"] == turno or dato.get("espera")):
            espera = _esperan(dato.get("espera"))
            if dato["turno"] == negado and como in ("cortado", "fallo"):
                continue                           # decir que no a una cosa no arregla lo demas
            como = "fallo" if any(isinstance(e, dict) and e.get("t") == "fin" and e.get("como") == "fallo" for e in dato["ev"]) else "permiso" if espera else ""
    return Quedo(como, tuple(x["ve"] for x in espera), tuple(dict.fromkeys(no)), iba if como in ("cortado", "fallo") else "")


def consta_pedido(chat: str, turno: str) -> bool:
    """Si en su hoja esta lo que se pidio en ese turno. Sin poder leerla, se da por que si: no se ofrece como no empezado."""
    try:
        crudo = lugar.insiste(lambda: ruta(chat).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, UnicodeDecodeError):
        return True
    suyo = json.dumps(turno)
    return any(f'"turno": {suyo}, "dicho": ' in linea for linea in crudo.splitlines())


@dataclass
class Turno:
    """Un turno segun la hoja. Sin `eventos` (None), no consta como acabo; `corte` dice que es lo ultimo que consta: si se dijo que
    «si» o que «no» a algo, o que se «iba» a cambiar."""
    turno: str
    cuando: object = None
    dicho: str = ""
    eventos: list | None = None
    corte: tuple[str, str] = ("", "")


def lee(chat: str) -> tuple[dict[str, Turno], Quedo]:
    """Los turnos, del primero al ultimo, y en que punto quedo el encargo."""
    try:
        crudo = lugar.insiste(lambda: ruta(chat).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, Quedo("espera")
    except (OSError, UnicodeDecodeError):
        raise Fallo("No he podido leer lo guardado de este chat.", "TRABAJO_ILEGIBLE", 500) from None
    sale: dict[str, Turno] = {}
    for linea in crudo.splitlines():
        try:
            dato = json.loads(linea)
        except ValueError:
            continue                              # una linea a medio escribir no tumba el chat
        if not isinstance(dato, dict) or not isinstance(dato.get("turno"), str):
            continue
        uno = sale.setdefault(dato["turno"], Turno(dato["turno"], dato.get("t")))
        espero = sale.get("tu_cola") if dato["turno"] != "tu_cola" else None
        if espero:
            espero.eventos = []                    # ya no espera: o le ha llegado el turno, o se le dijo algo mas
            if dato.get("dicho") == espero.dicho:
                sale.pop("tu_cola")
        if dato.get("dicho"):
            uno.dicho = str(dato["dicho"])
        if dato.get("contesta"):
            uno.corte = ("si" if dato.get("si") else "no", dato["contesta"])
        if dato.get("va") and ("si", dato["va"]) != uno.corte:
            uno.corte = ("iba", dato["va"])
        if isinstance(dato.get("ev"), list):
            uno.eventos = [e for e in dato["ev"] if isinstance(e, dict) and e.get("t")]
    return sale, segun(crudo)


def pedidos(chat: str) -> int:
    """Cuantas cosas se han pedido en ese chat."""
    try:
        return sum(1 for t in lee(chat)[0].values() if t.dicho and t.turno != "tu_cola")
    except Fallo:
        return 0                                   # sin su hoja se dice lo demas
