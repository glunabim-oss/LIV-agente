"""Los pagos registrados: de que proyecto es cada uno, con que comprobante y que se cambio en Monday. Y si alli sigue asi.

Monday es la fuente: aqui no se suma lo que se debe ni se decide si algo esta pagado. Se recuerda lo que LIV registro con el clic
de la persona, para poder volver a mirarlo.

- Se apunta ANTES de tocar Monday (`empieza`): si LIV se cierra a medias, consta que se iba a hacer y se puede mirar que falta.
- «Registrado» solo se dice despues de volver a leer la fila (`mira`). Lo que falta se dice por su nombre, y lo que no se sabe
  tambien. Mirar no cambia nada.
- El mismo comprobante, o los mismos datos, avisan. Se mira al reservarlo, no solo al preparar la tarjeta: dos tarjetas del
  mismo pago (el correo y la captura de WhatsApp) no lo registran dos veces sin que la persona lo sepa.
- Un proyecto se recuerda por su marca (`vinculos`): si le cambian el nombre o el codigo, sus pagos siguen siendo suyos.

Va en su propio archivo: una LIV anterior no lo conoce, y asi no puede borrarlo. No caduca.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import threading
import time
import uuid

from . import almacen, ejecuta_monday, evidencia_monday as ev, lugar, pc, proyectos, sitios, vinculos
from .errores import Fallo

CERROJO = threading.RLock()
BIEN, FALTA, DUDA, PARTE = "bien", "falta", "nose", "parte"      # PARTE: nada esta mal, pero hay algo que LIV no sabe comparar
ENSENA, SUELTOS, CUENTA = 40, 10, 30
DATOS = ("importe", "moneda", "fecha", "quien_paga", "medio", "referencia")
# Solo lo que Windows ensena sin ejecutar nada. Un comprobante no es otra cosa.
TIPOS = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}
EN_MARCHA = ("reclamada", "enviando", "verificando", "incierta")


# ───── Lo que se guarda ─────

def _sano(r) -> dict | None:
    if not isinstance(r, dict) or not r.get("uid") or not isinstance(r.get("cuota"), dict) or not isinstance(r.get("tablero"), dict):
        return None
    try:
        dice, papel, correo, visto = (r.get(k) if isinstance(r.get(k), dict) else {} for k in ("dice", "papel", "correo", "visto"))
        partes, antes = r.get("partes"), r.get("antes")
        return {"uid": str(r["uid"]), "cobro": str(r.get("cobro") or ""), "cuando": float(r.get("cuando") or 0), "obra": str(r.get("obra") or ""),
                "cuota": {"id": str(r["cuota"]["id"]), "nombre": str(r["cuota"].get("nombre") or ""), "senas": str(r["cuota"].get("senas") or "")[:120]}, "tablero": {"id": str(r["tablero"]["id"]), "nombre": str(r["tablero"].get("nombre") or "")},
                "dice": {k: str(dice.get(k) or "") for k in DATOS}, "quien": str(r.get("quien") or ""),
                "papel": {"nombre": str(papel.get("nombre") or ""), "huella": str(papel.get("huella") or ""), "tipo": str(papel.get("tipo") or "")} if papel.get("huella") else None,
                "correo": {"n": int(correo["n"]), "carpeta": str(correo.get("carpeta") or ""), "asunto": str(correo.get("asunto") or "")} if correo.get("n") else None,
                "partes": [p for p in partes if isinstance(p, dict) and p.get("clase")] if isinstance(partes, list) else [], "antes": antes if isinstance(antes, list) else [],
                "quedo": r["quedo"] if r.get("quedo") in (BIEN, FALTA, DUDA, PARTE) else "", "visto": {"cuando": float(visto.get("cuando") or 0), "dice": str(visto.get("dice") or "")}}
    except (KeyError, TypeError, ValueError):
        return None


def _todo() -> dict:
    got = lugar.lee(lugar.PAGADO, {})
    hay = got.get("pagos") if isinstance(got, dict) else None
    return {"version": 1, "pagos": [r for r in map(_sano, hay if isinstance(hay, list) else []) if r]}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.PAGADO, todo)
    except OSError as exc:
        raise Fallo(f"No se ha podido apuntar el pago en este PC ({type(exc).__name__}).", "PAGADO_DISCO", 507) from exc


def _uno(todo: dict, uid) -> dict:
    r = next((r for r in todo["pagos"] if r["uid"] == str(uid or "")), None)
    if r is None:
        raise Fallo("Ese pago ya no lo tengo.", "PAGADO_NADA", 404)
    return r


def de_cobro(cobro: str) -> dict | None:
    """Lo registrado de una tarjeta, si llego a empezarse."""
    return next((r for r in _todo()["pagos"] if r["cobro"] == cobro), None)


def _hoja(r: dict):
    return lugar.PAGADO_PAPELES / (r["uid"] + TIPOS.get((r["papel"] or {}).get("tipo", ""), ".bin"))


# ───── De quien es, y si ya estaba ─────

def de_quien(cuota: dict | None, hilo: str = "", asunto: str = "") -> tuple[int, str]:
    """El proyecto que nombra la fila de Monday; si no, el del correo. Y lo que hay que mirar si cada uno dice uno."""
    lista = vinculos._con_codigo(vinculos.obras())
    suyo = (proyectos.de_texto(cuota["nombre"], lista) or proyectos.de_texto(cuota.get("senas") or "", lista)) if cuota else 0
    otro = vinculos.de_correo(hilo, asunto, None, None, lista)[0] if hilo or asunto else 0
    if suyo and otro and suyo != otro:
        n = {p["id"]: p["nombre"] for p in lista}
        return suyo, f"La cuota parece de «{n[suyo]}» y el correo, de «{n[otro]}». Mira cuál es."
    return suyo or otro, ""


def _dia(cuando: float) -> str:
    return dt.datetime.fromtimestamp(cuando).strftime("%d/%m/%Y")


def repetido(dice: dict, huella: str, salvo: str = "") -> list[str]:
    """Si ya se registro uno con el mismo comprobante o con los mismos datos."""
    for r in reversed(_todo()["pagos"]):
        if r["cobro"] == salvo:
            continue
        donde = f" el {_dia(r['cuando'])}, en «{r['cuota']['nombre'][:80]}»."
        if huella and r["papel"] and r["papel"]["huella"] == huella:
            return ["Ese mismo comprobante ya lo registraste" + donde]
        if dice.get("importe") and all(r["dice"][k] == str(dice.get(k) or "") for k in ("importe", "fecha", "referencia")):
            return ["Ya registraste uno con los mismos datos" + donde]
    return []


# ───── Registrarlo ─────

class Repetido(Fallo):
    def __init__(self, dudas: list[str]):
        super().__init__(dudas[0] + " Te lo he puesto arriba: si aun así es otro pago, vuelve a pulsar.", "COBRO_REPETIDO", 409)
        self.dudas = dudas


def empieza(cobro: dict, partes: list[dict], antes: list, obra: int, papel: dict | None, admite: list[str]) -> str:
    """Se va a registrar: queda apuntado antes de tocar Monday. Lo que ya se habia empezado de esta tarjeta sigue siendo el mismo pago.
    `admite`: los avisos que la persona ya tenia delante. `obra`: el n.º del proyecto; 0, de ninguno."""
    huella = hashlib.sha256(papel["datos"]).hexdigest() if papel else ""
    with CERROJO:
        todo = _todo()
        r = next((r for r in todo["pagos"] if r["cobro"] == cobro["id"]), None)
        if nuevas := [x for x in repetido(cobro["dice"], huella, cobro["id"]) if x not in admite]:
            raise Repetido(nuevas)
        if r is None:
            r = {"uid": uuid.uuid4().hex, "cobro": cobro["id"], "partes": [], "antes": [], "papel": None}
            todo["pagos"].append(r)
        # Las senas, las de antes de tocar la fila: despues repetirian el importe y la fecha.
        cuota = r["cuota"] if r["partes"] and r["cuota"]["id"] == cobro["cuota"]["id"] else {k: cobro["cuota"].get(k) or "" for k in ("id", "nombre", "senas")}
        r.update(cuando=time.time(), obra=vinculos.marca(obra) if obra else "-", cuota=cuota, tablero=cobro["tablero"],
                 dice={k: cobro["dice"].get(k) or "" for k in DATOS}, quien=cobro.get("quien") or "", quedo="", visto={},
                 correo={"n": cobro["n"], "carpeta": cobro["carpeta"], "asunto": cobro["asunto"]} if cobro.get("n") else None)
        r["partes"], r["antes"] = _suma(r["partes"], r["antes"], partes, antes)
        if papel:
            r["papel"] = {"nombre": papel["nombre"], "huella": huella, "tipo": papel.get("tipo") or ""}
            try:
                lugar.PAGADO_PAPELES.mkdir(parents=True, exist_ok=True)
                _hoja(r).write_bytes(papel["datos"])
            except OSError as exc:
                raise Fallo(f"No he podido guardar el comprobante en este PC ({type(exc).__name__}). No he tocado Monday.", "PAGADO_DISCO", 507) from exc
        _guarda(todo)
        return r["uid"]


def _suma(partes: list[dict], antes: list, nuevas: list[dict], ahora: list) -> tuple[list[dict], list]:
    """Al terminar lo que faltaba, lo que ya estaba puesto sigue contando: se comprueba el pago entero."""
    clase = lambda p: "celdas" if p["clase"] == "celdas" else "papel"                                              # noqa: E731
    van, eran = [], []
    for p, a in [*zip(partes, antes), *zip(nuevas, ahora)]:
        i = next((i for i, x in enumerate(van) if clase(x) == clase(p) and x["clase"] == p["clase"]), None)
        if i is None:
            van.append(p)
            eran.append(a)
        elif p["clase"] == "celdas":
            van[i] = {**p, "valores": {**van[i]["valores"], **p["valores"]}, "titulos": {**van[i]["titulos"], **p["titulos"]}}
        else:
            van[i], eran[i] = p, a
    return van, eran


def papel(r: dict) -> dict:
    """El comprobante, para volver a subirlo si no llego."""
    try:
        return {"nombre": r["papel"]["nombre"], "tipo": r["papel"]["tipo"], "datos": _hoja(r).read_bytes()}
    except (OSError, TypeError) as exc:
        raise Fallo("Falta el comprobante en Monday y aquí ya no lo tengo. Súbelo tú en la fila.", "PAGADO_PAPEL", 409) from exc


def olvida(uid: str) -> None:
    """No llego a hacerse nada en Monday: no hay pago que recordar."""
    with CERROJO:
        todo = _todo()
        r = next((r for r in todo["pagos"] if r["uid"] == uid), None)
        if r is None:
            return
        todo["pagos"].remove(r)
        _guarda(todo)
    if r["papel"]:
        try:
            _hoja(r).unlink()
        except OSError:
            pass


# ───── Como esta en Monday ─────

def _dudosas(uid: str) -> list[almacen.Fila]:
    return [f for f in almacen.lista(400, de=sitios.MONDAY) if f.tarjeta.get("cobro") == uid and f.op.estado in EN_MARCHA]


def _compara(r: dict, ahora: list) -> dict:
    faltan, sin_ver, dice, puestas, papel = [], [], [], 0, True
    for p, a, hay in zip(r["partes"], r["antes"], ahora):
        if p["clase"] == "celdas":
            if not hay["vive"]:
                return {"viva": False, "faltan": list(p["valores"]), "sin_ver": [], "dice": ["la fila ya no está en el tablero"], "puestas": 0, "papel": True}
            for cual, quiso in p["valores"].items():
                titulo, bien = p["titulos"].get(cual, cual), ev.celda(quiso, hay["celdas"].get(cual))
                puestas += bool(bien) and hay["celdas"].get(cual) != ((a or {}).get("celdas") or {}).get(cual)
                if bien is None:
                    sin_ver.append(titulo)
                elif not bien:
                    faltan.append(cual)
                    dice.append(f"«{titulo}» pone «{ev.pone(hay['celdas'].get(cual))}»")
        elif p["clase"] == "archivo":
            papel = ev.mira(p, a, hay).como == "bien"
            puestas += papel
            if not papel:
                dice.insert(0, "no veo el comprobante")
    return {"viva": True, "faltan": faltan, "sin_ver": sin_ver, "dice": dice, "puestas": puestas, "papel": papel}


def mira(uid: str) -> dict:
    """Volver a leer la fila y apuntar como esta. Si algo quedo sin saberse, antes se aclara. Solo lee; si no se puede leer, sale como fallo."""
    r = _uno(_todo(), uid)
    for f in _dudosas(uid):
        try:
            ejecuta_monday.comprueba(f.op.id)
        except Fallo:
            pass
    v, dudas = _compara(r, ejecuta_monday.como_esta(r["partes"])), _dudosas(uid)
    entero = v["papel"] and not v["faltan"]
    v["como"] = DUDA if dudas and (not entero or v["sin_ver"]) else FALTA if not entero else PARTE if v["sin_ver"] else BIEN
    v["texto"] = _en_claro(v)
    _apunta(uid, v["como"], v["texto"])
    return v


def _en_claro(v: dict) -> str:
    sin = f" No sé comparar {', '.join(f'«{x}»' for x in v['sin_ver'])}: míralo tú." if v["sin_ver"] else ""
    if v["como"] == BIEN:
        return "Comprobado en Monday: está como se pidió."
    if v["como"] == PARTE:
        return "Está en Monday, pero no lo he podido comprobar entero." + sin
    ahora = "; ".join(v["dice"])
    if v["como"] == DUDA:
        return "Monday no me confirmó una parte" + (f", y ahora mismo {ahora}" if ahora else "") + ". Todavía podría llegar: no lo repito." + sin
    return f"En Monday falta algo: {ahora}." + sin


def _apunta(uid: str, quedo: str, dice: str) -> None:
    with CERROJO:
        todo = _todo()
        r = _uno(todo, uid)
        r.update(quedo=quedo, visto={"cuando": time.time(), "dice": dice})
        _guarda(todo)


def lo_miro_ella(uid: str) -> str:
    """Lo que LIV no sabe comparar lo ha mirado la persona, y lo dice con su clic."""
    dice = "Está en Monday. Lo que yo no sé comparar lo miraste tú."
    _apunta(uid, BIEN, dice)
    return dice


def sin_mirar(uid: str, entero: bool, dice: str) -> None:
    """No se ha podido volver a leer: queda lo que contesto Monday, y se dice que es eso."""
    _apunta(uid, BIEN if entero else DUDA, dice)


# ───── En la ficha del proyecto ─────

def _obra(r: dict, todo: dict, lista: list[dict]) -> int:
    p = vinculos._de_marca(todo, r["obra"], lista) if r["obra"] not in ("", "-") else None
    return p["id"] if p else 0


def _fecha(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except ValueError:
        return ""


def _fila(r: dict, siguen=frozenset()) -> dict:
    return {"uid": r["uid"], "importe": r["dice"]["importe"], "moneda": r["dice"]["moneda"], "fecha": _fecha(r["dice"]["fecha"]), "apuntado": _dia(r["cuando"]), "quien": r["dice"]["quien_paga"] or r["quien"],
            "medio": r["dice"]["medio"], "referencia": r["dice"]["referencia"], "cuota": r["cuota"], "tablero": r["tablero"], "papel": r["papel"]["nombre"] if r["papel"] and _hoja(r).is_file() else "",
            "correo": r["correo"], "como": r["quedo"] or DUDA, "dice": r["visto"]["dice"] or "LIV se cerró mientras lo registraba: no consta cómo quedó.",
            "visto": dt.datetime.fromtimestamp(r["visto"]["cuando"]).strftime("%d/%m/%Y a las %H:%M") if r["visto"]["cuando"] else "", "cobro": r["cobro"] if r["cobro"] in siguen else ""}


def vista(p: dict | None, siguen=frozenset()) -> dict:
    """Los de un proyecto, lo ultimo primero, y los que estan sin proyecto por si alguno es suyo. `siguen`: las tarjetas que aun se pueden abrir."""
    if p is None:
        return {"lista": [], "mas": 0, "sueltos": [], "danado": False}
    todo, lista = vinculos._todo(), proyectos._todo()["proyectos"]
    pagos = sorted(_todo()["pagos"], key=lambda r: r["cuando"], reverse=True)
    suyos = [r for r in pagos if _obra(r, todo, lista) == p["id"]]
    sueltos = [r for r in pagos if r["obra"] != "-" and not _obra(r, todo, lista)]
    return {"lista": [_fila(r, siguen) for r in suyos[:ENSENA]], "mas": max(0, len(suyos) - ENSENA), "sueltos": [_fila(r) for r in sueltos[:SUELTOS]], "danado": lugar.danado("PAGADO")}


def pon_obra(uid, n: int | None) -> None:
    """De que proyecto es: lo dice la persona. None: de este no, y no se sabe de cual."""
    marca = vinculos.marca(n) if n else ""
    with CERROJO:
        todo = _todo()
        _uno(todo, uid)["obra"] = marca
        _guarda(todo)


def abre(uid) -> str:
    """El comprobante, con el programa de Windows. Se dice por su numero, nunca por una ruta, y solo si es una foto o un PDF."""
    r = _uno(_todo(), uid)
    if not r["papel"] or r["papel"]["tipo"] not in TIPOS or not _hoja(r).is_file():
        raise Fallo("De ese pago no tengo el comprobante aquí. Míralo en Monday.", "PAGADO_PAPEL", 404)
    pc._lanza(str(_hoja(r)), "el comprobante")
    return "Abierto."


def desde_ventana(dato: dict) -> None:
    """Un clic en la ficha: volver a mirarlo en Monday, o decir si es de este proyecto."""
    if dato.get("mira"):
        mira(str(dato["mira"]))
    elif dato.get("papel"):
        abre(dato["papel"])
    elif dato.get("quita"):
        pon_obra(dato["quita"], None)
    elif dato.get("es"):
        pon_obra(dato["es"], proyectos._solo_numero(dato.get("n")))
    else:
        raise Fallo("No se entiende qué hacer con ese pago.", "PAGADO_ORDEN", 400)


# ───── Para Claude ─────

def _limite(dicho, que: str) -> str:
    texto = str(dicho or "").strip()
    try:
        return dt.date.fromisoformat(texto).isoformat() if texto else ""
    except ValueError as exc:
        raise Fallo(f"`{que}` va como AAAA-MM-DD.", "PAGADO_FECHA", 400) from exc


def dice(proyecto=None, quien=None, desde=None, hasta=None) -> str:
    """Lo registrado que encaja, lo ultimo primero."""
    if lugar.danado("PAGADO"):
        return "El archivo con los pagos registrados está dañado: no se puede saber. La persona elige qué hacer en Ajustes, «Versión y copia de seguridad»."
    todo, lista = vinculos._todo(), proyectos._todo()["proyectos"]
    solo = proyectos._halla({"proyectos": lista}, proyecto)["id"] if str(proyecto or "").strip() else None
    if solo:
        proyectos.ensena(solo)
    nombres, busca, uno, otro, salen = {p["id"]: p["nombre"] for p in lista}, pc.plano(str(quien or "")).split(), _limite(desde, "desde"), _limite(hasta, "hasta"), []
    for r in _todo()["pagos"]:
        n, dia = _obra(r, todo, lista), r["dice"]["fecha"] or dt.date.fromtimestamp(r["cuando"]).isoformat()
        if solo is not None and n != solo or uno and dia < uno or otro and dia > otro or not all(w in pc.plano(f"{r['dice']['quien_paga']} {r['quien']}") for w in busca):
            continue
        f = _fila(r)
        salen.append((dia, f"- {_fecha(dia) or f['apuntado']}: {f['importe'] or 'sin importe'} {f['moneda']}".rstrip() + (f", de {f['quien']}" if f["quien"] else "") + (f", en {nombres[n]}" if n and solo is None else "")
                      + f". Cuota «{f['cuota']['nombre'][:80]}»" + (f" ({f['cuota']['senas'][:80]})" if f["cuota"]["senas"] else "") + f" de «{f['tablero']['nombre'][:60]}». {f['dice']}" + (f" (mirado el {f['visto']})" if f["visto"] else "")))
    if not salen:
        return ("No consta ninguno así. Solo sé los pagos que se han registrado desde aquí desde la versión 0.97.0: que no conste no significa que no hayan pagado. "
                "Lo que está pagado y lo que se debe lo dice Monday.")
    salen.sort(reverse=True)
    return (f"Pagos registrados desde aquí ({len(salen)}). Es lo que se apuntó: lo pagado y lo debido hoy lo dice Monday, y que el dinero entró, su banco.\n"
            + "\n".join(x for _d, x in salen[:CUENTA]) + (f"\n… y {len(salen) - CUENTA} más: pregunta por un proyecto o por fechas." if len(salen) > CUENTA else ""))
