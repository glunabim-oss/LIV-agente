"""Que prueba que un cambio se hizo en un modelo de Revit, y que no.

De cada cambio se guarda que elemento, que dato y que tenia que quedar; antes y despues se le pregunta al modelo abierto, no a
la copia del conector: en esa escribe el mismo lo que dice haber hecho, y leerla seria creerle dos veces. Lo que no se sabe
comparar se cuenta aparte: ni bien ni mal.

Son cuentas puras. Lee quien llama.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field

from . import operaciones as op
from .errores import Fallo

CASI = 1e-5                                       # lo que se perdona en un numero, en proporcion: redondeos al cambiar de unidad
UNIDADES = {"mm": "mm", "cm": "cm", "m": "m", "in": "in", "ft": "ft", "m²": "m2", "m2": "m2", "mm²": "mm2", "mm2": "mm2", "m³": "m3", "m3": "m3", "°": "deg"}
SI = {"true": 1, "yes": 1, "false": 0, "no": 0}
CUALES = 6                                        # de cuantos que no cuadran se da el detalle


@dataclass(frozen=True)
class Visto:
    """Un dato leido del modelo abierto."""
    esta: bool                                    # si el elemento sigue en el modelo
    tiene: bool = True                            # y si tiene ese dato
    valor: object = None
    dice: str = ""                                # como lo ensena Revit
    fijo: bool = False                            # solo lectura
    guarda: str = ""                              # de que tipo es el dato


def numero(x) -> str:
    """Un numero como lo diria una persona: sin decimales de mas y con coma."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return str(x)
    return f"{x:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def que_debe(f: dict) -> tuple[bool, object]:
    """Lo que tiene que valer, si se puede saber de antemano, segun el tipo de dato. (False, None) si solo lo sabe Revit."""
    modo, guarda, texto, num = f.get("modo") or "auto", f.get("guarda"), f.get("texto"), f.get("num")
    if modo == "clear":
        return True, {"String": "", "ElementId": -1}.get(guarda, 0)
    if modo == "value_string":
        return False, None
    if guarda == "String":
        return True, texto if texto is not None else "" if num is None else str(int(num)) if float(num).is_integer() else str(num)
    if guarda == "Integer":
        if num is not None:
            return True, round(num)
        crudo = str(texto or "").strip().lower()
        return (True, SI[crudo]) if crudo in SI else (True, int(crudo)) if re.fullmatch(r"[+-]?\d+", crudo) else (False, None)
    if guarda == "Double":
        return (True, float(num)) if num is not None else (False, None)
    if guarda == "ElementId":
        return (True, int(f["elemento"]) if int(f["elemento"]) >= 0 else -1) if f.get("elemento") is not None else (False, None)
    return False, None


def escalas(filas: list[dict], antes: list[Visto]) -> dict[str, float]:
    """Cuanto vale en Revit por dentro una unidad de las de la persona, sacado de los datos que ya habia: lo que dice la copia, en
    sus unidades, contra lo que dice el modelo, en las suyas. Solo si todos coinciden, y nunca con temperaturas: no van en proporcion."""
    veces = collections.defaultdict(list)
    for f, v in zip(filas, antes):
        if f["clase"] == "dato" and f.get("guarda") == "Double" and not f.get("unidad") and _es_numero(f.get("habia")) and f["habia"] and _es_numero(v.valor) and v.valor \
                and not re.search(r"°\s*[cf]|celsius|fahrenheit|kelvin", str(f.get("simbolo") or ""), re.I):
            veces[str(f["dato"])].append(v.valor / f["habia"])
    return {d: ks[0] for d, ks in veces.items() if all(abs(k - ks[0]) <= CASI * abs(ks[0]) for k in ks)}


def _es_numero(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _igual(uno, otro) -> bool:
    if _es_numero(uno) and _es_numero(otro):
        return abs(uno - otro) <= max(CASI * abs(otro), 1e-9)
    if uno in (None, "") and otro in (None, ""):
        return True
    return str(uno) == str(otro) if not (_es_numero(uno) or _es_numero(otro)) else uno in (None, "") and otro == 0


def mira(f: dict, antes: Visto, ahora: Visto, escala: dict[str, float]) -> str:
    """«bien», «igual» (como antes), «otra», «falta» (el elemento ya no esta), «fijo» (no se podia tocar, y sigue igual) o «nose» (ha
    cambiado y no se puede comparar)."""
    if f["clase"] == "borra":
        return "igual" if ahora.esta else "bien"
    if not ahora.esta:
        return "falta"
    if antes.fijo:
        return "fijo" if _igual(ahora.valor, antes.valor) else "otra"
    sabe, debe = que_debe(f)
    if sabe and f.get("guarda") == "Double" and not f.get("unidad"):
        sabe, debe = (True, debe * escala[str(f["dato"])]) if str(f["dato"]) in escala else (debe == 0 and not f.get("simbolo", "").startswith("°"), debe)
    if sabe and _igual(ahora.valor, debe):
        return "bien"
    if not sabe and f.get("texto") is not None and ahora.dice.strip() == str(f["texto"]).strip():
        return "bien"
    if _igual(ahora.valor, antes.valor):
        return "igual"
    return "otra" if sabe else "nose"


@dataclass
class Cuenta:
    total: int
    por: collections.Counter
    casos: list[str] = field(default_factory=list)

    @property
    def dice(self) -> str:
        bien, nose, fijo = self.por["bien"], self.por["nose"], self.por["fijo"]
        total = self.total - fijo
        dice = "lo he leído en el modelo y está bien" if total == bien == 1 else \
            f"he leído en el modelo los {total} y están bien" if bien == total else f"de {total}, {bien} {'está' if bien == 1 else 'están'} bien"
        return dice + (f"; {nose} {'ha' if nose == 1 else 'han'} cambiado, pero no sé comparar su valor exacto" if nose else "") \
            + (f"; {self.por['igual']} {'sigue' if self.por['igual'] == 1 else 'siguen'} como antes" if self.por["igual"] else "") \
            + (f"; {fijo} de solo lectura, sin cambiar" if fijo else "") + "."

    def escrita(self) -> dict:
        mal = self.por["igual"] + self.por["otra"] + self.por["falta"]
        return {"dice": self.dice, "mal": mal, **({"cuales": self.casos + ([f"y {mal - len(self.casos)} más"] if mal > len(self.casos) else [])} if self.casos else {})}


def nombra(f: dict) -> str:
    return f"{f['quien']} (id {f['id']})"


def _pone(v: Visto) -> str:
    return "vacío" if v.valor in (None, "") else f"«{v.dice or numero(v.valor)}»"


def observa(filas: list[dict], antes: list[Visto], ahora: list[Visto]) -> tuple[str, Cuenta]:
    """Que se ve al leer otra vez, en una de las palabras de `operaciones`, y cuanto se ha podido comprobar."""
    escala, por, casos, algo = escalas(filas, antes), collections.Counter(), [], False
    for f, a, v in zip(filas, antes, ahora):
        como = mira(f, a, v, escala)
        por[como] += 1
        # Un dato que ya estaba asi, o que no se podia tocar, no prueba que el cambio se hiciera.
        algo |= como in ("nose", "otra", "falta") or como == "bien" and (f["clase"] == "borra" or not _igual(v.valor, a.valor))
        if como in ("igual", "otra", "falta") and len(casos) < CUALES:
            casos.append(f"{nombra(f)}: " + ("ya no está en el modelo" if como == "falta" else "tenía que borrarse y sigue ahí" if f["clase"] == "borra"
                                             else f"«{f['que']}» pone {_pone(v)} y tenía que poner «{f['pone']}»"))
    cuenta = Cuenta(len(filas), por, casos)
    if por["bien"] + por["fijo"] == len(filas) and por["bien"]:
        return op.COMO_EL_RESULTADO, cuenta
    if not algo:
        return op.SIN_CAMBIOS, cuenta
    if por["igual"] or por["otra"] or por["falta"]:
        return op.OTRA_COSA, cuenta
    return op.ILEGIBLE if por["nose"] else op.COMO_EL_RESULTADO, cuenta


# ───── Lo que consta con cada respuesta ─────

# Consta que no empezo: lo dice Revit antes de abrir nada, o LIV antes de mandarlo.
_NO_EMPEZO = re.compile(r"no active revit instances|multiple revit instances|did not become idle within|rejected the execution request|"
                        r"DOC_KEY_MISMATCH|DOCUMENT_READONLY|NO_ACTIVE_DOCUMENT|DB_NOT_|INVALID_REQUEST|COMPIL|no active document", re.I)
_NUESTROS = frozenset({"ENLACE_CERRADO", "ENLACE_ROTO", "PROGRAMA_CERRADO", "REVIT_OTRO", "REVIT_VACIO", "REVIT_CAMBIO"})
_SE_CORTO = re.compile(r"time[ -]?out|timed out|connection|cancell?ed|pipe|disposed|was not found\. It may have expired", re.I)
# Estas lo hacen todo en una sola operacion de Revit: si contestan que no, lo que hubieran empezado lo ha deshecho el.
_ENTERAS = frozenset({"create_elements", "transform_elements", "manage_dimensions", "visual_override", "manage_parameters"})


def codigo(fallo: BaseException) -> str:
    """La clave de un fallo, sin el resto: el texto puede llevar nombres y rutas."""
    if getattr(fallo, "code", "") != "MCP_FALLO":
        return str(getattr(fallo, "code", "") or type(fallo).__name__)[:50]
    clave = re.search(r"\b[A-Z]{3,}(?:_[A-Z]+)+\b", str(fallo))
    return clave[0] if clave else "REVIT_OCUPADO" if re.search("become idle|rejected the execution", str(fallo), re.I) else "MCP_FALLO"


def sabido(fallo: BaseException | None, herramienta: str, datos: dict) -> str:
    """Que consta con esa respuesta. Lo que no se reconoce no se adivina: no se sabe."""
    if fallo is None:
        return op.RESPONDIDO
    if not isinstance(fallo, Fallo):
        return op.SIN_RESPUESTA
    if fallo.code != "MCP_FALLO":
        return op.RECHAZADO if fallo.code in _NUESTROS else op.REVERTIDO if fallo.code == "REVIT_DESHECHO" else op.SIN_RESPUESTA
    texto = str(fallo)
    if _NO_EMPEZO.search(texto):
        return op.RECHAZADO
    if _SE_CORTO.search(texto):
        return op.SIN_RESPUESTA
    entera = herramienta in _ENTERAS or herramienta == "execute_csharp" and bool(datos.get("transactionName"))
    return op.REVERTIDO if entera else op.SIN_RESPUESTA


def contesto(fallo: BaseException) -> bool:
    """Si llego a contestar con un error, en vez de callarse."""
    return getattr(fallo, "code", "") == "MCP_FALLO" and not _SE_CORTO.search(str(fallo))
