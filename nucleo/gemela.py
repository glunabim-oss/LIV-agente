"""Los mismos datos en el PC y en el servidor: que se comparte, y como se pone aqui lo que viene del otro.

El PC llama y el servidor contesta (nucleo/enlace.py y nucleo/porton.py); este modulo es lo que hacen igual los dos, y no sabe de red.
De cada archivo el PC recuerda como estaba cuando los dos estuvieron de acuerdo: con eso `mezcla` junta los cambios de cada uno.

Nunca se comparte algo que no se sabe si es verdad: un archivo roto, uno que no se deja leer, un pago que se esta registrando en ese
momento o un cambio que toca varios archivos y va por la mitad. Se espera a la vuelta siguiente, que llega en unos segundos.
No viajan los planos, los modelos ni las carpetas; y las claves, solo si la persona lo pide al enlazar (`enlace.manda_claves`).
"""
from __future__ import annotations

import base64
import binascii
import contextlib
import hashlib
import re
import threading
import time
from pathlib import Path

from . import (agenda, almacen, aprendido, avisos, cobros, contactos, en_palabras as palabras, entregado, iniciativa, lugar, memoria, mezcla, monday, monday_agentes, nube, pagado, para_pc, pedidos, por_acabar,
               proyectos, reunion, rutinas, sitios, tareas, vinculos)
from .errores import Fallo

FORMATO = 1                      # si cambia lo que hay dentro de estos archivos, sube: dos LIV con otro formato no se mezclan
VIVO = 90                        # segundos sin noticias del PC para darlo por apagado
CALLADO = 45                     # segundos sin llegar al servidor para que el PC suelte lo de fondo: bastantes menos, para que no coincidan
PESA = 6 * 1024 * 1024           # lo mas que pesa un archivo suelto que se comparte

# Cada archivo y el cerrojo de quien lo lleva: nadie lee, cambia y guarda mientras se pone lo del otro.
COMPARTE = {"AGENDA": agenda.CERROJO, "TAREAS": tareas.CERROJO, "CONTACTOS": contactos.CERROJO, "PROYECTOS": proyectos.CERROJO, "VINCULOS": vinculos.CERROJO,
            "REUNIONES": reunion.CERROJO, "ACUERDOS": reunion.CERROJO, "ENTREGADO": entregado.CERROJO, "PAGADO": pagado.CERROJO, "COBROS": cobros._CERROJO,
            "PEDIDOS": pedidos._CERROJO, "MEMORIA": memoria.CERROJO, "APRENDIDO": aprendido.CERROJO, "AVISOS": avisos.CERROJO, "RUTINAS": rutinas.CERROJO, "INICIATIVA": iniciativa.CERROJO,
            "MONDAY": monday._CERROJO, "MONDAY_AGENTES": monday_agentes._CERROJO, "MONDAY_GUIA": lugar._ESCRIBE, "PARA_PC": para_pc.CERROJO}
# Los que alguien esta tocando paso a paso: mientras tanto, no se cogen.
A_MITAD = {"COBROS": ("cobros", ("leyendo", "haciendo")), "PEDIDOS": ("pedidos", ("leyendo", "haciendo"))}
VARIOS = ("REUNIONES", "ACUERDOS", "TAREAS", "PROYECTOS")           # los que cambian juntos (nucleo/por_acabar.py)
# Lo que ha cambiado en los dos sitios a la vez y a la persona le importa saberlo, y como se llama.
SE_DICE = {"AGENDA": "la cita", "TAREAS": "la tarea", "CONTACTOS": "el contacto", "PROYECTOS": "el proyecto", "REUNIONES": "la reunión"}
CALLA = ("tocado", "avisada", "sec", "visto", "cuando", "ultima")    # datos de LIV, no de la persona

# Lo que no es JSON: textos y comprobantes, cada uno en su archivo.
SUELTOS = {"reuniones": ("SALA", r"r\d+\.txt"), "comprobantes": ("PAGADO_PAPELES", r"[\w-]{1,80}\.\w{2,5}"), "cobros": ("COBROS_HOJAS", r"[\w-]{1,80}(\.\w{2,5})?")}


class Ocupado(Exception):
    """Ahora no: alguien lo esta tocando. A la vuelta siguiente."""


def marca(dato) -> str:
    return "" if dato is mezcla.NADA else hashlib.sha256(mezcla._marca(dato).encode("utf-8")).hexdigest()


def _lee(nombre: str):
    """Como esta aqui, o NADA si aun no existe."""
    ruta = getattr(lugar, nombre)
    dato = lugar.lee(ruta, mezcla.NADA)
    if lugar.danado(nombre) or lugar.sin_leer(ruta):
        raise Ocupado(nombre)
    if dato is mezcla.NADA:
        return dato
    if nombre in A_MITAD:
        lista, como = A_MITAD[nombre]
        if any(isinstance(x, dict) and x.get("como") in como for x in dato.get(lista) or []):
            raise Ocupado(nombre)
    return dato


@contextlib.contextmanager
def _cogido(nombre: str):
    """Con el cerrojo de quien lo lleva, sin esperar mucho: si esta trabajando con el, ya se volvera."""
    suyo = COMPARTE[nombre]
    if not suyo.acquire(timeout=2):
        raise Ocupado(nombre)
    try:
        if nombre in VARIOS:
            try:
                if por_acabar.de(""):
                    raise Ocupado(nombre)
            except Fallo:
                raise Ocupado(nombre) from None
        yield
    finally:
        suyo.release()


def dame(nombre: str):
    if nombre not in COMPARTE:
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    with _cogido(nombre):
        return _lee(nombre)


def _vale(nombre: str, dato) -> None:
    if not isinstance(dato, list if nombre in lugar.LISTAS else dict):
        raise Fallo("Eso no es lo que hay en ese archivo.", "GEMELA_RARO", 400)


def _pon(nombre: str, dato) -> None:
    lugar.guarda(getattr(lugar, nombre), dato)
    if nombre == "RUTINAS":
        rutinas.relee()


def pon(nombre: str, era: str, dato) -> str:
    """En el servidor: guardar lo que manda el PC, si aqui sigue como el lo vio. Si no, que lo mire otra vez."""
    if nombre not in COMPARTE:
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    _vale(nombre, dato)
    with _cogido(nombre):
        hay = _lee(nombre)
        if marca(hay) != era:
            raise Fallo("Ha cambiado mientras tanto.", "GEMELA_CAMBIO", 409)
        _pon(nombre, dato)
    return marca(dato)


def junta(nombre: str, antes, alli) -> tuple[object, list]:
    """En el PC: poner aqui lo de los dos. Da como queda y lo que los dos habian cambiado a cosas distintas.
    Que a un lado le falte el archivo entero no es que se haya borrado todo: es que aun no lo tiene."""
    choques: list = []
    with _cogido(nombre):
        aqui = _lee(nombre)
        if aqui is mezcla.NADA or alli is mezcla.NADA:
            queda = alli if aqui is mezcla.NADA else aqui
        else:
            queda = mezcla.junta(antes, aqui, alli, choques)
        if queda is not mezcla.NADA and not mezcla.igual(queda, aqui):
            _vale(nombre, queda)
            _pon(nombre, queda)
    return queda, choques


def cambia_por(nombre: str, dato) -> None:
    """En el PC, cuando la persona elige los datos del servidor: lo de aqui se va (queda en la copia)."""
    with _cogido(nombre):
        if dato is mezcla.NADA:
            dato = [] if nombre in lugar.LISTAS else {}
        _vale(nombre, dato)
        _pon(nombre, dato)


def en_palabras(nombre: str, queda, choques: list) -> list[str]:
    """Lo que se cambio a la vez en los dos sitios, para decirlo: de que, y que habia puesto el otro."""
    if nombre not in SE_DICE:
        return []
    lista = next((v for v in queda.values() if isinstance(v, list)), [])
    sale = []
    for c in choques:
        if len(c["donde"]) < 3 or c["donde"][-1] in CALLA:
            continue
        suyo = next((x for x in lista if isinstance(x, dict) and x.get("id") == c["donde"][1]), {})
        como = next((str(suyo[k]) for k in ("titulo", "texto", "nombre") if suyo.get(k)), "")
        if como and como not in sale:
            sale.append(como)
    return [f"{SE_DICE[nombre]} «{x[:80]}»" for x in sale]


# ───── Los archivos sueltos ───────────────────────────────────────────────

def _suelto(cual: str) -> Path:
    clase, _, nombre = str(cual or "").partition("/")
    if clase not in SUELTOS or not re.fullmatch(SUELTOS[clase][1], nombre):
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    return getattr(lugar, SUELTOS[clase][0]) / nombre


_HUELLAS: dict[Path, tuple] = {}


def _huella(ruta: Path) -> str:
    e = ruta.stat()
    sabida = _HUELLAS.get(ruta)
    if sabida is None or sabida[:2] != (e.st_mtime_ns, e.st_size):
        sabida = _HUELLAS[ruta] = (e.st_mtime_ns, e.st_size, hashlib.sha256(ruta.read_bytes()).hexdigest())
    return sabida[2]


def sueltos() -> dict[str, str]:
    """Los que hay aqui, con la huella de cada uno."""
    sale = {}
    for clase, (donde, forma) in SUELTOS.items():
        carpeta = getattr(lugar, donde)
        try:
            hay = [r for r in carpeta.iterdir() if r.is_file() and not r.is_symlink() and re.fullmatch(forma, r.name)] if carpeta.is_dir() else []
        except OSError as exc:
            raise Ocupado(clase) from exc
        for r in hay:
            try:
                if r.stat().st_size <= PESA:
                    sale[f"{clase}/{r.name}"] = _huella(r)
            except OSError:
                raise Ocupado(clase) from None          # si no se sabe si esta, no se da por borrado
    return sale


def lee_suelto(cual: str) -> str:
    try:
        return base64.b64encode(_suelto(cual).read_bytes()).decode("ascii")
    except OSError as exc:
        raise Fallo("Ese archivo ya no está.", "GEMELA_NADA", 404) from exc


def pon_suelto(cual: str, era: str, datos: str | None) -> None:
    """Guardarlo, o quitarlo si no trae nada. Solo si aqui sigue como el otro lo vio."""
    ruta = _suelto(cual)
    if (_huella(ruta) if ruta.is_file() else "") != era:
        raise Fallo("Ha cambiado mientras tanto.", "GEMELA_CAMBIO", 409)
    if datos is None:
        ruta.unlink(missing_ok=True)
        return
    try:
        crudo = base64.b64decode(datos, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise Fallo("Ese archivo no viene entero.", "GEMELA_RARO", 400) from None
    if len(crudo) > PESA:
        raise Fallo("Ese archivo es demasiado grande.", "GRANDE", 413)
    lugar.pon(ruta, crudo)


# ───── Lo que ve el otro de un vistazo ────────────────────────────────────

def estado() -> dict:
    """La huella de cada cosa. `None`, que ahora no se puede coger."""
    datos = {}
    for nombre in COMPARTE:
        try:
            datos[nombre] = marca(dame(nombre))
        except Ocupado:
            datos[nombre] = None
    try:
        son = sueltos()
    except Ocupado:
        son = None
    return {"formato": FORMATO, "datos": datos, "sueltos": son, **cuenta()}


def cuenta() -> dict:
    """Lo que cada uno le cuenta al otro de si mismo: lo que lleva gastado, y lo que tiene a medias en Monday o en el correo."""
    try:
        dudas = [{"recursos": list(almacen.recursos(f.op)), "dice": palabras.nombre(f)[:160]} for f in almacen.abiertas() if sitios.de(f.op.destino).remoto]
    except Fallo:
        dudas = None                               # el historial no se deja leer: que el otro se quede con lo que sabia
    return {"gasto": {k: nube.gasto_de_aqui().get(k) for k in ("mes", "usd")}, "dudas": dudas}


def oye_cuenta(dicho: dict) -> None:
    _gasto_del_otro(dicho.get("gasto"))
    dudas, ruta = dicho.get("dudas"), lugar.GEMELA / "dudas-del-otro.json"
    if isinstance(dudas, list):
        nuevas = {"dudas": [{"recursos": [str(r) for r in d["recursos"]], "dice": str(d.get("dice") or "")} for d in dudas if isinstance(d, dict) and isinstance(d.get("recursos"), list)][:200]}
        if lugar.lee(ruta, {}) != nuevas:
            lugar.guarda(ruta, nuevas)


def dudas_del_otro() -> list[dict]:
    got = lugar.lee(lugar.GEMELA / "dudas-del-otro.json", {})
    return [d for d in got.get("dudas") or [] if isinstance(d, dict) and d.get("recursos")] if isinstance(got, dict) else []


def vacio() -> bool:
    """Si aqui todavia no hay nada de la persona: el primer PC que se enlaza lo llena."""
    for nombre in ("AGENDA", "TAREAS", "CONTACTOS", "PROYECTOS", "REUNIONES", "MEMORIA"):
        dato = lugar.lee(getattr(lugar, nombre), None)
        if lugar.danado(nombre) or isinstance(dato, list) and dato or isinstance(dato, dict) and any(isinstance(v, list) and v for v in dato.values()):
            return False
    return True


def _gasto_del_otro(g) -> None:
    if isinstance(g, dict) and isinstance(g.get("mes"), str) and isinstance(g.get("usd"), (int, float)):
        ruta = lugar.GEMELA / "gasto-del-otro.json"
        if lugar.lee(ruta, {}) != {"mes": g["mes"], "usd": g["usd"]}:
            lugar.guarda(ruta, {"mes": g["mes"], "usd": g["usd"]})


# ───── Quien hace el trabajo de fondo ─────────────────────────────────────

_PC = {"vez": 0.0}               # en el servidor: la ultima vez que llamo el PC
_MIO = {"si": False, "vez": 0.0}  # en el PC: si comparte con un servidor, y la ultima vez que contesto
_OJO = threading.Lock()


def enlazado(si: bool) -> None:
    with _OJO:
        _MIO.update(si=si, vez=time.monotonic() if si else 0.0)


def contacto() -> None:
    with _OJO:
        _MIO["vez"] = time.monotonic()


def me_toca() -> bool:
    """Si las rutinas, los encargos de Monday y los pagos del correo los hace esta LIV. En el servidor, cuando el PC no esta. En el PC,
    siempre, salvo que este enlazado y haga rato que no llega al servidor: entonces ya los esta haciendo el, y dos veces no se hace nada."""
    if lugar.nube():
        return not lo_lleva_el_pc()
    with _OJO:
        return not _MIO["si"] or time.monotonic() - _MIO["vez"] < CALLADO


def pc_vivo(si: bool = True) -> None:
    """El PC acaba de llamar, o avisa de que se cierra."""
    with _OJO:
        _PC["vez"] = time.monotonic() if si else 0.0


def lo_lleva_el_pc() -> bool:
    """Las rutinas, lo que llega de Monday y los pagos del correo los hace uno solo: el PC si esta encendido, y si no el servidor."""
    with _OJO:
        return bool(_PC["vez"]) and time.monotonic() - _PC["vez"] < VIVO
