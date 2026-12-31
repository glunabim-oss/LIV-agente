"""La cuenta de cada proyecto: cuanto son los honorarios, que estados de pago se han hecho y cuanto queda.

El siguiente empieza donde acabo el anterior: su documento sale del ultimo, con el numero que sigue, la fecha de hoy, lo cobrado antes
y el acumulado. Las cuentas las hace este modulo, no el modelo: le da las cifras ya escritas, y cada vez que cambia el documento mira
que diga esas y no otras.

- Es lo que se ha pedido cobrar, no lo que ha entrado: eso esta en el banco y en Monday, y aqui ni se lee ni se toca.
- No se deduce un total: lo dice la persona, o sale de su ultimo documento y se comprueba que este escrito ahi.
- Nunca se pasa del total. Si el encargo crece, se dice el total nuevo.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
import uuid
from pathlib import Path

from . import agenda, archivos, coteja, edita, formatos, lugar, obra_chats, pagado, pc, proyectos, tablero, vinculos
from .errores import Fallo

CERROJO = threading.RLock()
CABEN, CONCEPTO = 60, 80
MONEDAS = {"$": 0, "UF": 2, "US$": 2, "€": 2}
SE_LLAMA = re.compile(r"estados? de (?:pago|cobro)|\bep[ _-]{0,2}\d", re.I)
MIRA = 6.0                                       # segundos buscando el ultimo en sus carpetas
# Lo que dice cada cifra de un estado de pago, por el rotulo que lleva al lado. En este orden: «saldo por cobrar del total» es el saldo.
DICE = (
    ("saldo", re.compile(r"\bsaldo|por cobrar|pendiente|\bresta(?:nte)?\b|por facturar")),
    ("acumulado", re.compile(r"acumulad|cobrado a la fecha|total cobrado")),
    ("antes", re.compile(r"anterior|cobrado antes|ya cobrado|previos?\b")),
    ("este", re.compile(r"(?:este|presente) (?:estado|pago|cobro)|a pagar|a cobrar|a facturar|este periodo")),
    ("total", re.compile(r"(?:total|valor|monto)(?: neto| bruto)?(?: de| del| de los)? (?:honorarios|contrato|proyecto|encargo|servicio)|honorarios (?:totales|pactados)|total contratado")),
)
LLAMA = {"saldo": "el saldo", "acumulado": "el acumulado", "antes": "lo cobrado antes", "este": "este cobro", "total": "el total"}
CON_IMPUESTO = re.compile(r"\biva\b|retenci")


# ───── Lo que se guarda ─────

def _iso(dicho) -> str:
    try:
        return dt.date.fromisoformat(str(dicho or "")).isoformat()
    except ValueError:
        return ""


def _pago(p) -> dict | None:
    try:
        return {"id": str(p["id"]), "n": int(p["n"]), "fecha": dt.date.fromisoformat(p["fecha"]).isoformat() if p.get("fecha") else "", "concepto": str(p.get("concepto") or "")[:CONCEPTO],
                "pct": float(p["pct"]) if p.get("pct") is not None else None, "monto": float(p["monto"]), "ruta": str(p.get("ruta") or ""), "t": float(p.get("t") or 0),
                "total": float(p["total"]) if p.get("total") else None, "cobrado": _iso(p.get("cobrado")), "por": str(p.get("por") or "")[:40], "luego": _iso(p.get("luego"))}
    except (KeyError, TypeError, ValueError):
        return None


def _todas() -> dict:
    hay = lugar.lee(lugar.CUENTAS, {})
    sale = {}
    for k, c in (hay.get("cuentas") or {}).items() if isinstance(hay, dict) and isinstance(hay.get("cuentas"), dict) else ():
        try:
            pagos = [p for p in map(_pago, c.get("pagos") or []) if p]
            sale[str(k)] = {"total": float(c["total"]), "moneda": c["moneda"] if c.get("moneda") in MONEDAS else "$", "pagos": sorted(pagos, key=lambda p: p["n"])}
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return sale


def _guarda(todas: dict) -> None:
    try:
        lugar.guarda(lugar.CUENTAS, {"version": 1, "cuentas": todas})
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar la cuenta ({type(exc).__name__}).", "CUENTA_DISCO", 500) from exc


def _claves(o: dict) -> list[str]:
    """Como se apunta: por su numero de aqui; y uno que estaba solo en Monday se sigue encontrando al traerlo."""
    return [*([str(o["p"]["id"])] if o["p"] else []), *(["m" + str(o["m"]["id"])] if o["m"] else [])]


def _suya(o: dict, todas: dict) -> tuple[str, dict | None]:
    claves = _claves(o)
    ya = next((k for k in claves if k in todas), None)
    return (ya or claves[0]), todas.get(ya) if ya else None


def _obra(dicho="") -> dict:
    obras = vinculos.obras()
    if str(dicho or "").strip():
        return obra_chats._halla(dicho, obras)
    o = obra_chats.en_curso(obras)
    if o is None:
        raise Fallo("Di de qué proyecto es, en `proyecto`.", "CUENTA_PROYECTO", 400)
    return o


# ───── Las cuentas ─────

def dinero(n: float, moneda: str) -> str:
    dicho = f"{abs(n):,.{MONEDAS[moneda]}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    if "," in dicho:
        dicho = dicho.rstrip("0").rstrip(",")
    return ("-" if n < 0 else "") + (f"{dicho} UF" if moneda == "UF" else f"{moneda}{dicho}" if moneda != "€" else f"{dicho} €")


def tanto(pct: float | None) -> str:
    return "" if pct is None else f"{round(pct, 2):g}".replace(".", ",") + " %"


def _cifra(dicho, que: str) -> float:
    if isinstance(dicho, (int, float)) and not isinstance(dicho, bool):
        n = float(dicho)
    else:
        n = coteja._monto(str(dicho or "").replace("%", ""))
    if n is None or not 0 < n < 1e13:
        raise Fallo(f"No entiendo {que}: «{str(dicho)[:40]}». Escríbelo como 1.200.000 o 28,5.", "CUENTA_CIFRA", 400)
    return n


def _redondo(n: float, moneda: str) -> float:
    return float(round(n + 1e-9, MONEDAS[moneda])) if MONEDAS[moneda] else float(int(n + 0.5))


def _parte(pct, monto, total: float, moneda: str) -> tuple[float | None, float]:
    """(porcentaje, monto) de uno, con lo que se haya dicho. Los dos dichos tienen que cuadrar."""
    un = 10 ** -MONEDAS[moneda]
    if pct not in (None, ""):
        p = _cifra(pct, "el porcentaje")
        if p > 100:
            raise Fallo("Un porcentaje no pasa de 100.", "CUENTA_CIFRA", 400)
        suyo = _redondo(total * p / 100, moneda)
        if monto in (None, ""):
            return p, suyo
        m = _cifra(monto, "el monto")
        if abs(m - suyo) > max(un, 0.0005 * total):
            raise Fallo(f"No cuadra: el {tanto(p)} de {dinero(total, moneda)} es {dinero(suyo, moneda)}, y has dicho {dinero(m, moneda)}. Pregunta cuál vale.", "CUENTA_CUADRA", 409)
        return p, m
    if monto in (None, ""):
        raise Fallo("Falta cuánto es: `porcentaje` o `monto`.", "CUENTA_CUANTO", 400)
    m = _redondo(_cifra(monto, "el monto"), moneda)
    p = round(m / total * 100, 2)
    return (p if abs(total * p / 100 - m) <= un else None), m


def suma(c: dict, hasta: str = "") -> dict:
    """Como esta la cuenta; con `hasta`, vista desde ese estado de pago: {total, antes, este, acumulado, saldo}."""
    antes, este = 0.0, None
    for p in c["pagos"]:
        if p["id"] == hasta:
            este = p
            break
        antes += p["monto"]
    lleva, total = antes + (este["monto"] if este else 0), este["total"] if este and este["total"] else c["total"]      # el total de cuando se hizo ese
    return {"total": total, "antes": _redondo(antes, c["moneda"]) if antes else 0.0, "este": este["monto"] if este else 0.0, "acumulado": _redondo(lleva, c["moneda"]) if lleva else 0.0,
            "saldo": _redondo(total - lleva, c["moneda"]) if total - lleva > 1e-6 else 0.0, "pago": este}


def _de_cien(n: float, total: float) -> str:
    return tanto(round(n / total * 100, 2)) if total else ""


# ───── El ultimo que hizo ─────

def _en_disco(o: dict) -> list[Path]:
    """Los estados de pago de ese proyecto que haya en su carpeta o en la de LIV, el mas nuevo primero."""
    suyas = set(proyectos._utiles(proyectos.pelado(o["nombre"]))) | set(proyectos._utiles(o["cliente"]))
    codigo, sitios, hallados = proyectos._palabras(o["codigo"]), [], []
    propia = Path(o["p"]["carpeta"]) if o["p"] and o["p"].get("carpeta") else None
    documentos = pc.carpeta("documentos")
    for s in (propia, documentos / "LIV" if documentos else None):
        try:
            if s is not None and s.is_dir():
                sitios.append(archivos._dentro(s))
        except (Fallo, OSError):
            continue
    for sitio in sitios:
        for ruta in archivos.anda([], [sitio], 4000, MIRA / len(sitios))[0]:
            if ruta.suffix.lower() not in (*edita.WORD, *edita.EXCEL, ".pdf") or ruta.name.startswith("~") or not SE_LLAMA.search(agenda._plano(ruta.stem)):
                continue
            dichas = proyectos._palabras(ruta.stem)
            # En la carpeta del proyecto vale por estar ahi; en la de LIV tiene que nombrarlo.
            if sitio != sitios[0] or propia is None:
                if not (codigo and proyectos._seguidas(codigo, dichas)) and not suyas & {p for p in dichas if len(p) > 3}:
                    continue
            try:
                hallados.append((ruta.stat().st_mtime, ruta.suffix.lower() == ".pdf", ruta))
            except OSError:
                continue
    # De un documento y su PDF, el documento: es sobre el que se puede seguir.
    hallados = [h for h in hallados if not h[1] or not any(x[2].stem == h[2].stem and not x[1] for x in hallados)]
    return [r for _t, _pdf, r in sorted(hallados, reverse=True)][:4]


def _cifras(lista: list[dict]) -> set[float]:
    sale = set()
    for t in lista:
        if t.get("cifra") is not None:
            sale.add(round(t["cifra"], 2))
        for m in re.finditer(r"\d[\d.,]*\d|\d", t["texto"]):
            if (n := coteja._monto(m[0])) is not None:
                sale.add(round(n, 2))
    return sale


def _sin_cuenta(o: dict, archivo="") -> str:
    """La primera vez no hay cuenta: se ensena el ultimo que haya, para que diga de ahi el total y lo cobrado."""
    son = [archivos._dentro(Path(str(archivo).strip().strip('"')))] if str(archivo or "").strip() else _en_disco(o)
    como = ("Vuelve a llamar con `total` (los honorarios pactados enteros), `antes` (cada estado de pago ya hecho: concepto, porcentaje o monto, fecha y su archivo) y lo que se cobra ahora. "
            "No inventes ninguno: el que no salga escrito, pregúntalo.")
    if not son:
        return (f"Aún no llevo la cuenta de «{o['nombre']}» y no encuentro ningún estado de pago suyo. Pregúntale el total de los honorarios y si ya ha cobrado algo. {como} "
                "Si es el primero, sin `antes`.")
    dichos = "\n".join(f"- {r}" for r in son[1:])
    return (f"Aún no llevo la cuenta de «{o['nombre']}». Su último estado de pago parece {son[0]}" + (f". Hay más:\n{dichos}\n" if dichos else ". ")
            + f"{como}\n\nEsto dice el último:\n\n{archivos.leer(str(son[0]))}")


# ───── El siguiente ─────

def _antes(lista, total: float, moneda: str) -> list[dict]:
    sale = []
    for i, x in enumerate(lista if isinstance(lista, list) else [], 1):
        if not isinstance(x, dict):
            continue
        pct, monto = _parte(x.get("porcentaje"), x.get("monto"), total, moneda)
        fecha = str(x.get("fecha") or "").strip()
        try:
            fecha = dt.date.fromisoformat(fecha).isoformat() if fecha else ""
        except ValueError:
            fecha = m if re.fullmatch(r"\d{4}-\d\d-\d\d", m := coteja._fecha(fecha)) else ""
        ruta = str(x.get("archivo") or "").strip().strip('"')
        if ruta:
            ruta = str(archivos._dentro(Path(ruta)))
        sale.append({"id": uuid.uuid4().hex[:10], "n": i, "fecha": fecha, "concepto": agenda._texto(x.get("concepto"), CONCEPTO), "pct": pct, "monto": monto, "ruta": ruta, "t": 0.0, "total": total, "cobrado": "", "por": "", "luego": ""})
    return sale


def _escrito(c: dict, son: list[dict]) -> str:
    """Que lo que se da por bueno la primera vez este de verdad en el documento, y no en la cabeza del modelo."""
    ruta = next((Path(p["ruta"]) for p in reversed(son) if p["ruta"] and Path(p["ruta"]).is_file()), None)
    if ruta is None:
        return ""
    try:
        archivos.baja(ruta)
        hay = _cifras(coteja.trozos(ruta, ruta.suffix))
    except Fallo:
        return ""
    faltan = [d for d, n in (("el total", c["total"]), (f"lo cobrado en el n.º {son[-1]['n']}", son[-1]["monto"])) if not any(abs(n - x) <= 1 for x in hay)]
    return f"\nOJO: no veo {' ni '.join(faltan)} escrito en «{ruta.name}». Pregúntaselo antes de darlo por bueno." if faltan else ""


def _cuentas(c: dict, p: dict) -> str:
    s, m = suma(c, p["id"]), c["moneda"]
    linea = lambda que, n: f"- {que}: {dinero(n, m)}" + (f" ({_de_cien(n, s['total'])})" if s["total"] else "")      # noqa: E731
    return "\n".join((f"LA CUENTA, ya hecha. Copia estas cifras tal cual, sin calcular ninguna. Es el estado de pago n.º {p['n']}, con fecha {agenda.fecha_larga(dt.date.fromisoformat(p['fecha']))}"
                      + (f", por «{p['concepto']}»" if p["concepto"] else "") + ":", linea("Total de los honorarios", s["total"]), linea("Cobrado antes", s["antes"]),
                      linea("Este estado de pago", s["este"]), linea("Acumulado", s["acumulado"]), linea("Saldo por cobrar", s["saldo"])))


def _base(c: dict | None, archivo="") -> tuple[str, str]:
    """(formato, archivo): sobre que se hace. Primero lo que se diga, luego el ultimo de ese proyecto, y si no su formato."""
    if str(archivo or "").strip():
        return "", str(archivo)
    for p in reversed(c["pagos"] if c else []):
        if p["ruta"] and Path(p["ruta"]).suffix.lower() in (*edita.WORD, *edita.EXCEL) and Path(p["ruta"]).is_file():
            return "", p["ruta"]
    son = [f for f in formatos._todos() if SE_LLAMA.search(agenda._plano(f["nombre"]))]
    return (son[0]["id"], "") if len(son) == 1 else ("", "")


def _de_cero(o: dict, c: dict, p: dict) -> str:
    """Sin ningun documento suyo del que partir: uno sencillo, con el membrete de su empresa."""
    s, m, f = suma(c, p["id"]), c["moneda"], lambda n: dinero(n, m)
    lineas = [f"# Estado de pago N° {p['n']}", "", f"**Proyecto:** {o['nombre']}", "", *([f"**Cliente:** {o['cliente']}", ""] if o["cliente"] else []),
              f"**Fecha:** {agenda.fecha_larga(dt.date.fromisoformat(p['fecha']))}", "", "## Resumen", "", "| Concepto | % | Monto |", "|---|---|---|"]
    filas = [("Total de los honorarios", s["total"]), ("Cobrado antes", s["antes"]), (f"Este estado de pago{': ' + p['concepto'] if p['concepto'] else ''}", s["este"]), ("Acumulado", s["acumulado"]),
             ("Saldo por cobrar", s["saldo"])]
    lineas += [f"| {q.replace('|', '/')} | {_de_cien(n, s['total'])} | {f(n)} |" for q, n in filas]
    previos = [x for x in c["pagos"] if x["n"] < p["n"]]
    if previos:
        lineas += ["", "## Estados de pago anteriores", "", "| N° | Concepto | Fecha | Monto |", "|---|---|---|---|"]
        lineas += [f"| {x['n']} | {(x['concepto'] or '—').replace('|', '/')} | {agenda.fecha_larga(dt.date.fromisoformat(x['fecha'])) if x['fecha'] else '—'} | {f(x['monto'])} |" for x in previos]
    return "\n".join(lineas) + "\n"


def siguiente(a: dict, al_tocar=None) -> str:
    o = _obra(a.get("proyecto"))
    with CERROJO:
        todas = _todas()
        clave, c = _suya(o, todas)
        if c is None:
            if a.get("total") in (None, ""):
                return _sin_cuenta(o, a.get("archivo"))
            moneda = str(a.get("moneda") or "$").strip().upper().replace("USD", "US$").replace("CLP", "$").replace("EUR", "€")
            if moneda not in MONEDAS:
                raise Fallo("La moneda es $, UF, US$ o €.", "CUENTA_MONEDA", 400)
            total = _redondo(_cifra(a["total"], "el total"), moneda)
            c, nota = {"total": total, "moneda": moneda, "pagos": _antes(a.get("antes"), total, moneda)}, ""
            if c["pagos"]:
                nota = _escrito(c, c["pagos"])
        else:
            c, nota = {**c, "pagos": list(c["pagos"])}, ""
            if a.get("total") not in (None, "") and abs((nuevo := _redondo(_cifra(a["total"], "el total"), c["moneda"])) - c["total"]) > 0:
                nota = f"\nEl total pasa de {dinero(c['total'], c['moneda'])} a {dinero(nuevo, c['moneda'])}: díselo."
                c["total"] = nuevo
        lleva = suma(c)
        if lleva["saldo"] <= 0 and c["pagos"]:
            raise Fallo(f"«{o['nombre']}» ya tiene pedido el 100 %: {dinero(lleva['acumulado'], c['moneda'])}. Si el encargo creció, di el `total` nuevo.", "CUENTA_LLENA", 409)
        if a.get("resto") is True:
            pct, monto = None, lleva["saldo"]
            pct = _parte(None, monto, c["total"], c["moneda"])[0]
        else:
            pct, monto = _parte(a.get("porcentaje"), a.get("monto"), c["total"], c["moneda"])
        # El ultimo redondeo se lo come el ultimo cobro: 33 + 33 + 34 no deja un peso colgando.
        if 0 < abs(monto - lleva["saldo"]) <= len(c["pagos"]) + 1 and not MONEDAS[c["moneda"]]:
            monto = lleva["saldo"]
        if monto > lleva["saldo"] + 1e-6:
            raise Fallo(f"Se pasa: van {dinero(lleva['acumulado'], c['moneda'])} ({_de_cien(lleva['acumulado'], c['total'])}) y quedan {dinero(lleva['saldo'], c['moneda'])} "
                        f"({_de_cien(lleva['saldo'], c['total'])}). Has pedido {dinero(monto, c['moneda'])}.", "CUENTA_PASA", 409)
        hoy, ultimo = dt.date.today().isoformat(), c["pagos"][-1] if c["pagos"] else None
        if ultimo and ultimo["fecha"] == hoy and ultimo["monto"] == monto and ultimo["ruta"] and Path(ultimo["ruta"]).is_file() and a.get("otro") is not True:
            raise Fallo(f"Ese ya está hecho hoy: n.º {ultimo['n']}, {dinero(monto, c['moneda'])}, en {ultimo['ruta']}. Cámbialo ahí; o con otro=true si de verdad es uno más.", "CUENTA_YA", 409)
        p = {"id": uuid.uuid4().hex[:10], "n": (ultimo["n"] if ultimo else 0) + 1, "fecha": hoy, "concepto": agenda._texto(a.get("concepto"), CONCEPTO), "pct": pct, "monto": monto, "ruta": "", "t": time.time(), "total": c["total"], "cobrado": "", "por": "", "luego": ""}
        if len(c["pagos"]) >= CABEN:
            raise Fallo("No caben más estados de pago en ese proyecto.", "CUENTA_CABE", 409)
        formato, archivo = _base(c, a.get("archivo"))
        c["pagos"].append(p)
        dejado = []

        def toca(ruta, que):
            dejado.append(Path(ruta))
            if al_tocar:
                al_tocar(ruta, que)
        nombre = str(a.get("nombre") or "").strip() or f"EP-{p['n']:02d} {o['nombre']}"
        cuentas = _cuentas(c, p)
        if formato or archivo:
            suyo = bool(archivo)
            dicho = formatos.nuevo(formato, archivo, nombre, "", "", o["nombre"], toca, continua=(cuentas + "\n" + SIGUE) if suyo else "")
            dicho = dicho if suyo else f"{cuentas}\n\n{dicho}"
        else:
            ruta, membrete = archivos.deja(archivos.limpio(nombre, "Estado de pago") + ".docx", _de_cero(o, c, p), toca, proyecto=o["nombre"])
            dicho = (f"Hecho en {ruta}. No tiene ningún estado de pago ni formato suyo del que partir, así que es uno sencillo, ya con sus cifras: díselo, y que si te manda el suyo sigues ese. "
                     f"{membrete}\n{cuentas}")
        p["ruta"] = str(dejado[-1])
        todas[clave] = c
        _guarda(todas)                            # despues del documento: si no se ha podido hacer, no cuenta
    return dicho + nota


SIGUE = ("El documento es una copia de su estado de pago anterior. Cambia el número, la fecha, el porcentaje, el concepto y las cifras de la cuenta; lo que era «este» pasa a lo cobrado antes. "
         "Si lista los anteriores, añádele el último. Lo demás (cliente, proyecto, datos para pagar) es suyo y se queda.")


# ───── Que el documento diga la cuenta ─────

def _de_ruta(ruta) -> tuple[str, dict, dict] | None:
    suya = str(ruta)
    return next(((k, c, p) for k, c in _todas().items() for p in c["pagos"] if p["ruta"] and p["ruta"] == suya), None)


def sigue(de: Path, a: Path) -> None:
    """La revision siguiente de un estado de pago es el mismo estado de pago."""
    if str(de) == str(a) or _de_ruta(de) is None:
        return
    with CERROJO:
        todas = _todas()
        for c in todas.values():
            for p in c["pagos"]:
                if p["ruta"] == str(de):
                    p["ruta"] = str(a)
        try:
            _guarda(todas)
        except Fallo:
            pass                                  # el documento esta hecho: la cuenta sigue apuntando al de antes, que tambien esta


def _que_es(texto) -> str:
    llano = agenda._plano(texto)
    return next((que for que, cual in DICE if cual.search(llano)), "")


def _revisa(ruta: Path, c: dict, p: dict) -> list[str]:
    """Lo que el documento dice distinto de la cuenta."""
    s, m, lista = suma(c, p["id"]), c["moneda"], coteja._de_ahora(ruta)
    todo = agenda._plano(" ".join(t["texto"] for t in lista))
    con_impuesto, mal, vistos = bool(CON_IMPUESTO.search(todo)), [], set()
    # Tambien valen: uno de los anteriores suelto, y llamar «saldo» al ultimo cobro.
    vale = {"antes": [x["monto"] for x in c["pagos"] if x["n"] < p["n"]], "saldo": [] if s["saldo"] else [s["este"]]}
    for t in lista:
        junto = str(t.get("al_lado") or "")
        if t.get("cifra") is not None:
            trozos = [(junto or t.get("arriba"), t["cifra"])]
        elif "|" in t["fila"] or t.get("arriba") or junto:
            n = coteja._monto(t["texto"]) if re.search(r"\d", t["texto"]) and "%" not in t["texto"] else None
            trozos = [(junto if _que_es(junto) else t.get("arriba"), n)]
        else:
            trozos = [(x[1], coteja._monto(x[2])) for x in re.finditer(r"((?:[^:.;\n]|\.(?!\s)){4,60}?)\s*(?:es de|son|asciende a|:|de)?\s*((?:US\$|\$|€)\s?\d[\d.,]*\d|\d[\d.,]*\d?\s?(?:UF|€)\b)", t["texto"])]
        for rotulo, n in trozos:
            que = _que_es(rotulo)
            if n is None:
                continue
            vistos.add(round(n, 2))
            if not que or CON_IMPUESTO.search(agenda._plano(rotulo)) or que == "este" and con_impuesto or n < 100 and not MONEDAS[m] and s[que] >= 1000:      # un porcentaje en su columna
                continue
            if all(abs(n - x) > 1.01 * 10 ** -MONEDAS[m] for x in (s[que], *vale.get(que, []))) and (dicho := f"{LLAMA[que].capitalize()} dice {dinero(n, m)} y es {dinero(s[que], m)}.") not in mal:
                mal.append(dicho)
    if not any(abs(n - s["este"]) <= 1 for n in vistos | _cifras(lista)):
        mal.append(f"No veo el monto de este estado de pago, {dinero(s['este'], m)}.")
    if p["pct"] is not None and "%" in todo and not re.search(rf"(?<![\d,.]){re.escape(tanto(p['pct'])[:-2])}(?:[.,]0+)?\s?%", todo):
        mal.append(f"No veo su porcentaje, {tanto(p['pct'])}.")
    return mal[:8]


def estado(ruta) -> dict | None:
    """Para la tarjeta del documento: que cobro es, por donde va el proyecto y si lo escrito cuadra."""
    hay = _de_ruta(ruta)
    if hay is None:
        return None
    _k, c, p = hay
    s, m = suma(c, p["id"]), c["moneda"]
    try:
        mal = _revisa(Path(ruta), c, p)
    except (Fallo, OSError):
        mal = []
    de = lambda n: max(0.0, min(100.0, round(n / s["total"] * 100, 2)))      # noqa: E731
    return {"id": p["id"], "n": p["n"], "este": dinero(s["este"], m), "pct": tanto(p["pct"]) or _de_cien(s["este"], s["total"]), "total": dinero(s["total"], m), "acumulado": dinero(s["acumulado"], m),
            "lleva": _de_cien(s["acumulado"], s["total"]), "saldo": dinero(s["saldo"], m), "barra": [de(s["antes"]), de(s["este"])], "mal": mal}


def nota(ruta) -> str:
    """Lo que se le dice a Claude al cambiar el documento."""
    v = estado(ruta)
    if v is None:
        return ""
    if v["mal"]:
        return f"\nLA CUENTA NO CUADRA con el estado de pago n.º {v['n']}. Corrígelo ahora:\n" + "\n".join("- " + x for x in v["mal"])
    return f"\nLa cuenta cuadra: n.º {v['n']}, {v['este']} ({v['pct']}); llevas {v['acumulado']} y quedan {v['saldo']}."


# ───── Lo que ya le han pagado ─────

def pagados(o: dict, c: dict) -> dict[str, str]:
    """Los que constan pagados, y por que: lo dijo la persona, lo dice Monday, o hay un pago registrado desde aqui por ese monto y
    despues de esa fecha. Cada pago registrado cuenta para uno solo."""
    out = {p["id"]: f"Pagado, según {p['por']}" if p["por"] else f"Pagado: lo dijiste el {agenda.fecha_larga(dt.date.fromisoformat(p['cobrado']))}" for p in c["pagos"] if p["cobrado"]}
    if not o["p"]:
        return out
    todo, lista = vinculos._todo(), proyectos._todo()["proyectos"]
    libres = [r for r in pagado._todo()["pagos"] if r["quedo"] in (pagado.BIEN, pagado.PARTE) and pagado._obra(r, todo, lista) == o["p"]["id"]]
    for p in c["pagos"]:
        if p["id"] in out:
            continue
        suyo = next((r for r in libres if (n := coteja._monto(r["dice"]["importe"])) is not None and abs(n - p["monto"]) <= 1
                     and (r["dice"]["fecha"] or dt.date.fromtimestamp(r["cuando"]).isoformat()) >= p["fecha"]), None)
        if suyo:
            libres.remove(suyo)
            out[p["id"]] = f"Pagado: lo registraste el {pagado._dia(suyo['cuando'])}"
    return out


def _cambia(clave: str, cual: str, **con) -> dict:
    with CERROJO:
        todas = _todas()
        p = next((p for p in todas.get(clave, {}).get("pagos", []) if p["id"] == str(cual)), None)
        if p is None:
            raise Fallo("Ese estado de pago ya no está en la cuenta.", "CUENTA_NADA", 404)
        p.update(con)
        _guarda(todas)
        return p


def pon_cobrado(clave: str, cual: str, dia: str, por: str = "") -> dict:
    """Ya se lo pagaron. Sin dia: que no, que todavia falta."""
    return _cambia(clave, cual, cobrado=dia, por=por if dia else "", luego="")


def pon_dicho(clave: str, cual: str, luego: str) -> None:
    """Ya se le ha avisado de ese: hasta ese dia, no se repite."""
    _cambia(clave, cual, luego=luego)


# ───── Verla, corregirla ─────

def vista(o: dict) -> dict | None:
    """Para la ficha del proyecto."""
    clave, c = _suya(o, _todas())
    if c is None:
        return None
    s, m, constan, hoy = suma(c), c["moneda"], pagados(o, c), dt.date.today()
    ya, de = sum(p["monto"] for p in c["pagos"] if p["id"] in constan), lambda n: max(0.0, min(100.0, round(n / c["total"] * 100, 2)))
    hace = lambda p: "" if p["id"] in constan or not p["fecha"] or not p["t"] else (hoy - dt.date.fromisoformat(p["fecha"])).days      # noqa: E731
    return {"clave": clave, "total": dinero(c["total"], m), "acumulado": dinero(s["acumulado"], m), "lleva": _de_cien(s["acumulado"], c["total"]) or "0 %", "saldo": dinero(s["saldo"], m), "pagado": dinero(ya, m) if ya else "",
            "barra": [de(ya), de(s["acumulado"]) - de(ya)],
            "pagos": [{"id": p["id"], "pagado": constan.get(p["id"], ""), "mio": bool(p["cobrado"]), "hace": hace(p), "avisa": bool(p["t"]), "n": p["n"], "concepto": p["concepto"], "pct": tanto(p["pct"]) or _de_cien(p["monto"], c["total"]), "monto": dinero(p["monto"], m),
                       "fecha": agenda.fecha_larga(dt.date.fromisoformat(p["fecha"])) if p["fecha"] else "", "archivo": Path(p["ruta"]).name if p["ruta"] and Path(p["ruta"]).is_file() else ""}
                      for p in reversed(c["pagos"])]}


def quita(clave: str, cual="") -> dict:
    """Uno que al final no se cobra, o la cuenta entera. El documento se queda donde esta."""
    with CERROJO:
        todas = _todas()
        c = todas.get(clave)
        if c is None:
            raise Fallo("Ese proyecto no tiene cuenta.", "CUENTA_NADA", 404)
        if not cual:
            fuera = todas.pop(clave)
            _guarda(todas)
            return fuera
        p = next((p for p in c["pagos"] if cual in (p["id"], str(p["n"]))), None)
        if p is None:
            raise Fallo(f"No hay ningún estado de pago n.º {str(cual)[:10]} en esa cuenta.", "CUENTA_NADA", 404)
        if p is not c["pagos"][-1]:
            raise Fallo("Solo se quita el último: los de después parten de él.", "CUENTA_ORDEN", 409)
        c["pagos"].remove(p)
        _guarda(todas)
    return p


def _dice(o: dict) -> str:
    v = vista(o)
    if v is None:
        return f"No llevo la cuenta de «{o['nombre']}» todavía: empieza al hacer su primer estado de pago conmigo."
    filas = "\n".join(f"- n.º {p['n']}{', ' + p['concepto'] if p['concepto'] else ''}: {p['monto']} ({p['pct']})" + (f", {p['fecha']}" if p["fecha"] else "") + f". {p['pagado'] or 'No me consta pagado'}."
                      for p in reversed(v["pagos"]))
    return (f"«{o['nombre']}»: total {v['total']}; pedido {v['acumulado']} ({v['lleva']}); quedan {v['saldo']}.\n{filas or 'Ningún estado de pago todavía.'}\n"
            "Es lo que se ha pedido cobrar. Si ha entrado o no, lo dice su banco, o Monday.")


def usa(a: dict, al_tocar=None) -> str:
    que = str(a.get("que") or "siguiente")
    if que == "siguiente":
        return siguiente(a, al_tocar)
    o = _obra(a.get("proyecto"))
    if que == "ver":
        return _dice(o)
    if que == "quitar":
        p = quita(_suya(o, _todas())[0], str(a.get("n") or ""))
        return (f"Quitado de la cuenta el n.º {p['n']}. Su documento sigue donde estaba.\n" if "n" in p else "Quitada la cuenta entera. Los documentos siguen donde estaban.\n") + _dice(o)
    if que == "pagado":
        clave, c = _suya(o, _todas())
        p = next((p for p in (c or {}).get("pagos", []) if str(p["n"]) == str(a.get("n") or "")), None)
        if p is None:
            raise Fallo("Di cuál, en `n`. " + _dice(o), "CUENTA_NADA", 404)
        pon_cobrado(clave, p["id"], "" if a.get("falta") is True else dt.date.today().isoformat())
        return ("Apuntado como pagado, solo en la cuenta de LIV. En Monday no se ha tocado nada: eso es registrar_pago.\n" if a.get("falta") is not True else "Apuntado: todavía no se lo han pagado.\n") + _dice(o)
    raise Fallo("`que` es: siguiente, ver, pagado, pendientes o quitar.", "CUENTA_QUE", 400)


def ve(a: dict) -> str:
    que = {"ver": "cuenta de un proyecto", "quitar": "quitar un estado de pago", "pagado": "estado de pago pagado", "pendientes": "lo que falta por cobrar"}.get(str(a.get("que")), "estado de pago")
    cuanto = f"{str(a['porcentaje']).replace('%', '').strip()} %" if a.get("porcentaje") not in (None, "") else ""
    return " · ".join(x for x in (que, str(a.get("proyecto") or "")[:44], cuanto) if x)


def desde_ventana(o: dict, dato: dict) -> None:
    """Un clic en la ficha del proyecto: abrir uno, o quitar el ultimo."""
    clave, c = _suya(o, _todas())
    if dato.get("quita"):
        quita(clave, str(dato["quita"]))
        return
    if dato.get("pagado") or dato.get("falta"):
        pon_cobrado(clave, str(dato.get("pagado") or dato["falta"]), dt.date.today().isoformat() if dato.get("pagado") else "")
        return
    p = next((p for p in (c or {}).get("pagos", []) if p["id"] == str(dato.get("abre") or "")), None)
    if p is None or not p["ruta"]:
        raise Fallo("Ese estado de pago ya no está en la cuenta.", "CUENTA_NADA", 404)
    real = archivos._dentro(Path(p["ruta"]))
    if not real.is_file():
        raise Fallo(f"«{real.name}» ya no está donde estaba.", "CUENTA_ARCHIVO", 404)
    pc._lanza(str(real), real.name)
    tablero.anota_archivo(real, "abierto")


def quita_de_ruta(ruta) -> None:
    """Desde la tarjeta del documento: ese no se cobra."""
    hay = _de_ruta(ruta)
    if hay is None:
        raise Fallo("Ese documento no está en ninguna cuenta.", "CUENTA_NADA", 404)
    quita(hay[0], hay[2]["id"])
