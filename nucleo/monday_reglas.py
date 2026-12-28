"""Las reglas de la guia que comprueba el programa, no el modelo.

En la guia de la persona (monday_guia.py), un apartado puede llevar lineas como estas, tal cual:

    Antes de «Pagado»: Monto Cancelado, Fecha de Pago, Documento
    A «Ganado» solo desde «Pre-Cierre»
    No escribir en: Monto Bruto, Saldo Pendiente
    Comprobantes: en las actualizaciones
    Solo consulta

Valen para el tablero que se llama como el apartado, o para los de esa carpeta. Se miran con los datos de Monday recien
leidos, antes de pedir permiso. La primera vez que un cambio se salta una, no se pide: LIV lo dice y pregunta. Si la
persona quiere seguir, el mismo cambio pasa, con el aviso escrito en el permiso. «Solo consulta» no se salta nunca.

Lo que la persona cambia con su mano en la ventana no pasa por aqui: manda ella.
"""
from __future__ import annotations

import json
import re
import threading
import time

from . import monday, monday_guia, pc
from .errores import Fallo

_ANTES = re.compile(r"^[-*•\s]*antes de «([^»]+)»\s*:\s*(.+)$", re.I)
_DESDE = re.compile(r"^[-*•\s]*a «([^»]+)» solo desde («[^»]+»(?:\s*(?:,|o)\s*«[^»]+»)*)\.?\s*$", re.I)
_NO = re.compile(r"^[-*•\s]*no escribir en\s*:\s*(.+)$", re.I)
_CONSULTA = re.compile(r"^[-*•\s]*solo consulta\b", re.I)
_PAPELES = re.compile(r"^[-*•\s]*comprobantes\s*:\s*en (?:las actualizaciones|los comentarios)\b", re.I)
DURA = 30 * 60                   # lo que vale haber avisado de un cambio
_AVISADO: dict[str, float] = {}
_CERROJO = threading.Lock()

_trozos = lambda t: [x.strip(" .") for x in re.split(r"[,;]", t) if x.strip(" .")]          # noqa: E731
_estado = lambda t: re.sub(r"[^a-z0-9]", "", pc.plano(t))                                      # noqa: E731 - «Pre-Cierre» y «PRE CIERRE» son el mismo
_misma = lambda a, b: bool(set(monday_guia._raices(a))) and set(monday_guia._raices(a)) == set(monday_guia._raices(b))      # noqa: E731


def _lee(texto: str) -> dict:
    r = {"antes": [], "desde": [], "no": [], "consulta": False, "papeles": False}
    for linea in texto.splitlines():
        if m := _ANTES.match(linea):
            r["antes"].append((m[1].strip(), _trozos(m[2])))
        elif m := _DESDE.match(linea):
            r["desde"].append((m[1].strip(), re.findall(r"«([^»]+)»", m[2])))
        elif m := _NO.match(linea):
            r["no"] += _trozos(m[1])
        elif _PAPELES.match(linea):
            r["papeles"] = True
        elif _CONSULTA.match(linea):
            r["consulta"] = True
    return r


def cuantas() -> int:
    r = _lee("\n".join(p["d"] for p in monday_guia._hay().get("partes") or []))
    return len(r["antes"]) + len(r["desde"]) + len(r["no"]) + sum(1 for p in monday_guia._hay().get("partes") or [] if _lee(p["d"])["consulta"])


def apartados(t: dict) -> list[dict]:
    """Los de un tablero. Con dos que podrian ser, ninguno: aplicar la regla de otro es peor que no aplicarla."""
    partes = monday_guia._hay().get("partes") or []
    for nombre in (t["nombre"], t.get("carpeta") or ""):
        suyas = [p for p in partes if _misma(p["t"], nombre)]
        if not suyas and (busca := set(monday_guia._raices(nombre))):
            suyas = [p for p in partes if busca <= set(monday_guia._raices(p["t"]))]
            suyas = suyas if len(suyas) == 1 else []
        if suyas:
            return suyas
    return []


def _de(t: dict) -> dict:
    return _lee("\n".join(p["d"] for p in apartados(t)))


def a_comentarios(t: dict) -> bool:
    """Si su guia dice que los comprobantes de ese tablero van en las actualizaciones y no en una columna."""
    return _de(t)["papeles"]


def _faltas(reglas: dict, columnas: list[dict], celdas: dict, cambios: dict, nueva: bool) -> list[str]:
    """`columnas`: {id, n, tipo}. `celdas`: {id: texto} como esta. `cambios`: {id: texto} como quedaria."""
    lleno = lambda c: bool(str(cambios.get(c["id"], celdas.get(c["id"], ""))).strip())       # noqa: E731
    out = []
    for c in columnas:
        if c["id"] not in cambios:
            continue
        if not nueva and any(_misma(c["n"], n) for n in reglas["no"]):
            out.append(f"en «{c['n']}» no se escribe: la rellena Monday")
        if c["tipo"] != "status":
            continue
        queda, estaba = _estado(cambios[c["id"]]), celdas.get(c["id"], "")
        if queda == _estado(estaba):
            continue
        for estado, piden in reglas["antes"]:
            if _estado(estado) != queda:
                continue
            for pide in piden:
                suya = next((x for x in columnas if _misma(x["n"], pide)), None)
                if suya is None:
                    out.append(f"antes de «{estado}» pide «{pide}», y esa columna no está en el tablero")
                elif not lleno(suya):
                    out.append(f"antes de «{estado}» falta «{suya['n']}»")
        for estado, desde in reglas["desde"]:
            if _estado(estado) == queda and _estado(estaba) not in map(_estado, desde):
                out.append(f"a «{estado}» se pasa desde " + " o ".join(f"«{d}»" for d in desde) + f", y está en «{estaba or 'sin estado'}»")
    return out


def faltas(t: dict, columnas: list[dict], celdas: dict, cambios: dict, nueva: bool = False) -> list[str]:
    """Lo que no cumple, sin parar nada. Menos en los de solo consulta: ahi no se cambia nunca."""
    reglas = _de(t)
    if reglas["consulta"]:
        raise Fallo(f"Su guía dice que «{t['nombre']}» es solo de consulta: ahí no cambio nada. Si hace falta, lo cambia la persona en Monday.", "GUIA_CONSULTA", 403)
    return _faltas(reglas, columnas, celdas, cambios, nueva)


def revisa(t: dict, tarea: str, columnas: list[dict], celdas: dict, cambios: dict, nueva: bool = False) -> list[str]:
    """Los avisos que van en el permiso. La primera vez que hay alguno, para el cambio y lo dice."""
    son = faltas(t, columnas, celdas, cambios, nueva)
    if not son:
        return []
    clave, ahora = json.dumps([t["id"], tarea, sorted(cambios.items()), son], ensure_ascii=False), time.monotonic()
    with _CERROJO:
        for vieja in [k for k, n in _AVISADO.items() if ahora - n > DURA]:
            _AVISADO.pop(vieja)
        avisado = clave in _AVISADO
        _AVISADO[clave] = ahora
    if avisado:
        return son
    raise Fallo("No se lo he pedido todavía, porque no cumple su guía: " + "; ".join(son) + ". Si el dato está en lo que te ha dado, complétalo y repite. "
                "Si no, pregúntaselo a la persona. Solo si ella te dice que siga así, repite el mismo cambio.", "GUIA_FALTA", 409)


# ───── Los cambios que van por el conector ────────────────────────────────

def _texto(x) -> str:
    """Lo que se vera en la celda, si se sabe decir."""
    if isinstance(x, dict):
        for k in ("label", "date", "text"):
            if x.get(k) is not None:
                return str(x[k])
        return "si" if x and x != {"personsAndTeams": []} else ""
    return "" if x is None else str(x)


def _del_conector(datos: dict) -> tuple[dict, str, dict] | None:
    t = next((t for t in monday._tableros() if t["id"] == str(datos.get("boardId") or datos.get("board_id") or "")), None)
    if t is None:
        return None
    try:
        crudo = datos.get("columnValues")
        crudo = json.loads(crudo) if isinstance(crudo, str) else crudo
    except ValueError:
        crudo = None
    return t, str(datos.get("itemId") or ""), {str(k): _texto(x) for k, x in crudo.items()} if isinstance(crudo, dict) else {}


def _la_fila(tarea: str) -> dict | None:
    from . import monday_tablero
    return next(iter(monday_tablero._las_filas([tarea])), None) if tarea.isdigit() else None


def _celdas(fila: dict | None) -> dict:
    return {k: x.get("t") or ("si" if x.get("si") or x.get("archivos") else "") for k, x in fila["celdas"].items()} if fila else {}


def del_conector(datos: dict) -> list[str]:
    """Lo mismo para `usar_programa`, antes de pedir permiso."""
    if not monday_guia._hay() or not (visto := _del_conector(datos)):
        return []
    t, tarea, cambios = visto
    if not cambios or not any(_de(t)[k] for k in ("antes", "desde", "no")):
        return revisa(t, tarea, [], {}, {})                   # queda lo de «solo consulta»
    from . import monday_tablero
    try:                                                      # recien leido: el mapa puede ser de ayer y no tener una columna nueva
        columnas = [monday_tablero._columna(c) for c in monday._lista(monday_tablero._pide_tablero(t, 1).get("columns")) if not c.get("archived")]
        celdas = _celdas(_la_fila(tarea))
    except Fallo:
        return ["no he podido leer cómo está la tarea, así que no he comprobado tu guía"]
    return revisa(t, tarea, columnas, celdas, cambios, nueva=not tarea)


# ───── Despues de cambiar ─────────────────────────────────────────────────

def _igual(quiso: str, hay: str) -> bool:
    a, b = pc.plano(quiso), pc.plano(hay)
    if a == b or re.fullmatch(r"\d{4}-\d\d-\d\d", a) and b.startswith(a):      # una fecha puede volver con su hora
        return True
    try:
        return float(quiso.replace(",", ".")) == float(re.sub(r"[^\d.,-]", "", hay).replace(",", "."))
    except ValueError:
        return False


def comprueba(tarea: str, cambios: dict, titulos: dict) -> str:
    """Se vuelve a leer la tarea: que Monday diga lo que se queria. Vacio si no se ha podido leer."""
    cambios = {k: x for k, x in cambios.items() if x not in ("", "si", "no")}
    if not cambios:
        return ""
    try:
        fila = _la_fila(tarea)
    except Fallo:
        return " No he podido volver a leerla para comprobarlo."
    if fila is None:
        return " No he podido volver a leerla para comprobarlo."
    mal = [f"«{titulos.get(k, k)}» sigue en «{fila['celdas'][k].get('t') or 'vacío'}»" for k, x in cambios.items() if k in fila["celdas"] and not _igual(x, fila["celdas"][k].get("t") or "")]
    return " OJO, lo he vuelto a leer y no coincide: " + "; ".join(mal) + ". Díselo a la persona." if mal else " Comprobado en Monday: está así."


def comprueba_conector(datos: dict) -> str:
    visto = _del_conector(datos)
    if not visto or not visto[1] or not visto[2]:
        return ""
    # De las personas solo se manda su numero y Monday contesta con su nombre: esas no se comparan (van como «si»).
    return comprueba(visto[1], visto[2], {c["id"]: c["titulo"] for c in visto[0]["columnas"]})
