"""Las reglas de un cambio en un programa: en que estado esta, que se sabe de el y si se puede volver a proponer.

Un cambio (una operacion) pasa por tres preguntas que no se mezclan:

- Que sabemos del intento: lo dice la respuesta del programa, y ya no cambia nunca.
- Que se observa ahora: lo dice una lectura, con su hora. Puede haber varias.
- Se puede volver a proponer: lo dice la tabla de aqui, no quien pregunta.

La promesa que sostiene todo: LIV no repite sola una escritura de resultado incierto. No es «exactamente una vez»: si
AutoCAD no contesta, desde fuera no se puede saber si lo hizo, y entonces se dice que no se sabe.

Aqui no se habla con ningun programa ni se guarda nada: son cuentas puras. Lo guarda `almacen`, y lo usan los cambios de
`plano_autocad` por medio de `historial`.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Literal, Protocol

from .errores import Fallo
from .propuesta import Propuesta

# ───── Que sabemos del intento ─────
NO_ENVIADO = "no_enviado"                         # no salio de aqui
RECHAZADO = "rechazado_sin_empezar"               # el programa dijo que no lo empezaba
REVERTIDO = "revertido"                           # lo empezo, fallo y lo deshizo entero
RESPONDIDO = "respondido"                         # dijo que estaba hecho
SIN_RESPUESTA = "sin_respuesta"                   # no se sabe: tardo, se corto o contesto algo que no se entiende
SABIDO = (NO_ENVIADO, RECHAZADO, REVERTIDO, RESPONDIDO, SIN_RESPUESTA)

# ───── Que se observa ahora ─────
# No se ve ningun cambio desde antes del intento. No prueba que no se ejecutara: que no empezo solo lo dice el intento
# (`NO_ENVIADO`, `RECHAZADO`), y asi se cuenta.
SIN_CAMBIOS = "sin_cambios"
COMO_EL_RESULTADO = "como_el_resultado"
COMO_ANTES = "como_antes"                         # el contenido coincide, pero pudo hacerse y deshacerse
OTRA_COSA = "otra_cosa"
ILEGIBLE = "ilegible"                             # no se ha podido leer, o no se puede distinguir
OBSERVADO = (SIN_CAMBIOS, COMO_EL_RESULTADO, COMO_ANTES, OTRA_COSA, ILEGIBLE)

# ───── Se puede volver a proponer ─────
# «Volver a proponer» es leer de nuevo, hacer otra propuesta y pedir otro clic. Repetir, nunca.
SI, SI_LO_PIDES, SI_LO_RESUELVES, NO, NO_HACE_FALTA = "si", "si_lo_pides", "si_lo_resuelves", "no", "no_hace_falta"

# ───── La maquina de estados ─────
PASOS = {
    "propuesta": {"esperando": "se ensena la tarjeta"},
    "esperando": {"lista": "la persona aprueba esa huella", "cancelada": "dijo que no, caduco o cambio"},
    "lista": {"reclamada": "gasta la aprobacion", "cancelada": "ya no esta vigente"},
    "reclamada": {"esperando": "se corto antes de enviar: hace falta otro clic", "enviando": "anotado antes de enviar",
                  "fallida": "no llego a enviarse"},
    "enviando": {"fallida": "consta que no empezo", "verificando": "respuesta clara", "incierta": "sin respuesta clara"},
    "verificando": {"completada": "comprobada, o segun el programa", "parcial": "hay diferencias", "incierta": "se contradicen"},
    "incierta": {"completada": "el resultado esta", "fallida": "se deshizo entero", "no_consta": "no contesto y no se ve ningun cambio",
                 "declarada": "lo dice la persona"},
    "declarada": {"resuelta_por_ti": "y consta que el programa ya no sigue con ello"},
    "completada": {}, "parcial": {}, "fallida": {}, "no_consta": {}, "cancelada": {}, "resuelta_por_ti": {},
}
ESTADOS = tuple(PASOS)
# «fallida» es que consta: no empezo, o se deshizo. «no_consta», que no contesto y que donde se notaria no se nota nada: el
# sitio queda libre, porque el programa ya no sigue con ello, pero lo de antes se guarda y no se vuelve a proponer sola.
SIN_EFECTO = frozenset({"fallida", "no_consta"})
CERRADOS = frozenset(e for e, sigue in PASOS.items() if not sigue)
# Mientras tanto, nadie mas escribe en ese destino. Que la persona diga como quedo no prueba que el programa haya acabado.
OCUPAN = frozenset({"reclamada", "enviando", "verificando", "incierta", "declarada"})
DECLARA = {"se_hizo": "La persona dice que se hizo.", "no_se_hizo": "La persona dice que no se hizo.",
           "arreglado": "La persona lo ha dejado como quería."}


@dataclass(frozen=True)
class Capacidades:
    """Lo que un programa permite asegurar de verdad. Lo que no puede asegurar limita lo que LIV hace con el."""
    al_escribir: Literal["nada", "destino", "estado"] = "nada"     # que comprueba en el momento de escribir
    atomico: bool = False
    clave_de_intento: bool = False                # rechaza un intento ya hecho
    consulta_intento: bool = False                # se le puede preguntar como acabo


@dataclass(frozen=True)
class Veredicto:
    estado: str
    como: str                                     # comprobada, segun_el_programa, observada, o vacio
    repetir: str
    dice: str


class Adaptador(Protocol):
    """Uno por programa. Aqui no se decide nada: se prepara, se manda una vez y se mira."""
    capacidades: Capacidades

    def prepara(self, pedido: dict) -> Propuesta: ...                  # solo lee
    def ejecuta(self, propuesta: Propuesta, intento: str) -> str: ...   # una llamada; nunca reintenta. Da lo sabido
    def observa(self, propuesta: Propuesta) -> str: ...                # solo lee. Da lo observado


# ───── Las dos tablas: de lo sabido y lo observado, a como queda ─────
_NO_SE_HIZO = Veredicto("fallida", "", SI, "No se ha hecho.")
_SE_CONTRADICE = "El programa dice una cosa y al leerlo se ve otra. No lo doy por hecho ni por fallido."
_TABLA = {
    **{(s, o): _NO_SE_HIZO for s in (NO_ENVIADO, RECHAZADO) for o in OBSERVADO},      # ese intento no toco nada, se vea lo que se vea
    (REVERTIDO, SIN_CAMBIOS): Veredicto("fallida", "", SI, "Falló y se deshizo entero. No ha quedado nada a medias."),
    (REVERTIDO, COMO_ANTES): Veredicto("fallida", "", SI, "Falló y se deshizo entero. No ha quedado nada a medias."),
    (REVERTIDO, ILEGIBLE): Veredicto("fallida", "segun_el_programa", SI, "Según el programa, falló y se deshizo entero. No lo he podido comprobar."),
    (REVERTIDO, COMO_EL_RESULTADO): Veredicto("incierta", "", SI_LO_RESUELVES, _SE_CONTRADICE),
    (REVERTIDO, OTRA_COSA): Veredicto("incierta", "", SI_LO_RESUELVES, _SE_CONTRADICE),
    (RESPONDIDO, COMO_EL_RESULTADO): Veredicto("completada", "comprobada", NO_HACE_FALTA, "Hecho y comprobado."),
    (RESPONDIDO, ILEGIBLE): Veredicto("completada", "segun_el_programa", NO_HACE_FALTA, "Hecho, según el programa. No lo he podido comprobar."),
    (RESPONDIDO, OTRA_COSA): Veredicto("parcial", "", SI_LO_PIDES, "El programa dice que está hecho, pero no todo ha quedado como se esperaba."),
    (RESPONDIDO, SIN_CAMBIOS): Veredicto("incierta", "", SI_LO_RESUELVES, _SE_CONTRADICE),
    (RESPONDIDO, COMO_ANTES): Veredicto("incierta", "", SI_LO_RESUELVES, _SE_CONTRADICE),
    (SIN_RESPUESTA, SIN_CAMBIOS): Veredicto("no_consta", "", SI_LO_PIDES, "No contestó, y no se ve ningún cambio desde entonces: está como antes. No me consta si llegó a empezar."),
    (SIN_RESPUESTA, COMO_EL_RESULTADO): Veredicto("completada", "observada", NO_HACE_FALTA, "Está hecho: lo he visto al leerlo. El programa no contestó."),
    (SIN_RESPUESTA, COMO_ANTES): Veredicto("incierta", "", SI_LO_RESUELVES, "No contestó. Está como antes, pero algo cambió entre medias: no sé si se hizo y se deshizo."),
    (SIN_RESPUESTA, OTRA_COSA): Veredicto("incierta", "", SI_LO_RESUELVES, "No contestó, y lo que veo no es ni lo de antes ni lo previsto."),
    (SIN_RESPUESTA, ILEGIBLE): Veredicto("incierta", "", NO, "No contestó y no lo puedo leer. No sé si se hizo, así que no lo repito."),
}
SIGUE = Veredicto("incierta", "", NO, "Puede que el programa siga con ello. No lo repito: espero y vuelvo a mirar.")


def dictamina(sabido: str, observado: str, puede_seguir: bool = False) -> Veredicto:
    """Como queda, sin adivinar. Si el programa puede seguir con ello, lo que se vea ahora no prueba nada."""
    if sabido not in SABIDO or observado not in OBSERVADO:
        raise ValueError(f"no conozco «{sabido}» con «{observado}»")
    if sabido == SIN_RESPUESTA and puede_seguir:
        return SIGUE
    return _TABLA[sabido, observado]


def repite_sola(escribe: bool) -> bool:
    """Lo unico que LIV reintenta sin preguntar: una lectura."""
    return not escribe


def acotada(cap: Capacidades) -> bool:
    """Un permiso para varias cosas a la vez («estos diez planos, hoy») solo vale si el programa comprueba, en el
    momento de escribir, que todo sigue como se aprobo."""
    return cap.al_escribir == "estado"


def limite(cap: Capacidades) -> str:
    """Lo que hay que decir en la tarjeta. Vacio si no queda ningun hueco."""
    return {"estado": "",
            "destino": "No edites el dibujo hasta que termine: si cambias algo en ese instante, puede que no me entere.",
            "nada": "Este programa no comprueba dónde ni sobre qué escribe: déjalo quieto hasta que termine."}[cap.al_escribir]


# ───── La operacion ─────

def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _escrito(que) -> str:
    """Siempre las mismas letras para lo mismo: de aqui sale la huella."""
    return json.dumps(que, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Observacion:
    que: str
    cuando: str
    datos: str = "{}"                             # cuantos se han comprobado, cuanto se desvian...: ya escrito


@dataclass(frozen=True)
class Intento:
    id: str
    empezo: str
    enviado: str = ""                             # cuando se anoto «voy a enviar»
    sabido: str = ""                              # vacio mientras no conste. Una vez puesto, no cambia
    codigo: str = ""                              # el del programa, para saber por que
    observado: tuple[Observacion, ...] = ()


@dataclass(frozen=True)
class Operacion:
    """Un cambio concreto sobre un sitio concreto. No se modifica: si algo cambia, es otra operacion."""
    id: str
    destino: str                                  # donde: «autocad:<pid>:<dibujo>»
    accion: str
    crudo: str                                    # parametros, unidades, estado esperado, resultado esperado y alcance
    creada: str
    estado: str = "propuesta"
    aprobada: str = ""                            # cuando; se vacia al gastarla
    intentos: tuple[Intento, ...] = ()
    veredicto: Veredicto | None = None
    declarado: str = ""                           # lo que dijo la persona, si la resolvio ella
    declarado_cuando: str = ""
    huella: str = field(init=False, default="")

    def __post_init__(self):
        cruda = _escrito([self.destino, self.accion, json.loads(self.crudo)])
        object.__setattr__(self, "huella", "sha256:" + hashlib.sha256(cruda.encode("utf-8")).hexdigest())

    @property
    def contenido(self) -> dict:
        return json.loads(self.crudo)

    @property
    def ultimo(self) -> Intento | None:
        return self.intentos[-1] if self.intentos else None

    @property
    def ocupa(self) -> bool:
        return self.estado in OCUPAN

    @property
    def abierta(self) -> bool:
        return self.estado not in CERRADOS


CONTENIDO = ("parametros", "unidades", "antes", "despues", "alcance")


def crea(destino: str, accion: str, **contenido) -> Operacion:
    """Los textos de la tarjeta no van aqui: cambiar una palabra no cambia lo que se aprueba."""
    if sobra := set(contenido) - set(CONTENIDO):
        raise ValueError(f"una operación no lleva «{sorted(sobra)[0]}»")
    if not destino or not accion or "parametros" not in contenido:
        raise ValueError("una operación lleva destino, acción y parámetros")
    return Operacion("op_" + uuid.uuid4().hex, destino, accion, _escrito(contenido), ahora())


def _a(op: Operacion, estado: str, **mas) -> Operacion:
    if estado not in PASOS[op.estado]:
        raise Fallo(f"Esto no puede pasar de «{op.estado}» a «{estado}».", "OPERACION_PASO", 409)
    return replace(op, estado=estado, **mas)


def _anota(op: Operacion, **mas) -> tuple[Intento, ...]:
    return (*op.intentos[:-1], replace(op.intentos[-1], **mas))


def ensena(op: Operacion) -> Operacion:
    return _a(op, "esperando")


def decide(op: Operacion, si: bool, huella: str) -> Operacion:
    """El clic vale para lo que la persona tenia delante, y para nada mas."""
    if op.estado != "esperando":
        raise Fallo("Esto ya no está esperando tu permiso.", "OPERACION_TARDE", 409)
    if huella != op.huella:
        raise Fallo("Lo que has visto no es lo que hay ahora. No he hecho nada: míralo otra vez.", "OPERACION_OTRA", 409)
    return _a(op, "lista", aprobada=ahora()) if si else _a(op, "cancelada")


def cancela(op: Operacion) -> Operacion:
    return _a(op, "cancelada")


def reclama(op: Operacion) -> Operacion:
    """Gasta la aprobacion. Desde aqui, ese clic ya no sirve para nadie mas."""
    if not op.aprobada:
        raise Fallo("Esto no tiene una aprobación sin usar.", "OPERACION_SIN_PERMISO", 403)
    intento = Intento("in_" + uuid.uuid4().hex, ahora())
    return _a(op, "reclamada", aprobada="", intentos=(*op.intentos, intento))


def envia(op: Operacion) -> Operacion:
    """Se anota ANTES de llamar al programa: si LIV se cierra justo despues, queda como incierta y no como libre."""
    if op.estado != "reclamada":
        raise Fallo("Solo se envía lo que se acaba de reclamar.", "OPERACION_PASO", 409)
    return _a(op, "enviando", intentos=_anota(op, enviado=ahora()))


def responde(op: Operacion, sabido: str, codigo: str = "") -> Operacion:
    """Lo que ha dicho el programa. Se escribe una vez."""
    if sabido not in SABIDO:
        raise ValueError(f"no conozco «{sabido}»")
    if op.estado != ("reclamada" if sabido == NO_ENVIADO else "enviando") or op.ultimo.sabido:
        raise Fallo("Ese intento ya tiene su respuesta, o no se ha enviado.", "OPERACION_PASO", 409)
    a = {NO_ENVIADO: "fallida", RECHAZADO: "fallida", RESPONDIDO: "verificando"}.get(sabido, "incierta")
    intentos = _anota(op, sabido=sabido, codigo=codigo)
    return _a(op, a, intentos=intentos, veredicto=_NO_SE_HIZO if a == "fallida" else SIGUE if sabido == SIN_RESPUESTA else None)


def observa(op: Operacion, que: str, puede_seguir: bool = False, datos: dict | None = None) -> Operacion:
    """Una lectura. Se puede hacer las veces que haga falta: no cambia lo que sabemos del intento, solo como queda."""
    if op.estado not in ("verificando", "incierta"):
        raise Fallo("Ahora no hay nada que comprobar.", "OPERACION_PASO", 409)
    queda = dictamina(op.ultimo.sabido, que, puede_seguir)
    vista = Observacion(que, ahora(), _escrito(datos or {}))
    intentos = _anota(op, observado=(*op.ultimo.observado, vista))
    # El programa dijo una cosa y se vio otra. Que luego no se pueda leer, o que la persona siga dibujando, no lo
    # aclara: solo ver el resultado.
    if op.veredicto is not None and op.ultimo.sabido != SIN_RESPUESTA and queda.como not in ("comprobada", "observada"):
        queda = op.veredicto
    if queda.estado == op.estado:                 # sigue sin saberse: se guarda la lectura y se queda igual
        return replace(op, intentos=intentos, veredicto=queda)
    return _a(op, queda.estado, intentos=intentos, veredicto=queda)


def resuelve(op: Operacion, que: str) -> Operacion:
    """La persona dice como quedo. Lo que no se supo se conserva: no se convierte en hecho ni en fallido."""
    if que not in DECLARA:
        raise Fallo("Di si se hizo, si no se hizo o si ya lo has arreglado.", "OPERACION_DECLARA", 400)
    if op.estado != "incierta":
        raise Fallo("Solo se resuelve a mano lo que ha quedado sin saberse.", "OPERACION_PASO", 409)
    return _a(op, "declarada", declarado=que, declarado_cuando=ahora())


def puede_seguir(op: Operacion) -> bool:
    """Si el programa puede estar todavia con ese intento: no contesto, y desde entonces no ha vuelto a contestar."""
    return op.veredicto == SIGUE


def suelta(op: Operacion) -> Operacion:
    """El programa ya no puede seguir con ello: se acaba la espera y el sitio queda libre."""
    return _a(op, "resuelta_por_ti")


def al_abrir(op: Operacion) -> Operacion:
    """Como queda una operacion que estaba a medias cuando LIV se cerro. No se manda nada: como mucho, se vuelve a leer."""
    if op.estado == "reclamada":                  # consta que no salio nada: vuelve a pedir el clic
        return _a(op, "esperando")
    if op.estado == "enviando":                   # quiza salio, quiza no: desde fuera no se distingue
        return responde(op, SIN_RESPUESTA, "LIV_CERRADA")
    return op


def no_consta(op: Operacion) -> bool:
    """Si no se sabe ni si empezo. Hasta la 0.79.0 se cerraban como fallidas, pero lo que se supo del intento esta escrito."""
    return op.estado == "no_consta" or op.estado == "fallida" and op.ultimo is not None and op.ultimo.sabido == SIN_RESPUESTA


def se_puede_proponer(op: Operacion) -> str:
    """Si se puede volver a proponer lo mismo: `si`, `si_lo_pides`, `si_lo_resuelves`, `no` o `no_hace_falta`."""
    if op.estado in ("cancelada", "resuelta_por_ti"):
        return SI
    if no_consta(op):
        return SI_LO_PIDES
    if op.veredicto is not None and op.estado not in ("reclamada", "enviando", "verificando", "declarada"):
        return op.veredicto.repetir
    return NO
