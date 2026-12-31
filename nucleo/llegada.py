"""Avisar de que ha llegado un correo.

Cada minuto se mira, sin marcar nada, si en alguna bandeja de entrada hay uno sin leer posterior al ultimo que se vio. Si lo
hay, se dice una vez: de que cuenta es, de quien y el asunto. Varios de la misma cuenta van en un solo aviso. Lo hacen por su
lado el PC, que lo ensena en Windows, y el servidor, que lo manda a la tablet y al telefono: cada uno apunta por donde va.

La primera vez que se mira una cuenta solo cuenta lo de los ultimos minutos: lo de antes, la persona ya lo conoce. Lo que dice un
correo lo escribe otro: se ensena, y no se le cuenta a Claude.
"""
from __future__ import annotations

import hashlib
import imaplib
import threading
import time

from . import averias, buzones, cobros, correo, lugar, pedidos, recados

CADA = 60.0                      # segundos entre dos miradas
CERROJO = threading.RLock()
RECIEN = 300                     # segundos: lo que cuenta como nuevo en una cuenta que se mira por primera vez
SE_LEEN = 3                      # los que se dicen uno a uno; del resto, cuantos son
_VISTO: dict[str, dict] = {}     # lo apuntado, tambien en memoria: con el disco lleno no se repite el aviso cada minuto


def puesto() -> bool:
    return lugar.ajustes().get("correo_avisa") is not False


def pon(si) -> None:
    lugar.ajusta(correo_avisa=si is True)


def _visto() -> dict:
    got = lugar.lee(lugar.LLEGADO, {})
    hay = got.get("visto") if isinstance(got, dict) else None
    hay = {k: v for k, v in hay.items() if isinstance(v, dict) and type(v.get("n")) is int} if isinstance(hay, dict) else {}
    return {**hay, **_VISTO}


def _apunta(direccion: str, dato: dict) -> None:
    with CERROJO:
        _VISTO[direccion.lower()] = dato
        propias = buzones.propias()
        try:
            lugar.guarda(lugar.LLEGADO, {"visto": {k: v for k, v in _visto().items() if k in propias}})
        except OSError as exc:
            averias.de_fondo(exc, "correo nuevo")


def _de_una(direccion: str) -> tuple[dict, list[dict], str]:
    """(por donde se va, los nuevos sin leer del mas viejo al mas reciente, su carpeta) de una cuenta."""
    antes = _visto().get(direccion.lower())
    with correo._visita(buzones.marca(direccion, "")) as (buzon, sitio):
        correo._abre(buzon, sitio)
        serie = (buzon.response("UIDVALIDITY")[1] or [b""])[0] or b""
        serie = serie.decode("ascii", "replace")
        if antes is None or antes.get("serie") != serie:         # la primera vez, o el servidor ha vuelto a contar
            antes = {"n": max(correo._busca(buzon, [], []), default=0), "serie": serie}
            sin_leer = correo._busca(buzon, ["UNSEEN"], [])[:SE_LEEN]
            llego = {n: imaplib.Internaldate2tuple(b'INTERNALDATE "' + d["llego"].encode("ascii", "replace") + b'"') for n, d in correo._trae(buzon, sin_leer, correo.LISTADO).items()}
            nuevos = sorted(n for n, cuando in llego.items() if cuando and time.time() - time.mktime(cuando) < RECIEN)
        else:
            nuevos = sorted(n for n in correo._busca(buzon, ["UNSEEN"], []) if n > antes["n"])
        if not nuevos:
            return antes, [], sitio["lee"]
        datos = correo._trae(buzon, nuevos[-SE_LEEN:], correo.LISTADO)
    out = [{"n": n} for n in nuevos[:-SE_LEEN]]
    for n in nuevos[-SE_LEEN:]:
        cabeceras = correo._mensaje(datos[n]["cuerpo"]) if n in datos else None
        nombre, suya = correo.email.utils.parseaddr(correo._cabecera(cabeceras, "From")) if cabeceras else ("", "")
        out.append({"n": n, "quien": correo._corta(nombre or suya or "Alguien", 60),
                    "asunto": correo._corta(correo._cabecera(cabeceras, "Subject") if cabeceras else "", 120) or "(sin asunto)"})
    return {"n": max(antes["n"], nuevos[-1]), "serie": serie}, out, sitio["lee"]


def mira() -> list[dict]:
    """Lo que ha llegado en cada cuenta desde la ultima vez: {"cuenta", "carpeta", "correos", "va"}. No lo da por visto: eso, `cuenta`."""
    out = []
    for una in buzones.cuentas():                 # que una no conteste no calla a la otra
        try:
            va, nuevos, carpeta = _de_una(una["direccion"])
        except Exception:                         # noqa: BLE001 - sin red o con la clave cambiada: se vera al abrir el correo
            continue
        if nuevos:
            out.append({"cuenta": una["direccion"], "carpeta": carpeta, "correos": nuevos, "va": va})
        elif _visto().get(una["direccion"].lower()) != va:
            _apunta(una["direccion"], va)
    return out


def _para(direccion: str) -> str:
    """De quien es la bandeja, cuando hay mas de una."""
    if not buzones.varias():
        return ""
    una = buzones.cuenta(direccion)
    suya = buzones.empresa(una) if una else None
    return suya["nombre"] if suya else direccion


def aviso(cuenta: str, carpeta: str, correos: list[dict]) -> dict:
    """Unos correos de una cuenta, en un aviso. Uno solo se abre; con varios, la bandeja."""
    para, n = _para(cuenta), len(correos)
    vistos = [c for c in correos if c.get("quien")][-SE_LEEN:][::-1]
    lineas = [f"{c['quien']}: {c['asunto']}" for c in vistos]
    if n > len(lineas):
        lineas.append(f"y {n - len(lineas)} más")
    huella = hashlib.sha1(cuenta.lower().encode()).hexdigest()[:8]
    return {"id": f"correo_{huella}_{correos[-1]['n']}", "clase": "correo", "titulo": ("Correo" if n == 1 else f"{n} correos nuevos") + (f" para {para}" if para else " nuevo" if n == 1 else ""),
            "texto": " · ".join(lineas), "correo": {"abre": correos[0]["n"], "carpeta": carpeta} if n == 1 else {"sitio": "entrada", "cuenta": cuenta, "refresca": True},
            "de": {"cuenta": cuenta, "carpeta": carpeta, "correos": correos[-50:]}}


def _ya_se_dicen() -> set[str]:
    """Los que se van a decir de otra manera: un pago, unas observaciones, un presupuesto que piden."""
    out = set()
    for todo, cuales in ((cobros._todo(), "cobros"), (pedidos._todo(), "pedidos")):
        if todo["avisa"]:
            out |= {str(x.get("llave")) for x in todo[cuales]}
    return out


def cuenta(llegan: list[dict], suyos: bool = True, manda=None) -> list[dict]:
    """Decirlo. `suyos`: si es este sitio quien avisa de los pagos y los pedidos, que entonces no se dicen dos veces. `manda`: en el
    servidor, a la tablet y al telefono."""
    ya, out = _ya_se_dicen() if suyos and llegan else set(), []
    for x in llegan:
        van = [c for c in x["correos"] if buzones.llave(x["carpeta"], c["n"]) not in ya]
        if van and puesto():
            dicho = aviso(x["cuenta"], x["carpeta"], van)
            if manda is not None:
                manda(dicho)
            recados.deja(dicho["id"], "novedades", {k: v for k, v in dicho.items() if k not in ("id", "de")}, de="correo")
            out.append(dicho)
        _apunta(x["cuenta"], x["va"])             # despues de dejarlo: si se corta aqui, vuelve con el mismo numero y no se repite
    return out
