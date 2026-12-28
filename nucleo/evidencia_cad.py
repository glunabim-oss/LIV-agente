"""Que prueba que un cambio se hizo en un dibujo de AutoCAD, y que no.

Se saca una foto del dibujo antes y otra despues: cada objeto con su capa, su caja y su sitio, y el contador de cambios
que lleva el conector. Con el contador se sabe si AutoCAD ha anotado algo; con los objetos, uno por uno, si es lo que
se esperaba. Misma caja no es misma geometria: por eso se cuenta cuanto se ha comprobado y como, y no se dice «todo
correcto».

Son cuentas puras, menos `foto`, que lee con la funcion que se le pasa. Lo usan `plano`, para comprobar cada cambio, y el
ensayo.
"""
from __future__ import annotations

import collections
import json
import math
import re
from dataclasses import dataclass, field, replace

from . import operaciones as op
from .errores import Fallo

TOPE = 40_000                                     # objetos; los mismos que admite `plano`
PAGINA = 65_536
CAMPOS = '["handle","type","layer","extents","position"]'
TECHO_MM = 0.1                                    # lo mas que se perdona, medido en el edificio
# Redondeos seguidos que se dan por buenos. Medido en un plano de verdad de 18.298 objetos, escalado por 1.000: las
# lineas bailan 1, las splines 45, los textos 164 y los arcos 399. Con diez veces eso sigue siendo nada: 0,002 mm.
VECES = 4096
# Al escalarlos, AutoCAD puede volver a calcular lo que ocupan (las cotas, siempre): que su caja no cuadre no prueba nada.
RECALCULAN = ("Text", "Dimension", "Hatch", "Leader", "Table", "Tolerance", "AttributeDefinition")


@dataclass(frozen=True)
class Objeto:
    tipo: str
    capa: str
    caja: tuple[float, ...] | None                # x, y, z de abajo y x, y, z de arriba
    sitio: tuple[float, ...] | None               # el punto de insercion, en los textos y bloques

    @property
    def recalcula(self) -> bool:
        return any(t in self.tipo for t in RECALCULAN)


@dataclass(frozen=True)
class Foto:
    dibujo: str                                   # el que dice AutoCAD: uno nuevo cada vez que se abre
    contador: str
    objetos: dict[str, Objeto] = field(default_factory=dict)

    @property
    def sesion(self) -> str:
        """El contador solo se puede comparar dentro de la misma sesion: al reabrir el dibujo empieza otro."""
        return self.contador.split(":", 1)[0]

    def escrita(self) -> list:
        return [self.dibujo, self.contador, {h: [o.tipo, o.capa, o.caja, o.sitio] for h, o in self.objetos.items()}]

    @classmethod
    def leida(cls, dicho) -> "Foto":
        fila = lambda v: None if v is None else tuple(v)          # noqa: E731
        return cls(dicho[0], dicho[1], {h: Objeto(t, c, fila(caja), fila(sitio)) for h, (t, c, caja, sitio) in dicho[2].items()})


def _punto(p) -> tuple[float, ...] | None:
    try:
        v = (float(p["x"]), float(p["y"]), float(p.get("z") or 0))
        return v if all(math.isfinite(x) for x in v) else None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _objeto(e: dict) -> Objeto:
    caja = e.get("extents") or {}
    a, b = _punto(caja.get("min")), _punto(caja.get("max"))
    return Objeto(str(e.get("type") or ""), str(e.get("layer") or "0"), (*a, *b) if a and b else None, _punto(e.get("position")))


def contador(pide) -> tuple[str, str]:
    """Solo el dibujo y su contador, sin traerse los objetos."""
    hoja = pide("dwg_query_entities", {"paged": True, "fields": '["handle"]', "limit": 1})
    if not hoja.get("snapshot"):
        raise Fallo("El conector no me da el contador de cambios del dibujo.", "FOTO_CONTADOR", 502)
    return str(hoja.get("document_id") or ""), str(hoja["snapshot"])


def foto(pide, tope: int = TOPE) -> Foto:
    """El espacio modelo entero, o nada: una lectura a medias no prueba nada."""
    datos, objetos, suyo = {"paged": True, "fields": CAMPOS, "limit": 5000, "max_output_bytes": PAGINA}, {}, None
    while True:
        hoja = pide("dwg_query_entities", datos)
        este = (str(hoja.get("document_id") or ""), str(hoja.get("snapshot") or ""))
        if not este[1]:
            raise Fallo("El conector no me da el contador de cambios del dibujo.", "FOTO_CONTADOR", 502)
        if suyo not in (None, este):
            raise Fallo("El dibujo ha cambiado mientras lo leía.", "FOTO_MOVIDA", 409)
        suyo, antes = este, len(objetos)
        objetos.update({str(e["handle"]): _objeto(e) for e in hoja.get("entities") or [] if isinstance(e, dict) and e.get("handle")})
        if len(objetos) > tope:
            raise Fallo(f"El dibujo tiene más de {tope} objetos.", "FOTO_GRANDE", 413)
        salida = hoja.get("output") if isinstance(hoja.get("output"), dict) else {}
        datos = next((s["arguments"] for s in salida.get("next_calls") or [] if isinstance(s, dict) and isinstance(s.get("arguments"), dict)), None)
        if not datos:
            if salida.get("complete") is not True:
                raise Fallo("No he podido leer el dibujo entero.", "FOTO_A_MEDIAS", 502)
            return Foto(suyo[0], suyo[1], objetos)
        if len(objetos) == antes:
            raise Fallo("El dibujo no se acaba de leer.", "FOTO_A_MEDIAS", 502)


# ───── Como deberia quedar ─────

def _mueve(p, d):
    return None if p is None else tuple(x + d[i % 3] for i, x in enumerate(p))


def _escala(p, base, f):
    return None if p is None else tuple(base[i % 3] + (x - base[i % 3]) * f for i, x in enumerate(p))


def espera(antes: Foto, ordenes: list[dict]) -> dict[str, Objeto]:
    """Los objetos como deben quedar con esas ordenes, las mismas que se mandan al programa."""
    queda = dict(antes.objetos)
    for orden in ordenes:
        cual, datos = orden["cmd"], orden["params"]
        for h in datos["handles"]:
            o = queda[h]
            if cual == "erase_entities":
                del queda[h]
            elif cual == "change_layer":
                queda[h] = replace(o, capa=datos["layer"])
            elif cual == "scale_entities":
                b = _punto(datos["basePoint"])
                queda[h] = replace(o, caja=_escala(o.caja, b, datos["scale"]), sitio=_escala(o.sitio, b, datos["scale"]))
            elif cual == "move_entities":
                d = _punto(datos["vector"])
                queda[h] = replace(o, caja=_mueve(o.caja, d), sitio=_mueve(o.sitio, d))
            else:
                raise ValueError(f"no sé cómo queda «{cual}»")
    return queda


# ───── Cuanto se perdona ─────

def lejos(*varios) -> float:
    """La coordenada mas grande de todas: de ella depende cuanto redondea el ordenador."""
    return max((abs(x) for objetos in varios for o in objetos.values() for p in (o.caja, o.sitio) if p for x in p), default=0.0)


def tolerancia(coordenada: float, mm_por_unidad: float | None) -> float | None:
    """Lo que puede bailar un numero solo por redondeo, en unidades del dibujo. Nada, si a esa distancia del origen el
    redondeo ya pasa de lo que se perdona: entonces no se puede comprobar, y se dice."""
    baila = max(math.ulp(max(abs(coordenada), 1.0)) * VECES, 1e-12)
    if mm_por_unidad and baila * mm_por_unidad > TECHO_MM:
        return None
    return baila


def _desvio(a, b) -> float | None:
    return None if a is None or b is None else max(abs(x - y) for x, y in zip(a, b))


# ───── Comparar ─────

@dataclass(frozen=True)
class Caso:
    """Un objeto que no ha quedado como se esperaba: cual es y que se ve en el."""
    id: str
    tipo: str
    capa: str
    pasa: str                                     # falta, vuelve, capa, igual, medida, sitio
    mide: tuple[float, float] | None = None       # ancho y alto de ahora
    debia: tuple[float, float] | None = None
    fuera: float = 0.0                            # cuanto se aparta de lo previsto, en unidades del dibujo
    donde: str = ""                               # la capa a la que debia ir


CASOS = 5


@dataclass(frozen=True)
class Comparacion:
    por_caja: int = 0                             # por capa y caja
    por_sitio: int = 0                            # su caja se recalcula: por capa y punto de insercion
    solo_capa: int = 0                            # ni caja ni punto fiables
    distintos: tuple[str, ...] = ()
    faltan: tuple[str, ...] = ()
    vuelven: tuple[str, ...] = ()                 # debian haberse borrado y siguen
    nuevos: int = 0                               # los que no estaban en ninguna parte: los ha puesto alguien
    desvio: float = 0.0
    casos: tuple[Caso, ...] = ()                  # los primeros que no cuadran, uno por uno

    @property
    def iguales(self) -> bool:
        return not (self.distintos or self.faltan or self.vuelven)

    @property
    def dice(self) -> str:
        partes = [(self.por_caja, "comprobados por capa y caja"), (self.por_sitio, "por capa y posición"), (self.solo_capa, "solo por capa")]
        texto = "; ".join(f"{n} {que}" for n, que in partes if n) or "ningún objeto comprobado"
        mal = len(self.distintos) + len(self.faltan) + len(self.vuelven)
        return texto + (f"; {mal} no están como se esperaba" if mal else "") + "."


def compara(debe: dict[str, Objeto], hay: dict[str, Objeto], perdona: float, antes: dict[str, Objeto] | None = None) -> Comparacion:
    """Objeto por objeto. El ancho y el alto del plano no bastan: uno de dentro sin escalar no los cambia."""
    caja = sitio = capa = 0
    distintos, mayor, antes = [], 0.0, antes or {}
    for h, o in debe.items():
        otro = hay.get(h)
        if otro is None:
            continue
        por, como = _desvio(o.caja, otro.caja), "caja"
        puesto = _desvio(o.sitio, otro.sitio)
        # si su caja no cuadra o no la hay, manda donde esta puesto; y si se ha movido de sitio, tambien
        if por is None or (o.recalcula and max(por, puesto or 0.0) > perdona):
            por, como = puesto, "sitio"
        if o.capa != otro.capa or (por is not None and por > perdona):
            distintos.append(h)
        elif por is None:
            capa += 1
        elif como == "caja":
            caja += 1
        else:
            sitio += 1
        mayor = max(mayor, por or 0.0)
    return Comparacion(caja, sitio, capa, tuple(distintos), tuple(h for h in debe if h not in hay),
                       tuple(h for h in hay if h in antes and h not in debe), sum(h not in debe and h not in antes for h in hay), mayor)


def _mide(o: Objeto) -> tuple[float, float] | None:
    return None if o.caja is None else (o.caja[3] - o.caja[0], o.caja[4] - o.caja[1])


def casos(antes: dict[str, Objeto], debe: dict[str, Objeto], hay: dict[str, Objeto], como: Comparacion, perdona: float) -> tuple[Caso, ...]:
    """Que le ha pasado a cada uno de los primeros que no cuadran. Solo lo que se mide: el por que no se sabe."""
    def uno(h: str) -> Caso:
        if h in como.faltan:
            return Caso(h, debe[h].tipo, debe[h].capa, "falta")
        ve = hay[h]
        if h in como.vuelven:
            return Caso(h, ve.tipo, ve.capa, "vuelve")
        o, era = debe[h], antes.get(h)
        if ve.capa != o.capa:
            return Caso(h, ve.tipo, ve.capa, "capa", donde=o.capa)
        por, puesto = _desvio(o.caja, ve.caja), _desvio(o.sitio, ve.sitio)
        fuera = max(x for x in (por, puesto, 0.0) if x is not None)
        mide, debia = _mide(ve), _mide(o)
        como_era = era is not None and all((_desvio(a, b) or 0.0) <= perdona for a, b in ((era.caja, ve.caja), (era.sitio, ve.sitio)))
        if como_era:
            return Caso(h, ve.tipo, ve.capa, "igual", mide, debia, fuera)
        if mide and debia and max(abs(a - b) for a, b in zip(mide, debia)) > perdona:
            return Caso(h, ve.tipo, ve.capa, "medida", mide, debia, fuera)
        return Caso(h, ve.tipo, ve.capa, "sitio", mide, debia, fuera)
    return tuple(uno(h) for h in (*como.distintos, *como.vuelven, *como.faltan)[:CASOS])


def observa(antes: Foto, debe: dict[str, Objeto], hay: Foto | None, mm_por_unidad: float | None = None, factor: float = 1.0) -> tuple[str, Comparacion | None]:
    """Que se ve ahora, en una de las cinco palabras de `operaciones`, y en que se basa. Con `factor`, lo que se ha
    escalado: AutoCAD pasa por numeros asi de grandes aunque el plano acabe en 0,0, y de ellos sale el redondeo."""
    if hay is None:
        return op.ILEGIBLE, None
    # Primero el contador: es lo unico que permite decir que no se hizo. Hacer y deshacer tambien lo mueve.
    if hay.dibujo == antes.dibujo and hay.contador == antes.contador:
        return op.SIN_CAMBIOS, None
    perdona = tolerancia(max(lejos(antes.objetos, debe, hay.objetos), lejos(antes.objetos) * factor), mm_por_unidad)
    if perdona is None:
        return op.ILEGIBLE, None
    if compara(debe, antes.objetos, perdona, antes.objetos).iguales:
        return op.ILEGIBLE, None                  # lo previsto y lo de antes son iguales: mirarlo no aclara nada
    como = compara(debe, hay.objetos, perdona, antes.objetos)
    if como.iguales:
        return op.COMO_EL_RESULTADO, como
    if compara(antes.objetos, hay.objetos, perdona).iguales:
        return op.COMO_ANTES, como
    return op.OTRA_COSA, replace(como, casos=casos(antes.objetos, debe, hay.objetos, como, perdona))


# ───── Lo que dice su conector cuando algo sale mal ─────
_NO_EMPEZO = ("TARGET_", "DOCUMENT_", "PAIRING_REQUIRED", "HOST_BUSY", "ACAD_BUSY", "ATOMIC_BATCH_UNAVAILABLE", "ATOMIC_UNSUPPORTED_COMMANDS",
              "ATOMIC_BATCH_UNSUPPORTED", "BATCH_CONTRACT_UNSUPPORTED", "SCRIPT_")
_NUESTROS = {"ENLACE_CERRADO", "ENLACE_ROTO", "PROGRAMA_CERRADO", "AUTOCAD_OTRO", "AUTOCAD_VACIO", "AUTOCAD_CUAL", "PLANO_VIEJO",
             "PLANO_CAMBIO", "PLANO_BLOQUEADA", "GUION_NO_EMPEZO", "GUION_TOCADO"}


def codigo(fallo: Exception) -> str:
    """El codigo con que empieza el error, sin el resto: el texto puede llevar nombres y rutas."""
    texto = str(fallo).strip()
    if texto.startswith("{"):                     # el conector devuelve su ficha entera, con el error dentro
        try:
            texto = str(json.loads(texto).get("error") or "")
        except ValueError:                        # cortada por larga: dentro hay un error por paso, y el que manda es el del final
            texto = "BATCH_ROLLED_BACK" if "BATCH_ROLLED_BACK" in texto else ""
    texto = re.sub(r"^An error occurred invoking '[^']*':\s*", "", texto)      # lo antepone la libreria, no AutoCAD
    cabeza = texto.split(":", 1)[0].strip()
    if cabeza and cabeza == cabeza.upper() and cabeza.replace("_", "").isalnum() and "_" in cabeza:
        return cabeza
    if "command in progress" in texto:
        return "COMMAND_IN_PROGRESS"
    if "not in application context" in texto:
        return "NOT_IN_CONTEXT"
    if "read timeout" in texto:
        return "READ_TIMEOUT"
    if "connect timeout" in texto:
        return "CONNECT_TIMEOUT"
    if "closed connection" in texto:
        return "CLOSED_CONNECTION"
    return str(getattr(fallo, "code", "") or type(fallo).__name__)


def se_corto(fallo: Exception) -> bool:
    """Si se quedo sin contestar, y no que contestara con un error. Ante la duda, que se corto: puede seguir con ello."""
    if getattr(fallo, "code", "") != "MCP_FALLO":
        return True
    return bool(re.search(r"time[ -]?out|timed out|connection|cancell?ed|disposed|may still|broken pipe|aborted", str(fallo), re.I))


def pista(fallo: Exception) -> str:
    """El principio de un error que no se conoce, hasta donde puede empezar un nombre, una ruta o un numero."""
    texto = str(fallo).strip()
    if texto.startswith("{"):
        try:
            texto = str(json.loads(texto).get("error") or "")
        except ValueError:
            return ""
    return re.split(r"[^A-Za-z ,.()_-]", texto, maxsplit=1)[0].strip()[:90]


def sabido(fallo: Exception | None) -> str:
    """Que consta con esa respuesta. Lo que no se reconoce no se adivina: no se sabe."""
    if fallo is None:
        return op.RESPONDIDO
    cual = codigo(fallo)
    if cual in ("BATCH_ROLLED_BACK", "GUION_FALLO"):
        return op.REVERTIDO
    if cual in ("CONNECT_TIMEOUT", "COMMAND_IN_PROGRESS", "NOT_IN_CONTEXT") or cual in _NUESTROS or cual.startswith(_NO_EMPEZO):
        return op.RECHAZADO
    return op.SIN_RESPUESTA


def agrupa(debe: dict[str, Objeto], hay: dict[str, Objeto]) -> dict[str, dict]:
    """Cuanto se desvia cada tipo de objeto, por su caja y por su punto: para fijar la tolerancia con planos de verdad."""
    por: dict[str, dict] = collections.defaultdict(lambda: {"objetos": 0, "caja": None, "punto": None})
    for h, o in debe.items():
        if h not in hay:
            continue
        fila = por[o.tipo or "?"]
        fila["objetos"] += 1
        for clave, d in (("caja", _desvio(o.caja, hay[h].caja)), ("punto", _desvio(o.sitio, hay[h].sitio))):
            if d is not None:
                fila[clave] = max(fila[clave] or 0.0, d)
    return dict(por)
