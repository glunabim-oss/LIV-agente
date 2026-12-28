"""El cuaderno: una nota por proyecto, por cliente y por equipo, enlazadas entre si.

Son archivos de texto (Markdown) en Documentos\\LIV\\Cuaderno. Se abren con cualquier editor, y Obsidian
los entiende tal cual: [[Hospital de Talca]] es un enlace a esa nota.

Quien escribe que:
- En la nota de un proyecto y en la de un cliente hay una parte de LIV, entre dos marcas, que se rehace sola con
  lo que LIV ya lleva: la ficha, lo pendiente, la bitacora, las reuniones. No es una segunda copia que haya que cuidar.
- Fuera de esas marcas manda la persona. LIV solo anade o corrige renglones suyos en «Apuntes».
- De un equipo o de un tema no hay ficha en ningun otro sitio: su nota son sus apuntes.

Con OneDrive, dos PC pueden compartir esta carpeta y llevar cada uno sus proyectos: cada nota dice que PC rehace su
parte (`pc`), y el otro la lee pero no la toca.

De la gente va el nombre, la empresa y quien es: ni correos ni telefonos, que esta carpeta puede sincronizarse.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import agenda, archivos, contactos, lugar, monday, monday_proyectos, pc, proyectos, reuniones, tareas
from .errores import Fallo

CLASES = {"proyecto": "Proyectos", "cliente": "Clientes", "equipo": "Equipos", "tema": "Temas"}
UNA = {"proyecto": "proyecto", "cliente": "cliente", "equipo": "equipo", "tema": "tema"}
SUYAS = ("cliente", "equipo", "tema")          # las que apunta LIV aqui; lo de un proyecto va a su bitacora
ABRE = "<!-- LIV: esta parte la escribe LIV y la rehace cuando algo cambia. Lo tuyo, debajo. -->"
CIERRA = "<!-- /LIV -->"
_BLOQUE = re.compile(r"<!-- LIV:.*?<!-- /LIV -->", re.DOTALL)
_PROPIEDADES = re.compile(r"\A---\n(.*?)\n---(?:\n|\Z)", re.DOTALL)
_ENLACE = re.compile(r"\[\[([^\[\]|#\n]+)(?:#[^\[\]|\n]*)?(?:\|([^\[\]\n]*))?\]\]")
_TITULO = re.compile(r"^#{1,2}\s")
APUNTES = "## Apuntes"
NOMBRE = 90
TEXTO = 600                   # letras de un apunte
NOTAS = 1500                  # notas que se miran como mucho
PESO = 300_000                # y bytes de cada una
LEE = 9000                    # letras de una nota que se le dan a Claude
LISTA = 60                    # notas de cada clase al dar el indice
HALLA = 8                     # notas que devuelve una busqueda
JUNTO = 6                     # apuntes de un cliente o un equipo que acompanan a la ficha de un proyecto
EN_SU_WEB = "- **Monday:** [abrirlo allí]"      # para Obsidian; en la ventana es un boton
PAPELERA = ".trash"           # la de Obsidian: una nota quitada se puede recuperar
CERROJO = threading.RLock()
_VISTAS: dict = {}            # ruta: (sello del disco, la nota)
_HECHO = [None]               # los datos y las notas, como quedaron la ultima vez que se puso al dia
_SELLO = [None]               # como estaban los datos la ultima vez que se puso al dia
_MAL: list[str] = []          # notas que no se han podido escribir
_ULTIMO = {"id": "", "vez": 0}


@dataclass(frozen=True)
class Nota:
    ruta: Path
    id: str                   # su camino dentro del cuaderno, con /
    nombre: str
    clase: str
    numero: int               # el del proyecto, si es de uno
    monday: str               # el de su fila de Monday, si viene de alli
    pc: str                   # que LIV rehace su parte
    llamado: str              # como se llamaba para LIV al escribirla: si cambia alli, cambia aqui
    texto: str
    cuando: float
    enlaces: tuple            # a que notas apunta, en plano


def _este_pc() -> str:
    suyo = str(lugar.ajustes().get("cuaderno_pc") or "")
    if not suyo:
        suyo = secrets.token_hex(3)
        lugar.ajusta(cuaderno_pc=suyo)
    return suyo


def carpeta() -> Path:
    return (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "Cuaderno"


# ───── Leer lo que hay ───────────────────────────────────────────────────

def _archivo(nombre) -> str:
    """Un nombre que valga de archivo en Windows y de enlace en Obsidian."""
    limpio = " ".join(re.sub(r'[<>:"/\\|?*#^\[\]\x00-\x1f]', " ", str(nombre or "")).split()).strip(". ")[:NOMBRE].strip(". ")
    if re.fullmatch(r"(?i)con|prn|aux|nul|(com|lpt)\d", limpio.split(".")[0]):
        limpio = "Nota " + limpio
    return limpio


def _props(texto: str) -> dict:
    hay, out = _PROPIEDADES.match(texto), {}
    for linea in hay[1].split("\n") if hay else ():
        clave, dos, valor = linea.partition(":")
        if dos and not linea.startswith((" ", "\t", "-")):
            valor = valor.strip()
            try:
                valor = json.loads(valor) if valor.startswith('"') else valor.strip("'")
            except ValueError:
                pass
            out[clave.strip().lower()] = str(valor)
    return out


def _lee(ruta: Path, base: Path, st) -> Nota | None:
    try:
        crudo = lugar.insiste(ruta.read_bytes).decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None                               # lo que no se entiende no se toca
    texto = crudo.replace("\r\n", "\n")
    rel, props = ruta.relative_to(base), _props(texto)
    clase = props.get("tipo", "").lower()
    if clase not in CLASES:
        clase = next((c for c, d in CLASES.items() if len(rel.parts) > 1 and rel.parts[0].lower() == d.lower()), "tema")
    numero = props.get("liv", "")
    enlaces = dict.fromkeys(agenda._plano(m[1].strip().rsplit("/", 1)[-1]) for m in _ENLACE.finditer(texto))
    return Nota(ruta, rel.as_posix(), ruta.stem, clase, int(numero) if clase == "proyecto" and numero.isdigit() else 0,
                props.get("monday", "") if clase == "proyecto" else "", props.get("pc", ""), props.get("nombre", ""), texto, st.st_mtime, tuple(enlaces))


def _mira() -> list[Nota]:
    """Todas las notas. Las que no han cambiado no se vuelven a leer."""
    base, salen, vistas = carpeta(), [], {}
    if not base.is_dir():
        return []
    for donde, dirs, nombres in os.walk(base):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not proyectos._enlace(Path(donde) / d))
        for nombre in sorted(nombres):
            if not nombre.lower().endswith(".md") or nombre.startswith(".") or len(salen) >= NOTAS:
                continue
            ruta = Path(donde) / nombre
            try:
                st = ruta.lstat()
            except OSError:
                continue
            if ruta.is_symlink() or st.st_size > PESO:
                continue
            sello = (st.st_mtime_ns, st.st_size)
            antes = _VISTAS.get(ruta)
            nota = antes[1] if antes and antes[0] == sello else _lee(ruta, base, st)
            if nota:
                vistas[ruta] = (sello, nota)
                salen.append(nota)
    _VISTAS.clear()
    _VISTAS.update(vistas)
    return salen


def _escribe(ruta: Path, texto: str) -> None:
    """Entera o nada, y con los saltos de linea que ya tuviera."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    try:
        windows = b"\r\n" in ruta.read_bytes()
    except OSError:
        windows = False
    nuevo = ruta.with_name("." + ruta.name + ".nuevo")
    datos = (texto.replace("\n", "\r\n") if windows else texto).encode("utf-8")
    lugar.insiste(lambda: nuevo.write_bytes(datos))
    try:
        lugar.insiste(lambda: os.replace(nuevo, ruta))
    except OSError:
        nuevo.unlink(missing_ok=True)
        raise


# ───── La parte que escribe LIV ──────────────────────────────────────────

def _liso(texto) -> str:
    """Un dato de LIV dentro de su parte: en un renglon, sin nada que cierre la marca ni abra un enlace por su cuenta."""
    return " ".join(str(texto or "").replace("<!--", "").replace("-->", "").replace("[[", "[").replace("]]", "]").split())


def _fecha(iso: str) -> str:
    return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")


def _dia(cuando: float) -> str:
    return time.strftime("%d/%m/%Y", time.localtime(cuando))


@functools.lru_cache(maxsize=4)
def _patron(nombres: tuple):
    return re.compile(r"\[\[[^\]]*\]\]|(?<!\w)(" + "|".join(re.escape(n) for n in nombres) + r")(?!\w)", re.IGNORECASE)


def _enlaza(texto: str, nombres: dict, salvo: str = "") -> str:
    """Los nombres de otras notas que salen en un texto, convertidos en enlaces. `nombres`: {en plano: nombre}."""
    van = tuple(sorted((n for p, n in nombres.items() if len(p) >= 4), key=lambda n: (-len(n), n)))
    if not van:
        return texto
    patron = _patron(van)
    puestos = set()

    def cambia(m):
        if m[1] is None:
            return m[0]
        nombre = nombres.get(agenda._plano(m[1]), "")
        if not nombre or nombre == salvo or nombre in puestos:
            return m[0]
        puestos.add(nombre)
        return f"[[{nombre}]]" if nombre == m[1] else f"[[{nombre}|{m[1]}]]"
    return patron.sub(cambia, texto)


def _de_proyecto(o: dict, suyas: list, reuniones_: list, cliente: str, usan: list, nombres: dict, yo: str) -> str:
    p, m = o["p"], o["m"]
    lineas = [f"- **Cliente:** [[{cliente}]]"] if cliente else []
    if o["codigo"]:
        lineas.append("- **Código:** " + _liso(o["codigo"]))
    if p:
        lineas.append("- **Estado:** " + proyectos.ESTADOS[p["estado"]])
        if p["entrega"]:
            lineas.append("- **Entrega:** " + _fecha(p["entrega"]))
        if p["nota"]:
            lineas.append("- **Qué es:** " + _liso(p["nota"]))
        gente = proyectos._gente(p)
        if gente:
            lineas.append("- **Gente:** " + "; ".join(_liso(proyectos._quien(c)) for c in gente))
    if m:
        if p:
            lineas += ["", "### En Monday"]
        lineas += [f"- **{_liso(k).strip('*: ')}:** {_liso(v)}" for k, v in
                   [("Estado", m["estado"]), ("Grupo", m["grupo"]), ("Fecha", _fecha(m["dia"]) if m["dia"] else ""), *m["datos"]] if v]
        if monday_proyectos.url_buena(m["url"]):
            lineas.append(f"{EN_SU_WEB}({m['url']})")
    if usan:
        lineas += ["", "### Equipos y temas"] + [f"- [[{n}]]" for n in usan]
    faltan = sorted((t for t in suyas if not t["hecha"]), key=lambda t: (t["para"] or "9999", t["id"]))
    if faltan:
        lineas += ["", "### Pendiente"]
        for t in faltan:
            lineas.append("- " + _enlaza(_liso(tareas.que(t)), nombres, yo) + (f" · para el {_fecha(t['para'])}" if t["para"] else "")
                          + (f" · prioridad {t['prioridad']}" if t["prioridad"] else ""))
    suyo = m and m.get("suyo")
    if suyo and suyo["total"]:
        lineas += ["", "### Tareas en Monday"]
        if suyo["mide"]:
            lineas.append(f"{suyo['hechas']} de {suyo['total']} terminadas, en «{_liso(suyo['nombre'])}».")
        for t in suyo["tareas"]:
            mas = [t["estado"], t["quien"], f"para el {_fecha(t['dia'])}" if t["dia"] else ""]
            lineas.append("- " + " · ".join(_liso(x) for x in [t["nombre"], *mas] if x))
        quedan = suyo["total"] - suyo["hechas"] - len(suyo["tareas"])
        if quedan > 0:
            lineas.append(f"- Y {quedan} más.")
    if p and p["bitacora"]:
        lineas += ["", "### Bitácora"]
        lineas += [f"- {_dia(a['cuando'])} · {_enlaza(_liso(a['texto']), nombres, yo)}"
                   for a in sorted(p["bitacora"], key=lambda a: (a["cuando"], a["id"]), reverse=True)]
    if reuniones_:
        lineas += ["", "### Reuniones"]
        lineas += [f"- {_dia(r['cuando'])} · {_liso(r['titulo'])}" for r in reuniones_]
    return "\n".join(lineas)


def _de_cliente(suyos: list, gente: list) -> str:
    lineas = ["### Proyectos"] + [f"- [[{nombre}]]" + (f" · {como}" if como else "") for como, nombre in suyos] if suyos else []
    if gente:
        lineas += ([""] if lineas else []) + ["### Gente"]
        lineas += ["- " + _liso(c["nombre"] + (f", {c['nota']}" if c["nota"] else "")) for c in gente]
    return "\n".join(lineas)


def _con_bloque(texto: str, bloque: str, clase: str, llamado: str, numero: int = 0, monday: str = "") -> str:
    """La nota con sus propiedades y su parte de LIV al dia. Lo demas queda letra por letra."""
    quiere = {"tipo": clase, "nombre": json.dumps(llamado, ensure_ascii=False)} | ({"liv": str(numero)} if numero else {}) \
        | ({"monday": f'"{monday}"'} if monday else {}) | {"pc": '"' + _este_pc() + '"'}
    sobran = {"liv", "monday"} - set(quiere)      # ya no es de ese proyecto
    hay = _PROPIEDADES.match(texto)
    lineas, resto = (hay[1].split("\n") if hay[1] else [], texto[hay.end():]) if hay else ([], ("\n" + texto) if texto else "")
    lineas = [x for x in lineas if x.partition(":")[0].strip().lower() not in sobran]
    for clave, valor in quiere.items():
        for i, linea in enumerate(lineas):
            if linea.partition(":")[0].strip().lower() == clave and linea[:1].strip():
                lineas[i] = f"{clave}: {valor}"
                break
        else:
            lineas.append(f"{clave}: {valor}")
    puesto = f"{ABRE}\n{bloque}\n{CIERRA}"
    if _BLOQUE.search(resto):
        resto = _BLOQUE.sub(lambda _m: puesto, resto, count=1)
    else:
        resto = "\n" + puesto + "\n" + (resto if resto.startswith("\n") or not resto else "\n" + resto)
    if not hay and not texto:
        resto = "\n" + puesto + f"\n\n{APUNTES}\n"
    return "---\n" + "\n".join(lineas) + "\n---\n" + resto


def _suyo(texto: str) -> str:
    """Lo que en una nota no es de LIV: sin propiedades, sin su parte y sin el titulo de «Apuntes» vacio."""
    return _BLOQUE.sub("", _PROPIEDADES.sub("", texto, count=1), count=1).replace(APUNTES, "", 1).strip()


def _nuevo_nombre(nombre: str, clase: str, usados: set, codigo: str = "") -> str:
    base = _archivo(nombre) or "Sin nombre"
    for sufijo in ("", *([f" ({_archivo(codigo)})"] if _archivo(codigo) else []), f" ({UNA[clase]})", *(f" ({n})" for n in range(2, 50))):
        if agenda._plano(base + sufijo) not in usados:
            return base + sufijo
    return base + f" ({int(time.time())})"


def _sello_datos() -> tuple:
    def de(ruta):
        try:
            st = ruta.stat()
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None
    return tuple(map(de, (lugar.PROYECTOS, lugar.TAREAS, lugar.CONTACTOS, lugar.REUNIONES, lugar.MONDAY_PROYECTOS))) + (str(carpeta()),)


def _renombra(nota: Nota, nuevo: str, notas: list[Nota]) -> list[Nota]:
    """Cambiarle el nombre a una nota, y a los enlaces que la nombran desde las demas."""
    destino = nota.ruta.with_name(nuevo + ".md")
    if destino.exists() and agenda._plano(nuevo) != agenda._plano(nota.nombre):
        return notas
    lugar.insiste(lambda: os.replace(nota.ruta, destino))
    viejo = agenda._plano(nota.nombre)

    def cambia(m):
        if agenda._plano(m[1].strip().rsplit("/", 1)[-1]) != viejo:
            return m[0]
        return m[0].replace(m[1], nuevo, 1)
    for n in notas:
        if n is not nota and viejo in n.enlaces:
            try:
                _escribe(n.ruta, _ENLACE.sub(cambia, n.texto))
            except OSError:
                _MAL.append(n.nombre)
    return _mira()


def _obras() -> list[dict]:
    """Los proyectos de LIV y los de Monday, juntos: el que esta en los dos (mismo codigo o mismo nombre) es uno solo."""
    de_alli = {m["id"]: m for m in monday_proyectos.lista()}
    salen = []
    for p in proyectos._todo()["proyectos"]:
        codigo, nombre = agenda._plano(p["codigo"]), agenda._plano(p["nombre"])
        son = [m for m in de_alli.values() if codigo and agenda._plano(m["codigo"]) == codigo] or [m for m in de_alli.values() if agenda._plano(m["nombre"]) == nombre]
        m = de_alli.pop(son[0]["id"]) if len(son) == 1 else None
        salen.append({"p": p, "m": m, "nombre": p["nombre"], "cliente": p["cliente"] or (m["cliente"] if m else ""), "codigo": p["codigo"] or (m["codigo"] if m else "")})
    return salen + [{"p": None, "m": m, "nombre": m["nombre"], "cliente": m["cliente"], "codigo": m["codigo"]} for m in de_alli.values()]


def _su_nota(o: dict, notas: list[Nota], cogidas: set) -> Nota | None:
    """La nota de un proyecto: la que lleva su numero; si no, la que lleva su fila de Monday, sea del PC que sea (en los
    dos es la misma); si no, una con su nombre que no sea de otro."""
    yo_pc, libres = _este_pc(), [n for n in notas if n.clase == "proyecto" and n.ruta not in cogidas]
    por = [lambda n: o["p"] and n.pc == yo_pc and n.numero == o["p"]["id"], lambda n: o["m"] and n.monday == o["m"]["id"],
           lambda n: (n.pc != yo_pc or not n.numero and not n.monday) and agenda._plano(n.nombre) == agenda._plano(_archivo(o["nombre"]))]
    return next((n for vale in por for n in libres if vale(n)), None)


def al_dia() -> None:
    """Rehacer la parte de LIV de cada nota con lo que LIV lleva ahora. Solo se escribe lo que cambia."""
    with CERROJO:
        sello, base = _sello_datos(), carpeta()
        obras = _obras()
        if not obras and not base.is_dir():
            _SELLO[0] = sello
            return
        notas = _mira()
        if _HECHO[0] == (sello, _firma(notas)):
            return
        _MAL.clear()
        # Primero los nombres: al cambiar uno cambian los enlaces de otras notas, y hay que volver a leerlas.
        cogidas: set = set()
        for o in obras:
            n = _su_nota(o, notas, cogidas)
            if n is None:
                continue
            nuevo = _archivo(o["nombre"])
            if n.pc == _este_pc() and n.llamado and n.llamado != o["nombre"] and n.nombre == _archivo(n.llamado) and nuevo \
                    and (agenda._plano(nuevo) == agenda._plano(n.nombre) or agenda._plano(nuevo) not in {agenda._plano(x.nombre) for x in notas}):
                try:
                    notas = _renombra(n, nuevo, notas)
                    n = _su_nota(o, notas, cogidas) or n
                except OSError:
                    _MAL.append(n.nombre)
            cogidas.add(n.ruta)
        usados, cogidas = {agenda._plano(n.nombre) for n in notas}, set()
        for o in obras:
            n = _su_nota(o, notas, cogidas)
            if n is None:
                nombre = _nuevo_nombre(o["nombre"], "proyecto", usados, o["codigo"])
                usados.add(agenda._plano(nombre))
                n = Nota(base / CLASES["proyecto"] / (nombre + ".md"), "", nombre, "proyecto", 0, "", "", "", "", 0.0, ())
            cogidas.add(n.ruta)
            o["nota"] = n
        clientes = {}                             # en plano: (como se escribe, su nota)
        for o in obras:
            clave = agenda._plano(o["cliente"])
            if not clave or clave in clientes:
                continue
            n = next((x for x in notas if x.clase == "cliente" and clave in (agenda._plano(x.llamado), agenda._plano(x.nombre))), None)
            if n is None:
                nombre = _nuevo_nombre(o["cliente"], "cliente", usados)
                usados.add(agenda._plano(nombre))
                n = Nota(base / CLASES["cliente"] / (nombre + ".md"), "", nombre, "cliente", 0, "", "", "", "", 0.0, ())
            cogidas.add(n.ruta)
            clientes[clave] = (o["cliente"], n)
        todas = {x.ruta: x.nombre for x in notas} | {o["nota"].ruta: o["nota"].nombre for o in obras} | {n.ruta: n.nombre for _, n in clientes.values()}
        por_nombre = {agenda._plano(nombre): nombre for nombre in todas.values()}
        de_aqui = [o["p"] for o in obras if o["p"]]
        reparto = proyectos._reparto(de_aqui) if de_aqui else {}
        actas = sorted(reuniones._todo()["reuniones"], key=lambda r: -r["cuando"])
        gente = contactos._todo()["contactos"]
        for o in obras:
            n, p, suyo = o["nota"], o["p"], clientes.get(agenda._plano(o["cliente"]))
            yo = agenda._plano(n.nombre)
            usan = sorted({x.nombre for x in notas if x.clase in ("equipo", "tema") and yo in x.enlaces}, key=agenda._plano)
            bloque = _de_proyecto(o, reparto.get(p["id"], []) if p else [], [r for r in actas if p and r["proyecto"] == p["id"]],
                                  suyo[1].nombre if suyo else "", usan, por_nombre, n.nombre)
            _pon_bloque(n, bloque, "proyecto", o["nombre"], p["id"] if p else 0, o["m"]["id"] if o["m"] else "")
        en_orden = sorted([o for o in obras if o["p"]], key=lambda o: proyectos._orden(o["p"])) + [o for o in obras if not o["p"]]
        for clave, (dicho, n) in clientes.items():
            suyos = [(_como_va(o), o["nota"].nombre) for o in en_orden if agenda._plano(o["cliente"]) == clave]
            _pon_bloque(n, _de_cliente(suyos, [c for c in gente if agenda._plano(c["empresa"]) == clave]), "cliente", dicho)
        # Lo que ya no esta: si la nota no tenia nada de la persona, se va; si lo tenia, se queda y lo dice.
        for n in notas:
            if n.pc != _este_pc() or not _BLOQUE.search(n.texto) or n.ruta in cogidas or n.clase not in ("proyecto", "cliente"):
                continue
            if not _suyo(n.texto):
                _a_la_papelera(n)
            else:
                _pon_bloque(n, ("Este proyecto ya no está en LIV" + (" ni en tu tablero de Monday." if n.monday else ".")) if n.clase == "proyecto"
                            else "Ahora no tiene proyectos.", n.clase, n.llamado or n.nombre, n.numero, n.monday)
        _SELLO[0] = sello
        _HECHO[0] = None if _MAL else (sello, _firma(_mira()))


def _firma(notas: list[Nota]) -> int:
    return hash(tuple((str(n.ruta), n.cuando, n.texto) for n in notas))


def _como_va(o: dict) -> str:
    if o["p"]:
        return proyectos.ESTADOS[o["p"]["estado"]]
    return _liso(o["m"]["estado"] or o["m"]["grupo"])[:60]


def _pon_bloque(n: Nota, bloque: str, clase: str, llamado: str, numero: int = 0, monday: str = "") -> None:
    if n.pc and n.pc != _este_pc():
        return                                    # la lleva LIV en otro PC
    nuevo = _con_bloque(n.texto, bloque, clase, llamado, numero, monday)
    if nuevo == n.texto:
        return
    try:
        _escribe(n.ruta, nuevo)
    except OSError:
        _MAL.append(n.nombre)


def _a_la_papelera(n: Nota) -> bool:
    destino = carpeta() / PAPELERA / n.ruta.name
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        for k in range(2, 60):
            if not destino.exists():
                break
            destino = destino.with_name(f"{n.nombre} ({k}).md")
        lugar.insiste(lambda: os.replace(n.ruta, destino))
        return True
    except OSError:
        _MAL.append(n.nombre)
        return False


def si_cambia() -> None:
    """Con el pulso de la ventana: si ha cambiado un proyecto, una tarea, un contacto o una reunion, sus notas."""
    if _SELLO[0] == _sello_datos() or not CERROJO.acquire(blocking=False):
        return
    CERROJO.release()
    _SELLO[0] = _sello_datos()                    # uno solo se pone a ello
    threading.Thread(target=_calla, daemon=True, name="liv-cuaderno").start()


def _calla() -> None:
    try:
        al_dia()
    except Exception:                             # noqa: BLE001 - el cuaderno no tumba nada
        pass


# ───── Hallar, leer y buscar ─────────────────────────────────────────────

def _halla(dicho, clases=tuple(CLASES)) -> Nota:
    notas = [n for n in _mira() if n.clase in clases]
    palabras = proyectos._utiles(dicho)
    if not palabras:
        raise Fallo("Falta decir qué nota.", "CUADERNO_CUAL", 400)
    igual = [n for n in notas if agenda._plano(n.nombre) == agenda._plano(dicho) or n.id == str(dicho)]
    if not igual:
        try:
            p = proyectos._halla(proyectos._todo(), dicho) if "proyecto" in clases else None
        except Fallo:
            p = None
        igual = [n for n in notas if p and n.numero == p["id"] and n.pc == _este_pc()]
    if not igual and "proyecto" in clases:
        codigos = {m["id"] for m in monday_proyectos.lista() if m["codigo"] and proyectos._palabras(m["codigo"]) == proyectos._palabras(dicho)}
        igual = [n for n in notas if n.monday in codigos]
    son = igual or [n for n in notas if set(palabras) <= set(proyectos._palabras(n.nombre))]
    if len(son) == 1:
        return son[0]
    if son:
        raise Fallo(f"Hay varias notas que encajan con «{str(dicho).strip()[:40]}»: "
                    + "; ".join(f"{n.nombre} ({UNA[n.clase]})" for n in son[:8]) + ". Di cuál.", "CUADERNO_VARIAS", 409)
    raise Fallo(f"No hay ninguna nota de «{str(dicho).strip()[:60]}» en el cuaderno.", "CUADERNO_NADA", 404)


def _entran(n: Nota, notas: list[Nota]) -> list[Nota]:
    yo = agenda._plano(n.nombre)
    return [x for x in notas if x.id != n.id and yo in x.enlaces]


def _para_leer(texto: str) -> str:
    """Sin las propiedades ni las marcas."""
    texto = re.sub(r"(?m)^" + re.escape(EN_SU_WEB) + r".*\n?", "", _PROPIEDADES.sub("", texto, count=1))
    return texto.replace(ABRE, "").replace(CIERRA, "").strip()


def mira(nota=None, buscar=None) -> str:
    """Lo que ve Claude: el indice, una nota entera o lo que se encuentra."""
    monday_proyectos.asegura()
    al_dia()
    if str(buscar or "").strip():
        return _busca(str(buscar))
    notas = _mira()
    if str(nota or "").strip():
        n = _halla(nota)
        texto = _para_leer(n.texto)
        cola = [x.nombre for x in _entran(n, notas)]
        return (f"Nota «{n.nombre}» ({UNA[n.clase]})\n\n" + (texto[:LEE] or "Está vacía.")
                + ("\n[Sigue: es más larga. Busca dentro con `buscar`.]" if len(texto) > LEE else "")
                + ("\n\nLa nombran: " + "; ".join(cola[:20]) + "." if cola else ""))
    if not notas:
        return "El cuaderno está vacío. Se llena con sus proyectos y con lo que se apunte de clientes, equipos y temas."
    lineas = [f"El cuaderno, en {carpeta()}:"]
    for clase, titulo in CLASES.items():
        suyas = sorted((n.nombre for n in notas if n.clase == clase), key=agenda._plano)
        if suyas:
            lineas.append(f"{titulo} ({len(suyas)}): " + "; ".join(suyas[:LISTA]) + ("…" if len(suyas) > LISTA else "") + ".")
    return "\n".join(lineas)


def trae_ajeno(_args=None) -> bool:
    """Con los proyectos de Monday dentro, lo que se lee lo han escrito tambien otras personas."""
    return bool(monday_proyectos.lista())


def _busca(dicho: str) -> str:
    palabras = proyectos._utiles(dicho)
    if not palabras:
        raise Fallo("Falta decir qué buscar.", "CUADERNO_BUSCA", 400)
    halladas = []
    for n in _mira():
        cabeza, lineas = agenda._plano(n.nombre), _para_leer(n.texto).split("\n")
        planas = [agenda._plano(x) for x in lineas]
        entera = cabeza + " " + " ".join(planas)
        if not all(p in entera for p in palabras):
            continue
        con = sorted(((sum(p in plana for p in palabras), -i) for i, plana in enumerate(planas) if any(p in plana for p in palabras)),
                     reverse=True)[:3]
        halladas.append((sum(p in cabeza for p in palabras), con[0][0] if con else 0, n,
                         [lineas[-i].strip()[:300] for _, i in sorted(con, key=lambda x: -x[1])]))
    if not halladas:
        return f"En el cuaderno no sale «{dicho.strip()[:60]}»."
    halladas.sort(key=lambda h: (-h[0], -h[1], agenda._plano(h[2].nombre)))
    return "\n".join([f"Sale en {len(halladas)} " + ("nota:" if len(halladas) == 1 else "notas:")]
                     + [f"«{n.nombre}» ({UNA[n.clase]})" + "".join("\n  " + x for x in con) for _, _, n, con in halladas[:HALLA]])


def _apuntes(n: Nota) -> list[str]:
    return [x.strip() for x in _suyo(n.texto).split("\n") if x.strip() and not x.startswith("#")]


def junto(cual) -> str:
    """Lo que el cuaderno sabe de un proyecto y no esta en su ficha: lo de su cliente y lo de sus equipos."""
    try:
        al_dia()
        n = _halla(cual, ("proyecto",))
    except Fallo:
        return ""
    notas, lineas = _mira(), []
    propias = _apuntes(n)
    if propias:
        lineas += ["Apuntado en su nota:"] + ["- " + x.removeprefix("- ")[:TEXTO] for x in propias[-JUNTO:]]
    yo = agenda._plano(n.nombre)
    for x in notas:
        if x.clase == "cliente" and agenda._plano(x.nombre) in n.enlaces:
            suyos = _apuntes(x)
        elif x.clase in ("equipo", "tema") and yo in x.enlaces:
            suyos = [a for a in _apuntes(x) if yo in [agenda._plano(m[1]) for m in _ENLACE.finditer(a)]]
        else:
            continue
        if suyos:
            lineas += [f"De «{x.nombre}» ({UNA[x.clase]}):"] + ["- " + a.removeprefix("- ")[:TEXTO] for a in suyos[-JUNTO:]]
    return "\n\nEn el cuaderno:\n" + "\n".join(lineas[:40]) if lineas else ""


def avisa(dicho, ya: set) -> str:
    """Las notas que nombra lo que dice la persona, para que LIV las mire antes de contestar. Cada una, una vez por
    conversacion. Solo se dice cuales son: lo que ponen se lee si hace falta."""
    dichas = proyectos._palabras(dicho)
    salen = []
    for n in _mira() if dichas else ():
        suyas = proyectos._palabras(n.nombre)
        if n.id in ya or len("".join(suyas)) < 4 or not proyectos._seguidas(suyas, dichas):
            continue
        if n.clase != "proyecto" and not _suyo(n.texto):
            continue                              # de ese cliente aun no hay nada apuntado
        ya.add(n.id)
        salen.append(n)
    if not salen:
        return ""
    return ("[En el cuaderno hay notas de " + ", ".join(f"«{n.nombre}» ({UNA[n.clase]})" for n in salen[:6])
            + ". Si lo que pide va de eso, míralas con `cuaderno` antes de contestar.]")


# ───── Apuntar ───────────────────────────────────────────────────────────

def _en_apuntes(texto: str, renglon: str) -> str:
    lineas = texto.rstrip("\n").split("\n") if texto else []
    try:
        i = next(k for k, x in enumerate(lineas) if x.strip().lower() == APUNTES.lower())
    except StopIteration:
        return "\n".join(lineas + ([""] if lineas and lineas[-1].strip() else []) + [APUNTES, "", renglon]) + "\n"
    fin = next((k for k in range(i + 1, len(lineas)) if _TITULO.match(lineas[k])), len(lineas))
    ultimo = max((k for k in range(i, fin) if lineas[k].strip()), default=i)
    van = [renglon] if ultimo > i else ["", renglon]
    return "\n".join(lineas[:ultimo + 1] + van + lineas[ultimo + 1:]) + "\n"


def apunta(clase, nombre, texto=None, proyecto=None, en_lugar_de=None, ahora: dt.datetime | None = None) -> str:
    """Un renglon con fecha en la nota de un cliente, un equipo o un tema; o corregir uno que ya estaba."""
    clase = str(clase or "").strip().lower()
    if clase not in CLASES:
        raise Fallo("Se apunta de un proyecto, un cliente, un equipo o un tema.", "CUADERNO_CLASE", 400)
    dicho = _liso(texto)[:TEXTO].strip()
    if not dicho and not en_lugar_de:
        raise Fallo("Falta decir qué apuntar.", "CUADERNO_TEXTO", 400)
    limpio = _archivo(nombre)
    if not limpio:
        raise Fallo("Falta el nombre de la nota.", "CUADERNO_CUAL", 400)
    with CERROJO:
        al_dia()
        notas = _mira()
        try:
            n = _halla(nombre, (clase,))
        except Fallo as fallo:
            if fallo.code != "CUADERNO_NADA" or en_lugar_de or clase == "proyecto":
                raise                             # un proyecto se apunta en LIV o en Monday, no aqui
            # Nueva: que no se llame igual que otra, que el enlace no sabria a cual va.
            limpio = _nuevo_nombre(limpio, clase, {agenda._plano(x.nombre) for x in notas})
            n = Nota(carpeta() / CLASES[clase] / (limpio + ".md"), "", limpio, clase, 0, "", "", "", "", 0.0, ())
        if n.numero and n.pc == _este_pc():       # lo de un proyecto que LIV lleva va a su bitacora, y de ahi a la nota
            if en_lugar_de:
                raise Fallo("Ese apunte está en la bitácora del proyecto: se corrige en «Proyectos».", "CUADERNO_BITACORA", 409)
            dicho_ = proyectos.anota(n.numero, dicho)
            al_dia()
            return dicho_
        por_nombre = {agenda._plano(x.nombre): x.nombre for x in notas}
        suyo = _halla(proyecto, ("proyecto",)).nombre if str(proyecto or "").strip() else ""
        cuando = (ahora or dt.datetime.now()).strftime("%d/%m/%Y")
        renglon = f"- {cuando} · " + (f"[[{suyo}]] · " if suyo else "") + _enlaza(dicho, {k: v for k, v in por_nombre.items() if v != suyo}, n.nombre)
        base = n.texto or f"---\ntipo: {clase}\n---\n\n"
        if en_lugar_de:
            libre = _BLOQUE.sub(lambda m: "\n" * m[0].count("\n"), n.texto, count=1).split("\n")
            busca, lineas = agenda._plano(_liso(en_lugar_de)), n.texto.split("\n")
            son = [i for i, x in enumerate(libre) if x.lstrip().startswith("- ") and busca in agenda._plano(_liso(_sin_enlaces(x)))]
            if len(son) != 1:
                raise Fallo("En esa nota " + ("no hay ningún apunte que diga eso." if not son else "hay varios apuntes que dicen eso: di más palabras.")
                            + " Mírala con `cuaderno`.", "CUADERNO_RENGLON", 404 if not son else 409)
            antes = lineas[son[0]].strip()
            lineas[son[0]:son[0] + 1] = [renglon] if dicho else []
            nuevo, cuenta = "\n".join(lineas), (f"Corregido en «{n.nombre}»." if dicho else f"Quitado de «{n.nombre}»: {antes.removeprefix('- ')}")
        else:
            if agenda._plano(dicho) in [agenda._plano(_sin_enlaces(x).split(" · ")[-1]) for x in n.texto.split("\n")]:
                return f"Eso ya estaba apuntado en «{n.nombre}»."
            nuevo, cuenta = _en_apuntes(base, renglon), f"Apuntado en la nota de «{n.nombre}» ({UNA[clase]})."
        try:
            _escribe(n.ruta, nuevo)
        except OSError as exc:
            raise Fallo(f"No se ha podido escribir en el cuaderno ({type(exc).__name__}).", "CUADERNO_DISCO", 500) from exc
        al_dia()                                  # la nota del proyecto dice ahora que este equipo es suyo
        _toca(n.ruta.relative_to(carpeta()).as_posix())
    return cuenta


def _apunta_en(n: Nota, texto, proyecto=None) -> None:
    """Un renglon en una nota que ya esta delante, sea de lo que sea."""
    dicho = _liso(texto)[:TEXTO].strip()
    if not dicho:
        raise Fallo("Falta decir qué apuntar.", "CUADERNO_TEXTO", 400)
    with CERROJO:
        suyo = _halla(proyecto, ("proyecto",)).nombre if str(proyecto or "").strip() else ""
        nombres = {agenda._plano(x.nombre): x.nombre for x in _mira() if x.nombre != suyo}
        try:
            _escribe(n.ruta, _en_apuntes(n.texto, f"- {time.strftime('%d/%m/%Y')} · " + (f"[[{suyo}]] · " if suyo else "")
                                         + _enlaza(dicho, nombres, n.nombre)))
        except OSError as exc:
            raise Fallo(f"No se ha podido escribir en el cuaderno ({type(exc).__name__}).", "CUADERNO_DISCO", 500) from exc


def _sin_enlaces(texto: str) -> str:
    return _ENLACE.sub(lambda m: m[2] or m[1], texto)


def _toca(id_: str) -> None:
    _ULTIMO["id"] = id_
    _ULTIMO["vez"] += 1


def ensena(cual) -> str:
    al_dia()
    n = _halla(cual)
    _toca(n.id)
    return n.nombre


# ───── La ventana ────────────────────────────────────────────────────────

def _huella(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _libre(texto: str) -> str:
    """Lo que la persona escribe a mano en la ventana: lo que va detras de la parte de LIV, o todo si no la hay."""
    cuerpo = _PROPIEDADES.sub("", texto, count=1)
    hay = _BLOQUE.search(cuerpo)
    return (cuerpo[hay.end():] if hay else cuerpo).strip("\n")


_QUIETO = re.compile(r"paus|deten|congel|espera|bloque|suspend", re.I)
_RENGLON = re.compile(r"^- (\d\d)/(\d\d)/(\d{4}) · (.*)$")


def _tareas_de(p: dict | None, m: dict | None, reparto: dict) -> list[dict]:
    """Lo que falta de un proyecto, de LIV y de Monday, lo que vence antes primero."""
    suyo = (m or {}).get("suyo") or {"tareas": []}
    van = [{"que": tareas.que(t), "dia": t["para"] or "", "alta": t["prioridad"] == "alta", "mas": ""} for t in (reparto.get(p["id"], []) if p else []) if not t["hecha"]]
    van += [{"que": t["nombre"], "dia": t["dia"], "alta": False, "mas": " · ".join(x for x in (t["estado"], t["quien"]) if x)} for t in suyo["tareas"]]
    return sorted(van, key=lambda t: t["dia"] or "9999")


def _a_la_vista(notas: list[Nota]) -> tuple[list[dict], dict]:
    """Los proyectos como los ensena la ventana: de quien son, como van y que llevan. Y de cada nota, su proyecto entero."""
    hoy, cogidas, salen, enteros = dt.date.today().isoformat(), set(), [], {}
    obras = _obras()
    de_aqui = [o["p"] for o in obras if o["p"]]
    reparto = proyectos._reparto(de_aqui) if de_aqui else {}
    for o in obras:
        n, p, m = _su_nota(o, notas, cogidas), o["p"], o["m"]
        if n is None:
            continue
        cogidas.add(n.ruta)
        yo, clave = agenda._plano(n.nombre), agenda._plano(o["cliente"])
        faltan, suyas, suyo = _tareas_de(p, m, reparto), reparto.get(p["id"], []) if p else [], (m or {}).get("suyo")
        alli = suyo if suyo and suyo["mide"] else {"hechas": 0, "total": 0}
        hechas, total = sum(1 for t in suyas if t["hecha"]) + alli["hechas"], len(suyas) + alli["total"]
        if p:
            tono = {"activo": "marcha", "pausa": "pausa"}.get(p["estado"], "cerrado")
        else:
            tono = "cerrado" if m["hecho"] else "pausa" if _QUIETO.search(m["estado"] + " " + m["grupo"]) else "marcha"
        una = {"id": n.id, "nombre": o["nombre"], "tono": tono, "estado": _como_va(o), "hechas": hechas, "total": total, "dia": (p["entrega"] if p else "") or (m["dia"] if m else ""),
               "tarde": sum(1 for t in faltan if t["dia"] and t["dia"] < hoy) if tono != "cerrado" else 0,
               "cliente": next((x.id for x in notas if x.clase == "cliente" and clave and clave in (agenda._plano(x.llamado), agenda._plano(x.nombre))), ""),
               "con": [x.id for x in notas if x.clase in ("equipo", "tema") and yo in x.enlaces]}
        salen.append(una)
        enteros[n.id] = {**o, "obra": una, "faltan": faltan}
    salen.sort(key=lambda u: (("marcha", "pausa", "cerrado").index(u["tono"]), -u["tarde"], u["dia"] or "9999", agenda._plano(u["nombre"])))
    return salen, enteros


def _renglones(n: Nota) -> tuple[list[dict], str]:
    """Sus apuntes con fecha, y lo demas que haya escrito la persona a mano."""
    apuntes, resto = [], []
    for linea in _libre(n.texto).split("\n"):
        hay = _RENGLON.match(linea)
        if hay:
            apuntes.append({"dia": f"{hay[3]}-{hay[2]}-{hay[1]}", "texto": hay[4]})
        elif linea.strip().lower() != APUNTES.lower():
            resto.append(linea)
    return apuntes[::-1], "\n".join(resto).strip("\n")


def _vista(n: Nota, notas: list[Nota], obras: list[dict], enteros: dict) -> dict:
    """La nota elegida, por partes, para ensenarla como una ficha y no como un texto."""
    apuntes, resto = _renglones(n)
    out = {"apuntes": apuntes, "resto": resto, "obras": [u["id"] for u in obras if u["cliente"] == n.id or n.id in u["con"]], "gente": []}
    e = enteros.get(n.id)
    if n.clase == "cliente":
        claves = {agenda._plano(n.llamado), agenda._plano(n.nombre)} - {""}
        out["gente"] = [{"nombre": c["nombre"], "es": c["nota"]} for c in contactos._todo()["contactos"] if agenda._plano(c["empresa"]) in claves]
    if e:
        p, m, yo = e["p"], e["m"], agenda._plano(n.nombre)
        actas = [r for r in reuniones._todo()["reuniones"] if p and r["proyecto"] == p["id"]]
        pasado = [{"cuando": a["cuando"], "texto": a["texto"], "junta": False} for a in (p["bitacora"] if p else [])] \
            + [{"cuando": r["cuando"], "texto": r["titulo"], "junta": True} for r in actas]
        por_id = {x.id: x for x in notas}
        con = []
        for i in e["obra"]["con"]:
            suyos = [a["texto"] for a in _renglones(por_id[i])[0] if yo in [agenda._plano(x[1]) for x in _ENLACE.finditer(a["texto"])]]
            porque = _ENLACE.sub(lambda x: "" if agenda._plano(x[1]) == yo else x[2] or x[1], suyos[0]) if suyos else ""
            con.append({"id": i, "porque": " ".join(porque.split()).strip("· ")[:200]})
        out.update(codigo=e["codigo"], que=p["nota"] if p else "", faltan=e["faltan"][:60], con=con,
                   pasado=[{"dia": time.strftime("%Y-%m-%d", time.localtime(a["cuando"])), "texto": a["texto"], "junta": a["junta"]}
                           for a in sorted(pasado, key=lambda a: -a["cuando"])][:60],
                   gente=[{"nombre": c["nombre"], "es": c["nota"] or c["empresa"]} for c in proyectos._gente(p)] if p else [],
                   datos=[d for d in ([["Estado en Monday", m["estado"]]] if p and m["estado"] else []) + ([["Grupo", m["grupo"]]] if m["grupo"] else []) + m["datos"]] if m else [])
    return out


def panel(elegida=None, visto=None) -> dict:
    """Los proyectos con su cliente y sus equipos, para verlos juntos, y la nota elegida."""
    al_dia()
    notas = _mira()
    por_id, de = {n.id: n for n in notas}, {agenda._plano(n.nombre): n.id for n in reversed(notas)}
    toca = _ULTIMO["id"] if str(visto) != str(_ULTIMO["vez"]) else ""
    n = por_id.get(toca) or por_id.get(str(elegida or ""))
    obras, enteros = _a_la_vista(notas)
    ficha = None
    if n:
        ficha = {"id": n.id, "nombre": n.nombre, "clase": n.clase, "texto": _para_leer(n.texto), "libre": _libre(n.texto),
                 "sello": _huella(_libre(n.texto)), "proyecto": n.numero if n.pc == _este_pc() else 0,
                 "monday": bool(_en_monday(n)), "web": bool(_en_monday(n) and monday_proyectos.url_buena(_en_monday(n)["url"])),
                 "salen": {e: de[e] for e in n.enlaces if e in de and de[e] != n.id}, "vista": _vista(n, notas, obras, enteros)}
    return {"notas": [{"id": x.id, "nombre": x.nombre, "clase": x.clase} for x in notas], "obras": obras,
            "ficha": ficha, "vez": _ULTIMO["vez"], "carpeta": str(carpeta()),
            "mal": sorted(set(_MAL))[:5], "monday": monday_proyectos.panel(), "proyectos": proyectos.nombres()}


def _en_monday(n: Nota) -> dict | None:
    return next((m for m in monday_proyectos.lista() if m["id"] == n.monday), None) if n.monday else None


def _la_de(id_) -> Nota:
    """Desde la ventana una nota se dice por su sitio en el cuaderno, y tiene que ser una de las que hay."""
    n = next((x for x in _mira() if x.id == str(id_ or "")), None)
    if n is None:
        raise Fallo("Esa nota ya no está.", "CUADERNO_NADA", 404)
    return n


def desde_ventana(dato: dict) -> dict:
    """Un clic en el panel: apuntar, escribir en una nota, quitarla, o abrirla en este PC. No pasa por Claude."""
    que, id_ = dato.get("que"), dato.get("id")
    if que == "apunta":
        if dato.get("id"):
            n = _la_de(id_)
            if n.numero and n.pc == _este_pc():
                proyectos.anota(n.numero, dato.get("texto"))
            else:
                _apunta_en(n, dato.get("texto"), dato.get("proyecto"))
        else:
            apunta(dato.get("clase"), dato.get("nombre"), dato.get("texto"), dato.get("proyecto"))
            id_ = _ULTIMO["id"]
    elif que == "guarda":
        with CERROJO:
            n = _la_de(id_)
            if dato.get("sello") != _huella(_libre(n.texto)):      # que LIV rehaga su parte mientras tanto no estorba
                raise Fallo("Esta nota ha cambiado mientras la escribías (en Obsidian, o por LIV). Copia lo tuyo y vuelve a abrirla.",
                            "CUADERNO_CAMBIO", 409)
            libre = str(dato.get("texto") or "").replace("\r\n", "\n").replace("<!-- LIV:", "").replace(CIERRA, "").strip("\n")
            props = _PROPIEDADES.match(n.texto)
            cabeza, cuerpo = (n.texto[:props.end()], n.texto[props.end():]) if props else ("", n.texto)
            hay = _BLOQUE.search(cuerpo)
            nuevo = cabeza + (cuerpo[:hay.end()] + "\n\n" if hay else "\n" if cabeza else "") + libre + "\n"
            if len(nuevo.encode("utf-8")) > PESO:
                raise Fallo("Es demasiado largo para una nota. Pártela en dos.", "CUADERNO_LARGO", 413)
            try:
                _escribe(n.ruta, nuevo)
            except OSError as exc:
                raise Fallo(f"No se ha podido guardar ({type(exc).__name__}).", "CUADERNO_DISCO", 500) from exc
    elif que == "quita":
        n = _la_de(id_)
        if n.pc == _este_pc() and n.numero in {p["id"] for p in proyectos._todo()["proyectos"]}:
            raise Fallo("La nota de un proyecto se va con su proyecto: bórralo o ciérralo en «Proyectos».", "CUADERNO_SUYA", 409)
        if _en_monday(n):
            raise Fallo("Esta nota viene de tu tablero de Monday: se va cuando el proyecto sale de allí.", "CUADERNO_SUYA", 409)
        if not _a_la_papelera(n):
            raise Fallo("No se ha podido quitar: puede que esté abierta en otro programa.", "CUADERNO_DISCO", 500)
        id_ = ""
    elif que == "monday":                         # que tablero junta sus proyectos; vacio, ninguno
        monday_proyectos.elige(dato.get("tablero"))
    elif que == "monday_trae":
        monday_proyectos.empieza()
    elif que == "monday_abre":
        monday._abre_url((_en_monday(_la_de(id_)) or {}).get("url") or "")
    elif que in ("abre", "carpeta"):
        if que == "carpeta":
            carpeta().mkdir(parents=True, exist_ok=True)
        destino = _la_de(id_).ruta if que == "abre" else carpeta()
        pc._lanza(str(destino), destino.stem)
    else:
        raise Fallo("No se entiende qué hacer con el cuaderno.", "CUADERNO_ORDEN", 400)
    return panel(id_, _ULTIMO["vez"])
