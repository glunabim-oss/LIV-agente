"""Lo entregado: que documento, en que revision, a quien, cuando y por donde. Y quien se ha quedado con una que ya no es la ultima.

Lo que sale por correo desde LIV se apunta solo, ANTES de que salga (`ejecuta_correo`), con la huella de lo que llevaba de verdad.
Lo que se entrega por otro lado (WhatsApp, en mano, un enlace) lo dice la persona, y asi queda: «lo dijiste tu».

- Lo enviado no se modifica. Una correccion es otra entrega, y cuando le llega a la misma gente sustituye a la anterior.
- Un correo que no se sabe si salio no cuenta como entregado: se dice que no se sabe. Como quedo cada uno lo dice el historial;
  aqui se guarda solo cuando ya es seguro.
- Que un correo saliera no quiere decir que saliera para todos: a quien no admitio el servidor queda aparte, y si no consta quien
  fue, se dice eso. Nunca se da por entregado a todos lo que solo consta que salio.
- De lo que dice la persona consta el nombre. Lo que habia dentro, solo si ella dice que era lo mismo que hay ahora en su carpeta: el
  archivo de hoy no prueba lo que se entrego ayer.
- La revision sale del nombre del archivo; que sea el mismo, de su huella. Dos archivos con la misma revision y distinta huella
  son dos documentos distintos que se llaman igual, y eso se avisa.

Va en su propio archivo: una LIV anterior no lo conoce, y asi no puede borrarlo. No caduca.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
import time
import uuid
from pathlib import Path

from . import agenda, almacen, archivos, contactos, lugar, numera, pc, proyectos, vinculos
from .errores import Fallo

CERROJO = threading.RLock()
CORREO = "correo_envia"                          # como se llama en el historial un correo que sale
COMO = {"correo": "por correo", "whatsapp": "por WhatsApp", "mano": "en mano", "enlace": "con un enlace", "portal": "en un portal", "otro": "por otro lado"}
RECIBIDOS = "Recibidos por correo"               # en la carpeta del proyecto, lo que mandan otros: no es una revision suya
SALIO, DUDA, NO = "salio", "duda", "no"
PARTE = "parte"                                  # salio, y no consta a quien de ellos no: no se guarda, se deduce del historial
ENSENA = 40                                      # entregas en la ficha
CUENTA = 15                                      # las que se le dicen a Claude
VALE, VALE_SOLA = 45.0, 1200.0                   # segundos que vale lo mirado de una carpeta: con la ficha delante, y mirando LIV sola
PESA = 60 * 1024 * 1024                          # de un archivo mas grande no se vuelve a sacar la huella
RECIENTE = 180                                   # dias: de lo entregado hace mas no se avisa solo
_FALTA: dict = {}                                # lo que ya consta de una entrega y el disco no ha dejado apuntar
_VISTAS: dict = {}
_HUELLAS: dict = {}


# ───── Lo que se guarda ─────

def _sana(e) -> dict | None:
    if not isinstance(e, dict) or not e.get("uid") or not isinstance(e.get("docs"), list) or not isinstance(e.get("quien"), list):
        return None
    try:
        docs = [_doc_sano(d, bool(e.get("mano"))) for d in e["docs"] if isinstance(d, dict) and d.get("nombre")]
        quien, sin = ([{"nombre": str(q.get("nombre") or ""), "correo": str(q.get("correo") or "")} for q in son if isinstance(q, dict) and (q.get("nombre") or q.get("correo"))]
                      for son in (e["quien"], e.get("sin") if isinstance(e.get("sin"), list) else []))
        return {"uid": str(e["uid"]), "cuando": float(e.get("cuando") or 0), "obra": str(e.get("obra") or ""), "de": str(e.get("de") or ""), "hilo": str(e.get("hilo") or ""),
                "asunto": str(e.get("asunto") or ""), "como": e["como"] if e.get("como") in COMO else "otro", "mano": bool(e.get("mano")),
                "quedo": e["quedo"] if e.get("quedo") in (SALIO, DUDA, NO) else "", "quien": quien, "docs": docs, "sin": sin, "sabe": bool(e.get("sabe"))} if docs and quien else None
    except (KeyError, TypeError, ValueError):
        return None


def _doc_sano(d: dict, mano: bool) -> dict:
    out = {"nombre": str(d["nombre"]), "huella": str(d.get("huella") or ""), "ruta": str(d.get("ruta") or ""), "pesa": int(d.get("pesa") or 0),
           "tocado": float(d.get("tocado") or 0), "entonces": str(d.get("entonces") or ""), "mismo": bool(d.get("mismo"))}
    if mano and out["huella"] and not out["mismo"]:       # apuntada antes de la 0.98: la huella era la del archivo de ese dia, no la de lo entregado
        out.update(huella="", entonces=out["huella"])
    return out


def _todo() -> dict:
    got = lugar.lee(lugar.ENTREGADO, {})
    hay = got.get("entregas") if isinstance(got, dict) else None
    return {"version": 1, "entregas": [e for e in map(_sana, hay if isinstance(hay, list) else []) if e]}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.ENTREGADO, todo)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar lo entregado ({type(exc).__name__}).", "ENTREGADO_DISCO", 500) from exc


def huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def doc(nombre: str, datos: bytes, ruta="") -> dict:
    """Un documento tal como sale. `ruta`: de donde se cogio, si se sabe, para ver luego si alli ha cambiado."""
    d = {"nombre": str(nombre), "huella": huella(datos), "ruta": str(ruta or ""), "pesa": len(datos), "tocado": 0.0}
    try:
        d["tocado"] = Path(ruta).stat().st_mtime if ruta else 0.0
    except OSError:
        pass
    return d


def persona(nombre: str, correo: str = "") -> dict:
    """Quien lo recibe. Si es un contacto, con su nombre y su direccion: asi es el mismo por correo que por WhatsApp."""
    suyos = contactos._todo()["contactos"]
    if correo:
        c = next((c for c in suyos if str(c["correo"]).lower() == correo.lower()), None)
        return {"nombre": c["nombre"] if c else str(nombre or ""), "correo": correo}
    son = [c for c in suyos if agenda._plano(c["nombre"]) == agenda._plano(nombre)]
    return {"nombre": son[0]["nombre"], "correo": str(son[0]["correo"] or "")} if len(son) == 1 else {"nombre": " ".join(str(nombre).split())[:80], "correo": ""}


def nueva(docs: list[dict], quien: list[dict], uid: str = "", obra: int | None = None, de: str = "", hilo: str = "", asunto: str = "", como: str = "correo",
          cuando: float | None = None, quedo: str = "", mano: bool = False) -> str:
    """Una entrega. `obra`: el n.º del proyecto; 0, la persona dijo que de ninguno; None, no se sabe. Su marca, para cerrarla."""
    e = {"uid": uid or uuid.uuid4().hex, "cuando": cuando or time.time(), "obra": vinculos.marca(obra) if obra else "-" if obra == 0 else "", "de": de, "hilo": hilo,
         "asunto": asunto[:300], "como": como, "mano": mano, "quedo": quedo, "quien": quien, "docs": docs}
    with CERROJO:
        todo = _todo()
        todo["entregas"].append(e)
        _guarda(todo)
    return e["uid"]


def sena(uid: str, direccion: str) -> str:
    """Una direccion, para reconocerla sin decir cual es: el historial no guarda a quien iba cada correo."""
    return hashlib.sha256(f"{uid} {direccion.lower()}".encode("utf-8")).hexdigest()[:16]


def _aparta(e: dict, son) -> None:
    """A esos no les ha llegado: salen de quien lo tiene, y queda dicho."""
    e["sin"] += [q for q in e["quien"] if son(q)]
    e["quien"] = [q for q in e["quien"] if not son(q)]


def _aplica(e: dict, quedo: str, sin: list[str]) -> bool:
    """Falso, si ya no hay entrega: no le llego a nadie."""
    fuera = {s.lower() for s in sin}
    _aparta(e, lambda q: q["correo"].lower() in fuera)
    e.update(sabe=True, quedo=quedo or e["quedo"])
    return quedo != NO and bool(e["quien"])


def _consta_ya(uid: str, quedo: str, sin) -> None:
    """Apuntarlo. Si el disco no deja, se recuerda y se vuelve a intentar: mientras, se cuenta como si estuviera."""
    with CERROJO:
        sin = [*sin, *(_FALTA.get(uid) or ("", []))[1]]
        try:
            todo = _todo()
            e = next((e for e in todo["entregas"] if e["uid"] == uid), None)
            if e is None:
                return
            if not _aplica(e, quedo, sin):
                todo["entregas"].remove(e)
            _guarda(todo)
        except (Fallo, OSError):
            _FALTA[uid] = (quedo, sin)
            raise
        _FALTA.pop(uid, None)


def cierra(uid: str, quedo: str, sin: list[str] = ()) -> None:
    """Ya consta como quedo. `sin`: las direcciones que el servidor no admitio."""
    _consta_ya(uid, quedo, sin)


def admite(uid: str, sin: list[str] = ()) -> None:
    """No se sabe si salio, pero a quien no admitio el servidor si: a esos seguro que no les ha llegado."""
    _consta_ya(uid, "", sin)


def al_dia() -> None:
    """Dejar escrito lo que ya consta y no lo estaba: lo que el disco no dejo apuntar, y lo que se ha sabido despues. El historial
    no se guarda siempre; esto, si."""
    with CERROJO:
        for uid, (quedo, sin) in list(_FALTA.items()):
            _consta_ya(uid, quedo, sin)
        todo = _todo()
        faltan = [e for e in todo["entregas"] if not e["quedo"]]
        if not faltan:
            return
        saben, cambia = _historial(), False
        for e in faltan:
            o = saben.get(e["uid"])
            if o is None or o.estado in ("reclamada", "esperando", "lista", "propuesta"):     # puede estar saliendo ahora
                continue
            queda = _reconstruye(e, o)
            if queda["quedo"] == NO:
                todo["entregas"].remove(e)
            elif queda["quedo"] == SALIO:
                e.update(queda, sabe=True)
            cambia = cambia or queda["quedo"] in (NO, SALIO)
        if cambia:
            _guarda(todo)


def quita(uid) -> None:
    """Solo lo que apunto la persona a mano. Lo que salio por correo salio, y no se borra."""
    with CERROJO:
        todo = _todo()
        e = next((e for e in todo["entregas"] if e["uid"] == str(uid)), None)
        if e is None:
            raise Fallo("Esa entrega ya no está.", "ENTREGADO_NADA", 404)
        if not e["mano"]:
            raise Fallo("Ese correo salió: no se puede quitar de lo entregado.", "ENTREGADO_SALIO", 409)
        todo["entregas"].remove(e)
        _guarda(todo)


# ───── Como quedo cada una, y de que proyecto es ─────

def _consta(o) -> str:
    if o.estado in ("completada", "parcial"):
        return SALIO
    if o.estado in ("declarada", "resuelta_por_ti"):
        return {"se_hizo": SALIO, "no_se_hizo": NO}.get(o.declarado, DUDA)
    return NO if o.estado in ("fallida", "cancelada", "esperando", "lista", "propuesta", "reclamada") else DUDA


def _historial() -> dict:
    try:
        return {str(f.tarjeta.get("entrega") or ""): f.op for f in almacen.lista(2000, accion=CORREO)}
    except Fallo:
        return {}


def _reconstruye(e: dict, o) -> dict:
    """Como quedo una que no se pudo cerrar, por lo que dice el historial. Que saliera no basta: si iba a varios, tiene que constar
    a quien no se lo admitieron, o que a todos si."""
    quedo = _consta(o) if o is not None else DUDA
    if quedo != SALIO or e["sabe"] or len(e["quien"]) == 1:
        return {**e, "quedo": quedo}
    visto = o.ultimo.observado if o.ultimo else ()
    datos = json.loads(visto[-1].datos) if visto else {}
    if o.estado == "completada" and "prueba" not in datos:        # el servidor dijo que si, y a nadie dijo que no
        return {**e, "quedo": SALIO}
    if datos.get("no_admitio") == 0:
        return {**e, "quedo": SALIO}
    e = {**e, "sin": list(e["sin"])}
    senas = {str(s) for s in datos.get("sin") or ()}
    son = [q for q in e["quien"] if sena(e["uid"], q["correo"]) in senas]
    if not son or len(son) != int(datos.get("no_admitio") or 0):
        return {**e, "quedo": PARTE, "no": int(datos.get("no_admitio") or 0)}
    _aparta(e, lambda q: q in son)
    return {**e, "quedo": SALIO if e["quien"] else NO}


def _vivas() -> list[dict]:
    """Las que salieron o pudieron salir, de la mas antigua a la mas nueva."""
    hay = _todo()["entregas"]
    for e in [e for e in hay if e["uid"] in _FALTA]:
        if not _aplica(e, *_FALTA[e["uid"]]):
            hay.remove(e)
    if any(not e["quedo"] for e in hay):
        saben = _historial()
        hay = [e if e["quedo"] else _reconstruye(e, saben.get(e["uid"])) for e in hay]
    return sorted((e for e in hay if e["quedo"] != NO), key=lambda e: e["cuando"])


def _por_obra(vivas: list[dict]) -> dict[int, list[dict]]:
    """Cada una en su proyecto (0: en ninguno). Lo que la persona diga de la conversacion manda sobre lo que se dedujo al enviar."""
    todo, lista, out = vinculos._todo(), vinculos._con_codigo(vinculos.obras()), {}
    for e in vivas:
        n, como = vinculos.de_correo(e["hilo"], e["asunto"], None, todo, lista) if e["como"] == "correo" else (0, "")
        if como != "elegido" and e["obra"]:
            p = vinculos._de_marca(todo, e["obra"], lista)
            n = p["id"] if p else 0
        out.setdefault(n, []).append(e)
    return out


# ───── Quien tiene que ─────

def _llave(q: dict) -> str:
    return q["correo"].lower() or "=" + agenda._plano(q["nombre"])


def _nombre(q: dict) -> str:
    return q["nombre"] or q["correo"]


def _gente(son: list[dict]) -> str:
    n = [_nombre(q) for q in son]
    return n[0] if len(n) == 1 else f"{n[0]} y {n[1]}" if len(n) == 2 else f"{n[0]} y {len(n) - 1} más"


def _mismo(nombre: str) -> tuple[str, str]:
    """Que documento es: «C-101_R02.pdf» y «C-101 Rev03.pdf» son el mismo; su DWG es otro."""
    return numera.revision(nombre)[0], Path(nombre).suffix.lower()


def _rev(nombre: str) -> str:
    return numera.revision(nombre)[1]


def _dia(cuando: float, hoy: dt.date | None = None) -> str:
    d, hoy = dt.date.fromtimestamp(cuando), hoy or dt.date.today()
    return {0: "hoy", 1: "ayer"}.get((hoy - d).days) or f"el {d.day} de {agenda.MESES[d.month - 1]}" + (f" de {d.year}" if d.year != hoy.year else "")


def carpeta_de(p: dict, vale: float = VALE) -> tuple[Path | None, list[dict]]:
    """Lo que hay en la carpeta del proyecto, sin lo que mandan otros. Se guarda un rato: recorrerla cuesta."""
    base = proyectos._carpeta(p)[0]
    if base is None:
        return None, []
    ya = _VISTAS.get(str(base))
    if not ya or time.monotonic() - ya[0] > vale:
        hay = [a for a in proyectos._recientes(base, proyectos.MIRA)[0] if a["rel"].split("/")[0] != RECIBIDOS]
        if len(_VISTAS) > 60:
            _VISTAS.clear()
        ya = _VISTAS[str(base)] = (time.monotonic(), hay)
    return base, ya[1]


def _cambiado(d: dict) -> bool:
    """Si el archivo del que salio ya no es el mismo. Uno que esta solo en la nube no se baja para mirarlo."""
    era = d["huella"] or d["entonces"]
    if not d["ruta"] or not era:
        return False
    try:
        ruta = archivos._dentro(Path(d["ruta"]))
        ve = ruta.stat()
        if (ve.st_size, ve.st_mtime) == (d["pesa"], d["tocado"]) or ve.st_size > PESA or pc.sin_bajar(ruta):
            return False
        llave = (str(ruta), ve.st_size, ve.st_mtime)
        if llave not in _HUELLAS:
            if len(_HUELLAS) > 500:
                _HUELLAS.clear()
            _HUELLAS[llave] = huella(ruta.read_bytes())
        return _HUELLAS[llave] != era
    except (Fallo, OSError):
        return False


def _nueva_de(nombre: str, hay: list[dict]) -> dict | None:
    """La revision mas alta de ese documento que hay en su carpeta, si va despues de esa."""
    mejor, rev = None, _rev(nombre)
    if not rev:
        return None
    for a in hay:
        if _mismo(a["nombre"]) == _mismo(nombre) and (r := _rev(a["nombre"])) and numera.mayor(r, rev):
            mejor, rev = a, r
    return mejor


def _como_esta(suyas: list[dict], i: int, d: dict, hay: list[dict], mira: bool = True) -> dict:
    """Un documento de una entrega, visto desde hoy: si lo que tienen sigue siendo lo ultimo."""
    e, rev = suyas[i], _rev(d["nombre"])
    sale = {"marca": "", "dice": "", "faltan": [], "nueva": None}
    if e["quedo"] != SALIO:
        return sale
    luego = [(f, g) for f in suyas[i + 1:] if f["quedo"] == SALIO for g in f["docs"] if _mismo(g["nombre"]) == _mismo(d["nombre"]) and not numera.mayor(rev, _rev(g["nombre"]))]
    tienen = {_llave(q) for f, _g in luego for q in f["quien"]}
    faltan = [q for q in e["quien"] if _llave(q) not in tienen]
    if not faltan:
        f, g = luego[-1]
        otra = "Se volvió a entregar" if g["huella"] and g["huella"] == d["huella"] else "Se volvió a entregar uno con el mismo nombre" if _rev(g["nombre"]) == rev and not (g["huella"] and d["huella"]) \
            else f"Sustituida por la revisión {_rev(g['nombre'])}" if _rev(g["nombre"]) not in ("", rev) else "Sustituida por otra"
        return {**sale, "marca": "sustituida", "dice": f"{otra} {_dia(f['cuando'])}."}
    sale["faltan"], solo = faltan, len(faltan) == len(e["quien"])
    a_quien = "" if solo else f" {_gente(faltan)} sigue{'n' if len(faltan) > 1 else ''} con esta."
    en_carpeta, enviada = _nueva_de(d["nombre"], hay), max((_rev(g["nombre"]) for _f, g in luego if numera.mayor(_rev(g["nombre"]), rev)), key=lambda r: (r.isdigit(), int(r) if r.isdigit() else 0, r), default="")
    if en_carpeta and (not enviada or not numera.mayor(enviada, _rev(en_carpeta["nombre"]))):
        return {**sale, "marca": "vieja", "nueva": en_carpeta, "dice": f"En su carpeta ya está la revisión {_rev(en_carpeta['nombre'])}." + a_quien}
    if enviada:
        return {**sale, "marca": "vieja", "dice": f"Ya has entregado la revisión {enviada} a otra gente." + a_quien}
    if mira and _cambiado(d):
        return {**sale, "marca": "cambiada", "dice": ("El archivo ha cambiado desde que lo entregaste" if d["huella"] else "El archivo ha cambiado desde que apuntaste la entrega") + (", con la misma revisión." if rev else ".") + a_quien}
    return sale


# ───── Al ir a mandar algo ─────

def contra(docs: list[dict], quien: list[dict], obra: int = 0) -> list[dict]:
    """Lo que ya tiene esa gente de lo que se va a mandar: {que, dice, ojo}. `ojo`: puede ser un error. Solo cuenta lo que consta que salio."""
    vivas = [e for e in _vivas() if e["quedo"] == SALIO]
    if not vivas or not docs:
        return []
    de = {e["uid"]: n for n, suyas in _por_obra(vivas).items() for e in suyas}
    out: list[dict] = []
    for d in docs:
        rev, casos = _rev(d["nombre"]), {}
        for q in quien:
            suyo = next(((e, g) for e in reversed(vivas) if any(_llave(x) == _llave(q) for x in e["quien"]) for g in e["docs"]
                         if g["huella"] and g["huella"] == d["huella"] or _mismo(g["nombre"]) == _mismo(d["nombre"]) and obra and de[e["uid"]] == obra), None)
            if suyo is None:
                continue
            e, g = suyo
            su = _rev(g["nombre"])
            que = ("ya" if g["huella"] and g["huella"] == d["huella"] else "nombre" if su == rev and not g["huella"] else "igual" if su == rev else "" if not (su and rev) else "vieja" if numera.mayor(su, rev)
                   else "nueva" if numera.mayor(rev, su) else "")
            if que:
                casos.setdefault((que, su, _dia(e["cuando"]), g["nombre"]), []).append(q)
        for (que, su, dia, nombre), son in casos.items():
            tiene, le = ("tiene", "le") if len(son) == 1 else ("tienen", "les")
            if que == "ya":
                out.append({"que": "Ya lo " + tiene, "dice": f"{_gente(son)} ya {tiene} «{nombre}»: es el mismo archivo, entregado {dia}.", "ojo": False})
            elif que == "nombre":
                out.append({"que": "Puede que ya lo " + ("tenga" if len(son) == 1 else "tengan"), "dice": f"Apuntaste que a {_gente(son)} {le} entregaste {dia} un «{nombre}»"
                            + (", con la misma revisión" if rev else "") + ". Consta el nombre, no si era este mismo archivo.", "ojo": False})
            elif que == "igual" and rev:
                out.append({"que": "Misma revisión, otro contenido", "dice": f"A {_gente(son)} {le} entregaste {dia} un «{nombre}» que no es igual que este, y los dos dicen revisión {rev}. "
                            "Si lo has cambiado, súbele la revisión.", "ojo": True})
            elif que == "igual":
                out.append({"que": "Mismo nombre, otro contenido", "dice": f"A {_gente(son)} {le} entregaste {dia} un «{nombre}» que no es igual que este. El nombre no dice cuál va después.", "ojo": True})
            elif que == "vieja":
                out.append({"que": "Es más antigua", "dice": f"{_gente(son)} ya {tiene} la revisión {su}, entregada {dia}. Esta es la {rev}.", "ojo": True})
            else:
                out.append({"que": f"Sustituye a la revisión {su}", "dice": f"{_gente(son)} {tiene} la revisión {su}, entregada {dia}. Esta es la {rev}.", "ojo": False})
    return sorted(out, key=lambda a: not a["ojo"])[:6]


# ───── Para la ventana ─────

def vista(p: dict | None, hoy: dt.date | None = None) -> dict:
    """La ficha del proyecto: lo entregado, lo ultimo primero, y quien se ha quedado atras."""
    if p is None:
        return {"lista": [], "mas": 0, "atras": 0, "danado": False}
    suyas = _por_obra(_vivas()).get(p["id"], [])
    hay, out = carpeta_de(p)[1] if suyas else [], []
    for i in range(len(suyas) - 1, -1, -1):
        e, docs = suyas[i], []
        for d in e["docs"]:
            c = _como_esta(suyas, i, d, hay)
            docs.append({"nombre": d["nombre"], "marca": c["marca"], "dice": c["dice"],
                         "manda": {"rel": c["nueva"]["rel"], "nombre": c["nueva"]["nombre"], "para": ", ".join(q["correo"] for q in c["faltan"] if q["correo"])}
                         if c["nueva"] and any(q["correo"] for q in c["faltan"]) else None})
        out.append({"uid": e["uid"], "dia": _dia(e["cuando"], hoy), "quien": _gente(e["quien"]), "todos": ", ".join(_nombre(q) for q in e["quien"]), "como": COMO[e["como"]],
                    "asunto": e["asunto"], "mano": e["mano"], "duda": e["quedo"] == DUDA, "docs": docs, "ojo": _ojo(e)})
    return {"lista": out[:ENSENA], "mas": max(0, len(out) - ENSENA), "atras": sum(d["marca"] in ("vieja", "cambiada") for e in out for d in e["docs"]), "danado": lugar.danado("ENTREGADO")}


def _ojo(e: dict) -> str:
    """A quien no le llego, o que no se sabe a quien no."""
    if e["quedo"] == PARTE:
        n = e.get("no") or 0
        return ("Salió, pero el servidor no admitió " + ("una de esas direcciones" if n == 1 else f"{n} de esas direcciones") + ", y no consta cuál." if n
                else "Salió, pero no consta si el servidor admitió todas las direcciones.").replace("cuál.", "cuáles." if n > 1 else "cuál.")
    return f"No le llegó a {', '.join(_nombre(q) for q in e['sin'][:5])}: el servidor no admitió su dirección." if e["sin"] else ""


def _pasado(dicho, hoy: dt.date) -> dt.date:
    """El dia en que se entrego: hoy, ayer, el lunes (el ultimo) o una fecha."""
    llano = agenda._plano(dicho).removeprefix("el ").removesuffix(" pasado")
    if not llano:
        return hoy
    if llano in ("ayer", "anteayer", "antes de ayer", "antier"):
        return hoy - dt.timedelta(days=1 if llano == "ayer" else 2)
    if llano in agenda._SEMANA:
        return hoy - dt.timedelta(days=(hoy.weekday() - agenda._SEMANA.index(llano)) % 7)
    d = agenda._dia(dicho, hoy)
    if d > hoy:
        raise Fallo("Ese día aún no ha llegado: apunta la entrega cuando la hagas.", "ENTREGADO_DIA", 400)
    return d


def _de_su_carpeta(p: dict, dicho: str, mismo: bool) -> dict:
    """El documento que dice la persona, si esta en la carpeta del proyecto; si no, se queda con el nombre. `mismo`: ella dice que lo
    entregado era lo que hay ahi ahora. Si no lo dice, lo de ahora se guarda solo para saber si cambia despues."""
    base, hay = carpeta_de(p, 5.0)
    llano = agenda._plano(str(dicho).replace("\\", "/"))
    son = [a for a in hay if agenda._plano(a["rel"]) == llano] or [a for a in hay if agenda._plano(a["nombre"]) == llano] or [a for a in hay if agenda._plano(Path(a["nombre"]).stem) == llano]
    if base is not None and len(son) == 1:
        try:
            real = archivos._dentro(base / son[0]["rel"])
            if real.is_relative_to(base) and not pc.sin_bajar(real) and real.stat().st_size <= PESA:
                d = doc(real.name, real.read_bytes(), real)
                return {**d, "mismo": True} if mismo else {**d, "huella": "", "entonces": d["huella"]}
            return {"nombre": real.name, "huella": "", "ruta": "", "pesa": 0, "tocado": 0.0}
        except (Fallo, OSError):
            pass
    nombre = " ".join(str(dicho).replace("\\", "/").split("/")[-1].split())[:160]
    if not nombre:
        raise Fallo("Falta decir qué documento.", "ENTREGADO_DOC", 400)
    return {"nombre": nombre, "huella": "", "ruta": "", "pesa": 0, "tocado": 0.0}


def apunta(cual, documentos, quien, como="", dia="", hoy: dt.date | None = None, mismo: bool = False) -> str:
    """Una entrega hecha por otro lado: lo dice la persona. `mismo`: y dice tambien que era el mismo archivo que hay ahora en su carpeta."""
    hoy = hoy or dt.date.today()
    p = proyectos._halla(proyectos._todo(), cual)
    dichos = [str(x).strip() for x in (documentos if isinstance(documentos, list) else [documentos]) if str(x or "").strip()][:20]
    gente = [persona(x.strip()) for x in (quien if isinstance(quien, list) else str(quien or "").split(",")) if str(x).strip()][:20]
    if not dichos:
        raise Fallo("Falta decir qué documento.", "ENTREGADO_DOC", 400)
    if not gente:
        raise Fallo("Falta decir a quién.", "ENTREGADO_QUIEN", 400)
    fecha = _pasado(dia, hoy)
    cuando = time.time() if fecha == hoy else dt.datetime.combine(fecha, dt.time(12)).timestamp()
    docs = [_de_su_carpeta(p, d, mismo is True) for d in dichos]
    nueva(docs, gente, obra=p["id"], de="mano", como=como if como in COMO else "otro", cuando=cuando, quedo=SALIO, mano=True)
    sueltos, dudosos = [d["nombre"] for d in docs if not d["huella"] and not d.get("entonces")], [d["nombre"] for d in docs if d.get("entonces")]
    return (f"Apuntado en «{p['nombre']}»: " + ", ".join(f"«{d['nombre']}»" for d in docs) + f", entregado a {', '.join(_nombre(q) for q in gente)} {_dia(cuando, hoy)}, {COMO[como if como in COMO else 'otro']}."
            + (f" De {', '.join(f'«{s}»' for s in sueltos)} queda solo el nombre: no lo he encontrado en su carpeta, o no lo he podido leer." if sueltos else "")
            + (f" De {', '.join(f'«{s}»' for s in dudosos)} consta el nombre, no que lo entregado fuera lo mismo que hay ahora en su carpeta." if dudosos else ""))


def desde_ventana(dato: dict) -> None:
    """Un clic en la ficha: apuntar una entrega hecha por otro lado, o quitar una de esas."""
    if dato.get("quita"):
        return quita(dato["quita"])
    apunta(proyectos._solo_numero(dato.get("n")), dato.get("documento"), dato.get("quien"), str(dato.get("como") or ""), str(dato.get("dia") or ""), mismo=dato.get("mismo") is True)


# ───── Lo que LIV dice sola, y lo que contesta ─────

def atrasadas(ahora: dt.datetime) -> list[dict]:
    """De los proyectos en marcha: documentos con una revision mas nueva en su carpeta que la que tiene la gente. Una por documento."""
    desde, out = ahora.timestamp() - RECIENTE * 86400, []
    if not (vivas := _vivas()):
        return []
    lista = {p["id"]: p for p in proyectos._todo()["proyectos"] if p["estado"] == "activo"}
    for n, suyas in _por_obra(vivas).items():
        if n not in lista or not (hay := carpeta_de(lista[n], VALE_SOLA)[1]):
            continue
        por: dict[str, dict] = {}
        for i, e in enumerate(suyas):
            for d in e["docs"] if e["cuando"] >= desde else ():
                c = _como_esta(suyas, i, d, hay, mira=False)
                if c["nueva"]:
                    va = por.setdefault(c["nueva"]["rel"], {"n": n, "proyecto": lista[n]["nombre"], "nombre": c["nueva"]["nombre"], "rev": _rev(c["nueva"]["nombre"]),
                                                            "tocado": c["nueva"]["cuando"], "tiene": _rev(d["nombre"]), "quien": {}})
                    va["quien"].update({_llave(q): q for q in c["faltan"]})
        out += [{**v, "rel": rel, "quien": _gente(list(v["quien"].values())), "varios": len(v["quien"]) > 1} for rel, v in por.items()]
    return out


def dice(proyecto=None, quien=None, documento=None) -> str:
    """Para Claude: lo entregado que encaja, lo ultimo primero."""
    if lugar.danado("ENTREGADO"):
        return "El archivo con lo entregado está dañado: no se puede saber. La persona elige qué hacer en Ajustes, «Versión y copia de seguridad»."
    lista = {p["id"]: p for p in proyectos._todo()["proyectos"]}
    solo = proyectos._halla(proyectos._todo(), proyecto)["id"] if str(proyecto or "").strip() else None
    if solo:
        proyectos.ensena(solo)
    busca_q, busca_d = pc.plano(str(quien or "")).split(), pc.plano(str(documento or "")).split()
    filas = []
    for n, suyas in _por_obra(_vivas()).items():
        if solo is not None and n != solo:
            continue
        hay = None
        for i, e in enumerate(suyas):
            gente = pc.plano(" ".join(f"{q['nombre']} {q['correo']}" for q in e["quien"]))
            docs = [d for d in e["docs"] if all(w in pc.plano(d["nombre"]) for w in busca_d)]
            if not docs or not all(w in gente for w in busca_q):
                continue
            hay = (carpeta_de(lista[n])[1] if n in lista else []) if hay is None else hay
            dichos = [f"«{d['nombre']}»" + (f" ({c['dice'].rstrip('.')})" if (c := _como_esta(suyas, i, d, hay))["dice"] else "") for d in docs]
            filas.append((e["cuando"], f"- {_dia(e['cuando'])}, {COMO[e['como']]}, a {', '.join(_nombre(q) for q in e['quien'])}"
                          + (f", en {lista[n]['nombre']}" if n in lista and solo is None else "") + ": " + "; ".join(dichos)
                          + (". NO SE SABE si salió" if e["quedo"] == DUDA else ". Lo dijo la persona" + ("" if all(d["huella"] for d in docs) else "; consta el nombre, no qué contenido llevaba") if e["mano"] else "") + "."
                          + (" " + _ojo(e) if _ojo(e) else "")))
    if not filas:
        return "No consta ninguna entrega así. Solo sé las que han salido por correo desde aquí y las que me hayan dicho: que no conste no significa que no se entregara."
    filas.sort(reverse=True)
    return "Entregado:\n" + "\n".join(f for _c, f in filas[:CUENTA]) + (f"\n… y {len(filas) - CUENTA} más: pregunta por una persona, un documento o un proyecto." if len(filas) > CUENTA else "")
