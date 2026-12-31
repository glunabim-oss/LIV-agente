"""Mandar un correo a la Papelera de su buzon, y devolverlo.

Es lo unico que LIV cambia de sitio en un buzon, y solo lo hace la persona: con su clic en «Borrar» o en
«Deshacer». El modelo no tiene ninguna herramienta que llegue aqui, y por eso esto vive aparte de `correo`, que
solo lee. Nunca se borra nada para siempre: lo que ya esta en la Papelera, desde aqui no se toca.
"""
from __future__ import annotations

import imaplib
import re

from . import buzones, correo
from .errores import Fallo

VARIOS = 50                       # correos de una conversacion que se llevan de una vez, como mucho
TRASLADO = re.compile(rb"^\d+ ([\d:,]+) ([\d:,]+)$")          # COPYUID (RFC 4315): los de antes y los de ahora


def _numeros(dicho) -> list[int]:
    lista = dicho if isinstance(dicho, list) else [dicho]
    if not lista or len(lista) > VARIOS or not all(type(n) is int and 0 < n < 2 ** 32 for n in lista):
        raise Fallo("Falta decir qué correo.", "CORREO_NUMERO", 400)
    return sorted(set(lista))


def _sueltos(juntos: bytes) -> list[int]:
    out: list[int] = []
    for trozo in juntos.split(b","):
        a, _, b = trozo.partition(b":")
        desde, hasta = int(a), int(b or a)
        out += range(min(desde, hasta), min(max(desde, hasta), min(desde, hasta) + VARIOS) + 1)
    return out


def _sabe(buzon) -> set[str]:
    """Lo que el servidor sabe hacer. Se pregunta ya dentro: muchos solo entonces lo dicen todo."""
    tipo, dato = buzon.capability()
    return set(b" ".join(d for d in dato or [] if d).decode("ascii", "replace").upper().split()) if tipo == "OK" else set()


def _quedan(buzon, numeros: list[int]) -> set[int]:
    tipo, dato = buzon.uid("SEARCH", "UID", ",".join(map(str, numeros)))
    if tipo != "OK":
        raise Fallo("El servidor de correo no ha dicho si sigue ahí. Pulsa «Actualizar» para verlo.", "PAPELERA_DUDA", 502)
    return {int(n) for d in dato or [] if d for n in d.split()} & set(numeros)


def _lleva(buzon, sabe: set[str], numeros: list[int], destino: dict) -> list[int]:
    """De la carpeta abierta a otra. Devuelve los numeros que tienen alli, si el servidor los da."""
    juntos, sitio = ",".join(map(str, numeros)), correo._cita(destino["crudo"])
    buzon.response("COPYUID")                     # lo que quede de otra vez no es de esta
    if "MOVE" in sabe:
        tipo, dato = buzon.uid("MOVE", juntos, sitio)
        if tipo != "OK":
            raise imaplib.IMAP4.error((dato or [b""])[0])
        _, dado = buzon.response("COPYUID")
    else:
        # Copiar, y quitar de aqui solo esos. Si la copia falla, no se quita nada.
        tipo, dato = buzon.uid("COPY", juntos, sitio)
        if tipo != "OK":
            raise imaplib.IMAP4.error((dato or [b""])[0])
        _, dado = buzon.response("COPYUID")
        for orden in (("STORE", juntos, "+FLAGS.SILENT", "(\\Deleted)"), ("EXPUNGE", juntos)):
            tipo, dato = buzon.uid(*orden)
            if tipo != "OK":
                raise imaplib.IMAP4.error((dato or [b""])[0])
    hallado = TRASLADO.match((dado or [b""])[-1] or b"")
    if not hallado:
        return []
    nuevos = dict(zip(_sueltos(hallado.group(1)), _sueltos(hallado.group(2))))
    return [nuevos[n] for n in numeros if n in nuevos]


def _traslada(numeros: list[int], de: str, a: str) -> tuple[list[int], list[int], dict]:
    with correo._visita(de) as (buzon, origen):
        destino = correo._elige(buzon, a)          # la de esa misma cuenta
        if origen["crudo"] == destino["crudo"]:
            raise Fallo("Ya está en la Papelera. Desde LIV no se borra nada para siempre: eso se hace en tu programa de correo.",
                        "PAPELERA_YA", 409)
        sabe = _sabe(buzon)
        if "MOVE" not in sabe and "UIDPLUS" not in sabe:
            raise Fallo("Tu servidor de correo no deja llevar un correo a la Papelera sin riesgo para los demás. Bórralo desde tu "
                        "programa de correo.", "PAPELERA_NO_SABE", 422)
        buzon.abierta_de_liv = None                # se abre para escribir: quien venga despues, que la abra a su manera
        tipo, _ = buzon.select(correo._cita(origen["crudo"]))
        if tipo != "OK":
            raise Fallo(f"No se puede abrir la carpeta «{origen['lee']}».", "CORREO_CARPETA", 502)
        hay = sorted(_quedan(buzon, numeros))
        if not hay:
            raise Fallo("Ese correo ya no está ahí. Pulsa «Actualizar».", "CORREO_NADA", 404)
        try:
            nuevos = _lleva(buzon, sabe, hay, destino)
            siguen = _quedan(buzon, hay)
        except (imaplib.IMAP4.abort, OSError) as exc:
            raise Fallo("Se ha cortado la conexión a medias y no sé si ha llegado a cambiar de sitio. Pulsa «Actualizar» para verlo.",
                        "PAPELERA_DUDA", 502) from exc
        if siguen:
            raise Fallo("El servidor de correo dice que lo ha movido, pero sigue ahí. Pulsa «Actualizar» para verlo.",
                        "PAPELERA_DUDA", 502)
    correo.olvida(hay, origen["lee"])
    return hay, nuevos if len(nuevos) == len(hay) else [], origen


def borra(numeros, carpeta) -> dict:
    """A la Papelera. `vuelve`: lo que hace falta para deshacerlo, si el servidor ha dicho donde han quedado."""
    hechos, nuevos, origen = _traslada(_numeros(numeros), str(carpeta or ""), "papelera")
    vuelve = {"n": nuevos, "carpeta": buzones.marca(origen["cuenta"], "") if origen["crudo"] == "INBOX" else origen["lee"]} if nuevos else None
    return {"hechos": len(hechos), "vuelve": vuelve,
            "nota": f"[La persona ha mandado a la Papelera {len(hechos)} correo{'' if len(hechos) == 1 else 's'} de «{origen['lee']}» con su clic.]"}


def devuelve(numeros, carpeta) -> dict:
    """De la Papelera a la carpeta de la que salieron."""
    de_quien, sola = buzones.separa(carpeta)        # con varias cuentas, de la Papelera de la suya
    hechos, _, _ = _traslada(_numeros(numeros), buzones.marca(de_quien, "papelera"), sola)
    return {"hechos": len(hechos), "vuelve": None,
            "nota": f"[La persona ha sacado de la Papelera {len(hechos)} correo{'' if len(hechos) == 1 else 's'} con su clic.]"}
