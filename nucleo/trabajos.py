"""Los chats de «Trabajar» y las carpetas donde se ordenan: la lista (trabajos.json), sin lo hablado.

Un chat es un trabajo: guarda lo que se pidio, lo que LIV hizo y lo que contesto, y sigue ahi aunque LIV se cierre. Lo de un
chat no llega a otro: cada uno tiene su propia conversacion con Claude (coordinador.py), y al retomarlo se le cuenta lo suyo y
nada mas. Una carpeta puede ser la de un proyecto apuntado en LIV; entonces tambien se le dice cual es.

Lo que pasa en cada uno esta en su archivo (hoja.py), y como se ensena, en trabajos_vista.py.
"""
from __future__ import annotations

import re
import time
import uuid

from . import agenda, hoja, lugar, proyectos
from .errores import Fallo

NOMBRE, TITULO = 60, 70
CARPETAS, CHATS, PEDIDOS = 200, 2000, 500


# ───── La lista ───────────────────────────────────────────────────────────

def _todo() -> dict:
    got = lugar.lee(lugar.TRABAJOS, {})
    filas = lambda cual: [x for x in got.get(cual) or [] if isinstance(x, dict) and x.get("id")]      # noqa: E731
    de_fuera = got.get("pedidos")
    return {"carpetas": filas("carpetas"), "chats": filas("chats"), **({"pedidos": de_fuera} if isinstance(de_fuera, dict) and de_fuera else {})}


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
    return bool(hoja.ES.fullmatch(str(chat or ""))) and any(c["id"] == chat for c in _todo()["chats"])


def fila(chat: str) -> dict:
    return _de(_todo()["chats"], chat, "Ese chat")


def _cambia(chat: str, **lo) -> None:
    with hoja.CERROJO:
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
    son = [c["id"] for c in carpetas if (c.get("proyecto") or proyectos.ID_DELANTE.match(c["nombre"]))
           and proyectos._seguidas(proyectos._palabras(proyectos.ID_DELANTE.sub("", c["nombre"]) or c["nombre"]), dichas)]
    return son[0] if len(son) == 1 else ""


def carpeta_de(nombre: str) -> str:
    """La carpeta de un proyecto dicho por su nombre: la que haya, o una nueva si es un proyecto apuntado. Si no, ninguna."""
    if not nombre:
        return ""
    with hoja.CERROJO:
        suyo, carpetas = agenda._plano(nombre), _todo()["carpetas"]
        una = next((c["id"] for c in carpetas if agenda._plano(c["nombre"]) == suyo), "") or _nombrada(nombre, carpetas)
        if una or not any(suyo in (agenda._plano(p["nombre"]), agenda._plano(p["codigo"])) for p in proyectos._todo()["proyectos"]):
            return una
        try:
            return carpeta_nueva(nombre)
        except Fallo:
            return ""


def de_pedido(pedido: str) -> str:
    """El chat que se hizo para algo pedido desde la tablet (nucleo/para_pc.py), aunque ya se haya borrado. Vacio, si no se ha hecho."""
    return str(_todo().get("pedidos", {}).get(pedido) or "")


def nuevo(dicho, carpeta: str = "", programa: str = "", nombre: str = "", pedido: str = "") -> dict:
    """Un chat para lo que se acaba de pedir. Sin carpeta dicha, va a la del proyecto que nombre, si la hay. `pedido`: si viene de la
    tablet, cual es; se escribe a la vez que el chat, para que no se le haga otro."""
    with hoja.CERROJO:
        todo = _todo()
        if len(todo["chats"]) >= CHATS:
            raise Fallo("Hay demasiados chats guardados. Borra alguno que ya no uses.", "TRABAJOS_LLENO", 409)
        ids = {c["id"] for c in todo["carpetas"]}
        if carpeta not in ids:
            carpeta = _nombrada(dicho, todo["carpetas"])
        ahora = int(time.time())
        chat = {"id": "t_" + uuid.uuid4().hex[:12], "titulo": nombre or titulo_de(dicho), "carpeta": carpeta, "programa": programa,
                "creado": ahora, "tocado": ahora, "usd": 0.0}
        if pedido:
            chat["pedido"] = pedido
            todo["pedidos"] = dict([*todo.get("pedidos", {}).items(), (pedido, chat["id"])][-PEDIDOS:])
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


def de_la_tablet(chat: str) -> bool:
    """Si se hizo para algo pedido desde la tablet a este PC (nucleo/para_pc.py)."""
    try:
        return bool(fila(chat).get("pedido"))
    except Fallo:
        return False


def pon_programa(chat: str, cual: str) -> None:
    _cambia(chat, programa=cual)


# ───── Lo que acaba en un chat ────────────────────────────────────────────


def acaba(chat: str, turno: str, eventos: list, espera=()) -> None:
    """`espera`: lo que se queda esperando un clic. Acabar el turno no es acabar lo que se pidio. Vuelve cuando esta en el disco
    de verdad: solo entonces se puede retirar el encargo."""
    hoja.acaba(chat, turno, eventos, espera)
    try:
        toca(chat, next((float(e.get("usd") or 0.0) for e in reversed(eventos) if e.get("t") == "fin"), 0.0))
    except (OSError, Fallo):
        pass                                       # la lista de chats es otra cosa: como acabo ya consta


def toca(chat: str, usd: float = 0.0) -> None:
    with hoja.CERROJO:
        if hay(chat):
            _cambia(chat, tocado=int(time.time()), usd=round(float(fila(chat).get("usd") or 0.0) + usd, 5))


def llega(chat: str, eventos: list, usd: float = 0.0, cual: str = "") -> None:
    """Algo que acaba fuera de un turno: un modelo encargado aparte. `usd`: lo que ha costado. `cual`: si se dice, solo se apunta
    una vez, aunque LIV se cierre y lo vuelva a contar."""
    turno = "tu_" + (cual or uuid.uuid4().hex)
    if cual and turno in hoja.lee(chat)[0]:
        return
    hoja.suma(chat, {"turno": turno, "dicho": "", "ev": hoja.resume(eventos)})
    toca(chat, usd)



# ───── Ordenarlos ─────────────────────────────────────────────────────────

def _texto(dicho, tope: int, que: str) -> str:
    llano = " ".join(str(dicho or "").split())[:tope]
    if not llano:
        raise Fallo(f"Escribe un nombre para {que}.", "TRABAJO_SIN_NOMBRE", 400)
    return llano


def _libre(carpetas: list, nombre: str, menos: str = "") -> None:
    if any(agenda._plano(c["nombre"]) == agenda._plano(nombre) and c["id"] != menos for c in carpetas):
        raise Fallo(f"Ya tienes una carpeta «{nombre}».", "CARPETA_REPETIDA", 409)


def carpeta_nueva(nombre, proyecto: int = 0) -> str:
    """Una carpeta. Si se llama como un proyecto apuntado, o se dice cual, queda unida a el y lleva su ID delante."""
    with hoja.CERROJO:
        todo, nombre = _todo(), _texto(nombre, NOMBRE, "la carpeta")
        if len(todo["carpetas"]) >= CARPETAS:
            raise Fallo("Hay demasiadas carpetas.", "CARPETAS_LLENO", 409)
        suyo = agenda._plano(nombre)
        p = next((p for p in proyectos._todo()["proyectos"] if p["id"] == proyecto or not proyecto and suyo in (agenda._plano(p["nombre"]), agenda._plano(p["codigo"]))), None)
        if p:
            nombre = (proyectos.con_id(p["nombre"])[0] or p["nombre"])[:NOMBRE].strip()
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
    with hoja.CERROJO:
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
                lugar.insiste(lambda: hoja.ruta(cual).unlink(missing_ok=True))
            except OSError:
                raise Fallo("El chat ya no sale en la lista, pero su archivo sigue en el disco: otro programa lo tiene abierto.", "TRABAJOS_DISCO", 500) from None
    return {"id": cual}
