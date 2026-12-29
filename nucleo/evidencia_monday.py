"""Que se ve en Monday despues de un cambio, comparado con lo que habia antes y con lo que se mando. Aqui no se llama a nadie.

Un cambio se guarda por partes, cada una con lo que hace falta para volver a mirarla otro dia:

    {"clase": "celdas", "tarea", "valores": {columna: lo que se manda}, "titulos": {columna: su nombre}}
    {"clase": "crea", "tablero", "nombre", "valores", "titulos", "padre"}      «padre»: si es un subelemento
    {"clase": "comenta", "tarea", "texto"}
    {"clase": "archivo", "tarea", "columna", "comentario", "nombre"}           a una columna, o a un comentario
    {"clase": "mueve", "tarea", "grupo"} · {"clase": "borra", "tarea"} · {"clase": "otra"}

«nuevo» es el numero que ha dado Monday a lo creado. De lo que no se sabe comparar se dice que no se sabe.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field

from . import operaciones as op, pc
from .errores import Fallo

CUALES = 5                                        # las que se nombran cuando no cuadran
SUYAS = "Puede haberlo cambiado una automatización de tu Monday."


# ───── Lo que se manda a una celda ─────

def valores(crudo) -> dict:
    """Las celdas de un cambio, como las acepta el conector: escritas, y a veces escritas dos veces."""
    for _ in range(2):
        if isinstance(crudo, str):
            try:
                crudo = json.loads(crudo or "{}")
            except ValueError:
                return {}
    return {str(k): x for k, x in crudo.items()} if isinstance(crudo, dict) else {}


def _vacia(x) -> bool:
    return x in (None, "", {}, []) or isinstance(x, dict) and all(v in (None, "", [], "false", False) for v in x.values())


def _ids(x) -> set[str]:
    return {str(y.get("id") if isinstance(y, dict) else y) for y in x or []}


def _numero(x) -> float | None:
    try:
        return float(str(x).strip().replace(",", "."))
    except ValueError:
        return None


def _mismo_texto(a, b) -> bool:
    return " ".join(str(a or "").split()) == " ".join(str(b or "").split())


def celda(quiso, hay: dict | None) -> bool | None:
    """Si esa celda tiene lo que se mando. None: no se sabe comparar."""
    if hay is None:
        return None
    texto = hay.get("t") or ""
    if _vacia(quiso):
        return not (texto or hay.get("gente") or hay.get("si") or hay.get("une") or hay.get("archivos"))
    tipo = hay.get("tipo")
    if not isinstance(quiso, dict):
        if tipo == "numbers":
            uno, otro = _numero(quiso), _numero(texto)
            return False if uno is not None and not texto.strip() else None if uno is None or otro is None else abs(uno - otro) < 1e-9
        if tipo == "date":
            return texto.startswith(str(quiso)[:10])
        if tipo in ("status", "dropdown"):
            return pc.plano(texto) == pc.plano(str(quiso)) if not str(quiso).isdigit() else None
        return _mismo_texto(quiso, texto) if tipo in ("text", "long_text", "name", "link", "email", "phone") else None
    if "personsAndTeams" in quiso:
        return None if hay.get("gente") is None else _ids(quiso["personsAndTeams"]) == set(hay["gente"])
    if "checked" in quiso:
        return None if hay.get("si") is None else bool(hay["si"]) == (str(quiso["checked"]).lower() == "true")
    if quiso.get("label") is not None:
        return pc.plano(str(quiso["label"])) == pc.plano(texto)
    if quiso.get("index") is not None:
        return None if hay.get("n") is None else str(hay["n"]) == str(quiso["index"])
    if "labels" in quiso or "ids" in quiso:
        campo, suyo = ("labels", "opciones") if "labels" in quiso else ("ids", "opciones_n")
        return None if hay.get(suyo) is None else sorted(map(pc.plano, map(str, quiso[campo]))) == sorted(map(pc.plano, hay[suyo]))
    if "date" in quiso:
        dia, hora = str(quiso["date"]), str(quiso.get("time") or "")
        return (hay.get("dia") or texto[:10]) == dia and (not hora or str(hay.get("hora") or "")[:5] == hora[:5])
    if "from" in quiso and "to" in quiso:
        return None if hay.get("de") is None else (hay["de"][:10], str(hay.get("a"))[:10]) == (str(quiso["from"]), str(quiso["to"]))
    if "item_ids" in quiso:
        return None if hay.get("une") is None else _ids(quiso["item_ids"]) == set(hay["une"])
    if "text" in quiso and len(quiso) == 1:
        return _mismo_texto(quiso["text"], texto)
    return None


def pone(hay: dict | None) -> str:
    """Lo que se ve ahora en una celda, para decirlo."""
    hay = hay or {}
    return str(hay.get("t") or ("marcada" if hay.get("si") else "vacío"))[:80]


# ───── Mirar una parte ─────

def _limpio(texto) -> str:
    return re.sub(r"[\W_]+", "", pc.plano(html.unescape(re.sub(r"<[^>]*>", " ", str(texto or "")))))


@dataclass
class Visto:
    como: str                                     # bien, igual (como antes), otra, o nose
    dice: list[str] = field(default_factory=list)
    nuevo: str = ""


def _de_varias(como: list[str]) -> str:
    if not como or all(x == "bien" for x in como):
        return "bien"
    if "otra" in como or "igual" in como and "bien" in como:
        return "otra"
    return "igual" if "igual" in como else "nose"


def _una_celda(bien: bool | None, igual: bool, dijo: bool) -> str:
    """Una que no se sabe comparar y no se ha movido: si Monday dijo que si, puede que ya estuviera asi; si callo, no ha hecho nada."""
    if bien is None:
        return "igual" if igual and not dijo else "nose"
    return "bien" if bien else "igual" if igual else "otra"


def _las_celdas(parte: dict, antes: dict | None, ahora: dict, dijo: bool = True) -> Visto:
    como, dice = [], []
    for cual, quiso in parte["valores"].items():
        nombre = parte["titulos"].get(cual, cual)
        if cual == "name":
            hay, habia = {"t": ahora["nombre"], "tipo": "name"}, {"t": (antes or {}).get("nombre"), "tipo": "name"}
            nombre = "Nombre"
        else:
            hay, habia = ahora["celdas"].get(cual), (antes or {}).get("celdas", {}).get(cual)
        bien = celda(quiso, hay)
        como.append(_una_celda(bien, antes is not None and hay is not None and hay == habia, dijo))
        if bien is False:
            dice.append(f"«{nombre}» " + ("sigue en" if como[-1] == "igual" else "pone") + f" «{pone(hay)}»")
    return Visto(_de_varias(como), dice)


def _la_nueva(parte: dict, antes: dict | None, ahora: dict) -> Visto:
    item = ahora.get("item")
    if item is None or not item["vive"]:
        if parte.get("nuevo"):
            return Visto("otra", [f"no encuentro «{parte['nombre']}» en el tablero"])
        return Visto("nose" if antes is None else "igual")
    v = _las_celdas(parte, None, item) if parte["valores"] else Visto("bien")
    if not _mismo_texto(item["nombre"], parte["nombre"]):
        v = Visto("otra", [f"se llama «{item['nombre'][:80]}»", *v.dice])
    return Visto(v.como, ["la tarea está creada, pero " + v.dice[0], *v.dice[1:]] if v.dice else [], item["id"])


def _lo_dicho(parte: dict, antes: list | None, ahora: list) -> Visto:
    if parte.get("nuevo"):
        esta = any(d["id"] == parte["nuevo"] for d in ahora)
        return Visto("bien", nuevo=parte["nuevo"]) if esta else Visto("otra", ["no veo el comentario en la tarea"])
    if antes is None:
        return Visto("nose")
    ya, quiso = {d["id"] for d in antes}, _limpio(parte["texto"])
    suyo = next((d for d in ahora if d["id"] not in ya and _limpio(d["t"]) == quiso), None)
    return Visto("bien", nuevo=suyo["id"]) if suyo else Visto("igual")


def _los_archivos(parte: dict, antes: list | None, ahora: list) -> Visto:
    if antes is None:
        return Visto("bien" if any(_limpio(n) == _limpio(parte["nombre"]) for n in ahora) else "nose")
    quedan = list(ahora)
    for n in antes:
        if n in quedan:
            quedan.remove(n)
    if any(_limpio(n) == _limpio(parte["nombre"]) for n in quedan):
        return Visto("bien")
    return Visto("otra", [f"ha entrado un archivo, pero se llama «{quedan[0][:80]}»"]) if quedan else Visto("igual", ["no veo el archivo"])


def mira(parte: dict, antes, ahora, dijo: bool = True) -> Visto:
    """Como esta una parte del cambio. `ahora` None: no se ha podido leer. `dijo`: si Monday contesto que estaba hecho."""
    clase = parte["clase"]
    if clase == "otra" or ahora is None:
        return Visto("nose")
    if clase == "crea":
        return _la_nueva(parte, antes, ahora)
    if clase == "comenta":
        return _lo_dicho(parte, antes, ahora)
    if clase == "archivo":
        return _los_archivos(parte, antes, ahora)
    if clase == "borra":
        return Visto("igual", ["la tarea sigue ahí"]) if ahora["vive"] else Visto("bien")
    if not ahora["vive"]:
        return Visto("otra", ["la tarea ya no está en el tablero"])
    if clase == "mueve":
        return Visto("bien") if ahora["grupo"] == parte["grupo"] else Visto("igual" if antes and antes["grupo"] == ahora["grupo"] else "otra", ["está en otro grupo"])
    return _las_celdas(parte, antes, ahora, dijo)


def observa(partes: list[dict], vistas: list[Visto], sabido: str) -> tuple[str, dict]:
    """En una de las palabras de `operaciones`, y lo que se cuenta.

    Si Monday dijo que si y sigue como antes, no es una duda: ya ha acabado, y lo mas facil es que una automatizacion lo haya
    devuelto. Se cuenta como «no ha quedado asi», que no deja la tarea ocupada."""
    como, dice = [v.como for v in vistas], [d for v in vistas for d in v.dice]
    datos = {"cuales": dice[:CUALES] + ([f"y {len(dice) - CUALES} más"] if len(dice) > CUALES else [])} if dice else {}
    todo = _de_varias(como)
    if todo == "bien":
        return op.COMO_EL_RESULTADO, {}
    if todo == "nose":
        return op.ILEGIBLE, {}
    if todo == "igual" and sabido != op.RESPONDIDO:
        return op.SIN_CAMBIOS, {}
    return op.OTRA_COSA, {**datos, **({"nada": True} if todo == "igual" else {})}


# ───── Lo que consta con cada respuesta ─────

# No salio de aqui, o Monday lo rechaza en la puerta: la llave, el permiso, su limite, o una consulta que no entiende.
_EN_LA_PUERTA = frozenset({"MONDAY_RED", "MONDAY_LLAVE", "MONDAY_LIMITE", "MONDAY_NO_ENCAJA", "MONDAY_NO_PUEDE", "MONDAY_SIN_CUENTA", "ENLACE_CERRADO", "ENLACE_LLAVE"})
_RECHAZA = re.compile(r"unauthorized|not.?authenticated|permission|complexity|rate.?limit|daily.?limit|concurrency|graphql_validation|parse error|bad_user_input|"
                      r"INVALID_COLUMN_VALUES_JSON|MISSING_REQUIRED|Input validation error", re.I)
# Un valor o un numero que no vale. Si el cambio era de una sola cosa, no ha hecho nada; si eran varias, se mira.
_NO_VALE = re.compile(r"ColumnValueException|CorrectedValueException|Invalid\w*(?:Id|Argument|Input|Value)\w*|ResourceNotFound|RecordInvalid|NameTooLong|not.?found|does not exist|invalid value", re.I)
_CONTESTA = frozenset({"MCP_FALLO", "MONDAY_API"})


def _todo(fallo: BaseException) -> str:
    return f"{getattr(fallo, 'clave', '')} {fallo}"


def sabido(fallo: BaseException | None, varias: bool) -> str:
    """Que consta con esa respuesta. Lo que no se reconoce no se adivina: se mira."""
    if fallo is None:
        return op.RESPONDIDO
    if not isinstance(fallo, Fallo):
        return op.SIN_RESPUESTA
    if fallo.code in _EN_LA_PUERTA or contesto(fallo) and (_RECHAZA.search(_todo(fallo)) or not varias and _NO_VALE.search(_todo(fallo))):
        return op.RECHAZADO
    return op.SIN_RESPUESTA


def contesto(fallo: BaseException) -> bool:
    """Si fue Monday quien contesto con un error, en vez de callarse. El conector tambien contesta cuando se le corta a el la linea con
    Monday: eso no cuenta, porque no dice si Monday acabo."""
    return getattr(fallo, "code", "") in _CONTESTA and not re.search(r"time[ -]?out|timed out|socket hang up|ECONN|EPIPE|EAI_AGAIN|fetch failed|network|aborted|terminated|premature|unknown error|unavailable|bad gateway|internal.?server|\b50[0234]\b", _todo(fallo), re.I)
