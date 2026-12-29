"""Varios trabajos pedidos en una frase, cada uno a su chat de «Trabajar» y con su agente.

Aqui se decide que trabajos son y se les hace su chat. Ponerlos en marcha es de quien lleva los turnos (servidor.Liv), que
los que no caben a la vez los tiene en cola y los empieza segun acaban los otros.
"""
from __future__ import annotations

from typing import Callable

from . import hilo, taller, trabajos
from .errores import Fallo

JUNTOS = 8                 # trabajos de una vez
LARGO = 10_000             # letras de todos juntos: enteros en la tarjeta de permiso (agente.DETALLE)
LANZA: list[Callable | None] = [None]      # LANZA[0](desde, [{chat, que, fotos}]) -> los chats que esperan en la cola


def lee(crudo) -> list[dict]:
    """Los trabajos pedidos, comprobados. Uno mal dicho no deja empezar ninguno."""
    if not isinstance(crudo, list) or not crudo:
        raise Fallo("No me has dicho qué trabajos son.", "REPARTIR_NADA", 400)
    if len(crudo) > JUNTOS:
        raise Fallo(f"Son demasiados de una vez: como mucho {JUNTOS}. Reparte los primeros y di cuáles faltan.", "REPARTIR_MUCHOS", 400)
    sale = []
    for uno in crudo:
        que = str(uno.get("que") or "").strip() if isinstance(uno, dict) else ""
        if not que:
            raise Fallo("A uno de los trabajos le falta qué hay que hacer.", "REPARTIR_NADA", 400)
        programa = str(uno.get("programa") or "").strip().lower()
        sale.append({"que": que, "titulo": " ".join(str(uno.get("titulo") or "").split())[:trabajos.NOMBRE],
                     "programa": programa if programa in taller.OFICIO else "",
                     "proyecto": " ".join(str(uno.get("proyecto") or "").split()), "fotos": uno.get("fotos") is True})
    if sum(len(t["que"]) for t in sale) > LARGO:
        raise Fallo(f"Entre todos los trabajos hay demasiado texto: como mucho {LARGO} letras. Resume lo que hay que hacer en cada uno.", "REPARTIR_LARGO", 400)
    return sale


def reparte(crudo) -> str:
    van, lanza, desde = lee(crudo), LANZA[0], hilo.en()
    if lanza is None:
        raise Fallo("Aquí no puedo repartir trabajos: hazlos tú, uno detrás de otro.", "REPARTIR_AQUI_NO", 409)
    fotos = taller.ultimas() if any(t["fotos"] for t in van) else []
    lanza(desde, None)                             # si desde aqui no se puede, se sabe antes de hacer ningun chat
    hechos, mal = [], ""
    for t in van:
        try:
            chat = trabajos.nuevo(t["que"], trabajos.carpeta_de(t["proyecto"]), t["programa"], t["titulo"])
        except Fallo as fallo:
            mal = str(fallo)
            break
        hechos.append({"chat": chat["id"], "titulo": chat["titulo"], "que": t["que"], "fotos": fotos if t["fotos"] else []})
    if not hechos:
        raise Fallo(mal, "REPARTIR_NO", 409)
    esperan, fuera = lanza(desde, hechos)
    nombres = lambda en: ", ".join(f"«{h['titulo']}»" for h in hechos if (h["chat"] in esperan) == en and h["chat"] not in fuera)      # noqa: E731
    partes = [f"{dice}: {nombres(en)}." for dice, en in (("En marcha, cada uno en su chat de «Trabajar»", False),
                                                        ("En cola, empiezan solos según acaben otros", True)) if nombres(en)]
    if fuera:
        partes.append("SIN EMPEZAR, porque no se han podido guardar en el disco: " + ", ".join(f"«{h['titulo']}»" for h in hechos if h["chat"] in fuera)
                      + ". Díselo: cuando haya sitio, se empiezan con el botón «Empezar» de su chat. No los repartas otra vez.")
    if mal:
        faltan = ", ".join(f"«{t['titulo'] or t['que'][:60]}»" for t in van[len(hechos):])
        partes.append(f"Sin empezar: {faltan}. {mal}")
    return " ".join(partes) + " LIV avisa según acaban: no los hagas tú ni los esperes. Dile en una frase cuántos has puesto en marcha."


def detalle(args: dict) -> str:
    """Los trabajos enteros, para cuando hay que aprobarlos: se ve exactamente lo que se le va a decir a cada agente."""
    return "\n\n".join(f"{n}. {t['titulo'] or trabajos.titulo_de(t['que'])}\n{t['que']}" for n, t in enumerate(lee(args.get("trabajos")), 1))


def ve(args: dict) -> str:
    n = len(args["trabajos"]) if isinstance(args.get("trabajos"), list) else 0
    return f"repartir · {n} trabajo{'' if n == 1 else 's'}"
