"""Lo que la ventana necesita para seguir donde estaba: el turno que hay en marcha, o el ultimo, linea a linea.

La ventana se recarga, se corta o se cierra; el turno sigue aqui. Cada linea lleva de que turno es y su numero, asi que
quien se perdio algo pide desde donde se quedo. De cada chat se guarda el ultimo, y solo mientras LIV esta abierta: lo hablado
de otros dias esta en el diario, y lo que se hace en los planos, en su historial.

Lo que si se escribe en el disco es el turno que esta en marcha hablando con ella, mientras dura (los chats de «Trabajar»
tienen su hoja): si LIV se cierra a mitad, al abrirla se sabe que se le pidio y que llego a hacer.
"""
from __future__ import annotations

import re
import threading
import time
import uuid

from . import lugar
from .errores import Fallo

V = 1
HILOS = re.compile(r"liv|trabajo|t_[0-9a-f]{12}")       # con ella, desde un panel, o un chat de «Trabajar»
COMO = ("completo", "parado", "fallo")


NO_LO_HAGO = "No he podido apuntar en el disco lo que iba a hacer, y no cambio nada sin apuntarlo antes. No he tocado nada. Mira si queda sitio."
SIN_FOTOS = "Las imágenes que mandaste con esto no se guardaron: si lo vuelves a pedir, ponlas otra vez."
CORTADO = "LIV se cerró a mitad de esto. {} Mira cómo quedó antes de volver a pedirlo."
SIN_CLIC = "Esperaba tu permiso para «{}» y LIV se cerró antes de que contestaras: no se hizo. Si todavía lo quieres, pídemelo otra vez."


def apunta_a_medias(turno: str, dicho: str, hizo=(), espera=(), acabo: bool = False, iba=(), fotos: int = 0, exige: bool = False) -> None:
    """Lo pedido y lo que va hecho, antes de seguir. `espera`: las tarjetas que siguen sin contestar. `acabo`: no se esta
    haciendo nada, solo falta su clic. `iba`: lo que se va a cambiar ahora mismo. Que no se pueda escribir no para la
    conversacion; pero si se va a cambiar algo (`exige`), no se hace."""
    try:
        lugar.guarda(lugar.A_MEDIAS, {"turno": turno, "dicho": dicho[:4000], "hizo": list(hizo)[-40:], "acabo": acabo,
                                      **({"espera": [str(x)[:400] for x in espera]} if espera else {}),
                                      **({"iba": [str(x)[:400] for x in list(iba)[-6:]]} if iba else {}), **({"fotos": fotos} if fotos else {})})
    except OSError:
        if exige:
            raise Fallo(NO_LO_HAGO, "TRABAJOS_DISCO", 500) from None


def acaba_a_medias(turno: str, dicho: str = "", hizo=(), espera=()) -> None:
    """El turno ha acabado. Si deja algo esperando un clic, lo pedido no: se apunta que, por si LIV se cierra antes."""
    if espera:
        apunta_a_medias(turno, dicho, hizo, espera, True)
        return
    try:
        if (lugar.lee(lugar.A_MEDIAS, {}) or {}).get("turno") == turno:
            lugar.insiste(lambda: lugar.A_MEDIAS.unlink(missing_ok=True))
    except (OSError, AttributeError):
        pass


def cortado() -> dict | None:
    """El turno que se quedo a mitad cuando LIV se cerro, como si fuera uno ya acabado: lo que hizo, y que no se sabe el resto."""
    d = lugar.lee(lugar.A_MEDIAS, {})
    if not isinstance(d, dict) or not isinstance(d.get("turno"), str):
        return None
    hizo = [{"t": "accion", "ve": str(x.get("ve") or "")[:400], "ok": bool(x.get("ok"))} for x in d.get("hizo") or [] if isinstance(x, dict)]
    bien = [x["ve"] for x in hizo if x["ok"]]
    lista = lambda cual: [str(x) for x in d.get(cual) or []] if isinstance(d.get(cual) or [], list) else []       # noqa: E731
    espera, iba = lista("espera"), lista("iba")
    dice = " ".join((["Consta que hizo: " + "; ".join(bien[-6:]) + "."] if bien else [])
                    + (["Iba a hacer «" + "», «".join(iba) + "»: puede estar hecho, o a medias."] if iba else ["Puede que algo más."] if bien
                       else ["No consta que hiciera nada, pero puede que sí."]))
    notas = [] if d.get("acabo", bool(espera)) else [CORTADO.format(dice)]
    notas += [SIN_CLIC.format("», «".join(espera))] if espera else []
    notas += [SIN_FOTOS] if notas and d.get("fotos") else []
    if not notas:
        return None                                # solo dijo que no a algo: no quedo nada a medias
    eventos = [*hizo, *({"t": "nota", "d": n} for n in notas), {"t": "fin", "como": "completo"}]
    return {"id": d["turno"], "dicho": str(d.get("dicho") or ""), "hilo": "liv", "marcha": False,
            "eventos": [{**e, "turno": d["turno"], "sec": i} for i, e in enumerate(eventos, 1)]}


class Sesion:
    def __init__(self):
        self._cerrojo = threading.Lock()
        self._id, self._dicho, self._hilo = "", "", ""
        self._lineas: list[dict] = []
        self._marcha = False
        self._empezo = 0.0

    @property
    def id(self) -> str:
        return self._id

    def empieza(self, dicho: str = "", hilo: str = "") -> str:
        with self._cerrojo:
            self._id, self._dicho, self._marcha, self._lineas = "tu_" + uuid.uuid4().hex, dicho, True, []
            self._empezo = time.monotonic()
            self._hilo = hilo if HILOS.fullmatch(hilo or "") else ""
            return self._id

    def apunta(self, turno: str, evento: dict) -> dict:
        """La linea, con su numero. `fin` cierra el turno; despues ya no se le anade nada."""
        with self._cerrojo:
            if turno != self._id or not self._marcha:
                return evento
            evento = {**evento, "turno": turno, "sec": len(self._lineas) + 1}
            self._lineas.append(evento)
            if evento["t"] == "fin":
                self._marcha = False
            return evento

    def como(self) -> str:
        """Como acabo: completo, parado o fallo. Vacio si sigue."""
        with self._cerrojo:
            return str(self._lineas[-1].get("como") or "") if self._lineas and self._lineas[-1]["t"] == "fin" else ""

    def muda(self, hilo: str) -> None:
        """Lo que empezo hablando con ella ha resultado ser un trabajo."""
        with self._cerrojo:
            self._hilo = hilo

    def olvida(self) -> None:
        """Conversacion nueva: lo de antes no vuelve al recargar."""
        with self._cerrojo:
            if not self._marcha:
                self._id, self._dicho, self._hilo, self._lineas = "", "", "", []

    def turno(self, visto: str = "", sec=0) -> dict | None:
        """El turno, con las lineas que faltan: todas, o las que van detras de `sec` si es el que ya se estaba viendo."""
        with self._cerrojo:
            if not self._id:
                return None
            desde = max(0, sec) if visto == self._id and isinstance(sec, int) else 0
            return {"id": self._id, "dicho": self._dicho, "hilo": self._hilo, "marcha": self._marcha, "eventos": self._lineas[desde:],
                    **({"lleva": round(time.monotonic() - self._empezo, 1)} if self._marcha else {})}
