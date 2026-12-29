"""Los cambios en Monday: se apuntan antes de mandarlos, se mandan una vez y se vuelve a mirar como han quedado.

Hay dos puertas para cambiar algo alli, y las dos pasan por `hace`: el conector (lo que pide Claude con `usar_programa`) y la API
(la mano de la persona en el tablero, subir archivos, los pagos y lo que se atiende desde Monday).

Si Monday no contesta, el cambio puede estar hecho: no se repite ni se da por fallido, se mira. Y como Monday no es un programa de
este PC, no se queda trabajando: si pasados unos segundos no se ve nada, no se ha hecho.
"""
from __future__ import annotations

import collections
import dataclasses
import json
import re
import threading
import time

from . import almacen, control_cad, evidencia_monday as ev, fichas, historial, llaves, lugar, monday, monday_api, operaciones as op, programas, sitios
from .camino import lleva
from .errores import Fallo
from .propuesta import Propuesta, igual

# Cuanto se espera antes de cada mirada. Monday puede tardar un momento en ensenar lo que acaba de guardar.
TRAS_EL_SI = (0.0, 0.8, 2.0)
TRAS_SUBIR = (0.0, 1.0, 2.0, 4.0)
TRAS_EL_NO = (0.5, 1.5)
TRAS_CALLAR = (1.0, 2.0, 4.0, 6.0)
_CERROJO, _POR_SITIO = threading.Lock(), collections.defaultdict(threading.RLock)


@dataclasses.dataclass
class Queda:
    """Un cambio que se ha hecho, del todo o en parte. Lo que no llego a hacerse, o no se sabe, sale como fallo."""
    salida: object
    dice: str                                     # empieza por un espacio: va detras de lo que cuente quien llama
    entera: bool
    nuevo: str = ""                               # el numero de lo creado
    nada: bool = False                            # Monday dijo que si, y al mirarlo sigue como antes

    @property
    def para_claude(self) -> str:
        return self.dice + ("" if self.entera else " Díselo a la persona, y no lo repitas por tu cuenta.")


def junta(quedas: list[Queda]) -> Queda:
    """Varios cambios seguidos, contados de una vez."""
    return Queda(None, "".join(dict.fromkeys(q.dice for q in quedas)), all(q.entera for q in quedas))


def _de_monday(x) -> list[dict]:
    return [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []


def llave() -> str:
    suya = llaves.saca("monday", "token")
    if not suya:
        raise Fallo("Monday no está conectado. Conéctalo en «Conexiones».", "MONDAY_SIN_CUENTA", 409)
    return suya


# ───── Leer ─────

def _celda(c: dict) -> dict:
    out = {"tipo": str(c.get("type") or ""), "t": " ".join(str(c.get("text") or c.get("display_value") or "").split()), "crudo": c.get("value")}
    for suyo, campo in (("si", "checked"), ("n", "index"), ("dia", "date"), ("hora", "time"), ("de", "from"), ("a", "to")):
        if c.get(campo) is not None:
            out[suyo] = c[campo]
    if isinstance(c.get("persons_and_teams"), list) or "persons_and_teams" in c:
        out["gente"] = sorted(str(x.get("id")) for x in _de_monday(c.get("persons_and_teams")))
    if isinstance(c.get("values"), list):
        out["opciones"], out["opciones_n"] = [str(x.get("label")) for x in _de_monday(c["values"])], [str(x.get("id")) for x in _de_monday(c["values"])]
    if isinstance(c.get("linked_item_ids"), list):
        out["une"] = sorted(map(str, c["linked_item_ids"]))
    if isinstance(c.get("files"), list):
        out["archivos"] = [str(x.get("name") or "") for x in _de_monday(c["files"])]
    return out


def tareas(ids: list[str], con: str) -> dict[str, dict]:
    """Como estan ahora esas tareas. La que ya no existe sale como que no esta."""
    out = {i: {"id": i, "nombre": "", "vive": False, "tablero": "", "grupo": "", "celdas": {}} for i in ids}
    for x in _de_monday(monday_api.pide("mira", con, i=ids).get("items")) if ids else []:
        out[str(x.get("id"))] = {"id": str(x.get("id")), "nombre": str(x.get("name") or ""), "vive": x.get("state") in (None, "active"), "tablero": str((x.get("board") or {}).get("id") or ""),
                                 "grupo": str((x.get("group") or {}).get("id") or ""), "celdas": {str(c.get("id")): _celda(c) for c in _de_monday(x.get("column_values"))}}
    return out


def _se_llaman(parte: dict, con: str) -> list[str]:
    """Las tareas de ese tablero (o los subelementos de esa tarea) que ya se llaman asi, la mas nueva al final."""
    if parte.get("padre"):
        hay = [s for x in _de_monday(monday_api.pide("hijos", con, i=[parte["padre"]]).get("items")) for s in _de_monday(x.get("subitems"))]
    else:
        filtro = {"rules": [{"column_id": "name", "compare_value": [parte["nombre"]], "operator": "contains_text"}]}
        hay = [s for x in _de_monday(monday_api.pide("por_nombre", con, t=[parte["tablero"]], q=filtro).get("boards")) for s in _de_monday((x.get("items_page") or {}).get("items"))]
    return sorted((str(s.get("id")) for s in hay if ev._mismo_texto(s.get("name"), parte["nombre"])), key=lambda i: (len(i), i))


def _dichos(tarea: str, con: str) -> list[dict]:
    out = []
    for x in _de_monday(monday_api.pide("dichos", con, i=[tarea]).get("items")):
        for u in _de_monday(x.get("updates")):
            out += [{"id": str(d.get("id")), "t": str(d.get("text_body") or ""), "archivos": [str(a.get("name") or "") for a in _de_monday(d.get("assets"))]} for d in (u, *_de_monday(u.get("replies")))]
    return out


def _lee(partes: list[dict], con: str, antes: list | None = None) -> list:
    """Lo que hay que mirar de cada parte. Con `antes`, para compararlo con aquello."""
    juntas = tareas(sorted({p["tarea"] for p in partes if p["clase"] in ("celdas", "mueve", "borra") or p["clase"] == "archivo" and p["columna"]}), con)
    out = []
    for i, p in enumerate(partes):
        if p["clase"] in ("celdas", "mueve", "borra"):
            out.append(juntas[p["tarea"]])
        elif p["clase"] == "archivo" and p["columna"]:
            out.append(juntas[p["tarea"]]["celdas"].get(p["columna"], {}).get("archivos") or [])
        elif p["clase"] == "archivo":
            out.append(next((d["archivos"] for d in _dichos(p["tarea"], con) if d["id"] == p["comentario"]), []))
        elif p["clase"] == "comenta":
            out.append(_dichos(p["tarea"], con))
        elif p["clase"] == "crea":
            suyo = p.get("nuevo") or ""
            ids = [] if suyo else _se_llaman(p, con)
            if antes is not None and not suyo and antes[i] is not None:
                suyo = next((x for x in reversed(ids) if x not in antes[i]["ids"]), "")
            out.append({"ids": ids, "item": tareas([suyo], con)[suyo] if suyo else None})
        else:
            out.append(None)
    return out


# ───── Que cambia una orden del conector ─────

def _titulos(tablero: str) -> dict:
    t = next((t for t in monday._tableros() if t["id"] == tablero), None)
    return {c["id"]: c["titulo"] for c in t["columnas"]} if t else {}


def celdas(tablero: str, tarea: str, valores: dict, titulos: dict | None = None) -> dict:
    return {"clase": "celdas", "tablero": tablero, "tarea": tarea, "valores": valores, "titulos": titulos or _titulos(tablero)}


def _crea(tablero: str, x: dict) -> dict:
    return {"clase": "crea", "tablero": tablero, "nombre": str(x.get("name") or ""), "valores": ev.valores(x.get("columnValues")), "titulos": _titulos(tablero),
            "padre": str(x.get("parentItemId") or "")}


def partes_de(herramienta: str, datos: dict) -> list[dict]:
    """Lo que esa orden del conector va a cambiar, con lo que se podra comprobar de ella."""
    tablero, tarea = str(datos.get("boardId") or ""), str(datos.get("itemId") or "")
    if herramienta == "change_item_column_values" and tarea:
        return [celdas(tablero, tarea, ev.valores(datos.get("columnValues")))]
    if herramienta == "create_item" and datos.get("name"):
        return [_crea(tablero, datos)]
    if herramienta == "create_update" and tarea:
        return [{"clase": "comenta", "tarea": tarea, "texto": str(datos.get("body") or "")}]
    if herramienta == "move_item_to_group" and tarea:
        return [{"clase": "mueve", "tarea": tarea, "grupo": str(datos.get("groupId") or "")}]
    if herramienta == "delete_item" and tarea:
        return [{"clase": "borra", "tarea": tarea}]
    if herramienta == "update_items" and _de_monday(datos.get("updates")):
        return [celdas(str(x.get("boardId") or tablero), str(x.get("itemId") or ""), ev.valores(x.get("columnValues"))) for x in _de_monday(datos["updates"])]
    if herramienta == "create_items" and _de_monday(datos.get("items")):
        return [_crea(tablero, x) for x in _de_monday(datos["items"])]
    return [{"clase": "otra"}]


def _nuevos(partes: list[dict], salida) -> list[dict]:
    """Los numeros que ha dado Monday a lo que ha creado, segun su respuesta."""
    try:
        dicho = json.loads(salida) if isinstance(salida, str) else salida
    except ValueError:
        return partes
    if not isinstance(dicho, dict):
        return partes
    varias = {x.get("index"): x for x in _de_monday(dicho.get("results"))} if len(partes) > 1 or "results" in dicho else {0: dicho}
    out = []
    for i, p in enumerate(partes):
        campo = {"crea": "item_id", "comenta": "update_id"}.get(p["clase"])
        suyo = (varias.get(i) or {}).get(campo) if campo else None
        out.append({**p, "nuevo": str(suyo)} if suyo else p)
    return out


# ───── Hacerlo ─────

def _sitio(partes: list[dict], titulo: str) -> dict:
    """Donde se escribe: una tarea, o el tablero si se crea algo o si son varias."""
    suyas = {p.get("tarea") for p in partes}
    if len(suyas) == 1 and (una := suyas.pop()):
        return {"programa": "monday", "pid": "", "id": una, "titulo": titulo}
    return {"programa": "tablero", "pid": "", "id": next((p["tablero"] for p in partes if p.get("tablero")), ""), "titulo": titulo}


def _turno_en(dibujo: dict):
    """Dos cambios seguidos de la persona en la misma tarea se hacen uno detras de otro, no se estorban."""
    with _CERROJO:
        return _POR_SITIO[control_cad.destino(dibujo)]


def _sin_su(partes: list[dict]) -> list[dict]:
    return [{k: v for k, v in p.items() if k not in ("titulos", "nuevo", "comentario")} for p in partes]


def _accion(partes: list[dict]) -> str:
    return "monday_" + (partes[0]["clase"] if len({p["clase"] for p in partes}) == 1 else "varias")


def _de(partes: list[dict], herramienta: str = "") -> dict:
    return control_cad.de_suelta(herramienta or _accion(partes), {"partes": _sin_su(partes)})


def _mira_hasta(partes: list[dict], antes: list | None, sabido: str, esperas: tuple, con: str, inmediato: bool = False):
    """Leer, y volver a leer mientras no se vea hecho. Da lo que se ve, que se cuenta y el numero de lo creado."""
    sale = op.ILEGIBLE, {}, ""
    if all(p["clase"] == "otra" for p in partes):
        return sale
    for espera in (0.0,) if inmediato else esperas:
        time.sleep(espera)
        try:
            ahora = _lee(partes, con, antes)
        except Fallo:
            continue
        vistas = [ev.mira(p, antes[i] if antes else None, ahora[i], sabido == op.RESPONDIDO) for i, p in enumerate(partes)]
        que, datos = ev.observa(partes, vistas, sabido)
        sale = que, datos, next((v.nuevo for v in vistas if v.nuevo), "")
        if que in (op.COMO_EL_RESULTADO, op.ILEGIBLE):
            break
    return sale


def se_repite(partes: list[dict], titulo: str) -> dict:
    """Al preparar una tarjeta que no va por el conector: si es repetir algo que no consta como quedo."""
    return control_cad.si_se_repite(_sitio(partes, titulo), _accion(partes), _de(partes))


def _sabe(varias: bool):
    def sabe(exc):
        cual = ev.sabido(exc, varias)
        return cual, (historial.CON_ERROR if cual == op.SIN_RESPUESTA and ev.contesto(exc) else "") + str(getattr(exc, "code", "") or type(exc).__name__)[:50]
    return sabe


def _ya_estaba(dibujo: dict, accion: str, parametros: dict) -> None:
    """Si habia un cambio sin saberse, se mira ahora. Si era este mismo y si se hizo, no se hace otra vez."""
    f = control_cad.pendiente(dibujo)
    dicho = control_cad.aclara(dibujo, _mira_como_quedo)
    if f is not None and "SÍ se hizo" in dicho and f.op.accion == accion and f.op.contenido["parametros"] == parametros:
        fallo = Fallo("Eso ya estaba hecho: Monday no contestó cuando lo mandé, y al mirarlo ahora está. No lo he repetido.", "MONDAY_YA_ESTA", 409)
        fallo.claro = "Eso ya estaba hecho: lo acabo de comprobar en Monday. No lo he repetido."
        raise fallo


def hace(partes: list[dict], manda, que: str, titulo: str, puntos: list[str], *, con: str = "", tablero: str = "", mano: bool = False, aprobado: dict | None = None, herramienta: str = "") -> Queda:
    """Un cambio de principio a fin. `manda` lo hace y da lo que conteste Monday. `con`: la llave con la que se lee (la de quien escribe).

    `aprobado` es lo que se leyo al ensenar la tarjeta: si alguien ha cambiado esas celdas desde entonces, no se toca nada."""
    con, dibujo, accion, parametros = con or llave(), _sitio(partes, titulo), _accion(partes), _de(partes, herramienta)
    visto = {"antes": None}
    repite = (aprobado or {}).get("repite")

    def prepara():
        try:
            visto["antes"] = _lee(partes, con)
        except Fallo as fallo:
            if fallo.code in ("MONDAY_LLAVE", "MONDAY_SIN_CUENTA"):
                raise
            visto["antes"] = (aprobado or {}).get("antes")     # lo de la tarjeta: menos fresco, pero sirve para comparar
        if aprobado and aprobado.get("antes") is not None and visto["antes"] is not None and (cambio := _ha_cambiado(partes, aprobado["antes"], visto["antes"])):
            fallo = Fallo(f"Ha cambiado en Monday desde que se lo enseñé a la persona: {cambio}. No he tocado nada: vuelve a pedirlo y lo mira otra vez.", "MONDAY_CAMBIO", 409)
            fallo.claro = f"Ha cambiado en Monday desde que te lo enseñé: {cambio}. No he tocado nada."
            raise fallo
        return "", {"monday": partes, "antes": visto["antes"]}, ""
    tarjeta = {"dibujo": titulo, "tablero": tablero, "que": que, "puntos": puntos, "suelta": True, **({"mano": True} if mano else {}), **({"repite": repite["id"]} if repite else {})}
    with _turno_en(dibujo):
        _ya_estaba(dibujo, accion, parametros)
        if not mano:
            control_cad.autorizado(dibujo, accion, parametros, repite)
        hecho = lleva(dibujo, lambda _d: None, lambda: control_cad.Apunte(dibujo, accion, [], [], tarjeta, parametros), prepara, manda,
                      _sabe(len(partes) > 1 or partes[0]["clase"] == "crea" or len(partes[0].get("valores") or {}) > 1))
        suyas = _nuevos(partes, hecho.salida) if hecho.sabido == op.RESPONDIDO else partes
        esperas = (TRAS_SUBIR if partes[0]["clase"] == "archivo" else TRAS_EL_SI) if hecho.sabido == op.RESPONDIDO else TRAS_EL_NO if hecho.fallo and ev.contesto(hecho.fallo) else TRAS_CALLAR
        visto_, datos, nuevo = _mira_hasta(suyas, visto["antes"], hecho.sabido, esperas, con)
        hecho.apunte.observa(visto_, False, datos)
    return _acaba(hecho, nuevo or next((p["nuevo"] for p in suyas if p.get("nuevo")), ""), datos)


def _ha_cambiado(partes: list[dict], antes: list, ahora: list) -> str:
    """Que ha cambiado, desde la tarjeta, en lo que se va a tocar. Lo demas de la tarea puede moverse sin que importe."""
    for p, a, b in zip(partes, antes, ahora):
        if p["clase"] == "celdas" and a and b:
            for cual in p["valores"]:
                uno, otro = a["celdas"].get(cual), b["celdas"].get(cual)
                if cual == "name" and a["nombre"] != b["nombre"]:
                    return f"ahora se llama «{b['nombre'][:80]}»"
                if cual != "name" and not igual(uno, otro):
                    return f"«{p['titulos'].get(cual, cual)}» ponía «{ev.pone(uno)}» y ahora pone «{ev.pone(otro)}»"
        if p["clase"] in ("celdas", "mueve", "borra", "archivo") and isinstance(a, dict) and a["vive"] and not b["vive"]:
            return "la tarea ya no está en el tablero"
        if p["clase"] == "mueve" and a["grupo"] != b["grupo"]:
            return "la han movido a otro grupo"
    return ""


def _acaba(hecho, nuevo: str, datos: dict) -> Queda:
    o = hecho.apunte.op
    sin_anotar = "" if hecho.apunte.anotado else " OJO: esto no lo he podido anotar en el historial. Mira si queda sitio en el disco."
    if o.estado == "completada":
        dice = " Monday no contestó, pero lo he vuelto a mirar y SÍ está hecho. No lo repitas." if hecho.sabido != op.RESPONDIDO else \
            " Comprobado en Monday: está así." if o.veredicto.como == "comprobada" else " Hecho, según Monday. No lo he podido comprobar."
        return Queda(hecho.salida, dice + sin_anotar, True, nuevo)
    if o.estado == "parcial":
        return Queda(hecho.salida, " OJO, lo he vuelto a leer y no coincide: " + "; ".join(datos.get("cuales") or ["no todo ha quedado como se pidió"]) + "." + ("" if datos.get("nada") and hecho.apunte.op.accion == "monday_archivo" else " " + ev.SUYAS) + sin_anotar,
                     False, nuevo, bool(datos.get("nada")))
    dijo = " " + re.sub(r"\s*\[[A-Z_0-9]+\]$", "", str(hecho.fallo))[:300] if hecho.fallo and ev.contesto(hecho.fallo) else ""
    if o.estado in op.SIN_EFECTO:
        fallo = Fallo(historial.como_quedo(o) + dijo + " " + control_cad.si_lo_pide(o) + sin_anotar, "MONDAY_NO_CONSTA", 502)
        fallo.claro = (dijo.strip() if dijo else "Monday no contestó.") + " Lo he vuelto a mirar y sigue como estaba. No lo repito por mi cuenta: si lo quieres, vuelve a pedirlo."
        raise fallo
    fallo = control_cad.sin_saber(o, dijo + sin_anotar)
    fallo.code, fallo.claro = "MONDAY_SIN_SABER", "No sé si se ha hecho: Monday no contestó y no he podido comprobarlo. Míralo en Monday antes de repetirlo."
    raise fallo


# ───── Lo que quedo sin saberse ─────

def _mira_como_quedo(fila: almacen.Fila, _dibujo: dict) -> op.Operacion:
    fila, prueba = dataclasses.replace(fila, op=op.al_abrir(fila.op)), almacen.evidencia(fila.op.id)
    if prueba is None or "monday" not in prueba:
        raise control_cad.sin_aclarar(fila)
    que, datos, _ = _mira_hasta(prueba["monday"], prueba["antes"], fila.op.ultimo.sabido, (), llave(), True)
    return control_cad.guarda_vista(fila, que, False, datos)


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV»."""
    fila = control_cad.busca(cual)
    return control_cad.lo_que_se_vio(fila, _mira_como_quedo(fila, {}))


# ───── Lo que `programas` le deja a este modulo (`programas.Ejecutor`; se lo pone `montaje`) ─────

def _donde(partes: list[dict], antes: list | None) -> tuple[str, str]:
    """Como se llama lo que se cambia, y su tablero, para el historial y la tarjeta."""
    p, a = partes[0], antes[0] if antes else None
    if len(partes) == 1 and p.get("tarea") and not (isinstance(a, dict) and a.get("nombre")):
        try:
            a = tareas([p["tarea"]], llave())[p["tarea"]]
        except Fallo:
            a = None
    suya = a if isinstance(a, dict) and a.get("nombre") else {}
    cual = p.get("tablero") or suya.get("tablero") or ""
    tablero = next((t["nombre"] for t in monday._tableros() if t["id"] == cual), "") or (sitios.PRUEBA if cual and cual == lugar.lee(lugar.MONDAY_ENSAYO, {}).get("tablero") else "")
    if len(partes) > 1:
        return f"{len(partes)} tareas", tablero
    return p["nombre"] if p["clase"] == "crea" else suya.get("nombre") or (f"tarea {p['tarea']}" if p.get("tarea") else "Monday"), tablero


def para_pedir(herramienta: str, datos: dict) -> dict:
    """Antes de pedir permiso: que tarea es, como esta y si es repetir algo. Lo que se ensena es lo que se compara al hacerlo."""
    partes = partes_de(herramienta, datos)
    try:
        antes = _lee(partes, llave())
    except Fallo:
        antes = None                              # se puede pedir igual: al acabar se dira que no se ha podido comprobar
    titulo, tablero = _donde(partes, antes)
    dibujo = {**_sitio(partes, titulo), "tablero": tablero}
    aclarado = control_cad.aclara(dibujo, _mira_como_quedo)
    repite = control_cad.si_se_repite(dibujo, _accion(partes), _de(partes, herramienta))
    return {**dibujo, "antes": antes, **({"repite": repite} if repite else {}), **({"aclarado": aclarado} if aclarado else {})}


def con_su_mano(herramienta: str, datos: dict) -> None:
    """Un clic de la persona en el panel, por el conector. Lo aprueba al hacerlo: no hay tarjeta, ni guia que la pare."""
    partes = partes_de(herramienta, datos)
    titulo, tablero = _donde(partes, None)
    dibujo = {**_sitio(partes, titulo), "tablero": tablero, "mano": True}
    programas.usa({"programa": "Monday", "herramienta": herramienta, "datos": datos}, Propuesta.de("Lo hace la persona con su mano.", dibujo=dibujo))


def manda(herramienta: str, datos: dict, como: str, propuesta: Propuesta | None):
    if como == "lee":
        return programas.pide_a("monday", herramienta, datos)
    if propuesta is None or not propuesta.dibujo:
        raise Fallo("En Monday no se cambia nada sin el permiso de la persona.", "MONDAY_PERMISO", 403)
    suyo, partes = propuesta.dibujo, partes_de(herramienta, datos)
    queda = hace(partes, lambda: programas.pide_a("monday", herramienta, datos), fichas.HACE.get("monday", {}).get(herramienta, "Cambiar algo").split(":")[0], suyo["titulo"],
                 [x for x in monday.en_claro(herramienta, datos, suyo.get("antes")) if not x.startswith(("Tablero:", "Tarea:"))][:20], tablero=suyo.get("tablero") or "", mano=bool(suyo.get("mano")),
                 aprobado=suyo, herramienta=herramienta)
    return (queda.salida if isinstance(queda.salida, str) else json.dumps(queda.salida, ensure_ascii=False) if queda.salida is not None else "Hecho.") + queda.para_claude
