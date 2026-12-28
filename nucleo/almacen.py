"""La base de los cambios que LIV hace en otros programas: `operaciones.db`, en este PC y fuera de OneDrive.

Es SQLite porque hay cosas que van juntas o no van: como queda un cambio y el apunte de por que. Lo demas de LIV sigue
en sus archivos de siempre. Dos tablas: `operaciones`, como esta cada cambio, y `eventos`, lo que le ha ido pasando,
donde solo se anade.

Quien llama anota ANTES de actuar: si aqui no se puede escribir, sale un Fallo y el cambio no se hace. Lo que queda es
de este PC: un registro para reconstruir y corregir, no una prueba.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import VERSION, lugar, operaciones as op
from .errores import Fallo

ESQUEMA = 1
ESCRIBE_DESDE = "0.61.0"                          # una LIV mas antigua que esto solo la lee
ARRANQUE = uuid.uuid4().hex                       # esta vez que LIV esta abierta: lo que quedo a medias de otra, se corto
DIAS = 365                                        # desde que se cierra. Lo abierto y lo que no se sabe no caduca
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
    "CREATE TRIGGER eventos_no_cambian BEFORE UPDATE ON eventos BEGIN SELECT RAISE (ABORT, 'un evento no se cambia'); END",
)


@dataclasses.dataclass(frozen=True)
class Fila:
    op: op.Operacion
    tarjeta: dict                                 # lo que vio la persona al aprobar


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
    con = None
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
            for tabla in _TABLAS:
                con.execute(tabla)
            con.executemany("INSERT INTO meta VALUES (?, ?)", (("esquema", str(ESQUEMA)), ("escribe_desde", ESCRIBE_DESDE)))
        elif escribe and _numero(VERSION) < _numero(_meta(con, "escribe_desde")):
            raise Fallo("El historial de cambios es de una LIV más nueva que esta. Actualízala: hasta entonces no cambio nada en tus planos, "
                        "porque no podría anotarlo.", "ALMACEN_NUEVO", 409)
        yield con
        con.execute("COMMIT")
    finally:
        if con is not None:
            con.close()                           # sin COMMIT, SQLite lo deshace entero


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
    """La de una copia de seguridad, en su sitio. Se mira antes que este entera; la que hay no se toca si no."""
    nueva = lugar.OPERACIONES.with_name("operaciones.recuperada")
    lugar.pon(nueva, crudo)
    try:
        if not vale(nueva):
            raise ValueError("no es una base entera")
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


def nueva(pasos: list[op.Operacion], tarjeta: dict) -> None:
    """Una operacion que empieza, con los pasos que ya ha dado. De paso se quita lo cerrado hace mas de un año."""
    o = pasos[-1]

    def trabajo(con):
        corte = (datetime.now(timezone.utc) - timedelta(days=DIAS)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        con.execute("DELETE FROM operaciones WHERE cerrada <> '' AND cerrada < ?", (corte,))
        con.execute("INSERT INTO operaciones VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (o.id, o.destino, o.accion, o.huella, o.estado, o.creada, "" if o.abierta else op.ahora(), ARRANQUE, VERSION, _escribe(o),
                     json.dumps(tarjeta, ensure_ascii=False)))
        _eventos(con, pasos, 0)
    _con(trabajo, True)


def cambia(antes: op.Operacion, *pasos: op.Operacion) -> None:
    """Dar uno o varios pasos, solo si sigue exactamente como se dejo. Si otro la ha movido, no se escribe nada."""
    o = pasos[-1]

    def trabajo(con):
        hecho = con.execute("UPDATE operaciones SET estado = ?, cuerpo = ?, cerrada = ? WHERE id = ? AND cuerpo = ?",
                            (o.estado, _escribe(o), "" if o.abierta else op.ahora(), o.id, _escribe(antes)))
        if hecho.rowcount != 1:
            raise Fallo("Ese cambio ya no está como lo dejé.", "ALMACEN_OTRO", 409)
        sec = con.execute("SELECT COALESCE(MAX(sec), 0) FROM eventos WHERE operacion = ?", (o.id,)).fetchone()[0]
        _eventos(con, [antes, *pasos], sec)
    _con(trabajo, True)


def lista(cuantas: int = 20, destino: str = "") -> list[Fila]:
    """Las ultimas, la mas nueva primero. Lo que quedo a medias en otra vez que LIV estuvo abierta sale como lo que es."""
    def trabajo(con):
        if con is None:
            return []
        return con.execute("SELECT cuerpo, huella, tarjeta, arranque FROM operaciones" + (" WHERE destino = ?" if destino else "")
                           + " ORDER BY creada DESC, rowid DESC LIMIT ?", (*([destino] if destino else []), cuantas)).fetchall()
    out = []
    for cuerpo, huella, tarjeta, arranque in _con(trabajo, False):
        try:
            o = _lee(cuerpo, huella)
            out.append(Fila(op.al_abrir(o) if arranque != ARRANQUE else o, json.loads(tarjeta)))
        except (ValueError, TypeError, KeyError):
            continue                              # una fila tocada a mano no se cuenta como verdad
    return out


def eventos(operacion: str) -> list[tuple]:
    """Todo lo que le ha pasado a una: (sec, cuando, de, a, codigo)."""
    return _con(lambda con: [] if con is None else con.execute(
        "SELECT sec, cuando, de, a, codigo FROM eventos WHERE operacion = ? ORDER BY sec", (operacion,)).fetchall(), False)
