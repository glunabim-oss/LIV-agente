"""El sistema entero que la persona tiene en Monday: que tablero enlaza con cual, de donde sale cada columna espejo, las
formulas, los subelementos y lo que hacen las automatizaciones, comparado con su guia. Solo lee.

El mapa (monday.py) sabe que hay en cada tablero; esto sabe como se unen. Lo que se espera lo dice la guia, con lineas asi:

    Area: Finanzas
    Columnas: Monto Bruto, Fecha de Pago
    Enlaza con: Cartera Clientes
    Subelementos: Participante, Monto Liquidado
    Con «Ganado», Monday crea en: Pagos Clientes, Proyectos en Desarrollo o Proyectos Terminados
    Con «Pre-Cierre», Monday lo mueve a: CRM / Licitaciones
    Es una carpeta          Es un panel

Una automatizacion no siempre se deja leer, asi que se comprueba por lo que deja hecho: si cada fila «Ganado» tiene la
suya en los tableros donde Monday tenia que crearla. De las filas solo se guardan cuentas y unos pocos nombres, en este PC.
"""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

from . import lugar, monday, monday_api, monday_guia, monday_proyectos, monday_reglas, monday_tablero, pc
from .errores import Fallo

DE_UNA = 10                      # tableros por consulta
FILAS_SUB = 100                  # filas en las que se cuentan los subelementos
NOMBRES = 6                      # los que faltan que se guardan por su nombre
COSAS = 200
RECIENTE = 3600                  # un mapa mas viejo que esto se vuelve a recorrer antes

_L = r"^[-*•\s]*"
_AREA = re.compile(_L + r"[aá]rea\s*:\s*(.+)$", re.I)
_COLUMNAS = re.compile(_L + r"columnas\s*:\s*(.+)$", re.I)
_ENLAZA = re.compile(_L + r"enlaza con\s*:\s*(.+)$", re.I)
_SUB = re.compile(_L + r"subelementos\s*:\s*(.+)$", re.I)
_CON = re.compile(_L + r"con «([^»]+)»,?\s*monday (crea en|lo mueve a)\s*:\s*(.+)$", re.I)
_ES = re.compile(_L + r"es (?:una|un) (carpeta|panel)\b", re.I)

_lista, _linea, _misma = monday._lista, monday._linea, monday_reglas._misma


_n = lambda n, una, varias: f"{n} {una if n == 1 else varias}"                       # noqa: E731


# ───── Lo que dice la guia ────────────────────────────────────────────────

def _lee(texto: str) -> dict:
    d = {"area": "", "es": "", "columnas": [], "enlaza": [], "sub": [], "con": []}
    for linea in texto.splitlines():
        if m := _AREA.match(linea):
            d["area"] = m[1].strip(" .")
        elif m := _COLUMNAS.match(linea):
            d["columnas"] += monday_reglas._trozos(m[1])
        elif m := _ENLAZA.match(linea):
            d["enlaza"] += monday_reglas._trozos(m[1])
        elif m := _SUB.match(linea):
            d["sub"] += monday_reglas._trozos(m[1])
        elif m := _CON.match(linea):
            d["con"] += [{"estado": m[1].strip(), "como": m[2].lower().split()[0].replace("lo", "mueve"), "a": x} for x in monday_reglas._trozos(m[3])]
        elif m := _ES.match(linea):
            d["es"] = m[1].lower()
    return d


def _apartados() -> list[dict]:
    """Los de la guia que dicen algo que se pueda comprobar, con sus reglas."""
    out: dict[str, dict] = {}
    for p in monday_guia._hay().get("partes") or []:
        titulo = re.sub(r" \(sigue \d+\)$", "", p["t"])
        uno = out.setdefault(titulo, {"t": titulo, "texto": ""})
        uno["texto"] += p["d"] + "\n"
    sale = []
    for uno in out.values():
        dice, reglas = _lee(uno["texto"]), monday_reglas._lee(uno["texto"])
        if any(dice.values()) or any(reglas.values()):
            sale.append({"t": uno["t"], **dice, "reglas": reglas})
    return sale


# ───── Leer como esta montado ─────────────────────────────────────────────

def _ajustes(c: dict) -> dict:
    a = c.get("settings")
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            a = {}
    a = a if isinstance(a, dict) else {}
    return a["settings"] if isinstance(a.get("settings"), dict) else a


def _ids(x) -> list[str]:
    return [str(i) for i in (x if isinstance(x, list) else [x]) if str(i or "").isdigit()]


def _de_donde(a: dict) -> tuple[str, dict[str, list[str]]]:
    """De una columna espejo: por que columna de enlace mira, y que columnas de que tablero ensena."""
    por = a.get("relation_column")
    por = next((k for k, si in por.items() if si), "") if isinstance(por, dict) else ""
    ve = a.get("displayed_linked_columns")
    if isinstance(ve, dict):
        ve = [{"board_id": k, "column_ids": v} for k, v in ve.items()]
    return por, {str(x.get("board_id")): [str(i) for i in x.get("column_ids") or []] for x in _lista(ve)}


def _formula(texto, titulos: dict) -> str:
    return _linea(re.sub(r"\{(\w+)(?:#[^{}]*)?\}", lambda m: "«" + titulos.get(m[1], m[1]) + "»", str(texto or "")), 400)


def _uno(b: dict) -> dict:
    """Un tablero como lo da `esqueleto`. Lo que apunta a otros va con su identificador; el nombre se pone al ensenarlo."""
    columnas = [c for c in _lista(b.get("columns")) if not c.get("archived")]
    titulos = {str(c.get("id")): _linea(c.get("title"), 80) for c in columnas}
    t = {"id": str(b["id"]), "nombre": _linea(b.get("name"), 120), "filas": int(b.get("items_count") or 0), "vivo": str(b.get("state") or "active") == "active",
         "escribo": str(b.get("access_level") or "edit") == "edit", "grupos": [_linea(g.get("title"), 60) for g in _lista(b.get("groups")) if not g.get("archived")],
         "columnas": [], "enlaza": [], "espejos": [], "formulas": [], "sub": ""}
    for c in columnas:
        cual, tipo, a = str(c.get("id") or ""), str(c.get("type") or ""), _ajustes(c)
        una = {"id": cual, "titulo": titulos[cual], "tipo": tipo}
        if tipo in ("status", "dropdown"):
            una["estados"] = [e["n"] for e in monday._estados(c.get("settings"))]
        t["columnas"].append(una)
        if tipo == "board_relation":
            t["enlaza"].append({"id": cual, "n": titulos[cual], "a": _ids(a.get("boardIds") or a.get("boardId"))})
        elif tipo in ("mirror", "lookup"):
            por, ve = _de_donde(a)
            t["espejos"].append({"id": cual, "n": titulos[cual], "por": por, "de": ve})
        elif tipo == "formula":
            usa = re.findall(r"\{(\w+)(?:#[^{}]*)?\}", str(a.get("formula") or ""))
            t["formulas"].append({"id": cual, "n": titulos[cual], "dice": _formula(a.get("formula"), titulos), "faltan": sorted({u for u in usa if u not in titulos})})
        elif tipo == "subtasks":
            t["sub"] = next(iter(_ids(a.get("boardIds") or a.get("boardId"))), "")
    return t


def _esqueletos(ids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(ids), DE_UNA):
        monday._paso("Mirando cómo se enlazan los tableros", min(i + DE_UNA, len(ids)), len(ids))
        for b in _lista(monday_api.pide("esqueleto", monday_tablero._tuya(), t=ids[i:i + DE_UNA], n=DE_UNA).get("boards")):
            if b.get("id"):
                out[str(b["id"])] = _uno(b)
    return out


def _subelementos(t: dict) -> dict | None:
    """Cuantos lleva cada fila. No se lee ninguno por dentro."""
    hay = _lista(monday_api.pide("subelementos", monday_tablero._tuya(), t=[t["id"]], n=FILAS_SUB).get("boards"))
    hoja = hay[0].get("items_page") if hay and isinstance(hay[0].get("items_page"), dict) else None
    if hoja is None:
        return None
    cuantos = [len(_lista(x.get("subitems"))) for x in _lista(hoja.get("items"))]
    return {"filas": len(cuantos), "con": sum(1 for n in cuantos if n), "mas": max(cuantos, default=0)}


# ───── Las filas: solo para contar ────────────────────────────────────────

def _claves(t: dict, filas: list[dict]) -> list[dict]:
    """De cada fila, su codigo de proyecto y su nombre, y todo lo que la nombra."""
    codigo = monday_proyectos._columna(t, monday_proyectos.CODIGO, monday_proyectos.CALLA)
    estados = [c["id"] for c in t["columnas"] if c["tipo"] == "status"]
    enlaces = [c["id"] for c in t["columnas"] if c["tipo"] in ("board_relation", "mirror", "lookup")]
    P = monday_proyectos._palabras
    out = []
    for f in filas:
        cod = monday_proyectos._texto(f, codigo) if codigo else ""
        out.append({"nombre": f["nombre"], "codigo": P(cod), "palabras": P(f["nombre"]), "estados": [monday_proyectos._texto(f, i) for i in estados],
                    "dice": [P(f["nombre"]), P(cod), *(P(monday_proyectos._texto(f, i)) for i in enlaces)]})
    return out


def _es_el_mismo(de: dict, otra: dict) -> bool:
    for clave, letras in ((de["codigo"], 3), (de["palabras"], 6)):
        if len("".join(clave)) >= letras and any(monday_proyectos._dentro(clave, d) for d in otra["dice"]):
            return True
    return False


def _repetidas(claves: list[dict]) -> dict:
    """Nombres iguales, y cuantas filas comparten codigo: asi se sabe si una fila es un proyecto o una cuota."""
    nombres = Counter(" ".join(c["palabras"]) for c in claves if c["palabras"])
    codigos = Counter(" ".join(c["codigo"]) for c in claves if c["codigo"])
    iguales = {n for n, c in nombres.items() if c > 1}
    vistos = list(dict.fromkeys(c["nombre"] for c in claves if " ".join(c["palabras"]) in iguales))
    return {"filas": len(claves), "nombres": len(iguales), "cuales": vistos[:NOMBRES], "codigos": len(codigos),
            "codigos_varias": sum(1 for c in codigos.values() if c > 1), "mas": max(codigos.values(), default=0)}


# ───── Comparar ───────────────────────────────────────────────────────────

class _Mira:
    """Una pasada: lo leido, lo que dice la guia y lo que no cuadra."""

    def __init__(self, tableros: dict[str, dict], subs: dict[str, dict], apartados: list[dict]):
        self.t, self.subs, self.apartados = tableros, subs, apartados
        self.mapa = {t["id"]: t for t in monday._tableros()}
        self.cosas: list[dict] = []
        self.filas: dict[str, list[dict] | None] = {}
        for a in apartados:
            a["tableros"] = []
        for t in tableros.values():
            m = self.mapa.get(t["id"]) or {}
            t.update(carpeta=m.get("carpeta", ""), espacio=m.get("espacio", ""), area="", autos=m.get("automatismos"))
            # Con la guia: por su nombre; si no, por la carpeta en la que esta.
            suyos = {p["t"] for p in monday_reglas.apartados({"nombre": t["nombre"], "carpeta": t["carpeta"]})}
            for a in apartados:
                if a["t"] in suyos and a["es"] != "panel":
                    a["tableros"].append(t["id"])
                    t["area"] = t["area"] or a["area"]

    def nombre(self, cual: str) -> str:
        return (self.t.get(cual) or self.mapa.get(cual) or {}).get("nombre") or f"un tablero que no veo ({cual})"

    def di(self, nivel: str, donde: str, texto: str, quienes=()) -> None:
        """`quienes`: nombres de filas. Se ven en la ventana y no salen en el informe."""
        if len(self.cosas) < COSAS and not any(c["donde"] == donde and c["d"] == texto for c in self.cosas):
            self.cosas.append({"n": nivel, "donde": donde, "d": texto, **({"q": list(quienes)[:NOMBRES]} if quienes else {})})

    def busca(self, dicho: str) -> tuple[str, list[str]]:
        """Un nombre de la guia: («tablero» o «carpeta», sus tableros)."""
        def suyos(de):
            hay = [t["id"] for t in self.t.values() if de(t) and _misma(de(t), dicho)]
            busca = set(monday_guia._raices(dicho))
            parecidos = [t["id"] for t in self.t.values() if de(t) and busca and busca <= set(monday_guia._raices(de(t)))] if not hay else []
            return hay or (parecidos if len({de(self.t[i]) for i in parecidos}) == 1 else [])
        if hay := suyos(lambda t: t["nombre"]):
            return "tablero", hay
        return "carpeta", suyos(lambda t: t["carpeta"])

    def lee(self, cual: str) -> list[dict] | None:
        """Las filas de un tablero, una sola vez; nada si Monday no las da."""
        if cual not in self.filas:
            monday._paso(f"Contando en «{self.nombre(cual)}»")
            try:
                self.filas[cual] = _claves(self.t[cual], monday_proyectos._enteras(self.t[cual])[0])
            except Fallo as fallo:
                if monday._grave(fallo):
                    raise
                self.filas[cual] = None
        return self.filas[cual]

    # ───── lo que esta roto, diga lo que diga la guia ─────
    def montaje(self, t: dict) -> None:
        suyo = next((a["t"] for a in self.apartados if t["id"] in a["tableros"] and not a["es"]), t["nombre"])     # como lo llama la guia
        d = lambda nivel, texto: self.di(nivel, suyo, texto)                            # noqa: E731
        ids = {c["id"] for c in t["columnas"]}
        if not t["escribo"]:
            d("ojo", "Con tu cuenta solo se puede mirar: ahí no podré registrar nada.")
        for e in t["enlaza"]:
            if not e["a"]:
                d("mal", f"La columna «{e['n']}» es de enlace, pero no está enlazada con ningún tablero.")
            elif perdidos := [i for i in e["a"] if i not in self.t and i not in self.mapa]:
                d("ojo", f"«{e['n']}» enlaza con {_n(len(perdidos), 'tablero que no veo: archivado', 'tableros que no veo: archivados')} o sin permiso.")
        for e in t["espejos"]:
            if e["por"] and e["por"] not in ids:
                d("mal", f"La columna espejo «{e['n']}» mira por una columna de enlace que ya no existe.")
            for cual, suyas in e["de"].items():
                otro = self.t.get(cual)
                if otro and (faltan := [i for i in suyas if i not in {c["id"] for c in otro["columnas"]}]):
                    d("mal", f"La columna espejo «{e['n']}» enseña {'una columna' if len(faltan) == 1 else 'columnas'} de «{otro['nombre']}» que ya no {'está' if len(faltan) == 1 else 'están'}.")
        for f in t["formulas"]:
            if f["faltan"]:
                d("mal", f"La fórmula «{f['n']}» usa una columna que ya no está.")

    # ───── lo que pide la guia ─────
    def _parecida(self, columnas: list[dict], pide: str) -> str:
        busca = set(monday_guia._raices(pide))
        hay = [c["titulo"] for c in columnas if busca and busca & set(monday_guia._raices(c["titulo"]))]
        return f" Lo más parecido es «{hay[0]}»." if len(hay) == 1 else ""

    def apartado(self, a: dict) -> None:
        if a["es"] == "panel":
            return
        suyos = [self.t[i] for i in a["tableros"]]
        if not suyos:
            busca = set(monday_guia._raices(a["t"]))
            cerca = [t["nombre"] for t in self.t.values() if busca & set(monday_guia._raices(t["nombre"]))][:3]
            self.di("mal", a["t"], ("Tu guía habla de esta carpeta y no la encuentro, o está vacía." if a["es"] == "carpeta" else "Tu guía habla de este tablero y no lo encuentro.")
                    + (" Los que se parecen: " + ", ".join(f"«{n}»" for n in cerca) + "." if cerca else ""))
            return
        if len(suyos) > 1 and a["es"] != "carpeta" and not all(t["carpeta"] and _misma(t["carpeta"], a["t"]) for t in suyos):
            self.di("ojo", a["t"], "Hay varios tableros con ese nombre: " + ", ".join(f"«{t['nombre']}» [{t['id']}]" for t in suyos[:4]) + ".")
        r, faltas = a["reglas"], Counter()
        piden = list(dict.fromkeys(a["columnas"] + r["no"] + [c for _, cs in r["antes"] for c in cs]))
        estados = list(dict.fromkeys([e for e, _ in r["antes"]] + [x for e, de in r["desde"] for x in (e, *de)] + [c["estado"] for c in a["con"]]))
        for t in suyos:
            for c in piden:
                if not any(_misma(x["titulo"], c) for x in t["columnas"]):
                    faltas[f"No está la columna «{c}»." + self._parecida(t["columnas"], c)] += 1
            hay = {monday_reglas._estado(e) for c in t["columnas"] for e in c.get("estados") or []}
            for e in estados:
                if monday_reglas._estado(e) not in hay:
                    faltas[f"Ninguna columna de estado tiene «{e}»."] += 1
            for otro in a["enlaza"]:
                van = set(self.busca(otro)[1])
                if not any(van & set(e["a"]) for e in t["enlaza"]):
                    faltas[f"Ninguna columna lo enlaza con «{otro}»."] += 1
            if a["sub"]:
                suyas = (self.subs.get(t["sub"]) or {}).get("columnas")
                if suyas is None:
                    faltas["Tu guía cuenta con subelementos y no los encuentro."] += 1
                for c in a["sub"] if suyas else []:
                    if not any(_misma(x["titulo"], c) for x in suyas):
                        faltas[f"En los subelementos no está la columna «{c}»." + self._parecida(suyas, c)] += 1
        for texto, n in faltas.items():
            self.di("mal", a["t"], texto + (f" Pasa en {n} de sus {len(suyos)} tableros." if len(suyos) > 1 else ""))

    def efectos(self, a: dict) -> list[dict]:
        """Lo que Monday tendria que haber hecho solo, contado en las filas."""
        out = []
        if not a["con"] or not a["tableros"]:
            return out
        t = self.t[a["tableros"][0]]
        filas = self.lee(t["id"])
        for c in a["con"]:
            pide = monday_reglas._estado(c["estado"])
            suya = None if t["autos"] is None else sum(1 for x in t["autos"] if x["va"] and re.search(rf"(?<!\w){re.escape(pc.plano(c['estado']))}(?!\w)", pc.plano(x["n"])))
            uno = {"estado": c["estado"], "como": c["como"], "a": c["a"], "autos": suya, "total": None, "estan": None}
            out.append(uno)
            hay = [self.busca(x) for x in re.split(r"\s+o\s+", c["a"])]          # «En marcha o Terminadas»: en cualquiera de ellas
            destino = [i for _, ids in hay for i in ids]
            if filas is None:
                self.di("ojo", a["t"], f"No he podido leer sus filas: no sé si «{c['estado']}» hace su parte en «{c['a']}».")
                continue
            asi = [f for f in filas if any(monday_reglas._estado(e) == pide for e in f["estados"])]
            uno["total"] = len(asi)
            if c["como"] == "mueve":
                uno["estan"] = 0 if asi else None
                if asi:
                    self.di("ojo", a["t"], f"{_n(len(asi), 'fila sigue', 'filas siguen')} aquí en «{c['estado']}»: Monday tenía que pasarlo a «{c['a']}».", [f["nombre"] for f in asi])
                continue
            if not destino:
                self.di("ojo", a["t"], f"No encuentro «{c['a']}», donde «{c['estado']}» tiene que crear algo.")
                continue
            P = monday_proyectos._palabras                     # en una carpeta hay un tablero por proyecto: se busca en sus nombres
            otras = [{"dice": [P(self.nombre(i))]} for clase, ids in hay if clase == "carpeta" for i in ids]
            leidos = [self.lee(i) for clase, ids in hay if clase == "tablero" for i in ids]
            if None in leidos:
                self.di("ojo", a["t"], f"No he podido leer «{c['a']}»: no sé si «{c['estado']}» crea allí lo suyo.")
                continue
            otras += [f for suyas in leidos for f in suyas]
            faltan = [f for f in asi if not any(_es_el_mismo(f, o) for o in otras)]
            uno["estan"] = len(asi) - len(faltan)
            if faltan:
                self.di("ojo", a["t"], f"De {len(asi)} en «{c['estado']}», {_n(len(faltan), 'no aparece', 'no aparecen')} en «{c['a']}»: puede ser de antes de la automatización, o llamarse de otra forma.",
                        [f["nombre"] for f in faltan])
        return out

    def cuentas(self, a: dict) -> dict | None:
        """Solo de los tableros que la guia nombra, uno a uno: ni carpetas ni los de consulta."""
        if len(a["tableros"]) != 1 or a["es"] or a["reglas"]["consulta"]:
            return None
        cual = a["tableros"][0]
        filas = self.lee(cual)
        if not filas:
            return None
        n = _repetidas(filas)
        if n["nombres"] and not n["codigos_varias"]:
            self.di("ojo", a["t"], f"Hay {_n(n['nombres'], 'nombre repetido', 'nombres repetidos')}: puede ser el mismo registro dos veces.", n["cuales"])
        n.pop("cuales")
        if self.t[cual]["sub"]:
            monday._paso(f"Contando los subelementos de «{self.nombre(cual)}»")
            n["sub"] = _subelementos(self.t[cual])
        return n


def diagnostica() -> dict:
    """Todo. Si el mapa tiene ya un rato, primero se vuelve a recorrer."""
    if time.time() - float(monday._mapa().get("hecho") or 0) > RECIENTE:
        monday.aprende()
    ids = [t["id"] for t in monday._tableros()]
    if not ids:
        raise Fallo("No he encontrado ningún tablero en tu Monday.", "MONDAY_NINGUNO", 409)
    tableros = _esqueletos(ids)
    if not tableros:
        raise Fallo("Monday no me ha dado la estructura de ningún tablero.", "MONDAY_TABLERO", 502)
    subs = _esqueletos(sorted({t["sub"] for t in tableros.values() if t["sub"] and t["sub"] not in tableros}))
    m = _Mira(tableros, subs, _apartados())
    for t in tableros.values():
        m.montaje(t)
    for a in m.apartados:
        m.apartado(a)
    salen = []
    for a in m.apartados:
        salen.append({"t": a["t"], "area": a["area"], "es": a["es"], "tableros": a["tableros"], "consulta": a["reglas"]["consulta"], "efectos": m.efectos(a), "cuentas": m.cuentas(a)})
    primero = {"mal": 0, "ojo": 1}
    guia = monday_guia.panel()
    todo = {"hecho": time.time(), "guia": guia["nombre"] if guia else "", "tableros": list(tableros.values()), "subs": list(subs.values()), "apartados": salen,
            "cosas": sorted(m.cosas, key=lambda c: primero[c["n"]]), "sin_ver": [i for i in ids if i not in tableros]}
    lugar.guarda(lugar.MONDAY_SISTEMA, todo)
    return todo


# ───── Ensenarlo ──────────────────────────────────────────────────────────

def _todo() -> dict:
    got = lugar.lee(lugar.MONDAY_SISTEMA, {})
    return got if isinstance(got, dict) and isinstance(got.get("tableros"), list) else {}


def resumen() -> dict | None:
    d = _todo()
    return {"hecho": d["hecho"], "mal": sum(c["n"] == "mal" for c in d["cosas"]), "ojo": sum(c["n"] == "ojo" for c in d["cosas"])} if d else None


def _nombres(d: dict) -> dict[str, str]:
    return {t["id"]: t["nombre"] for t in [*monday._tableros(), *d["subs"], *d["tableros"]]}


def _une(d: dict, t: dict) -> dict:
    """Un tablero con los nombres de lo que toca, por los dos lados."""
    n = _nombres(d)
    por = {x["id"]: x for x in [*d["tableros"], *d["subs"]]}
    titulo = lambda tablero, columna: next((c["titulo"] for c in (por.get(tablero) or {}).get("columnas", []) if c["id"] == columna), columna)      # noqa: E731
    ve = lambda i: {"id": i, "n": n.get(i, "")}                                         # noqa: E731
    return {"da": [{"n": e["n"], "a": [ve(i) for i in e["a"]]} for e in t["enlaza"]],
            "recibe": [{**ve(o["id"]), "por": e["n"]} for o in d["tableros"] if o["id"] != t["id"] for e in o["enlaza"] if t["id"] in e["a"]],
            "espejos": [{"n": e["n"], "de": [{**ve(i), "c": [titulo(i, c) for c in cs]} for i, cs in e["de"].items()]} for e in t["espejos"]],
            "formulas": [{"n": f["n"], "dice": f["dice"]} for f in t["formulas"]],
            "sub": [c["titulo"] for c in (por.get(t["sub"]) or {}).get("columnas", []) if c["tipo"] != "name"]}


def panel() -> dict:
    d = _todo()
    if not d:
        return {"hecho": 0}
    de = {i: a for a in d["apartados"] for i in a["tableros"]}
    return {"hecho": d["hecho"], "guia": d["guia"], "cosas": d["cosas"], "sin_ver": len(d["sin_ver"]),
            "apartados": [{**{k: a[k] for k in ("t", "area", "es", "tableros")}, "efectos": [_ve_efecto(e) for e in a["efectos"]]} for a in d["apartados"]],
            "tableros": [{"id": t["id"], "n": t["nombre"], "area": t["area"], "carpeta": t["carpeta"], "espacio": t["espacio"], "filas": t["filas"], "en": (de.get(t["id"]) or {}).get("t", ""),
                          "autos": None if t["autos"] is None else [a["n"] for a in t["autos"] if a["va"]], "columnas": [c["titulo"] for c in t["columnas"] if c["tipo"] not in ("name", "subtasks")],
                          "cuentas": (de.get(t["id"]) or {}).get("cuentas"), **_une(d, t)} for t in d["tableros"]]}


def _dice_cuentas(n: dict | None) -> str:
    if not n:
        return ""
    out = [f"{n['filas']} filas leídas"]
    if n["codigos"]:
        out.append(f"{n['codigos']} proyectos distintos, {n['codigos_varias']} con más de una fila (hasta {n['mas']})")
    if n["nombres"]:
        out.append(f"{n['nombres']} nombres repetidos")
    if n.get("sub"):
        out.append(f"{n['sub']['con']} de {n['sub']['filas']} con subelementos (hasta {n['sub']['mas']})")
    return " · ".join(out)


def _visto(e: dict) -> tuple[str, bool | None]:
    """Lo que se ha visto en las filas, y si esta bien; nada si no se ha podido saber."""
    n = e["total"]
    if n is None:
        return "no lo he podido comprobar", None
    if e["como"] == "mueve":
        return (_n(n, "sigue sin moverse", "siguen sin moverse"), False) if n else ("ninguna fila atascada", True)
    if not n:
        return "aún no hay ninguno con ese estado", None
    return ("no lo he podido comprobar", None) if e["estan"] is None else (f"{e['estan']} de {n} están", e["estan"] == n)


def _ve_efecto(e: dict) -> dict:
    visto, bien = _visto(e)
    return {"t": f"Con «{e['estado']}», {'crea lo suyo en' if e['como'] == 'crea' else 'lo pasa a'} «{e['a']}»", "v": visto[0].upper() + visto[1:], "bien": bien}


def _dice_efecto(e: dict) -> str:
    verbo, visto = "crea en" if e["como"] == "crea" else "mueve a", _visto(e)[0]
    auto = "sus automatizaciones no se dejan ver" if e["autos"] is None else f"{e['autos']} automatizaciones activas nombran ese estado"
    return f"«{e['estado']}» {verbo} «{e['a']}»: {visto} · {auto}"


def un_tablero(cual: str) -> list[str]:
    """Las lineas que se anaden a lo que LIV lee de un tablero."""
    d = _todo()
    t = next((t for t in d.get("tableros") or [] if t["id"] == cual), None)
    if t is None:
        return []
    u, out = _une(d, t), []
    out += [f"ENLAZA: «{e['n']}» → " + (", ".join(f"«{x['n'] or x['id']}»" for x in e["a"]) or "ninguno") for e in u["da"]]
    out += ["LO ENLAZAN: " + ", ".join(f"«{x['n']}» (por «{x['por']}»)" for x in u["recibe"])] if u["recibe"] else []
    out += [f"ESPEJO (no se escribe): «{e['n']}» ← " + "; ".join(f"«{x['n'] or x['id']}»: {', '.join(x['c'])}" for x in e["de"]) for e in u["espejos"]]
    out += [f"FÓRMULA (no se escribe): «{f['n']}» = {f['dice']}" for f in u["formulas"]]
    if u["sub"]:
        out.append(f"SUBELEMENTOS, en su propio tablero (boardId {t['sub']}): " + ", ".join(u["sub"]))
    out += ["AL CAMBIAR DE ESTADO: " + _dice_efecto(e) for a in d["apartados"] if cual in a["tableros"] for e in a["efectos"]]
    return out


def dice() -> str:
    """Para Claude: lo que no cuadra y como se unen, sin las filas."""
    d = _todo()
    if not d:
        raise Fallo("Todavía no se ha hecho el diagnóstico de su Monday. La persona lo lanza en la pestaña «Monday», «Diagnóstico».", "MONDAY_SIN_DIAGNOSTICO", 404)
    out = [f"DIAGNÓSTICO DE SU MONDAY · hecho {monday._hace(d['hecho'])}" + (f" · comparado con «{d['guia']}»" if d["guia"] else " · sin guía con que compararlo"), "", "LO QUE NO CUADRA:"]
    out += [f"- {'MAL' if c['n'] == 'mal' else 'OJO'} · {c['donde']}: {c['d']}" for c in d["cosas"]] or ["- Nada."]
    out += ["", "CÓMO SE UNEN:"]
    for t in d["tableros"]:
        u = _une(d, t)
        if u["da"]:
            out.append(f"- «{t['nombre']}» → " + "; ".join(f"{', '.join(x['n'] or x['id'] for x in e['a']) or 'ninguno'} (por «{e['n']}»)" for e in u["da"]))
    out += ["- " + a["t"] + ": " + _dice_efecto(e) for a in d["apartados"] for e in a["efectos"]]
    return "\n".join(out)


def _de_proyecto(d: dict) -> set[str]:
    """Los que se llaman como un proyecto: lo dice la guia, o son varios iguales en la misma carpeta. En el informe van
    numerados, y solo los tres primeros."""
    out = {i for a in d["apartados"] if a["es"] == "carpeta" for i in a["tableros"]}
    iguales: dict = {}
    for t in d["tableros"]:
        if t["carpeta"]:
            iguales.setdefault((t["carpeta"], tuple(sorted(c["titulo"] for c in t["columnas"]))), []).append(t["id"])
    return out | {i for ids in iguales.values() if len(ids) >= 3 for i in ids}


def informe() -> str:
    """El resultado entero para darselo a quien desarrolla: estructura, identificadores y cuentas. Ningun nombre de fila."""
    d = _todo()
    if not d:
        raise Fallo("Primero hay que hacer el diagnóstico.", "MONDAY_SIN_DIAGNOSTICO", 409)
    out = ["# Diagnóstico de Monday", "", f"Hecho el {time.strftime('%d/%m/%Y a las %H:%M', time.localtime(d['hecho']))}. " + (f"Comparado con «{d['guia']}»." if d["guia"] else "Sin guía con que compararlo."),
           "Lleva cómo está montado y cuántas filas hay. No lleva ninguna fila: ni clientes, ni importes.", "", "## Lo que no cuadra", ""]
    out += [f"- {'**Mal**' if c['n'] == 'mal' else 'Ojo'} · {c['donde']}: {c['d']}" for c in d["cosas"]] or ["- Nada."]
    out += ["", "## Los apartados de la guía", ""]
    for a in d["apartados"]:
        out.append(f"- **{a['t']}**" + (f" ({a['area']})" if a["area"] else "") + ": " + ("es un panel, Monday no deja leerlos" if a["es"] == "panel" else _n(len(a["tableros"]), "tablero", "tableros"))
                   + (f" · {_dice_cuentas(a['cuentas'])}" if a["cuentas"] else ""))
        out += ["  - " + _dice_efecto(e) for e in a["efectos"]]
    por_carpeta: Counter = Counter()
    anonimo = _de_proyecto(d)
    alias = {i: f"tablero de proyecto {k}" for k, i in enumerate(sorted(anonimo), 1)}
    tapa = lambda texto: re.sub("|".join(re.escape(n) for n in sorted((t["nombre"] for t in d["tableros"] if t["id"] in anonimo and t["nombre"]), key=len, reverse=True)) or r"(?!)",      # noqa: E731
                                "tablero de proyecto", texto)
    out = [tapa(linea) for linea in out]
    out += ["", "## Tablero a tablero", ""]
    for t in d["tableros"]:
        if t["id"] in anonimo:
            por_carpeta[t["carpeta"]] += 1
            if por_carpeta[t["carpeta"]] > 3:
                continue
        nombre = alias.get(t["id"], t["nombre"])
        out += [f"### {nombre} [{t['id']}]", "", f"{t['espacio']}" + (f" / {t['carpeta']}" if t["carpeta"] else "") + f" · {t['filas']} filas · " + ("puedo escribir" if t["escribo"] else "solo puedo mirar"),
                "", "Columnas: " + "; ".join(f"{c['titulo']} `{c['id']}` {c['tipo']}" + (" {" + " / ".join(c["estados"]) + "}" if c.get("estados") else "") for c in t["columnas"]), "Grupos: " + ", ".join(t["grupos"])]
        out += [tapa(x) for x in un_tablero(t["id"])]
        sub = next((s for s in d["subs"] if s["id"] == t["sub"]), None)
        if sub:
            out.append("Columnas de los subelementos: " + "; ".join(f"{c['titulo']} `{c['id']}` {c['tipo']}" + (" {" + " / ".join(c["estados"]) + "}" if c.get("estados") else "") for c in sub["columnas"]))
        out += ["Automatizaciones: no se dejan ver"] if t["autos"] is None else [tapa(f"Automatización {'activa' if a['va'] else 'apagada'}: {a['n']}") for a in t["autos"]]
        out.append("")
    de_mas = {c: n - 3 for c, n in por_carpeta.items() if n > 3}
    out += [f"En «{c}» hay {n} tableros más, montados aparte." for c, n in de_mas.items()]
    return "\n".join(out) + "\n"


def guarda_informe() -> str:
    """En Descargas, para poder mandarlo. Devuelve donde ha quedado."""
    texto = informe()
    sitio = pc.carpeta("descargas") or Path.home()
    nombre, n = f"Diagnostico de Monday {time.strftime('%Y-%m-%d')}", 1
    ruta = Path(sitio) / f"{nombre}.md"
    while ruta.exists():
        n += 1
        ruta = Path(sitio) / f"{nombre} ({n}).md"
    try:
        ruta.write_text(texto, encoding="utf-8")
    except OSError:
        raise Fallo("No he podido guardarlo en Descargas.", "MONDAY_INFORME", 500) from None
    return str(ruta)


def olvida() -> None:
    lugar.guarda(lugar.MONDAY_SISTEMA, {})
