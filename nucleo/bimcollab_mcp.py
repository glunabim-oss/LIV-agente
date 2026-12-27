"""El servidor MCP de BIMcollab: leer los proyectos y las incidencias de un espacio, para LIV.

    proyectos       los proyectos de la persona
    opciones        los estados, tipos, prioridades, hitos y equipo de un proyecto
    resumen         como va: por estado, por persona, vencidas y sin mover
    incidencias     la lista, filtrada
    incidencia      una, con sus comentarios, sus vistas y los objetos que senala (con su GUID de IFC)
    foto            la captura de una incidencia
    bajar_bcf       unas incidencias en un archivo BCF, para cruzarlas con los modelos (pide permiso en LIV)

En BIMcollab solo se lee. Su API si deja escribir, pero nadie ha podido probarlo con una cuenta, y al cambiar
una incidencia lo que no se manda se pierde. Lo que haya que contestar sale por un archivo BCF que la persona
revisa e importa ella.

Las respuestas se leen sin fiarse de como vienen escritos los campos: sus propias paginas dan a veces `guid` y a
veces `globalId`, `project_id` y `projectId`. Aqui se comparan sin guiones ni mayusculas.

Tambien vale para otros asistentes: es un servidor MCP normal, por stdio.
"""
from __future__ import annotations

import datetime as dt
import http.client
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import archivos, bcf, bimcollab, correo, medida, pc
from .errores import Fallo

ESPERA = 40                       # segundos por peticion
PLAZO = 100                       # por lista entera
FRESCO = 120                      # segundos que vale una lista ya bajada
JSON_CABE = 40 * 1024 * 1024
FOTO_CABE = 3_500_000
HOJA = 200                        # incidencias por peticion
QUIETA = 14                       # dias sin un cambio para decir que esta parada
A_LA_VEZ = 6                      # incidencias que se bajan a la vez: ellos admiten cien peticiones por segundo
BCF_CABEN = 60                    # incidencias por archivo: cada una son varias peticiones y una imagen
CERRADA = re.compile(r"\b(closed|cerrad[ao]s?)\b")      # «Resolved» no es cerrada: espera el visto bueno
RESUELTA = re.compile(r"\b(resolved|resuelt[ao]s?)\b")   # y tampoco esta vencida: ya la han contestado
IMAGENES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"))
_GUARDADO: dict[str, tuple[float, list]] = {}
_CERROJO = threading.RLock()


# ───── Hablar con BIMcollab ─────────────────────────────────────────

def _llano(dato):
    """El mismo dato con los nombres de los campos sin guiones ni mayusculas. Los campos propios de cada
    empresa se quedan como los escribieron: esos nombres los lee una persona."""
    if isinstance(dato, dict):
        sale = {}
        for k, v in dato.items():
            clave = str(k).replace("_", "").lower()
            sale[clave] = v if clave == "customfields" else _llano(v)
        return sale
    return [_llano(v) for v in dato] if isinstance(dato, list) else dato


def _de(dato, *nombres, si_no=""):
    for n in nombres:
        if isinstance(dato, dict) and dato.get(n) not in (None, ""):
            return dato[n]
    return si_no


def _porque(exc: urllib.error.HTTPError) -> Fallo:
    try:
        dicho = json.loads(exc.read(100_000).decode("utf-8", "replace"))
    except (OSError, ValueError):
        dicho = {}
    suyo = " ".join(str(dicho.get("message") or "").split())[:200] if isinstance(dicho, dict) else ""
    dice = f" Dice: «{suyo}»." if suyo else ""
    if exc.code == 403:
        return Fallo("BIMcollab no te deja ver eso: mira tu papel en ese proyecto." + dice, "BIMCOLLAB_PERMISO", 403)
    if exc.code == 404:
        return Fallo("BIMcollab no encuentra eso." + dice, "BIMCOLLAB_NADA", 404)
    if exc.code == 429:
        return Fallo("BIMcollab pide ir más despacio. Espera un minuto y vuelve a pedirlo.", "BIMCOLLAB_DESPACIO", 429)
    return Fallo(f"BIMcollab ha contestado con un error {exc.code}." + dice, "BIMCOLLAB_ERROR", 502)


def _pide(ruta: str, tope: int, acepta: str = "application/json", **busca) -> tuple[bytes, dict]:
    """Una peticion GET, siempre GET, a su espacio y a ningun otro sitio."""
    url = f"{bimcollab.base()}/bcf/{bimcollab.VERSION}{ruta}" + ("?" + urllib.parse.urlencode(busca) if busca else "")
    otra, pausa = False, 1
    while True:
        pedido = urllib.request.Request(url, headers={"Accept": acepta, "User-Agent": "LIV", "Authorization": "Bearer " + bimcollab.acceso(otra)})
        try:
            with bimcollab._abre(pedido, ESPERA) as papel:
                crudo = medida.trae(papel, tope, "BIMcollab")
                if len(crudo) > tope:
                    raise Fallo("La respuesta de BIMcollab es demasiado grande.", "BIMCOLLAB_GRANDE", 502)
                return crudo, {k.lower(): v for k, v in papel.headers.items()}
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and not otra:       # la llave de una hora ha dejado de valer antes de tiempo
                otra = True
                continue
            if exc.code == 401:
                bimcollab.olvida_permiso()         # si no, «Conectar» volveria a probar el mismo y no abriria el navegador
                raise Fallo("BIMcollab no acepta el permiso. Pulsa «Conectar» otra vez en «Conexiones».", "BIMCOLLAB_CADUCA", 401) from None
            if exc.code == 429 and pausa <= 4:     # 1, 2 y 4 segundos, como piden ellos
                time.sleep(pausa)
                pausa *= 2
                continue
            raise _porque(exc) from None
        except (OSError, http.client.HTTPException) as exc:
            raise Fallo(f"No he podido llegar a BIMcollab ({type(getattr(exc, 'reason', exc)).__name__}).", "BIMCOLLAB_RED", 502) from None


def _json(ruta: str, **busca):
    crudo, cabeza = _pide(ruta, JSON_CABE, **busca)
    try:
        return _llano(json.loads(crudo.decode("utf-8-sig") or "null")), cabeza
    except ValueError:
        raise Fallo("BIMcollab no ha contestado lo que se esperaba.", "BIMCOLLAB_RARO", 502) from None


def _filas(dato) -> list[dict]:
    if not isinstance(dato, list):
        raise Fallo("BIMcollab no ha contestado lo que se esperaba.", "BIMCOLLAB_RARO", 502)
    return [d for d in dato if isinstance(d, dict)]


def _guid(dato) -> str:
    return str(_de(dato, "guid", "globalid", "commentguid", "topicguid"))


def _una_vez(ruta: str) -> list[dict]:
    """Una lista corta (proyectos, comentarios, vistas), que se recuerda un par de minutos."""
    clave = bimcollab.base() + ruta
    hay = _GUARDADO.get(clave)
    if not hay or time.monotonic() - hay[0] > FRESCO:             # sin cerrojo: al hacer un BCF se bajan varias a la vez
        hay = (time.monotonic(), _filas(_json(ruta)[0]))
        with _CERROJO:
            _GUARDADO[clave] = hay
    return hay[1]


def _temas(proyecto: str) -> list[dict]:
    """Todas las incidencias de un proyecto, hoja a hoja. Enteras o ninguna: con media lista los numeros enganan.

    No dicen cuantas dan por hoja como mucho: se sigue hasta tener las que dicen que hay, o hasta que no venga
    ninguna nueva."""
    ruta = _ruta(proyecto) + "/topics"
    clave = bimcollab.base() + ruta
    with _CERROJO:
        hay = _GUARDADO.get(clave)
        if hay and time.monotonic() - hay[0] < FRESCO:
            return hay[1]
        suyas, trae, limite = {}, 0, time.monotonic() + PLAZO
        while True:
            dato, cabeza = _json(ruta, **{"$top": HOJA, "$skip": trae})
            hoja = _filas(dato)
            nuevas = {_guid(t): t for t in hoja if _guid(t) and _guid(t) not in suyas}
            suyas.update(nuevas)
            trae += len(hoja)
            total = str(cabeza.get("api-result-totalcount") or "")
            if not nuevas or (total.isdigit() and trae >= int(total)):
                break
            if time.monotonic() > limite:
                raise Fallo(f"Ese proyecto tiene muchas incidencias y no ha dado tiempo a traerlas todas (iba por {trae}). No te doy la mitad, "
                            "porque los números no cuadrarían.", "BIMCOLLAB_LENTO", 504)
        if total.isdigit() and len(suyas) < int(total):
            raise Fallo(f"BIMcollab dice que hay {total} incidencias y solo ha dado {len(suyas)}. No te doy números que no cuadran: vuelve a pedirlo.",
                        "BIMCOLLAB_MEDIAS", 502)
        _GUARDADO[clave] = (time.monotonic(), list(suyas.values()))
        return _GUARDADO[clave][1]


def _ruta(proyecto: str, tema: str = "", *mas) -> str:
    trozos = ["projects", proyecto] + (["topics", tema] if tema else []) + list(mas)
    return "/" + "/".join(urllib.parse.quote(str(t), safe="") for t in trozos)


# ───── Proyectos y opciones ─────────────────────────────────────────

def _limpio(dato: dict) -> dict:
    return {k: v for k, v in dato.items() if v not in (None, "", [], {})}


def _momento(texto) -> dt.datetime | None:
    try:
        cuando = dt.datetime.fromisoformat(str(texto or ""))
    except ValueError:
        return None
    return cuando if cuando.tzinfo else cuando.replace(tzinfo=dt.timezone.utc)


def _dia(texto) -> str:
    cuando = _momento(texto)
    if cuando is None:
        return ""
    return str(texto)[:10] if len(str(texto)) == 10 else cuando.astimezone().date().isoformat()


def _fecha(texto) -> str:
    """Un dia del calendario (un plazo, el inicio de una obra). Lo mandan como medianoche en Londres: pasado a la hora de
    Chile seria el dia de antes."""
    cuando = _momento(texto)
    if cuando is None:
        return ""
    return (cuando if cuando.time() == dt.time(0) else cuando.astimezone()).date().isoformat()


def _proyecto(dicho) -> dict:
    """El proyecto que se dice: por su nombre o por su identificador."""
    todos = [p for p in _una_vez("/projects") if _de(p, "projectid", "guid", "globalid")]
    busca = pc.plano(str(dicho or "")).strip()
    if not busca:
        raise Fallo("Falta decir qué proyecto. Los que hay, con `proyectos`.", "BIMCOLLAB_PROYECTO", 400)
    nombre = lambda p: pc.plano(str(_de(p, "name")))      # noqa: E731
    for vale in (lambda p: str(_de(p, "projectid", "guid", "globalid")) == str(dicho).strip(), lambda p: nombre(p) == busca,
                 lambda p: all(t in nombre(p) for t in busca.split())):
        suyos = [p for p in todos if vale(p)]
        if len(suyos) == 1:
            return {"id": str(_de(suyos[0], "projectid", "guid", "globalid")), "nombre": str(_de(suyos[0], "name"))}
        if suyos:
            raise Fallo("Hay varios proyectos así: " + "; ".join(str(_de(p, "name"))[:80] for p in suyos[:8]) + ". Di cuál.", "BIMCOLLAB_PROYECTO", 409)
    raise Fallo(f"No veo ningún proyecto «{str(dicho)[:60]}» en tu cuenta. Mira los que hay con `proyectos`.", "BIMCOLLAB_PROYECTO", 404)


def proyectos() -> dict:
    _GUARDADO.pop(bimcollab.base() + "/projects", None)          # se pregunta de verdad: con esto se comprueba el permiso
    todos = [_limpio({
        "nombre": _de(p, "name"), "id": _de(p, "projectid", "guid", "globalid"), "descripcion": str(_de(p, "description"))[:200],
        "empieza": _fecha(_de(p, "startdate")), "acaba": _fecha(_de(p, "enddate")), "tu_papel": _de(p, "role")}) for p in _una_vez("/projects")]
    n = medida.caben(todos, {}, len(todos))
    return {"espacio": bimcollab.base()[8:], "cuantos": len(todos),
            **({"quedan": len(todos) - n, "ojo": "No caben todos: pide uno por su nombre."} if n < len(todos) else {}), "proyectos": todos[:n]}


def _extensiones(proyecto: str) -> dict:
    ruta = _ruta(proyecto, "", "extensions")
    clave = bimcollab.base() + ruta
    with _CERROJO:
        hay = _GUARDADO.get(clave)
        if not hay or time.monotonic() - hay[0] > FRESCO:
            dato = _json(ruta)[0]
            hay = _GUARDADO[clave] = (time.monotonic(), dato if isinstance(dato, dict) else {})
        return hay[1]


def _equipo(ext: dict) -> list[dict]:
    return [m for m in ext.get("teammembers") or [] if isinstance(m, dict) and m.get("isdeleted") is not True]


def _campos_de(ext: dict) -> list[dict]:
    """Los campos propios del proyecto: su numero, su nombre y, si son una lista, que quiere decir cada valor."""
    sale = []
    for c in ext.get("fields") or ext.get("customfields") or []:
        if isinstance(c, dict) and _de(c, "label", "customlabel", "name"):
            valores = {str(_de(v, "value", "index", "id", "fieldvalue")): str(_de(v, "label", "displayname", "name")) for v in c.get("values") or []
                       if isinstance(v, dict)}
            sale.append({"n": str(_de(c, "index", "fieldindex", "id")), "nombre": str(_de(c, "label", "customlabel", "name")), "valores": valores})
    return sale


def _con_nombre(campos, ext: dict) -> dict:
    """Los campos propios de una incidencia, con su nombre. El que no se sepa cual es, con su numero y dicho."""
    sale, suyos = {}, {c["n"]: c for c in _campos_de(ext)}
    for k, v in (campos or {}).items() if isinstance(campos, dict) else []:
        c, valor = suyos.get(str(k)), str(v)
        if valor in ("", "None"):
            continue
        sale[c["nombre"] if c else f"campo {k} (sin nombre)" if str(k).isdigit() else str(k)] = medida.corta((c["valores"].get(valor) if c else "") or valor, 400)
    return sale


def opciones(proyecto) -> dict:
    """Lo que se puede poner en una incidencia de ese proyecto."""
    suyo = _proyecto(proyecto)
    ext = _extensiones(suyo["id"])
    gente = [_limpio({"nombre": _de(m, "name"), "correo": _de(m, "email"), "papel": _de(m, "role"),
                      "empresa": _de(m.get("company"), "name")}) for m in _equipo(ext)]
    return _limpio({"proyecto": suyo["nombre"], "estados": ext.get("topicstatus") or ext.get("issuestatuses"), "tipos": ext.get("topictype") or ext.get("issuetypes"),
                    "prioridades": ext.get("priority") or ext.get("issuepriorities"), "hitos": ext.get("stage") or ext.get("stages"),
                    "etiquetas": ext.get("topiclabel") or ext.get("issuelabels"), "campos_propios": [c["nombre"] for c in _campos_de(ext)],
                    "equipo": gente or ext.get("useridtype") or ext.get("teammemberids")})


# ───── Incidencias ────────────────────────────────────────────────

def _todas(proyecto: str) -> list[dict]:
    try:
        nombres = {str(_de(m, "email")).lower(): str(_de(m, "name")) for m in _equipo(_extensiones(proyecto))}
    except Fallo as fallo:                         # los nombres ayudan, pero no hacen falta
        if fallo.code not in ("BIMCOLLAB_PERMISO", "BIMCOLLAB_NADA"):
            raise
        nombres = {}
    quien, hoy, sale = (lambda v: nombres.get(str(v).lower()) or str(v)), dt.date.today().isoformat(), []
    for t in _temas(proyecto):
        estado, vence = str(_de(t, "topicstatus", "status")), _fecha(_de(t, "duedate"))
        cerrada = bool(CERRADA.search(pc.plano(estado))) if estado else None
        fechas = [m for m in (_momento(_de(t, k)) for k in ("creationdate", "created", "modifieddate", "modified", "commentsmodifieddate", "commentsmodified")) if m]
        etiquetas = t.get("labels")
        sale.append({
            "guid": _guid(t), "numero": str(_de(t, "index")), "titulo": medida.corta(_de(t, "title"), 200), "estado": estado or "desconocido", "cerrada": cerrada,
            "tipo": str(_de(t, "topictype", "type")), "prioridad": str(_de(t, "priority")), "asignada": quien(_de(t, "assignedto")), "correo": str(_de(t, "assignedto")),
            "hito": str(_de(t, "stage")), "area": str(_de(t, "area")), "etiquetas": [str(e) for e in etiquetas] if isinstance(etiquetas, list) else [],
            "vence": vence, "vencida": bool(vence and vence < hoy and cerrada is not True and not RESUELTA.search(pc.plano(estado))), "creada": _dia(_de(t, "creationdate", "created")),
            "la_creo": quien(_de(t, "creationauthor", "creator")), "movida": max(fechas).astimezone().date().isoformat() if fechas else ""})
    return sale


def _cuentas(filas, campo: str, tope: int = 12) -> dict:
    suma = Counter(str(f.get(campo) or "(sin dato)") for f in filas)
    sale = dict(suma.most_common(tope))
    if len(suma) > tope:
        sale["(otros)"] = sum(suma.values()) - sum(sale.values())
    return sale


def resumen(proyecto) -> dict:
    suyo = _proyecto(proyecto)
    filas, hoy = _todas(suyo["id"]), dt.date.today()
    abiertas = [f for f in filas if f["cerrada"] is not True]
    hace = lambda dias: (hoy - dt.timedelta(days=dias)).isoformat()      # noqa: E731
    return {"proyecto": suyo["nombre"], "fecha": hoy.isoformat(), "incidencias": len(filas), "sin_cerrar": len(abiertas), "cerradas": len(filas) - len(abiertas),
            "vencidas": sum(f["vencida"] for f in filas),
            "resueltas_fuera_de_plazo": sum(bool(f["vence"]) and f["vence"] < hoy.isoformat() and bool(RESUELTA.search(pc.plano(f["estado"]))) for f in filas),
            "sin_fecha_limite": sum(not f["vence"] for f in abiertas),
            f"sin_mover_en_{QUIETA}_dias": sum(bool(f["movida"]) and f["movida"] < hace(QUIETA) for f in abiertas),
            "creadas_en_7_dias": sum(f["creada"] >= hace(7) for f in filas if f["creada"]), "por_estado": _cuentas(filas, "estado", 20),
            **{f"sin_cerrar_por_{n}": _cuentas(abiertas, c) for n, c in (("asignada", "asignada"), ("tipo", "tipo"), ("prioridad", "prioridad"), ("hito", "hito"))
               if any(f[c] for f in abiertas)},
            "nota": "«Resolved» cuenta como sin cerrar: espera el visto bueno de quien la abrió. En «vencidas» no entra."}


def _busca(filas, estado="", asignada="", tipo="", hito="", texto="", vencidas=False, desde="") -> list[dict]:
    tiene = lambda f, busca, *campos: all(p in pc.plano(" ".join(str(f.get(c) or "") for c in campos)) for p in busca.split())  # noqa: E731
    como = pc.plano(str(estado or "")).strip()
    if desde and _momento(desde) is None:
        raise Fallo("La fecha se escribe como 2026-12-24.", "BIMCOLLAB_FECHA", 400)
    if como in ("abierta", "abiertas", "sin cerrar"):
        filas = [f for f in filas if f["cerrada"] is not True]
    elif como in ("cerrada", "cerradas"):
        filas = [f for f in filas if f["cerrada"] is True]
    elif como:
        filas = [f for f in filas if tiene(f, como, "estado")]
    for busca, campos in ((asignada, ("asignada", "correo")), (tipo, ("tipo", "prioridad")), (hito, ("hito", "area")),
                          (texto, ("numero", "titulo", "etiquetas", "area"))):
        busca = pc.plano(str(busca or "")).strip()
        if busca:
            filas = [f for f in filas if tiene(f, busca, *campos)]
    if vencidas is True:
        filas = [f for f in filas if f["vencida"]]
    return [f for f in filas if f["movida"] >= str(desde)[:10]] if desde else filas


def _fila(f: dict) -> dict:
    return _limpio({**{k: v for k, v in f.items() if k not in ("cerrada", "vencida", "creada", "la_creo", "correo")}, "vencida": f["vencida"] or None})


def _entero(n, menos: int, mas: int, de_fabrica: int) -> int:
    try:
        return max(menos, min(int(n), mas))
    except (TypeError, ValueError):
        return de_fabrica


def incidencias(proyecto, estado="", asignada="", tipo="", hito="", texto="", vencidas=False, desde="", tope=40, salta=0) -> dict:
    suyo = _proyecto(proyecto)
    todas = _todas(suyo["id"])
    filas = _busca(todas, estado, asignada, tipo, hito, texto, vencidas, desde)
    filas.sort(key=lambda f: (not f["vencida"], f["vence"] or "9999", int(f["numero"]) if f["numero"].isdecimal() else 0))
    tope, salta = _entero(tope, 1, 60, 40), _entero(salta, 0, 10 ** 6, 0)
    parte, base = [_fila(f) for f in filas[salta:salta + tope]], {"proyecto": suyo["nombre"], "cuantas": len(filas)}
    parte = parte[:medida.caben(parte, base, tope)]
    quedan = max(0, len(filas) - salta - len(parte))
    if estado and todas and not filas:
        base["estados_que_hay"] = sorted({f["estado"] for f in todas})[:30]
    return {**base, "quedan": quedan, **({"sigue_en": f"salta: {salta + len(parte)}"} if quedan else {}), "incidencias": parte}


def _una(proyecto: str, dicho) -> dict:
    texto = str(dicho or "").strip().lstrip("#")
    suyas = [f for f in _todas(proyecto) if texto and (texto == f["numero"] or texto.lower() == f["guid"].lower())]
    if not suyas:
        raise Fallo(f"No veo la incidencia «{texto[:40]}» en ese proyecto.", "BIMCOLLAB_INCIDENCIA", 404)
    if len(suyas) > 1:
        raise Fallo("Hay varias con ese número: di su guid.", "BIMCOLLAB_INCIDENCIA", 409)
    return suyas[0]


def _vistas(proyecto: str, tema: str) -> list[dict]:
    """Las vistas de una incidencia; la principal, la primera."""
    todas = [v for v in _una_vez(_ruta(proyecto, tema, "viewpoints")) if _guid(v)]
    return sorted(todas, key=lambda v: (v.get("isdefault") is not True, _entero(v.get("index"), 0, 10 ** 6, 10 ** 6)))


def _objetos(proyecto: str, tema: str, vista: dict) -> list[str]:
    """Los GUID de IFC de los objetos elegidos en una vista."""
    dentro = vista.get("components")
    elegidos = dentro.get("selection") if isinstance(dentro, dict) else None
    if not isinstance(elegidos, list):
        try:
            dato = _json(_ruta(proyecto, tema, "viewpoints", _guid(vista), "selection"))[0]
        except Fallo as fallo:
            if fallo.code != "BIMCOLLAB_NADA":
                raise
            dato = {}
        elegidos = dato.get("selection") if isinstance(dato, dict) else None
    guids = [str(_de(c, "ifcguid")) for c in elegidos or [] if isinstance(c, dict)]
    return list(dict.fromkeys(g for g in guids if bcf.IFC.fullmatch(g)))


def _comentarios(proyecto: str, tema: str) -> list[dict]:
    todos = [{"guid": _guid(c), "fecha": str(_de(c, "date", "created")), "quien": str(_de(c, "author", "creator")), "dice": str(_de(c, "comment")),
              "vista": str(_de(c, "viewpointguid"))} for c in _una_vez(_ruta(proyecto, tema, "comments"))]
    nunca = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    return sorted(todos, key=lambda c: _momento(c["fecha"]) or nunca)


def incidencia(proyecto, numero) -> dict:
    """Una, entera."""
    suyo = _proyecto(proyecto)
    fila = _una(suyo["id"], numero)
    tema = _json(_ruta(suyo["id"], fila["guid"]))[0]
    vistas, campos = _vistas(suyo["id"], fila["guid"]), tema.get("customfields") if isinstance(tema, dict) else None
    comentarios = [_limpio({"dia": _dia(c["fecha"]), "quien": c["quien"], "dice": medida.corta(c["dice"], 2500)}) for c in _comentarios(suyo["id"], fila["guid"])]
    objetos = list(dict.fromkeys(g for v in vistas[:6] for g in _objetos(suyo["id"], fila["guid"], v)))
    ficha = _limpio({
        "proyecto": suyo["nombre"], **_fila(fila), "creada": fila["creada"], "la_creo": fila["la_creo"],
        "descripcion": medida.corta(_de(tema, "description"), 4000), "campos": _con_nombre(campos, _extensiones(suyo["id"])) if campos else None,
        "capturas": len(vistas), "objetos": objetos[:100], "mas_objetos": max(0, len(objetos) - 100)})
    n = medida.caben(comentarios[::-1], ficha, len(comentarios))      # si no caben todos, se quedan los nuevos
    return {**ficha, **_limpio({"comentarios_anteriores": len(comentarios) - n, "comentarios": comentarios[len(comentarios) - n:]})}


def _captura(proyecto: str, tema: str, vista: dict) -> tuple[bytes, str]:
    crudo, _ = _pide(_ruta(proyecto, tema, "viewpoints", _guid(vista), "snapshot"), FOTO_CABE, "image/*")
    clase = next((c for cabeza, c in IMAGENES if crudo.startswith(cabeza)), "")
    if not clase:
        raise Fallo("La captura de esa incidencia no es una imagen que sepa abrir.", "BIMCOLLAB_FOTO", 415)
    return crudo, clase


def foto(proyecto, numero, cual=1) -> tuple[bytes, str]:
    suyo = _proyecto(proyecto)
    fila = _una(suyo["id"], numero)
    vistas = _vistas(suyo["id"], fila["guid"])
    n = _entero(cual, 0, 10 ** 6, 0)
    if not 1 <= n <= len(vistas):
        raise Fallo(f"Tiene {len(vistas)} captura(s): di cuál, del 1 al {len(vistas)}." if vistas else "Esa incidencia no tiene captura.",
                    "BIMCOLLAB_FOTO", 404)
    return _captura(suyo["id"], fila["guid"], vistas[n - 1])


# ───── En un archivo ────────────────────────────────────────────────

def _camara(vista: dict) -> dict | None:
    """La camara de una vista, como la entiende el BCF."""
    for cual in ("perspectivecamera", "orthogonalcamera"):
        c = vista.get(cual)
        c = c.get("value") if isinstance(c, dict) and isinstance(c.get("value"), dict) else c
        if not isinstance(c, dict):
            continue
        try:
            tres = {n: [float(c[k][e]) for e in "xyz"] for n, k in (("ojo", "cameraviewpoint"), ("hacia", "cameradirection"), ("arriba", "cameraupvector"))}
            return {**tres, **({"abre": float(c.get("fieldofview") or 60)} if cual[0] == "p" else {"escala": float(c["viewtoworldscale"])})}
        except (KeyError, TypeError, ValueError):
            continue
    return None


def bajar_bcf(proyecto, numeros=None, estado="", nombre="") -> dict:
    """Unas incidencias en un BCF 2.1, con su mismo GUID: se cruzan con los modelos y se pueden contestar."""
    suyo = _proyecto(proyecto)
    if numeros:
        filas = [_una(suyo["id"], n) for n in (numeros if isinstance(numeros, (list, tuple)) else re.split(r"[,;\s]+", str(numeros))) if str(n).strip()]
    else:
        filas = _busca(_todas(suyo["id"]), estado or "abiertas")
    filas = list({f["guid"]: f for f in filas}.values())
    if not filas:
        raise Fallo("No hay ninguna incidencia de esas.", "BIMCOLLAB_NADA", 404)
    if len(filas) > BCF_CABEN:
        raise Fallo(f"Son {len(filas)} y en cada archivo pongo {BCF_CABEN} como mucho. Dime cuáles, o expórtalas desde BIMcollab.", "BIMCOLLAB_MUCHAS", 413)
    crudos, limite = {_guid(t): t for t in _temas(suyo["id"])}, time.monotonic() + PLAZO

    def trae(f: dict) -> tuple[dict, int, int]:
        if time.monotonic() > limite:
            raise Fallo(f"BIMcollab va lento y no ha dado tiempo a traer las {len(filas)}. No he guardado nada: pídelas en dos veces.",
                        "BIMCOLLAB_LENTO", 504)
        t, vistas, sin_foto = crudos.get(f["guid"], {}), _vistas(suyo["id"], f["guid"]), 0
        una = {"guid": f["guid"], "numero": f["numero"], "titulo": _de(t, "title"), "clase": f["tipo"], "estado": _de(t, "topicstatus", "status"),
               "prioridad": f["prioridad"], "asignada": _de(t, "assignedto"), "vence": _de(t, "duedate"), "etapa": f["hito"], "etiquetas": f["etiquetas"],
               "descripcion": _de(t, "description"), "creada": _de(t, "creationdate", "created"), "la_creo": _de(t, "creationauthor", "creator"),
               "comentarios": _comentarios(suyo["id"], f["guid"])}
        if vistas:
            una.update(vista=_guid(vistas[0]), objetos=_objetos(suyo["id"], f["guid"], vistas[0]), camara=_camara(vistas[0]))
            try:
                una["foto"] = _captura(suyo["id"], f["guid"], vistas[0])[0]
            except Fallo as fallo:
                if fallo.code not in ("BIMCOLLAB_FOTO", "BIMCOLLAB_NADA", "BIMCOLLAB_GRANDE"):
                    raise
                sin_foto = 1
        return una, sin_foto, max(0, len(vistas) - 1)
    with ThreadPoolExecutor(A_LA_VEZ) as varios:
        hechas = list(varios.map(trae, filas))
    sale, sin_foto, sin_vista = [h[0] for h in hechas], sum(h[1] for h in hechas), sum(h[2] for h in hechas)
    crudo = bcf.escribe(sale, "LIV", suyo["nombre"])
    ruta = archivos.nuevo("BIMcollab", nombre or f"{suyo['nombre']} {dt.date.today().isoformat()}", ".bcf", crudo)
    correo._de_internet(Path(ruta))
    return _limpio({"guardado_en": ruta, "incidencias": len(sale), "version": "2.1", "sin_captura": sin_foto, "vistas_que_no_van": sin_vista,
                    "ojo": "Cada una lleva su vista principal (cámara, captura y objetos elegidos) y sus comentarios. No van sus otras vistas, ni los planos "
                           "de corte, los objetos ocultos o los colores, ni el área y los campos propios: para eso, el BCF que exporta BIMcollab."})


# ───── El servidor ────────────────────────────────────────────────

def servidor():
    from mcp.server.mcpserver import Image, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira = ToolAnnotations(read_only_hint=True)
    su = MCPServer("BIMcollab", version="1.0")

    def hace(que, *args):
        try:
            return que(*args)
        except Fallo as fallo:
            raise ToolError(f"{fallo} [{fallo.code}]") from None

    def dice(que, *args) -> str:
        return json.dumps(hace(que, *args), ensure_ascii=False)

    @su.tool(name="proyectos", annotations=mira, description="Los proyectos de BIMcollab de la persona, con sus fechas y su papel en cada uno.")
    def _proyectos() -> str:
        return dice(proyectos)

    @su.tool(name="opciones", annotations=mira, description=(
        "Lo que admite un proyecto: estados, tipos, prioridades, hitos, etiquetas y equipo con su correo. Míralo antes de preparar un BCF para "
        "BIMcollab: los nombres tienen que ser esos."))
    def _opciones(proyecto: str) -> str:
        return dice(opciones, proyecto)

    @su.tool(name="resumen", annotations=mira, description=(
        "Los números de un proyecto para un informe: incidencias por estado, sin cerrar, vencidas y paradas, por persona, tipo, prioridad e hito."))
    def _resumen(proyecto: str) -> str:
        return dice(resumen, proyecto)

    @su.tool(name="incidencias", annotations=mira, description=(
        "Las incidencias de un proyecto, las vencidas primero. Filtros, todos opcionales: `estado` («abiertas», «cerradas» o el nombre de uno), "
        "`asignada` (persona), `tipo` (tipo o prioridad), `hito` (hito o área), `texto` (número, título o etiqueta), `vencidas`, `desde` (movidas "
        "desde esa fecha, AAAA-MM-DD). `salta` para seguir donde quedó."))
    def _incidencias(proyecto: str, estado: str = "", asignada: str = "", tipo: str = "", hito: str = "", texto: str = "", vencidas: bool = False,
                     desde: str = "", tope: int = 40, salta: int = 0) -> str:
        return dice(incidencias, proyecto, estado, asignada, tipo, hito, texto, vencidas, desde, tope, salta)

    @su.tool(name="incidencia", annotations=mira, description=(
        "Una incidencia entera: descripción, comentarios, campos propios y los GUID de IFC de los objetos que señala, para buscarlos en el modelo."))
    def _incidencia(proyecto: str, numero: str) -> str:
        return dice(incidencia, proyecto, numero)

    @su.tool(name="foto", annotations=mira, description="La captura de una incidencia. `cual`: si hay varias, la 1 es la principal.")
    def _foto(proyecto: str, numero: str, cual: int = 1):
        crudo, clase = hace(foto, proyecto, numero, cual)
        return Image(data=crudo, format=clase)

    @su.tool(name="bajar_bcf", annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False), description=(
        "Guarda unas incidencias en un archivo BCF 2.1, en Documentos\\LIV\\BIMcollab, para cruzarlas con los modelos IFC o contestarlas con OpenBIM. "
        "`numeros`: cuáles; si no, las de ese `estado` (de fábrica, las que están sin cerrar). En BIMcollab no cambia nada."))
    def _bajar(proyecto: str, numeros: list[str] | None = None, estado: str = "", nombre: str = "") -> str:
        return dice(bajar_bcf, proyecto, numeros, estado, nombre)
    return su


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
