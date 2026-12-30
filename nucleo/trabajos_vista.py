"""Como se cuenta un chat de «Trabajar»: a la ventana, y a Claude cuando se retoma.

No guarda nada ni decide en que punto esta un encargo: lo que consta lo dice su hoja (hoja.py), y la lista de chats y carpetas,
trabajos.py. Aqui solo se le ponen las palabras.
"""
from __future__ import annotations

from datetime import date, datetime

from . import agenda, diario, hoja, lugar, programas, proyectos, trabajos
from .errores import Fallo

ENSENA = 40                        # turnos que se ven al abrir un chat; los de antes, si se piden
RECUERDA, TROZO = 8, 600           # lo que se le cuenta a Claude al retomarlo: turnos, y letras de cada cosa dicha
CORTADO = "LIV se cerró a mitad de esto. Mira cómo quedó antes de volver a pedirlo."
ESPERA_SITIO = "En cola: empieza solo cuando acabe otro trabajo. Si LIV se cierra antes, lo guardo y al abrirla te pregunto."
SIN_GUARDAR = "No he podido guardar este trabajo en el disco, así que no lo empiezo. Mira si queda sitio y pulsa «Empezar». Si LIV se cierra antes, pídelo otra vez."
SE_QUEDO = "Estaba en cola y no llegó a empezar. Pulsa «Empezar», o escríbeme aquí si quieres cambiar algo."
SIN_CLIC = "Esperaba tu permiso para «{}» y LIV se cerró antes de que contestaras: no se hizo. Pulsa «Volver a prepararlo» y te lo enseño otra vez, con todo como esté ahora."
Y_ESPERABA = "Además esperaba tu permiso para «{}»: eso no se hizo."
SIN_REGISTRAR = ("No he podido guardar en el disco cómo acabó esto. Lo vuelvo a intentar sola mientras LIV siga abierta. Si la cierras antes, saldrá «sin acabar», "
                 "con lo que pediste y sus fotos.")
RECHAZADO = "Dijiste que no a «{}»: no se hizo."
APROBADO = "Dijiste que sí a «{}» y LIV se cerró antes de acabar: puede estar hecho, o a medias. Mira cómo quedó antes de volver a pedirlo."
IBA = "LIV se cerró a mitad de esto. Lo último que iba a hacer es «{}»: puede estar hecho, o a medias. Mira cómo quedó antes de volver a pedirlo."


def turnos(chat: str, marcha: str = "", cola: str = "", faltan: dict | None = None, pedido: str = "") -> list[dict]:
    """Todos, del primero al ultimo. `marcha`: el que esta en curso, que lo cuenta la sesion y aqui no sale. `cola`: que se
    dice de lo que se puso en la cola y no ha empezado, o de lo que esperaba un clic cuando LIV se cerro. `faltan`: lo que paso
    en los turnos que el disco no ha dejado escribir. `pedido`: lo de uno que no se ha podido guardar, por si no esta ni en su hoja."""
    trabajos.fila(chat)
    sale, quedo = hoja.lee(chat)
    if marcha and marcha not in sale:
        sale.pop("tu_cola", None)                  # acaba de empezar y aun no esta apuntado
    elif cola and "tu_cola" in sale and sale["tu_cola"].eventos:
        sale["tu_cola"].eventos = [{"t": "nota", "d": cola}]
    sale.pop(marcha, None)
    todos = list(sale.values())
    for u in todos:
        if u.eventos is None and u.turno in (faltan or {}):
            u.eventos = hoja.resume(faltan[u.turno])
        if u.eventos is None:
            u.eventos = [{"t": "nota", "d": _corte(*u.corte)}]
    if pedido and not todos:
        return [{"t": None, "turno": "tu_cola", "dicho": pedido, "eventos": [{"t": "nota", "d": cola}]}]
    if cola and todos and quedo.como != "espera":
        todos[-1].eventos = [*todos[-1].eventos, {"t": "nota", "d": cola}]
    return [{"t": u.cuando, "turno": u.turno, "dicho": u.dicho, "eventos": u.eventos} for u in todos]


def _corte(que: str, cual: str) -> str:
    return {"si": APROBADO, "no": RECHAZADO, "iba": IBA}.get(que, CORTADO).format(cual)


def rastro(chat: str) -> str:
    """Lo que se le cuenta a Claude al retomar un chat: de que carpeta es, que se pidio al principio y lo ultimo."""
    try:
        suyo = trabajos.fila(chat)
        todos = [t for t in turnos(chat, marcha="") if t["dicho"] or t["eventos"]]
    except Fallo:
        return ""
    corta = lambda texto: texto if len(texto) <= TROZO else texto[:TROZO - 1] + "…"        # noqa: E731
    partes = []
    carpeta = next((c for c in trabajos._todo()["carpetas"] if c["id"] == suyo.get("carpeta")), None)
    if carpeta:
        partes.append(f"Está en la carpeta «{carpeta['nombre']}»" + (", que es de su proyecto con ese nombre." if carpeta.get("proyecto") else "."))
    if len(todos) > RECUERDA and todos[0]["dicho"]:
        partes.append("Empezó pidiendo: " + corta(todos[0]["dicho"]))
    for t in todos[-RECUERDA:]:
        # Un turno que solo es lo pedido es el que empieza ahora: se le dice aparte.
        if t["eventos"][:1] == [{"t": "nota", "d": CORTADO}] and t is todos[-1]:
            continue
        hizo = [e["ve"] + ("" if e.get("ok") else " (falló)") for e in t["eventos"] if e["t"] == "accion"]
        dijo = " ".join(" ".join(e["d"] for e in t["eventos"] if e["t"] == "texto").split())
        lineas = ([f"Persona: {corta(t['dicho'])}"] if t["dicho"] else []) + ([f"Hiciste: {corta('; '.join(hizo))}"] if hizo else []) \
            + ([f"LIV: {corta(dijo)}"] if dijo else [])
        if lineas:
            partes.append("\n".join(lineas))
    return "\n".join(partes)


# ───── Lo que ve la ventana ───────────────────────────────────────────────

def _cuando(t) -> str:
    try:
        m = datetime.fromtimestamp(float(t))
    except (TypeError, ValueError, OSError, OverflowError):
        return ""
    lejos = (date.today() - m.date()).days
    if lejos <= 0:
        return f"{m:%H:%M}"
    if lejos == 1:
        return "ayer"
    return diario.DIAS[m.weekday()] if lejos < 7 else f"{m.day} {diario.MESES[m.month - 1][:3]}" + ("" if m.year == date.today().year else f" {m.year}")


def _nombre_programa(cual) -> str:
    p = programas.POR_ID.get(str(cual or ""))
    return p.nombre if p else ""


def vista(chat: dict, marcha=(), esperan=(), cola=(), quedan=(), cortados=(), esperaban=(), sin_guardar=(), no_guardados=()) -> dict:
    return {"id": chat["id"], "titulo": str(chat.get("titulo") or "Trabajo"), "carpeta": str(chat.get("carpeta") or ""),
            "programa": _nombre_programa(chat.get("programa")), "cuando": _cuando(chat.get("tocado")), "usd": round(float(chat.get("usd") or 0.0), 3),
            **({"tablet": True} if chat.get("pedido") else {}),
            "como": "marcha" if chat["id"] in marcha else "espera" if chat["id"] in esperan else "cola" if chat["id"] in cola
            else "parada" if chat["id"] in quedan else "cortada" if chat["id"] in cortados else "sinclic" if chat["id"] in esperaban
            else "singuardar" if chat["id"] in sin_guardar else "nocabe" if chat["id"] in no_guardados else ""}


def resumen(chat: str) -> dict:
    """Lo que lleva un chat: lo gastado en Claude, cuando empezo y cuantas cosas se le han pedido."""
    suyo = trabajos.fila(chat)
    return {"usd": round(float(suyo.get("usd") or 0.0), 4), "empezo": _cuando(suyo.get("creado")), "veces": hoja.pedidos(chat)}


def panel(marcha=(), esperan=(), cola=(), quedan=(), cortados=(), esperaban=(), sin_guardar=(), no_guardados=()) -> dict:
    todo = trabajos._todo()
    ids = {c["id"] for c in todo["carpetas"]}
    chats = [vista(c, marcha, esperan, cola, quedan, cortados, esperaban, sin_guardar, no_guardados) for c in sorted(todo["chats"], key=lambda c: -float(c.get("tocado") or 0))]
    for c in chats:
        if c["carpeta"] not in ids:
            c["carpeta"] = ""
    return {"carpetas": sorted(({"id": c["id"], "nombre": c["nombre"], "proyecto": bool(c.get("proyecto"))} for c in todo["carpetas"]),
                               key=lambda c: agenda._plano(c["nombre"])),
            "chats": chats, "danado": lugar.danado("TRABAJOS"),
            "proyectos": sorted({p["nombre"] for p in proyectos._todo()["proyectos"]}, key=agenda._plano)}


def abre(chat: str, marcha: str = "", entero: bool = False, cola: str = "", faltan: dict | None = None, pedido: str = "") -> dict:
    todos = turnos(chat, marcha, cola, faltan, pedido)
    van = todos if entero else todos[-ENSENA:]
    return {"id": chat, "turnos": [{"turno": t["turno"], "dicho": t["dicho"], "eventos": t["eventos"]} for t in van], "antes": len(todos) - len(van)}
