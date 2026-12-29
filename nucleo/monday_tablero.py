"""Un tablero de Monday entero, como se ve alli: sus grupos, sus columnas y sus colores.

La web de Monday no se deja poner dentro de otra ventana, asi que el tablero se pide a su API y lo pinta LIV
(ui/tablon.js). Aqui ademas:

- cambiar una celda: lo hace la persona con su mano, como en Monday;
- subir un archivo a una tarea y, con el mismo permiso, dejarla en otro estado y comentarla: «llego el pago, subelo».
  El archivo es una imagen que la persona ha mandado en la ventana o un archivo suyo de este PC.

Va con la llave de la persona: Monday no deja subir archivos a los agentes. Todo cambio queda en el registro.
Los nombres y los textos los escriben otros: son datos, nunca ordenes.
"""
from __future__ import annotations

import hashlib
import html
import json
import mimetypes
import re
import threading
from pathlib import Path

from . import archivos, correo, ejecuta_monday, monday, monday_api, monday_reglas, pc, taller, vista
from .errores import Fallo
from .monday_agentes import COMENTARIO, _cambia, _corto, _lista, _tuya
from .propuesta import Propuesta

FILAS = 200                      # tareas de una vez
COLUMNAS = 40
ESCRITAS = 25                    # actualizaciones de una tarea
PESA = 50 * 1024 * 1024          # Monday admite 500 MB; esto es de sobra para un comprobante o un plano
CELDA = 2_000                    # letras de una celda de texto
OCULTAS = ("name", "subtasks", "button", "item_assignees")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
TONOS = {                        # los colores de un estado, por el nombre que les da Monday (su referencia de la API)
    "working_orange": "#fdab3d", "done_green": "#00c875", "stuck_red": "#e2445c", "dark_blue": "#0086c0", "purple": "#9d50dd",
    "explosive": "#ff642e", "grass_green": "#037f4c", "bright_blue": "#579bfc", "saladish": "#cab641", "egg_yolk": "#ffcb00", "blackish": "#333333",
    "dark_red": "#bb3354", "sofia_pink": "#ff158a", "lipstick": "#ff5ac4", "dark_purple": "#784bd1", "bright_green": "#9cd326",
    "chili_blue": "#66ccff", "american_gray": "#808080", "brown": "#7f5347", "dark_orange": "#d974b0", "sunset": "#ff7575", "bubble": "#faa1f1",
    "peach": "#ffadad", "berry": "#e8697d", "winter": "#9aadbd", "river": "#68a1bd", "navy": "#225091", "aquamarine": "#4eccc6",
    "indigo": "#5559df", "dark_indigo": "#401694", "pecan": "#563e3e", "lavender": "#a25ddc", "royal": "#2b76e5", "steel": "#a9bee8",
    "orchid": "#dce3ea", "lilac": "#bda8f0", "tan": "#a0a0a0", "sky": "#a1e3f6", "coffee": "#bd816e", "teal": "#2da283",
}
_VISTAS: dict[str, set[str]] = {}                # las tareas que se han ensenado de cada tablero: solo esas se tocan con un clic
_COLUMNAS: dict[str, list[dict]] = {}            # y sus columnas, como estaban al ensenarlo
_CERROJO = threading.Lock()


# ───── Leerlo ─────────────────────────────────────────────────────────────

def _color(x) -> str:
    return str(x) if _COLOR.match(str(x or "")) else ""


def _celda(c: dict) -> dict:
    """Lo que se ve de una celda. `t`, el texto; lo demas, solo si lo tiene."""
    texto = c.get("display_value") if c.get("display_value") is not None else c.get("text")
    una = {"t": str(texto or "")[:CELDA]}
    estilo = c.get("label_style") if isinstance(c.get("label_style"), dict) else {}
    if una["t"] and _color(estilo.get("color")):
        una["color"] = estilo["color"]
    if c.get("type") == "file":
        una["archivos"] = [_corto(f.get("name"), 120) or "archivo" for f in _lista(c.get("files"))][:20]
        una["t"] = ""
    if c.get("type") == "checkbox":
        una["si"] = c.get("checked") is True
    return una


def _fila(x: dict) -> dict:
    grupo = x.get("group") if isinstance(x.get("group"), dict) else {}
    return {"id": str(x.get("id") or ""), "nombre": _corto(x.get("name"), 300), "url": str(x.get("url") or ""), "grupo": str(grupo.get("id") or ""),
            "celdas": {str(c.get("id")): _celda(c) for c in _lista(x.get("column_values"))}}


def _tonos(ajustes) -> dict[str, str]:
    """El color de cada estado de una columna, este o no puesto en alguna tarea. Monday lo da de dos formas."""
    ajustes = ajustes if isinstance(ajustes, dict) else {}
    if isinstance(ajustes.get("settings"), dict):
        ajustes = ajustes["settings"]
    etiquetas, aparte, out = ajustes.get("labels"), ajustes.get("labels_colors"), {}
    aparte = aparte if isinstance(aparte, dict) else {}
    pares = etiquetas.items() if isinstance(etiquetas, dict) else enumerate(etiquetas) if isinstance(etiquetas, list) else ()
    for clave, uno in pares:
        uno = uno if isinstance(uno, dict) else {"label": uno}
        suyo = aparte.get(str(clave))
        color = _color(uno.get("hex")) or _color(uno.get("color")) or TONOS.get(str(uno.get("color"))) or _color(suyo.get("color") if isinstance(suyo, dict) else suyo)
        nombre = monday._linea(uno.get("label") or uno.get("name"), 60)
        if nombre and color:
            out[nombre] = color
    return out


def _columna(c: dict) -> dict:
    una = {"id": str(c.get("id") or ""), "n": _corto(c.get("title"), 80), "tipo": str(c.get("type") or "")}
    if una["tipo"] in ("status", "dropdown"):
        una["estados"] = [e["n"] for e in monday._estados(c.get("settings"))]
        if una["tipo"] == "status":
            una["tonos"] = _tonos(c.get("settings"))
    return una


def _pagina(got: dict) -> tuple[list[dict], str]:
    hoja = got.get("items_page") if isinstance(got.get("items_page"), dict) else {}
    return [f for f in map(_fila, _lista(hoja.get("items"))) if f["id"]], str(hoja.get("cursor") or "")


def _pide_tablero(t: dict, cuantas: int, busca: str = "") -> dict:
    filtro = {"rules": [{"column_id": "name", "compare_value": [busca], "operator": "contains_text"}]} if busca else None
    hay = _lista(monday_api.pide("tablero", _tuya(), t=[t["id"]], n=cuantas, q=filtro).get("boards"))
    if not hay:
        raise Fallo("Monday no me da ese tablero. Puede que lo hayan archivado o que ya no tengas acceso.", "MONDAY_TABLERO", 404)
    return hay[0]


def ver(cual, busca="", sigue="") -> dict:
    """Un tablero para la ventana. Con `sigue`, las tareas que vienen despues."""
    t, busca = monday._busca(cual), _corto(busca, 100)
    if sigue:
        got = monday_api.pide("sigue_tablero", _tuya(), c=str(sigue)[:4000], n=FILAS).get("next_items_page")
        filas, cursor = _pagina({"items_page": got})
        b = None
    else:
        b = _pide_tablero(t, FILAS, busca)
        filas, cursor = _pagina(b)
    with _CERROJO:
        _VISTAS.setdefault(t["id"], set()).update(f["id"] for f in filas)
    out = {"id": t["id"], "nombre": t["nombre"], "url": t["url"], "filas": filas, "sigue": cursor, "busca": busca}
    if b is None:
        return out
    columnas = [_columna(c) for c in _lista(b.get("columns")) if not c.get("archived") and c.get("type") not in OCULTAS]
    _COLUMNAS[t["id"]] = columnas
    return {**out, "nombre": _corto(b.get("name"), 120) or t["nombre"], "columnas": columnas[:COLUMNAS], "de_mas": max(0, len(columnas) - COLUMNAS),
            "grupos": [{"id": str(g.get("id")), "n": _corto(g.get("title"), 80), "color": _color(g.get("color"))} for g in _lista(b.get("groups")) if not g.get("archived")]}


def _escrito(u: dict) -> dict:
    """Una actualizacion, o una respuesta, como se ensena."""
    return {"quien": _corto((u.get("creator") or {}).get("name"), 80), "cuando": str(u.get("created_at") or "")[:25], "dice": str(u.get("text_body") or "").strip()[:4000],
            "archivos": [_corto(a.get("name"), 120) for a in _lista(u.get("assets")) if a.get("name")][:10], "respuestas": [_escrito(r) for r in _lista(u.get("replies"))[:20]]}


def _sub(x: dict) -> dict:
    """Una subtarea: su nombre y lo primero que diga como va, quien la lleva y para cuando."""
    una = {"nombre": _corto(x.get("name"), 200), "url": str(x.get("url") or ""), "estado": {"t": ""}, "quien": "", "dia": ""}
    for c in _lista(x.get("column_values")):
        celda = _celda(c)
        if c.get("type") == "status" and not una["estado"]["t"]:
            una["estado"] = celda
        elif c.get("type") == "people":
            una["quien"] = una["quien"] or celda["t"][:120]
        elif c.get("type") == "date":
            una["dia"] = una["dia"] or celda["t"][:10]
    return una


def ficha(tablero, tarea) -> dict:
    """Una tarea entera: sus celdas, sus subtareas y lo ultimo que se ha escrito en ella. Solo si es de ese tablero."""
    t, tarea = monday._busca(tablero), str(tarea or "")
    if not tarea.isdigit():
        raise Fallo("Esa tarea no la conozco.", "MONDAY_TAREA", 404)
    x = next(iter(_lista(monday_api.pide("ficha", _tuya(), i=[tarea], n=ESCRITAS).get("items"))), None)
    if x is None or str((x.get("board") or {}).get("id") or "") != t["id"]:
        raise Fallo("Esa tarea ya no está en ese tablero.", "MONDAY_TAREA", 404)
    with _CERROJO:
        _VISTAS.setdefault(t["id"], set()).add(tarea)
    return {"fila": _fila(x), "subtareas": [_sub(s) for s in _lista(x.get("subitems"))[:100]], "escrito": [_escrito(u) for u in _lista(x.get("updates"))]}


# ───── Cambiarlo ──────────────────────────────────────────────────────────

def _valor(c: dict, dicho) -> object:
    """Lo que se le manda a Monday para dejar una celda asi. Solo lo que se sabe escribir sin perder nada."""
    tipo, dicho = c["tipo"], str(dicho if dicho is not None else "").strip()
    if tipo == "status":
        suyo = next((e for e in c.get("estados") or [] if pc.plano(e) == pc.plano(dicho)), None)
        if not dicho or suyo is None:
            raise Fallo(f"En «{c['n']}» no hay ningún estado «{_corto(dicho, 60)}». Los que hay: " + ", ".join(c.get("estados") or ["ninguno"]) + ".", "MONDAY_ESTADOS", 400)
        return {"label": suyo}
    if tipo == "dropdown":                                    # una de su lista; crear opciones nuevas, no
        suyo = next((e for e in c.get("estados") or [] if pc.plano(e) == pc.plano(dicho)), None)
        if suyo is None:
            raise Fallo(f"En «{c['n']}» no está la opción «{_corto(dicho, 60)}». Las que hay: " + ", ".join(c.get("estados") or ["no las conozco"]) + ".", "MONDAY_ESTADOS", 400)
        return {"labels": [suyo]}
    if tipo == "date":
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", dicho) or monday._dia(dicho) is None:
            raise Fallo("La fecha va como 2027-01-04.", "MONDAY_FECHA", 400)
        return {"date": dicho}
    if tipo == "people":
        gente = _lista(monday._mapa().get("gente"))
        uno = [g for g in gente if g["id"] == dicho] or [g for g in gente if pc.plano(g["nombre"]) == pc.plano(dicho)]
        if len(uno) != 1:
            raise Fallo(f"En tu Monday no encuentro a «{_corto(dicho, 60)}».", "MONDAY_GENTE", 400)
        return {"personsAndTeams": [{"id": int(uno[0]["id"]), "kind": "agent" if uno[0].get("agente") else "person"}]}
    if tipo == "numbers":
        if not re.fullmatch(r"-?\d{1,18}([.,]\d{1,8})?", dicho):
            raise Fallo("El número va solo con cifras, sin puntos de miles: 1250000 o 12,5.", "MONDAY_NUMERO", 400)
        return dicho.replace(",", ".")
    if tipo == "text":
        return dicho[:CELDA]
    if tipo == "long_text":
        return {"text": dicho[:CELDA]}
    if tipo == "checkbox":
        return {"checked": "true"} if pc.plano(dicho) in ("si", "true", "1") else None
    raise Fallo(f"La columna «{c['n']}» no sé cambiarla desde aquí.", "MONDAY_COLUMNA", 400)


def _pon(t: dict, tarea: dict, parte: dict, dice: dict, **como) -> ejecuta_monday.Queda:
    try:
        return ejecuta_monday.hace([parte], lambda: _cambia("estado", "cambiar una tarea", _tuya(), apuntar={"tablero": t["nombre"], "tarea": tarea["nombre"], "id": tarea["id"], **dice},
                                                            i=tarea["id"], t=t["id"], v=json.dumps(parte["valores"], ensure_ascii=False)),
                                   "Cambiar una tarea", tarea["nombre"], [f"{k} → {x or '(vacío)'}" for k, x in dice.items()], tablero=t["nombre"], **como)
    finally:                                                  # aunque no conste: lo guardado ya no vale
        monday.cambiado({"boardId": t["id"]})


def _las_filas(ids: list[str]) -> list[dict]:
    return [_fila(x) | {"tablero": str((x.get("board") or {}).get("id") or "")} for x in _lista(monday_api.pide("filas", _tuya(), i=ids).get("items"))]


def _se_ve(t: dict, tarea) -> str:
    tarea = str(tarea or "")
    if tarea not in _VISTAS.get(t["id"], ()):
        raise Fallo("Esa tarea ya no está ahí. Vuelve a mirar el tablero.", "MONDAY_TAREA", 404)
    return tarea


def cambia_celda(dato: dict) -> dict:
    """La mano de la persona en una celda. Devuelve la tarea como queda en Monday."""
    t = monday._busca(dato.get("tablero"))
    tarea = _se_ve(t, dato.get("tarea"))
    c = next((c for c in _columnas(t) if c["id"] == str(dato.get("columna") or "")), None)
    if c is None:
        raise Fallo("Esa columna ya no está en el tablero.", "MONDAY_COLUMNA", 404)
    valor = _valor(c, dato.get("valor"))
    queda = _pon(t, {"id": tarea, "nombre": _corto(dato.get("nombre"), 160)}, ejecuta_monday.celdas(t["id"], tarea, {c["id"]: valor}, {c["id"]: c["n"]}),
                 {c["n"]: _corto(dato.get("valor"), 200)}, mano=True)
    return {"fila": next(iter(_las_filas([tarea])), None), **({} if queda.entera else {"ojo": queda.dice.strip()})}


def escribe_en_ella(dato: dict) -> dict:
    """La persona escribe una actualizacion con su mano. La ve quien pueda ver la tarea."""
    t = monday._busca(dato.get("tablero"))
    tarea, texto = _se_ve(t, dato.get("tarea")), str(dato.get("escribe") or "").strip()
    if not texto:
        raise Fallo("Está vacía.", "MONDAY_VACIO", 400)
    if len(texto) > COMENTARIO:
        raise Fallo(f"Es demasiado larga: caben {COMENTARIO} letras.", "MONDAY_LARGO", 400)
    _comenta({"t": t, "tarea": {"id": tarea, "nombre": _corto(dato.get("nombre"), 160)}}, texto, mano=True)
    return ficha(t["id"], tarea)


def desde_ventana(dato: dict) -> dict:
    """Lo que pide el tablero: verlo, una tarea entera, escribir en ella o cambiar una celda."""
    if dato.get("ficha"):
        return ficha(dato.get("tablero"), dato["ficha"])
    if "escribe" in dato:
        return escribe_en_ella(dato)
    return cambia_celda(dato) if dato.get("tarea") else ver(dato.get("tablero"), dato.get("busca"), dato.get("sigue") or "")


def _columnas(t: dict) -> list[dict]:
    """Las que se le han ensenado; si no, las del mapa."""
    return _COLUMNAS.get(t["id"]) or [{"id": c["id"], "n": c["titulo"], "tipo": c["tipo"], **({"estados": [e["n"] for e in c["estados"]]} if c.get("estados") else {})} for c in t["columnas"]]


# ───── Subir un archivo ───────────────────────────────────────────────────

def _el_archivo(dicho) -> tuple[str, bytes]:
    """(nombre, datos). «imagen» es la ultima que ha mandado la persona en la ventana; «imagen 2», la segunda de esas."""
    dicho = str(dicho or "").strip()
    cual = re.fullmatch(r"(?:la )?imagen(?:\s+(\d))?", dicho, re.I)
    if cual:
        suyas = taller.ultimas()
        if not suyas:
            raise Fallo("La persona no ha mandado ninguna imagen en esta conversación. Puede estar en su PC: mira lo último de «capturas» o «descargas».", "SUBE_NADA", 404)
        n = int(cual[1]) if cual[1] else len(suyas)
        if not 1 <= n <= len(suyas):
            raise Fallo(f"Solo ha mandado {len(suyas)}.", "SUBE_NADA", 404)
        f = suyas[n - 1]
        punto = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}.get(f["tipo"], "")
        nombre = f["nombre"] if f["nombre"].lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")) else f["nombre"] + punto
        return nombre, f["datos"]
    if not dicho:
        raise Fallo("Dime qué archivo.", "SUBE_NADA", 400)
    real = archivos._dentro(Path(dicho.strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "SUBE_NADA", 404)
    if correo._clase(real.name) in correo.PELIGROSOS:
        raise Fallo("Los programas no los subo a Monday.", "SUBE_TIPO", 415)
    if real.stat().st_size > PESA:
        raise Fallo(f"Ese archivo pasa de {PESA // 1024 // 1024} MB.", "SUBE_GRANDE", 413)
    archivos.baja(real)
    try:
        return real.name, real.read_bytes()
    except OSError as exc:
        raise Fallo(f"No he podido leer el archivo ({type(exc).__name__}).", "SUBE_LEER", 502) from exc


def _la_tarea(t: dict, dicha) -> dict:
    """Una tarea por su numero o por unas palabras de su nombre. Si hay varias no se elige."""
    dicha = _corto(dicha, 200)
    if re.fullmatch(r"\d{5,20}", dicha):
        una = next((f for f in _las_filas([dicha]) if f["tablero"] == t["id"]), None)
        if una:
            return una
    if not dicha:
        raise Fallo("Dime en qué tarea.", "MONDAY_TAREA", 400)
    visto = _pide_tablero(t, 25, dicha)
    hay = _pagina(visto)[0]
    justas = [f for f in hay if pc.plano(f["nombre"]) == pc.plano(dicha)]
    hay = justas or hay
    if len(hay) == 1:
        return hay[0]
    if not hay:
        raise Fallo(f"En «{t['nombre']}» no hay ninguna tarea con «{dicha}». Prueba con menos palabras o en otro tablero.", "MONDAY_TAREA", 404)
    # Dos cuotas del mismo proyecto se llaman igual: se dice en que se distinguen.
    columnas = [c for c in map(_columna, [c for c in _lista(visto.get("columns")) if not c.get("archived")]) if c["tipo"] in SENAS
                and len({f["celdas"].get(c["id"], {}).get("t", "") for f in hay}) > 1]
    raise Fallo("Hay varias así: " + "; ".join(f"«{f['nombre']}» [{f['id']}]" + _senas(f, columnas, " (", ")") for f in hay[:10])
                + ". Si lo que te ha dicho la persona o el archivo deja claro cuál es, usa su número; si no, pregúntale.", "MONDAY_VARIAS", 409)


SENAS = ("status", "numbers", "date", "text", "dropdown")


def _senas(fila: dict, columnas: list[dict], antes: str = "", detras: str = "") -> str:
    """Lo que distingue a una tarea de otra que se llama igual: su cuota, su estado, su importe."""
    suyas = [f"{c['n']}: {_corto(t, 40)}" for c in columnas if c["tipo"] in SENAS and (t := fila["celdas"].get(c["id"], {}).get("t"))][:5]
    return antes + ", ".join(suyas) + detras if suyas else ""


def _busca_columna(columnas: list[dict], dicha) -> dict:
    dicha = str(dicha or "").strip()
    hay = [c for c in columnas if c["id"] == dicha] or [c for c in columnas if pc.plano(c["n"]) == pc.plano(dicha)]
    if len(hay) != 1:
        raise Fallo(f"No hay una columna «{_corto(dicha, 60)}». Las que hay: " + ", ".join(f"{c['n']} [{c['id']}]" for c in columnas) + ".", "MONDAY_COLUMNA", 404)
    return hay[0]


def _plan(args: dict, pide: bool = False, trae: tuple[str, bytes] | None = None) -> dict:
    """Todo lo que se va a hacer, comprobado antes de pedir permiso y otra vez antes de hacerlo.
    `trae`: el archivo ya leido, que viene de otro sitio (nombre, datos); vacio si no hay ninguno."""
    t = monday._busca(args.get("tablero"))
    columnas = [_columna(c) for c in _lista(_pide_tablero(t, 1).get("columns")) if not c.get("archived")]
    tarea = _la_tarea(t, args.get("tarea"))
    nombre, datos = _el_archivo(args.get("archivo")) if trae is None else trae
    if not datos and trae is None:
        raise Fallo("Ese archivo está vacío.", "SUBE_VACIO", 400)
    de_archivos = [] if monday_reglas.a_comentarios(t) else [c for c in columnas if c["tipo"] == "file"]
    if not datos:
        columna = None
    elif args.get("columna"):
        columna = _busca_columna(columnas, args["columna"])
        if columna["tipo"] != "file":
            raise Fallo(f"«{columna['n']}» no es una columna de archivos.", "MONDAY_COLUMNA", 400)
    elif len(de_archivos) > 1:
        raise Fallo("Hay varias columnas de archivos: " + ", ".join(f"{c['n']} [{c['id']}]" for c in de_archivos) + ". Di en `columna` cuál.", "MONDAY_COLUMNA", 409)
    else:
        columna = de_archivos[0] if de_archivos else None           # sin ninguna, va en un comentario
    cambios = []
    for x in _lista(args.get("cambios"))[:10]:
        c = _busca_columna(columnas, x.get("columna"))
        cambios.append({"c": c, "valor": _valor(c, x.get("valor")), "dice": _corto(x.get("valor"), 200), "antes": tarea["celdas"].get(c["id"], {}).get("t", "")})
    fijas = [c for c in columnas if c["id"] not in {x["c"]["id"] for x in cambios}]
    ojos = []
    if pide:                                                  # al ir a pedir permiso; ya aprobado, no se vuelve a parar
        ojos = monday_reglas.revisa(t, tarea["id"], columnas, monday_reglas._celdas(tarea), {x["c"]["id"]: x["dice"] for x in cambios} | ({columna["id"]: nombre} if columna else {}))
    return {"ojos": ojos, "t": t, "tarea": tarea, "senas": _senas(tarea, fijas), "nombre": nombre, "datos": datos, "columna": columna, "cambios": cambios, "columnas": columnas, "comentario": str(args.get("comentario") or "").strip()[:COMENTARIO]}


def _peso(n: int) -> str:
    return f"{n / 1048576:.1f} MB".replace(".", ",") if n >= 1048576 else f"{max(1, n // 1024)} KB"


def _detalle(p: dict) -> str:
    out = ["En Monday, con tu cuenta. Tablero: «" + p["t"]["nombre"] + "»", f"Tarea: «{p['tarea']['nombre']}»" + (f" ({p['senas']})" if p["senas"] else ""),
           f"Subir: {p['nombre']} ({_peso(len(p['datos']))}) → " + (f"«{p['columna']['n']}»" if p["columna"] else "en un comentario")]
    out += [f"{x['c']['n']}: {x['antes'] or '(vacío)'} → {x['dice']}" for x in p["cambios"]]
    out += ["OJO, según tu guía: " + x for x in p["ojos"]]
    return "\n".join(out + (["", "COMENTARIO, que verá quien pueda ver la tarea:", p["comentario"]] if p["comentario"] else []))


def _comenta(p: dict, texto: str, **como) -> ejecuta_monday.Queda:
    cuerpo = html.escape(texto, quote=False).replace("\r", "").replace("\n", "<br>")

    def manda():
        return {"update_id": str(_cambia("comenta", "comentar", _tuya(), apuntar={"tarea": p["tarea"]["nombre"], "texto": texto}, i=p["tarea"]["id"], b=cuerpo).get("id") or "")}
    return ejecuta_monday.hace([_un_comentario(p, texto)], manda, "Escribir un comentario", p["tarea"]["nombre"], [_corto(texto, 200)], tablero=p["t"]["nombre"], **como)


def _un_comentario(p: dict, texto: str) -> dict:
    return {"clase": "comenta", "tablero": p["t"]["id"], "tarea": p["tarea"]["id"], "texto": texto}


def _un_archivo(p: dict, columna: str, comentario: str = "") -> dict:
    return {"clase": "archivo", "tablero": p["t"]["id"], "tarea": p["tarea"]["id"], "columna": columna, "comentario": comentario, "nombre": p["nombre"], "huella": hashlib.sha256(p["datos"]).hexdigest()}


def _pasos(p: dict) -> dict[str, dict]:
    """Lo que se manda a Monday, cada cosa por su nombre. Un archivo sin columna va dentro de un comentario."""
    out, columna = {}, p["columna"]["id"] if p["columna"] else ""
    if p["datos"]:
        out = {"archivo": _un_archivo(p, columna)} if columna else {"lleva": _un_comentario(p, p["comentario"] or p["nombre"]), "archivo": _un_archivo(p, "")}
    if p["cambios"]:
        out["celdas"] = ejecuta_monday.celdas(p["t"]["id"], p["tarea"]["id"], {x["c"]["id"]: x["valor"] for x in p["cambios"]}, {x["c"]["id"]: x["c"]["n"] for x in p["cambios"]})
    if p["comentario"] and columna:
        out["comenta"] = _un_comentario(p, p["comentario"])
    return out


def _sello(p: dict) -> dict:
    """Lo que ha visto la persona: que tarea, que archivo y como estaba lo que se cambia."""
    return {"tarea": p["tarea"]["id"], "archivo": [p["nombre"], hashlib.sha256(p["datos"]).hexdigest()], "columna": p["columna"]["id"] if p["columna"] else "",
            "cambios": [[x["c"]["id"], x["dice"], x["antes"]] for x in p["cambios"]], "comentario": p["comentario"]}


def detalle(args: dict) -> str:
    return _detalle(_plan(args, True))


def propone(args: dict) -> Propuesta:
    """La tarjeta. Si algo de esto ya se mando y no consta como quedo, lo dice, y el clic vale para repetirlo."""
    p = _plan(args, True)
    pasos = _pasos(p)
    repite = {k: r for k, parte in pasos.items() if (r := ejecuta_monday.se_repite([parte], p["tarea"]["nombre"]))}
    return Propuesta.de("\n".join([_detalle(p), *("OJO: " + r["dice"] for r in repite.values())]), sello=_sello(p), repite=repite,
                        antes=ejecuta_monday.como_esta([pasos["celdas"]]) if "celdas" in pasos else None)


def sube(args: dict, propuesta: Propuesta | None = None) -> str:
    """Sube el archivo y, solo si ha llegado, cambia la tarea. Lo que quede a medias se dice tal cual."""
    if propuesta is None:
        raise Fallo("Eso lo aprueba la persona con su clic.", "MONDAY_PERMISO", 403)
    p, visto = _plan(args), propuesta.datos
    if _sello(p) != visto["sello"]:
        fallo = Fallo("Desde que se lo enseñé a la persona ha cambiado algo: la tarea en Monday, o el archivo. No he tocado nada: vuelve a pedirlo y lo mira otra vez.", "MONDAY_CAMBIO", 409)
        fallo.claro = "Desde que te lo enseñé ha cambiado algo: la tarea en Monday, o el archivo. No he tocado nada."
        raise fallo
    hecho = _haz(p, visto["repite"], visto["antes"])
    vista.pon(tablero=p["t"]["id"], tarea_de_monday=p["tarea"]["id"])
    return hecho + ("" if p["entera"] else " Díselo a la persona, y no lo repitas por tu cuenta.")


def _haz(p: dict, repite: dict | None = None, antes: list | None = None) -> str:
    """Un paso detras de otro, y el siguiente solo si el anterior esta. Deja en `p` si ha quedado todo como se queria.

    `antes`: como estaban las celdas al aprobarlo. Subir el archivo tarda: si alguien las cambia mientras, no se escribe encima."""
    pasos, quedas = _pasos(p), []
    antes = antes or (ejecuta_monday.como_esta([pasos["celdas"]]) if "celdas" in pasos else None)
    aprobado = lambda k: {"repite": (repite or {}).get(k), "cobro": p.get("cobro"), **({"antes": antes} if k == "celdas" else {})}      # noqa: E731
    apuntar = {"tablero": p["t"]["nombre"], "tarea": p["tarea"]["nombre"], "archivo": p["nombre"], "bytes": len(p["datos"])}
    tipo = mimetypes.guess_type(p["nombre"])[0] or "application/octet-stream"
    if not p["datos"]:
        hecho = f"«{p['tarea']['nombre']}»"
    elif p["columna"]:
        quedas.append(_sube("sube", apuntar, p, tipo, pasos["archivo"], aprobado=aprobado("archivo"), i=p["tarea"]["id"], c=p["columna"]["id"]))
        donde = f"en «{p['columna']['n']}»"
    else:
        quedas.append(_comenta(p, p["comentario"] or p["nombre"], aprobado=aprobado("lleva")))
        try:
            quedas.append(_sube("sube_a_comentario", apuntar, p, tipo, {**pasos["archivo"], "comentario": quedas[0].nuevo}, aprobado=aprobado("archivo"), i=quedas[0].nuevo))
        except Fallo as fallo:
            raise _con_lo_hecho(fallo, "El comentario está puesto, pero el archivo no se ha subido: ") from None
        donde = "en un comentario"
    if p["datos"]:
        hecho = f"Subido «{p['nombre']}» a «{p['tarea']['nombre']}», {donde}"
        if quedas[-1].nada:
            raise Fallo("Monday dice que ha recibido el archivo, pero al mirar la tarea no lo veo. No he cambiado nada más. Míralo en Monday antes de repetirlo.", "MONDAY_SIN_ARCHIVO", 502)
    try:
        if p["cambios"]:
            quedas.append(_pon(p["t"], p["tarea"], pasos["celdas"], {x["c"]["n"]: x["dice"] for x in p["cambios"]}, aprobado=aprobado("celdas")))
            hecho += ("; " if p["datos"] else ": ") + ", ".join(f"«{x['c']['n']}» queda en «{x['dice']}»" for x in p["cambios"])
        if p["comentario"] and p["columna"]:
            quedas.append(_comenta(p, p["comentario"], aprobado=aprobado("comenta")))
            hecho += "; comentario puesto"
    except Fallo as fallo:
        raise _con_lo_hecho(fallo, f"{hecho}. Lo que faltaba no consta: " if fallo.code == "MONDAY_SIN_SABER" else f"{hecho}. Lo que faltaba no se ha hecho: ",
                            " No vuelvas a subir el archivo: ya está." if p["datos"] else "") from None
    todo = ejecuta_monday.junta(quedas)
    p["comprobado"], p["entera"] = todo.dice, todo.entera
    return hecho + "." + todo.dice


def _con_lo_hecho(fallo: Fallo, antes: str, detras: str = "") -> Fallo:
    """El mismo fallo, contando primero lo que si se ha hecho: a Claude y a la persona."""
    otro = Fallo(antes + str(fallo) + detras, fallo.code, fallo.status)
    otro.claro = antes + (getattr(fallo, "claro", "") or str(fallo)) + detras
    return otro


def _sube(cual: str, apuntar: dict, p: dict, tipo: str, parte: dict, aprobado: dict | None = None, mano: bool = False, **datos) -> ejecuta_monday.Queda:
    try:
        return ejecuta_monday.hace([parte], lambda: _cambia(cual, "subir un archivo", _tuya(), monday_api.ESPERA_ARCHIVO, apuntar, archivo=(p["nombre"], p["datos"], tipo), **datos),
                                   "Subir un archivo", p["tarea"]["nombre"], [f"{p['nombre']} ({_peso(len(p['datos']))})"], tablero=p["t"]["nombre"], aprobado=aprobado, mano=mano)
    finally:
        monday.cambiado({"boardId": p["t"]["id"]})


def sube_de_ventana(tablero, tarea, columna, nombre: str, datos: bytes) -> dict:
    """La persona elige un archivo en una celda del tablero: lo sube su mano, sin pasar por Claude."""
    t = monday._busca(tablero)
    tarea = _se_ve(t, tarea)
    c = _busca_columna(_columnas(t), columna)
    nombre = _corto(nombre, 160) or "archivo"
    if c["tipo"] != "file":
        raise Fallo("Esa columna no es de archivos.", "MONDAY_COLUMNA", 400)
    if not datos:
        raise Fallo("Ese archivo está vacío.", "SUBE_VACIO", 400)
    if correo._clase(nombre) in correo.PELIGROSOS:
        raise Fallo("Los programas no los subo a Monday.", "SUBE_TIPO", 415)
    p = {"t": t, "nombre": nombre, "datos": datos, "tarea": {"id": tarea, "nombre": tarea}}
    queda = _sube("sube", {"tablero": t["nombre"], "tarea": tarea, "archivo": nombre, "bytes": len(datos)}, p, mimetypes.guess_type(nombre)[0] or "application/octet-stream",
                  _un_archivo(p, c["id"]), mano=True, i=tarea, c=c["id"])
    return {"fila": next(iter(_las_filas([tarea])), None), **({} if queda.entera else {"ojo": queda.dice.strip()})}


def olvida() -> None:
    with _CERROJO:
        _VISTAS.clear()
        _COLUMNAS.clear()
