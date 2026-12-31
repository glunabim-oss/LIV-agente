"""El plano tal como estaba cuando lo observaron, guardado para poder compararlo aunque despues se guarde encima.

Al apuntar unas observaciones se copian los .dwg que nombran, como estan en ese momento, a la carpeta de las copias de planos.
Solo se leen: el original no se toca. Se hace en el PC, donde estan los planos; si se apuntaron desde la tablet, en cuanto el PC
las ve. Nunca se dice que la copia es de otro dia: lleva el suyo en el nombre, y si el plano ya se habia guardado despues del
correo, solo se usa cuando no hay nada mejor. Las copias se quitan cuando ese correo ya no se conserva.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import threading
import time
from pathlib import Path

from . import archivos, cierre, copia_plano, despacho, lugar, numera, proyectos
from .errores import Fallo

CUANTOS = 12                                     # planos que se copian de unas observaciones
PESA = 150_000_000                               # el mas grande que se copia
DEJA = 2_000_000_000                             # lo que tiene que quedar libre en el disco
CADA = 600.0                                     # segundos hasta volver a probar con los que no se dejaron
INSISTE = 86_400.0                               # y cuanto se insiste
DIAS = 75                                        # lo minimo que se conservan; despues, mientras siga el correo
CODIGO = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,5})[-_ .]?(\d{1,4}[A-Za-z]?)(?![A-Za-z0-9])")
NO_ES_CODIGO = {"rev", "r", "pag", "pagina", "piso", "nivel", "eje", "punto", "item", "hoja", "de", "del", "el", "la", "en", "n", "no", "num", "y", "o"}
_CERROJO = threading.RLock()
_TURNO = threading.Lock()                        # una tanda cada vez
_PROBADO: dict[str, float] = {}


# ───── De que planos hablan ─────

def llego(p: dict) -> dt.datetime | None:
    """Cuando llego el correo, en la hora de este PC."""
    m = re.search(r"(\d\d)/(\d\d)/(\d{4}) (\d\d):(\d\d)", str(p.get("cuando") or ""))
    try:
        return dt.datetime(int(m[3]), int(m[2]), int(m[1]), int(m[4]), int(m[5])) if m else None
    except ValueError:
        return None


def obra(p: dict) -> dict | None:
    return next((o for o in proyectos._todo()["proyectos"] if o["nombre"] == p.get("proyecto")), None) if p.get("proyecto") else None


def codigos(donde) -> list[str]:
    return [f"{m[1]}-{m[2]}".upper() for m in CODIGO.finditer(str(donde or "")) if m[1].lower() not in NO_ES_CODIGO]


def planos(p: dict) -> list[tuple[str, bool, list[tuple[Path, dt.datetime]]]]:
    """Los .dwg de la carpeta de su proyecto, plano a plano: (cual, si lo nombran, [(archivo, cuando se guardo)]), lo ultimo primero.
    Si todas las observaciones nombran su lamina, solo esas. Los que llegaron por correo no son suyos. Fallo, si no hay carpeta."""
    suya = obra(p)
    if suya is None:
        return []
    de, base = despacho._con_carpeta(suya["id"])
    dichos = [set(codigos(x.get("donde"))) for x in p.get("puntos") or []]
    citados = set().union(*dichos)
    por: dict[str, list] = {}
    for a in despacho._todos(de, base):
        if a["nombre"].lower().endswith(".dwg") and despacho.RECIBIDOS.lower() not in a["donde"].lower():
            por.setdefault(numera.raiz(a["nombre"]), []).append((base / a["rel"], dt.datetime.fromtimestamp(a["cuando"])))
    out = [(cual, bool(citados & set(codigos(suyos[0][0].stem))), suyos) for cual, suyos in por.items()]
    return [x for x in out if x[1] or not all(dichos)]


def ultima(rutas: list[Path]) -> Path:
    """La revision mas alta de un plano; sin numeros que comparar, la que se guardo la ultima."""
    mejor = rutas[0]
    for r in rutas[1:]:
        if (v := numera.revision(r.name)[1]) and numera.mayor(v, numera.revision(mejor.name)[1] or "0"):
            mejor = r
    return mejor


def _cuales(p: dict) -> list[Path]:
    desde, out = llego(p), []
    for cual, citado, suyos in planos(p):
        antes = [r for r, c in suyos if desde is None or c <= desde]
        out.append((not citado, cual, ultima(antes or [r for r, _c in suyos])))
    return [r for _n, _c, r in sorted(out)[:CUANTOS]]


# ───── Guardarlos ─────

def _todo() -> dict:
    got = lugar.lee(lugar.OBSERVADO, {})
    out = {}
    for k, v in got.items() if isinstance(got, dict) else ():
        if isinstance(v, dict) and isinstance(v.get("vez"), (int, float)):
            out[str(k)] = {"vez": v["vez"], "lista": v.get("lista") is True, "copias": [
                c for c in v.get("copias") or [] if isinstance(c, dict) and all(isinstance(c.get(x), str) for x in ("de", "copia")) and isinstance(c.get("sena"), list)]}
    return out


def _sena(ruta: Path) -> list[int]:
    s = ruta.stat()
    return [s.st_mtime_ns, s.st_size]


def _copia(ruta: Path) -> dict:
    archivos.baja(ruta)
    antes = _sena(ruta)
    sitio = copia_plano.carpeta()
    sitio.mkdir(parents=True, exist_ok=True)
    if antes[1] > PESA or shutil.disk_usage(sitio).free < DEJA + antes[1]:
        raise OSError("no cabe")
    nombre = copia_plano.haz(ruta, copia_plano.OBSERVADO)
    if _sena(ruta) != antes:
        raise OSError("se ha guardado mientras se copiaba")
    return {"de": str(ruta), "sena": antes, "copia": nombre}


def _hace(pedidos: list[dict]) -> None:
    if not _TURNO.acquire(blocking=False):
        return
    try:
        for p in pedidos:
            with _CERROJO:
                mio = _todo().get(p["id"]) or {"vez": time.time(), "lista": False, "copias": []}
            hechas, bien = list(mio["copias"]), True
            try:
                van = _cuales(p)
            except (Fallo, OSError):
                van, bien = [], False             # aun no tiene carpeta, o no se deja mirar
            for ruta in van:
                if any(c["de"] == str(ruta) for c in hechas):
                    continue
                try:
                    hechas.append(_copia(ruta))
                except (Fallo, OSError):
                    bien = False                  # AutoCAD lo esta guardando, o esta solo en la nube: se vuelve a probar
            with _CERROJO:
                todo = _todo()
                todo[p["id"]] = {"vez": mio["vez"], "lista": bien or time.time() - mio["vez"] > INSISTE, "copias": hechas}
                lugar.guarda(lugar.OBSERVADO, todo)
    finally:
        _TURNO.release()


def _espera(p: dict) -> bool:
    """Si a ese le faltan sus copias. Ya respondido no hacen falta."""
    return p.get("clase") == "observaciones" and p.get("como") == "hecho" and bool(p.get("tareas")) and not p.get("respuesta_en")


def guarda(pedidos: list[dict], espera: float = 0.0) -> None:
    """Guardar los planos de los que aun no los tienen, aparte. `espera`: segundos que se aguarda a que acabe, para poder decirlo."""
    if lugar.nube():
        return
    listos, ahora = _todo(), time.monotonic()
    van = [p for p in pedidos if _espera(p) and not listos.get(p["id"], {}).get("lista") and ahora - _PROBADO.get(p["id"], -CADA) >= CADA]
    if not van or _TURNO.locked():
        return
    _PROBADO.update({p["id"]: ahora for p in van})
    try:
        cierre.aparte(_hace, van, nombre="liv-planos").join(espera)
    except cierre.Cerrando:
        for p in van:                             # LIV se esta reiniciando: al volver
            _PROBADO.pop(p["id"], None)


def limpia(pedidos: list[dict]) -> None:
    """Quitar las de los correos que ya no se conservan. Una copia que sirve a otro se queda."""
    siguen, corte = {p["id"] for p in pedidos}, time.time() - DIAS * 86400
    with _CERROJO:
        todo = _todo()
        viejos = [k for k, v in todo.items() if k not in siguen and v["vez"] < corte]
        if not viejos:
            return
        sobran = {c["copia"] for k in viejos for c in todo.pop(k)["copias"]} - {c["copia"] for v in todo.values() for c in v["copias"]}
        lugar.guarda(lugar.OBSERVADO, todo)
    for nombre in sobran:
        copia_plano.quita(nombre)


# ───── Usarlos ─────

def _ruta(c: dict) -> Path | None:
    """Donde esta ese plano como estaba: en su sitio, si no se ha tocado, o en la copia."""
    de, copia = Path(c["de"]), copia_plano.carpeta() / c["copia"]
    try:
        if de.is_file() and _sena(de) == c["sena"]:
            return de
        return copia.resolve() if copia_plano.es(c["copia"]) and copia.is_file() else None
    except OSError:
        return None


def base(cual: str, plano: str, desde: dt.datetime) -> tuple[Path | None, Path | None]:
    """De ese correo, como estaba ese plano: (tal como lo observaron, como estaba al apuntarlo si ya se habia guardado despues del correo)."""
    for c in _todo().get(cual, {}).get("copias", []):
        if numera.raiz(Path(c["de"]).name) == plano and (ruta := _ruta(c)):
            return (ruta, None) if dt.datetime.fromtimestamp(c["sena"][0] / 1e9) <= desde else (None, ruta)
    return None, None


def de_archivo(ruta: Path) -> Path | None:
    """La ultima copia de ese mismo archivo, si despues se guardo encima."""
    for v in sorted(_todo().values(), key=lambda v: -v["vez"]):
        for c in v["copias"]:
            if Path(c["de"]) == ruta and (suya := _ruta(c)) and suya != ruta:
                return suya
    return None


def guardados(cual: str) -> list[str]:
    """Los nombres de los planos de los que hay copia, para la tarjeta."""
    return [Path(c["de"]).stem for c in _todo().get(cual, {}).get("copias", [])]
