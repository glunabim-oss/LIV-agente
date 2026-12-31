"""Las boletas para la ventana y para el agente: lo que se ensena, y cada boton.

La persona aprueba lo que tiene delante: «Revisar» prepara una hoja y la guarda aqui con su huella, y el clic la gasta. Con la misma huella no
salen dos, y si la boleta cambio entre medias no sale ninguna. Al agente no se le da ningun RUT, y no hace cuentas: se le dan hechas.
"""
from __future__ import annotations

import datetime as dt
import threading
from collections import OrderedDict
from pathlib import Path

from . import archivos, boletas, boletas_cobros as cobros, boletas_f29 as f29, boletas_libro as libro, ejecuta_boleta as ejecuta, en_palabras, honorarios as h, pc, proyectos, redacta, sii_conector as sii, sii_simulado
from .boletas_informe import ANULADA, VIGENTE
from .errores import Fallo
from .propuesta import Propuesta, huella

SII_EMITE = "https://www.sii.cl/servicios_online/1040-1287.html"        # la entrada del SII a sus servicios de boletas de honorarios
_HOJAS: OrderedDict[str, Propuesta] = OrderedDict()                     # las que la persona tiene delante, sin usar
_CERROJO = threading.Lock()
HOJAS = 12
_HECHO: dict[str, str] = {}                                             # lo ultimo que se ha escrito aqui, para poder abrirlo


def _una(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _dia(iso: str) -> str:
    return dt.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y") if iso else ""


# ───── Lo que se ensena ─────

def _renglon(todo: dict, b: dict, pagos: dict) -> dict:
    c = cobros.cuenta(b, pagos)
    fuente = "Práctica" if b.get("prueba") else "Confirmada por el SII" if b["oficial"] else "Apuntada a mano" if b["origen"] == boletas.MANO else "Emitida desde LIV"
    try:
        t = h.en_tasa(h.tasa(b["fecha"]))
    except Fallo:
        t = ""
    return {"id": b["id"], "folio": b["folio"], "fecha": _dia(b["fecha"]), "emitida": _dia(b["emitida"]), "nombre": b["nombre"], "rut": h.en_rut(b["rut"]), "glosa": b["glosa"], "bruto": h.en_pesos(b["bruto"]),
            "ret_receptor": h.en_pesos(b["ret_receptor"]), "ppm": h.en_pesos(b["ret_emisor"]), "liquido": h.en_pesos(b["liquido"]), "tasa": t, "modalidad": b["modalidad"],
            "quien": h.QUIEN.get(b["modalidad"], "No consta quién paga el impuesto"), "estado": b["estado"], "estado_dice": boletas.ESTADOS[b["estado"]], "prueba": bool(b.get("prueba")), "fuente": fuente,
            "oficial": b["oficial"], "proyecto": boletas.obra_de(b["obra"]), "como": c["como"], "cobro": c["dice"], "ha": h.en_pesos(c["ha"]), "falta": h.en_pesos(c["falta"]) if c["falta"] > cobros.RESTO else "",
            "ojo": [*b["ojo"], *c["ojo"], *([x] if (x := cobros.su_estado_de_pago(b)) else [])],
            "cobros": [{"id": x["id"], "fecha": _dia(x["fecha"]), "monto": h.en_pesos(x["monto"]), "de": pagos[x["ref"]]["dice"] if x.get("ref") in pagos else ""} for x in cobros.vivos(b)],
            "posibles": [] if b.get("prueba") else [{**p, "fecha": _dia(p["fecha"])} for p in cobros.posibles(todo, b, pagos)],
            "docs": [{"archivo": d["archivo"], "nombre": d["nombre"]} for d in b["docs"]], "historia": [{"cuando": en_palabras.fecha(x["cuando"]), "que": x["que"]} for x in reversed(b["historia"][-30:])],
            "anulable": b["estado"] == VIGENTE and not ejecuta.CONECTORES["sii_prueba" if b.get("prueba") else "sii"].falta() and h.anulable(b["fecha"], boletas.hoy()) != "tramite"}


def _preparada(todo: dict, b: dict, candidatas: dict) -> dict:
    return {"id": b["id"], "version": b["version"], "nombre": b["receptor"]["nombre"], "rut": h.en_rut(b["receptor"]["rut"]), "glosa": b["glosa"], "bruto": h.en_pesos(b["bruto"]), "fecha": _dia(b["fecha"]), "iso": b["fecha"],
            "modalidad": b["modalidad"], "proyecto": boletas.obra_de(b["obra"]), "renglones": ejecuta.renglones(todo, b), "ojo": ejecuta.ojos(todo, b), "en_curso": bool(b.get("en_curso")), "dicha": bool(b.get("dicha")),
            "practicada": bool(b.get("practicada")), "direccion": b["receptor"]["direccion"], "comuna": b["receptor"]["comuna"], "region": b["receptor"]["region"],
            "son": [{"id": x["id"], "folio": x["folio"], "fecha": _dia(x["fecha"])} for x in candidatas.get(b["id"], [])]}


def _meses(todo: dict, dudas: int) -> list[dict]:
    hoy = h.periodo(boletas.hoy().isoformat())
    son = {hoy, *(h.periodo(b["fecha"]) for b in boletas.de_verdad(todo)), *todo["meses"]}
    antes = f"{int(hoy[:4]) - 1}-12" if hoy.endswith("-01") else f"{hoy[:4]}-{int(hoy[5:]) - 1:02d}"
    out = []
    for p in sorted(son | {antes}, reverse=True)[:18]:
        v = f29.mes(todo, p, dudas)
        out.append({"mes": p, "nombre": v["nombre"], "boletas": v["suma"]["boletas"], "ppm": h.en_pesos(v["suma"]["ppm"]), "como": f29.como_va(v), "bien": bool(v["presentada"]) or v["completo"], "presentada": bool(v["presentada"])})
    return out


def _del_mes(todo: dict, p: str, dudas: int) -> dict:
    v = f29.mes(todo, p, dudas)
    s, ultima = v["suma"], v["presentada"]
    return {"mes": p, "nombre": v["nombre"], "como": f29.como_va(v), "completo": v["completo"], "faltan": v["faltan"], "avisos": v["avisos"], "origen": v["origen"], "nada": v["nada"],
            "cifras": [["Bruto de tus boletas", h.en_pesos(s["bruto"]), _una(s["boletas"], "vigente", "vigentes") + (", " + _una(s["anuladas"], "anulada", "anuladas") if s["anuladas"] else "")], ["Te retuvieron", h.en_pesos(s["retenido"]), "Lo entrega quien te paga"],
                       ["Cobrado", h.en_pesos(s["cobrado"]), "Lo que has apuntado"], ["Pagas tú en el F29", h.en_pesos(s["ppm"]), f"Código {h.CODIGO_PPM}, sobre {h.en_pesos(s['base'])}"]],
            "ppm": s["ppm"], "plazo": _dia(v["plazo"]["dia"]), "plazo_nota": v["plazo"]["nota"], "informes": [{**i, "cuando": _dia(i["cuando"])} for i in v["informes"]],
            "presentaciones": [{"id": x["id"], "folio": x["folio"], "fecha": _dia(x["fecha"]), "ppm": h.en_pesos(x["ppm"]), "total": h.en_pesos(x["total"]), "estado": x["estado"], "dice": f29.COMO[x["estado"]], "nota": x["nota"]} for x in v["presentaciones"]],
            "pagos": [{"id": x["id"], "fecha": _dia(x["fecha"]), "monto": h.en_pesos(x["monto"]), "doc": x["doc"]["archivo"] if x.get("doc") else ""} for x in v["pagos"]], "debe": h.en_pesos(ultima["total"] - v["pagado"]) if ultima and ultima["total"] > v["pagado"] else ""}


def _conector(todo: dict) -> dict:
    c = ejecuta.conector(todo)
    suyo = (todo["ajustes"].get("conectores") or {}).get(c.id) or {}
    mal = suyo.get("fallo") or {}
    return {"id": c.id, "nombre": c.nombre, "real": c.real, "emite": c.sabe.emite and not c.falta(), "falta": c.falta(), "consultado": en_palabras.fecha(suyo["consultado"]) if suyo.get("consultado") else "",
            "fallo": f"{en_palabras.fecha(mal['cuando'])}: {sii.NO_LLEGO.get(mal.get('codigo')) or sii.DUDA.get(mal.get('codigo')) or 'no contestó bien'}" if mal else "", "consumo": suyo.get("consumo") or {},
            "fallos": sii_simulado.FALLOS if not c.real else {}, "f29": c.sabe.f29_presenta}


def _pesos(x: dict, claves=libro.CIFRAS) -> dict:
    return {**x, **{k: h.en_pesos(x[k]) for k in claves}}


def _contable(todo: dict, anio, filtro, dudas: int) -> dict:
    """El año, el libro, lo que falta por cobrar, los clientes y que toca: con las cuentas hechas y ya escritas."""
    anio = libro.valida_anio(anio) if anio else boletas.hoy().year
    f = {k: str(filtro.get(k) or "")[:140] for k in ("mes", "quien", "como")} if isinstance(filtro, dict) else {"mes": "", "quien": "", "como": ""}
    a, debe, quienes, son = libro.anual(todo, anio, dudas), libro.por_cobrar(todo), libro.clientes(todo, anio), libro.libro(todo, anio, f)
    s, ultimo = a["suma"], boletas.hoy().month if anio == boletas.hoy().year else 12 if anio < boletas.hoy().year else 0
    escribe = lambda x: {**_pesos(x), "fecha": _dia(x["fecha"]), "rut": h.en_rut(x["rut"])}        # noqa: E731
    return {"anio": anio, "anios": sorted({anio, *libro.anios(todo)}, reverse=True), "filtro": f, "suma": _pesos(s), "sin_quien": a["sin_quien"],
            "cifras": [["Facturado", h.en_pesos(s["bruto"]), _una(s["boletas"], "boleta", "boletas") + (", " + _una(s["anuladas"], "anulada", "anuladas") if s["anuladas"] else "")],
                       ["Te retuvieron", h.en_pesos(s["retenido"]), "Lo entrega quien te paga"], [f"Código {h.CODIGO_PPM}", h.en_pesos(s["ppm"]), "Lo pagas tú en cada F29"],
                       ["Cobrado", h.en_pesos(s["cobrado"]), "Lo que has apuntado"], ["Por cobrar", h.en_pesos(s["saldo"]), f"De las boletas de {anio}"]],
            "meses": [{**_pesos(m), "nombre": m["nombre"].capitalize(), "vacio": not (m["boletas"] or m["anuladas"]), "futuro": n > ultimo} for n, m in enumerate(a["meses"], 1)],
            "filas": [escribe(x) for x in son], "total": _pesos(libro.suma(son)), "de_mas": libro.suma(son)["de_mas"] > 0,
            "elige": {"meses": [[m["mes"][5:], m["nombre"].capitalize()] for m in a["meses"] if m["boletas"] or m["anuladas"]], "quienes": [[c["quien"], c["nombre"]] for c in sorted(quienes, key=lambda c: c["nombre"].lower())],
                      "como": list(map(list, libro.COBRO.items()))},
            "cobrar": {"tramos": [[t, h.en_pesos(n), n > 0] for (_, t), n in zip(libro.TRAMOS, debe["tramos"])], "total": h.en_pesos(debe["total"]), "boletas": debe["boletas"],
                       "clientes": [{"nombre": c["nombre"], "rut": h.en_rut(c["rut"]), "total": h.en_pesos(c["total"]), "tramos": [h.en_pesos(n) if n else "" for n in c["tramos"]], "boletas": [escribe(x) for x in c["boletas"]]} for c in debe["clientes"]]},
            "clientes": [{**_pesos(c), "rut": h.en_rut(c["rut"])} for c in quienes], "toca": [{**x, "cuando": _dia(x["cuando"])} for x in libro.toca(todo, dudas)]}


def panel(mes="", anio=None, filtro=None) -> dict:
    ejecuta.al_dia()
    todo = boletas._todo()
    dudas, pagos, candidatas = ejecuta.dudas(), cobros._pagos(), boletas.candidatas(todo)
    reales = sum(not d["practica"] for d in dudas)
    p = h.valida_periodo(mes) if mes else h.periodo(boletas.hoy().isoformat())
    practica = bool(todo["ajustes"].get("practica"))
    suyas = sorted((b for b in todo["boletas"] if h.periodo(b["fecha"]) == p and (practica or not b.get("prueba"))), key=lambda b: (bool(b.get("prueba")), -b["folio"]))
    return {"rut": h.en_rut(todo["ajustes"].get("rut") or ""), "practica": practica, "conector": _conector(todo), "dudas": dudas, "mes": p, "meses": _meses(todo, reales), "del_mes": _del_mes(todo, p, reales),
            "boletas": [_renglon(todo, b, pagos) for b in suyas], "preparadas": [_preparada(todo, b, candidatas) for b in todo["borradores"] if b["estado"] == boletas.PREPARADA],
            "por_facturar": [{**x, "monto": h.en_pesos(x["monto"]), "fecha": _dia(x["fecha"])} for x in cobros.por_facturar(todo)], "raros": len(todo["raros"]), "libro": _contable(todo, anio, filtro, reales), "proyectos": proyectos.nombres(), "causas": sii.CAUSAS,
            "quien": h.QUIEN, "tasa": h.en_tasa(h.TASAS[boletas.hoy().year]) if boletas.hoy().year in h.TASAS else "", "hoy": boletas.hoy().isoformat()}


# ───── Los botones ─────

def revisa(dato: dict) -> dict:
    """La hoja que se aprueba. No sale nada: queda guardada hasta que se pulse o se prepare otra."""
    p = ejecuta.propone({k: dato.get(k) for k in ("boleta", "causa")} | {"que": dato.get("accion")})
    d = p.datos
    clave = huella("emitir_boleta", {"boleta": d["boleta"]}, p)
    with _CERROJO:
        _HOJAS[clave] = p
        while len(_HOJAS) > HOJAS:
            _HOJAS.popitem(last=False)
    return {"huella": clave, "que": d["que"], "renglones": d["renglones"], "ojo": d["ojo"], "cabeza": d["cabeza"], "si": d["si"], "real": d["conector"] == "sii"}


def _aprueba(clave) -> dict:
    with _CERROJO:
        p = _HOJAS.pop(str(clave or ""), None)    # se gasta al cogerla: un doble clic encuentra que ya no esta
    if p is None:
        raise Fallo("Esa hoja ya se usó, o es de antes. Mírala otra vez y vuelve a pulsar.", "BOLETA_HOJA", 409)
    return ejecuta.hace(p)


def _de_estado_de_pago(todo: dict, dato: dict) -> dict:
    """Los datos de un estado de pago, para no volver a escribirlos. Quien paga se busca entre las boletas de antes."""
    x = next((x for x in cobros.por_facturar(todo) if x["cuenta"] == str(dato.get("cuenta")) and x["id"] == str(dato.get("id"))), None)
    if x is None:
        raise Fallo("Ese estado de pago ya tiene boleta, o ya no está.", "BOLETA_NADA", 404)
    sabido = boletas.como_la_ultima(todo, x["cliente"]) if x["cliente"] else {}
    return {"nombre": sabido.get("nombre") or x["cliente"], "rut": h.en_rut(sabido.get("rut") or ""), "modalidad": sabido.get("modalidad") or "", "direccion": sabido.get("direccion") or "", "comuna": sabido.get("comuna") or "",
            "region": sabido.get("region") or "", "bruto": h.en_pesos(x["monto"]), "glosa": f"{x['concepto'] or 'Honorarios'}, {x['proyecto']}"[:boletas.GLOSA], "proyecto": x["proyecto"], "pago": {"cuenta": x["cuenta"], "id": x["id"]}}


def expediente(p, al_tocar=None) -> str:
    """El mes en un Word con la imagen de GELA, en Documentos\\LIV\\Boletas."""
    p = h.valida_periodo(p)
    todo = boletas._todo()
    v = f29.mes(todo, p, sum(not d["practica"] for d in ejecuta.dudas()))
    texto = f29.texto(todo, p, sum(not d["practica"] for d in ejecuta.dudas()))
    datos = redacta.informe(texto, f"Honorarios de {h.en_mes(p)}", f"Antecedentes para el F29: {h.en_pesos(v['suma']['ppm'])} en el código {h.CODIGO_PPM}. {f29.como_va(v)}.", f"F29 / {p}")
    ruta = archivos.nuevo("Boletas", f"F29 {p} - Honorarios", ".docx", datos)
    _HECHO["ruta"] = ruta
    if al_tocar:
        al_tocar(ruta, "escrito")
    return ruta


def a_excel(anio, al_tocar=None) -> str:
    """El libro del año, en Documentos\\LIV\\Boletas."""
    anio = libro.valida_anio(anio)
    ruta = archivos.nuevo("Boletas", f"Libro de honorarios {anio}", ".xlsx", libro.excel(boletas._todo(), anio))
    _HECHO["ruta"] = ruta
    if al_tocar:
        al_tocar(ruta, "escrito")
    return ruta


def recibe(datos: bytes, nombre: str, para: str, cual: str) -> dict:
    """Un archivo que se suelta en la ventana: el informe, el original de una boleta o el comprobante del F29."""
    if para == "informe":
        return {"informe": boletas.lee_informe(datos, nombre)}
    if para == "boleta":
        boletas.adjunta(cual, datos, nombre)
        return {}
    if para == "comprobante":
        return {"doc": boletas.guarda_doc(datos, nombre)}
    raise Fallo("No sé para qué es ese archivo.", "BOLETA_DOC", 400)


def desde_ventana(dato: dict, al_tocar=None) -> dict:
    que, dice, mas = str(dato.get("que") or ""), "", {}
    if que == "rut":
        boletas.pon_rut(dato.get("rut"))
    elif que == "practica":
        boletas.cambia(lambda todo: todo["ajustes"].update(practica=dato.get("si") is True))
    elif que == "falla":
        sii_simulado.falla(str(dato.get("como") or ""))
    elif que == "pega":
        return {"informe": boletas.lee_informe(str(dato.get("texto") or "").encode("utf-8"), "tabla-pegada.txt")}
    elif que == "importa":
        n = boletas.importa(dato.get("clave"), str(dato.get("mes") or ""))
        dice = _de_importar(n)
        mas["mes"] = str(dato.get("mes") or "") or None
    elif que == "de_pago":
        return {"datos": _de_estado_de_pago(boletas._todo(), dato)}
    elif que == "prepara":
        b = boletas.prepara({k: dato[k] for k in ("rut", "nombre", "direccion", "comuna", "region", "glosa", "bruto", "liquido", "modalidad", "fecha", "proyecto", "pago") if k in dato}, str(dato.get("id") or ""))
        dice, mas["preparada"] = "Preparada. Aún no se ha emitido.", b["id"]
    elif que == "descarta":
        boletas.descarta(dato.get("id"))
        dice = "Descartada. No se había emitido."
    elif que == "revisa":
        return {"hoja": revisa(dato)}
    elif que == "aprueba":
        dice = _aprueba(dato.get("huella"))["dice"]
    elif que == "mira":
        dice = ejecuta.comprueba(str(dato.get("id") or ""))
    elif que == "es_la":
        dice = ejecuta.es_la(str(dato.get("id") or ""), dato.get("folio"))
    elif que == "no_salio":
        from . import control, declara
        fila = control.busca(str(dato.get("id") or ""))
        if fila.op.accion not in ejecuta.ACCIONES:
            raise Fallo("Eso no es de una boleta.", "BOLETA_NADA", 404)
        dice = declara.cierra(fila, "no_se_hizo")
        ejecuta.al_dia()
    elif que == "apunta":
        b = boletas.apunta({k: dato.get(k) for k in ("folio", "preparada", "rut", "nombre", "glosa", "bruto", "modalidad", "fecha", "proyecto")})
        dice, mas["mes"] = f"Apuntada la n.º {b['folio']}. El informe del SII la confirmará.", h.periodo(b["fecha"])
    elif que == "es_esta":
        boletas.es_esta(dato.get("id"), dato.get("boleta"))
        dice = "Enlazada."
    elif que == "quien":
        boletas.pon_modalidad(dato.get("id"), dato.get("modalidad"))
    elif que == "proyecto":
        boletas.pon_obra(dato.get("id"), dato.get("proyecto"))
    elif que == "cobro":
        cobros.apunta(dato.get("id"), dato)
        dice = "Cobro apuntado. Comprueba siempre que esté en tu banco."
    elif que == "quita_cobro":
        cobros.quita(dato.get("id"), dato.get("cobro"))
    elif que == "abre":
        boletas.abre_doc(dato.get("archivo"))
        return {}
    elif que == "sii":
        pc._lanza(SII_EMITE, "la página del SII")
        return {}
    elif que == "presenta":
        f29.presenta(dato.get("mes"), dato)
        dice = "Apuntado, según lo que dices tú: LIV no lo comprueba en el SII."
    elif que == "contesta":
        f29.contesta(dato.get("mes"), dato.get("id"), dato.get("estado"), dato.get("nota"))
    elif que == "paga":
        doc = dato.get("doc") if isinstance(dato.get("doc"), dict) else None
        if doc:
            boletas.lee_doc(doc.get("archivo"))
            doc = {k: str(doc.get(k) or "")[:160] for k in ("archivo", "nombre", "huella", "cuando")}
        f29.paga(dato.get("mes"), dato, doc)
        dice = "Pago apuntado. LIV no ha movido dinero."
    elif que == "quita_pago":
        f29.quita_pago(dato.get("mes"), dato.get("id"))
    elif que == "expediente":
        ruta = expediente(dato.get("mes"), al_tocar)
        dice, mas["hecho"] = f"Hecho: está en {ruta}", True
    elif que == "excel":
        dice, mas["hecho"] = f"Hecho: está en {a_excel(dato.get('anio'), al_tocar)}", True
    elif que == "abre_hecho":
        if not _HECHO.get("ruta") or not Path(_HECHO["ruta"]).is_file():
            raise Fallo("Ese archivo ya no está donde lo dejé.", "BOLETA_DOC", 404)
        pc._lanza(_HECHO["ruta"], "el documento")
        return {}
    elif que:
        raise Fallo("Ese botón no lo conozco.", "BOLETA_QUE", 400)
    return {"panel": panel(mas.pop("mes", None) or str(dato.get("mes") or ""), dato.get("anio"), dato.get("filtro")), "dice": dice, **mas}


def _de_importar(n: dict) -> str:
    partes = [_una(n[k], *dicho) for k, dicho in (("nuevas", ("nueva", "nuevas")), ("cambian", ("puesta al día", "puestas al día")), ("iguales", ("que ya estaba igual", "que ya estaban igual"))) if n[k]]
    dice = "Guardado: " + (", ".join(partes) or "ese mes, sin boletas") + "."
    if n["malas"]:
        dice += f" {_una(n['malas'], 'fila no la entendí y no está', 'filas no las entendí y no están')}."
    if n["faltan"]:
        dice += " OJO: no salen en el informe y yo las tengo: n.º " + ", ".join(map(str, n["faltan"])) + "."
    return dice


# ───── Las herramientas ─────

def _para_el_agente(b: dict, c: dict) -> str:
    return (f"[{b['id']}] n.º {b['folio']} · {_dia(b['fecha'])} · {b['nombre']} · bruto {h.en_pesos(b['bruto'])} · {h.QUIEN.get(b['modalidad'], 'no consta quién paga el impuesto').lower()}: "
            f"{h.en_pesos(b['ret_receptor'] or b['ret_emisor'])} · {boletas.ESTADOS[b['estado']].lower()}{'' if b['oficial'] else ', sin confirmar por el SII'} · {c['dice'].lower()}"
            + (f", falta {h.en_pesos(c['falta'])}" if c["falta"] > cobros.RESTO else "") + (f" · {o}" if (o := boletas.obra_de(b["obra"])) else ""))


def consulta(a: dict) -> str:
    """La herramienta `boletas`: solo mira. Las cuentas van hechas."""
    ejecuta.al_dia()
    todo, que = boletas._todo(), str(a.get("que") or "mes")
    dudas = sum(not d["practica"] for d in ejecuta.dudas())
    aviso = "\nOJO: hay una boleta que no se sabe si salió. Se aclara en «SII»." if dudas else ""
    if que == "anio":
        return libro.dice_anio(todo, libro.valida_anio(a["anio"]) if a.get("anio") else boletas.hoy().year, dudas) + aviso
    if que == "pendientes":
        return libro.dice_toca(todo, dudas)
    if que == "por_cobrar":
        son = [(b, c) for b in boletas.de_verdad(todo) if (c := cobros.cuenta(b))["como"] in (cobros.SIN, cobros.PARTE) and b["estado"] != ANULADA]
        if not son:
            return "No consta ninguna boleta por cobrar." + aviso
        son.sort(key=lambda x: x[0]["fecha"])
        return f"Boletas por cobrar: {len(son)}, faltan {h.en_pesos(sum(c['falta'] for _, c in son))}. Es lo apuntado en LIV: que haya entrado se mira en el banco.\n" + "\n".join(_para_el_agente(b, c) for b, c in son[:40]) + aviso
    if que == "preparadas":
        son = [b for b in todo["borradores"] if b["estado"] == boletas.PREPARADA]
        return ("Preparadas, SIN emitir:\n" + "\n".join(f"[{b['id']}] {b['receptor']['nombre']} · {b['glosa']} · bruto {h.en_pesos(b['bruto'])} · {_dia(b['fecha'])} · {h.QUIEN[b['modalidad']].lower()}"
                                                        + (" · se está emitiendo o no se sabe si salió" if b.get("en_curso") else "") for b in son) if son else "No hay ninguna boleta preparada.") + aviso
    p = h.valida_periodo(a["mes"]) if a.get("mes") else h.periodo(boletas.hoy().isoformat())
    v = f29.mes(todo, p, dudas)
    s = v["suma"]
    lineas = [f"Honorarios de {v['nombre']}: {f29.como_va(v)}. Datos: {v['origen'].lower()}.",
              f"Vigentes: {s['boletas']}; anuladas: {s['anuladas']}. Bruto: {h.en_pesos(s['bruto'])}. Le retuvieron: {h.en_pesos(s['retenido'])}. Cobrado, según lo apuntado: {h.en_pesos(s['cobrado'])}.",
              f"Para el F29, código {h.CODIGO_PPM}: {h.en_pesos(s['ppm'])}, sobre un bruto de {h.en_pesos(s['base'])}. Plazo por internet: {_dia(v['plazo']['dia'])}. {v['plazo']['nota']}"]
    lineas += ["Falta: " + x for x in v["faltan"]] + ["Mirar: " + x for x in v["avisos"]]
    lineas += [_para_el_agente(b, cobros.cuenta(b)) for b in boletas.de_verdad(todo) if h.periodo(b["fecha"]) == p]
    return "\n".join([*lineas, f29.NO_CUBRE, "LIV no presenta ni paga el F29: lo hace la persona en el SII."]) + aviso


def prepara(a: dict) -> str:
    """La herramienta `preparar_boleta`: deja una por emitir. No emite."""
    dato = {k: a[k] for k in ("rut", "nombre", "glosa", "bruto", "liquido", "modalidad", "fecha", "proyecto") if a.get(k) not in (None, "")}
    todo = boletas._todo()
    if a.get("nombre") and not a.get("rut") and not a.get("boleta") and not boletas.como_la_ultima(todo, a["nombre"]):
        raise Fallo(f"No tengo el RUT de «{str(a['nombre'])[:60]}», y no lo invento. Pídeselo a la persona, o que lo escriba ella en «SII».", "BOLETA_RUT", 400)
    b = boletas.prepara(dato, str(a.get("boleta") or ""))
    todo = boletas._todo()
    c = ejecuta.conector(todo)
    sigue = ("La persona la revisa y la emite ella en el SII desde «SII»: LIV hoy no puede emitir." if c.falta() else "Si pide emitirla, usa emitir_boleta con ese id: es de PRÁCTICA, no llega al SII."
             if not c.real else "Si pide emitirla, usa emitir_boleta con ese id.")
    return "\n".join([f"Preparada [{b['id']}]. NO está emitida.", *(f"{k}: {v}" for k, v in ejecuta.renglones(todo, b) if k != "Su RUT"), *("OJO: " + x for x in ejecuta.ojos(todo, b)), sigue])


def ve(a: dict) -> str:
    return "tus boletas · " + {"por_cobrar": "por cobrar", "preparadas": "preparadas", "pendientes": "qué toca", "anio": f"año {a.get('anio') or boletas.hoy().year}"}.get(str(a.get("que")), h.en_mes(a["mes"]) if h.re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", str(a.get("mes") or "")) else "este mes")
