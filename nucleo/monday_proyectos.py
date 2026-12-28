"""Los proyectos que la persona lleva en Monday, para su cuaderno. Solo mira.

En Monday un proyecto suele ser una fila en un tablero que los junta todos y, a veces, un tablero propio con sus
tareas. De ahi sale todo: el tablero que los junta se reconoce por el nombre o lo elige la persona; el propio, porque
lleva su codigo o su nombre. Si el tablero que los junta no dice el cliente, se busca por el codigo en otro que si.

Lo escriben otras personas: es dato ajeno. Correos y telefonos no se guardan.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
from urllib.parse import urlsplit

from . import lugar, monday, monday_api, monday_tablero, pc
from .errores import Fallo

PAGINA, PAGINAS = 200, 3         # filas del tablero que los junta
CON_TAREAS = 30                  # proyectos en marcha de los que se mira su propio tablero
DE_UNA = 5                       # tableros por consulta
TAREAS = 40                      # tareas abiertas que se guardan de cada uno
ETAPAS = 14                     # etapas (grupos de su tablero)
DATOS = 14                       # y otras columnas que se apuntan
VIEJO, VIEJO_GRATIS = 3600, 6 * 3600
SOLO = 6 * 3600                  # con la ventana en otra cosa, cada cuanto se vuelve a mirar
DE_PROYECTOS = re.compile(r"\b(proyectos?|projects?|obras?)\b", re.I)
JUNTA = re.compile(r"\b(master|maestro|general|todos|control|listado|cartera|portafolio|portfolio)\b", re.I)
NO_ES = re.compile(r"plantilla|template|registro|dashboard|pagos?\b|liquidaci|terminad|congelad|archivad|perdid", re.I)
CLIENTE = re.compile(r"^(cliente|empresa|mandante|client|customer)\b", re.I)
CODIGO = re.compile(r"\bid\b.*\bproy|\bproy\w*\W+id\b|^id$|c[oó]digo|expediente|n[°º.]*\s*(de\s+)?proyecto", re.I)
CONTACTO = re.compile(r"mail|correo|tel[eé]fono|\bfono|celular|m[oó]vil|phone|whatsapp", re.I)
CERRADO = re.compile(r"terminad|finalizad|cerrad|entregad|complet", re.I)
CALLA = ("name", "subtasks", "button", "item_assignees", "email", "phone", "file", "last_updated", "creation_log", "item_id", "checkbox", "vote")
NO_CLIENTE = CALLA + ("status", "numbers", "date", "timeline", "people", "formula", "link")
_CERROJO = threading.RLock()
_VA: dict = {}
_VIEJO = [False]                 # LIV acaba de cambiar algo alli
_MIRADO = [0.0]


def _todo() -> dict:
    got = lugar.lee(lugar.MONDAY_PROYECTOS, {})
    return got if isinstance(got, dict) else {}


def _guarda(**cambios) -> None:
    with _CERROJO:
        lugar.guarda(lugar.MONDAY_PROYECTOS, {**_todo(), **cambios})


def lista() -> list[dict]:
    got = _todo().get("proyectos")
    return [p for p in got if isinstance(p, dict) and p.get("id") and p.get("nombre")] if isinstance(got, list) else []


# ───── Que tablero ───────────────────────────────────────────────────────

def _candidatos() -> list[tuple[int, dict]]:
    hay = [(2 if JUNTA.search(t["nombre"]) else 1, t) for t in monday._tableros() if DE_PROYECTOS.search(t["nombre"]) and not NO_ES.search(t["nombre"])]
    return sorted(hay, key=lambda x: (-x[0], -x[1]["cuantas"]))


def _tablero() -> dict | None:
    """El que eligio la persona; si no ha elegido, uno que no deje dudas."""
    guardado = _todo()
    if guardado.get("no"):
        return None
    if guardado.get("tablero"):
        return next((t for t in monday._tableros() if t["id"] == guardado["tablero"]), None)
    hay = _candidatos()
    claros = [t for n, t in hay if n == 2]
    return claros[0] if len(claros) == 1 else None


def elige(cual) -> None:
    """La persona dice que tablero junta sus proyectos; vacio, ninguno."""
    if not str(cual or "").strip():
        _guarda(no=True, tablero="", proyectos=[], mal="", visto=0)
        return
    t = next((t for t in monday._tableros() if t["id"] == str(cual)), None)
    if t is None:
        raise Fallo("Ese tablero ya no está en el mapa de tu Monday.", "MONDAY_NO_HAY", 404)
    otro = t["id"] != _todo().get("tablero")
    _guarda(no=False, tablero=t["id"], mal="", **({"visto": 0} if otro else {}))
    empieza()


# ───── Leerlos ────────────────────────────────────────────────────────────

def _columna(t: dict, nombre, fuera: tuple) -> dict | None:
    suyas = [c for c in t["columnas"] if nombre.search(c["titulo"]) and c["tipo"] not in fuera]
    return next((c for c in suyas if c["tipo"] == "board_relation"), suyas[0] if suyas else None)


def _filas(ids: list[str], cuantas: int) -> dict[str, tuple[list[dict], str, dict]]:
    """{tablero: (filas, por donde seguir, sus grupos)}."""
    got = monday_api.pide("tablero", monday_tablero._tuya(), t=ids, n=cuantas, q=None).get("boards")
    out = {}
    for b in monday_tablero._lista(got):
        if isinstance(b.get("items_page"), dict):
            grupos = {str(g.get("id")): monday._linea(g.get("title"), 60) for g in monday_tablero._lista(b.get("groups"))}
            out[str(b.get("id"))] = (*monday_tablero._pagina(b), grupos)
    return out


def _enteras(t: dict) -> tuple[list[dict], dict]:
    hay = _filas([t["id"]], PAGINA).get(t["id"])
    if hay is None:                                # sin esto, un fallo de Monday pareceria un tablero vacio
        raise Fallo("Monday no me ha dado las filas de ese tablero.", "MONDAY_TABLERO", 502)
    filas, sigue, grupos = hay
    for _ in range(PAGINAS - 1):
        if not sigue:
            break
        mas = monday_api.pide("sigue_tablero", monday_tablero._tuya(), c=sigue, n=PAGINA).get("next_items_page")
        if not isinstance(mas, dict):
            raise Fallo("Monday ha dejado la lista a medias.", "MONDAY_TABLERO", 502)
        otras, sigue = monday_tablero._pagina({"items_page": mas})
        filas = filas + otras
    return filas, grupos


def _texto(fila: dict, columna) -> str:
    c = fila["celdas"].get(columna["id"] if isinstance(columna, dict) else columna or "")
    return monday._linea(c["t"], 200) if c else ""


def _clientes(t: dict) -> dict:
    """{codigo o nombre, en plano: cliente}, de otro tablero que lleve los dos."""
    otros = []
    for o in monday._tableros():
        cliente, codigo = _columna(o, CLIENTE, NO_CLIENTE), _columna(o, CODIGO, CALLA)
        if o["id"] != t["id"] and cliente and codigo and not re.search(r"plantilla|template", o["nombre"], re.I):
            otros.append((cliente["tipo"] != "board_relation", -o["cuantas"], o, cliente, codigo))
    out: dict = {}
    for _, _, o, cliente, codigo in sorted(otros, key=lambda x: x[:2])[:2]:
        try:
            filas, _ = _enteras(o)
        except Fallo as fallo:
            if monday._grave(fallo):
                raise
            continue
        for f in filas:
            quien = _texto(f, cliente)
            for clave in (_texto(f, codigo), f["nombre"]):
                if quien and clave:
                    out.setdefault(pc.plano(clave), quien)
    return out


def _palabras(texto) -> list[str]:
    return re.findall(r"[a-z0-9ñ]+", pc.plano(str(texto or "")))


def _dentro(aguja: list[str], pajar: list[str]) -> bool:
    return bool(aguja) and any(pajar[i:i + len(aguja)] == aguja for i in range(len(pajar) - len(aguja) + 1))


def _propio(p: dict, tableros: list[tuple[dict, list[str]]]) -> dict | None:
    """Su tablero: el que lleva su codigo, o su nombre entero. Si encajan varios, ninguno."""
    for clave, letras in ((p["codigo"], 3), (p["nombre"], 6)):
        suyas = _palabras(clave)
        if len("".join(suyas)) < letras:           # «7» o «Sur» estan en cualquier nombre
            continue
        hay = [t for t, palabras in tableros if _dentro(suyas, palabras)]
        if len(hay) == 1:
            return hay[0]
    return None


def _tareas(t: dict, filas: list[dict], grupos: dict) -> dict:
    """Con las mismas cuentas que el panel de Monday. Las etapas son los grupos de su tablero, en su orden."""
    def cuenta(suyas):
        como_alli = [{"id": f["id"], "name": f["nombre"], "url": f["url"], "column_values": {k: c["t"] for k, c in f["celdas"].items()}} for f in suyas]
        return monday._cuenta(t, como_alli, dt.date.today(), time.time())
    parte, etapas = cuenta(filas), []
    if parte["fila"]["mide"]:
        for g, nombre in grupos.items():
            suyas = [f for f in filas if f["grupo"] == g]
            if suyas and nombre:
                etapas.append({"n": nombre, "total": len(suyas), "hechas": cuenta(suyas)["fila"]["hechas"]})
    return {"id": t["id"], "total": parte["fila"]["total"], "hechas": parte["fila"]["hechas"], "mide": parte["fila"]["mide"],
            "etapas": etapas[:ETAPAS] if len(etapas) > 1 else [],
            "tareas": [{k: a[k] for k in ("id", "nombre", "estado", "quien", "dia")} for a in parte["tareas"][:TAREAS]]}


def trae() -> list[dict]:
    """Leerlos de Monday y guardarlos. Si algo falla, se queda lo que habia."""
    t = _tablero()
    if t is None:
        raise Fallo("Falta elegir en qué tablero están tus proyectos.", "MONDAY_PROYECTOS_CUAL", 409)
    _VIEJO[0] = False
    filas, grupos = _enteras(t)
    papel, cliente, codigo = t["papel"], _columna(t, CLIENTE, NO_CLIENTE), _columna(t, CODIGO, CALLA)
    estados = next((c.get("estados") or [] for c in t["columnas"] if c["id"] == papel["estado"]), [])
    fin = {pc.plano(e["n"]) for e in estados if e["hecho"]}
    usadas = {papel["estado"], papel["fecha"], *(c["id"] for c in (cliente, codigo) if c)}
    otras = [c for c in t["columnas"] if c["id"] not in usadas and c["tipo"] not in CALLA and not CONTACTO.search(c["titulo"])]
    de_otro = {} if cliente else _clientes(t)
    salen = []
    for f in filas:
        cod, estado, grupo, dia = _texto(f, codigo), _texto(f, papel["estado"]), grupos.get(f["grupo"], ""), monday._dia(_texto(f, papel["fecha"]))
        datos = [[c["titulo"], _texto(f, c)] for c in otras]
        salen.append({
            "id": f["id"], "nombre": monday._linea(f["nombre"], 120), "url": f["url"], "codigo": cod, "estado": estado, "grupo": grupo,
            "cliente": _texto(f, cliente) if cliente else de_otro.get(pc.plano(cod)) or de_otro.get(pc.plano(f["nombre"])) or "",
            "hecho": pc.plano(estado) in fin or bool(CERRADO.search(grupo)), "dia": dia.isoformat() if dia else "",
            "datos": [d for d in datos if d[1] and not re.search(r"\S@\S", d[1])][:DATOS], "suyo": None})
    # El tablero de cada proyecto en marcha, varios por consulta.
    tableros = [(o, _palabras(o["nombre"])) for o in monday._tableros() if o["id"] != t["id"] and not re.search(r"plantilla|template", o["nombre"], re.I)]
    suyos = [(p, o) for p in salen if not p["hecho"] and (o := _propio(p, tableros))][:CON_TAREAS]
    antes = {p["id"]: p.get("suyo") for p in lista()}
    for i in range(0, len(suyos), DE_UNA):
        tanda = suyos[i:i + DE_UNA]
        try:
            hay = _filas([o["id"] for _, o in tanda], PAGINA)
        except Fallo as fallo:
            if monday._grave(fallo):
                raise
            hay = {}
        for p, o in tanda:
            p["suyo"] = {"nombre": o["nombre"], "url": o["url"], **_tareas(o, hay[o["id"]][0], hay[o["id"]][2])} if o["id"] in hay else antes.get(p["id"])
    if _tablero() and _tablero()["id"] == t["id"]:           # si mientras tanto ha elegido otro, esto ya no vale
        _guarda(proyectos=salen, visto=time.time(), de={"id": t["id"], "nombre": t["nombre"]}, mal="")
    return salen


# ───── Cuando ─────────────────────────────────────────────────────────────

def _puede() -> bool:
    return monday.conectado() and bool(monday._mapa().get("hecho")) and _tablero() is not None


def _toca(cada: float) -> bool:
    if _VIEJO[0]:
        return True
    gratis = str((monday._mapa().get("cuenta") or {}).get("plan") or "").lower() == "free"
    return time.time() - float(_todo().get("visto") or 0) > max(cada, VIEJO_GRATIS if gratis else 0)


def _haz() -> None:
    try:
        trae()
    except Fallo as fallo:
        _guarda(mal=monday._que_paso(fallo), intento=time.time())
    except Exception as exc:                                  # noqa: BLE001 - un formato nuevo de Monday no tumba LIV
        _guarda(mal=f"Monday ha contestado algo que no sé leer ({type(exc).__name__}).", intento=time.time())
    finally:
        _VA.clear()


def _reserva() -> bool:
    with _CERROJO:
        if _VA:
            return False
        _VA["si"] = True
        return True


def empieza() -> bool:
    """Por detras."""
    if not _puede() or not _reserva():
        return False
    threading.Thread(target=_haz, daemon=True, name="liv-monday-proyectos").start()
    return True


def _fallo_hace_poco() -> bool:
    return time.time() - float(_todo().get("intento") or 0) < 300


def refresca(cada: float = VIEJO) -> None:
    """Si lo que hay es viejo, volver a mirarlo por detras. Recien fallado no se insiste."""
    if not _VA and not _fallo_hace_poco() and _puede() and _toca(cada):
        empieza()


def con_el_pulso() -> None:
    """Desde el pulso de la ventana, que va cada segundo y medio: se comprueba una vez por minuto."""
    if time.monotonic() - _MIRADO[0] < 60 and _MIRADO[0]:
        return
    _MIRADO[0] = time.monotonic()
    refresca(SOLO)


def asegura() -> None:
    """Antes de que Claude lea el cuaderno: si nunca se han traido, se espera a tenerlos; si son viejos, van por detras."""
    if _todo().get("visto"):
        refresca()
    elif not _fallo_hace_poco() and _puede() and _reserva():
        _haz()


def cambiado(tablero: str) -> None:
    """LIV acaba de cambiar algo en ese tablero (vacio: no se sabe en cual)."""
    guardado = _todo()
    if guardado.get("visto") and (not tablero or tablero == (guardado.get("de") or {}).get("id")
                                  or any(o["id"] == tablero and any((p.get("suyo") or {}).get("url") == o["url"] for p in lista()) for o in monday._tableros())):
        _VIEJO[0] = True


def panel() -> dict | None:
    """Lo que ensena el cuaderno de esto: de donde salen, y si falta elegir."""
    if not monday.conectado():
        return None
    if not monday._mapa().get("hecho"):
        return {"sin_mapa": True}
    refresca()
    guardado, t = _todo(), _tablero()
    hay = _candidatos()
    primeros = [x["id"] for _, x in hay]
    todos = sorted(monday._tableros(), key=lambda x: (primeros.index(x["id"]) if x["id"] in primeros else 999, pc.plano(x["nombre"])))
    return {"tablero": {"id": t["id"], "nombre": t["nombre"]} if t else None, "no": bool(guardado.get("no")), "cuantos": len(lista()), "va": bool(_VA),
            "visto": guardado.get("visto") or 0, "mal": guardado.get("mal") or "", "sugerido": primeros[0] if primeros else "",
            "tableros": [{"id": x["id"], "nombre": x["nombre"], "espacio": x["espacio"]} for x in todos]}


def url_buena(url) -> str:
    sitio = urlsplit(str(url or ""))
    return str(url) if sitio.scheme == "https" and (sitio.hostname or "").endswith(".monday.com") and not re.search(r"[\s()<>\[\]]", str(url)) else ""


def olvida() -> None:
    """Al desconectar Monday. Se queda que tablero era, por si vuelve."""
    guardado = _todo()
    if guardado:
        lugar.guarda(lugar.MONDAY_PROYECTOS, {k: guardado[k] for k in ("tablero", "no") if guardado.get(k)})
