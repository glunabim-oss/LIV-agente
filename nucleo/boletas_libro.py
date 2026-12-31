"""Los honorarios vistos como contabilidad: el año mes a mes, el libro, lo que falta por cobrar, los clientes y que toca hacer.

No guarda nada ni tiene reglas propias: suma lo que ya dicen `boletas`, `boletas_cobros` y `boletas_f29`. Una anulada sale en el libro con su
numero y no suma en ninguna columna. En cada fila: liquido - cobrado = por cobrar - cobrado de mas.
"""
from __future__ import annotations

import datetime as dt

from . import boletas, boletas_cobros as cobros, boletas_f29 as f29, hechura_excel, honorarios as h, redacta
from .agenda import _plano
from .boletas_informe import ANULADA, VIGENTE
from .cirugia import Paquete
from .edita_excel import edita
from .errores import Fallo

CIFRAS = ("bruto", "retenido", "ppm", "liquido", "cobrado", "saldo", "de_mas")
TRAMOS = ((30, "Hasta 30 días"), (60, "31 a 60 días"), (90, "61 a 90 días"), (None, "Más de 90 días"))      # desde la fecha de la boleta
TARDE = 30                                        # dias sin cobrar para que salga en «Que toca»
SUELTOS = 2                                       # meses que se dicen uno a uno; si son mas, van en un renglon
COBRO = {cobros.SIN: "Sin cobrar", cobros.PARTE: "Cobrada en parte", cobros.ENTERA: "Cobrada", cobros.DE_MAS: "Cobrado de más", ANULADA: "Anulada"}
AZUL, CLARO = "#0b3a82", "#e8f0fc"


def _dia(iso: str) -> str:
    return dt.date.fromisoformat(iso[:10]).strftime("%d/%m/%Y") if iso else ""


def valida_anio(dicho) -> int:
    try:
        n = int(str(dicho).strip())
    except ValueError:
        n = 0
    if not 2003 <= n <= 2100:
        raise Fallo("El año se escribe como 2026.", "BOLETA_PERIODO", 400)
    return n


def anios(todo: dict) -> list[int]:
    return sorted({boletas.hoy().year, *(int(b["fecha"][:4]) for b in boletas.de_verdad(todo)), *(int(p[:4]) for p in todo["meses"])}, reverse=True)


# ───── El libro ─────

def _quien(b: dict) -> str:
    return b["rut"] or _plano(b["nombre"])


def asiento(b: dict) -> dict:
    """Una boleta en el libro, con lo que cuenta de ella."""
    c, vale = cobros.cuenta(b), b["estado"] != ANULADA
    falta = c["falta"] if vale and abs(c["falta"]) > cobros.RESTO else 0
    nota = [] if b["estado"] == VIGENTE else [boletas.ESTADOS[b["estado"]] + ("" if vale else f": era de {h.en_pesos(b['bruto'])}")]
    if not vale and c["ha"]:
        nota.append(f"consta cobrado {h.en_pesos(c['ha'])}")
    if vale and not b["modalidad"]:
        nota.append("No consta quién paga el impuesto")
    if not b["oficial"]:
        nota.append("Sin confirmar por el SII")
    return {"id": b["id"], "folio": b["folio"], "fecha": b["fecha"], "mes": h.periodo(b["fecha"]), "quien": _quien(b), "nombre": b["nombre"], "rut": b["rut"], "glosa": b["glosa"], "proyecto": boletas.obra_de(b["obra"]),
            "vale": vale, "como": c["como"] if vale else ANULADA, "dice": c["dice"] if vale else COBRO[ANULADA], "nota": "; ".join(nota), "cobrada_el": max((x["fecha"] for x in cobros.vivos(b)), default="") if vale else "",
            "bruto": b["bruto"] * vale, "retenido": b["ret_receptor"] * vale, "ppm": b["ret_emisor"] * vale, "liquido": b["liquido"] * vale, "cobrado": c["ha"] * vale, "saldo": max(0, falta), "de_mas": max(0, -falta)}


def libro(todo: dict, anio: int | None = None, filtro: dict | None = None) -> list[dict]:
    """Por fecha y numero. `filtro`: mes («05»), quien (su RUT) y como (el estado del cobro)."""
    f = {k: str(v) for k, v in (filtro or {}).items() if v}
    son = [asiento(b) for b in boletas.de_verdad(todo) if anio is None or b["fecha"][:4] == str(anio)]
    return sorted((a for a in son if (not f.get("mes") or a["mes"][5:] == f["mes"]) and (not f.get("quien") or a["quien"] == f["quien"]) and (not f.get("como") or a["como"] == f["como"])),
                  key=lambda a: (a["fecha"], a["folio"]))


def suma(son: list[dict]) -> dict:
    return {**{k: sum(a[k] for a in son) for k in CIFRAS}, "boletas": sum(a["vale"] for a in son), "anuladas": sum(not a["vale"] for a in son)}


# ───── El año ─────

def _f29_del(v: dict) -> tuple[str, str]:
    """Como va ese F29, en dos palabras, y si pide algo. Que aqui no conste presentado no es que no lo este."""
    p, hoy = v["mes"], boletas.hoy()
    if p > h.periodo(hoy.isoformat()):
        return "", ""
    if u := v["presentada"]:
        return f29.como_va(v), "ojo" if u["estado"] == f29.OBSERVADA or u["ppm"] != v["suma"]["ppm"] or v["pagado"] < u["total"] else "bien"
    if not v["folios"] and not v["informes"]:
        return "Sin datos", ""
    if v["suma"]["ppm"]:
        if p == h.periodo(hoy.isoformat()):
            return "Mes en curso", ""
        return ("No me consta presentado", "ojo") if hoy.isoformat() > v["plazo"]["dia"] else (f"Hasta el {_dia(v['plazo']['dia'])}", "ojo")
    return ("Nada en el código 152", "") if v["completo"] else ("Faltan cosas", "")


def anual(todo: dict, anio: int, dudas: int = 0) -> dict:
    son, meses = libro(todo, anio), []
    for n in range(1, 13):
        v = f29.mes(todo, f"{anio}-{n:02d}", dudas)
        dice, tono = _f29_del(v)
        meses.append({"mes": v["mes"], "nombre": h.MESES[n - 1], "f29": dice, "tono": tono, "completo": v["completo"], **suma([a for a in son if a["mes"] == v["mes"]])})
    return {"anio": anio, "meses": meses, "suma": suma(son), "sin_quien": sum(a["vale"] and "No consta quién" in a["nota"] for a in son)}


# ───── Quien debe, y cuanto a cada uno ─────

def _por_quien(son: list[dict]) -> list[tuple[str, list[dict]]]:
    grupos: dict[str, list] = {}
    for a in son:
        grupos.setdefault(a["quien"], []).append(a)
    return list(grupos.items())


def por_cobrar(todo: dict) -> dict:
    """Lo que falta de todas, de cualquier año, segun los dias que hace de la fecha de la boleta."""
    hoy, son = boletas.hoy(), []
    for a in libro(todo):
        if a["saldo"]:
            dias = max(0, (hoy - dt.date.fromisoformat(a["fecha"])).days)
            son.append({**a, "dias": dias, "tramo": next(n for n, (tope, _) in enumerate(TRAMOS) if tope is None or dias <= tope)})
    reparte = lambda suyas: [sum(a["saldo"] for a in suyas if a["tramo"] == n) for n in range(len(TRAMOS))]        # noqa: E731
    clientes = [{"quien": k, "nombre": s[-1]["nombre"], "rut": s[-1]["rut"], "tramos": reparte(s), "total": sum(a["saldo"] for a in s), "boletas": s} for k, s in _por_quien(son)]
    return {"clientes": sorted(clientes, key=lambda c: (-c["total"], c["nombre"])), "tramos": reparte(son), "total": sum(a["saldo"] for a in son), "boletas": len(son)}


def clientes(todo: dict, anio: int) -> list[dict]:
    """Cada uno en ese año: lo que te retuvo es lo que tiene que decir su certificado de honorarios."""
    return sorted(({"quien": k, "nombre": s[-1]["nombre"], "rut": s[-1]["rut"], **suma(s)} for k, s in _por_quien(libro(todo, anio))), key=lambda c: (-c["bruto"], c["nombre"]))


# ───── Que toca ─────

def _lista(ps: list[str]) -> str:
    return ", ".join(h.en_mes(p) for p in ps[:4]) + (f" y {len(ps) - 4} más" if len(ps) > 4 else "")


def toca(todo: dict, dudas: int = 0) -> list[dict]:
    """Lo pendiente de la administracion, de cualquier año: lo que pide mirar va delante. Cada uno dice adonde lleva."""
    hoy, out = boletas.hoy(), []
    este = h.periodo(hoy.isoformat())

    def pon(que, nota="", cuando="", ojo=False, **va):
        out.append({"que": que, "nota": nota, "cuando": cuando, "ojo": ojo, "va": va})
    if dudas:
        pon("Aclarar una boleta que no sé si salió" if dudas == 1 else f"Aclarar {dudas} boletas que no sé si salieron", "Hasta entonces no mando ninguna otra.", ojo=True, vista="mes")
    ultimo = h.periodo((hoy.replace(day=1) - dt.timedelta(days=1)).isoformat())
    cerrados = sorted({p for p in {*(h.periodo(b["fecha"]) for b in boletas.de_verdad(todo)), *todo["meses"]} if p < este} | ({ultimo} if todo["boletas"] or todo["meses"] else set()))
    pasados, sin_informe = [], []
    for v in (f29.mes(todo, p, dudas) for p in cerrados):
        p, u = v["mes"], v["presentada"]
        if not any(i["cuando"] >= h.siguiente(p) + "-01" for i in v["informes"]):
            sin_informe.append(p)
        if u is None:
            if v["suma"]["ppm"] and hoy.isoformat() > v["plazo"]["dia"]:
                pasados.append(p)
            elif v["suma"]["ppm"]:
                pon(f"Presentar el F29 de {v['nombre']}", f"{h.en_pesos(v['suma']['ppm'])} en el código {h.CODIGO_PPM}" + ("" if v["completo"] else ". Antes, mira qué falta"), v["plazo"]["dia"], True, vista="mes", mes=p)
            continue
        if u["estado"] == f29.OBSERVADA:
            pon(f"Resolver las observaciones del F29 de {v['nombre']}", u["nota"], ojo=True, vista="mes", mes=p)
        if u["ppm"] != v["suma"]["ppm"]:
            pon(f"Revisar el F29 de {v['nombre']}", f"Presentaste {h.en_pesos(u['ppm'])} y las boletas suman {h.en_pesos(v['suma']['ppm'])}", ojo=True, vista="mes", mes=p)
        if v["pagado"] < u["total"]:
            pon(f"Apuntar el pago del F29 de {v['nombre']}", f"No me constan {h.en_pesos(u['total'] - v['pagado'])}", v["plazo"]["dia"], True, vista="mes", mes=p)
    for son, uno, varios, nota, ojo in ((pasados, "No me consta presentado el F29 de {}", "No me constan presentados {} F29", "Si ya lo hiciste, apunta su folio", True),
                                        (sin_informe, "Traer el informe del SII de {}", "Traer el informe del SII de {} meses", "Sin él no doy el mes por completo", False)):
        if len(son) <= SUELTOS:
            for p in son:
                pon(uno.format(h.en_mes(p)), nota, _plazo(todo, p) if ojo else "", ojo, vista="mes", mes=p)
        else:
            pon(varios.format(len(son)), _lista(son[::-1]), ojo=ojo, vista="resumen", anio=int(son[-1][:4]))
    if por := [x for x in todo["borradores"] if x["estado"] == boletas.PREPARADA and not x.get("en_curso")]:
        pon("Emitir la boleta preparada" if len(por) == 1 else f"Emitir {len(por)} boletas preparadas", h.en_pesos(sum(x["bruto"] for x in por)) + " de bruto", vista="mes", mes=h.periodo(por[0]["fecha"]))
    if sin := cobros.por_facturar(todo):
        pon("Hacer la boleta de un estado de pago" if len(sin) == 1 else f"Hacer la boleta de {len(sin)} estados de pago", h.en_pesos(sum(x["monto"] for x in sin)), vista="mes", mes=este)
    viejas = [a for c in por_cobrar(todo)["clientes"] for a in c["boletas"] if a["dias"] > TARDE]
    if viejas:
        pon(f"Cobrar {'una boleta' if len(viejas) == 1 else str(len(viejas)) + ' boletas'} de hace más de {TARDE} días", f"{h.en_pesos(sum(a['saldo'] for a in viejas))} sin cobro apuntado", ojo=True, vista="cobrar")
    return sorted(out, key=lambda x: (not x["ojo"], x["cuando"] or "9999"))


def _plazo(todo: dict, p: str) -> str:
    return f29.mes(todo, p)["plazo"]["dia"]


# ───── A Excel ─────

def _txt(dicho) -> str:
    """Lo escribio otro: ni parte la fila ni empieza una formula."""
    return " ".join(str(dicho or "").replace("|", "/").split()).lstrip("=").strip()


def _hoja(nombre: str, cabeza: list[str], filas: list[list]) -> str:
    return "\n".join([f"# {nombre}", *("| " + " | ".join(map(str, f)) + " |" for f in [cabeza, *filas])])


def excel(todo: dict, anio: int) -> bytes:
    """El libro del año para el contador: cifras como cifras, y los totales con su formula."""
    son, a, debe, quienes = libro(todo, anio), anual(todo, anio), por_cobrar(todo), clientes(todo, anio)
    dinero = lambda x: [x[k] for k in CIFRAS[:-1]]                                                                 # noqa: E731
    nombre = f"Libro {anio}"
    CABEZA = ["Bruto", "Retenido", f"Código {h.CODIGO_PPM}", "Líquido", "Cobrado", "Por cobrar"]
    hojas = [(nombre, ["N.º", "Fecha", "Cliente", "RUT", "Trabajo", "Proyecto", *CABEZA, "Cobro", "Cobrada el", "Nota"], 7, 6,
              [[x["folio"], x["fecha"], _txt(x["nombre"]), h.en_rut(x["rut"]), _txt(x["glosa"]), _txt(x["proyecto"]), *dinero(x), x["dice"], x["cobrada_el"], _txt(x["nota"])] for x in son]),
             ("Meses", ["Mes", "Boletas", *CABEZA, "F29"], 2, 7, [[m["nombre"].capitalize(), m["boletas"], *dinero(m), m["f29"]] for m in a["meses"]]),
             ("Clientes", ["Cliente", "RUT", "Boletas", *CABEZA], 3, 7, [[_txt(c["nombre"]), h.en_rut(c["rut"]), c["boletas"], *dinero(c)] for c in quienes]),
             ("Por cobrar", ["Cliente", "N.º", "Fecha", "Días", *(t for _, t in TRAMOS)], 5, 4,
              [[_txt(c["nombre"]), x["folio"], x["fecha"], x["dias"], *(x["saldo"] if x["tramo"] == n else "" for n in range(len(TRAMOS)))] for c in debe["clientes"] for x in c["boletas"]])]
    notas = [f"Hecho con LIV el {_dia(boletas.hoy().isoformat())}, con lo que tiene apuntado. No es una declaración ni un documento del SII.", "Cada boleta cuenta en el mes de su fecha. Las anuladas salen y no suman.",
             "Líquido: lo que te tienen que pagar. Si te retienen, el bruto menos la retención; si el impuesto lo pagas tú, el bruto entero.", "Cobrado: lo que has apuntado como recibido. Que esté en el banco lo compruebas tú.",
             "«Por cobrar» lleva las de cualquier año.", "En cada cliente, «Retenido» es lo que debería decir el certificado de honorarios que te entregue.", f29.NO_CUBRE]
    if a["sin_quien"]:
        notas.insert(0, f"OJO: en {a['sin_quien']} no consta quién paga el impuesto, y su retención y su código {h.CODIGO_PPM} pueden no estar bien.")
    datos, _ = redacta.excel("\n".join([*(_hoja(n, cab, filas) for n, cab, _, _, filas in hojas), _hoja("Notas", ["Nota"], [[x] for x in notas])]))
    cambios = []
    for n, cab, desde, cuantas, filas in hojas:
        fin, total, de, a_ = redacta._letras(len(cab)), len(filas) + 2, redacta._letras(desde), redacta._letras(desde + cuantas - 1)
        if filas:
            cambios += [{"que": "celda", "hoja": n, "celda": f"A{total}", "pon": "Total"}, *({"que": "celda", "hoja": n, "celda": f"{(c := redacta._letras(k))}{total}", "pon": f"=SUM({c}2:{c}{total - 1})"} for k in range(desde, desde + cuantas))]
    for n, cab, desde, cuantas, filas in hojas:
        fin, total, de, a_ = redacta._letras(len(cab)), len(filas) + 2, redacta._letras(desde), redacta._letras(desde + cuantas - 1)
        cambios.append({"que": "aspecto", "hoja": n, "rango": f"A1:{fin}1", "negrita": True, "color": "#ffffff", "fondo": AZUL, "vertical": "centro"})
        if filas:
            cambios += [{"que": "aspecto", "hoja": n, "rango": f"{de}2:{a_}{total}", "formato": "#,##0"}, {"que": "aspecto", "hoja": n, "rango": f"{de}1:{a_}1", "alinea": "derecha"},
                        {"que": "aspecto", "hoja": n, "rango": f"A{total}:{fin}{total}", "negrita": True, "fondo": CLARO}, {"que": "medida", "hoja": n, "columna": f"{de}:{a_}", "ancho": 15}]
            for k, titulo in enumerate(cab, 1):
                if titulo in ("N.º", "Fecha", "Días", "Cobro", "Cobrada el", "F29"):
                    c = redacta._letras(k)
                    cambios.append({"que": "aspecto", "hoja": n, "rango": f"{c}1:{c}{total}", "alinea": "centro", **({"formato": "fecha"} if titulo in ("Fecha", "Cobrada el") else {})})
                    cambios.append({"que": "medida", "hoja": n, "columna": c, "ancho": 26 if titulo == "F29" else 18 if titulo == "Cobro" else 12})
            cambios.append({"que": "filtro", "hoja": n, "rango": f"A1:{fin}{total - 1}"})
        cambios.append({"que": "imprimir", "hoja": n, "orientacion": "horizontal", "cabe_a_lo_ancho": True, "fila": "1"})
    cambios += [{"que": "aspecto", "hoja": "Notas", "rango": f"A2:A{len(notas) + 1}", "ajusta": True}, {"que": "medida", "hoja": "Notas", "columna": "A", "ancho": 110}, {"que": "aspecto", "hoja": "Notas", "rango": "A1:A1", "negrita": True}]
    assert {c["que"] for c in cambios} - {"celda"} <= set(hechura_excel.QUE)
    return edita(Paquete(datos, "Excel"), cambios)[0]


# ───── Para el agente ─────

def dice_anio(todo: dict, anio: int, dudas: int = 0) -> str:
    a = anual(todo, anio, dudas)
    s = a["suma"]
    lineas = [f"Honorarios de {anio}, con lo que LIV tiene apuntado. Vigentes: {s['boletas']}; anuladas: {s['anuladas']}. Bruto: {h.en_pesos(s['bruto'])}. Le retuvieron: {h.en_pesos(s['retenido'])}. En el código {h.CODIGO_PPM}: "
              f"{h.en_pesos(s['ppm'])}. Cobrado: {h.en_pesos(s['cobrado'])}. Por cobrar de ese año: {h.en_pesos(s['saldo'])}."]
    lineas += [f"{m['nombre'].capitalize()}: {m['boletas']}, bruto {h.en_pesos(m['bruto'])}, retenido {h.en_pesos(m['retenido'])}, código {h.CODIGO_PPM} {h.en_pesos(m['ppm'])}, por cobrar {h.en_pesos(m['saldo'])}" + (f". F29: {m['f29'].lower()}" if m["f29"] else "")
               for m in a["meses"] if m["boletas"] or m["anuladas"]]
    lineas += ["Por cliente:", *(f"{c['nombre']}: {c['boletas']}, bruto {h.en_pesos(c['bruto'])}, le retuvo {h.en_pesos(c['retenido'])}, por cobrar {h.en_pesos(c['saldo'])}" for c in clientes(todo, anio)[:30])] if s["boletas"] else []
    return "\n".join([*lineas, "No es el cálculo de su Renta: eso lleva más cosas y lo ve con su contador."])


def dice_toca(todo: dict, dudas: int = 0) -> str:
    son = toca(todo, dudas)
    if not son:
        return "De sus boletas no consta nada pendiente." if todo["boletas"] else "Aún no hay boletas en LIV: hace falta importar el informe del SII."
    return "Pendiente de sus boletas y su F29:\n" + "\n".join(f"- {x['que']}" + (f" (plazo {_dia(x['cuando'])})" if x["cuando"] else "") + (f": {x['nota']}" if x["nota"] else "") for x in son)
