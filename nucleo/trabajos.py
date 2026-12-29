"""Los chats de «Trabajar», cada uno con lo suyo, y las carpetas donde se ordenan.

Un chat es un trabajo: guarda lo que se pidio, lo que LIV hizo y lo que contesto, y sigue ahi aunque LIV se cierre. Lo de un
chat no llega a otro: cada uno tiene su propia conversacion con Claude (servidor.Liv.agente), y al retomarlo se le cuenta lo
suyo y nada mas. Una carpeta puede ser la de un proyecto apuntado en LIV; entonces tambien se le dice cual es.

En el disco hay una lista (trabajos.json: carpetas y chats, sin lo hablado) y un archivo por chat, al que solo se anade. De
cada turno se escribe primero lo pedido y al acabar lo que paso: si LIV se cierra a mitad, se nota y se dice.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from . import agenda, diario, lugar, programas, proyectos, sesion
from .errores import Fallo

NOMBRE, TITULO = 60, 70
CARPETAS, CHATS = 200, 2000
ENSENA = 40                        # turnos que se ven al abrir un chat; los de antes, si se piden
RECUERDA, TROZO = 8, 600           # lo que se le cuenta a Claude al retomarlo: turnos, y letras de cada cosa dicha
LARGO = 20_000                     # letras que se guardan de una respuesta
ES = re.compile(r"t_[0-9a-f]{12}")
CORTADO = "LIV se cerró a mitad de esto. Mira cómo quedó antes de volver a pedirlo."
ESPERA_SITIO = "En cola: empieza solo cuando acabe otro trabajo. Si LIV se cierra antes, lo guardo y al abrirla te pregunto."
SIN_GUARDAR = "En cola: empieza solo cuando acabe otro trabajo. No he podido guardarlo en el disco: si LIV se cierra antes, pídelo otra vez."
SE_QUEDO = "Estaba en cola y no llegó a empezar. Pulsa «Empezar», o escríbeme aquí si quieres cambiar algo."
NO_EMPEZO = "No llegó a empezar. Pídelo otra vez."
SIN_CLIC = "Esperaba tu permiso para «{}» y LIV se cerró antes de que contestaras: no se hizo. Pulsa «Volver a prepararlo» y te lo enseño otra vez, con todo como esté ahora."
Y_ESPERABA = "Además esperaba tu permiso para «{}»: eso no se hizo."
SIN_REGISTRAR = ("No he podido guardar en el disco cómo acabó esto. Lo vuelvo a intentar sola mientras LIV siga abierta. Si la cierras antes, saldrá «sin acabar», "
                 "con lo que pediste y sus fotos.")
RECHAZADO = "Dijiste que no a «{}»: no se hizo."
APROBADO = "Dijiste que sí a «{}» y LIV se cerró antes de acabar: puede estar hecho, o a medias. Mira cómo quedó antes de volver a pedirlo."
IBA = "LIV se cerró a mitad de esto. Lo último que iba a hacer es «{}»: puede estar hecho, o a medias. Mira cómo quedó antes de volver a pedirlo."
_CERROJO = threading.RLock()


# ───── La lista ───────────────────────────────────────────────────────────

def _todo() -> dict:
    got = lugar.lee(lugar.TRABAJOS, {})
    filas = lambda cual: [x for x in got.get(cual) or [] if isinstance(x, dict) and x.get("id")]      # noqa: E731
    return {"carpetas": filas("carpetas"), "chats": filas("chats")}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.TRABAJOS, {"v": 1, **todo})
    except OSError:
        raise Fallo("No he podido guardar tus chats de trabajo en el disco.", "TRABAJOS_DISCO", 500) from None


def _de(filas: list, cual, que: str) -> dict:
    hay = next((x for x in filas if x["id"] == cual), None)
    if hay is None:
        raise Fallo(f"{que} ya no está.", "TRABAJO_NADA", 404)
    return hay


def hay(chat) -> bool:
    return bool(ES.fullmatch(str(chat or ""))) and any(c["id"] == chat for c in _todo()["chats"])


def fila(chat: str) -> dict:
    return _de(_todo()["chats"], chat, "Ese chat")


def _cambia(chat: str, **lo) -> None:
    with _CERROJO:
        todo = _todo()
        _de(todo["chats"], chat, "Ese chat").update(lo)
        _guarda(todo)


# «Oye LIV, por favor, necesito limpiar el plano» se llama «Limpiar el plano»: fuera lo que no dice nada.
RODEO = re.compile(r"^¿?(?:(?:hola|oye|buen[oa]s(?: d[ií]as| tardes| noches)?|ok|vale|ya|liv|alpha|por ?fa(?:vor)?|necesito(?! que)|quiero(?! que)|"
                   r"me gustar[ií]a(?! que)|puedes|podr[ií]as|consulta|vamos a(?= \w+[aei]r\b))\b[\s,.:;!¡¿?]*)+", re.I)


def titulo_de(dicho) -> str:
    """Un nombre corto a partir de lo primero que se pide. La persona lo puede cambiar."""
    llano = " ".join(str(dicho or "").split())
    corto = RODEO.sub("", llano).strip(" .,:;¡!") or llano.strip(" .,:;¡!")
    corto = re.split(r"(?<=\w{3})[.;:!]\s|(?<=\w\?)\s", corto)[0]
    if corto.endswith("?") and "¿" not in corto:
        corto = "¿" + corto                                    # se fue con el «oye LIV, ¿»
    if len(corto) > 48:
        corto = corto[:48].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"
    return re.sub(r"^¿?\w", lambda m: m[0].upper(), corto) if corto.strip("¿? ") else "Trabajo nuevo"


def _nombrada(dicho, carpetas: list) -> str:
    """La carpeta de proyecto que se nombra al pedir algo, con su ID o sin el. Si encajan varias, ninguna: no se adivina."""
    dichas = proyectos._palabras(dicho)
    son = [c["id"] for c in carpetas if c.get("proyecto")
           and proyectos._seguidas(proyectos._palabras(proyectos.ID_DELANTE.sub("", c["nombre"]) or c["nombre"]), dichas)]
    return son[0] if len(son) == 1 else ""


def carpeta_de(nombre: str) -> str:
    """La carpeta de un proyecto dicho por su nombre: la que haya, o una nueva si es un proyecto apuntado. Si no, ninguna."""
    if not nombre:
        return ""
    with _CERROJO:
        suyo, carpetas = agenda._plano(nombre), _todo()["carpetas"]
        una = next((c["id"] for c in carpetas if agenda._plano(c["nombre"]) == suyo), "") or _nombrada(nombre, carpetas)
        if una or not any(suyo in (agenda._plano(p["nombre"]), agenda._plano(p["codigo"])) for p in proyectos._todo()["proyectos"]):
            return una
        try:
            return carpeta_nueva(nombre)
        except Fallo:
            return ""


def nuevo(dicho, carpeta: str = "", programa: str = "", nombre: str = "") -> dict:
    """Un chat para lo que se acaba de pedir. Sin carpeta dicha, va a la del proyecto que nombre, si la hay."""
    with _CERROJO:
        todo = _todo()
        if len(todo["chats"]) >= CHATS:
            raise Fallo("Hay demasiados chats guardados. Borra alguno que ya no uses.", "TRABAJOS_LLENO", 409)
        ids = {c["id"] for c in todo["carpetas"]}
        if carpeta not in ids:
            carpeta = _nombrada(dicho, todo["carpetas"])
        ahora = int(time.time())
        chat = {"id": "t_" + uuid.uuid4().hex[:12], "titulo": nombre or titulo_de(dicho), "carpeta": carpeta, "programa": programa,
                "creado": ahora, "tocado": ahora, "usd": 0.0}
        todo["chats"].append(chat)
        _guarda(todo)
        return chat


def programa(chat: str) -> str:
    try:
        return str(fila(chat).get("programa") or "")
    except Fallo:
        return ""


def titulo(chat: str) -> str:
    try:
        return str(fila(chat).get("titulo") or "")
    except Fallo:
        return ""


def pon_programa(chat: str, cual: str) -> None:
    _cambia(chat, programa=cual)


# ───── Lo que pasa en cada chat ───────────────────────────────────────────

def _hoja(chat: str):
    if not ES.fullmatch(str(chat or "")):
        raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
    return lugar.CHATS / f"{chat}.jsonl"


def _suma(chat: str, linea: dict, firme: bool = False) -> None:
    """`firme`: no se sigue hasta que este en el disco de verdad, por si se va la luz."""
    with _CERROJO:
        hoja = _hoja(chat)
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
        _suma(chat, {"turno": turno, "dicho": str(dicho or "")[:LARGO], **({"espera": _esperan(espera)} if espera else {})}, firme=True)
    except OSError:
        raise Fallo("No he podido guardar este chat en el disco, y no empiezo sin guardarlo.", "TRABAJOS_DISCO", 500) from None


def contesta(chat: str, turno: str, propuesta: dict, si: bool) -> None:
    """Lo que la persona ha pulsado en una tarjeta, antes de hacerlo: si LIV se cierra mientras se hace, no puede parecer que
    seguia esperando, ni que acabo. Es de esa propuesta y de ninguna mas: las otras siguen esperando."""
    try:
        _suma(chat, {"turno": turno, "contesta": str(propuesta.get("ve") or "")[:400], "propuesta": str(propuesta.get("id") or ""), "si": bool(si)}, firme=True)
    except OSError:
        if si:                                     # un «no» vale aunque no se pueda apuntar
            raise Fallo("No he podido guardar en el disco que lo has aprobado, y no lo hago sin guardarlo.", "TRABAJOS_DISCO", 500) from None


def va(chat: str, turno: str, ve: str) -> None:
    """Lo que se va a cambiar ahora mismo, antes de hacerlo: si LIV se cierra ahi, consta que pudo llegar a hacerse."""
    try:
        _suma(chat, {"turno": turno, "va": str(ve or "")[:400]}, firme=True)
    except OSError:
        raise Fallo(sesion.NO_LO_HAGO, "TRABAJOS_DISCO", 500) from None


def consta_pedido(chat: str, turno: str) -> bool:
    """Si en su hoja esta lo que se pidio en ese turno. Sin poder leerla, se da por que si: no se ofrece como no empezado."""
    try:
        crudo = lugar.insiste(lambda: _hoja(chat).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, UnicodeDecodeError):
        return True
    suyo = json.dumps(turno)
    return any(f'"turno": {suyo}, "dicho": ' in linea for linea in crudo.splitlines())


def en_cola(chat: str, dicho: str) -> None:
    """Lo pedido, que empezara cuando quepa. Mientras no haya nada detras, es que no ha empezado; como esta, lo sabe la cola."""
    _suma(chat, {"turno": "tu_cola", "dicho": str(dicho or "")[:LARGO], "ev": [{"t": "nota", "d": NO_EMPEZO}]})


def como_acabo(chat: str) -> str:
    """En que punto quedo lo ultimo que se le pidio a un chat: «espera» (en la cola, sin empezar), «cortado» (empezo y no
    consta que acabara), «fallo», «permiso» (termino el turno, pero lo que preparo esperaba un clic) o vacio si acabo. Lo
    pedido, y cada clic, se apuntan antes de hacer nada: por eso «espera» y «permiso» son seguros."""
    return como_quedo(chat).como


@dataclass(frozen=True)
class Quedo:
    """En que punto quedo el encargo de un chat, segun su hoja."""
    como: str
    espera: tuple[str, ...] = ()                   # las propuestas que esperaban un clic y siguen sin contestar
    no: tuple[str, ...] = ()                       # a las que la persona dijo que no en este encargo
    iba: str = ""                                  # lo ultimo que se fue a cambiar


def como_quedo(chat: str) -> Quedo:
    try:
        return _segun(lugar.insiste(lambda: _hoja(chat).read_text(encoding="utf-8")))
    except FileNotFoundError:
        return Quedo("espera")
    except (OSError, UnicodeDecodeError):
        return Quedo("cortado")                    # no se sabe: que lo mire la persona


def _segun(crudo: str) -> Quedo:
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


def _resume(eventos: list) -> list:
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


def acaba(chat: str, turno: str, eventos: list, espera=()) -> None:
    """`espera`: lo que se queda esperando un clic. Acabar el turno no es acabar lo que se pidio. Vuelve cuando esta en el disco
    de verdad: solo entonces se puede retirar el encargo."""
    fin = next((e for e in reversed(eventos) if e.get("t") == "fin"), {})
    _suma(chat, {"turno": turno, "ev": _resume(eventos), **({"espera": _esperan(espera)} if espera else {})}, firme=True)
    try:
        toca(chat, float(fin.get("usd") or 0.0))
    except (OSError, Fallo):
        pass                                       # la lista de chats es otra cosa: como acabo ya consta


def toca(chat: str, usd: float = 0.0) -> None:
    with _CERROJO:
        if hay(chat):
            _cambia(chat, tocado=int(time.time()), usd=round(float(fila(chat).get("usd") or 0.0) + usd, 5))


def llega(chat: str, eventos: list, usd: float = 0.0) -> None:
    """Algo que acaba fuera de un turno: un modelo encargado aparte. `usd`: lo que ha costado."""
    _suma(chat, {"turno": "tu_" + uuid.uuid4().hex, "dicho": "", "ev": _resume(eventos)})
    toca(chat, usd)


def turnos(chat: str, marcha: str = "", cola: str = "", faltan: dict | None = None) -> list[dict]:
    """Todos, del primero al ultimo. `marcha`: el que esta en curso, que lo cuenta la sesion y aqui no sale. `cola`: que se
    dice de lo que se puso en la cola y no ha empezado, o de lo que esperaba un clic cuando LIV se cerro. `faltan`: lo que paso
    en los turnos que el disco no ha dejado escribir."""
    fila(chat)
    try:
        crudo = lugar.insiste(lambda: _hoja(chat).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError):
        raise Fallo("No he podido leer lo guardado de este chat.", "TRABAJO_ILEGIBLE", 500) from None
    sale: dict[str, dict] = {}
    for linea in crudo.splitlines():
        try:
            dato = json.loads(linea)
        except ValueError:
            continue                              # una linea a medio escribir no tumba el chat
        if not isinstance(dato, dict) or not isinstance(dato.get("turno"), str):
            continue
        uno = sale.setdefault(dato["turno"], {"t": dato.get("t"), "turno": dato["turno"], "dicho": "", "eventos": None})
        espero = sale.get("tu_cola") if dato["turno"] != "tu_cola" else None
        if espero:
            espero["eventos"] = []                 # ya no espera: o le ha llegado el turno, o se le dijo algo mas
            if dato.get("dicho") == espero["dicho"]:
                sale.pop("tu_cola")
        if dato.get("dicho"):
            uno["dicho"] = str(dato["dicho"])
        if dato.get("contesta"):
            uno["corto"] = (APROBADO if dato.get("si") else RECHAZADO).format(dato["contesta"])
            uno["dijo_si"] = dato["contesta"] if dato.get("si") else ""
        if dato.get("va") and dato["va"] != uno.get("dijo_si"):
            uno["corto"] = IBA.format(dato["va"])
        if isinstance(dato.get("ev"), list):
            uno["eventos"] = [e for e in dato["ev"] if isinstance(e, dict) and e.get("t")]
    if marcha and marcha not in sale:
        sale.pop("tu_cola", None)                  # acaba de empezar y aun no esta apuntado
    elif cola and "tu_cola" in sale and sale["tu_cola"]["eventos"]:
        sale["tu_cola"]["eventos"] = [{"t": "nota", "d": cola}]
    sale.pop(marcha, None)
    todos = list(sale.values())
    for u in todos:
        if u["eventos"] is None and u["turno"] in (faltan or {}):
            u["eventos"] = _resume(faltan[u["turno"]])
        if u["eventos"] is None:
            u["eventos"] = [{"t": "nota", "d": u.get("corto") or CORTADO}]
    quedo = _segun(crudo)
    if cola and todos and quedo.como != "espera":
        todos[-1]["eventos"] = [*todos[-1]["eventos"], {"t": "nota", "d": cola}]
    return [{k: u[k] for k in ("t", "turno", "dicho", "eventos")} for u in todos]


def rastro(chat: str) -> str:
    """Lo que se le cuenta a Claude al retomar un chat: de que carpeta es, que se pidio al principio y lo ultimo."""
    try:
        suyo = fila(chat)
        todos = [t for t in turnos(chat, marcha="") if t["dicho"] or t["eventos"]]
    except Fallo:
        return ""
    corta = lambda texto: texto if len(texto) <= TROZO else texto[:TROZO - 1] + "…"        # noqa: E731
    partes = []
    carpeta = next((c for c in _todo()["carpetas"] if c["id"] == suyo.get("carpeta")), None)
    if carpeta:
        partes.append(f"Está en la carpeta «{carpeta['nombre']}»" + (", que es de su proyecto con ese nombre." if carpeta.get("proyecto") else "."))
    if len(todos) > RECUERDA and todos[0]["dicho"]:
        partes.append("Empezó pidiendo: " + corta(todos[0]["dicho"]))
    for t in todos[-RECUERDA:]:
        # Un turno que solo es lo pedido es el que empieza ahora: se le dice aparte.
        if t["eventos"][:1] == [{"t": "nota", "d": CORTADO}] and t is todos[-1]:
            continue
        hizo = [e["ve"] + ("" if e.get("ok") else " (falló)") for e in t["eventos"] if e["t"] == "accion"]
        dijo = " ".join(" ".join(e["d"] for e in t["eventos"] if e["t"] == "texto").split())
        lineas = ([f"Persona: {corta(t['dicho'])}"] if t["dicho"] else []) + ([f"Hiciste: {corta('; '.join(hizo))}"] if hizo else []) \
            + ([f"LIV: {corta(dijo)}"] if dijo else [])
        if lineas:
            partes.append("\n".join(lineas))
    return "\n".join(partes)


# ───── Lo que ve la ventana ───────────────────────────────────────────────

def _cuando(t) -> str:
    try:
        m = datetime.fromtimestamp(float(t))
    except (TypeError, ValueError, OSError, OverflowError):
        return ""
    lejos = (date.today() - m.date()).days
    if lejos <= 0:
        return f"{m:%H:%M}"
    if lejos == 1:
        return "ayer"
    return diario.DIAS[m.weekday()] if lejos < 7 else f"{m.day} {diario.MESES[m.month - 1][:3]}" + ("" if m.year == date.today().year else f" {m.year}")


def _nombre_programa(cual) -> str:
    p = programas.POR_ID.get(str(cual or ""))
    return p.nombre if p else ""


def vista(chat: dict, marcha=(), esperan=(), cola=(), quedan=(), cortados=(), esperaban=(), sin_guardar=()) -> dict:
    return {"id": chat["id"], "titulo": str(chat.get("titulo") or "Trabajo"), "carpeta": str(chat.get("carpeta") or ""),
            "programa": _nombre_programa(chat.get("programa")), "cuando": _cuando(chat.get("tocado")), "usd": round(float(chat.get("usd") or 0.0), 3),
            "como": "marcha" if chat["id"] in marcha else "espera" if chat["id"] in esperan else "cola" if chat["id"] in cola
            else "parada" if chat["id"] in quedan else "cortada" if chat["id"] in cortados else "sinclic" if chat["id"] in esperaban
            else "singuardar" if chat["id"] in sin_guardar else ""}


def resumen(chat: str) -> dict:
    """Lo que lleva un chat: lo gastado en Claude, cuando empezo y cuantas cosas se le han pedido."""
    suyo, pedidos = fila(chat), set()
    try:
        for linea in _hoja(chat).read_text(encoding="utf-8").splitlines():
            try:
                dato = json.loads(linea)
            except ValueError:
                continue
            if isinstance(dato, dict) and dato.get("dicho") and dato.get("turno") != "tu_cola":
                pedidos.add(str(dato.get("turno")))
    except (OSError, UnicodeDecodeError):
        pass                                       # sin su hoja se dice lo demas
    return {"usd": round(float(suyo.get("usd") or 0.0), 4), "empezo": _cuando(suyo.get("creado")), "veces": len(pedidos)}


def panel(marcha=(), esperan=(), cola=(), quedan=(), cortados=(), esperaban=(), sin_guardar=()) -> dict:
    todo = _todo()
    ids = {c["id"] for c in todo["carpetas"]}
    chats = [vista(c, marcha, esperan, cola, quedan, cortados, esperaban, sin_guardar) for c in sorted(todo["chats"], key=lambda c: -float(c.get("tocado") or 0))]
    for c in chats:
        if c["carpeta"] not in ids:
            c["carpeta"] = ""
    return {"carpetas": sorted(({"id": c["id"], "nombre": c["nombre"], "proyecto": bool(c.get("proyecto"))} for c in todo["carpetas"]),
                               key=lambda c: agenda._plano(c["nombre"])),
            "chats": chats, "danado": lugar.danado("TRABAJOS"),
            "proyectos": sorted({p["nombre"] for p in proyectos._todo()["proyectos"]}, key=agenda._plano)}


def abre(chat: str, marcha: str = "", entero: bool = False, cola: str = "", faltan: dict | None = None) -> dict:
    todos = turnos(chat, marcha, cola, faltan)
    van = todos if entero else todos[-ENSENA:]
    return {"id": chat, "turnos": [{"dicho": t["dicho"], "eventos": t["eventos"]} for t in van], "antes": len(todos) - len(van)}


# ───── Ordenarlos ─────────────────────────────────────────────────────────

def _texto(dicho, tope: int, que: str) -> str:
    llano = " ".join(str(dicho or "").split())[:tope]
    if not llano:
        raise Fallo(f"Escribe un nombre para {que}.", "TRABAJO_SIN_NOMBRE", 400)
    return llano


def _libre(carpetas: list, nombre: str, menos: str = "") -> None:
    if any(agenda._plano(c["nombre"]) == agenda._plano(nombre) and c["id"] != menos for c in carpetas):
        raise Fallo(f"Ya tienes una carpeta «{nombre}».", "CARPETA_REPETIDA", 409)


def carpeta_nueva(nombre) -> str:
    """Una carpeta. Si se llama como un proyecto apuntado, queda unida a el."""
    with _CERROJO:
        todo, nombre = _todo(), _texto(nombre, NOMBRE, "la carpeta")
        if len(todo["carpetas"]) >= CARPETAS:
            raise Fallo("Hay demasiadas carpetas.", "CARPETAS_LLENO", 409)
        suyo = agenda._plano(nombre)
        p = next((p for p in proyectos._todo()["proyectos"] if suyo in (agenda._plano(p["nombre"]), agenda._plano(p["codigo"]))), None)
        if p:
            nombre = p["nombre"][:NOMBRE]
        _libre(todo["carpetas"], nombre)
        una = {"id": "c_" + uuid.uuid4().hex[:12], "nombre": nombre, "proyecto": p["id"] if p else 0}
        todo["carpetas"].append(una)
        _guarda(todo)
        return una["id"]


def haz(dato: dict, ocupados=()) -> dict:
    """Lo que se ordena desde la ventana. Devuelve que se ha tocado. `ocupados`: los chats en los que se trabaja ahora."""
    que, cual = dato.get("hace"), str(dato.get("id") or "")
    if que == "carpeta":
        return {"carpeta": carpeta_nueva(dato.get("nombre"))}
    with _CERROJO:
        todo = _todo()
        if que == "carpeta_nombre":
            una = _de(todo["carpetas"], cual, "Esa carpeta")
            nombre = _texto(dato.get("nombre"), NOMBRE, "la carpeta")
            _libre(todo["carpetas"], nombre, cual)
            una["nombre"] = nombre
        elif que == "carpeta_borra":              # sus chats no se borran: se quedan sueltos
            _de(todo["carpetas"], cual, "Esa carpeta")
            todo["carpetas"] = [c for c in todo["carpetas"] if c["id"] != cual]
            for c in todo["chats"]:
                if c.get("carpeta") == cual:
                    c["carpeta"] = ""
        elif que == "titulo":
            _de(todo["chats"], cual, "Ese chat")["titulo"] = _texto(dato.get("titulo"), TITULO, "el chat")
        elif que == "mueve":
            a = str(dato.get("carpeta") or "")
            if a:
                _de(todo["carpetas"], a, "Esa carpeta")
            _de(todo["chats"], cual, "Ese chat")["carpeta"] = a
        elif que == "borra":
            _de(todo["chats"], cual, "Ese chat")
            if cual in ocupados:
                raise Fallo("Estoy trabajando en ese chat. Espera a que acabe, o pulsa «Parar».", "OCUPADA", 409)
            todo["chats"] = [c for c in todo["chats"] if c["id"] != cual]
        else:
            raise Fallo("Eso no se puede hacer con un chat.", "TRABAJO_QUE", 400)
        _guarda(todo)
        if que == "borra":
            try:
                lugar.insiste(lambda: _hoja(cual).unlink(missing_ok=True))
            except OSError:
                raise Fallo("El chat ya no sale en la lista, pero su archivo sigue en el disco: otro programa lo tiene abierto.", "TRABAJOS_DISCO", 500) from None
    return {"id": cual}
