"""Juntar lo que ha cambiado en el PC con lo que ha cambiado en el servidor, sin perder nada de ninguno.

Aqui no hay red ni disco: entran tres versiones de lo mismo (como estaba cuando los dos estaban de acuerdo, la de aqui y la de
alli) y sale una. Lo que solo ha cambiado uno, vale. Lo que han cambiado los dos se junta dato a dato, cada registro por su numero. Reglas:
- Lo que uno borra y el otro cambia, se queda: borrarlo tiene vuelta atras y perder un cambio no.
- Lo que uno borra y el otro no ha tocado, se borra.
- El mismo dato cambiado en los dos a cosas distintas: vale lo de aqui, y se dice cual era (`choques`).
- Dos registros nuevos con el mismo numero y distinto contenido se quedan los dos; el de alli coge otro numero.
Mezclar dos veces lo mismo da lo mismo: si se corta a medias, se repite sin que se note.
"""
from __future__ import annotations

import json

NADA = object()
LLAVES = ("id", "uid", "n", "clave")            # por que se conoce un registro dentro de su lista, por orden


def _marca(x) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def igual(a, b) -> bool:
    return (a is NADA) == (b is NADA) and (a is NADA or _marca(a) == _marca(b))


def _llave(*listas) -> str:
    """Por que dato se distinguen los registros de estas listas, si es que son registros."""
    todos = [x for l in listas if isinstance(l, list) for x in l]
    if not todos or not all(isinstance(x, dict) for x in todos):
        return ""
    for k in LLAVES:
        if all(isinstance(x.get(k), (int, str)) and not isinstance(x.get(k), bool) and x[k] != "" for x in todos) \
                and all(len({str(x[k]) for x in l}) == len(l) for l in listas if isinstance(l, list)):
            return k
    return ""


def junta(antes, aqui, alli, choques: list | None = None, donde: tuple = ()):
    """La version que lleva lo de los dos."""
    if igual(aqui, alli) or igual(alli, antes):
        return aqui
    if igual(aqui, antes):
        return alli
    if aqui is NADA:                               # uno lo ha borrado y el otro lo ha cambiado
        return alli
    if alli is NADA:
        return aqui
    if isinstance(aqui, dict) and isinstance(alli, dict):
        base, sale = antes if isinstance(antes, dict) else {}, {}
        for k in [*aqui, *(k for k in alli if k not in aqui)]:
            v = junta(base.get(k, NADA), aqui.get(k, NADA), alli.get(k, NADA), choques, (*donde, k))
            if v is not NADA:
                sale[k] = v
        return sale
    if isinstance(aqui, list) and isinstance(alli, list):
        base = antes if isinstance(antes, list) else []
        k = _llave(base, aqui, alli)
        return _registros(k, base, aqui, alli, choques, donde) if k else _sueltos(base, aqui, alli)
    if donde and donde[-1] == "siguiente" and isinstance(aqui, int) and isinstance(alli, int):
        return max(aqui, alli)
    if choques is not None:
        choques.append({"donde": donde, "antes": None if antes is NADA else antes, "queda": aqui, "era": alli})
    return aqui


def _registros(k: str, antes: list, aqui: list, alli: list, choques, donde: tuple) -> list:
    base, mios, suyos = ({x[k]: x for x in l} for l in (antes, aqui, alli))
    sale, aparte = [], []
    for x in aqui:
        cual = x[k]
        suyo = suyos.get(cual, NADA)
        if cual not in base and suyo is not NADA and not igual(x, suyo) and isinstance(cual, int):
            sale.append(x)                         # los dos han estrenado el mismo numero con cosas distintas
            aparte.append(suyo)
            continue
        v = junta(base.get(cual, NADA), x, suyo, choques, (*donde, cual))
        if v is not NADA:
            sale.append(v)
    for x in alli:
        if x[k] not in mios:
            v = junta(base.get(x[k], NADA), NADA, x, choques, (*donde, x[k]))
            if v is not NADA:
                sale.append(v)
    for x in aparte:
        sale.append({**x, k: max(y[k] for y in sale) + 1})
    return sale


def _sueltos(antes: list, aqui: list, alli: list) -> list:
    """Listas de cosas sin numero: lo que hay aqui, menos lo que alli se ha quitado, mas lo que alli es nuevo."""
    base, suyos = {_marca(x) for x in antes}, {_marca(x) for x in alli}
    sale = [x for x in aqui if _marca(x) in suyos or _marca(x) not in base]
    van = {_marca(x) for x in sale}
    return sale + [x for x in alli if _marca(x) not in base and _marca(x) not in van]
