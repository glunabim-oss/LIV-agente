"""Lo de siempre en un plano de AutoCAD: limpiarlo, ordenar sus capas, escalarlo y centrarlo.

Son tareas mecanicas y repetidas, asi que los pasos los lleva LIV y no el modelo: el solo dice que capas y a que
escala. Se lee el dibujo, se ensena en palabras lo que va a cambiar, y con un clic se hace todo en una sola operacion
de AutoCAD: o entera, o nada. Solo toca el espacio modelo del dibujo que la persona tiene delante.

Antes se copia el archivo y se anota lo que se va a hacer; despues se vuelve a leer y se compara objeto a objeto. Si no
se sabe como ha quedado, se dice, no se repite y en ese dibujo no se cambia nada mas hasta aclararlo.
"""
from __future__ import annotations

import collections
import dataclasses
import json
import math
import os
import re
import time

from . import almacen, copia_plano, enlaces, evidencia_cad as ev, guion_cad, historial, operaciones, programas
from .errores import Fallo
from .propuesta import Propuesta

# En el ensayo con un AutoCAD de verdad (2026, conector 2.6.1) Ctrl+Z no deshizo el cambio, y no consta por que. Hasta saberlo, no se promete.
VUELTA_CAD = "Guarda antes: Ctrl+Z puede no deshacerlo. Para volver atrás, cierra el dibujo sin guardar."

TOPE = 40_000                                     # objetos de un dibujo; con mas, se dice y no se toca
ORDENES = 20                                      # las que admite su conector en una sola operacion
PAGINA = 65_536                                   # letras por pagina al leer
CABE = 4_000_000
ESPERA = 300
UNIDAD = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "pulgadas": 25.4, "pies": 304.8}
SUYAS = {"millimeters": "mm", "centimeters": "cm", "meters": "m", "inches": "pulgadas", "feet": "pies"}
QUE = ("limpiar", "capas", "escalar", "centrar")  # y en este orden se hacen, se pidan como se pidan
SIN_CODIGO = operaciones.Capacidades("destino", True)      # lo que asegura su conector sin el guion, medido en el ensayo
PACIENCIA = 90                                    # segundos que se espera a que AutoCAD vuelva a contestar
PAUSA = 1.5
_SIN_GUION: list = []                             # si el guion de LIV ha fallado en esta sesion
LEJOS = 20                                        # un objeto a mas de tantas veces el tamano del plano esta suelto


def _pide(herramienta: str, datos: dict | None = None, plazo: float = 60) -> dict:
    p = programas.POR_ID["autocad"]
    try:
        dicho = programas._mcp()._resultado(enlaces.ACTIVOS.llama("autocad", herramienta, datos or {}, plazo), CABE)
        if programas._cerrado(p, dicho):
            raise programas._esta_cerrado(p, True)
        hay = json.loads(dicho)
    except Fallo as fallo:
        if "UNSUPPORTED" in str(fallo):
            raise Fallo("El conector de AutoCAD es antiguo y no sabe hacer esto. Ponlo al día en «Conexiones» y reinicia AutoCAD.", "PLANO_VIEJO", 409) from None
        fallo.claro = getattr(fallo, "claro", "") or programas.en_breve(p, fallo)
        raise
    except (TypeError, ValueError):
        raise Fallo("AutoCAD ha contestado algo que no entiendo.", "PLANO_RARO", 502) from None
    return hay["result"] if isinstance(hay, dict) and isinstance(hay.get("result"), dict) else {}


def _abre() -> None:
    """Que el conector este puesto y abierto, con las mismas comprobaciones que `usar_programa`."""
    programas._mira({"programa": "autocad", "herramienta": "dwg_query_entities", "datos": {}})


def _caja(e: dict) -> tuple | None:
    try:
        a, b = e["extents"]["min"], e["extents"]["max"]
        v = (float(a["x"]), float(a["y"]), float(b["x"]), float(b["y"])) if isinstance(a, dict) else (float(a[0]), float(a[1]), float(b[0]), float(b[1]))
        return v if all(math.isfinite(x) for x in v) else None
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def _objetos() -> list[dict]:
    """Todo lo del espacio modelo: su codigo, su capa y lo que ocupa."""
    datos = {"paged": True, "fields": '["handle","layer","extents"]', "limit": 5000, "max_output_bytes": PAGINA}
    out: dict[str, dict] = {}
    for _vuelta in range(2000):
        pagina = _pide("dwg_query_entities", datos)
        for e in pagina.get("entities") or []:
            if isinstance(e, dict) and e.get("handle"):
                out[str(e["handle"])] = {"id": str(e["handle"]), "capa": str(e.get("layer") or "0"), "caja": _caja(e)}
        if len(out) > TOPE:
            raise Fallo(f"El dibujo tiene más de {TOPE} objetos: es demasiado para hacerlo de una vez. No he tocado nada.", "PLANO_GRANDE", 413)
        salida = pagina.get("output") if isinstance(pagina.get("output"), dict) else {}
        sigue = next((s["arguments"] for s in salida.get("next_calls") or [] if isinstance(s, dict) and isinstance(s.get("arguments"), dict)), None)
        if not sigue:
            if salida.get("complete") is not True:      # a medias no se decide nada: se escalaria solo un trozo
                raise Fallo("No he podido leer el dibujo entero, así que no toco nada. Prueba otra vez cuando AutoCAD esté libre.", "PLANO_A_MEDIAS", 502)
            return list(out.values())
        datos = sigue
    raise Fallo("El dibujo no se acaba de leer. No he tocado nada.", "PLANO_A_MEDIAS", 502)


def _capas() -> dict[str, dict]:
    return {str(c.get("name")): c for c in _pide("dwg_list_layers").get("layers") or [] if isinstance(c, dict) and c.get("name")}


def _marco(objetos: list[dict]) -> tuple[tuple | None, int]:
    """Lo que ocupa el plano, sin contar lo que se quedo suelto a kilometros; y cuantos son esos."""
    cajas = [o["caja"] for o in objetos if o["caja"]]
    if not cajas:
        return None, 0
    xs, ys = sorted((c[0] + c[2]) / 2 for c in cajas), sorted((c[1] + c[3]) / 2 for c in cajas)
    q = lambda v, f: v[min(len(v) - 1, int(len(v) * f))]          # noqa: E731
    mx, my = q(xs, .5), q(ys, .5)
    talla = max(q(xs, .75) - q(xs, .25), q(ys, .75) - q(ys, .25), max(c[2] - c[0] for c in cajas) / 20, 1e-9)
    dentro = [c for c in cajas if abs((c[0] + c[2]) / 2 - mx) <= LEJOS * talla and abs((c[1] + c[3]) / 2 - my) <= LEJOS * talla] or cajas
    return (min(c[0] for c in dentro), min(c[1] for c in dentro), max(c[2] for c in dentro), max(c[3] for c in dentro)), len(cajas) - len(dentro)


def _n(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


def _nombres(cuales, tope: int = 8) -> str:
    cuales = list(cuales)
    return ", ".join(cuales[:tope]) + (f" y {len(cuales) - tope} más" if len(cuales) > tope else "")


def mira() -> str:
    """Las capas con lo que lleva cada una, y lo que mide: con esto se decide que quitar."""
    with programas.CAD:
        _abre()
        programas._confirma_dibujo()
        objetos, capas, info = _objetos(), _capas(), _pide("dwg_get_drawing_info")
    cuenta = collections.Counter(o["capa"] for o in objetos)
    marco, sueltos = _marco(objetos)
    unidad = SUYAS.get(str(info.get("insunits") or "").lower(), "")
    out = [f"Dibujo: {info.get('drawing_name') or 'sin nombre'} · {len(objetos)} objetos en el espacio modelo",
           "Unidad que dice el dibujo: " + (unidad or "ninguna")]
    if marco:
        out.append(f"Ocupa {_n(marco[2] - marco[0])} × {_n(marco[3] - marco[1])} unidades, con el centro en ({_n((marco[0] + marco[2]) / 2)}; {_n((marco[1] + marco[3]) / 2)})")
    if sueltos:
        out.append(f"Hay {sueltos} objetos sueltos muy lejos del plano.")
    out.append("Capas (objetos):")
    out += [f"- {c}: {n}" + "".join(f" [{que}]" for clave, que in (("is_locked", "bloqueada"), ("is_frozen", "congelada"), ("is_off", "apagada")) if (capas.get(c) or {}).get(clave)) for c, n in cuenta.most_common()]
    vacias = [c for c in capas if c not in cuenta]
    if vacias:
        out.append("Capas sin nada: " + _nombres(vacias, 30))
    return "\n".join(out)


# ───── Que se va a hacer ─────

def _factor(paso: dict) -> tuple[float, str]:
    if paso.get("de") or paso.get("a"):
        de, a = str(paso.get("de") or ""), str(paso.get("a") or "")
        if de not in UNIDAD or a not in UNIDAD or de == a:
            raise Fallo("Para escalar por unidades di `de` y `a`, distintas: " + ", ".join(UNIDAD) + ".", "PLANO_UNIDAD", 400)
        return UNIDAD[de] / UNIDAD[a], f"de {de} a {a}"
    try:
        f = float(paso.get("factor"))
    except (TypeError, ValueError):
        f = 0.0
    if not (math.isfinite(f) and 0 < f <= 1000) or f == 1:
        raise Fallo("Di cuánto escalar: un `factor` entre 0 y 1000 que no sea 1, o las unidades con `de` y `a`.", "PLANO_FACTOR", 400)
    return f, ""


def _lista(x) -> list[str]:
    return [str(v).strip() for v in x if str(v).strip()] if isinstance(x, list) else [str(x).strip()] if str(x or "").strip() else []


def _de_verdad(dichas: list[str], hay: set[str]) -> set[str]:
    """Las capas dichas, con su nombre exacto. Una que no esta no se adivina."""
    por = {c.lower(): c for c in hay}
    faltan = [c for c in dichas if c.lower() not in por]
    if faltan:
        raise Fallo("En el dibujo no hay estas capas con objetos: " + _nombres(faltan) + ". Mira los nombres exactos llamándome sin `pasos`.", "PLANO_CAPA", 404)
    return {por[c.lower()] for c in dichas}


def _trozos(ids: list[str], cuantos: int) -> list[list[str]]:
    talla = max(1, math.ceil(len(ids) / max(1, cuantos)))
    return [ids[i:i + talla] for i in range(0, len(ids), talla)]


def _prepara(args: dict, dibujo: dict, foto: ev.Foto, unidad: str = "", abre: bool = False) -> dict:
    """Los cambios exactos, objeto a objeto, y como se cuentan. No toca nada. `abre`: si se sabe abrir y cerrar una capa bloqueada."""
    pasos = [p for p in args.get("pasos") or [] if isinstance(p, dict)]
    if not pasos or any(p.get("que") not in QUE for p in pasos) or len({p["que"] for p in pasos}) != len(pasos):
        raise Fallo("Cada paso lleva `que`, sin repetir: " + ", ".join(QUE) + ".", "PLANO_PASOS", 400)
    por = {p["que"]: p for p in pasos}
    quedan = [{"id": h, "capa": o.capa, "caja": (o.caja[0], o.caja[1], o.caja[3], o.caja[4]) if o.caja else None} for h, o in foto.objetos.items()]
    capas, guion, factor, mms = _capas(), [], 1.0, [UNIDAD[unidad]] if unidad else []
    if not quedan:
        raise Fallo("En el espacio modelo no hay nada.", "PLANO_NADA", 409)
    cerradas = {c for c, x in capas.items() if x.get("is_locked")}
    tandas, puntos, ojo, titulos, llegan, borra = [], [], [], [], set(), collections.Counter()
    if "limpiar" in por:
        hay, p = {o["capa"] for o in quedan}, por["limpiar"]
        quita, deja = _lista(p.get("quitar")), _lista(p.get("dejar"))
        if bool(quita) == bool(deja):
            raise Fallo("Para limpiar di qué capas `quitar`, o cuáles `dejar`. Una de las dos.", "PLANO_LIMPIAR", 400)
        fuera = _de_verdad(quita, hay) if quita else hay - _de_verdad(deja, hay)
        if fuera >= hay:
            raise Fallo("Con eso se borraría el plano entero. No lo hago.", "PLANO_TODO", 409)
        van = [o for o in quedan if o["capa"] in fuera]
        quedan = [o for o in quedan if o["capa"] not in fuera]
        titulos.append("limpiar")
        borra.update(o["capa"] for o in van)
        puntos.append(f"Borra {len(van)} objetos de {len(fuera)} capas: {_nombres(sorted(fuera), 14)}")
        puntos.append(f"Se quedan {len(quedan)} objetos de: {_nombres(sorted(hay - fuera), 14)}")
        tandas.append(("erase_entities", [o["id"] for o in van], {}, {o["capa"] for o in van}))
        guion.append({"que": "borra", "de": sorted(fuera)})
    if "capas" in por:
        titulos.append("ordenar capas")
        for c in [c for c in por["capas"].get("cambios") or [] if isinstance(c, dict)]:
            a = str(c.get("a") or "").strip()
            a = next((x for x in capas if x.lower() == a.lower()), a)         # para AutoCAD «muros» y «MUROS» son la misma
            de = _de_verdad(_lista(c.get("de")), {o["capa"] for o in quedan}) - {a}
            if not a or not de:
                raise Fallo("Cada cambio de capas lleva `de` (una o varias) y `a` (la que las recoge).", "PLANO_CAMBIO", 400)
            van = [o for o in quedan if o["capa"] in de]
            color = c.get("color") if isinstance(c.get("color"), int) and 1 <= c["color"] <= 255 else None
            tandas.append(("change_layer", [o["id"] for o in van], {"layer": a, "create_layer": True, **({"color_index": color} if color else {})}, set(de)))
            guion.append({"que": "capa", "de": sorted(de), "a": a, **({"color": color} if color else {})})
            puntos.append(f"Pasa {len(van)} objetos de {_nombres(sorted(de), 6)} a «{a}»" + ("" if a in capas else ", que es nueva"))
            llegan.add(a)
            for o in van:
                o["capa"] = a
        if len(tandas) == ("limpiar" in por):
            raise Fallo("Para ordenar capas hace falta `cambios`.", "PLANO_CAMBIO", 400)
    if "escalar" in por or "centrar" in por:
        marco, sueltos = _marco(quedan)
        if not marco:
            raise Fallo("No consigo medir el plano, así que no lo escalo ni lo muevo.", "PLANO_MEDIDA", 409)
        cx, cy = (marco[0] + marco[2]) / 2, (marco[1] + marco[3]) / 2
        ancho, alto, ids, suyas = marco[2] - marco[0], marco[3] - marco[1], [o["id"] for o in quedan], {o["capa"] for o in quedan}
        if "escalar" in por:
            f, dice = _factor(por["escalar"])
            titulos.append("escalar")
            puntos.append(f"Escala todo ×{_n(f) if f >= .01 else f'{f:g}'.replace('.', ',')}" + (f" ({dice})" if dice else "") + f": pasa de {_n(ancho)} × {_n(alto)} a {_n(ancho * f)} × {_n(alto * f)} unidades")
            tandas.append(("scale_entities", ids, {"basePoint": {"x": cx, "y": cy, "z": 0}, "scale": f}, suyas))
            guion.append({"que": "escala", "x": cx, "y": cy, "factor": f})
            factor, mms = max(1.0, f), [UNIDAD[u] for u in (por["escalar"].get("de"), por["escalar"].get("a")) if u in UNIDAD] or mms
        if "centrar" in por:
            titulos.append("centrar")
            puntos.append("Lleva el centro del plano al punto 0,0")
            tandas.append(("move_entities", ids, {"vector": {"x": -cx, "y": -cy, "z": 0}}, suyas))
            guion.append({"que": "mueve", "x": -cx, "y": -cy})
        if sueltos:
            ojo.append(("Hay un objeto suelto" if sueltos == 1 else f"Hay {sueltos} objetos sueltos") + " muy lejos del plano: también se mueve con él, pero no cuenta para centrarlo.")
    tandas = [t for t in tandas if t[1]]
    tapadas = sorted(cerradas & set().union(*(t[3] for t in tandas), set()))
    if tapadas and not abre:
        raise Fallo("Estas capas están bloqueadas y AutoCAD no deja tocarlas: " + _nombres(tapadas) + ". No he tocado nada. Desbloquéalas y vuelve a pedirlo"
                    + ("." if programas._con_scripts(programas.POR_ID["autocad"]) else ", o enciende los scripts de AutoCAD en «Conexiones»: con ellos las abro y las vuelvo a bloquear yo."),
                    "PLANO_BLOQUEADA", 409)
    tapadas = sorted({*tapadas, *(llegan & cerradas)}) if abre else []
    if tapadas:
        ojo.insert(0, _candado(tapadas, sum(borra[c] for c in tapadas)))
    if not tandas:
        raise Fallo("No hay nada que cambiar.", "PLANO_NADA", 409)
    if len(tandas) > ORDENES:
        raise Fallo(f"Son demasiados cambios de capa para una vez: como mucho {ORDENES - 3}. Hazlo en dos tandas.", "PLANO_MUCHO", 413)
    if any(o["capa"] == "0" for o in quedan) and "limpiar" in por:
        ojo.append("En la capa 0 hay objetos que se quedan: míralos, ahí suele haber de todo.")
    total, sobra, ordenes = sum(len(t[1]) for t in tandas), ORDENES - len(tandas), []
    for cual, ids, datos, _suyas in tandas:       # los turnos que sobran, para lo mas largo
        for trozo in _trozos(ids, 1 + int(sobra * len(ids) / total)):
            ordenes.append({"cmd": cual, "params": {"handles": trozo, **datos}})
    que = titulos[0] if len(titulos) == 1 else ", ".join(titulos[:-1]) + " y " + titulos[-1]
    # Los numeros mas grandes salen en la unidad mas pequena: con esa se mide el redondeo.
    return {"dibujo": dibujo, "ordenes": ordenes, "guion": guion, "factor": factor, "mm": min(mms, default=None), "abre": tapadas, "puntos": puntos, "ojo": ojo, "que": que[0].upper() + que[1:] + " el plano" if titulos != ["ordenar capas"] else "Ordenar las capas del plano"}


def _candado(capas: list[str], borra: int) -> str:
    """La persona las bloqueo por algo: lo primero que ve es que se van a abrir, y si de ahi se borra."""
    una = len(capas) == 1
    return (f"La capa «{capas[0]}» está bloqueada. La desbloqueo solo para este cambio y la dejo bloqueada otra vez." if una else
            f"Hay {len(capas)} capas bloqueadas: {_nombres(capas)}. Las desbloqueo solo para este cambio y las dejo bloqueadas otra vez.") \
        + (f" De {'ella' if una else 'ellas'} {'se borra un objeto' if borra == 1 else f'se borran {borra} objetos'}." if borra else "")


def _candados(capas: list[str]) -> tuple[bool, str]:
    """Si las que se abrieron han quedado bloqueadas otra vez, mirandolo."""
    try:
        hay = _capas()
    except Fallo:
        return False, _sin_mirar(capas)
    sueltas = [c for c in capas if c in hay and not hay[c].get("is_locked")]
    if sueltas:
        return False, f"Estas capas han quedado desbloqueadas: {_nombres(sueltas)}. Bloquéalas en AutoCAD."
    return True, ("Sigue bloqueada, comprobado: " if len(capas) == 1 else "Siguen bloqueadas, comprobado: ") + _nombres(capas) + "."


def _sin_mirar(capas: list[str]) -> str:
    return f"No he podido mirar si estas capas siguen bloqueadas: {_nombres(capas)}. Compruébalo en AutoCAD."


def _foto() -> ev.Foto:
    """El plano entero, objeto a objeto. Si algo cambia mientras se lee, se lee otra vez."""
    for vuelta in range(3):
        try:
            return ev.foto(_pide, TOPE)
        except Fallo as fallo:
            if fallo.code == "FOTO_GRANDE":
                raise Fallo(f"El dibujo tiene más de {TOPE} objetos: es demasiado para hacerlo de una vez. No he tocado nada.", "PLANO_GRANDE", 413) from None
            if ev.codigo(fallo) not in ("QUERY_CHANGED", "FOTO_MOVIDA"):
                if fallo.code in ("FOTO_A_MEDIAS", "FOTO_CONTADOR"):
                    raise Fallo("No he podido leer el dibujo entero, así que no toco nada. Prueba otra vez cuando AutoCAD esté libre.", "PLANO_A_MEDIAS", 502) from None
                raise
            time.sleep(PAUSA)
    raise Fallo("El dibujo está cambiando mientras lo leo. Déjalo quieto un momento y vuelve a pedirlo. No he tocado nada.", "PLANO_A_MEDIAS", 409)


def _guion(plazo: float = 60, **datos) -> dict:
    return guion_cad.resultado(_pide("dwg_send_code", guion_cad.orden("project", **datos), plazo))


def _con_huella() -> tuple[ev.Foto, str, str]:
    """El plano, su huella y su archivo, del mismo momento. Sin huella: el guion de LIV no se puede usar aqui."""
    if _SIN_GUION or not programas._con_scripts(programas.POR_ID["autocad"]):
        return _foto(), "", ""
    for _vuelta in range(3):
        try:
            dice = _guion(modo="mira")
            una = dice["huella"]
            foto = _foto()
            if _guion(modo="mira")["huella"] == una:
                return foto, una, str(dice.get("archivo") or "")
        except Fallo as fallo:
            if fallo.code in ("PROGRAMA_CERRADO", "PLANO_A_MEDIAS", "PLANO_GRANDE"):
                raise
            return _foto(), "", ""                # sin codigo en AutoCAD, o no lo entiende: se hace de la otra manera
    raise Fallo("El dibujo está cambiando mientras lo leo. Déjalo quieto un momento y vuelve a pedirlo. No he tocado nada.", "PLANO_A_MEDIAS", 409)


def _aclara(dibujo: dict) -> str:
    """Si en ese dibujo quedo un cambio sin saberse, se mira ahora. Si ya se sabe, se dice; si no, no se propone otro."""
    fila = historial.pendiente(dibujo)
    if fila is None:
        return ""
    queda = _mira_como_quedo(fila, dibujo)
    return f"Mi cambio anterior ({historial.nombre(fila)}) " + ("no se hizo: lo acabo de comprobar." if queda.estado == "fallida" else "SÍ se hizo: lo acabo de comprobar. No lo pidas dos veces.")


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV»: mirar el plano y ver si aquel cambio se hizo. Solo lee."""
    fila = historial.busca(cual)
    _, pid, suyo = fila.op.destino.split(":", 2)
    dibujo = {"pid": pid, "id": suyo, "titulo": fila.tarjeta.get("dibujo") or ""}
    with programas.CAD:
        _abre()
        try:
            programas._fija_dibujo(dibujo)
        except Fallo as fallo:
            raise Fallo(f"Para comprobarlo tengo que ver «{dibujo['titulo'] or 'ese dibujo'}» tal como quedó, y no lo tengo delante. Ponlo delante en AutoCAD y vuelve a pulsar. "
                        "Si ya lo cerraste, míralo tú y dime cómo está.", "PLANO_NO_DELANTE", 409) from fallo
        queda = _mira_como_quedo(fila, dibujo)
    return "Lo he mirado: ese cambio " + ("no se hizo." if queda.estado == "fallida" else "sí se hizo.")


def _mira_como_quedo(fila: almacen.Fila, dibujo: dict) -> operaciones.Operacion:
    """Releer el plano por un cambio que quedo sin saberse, y anotarlo. Si sigue sin saberse, es un fallo."""
    # Aqui nadie mas de LIV esta escribiendo: si pone «enviando» es que no se pudo anotar como acabo.
    fila, prueba = dataclasses.replace(fila, op=operaciones.al_abrir(fila.op)), almacen.evidencia(fila.op.id)
    if prueba is None:
        raise historial.sin_aclarar(fila)
    if "suelta" in prueba:
        que, sigue = _mira_suelta(dibujo, prueba, not historial.contesto_mal(fila.op.ultimo))
        como = None
    else:
        antes = ev.Foto.leida(prueba["foto"])
        que, como, sigue = _como_queda(dibujo, antes, prueba["ordenes"], fila.op.ultimo.sabido, prueba["mm"], prueba["factor"])
    queda = historial.guarda_vista(fila, que, sigue, _cuenta(como))
    if queda.ocupa:
        raise historial.sin_aclarar(fila)
    return queda


def propone(args: dict) -> Propuesta:
    """Lo que se ensena al pedir permiso. Aqui se decide todo: despues solo se hace lo que se ha visto."""
    with programas.CAD:
        _abre()
        dibujo = programas._confirma_dibujo()
        aclarado = _aclara(dibujo)
        info, documentos = _pide("dwg_get_drawing_info"), _pide("dwg_list_open_documents").get("documents") or []
        foto, huella, archivo = _con_huella()
        ruta, sin_guardar = copia_plano.archivo(dibujo, documentos, archivo)
        if foto.dibujo != dibujo["id"]:
            raise Fallo("Has cambiado de dibujo mientras lo miraba. No he tocado nada: vuelve a pedirlo.", "AUTOCAD_OTRO", 409)
        plan = _prepara(args, dibujo, foto, SUYAS.get(str(info.get("insunits") or "").lower(), ""), bool(huella))
    avisa = [aclarado or historial.dudoso(dibujo)]
    if str(info.get("current_space") or "").lower() == "paper":
        avisa.append(f"Estás viendo la presentación «{info.get('current_layout') or 'Layout'}» y el cambio se hace en Modelo. Pasa a la pestaña Modelo para verlo bien.")
    if sin_guardar is not False:
        avisa.append(("Tienes cambios sin guardar en este plano" if sin_guardar else "No sé si tienes cambios sin guardar en este plano")
                     + ": la copia que hago antes llevará lo último que guardaste. Si quieres que lo lleve todo, guarda antes de aprobar.")
    if not huella:
        avisa.append(operaciones.limite(SIN_CODIGO))
    plan["ojo"] = [a for a in avisa if a] + plan["ojo"]
    texto = "\n".join(["Programa: AutoCAD", "Dibujo: " + (dibujo["titulo"] or "sin nombre"), *plan["puntos"], *("OJO: " + o for o in plan["ojo"]), "",
                      "Órdenes, en una sola operación:", *(f"{o['cmd']} · {len(o['params']['handles'])} objetos" for o in plan["ordenes"]),
                      "", "Lo hace " + ("el guion fijo de LIV, que antes comprueba que el dibujo sea el que has aprobado." if huella else "el conector de AutoCAD.")])
    return Propuesta.de(texto, **plan, huella=huella, archivo=str(ruta), foto=foto.escrita())


def claro(propuesta: Propuesta | None) -> dict:
    if propuesta is None:
        return {}
    plan = propuesta.datos
    titulo = plan["dibujo"]["titulo"]
    return {"que": plan["que"], "donde": "AutoCAD" + (f" · {titulo}" if titulo else ""), "puntos": plan["puntos"], "ojo": plan["ojo"],
            "vuelta": f"Se hace entero o nada, y no guarda el archivo. Antes dejo una copia en {copia_plano.DONDE}. Para volver atrás, cierra el dibujo sin guardar: Ctrl+Z puede no "
                      "deshacerlo.", "si": "Sí, hazlo"}


def hace(args: dict, propuesta: Propuesta | None = None) -> str:
    """Una copia del archivo, el cambio y volver a leerlo. Se manda una sola vez: si no se sabe como quedo, no se repite."""
    if not args.get("pasos"):
        return mira()
    if propuesta is None:
        raise Fallo("Un plano no se cambia sin el permiso de la persona.", "AUTOCAD_PERMISO", 403)
    visto = propuesta.datos
    dibujo, antes, prueba = visto["dibujo"], ev.Foto.leida(visto["foto"]), {k: visto[k] for k in ("foto", "ordenes", "mm", "factor")}
    with programas.CAD:                           # entre fijar el dibujo y escribir no se mete nadie de LIV
        _abre()
        apunte = _apunta(args, visto)             # desde aqui, este dibujo es de este cambio
        try:
            programas._fija_dibujo(dibujo)
            antes = _sigue_igual(antes, bool(visto["huella"]))
            prueba["foto"][1] = antes.contador
            ruta, _sin_guardar = copia_plano.archivo(dibujo, _pide("dwg_list_open_documents").get("documents") or [], visto["archivo"])
            copia = copia_plano.haz(ruta)
            _o_no_se_hace(lambda: apunte.envia(copia, prueba, str(ruta)))        # queda escrito ANTES de llamar
        except BaseException as exc:
            apunte.no_sale(exc)
            raise
        fallo = None
        try:
            _manda(visto)
        except BaseException as exc:              # noqa: BLE001 - pase lo que pase, queda anotado lo que consta
            fallo = exc
        sabido = apunte.responde(fallo)
        if sabido == operaciones.RECHAZADO or (fallo is not None and not isinstance(fallo, Exception)):
            raise fallo
        que, como, sigue = _como_queda(dibujo, antes, visto["ordenes"], sabido, visto["mm"], visto["factor"])
        apunte.observa(que, sigue, _cuenta(como))
        candados = (True, "") if not visto["abre"] else (False, _sin_mirar(visto["abre"])) if sigue else _candados(visto["abre"])
        try:
            _pide("dwg_zoom_extents")
        except Fallo:
            pass                                  # encuadrar es un detalle: el trabajo ya esta hecho
    return _dice(visto, apunte, copia, como, antes, candados)


def _dice(visto: dict, apunte: historial.Apunte, copia: str, como, antes: ev.Foto, candados: tuple[bool, str]) -> str:
    """Lo que se cuenta: lo que consta, y nada mas."""
    o = apunte.op
    cola = "\nEl archivo no se ha guardado. " + f"El plano como estaba en el disco queda en {copia_plano.DONDE}: «{copia}»." \
        + ("" if apunte.anotado else "\nOJO: esto no lo he podido anotar en el historial. Mira si queda sitio en el disco.") \
        + ("" if candados[0] else "\nOJO, díselo a la persona: " + candados[1])
    puntos = "\n- " + "\n- ".join(visto["puntos"])
    if o.estado == "completada":
        return historial.como_quedo(o) + puntos + (f"\n{candados[1]}" if candados[0] and candados[1] else "") + cola
    if o.estado == "parcial":
        mal = collections.Counter(antes.objetos[h].capa if h in antes.objetos else "?" for h in (*como.distintos, *como.faltan, *como.vuelven))
        n = sum(mal.values())
        fallo = Fallo(f"AutoCAD dice que lo ha hecho, pero {n} objetos no han quedado como se esperaba, en las capas: {_nombres(f'{c} ({k})' for c, k in mal.most_common(6))}. "
                      "O el cambio no les ha llegado bien, o la persona ha tocado algo mientras. No lo repitas: díselo y que lo mire." + puntos + cola, "PLANO_PARCIAL", 409)
        fallo.claro = f"Hecho, pero {n} objetos no han quedado como se esperaba. Mira el plano. Para volver atrás, ciérralo sin guardar." + ("" if candados[0] else " " + candados[1])
        return _lanza(fallo)
    if o.estado == "fallida":
        dice = historial.como_quedo(o)
        fallo = Fallo(dice + " El plano está como antes. Si la persona quiere, se puede volver a pedir.", "PLANO_NO_SE_HIZO", 502)
        fallo.claro = dice + " El plano está como antes."
        return _lanza(fallo)
    fallo = historial.sin_saber(o, cola)
    fallo.claro = "No sé si se hizo. Mira el plano y dime si está hecho o no." + ("" if candados[0] else " " + candados[1])
    return _lanza(fallo)


def _lanza(fallo: Fallo):
    raise fallo


def _manda(visto: dict) -> None:
    """El cambio. Con el guion, AutoCAD comprueba en ese instante que el dibujo es el aprobado, y si no, no toca nada."""
    if not visto["huella"]:
        _pide("dwg_batch_execute", {"commands": json.dumps(visto["ordenes"]), "atomic": True}, ESPERA)
        return
    try:
        dicho = _guion(ESPERA, modo="cambia", espera=visto["huella"], pasos=visto["guion"], **({"abre": visto["abre"]} if visto["abre"] else {}))["resultado"]
    except Fallo as fallo:
        if fallo.code in ("GUION_FALLO", "GUION_NO_EMPEZO"):
            _SIN_GUION.append(1)                  # si aqui no le va bien, la proxima vez se hace con el conector
        raise
    if dicho == "CAPA_BLOQUEADA":
        raise Fallo("Se ha bloqueado una capa después de que lo aprobaras, y no estaba en la tarjeta. No he cambiado nada: vuelve a pedirlo y te la enseño.", "PLANO_BLOQUEADA", 409)
    if dicho == "OTRO_DIBUJO":
        raise _ha_cambiado()
    if dicho != "CAMBIADO":
        raise Fallo("El guion de AutoCAD no ha entendido el cambio. No ha tocado nada.", "GUION_NO_EMPEZO", 502)


def _ha_cambiado() -> Fallo:
    return Fallo("El dibujo ha cambiado desde que lo aprobaste. No he tocado nada: vuelve a pedirlo y te enseño cómo queda.", "PLANO_CAMBIO", 409)


def _sigue_igual(antes: ev.Foto, lo_mira_el_guion: bool) -> ev.Foto:
    """La foto de antes con el contador de ahora mismo. Sin el guion, hay que comprobar aqui que nadie lo ha tocado."""
    dibujo, contador = ev.contador(_pide)
    if dibujo != antes.dibujo:
        raise _ha_cambiado()
    if not lo_mira_el_guion and contador != antes.contador:
        ahora = _foto()
        if ahora.dibujo != antes.dibujo or ahora.objetos != antes.objetos:
            raise _ha_cambiado()
        contador = ahora.contador
    return dataclasses.replace(antes, contador=contador)


def _contesta() -> bool:
    """AutoCAD atiende en orden: si contesta a una lectura, lo de antes ya acabo. Leer es lo unico que se repite."""
    hasta = time.monotonic() + PACIENCIA
    while time.monotonic() < hasta:
        try:
            ev.contador(_pide)
            return True
        except Fallo:
            try:
                _abre()                           # si se cayo el conector, otro
            except Fallo:
                pass
            time.sleep(PAUSA)
    return False


def _como_queda(dibujo: dict, antes: ev.Foto, ordenes: list, sabido: str, mm: float | None, factor: float):
    """Releer el plano y compararlo con lo previsto. Da que se ve, en que se basa y si AutoCAD puede seguir con ello."""
    if sabido == operaciones.SIN_RESPUESTA and not _contesta():
        return operaciones.ILEGIBLE, None, True
    try:
        programas._fija_dibujo(dibujo)
        hay = _foto()
        if sabido == operaciones.SIN_RESPUESTA and hay.contador == antes.contador:
            time.sleep(PAUSA)                     # antes de decir que no se hizo, se mira dos veces
            hay = _foto()
    except Fallo:
        return operaciones.ILEGIBLE, None, False
    if hay.dibujo != antes.dibujo:
        return operaciones.ILEGIBLE, None, False
    que, como = ev.observa(antes, ev.espera(antes, ordenes), hay, mm, factor)
    return que, como, False


def _cuenta(como) -> dict:
    return {"dice": como.dice, "mal": len(como.distintos) + len(como.faltan) + len(como.vuelven)} if como else {}


# ───── Las ordenes de una en una (`usar_programa`): el mismo control ─────

def suelta(dibujo: dict, herramienta: str, datos: dict, que: str, puntos: list, manda, rastro: bool):
    """Mandar una orden suelta. Se apunta antes, se manda una vez y, si no se sabe como quedo, el dibujo se queda ocupado.
    `rastro`: si lo que hace esa orden mueve el contador de cambios del dibujo. Quien llama tiene `programas.CAD`."""
    apunte = _reclama(dibujo, lambda: historial.Apunte.suelta(dibujo, herramienta, datos, que, puntos))
    try:
        programas._fija_dibujo(dibujo)
        contador, archivo = _de_antes(dibujo)
        prueba = {"suelta": True, "contador": contador, "rastro": rastro, "aparte": None if rastro else _aparte(herramienta, datos, archivo)}
        _o_no_se_hace(lambda: apunte.envia("", prueba, archivo))        # queda escrito ANTES de llamar
    except BaseException as exc:
        apunte.no_sale(exc)
        raise
    salida = fallo = None
    try:
        salida = manda()
    except BaseException as exc:                  # noqa: BLE001 - pase lo que pase, queda anotado lo que consta
        fallo = exc
    sabido = apunte.responde(fallo)
    if fallo is None:
        apunte.observa(operaciones.ILEGIBLE)      # AutoCAD dice que esta hecho; nadie lo ha comprobado, y asi se apunta
        return salida
    if sabido == operaciones.RECHAZADO or not isinstance(fallo, Exception):
        raise fallo
    if sabido == operaciones.REVERTIDO:
        apunte.observa(operaciones.ILEGIBLE)
        raise fallo
    corto = not historial.contesto_mal(apunte.op.ultimo)
    vista, sigue = _mira_suelta(dibujo, prueba, corto)
    apunte.observa(vista, sigue)
    if apunte.op.estado == "fallida":
        if not corto:
            raise fallo                           # dio un error y no cambio nada: lo que dijo es lo util
        dice = historial.como_quedo(apunte.op)
        fallo = Fallo(dice + " Si la persona quiere, se puede volver a pedir.", "PLANO_NO_SE_HIZO", 502)
        fallo.claro = dice
        raise fallo
    porque = "" if corto else (f" AutoCAD contestó con un error ({str(fallo)[:300]}), "
                               + ("pero algo ha cambiado." if vista == operaciones.OTRA_COSA else "y no puedo comprobar si llegó a hacer algo."))
    fallo = historial.sin_saber(apunte.op, porque)
    fallo.claro = "No sé si se hizo. Mira el plano y dime si está hecho o no."
    raise fallo


def _de_antes(dibujo: dict) -> tuple[list | None, str]:
    """El contador de cambios y el archivo del dibujo. Si no se pueden leer, se sigue sin ellos: solo sirven para aclarar despues."""
    try:
        contador = list(ev.contador(_pide))
    except Fallo:
        contador = None
    try:
        archivo = next((str(d.get("path") or "") for d in _pide("dwg_list_open_documents").get("documents") or [] if d.get("document_id") == dibujo["id"]), "")
    except Fallo:
        archivo = ""
    return contador, archivo if re.search(r"[\\/]", archivo) else ""


def _sello(ruta: str) -> list | None:
    """Como esta un archivo ahora: vacio si no existe, None si no se puede saber."""
    try:
        s = os.stat(ruta)
        return [s.st_size, s.st_mtime_ns]
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        return None


def _variable(nombre: str):
    """Lo que vale una variable de AutoCAD. None si no es de las que se dejan leer."""
    hay = _pide("dwg_get_variables").get("variables")
    vale = {str(k).upper(): v for k, v in hay.items()}.get(nombre) if isinstance(hay, dict) else None
    return None if vale is None or str(vale).startswith("error:") else [vale]


def _aparte(herramienta: str, datos: dict, archivo: str) -> dict | None:
    """Lo que hay que mirar para saber si se hizo una orden que no se nota en el dibujo: su archivo o su variable, como estan
    antes. None si no hay nada que lo demuestre: entonces, si no sale bien, no se sabe."""
    if herramienta in ("dwg_save_drawing", "dwg_export_dxf"):
        suyo = herramienta == "dwg_save_drawing" and not datos.get("output_path")
        ruta = archivo if suyo else str(datos.get("output_path") or "")
        # Solo si se esta mirando el mismo sitio donde escribe AutoCAD: una ruta entera, de una carpeta que se ve.
        if not (os.path.isabs(ruta) and ruta.lower().endswith(".dxf" if herramienta == "dwg_export_dxf" else ".dwg") and os.path.isdir(os.path.dirname(ruta))):
            return None
        sello = _sello(ruta)
        return None if sello is None or suyo and not sello else {"archivo": ruta, "sello": sello}
    if herramienta == "dwg_set_system_variable":
        nombre = str(datos.get("name") or "").upper()
        try:
            vale = _variable(nombre)
        except Fallo:
            vale = None
        return None if vale is None else {"variable": nombre, "vale": vale}
    return None


def _aparte_igual(aparte: dict | None) -> bool | None:
    """Si eso esta como antes de la orden. None si no se puede saber."""
    if not aparte:
        return None
    ahora = _sello(aparte["archivo"]) if "archivo" in aparte else _variable(aparte["variable"])
    return None if ahora is None else ahora == (aparte["sello"] if "archivo" in aparte else aparte["vale"])


def _mira_suelta(dibujo: dict, prueba: dict, corto: bool) -> tuple[str, bool]:
    """Que se ve despues de una orden suelta que no salio bien, y si AutoCAD puede seguir con ella. `corto`: si no contesto.
    Que haya contestado con un error no prueba que no hiciera nada, y que el dibujo no cambie solo lo prueba para lo que
    cambia el dibujo: de lo demas se mira su archivo o su variable, y si no los hay, no se sabe."""
    if corto and not _contesta():
        return operaciones.ILEGIBLE, True
    if not prueba["contador"]:
        return operaciones.ILEGIBLE, False
    try:
        programas._fija_dibujo(dibujo)
        for vez in range(2 if corto else 1):      # antes de decir que no se hizo, se mira dos veces
            if vez:
                time.sleep(PAUSA)
            if list(ev.contador(_pide)) != prueba["contador"]:
                return operaciones.OTRA_COSA, False
            igual = True if prueba["rastro"] else _aparte_igual(prueba.get("aparte"))
            if igual is not True:
                return operaciones.ILEGIBLE if igual is None else operaciones.OTRA_COSA, False
    except Fallo:
        return operaciones.ILEGIBLE, False
    return operaciones.SIN_CAMBIOS, False


def _apunta(args: dict, visto: dict) -> historial.Apunte:
    return _reclama(visto["dibujo"], lambda: historial.Apunte(visto["dibujo"], "plano_autocad", args["pasos"], visto["ordenes"], {
        "dibujo": visto["dibujo"].get("titulo") or "", "que": visto["que"], "puntos": visto["puntos"], "ojo": visto["ojo"],
        "para": str(args.get("para_que") or "").strip()[:200]}))


def _reclama(dibujo: dict, apunta) -> historial.Apunte:
    """Coger el dibujo para un cambio. Si ya lo tiene otro, o no se sabe, no se hace."""
    try:
        return _o_no_se_hace(apunta)
    except almacen.Ocupado:
        fila = historial.pendiente(dibujo)
        raise (historial.sin_aclarar(fila) if fila else Fallo("Hay otro cambio en marcha en este dibujo. No he tocado nada.", "PLANO_OCUPADO", 409)) from None


def _o_no_se_hace(anota):
    """Lo que no se puede anotar no se hace."""
    try:
        return anota()
    except Fallo as fallo:
        if fallo.code in ("ALMACEN_NUEVO", "ALMACEN_OCUPADO", "HISTORIAL_POR_REVISAR"):
            raise
        if fallo.code == "ALMACEN_OTRO":
            raise Fallo("Otro cambio se me ha adelantado en este dibujo. No he tocado nada: vuelve a pedirlo.", "PLANO_OCUPADO", 409) from fallo
        raise Fallo("No he tocado el plano: antes de cambiar algo lo anoto en el historial, y el disco no me deja escribir. Mira si queda sitio "
                    "y vuelve a pedirlo.", "PLANO_SIN_ANOTAR", 507) from fallo


def ve(args: dict) -> str:
    pasos = [str(p.get("que")) for p in args.get("pasos") or [] if isinstance(p, dict) and p.get("que") in QUE]
    return "AutoCAD · " + (", ".join(pasos) + " el plano" if pasos else "mirar el plano y sus capas")
