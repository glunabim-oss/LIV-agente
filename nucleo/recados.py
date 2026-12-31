"""Lo que LIV tiene que decirle a la persona sin que se lo pregunte, hasta que la ventana confirma que se lo ha ensenado.

Un aviso, una cita que esta al caer, el recordatorio de una tarea, su resumen, un archivo que llega: quien lo descubre lo deja
aqui, y solo entonces lo da por dicho. Aqui se escribe en el disco, se le da a la ventana con cada latido y se quita cuando ella
confirma. Si la respuesta se pierde, o LIV se cierra antes, vuelve a salir con el mismo identificador: asi no se pierde, y la
ventana sabe que ya lo ha ensenado.

Lo que llega tarde no se dice como si fuera entonces: se vuelve a preguntar a quien lo descubrio como queda dicho ahora, y si ya no
viene a cuento (la tarea esta hecha, la cita se borro), no se dice.
"""
from __future__ import annotations

import datetime as dt
import threading
import time
import uuid

from . import agenda, averias, avisos, cobros, iniciativa, lugar, pedidos, porcobrar, sin_contestar, tareas

OTRA_VEZ = 6                    # segundos sin confirmar, y se vuelve a dar a la ventana
TARDE = 120                     # segundos, y hay que decirlo de otra manera
VIEJO = 7 * 86400               # una novedad de hace mas de una semana ya no lo es. Un aviso de la persona, siempre se da
CABEN = 300                     # con tantos sin confirmar no se cogen mas de quien puede volver a traerlos. Los que hay no se tiran nunca
CLASES = ("avisos", "novedades")

CERROJO = threading.Lock()
_HAY: list[dict] = []           # {"id", "clase", "de", "clave", "dato", "nota", "t"}
_DADO: dict[str, float] = {}    # cuando se le dio cada uno a la ventana
_DICHOS: set[str] = set()       # confirmados desde que se abrio LIV: si alguien los vuelve a traer, ya estan
_FALTA = [False]                # hay algo que el disco no ha dejado escribir

# Como se dice ahora algo que llega tarde. None: ya no hace falta decirlo. Lo que no esta aqui se dice igual.
AHORA = {"aviso": avisos.tarde, "agenda": agenda.tarde, "tarea": tareas.tarde, "resumen": iniciativa.tarde, "ojo": iniciativa.tarde, "balance": iniciativa.tarde_balance,
         "cobro": cobros.tarde, "porcobrar": porcobrar.tarde, "sincontestar": sin_contestar.tarde, "pedido": pedidos.tarde,
         "correo": lambda *_: None}               # el de hace un rato ya se ve en la bandeja, con los demas


def _guarda() -> bool:
    """Con el cerrojo cogido."""
    try:
        lugar.guarda(lugar.RECADOS, {"recados": _HAY})
        _FALTA[0] = False
    except OSError:
        _FALTA[0] = True                          # se vuelve a intentar con cada latido
    return not _FALTA[0]


def recupera() -> None:
    """Al abrir LIV: lo que no consta que se llegara a decir."""
    got = lugar.lee(lugar.RECADOS, {})
    lista = got.get("recados") if isinstance(got, dict) else None
    with CERROJO:
        _HAY[:] = [{**x, "nota": str(x.get("nota") or "")} for x in (lista if isinstance(lista, list) else [])
                   if isinstance(x, dict) and isinstance(x.get("id"), str) and x.get("clase") in CLASES and isinstance(x.get("dato"), dict)
                   and isinstance(x.get("t"), (int, float))]
        _DADO.clear()
        _DICHOS.clear()
        _FALTA[0] = False


def deja(cual: str, clase: str, dato: dict, nota: str = "", de: str = "", clave=None, t: float | None = None) -> bool:
    """Un recado. `cual`: su identificador, siempre el mismo para la misma cosa. `de` y `clave`: a quien se le pregunta como queda si
    llega tarde. Da si ya esta a salvo en el disco: hasta entonces, quien lo trae no lo da por dicho.

    Aqui no se tira nada que la ventana no haya confirmado. Si se juntan demasiados, un aviso nuevo se queda en su sitio (la agenda, la
    tarea) y vuelve a venir; una novedad no tiene donde quedarse, asi que se coge siempre, y caduca sola a la semana."""
    with CERROJO:
        if cual in _DICHOS:
            return True
        if any(x["id"] == cual for x in _HAY):
            return _guarda() if _FALTA[0] else True
        if clase == "avisos" and len(_HAY) >= CABEN:
            return False
        _HAY.append({"id": cual, "clase": clase, "de": de, "clave": clave, "dato": dato, "nota": nota, "t": time.time() if t is None else t})
        return _guarda()


def novedad(dato: dict) -> None:
    """Algo que ha visto LIV sola."""
    dato = dict(dato)
    nota, clase = dato.pop("nota", ""), dato.get("clase")
    de = clase if clase in ("resumen", "ojo", "cobro", "porcobrar", "sincontestar", "balance") or clase == "pedido" and dato.get("pedido") else ""
    clave = dato[clase]["id"] if de in ("cobro", "pedido") else None
    deja("n_" + uuid.uuid4().hex[:12], "novedades", dato, nota or f"[LIV le ha dicho por su cuenta: {dato['texto']}]", de, clave)


def _como_queda(x: dict, reloj: float) -> dict | None:
    """Lo mismo, dicho a esta hora."""
    if reloj - x["t"] <= TARDE:
        return x["dato"]
    if x["clase"] == "novedades" and reloj - x["t"] > VIEJO:
        return None
    if x["de"] not in AHORA:
        return x["dato"]
    try:
        return AHORA[x["de"]](x["clave"], x["dato"], dt.datetime.fromtimestamp(x["t"]), dt.datetime.fromtimestamp(reloj))
    except Exception as exc:                      # noqa: BLE001 - mejor dicho como estaba que callado
        averias.de_fondo(exc, "recados")
        return x["dato"]


def dame(reloj: float | None = None, ahora: float | None = None) -> list[dict]:
    """Lo que hay que ensenar ahora: {"clase", "dato", "nota"}. La `nota`, para el modelo, solo la primera vez."""
    reloj, ahora = time.time() if reloj is None else reloj, time.monotonic() if ahora is None else ahora
    with CERROJO:
        if _FALTA[0]:
            _guarda()
        van = [(x, x["id"] not in _DADO) for x in _HAY if x["id"] not in _DADO or ahora - _DADO[x["id"]] >= OTRA_VEZ]
        for x, _primera in van:
            _DADO[x["id"]] = ahora
    out, sobran = [], []
    for x, primera in van:                        # sin el cerrojo: se pregunta a otros, que tienen el suyo
        dato = _como_queda(x, reloj)
        if dato is None:
            sobran.append(x["id"])
            continue
        dato = {k: v for k, v in dato.items() if k != "nota"}
        out.append({"clase": x["clase"], "dato": {**dato, "id": x["id"]}, "nota": x["nota"] if primera else ""})
    if sobran:
        oido(sobran)
    return out


def esperan() -> int:
    """Cuantos avisos hay sin confirmar, sin darlos: es lo unico que se dice con la ventana bloqueada."""
    with CERROJO:
        return sum(1 for x in _HAY if x["clase"] == "avisos")


def sin_ver() -> list[dict]:
    """Lo que ninguna ventana ha confirmado todavia, sin darlo por ensenado."""
    with CERROJO:
        return [{**x} for x in _HAY]


def oido(cuales) -> None:
    """La ventana confirma los que ha ensenado. Uno que no este no es un error: ya estaba confirmado."""
    cuales = {str(x) for x in cuales} if isinstance(cuales, list) else set()
    with CERROJO:
        suyos = {x["id"] for x in _HAY} & cuales
        if suyos:
            _HAY[:] = [x for x in _HAY if x["id"] not in suyos]
            _DICHOS.update(suyos)
            for x in suyos:
                _DADO.pop(x, None)
            _guarda()
