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
import time

from . import autocad, control_cad, copia_plano, ejecuta_cad, evidencia_cad as ev, guion_cad, historial, operaciones, orden_cad, programas, vista_plano
from .errores import Fallo
from .propuesta import Propuesta


ORDENES = 20                                      # las que admite su conector en una sola operacion
PAGINA = 65_536                                   # letras por pagina al leer
ESPERA = 300
UNIDAD = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "pulgadas": 25.4, "pies": 304.8}
SUYAS = {"millimeters": "mm", "centimeters": "cm", "meters": "m", "inches": "pulgadas", "feet": "pies"}
QUE = ("limpiar", "capas", "escalar", "centrar")  # y en este orden se hacen, se pidan como se pidan
SIN_CODIGO = operaciones.Capacidades("destino", True)      # lo que asegura su conector sin el guion, medido en el ensayo
_SIN_GUION: list = []                             # si el guion de LIV ha fallado en esta sesion
LEJOS = 20                                        # un objeto a mas de tantas veces el tamano del plano esta suelto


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
        pagina = autocad.pide("dwg_query_entities", datos)
        for e in pagina.get("entities") or []:
            if isinstance(e, dict) and e.get("handle"):
                out[str(e["handle"])] = {"id": str(e["handle"]), "capa": str(e.get("layer") or "0"), "caja": _caja(e)}
        if len(out) > ejecuta_cad.TOPE:
            raise Fallo(f"El dibujo tiene más de {ejecuta_cad.TOPE} objetos: es demasiado para hacerlo de una vez. No he tocado nada.", "PLANO_GRANDE", 413)
        salida = pagina.get("output") if isinstance(pagina.get("output"), dict) else {}
        sigue = next((s["arguments"] for s in salida.get("next_calls") or [] if isinstance(s, dict) and isinstance(s.get("arguments"), dict)), None)
        if not sigue:
            if salida.get("complete") is not True:      # a medias no se decide nada: se escalaria solo un trozo
                raise Fallo("No he podido leer el dibujo entero, así que no toco nada. Prueba otra vez cuando AutoCAD esté libre.", "PLANO_A_MEDIAS", 502)
            return list(out.values())
        datos = sigue
    raise Fallo("El dibujo no se acaba de leer. No he tocado nada.", "PLANO_A_MEDIAS", 502)


def _capas() -> dict[str, dict]:
    return {str(c.get("name")): c for c in autocad.pide("dwg_list_layers").get("layers") or [] if isinstance(c, dict) and c.get("name")}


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
    with autocad.CAD:
        autocad.abre()
        autocad.confirma()
        objetos, capas, info = _objetos(), _capas(), autocad.pide("dwg_get_drawing_info")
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
                    + ("." if programas.con_scripts(programas.POR_ID["autocad"]) else ", o enciende los scripts de AutoCAD en «Conexiones»: con ellos las abro y las vuelvo a bloquear yo."),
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


def _guion(plazo: float = 60, **datos) -> dict:
    return guion_cad.resultado(autocad.pide("dwg_send_code", guion_cad.orden("project", **datos), plazo))


def _con_huella() -> tuple[ev.Foto, str, str]:
    """El plano, su huella y su archivo, del mismo momento. Sin huella: el guion de LIV no se puede usar aqui."""
    if _SIN_GUION or not programas.con_scripts(programas.POR_ID["autocad"]):
        return ejecuta_cad.foto(), "", ""
    for _vuelta in range(3):
        try:
            dice = _guion(modo="mira")
            una = dice["huella"]
            foto = ejecuta_cad.foto()
            if _guion(modo="mira")["huella"] == una:
                return foto, una, str(dice.get("archivo") or "")
        except Fallo as fallo:
            if fallo.code in ("PROGRAMA_CERRADO", "PLANO_A_MEDIAS", "PLANO_GRANDE"):
                raise
            return ejecuta_cad.foto(), "", ""                # sin codigo en AutoCAD, o no lo entiende: se hace de la otra manera
    raise Fallo("El dibujo está cambiando mientras lo leo. Déjalo quieto un momento y vuelve a pedirlo. No he tocado nada.", "PLANO_A_MEDIAS", 409)


# ───── El antes y el despues, dibujados ─────

PUNTOS, SEGUNDOS = 400_000, 12                    # lo que se lee como mucho para un dibujo


def _ocultos(n: int) -> str:
    return "Un objeto está en una capa apagada o congelada y no se dibuja." if n == 1 else f"{n} objetos están en capas apagadas o congeladas y no se dibujan."


def _de(objetos: dict) -> list[dict]:
    return [{"caja": (o.caja[0], o.caja[1], o.caja[3], o.caja[4]) if o.caja else None} for o in objetos.values()]


def _mide(objetos: dict) -> str:
    m = _marco(_de(objetos))[0]
    return f"{_n(m[2] - m[0])} × {_n(m[3] - m[1])}" if m else ""


def _lineas(marco: list[float], objetos: dict) -> tuple[dict, list[str]]:
    """Las lineas del plano, leidas por partes, y lo que hay que avisar de ellas. Si no se pueden leer, los recuadros."""
    if not programas.con_scripts(programas.POR_ID["autocad"]):
        return vista_plano.de_cajas(objetos, marco), ["Con los scripts de AutoCAD apagados no puedo leer las líneas: cada objeto es su recuadro."]
    trazos, desde, puntos, corto, hasta = {}, 0, 0, False, time.monotonic() + SEGUNDOS
    try:
        while desde >= 0:
            hoja = guion_cad.resultado(autocad.pide("dwg_send_code", guion_cad.orden_trazos(marco=marco, desde=desde, tope=60_000, plazo_ms=2500)))
            if hoja["resultado"] != "TRAZADO":
                raise Fallo("AutoCAD no ha leído las líneas.", "VISTA_RARA", 502)
            trazos.update(vista_plano.lee(hoja["datos"]))
            puntos, corto, antes, desde = puntos + int(hoja["puntos"]), corto or bool(hoja.get("corto")), desde, int(hoja["sigue"])
            if desde >= 0 and (desde <= antes or puntos > PUNTOS or time.monotonic() > hasta):
                corto = True
                break
    except (Fallo, KeyError, TypeError, ValueError):
        if not trazos:
            return vista_plano.de_cajas(objetos, marco), ["No he podido leer las líneas del plano: cada objeto es su recuadro."]
        corto = True
    return trazos, ["El plano es muy grande: en el dibujo faltan objetos. Los números sí los cuentan todos."] if corto else []


def _ocultas() -> set[str]:
    return {c for c, x in _capas().items() if x.get("is_off") or x.get("is_frozen")}


def _dibuja(plan: dict, foto: ev.Foto) -> str:
    """El plano como esta, con lo que se va a borrar y a cambiar en su color. Es una ayuda: si no sale, se pide permiso igual."""
    try:
        marco = _marco(_de(foto.objetos))[0]
        if not marco:
            return ""
        marco, cual, ocultas = vista_plano.encuadre(marco), vista_plano.nuevo(), _ocultas()
        fuera, pasan = ({h for o in plan["ordenes"] if o["cmd"] == que for h in o["params"]["handles"]} for que in ("erase_entities", "change_layer"))

        def grupo(h, ver=True):
            o = foto.objetos.get(h)
            return "" if o is None or (ver and o.capa in ocultas) else "borra" if h in fuera else "capa" if h in pasan else "queda"
        trazos, avisos = _lineas(marco, foto.objetos)
        cuenta = collections.Counter(grupo(h, False) for h in foto.objetos)
        n = sum(o.capa in ocultas for o in foto.objetos.values())
        if n:
            avisos.append(_ocultos(n))
        vista_plano.guarda(cual, {"v": 1, "titulo": plan["dibujo"].get("titulo") or "", "que": plan["que"], "hoja": vista_plano.hoja(marco), "marco": marco,
                                  "antes": {**vista_plano.reparte(trazos, grupo), "cuenta": cuenta, "mide": _mide(foto.objetos), "avisos": avisos},
                                  "despues": None, "mide_despues": _mide(ev.espera(foto, plan["ordenes"]))})
        return cual
    except Exception:                             # noqa: BLE001 - un dibujo no puede parar un permiso
        return ""


def _dibuja_hecho(visto: dict, hay: ev.Foto | None, como) -> None:
    """El plano despues del cambio, solo con lo que se ha leido de el: `hay` es la misma lectura con la que se comprueba, y de
    ella salen los objetos, los numeros y lo que mide. Lo previsto no se mezcla: si no hay lectura, se dice."""
    try:
        dibujo = json.loads(vista_plano.abre(visto["vista"]))
    except (Fallo, ValueError):
        return
    despues = None
    try:
        if hay is not None:
            despues = _leido(visto, dibujo, hay, como)
    except Exception:                             # noqa: BLE001 - el cambio ya esta hecho y contado: el dibujo es una ayuda
        pass
    try:
        vista_plano.guarda(visto["vista"] + "d", {**dibujo, "despues": despues, **({} if despues else {"sin_lectura": True})})
    except (Fallo, OSError):
        pass


def _leido(visto: dict, dibujo: dict, hay: ev.Foto, como) -> dict:
    ocultas, eran = _ocultas(), {h: o.capa for h, o in ev.Foto.leida(visto["foto"]).objetos.items()}
    pasan = {h for o in visto["ordenes"] if o["cmd"] == "change_layer" for h in o["params"]["handles"]}
    malos = {*como.distintos, *como.vuelven} if como else set()

    def grupo(h, ver=True):
        o = hay.objetos.get(h)
        return "" if o is None else "mal" if h in malos else "" if ver and o.capa in ocultas else "capa" if h in pasan and eran.get(h) != o.capa else "queda"
    trazos, avisos = _lineas(vista_plano.sigue(dibujo["marco"], visto["guion"]), hay.objetos)
    if ev.contador(autocad.pide) != (hay.dibujo, hay.contador):
        avisos.append("El plano ha cambiado mientras lo dibujaba: puede no coincidir con lo comprobado.")
    faltan = len(como.faltan) if como else 0
    if faltan:
        avisos.append("Falta un objeto que debía quedarse: ya no está, y no se puede dibujar." if faltan == 1 else f"Faltan {faltan} objetos que debían quedarse: ya no están, y no se pueden dibujar.")
    sin = sum(h not in trazos for h in malos if h in hay.objetos)
    if sin:
        avisos.append("El que no cuadra cae fuera de este dibujo." if len(malos) == 1 else f"{sin} de los que no cuadran caen fuera de este dibujo.")
    if como is None:
        avisos.append("No he podido compararlo con lo previsto objeto por objeto: esto es lo que hay ahora.")
    n = sum(o.capa in ocultas for o in hay.objetos.values())
    if n:
        avisos.append(_ocultos(n))
    return {**vista_plano.reparte(trazos, grupo), "cuenta": collections.Counter(grupo(h, False) for h in hay.objetos), "mide": _mide(hay.objetos), "avisos": avisos}


def vista_de(propuesta: Propuesta | None) -> str:
    """El dibujo de un cambio ya hecho, si lo hay."""
    cual = str(propuesta.datos.get("vista") or "") + "d" if propuesta is not None else ""
    return cual if vista_plano.hay(cual) else ""


def propone(args: dict) -> Propuesta:
    """Lo que se ensena al pedir permiso. Aqui se decide todo: despues solo se hace lo que se ha visto."""
    with autocad.CAD:
        autocad.abre()
        dibujo = autocad.confirma()
        aclarado = ejecuta_cad.aclara(dibujo)
        info, documentos = autocad.pide("dwg_get_drawing_info"), autocad.pide("dwg_list_open_documents").get("documents") or []
        foto, huella, archivo = _con_huella()
        ruta, sin_guardar = copia_plano.archivo(dibujo, documentos, archivo)
        if foto.dibujo != dibujo["id"]:
            raise Fallo("Has cambiado de dibujo mientras lo miraba. No he tocado nada: vuelve a pedirlo.", "AUTOCAD_OTRO", 409)
        repite = control_cad.si_se_repite(dibujo, "plano_autocad", {"pasos": args["pasos"]}, str(ruta))
        plan = _prepara(args, dibujo, foto, SUYAS.get(str(info.get("insunits") or "").lower(), ""), bool(huella))
        plan["vista"] = _dibuja(plan, foto)
    avisa = [repite.get("dice") or aclarado or historial.dudoso(dibujo)]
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
    return Propuesta.de(texto, **plan, huella=huella, archivo=str(ruta), foto=foto.escrita(), repite=repite)


def claro(propuesta: Propuesta | None) -> dict:
    if propuesta is None:
        return {}
    plan = propuesta.datos
    titulo = plan["dibujo"]["titulo"]
    return {"que": plan["que"], "donde": "AutoCAD" + (f" · {titulo}" if titulo else ""), "puntos": plan["puntos"], "ojo": plan["ojo"],
            "vuelta": f"Se hace entero o nada, y no guarda el archivo. Antes dejo una copia en {copia_plano.DONDE}. Para volver atrás, cierra el dibujo sin guardar: Ctrl+Z puede no "
                      "deshacerlo.", "si": control_cad.boton(plan.get("repite")), "dibujo": plan["vista"]}


def hace(args: dict, propuesta: Propuesta | None = None) -> str:
    """Una copia del archivo, el cambio y volver a leerlo. Se manda una sola vez: si no se sabe como quedo, no se repite."""
    if not args.get("pasos"):
        return mira()
    if propuesta is None:
        raise Fallo("Un plano no se cambia sin el permiso de la persona.", "AUTOCAD_PERMISO", 403)
    visto = propuesta.datos
    dibujo, antes, copia = visto["dibujo"], ev.Foto.leida(visto["foto"]), ""

    def anota():
        return control_cad.Apunte(dibujo, "plano_autocad", args["pasos"], visto["ordenes"], {
            "dibujo": dibujo.get("titulo") or "", "que": visto["que"], "puntos": visto["puntos"], "ojo": visto["ojo"], "para": str(args.get("para_que") or "").strip()[:200],
            **({"vista": visto["vista"]} if visto["vista"] else {}), **({"repite": visto["repite"]["id"]} if visto.get("repite") else {})})

    def prepara():
        nonlocal antes, copia
        antes = _sigue_igual(antes, bool(visto["huella"]))
        prueba = {k: visto[k] for k in ("foto", "ordenes", "mm", "factor")}
        prueba["foto"][1] = antes.contador
        ruta, _sin_guardar = copia_plano.archivo(dibujo, autocad.pide("dwg_list_open_documents").get("documents") or [], visto["archivo"])
        copia = copia_plano.haz(ruta)
        return copia, prueba, str(ruta)

    with autocad.CAD:                             # entre fijar el dibujo y escribir no se mete nadie de LIV
        autocad.abre()
        control_cad.autorizado(dibujo, "plano_autocad", {"pasos": args["pasos"]}, visto.get("repite"), visto["archivo"])
        hecho = ejecuta_cad.lleva(dibujo, anota, prepara, lambda: _manda(visto))
        que, como, sigue, hay = ejecuta_cad.como_queda(dibujo, antes, visto["ordenes"], hecho.sabido, visto["mm"], visto["factor"])
        hecho.apunte.observa(que, sigue, ejecuta_cad.cuenta(como))
        candados = (True, "") if not visto["abre"] else (False, _sin_mirar(visto["abre"])) if sigue else _candados(visto["abre"])
        if visto["vista"] and hecho.apunte.op.estado not in operaciones.SIN_EFECTO:
            _dibuja_hecho(visto, hay, como)
        enfocado = _encuadra(como)
    return _dice(visto, hecho.apunte, copia, como, antes, candados, enfocado)


def _encuadra(como) -> bool:
    """El plano entero, o el primero que no cuadra, para verlo. Encuadrar es un detalle: si no puede, el trabajo ya esta hecho."""
    malo = next((c.id for c in como.casos if c.pasa != "falta"), "") if como else ""
    for cual, datos in ((("dwg_zoom_to_entity", {"handle": malo}),) if malo else ()) + (("dwg_zoom_extents", None),):
        try:
            autocad.pide(cual, datos)
            return cual == "dwg_zoom_to_entity"
        except Fallo:
            continue
    return False


def _dice(visto: dict, apunte: control_cad.Apunte, copia: str, como, antes: ev.Foto, candados: tuple[bool, str], enfocado: bool = False) -> str:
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
        cuantos = "un objeto no ha quedado" if n == 1 else f"{n} objetos no han quedado"
        cuales = [orden_cad.que_le_pasa(c) for c in como.casos]
        visto_ = (" Te lo he dejado centrado en AutoCAD." if n == 1 else " Te he dejado centrado el primero en AutoCAD.") if enfocado else ""
        fallo = Fallo(f"AutoCAD dice que lo ha hecho, pero {cuantos} como se esperaba, en las capas: {_nombres(f'{c} ({k})' for c, k in mal.most_common(6))}. "
                      + "\n- ".join(["Cuáles, y lo que se mide en cada uno:", *cuales]) + (f"\n- y {n - len(cuales)} más" if n > len(cuales) else "") + "\n"
                      "El porqué no consta: no lo inventes. Di cuál es y qué le pasa con esas medidas, y que el resto está comprobado. No lo repitas." + visto_ + puntos + cola, "PLANO_PARCIAL", 409)
        fallo.claro = f"Hecho, pero {cuantos} como se esperaba: {'; '.join(cuales[:2])}{f' y {n - 2} más' if n > 2 else ''}.{visto_} Para volver atrás, cierra el plano sin guardar." + ("" if candados[0] else " " + candados[1])
        return _lanza(fallo)
    if o.estado in operaciones.SIN_EFECTO:
        dice = historial.como_quedo(o)
        dice += "" if "como antes" in dice else " El plano está como antes."
        fallo = Fallo(dice + " " + (control_cad.SI_LO_PIDE if operaciones.no_consta(o) else "Si la persona quiere, se puede volver a pedir."),
                      "PLANO_NO_CONSTA" if operaciones.no_consta(o) else "PLANO_NO_SE_HIZO", 502)
        fallo.claro = dice
        return _lanza(fallo)
    fallo = control_cad.sin_saber(o, cola)
    fallo.claro = "No sé si se hizo. Mira el plano y dime si está hecho o no." + ("" if candados[0] else " " + candados[1])
    return _lanza(fallo)


def _lanza(fallo: Fallo):
    raise fallo


def _manda(visto: dict) -> None:
    """El cambio. Con el guion, AutoCAD comprueba en ese instante que el dibujo es el aprobado, y si no, no toca nada."""
    if not visto["huella"]:
        autocad.pide("dwg_batch_execute", {"commands": json.dumps(visto["ordenes"]), "atomic": True}, ESPERA)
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
    dibujo, contador = ev.contador(autocad.pide)
    if dibujo != antes.dibujo:
        raise _ha_cambiado()
    if not lo_mira_el_guion and contador != antes.contador:
        ahora = ejecuta_cad.foto()
        if ahora.dibujo != antes.dibujo or ahora.objetos != antes.objetos:
            raise _ha_cambiado()
        contador = ahora.contador
    return dataclasses.replace(antes, contador=contador)


def ve(args: dict) -> str:
    pasos = [str(p.get("que")) for p in args.get("pasos") or [] if isinstance(p, dict) and p.get("que") in QUE]
    return "AutoCAD · " + (", ".join(pasos) + " el plano" if pasos else "mirar el plano y sus capas")
