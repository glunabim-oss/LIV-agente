"""Emitir y anular una boleta: apuntado antes, mandado UNA vez y, si no contesta, buscado despues. Nunca repetido.

Una boleta emitida es un acto ante el SII: ni cancelar aqui ni volver a una version anterior de LIV la deshacen. Va por el mismo camino que un
correo o un cambio en Monday (`camino`), con lo suyo:

- El clic vale para UNA boleta con ESE contenido (`boletas.sello`). Si cambia algo, o el clic ya se gasto, no sale.
- Mientras haya una sin saberse, no sale ninguna otra: con dos a la vez no se podria decir cual es cual.
- Antes de emitir se mira que hay en el SII. Si eso falla, no se emite: vale mas saberlo antes.
- Si no contesta, se busca. Que haya una nueva con el mismo monto y el mismo receptor NO prueba que sea esta: la persona dice si lo es.
- Quien habla con el SII no aprueba: solo se llega aqui con una `Propuesta` y el clic de la persona.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
import uuid

from . import almacen, boletas, control, en_palabras, honorarios as h, operaciones as op, programas, sii_conector as sii, sitios
from .boletas_informe import ANULADA, PENDIENTE, VIGENTE
from .camino import lleva
from .errores import Fallo
from .propuesta import Propuesta
from .sii_externo import Externo
from .sii_simulado import Simulado

EMITE, ANULA = "boleta_emite", "boleta_anula"
ACCIONES = (EMITE, ANULA)
CONECTORES = {c.id: c for c in (Simulado(), Externo())}
SITIOS = tuple(CONECTORES)
_UNA = threading.Lock()                           # emitir y anular, de una en una
EN_MARCHA = "Ahora mismo se está emitiendo o anulando otra boleta. No he hecho nada."


def conector(todo: dict | None = None):
    """El que toca: el de practica si la persona lo ha encendido; si no, el de verdad, que puede estar apagado."""
    todo = todo or boletas._todo()
    return CONECTORES["sii_prueba" if todo["ajustes"].get("practica") else "sii"]


def _dibujo(c, cual: str, titulo: str) -> dict:
    # Se coge el SII entero, no solo esta boleta.
    return {"programa": c.id, "id": cual, "titulo": titulo, "recursos": [f"{c.id}::emisor"]}


def _claro(fallo: Fallo, dice: str) -> Fallo:
    fallo.claro = dice
    return fallo


def _en_boleta(fallo: Fallo) -> Fallo:
    """El control habla de planos. Lo mismo, dicho de una boleta."""
    if fallo.code == "PLANO_SIN_ACLARAR":
        dice = "Hay una boleta que no sé si salió. Hasta aclararlo no emito ni anulo ninguna: míralo en su tarjeta, en «SII»."
        return _claro(Fallo(dice + " No he hecho nada.", "BOLETA_SIN_ACLARAR", 409), dice)
    if fallo.code == "PLANO_OCUPADO":
        return Fallo(EN_MARCHA, "BOLETA_EN_MARCHA", 409)
    if fallo.code == "PLANO_SIN_ANOTAR":
        return Fallo("No he emitido nada: antes lo anoto en el historial, y el disco no me deja escribir. Mira si queda sitio.", "BOLETA_SIN_ANOTAR", 507)
    if fallo.code == "HISTORIAL_POR_REVISAR":
        return Fallo("No he emitido nada. " + str(fallo), "HISTORIAL_POR_REVISAR", 409)
    return fallo


# ───── Lo que se ensena y se aprueba ─────

def renglones(todo: dict, b: dict) -> list[list[str]]:
    """La boleta entera, renglon a renglon, tal como se va a emitir. Los mismos en la ventana y en el permiso."""
    n, r = h.importes(b["bruto"], b["modalidad"], b["fecha"]), b["receptor"]
    out = [["Quien paga", r["nombre"]], ["Su RUT", h.en_rut(r["rut"])], ["Trabajo", b["glosa"]], ["Fecha de la boleta", dt.date.fromisoformat(b["fecha"]).strftime("%d/%m/%Y")],
           ["Mes del impuesto", h.en_mes(h.periodo(b["fecha"]))], ["Bruto", h.en_pesos(n.bruto)], ["Quién paga el impuesto", h.QUIEN[b["modalidad"]]]]
    if b["modalidad"] == h.RECEPTOR:
        out += [[f"Retención ({h.en_tasa(n.tasa)})", h.en_pesos(n.ret_receptor)], ["Te tienen que pagar", h.en_pesos(n.liquido)]]
    else:
        out += [["Te tienen que pagar", h.en_pesos(n.liquido)], [f"Pago provisional tuyo ({h.en_tasa(n.tasa)})", h.en_pesos(n.ppm)]]
    if proyecto := boletas.obra_de(b.get("obra") or ""):
        out.append(["Proyecto", proyecto])
    return out


def ojos(todo: dict, b: dict) -> list[str]:
    """Lo que conviene mirar antes de decir que si."""
    out, hoy, dia = [], boletas.hoy(), dt.date.fromisoformat(b["fecha"])
    if dia > hoy:
        out.append("La fecha de la boleta es de más adelante.")
    if h.periodo(b["fecha"]) < h.periodo(hoy.isoformat()):
        out.append(f"Es de {h.en_mes(h.periodo(b['fecha']))}, un mes que ya acabó: si presentaste ese F29 y el impuesto lo pagas tú, habría que rectificarlo.")
    if any(x["rut"] == b["receptor"]["rut"] and x["bruto"] == b["bruto"] and x["estado"] != ANULADA and abs((dt.date.fromisoformat(x["fecha"]) - dia).days) <= 31 for x in boletas.de_verdad(todo)):
        out.append("Ya hay una boleta a este receptor por el mismo monto en estas fechas: mira que no sea la misma.")
    return out


def propone(args: dict) -> Propuesta:
    """La tarjeta de emitir o anular. Lo que se aprueba queda sellado aqui."""
    todo, que = boletas._todo(), str(args.get("que") or "emitir")
    c = conector(todo)
    if que == "anular":
        return _propone_anular(todo, args)
    b = boletas.borrador(todo, args.get("boleta"))
    boletas.mi_rut(todo)
    if b["estado"] != boletas.PREPARADA or b.get("dicha") or not c.real and b.get("practicada"):
        raise Fallo("Esa boleta ya está emitida." if b["estado"] == boletas.EMITIDA else "Esa boleta ya no está por emitir.", "BOLETA_YA_EMITIDA", 409)
    sii.exige(c, "emite")
    _antes(c, b["id"], b["receptor"]["nombre"])
    filas, avisos = renglones(todo, b), ojos(todo, b)
    cabeza = "PRÁCTICA: no es una boleta real y no llega al SII." if not c.real else "Es una boleta REAL. Una vez emitida no se deshace desde LIV: habría que anularla en el SII."
    texto = "\n".join([cabeza, "", *(f"{k}: {v}" for k, v in filas), *(["", *("OJO: " + a for a in avisos)] if avisos else [])])
    return Propuesta.de(texto, que="emitir", boleta=b["id"], sello=boletas.sello(todo, b), conector=c.id, envio=uuid.uuid4().hex, renglones=filas, ojo=avisos, cabeza=cabeza, si="Sí, emitirla" if c.real else "Sí, practicar")


def _propone_anular(todo: dict, args: dict) -> Propuesta:
    b = boletas.una(todo, args.get("boleta"))
    c = CONECTORES["sii_prueba" if b.get("prueba") else "sii"]
    if b["estado"] != VIGENTE:
        raise Fallo("Esa boleta no está vigente: no hay nada que anular.", "BOLETA_YA_ANULADA", 409)
    try:
        causa = int(args.get("causa") or 0)
    except (TypeError, ValueError):
        causa = 0
    if causa not in sii.CAUSAS:
        raise Fallo("Di por qué se anula: 1, no se pagó; 2, no se hizo el trabajo; 3, error al escribirla.", "BOLETA_CAUSA", 400)
    sii.exige(c, "anula")
    como = h.anulable(b["fecha"], boletas.hoy())
    if como == "tramite":
        raise Fallo("Por la fecha, esa boleta ya no se anula por internet: hay que pedirlo en el SII con un formulario.", "BOLETA_FUERA_DE_PLAZO", 409)
    _antes(c, b["id"], b["nombre"])
    filas = [["Boleta", f"n.º {b['folio']}"], ["Quien paga", b["nombre"]], ["Bruto", h.en_pesos(b["bruto"])], ["Por qué", sii.CAUSAS[causa]]]
    avisos = ["Quien te paga tiene que confirmarlo. Mientras no lo haga sigue vigente, y su impuesto se sigue declarando."] if como == "confirma" else []
    cabeza = "PRÁCTICA: no es una boleta real." if not c.real else "Anular en el SII no se deshace."
    texto = "\n".join([cabeza, "", *(f"{k}: {v}" for k, v in filas), *("OJO: " + a for a in avisos)])
    return Propuesta.de(texto, que="anular", boleta=b["id"], sello=_sello_de(b, causa), conector=c.id, causa=causa, envio=uuid.uuid4().hex, renglones=filas, ojo=avisos, cabeza=cabeza, si="Sí, anularla")


def _sello_de(b: dict, causa: int) -> str:
    return boletas.huella([b["id"], b["folio"], b["rut"], b["bruto"], b["estado"], causa])


def _antes(c, cual: str, titulo: str) -> None:
    """Si hay algo sin aclarar se mira ahora; si sigue sin saberse, no se prepara otra."""
    try:
        control.aclara(_dibujo(c, cual, titulo), _mira)
    except Fallo as fallo:
        raise _en_boleta(fallo) from fallo


def claro(propuesta: Propuesta | None) -> dict:
    d = propuesta.datos if propuesta else {}
    if not d:
        return {}
    return {"que": ("Practicar una boleta" if d["conector"] == "sii_prueba" else "Emitir una boleta real") if d["que"] == "emitir" else "Anular una boleta", "donde": sitios.SITIOS[d["conector"]].nombre,
            "puntos": [f"{k}: {v}" for k, v in d["renglones"]], "vuelta": d["cabeza"], "si": d["si"], "ojo": d["ojo"]}


# ───── Mandarla ─────

def _sabe(exc):
    codigo = str(getattr(exc, "code", "") or type(exc).__name__)
    return op.RECHAZADO if codigo in sii.NO_LLEGO else op.SIN_RESPUESTA, codigo


def _salio(f: almacen.Fila) -> bool:
    return f.op.estado == "reclamada" or f.op.estado not in control.NO_SALIERON and f.op.declarado != "no_se_hizo"


def _repasa(cual: str, envio: str, sitio: str):
    """En la misma transaccion en que se reserva: que este clic no se haya gastado, y que esa boleta no haya salido ya. Con dos a la vez, pasa una."""
    def repasa(filas: list) -> None:
        if any(f.tarjeta.get("envio") == envio and _salio(f) for f in filas):
            raise almacen.Repetida("Ese clic ya se usó: valía para una vez. No lo he hecho dos veces.", "BOLETA_YA_EMITIDA", 409)
        if any(f.tarjeta.get("boleta") == cual and sitios.de(f.op.destino).id == sitio and _salio(f) for f in filas):
            raise almacen.Repetida("Esa boleta ya se mandó. No la mando dos veces.", "BOLETA_YA_EMITIDA", 409)
    return repasa


def _registra(c, que: str, op_id: str, bien: bool, segundos: float, dice: str = "") -> None:
    """Una linea en el registro de conectores, con el numero de la operacion. Ni a quien, ni cuanto."""
    programas.apunta(programas.POR_ID["sii"], que, "mira" if que == "consultar" else "cambia", bien, version=c.id, datos={"operacion": op_id}, dice_=dice, segundos=segundos)
    boletas.usado(c.id, que, bien, dice, c.consumo())


def _pide(c, que: str, op_id: str, trabajo):
    """Una llamada al conector, contada. Lo que falle se anota por su clave."""
    empezo = time.monotonic()
    try:
        sale = trabajo()
    except Exception as exc:
        _registra(c, que, op_id, False, time.monotonic() - empezo, str(getattr(exc, "code", "") or type(exc).__name__))
        raise
    _registra(c, que, op_id, True, time.monotonic() - empezo)
    return sale


def usa(args: dict, propuesta: Propuesta | None = None) -> str:
    """La herramienta `emitir_boleta`, con el clic de la persona en la tarjeta que vio."""
    return hace(propuesta)["dice"]


def hace(propuesta: Propuesta | None) -> dict:
    if propuesta is None:
        raise Fallo("Una boleta no se emite ni se anula sin que la persona lo apruebe.", "BOLETA_PERMISO", 403)
    d = propuesta.datos
    c = CONECTORES[d["conector"]]
    # De una en una. Sin esto, dos clics a la vez se quitaban el sitio en el historial y no salia ninguna.
    if not _UNA.acquire(blocking=False):
        raise Fallo(EN_MARCHA, "BOLETA_EN_MARCHA", 409)
    try:
        return _emite(c, d) if d["que"] == "emitir" else _anula(c, d)
    except Fallo as fallo:
        raise _en_boleta(fallo) from fallo
    finally:
        _UNA.release()


def _apunte(c, d: dict, dibujo: dict, accion: str, que: str, puntos: list[str]) -> control.Apunte:
    return control.Apunte(dibujo, accion, [], [], {"dibujo": dibujo["titulo"], "que": que, "puntos": puntos, "suelta": True, "boleta": d["boleta"], "envio": d["envio"]},
                          {"herramienta": accion, "boleta": d["boleta"], "sello": d["sello"], **({"causa": d["causa"]} if "causa" in d else {})}, _repasa(d["boleta"], d["envio"], c.id))


def _emite(c, d: dict) -> dict:
    todo = boletas._todo()
    b = boletas.borrador(todo, d["boleta"])
    if b["estado"] == boletas.PREPARADA and boletas.sello(todo, b) != d["sello"]:
        raise Fallo("La boleta ha cambiado desde que la aprobaste. No la he emitido: mírala otra vez.", "BOLETA_CAMBIADA", 409)
    sii.exige(c, "emite")
    periodo, dibujo = h.periodo(b["fecha"]), _dibujo(c, b["id"], b["receptor"]["nombre"])
    _antes(c, b["id"], b["receptor"]["nombre"])
    cogido = {}

    def anota():
        cogido["apunte"] = _apunte(c, d, dibujo, EMITE, "Emitir una boleta" + ("" if c.real else " de práctica"), [f"Bruto {h.en_pesos(b['bruto'])}", h.en_mes(periodo).capitalize()])
        return cogido["apunte"]

    def fija(_d):
        cogido["b"] = boletas.marca_en_curso(b["id"], cogido["apunte"].op.id, d["sello"], not c.real)

    def prepara():
        habia = _pide(c, "consultar", cogido["apunte"].op.id, lambda: c.lista(periodo))
        return "", {"periodo": periodo, "habia": sorted(f["folio"] for f in habia)}, ""
    try:
        hecho = lleva(dibujo, fija, anota, prepara, lambda: _pide(c, "emitir", cogido["apunte"].op.id, lambda: c.emite(cogido["b"], cogido["apunte"].op.ultimo.id)), _sabe)
    except Exception as exc:
        # Solo si CONSTA que no salio vuelve a estar por emitir. Lo que falle despues de mandarla la deja como estaba: sin saberse.
        if "b" in cogido and cogido["apunte"].op.estado in control.NO_SALIERON:
            boletas.no_salio(b["id"], cogido["apunte"].op.id, str(exc) if isinstance(exc, Fallo) else type(exc).__name__)
        raise
    cual = hecho.apunte.op.id
    if hecho.sabido == op.RESPONDIDO:
        fila = {k: v for k, v in hecho.salida.items() if k != "pdf"}
        que, visto = _comprueba(c, cual, fila)
        hecho.apunte.observa(que, datos={"oficial": visto or fila, "dice": f"Es la n.º {fila['folio']}."})
        dice = f"Emitida: es la n.º {fila['folio']}" + ("." if c.real else " del SII de práctica. No es real.") + {
            op.COMO_EL_RESULTADO: " Lo he comprobado en el listado.", op.OTRA_COSA: " OJO: el listado del SII no dice lo mismo que se pidió. Mírala."}.get(que, " Lo dice el SII; aún no la he visto en su listado.")
        try:
            nacida = boletas.nace(b["id"], cual, visto or fila, not c.real)["id"]
        except Fallo as fallo:                    # esta emitida igual: queda en el historial, y `al_dia` la recupera
            nacida, dice = "", dice + f" No la he podido guardar en tu registro ({fallo}): lo vuelvo a intentar yo."
        return {"dice": dice, "boleta": nacida, "operacion": cual}
    que, datos = _busca(c, cual, hecho.prueba, cogido["b"])
    hecho.apunte.observa(que, que != op.OTRA_COSA, datos)
    raise _duda(c, datos) from hecho.fallo


def _iguales(uno: dict, otro: dict) -> bool:
    return all(uno[k] == otro[k] for k in ("folio", "fecha", "rut", "bruto", "ret_receptor", "ret_emisor", "liquido"))


def _comprueba(c, cual: str, fila: dict) -> tuple[str, dict | None]:
    """Leer despues de emitir. Que aun no salga en el listado no lo desmiente."""
    try:
        suya = next((f for f in _pide(c, "consultar", cual, lambda: c.lista(h.periodo(fila["fecha"]))) if f["folio"] == fila["folio"]), None)
    except Fallo:
        return op.ILEGIBLE, None
    return (op.ILEGIBLE, None) if suya is None else (op.COMO_EL_RESULTADO if _iguales(suya, fila) else op.OTRA_COSA, suya)


def _busca(c, cual: str, prueba: dict, b: dict) -> tuple[str, dict]:
    """Si no contesto: que hay de nuevo en el listado. Las que se parecen se ensenan; ninguna se da por suya."""
    try:
        hay = _pide(c, "consultar", cual, lambda: c.lista(prueba["periodo"]))
    except Fallo:
        return op.ILEGIBLE, {}
    n = h.importes(b["bruto"], b["modalidad"], b["fecha"])
    son = [f for f in hay if f["folio"] not in prueba["habia"] and f["rut"] == b["receptor"]["rut"] and f["bruto"] == n.bruto and f["fecha"] == b["fecha"]]
    return (op.OTRA_COSA, {"parecidas": son[:5]}) if son else (op.COMO_ANTES, {})


def _duda(c, datos: dict) -> Fallo:
    son = [f["folio"] for f in datos.get("parecidas") or []]
    mas = (f" En el listado hay una nueva igual, la n.º {son[0]}: di si es esa." if len(son) == 1 else f" En el listado hay varias nuevas iguales ({', '.join(map(str, son))}): di cuál es." if son
           else " En el listado no hay ninguna nueva como esa, pero aún podría aparecer.")
    dice = f"NO SÉ si la boleta salió: {c.nombre[:1].lower() + c.nombre[1:]} no llegó a confirmarlo.{mas}"
    return _claro(Fallo(dice + " No la repitas ni prepares otra igual: díselo a la persona con esas palabras. Lo aclara ella en su tarjeta, en «SII».", "BOLETA_DUDA", 502),
                  dice + " No la repito: tienes la tarjeta en «SII».")


def _anula(c, d: dict) -> dict:
    todo = boletas._todo()
    b = boletas.una(todo, d["boleta"])
    if _sello_de(b, d["causa"]) != d["sello"]:
        raise Fallo("Esa boleta ha cambiado desde que lo aprobaste. No la he anulado: mírala otra vez.", "BOLETA_CAMBIADA", 409)
    sii.exige(c, "anula")
    dibujo, periodo, cogido = _dibujo(c, b["id"], f"{b['nombre']} · n.º {b['folio']}"), h.periodo(b["fecha"]), {}
    _antes(c, b["id"], b["nombre"])

    def anota():
        cogido["apunte"] = _apunte(c, d, dibujo, ANULA, "Anular una boleta" + ("" if c.real else " de práctica"), [sii.CAUSAS[d["causa"]]])
        return cogido["apunte"]
    hecho = lleva(dibujo, lambda _d: None, anota, lambda: ("", {"periodo": periodo, "folio": b["folio"]}, ""),
                  lambda: _pide(c, "anular", cogido["apunte"].op.id, lambda: c.anula(b["folio"], periodo, d["causa"], cogido["apunte"].op.ultimo.id)), _sabe)
    cual, estado = hecho.apunte.op.id, _estado_en(c, hecho.apunte.op.id, hecho.prueba)
    if hecho.sabido == op.RESPONDIDO:
        dicho = estado or hecho.salida
        hecho.apunte.observa(op.ILEGIBLE if not estado else op.OTRA_COSA if estado == VIGENTE else op.COMO_EL_RESULTADO, datos={"estado": dicho})
    else:
        hecho.apunte.observa(op.COMO_EL_RESULTADO if estado in (ANULADA, PENDIENTE) else op.COMO_ANTES if estado else op.ILEGIBLE, estado not in (ANULADA, PENDIENTE), {"estado": estado})
        if estado not in (ANULADA, PENDIENTE):
            dice = "NO SÉ si la boleta se anuló: no llegó a confirmarlo" + (", y en el listado sigue vigente. Aún podría cambiar." if estado else ", y no puedo leer el listado.")
            raise _claro(Fallo(dice + " No lo repitas.", "BOLETA_DUDA", 502), dice + " No lo repito: tienes la tarjeta en «SII».")
        dicho = estado
    if dicho in (ANULADA, PENDIENTE):
        boletas.pon_estado(b["id"], cual, dicho, boletas.hoy().isoformat() if dicho == ANULADA else "")
    return {"dice": {ANULADA: f"Anulada: la n.º {b['folio']} ya no vale.", PENDIENTE: f"Pedida la anulación de la n.º {b['folio']}. Falta que la confirme quien te paga: mientras, sigue vigente y se sigue declarando."}.get(
        dicho, f"El SII dijo que sí, pero la n.º {b['folio']} sigue vigente en su listado. Míralo allí."), "boleta": b["id"], "operacion": cual}


def _estado_en(c, cual: str, prueba: dict) -> str:
    try:
        return next((f["estado"] for f in _pide(c, "consultar", cual, lambda: c.lista(prueba["periodo"])) if f["folio"] == prueba["folio"]), "")
    except Fallo:
        return ""


# ───── Lo que quedo sin saberse ─────

def _mira(fila: almacen.Fila, _dibujo: dict) -> op.Operacion:
    """Volver a leer. Una anulacion se ve en la boleta; una emision, solo si la persona reconoce cual es."""
    if fila.op.estado in ("reclamada", "enviando", "verificando"):
        raise Fallo("Esa boleta se está mandando ahora mismo.", "PLANO_OCUPADO", 409)
    prueba, c = almacen.evidencia(fila.op.id), CONECTORES.get(sitios.de(fila.op.destino).id)
    if fila.op.estado != "incierta" or not prueba or c is None or c.falta():
        return fila.op
    if fila.op.accion == ANULA:
        estado = _estado_en(c, fila.op.id, prueba)
        if estado not in (ANULADA, PENDIENTE):
            return fila.op
        queda = control.guarda_vista(fila, op.COMO_EL_RESULTADO, False, {"estado": estado})
        al_dia()
        return queda
    try:
        b = boletas.borrador(boletas._todo(), fila.tarjeta.get("boleta"))
    except Fallo:
        return fila.op
    que, datos = _busca(c, fila.op.id, prueba, b)
    return control.guarda_vista(fila, que, False, datos) if que == op.OTRA_COSA and datos != _vistas(fila.op) else fila.op


def _vistas(o: op.Operacion) -> dict:
    return json.loads(o.ultimo.observado[-1].datos) if o.ultimo and o.ultimo.observado else {}


def comprueba(cual: str) -> str:
    """El boton «Volver a mirar»."""
    fila = control.busca(cual)
    queda = _mira(fila, {})
    if not queda.ocupa:
        return en_palabras.como_quedo(queda)
    if fila.op.accion == ANULA:
        raise Fallo("Lo he mirado y sigue sin constar que se anulara.", "BOLETA_SIN_ACLARAR", 409)
    raise _duda(CONECTORES[sitios.de(queda.destino).id], _vistas(queda))


def es_la(cual: str, folio) -> str:
    """La persona dice que la que no se sabia si salio es esa del listado."""
    fila = control.busca(cual)
    f = next((f for f in _vistas(fila.op).get("parecidas") or [] if str(f["folio"]) == str(folio)), None)
    if fila.op.accion != EMITE or f is None:
        raise Fallo("Esa no es una de las que encontré.", "BOLETA_NADA", 404)
    from . import declara
    boletas.nace(fila.tarjeta["boleta"], fila.op.id, f, sitios.de(fila.op.destino).id == "sii_prueba")
    declara.cierra(fila, "se_hizo")
    return f"Apuntado: es la n.º {f['folio']}."


def dudas() -> list[dict]:
    """Lo que espera a que la persona lo aclare, para su tarjeta en «SII»."""
    out = []
    for f in almacen.lista(60, solo_abiertas=True, de=SITIOS):
        if f.op.estado == "incierta" and f.op.accion in ACCIONES:
            out.append({"id": f.op.id, "que": f.tarjeta.get("que") or "", "titulo": f.tarjeta.get("dibujo") or "", "puntos": f.tarjeta.get("puntos") or [], "cuando": en_palabras.fecha(f.op.creada), "anula": f.op.accion == ANULA,
                        "practica": sitios.de(f.op.destino).id == "sii_prueba", "parecidas": [{"folio": p["folio"], "fecha": p["fecha"], "bruto": h.en_pesos(p["bruto"])} for p in _vistas(f.op).get("parecidas") or []]})
    return out


def al_dia() -> None:
    """Que el registro diga lo mismo que el historial: LIV pudo cerrarse, o el disco fallar, entre una cosa y la otra. No manda nada."""
    # El registro, antes que el historial: una boleta se anota primero alli. Al reves, una que empieza justo ahora pareceria no haber salido.
    todo = boletas._todo()
    filas = {f.op.id: f for f in almacen.lista(1000, de=SITIOS) if f.op.accion in ACCIONES}
    for b in todo["borradores"]:
        cual = b.get("en_curso")
        if not cual:
            continue
        o = filas[cual].op if cual in filas else None
        if o is None or o.estado in ("fallida", "cancelada", "esperando") or o.estado in ("resuelta_por_ti", "declarada") and o.declarado == "no_se_hizo":
            boletas.no_salio(b["id"], cual, "no llegó a mandarse" if o is None or o.estado != "resuelta_por_ti" else "lo dice la persona")
        elif o.estado in ("completada", "parcial") and (oficial := _vistas(o).get("oficial")):
            boletas.nace(b["id"], cual, oficial, sitios.de(o.destino).id == "sii_prueba")
        elif o.estado in ("resuelta_por_ti", "declarada"):
            boletas.dicha(b["id"], cual)
    estados = {b["id"]: b["estado"] for b in todo["boletas"]}
    for f in filas.values():
        if f.op.accion == ANULA and f.op.estado in ("completada", "resuelta_por_ti") and estados.get(f.tarjeta.get("boleta")) == VIGENTE:
            visto = _vistas(f.op).get("estado") if f.op.estado == "completada" else ANULADA if f.op.declarado == "se_hizo" else ""
            if visto in (ANULADA, PENDIENTE):
                boletas.pon_estado(f.tarjeta["boleta"], f.op.id, visto)
