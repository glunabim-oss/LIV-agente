"""Lo que de verdad ha entrado por cada boleta. Emitirla no es cobrarla, y que un estado de pago conste pagado tampoco: lo dice la persona.

Un cobro es un dia y un monto. Si LIV ya tiene ese pago registrado con su comprobante (`pagado`), el cobro lo SEÑALA y no lo copia: el monto y
la fecha se leen de alli, y un mismo pago no se reparte por mas de lo que vale. Asi no hay dos sitios donde corregir el mismo dinero.
Un cobro quitado no se borra: queda tachado, con su historia.
"""
from __future__ import annotations

import datetime as dt
import uuid

from . import boletas, coteja, cuenta_obra, honorarios as h, pagado, proyectos, vinculos
from .boletas_informe import ANULADA
from .errores import Fallo

SIN, PARTE, ENTERA, DE_MAS = "sin_cobrar", "en_parte", "cobrada", "de_mas"
SE_DICE = {SIN: "Sin cobrar", PARTE: "Cobrada en parte", ENTERA: "Cobrada", DE_MAS: "Cobrado de más"}
RESTO = 1                                         # pesos que no hacen una diferencia


def _pagos() -> dict[str, dict]:
    """Los pagos que LIV tiene registrados y constan: {uid: {monto, fecha, obra, dice}}."""
    todo, lista, out = vinculos._todo(), proyectos._todo()["proyectos"], {}
    for r in pagado._todo()["pagos"]:
        n = coteja._monto(r["dice"]["importe"])
        if r["quedo"] not in (pagado.BIEN, pagado.PARTE) or n is None or n != int(n) or n <= 0 or r["dice"]["moneda"].upper() not in ("", "$", "CLP", "PESOS"):
            continue
        p = vinculos._de_marca(todo, r["obra"], lista) if r["obra"] not in ("", "-") else None
        try:
            dia = h.fecha(r["dice"]["fecha"])
        except Fallo:
            dia = dt.date.fromtimestamp(r["cuando"]).isoformat()
        out[r["uid"]] = {"monto": int(n), "fecha": dia, "obra": r["obra"] if p else "", "dice": (p["nombre"] if p else r["quien"] or r["dice"]["quien_paga"] or "Pago registrado")}
    return out


def vivos(b: dict) -> list[dict]:
    return [c for c in b["cobros"] if not c.get("quitado")]


def _usado(todo: dict, ref: str) -> int:
    return sum(c["monto"] for b in boletas.de_verdad(todo) for c in vivos(b) if c.get("ref") == ref)


def cuenta(b: dict, pagos: dict | None = None) -> dict:
    """Cuanto tenia que entrar, cuanto ha entrado y que falta. Una anulada no espera nada."""
    toca = 0 if b["estado"] == ANULADA else b["liquido"]
    ha = sum(c["monto"] for c in vivos(b))
    falta = toca - ha
    como = SIN if not ha and toca else ENTERA if abs(falta) <= RESTO else PARTE if falta > 0 else DE_MAS
    ojo = []
    if b["estado"] == ANULADA and ha:
        ojo.append(f"Está anulada y consta cobrado {h.en_pesos(ha)}: habrá que emitir otra o devolverlo.")
    elif como == DE_MAS:
        ojo.append(f"Ha entrado {h.en_pesos(-falta)} más de lo que tocaba.")
        if ha == b["bruto"] and b["modalidad"] == h.RECEPTOR:
            ojo[-1] = "Te pagaron el bruto entero, sin descontar la retención: pregunta si la van a declarar ellos."
    elif como == PARTE and b["modalidad"] == h.EMISOR and abs(ha - (b["bruto"] - b["ret_emisor"])) <= RESTO:
        ojo.append("Falta justo el impuesto: parece que te lo retuvieron, y la boleta dice que lo pagas tú. Aclararlo antes del F29 evita pagarlo dos veces.")
    if pagos is not None and any(c.get("ref") and c["ref"] not in pagos for c in vivos(b)):
        ojo.append("Uno de sus cobros señala un pago registrado que ya no está o no consta.")
    return {"toca": toca, "ha": ha, "falta": falta if como != SIN else toca, "como": como, "dice": SE_DICE[como] if toca or ha else "No espera cobro", "ojo": ojo}


def apunta(cual, dato: dict) -> None:
    """Ha entrado dinero. Con `ref`, es uno de los pagos registrados y su fecha sale de alli."""
    ref, pagos = str(dato.get("ref") or ""), _pagos()

    def trabajo(todo):
        b = boletas.una(todo, cual)
        if b.get("prueba"):
            raise Fallo("Es una boleta de práctica: no se cobra.", "BOLETA_PRUEBA", 409)
        if b["estado"] == ANULADA:
            raise Fallo("Esa boleta está anulada.", "BOLETA_YA_ANULADA", 409)
        dia, tope = dato.get("fecha"), None
        if ref:
            if ref not in pagos:
                raise Fallo("Ese pago ya no lo tengo registrado.", "PAGADO_NADA", 404)
            dia, tope = pagos[ref]["fecha"], pagos[ref]["monto"] - _usado(todo, ref)
            if tope <= 0:
                raise Fallo("Ese pago ya está repartido entero entre otras boletas.", "COBRO_REPARTIDO", 409)
        falta = max(0, cuenta(b)["falta"])
        monto = h.pesos(dato["monto"], "monto cobrado") if dato.get("monto") not in (None, "") else min(tope, falta or tope) if tope else falta
        if not monto:
            raise Fallo("Di cuánto ha entrado.", "BOLETA_MONTO", 400)
        if tope is not None and monto > tope:
            raise Fallo(f"De ese pago solo quedan {h.en_pesos(tope)} sin repartir.", "COBRO_REPARTIDO", 409)
        dia = h.fecha(dia or boletas.hoy(), "fecha del cobro")
        if dia > boletas.hoy().isoformat():
            raise Fallo("Esa fecha aún no ha llegado.", "BOLETA_FECHA", 400)
        if not ref and any(c["fecha"] == dia and c["monto"] == monto and not c.get("ref") for c in vivos(b)) and not dato.get("otro"):
            raise Fallo("Ya hay un cobro igual, de ese mismo día. Si de verdad son dos, vuelve a pulsar.", "COBRO_REPETIDO", 409)
        b["cobros"].append({"id": "c_" + uuid.uuid4().hex[:12], "fecha": dia, "monto": monto, **({"ref": ref} if ref else {})})
        boletas.anota(b, f"Cobrado {h.en_pesos(monto)} el {dt.date.fromisoformat(dia).strftime('%d/%m/%Y')}" + (", de un pago registrado" if ref else ""))
    boletas.cambia(trabajo)


def quita(cual, cobro) -> None:
    def trabajo(todo):
        b = boletas.una(todo, cual)
        c = next((c for c in vivos(b) if c["id"] == str(cobro or "")), None)
        if c is None:
            raise Fallo("Ese cobro ya no está.", "BOLETA_NADA", 404)
        c["quitado"] = True
        boletas.anota(b, f"Quitado el cobro de {h.en_pesos(c['monto'])}")
    boletas.cambia(trabajo)


def posibles(todo: dict, b: dict, pagos: dict) -> list[dict]:
    """Los pagos registrados que podrian ser de esta: del mismo proyecto, o por lo que falta. Se ofrecen, no se enlazan solos."""
    falta, out = cuenta(b)["falta"], []
    if b["estado"] == ANULADA or falta <= RESTO:
        return []
    for uid, p in pagos.items():
        queda = p["monto"] - _usado(todo, uid)
        suyo, justo = bool(b["obra"]) and p["obra"] == b["obra"], abs(queda - falta) <= RESTO
        if queda > 0 and (suyo or justo) and not any(c.get("ref") == uid for c in vivos(b)):
            out.append({"ref": uid, "monto": h.en_pesos(queda), "fecha": p["fecha"], "dice": p["dice"], "porque": "mismo proyecto y mismo monto" if suyo and justo else "mismo proyecto" if suyo else "mismo monto"})
    return sorted(out, key=lambda x: (-len(x["porque"]), x["fecha"]))[:5]


def su_estado_de_pago(b: dict) -> str:
    """Si salio de un estado de pago, si alli consta lo mismo. No se cambia aqui: cada uno en su sitio."""
    suyo = b.get("pago") or {}
    c = cuenta_obra._todas().get(str(suyo.get("cuenta") or "")) if suyo else None
    p = next((p for p in c["pagos"] if p["id"] == suyo.get("id")), None) if c else None
    if p is None:
        return ""
    cobrada = cuenta(b)["como"] in (ENTERA, DE_MAS)
    if cobrada != bool(p["cobrado"]):
        return f"El estado de pago n.º {p['n']} del proyecto {'consta pagado y esta boleta no' if p['cobrado'] else 'sigue sin marcarse como pagado'}: míralo en su ficha."
    return ""


def por_facturar(todo: dict) -> list[dict]:
    """Los estados de pago hechos con LIV que no tienen boleta ni preparada: de cada uno sale una con sus datos."""
    con = {(x["pago"]["cuenta"], x["pago"]["id"]) for x in [*boletas.de_verdad(todo), *(p for p in todo["borradores"] if p["estado"] != boletas.DESCARTADA)] if x.get("pago")}
    todas, out = cuenta_obra._todas(), []
    for o in vinculos.obras() if todas else []:
        clave, c = cuenta_obra._suya(o, todas)
        if c is None or c["moneda"] != "$" or not o["p"]:
            continue
        for p in c["pagos"]:
            if p["t"] and p["fecha"] and (clave, p["id"]) not in con and p["monto"] == int(p["monto"]) and p["monto"] > 0:
                out.append({"cuenta": clave, "id": p["id"], "proyecto": o["p"]["nombre"], "cliente": o["p"].get("cliente") or "", "n": p["n"], "concepto": p["concepto"], "monto": int(p["monto"]), "fecha": p["fecha"], "pagado": bool(p["cobrado"])})
    return sorted(out, key=lambda x: x["fecha"], reverse=True)[:12]
