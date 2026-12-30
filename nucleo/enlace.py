"""El PC enlazado con la LIV del servidor: quien llama, cada cuanto y que se cuenta.

Llama siempre el PC. El servidor no puede llegar a el, ni sabe donde esta; por eso no hay que abrir nada en el router ni en Windows.
Cada pocos segundos el PC compara huellas y solo mueve lo que ha cambiado. De como se juntan los cambios se ocupa `gemela`.

La primera vez, si el servidor esta vacio, se llena con lo de este PC. Si ya tiene datos y este PC no viene de el, no se mezcla nada sin
que la persona lo diga: son dos LIV distintas con sus propios numeros. Si acepta, este PC pasa a usar los del servidor, y los suyos quedan antes en
una copia de seguridad.
"""
from __future__ import annotations

import collections
import json
import platform
import re
import shutil
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import al_terminar, buzones, cofre, copia, correo, gemela, llaves, lugar, mezcla, nube, pestillo, vozpro
from .errores import Fallo

CADA, LENTO = 6, 60              # segundos entre dos miradas; y tras un tropiezo
PLAZO = 25
PESA = 20 * 1024 * 1024
MUCHOS = 3                       # si de golpe faltan mas archivos sueltos que estos, no es que la persona los haya borrado
DIRECCION = re.compile(r"https://[a-z0-9](?:[a-z0-9.-]{1,250}[a-z0-9])(?::\d{2,5})?|http://127\.0\.0\.1:\d{2,5}", re.I)
AJUSTES = ("modelo", "esfuerzo", "internet", "tope_mes", "tope_encargo", "tope_rutinas", "iniciativa", "cuando_habla", "velocidad", "voz_navegador", "modo",
           "voz_pro", "voz_casa", "tiempo")      # de como tiene LIV en su PC, lo que vale igual en el servidor
_CERROJO = threading.RLock()     # los datos del enlace
_VUELTA = threading.Lock()       # una puesta en comun a la vez
_YA = threading.Event()
_VA: dict = {"bien": 0.0, "mal": "", "codigo": "", "version": "", "grandes": []}
FUERA = 180                      # segundos sin tocar el PC para dar por hecho que no hay nadie delante
CALMA = 60                       # y lo mismo desde que acaba algo largo que ha pedido
AVISAR: collections.deque = collections.deque(maxlen=20)
DICE: list[str] = []             # lo que hay que contarle: lo que se cambio a la vez en los dos sitios


def _todo() -> dict:
    got = lugar.lee(lugar.ENLACE, {})
    return got if isinstance(got, dict) and got.get("direccion") and got.get("llave") else {}


def puesto() -> bool:
    return bool(_todo().get("lista")) and not lugar.nube()


# ───── Hablar con el ─────

class _SinDesvios(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_, **__):         # la llave no se le lleva a otro sitio
        return None


def _pide(direccion: str, que: str, dato: dict, llave: str = "", plazo: float = PLAZO) -> dict:
    cabeceras = {"Content-Type": "application/json", "User-Agent": "LIV", **({"Authorization": "Bearer " + llave} if llave else {})}
    peticion = urllib.request.Request(f"{direccion}/gemela/{que}", json.dumps(dato, ensure_ascii=False).encode("utf-8"), cabeceras, method="POST")
    abre = urllib.request.build_opener(_SinDesvios, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with abre.open(peticion, timeout=plazo) as r:
            crudo = r.read(PESA + 1)
    except urllib.error.HTTPError as exc:
        try:
            d = json.loads(exc.read(20_000))
            raise Fallo(str(d["error"])[:400], str(d["codigo"]), exc.code) from None
        except (ValueError, KeyError, TypeError, OSError):
            raise Fallo("En esa dirección no contesta LIV.", "SERVIDOR_OTRO", 502) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ssl.SSLError):
            raise Fallo("La conexión con el servidor no es segura (su certificado no vale), así que no le mando nada.", "SERVIDOR_CERTIFICADO", 502) from None
        raise Fallo("No llego al servidor. Comprueba la dirección y que haya internet.", "SERVIDOR_NO", 502) from None
    except (OSError, ValueError):
        raise Fallo("No llego al servidor. Comprueba la dirección y que haya internet.", "SERVIDOR_NO", 502) from None
    try:
        got = json.loads(crudo)
    except ValueError:
        got = None
    if len(crudo) > PESA or not isinstance(got, dict):
        raise Fallo("En esa dirección no contesta LIV.", "SERVIDOR_OTRO", 502)
    return got


def _al_mio(que: str, dato: dict | None = None, plazo: float = PLAZO) -> dict:
    e = _todo()
    if not e:
        raise Fallo("LIV no está enlazada con ningún servidor.", "ENLACE_NO", 409)
    try:
        llave = cofre.abre(e["llave"])
    except (OSError, ValueError, AttributeError) as exc:
        raise Fallo("No puedo abrir la llave de tu servidor en este PC. Enlázalo otra vez.", "ENLACE_ROTO", 409) from exc
    return _pide(e["direccion"], que, dato or {}, llave, plazo)


# ───── Lo acordado la ultima vez ──────────────────────────────────────────

def _antes(nombre: str):
    return lugar.lee(lugar.GEMELA / f"{nombre}.json", mezcla.NADA)


def _acuerda(nombre: str, dato) -> None:
    if dato is not mezcla.NADA:
        lugar.guarda(lugar.GEMELA / f"{nombre}.json", dato)


# ───── Una puesta en comun ────────────────────────────────────────────────

def _un_archivo(nombre: str, alli_es: str | None) -> bool:
    """Dejar uno igual en los dos sitios. False si se queda para la vuelta siguiente."""
    if alli_es is None:
        return False
    aqui, antes = gemela.dame(nombre), _antes(nombre)
    aqui_es, era = gemela.marca(aqui), gemela.marca(antes)
    if aqui_es == alli_es:
        if era != alli_es:
            _acuerda(nombre, aqui)
        return True
    if alli_es == era:
        alli = antes
    else:
        try:
            got = _al_mio("dame", {"cual": nombre})
        except Fallo as fallo:
            if fallo.code == "GEMELA_OCUPADO":
                return False
            raise
        alli, alli_es = (got["dato"] if got["hay"] else mezcla.NADA), got["marca"]
        if gemela.marca(alli) != alli_es:
            raise Fallo("Lo que ha llegado del servidor no viene entero.", "SERVIDOR_OTRO", 502)
    queda, choques = gemela.junta(nombre, antes, alli)
    if gemela.marca(queda) != alli_es:
        try:
            _al_mio("pon", {"cual": nombre, "era": alli_es, "dato": queda})
        except Fallo as fallo:
            if fallo.code in ("GEMELA_CAMBIO", "GEMELA_OCUPADO"):
                return False                       # alguien ha tocado eso alli entretanto: a la siguiente
            raise
    _acuerda(nombre, queda)
    DICE.extend(_a_la_vez(x) for x in gemela.en_palabras(nombre, queda, choques))
    return True


def _los_que_van_juntos(alli_es: dict) -> bool:
    """Los que hablan unos de otros, en una sola operacion por cada lado: nadie ve una tarea con el nombre nuevo de un proyecto que aun
    tiene el viejo. False si se quedan para la vuelta siguiente."""
    aqui = gemela.dame_juntos()
    if not (alli_es := {k: v for k, v in alli_es.items() if v is not None}):
        return False
    antes = {k: _antes(k) for k in aqui}
    cambian = [k for k in aqui if k in alli_es and gemela.marca(aqui[k]) != alli_es[k]]
    for k in aqui:
        if k in alli_es and k not in cambian and gemela.marca(antes[k]) != alli_es[k]:
            _acuerda(k, aqui[k])
    entero = len(alli_es) == len(gemela.JUNTOS) == len(aqui)
    if not cambian:
        return entero
    try:
        faltan = [k for k in cambian if alli_es[k] != gemela.marca(antes[k])]
        got = _al_mio("dame", {"cuales": faltan, "eran": alli_es})["datos"] if faltan else {}
        alli = {k: (got[k]["dato"] if got[k]["hay"] else mezcla.NADA) if k in faltan else antes[k] for k in cambian}
        if any(gemela.marca(alli[k]) != alli_es[k] for k in cambian):
            raise Fallo("Lo que ha llegado del servidor no viene entero.", "SERVIDOR_OTRO", 502)
        quedan, choques = gemela.junta_varios(aqui, antes, alli)
        van = [{"cual": k, "era": alli_es[k], "dato": v} for k, v in quedan.items() if gemela.marca(v) != alli_es[k]]
        if van:
            _al_mio("pon", {"van": van})
    except Fallo as fallo:
        if fallo.code in ("GEMELA_CAMBIO", "GEMELA_OCUPADO"):
            return False
        raise
    for k, v in quedan.items():
        _acuerda(k, v)
        DICE.extend(_a_la_vez(x) for x in gemela.en_palabras(k, v, choques[k]))
    return entero


def _a_la_vez(que: str) -> str:
    return "Se cambió a la vez aquí y en la tablet: " + que + ". He dejado lo que pusiste en este PC."


def _los_sueltos(alli: dict | None, grandes_alli=()) -> bool:
    if alli is None:
        return False
    ruta = lugar.GEMELA / "sueltos.json"
    (aqui, grandes), antes = gemela.sueltos(), lugar.lee(ruta, {})
    _VA["grandes"] = grandes
    # El que pesa demasiado en un lado esta, pero no viaja: ni se manda ni se da por borrado. Se deja como estaba en el otro.
    aparte = {*grandes, *(str(x) for x in grandes_alli or ())}
    apartados = {k: str(v) for k, v in antes.items() if k in aparte} if isinstance(antes, dict) else {}
    aqui, alli = ({k: v for k, v in x.items() if k not in aparte} for x in (aqui, alli))
    antes = {k: str(v) for k, v in antes.items() if k not in aparte} if isinstance(antes, dict) else {}
    # Que falten muchos de golpe es una carpeta que no esta (un disco, una copia recuperada), no alguien que ha ido borrando.
    faltan_aqui, faltan_alli = sum(k not in aqui for k in antes), sum(k not in alli for k in antes)
    queda, entero = {}, True
    for cual in sorted({*aqui, *alli}):
        a, b, c = aqui.get(cual, ""), alli.get(cual, ""), antes.get(cual, "")
        try:
            if a == b:
                pass
            elif (a == c and (b or faltan_alli <= MUCHOS)) or not a and (b != c or faltan_aqui > MUCHOS):        # ha cambiado alli
                gemela.pon_suelto(cual, a, _al_mio("suelto", {"cual": cual})["datos"] if b else None)
                a = b
            else:                                  # ha cambiado aqui, o en los dos
                _al_mio("suelto", {"cual": cual, "era": b, "datos": gemela.lee_suelto(cual) if a else None})
        except Fallo as fallo:
            if fallo.code not in ("GEMELA_CAMBIO", "GEMELA_OCUPADO", "GEMELA_NADA", "GRANDE"):
                raise
            entero = False
            a = c
        if a:
            queda[cual] = a
    if queda != antes or apartados:
        lugar.guarda(ruta, {**queda, **apartados})
    return entero


def vuelta() -> bool:
    """Ponerse de acuerdo con el servidor. False si algo ha quedado para la siguiente."""
    with _VUELTA:
        e = _todo()
        if not e.get("lista") or lugar.nube():
            return True
        alli = _al_mio("estado", {"lleva": True, **gemela.cuenta()})
        if alli.get("casa") != e.get("casa"):
            raise Fallo("En esa dirección hay ahora otra LIV. No comparto nada con ella: enlázala otra vez si es la tuya.", "SERVIDOR_OTRO", 409)
        _VA["version"] = str(alli.get("version") or "")
        if alli.get("formato") != gemela.FORMATO:
            raise Fallo(f"El servidor tiene la versión {_VA['version']} de LIV y este PC otra que guarda los datos de otra manera. Actualiza los dos y siguen solos.", "SERVIDOR_VERSION", 409)
        gemela.contacto(alli.get("te_toca", True) is True)      # un servidor de antes no lo dice: solo sabia de un PC
        gemela.oye_cuenta(alli)
        entero, datos = True, alli.get("datos") or {}
        if alli.get("juntos"):
            try:
                entero = _los_que_van_juntos({k: datos.get(k) for k in gemela.JUNTOS})
                if entero and alli.get("repara"):
                    _al_mio("pon", {"van": []})    # se le daño algo que mando este PC, y ya vuelve a estar todo
            except gemela.Ocupado:
                entero = False
        for nombre in gemela.COMPARTE:
            if alli.get("juntos") and nombre in gemela.JUNTOS or nombre not in datos:      # lo segundo, un servidor de antes que no lo conoce
                continue
            try:
                entero = _un_archivo(nombre, datos.get(nombre)) and entero
            except gemela.Ocupado:
                entero = False
        try:
            entero = _los_sueltos(alli.get("sueltos"), alli.get("grandes")) and entero
        except gemela.Ocupado:
            entero = False
        return entero


def avisa(novedad: dict) -> None:
    """Algo que ha visto LIV en este PC: si no hay nadie delante, que lo mande el servidor a la tablet y al telefono."""
    if not puesto() or novedad.get("clase") in ("aprende", "liv", None):
        return
    quieto = pestillo.sin_tocar()
    if quieto is not None and quieto < FUERA:
        return
    AVISAR.append({"id": "pc_" + uuid.uuid4().hex[:16], "titulo": str(novedad.get("titulo") or "LIV")[:60], "texto": str(novedad.get("corto") or novedad.get("texto") or "")[:1000], "t": time.time()})


_AGUARDA = [0.0]                 # desde cuando se espera a saber que se ha oido ya en otro sitio


def por_preguntar() -> bool:
    """Recien abierta, o tras despertar el PC: aun no se sabe si un recordatorio de hace un rato ya lo ha visto en la tablet. Se
    espera un poco a hablar con el servidor, para no repetirselo; si no contesta, se dice."""
    if lugar.nube() or not puesto() or _VA["mal"] or time.time() - _VA["bien"] < 60:
        _AGUARDA[0] = 0.0
        return False
    _AGUARDA[0] = _AGUARDA[0] or time.monotonic()
    return time.monotonic() - _AGUARDA[0] < 12


def _manda_avisos() -> None:
    AVISAR.extend({**x, "id": "pc_" + x["id"], "texto": x["texto"].rstrip(".") + ". Está en tu PC."} for x in al_terminar.salen(pestillo.sin_tocar, CALMA))
    while AVISAR:
        x = AVISAR[0]
        if time.time() - x["t"] < 3600:
            try:
                _al_mio("avisa", {k: x[k] for k in ("id", "titulo", "texto", "pedido") if k in x})
            except Fallo as fallo:
                if fallo.code == "AVISOS_LLENO":
                    return                         # se queda aqui, para la vuelta siguiente
                if fallo.code not in ("NO_EXISTE", "AVISOS_ILEGIBLE"):      # un servidor de antes no sabe de esto
                    raise
        AVISAR.popleft()


def coge(pedido: str) -> dict:
    """Algo pedido desde la tablet, para hacerlo aqui (nucleo/para_pc.py). Lo da el servidor, y a un solo PC."""
    return _al_mio("coge", {"pedido": pedido}, plazo=60)


def ronda(salir, y_luego=lambda: False) -> None:
    """Mientras LIV este abierta en el PC. `y_luego`: tras ponerse de acuerdo, lo que hay que hacer con lo que ha llegado; si
    devuelve que ha cambiado algo, se cuenta ya."""
    seguidos = 0
    while not salir.is_set():
        espera = CADA
        if puesto():
            try:
                vuelta()
                _VA.update(bien=time.time(), mal="", codigo="")
                seguidos = 0
                _manda_avisos()
                if y_luego():
                    ya()
            except Fallo as fallo:
                seguidos += 1
                _VA.update(mal=str(fallo), codigo=fallo.code)
            except Exception as exc:              # noqa: BLE001 - el disco lleno no para la ronda
                seguidos += 1
                _VA.update(mal=f"No he podido poner los datos en común ({type(exc).__name__}).", codigo="GEMELA_FALLO")
            espera = CADA if seguidos < 3 else LENTO
        _YA.wait(espera)
        _YA.clear()
    if puesto():
        try:                                       # lo ultimo, y que el servidor se encargue ya de lo de fondo
            vuelta()
            _al_mio("adios", plazo=5)
        except Exception:                         # noqa: BLE001
            pass


def ya() -> None:
    _YA.set()


# ───── Enlazar, elegir y soltar ───────────────────────────────────────────

def direccion(dicha) -> str:
    limpia = re.sub(r"/+$", "", re.split(r"[#?]", str(dicha or "").strip())[0])
    if limpia and "://" not in limpia:
        limpia = "https://" + limpia
    if not DIRECCION.fullmatch(limpia):
        raise Fallo("Eso no parece la dirección de tu servidor. Es la que empieza por https:// y te dio el instalador.", "SERVIDOR_DIRECCION", 400)
    return limpia.lower()


def enlaza(donde, codigo) -> None:
    if lugar.nube():
        raise Fallo("Esto ya es el servidor: se enlaza desde la LIV de tu PC.", "ENLACE_NO", 409)
    if _todo():
        raise Fallo("LIV ya está enlazada. Quita antes ese enlace.", "ENLACE_YA", 409)
    donde = direccion(donde)
    got = _pide(donde, "entra", {"codigo": str(codigo or "")[:40], "nombre": platform.node()[:40]})
    try:
        nuevo = {"direccion": donde, "llave": cofre.cifra(str(got["llave"])), "casa": str(got["casa"]), "hueco": int(got["hueco"]), "desde": time.time()}
    except (KeyError, TypeError, ValueError):
        raise Fallo("En esa dirección no contesta LIV.", "SERVIDOR_OTRO", 502) from None
    # Si vuelve al mismo servidor, se sigue donde se dejo. Si no, lo acordado con otro no sirve.
    mismo = lugar.lee(lugar.GEMELA / "casa.json", {}).get("casa") == nuevo["casa"]
    if not mismo:
        shutil.rmtree(lugar.GEMELA, ignore_errors=True)
    nuevo["lista"] = bool(got.get("vacio") or mismo or gemela.vacio())
    with _CERROJO:
        lugar.guarda(lugar.ENLACE, nuevo)
        lugar.guarda(lugar.GEMELA / "casa.json", {"casa": nuevo["casa"]})
    arranca()
    ya()


def usa_los_del_servidor() -> None:
    """La persona lo ha dicho: este PC deja lo suyo en una copia y sigue con lo que hay en el servidor."""
    e = _todo()
    if not e or e.get("lista"):
        raise Fallo("No hay nada que elegir.", "ENLACE_NO", 409)
    copia.haz()
    with _VUELTA:
        for nombre in gemela.COMPARTE:
            if nombre == "FIRMAS":                 # la de este PC no estorba a nadie: se junta en la vuelta siguiente
                continue
            got = _al_mio("dame", {"cual": nombre})
            gemela.cambia_por(nombre, got["dato"] if got["hay"] else mezcla.NADA)
            _acuerda(nombre, gemela.dame(nombre))
        with _CERROJO:
            lugar.guarda(lugar.ENLACE, {**e, "lista": True})
    arranca()
    ya()


def suelta() -> None:
    """Dejar de compartir. Los datos se quedan como estan en los dos sitios."""
    try:
        _al_mio("fuera", plazo=8)
    except Fallo:
        pass                                      # sin red, o ya lo habian quitado alli
    with _CERROJO:
        lugar.ENLACE.unlink(missing_ok=True)
        for de_el in ("gasto-del-otro.json", "dudas-del-otro.json", "los-otros.json"):
            (lugar.GEMELA / de_el).unlink(missing_ok=True)
    _VA.update(bien=0.0, mal="", codigo="", version="", grandes=[])
    arranca()


def arranca() -> None:
    """Al abrir LIV y al cambiar el enlace: que numeros le tocan a este sitio y quien hace lo de fondo."""
    gemela.recoge()                                # antes de que nadie lea nada: lo que se corto a medio llegar
    correo.firma_al_dia()
    if lugar.nube():
        lugar.hueco(0)
        gemela.recupera_turno()
        return
    e = _todo()
    # El hueco se conserva mientras haya habido enlace: si vuelve, lo apuntado entretanto no choca.
    lugar.hueco(int(e["hueco"]) if e else None)
    gemela.enlazado(bool(e.get("lista")))


# ───── Las claves, solo con su clic ───────────────────────────────────────

def _que_claves() -> dict:
    sale = {}
    if nube.hay_clave():
        sale["clave"] = ("Claude", cofre.lee_suelta(lugar.CLAVE))
    if vozpro.hay_clave():
        sale["voz"] = ("ElevenLabs", cofre.lee_suelta(lugar.CLAVE_VOZ))
    hay = [{**{k: v for k, v in c.items() if k != "secreto"}, "clave": cofre.abre(c["secreto"])} for c in buzones.cuentas()]
    if hay:
        sale["correo"] = ("tu correo" if len(hay) == 1 else f"tus {len(hay)} correos", hay[0])
    if llaves.hay("monday", "token"):
        sale["monday"] = ("Monday", llaves.saca("monday", "token"))
    return sale


def manda_claves() -> str:
    """Las que tiene este PC, por la conexion cifrada. Alli se guardan cerradas con la llave del servidor."""
    if not puesto():
        raise Fallo("Primero hay que enlazar LIV con el servidor.", "ENLACE_NO", 409)
    try:
        van = _que_claves()
    except (OSError, ValueError) as exc:
        raise Fallo("No puedo abrir alguna de las claves guardadas en este PC.", "CLAVE_ROTA", 409) from exc
    if not van:
        raise Fallo("En este PC no hay ninguna clave puesta.", "CLAVES_NINGUNA", 409)
    suyos = {k: v for k, v in lugar.ajustes().items() if k in AJUSTES}
    demas = [{**{k: v for k, v in c.items() if k != "secreto"}, "clave": cofre.abre(c["secreto"])} for c in buzones.cuentas()[1:]]
    puestas = _al_mio("claves", {**{k: v[1] for k, v in van.items()}, "ajustes": suyos, **({"correos": demas} if "correo" in van else {})}).get("puestas") or []
    return ("Tu servidor ya tiene " + ", ".join(str(x) for x in puestas) + ".") if puestas else "El servidor no ha aceptado ninguna clave."


# ───── Para la ventana ────────────────────────────────────────────────────

def estado() -> dict | None:
    """Lo que se ve de un vistazo. Nada, si no hay enlace."""
    if lugar.nube():
        return None
    e = _todo()
    if not e:
        return None
    return {"direccion": e["direccion"], "lista": bool(e.get("lista")), "bien": _VA["bien"], "mal": _VA["mal"], "codigo": _VA["codigo"], "version": _VA["version"], "grandes": len(_VA["grandes"])}


def _claves_dichas() -> list[str]:
    try:
        return [v[0] for v in _que_claves().values()]
    except (OSError, ValueError, Fallo):
        return []


def desde_ventana(dato: dict) -> dict:
    """El apartado «Nube» de los ajustes, en el PC."""
    hace, dice, mas = str(dato.get("hace") or ""), "", {}
    if hace == "enlaza":
        enlaza(dato.get("direccion"), dato.get("codigo"))
    elif hace == "usa":
        usa_los_del_servidor()
        dice = "Hecho. Este PC usa ya los datos de tu servidor; lo que tenía está en la copia de hoy."
    elif hace == "suelta":
        suelta()
        dice = "Este PC ya no comparte nada con el servidor. Los datos se quedan como están en los dos."
    elif hace == "claves":
        dice = manda_claves()
    elif hace == "recoge":
        lugar.ajusta(recoge_pedidos=dato.get("si") is True)
        ya()
    elif hace == "ya":
        try:
            vuelta()
            _VA.update(bien=time.time(), mal="", codigo="")
        except gemela.Ocupado:
            pass
        except Fallo as fallo:
            _VA.update(mal=str(fallo), codigo=fallo.code)
    elif hace in ("nuevo", "quita"):
        mas = _al_mio("aparatos", {"nuevo": "ventana"} if hace == "nuevo" else {"quita": str(dato.get("id") or "")})
    elif hace:
        raise Fallo("No se entiende qué hacer con el servidor.", "ENLACE_ORDEN", 400)
    if not mas and puesto():
        try:
            mas = _al_mio("aparatos", plazo=8)
        except Fallo:
            mas = {}
    return {"servidor": False, "enlace": estado(), "dice": dice, "claves": _claves_dichas(), "recoge": lugar.ajustes().get("recoge_pedidos") is not False, **mas}
