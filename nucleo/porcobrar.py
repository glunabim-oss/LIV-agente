"""Los estados de pago que se pidieron y siguen sin pagarse: avisar a tiempo, y dejar escrito el recordatorio.

Solo de los que LIV ha hecho. Antes de avisar se mira si consta pagado, por este orden: lo que dijo la persona, los pagos registrados
desde aqui y Monday. En Monday solo vale una fila que lleve ese monto, y solo si es una: con dos posibles no se elige.

- «Sin pagar» quiere decir que no consta. El dinero lo dice el banco, y asi se escribe.
- Si Monday no contesta, no se avisa como si no estuviera pagado: se vuelve a mirar luego, y si sigue sin contestar se dice.
- El recordatorio se abre a medias en la hoja del correo. Lo revisa y lo envia la persona.
- Va en el PC, que es donde estan las cuentas y los documentos.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
from pathlib import Path

from . import agenda, archivos, buzones, cartera, cierre, contactos, correo, cuenta_obra, empresas, entregado, iniciativa, lugar, monday, pc, tablero, vinculos
from .errores import Fallo

OTRA_VEZ = 7                    # dias entre dos avisos del mismo
SIN_MONDAY = 3                  # dias que se espera a que Monday conteste antes de avisar sin el
CADA, TRAS_FALLO = 60.0, 3600.0 # segundos entre dos miradas, y tras no poder leer Monday
JUNTOS = 4                      # en una misma tarjeta
PAGADO = re.compile(r"\b(pagad|cobrad)")
NO_DEL_TODO = re.compile(r"\b(no|sin|por|parcial\w*|impag\w*)\b")
DE_PAGO = re.compile(r"pagad|cobrad|cobrar|pendiente|vencid|parcial|impag|factur|pagar")
_CERROJO = threading.Lock()
_VA = {"mirada": 0.0, "espera": 0.0, "va": False, "hay": None}


# ───── Si consta pagado ─────

def segun_monday(filas: list[dict], p: dict) -> tuple[str, str]:
    """("pagado" | "pendiente" | "", como lo dice). `filas`: las de los tableros de Finanzas, con su tablero."""
    son = []
    for f in filas:
        estado = next((x for x in f["estados"] if DE_PAGO.search(agenda._plano(x["t"]))), None)
        if estado and any((n := cuenta_obra.coteja._monto(t)) is not None and abs(n - p["monto"]) <= 1 for _c, t in f["cifras"]):
            son.append((f, estado["t"]))
    if len(son) != 1:
        return "", ""
    f, dice = son[0]
    llano = agenda._plano(dice)
    return "pagado" if PAGADO.search(llano) and not NO_DEL_TODO.search(llano) else "pendiente", f"«{dice}», en «{f['nombre'][:80]}» de {f['tablero']}"


def _de_monday(o: dict) -> list[dict] | None:
    """Sus filas de Finanzas; None, si no hay Monday o no se sabe donde mirar. Si no contesta, sale como fallo."""
    if not monday.conectado():
        return None
    v = cartera.finanzas(cartera._clave(o))
    if v.get("falta"):
        return None
    if v.get("mal"):
        raise Fallo("Monday no ha dejado leer todos los tableros de Finanzas.", "PORCOBRAR_MONDAY", 502)
    return [{**f, "tablero": t["n"]} for t in v["tableros"] for f in t["filas"]]


# ───── Los que tocan ─────

def _enviado(p: dict) -> dict | None:
    """El correo, o la entrega apuntada, en que salio ese documento: el ultimo que consta."""
    if not p["ruta"]:
        return None
    suyo = entregado._mismo(Path(p["ruta"]).name)[0]
    return next((e for e in reversed(entregado._vivas()) if e["quedo"] == entregado.SALIO and any(d["ruta"] == p["ruta"] or entregado._mismo(d["nombre"])[0] == suyo for d in e["docs"])), None)


def _uno(k: str, o: dict, c: dict, p: dict, hoy: dt.date) -> dict:
    e = _enviado(p)
    desde = max(dt.date.fromisoformat(p["fecha"]), dt.date.fromtimestamp(e["cuando"]) if e else dt.date.min)
    return {"k": f"{k}:{p['id']}", "n": p["n"], "proyecto": o["nombre"], "cuanto": cuenta_obra.dinero(p["monto"], c["moneda"]), "concepto": p["concepto"], "dias": (hoy - desde).days,
            "desde": desde.isoformat(), "mandado": bool(e), "a": entregado._gente(e["quien"]) if e else "", "obra": o["p"]["id"] if o["p"] else 0, "monday": ""}


def sin_pagar(hoy: dt.date | None = None) -> list[tuple[dict, dict, dict]]:
    """(renglon, obra, pago) de cada uno que LIV hizo y no consta pagado aqui, el mas antiguo primero. No mira Monday."""
    hoy, todas, out = hoy or dt.date.today(), cuenta_obra._todas(), []
    for o in vinculos.obras() if todas else []:
        k, c = cuenta_obra._suya(o, todas)
        if c is None:
            continue
        constan = cuenta_obra.pagados(o, c)
        out += [(_uno(k, o, c, p, hoy), o, p) for p in c["pagos"] if p["t"] and p["fecha"] and p["id"] not in constan]
    return sorted(out, key=lambda x: -x[0]["dias"])


def _con_monday(son: list[tuple], ya: dict | None = None) -> tuple[list[dict], bool]:
    """Los mismos, mirados en Monday: los que alli constan pagados se apuntan y salen. Y si algo no se ha podido leer."""
    out, falla, leidas = [], False, {} if ya is None else ya
    for r, o, p in son:
        k = r["k"].split(":")[0]
        if k not in leidas:
            try:
                leidas[k] = _de_monday(o)
            except Fallo:
                leidas[k], falla = False, True
        if leidas[k] is False:
            out.append({**r, "monday": "No he podido mirar Monday."})
            continue
        como, dice = segun_monday(leidas[k] or [], p)
        if como == "pagado":
            cuenta_obra.pon_cobrado(k, p["id"], dt.date.today().isoformat(), "Monday")
            continue
        out.append({**r, "monday": f"En Monday está {dice}." if como else "En Monday no encuentro cuál es." if leidas[k] is not None else ""})
    return out, falla


def _frase(r: dict) -> str:
    hace = "hoy" if r["dias"] <= 0 else "ayer" if r["dias"] == 1 else f"hace {r['dias']} días"
    return f"El estado de pago n.º {r['n']} de «{r['proyecto']}», por {r['cuanto']}, " + (f"se lo mandaste a {r['a']} {hace}" if r["mandado"] else f"lo hiciste {hace}") + " y no me consta pagado"


def _novedad(son: list[dict]) -> dict:
    van = son[:JUNTOS]
    texto = _frase(van[0]) + "." if len(son) == 1 else f"Hay {len(son)} estados de pago que no me constan pagados. El más antiguo: " + _frase(van[0])[0].lower() + _frase(van[0])[1:] + "."
    return {"clase": "porcobrar", "titulo": "por cobrar", "texto": texto, "porcobrar": van, "mas": len(son) - len(van)}


# ───── Avisar ─────

def _busca(son: list[tuple], plazo: int) -> None:
    """En su hilo: Monday puede tardar."""
    try:
        quedan, falla = _con_monday(son)
        if falla:
            _VA["espera"] = time.monotonic() + TRAS_FALLO
            quedan = [r for r in quedan if not r["monday"].startswith("No he podido") or r["dias"] >= plazo + SIN_MONDAY]
        _VA["hay"] = quedan or None
    finally:
        _VA["va"] = False


def toca(ahora: dt.datetime | None = None, ocupada: bool = False) -> list[dict]:
    """Lo que hay que avisar ahora, si algo. La llama el pulso del PC; casi siempre, nada. Con los dias, las horas y la pausa de los demas avisos."""
    if lugar.nube():
        return []
    ahora, c = ahora or dt.datetime.now(), iniciativa.ajustes()
    hoy = ahora.date().isoformat()
    if not c["avisos"] or "cobro" in c["callados"] or ahora.weekday() not in c["dias"] or hoy < c["pausa"] or not c["hora"] <= f"{ahora:%H:%M}" < c["hasta"]:
        return []
    if ocupada or iniciativa._con_otra_cosa(ahora):
        return []
    with _CERROJO:
        if _VA["va"]:
            return []
        if (hay := _VA["hay"]) is not None:
            _VA["hay"] = None
            siguen = {r["k"] for r, _o, _p in sin_pagar(ahora.date())}      # mientras se miraba, pudo decir que ya le pagaron
            hay = [r for r in hay if r["k"] in siguen]
            for r in hay:
                cuenta_obra.pon_dicho(*r["k"].split(":"), (ahora.date() + dt.timedelta(days=OTRA_VEZ)).isoformat())
            return [_novedad(hay)] if hay else []
        reloj = time.monotonic()
        if _VA["mirada"] and reloj - _VA["mirada"] < CADA or reloj < _VA["espera"] or any(lugar.danado(n) for n in ("CUENTAS", "PAGADO", "PROYECTOS")):
            return []
        _VA["mirada"] = reloj
        son = [x for x in sin_pagar(ahora.date()) if x[0]["dias"] >= c["cobro_dias"] and x[2]["luego"] <= hoy]
        if not son:
            return []
        _VA["va"] = True
    try:
        cierre.aparte(_busca, son, c["cobro_dias"], nombre="liv-por-cobrar")
    except BaseException:
        _VA["va"] = False
        raise
    return []


def tarde(_clave, dato: dict, _desde: dt.datetime, ahora: dt.datetime) -> dict | None:
    """Un aviso que no llego a ensenarse: lo que siga sin pagarse, con los dias de hoy."""
    hoy = {r["k"]: r for r, _o, _p in sin_pagar(ahora.date())}
    quedan = [{**hoy[r["k"]], "monday": r["monday"]} for r in dato.get("porcobrar") or [] if r["k"] in hoy]
    return {**dato, **_novedad(quedan)} if quedan else None


# ───── El recordatorio ─────

def _halla(k) -> tuple[dict, dict, dict, dict]:
    clave, _, cual = str(k or "").partition(":")
    c = cuenta_obra._todas().get(clave)
    p = next((p for p in (c or {}).get("pagos", []) if p["id"] == cual), None)
    o = next((o for o in vinculos.obras() if clave in cuenta_obra._claves(o)), None)
    if p is None or o is None:
        raise Fallo("Ese estado de pago ya no está en la cuenta.", "CUENTA_NADA", 404)
    return clave, o, c, p


def _hoja(p: dict) -> Path | None:
    """Lo que se adjunta: su PDF si esta al dia, y si no el documento."""
    if not p["ruta"] or not Path(p["ruta"]).is_file():
        return None
    real = archivos._dentro(Path(p["ruta"]))
    otro = real.with_suffix(".pdf")
    try:
        return otro if otro.is_file() and otro.stat().st_mtime >= real.stat().st_mtime else real
    except OSError:
        return real


def _para(e: dict | None, o: dict) -> tuple[str, str]:
    """(direcciones, nombre para saludar). A quien se le mando; si no consta, el contacto que se llama como el cliente, si es uno."""
    quien = [q for q in e["quien"] if q["correo"]] if e else []
    if not quien and o["cliente"]:
        cliente = agenda._plano(o["cliente"])
        son = [c for c in contactos._todo()["contactos"] if c["correo"] and cliente in (agenda._plano(c["nombre"]), agenda._plano(c["empresa"]))]
        quien = son if len(son) == 1 else []
    limpio = lambda n: re.sub(r'[",;<>\r\n]', " ", n).strip()      # noqa: E731
    return ", ".join(f"{limpio(q['nombre'])} <{q['correo']}>" if limpio(q["nombre"]) else q["correo"] for q in quien), quien[0]["nombre"].split()[0] if len(quien) == 1 and quien[0]["nombre"].split() else ""


def _desde(e: dict | None, o: dict) -> str:
    """La cuenta desde la que se le escribio; si no consta, la de la empresa del proyecto."""
    hay = [c["direccion"] for c in buzones.cuentas()]
    if e and (suya := next((d for d in hay if buzones.igual(d, e["de"])), None)):
        return suya
    de = buzones.de_empresa(cual) if (cual := empresas.de(o)[0]) else []
    return de[0]["direccion"] if len(de) == 1 else ""


def recordatorio(k) -> dict:
    """El correo a medias, con el documento puesto para adjuntar. No envia nada."""
    _clave, o, c, p = _halla(k)
    if not correo.resumen()["puesta"]:
        raise Fallo("Para escribirle hace falta tu correo: ponlo en Ajustes, «Correo».", "CORREO_SIN_CUENTA", 409)
    e, hoja = _enviado(p), _hoja(p)
    para, nombre = _para(e, o)
    falta = [] if para else ["No sé a quién se lo mandaste: pon tú la dirección."]
    if hoja is not None:
        try:
            archivos.baja(hoja)
            correo.adjunta(hoja.name, hoja.read_bytes(), hoja)
        except (Fallo, OSError) as exc:
            falta.append(f"No he podido adjuntar «{hoja.name}»: {exc}")
            hoja = None
    else:
        falta.append("El documento ya no está donde estaba: adjúntalo tú.")
    concepto = f" ({p['concepto']})" if p["concepto"] else ""
    texto = (f"Hola{' ' + nombre if nombre else ''}:\n\nTe escribo por el estado de pago n.º {p['n']}{concepto} del proyecto {o['nombre']}, por {cuenta_obra.dinero(p['monto'], c['moneda'])}, "
             f"del {agenda.fecha_larga(dt.date.fromisoformat(p['fecha'])).split(' ', 1)[1]}. ¿Me puedes confirmar para cuándo está previsto el pago?\n\n"
             + ("Te lo adjunto de nuevo. " if hoja is not None and e else "Te lo adjunto. " if hoja is not None else "") + "Si ya está hecho, no tomes en cuenta este mensaje.\n\nMuchas gracias.")
    return {"para": para, "asunto": f"Estado de pago n.º {p['n']} · {o['nombre']}", "texto": texto, "cuenta": _desde(e, o),
            "dice": " ".join([*falta, "Revisa el monto si llevaba IVA o retención."])}


# ───── La ventana y Claude ─────

def desde_ventana(dato: dict) -> dict:
    hace = str(dato.get("hace") or "")
    if hace == "correo":
        return recordatorio(dato.get("k"))
    clave, o, _c, p = _halla(dato.get("k"))
    if hace == "pagado":
        cuenta_obra.pon_cobrado(clave, p["id"], dt.date.today().isoformat())
        return {"dice": f"Apuntado: el n.º {p['n']} de «{o['nombre']}» ya está pagado."
                        + (" En Monday no he tocado nada: si quieres dejarlo allí, pégame el comprobante." if monday.conectado() else "")}
    if hace == "abre":
        real = _hoja(p)
        if real is None:
            raise Fallo("Ese documento ya no está donde estaba.", "CUENTA_ARCHIVO", 404)
        pc._lanza(str(real), real.name)
        tablero.anota_archivo(real, "abierto")
        return {"dice": ""}
    raise Fallo("Con ese estado de pago no se puede hacer eso.", "PORCOBRAR_HACE", 400)


def dice(proyecto="") -> str:
    """Para Claude: lo pedido que no consta pagado, mirado ahora en Monday."""
    son = sin_pagar()
    if str(proyecto or "").strip():
        o = cuenta_obra._obra(proyecto)
        son = [x for x in son if cartera._clave(x[1]) == cartera._clave(o)]
        if not son:
            return cuenta_obra._dice(o)
    quedan, falla = _con_monday(son)
    if not quedan:
        return "De los estados de pago que has hecho conmigo, todos me constan pagados." if cuenta_obra._todas() else "Todavía no llevo la cuenta de ningún proyecto."
    return ("Estados de pago que no constan pagados, el más antiguo primero:\n" + "\n".join(f"- {_frase(r)}. {r['monday']}".rstrip() for r in quedan)
            + ("\nMonday no ha contestado del todo: dilo." if falla else "") + "\n«No consta» no es «no han pagado»: el dinero lo dice su banco. Solo sé de los que se han hecho desde aquí.")
