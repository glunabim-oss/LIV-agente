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

from . import (agenda, almacen, aprendido, avisos, cobros, contactos, correo, empresas, en_palabras as palabras, entregado, iniciativa, lote, lugar, membrete, memoria, mezcla, monday, monday_agentes, nube, pagado, para_pc, pedidos, por_acabar,
               proyectos, registro, reunion, rutinas, sitios, tareas, vinculos)
from .errores import Fallo

FORMATO = 1                      # si cambia lo que hay dentro de estos archivos, sube: dos LIV con otro formato no se mezclan
VIVO = 90                        # segundos sin noticias del PC para darlo por apagado
CALLADO = 45                     # segundos sin llegar al servidor para que el PC suelte lo de fondo: bastantes menos, para que no coincidan
PESA = 11 * 1024 * 1024          # lo mas que pesa un archivo suelto que se comparte: en base64 cabe en lo que acepta la puerta

# Cada archivo y el cerrojo de quien lo lleva: nadie lee, cambia y guarda mientras se pone lo del otro.
COMPARTE = {"AGENDA": agenda.CERROJO, "TAREAS": tareas.CERROJO, "CONTACTOS": contactos.CERROJO, "PROYECTOS": proyectos.CERROJO, "VINCULOS": vinculos.CERROJO,
            "REUNIONES": reunion.CERROJO, "ACUERDOS": reunion.CERROJO, "ENTREGADO": entregado.CERROJO, "PAGADO": pagado.CERROJO, "COBROS": cobros._CERROJO,
            "PEDIDOS": pedidos._CERROJO, "MEMORIA": memoria.CERROJO, "APRENDIDO": aprendido.CERROJO, "AVISOS": avisos.CERROJO, "RUTINAS": rutinas.CERROJO, "INICIATIVA": iniciativa.CERROJO,
            "MONDAY": monday._CERROJO, "MONDAY_AGENTES": monday_agentes._CERROJO, "MONDAY_GUIA": lugar._ESCRIBE, "PARA_PC": para_pc.CERROJO,
            "FIRMAS": correo.CERROJO_FIRMA, "EMPRESAS": empresas.CERROJO, "MEMBRETES": membrete.CERROJO}
JUNTOS, marca = lote.JUNTOS, lote.marca            # los que hablan unos de otros: llegan juntos o no llegan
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


class Danado(Ocupado):
    """Este no se puede compartir hasta que la persona elija que hacer con el. Los demas, si."""


def _lee(nombre: str):
    """Como esta aqui, o NADA si aun no existe."""
    ruta = getattr(lugar, nombre)
    dato = lugar.lee(ruta, mezcla.NADA)
    if lugar.danado(nombre):
        raise Danado(nombre)
    if lugar.sin_leer(ruta):
        raise Ocupado(nombre)
    if dato is mezcla.NADA:
        return dato
    if nombre in A_MITAD:
        lista, como = A_MITAD[nombre]
        if any(isinstance(x, dict) and x.get("como") in como for x in dato.get(lista) or []):
            raise Ocupado(nombre)
    return dato


@contextlib.contextmanager
def _cogido(nombre: str, espera: float = 2):
    """Con el cerrojo de quien lo lleva, sin esperar mucho: si esta trabajando con el, ya se volvera."""
    suyo = COMPARTE[nombre]
    if not suyo.acquire(timeout=espera):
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


def dame(nombre: str, pc: str | None = None):
    """Uno. `pc`: quien lo pide, si no es para aqui."""
    if nombre not in COMPARTE:
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    with _para(pc) if nombre in JUNTOS and pc is not None else contextlib.nullcontext(), _cogido(nombre):
        return _lee(nombre)


# ───── Los que van juntos ─────────────────────────────────────────────────
#
# Como se ponen varios de una vez y que pasa si se corta, en nucleo/lote.py. Aqui, quien los coge: primero el cerrojo de los lotes,
# para que solo haya uno en marcha, y luego el de cada archivo.

@contextlib.contextmanager
def _a_solas():
    if not lote.CERROJO.acquire(timeout=3):
        raise Ocupado("juntos")
    try:
        yield
    finally:
        lote.CERROJO.release()


@contextlib.contextmanager
def _cogidos(nombres):
    """Todos a la vez, o ninguno. Con esperas cortas: quien tenga uno y espere otro no se queda parado por esto."""
    with contextlib.ExitStack() as pila:
        for nombre in COMPARTE:                    # siempre en el mismo orden
            if nombre in nombres:
                pila.enter_context(_cogido(nombre, 0.5))
        yield


def acaba() -> None:
    """Lo que se quedo a medio poner, si se corto."""
    with _a_solas():
        if not lote.falta() and not lugar.JUNTANDO.exists():
            return
        with _cogidos(lote.cuales() or JUNTOS):
            try:
                lote.recoge()
                como = lote.acaba()
            except (lote.Ciego, OSError):          # el disco no deja: ahora no, y lo demas sigue
                raise Ocupado("juntos") from None
        if como:
            registro.apunta({"juntos": como})      # que fue de cada uno: nombres de archivo, nunca lo que dicen


def recoge() -> None:
    """Al abrir, antes de que nadie lea: lo que se corto a medio llegar se lee ya entero, y si se puede, se acaba."""
    with contextlib.suppress(lote.Ciego):
        lote.recoge()
    repasa()


def repasa() -> None:
    """Con el pulso: si quedo algo, otra vez."""
    if lote.falta():
        with contextlib.suppress(Ocupado, OSError):
            acaba()


def dame_juntos() -> dict:
    """Como estan todos en un mismo momento. El dañado no viene; si otro esta ocupado, no viene ninguno."""
    with _a_solas():
        acaba()
        with _cogidos(JUNTOS):
            return _leidos()


def _leidos() -> dict:
    sale = {}
    for nombre in JUNTOS:
        with contextlib.suppress(Danado):
            sale[nombre] = _lee(nombre)
    return sale


@contextlib.contextmanager
def _para(pc: str):
    """La puerta de los PC a lo de JUNTOS, de uno en uno o varios: se acaba lo que quedo a medias, y si un apunte se daño, solo pasa el que
    lo mandaba (nucleo/lote.py)."""
    with _a_solas():
        acaba()
        if not lote.deja(pc):
            raise Ocupado("a reparar")
        yield


def dame_varios(cuales, eran, pc: str = "") -> dict:
    """En el servidor: esos, si todos siguen como el PC los vio en el mismo vistazo."""
    if not isinstance(cuales, list) or not isinstance(eran, dict) or not set(map(str, cuales)) <= set(JUNTOS):
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    with _para(pc):
        hay = dame_juntos()
    if {k: marca(v) for k, v in hay.items()} != eran:
        raise Fallo("Ha cambiado mientras tanto.", "GEMELA_CAMBIO", 409)
    return {k: {"hay": hay[k] is not mezcla.NADA, "dato": None if hay[k] is mezcla.NADA else hay[k]} for k in cuales}


def pon_varios(van, pc: str = "") -> None:
    """En el servidor: guardar lo que manda el PC, todo o nada. Si vuelve, esta escrito. Ninguno: que ya estan igual."""
    if not isinstance(van, list) or not all(isinstance(c, dict) and c.get("cual") in JUNTOS and isinstance(c.get("era"), str) for c in van) or len({c["cual"] for c in van}) != len(van):
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    for c in van:
        _vale(c["cual"], c.get("dato"))
    with _para(pc):
        with _cogidos({c["cual"] for c in van}):
            if any(marca(_lee(c["cual"])) != c["era"] for c in van):
                raise Fallo("Ha cambiado mientras tanto.", "GEMELA_CAMBIO", 409)
            lote.pon([{k: c[k] for k in ("cual", "era", "dato")} for c in van], pc)
        if lote.falta():
            raise Ocupado("sin escribir")          # se acabara, pero el PC no puede apuntar aun que estan de acuerdo
        lote.reparado()


def junta_varios(aqui: dict, antes: dict, alli: dict) -> tuple[dict, dict]:
    """En el PC: poner aqui lo de los dos en los que hayan cambiado, de una vez. `aqui`, como estaban al empezar la vuelta: si alguno ha
    cambiado desde entonces, a la siguiente."""
    with _a_solas(), _cogidos(JUNTOS):
        if lote.falta() or {k: marca(v) for k, v in _leidos().items()} != {k: marca(v) for k, v in aqui.items()}:
            raise Ocupado("juntos")
        quedan, choques, van = {}, {}, []
        for nombre, suyo in alli.items():
            choques[nombre] = []
            quedan[nombre] = queda = _de_los_dos(antes[nombre], aqui[nombre], suyo, choques[nombre])
            if queda is not mezcla.NADA and not mezcla.igual(queda, aqui[nombre]):
                _vale(nombre, queda)
                van.append({"cual": nombre, "era": marca(aqui[nombre]), "dato": queda})
        lote.pon(van)
        if lote.falta():
            raise Ocupado("sin escribir")
    return quedan, choques


def _de_los_dos(antes, aqui, alli, choques: list):
    """Que a un lado le falte el archivo entero no es que se haya borrado todo: es que aun no lo tiene."""
    if aqui is mezcla.NADA or alli is mezcla.NADA:
        return alli if aqui is mezcla.NADA else aqui
    return mezcla.junta(antes, aqui, alli, choques)


def _vale(nombre: str, dato) -> None:
    if not isinstance(dato, list if nombre in lugar.LISTAS else dict):
        raise Fallo("Eso no es lo que hay en ese archivo.", "GEMELA_RARO", 400)


def _pon(nombre: str, dato) -> None:
    lugar.guarda(getattr(lugar, nombre), dato)
    if nombre == "RUTINAS":
        rutinas.relee()


def pon(nombre: str, era: str, dato, pc: str = "") -> str:
    """En el servidor: guardar lo que manda el PC, si aqui sigue como el lo vio. Si no, que lo mire otra vez."""
    if nombre not in COMPARTE:
        raise Fallo("Eso no se comparte.", "GEMELA_NO", 403)
    _vale(nombre, dato)
    with _para(pc) if nombre in JUNTOS else contextlib.nullcontext(), _cogido(nombre):
        hay = _lee(nombre)
        if marca(hay) != era:
            raise Fallo("Ha cambiado mientras tanto.", "GEMELA_CAMBIO", 409)
        _pon(nombre, dato)
    return marca(dato)


def junta(nombre: str, antes, alli) -> tuple[object, list]:
    """En el PC: poner aqui lo de los dos. Da como queda y lo que los dos habian cambiado a cosas distintas."""
    choques: list = []
    with _cogido(nombre):
        aqui = _lee(nombre)
        queda = _de_los_dos(antes, aqui, alli, choques)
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


def sueltos() -> tuple[dict[str, str], list[str]]:
    """Los que hay aqui, con la huella de cada uno; y los que tambien estan, pero pesan demasiado para compartirse. Esos no son borrados."""
    sale, grandes = {}, []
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
                else:
                    grandes.append(f"{clase}/{r.name}")
            except OSError:
                raise Ocupado(clase) from None          # si no se sabe si esta, no se da por borrado
    return sale, sorted(grandes)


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

def estado(para: str = "") -> dict:
    """La huella de cada cosa, para ese PC. `None`, que ahora no se puede coger. Los que van juntos se miran en un mismo momento."""
    datos = dict.fromkeys(COMPARTE)
    with contextlib.suppress(Ocupado):
        with _para(para):
            hay = dame_juntos()
        datos.update({k: marca(v) for k, v in hay.items()})
    for nombre in COMPARTE:
        if nombre not in JUNTOS:
            with contextlib.suppress(Ocupado):
                datos[nombre] = marca(dame(nombre))
    try:
        son, grandes = sueltos()
    except Ocupado:
        son, grandes = None, []
    return {"formato": FORMATO, "datos": datos, "juntos": True, "repara": lote.a_reparar() is not None, "sueltos": son, "grandes": grandes, **_con_los_demas(cuenta(), para)}


def cuenta() -> dict:
    """Lo que cada uno le cuenta al otro de si mismo: lo que lleva gastado, y lo que tiene a medias en Monday o en el correo."""
    try:
        dudas = [{"recursos": list(almacen.recursos(f.op)), "dice": palabras.nombre(f)[:160]} for f in almacen.abiertas() if sitios.de(f.op.destino).remoto]
    except Fallo:
        dudas = None                               # el historial no se deja leer: que el otro se quede con lo que sabia
    return {"gasto": {k: nube.gasto_de_aqui().get(k) for k in ("mes", "usd")}, "dudas": dudas}


# Cada uno por su lado: con dos PC, lo que cuenta uno no borra lo que habia contado el otro. En un PC, el otro es el servidor, que ya
# trae sumado lo de los demas.
_CUENTAS = threading.RLock()


def _dichas() -> dict[str, dict]:
    got = lugar.lee(lugar.GEMELA / "los-otros.json", {})
    return {str(k): v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def _cambia_dichas(como) -> None:
    with _CUENTAS:
        antes = _dichas()
        if lugar.sin_leer(lugar.GEMELA / "los-otros.json"):
            return
        ahora = como(dict(antes))
        if ahora != antes:
            lugar.guarda(lugar.GEMELA / "los-otros.json", ahora)
        suma = _suma(ahora.values())
        if lugar.lee(lugar.GEMELA / "gasto-del-otro.json", {}) != suma:      # el total, que es lo que mira `nube.gasto`
            lugar.guarda(lugar.GEMELA / "gasto-del-otro.json", suma)


def _suma(dichas) -> dict:
    gastos = [d["gasto"] for d in dichas if d.get("gasto")]
    mes = max((g["mes"] for g in gastos), default="")
    return {"mes": mes, "usd": round(sum(g["usd"] for g in gastos if g["mes"] == mes), 6)}


def oye_cuenta(dicho: dict, de: str = "servidor") -> None:
    g, dudas = dicho.get("gasto"), dicho.get("dudas")
    trae = {}
    if isinstance(g, dict) and isinstance(g.get("mes"), str) and isinstance(g.get("usd"), (int, float)):
        trae["gasto"] = {"mes": g["mes"], "usd": g["usd"]}
    if isinstance(dudas, list):
        trae["dudas"] = [{"recursos": [str(r) for r in d["recursos"]], "dice": str(d.get("dice") or "")} for d in dudas if isinstance(d, dict) and isinstance(d.get("recursos"), list)][:200]
    if trae:
        _cambia_dichas(lambda todas: {**todas, de: {**todas.get(de, {}), **trae}})


A_MEDIAS = ("El PC que has quitado tenía un cambio a medio guardar aquí, y ya no lo puede terminar. Sigo con lo que hay: repasa tus proyectos, tareas y "
            "contactos, por si alguno se ha quedado con un dato viejo.")


def olvida(de: str) -> str:
    """Ese aparato ya no comparte: lo que tuviera a medias lo aclara el, y aqui no se queda bloqueando nada. Si vuelve, vuelve a contarlo.
    Si era quien podia reparar un cambio, lo que hay que decirle a la persona."""
    _cambia_dichas(lambda todas: {k: v for k, v in todas.items() if k != de})
    pc_vivo(de, False)
    with _a_solas():
        if not de or lote.a_reparar() != de:
            return ""
        lote.reparado()
    return A_MEDIAS


def dudas_del_otro() -> list[dict]:
    return [d for suyo in _dichas().values() for d in suyo.get("dudas") or [] if isinstance(d, dict) and d.get("recursos")]


def _con_los_demas(suyo: dict, para: str) -> dict:
    """En el servidor: a cada PC se le cuenta tambien lo de los otros."""
    otros = [v for k, v in _dichas().items() if k != para]
    dudas = suyo["dudas"]
    return {**suyo, "gasto": _suma([suyo, *otros]) if suyo["gasto"].get("mes") else suyo["gasto"],
            "dudas": None if dudas is None else dudas + [d for o in otros for d in o.get("dudas") or []]}


def vacio() -> bool:
    """Si aqui todavia no hay nada de la persona: el primer PC que se enlaza lo llena."""
    for nombre in ("AGENDA", "TAREAS", "CONTACTOS", "PROYECTOS", "REUNIONES", "MEMORIA"):
        dato = lugar.lee(getattr(lugar, nombre), None)
        if lugar.danado(nombre) or isinstance(dato, list) and dato or isinstance(dato, dict) and any(isinstance(v, list) and v for v in dato.values()):
            return False
    return True


# ───── Quien hace el trabajo de fondo ─────────────────────────────────────

# Uno solo, y por su nombre. Lo reparte el servidor: se lo da al primer PC que llama, y es suyo mientras siga llamando. A otro PC solo se
# lo da si ese se despide o lleva `VIVO` segundos callado; y ese, por su parte, lo deja a los `CALLADO` sin llegar al servidor, que son la mitad.
# Queda apuntado para que al reiniciarse el servidor no crea que no hay nadie. Asi no coinciden dos; no es un registro de cada vez que se
# hace algo: si un PC se apaga justo tras hacer una rutina y antes de contarlo, el siguiente puede repetirla.
_PC: dict = {"de": "", "vivos": {}}               # en el servidor: de quien es, y la ultima vez que llamo cada PC
_MIO = {"si": False, "vez": 0.0, "toca": False}   # en el PC: si comparte con un servidor, la ultima vez que contesto y si dijo que le toca
_OJO = threading.Lock()


def _turno() -> Path:
    return lugar.GEMELA / "turno.json"


def recupera_turno() -> None:
    """Al arrancar el servidor: el que lo llevaba lo sigue llevando hasta que se vea que no esta."""
    got = lugar.lee(_turno(), {})
    de = str(got.get("de") or "") if isinstance(got, dict) else ""
    with _OJO:
        _PC.update(de=de, vivos={de: time.monotonic()} if de else {})


def enlazado(si: bool) -> None:
    with _OJO:
        _MIO.update(si=si, vez=time.monotonic() if si else 0.0, toca=False)


def contacto(toca: bool) -> None:
    with _OJO:
        _MIO.update(vez=time.monotonic(), toca=toca)


def me_toca() -> bool:
    """Si las rutinas, los encargos de Monday y los pagos del correo los hace esta LIV. En el servidor, cuando no hay ningun PC. En un PC,
    siempre, salvo que este enlazado: entonces, si el servidor se lo ha dado y hace poco que lo ha dicho."""
    if lugar.nube():
        return not lo_lleva_el_pc()
    with _OJO:
        return not _MIO["si"] or _MIO["toca"] and time.monotonic() - _MIO["vez"] < CALLADO


def pc_vivo(cual: str, si: bool = True) -> bool:
    """Ese PC acaba de llamar, o avisa de que se cierra. True si lo de fondo le toca a el."""
    with _OJO:
        antes, ahora = _PC["de"], time.monotonic()
        if si:
            _PC["vivos"][cual] = ahora
        else:
            _PC["vivos"].pop(cual, None)
        _PC["vivos"] = {k: v for k, v in _PC["vivos"].items() if ahora - v < VIVO}
        de = antes if antes in _PC["vivos"] else cual if si else ""
        if de != antes:
            try:
                lugar.guarda(_turno(), {"de": de})
            except OSError:
                return False                       # sin apuntarlo no se da: tras un reinicio podria darse a otro
            _PC["de"] = de
        return si and de == cual


def lo_lleva_el_pc() -> bool:
    """Si hay algun PC encendido con LIV abierta."""
    with _OJO:
        return any(time.monotonic() - v < VIVO for v in _PC["vivos"].values())
