"""El registro de las boletas de honorarios de la persona: las que constan en el SII, las que ha apuntado y las que esta preparando.

Quien manda en cada dato:
- folio, estado, montos y retencion: el SII. Lo que trae su informe corrige lo apuntado a mano, y queda escrito que ponia antes.
- lo preparado (borradores): LIV. Que algo este preparado no es que este emitido.
- lo cobrado: aparte (`boletas_cobros`). Una boleta emitida no es dinero recibido.

Nada se borra: una boleta anulada sigue aqui, con su historia. No se atribuye sola una boleta a un borrador porque coincidan el monto y
quien paga: se pregunta. Las de practica (`prueba`) no cuentan en ningun total.
Va en su propio archivo: una LIV anterior no lo conoce, y asi no puede borrarlo. Si esta danado no se dice «no hay boletas».
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import re
import threading
import uuid

from . import boletas_informe, honorarios as h, lugar, pc, proyectos, vinculos
from .boletas_informe import ANULADA, PENDIENTE, VIGENTE
from .errores import Fallo

CERROJO = threading.RLock()
FORMATO = 1
INFORME, MANO, CONECTOR, PRUEBA = "informe", "mano", "conector", "prueba"      # de donde salio
ESTADOS = {VIGENTE: "Vigente", ANULADA: "Anulada", PENDIENTE: "Anulación por confirmar"}
PREPARADA, EMITIDA, DESCARTADA = "preparada", "emitida", "descartada"
DOCS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".xlsx", ".xls", ".csv", ".txt", ".html", ".htm"}
SE_ABREN = DOCS - {".html", ".htm"}
PESA = 6 * 1024 * 1024
GLOSA, NOMBRE = 300, 120
CIFRAS = ("fecha", "emitida", "rut", "nombre", "bruto", "ret_receptor", "ret_emisor", "liquido", "modalidad", "estado", "anulada")
SE_LLAMA = {"fecha": "la fecha", "emitida": "la fecha de emisión", "rut": "el RUT del receptor", "nombre": "el nombre del receptor", "bruto": "el bruto", "ret_receptor": "la retención del receptor",
            "ret_emisor": "tu pago provisional", "liquido": "el líquido", "modalidad": "quién paga el impuesto", "estado": "el estado", "anulada": "la fecha de anulación"}


def _ahora() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def hoy() -> dt.date:
    return h.hoy()


def huella(que) -> str:
    return hashlib.sha256(json.dumps(que, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


# ───── Guardar y leer ─────

def _boleta_vale(b) -> bool:
    try:
        return (isinstance(b, dict) and bool(b["id"]) and isinstance(b["folio"], int) and h.fecha(b["fecha"]) == b["fecha"] and b["estado"] in ESTADOS and b["modalidad"] in (*h.QUIEN, "")
                and all(isinstance(b[k], int) and not isinstance(b[k], bool) and b[k] >= 0 for k in ("bruto", "ret_receptor", "ret_emisor", "liquido"))
                and all(isinstance(b[k], list) for k in ("historia", "cobros", "docs")) and all(isinstance(c["monto"], int) for c in b["cobros"]))
    except (KeyError, TypeError, ValueError, Fallo):
        return False


def _borrador_vale(b) -> bool:
    try:
        return (isinstance(b, dict) and bool(b["id"]) and isinstance(b["bruto"], int) and h.fecha(b["fecha"]) == b["fecha"] and b["modalidad"] in h.QUIEN
                and b["estado"] in (PREPARADA, EMITIDA, DESCARTADA) and isinstance(b["historia"], list))
    except (KeyError, TypeError, ValueError, Fallo):
        return False


def _mes_vale(p, m) -> bool:
    return bool(re.fullmatch(r"20\d\d-\d\d", str(p))) and isinstance(m, dict) and all(isinstance(m.get(k), list) for k in ("informes", "presentaciones", "pagos"))


def _todo() -> dict:
    """Todo, o un fallo. Lo que no se entiende se conserva como esta en `raros`: ni se pierde, ni cuenta, y se dice que esta."""
    got = lugar.lee(lugar.BOLETAS, {})
    if lugar.danado("BOLETAS") or lugar.sin_leer(lugar.BOLETAS):
        raise Fallo("El archivo con tus boletas no se deja leer. No te digo cifras que podrían estar incompletas: míralo en Ajustes, «Versión y copia de seguridad».", "DATOS_DANADOS", 409)
    if got and (not isinstance(got.get("version"), int) or got["version"] > FORMATO):
        raise Fallo("Tus boletas las guardó una LIV más nueva. Actualiza esta antes de usarlas: no toco nada.", "BOLETA_VERSION", 409)
    raros = list(got.get("raros") or [])
    out = {"version": FORMATO, "ajustes": got.get("ajustes") if isinstance(got.get("ajustes"), dict) else {}, "boletas": [], "borradores": [], "meses": {}, "raros": raros}
    for clase, vale in (("boletas", _boleta_vale), ("borradores", _borrador_vale)):
        for x in got.get(clase) or []:
            out[clase].append(x) if vale(x) else raros.append({"de": clase, "dato": x})
    for p, m in (got.get("meses") or {}).items():
        if _mes_vale(p, m):
            out["meses"][p] = m
        else:
            raros.append({"de": "meses", "mes": p, "dato": m})
    return out


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.BOLETAS, todo)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar en tus boletas ({type(exc).__name__}). No ha cambiado nada.", "BOLETA_DISCO", 507) from exc


def cambia(trabajo):
    """Leer, cambiar y guardar de una vez. Si algo falla, no se guarda nada."""
    with CERROJO:
        todo = _todo()
        sale = trabajo(todo)
        _guarda(todo)
        return sale


def anota(cosa: dict, que: str, **mas) -> None:
    """Un renglon mas en su historia. No se quita ninguno."""
    cosa["historia"].append({"cuando": _ahora(), "que": que, **mas})


def una(todo: dict, cual) -> dict:
    b = next((b for b in todo["boletas"] if b["id"] == str(cual or "")), None)
    if b is None:
        raise Fallo("Esa boleta ya no la tengo.", "BOLETA_NADA", 404)
    return b


def borrador(todo: dict, cual) -> dict:
    b = next((b for b in todo["borradores"] if b["id"] == str(cual or "")), None)
    if b is None:
        raise Fallo("Esa boleta preparada ya no la tengo.", "BOLETA_NADA", 404)
    return b


def mes(todo: dict, p: str) -> dict:
    return todo["meses"].setdefault(p, {"informes": [], "presentaciones": [], "pagos": [], "historia": []})


def de_verdad(todo: dict) -> list[dict]:
    return [b for b in todo["boletas"] if not b.get("prueba")]


# ───── Los documentos originales ─────

def guarda_doc(datos: bytes, nombre: str) -> dict:
    """El archivo tal como llego, con su huella por nombre: dos veces el mismo es el mismo."""
    clase = "." + str(nombre or "").rsplit(".", 1)[-1].lower() if "." in str(nombre or "") else ""
    if clase not in DOCS:
        raise Fallo("Guardo PDF, imágenes, Excel, CSV o la página que da el SII.", "BOLETA_DOC", 415)
    if not datos or len(datos) > PESA:
        raise Fallo("Ese archivo está vacío." if not datos else "Ese archivo pesa demasiado: caben 6 MB.", "BOLETA_DOC", 413)
    suya = hashlib.sha256(datos).hexdigest()
    archivo = f"d_{suya[:32]}{clase}"
    ruta = lugar.BOLETAS_DOCS / archivo
    try:
        if not ruta.is_file() or hashlib.sha256(ruta.read_bytes()).hexdigest() != suya:
            lugar.pon(ruta, datos)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar el documento ({type(exc).__name__}).", "BOLETA_DISCO", 507) from exc
    return {"archivo": archivo, "nombre": re.sub(r"[\x00-\x1f\\/]", " ", str(nombre)).strip()[:120], "huella": suya, "cuando": _ahora()}


def lee_doc(archivo) -> bytes:
    """Un original, solo si sigue siendo el que se guardo."""
    if not re.fullmatch(r"d_[0-9a-f]{32}\.[a-z]{3,4}", str(archivo or "")):
        raise Fallo("Ese documento no lo tengo.", "BOLETA_DOC", 404)
    try:
        datos = (lugar.BOLETAS_DOCS / archivo).read_bytes()
    except OSError as exc:
        raise Fallo("Ese documento ya no está en el disco.", "BOLETA_DOC", 404) from exc
    if hashlib.sha256(datos).hexdigest()[:32] != archivo[2:34]:
        raise Fallo("Ese documento ha cambiado en el disco desde que lo guardé: ya no es el original.", "BOLETA_DOC_CAMBIADO", 409)
    return datos


def abre_doc(archivo) -> None:
    lee_doc(archivo)
    if not str(archivo).endswith(tuple(SE_ABREN)):
        raise Fallo("Ese lo guardo, pero no lo abro desde aquí: es una página.", "BOLETA_DOC", 415)
    pc._lanza(str(lugar.BOLETAS_DOCS / archivo), "el documento")


def adjunta(cual, datos: bytes, nombre: str) -> None:
    doc = guarda_doc(datos, nombre)

    def trabajo(todo):
        b = una(todo, cual)
        if all(d["huella"] != doc["huella"] for d in b["docs"]):
            b["docs"].append(doc)
            anota(b, "Documento guardado: " + doc["nombre"])
    cambia(trabajo)


# ───── De quien son ─────

def pon_rut(dicho) -> str:
    """El RUT con el que emite. Con boletas ya apuntadas no se cambia: serian de otra persona."""
    r = h.rut(dicho, "tu RUT")

    def trabajo(todo):
        if todo["ajustes"].get("rut") not in (None, "", r) and de_verdad(todo):
            raise Fallo("Ya hay boletas apuntadas con otro RUT. No los mezclo.", "BOLETA_OTRO_RUT", 409)
        todo["ajustes"]["rut"] = r
    cambia(trabajo)
    return r


def mi_rut(todo: dict) -> str:
    if not todo["ajustes"].get("rut"):
        raise Fallo("Antes dime con qué RUT emites. Se escribe en «Boletas», no en el chat, y no sale de este PC.", "BOLETA_SIN_RUT", 409)
    return todo["ajustes"]["rut"]


def obra_de(marca_: str) -> str:
    """El nombre de ahora del proyecto con esa marca."""
    if not marca_:
        return ""
    p = vinculos._de_marca(vinculos._todo(), marca_, proyectos._todo()["proyectos"])
    return p["nombre"] if p else ""


def _obra(dicho) -> str:
    return vinculos.marca(proyectos.uno(dicho)["id"]) if str(dicho or "").strip() else ""


# ───── Prepararla ─────

def _material(b: dict) -> dict:
    """Lo que se aprueba. Si algo de esto cambia, lo aprobado ya no vale."""
    return {k: b[k] for k in ("receptor", "glosa", "bruto", "modalidad", "fecha")}


def sello(todo: dict, b: dict) -> str:
    """Que boleta es exactamente, con sus cuentas y las reglas con que se hicieron."""
    n = h.importes(b["bruto"], b["modalidad"], b["fecha"])
    return huella([todo["ajustes"].get("rut") or "", _material(b), n.tasa, n.ret_receptor, n.ppm, n.liquido, b["id"]])


def _receptor(dato: dict, antes: dict | None = None) -> dict:
    a = antes or {}
    dame = lambda k, tope: " ".join(str(dato[k] if dato.get(k) is not None else a.get(k) or "").split())[:tope]        # noqa: E731
    nombre = dame("nombre", NOMBRE)
    if not nombre:
        raise Fallo("Falta el nombre de quien paga la boleta.", "BOLETA_RECEPTOR", 400)
    return {"rut": h.rut(dato["rut"] if dato.get("rut") is not None else a.get("rut"), "RUT de quien paga"), "nombre": nombre, "direccion": dame("direccion", 120), "comuna": dame("comuna", 60),
            "region": dame("region", 60)}


def como_la_ultima(todo: dict, dicho) -> dict:
    """Lo que ya se sabe de quien paga, por su RUT o por su nombre: para no volver a escribirlo. Solo si no hay dos que se llamen asi."""
    from . import agenda
    llano, hay = agenda._plano(dicho), {}
    for b in [*de_verdad(todo), *todo["borradores"]]:
        r = b.get("receptor") or {"rut": b.get("rut"), "nombre": b.get("nombre"), "direccion": "", "comuna": "", "region": ""}
        if r["rut"] and (agenda._plano(r["nombre"]) == llano or r["rut"] == str(dicho).replace(".", "").upper().strip()):
            hay[r["rut"]] = {**r, "modalidad": b["modalidad"], **{k: r[k] or hay.get(r["rut"], {}).get(k, "") for k in ("direccion", "comuna", "region")}}
    return next(iter(hay.values())) if len(hay) == 1 else {}


def prepara(dato: dict, cual="") -> dict:
    """Una boleta por emitir, nueva o corregida. Solo cambia lo que tiene LIV: no sale nada."""
    def trabajo(todo):
        ya = borrador(todo, cual) if cual else None
        if ya and ya["estado"] != PREPARADA:
            raise Fallo("Esa ya no se cambia: " + ("ya está emitida." if ya["estado"] == EMITIDA else "la descartaste."), "BOLETA_TARDE", 409)
        if ya and ya.get("en_curso"):
            raise Fallo("Esa boleta se está emitiendo, o no se sabe si salió. Acláralo antes de cambiarla.", "BOLETA_EN_CURSO", 409)
        a = ya or {}
        coge = lambda k: dato[k] if dato.get(k) is not None else a.get(k)        # noqa: E731
        suyo = {k: dato.get(k) for k in ("rut", "nombre", "direccion", "comuna", "region")}
        if not ya and suyo["nombre"] and not suyo["rut"]:
            sabido = como_la_ultima(todo, suyo["nombre"])
            suyo = {k: suyo[k] or sabido.get(k) for k in suyo}
        receptor = _receptor(suyo, a.get("receptor"))
        dia = h.fecha(coge("fecha") or hoy(), "fecha de la boleta")
        modalidad = coge("modalidad")
        if modalidad not in h.QUIEN:
            raise Fallo("Falta decir quién paga el impuesto: si te lo retiene quien te paga, o si lo pagas tú en el F29. No lo supongo.", "BOLETA_QUIEN", 400)
        if dato.get("liquido") not in (None, ""):
            if modalidad != h.RECEPTOR:
                raise Fallo("Partir del líquido solo tiene sentido si retiene quien te paga: si no, el líquido es el bruto.", "BOLETA_MONTO", 400)
            bruto = h.bruto_para(h.pesos(dato["liquido"], "líquido"), dia)
        else:
            bruto = h.pesos(coge("bruto") if coge("bruto") is not None else "", "monto bruto")
        h.importes(bruto, modalidad, dia)                 # si no se puede calcular, no se prepara
        glosa = " ".join(str(coge("glosa") or "").split())[:GLOSA]
        if not glosa:
            raise Fallo("Falta qué trabajo se cobra: es lo que sale en la boleta.", "BOLETA_GLOSA", 400)
        nuevo = {"receptor": receptor, "glosa": glosa, "bruto": bruto, "modalidad": modalidad, "fecha": dia, "obra": _obra(dato["proyecto"]) if dato.get("proyecto") is not None else a.get("obra") or "",
                 "pago": dato.get("pago") or a.get("pago")}
        if ya:
            cambios = [k for k in nuevo if nuevo[k] != ya.get(k)]
            if cambios:
                anota(ya, "Corregida", antes={k: copy.deepcopy(ya.get(k)) for k in cambios})
                ya.update(nuevo, version=ya["version"] + 1)
            return copy.deepcopy(ya)
        b = {"id": "p_" + uuid.uuid4().hex[:16], "version": 1, "estado": PREPARADA, "boleta": "", "cuando": _ahora(), "historia": [], **nuevo}
        anota(b, "Preparada")
        todo["borradores"].append(b)
        return copy.deepcopy(b)
    return cambia(trabajo)


def descarta(cual) -> None:
    def trabajo(todo):
        b = borrador(todo, cual)
        if b["estado"] != PREPARADA or b.get("en_curso"):
            raise Fallo("Esa ya no se descarta: está emitida, o no se sabe si salió.", "BOLETA_TARDE", 409)
        b["estado"] = DESCARTADA
        anota(b, "Descartada. No se había emitido con LIV")
    cambia(trabajo)


# ───── Apuntarla a mano ─────

def _nueva(datos: dict, origen: str, oficial: bool, **mas) -> dict:
    b = {"id": "b_" + uuid.uuid4().hex[:16], "folio": datos["folio"], **{k: datos[k] for k in CIFRAS}, "origen": origen, "oficial": oficial, "glosa": "", "obra": "", "pago": None, "de": "", "ojo": [],
         "cobros": [], "docs": [], "historia": [], **mas}
    return b


def _folio(dicho) -> int:
    limpio = str(dicho or "").strip().replace(".", "")
    if not limpio.isdigit() or not 0 < int(limpio) < 10 ** 9:
        raise Fallo("El número de la boleta es el que sale arriba a la derecha.", "BOLETA_FOLIO", 400)
    return int(limpio)


def apunta(dato: dict) -> dict:
    """Una que ya emitio en el SII, antes de que llegue el informe. Sus cifras son apuntadas y calculadas, no oficiales: el informe las confirma."""
    def trabajo(todo):
        mi_rut(todo)
        folio = _folio(dato.get("folio"))
        if any(b["folio"] == folio for b in de_verdad(todo)):
            raise Fallo(f"La boleta n.º {folio} ya está apuntada.", "BOLETA_REPETIDA", 409)
        p = borrador(todo, dato["preparada"]) if dato.get("preparada") else None
        if p and p["estado"] != PREPARADA:
            raise Fallo("Esa preparada ya no está por emitir.", "BOLETA_TARDE", 409)
        de = p or {}
        r = de.get("receptor") or _receptor(dato)
        dia, modalidad = h.fecha(dato.get("fecha") or de.get("fecha"), "fecha de la boleta"), dato.get("modalidad") or de.get("modalidad")
        n = h.importes(h.pesos(dato.get("bruto") or de.get("bruto") or "", "monto bruto"), modalidad, dia)
        b = _nueva({"folio": folio, "fecha": dia, "emitida": "", "rut": r["rut"], "nombre": r["nombre"], "bruto": n.bruto, "ret_receptor": n.ret_receptor, "ret_emisor": n.ppm, "liquido": n.liquido,
                    "modalidad": modalidad, "estado": VIGENTE, "anulada": ""}, MANO, False, reglas=h.VERSION, glosa=de.get("glosa") or " ".join(str(dato.get("glosa") or "").split())[:GLOSA])
        anota(b, "Apuntada a mano. Falta confirmarla con el informe del SII")
        todo["boletas"].append(b)
        if p:
            _une(p, b, "Emitida por la persona en el SII")
        elif dato.get("proyecto"):
            b["obra"] = _obra(dato["proyecto"])
        return copy.deepcopy(b)
    return cambia(trabajo)


def _une(p: dict, b: dict, que: str) -> None:
    p.update(estado=EMITIDA, boleta=b["id"])
    b.update(de=p["id"], glosa=b["glosa"] or p["glosa"], obra=b["obra"] or p["obra"], pago=b["pago"] or p.get("pago"))
    anota(p, f"{que}: n.º {b['folio']}")
    anota(b, "Es la que se había preparado", preparada=p["id"])


def _suelta(todo: dict, b: dict) -> None:
    """El numero apuntado a mano era de otra: el SII dice que es de otro receptor. Lo que se le habia enlazado no era suyo."""
    if b["de"]:
        p = borrador(todo, b["de"])
        p.update(estado=PREPARADA, boleta="")
        anota(p, f"Vuelve a estar por emitir: la n.º {b['folio']} es de otro receptor, según el SII")
    b["ojo"].append(f"La apuntaste a nombre de «{b['nombre']}» y el SII dice otro. Seguramente el número era de otra boleta: lo que le habías enlazado lo he soltado"
                    + (", menos lo cobrado: revísalo." if b["cobros"] else "."))
    b.update(de="", obra="", pago=None, glosa="")


def candidatas(todo: dict) -> dict[str, list[dict]]:
    """De cada una por emitir, las que podrian ser ella: mismo RUT, mismo bruto, mismo modo y fecha parecida. Que coincida no lo prueba: lo dice la persona."""
    libres, out = [b for b in de_verdad(todo) if not b["de"] and b["estado"] != ANULADA], {}
    for p in todo["borradores"]:
        if p["estado"] != PREPARADA:
            continue
        dia = dt.date.fromisoformat(p["fecha"])
        son = [b for b in libres if b["rut"] == p["receptor"]["rut"] and b["bruto"] == p["bruto"] and b["modalidad"] in (p["modalidad"], "") and abs((dt.date.fromisoformat(b["fecha"]) - dia).days) <= 45]
        if son:
            out[p["id"]] = son
    return out


def es_esta(cual, boleta) -> None:
    """La persona dice que la preparada es esa del SII."""
    def trabajo(todo):
        p, b = borrador(todo, cual), una(todo, boleta)
        if p["estado"] != PREPARADA or b["de"] or b.get("prueba"):
            raise Fallo("Esa preparada, o esa boleta, ya está enlazada con otra.", "BOLETA_TARDE", 409)
        if p.get("en_curso"):
            raise Fallo("Esa boleta tiene una emisión sin aclarar. Acláralo primero en su tarjeta.", "BOLETA_EN_CURSO", 409)
        _une(p, b, "La persona dice que es la que consta en el SII")
    cambia(trabajo)


def pon_obra(cual, dicho) -> None:
    def trabajo(todo):
        b = una(todo, cual)
        antes, b["obra"] = b["obra"], _obra(dicho)
        if antes != b["obra"]:
            anota(b, "Proyecto: " + (obra_de(b["obra"]) or "ninguno"))
    cambia(trabajo)


def pon_modalidad(cual, modalidad) -> None:
    """Lo que el informe no decia. Si lo decia, no se toca: es del SII."""
    def trabajo(todo):
        b = una(todo, cual)
        if b["modalidad"] and b["oficial"]:
            raise Fallo("Eso lo dice el SII: si está mal, se corrige allí.", "BOLETA_OFICIAL", 409)
        n = h.importes(b["bruto"], modalidad, b["fecha"])
        b.update(modalidad=modalidad, ret_receptor=n.ret_receptor, ret_emisor=n.ppm, liquido=n.liquido, calculada=True)
        anota(b, "La persona dice quién paga el impuesto: " + h.QUIEN[modalidad].lower())
    cambia(trabajo)


# ───── El informe del SII ─────

def _cambios(b: dict, f: dict) -> dict:
    """Que cambia el informe en una que ya estaba. Lo que el informe no trae no borra lo que se sabia."""
    return {k: f[k] for k in CIFRAS if f[k] != b[k] and not (f[k] == "" and k in ("emitida", "rut", "nombre", "modalidad", "anulada"))
            and not (k in ("ret_receptor", "ret_emisor", "liquido") and not f["modalidad"] and b["modalidad"])}


def _compara(todo: dict, informe: boletas_informe.Informe) -> dict:
    ya, out = {b["folio"]: b for b in de_verdad(todo)}, {"nuevas": [], "cambian": [], "iguales": [], "chocan": []}
    for f in informe.filas:
        b = ya.get(f["folio"])
        if b is None:
            out["nuevas"].append(f)
        elif b["estado"] == ANULADA and f["estado"] != ANULADA and b["oficial"]:
            out["chocan"].append({"boleta": b, "fila": f, "dice": f"La n.º {f['folio']} me consta anulada y este informe la da por vigente. Será un informe anterior: la dejo anulada."})
        elif c := _cambios(b, f):
            out["cambian"].append({"boleta": b, "fila": f, "cambios": c})
        else:
            out["iguales"].append({"boleta": b, "fila": f})
    return out


_LEIDOS: dict[str, tuple] = {}                    # lo que se acaba de leer y espera a que la persona diga que si


def _meses(informe) -> list[str]:
    return sorted({h.periodo(f["fecha"]) for f in informe.filas})


def lee_informe(datos: bytes, nombre: str) -> dict:
    """Que traeria ese informe, sin guardar nada."""
    informe = boletas_informe.lee(datos)
    with CERROJO:
        todo = _todo()
        if informe.emisor and todo["ajustes"].get("rut") and informe.emisor != todo["ajustes"]["rut"]:
            raise Fallo("Ese informe es de otro RUT, no del tuyo. No lo guardo.", "BOLETA_OTRO_RUT", 409)
        plan = _compara(todo, informe)
    clave = hashlib.sha256(datos).hexdigest()
    for vieja in list(_LEIDOS)[:-3]:
        _LEIDOS.pop(vieja, None)
    _LEIDOS[clave] = (bytes(datos), str(nombre or "informe.txt"), informe)
    meses = _meses(informe)
    raras = [f for f in informe.filas if f["estado"] != ANULADA and _rara(f)]
    return {"clave": clave, "nombre": str(nombre or "")[:120], "filas": len(informe.filas), "meses": [h.en_mes(m) for m in meses], "mes": meses[0] if len(meses) == 1 else "", "nuevas": [_en_fila(f) for f in plan["nuevas"]],
            "cambian": [{"folio": c["fila"]["folio"], "que": [_en_cambio(k, c["boleta"][k], v) for k, v in c["cambios"].items()]} for c in plan["cambian"]],
            "iguales": len(plan["iguales"]), "chocan": [c["dice"] for c in plan["chocan"]], "malas": [m["dice"] for m in informe.malas], "avisos": [*informe.avisos, *[f"La n.º {f['folio']}: {_rara(f)}" for f in raras]]}


def _rara(f: dict) -> str:
    """Una retencion que no es la tasa de ese año, que se conserva como la dice el SII."""
    dicho = f["ret_receptor"] or f["ret_emisor"]
    try:
        resto = h.difiere(f["bruto"], dicho, f["fecha"]) if dicho else 0
    except Fallo as fallo:
        return str(fallo)
    if not resto:
        return ""
    return (f"el SII dice {h.en_pesos(dicho)} de impuesto, y al {h.en_tasa(h.tasa(f['fecha']))} serían {h.en_pesos(dicho - resto)}. Dejo lo del SII; puede ser una retención adicional, "
            "como la de un préstamo solidario: míralo.")


def _en_cambio(k: str, antes, ahora) -> str:
    dice = lambda v: h.en_pesos(v) if isinstance(v, int) else ESTADOS.get(v) or h.QUIEN.get(v) or (v if v else "nada")        # noqa: E731
    return f"{SE_LLAMA[k]}: {dice(antes)} → {dice(ahora)}"


def _en_fila(f: dict) -> dict:
    return {"folio": f["folio"], "fecha": f["fecha"], "nombre": f["nombre"], "bruto": h.en_pesos(f["bruto"]), "estado": ESTADOS[f["estado"]], "quien": h.QUIEN.get(f["modalidad"], "No dice quién paga el impuesto")}


def importa(clave, periodo_="") -> dict:
    """Guardar lo leido, con el clic de la persona. El mismo informe otra vez no cambia nada. Con `periodo_`, es el informe entero de ese mes."""
    if clave not in _LEIDOS:
        raise Fallo("Ese informe ya no lo tengo delante: vuelve a dármelo.", "BOLETA_INFORME", 410)
    datos, nombre, informe = _LEIDOS[clave]
    p = h.valida_periodo(periodo_) if periodo_ else ""
    if not informe.filas and not p:
        raise Fallo("Ese informe no trae boletas: di de qué mes es para apuntar que no hubo ninguna.", "BOLETA_PERIODO", 400)
    if p and informe.filas and p not in _meses(informe):
        raise Fallo(f"Ese informe no trae ninguna boleta de {h.en_mes(p)}.", "BOLETA_PERIODO", 409)
    doc = guarda_doc(datos, nombre if "." in nombre else nombre + ".txt")

    def trabajo(todo):
        mi_rut(todo)
        plan = _compara(todo, informe)            # otra vez: puede haber cambiado desde que se enseño
        for f in plan["nuevas"]:
            b = _nueva(f, INFORME, True)
            anota(b, "Llegó con el informe del SII", doc=doc["archivo"])
            todo["boletas"].append(b)
        for c in plan["cambian"]:
            b = c["boleta"]
            anota(b, "El SII la confirma y corrige" if not b["oficial"] else "Ha cambiado en el SII", antes={k: b[k] for k in c["cambios"]}, ahora=c["cambios"], doc=doc["archivo"])
            if not b["oficial"] and "rut" in c["cambios"] and b["rut"]:
                _suelta(todo, b)
            b.update(c["cambios"], oficial=True)
            b.pop("calculada", None)
        for c in plan["iguales"]:
            if not c["boleta"]["oficial"]:
                c["boleta"]["oficial"] = True
                anota(c["boleta"], "El SII la confirma", doc=doc["archivo"])
        folios = {f["folio"] for f in informe.filas}
        if p:
            m = mes(todo, p)
            # El mismo otro dia si cuenta: uno identico bajado al acabar el mes dice que no hubo ninguna mas.
            if all((i["doc"]["huella"], i["dia"]) != (doc["huella"], hoy().isoformat()) for i in m["informes"]):
                m["informes"].append({"doc": doc, "cuando": _ahora(), "dia": hoy().isoformat(), "boletas": sorted(f["folio"] for f in informe.filas if h.periodo(f["fecha"]) == p), "malas": len(informe.malas)})
        sin = [b["folio"] for b in de_verdad(todo) if p and h.periodo(b["fecha"]) == p and b["folio"] not in folios]
        return {"nuevas": len(plan["nuevas"]), "cambian": len(plan["cambian"]), "iguales": len(plan["iguales"]), "chocan": len(plan["chocan"]), "malas": len(informe.malas), "faltan": sin}
    sale = cambia(trabajo)
    _LEIDOS.pop(clave, None)
    return sale


# ───── Emitida por un conector ─────

def marca_en_curso(cual, op_id: str, sello_: str, prueba: bool) -> dict:
    """Justo antes de mandarla: que siga siendo la que se aprobo, y que nadie la cambie mientras."""
    def trabajo(todo):
        b = borrador(todo, cual)
        if b["estado"] != PREPARADA or b.get("dicha") or prueba and b.get("practicada"):
            raise Fallo("Esa boleta ya está emitida.", "BOLETA_YA_EMITIDA", 409)
        if b.get("en_curso") not in (None, "", op_id):          # que se este emitiendo no es que ya lo este
            raise Fallo("Esa boleta se está emitiendo ahora mismo. No he hecho nada.", "BOLETA_EN_MARCHA", 409)
        if sello(todo, b) != sello_:
            raise Fallo("La boleta ha cambiado desde que la aprobaste. No la he emitido: mírala otra vez.", "BOLETA_CAMBIADA", 409)
        b["en_curso"] = op_id
        return copy.deepcopy(b)
    return cambia(trabajo)


def usado(conector: str, que: str, bien: bool, dice: str, consumo: dict) -> None:
    """Cuando contesto por ultima vez cada conector, y su ultimo fallo. Que no se pueda apuntar no cambia lo que ha pasado."""
    def trabajo(todo):
        suyo = todo["ajustes"].setdefault("conectores", {}).setdefault(conector, {})
        if bien:
            suyo["bien"] = _ahora()
            if que == "consultar":
                suyo["consultado"] = _ahora()
        else:
            suyo["fallo"] = {"cuando": _ahora(), "que": que, "codigo": str(dice)[:40]}
        suyo["consumo"] = {k: v for k, v in (consumo or {}).items() if k in ("usadas", "quedan") and isinstance(v, int)}
    try:
        cambia(trabajo)
    except Fallo:
        pass


def no_salio(cual, op_id: str, porque: str) -> None:
    """Consta que no se emitio: vuelve a estar por emitir."""
    def trabajo(todo):
        b = borrador(todo, cual)
        if b.get("en_curso") == op_id:
            b.pop("en_curso")
            anota(b, "No se emitió: " + porque[:160], op=op_id)
    cambia(trabajo)


def dicha(cual, op_id: str) -> None:
    """La persona dice que si salio, sin decir cual es: no se vuelve a emitir, y se enlaza cuando llegue el informe."""
    def trabajo(todo):
        b = borrador(todo, cual)
        if b.get("en_curso") == op_id:
            b.pop("en_curso")
            b["dicha"] = op_id
            anota(b, "La persona dice que salió. Falta saber cuál es", op=op_id)
    cambia(trabajo)


def nace(cual, op_id: str, oficial: dict, prueba: bool, doc: dict | None = None) -> dict:
    """La que ha emitido el conector, con lo que ha dicho. Llamarlo dos veces no la apunta dos veces."""
    def trabajo(todo):
        p = borrador(todo, cual)
        suyas = [b for b in todo["boletas"] if bool(b.get("prueba")) == prueba]
        b = next((b for b in suyas if b["folio"] == oficial["folio"]), None)
        if b is None:
            b = _nueva(oficial, PRUEBA if prueba else CONECTOR, not prueba, **({"prueba": True} if prueba else {}))
            anota(b, "Emitida en el SII de práctica: no es real" if prueba else "Emitida desde LIV", op=op_id)
            todo["boletas"].append(b)
        if doc and all(d["huella"] != doc["huella"] for d in b["docs"]):
            b["docs"].append(doc)
        if prueba and not p.get("practicada"):    # la de verdad sigue por emitir
            p["practicada"], b["de"], b["glosa"] = b["id"], p["id"], p["glosa"]
            anota(p, f"Practicada: n.º {b['folio']} del SII de práctica", op=op_id)
        elif not prueba and p["estado"] == PREPARADA:
            _une(p, b, "Emitida desde LIV")
        p.pop("en_curso", None)
        p.pop("dicha", None)
        return copy.deepcopy(b)
    return cambia(trabajo)


def pon_estado(cual, op_id: str, estado: str, dia: str = "") -> None:
    def trabajo(todo):
        b = una(todo, cual)
        if b["estado"] != estado:
            anota(b, "Estado: " + ESTADOS[estado].lower(), antes={"estado": b["estado"]}, op=op_id)
            b.update(estado=estado, anulada=dia)
    cambia(trabajo)
