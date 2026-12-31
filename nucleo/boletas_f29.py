"""El mes visto para el F29: que boletas entran, cuanto suma el pago provisional de honorarios (codigo 152) y que falta por saber.

LIV no presenta ni paga: no hay ningun canal comprobado para hacerlo por ella. Prepara el expediente, y la persona presenta y paga en el SII y
luego apunta aqui su folio y su comprobante. Que este presentado, que lo hayan aceptado y que este pagado son tres cosas distintas.
Esto son solo sus honorarios. El F29 puede llevar mas (IVA, retenciones a otros, otros pagos provisionales): siempre se dice.
"""
from __future__ import annotations

import datetime as dt
import uuid

from . import boletas, boletas_cobros as cobros, honorarios as h
from .boletas_informe import ANULADA, PENDIENTE
from .errores import Fallo

PRESENTADA, ACEPTADA, OBSERVADA = "presentada", "aceptada", "observada"
COMO = {PRESENTADA: "Presentada", ACEPTADA: "Aceptada por el SII", OBSERVADA: "Con observaciones del SII"}
NO_CUBRE = ("Solo cubre tus boletas de honorarios. Si ese mes tienes IVA, retenciones a otras personas, otros pagos provisionales, un convenio o un préstamo solidario, "
            "eso va aparte en el mismo formulario. Revísalo con tu contador.")


def _dia(iso: str) -> str:
    return dt.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y") if iso else ""


def mes(todo: dict, p: str, inciertas: int = 0) -> dict:
    """Las cuentas de un mes. No guarda nada."""
    m = todo["meses"].get(p) or {"informes": [], "presentaciones": [], "pagos": []}
    suyas = sorted((b for b in boletas.de_verdad(todo) if h.periodo(b["fecha"]) == p), key=lambda b: b["folio"])
    valen = [b for b in suyas if b["estado"] != ANULADA]      # con la anulacion por confirmar se sigue declarando
    mias, de_otros = [b for b in valen if b["modalidad"] == h.EMISOR], [b for b in valen if b["modalidad"] == h.RECEPTOR]
    ppm, oficial = sum(b["ret_emisor"] for b in mias), all(b["oficial"] and not b.get("calculada") for b in valen)
    faltan, avisos = [], []
    # ── Lo que impide dar el mes por completo ──
    acaba = dt.date.fromisoformat(h.siguiente(p) + "-01")
    enteros = [i for i in m["informes"] if i["dia"] >= acaba.isoformat()]
    if boletas.hoy() < acaba:
        faltan.append(f"El mes aún no ha acabado: puede haber más boletas hasta el {(acaba - dt.timedelta(days=1)).strftime('%d/%m/%Y')}.")
    if not enteros:
        faltan.append("No me has dado el informe del SII de este mes" + (", descargado después de que acabara." if m["informes"] else ".") + " Sin él puede faltar alguna boleta.")
    elif enteros[-1]["malas"]:
        faltan.append(f"El informe traía {enteros[-1]['malas']} {'fila' if enteros[-1]['malas'] == 1 else 'filas'} que no entendí.")
    if a_mano := [b["folio"] for b in valen if not b["oficial"]]:
        faltan.append("Apuntadas a mano, sin confirmar por el SII: n.º " + ", ".join(map(str, a_mano)) + ".")
    if enteros and (sin := [b["folio"] for b in suyas if b["folio"] not in enteros[-1]["boletas"]]):
        faltan.append("No salen en el informe del SII: n.º " + ", ".join(map(str, sin)) + ".")
    if sin_quien := [b["folio"] for b in valen if not b["modalidad"]]:
        faltan.append("No consta quién paga el impuesto: n.º " + ", ".join(map(str, sin_quien)) + ".")
    if por := [x for x in todo["borradores"] if x["estado"] == boletas.PREPARADA and h.periodo(x["fecha"]) == p]:
        faltan.append(f"{len(por)} {'boleta preparada' if len(por) == 1 else 'boletas preparadas'} de este mes sin emitir, o sin decir cuál es.")
    if inciertas:
        faltan.append("Hay una boleta que no se sabe si salió.")
    if todo["raros"]:
        faltan.append(f"Hay {len(todo['raros'])} datos de tus boletas que no entiendo. Los conservo, pero no cuentan.")
    # ── Lo que conviene mirar ──
    if pend := [b["folio"] for b in valen if b["estado"] == PENDIENTE]:
        avisos.append("Con la anulación sin confirmar, y por eso aún cuentan: n.º " + ", ".join(map(str, pend)) + ".")
    calculado = 0
    for b in mias:
        try:
            calculado += h.impuesto(b["bruto"], h.tasa(b["fecha"]))
            if resto := h.difiere(b["bruto"], b["ret_emisor"], b["fecha"]):
                avisos.append(f"La n.º {b['folio']}: el SII dice {h.en_pesos(b['ret_emisor'])} y mi cuenta da {h.en_pesos(b['ret_emisor'] - resto)}. Uso lo del SII.")
        except Fallo as fallo:
            avisos.append(f"La n.º {b['folio']}: {fallo}")
    if otra := [b["folio"] for b in mias if any(h.periodo(c["fecha"]) != p for c in cobros.vivos(b))]:
        avisos.append("Cobradas en otro mes: n.º " + ", ".join(map(str, otra)) + ". El SII pide que la fecha de la boleta sea la del cobro; aquí cuentan por la fecha de la boleta.")
    suma = {"boletas": len(valen), "anuladas": len(suyas) - len(valen), "bruto": sum(b["bruto"] for b in valen), "retenido": sum(b["ret_receptor"] for b in de_otros), "base": sum(b["bruto"] for b in mias), "ppm": ppm,
            "calculado": calculado, "cobrado": sum(cobros.cuenta(b)["ha"] for b in valen), "mias": len(mias), "de_otros": len(de_otros)}
    # ── Presentado y pagado: lo que ha dicho la persona ──
    ultima = m["presentaciones"][-1] if m["presentaciones"] else None
    pagado = sum(x["monto"] for x in m["pagos"] if not x.get("quitado"))
    if ultima and ultima["ppm"] != ppm:
        avisos.append(f"Presentaste {h.en_pesos(ultima['ppm'])} en el código 152 y ahora las boletas suman {h.en_pesos(ppm)}: puede que toque rectificar.")
    if ultima and pagado and pagado < ultima["total"]:
        avisos.append(f"Declaraste {h.en_pesos(ultima['total'])} y constan pagados {h.en_pesos(pagado)}.")
    if pagado and not ultima:
        avisos.append("Consta un pago, pero no la presentación.")
    return {"mes": p, "nombre": h.en_mes(p), "suma": suma, "completo": not faltan, "faltan": faltan, "avisos": avisos, "origen": "Oficial, del SII" if oficial and enteros and not faltan else "Provisional", "oficial": oficial,
            "plazo": h.plazo(p, ppm > 0), "folios": [b["folio"] for b in valen], "presentada": ultima, "presentaciones": m["presentaciones"], "pagos": [x for x in m["pagos"] if not x.get("quitado")], "pagado": pagado,
            "informes": [{"nombre": i["doc"]["nombre"], "archivo": i["doc"]["archivo"], "cuando": i["dia"], "boletas": len(i["boletas"])} for i in m["informes"]], "nada": not mias}


def como_va(v: dict) -> str:
    if v["presentada"]:
        dice = COMO[v["presentada"]["estado"]]
        if v["presentada"]["total"]:
            dice += " y pagada" if v["pagado"] >= v["presentada"]["total"] else ", sin constar el pago"
        return dice
    return "Boletas completas" if v["completo"] else "Faltan cosas"


# ───── Lo que apunta la persona ─────

def presenta(p, dato: dict) -> None:
    """Ya lo ha presentado ella en el SII. LIV no lo comprueba: lo dice asi."""
    p = h.valida_periodo(p)
    folio = "".join(c for c in str(dato.get("folio") or "") if c.isdigit())
    if not 4 <= len(folio) <= 15:
        raise Fallo("Escribe el folio que te dio el SII al presentarlo. Sin folio no lo doy por presentado.", "F29_FOLIO", 400)
    dia = h.fecha(dato.get("fecha") or boletas.hoy(), "fecha en que lo presentaste")
    if dia > boletas.hoy().isoformat() or dia < h.siguiente(p) + "-01":
        raise Fallo(f"El F29 de {h.en_mes(p)} se presenta al mes siguiente: mira la fecha.", "BOLETA_FECHA", 400)

    def trabajo(todo):
        v, m = mes(todo, p), boletas.mes(todo, p)
        if any(x["folio"] == folio for x in m["presentaciones"]):
            raise Fallo("Esa presentación ya está apuntada.", "F29_REPETIDO", 409)
        ppm = h.pesos(dato["ppm"], "monto del código 152") if dato.get("ppm") not in (None, "") else v["suma"]["ppm"]
        total = h.pesos(dato["total"], "total a pagar") if dato.get("total") not in (None, "") else ppm
        if total < ppm:
            raise Fallo("El total no puede ser menor que lo del código 152.", "BOLETA_MONTO", 400)
        m["presentaciones"].append({"id": "f_" + uuid.uuid4().hex[:12], "folio": folio, "fecha": dia, "ppm": ppm, "total": total, "estado": PRESENTADA, "nota": "", "boletas": v["folios"], "cuando": boletas._ahora(), "de": "la persona"})
        m.setdefault("historia", []).append({"cuando": boletas._ahora(), "que": ("Rectificatoria presentada" if len(m["presentaciones"]) > 1 else "Presentada") + f" por la persona, folio {folio}"})
    boletas.cambia(trabajo)


def contesta(p, cual, estado, nota="") -> None:
    """Lo que ha dicho el SII de esa declaracion, segun la persona."""
    if estado not in COMO:
        raise Fallo("Di si el SII la aceptó o la observó.", "F29_ESTADO", 400)

    def trabajo(todo):
        m = boletas.mes(todo, h.valida_periodo(p))
        x = next((x for x in m["presentaciones"] if x["id"] == str(cual or "")), None)
        if x is None:
            raise Fallo("Esa presentación ya no la tengo.", "BOLETA_NADA", 404)
        x.update(estado=estado, nota=" ".join(str(nota or "").split())[:300])
        m.setdefault("historia", []).append({"cuando": boletas._ahora(), "que": COMO[estado] + f", folio {x['folio']}"})
    boletas.cambia(trabajo)


def paga(p, dato: dict, doc: dict | None = None) -> None:
    """Ya lo ha pagado ella. LIV no mueve dinero."""
    p, monto = h.valida_periodo(p), h.pesos(dato.get("monto") if dato.get("monto") is not None else "", "monto pagado")
    dia = h.fecha(dato.get("fecha") or boletas.hoy(), "fecha del pago")
    if not monto or dia > boletas.hoy().isoformat():
        raise Fallo("Di cuánto pagaste y qué día.", "BOLETA_MONTO", 400)

    def trabajo(todo):
        m = boletas.mes(todo, p)
        if any(x["fecha"] == dia and x["monto"] == monto and not x.get("quitado") for x in m["pagos"]):
            raise Fallo("Ese pago ya está apuntado.", "F29_REPETIDO", 409)
        m["pagos"].append({"id": "g_" + uuid.uuid4().hex[:12], "fecha": dia, "monto": monto, "doc": doc, "cuando": boletas._ahora()})
        m.setdefault("historia", []).append({"cuando": boletas._ahora(), "que": f"Pagado {h.en_pesos(monto)}, según la persona" + (", con comprobante" if doc else ", sin comprobante")})
    boletas.cambia(trabajo)


def quita_pago(p, cual) -> None:
    def trabajo(todo):
        m = boletas.mes(todo, h.valida_periodo(p))
        x = next((x for x in m["pagos"] if x["id"] == str(cual or "") and not x.get("quitado")), None)
        if x is None:
            raise Fallo("Ese pago ya no está.", "BOLETA_NADA", 404)
        x["quitado"] = True
        m.setdefault("historia", []).append({"cuando": boletas._ahora(), "que": f"Quitado el pago de {h.en_pesos(x['monto'])}"})
    boletas.cambia(trabajo)


# ───── El expediente ─────

def _aparte(b: dict) -> str:
    dice = [*([boletas.ESTADOS[b["estado"]].lower()] if b["estado"] != boletas.VIGENTE else []), *(["sin confirmar por el SII"] if not b["oficial"] else [])]
    return f" ({', '.join(dice)})" if dice else ""


def texto(todo: dict, p: str, inciertas: int = 0) -> str:
    """El mes en un papel, para presentarlo a mano o darselo al contador."""
    v = mes(todo, p, inciertas)
    s, plazo = v["suma"], v["plazo"]
    suyas = sorted((b for b in boletas.de_verdad(todo) if h.periodo(b["fecha"]) == p), key=lambda b: b["folio"])
    lineas = [f"**Este papel no es una declaración.** Está hecho con lo que LIV sabe el {boletas.hoy().strftime('%d/%m/%Y')}. Lo presentas tú en el SII.", "",
              "# Para el F29", "| Dato | Monto | De dónde sale |", "|---|---|---|",
              f"| Código {h.CODIGO_PPM}: pago provisional de honorarios | {h.en_pesos(s['ppm'])} | {'Boletas confirmadas por el SII' if v['oficial'] else 'En parte, calculado o apuntado a mano'} |",
              f"| Base: bruto de las boletas en que pagas tú | {h.en_pesos(s['base'])} | {s['mias']} {'boleta' if s['mias'] == 1 else 'boletas'} |",
              f"| Mi propia cuenta, para comparar | {h.en_pesos(s['calculado'])} | Tasa del año, {h.REDONDEO} |",
              f"| Retenido por quienes te pagan (no se declara aquí) | {h.en_pesos(s['retenido'])} | {s['de_otros']} {'boleta' if s['de_otros'] == 1 else 'boletas'} |", "",
              f"Plazo por internet: **{_dia(plazo['dia'])}**. {plazo['nota']}", ""]
    lineas += ["# Qué falta", *(["Nada de lo que LIV puede comprobar."] if v["completo"] else ["- " + x for x in v["faltan"]]), ""]
    if v["avisos"]:
        lineas += ["# Para mirar", *("- " + x for x in v["avisos"]), ""]
    lineas += ["# Boletas del mes"]
    if suyas:
        lineas += ["| N.º | Día | Quien paga | Bruto | Retenido | Código 152 | Cobrado |", "|---|---|---|---|---|---|---|"]
        lineas += [f"| {b['folio']} | {_dia(b['fecha'])[:5]} | {b['nombre'].replace('|', '/')}{_aparte(b)} | {h.en_pesos(b['bruto'])} | {h.en_pesos(b['ret_receptor'])} | {h.en_pesos(b['ret_emisor'])} | {h.en_pesos(cobros.cuenta(b)['ha'])} |" for b in suyas]
    else:
        lineas.append("Ninguna.")
    lineas += ["", "# Presentación y pago", *([f"- {COMO[x['estado']]}, folio {x['folio']}, el {_dia(x['fecha'])}: total {h.en_pesos(x['total'])}, según lo apuntaste." for x in v["presentaciones"]] or ["- Sin presentar, que conste aquí."]),
               *(f"- Pagado {h.en_pesos(x['monto'])} el {_dia(x['fecha'])}, según lo apuntaste." + (f" Comprobante: {x['doc']['nombre']}." if x.get("doc") else " Sin comprobante.") for x in v["pagos"]), "",
               "# Qué no cubre", NO_CUBRE, "", f"Reglas del SII miradas el {h.VERSION}: {h.FUENTES['tasas']} y {h.FUENTES['periodo']}"]
    return "\n".join(lineas)
