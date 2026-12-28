"""Lo de siempre en un plano de AutoCAD: limpiarlo, ordenar sus capas, escalarlo y centrarlo.

Son tareas mecanicas y repetidas, asi que los pasos los lleva LIV y no el modelo: el solo dice que capas y a que
escala. Se lee el dibujo una vez, se ensena en palabras lo que va a cambiar, y con un clic se hace todo en una sola
operacion de AutoCAD: o entera, o nada. Solo toca el espacio modelo del dibujo que la persona tiene delante.
"""
from __future__ import annotations

import collections
import json
import math

from . import enlaces, historial, operaciones, programas
from .errores import Fallo
from .propuesta import Propuesta, igual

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
YA_NO = {"PLANO_CAPA", "PLANO_NADA", "PLANO_TODO", "PLANO_MEDIDA", "PLANO_CAMBIO"}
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


def _prepara(args: dict, dibujo: dict | None = None) -> dict:
    """Los cambios exactos, objeto a objeto, y como se cuentan. No toca nada. Con `dibujo`, ya esta fijado."""
    pasos = [p for p in args.get("pasos") or [] if isinstance(p, dict)]
    if not pasos or any(p.get("que") not in QUE for p in pasos) or len({p["que"] for p in pasos}) != len(pasos):
        raise Fallo("Cada paso lleva `que`, sin repetir: " + ", ".join(QUE) + ".", "PLANO_PASOS", 400)
    por = {p["que"]: p for p in pasos}
    _abre()
    dibujo = dibujo or programas._confirma_dibujo()
    quedan, capas = _objetos(), _capas()
    if not quedan:
        raise Fallo("En el espacio modelo no hay nada.", "PLANO_NADA", 409)
    cerradas = {c for c, x in capas.items() if x.get("is_locked")}
    tandas, puntos, ojo, titulos = [], [], [], []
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
        puntos.append(f"Borra {len(van)} objetos de {len(fuera)} capas: {_nombres(sorted(fuera), 14)}")
        puntos.append(f"Se quedan {len(quedan)} objetos de: {_nombres(sorted(hay - fuera), 14)}")
        tandas.append(("erase_entities", [o["id"] for o in van], {}, {o["capa"] for o in van}))
    if "capas" in por:
        titulos.append("ordenar capas")
        for c in [c for c in por["capas"].get("cambios") or [] if isinstance(c, dict)]:
            a = str(c.get("a") or "").strip()
            de = _de_verdad(_lista(c.get("de")), {o["capa"] for o in quedan}) - {a}
            if not a or not de:
                raise Fallo("Cada cambio de capas lleva `de` (una o varias) y `a` (la que las recoge).", "PLANO_CAMBIO", 400)
            van = [o for o in quedan if o["capa"] in de]
            color = c.get("color") if isinstance(c.get("color"), int) and 1 <= c["color"] <= 255 else None
            tandas.append(("change_layer", [o["id"] for o in van], {"layer": a, "create_layer": True, **({"color_index": color} if color else {})}, set(de)))
            puntos.append(f"Pasa {len(van)} objetos de {_nombres(sorted(de), 6)} a «{a}»" + ("" if a in capas else ", que es nueva"))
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
        if "centrar" in por:
            titulos.append("centrar")
            puntos.append("Lleva el centro del plano al punto 0,0")
            tandas.append(("move_entities", ids, {"vector": {"x": -cx, "y": -cy, "z": 0}}, suyas))
        if sueltos:
            ojo.append(("Hay un objeto suelto" if sueltos == 1 else f"Hay {sueltos} objetos sueltos") + " muy lejos del plano: también se mueve con él, pero no cuenta para centrarlo.")
    tandas = [t for t in tandas if t[1]]
    tapadas = sorted(cerradas & set().union(*(t[3] for t in tandas), set()))
    if tapadas:
        raise Fallo("Estas capas están bloqueadas y AutoCAD no deja tocarlas: " + _nombres(tapadas) + ". Desbloquéalas y lo hago. No he tocado nada.", "PLANO_BLOQUEADA", 409)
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
    return {"dibujo": dibujo, "ordenes": ordenes, "puntos": puntos, "ojo": ojo, "que": que[0].upper() + que[1:] + " el plano" if titulos != ["ordenar capas"] else "Ordenar las capas del plano"}


def propone(args: dict) -> Propuesta:
    """Lo que se ensena al pedir permiso. Aqui se decide todo: despues solo se hace lo que se ha visto."""
    with programas.CAD:
        plan = _prepara(args)
        try:
            info = _pide("dwg_get_drawing_info")
        except Fallo:
            info = {}                             # es solo para avisar
    if str(info.get("current_space") or "").lower() == "paper":
        plan["ojo"].insert(0, f"Estás viendo la presentación «{info.get('current_layout') or 'Layout'}» y el cambio se hace en Modelo. Pasa a la pestaña Modelo "
                              "para verlo bien.")
    if duda := historial.dudoso(plan["dibujo"]):
        plan["ojo"].insert(0, duda)
    texto = "\n".join(["Programa: AutoCAD", "Dibujo: " + (plan["dibujo"]["titulo"] or "sin nombre"), *plan["puntos"], *("OJO: " + o for o in plan["ojo"]), "",
                      "Órdenes, en una sola operación:", *(f"{o['cmd']} · {len(o['params']['handles'])} objetos" for o in plan["ordenes"])])
    return Propuesta.de(texto, **plan)


def claro(propuesta: Propuesta | None) -> dict:
    if propuesta is None:
        return {}
    plan = propuesta.datos
    titulo = plan["dibujo"]["titulo"]
    return {"que": plan["que"], "donde": "AutoCAD" + (f" · {titulo}" if titulo else ""), "puntos": plan["puntos"], "ojo": plan["ojo"],
            "vuelta": "Se hace entero o nada, y no guarda el archivo. " + VUELTA_CAD, "si": "Sí, hazlo"}


def hace(args: dict, propuesta: Propuesta | None = None) -> str:
    """Sin `pasos`, mirar. Con ellos, lo que dice ESA propuesta y en su dibujo, o nada."""
    if not args.get("pasos"):
        return mira()
    if propuesta is None:
        raise Fallo("Esto solo se hace con el permiso de la persona.", "PLANO_PERMISO", 403)
    visto = propuesta.datos
    with programas.CAD:                           # entre fijar el dibujo y escribir no se mete nadie de LIV
        _abre()
        apunte = _apunta(args, visto)
        try:
            _sigue_igual(args, visto)
            _o_no_se_hace(apunte.envia)           # queda escrito ANTES de llamar
        except BaseException as exc:
            apunte.no_sale(exc)
            raise
        try:
            _pide("dwg_batch_execute", {"commands": json.dumps(visto["ordenes"]), "atomic": True}, ESPERA)
        except BaseException as exc:
            sabido, _anotado = apunte.responde(exc)
            if sabido == operaciones.SIN_RESPUESTA and isinstance(exc, Exception):
                raise _sin_saber() from exc
            raise
        _sabido, anotado = apunte.responde()
        try:
            _pide("dwg_zoom_extents")
        except Fallo:
            pass                                  # encuadrar es un detalle: el trabajo ya esta hecho
    return "Hecho en AutoCAD, en una sola operación:\n- " + "\n- ".join(visto["puntos"]) + "\nEl archivo no se ha guardado." \
        + ("" if anotado else "\nOJO: está hecho, pero no lo he podido anotar en el historial. Mira si queda sitio en el disco.")


def _apunta(args: dict, visto: dict) -> historial.Apunte:
    return _o_no_se_hace(lambda: historial.Apunte(visto["dibujo"], "plano_autocad", args["pasos"], visto["ordenes"], {
        "dibujo": visto["dibujo"].get("titulo") or "", "que": visto["que"], "puntos": visto["puntos"], "ojo": visto["ojo"],
        "para": str(args.get("para_que") or "").strip()[:200]}))


def _o_no_se_hace(anota):
    """Lo que no se puede anotar no se hace."""
    try:
        return anota()
    except Fallo as fallo:
        if fallo.code == "ALMACEN_NUEVO":
            raise
        raise Fallo("No he tocado el plano: antes de cambiar algo lo anoto en el historial, y el disco no me deja escribir. Mira si queda sitio "
                    "y vuelve a pedirlo.", "PLANO_SIN_ANOTAR", 507) from fallo


def _sigue_igual(args: dict, visto: dict) -> None:
    """Que delante este el dibujo aprobado, y que lo que saldria ahora sea lo que se aprobo."""
    programas._fija_dibujo(visto["dibujo"])
    try:
        ahora = _prepara(args, visto["dibujo"])
    except Fallo as fallo:
        if fallo.code not in YA_NO:
            raise
        ahora = {"ordenes": []}                   # se pudo proponer y ya no: tambien es que ha cambiado
    if not igual(visto["ordenes"], ahora["ordenes"]):
        raise Fallo("El dibujo ha cambiado desde que lo aprobaste. No he tocado nada: vuelve a pedirlo y te enseño cómo queda.", "PLANO_CAMBIO", 409)


def _sin_saber() -> Fallo:
    """AutoCAD no contesto. Puede que lo haya hecho despues: ni se da por hecho ni por fallido, y no se repite."""
    fallo = Fallo("AutoCAD no ha contestado, así que NO SÉ si el cambio se ha hecho: puede haberlo terminado después. No lo repitas. Díselo a la persona "
                  "con esas palabras y, si quiere, mira el dibujo con `plano_autocad` sin `pasos` y compáralo con lo que se iba a hacer.", "PLANO_SIN_SABER", 504)
    fallo.claro = "AutoCAD no contestó: no sé si se hizo. Mira el dibujo antes de pedirlo otra vez."
    return fallo


def ve(args: dict) -> str:
    pasos = [str(p.get("que")) for p in args.get("pasos") or [] if isinstance(p, dict) and p.get("que") in QUE]
    return "AutoCAD · " + (", ".join(pasos) + " el plano" if pasos else "mirar el plano y sus capas")
