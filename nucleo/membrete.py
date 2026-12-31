"""El membrete de cada empresa: su logo, lo que va arriba y abajo de cada pagina, y lo que hay que saber al escribir por ella.

Lo pone la persona, en «Empresas…» o diciendoselo a LIV. Con cual sale un documento no lo elige el modelo mirando: sale de su
proyecto (nucleo/empresas.py) o de la empresa que se nombre, y si no se sabe va sin ninguno y se dice. Un formato lleva lo suyo y
nada de la principal: si no tiene logo puesto, sale sin logo, no con el de la otra.

LIV lleva dentro el logo de GELA: una empresa que se llame asi lo tiene sin ponerlo, y se puede cambiar por otro.
"""
from __future__ import annotations

import base64
import hashlib
import threading

from . import agenda, documentos, empresas, figuras, lugar, obra_chats, proyectos, vinculos
from .errores import Fallo

CERROJO = threading.RLock()
TEXTOS = {"cabecera": 300, "pie": 300, "guia": 600}      # letras
RENGLONES = 5
PESO = 1024 * 1024                 # del logo: viaja entre el PC y el servidor, y va en cada documento
CABE = 4.5, 1.8                    # cm de ancho y alto del logo, arriba de la pagina
DONDE_SE_PONE = "Se ponen en «Proyectos», «Empresas…», «Membrete», o con la herramienta membrete."
_VISTO: dict[str, dict] = {}       # huella del texto guardado -> la imagen ya abierta


def _todos() -> dict:
    dato = lugar.lee(lugar.MEMBRETES, {})
    dato = dato.get("membretes") if isinstance(dato, dict) else None
    return {str(k): v for k, v in dato.items() if isinstance(v, dict)} if isinstance(dato, dict) else {}


def _guarda(todos: dict) -> None:
    try:
        lugar.guarda(lugar.MEMBRETES, {"membretes": {k: v for k, v in todos.items() if any(v.values())}})
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar el membrete ({type(exc).__name__}).", "MEMBRETE_DISCO", 500) from exc


def _limpio(texto, tope: int) -> str:
    renglones = [" ".join(r.split()) for r in str(texto or "").replace("\r\n", "\n").split("\n")]
    return "\n".join(r for r in renglones if r)[:tope].strip()


def _arriba(clase: tuple, datos: bytes, nombre: str) -> dict:
    """Como las que se ponen en un Word, con lo que ocupa arriba de la pagina."""
    tipo, ancho, alto = clase
    return {"datos": datos, "tipo": tipo, "ancho": ancho, "alto": alto, "nombre": "Logo " + nombre, "huella": hashlib.sha256(datos).hexdigest(),
            "cm": round(min(CABE[0], CABE[1] * ancho / alto), 2)}


def _propio(e: dict, suyo: dict) -> dict | None:
    texto = suyo.get("imagen")
    if not isinstance(texto, str) or not texto:
        return None
    clave = hashlib.sha256(texto.encode()).hexdigest()
    if clave not in _VISTO:
        try:
            datos = base64.b64decode(texto, validate=True)
        except ValueError:
            return None
        clase = documentos._clase(datos)
        if not clase or clase[0] not in figuras.TIPOS or not clase[1] or not clase[2]:
            return None
        while len(_VISTO) > empresas.TOPE:
            _VISTO.pop(next(iter(_VISTO)), None)
        _VISTO[clave] = {"datos": datos, "clase": clase}
    una = _VISTO[clave]
    return _arriba(una["clase"], una["datos"], e["nombre"])


def casa() -> dict:
    """El de siempre, cuando no hay empresas puestas."""
    return {"id": "", "nombre": "GELA", "logo": figuras.logo_de_casa(), **{k: "" for k in TEXTOS}}


def de_casa(e: dict) -> bool:
    return "gela" in proyectos._palabras(e["nombre"])


def _logo(e: dict, suyo: dict) -> dict | None:
    return _propio(e, suyo) or (figuras.logo_de_casa() if de_casa(e) else None)


def _entero(e: dict, suyo: dict) -> dict:
    return {"id": e["id"], "nombre": e["nombre"], "logo": _logo(e, suyo), **{k: _limpio(suyo.get(k), n) for k, n in TEXTOS.items()}}


def de(cual) -> dict:
    """El de una empresa o un formato, por su nombre o su marca. Lo que no tenga, vacio."""
    e = empresas.una(cual)
    return _entero(e, _todos().get(e["id"], {}))


def vacio(m: dict) -> bool:
    return not (m["logo"] or m["cabecera"] or m["pie"])


def sello(m: dict | None) -> str:
    """Para saber si ha cambiado desde que se hizo un documento."""
    return hashlib.sha256("\0".join((m["id"], m["logo"]["huella"] if m["logo"] else "", m["cabecera"], m["pie"])).encode()).hexdigest()[:16] if m else ""


# ───── Cual toca ─────

def cual(proyecto="", empresa="", chat="") -> tuple[str, str]:
    """(la marca de la empresa, como se sabe). Sin ella, por que no: «no_hay» empresas, «sin_empresa» el proyecto, o «sin_proyecto»."""
    if not empresas.lista():
        return "", "no_hay"
    if str(empresa or "").strip():
        return empresas.una(empresa)["id"], "dicho"
    obras, o = vinculos.obras(), None
    if str(proyecto or "").strip():
        try:
            o = obra_chats._halla(proyecto, obras)
        except Fallo:
            return "", "sin_proyecto"
    else:
        o = obra_chats.en_curso(obras, chat)
    if o is None:
        return "", "sin_proyecto"
    suya = empresas.de(o)[0]
    return (suya, o["nombre"]) if suya else ("", "sin_empresa")


def para_documento(proyecto="", empresa="") -> tuple[dict | None, str]:
    """El que lleva un documento nuevo, y lo que hay que decirle a quien lo escribe. Nunca para el trabajo: a falta de el, va sin membrete."""
    try:
        suya, como = cual(proyecto, empresa)
    except Fallo as fallo:
        return None, f"Va sin membrete. {fallo}"
    if como == "no_hay":
        return None, ""
    if not suya:
        if not _hay_alguno():
            return None, ""
        return None, ("Va sin membrete: " + ("no se sabe de qué empresa es ese proyecto" if como == "sin_empresa" else "no se sabe de qué proyecto ni empresa es")
                      + f". Lleva {empresas.cuales()}: si es de una, pregúntale cuál y ponlo con editar_word, que=membrete.")
    m = de(suya)
    fijo = _guias(m)
    recuerda = f" Lo fijo al escribir por {m['nombre']}: {fijo} Si el texto no lo cumple, corrígelo ahora." if fijo else ""
    if vacio(m):
        return None, f"Es de {m['nombre']}, que no tiene puesto ni logo ni textos: va sin membrete. {DONDE_SE_PONE}{recuerda}"
    return m, (f"Lleva el membrete de {m['nombre']}" + ("" if como == "dicho" else f", por ser de «{como}»") + ("." if m["logo"] else f", sin logo: no está puesto. {DONDE_SE_PONE}")
               + recuerda)


def exige(empresa="", proyecto="") -> dict:
    """El que se pide poner en un Word que ya existe: sin saber cual, no se hace."""
    suya, como = cual(proyecto, empresa)
    if not suya:
        raise Fallo("No hay empresas puestas: se ponen en «Proyectos», «Separar por empresa»." if como == "no_hay" else
                    f"No sé de qué empresa es el membrete. Di cuál en `empresa`: {empresas.cuales()}.", "MEMBRETE_CUAL", 409)
    m = de(suya)
    if vacio(m):
        raise Fallo(f"{m['nombre']} no tiene puesto ni logo ni textos. {DONDE_SE_PONE}", "MEMBRETE_VACIO", 409)
    return m


def logo_de(dicho) -> dict | None:
    """«logo de Hidrotec»: el suyo. Nada si no es ninguna de sus empresas."""
    e = next((e for e in empresas.lista() if agenda._plano(e["nombre"]) == agenda._plano(dicho)), None)
    if e is None:
        return None
    m = de(e["id"])
    if m["logo"] is None:
        raise Fallo(f"{e['nombre']} no tiene logo puesto. {DONDE_SE_PONE}", "MEMBRETE_SIN_LOGO", 404)
    return m["logo"]


def _hay_alguno() -> bool:
    todos = _todos()
    return any(not vacio(_entero(e, todos.get(e["id"], {}))) for e in empresas.lista())


def _guias(m: dict) -> str:
    """Lo que hay que saber: lo de su principal, si es un formato, y lo suyo."""
    e = empresas.una(m["id"])
    textos = [de(e["de"])["guia"]] if e["de"] else []
    van = [" ".join(t.split("\n")) for t in (*textos, m["guia"]) if t]
    return " ".join(t if t[-1] in ".!?" else t + "." for t in van)


def para_el_modelo() -> str:
    """Lo que Claude sabe desde que empieza a hablar: lo fijo de cada una, para que la persona no lo repita."""
    lista = empresas.lista()
    if not lista:
        return ""
    guias = [f"- {e['nombre']}: {g}" for e in lista for g in [_guias(de(e["id"]))] if g]
    if not guias and not _hay_alguno():
        return ""
    return ("\n\nLAS EMPRESAS POR LAS QUE ESCRIBE: " + empresas.cuales() + ". Al hacer un Word di su `proyecto` o su `empresa`: el logo, la cabecera y el pie van solos, no los "
            "escribas tú. Nunca pongas lo de una en un documento de otra."
            + ("\nLO FIJO DE CADA UNA (lo puso la persona; cúmplelo sin que lo repita)\n" + "\n".join(guias) if guias else ""))


# ───── Ponerlo ─────

def pon(cual_, textos: dict) -> dict:
    """Los textos de una empresa. El que no se diga se queda como estaba; vacio, se quita."""
    e = empresas.una(cual_)
    van = {}
    for k, tope in TEXTOS.items():
        if textos.get(k) is None:
            continue
        dicho = _limpio(textos[k], 10 ** 6)
        if len(dicho) > tope:
            raise Fallo(f"Ese texto es demasiado largo: como mucho {tope} letras.", "MEMBRETE_LARGO", 413)
        if k != "guia" and dicho.count("\n") >= RENGLONES:
            raise Fallo(f"Arriba o abajo de la página caben {RENGLONES} renglones.", "MEMBRETE_LARGO", 413)
        van[k] = dicho
    with CERROJO:
        todos = _todos()
        todos[e["id"]] = {**todos.get(e["id"], {}), **van}
        _guarda(todos)
    return de(e["id"])


def pon_logo(cual_, datos: bytes) -> dict:
    e = empresas.una(cual_)
    try:
        datos, _clase = figuras.lista(datos)
    except Fallo as fallo:
        raise Fallo("Eso no vale como logo: tiene que ser un PNG, un JPG o un GIF.", "MEMBRETE_TIPO", 415) from fallo
    if len(datos) > PESO:
        raise Fallo("Ese logo pesa más de 1 MB. Prueba con uno más pequeño.", "MEMBRETE_GRANDE", 413)
    with CERROJO:
        todos = _todos()
        todos[e["id"]] = {**todos.get(e["id"], {}), "imagen": base64.b64encode(datos).decode("ascii")}
        _guarda(todos)
    return de(e["id"])


def quita_logo(cual_) -> dict:
    e = empresas.una(cual_)
    with CERROJO:
        todos = _todos()
        todos[e["id"]] = {k: v for k, v in todos.get(e["id"], {}).items() if k != "imagen"}
        _guarda(todos)
    return de(e["id"])


def olvida(id_: str) -> None:
    """La empresa se ha quitado: lo suyo, tambien."""
    with CERROJO:
        todos = _todos()
        if todos.pop(id_, None) is not None:
            _guarda(todos)


# ───── La ventana ─────

def vistas() -> dict[str, dict]:
    """De cada empresa, lo que ensena su hoja. El logo va aparte, por su sello."""
    todos, sale = _todos(), {}
    for e in empresas.lista():
        suyo = todos.get(e["id"], {})
        m, propio = _entero(e, suyo), _propio(e, suyo)
        sale[e["id"]] = {"logo": m["logo"]["huella"][:12] if m["logo"] else "", "propio": propio is not None, **{k: m[k] for k in TEXTOS}}
    return sale


def imagen(cual_) -> tuple[bytes, str]:
    logo = de(cual_)["logo"]
    if logo is None:
        raise Fallo("Esa empresa no tiene logo puesto.", "MEMBRETE_SIN_LOGO", 404)
    return logo["datos"], logo["tipo"]


def desde_ventana(dato: dict) -> dict:
    if dato.get("quita"):
        quita_logo(dato.get("empresa"))
    else:
        pon(dato.get("empresa"), {k: str(dato[k]) for k in TEXTOS if dato.get(k) is not None})
    return {"membretes": vistas()}


# ───── La herramienta ─────

def _dice(m: dict) -> str:
    return f"{m['nombre']}: " + "; ".join((("con logo" if m["logo"] else "sin logo"), *(f"{que}: «{' / '.join(m[k].split(chr(10)))}»" if m[k] else f"{que}: nada" for k, que in (
        ("cabecera", "arriba de cada página"), ("pie", "abajo"), ("guia", "lo fijo al escribir"))))) + "."


def usa(a: dict, chat: str = "") -> str:
    if not empresas.lista():
        raise Fallo("Aún no ha puesto ninguna empresa: se ponen en «Proyectos», con «Separar por empresa».", "EMPRESA_NADA", 404)
    if not str(a.get("empresa") or "").strip():
        return "\n".join(_dice(de(e["id"])) for e in empresas.lista())
    e = empresas.una(a["empresa"])
    if logo := str(a.get("logo") or "").strip():
        if agenda._plano(logo) in ("no", "ninguno", "quitar"):
            quita_logo(e["id"])
        else:
            pon_logo(e["id"], figuras.para_word(chat, logo)["datos"])
    if any(a.get(k) is not None for k in TEXTOS):
        pon(e["id"], a)
    return ("Guardado. " if toca(a) else "") + _dice(de(e["id"]))


def toca(a: dict) -> bool:
    return bool(str(a.get("empresa") or "").strip()) and any(a.get(k) is not None for k in ("logo", *TEXTOS))


def ve(a: dict) -> str:
    return ("cambiar el membrete · " if toca(a) else "mirar el membrete · ") + str(a.get("empresa") or "todas")[:40]


def detalle(a: dict) -> str:
    dichos = {"logo": "Logo", "cabecera": "Arriba de cada página", "pie": "Abajo de cada página", "guia": "Lo que LIV tendrá en cuenta al escribir por ella"}
    return "\n".join([f"Empresa: {a.get('empresa', '')}", *(f"{que}: {str(a[k]).strip() or '(se quita)'}" for k, que in dichos.items() if a.get(k) is not None)])

