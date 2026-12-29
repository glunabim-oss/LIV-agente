"""La base de los cambios que LIV hace en otros programas: `operaciones.db`, en este PC y fuera de OneDrive.

Es SQLite porque hay cosas que van juntas o no van: como queda un cambio y el apunte de por que. Lo demas de LIV sigue
en sus archivos de siempre. Tablas: `operaciones`, como esta cada cambio, y `eventos`, lo que le ha ido pasando,
donde solo se anade; y `evidencia`, el plano como estaba antes, mientras no se sepa como quedo. De lo que se cierra sin
que conste si empezo se conserva la de los ultimos: es con lo que se reconstruye que paso.

La base decide quien escribe: en un mismo dibujo hay un solo cambio en marcha o sin aclarar. Quien no consigue
reclamarlo no hace nada.

Si la base aparece rota, se guarda aparte y se empieza otra; pero lo que ocupaba cada dibujo ya no consta, y eso no es
estar libre. Antes de apartarla se deja una marca en otro archivo (`lugar.REVISAR`), y mientras este no se reclama nada
en ningun dibujo, tampoco despues de reiniciar. La quita la persona cuando ha mirado sus planos.

Quien llama anota ANTES de actuar: si aqui no se puede escribir, sale un Fallo y el cambio no se hace. Lo que queda es
de este PC: un registro para reconstruir y corregir, no una prueba.
"""
from __future__ import annotations

import dataclasses
import gzip
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import VERSION, lugar, operaciones as op, sitios
from .errores import Fallo

ESQUEMA = 1
ESCRIBE_DESDE = "0.72.0"                          # una LIV mas antigua que esto solo la lee
ARRANQUE = uuid.uuid4().hex                       # esta vez que LIV esta abierta: lo que quedo a medias de otra, se corto
DIAS = 365                                        # desde que se cierra. Lo abierto y lo que no se sabe no caduca
PRUEBAS = 20                                      # las que se guardan de cambios ya cerrados
ESPERA = 10.0
_ROTA = {sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB}
_APARTA = threading.Lock()
_TABLAS = (
    "CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL)",
    "CREATE TABLE operaciones (id TEXT PRIMARY KEY, destino TEXT NOT NULL, accion TEXT NOT NULL, huella TEXT NOT NULL, estado TEXT NOT NULL,"
    " creada TEXT NOT NULL, cerrada TEXT NOT NULL DEFAULT '', arranque TEXT NOT NULL, liv TEXT NOT NULL, cuerpo TEXT NOT NULL, tarjeta TEXT NOT NULL)",
    "CREATE INDEX operaciones_fecha ON operaciones (creada)",
    "CREATE INDEX operaciones_destino ON operaciones (destino, creada)",
    "CREATE TABLE eventos (num INTEGER PRIMARY KEY AUTOINCREMENT, operacion TEXT NOT NULL REFERENCES operaciones (id) ON DELETE CASCADE,"
    " sec INTEGER NOT NULL, cuando TEXT NOT NULL, de TEXT NOT NULL, a TEXT NOT NULL, codigo TEXT NOT NULL, UNIQUE (operacion, sec))",
    "CREATE TABLE evidencia (operacion TEXT PRIMARY KEY REFERENCES operaciones (id) ON DELETE CASCADE, crudo BLOB NOT NULL)",
    "CREATE TRIGGER eventos_no_cambian BEFORE UPDATE ON eventos BEGIN SELECT RAISE (ABORT, 'un evento no se cambia'); END",
)


@dataclasses.dataclass(frozen=True)
class Fila:
    op: op.Operacion                              # como hay que entenderla: a medias y con LIV cerrada es «no se sabe»
    tarjeta: dict                                 # lo que vio la persona al aprobar
    guardada: op.Operacion | None = None          # como esta escrita, para poder cambiarla


def _numero(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", str(version))[:3])


def _meta(con, clave: str) -> str:
    fila = con.execute("SELECT valor FROM meta WHERE clave = ?", (clave,)).fetchone()
    return fila[0] if fila else ""


@contextmanager
def _base(escribe: bool):
    """Una transaccion entera, o nada. Leer sin que haya base todavia da None."""
    if not escribe and not lugar.OPERACIONES.is_file():
        yield None
        return
    con, vaciada = None, escribe and _vaciada()
    try:
        lugar.OPERACIONES.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(lugar.OPERACIONES, timeout=ESPERA, isolation_level=None)
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA synchronous = FULL")  # hasta el disco: si se va la luz, lo anotado esta
        con.execute("BEGIN IMMEDIATE" if escribe else "BEGIN")
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'meta'").fetchone():
            if not escribe:                       # un archivo recien creado y vacio
                yield None
                return
            if vaciada:
                _marca("danado", [])
            for tabla in _TABLAS:
                con.execute(tabla)
            con.executemany("INSERT INTO meta VALUES (?, ?)", (("esquema", str(ESQUEMA)), ("escribe_desde", ESCRIBE_DESDE)))
        elif escribe and _numero(VERSION) < _numero(_meta(con, "escribe_desde")):
            raise Fallo("El historial de cambios es de una LIV más nueva que esta. Actualízala: hasta entonces no cambio nada en tus planos ni en Monday, "
                        "porque no podría anotarlo.", "ALMACEN_NUEVO", 409)
        elif escribe and _numero(_meta(con, "escribe_desde")) < _numero(ESCRIBE_DESDE):      # venia de una mas antigua
            con.execute(_TABLAS[5].replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS"))
            con.execute("UPDATE meta SET valor = ? WHERE clave = 'escribe_desde'", (ESCRIBE_DESDE,))
        yield con
        con.execute("COMMIT")
    finally:
        if con is not None:
            con.close()                           # sin COMMIT, SQLite lo deshace entero


def _vaciada() -> bool:
    """El archivo esta, pero a cero y no de ahora mismo: un corte de luz se ha llevado lo que habia."""
    try:
        s = lugar.OPERACIONES.stat()
        return s.st_size == 0 and time.time() - s.st_mtime > 60
    except OSError:
        return False


# ───── La marca: falta historial, y hay que mirar los planos ─────

def _ocupados(ruta) -> dict[str, dict]:
    """Los cambios que ocupaban su dibujo en esa base, hasta donde se deje leer. Es para decirselo a la persona."""
    out: dict[str, dict] = {}
    try:
        con = sqlite3.connect(f"{ruta.resolve().as_uri()}?mode=ro", uri=True, timeout=ESPERA)
        try:
            for cual, estado, creada, tarjeta in con.execute("SELECT id, estado, creada, tarjeta FROM operaciones WHERE cerrada = ''"):
                if estado in op.OCUPAN:
                    out[str(cual)] = {"cuando": str(creada), **_de_la_tarjeta(tarjeta)}
        finally:
            con.close()
    except (sqlite3.Error, OSError, UnicodeDecodeError):
        pass
    return out


def _de_la_tarjeta(crudo) -> dict:
    try:
        d = json.loads(crudo)
        return {"dibujo": str(d.get("dibujo") or ""), "que": str(d.get("que") or "")}
    except (ValueError, TypeError, AttributeError):
        return {"dibujo": "", "que": ""}


def _marca(porque: str, planos: list[dict]) -> None:
    """Se escribe ANTES de tocar la base. Si no se puede escribir, sale el fallo y la base se queda como esta."""
    ya = por_revisar() or {}
    planos = [*(ya.get("planos") or []), *(p for p in planos if p not in (ya.get("planos") or []))][:40]
    lugar.pon(lugar.REVISAR, json.dumps({"porque": ya.get("porque") or porque, "cuando": ya.get("cuando") or op.ahora(), "planos": planos}, ensure_ascii=False).encode("utf-8"))


def por_revisar() -> dict | None:
    """Lo que dice la marca, o None si no hay. Si esta y no se entiende, cuenta igual."""
    try:
        crudo = lugar.REVISAR.read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return {}
    try:
        d = json.loads(crudo)
        return {"porque": str(d.get("porque") or ""), "cuando": str(d.get("cuando") or ""), "planos": [p for p in d.get("planos") or [] if isinstance(p, dict)]}
    except (ValueError, AttributeError, TypeError):
        return {}


def con_marca() -> Fallo:
    fallo = Fallo("No he tocado nada. El historial de mis cambios en los planos se ha dañado, y puede haber un cambio a medias que ya no consta. Hasta que la persona mire sus "
                  "planos y modelos y pulse «Ya los he mirado» en la tarjeta que tiene en la ventana, no cambio nada en AutoCAD, en Revit ni en Monday, ni envío correos. Mirar y leer sí puedo.", "HISTORIAL_POR_REVISAR", 409)
    fallo.claro = "No cambio nada en AutoCAD, en Revit ni en Monday, ni envío correos, hasta que mires tus planos y modelos: mi historial de cambios se ha dañado. Tienes la tarjeta en «Trabajar»."
    return fallo


def sin_revisar() -> None:
    if por_revisar() is not None:
        raise con_marca()


def revisado() -> None:
    """La persona ha mirado sus planos. La base de ahora se deja empezada: una a cero volveria a marcar."""
    _con(lambda con: None, True)
    try:
        lugar.insiste(lambda: lugar.REVISAR.unlink(missing_ok=True))
    except OSError as exc:
        raise Fallo("No he podido apuntarlo en el disco. Vuelve a pulsar.", "ALMACEN_DISCO", 500) from exc


def _con(trabajo, escribe: bool):
    """Hacerlo, y si la base aparece rota apartarla y empezar otra. El original no se borra."""
    for vez in (0, 1):
        try:
            with _base(escribe) as con:
                return trabajo(con)
        except (sqlite3.Error, OSError) as exc:
            if vez == 0 and isinstance(exc, sqlite3.DatabaseError) and (getattr(exc, "sqlite_errorcode", 0) or 0) & 0xff in _ROTA and _aparta():
                continue
            raise Fallo("No puedo abrir el historial de cambios en el disco. Mira si queda sitio.", "ALMACEN_DISCO", 500) from exc


def _aparta() -> bool:
    with _APARTA:
        if vale(lugar.OPERACIONES):               # otro ya la ha apartado y ha empezado la nueva
            return True
        try:
            _marca("danado", list(_ocupados(lugar.OPERACIONES).values()))
            lugar.DANADOS.mkdir(parents=True, exist_ok=True)
            a = lugar.DANADOS / f"operaciones {time.strftime('%Y-%m-%d %H%M%S')} {uuid.uuid4().hex[:4]}.db"
            lugar.insiste(lambda: os.replace(lugar.OPERACIONES, a))
            _diario().unlink(missing_ok=True)     # el de la rota no es de la nueva
            return True
        except OSError:
            return False


def _diario():
    return lugar.OPERACIONES.with_name(lugar.OPERACIONES.name + "-journal")


def vale(ruta) -> bool:
    """Si ese archivo es una base entera."""
    try:
        con = sqlite3.connect(f"{ruta.resolve().as_uri()}?mode=ro", uri=True, timeout=ESPERA)
        try:
            return con.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok"
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return False


def entera() -> bytes | None:
    """La base tal como esta ahora, para la copia de seguridad, aunque se este escribiendo. None si no hay o esta rota."""
    if not lugar.OPERACIONES.is_file():
        return None
    a = lugar.OPERACIONES.with_name("operaciones.para-copia")
    try:
        a.unlink(missing_ok=True)
        de, hasta = sqlite3.connect(lugar.OPERACIONES, timeout=ESPERA), sqlite3.connect(a)
        try:
            de.backup(hasta)
        finally:
            hasta.close()
            de.close()
        return lugar.insiste(a.read_bytes)
    except sqlite3.Error as exc:
        if vale(lugar.OPERACIONES):
            raise OSError("no he podido copiar el historial de los planos") from exc
        return None                               # rota: se aparta al usarla. No impide copiar lo demas
    finally:
        a.unlink(missing_ok=True)


def pon(crudo: bytes) -> None:
    """La de una copia de seguridad, en su sitio. Se mira antes que este entera; la que hay no se toca si no.

    Lo que ocupe su dibujo ahora y no este en la copia se perderia: queda la marca."""
    nueva = lugar.OPERACIONES.with_name("operaciones.recuperada")
    lugar.pon(nueva, crudo)
    try:
        if not vale(nueva):
            raise ValueError("no es una base entera")
        if lugar.OPERACIONES.is_file():
            hay, trae = _ocupados(lugar.OPERACIONES), _ocupados(nueva)
            pierde = [p for cual, p in hay.items() if cual not in trae]
            if pierde or not vale(lugar.OPERACIONES):
                _marca("recuperado", pierde)
        lugar.insiste(lambda: os.replace(nueva, lugar.OPERACIONES))
        _diario().unlink(missing_ok=True)
    finally:
        nueva.unlink(missing_ok=True)


def apartadas() -> int:
    """Cuantas bases rotas hay guardadas aparte."""
    return sum(1 for _ in lugar.DANADOS.glob("operaciones *.db")) if lugar.DANADOS.is_dir() else 0


# ───── De operacion a letras, y al reves ─────

def _escribe(o: op.Operacion) -> str:
    return json.dumps(dataclasses.asdict(o), ensure_ascii=False, sort_keys=True)


def _lee(cuerpo: str, huella: str) -> op.Operacion:
    d = json.loads(cuerpo)
    d.pop("huella", None)
    intentos = tuple(op.Intento(**{**i, "observado": tuple(op.Observacion(**v) for v in i["observado"])}) for i in d.pop("intentos"))
    veredicto = d.pop("veredicto")
    o = op.Operacion(**d, intentos=intentos, veredicto=op.Veredicto(**veredicto) if veredicto else None)
    if o.huella != huella:
        raise ValueError("lo guardado no es lo que se aprobo")
    return o


# ───── Lo que se le pide ─────

def _eventos(con, pasos, desde: int) -> None:
    for i in range(1, len(pasos)):
        de, a = pasos[i - 1], pasos[i]
        con.execute("INSERT INTO eventos (operacion, sec, cuando, de, a, codigo) VALUES (?, ?, ?, ?, ?, ?)",
                    (a.id, desde + i, op.ahora(), de.estado, a.estado, a.ultimo.codigo if a.ultimo else ""))


class Ocupado(Fallo):
    """Ya hay un cambio en marcha, o sin aclarar, en ese dibujo."""


class Repetida(Fallo):
    """Eso mismo ya esta hecho, y el permiso no era para repetirlo."""


def recursos(o: op.Operacion) -> tuple[str, ...]:
    """Lo que ocupa ese cambio: su sitio, o todo lo que toca si es mas de uno."""
    return sitios.recursos_de(o.destino, o.contenido.get("alcance"))


def _desaloja(con, quiere: tuple[str, ...]) -> None:
    """Que en lo que se va a tocar no haya nadie, aunque aquel cambio fuera de varias cosas y este de una. El que reclamo y aun no ha
    enviado pierde el sitio: al ir a enviar vera que ya no es suyo y no enviara. El que ya envio, o no se sabe como quedo, lo conserva."""
    marcas = ", ".join("?" * len(op.OCUPAN))
    for cual, sitio, cuerpo, huella in con.execute(f"SELECT id, destino, cuerpo, huella FROM operaciones WHERE estado IN ({marcas})", tuple(sorted(op.OCUPAN))).fetchall():
        try:
            suya = _lee(cuerpo, huella)
        except (ValueError, TypeError, KeyError):
            suya = None                           # que no se entienda no es que este libre
        if not (sitios.choca_rota(sitio, quiere) if suya is None else sitios.chocan(recursos(suya), quiere)):
            continue
        if suya is None or suya.estado != "reclamada":
            raise Ocupado("Hay otro cambio mío ahí mismo que está en marcha o no se sabe cómo quedó. No he tocado nada.", "ALMACEN_OCUPADO", 409)
        fuera = op.al_abrir(suya)
        con.execute("UPDATE operaciones SET estado = ?, cuerpo = ? WHERE id = ?", (fuera.estado, _escribe(fuera), cual))
        _eventos(con, [suya, fuera], _sec(con, cual))


def nueva(pasos: list[op.Operacion], tarjeta: dict, repasa=None) -> None:
    """Una operacion que empieza, con los pasos que ya ha dado: si nadie mas esta en ese dibujo. De paso se quita lo
    cerrado hace mas de un año, salvo lo que es una entrega: eso no caduca. `repasa` recibe las ultimas de su clase y lanza
    `Repetida` si esta ya se hizo: se mira y se reserva en la misma transaccion, asi que dos a la vez no pasan las dos."""
    o = pasos[-1]

    def trabajo(con):
        if o.ocupa:
            sin_revisar()                         # aqui dentro: abrir la base puede haber dejado la marca
            _desaloja(con, recursos(o))
        if repasa:
            repasa(_filas(con.execute("SELECT cuerpo, huella, tarjeta, arranque FROM operaciones WHERE accion = ? ORDER BY creada DESC, rowid DESC LIMIT 1000", (o.accion,)).fetchall()))
        corte = (datetime.now(timezone.utc) - timedelta(days=DIAS)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        con.execute("DELETE FROM operaciones WHERE cerrada <> '' AND cerrada < ? AND tarjeta NOT LIKE ?", (corte, '%"entrega": "%'))
        con.execute("INSERT INTO operaciones VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (o.id, o.destino, o.accion, o.huella, o.estado, o.creada, "" if o.abierta else op.ahora(), ARRANQUE, VERSION, _escribe(o),
                     json.dumps(tarjeta, ensure_ascii=False)))
        _eventos(con, pasos, 0)
    _con(trabajo, True)


def _sec(con, operacion: str) -> int:
    return con.execute("SELECT COALESCE(MAX(sec), 0) FROM eventos WHERE operacion = ?", (operacion,)).fetchone()[0]


def cambia(antes: op.Operacion, *pasos: op.Operacion, tarjeta: dict | None = None, prueba: dict | None = None) -> None:
    """Dar uno o varios pasos, solo si sigue exactamente como se dejo. Si otro la ha movido, no se escribe nada.

    Con `tarjeta` se anade algo a lo que se cuenta de ella. `prueba` es el plano de antes: se guarda hasta que se cierre."""
    o = pasos[-1]

    def trabajo(con):
        hecho = con.execute("UPDATE operaciones SET estado = ?, cuerpo = ?, cerrada = ? WHERE id = ? AND cuerpo = ?",
                            (o.estado, _escribe(o), "" if o.abierta else op.ahora(), o.id, _escribe(antes)))
        if hecho.rowcount != 1:
            raise Fallo("Ese cambio ya no está como lo dejé.", "ALMACEN_OTRO", 409)
        _eventos(con, [antes, *pasos], _sec(con, o.id))
        if tarjeta:
            vieja = json.loads(con.execute("SELECT tarjeta FROM operaciones WHERE id = ?", (o.id,)).fetchone()[0])
            con.execute("UPDATE operaciones SET tarjeta = ? WHERE id = ?", (json.dumps({**vieja, **tarjeta}, ensure_ascii=False), o.id))
        if o.estado == "no_consta":
            con.execute("DELETE FROM evidencia WHERE operacion IN (SELECT o.id FROM operaciones o JOIN evidencia e ON e.operacion = o.id"
                        " WHERE o.cerrada <> '' ORDER BY o.cerrada DESC, o.rowid DESC LIMIT -1 OFFSET ?)", (PRUEBAS,))
        elif not o.abierta:
            con.execute("DELETE FROM evidencia WHERE operacion = ?", (o.id,))
        elif prueba is not None:
            con.execute("INSERT OR REPLACE INTO evidencia VALUES (?, ?)", (o.id, gzip.compress(json.dumps(prueba, separators=(",", ":")).encode("utf-8"), 5)))
    _con(trabajo, True)


def evidencia(operacion: str) -> dict | None:
    """El plano de antes y lo que se le iba a hacer, de lo que no se sabe como quedo o no consta si empezo."""
    def trabajo(con):
        if con is None or not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'evidencia'").fetchone():
            return None
        return con.execute("SELECT crudo FROM evidencia WHERE operacion = ?", (operacion,)).fetchone()
    fila = _con(trabajo, False)
    try:
        return json.loads(gzip.decompress(fila[0])) if fila else None
    except (OSError, ValueError, EOFError):
        return None


def abiertas(destino: str = "", tocan: tuple[str, ...] = ()) -> list[Fila]:
    """Las que ocupan su dibujo: en marcha, o sin saberse como quedaron. La mas nueva primero. `tocan`: solo las que chocan con eso."""
    return [f for f in lista(2000, destino, True) if f.op.ocupa and (not tocan or sitios.chocan(recursos(f.op), tocan))]


def ilegibles(destino: str = "", tocan: tuple[str, ...] = ()) -> list[dict]:
    """Los que ocupan su dibujo y no se entienden: se sabe que estan y donde, pero no que eran."""
    def trabajo(con):
        return [] if con is None else con.execute("SELECT id, destino, estado, creada, tarjeta, cuerpo, huella FROM operaciones WHERE cerrada = ''"
                                                  + (" AND destino = ?" if destino else ""), ([destino] if destino else [])).fetchall()
    out = []
    for cual, sitio, estado, creada, tarjeta, cuerpo, huella in _con(trabajo, False):
        if estado in op.OCUPAN and (not tocan or sitios.choca_rota(sitio, tocan)):
            try:
                _lee(cuerpo, huella)
            except (ValueError, TypeError, KeyError):
                out.append({"id": cual, "destino": sitio, "creada": str(creada), **_de_la_tarjeta(tarjeta)})
    return out


def cierra_ilegible(cual: str) -> None:
    """La persona ha mirado ese plano. Lo guardado se conserva como esta."""
    def trabajo(con):
        fila = con.execute("SELECT estado FROM operaciones WHERE id = ? AND cerrada = ''", (cual,)).fetchone()
        if fila is None:
            raise Fallo("Ese cambio ya estaba aclarado.", "PLANO_NADA_QUE_ACLARAR", 404)
        con.execute("UPDATE operaciones SET estado = 'resuelta_por_ti', cerrada = ? WHERE id = ?", (op.ahora(), cual))
        con.execute("INSERT INTO eventos (operacion, sec, cuando, de, a, codigo) VALUES (?, ?, ?, ?, 'resuelta_por_ti', 'ILEGIBLE')", (cual, _sec(con, cual) + 1, op.ahora(), fila[0]))
    _con(trabajo, True)


def lista(cuantas: int = 20, destino: str = "", solo_abiertas: bool = False, accion: str = "", de: tuple[str, ...] = ()) -> list[Fila]:
    """Las ultimas, la mas nueva primero. `de`: solo las de esos programas, segun empieza su destino. Lo que quedo a medias en otra vez que LIV estuvo abierta sale como lo que es."""
    def trabajo(con):
        if con is None:
            return []
        return con.execute("SELECT cuerpo, huella, tarjeta, arranque FROM operaciones WHERE 1" + (" AND destino = ?" if destino else "")
                           + (" AND cerrada = ''" if solo_abiertas else "") + (" AND accion = ?" if accion else "")
                           + (" AND (" + " OR ".join("destino LIKE ?" for _ in de) + ")" if de else "") + " ORDER BY creada DESC, rowid DESC LIMIT ?",
                           (*([destino] if destino else []), *([accion] if accion else []), *(d + ":%" for d in de), cuantas)).fetchall()
    return _filas(_con(trabajo, False))


def _filas(leidas) -> list[Fila]:
    out = []
    for cuerpo, huella, tarjeta, arranque in leidas:
        try:
            o = _lee(cuerpo, huella)
            out.append(Fila(op.al_abrir(o) if arranque != ARRANQUE else o, json.loads(tarjeta), o))
        except (ValueError, TypeError, KeyError):
            continue                              # una fila tocada a mano no se cuenta como verdad
    return out


def eventos(operacion: str) -> list[tuple]:
    """Todo lo que le ha pasado a una: (sec, cuando, de, a, codigo)."""
    return _con(lambda con: [] if con is None else con.execute(
        "SELECT sec, cuando, de, a, codigo FROM eventos WHERE operacion = ? ORDER BY sec", (operacion,)).fetchall(), False)
