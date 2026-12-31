"""Los avisos en la tablet y el telefono con LIV cerrada. Los manda la LIV del servidor, que es la que esta siempre encendida.

Que se avisa:
  a su hora, siempre: recordatorios, avisos y citas. Tambien si el PC esta encendido y ya lo ha dicho alli: puede que no este delante
  algo largo que pidio, cuando acaba o se queda esperando su clic, si ya no esta delante (al_terminar.py)
  un correo que llega, a todos los aparatos (llegada.py). Los que esperan a la manana van juntos, uno por cuenta
  lo que hace su PC con lo que le dejo pedido, y lo que LIV descubre sola (un pago, el resumen), si a los veinte segundos nadie lo ha
  visto en una ventana. Lo que descubre la LIV del PC llega por `llega`, cuando lleva un rato sin que nadie lo toque
Lo que LIV descubre sola espera a la manana si es de noche, salvo que diga otra cosa.

Cada cosa lleva su numero, y se manda una vez a cada aparato: lo que falta esta escrito en el disco. Al tocarlo, la ventana pregunta con
ese numero que tiene que abrir (`abre`): en el aviso no viaja nada mas. Los recordatorios llevan botones, que se contestan sin abrir LIV y
sin PIN (`contesta`): solo sirven para esa tarea o ese aviso, y solo desde un aparato dado de alta. Con LIV delante, el aparato no lo
ensena otra vez (ui/avisos-sw.js).
"""
from __future__ import annotations

import datetime as dt
import threading
import time
import uuid

from . import agenda, al_terminar, aparatos, averias, avisos, cofre, llegada, lugar, recados, tareas, trabajos, vozpro, webpush
from .errores import Fallo

CADA = 5.0                       # segundos
ANTES = 40                       # segundos: cuanto se mira hacia delante, para tenerlos antes de que otro los de por dichos
NADIE_LO_VE = 20                 # segundos sin que una ventana lo confirme
NOCHE = (22, 7)
DURA = {"cita": 3600, "": 86400}
SALIDOS, GUARDA = 100, 3 * 86400  # lo que se guarda de los ya mandados, para abrir lo suyo al tocarlos
RECUERDA, CABEN = 400, 300       # los que se recuerdan, para no repetirlos; y los que pueden esperar a la vez sin correr prisa
LETRAS = 300
TITULOS = {"aviso": "Aviso", "cita": "Agenda", "tarea": "Recordatorio"}
PANELES = {"pc": "pc_pedido", "reunion": "reuniones", "monday": "monday", "balance": "balance"}      # lo demas, en la conversacion, que es donde sale
OCULTO = "Tienes un aviso. Abre LIV para verlo."
CERROJO = threading.RLock()
_CONTESTA = threading.Lock()
_HABLA = threading.Lock()
_AUDIOS: dict[str, bytes] = {}
UN_RATO = 10                     # minutos
_ARMADOS: dict[str, dict] = {}   # los que estan al caer: {"a": cuando toca, "que", "dato", "clave"}


def _todo() -> dict:
    got = lugar.lee(lugar.EMPUJA, {})
    got = got if isinstance(got, dict) else {}
    lista = lambda k: got[k] if isinstance(got.get(k), list) else []        # noqa: E731
    return {"v": 1, "llave": got.get("llave"), "noche": got.get("noche") is not False, "hechos": [x for x in lista("hechos") if isinstance(x, str)],
            "salidos": [x for x in lista("salidos") if isinstance(x, dict) and isinstance(x.get("id"), str) and isinstance(x.get("t"), (int, float))],
            "cola": [x for x in lista("cola") if isinstance(x, dict) and isinstance(x.get("id"), str) and isinstance(x.get("faltan"), list)]}


def _guarda(todo: dict) -> None:
    lugar.guarda(lugar.EMPUJA, todo)


def _llave() -> str:
    """La de este servidor. Si no se puede abrir se hace otra, y cada aparato se vuelve a apuntar al abrir LIV."""
    with CERROJO:
        todo = _todo()
        try:
            suya = cofre.abre(todo["llave"])
            webpush.publica(suya)
            return suya
        except (OSError, ValueError, AttributeError):
            nueva = webpush.llave_nueva()
            todo["llave"] = cofre.cifra(nueva)
            _guarda(todo)
            return nueva


# ───── Desde la ventana de un aparato ─────────────────────────────────────

def estado(aparato: str) -> dict:
    suyo = aparatos.aviso_de(aparato)
    return {"puesto": suyo is not None, "texto": bool(suyo and suyo["texto"]), "noche": _todo()["noche"], "llave": webpush.publica(_llave()), "a": suyo["sena"] if suyo else ""}


def desde_ventana(aparato: str, dato: dict) -> dict:
    """{"pon": lo que da el navegador, "texto"}, {"quita"}, {"prueba"}, {"texto"} o {"noche"}."""
    dice = ""
    if dato.get("abre"):
        return {**estado(aparato), "abre": abre(str(dato["abre"]))}
    if isinstance(dato.get("pon"), dict):
        aparatos.pon_aviso(aparato, webpush.vale(dato["pon"]), dato.get("texto") is not False, dato.get("app") is True)
    elif dato.get("quita"):
        aparatos.pon_aviso(aparato, None)
    elif dato.get("prueba"):
        suyo = aparatos.aviso_de(aparato)
        if suyo is None:
            raise Fallo("Este aparato no tiene puestos los avisos.", "AVISOS_NO", 409)
        x = {"id": "prueba_" + uuid.uuid4().hex[:8], "titulo": "LIV", "texto": "Así te avisaré en este aparato.", "prueba": True, "voz": True}
        if suyo["app"]:                           # la app pregunta despues con que voz lo dice
            with CERROJO:
                todo = _todo()
                todo["salidos"] = [*todo["salidos"], {"id": x["id"], "titulo": x["titulo"], "texto": x["texto"], "va": {"dicho": x["texto"]}, "t": time.time()}][-SALIDOS:]
                _guarda(todo)
        como = webpush.manda(suyo["suyo"], _para(suyo, x), _llave(), 300, True)
        if como == "fuera":
            aparatos.pon_aviso(aparato, None)
            raise Fallo("Este aparato ya no acepta avisos. Vuelve a ponerlos.", "AVISOS_FUERA", 409)
        if como != "vale":
            raise Fallo("No he podido mandarlo: no llego al servicio de avisos de tu navegador. Prueba en un momento.", "AVISOS_RED", 502)
        dice = "Mandado. Tiene que salirte en unos segundos."
    elif "noche" in dato:
        with CERROJO:
            todo = _todo()
            todo["noche"] = dato["noche"] is True
            _guarda(todo)
    elif "texto" in dato:
        suyo = aparatos.aviso_de(aparato)
        if suyo is not None:
            aparatos.pon_aviso(aparato, suyo["suyo"], dato["texto"] is True, suyo["app"])
    return {**estado(aparato), "dice": dice}


# ───── Lo que hay que avisar ──────────────────────────────────────────────

def _encola(cual: str, titulo: str, texto: str, urge: bool, clase: str = "", mira: bool = False, ahora: float | None = None, va: dict | None = None) -> bool:
    """`mira`: si una ventana lo confirma antes de mandarlo, ya no hace falta. False si no cabe: no se apunta como hecho, y quien lo trae
    lo vuelve a ofrecer. `va`: lo que se abre al tocarlo. Lo que ya esta esperando no se quita para hacerle sitio."""
    ahora = time.time() if ahora is None else ahora
    with CERROJO:
        todo = _todo()
        if cual in todo["hechos"] or any(x["id"] == cual for x in todo["cola"]):
            return True
        if len(todo["cola"]) >= (RECUERDA if urge else CABEN):
            return False
        van = [a["id"] for a in aparatos.con_avisos()]
        todo["hechos"] = [*todo["hechos"], cual][-RECUERDA:]
        if van:
            todo["cola"] = [*todo["cola"], {"id": cual, "titulo": titulo[:60], "texto": _corta(texto), "urge": urge, "mira": mira, "clase": clase, "t": ahora, "faltan": van, "luego": 0, "veces": 0,
                                             "botones": _botones(va or {}), "voz": bool((va or {}).get("dicho"))}]
            todo["salidos"] = [*(x for x in todo["salidos"] if ahora - x["t"] < GUARDA), {"id": cual, "titulo": titulo[:60], "texto": _corta(texto), "va": va or {}, "t": ahora}][-SALIDOS:]
        _guarda(todo)
    return True


def correo(dicho: dict) -> None:
    """Un correo que ha llegado (llegada.aviso). Los de esa cuenta que aun no han salido se juntan con el."""
    with CERROJO:
        todo, de = _todo(), dicho["de"]
        suyos = {x["id"]: x["va"]["correo"] for x in todo["salidos"] if isinstance((x.get("va") or {}).get("correo"), dict)}
        esperan = [x["id"] for x in todo["cola"] if not x.get("veces") and suyos.get(x["id"], {}).get("cuenta") == de["cuenta"]]
        if esperan and dicho["id"] not in todo["hechos"]:
            juntos = {c["n"]: c for cual in esperan for c in suyos[cual]["correos"]} | {c["n"]: c for c in de["correos"]}
            dicho = llegada.aviso(de["cuenta"], de["carpeta"], [juntos[n] for n in sorted(juntos)])
            todo["cola"] = [x for x in todo["cola"] if x["id"] not in esperan]
            _guarda(todo)
        _encola(dicho["id"], dicho["titulo"], dicho["texto"], False, "correo", va={"correo": {**dicho["de"], "va": dicho["correo"]}})


def _botones(va: dict) -> list[str]:
    """Con que se puede contestar desde el propio aviso."""
    return ["hecha", "luego"] if va.get("tarea") is not None or va.get("cita") is not None else ["luego"] if va.get("dicho") else []


def contesta(cual: str, que: str) -> None:
    """Un boton del aviso. Contestarlo dos veces, o en dos aparatos, da lo mismo que una: si la respuesta se pierde, se repite."""
    with _CONTESTA:
        x = next((x for x in _todo()["salidos"] if x["id"] == cual), None)
        if x is None:
            raise Fallo("Ese aviso es de hace días. Ábrelo en LIV.", "AVISO_VIEJO", 409)
        va = x.get("va") or {}
        if que not in _botones(va):
            raise Fallo("Ese aviso no se contesta así.", "AVISO_QUE", 400)
        if x.get("hizo") in (que, "hecha"):
            return
        if va.get("tarea") is not None:
            t = tareas.una(va["tarea"])
            if t is None:
                raise Fallo("Esa tarea ya no está.", "TAREA_NADA", 404)
            if not t["hecha"]:
                tareas.cambia(va["tarea"], hecha=True) if que == "hecha" else tareas.aplaza(va["tarea"], UN_RATO)
        elif va.get("cita") is not None:
            agenda.marca(va["cita"], va.get("dia")) if que == "hecha" else agenda.recuerda_en(va["cita"], va.get("dia"), UN_RATO)
        else:
            avisos.pon(va["dicho"].split(": ", 1)[-1] if va.get("dia") else va["dicho"], en_minutos=UN_RATO)
        with CERROJO:
            todo = _todo()
            todo["salidos"] = [{**y, "hizo": que} if y["id"] == cual else y for y in todo["salidos"]]
            _guarda(todo)
        _visto(cual)


def voz(cual: str) -> bytes:
    """Un recordatorio con la voz de LIV, para la app de Android con LIV cerrada. Si no puede ser, lo dice Android con la suya."""
    x = next((x for x in _todo()["salidos"] if x["id"] == cual), None)
    if x is None or not (x.get("va") or {}).get("dicho"):
        raise Fallo("Ese aviso no se dice en voz alta.", "AVISO_VIEJO", 409)
    with CERROJO:                                  # ya lo ha oido: al tocarlo, la ventana no lo repite
        todo = _todo()
        todo["salidos"] = [{**y, "sonado": True} if y["id"] == cual else y for y in todo["salidos"]]
        _guarda(todo)
    with _HABLA:                                   # el mismo en dos aparatos se le pide a ElevenLabs una vez
        if cual not in _AUDIOS:
            dicho = vozpro.di(x["va"]["dicho"])
            if not dicho:
                raise Fallo("Ahora mismo no tengo mi voz.", "VOZ_NO", 404)
            while len(_AUDIOS) >= 4:
                _AUDIOS.pop(next(iter(_AUDIOS)))
            _AUDIOS[cual] = dicho
        return _AUDIOS[cual]


def abre(cual: str) -> dict | None:
    """Lo que hay que ensenar al tocar un aviso: {"que": "tarea", "dia", "chat", "pc" o el nombre de un panel, "titulo", "texto"}. Lo que ya no
    este (la tarea hecha, el chat borrado) se queda en leer el aviso entero."""
    x = next((x for x in _todo()["salidos"] if x["id"] == cual), None)
    if x is None:
        return None
    va, dicho = x.get("va") or {}, {"titulo": str(x.get("titulo") or "LIV"), "texto": str(x.get("texto") or "")}
    if va.get("dicho"):                            # un recordatorio suyo: la ventana lo dice en voz alta, y ya no se repite en ningun sitio
        dicho["di"] = "" if x.get("sonado") else va["dicho"]
        _visto(cual)
    if va.get("tarea") is not None and (t := tareas.vista_de(va["tarea"])):
        return {"que": "tarea", "tarea": t, "di": dicho.get("di", "")}
    if va.get("cita") is not None and agenda.una(va["cita"]):
        return {"que": "cita", "n": va["cita"], "dia": va.get("dia") or "", **dicho}
    if va.get("dia"):
        return {"que": "dia", "dia": va["dia"], **dicho}
    if isinstance(va.get("correo"), dict):
        recados.oido([cual])                       # lo va a leer: que la ventana no lo diga otra vez
        return {"que": "correo", "correo": va["correo"].get("va") or {}, **dicho}
    if va.get("chat") and trabajos.hay(va["chat"]):
        return {"que": "chat", "chat": va["chat"]}
    return {"que": str(va.get("panel") or "ella"), **dicho}


def _visto(cual: str) -> None:
    """Lo ha tocado: se da por dicho aqui, y de aqui pasa al PC."""
    este = lambda suyo, _dato, _clave: suyo == cual        # noqa: E731
    recados.oido([cual])
    for mira in (avisos.vencidos, agenda.vencidas, tareas.recuerda):
        try:
            mira(deja=este)
        except Exception as exc:                  # noqa: BLE001 - lo peor que pasa es que lo oiga otra vez
            averias.de_fondo(exc, "avisos en la tablet")


def _corta(texto: str) -> str:
    texto = " ".join(str(texto or "").split())
    return texto if len(texto) <= LETRAS else texto[:LETRAS - 1].rstrip() + "…"


def _arma(ahora: float) -> None:
    """Los recordatorios que van a sonar. Solo se miran: quien los da por dichos es quien los dice."""
    luego = dt.datetime.fromtimestamp(ahora + ANTES)
    visto = lambda que: lambda cual, dato, clave: _ARMADOS.setdefault(cual, {"a": ahora + ANTES, "que": que, "dato": dato, "clave": clave}) and False        # noqa: E731
    for que, mira in (("aviso", lambda d: avisos.vencidos(ahora + ANTES, d)), ("cita", lambda d: agenda.vencidas(luego, d)), ("tarea", lambda d: tareas.recuerda(luego, d))):
        try:
            mira(visto(que))
        except Exception as exc:                  # noqa: BLE001 - uno roto no calla a los demas
            averias.de_fondo(exc, "avisos en la tablet")


def _suena(ahora: float) -> None:
    sigue = {"cita": agenda.tarde, "tarea": tareas.tarde}
    for cual, x in list(_ARMADOS.items()):
        cuando = x["clave"] if x["que"] == "aviso" else x["a"]
        if ahora < cuando:
            continue
        if ahora - x["a"] > 3600:                 # ya sono: se recuerda un rato, para no armarlo otra vez
            del _ARMADOS[cual]
            continue
        if x.get("hecho"):
            continue
        x["hecho"] = True
        try:                                      # borrada, hecha o cambiada de hora en estos segundos
            if x["que"] in sigue and sigue[x["que"]](x["clave"], x["dato"], dt.datetime.fromtimestamp(ahora), dt.datetime.fromtimestamp(ahora)) is None:
                continue
        except Exception as exc:                  # noqa: BLE001 - mejor avisado de mas que callado
            averias.de_fondo(exc, "avisos en la tablet")
        x["hecho"] = _encola(cual, *_se_lee(x["que"], x["clave"], x["dato"]), True, "cita" if x["que"] == "cita" else "", ahora=ahora, va=_de_su_clave(x["que"], x["clave"]) | {"dicho": x["dato"]["texto"]})


def _se_lee(de: str, clave, dato: dict) -> tuple[str, str]:
    """(titulo, texto) de un aviso de la persona. Lo que se oye es una frase; lo que se lee de un vistazo, no."""
    try:
        hay = tareas.en_aviso(clave) if de == "tarea" else agenda.en_aviso(clave, dato) if de in ("cita", "agenda") else None
    except Exception as exc:                      # noqa: BLE001 - mejor avisado feo que callado
        averias.de_fondo(exc, "avisos en la tablet")
        hay = None
    return hay or (TITULOS.get({"agenda": "cita"}.get(de, de), "Aviso"), str(dato.get("texto") or ""))


def _de_su_clave(de: str, clave) -> dict:
    """Lo que se abre con el aviso de una tarea o una cita, por la clave con que se apunto."""
    if de not in ("tarea", "cita", "agenda") or not isinstance(clave, (list, tuple)) or len(clave) != 2:
        return {}
    return {"tarea": clave[0]} if de == "tarea" else {"cita": clave[0], "dia": str(clave[1])[:10]}


def _sin_ver(ahora: float) -> None:
    for x in recados.sin_ver():
        if ahora - x["t"] >= NADIE_LO_VE and x["dato"].get("clase") != "aprende":
            suyo = x["clase"] == "avisos"
            titulo, texto = _se_lee(x["de"], x["clave"], x["dato"]) if suyo else (str(x["dato"].get("titulo") or "LIV"), x["dato"].get("corto") or x["dato"].get("texto") or "")
            _encola(x["id"], titulo[:1].upper() + titulo[1:], texto, suyo or x["dato"].get("clase") == "pc", "cita" if x["de"] == "agenda" else "", mira=not suyo, ahora=ahora,
                    va=_de_su_clave(x["de"], x["clave"]) | {"dicho": x["dato"].get("texto") or ""} if suyo else {"panel": PANELES.get(x["dato"].get("clase"), "ella")})


def llega(dato: dict) -> None:
    """Algo que ha descubierto la LIV del PC, con la persona fuera."""
    cual, texto = str(dato.get("id") or ""), dato.get("texto")
    if not cual.startswith("pc_") or len(cual) > 60 or not isinstance(texto, str) or not texto.strip():
        raise Fallo("Ese aviso no viene entero.", "AVISOS_ILEGIBLE", 400)
    if not _encola(cual, str(dato.get("titulo") or "LIV"), texto, dato.get("pedido") is True):
        raise Fallo("Hay muchos avisos esperando a salir.", "AVISOS_LLENO", 503)


# ───── Mandarlo ───────────────────────────────────────────────────────────

def _para(suyo: dict, x: dict) -> dict:
    con = {**({"botones": x["botones"]} if x.get("botones") else {}), **({"voz": True} if suyo["app"] and x.get("voz") else {})}
    return {"id": x["id"], "titulo": x["titulo"], "texto": x["texto"], **con} if suyo["texto"] or x.get("prueba") else {"id": x["id"], "titulo": "LIV", "texto": OCULTO}


def _de_noche(ahora: float) -> bool:
    hora = dt.datetime.fromtimestamp(ahora).hour
    return hora >= NOCHE[0] or hora < NOCHE[1]


def reparte(ahora: float | None = None) -> None:
    ahora = time.time() if ahora is None else ahora
    with CERROJO:
        todo = _todo()
    if not todo["cola"]:
        return
    calla, sin_ver, llave = todo["noche"] and _de_noche(ahora), {x["id"] for x in recados.sin_ver()}, ""
    suyos = {a["id"]: a for a in aparatos.con_avisos()}
    for x in todo["cola"]:
        quedan = [a for a in x["faltan"] if a in suyos]
        resto = int(x["t"] + DURA.get(x.get("clase"), DURA[""]) - ahora)
        if resto <= 0 or x["mira"] and x["id"] not in sin_ver:
            quedan = []
        elif calla and not x["urge"] or ahora < x["luego"]:
            continue
        else:
            llave = llave or _llave()
            for a in list(quedan):
                como = webpush.manda(suyos[a]["suyo"], _para(suyos[a], x), llave, resto, x["urge"])
                if como == "luego":
                    continue
                quedan.remove(a)
                if como == "fuera":
                    aparatos.pon_aviso(a, None)
        with CERROJO:                              # se escribe despues de cada uno: un corte repite como mucho este, con su mismo numero
            hay = _todo()
            veces = x["veces"] + 1
            hay["cola"] = [y if y["id"] != x["id"] else {**y, "faltan": quedan, "veces": veces, "luego": ahora + min(600, 15 * 2 ** min(veces, 6))} for y in hay["cola"] if y["id"] != x["id"] or quedan]
            _guarda(hay)


def da_vuelta(ahora: float | None = None, quieto=lambda: None) -> None:
    """`quieto`: segundos sin que nadie toque ninguna ventana."""
    ahora = time.time() if ahora is None else ahora
    if not aparatos.con_avisos():
        _ARMADOS.clear()
        return
    _arma(ahora)
    _suena(ahora)
    _sin_ver(ahora)
    for x in al_terminar.salen(quieto, NADIE_LO_VE, ahora):
        _encola(x["id"], x["titulo"], x["texto"], x["pedido"], ahora=ahora, va={"chat": x["chat"]})
    reparte(ahora)


def ronda(salir, quieto=lambda: None) -> None:
    while not salir.wait(CADA):
        try:
            da_vuelta(quieto=quieto)
        except Exception as exc:                  # noqa: BLE001 - un aviso que no sale no tumba el servidor
            averias.de_fondo(exc, "avisos en la tablet")
