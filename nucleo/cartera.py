"""La cartera: los proyectos de LIV y los de Monday en una sola lista, y de uno, todo lo suyo junto.

`proyectos` lleva lo que se apunta en este PC; `monday_proyectos`, lo que se leyo de Monday. Aqui solo se juntan para la
ventana: el que esta en los dos sitios es uno. Nada de esto pasa por Claude. Lo unico que se pide a Monday al momento son
las finanzas de un proyecto, y solo al abrir esa pestana. Lo que no se sabe (una fase, un avance) se deja vacio: no se
calcula otra cosa en su lugar.
"""
from __future__ import annotations

import datetime as dt
import re

from . import agenda, aprueba_acta, cobros, correo, cuenta_obra, empresas, entregado, formatos, lugar, membrete, monday, monday_api, monday_areas, monday_proyectos, monday_tablero, obra_chats, pagado, pc, proyectos, reunion, reuniones_vista, tareas, vinculos
from .errores import Fallo

CONGELADO = re.compile(r"congelad|en pausa|pausad|suspendid|paralizad|stand.?by", re.I)
FASE = re.compile(r"\b(fase|etapa)\b", re.I)
AVANCE = re.compile(r"\b(avance|progreso)\b|%\s*(de\s+)?(avance|complet)", re.I)
LUGAR = re.compile(r"\b(ciudad|comuna|ubicaci[oó]n|localidad)\b", re.I)
QUIEN = re.compile(r"\b(responsable|encargad[oa]|jef[ea]|l[ií]der)\b", re.I)
_CIENTO = re.compile(r"(\d{1,3})(?:[.,]\d+)?\s*%?")
FINANZAS = "Finanzas"
TABLEROS = 8                    # de finanzas que se miran de una vez
RENGLONES = 20                  # de cada uno
CIFRAS = 6                      # columnas con cifras de cada renglon


def _dato(m: dict | None, que: re.Pattern) -> str:
    return next((str(d[1]) for d in (m or {}).get("datos") or [] if que.search(str(d[0]))), "")


def _etapas(m: dict | None) -> list[dict]:
    return [e for e in ((m or {}).get("suyo") or {}).get("etapas") or [] if isinstance(e, dict)]


def _actual(etapas: list[dict]) -> str:
    """La primera etapa a la que le queda algo."""
    return next((e["n"] for e in etapas if e["hechas"] < e["total"]), "")


def _fase(m: dict | None) -> str:
    return _dato(m, FASE) or _actual(_etapas(m)) or (m or {}).get("estado") or (m or {}).get("grupo") or ""


def _avance(m: dict | None) -> dict | None:
    """Cuanto lleva, y de donde sale: la columna de avance si la tiene; si no, las tareas acabadas de su tablero."""
    dicho = _CIENTO.fullmatch(_dato(m, AVANCE).strip())
    if dicho and int(dicho[1]) <= 100:
        return {"pct": int(dicho[1]), "de": "según Monday"}
    suyo = (m or {}).get("suyo") or {}
    if suyo.get("mide") and suyo.get("total"):
        return {"pct": round(100 * suyo["hechas"] / suyo["total"]), "de": f"{suyo['hechas']} de {suyo['total']} tareas terminadas"}
    return None


def _donde(p: dict | None, m: dict | None) -> str:
    """En que lista va. Lo que la persona cerro o paro aqui, manda; si no, lo que diga Monday."""
    if p and p["estado"] != "activo":
        return "terminado" if p["estado"] == "cerrado" else "congelado"
    if m and m["hecho"]:
        return "terminado"
    return "congelado" if m and (CONGELADO.search(m["estado"]) or CONGELADO.search(m["grupo"])) else "desarrollo"


def _como_uno(o: dict) -> dict:
    """El proyecto con la forma de los de este PC, aunque solo este en Monday."""
    p, m = o["p"], o["m"]
    estado = {"terminado": "cerrado", "congelado": "pausa"}.get(_donde(p, m), "activo")
    if p:
        return {**p, "nombre": o["nombre"], "estado": estado, "cliente": o["cliente"], "codigo": o["codigo"], "entrega": p["entrega"] or (m or {}).get("dia") or ""}
    return {"id": 0, "nombre": o["nombre"], "cliente": o["cliente"], "codigo": o["codigo"], "nota": "", "estado": estado, "entrega": m["dia"],
            "gente": [], "carpeta": "", "bitacora": []}


def _clave(o: dict):
    return o["p"]["id"] if o["p"] else "m" + o["m"]["id"]


def _fila(o: dict, suyas: list[dict], hoy: dt.date) -> dict:
    m = o["m"]
    return {**proyectos._fila(_como_uno(o), suyas, hoy), "n": _clave(o), "donde": _donde(o["p"], m), "fase": _fase(m), "avance": _avance(m),
            "ciudad": _dato(m, LUGAR)[:60], "responsable": _dato(m, QUIEN)[:80]}


def _alli(m: dict, hoy: dt.date) -> dict:
    """Lo que se sabe de el en Monday."""
    guardado, suyo = monday_proyectos._todo(), m.get("suyo") or {}
    de = guardado.get("de") or {}
    abiertas = [{"id": a.get("id") or "", "nombre": a["nombre"], "estado": a["estado"], "quien": a["quien"], "dia": a["dia"],
                 "plazo": tareas._corto(a["dia"], hoy) if a["dia"] else "", "tarde": bool(a["dia"]) and a["dia"] < hoy.isoformat()} for a in suyo.get("tareas") or []]
    return {"id": m["id"], "tablero": de.get("id") or "", "en": de.get("nombre") or "", "estado": m["estado"], "grupo": m["grupo"], "datos": m["datos"],
            "suyo": suyo.get("id") or "", "suyo_nombre": suyo.get("nombre") or "", "mide": bool(suyo.get("mide")), "total": suyo.get("total") or 0,
            "hechas": suyo.get("hechas") or 0, "tareas": abiertas, "etapas": _etapas(m), "actual": _actual(_etapas(m))}


def _reuniones(n: int) -> list[dict]:
    return [r for r in reunion.lee()["reuniones"] if n and r["proyecto"] == n]


def _filas_reuniones(suyas: list[dict], hoy: dt.date) -> list[dict]:
    return [reuniones_vista.fila(r, hoy) for r in sorted(suyas, key=lambda r: (r["cuando"], r["id"]), reverse=True)[:30]]


def viste(base: dict, elegido=None, ahora: dt.datetime | None = None) -> dict:
    """El panel de proyectos, con los de Monday dentro. `elegido`: «m123», uno que solo esta alli."""
    ahora = ahora or dt.datetime.now()
    hoy, obras = ahora.date(), vinculos.obras()
    reparto = proyectos._reparto([o["p"] for o in obras if o["p"]])
    obras.sort(key=lambda o: proyectos._orden(_como_uno(o)))
    por, suyas_de = {_clave(o): o for o in obras}, empresas.viste(obras)
    es_de = {_clave(o): x for o, x in zip(obras, suyas_de["de"])}
    ficha = base["ficha"]
    o = por.get(ficha["n"]) if ficha else por.get(elegido) or (obras[0] if elegido is None and obras else None)
    if o and o["p"] is None:
        uno = _como_uno(o)
        ficha = proyectos._ficha_vista(uno, [], ahora)
    if ficha and o:
        suyas = _reuniones(o["p"]["id"] if o["p"] else 0)
        pasado = reuniones_vista.eventos(suyas, hoy)
        ficha = {**ficha, **_fila(o, reparto.get(o["p"]["id"], []) if o["p"] else [], hoy), **es_de[_clave(o)], "solo_monday": o["p"] is None,
                 "alli": _alli(o["m"], hoy) if o["m"] else None, "reuniones": _filas_reuniones(suyas, hoy),
                 "bitacora": sorted([*ficha["bitacora"], *pasado], key=lambda a: a["t"], reverse=True), "notas": ficha["notas"] + len(pasado),
                 "acordado": aprueba_acta.de_proyecto(o["p"]["id"] if o["p"] else 0, hoy),
                 "entregado": entregado.vista(o["p"], hoy), "pagos": pagado.vista(o["p"], cobros.siguen()),
                 "enlace": vinculos.enlace(o, obras), "correos": vinculos.correos(o, obras, correo.a_mano()), "cambios": vinculos.cambios(o, obras),
                 "trabajado": obra_chats.vista(o, obras), "cuenta": None if lugar.nube() else cuenta_obra.vista(o)}
        ficha["entrega_larga"] = agenda.fecha_larga(dt.date.fromisoformat(ficha["entrega"])) if ficha["entrega"] else ""
        otra = o["m"]["dia"] if o["p"] and o["m"] else ""
        ficha["entrega_alli"] = agenda.fecha_larga(dt.date.fromisoformat(otra)) if otra and otra != ficha["entrega"] else ""
    de, suyos = monday_proyectos._todo().get("de") or {}, membrete.vistas() if suyas_de["empresas"] else {}
    return {**base, "proyectos": [{**_fila(o, reparto.get(o["p"]["id"], []) if o["p"] else [], hoy), **es_de[_clave(o)]} for o in obras], "total": len(obras), "ficha": ficha,
            "empresas": [{**e, "membrete": suyos.get(e["id"], {})} for e in suyas_de["empresas"]], "empresa_monday": suyas_de["monday"], "formatos": formatos.vista(), "con_formatos": not lugar.nube(), "origen": de.get("nombre") or "", "con_monday": monday.conectado()}


def panel(elegido=None, visto=None, ahora: dt.datetime | None = None) -> dict:
    de_alli = elegido if isinstance(elegido, str) and elegido.startswith("m") else None
    base = proyectos.panel(0 if de_alli else elegido, visto, ahora)
    return viste(base, de_alli if de_alli else 0 if str(elegido) == "0" else None, ahora)


def desde_ventana(dato: dict) -> dict:
    """Un clic en la cartera. Traer uno de Monday es apuntarlo tambien aqui, para ponerle tareas, notas y carpeta."""
    if dato.get("trae") is not None:
        o = next((o for o in vinculos.obras() if _clave(o) == dato["trae"]), None)
        if o is None or o["p"]:
            raise Fallo("Ese proyecto ya no está en lo que sé de Monday.", "PROYECTO_NADA", 404)
        nombre = o["nombre"] if len(o["nombre"]) <= proyectos.NOMBRE else o["nombre"][:proyectos.NOMBRE - 1].rstrip() + "…"
        proyectos.pon(nombre, o["cliente"][:proyectos.CLIENTE], o["codigo"][:proyectos.CODIGO])
        vinculos.enlaza(proyectos._ULTIMO["n"], o["m"]["id"])                 # lo trae la persona: no hay nada que adivinar
        return panel(proyectos._ULTIMO["n"], proyectos._ULTIMO["vez"])
    if dato.get("empresas") or dato.get("empresa") is not None:
        # Las empresas que lleva, o de cual es uno. Se sigue ensenando el que estaba elegido, sea ese o no.
        if dato.get("empresas"):
            hace = dato["empresas"] if isinstance(dato["empresas"], dict) else {}
            fuera = empresas.una(hace["quita"])["id"] if hace.get("quita") else ""
            empresas.desde_ventana(hace)
            if fuera:
                membrete.olvida(fuera)
        else:
            empresas.asigna_obra(dato.get("de"), dato["empresa"])
        return panel(dato.get("n"), proyectos._ULTIMO["vez"])
    if dato.get("entrega"):
        entregado.desde_ventana({**dato["entrega"], "n": dato.get("n")} if isinstance(dato["entrega"], dict) else {})
        return panel(proyectos._solo_numero(dato.get("n")), proyectos._ULTIMO["vez"])
    if dato.get("pago"):
        pagado.desde_ventana({**dato["pago"], "n": dato.get("n")} if isinstance(dato["pago"], dict) else {})
        return panel(proyectos._solo_numero(dato.get("n")), proyectos._ULTIMO["vez"])
    if isinstance(dato.get("cuenta"), dict):
        o = next((o for o in vinculos.obras() if str(_clave(o)) == str(dato.get("n"))), None)
        if o is None or lugar.nube():
            raise Fallo("Ese proyecto ya no está.", "PROYECTO_NADA", 404)
        cuenta_obra.desde_ventana(o, dato["cuenta"])
        return panel(dato["n"] if o["p"] is None else proyectos._solo_numero(dato["n"]), proyectos._ULTIMO["vez"])
    if dato.get("enlaza") is not None or dato.get("suelta"):
        n = proyectos._solo_numero(dato.get("n"))
        vinculos.suelta(n) if dato.get("suelta") else vinculos.enlaza(n, dato["enlaza"])
        return panel(n, proyectos._ULTIMO["vez"])
    return viste(proyectos.desde_ventana(dato))


# ───── Sus finanzas, al momento ───────────────────────────────────────────

def _busca_en(t: dict, dichos: list[str]) -> list[dict]:
    """Los renglones de un tablero cuyo nombre lleva el codigo o el nombre del proyecto."""
    filtro = {"rules": [{"column_id": "name", "compare_value": [d], "operator": "contains_text"} for d in dichos], "operator": "or"}
    hay = monday_tablero._lista(monday_api.pide("tablero", monday_tablero._tuya(), t=[t["id"]], n=RENGLONES, q=filtro).get("boards"))
    if not hay:
        return []
    b = hay[0]
    columnas = [monday_tablero._columna(c) for c in monday_tablero._lista(b.get("columns")) if not c.get("archived")]
    salen = []
    for f in monday_tablero._pagina(b)[0]:
        celdas = [(c, f["celdas"].get(c["id"]) or {}) for c in columnas]
        salen.append({"id": f["id"], "nombre": f["nombre"], "estados": [{"n": c["n"], **x} for c, x in celdas if c["tipo"] == "status" and x.get("t")][:3],
                      "cifras": [[c["n"], x["t"]] for c, x in celdas if c["tipo"] in ("numbers", "formula") and x.get("t")][:CIFRAS]})
    return salen


def finanzas(clave) -> dict:
    """Lo del proyecto en los tableros de Finanzas. Se lee de Monday tal como esta: aqui no se suma ni se deduce nada."""
    o = next((o for o in vinculos.obras() if str(_clave(o)) == str(clave)), None)
    if o is None:
        raise Fallo("Ese proyecto ya no está.", "PROYECTO_NADA", 404)
    if not monday.conectado():
        return {"tableros": [], "falta": "Para ver sus finanzas hace falta conectar Monday."}
    filas = next((a["filas"] for a in monday_areas.areas() if a["n"] == FINANZAS), [])
    son = [{"id": t["id"], "n": t["n"]} for f in filas for t in f["tableros"]][:TABLEROS]
    if not son:
        return {"tableros": [], "falta": "No sé qué tableros de Monday son de Finanzas. Lo dice tu guía: una línea «Área: Finanzas» en cada uno."}
    dichos = [d for d in (o["codigo"], proyectos.pelado(o["nombre"])) if len(pc.plano(d).replace(" ", "")) >= 3]
    salen, mal = [], []
    for t in son if dichos else []:
        try:
            salen.append({**t, "filas": _busca_en(t, dichos)})
        except Fallo as fallo:
            if monday._grave(fallo):
                raise
            mal.append(t["n"])
    return {"tableros": [t for t in salen if t["filas"]], "sin_nada": [t["n"] for t in salen if not t["filas"]], "mal": mal, "falta": "",
            "buscado": dichos}
