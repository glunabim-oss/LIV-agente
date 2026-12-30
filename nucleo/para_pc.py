"""Lo que se pide desde la tablet y solo se puede hacer en el PC: AutoCAD, Revit, SketchUp, Office, sus carpetas.

Se apunta en el servidor y espera alli. El PC, que es quien llama siempre (nucleo/enlace.py), lo recoge cuando esta encendido con LIV
abierta, le hace su chat en «Trabajar» y lo empieza. La lista (para-pc.json) la comparten los dos, asi que en la tablet se ve en que va.

Que ninguno se haga dos veces, aunque se corte la red, se cierre LIV o haya dos PC enlazados:
  lo da el servidor, y a uno solo (`coge`). El mismo PC puede volver a preguntarlo: se le da igual, por si no le llego la respuesta
  en el PC, el pedido y su chat se escriben juntos (trabajos.nuevo): uno que ya tiene chat no estrena otro, aunque se haya borrado
  a partir de ahi es un encargo como los demas (cola.py): se guarda entero antes de empezar y no se repite solo
Que algo cambie un plano o un modelo se aprueba en el PC, como siempre: desde aqui no se aprueba nada de alli.
"""
from __future__ import annotations

import base64
import hashlib
import re
import threading
import time
import uuid
from collections.abc import Callable

from . import hoja, lugar, programas, taller, trabajos
from .errores import Fallo

CERROJO = threading.RLock()
ES = re.compile(r"p_[0-9a-f]{12}")
CABEN, GUARDA = 30, 40           # los que pueden estar esperando, y los acabados que se siguen viendo
LARGO, DICE, FOTOS = 6000, 1500, 8
CADUCA = 7 * 86400               # uno de hace mas de una semana no se empieza solo al encender el PC
ACABADOS = ("hecho", "borrado")
SIN_EMPEZAR = ("espera", "cogido")
ALLI = ("cogido", "cola", "marcha", "clic")       # lo tiene el PC: desde aqui ya no se quita
# Como se llama en la lista de chats del PC, y como se cuenta aqui.
DE_CHAT = {"marcha": "marcha", "espera": "clic", "cola": "cola", "parada": "parada", "nocabe": "parada", "cortada": "cortada", "sinclic": "sinclic", "singuardar": "marcha", "": "hecho"}
VE = {"cogido": "Tu PC lo ha cogido", "cola": "En cola en tu PC", "marcha": "Tu PC lo está haciendo", "clic": "Espera tu clic en el PC",
      "parada": "Tu PC no llegó a empezarlo: pulsa «Empezar» en su chat, en el PC", "cortada": "No acabó en tu PC: mira en su chat cómo quedó",
      "sinclic": "Esperaba tu clic y LIV se cerró: no se hizo. En su chat del PC se prepara otra vez", "hecho": "Terminado", "borrado": "Borraste su chat en el PC"}
SE_CUENTA = ("clic", "parada", "cortada", "sinclic", "hecho")
NOTA = ("[Esto te lo ha pedido desde la tablet y puede no estar delante de este PC. Averigua tú lo que puedas, buscando el archivo o abriendo el programa, antes de preguntar. "
        "Si falta algo sin lo que no se puede seguir, haz lo demás y dilo en una frase al acabar: lo leerá en la tablet. Lo que cambie sus planos, sus modelos o sus datos "
        "espera su clic en este PC, como siempre.]")
NO_ES_AQUI = "Esto ya es tu PC: pídemelo directamente."


def _todo() -> dict:
    got = lugar.lee(lugar.PARA_PC, {})
    filas = got.get("pedidos") if isinstance(got, dict) else None
    return {"pedidos": [x for x in filas or [] if isinstance(x, dict) and ES.fullmatch(str(x.get("id") or "")) and isinstance(x.get("que"), str)]}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.PARA_PC, {"v": 1, **todo})
    except OSError:
        raise Fallo("No he podido guardar lo que pides para tu PC. Mira si queda sitio en el disco.", "PARA_PC_DISCO", 500) from None


def _uno(todo: dict, cual) -> dict:
    hay = next((x for x in todo["pedidos"] if x["id"] == cual), None)
    if hay is None:
        raise Fallo("Ese pedido ya no está.", "PARA_PC_NO", 404)
    return hay


def _viejo(x: dict) -> bool:
    return time.time() - float(x.get("puesto") or 0) > CADUCA


# ───── En el servidor: pedirlo, quitarlo y darselo a un PC ────────────────

def pide(que, titulo="", programa="", proyecto="", fotos=()) -> dict:
    if not lugar.nube():
        raise Fallo(NO_ES_AQUI, "PARA_PC_AQUI", 409)
    que = str(que or "").strip()
    if not que:
        raise Fallo("Dime qué tiene que hacer tu PC.", "PARA_PC_NADA", 400)
    if len(que) > LARGO:
        raise Fallo(f"Es demasiado largo: como mucho {LARGO} letras.", "PARA_PC_LARGO", 400)
    programa = str(programa or "").strip().lower()
    with CERROJO:
        todo = _todo()
        if sum(x.get("como") == "espera" for x in todo["pedidos"]) >= CABEN:
            raise Fallo("Ya hay demasiadas cosas esperando a tu PC. Quita alguna, o enciéndelo.", "PARA_PC_LLENO", 409)
        van = []
        for f in list(fotos)[:FOTOS]:
            huella = hashlib.sha256(f["datos"]).hexdigest()
            if not (lugar.PARA_PC_FOTOS / huella).is_file():
                lugar.pon(lugar.PARA_PC_FOTOS / huella, f["datos"])
            van.append({"nombre": f["nombre"], "tipo": f["tipo"], "huella": huella})
        ahora = time.time()
        x = {"id": "p_" + uuid.uuid4().hex[:12], "que": que, "titulo": " ".join(str(titulo or "").split())[:trabajos.NOMBRE] or trabajos.titulo_de(que),
             "programa": programa if programa in taller.OFICIO else "", "proyecto": " ".join(str(proyecto or "").split())[:200], "fotos": van,
             "puesto": ahora, "cuando": ahora, "como": "espera", "dice": ""}
        viejos = [y["id"] for y in todo["pedidos"] if y.get("como") in ACABADOS][:-GUARDA]
        todo["pedidos"] = [y for y in todo["pedidos"] if y["id"] not in viejos] + [x]
        _guarda(todo)
        _barre(todo)
        return x


def quita(cual) -> dict:
    with CERROJO:
        todo = _todo()
        x = _uno(todo, cual)
        if not _se_quita(x):
            raise Fallo("Ya lo tiene tu PC: para pararlo, hazlo en su chat, allí.", "PARA_PC_ALLI", 409)
        todo["pedidos"].remove(x)
        _guarda(todo)
        _barre(todo)
        return x


def _se_quita(x: dict) -> bool:
    """Lo que tiene el PC no se borra bajo sus pies, salvo que lleve un dia sin decir nada."""
    return x.get("como") not in ALLI or time.time() - float(x.get("cuando") or 0) > 86400


def _barre(todo: dict) -> None:
    """Las fotos de los que ya tiene el PC, o ya no estan."""
    usadas = {f.get("huella") for x in todo["pedidos"] if x.get("como") in SIN_EMPEZAR for f in x.get("fotos") or []}
    try:
        for foto in lugar.PARA_PC_FOTOS.glob("*") if lugar.PARA_PC_FOTOS.is_dir() else ():
            if foto.name not in usadas:
                foto.unlink(missing_ok=True)
    except OSError:
        pass


def coge(cual, por: str) -> dict:
    """Un PC lo quiere hacer. Se le da a uno solo; a ese mismo, las veces que lo pida mientras no conste que lo ha empezado."""
    with CERROJO:
        todo = _todo()
        x = _uno(todo, cual)
        if x.get("como") == "espera" and _viejo(x):
            raise Fallo("Ese pedido es de hace más de una semana: que lo pida otra vez.", "PARA_PC_VIEJO", 409)
        if x.get("como") == "espera":
            x.update(como="cogido", por=por, cuando=time.time())
            _guarda(todo)
        elif x.get("como") != "cogido" or x.get("por") != por:
            raise Fallo("Ese pedido ya lo tiene un PC.", "PARA_PC_YA", 409)
        fotos, faltan = [], 0
        for f in x.get("fotos") or []:
            try:
                fotos.append({"nombre": f["nombre"], "tipo": f["tipo"], "datos": base64.b64encode((lugar.PARA_PC_FOTOS / f["huella"]).read_bytes()).decode("ascii")})
            except (OSError, KeyError, TypeError):
                faltan += 1
        return {**{k: x[k] for k in ("id", "que", "titulo", "programa", "proyecto")}, "fotos": fotos, "faltan": faltan}


# ───── En el PC: recogerlo, y contar como va ──────────────────────────────

def recoge(coge: Callable[[str], dict], lanza: Callable[[list[dict]], object], cabe: Callable[[], bool], sin_empezar: Callable[[str], bool]) -> list[str]:
    """Los que esperan, segun quepan: el que no cabe se queda en el servidor, y alli se puede quitar. Da los titulos de los que empieza."""
    empezados: list[str] = []
    if lugar.nube() or lugar.danado("TRABAJOS") or lugar.ajustes().get("recoge_pedidos") is False:
        return empezados
    with CERROJO:
        van = [x for x in _todo()["pedidos"] if x.get("como") in SIN_EMPEZAR]
    for x in van:
        if not cabe():
            break
        chat = trabajos.de_pedido(x["id"])
        if chat and not (trabajos.hay(chat) and sin_empezar(chat)) or x["como"] == "espera" and _viejo(x):
            continue                               # ya es cosa de su chat, o de hace demasiado
        try:
            got = coge(x["id"])
        except Fallo as fallo:
            if fallo.code in ("PARA_PC_NO", "PARA_PC_YA", "PARA_PC_VIEJO"):
                continue
            raise
        try:
            que, titulo = str(got["que"]), str(got["titulo"])
            fotos = [{"nombre": str(f["nombre"]), "tipo": str(f["tipo"]), "datos": base64.b64decode(f["datos"], validate=True)} for f in got["fotos"]]
            programa = str(got["programa"]) if got["programa"] in taller.OFICIO else ""
        except (KeyError, TypeError, ValueError):
            raise Fallo("Lo que ha llegado del servidor no viene entero.", "SERVIDOR_OTRO", 502) from None
        chat = chat or trabajos.nuevo(que, trabajos.carpeta_de(str(got.get("proyecto") or "")), programa, titulo, x["id"])["id"]
        nota = NOTA + (" [Mandó alguna imagen más que no ha llegado: díselo.]" if got.get("faltan") else "")
        lanza([{"chat": chat, "titulo": titulo, "que": que, "fotos": fotos, "nota": nota}])
        _pon(x["id"], "cola", "")
        empezados.append(titulo)
    return empezados


def _pon(cual: str, como: str, dice: str, usd: float = 0.0) -> bool:
    with CERROJO:
        todo = _todo()
        x = next((x for x in todo["pedidos"] if x["id"] == cual), None)
        lo = {"como": como, "dice": dice[:DICE], **({"usd": usd} if usd else {})}
        if x is None or all(x.get(k) == v for k, v in lo.items()):
            return False
        x.update(lo, cuando=time.time())
        _guarda(todo)
        return True


def _contesto(chat: str) -> str:
    """Lo ultimo que dijo LIV en ese chat."""
    for t in reversed(list(hoja.lee(chat)[0].values())):
        if dicho := "\n".join(e["d"] for e in t.eventos or [] if e.get("t") == "texto").strip():
            return dicho
    return ""


def cuenta(chats: Callable[[], list[dict]], esperan: Callable[[str], list[str]]) -> bool:
    """Que en la tablet se vea por donde va cada uno. `chats`: como los ve la lista de «Trabajar». Da si algo ha cambiado."""
    if lugar.nube():
        return False
    with CERROJO:
        van = [(x["id"], trabajos.de_pedido(x["id"])) for x in _todo()["pedidos"] if x.get("como") not in ACABADOS]
    if not (van := [(p, c) for p, c in van if c]) or lugar.danado("TRABAJOS"):
        return False
    todos, cambia = {c["id"]: c for c in chats()}, False
    for pedido, chat in van:
        suyo = todos.get(chat)
        como = "borrado" if suyo is None else DE_CHAT.get(suyo["como"], "marcha")
        dice = ""
        if como == "hecho" and hoja.como_acabo(chat):
            continue                               # se esta moviendo de un sitio a otro, o no llego a la cola: a la siguiente
        if como == "clic":
            dice = "; ".join(esperan(chat))
        elif como in ("hecho", "cortada"):
            try:
                dice = _contesto(chat)
            except Fallo:
                pass
        cambia = _pon(pedido, como, dice, float(suyo["usd"] or 0.0) if suyo else 0.0) or cambia
    return cambia


# ───── Lo que se ve en la tablet ──────────────────────────────────────────

def _ve(x: dict, encendido: bool) -> str:
    como = x.get("como")
    if como == "espera":
        return ("Es de hace más de una semana: pídelo otra vez si aún lo quieres" if _viejo(x) else
                "Tu PC está encendido: lo coge en un momento" if encendido else "Espera a que enciendas tu PC y abras LIV")
    dicho = VE.get(como, "En tu PC")
    if como == "clic" and x.get("dice"):
        dicho += f": {x['dice']}"
    return dicho + (" (ahora no llego a tu PC)" if como in ("cogido", "cola", "marcha") and not encendido else "")


def panel(encendido: bool) -> dict:
    """Los pedidos, el ultimo primero."""
    with CERROJO:
        filas = _todo()["pedidos"][::-1]
    nombre = lambda cual: programas.POR_ID[cual].nombre if cual in programas.POR_ID else ""        # noqa: E731
    return {"encendido": encendido, "pedidos": [
        {"id": x["id"], "titulo": str(x.get("titulo") or "Pedido"), "que": x["que"], "como": str(x.get("como") or ""), "ve": _ve(x, encendido), "programa": nombre(x.get("programa")),
         "dice": str(x.get("dice") or "") if x.get("como") in ("hecho", "cortada") else "", "fotos": len(x.get("fotos") or []), "acabado": x.get("como") in ACABADOS, "quita": _se_quita(x)} for x in filas]}


def sello() -> str:
    """Cambia cuando cambia algo de la lista."""
    with CERROJO:
        return hashlib.sha256(repr([(x["id"], x.get("como"), x.get("dice")) for x in _todo()["pedidos"]]).encode("utf-8")).hexdigest()[:16]


def noticias(deja: Callable[[str, dict, str], bool]) -> None:
    """En el servidor: lo que ha pasado en el PC y la persona no sabe. Se da por contado cuando el recado esta a salvo."""
    if not lugar.nube():
        return
    with CERROJO:
        todo, cambia = _todo(), False
        for x in todo["pedidos"]:
            como = x.get("como")
            if como not in SE_CUENTA or x.get("contado") == como:
                continue
            texto = f"«{x.get('titulo')}»: {_ve(x, True)[:1].lower()}{_ve(x, True)[1:]}." + (f" {x['dice']}" if como == "hecho" and x.get("dice") else "")
            dato = {"clase": "pc", "titulo": "tu PC", "texto": texto[:900], "corto": texto[:220] + ("…" if len(texto) > 220 else "")}
            if deja(f"pp_{x['id']}_{como}", dato, f"[LIV le ha contado lo que pidió para su PC. {texto[:400]}]"):
                x["contado"], cambia = como, True
        if cambia:
            _guarda(todo)


# ───── Para el agente ─────────────────────────────────────────────────────

def usa(a: dict, encendido: bool, fotos: Callable[[], list[dict]]) -> str:
    """La herramienta `al_pc`, en el servidor."""
    if not lugar.nube():
        raise Fallo(NO_ES_AQUI, "PARA_PC_AQUI", 409)
    que = a.get("accion")
    if que == "ver":
        filas = panel(encendido)["pedidos"][:15]
        return "\n".join(f"{x['id']} · {x['titulo']}: {x['ve']}" + (f". Contestó: {x['dice'][:500]}" if x["dice"] else "") for x in filas) or "No hay nada pedido para su PC."
    if que == "quitar":
        x = quita(str(a.get("pedido") or ""))
        return f"Quitado: «{x.get('titulo')}»." + ("" if x.get("como") == "espera" else " Ya lo tenía el PC: lo que haya empezado sigue en su chat de allí.")
    x = pide(a.get("que"), a.get("titulo"), a.get("programa"), a.get("proyecto"), fotos() if a.get("fotos") is True else ())
    return (f"Pedido para su PC: «{x['titulo']}». {_ve(x, encendido)}. Aún no está hecho: díselo en una frase, y que lo que cambie planos o modelos esperará su clic en el PC. "
            "LIV le avisa aquí cuando acabe.")


def ve(a: dict) -> str:
    return {"ver": "lo pedido a su PC", "quitar": "quitar un pedido para su PC"}.get(a.get("accion")) or "pedir a su PC · " + " ".join(str(a.get("titulo") or a.get("que") or "").split())[:50]


def detalle(a: dict) -> str:
    return str(a.get("que") or "")
