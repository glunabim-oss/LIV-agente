"""Lo trabajado en cada proyecto: sus chats de «Trabajar», y los archivos que salieron en ellos.

Un chat es de un proyecto si esta en su carpeta. La carpeta se reconoce por la union que se guardo al crearla, por su
ID («ID-0160 Loteo Norte») o por llamarse igual; asi valen tambien las que hizo la persona a mano y los proyectos que solo
estan en Monday. Si encajan varios, ninguno: no se adivina. Aqui se ordena; lo hablado sigue en la hoja de cada chat.
"""
from __future__ import annotations

import re

from . import agenda, hilo, hoja, informes, proyectos, reunion, trabajos, trabajos_vista, vinculos
from .errores import Fallo

SALEN = 40                       # chats que ensena la ficha
ARCHIVOS = 30                    # y archivos
CUENTA = 12                      # chats que se le dicen a Claude
AVANCES, AVANCE = 12, 220        # de cuantos se dice como quedaron, y en cuantas letras


def _codigo(texto) -> list[str]:
    """El ID que lleva delante un nombre, en palabras."""
    delante = proyectos.ID_DELANTE.match(str(texto or ""))
    return proyectos._palabras(delante[0]) if delante else []


def nombre_de(o: dict) -> str:
    """Como se llama la carpeta de un proyecto: con su ID delante, si lo tiene."""
    nombre, codigo = o["nombre"], o["codigo"]
    if codigo and not proyectos._seguidas(proyectos._palabras(codigo), proyectos._palabras(nombre)):
        nombre = f"{codigo} {nombre}"
    return nombre[:trabajos.NOMBRE].strip()


def _suya(c: dict, o: dict) -> bool:
    if c.get("proyecto") and o["p"] and c["proyecto"] == o["p"]["id"]:
        return True
    delante = _codigo(c["nombre"])
    suyo = proyectos._palabras(o["codigo"]) or _codigo(o["nombre"])
    if delante and suyo:
        return delante == suyo
    return agenda._plano(c["nombre"]) in {agenda._plano(o["nombre"]), agenda._plano(proyectos.pelado(o["nombre"])), agenda._plano(nombre_de(o))}


def _de(c: dict, obras: list[dict]) -> dict | None:
    """El proyecto de una carpeta, o ninguno."""
    son = [o for o in obras if _suya(c, o)]
    return son[0] if len(son) == 1 else None


def _es(c: dict, o: dict, obras: list[dict]) -> bool:
    """Si esa carpeta es de ese proyecto, y solo de ese."""
    suyo = _de(c, obras)
    return suyo is not None and _clave(suyo) == _clave(o)


def _clave(o: dict) -> str:
    return str(o["p"]["id"]) if o["p"] else "m" + str(o["m"]["id"])


def _halla(dicho, obras: list[dict]) -> dict:
    """El proyecto que se nombra: por su numero de la ventana, su ID, su nombre o parte de el."""
    llano, dichas = agenda._plano(dicho), proyectos._palabras(dicho)
    if not dichas:
        raise Fallo("Falta decir de qué proyecto es.", "CHATS_PROYECTO", 400)
    son = [o for o in obras if llano in {agenda._plano(o["nombre"]), agenda._plano(proyectos.pelado(o["nombre"])), agenda._plano(o["codigo"]), agenda._plano(nombre_de(o))}]
    if not son:
        codigo = _codigo(dicho)
        son = [o for o in obras if codigo and codigo == (proyectos._palabras(o["codigo"]) or _codigo(o["nombre"]))]
        if not son and not codigo:
            son = [o for o in obras if set(dichas) <= set(proyectos._palabras(nombre_de(o)))]
    if len(son) == 1:
        return son[0]
    if son:
        raise Fallo("Encajan varios proyectos: " + "; ".join(f"«{nombre_de(o)}»" for o in son[:6]) + ". Di cuál.", "CHATS_VARIOS", 409)
    raise Fallo(f"No hay ningún proyecto «{str(dicho).strip()[:60]}» apuntado aquí ni en Monday.", "CHATS_SIN_PROYECTO", 404)


def _su_carpeta(o: dict, obras: list[dict]) -> tuple[str, str, bool]:
    """(id, nombre, si es nueva) de la carpeta de un proyecto. Si no la tiene, se le hace."""
    c = next((c for c in trabajos._todo()["carpetas"] if _es(c, o, obras)), None)
    if c:
        return c["id"], c["nombre"], False
    nombre = nombre_de(o)
    return trabajos.carpeta_nueva(nombre, o["p"]["id"] if o["p"] else 0), nombre, True


def a_proyecto(clave, chat="") -> dict:
    """Desde la ventana: un chat a la carpeta de su proyecto, o solo la carpeta, para empezar uno alli."""
    obras = vinculos.obras()
    o = next((o for o in obras if _clave(o) == str(clave or "")), None)
    if o is None:
        raise Fallo("Ese proyecto ya no está.", "PROYECTO_NADA", 404)
    if chat:
        trabajos.fila(str(chat))
    carpeta, _nombre, _nueva = _su_carpeta(o, obras)
    if chat:
        trabajos.haz({"hace": "mueve", "id": str(chat), "carpeta": carpeta})
    return {"id": str(chat or ""), "carpeta": carpeta}


def por_poner(lo: dict) -> dict:
    """El panel de los chats, sabiendo que carpeta es de un proyecto, y los proyectos en marcha que aun no tienen la suya."""
    obras = vinculos.obras()
    con, carpetas = set(), []
    todas = {c["id"]: c for c in trabajos._todo()["carpetas"]}
    for c in lo["carpetas"]:
        o = _de(todas.get(c["id"], c), obras)
        if o:
            con.add(_clave(o))
        carpetas.append({**c, **({"nombre": proyectos.formato(c["nombre"])} if o else {}), "proyecto": bool(o), "de": _clave(o) if o else ""})
    libres = [o for o in obras if _clave(o) not in con and (o["p"]["estado"] == "activo" if o["p"] else not o["m"]["hecho"])]
    return {**lo, "carpetas": carpetas, "obras": sorted(({"de": _clave(o), "nombre": nombre_de(o)} for o in libres), key=lambda x: agenda._plano(x["nombre"]))}


def _chats(o: dict, obras: list[dict]) -> list[dict]:
    todo = trabajos._todo()
    suyas = {c["id"] for c in todo["carpetas"] if _es(c, o, obras)}
    return sorted((c for c in todo["chats"] if c.get("carpeta") in suyas), key=lambda c: -float(c.get("tocado") or 0))


def _avance(chat: str) -> str:
    """Como quedo un chat: lo ultimo que dijo LIV en el, en una linea."""
    try:
        ultimos = list(hoja.lee(chat)[0].values())
    except Fallo:
        return ""
    for t in reversed(ultimos):
        dicho = " ".join(" ".join(e["d"] for e in t.eventos or [] if e.get("t") == "texto").replace("**", "").replace("#", "").split())
        if dicho:
            return dicho if len(dicho) <= AVANCE else dicho[:AVANCE - 1].rsplit(" ", 1)[0] + "…"
    return ""


def vista(o: dict, obras: list[dict]) -> dict:
    """Para la ficha del proyecto: sus chats, y los archivos que se leyeron o se hicieron en ellos. Un archivo va por su nombre
    y el chat donde salio: por su ruta, nunca."""
    chats, archivos, vistos = _chats(o, obras), [], set()
    for c in chats[:SALEN]:
        for nombre, hecho in informes.de_chat(c["id"]):
            if (nombre, hecho) not in vistos and len(archivos) < ARCHIVOS:
                vistos.add((nombre, hecho))
                archivos.append({"nombre": nombre, "hecho": hecho, "chat": c["id"], "en": str(c.get("titulo") or "Trabajo")})
    return {"de": _clave(o), "total": len(chats), "archivos": archivos,
            "chats": [{**{k: v for k, v in trabajos_vista.vista(c).items() if k in ("id", "titulo", "programa", "cuando")}, "avance": _avance(c["id"]) if i < AVANCES else ""}
                      for i, c in enumerate(chats[:SALEN])]}


# ───── Lo que hace LIV ────────────────────────────────────────────────────

def dice(cual) -> str:
    """Para Claude, al pie de la ficha de un proyecto: los chats que tiene."""
    obras = vinculos.obras()
    try:
        o = _halla(cual, obras)
    except Fallo:
        return ""
    chats, reunidas = _chats(o, obras), [r for r in reunion.lee()["reuniones"] if o["p"] and r["proyecto"] == o["p"]["id"]]
    # De las reuniones, solo cuales son: lo que se dijo en ellas es de otros, y se lee con su herramienta.
    van = "\nSus reuniones grabadas: " + ", ".join(f"n.º {r['id']}" for r in reunidas[-CUENTA:]) + ". Lo que se dijo, con la herramienta reuniones." if reunidas else ""
    if not chats:
        return van
    return van + "\nSus chats de «Trabajar»: " + "; ".join(f"«{c['titulo']}» ({trabajos_vista._cuando(c.get('tocado'))})" for c in chats[:CUENTA]) \
        + (f" y {len(chats) - CUENTA} más" if len(chats) > CUENTA else "") + ". Lo hablado en ellos se busca con lo_hablado."


def en_curso(obras: list[dict], chat: str = "") -> dict | None:
    """El proyecto del chat donde se trabaja ahora (o de ese), si esta en la carpeta de uno."""
    aqui = chat or hilo.en()
    if not aqui or not trabajos.hay(aqui):
        return None
    suya = str(trabajos.fila(aqui).get("carpeta") or "")
    c = next((c for c in trabajos._todo()["carpetas"] if c["id"] == suya), None) if suya else None
    return _de(c, obras) if c else None


def _cual(dicho) -> dict:
    """El chat del que se habla: este, o uno por su titulo."""
    if not str(dicho or "").strip():
        aqui = hilo.en()
        if not aqui or not trabajos.hay(aqui):
            raise Fallo("Esto no es un chat de «Trabajar»: lo que se habla aquí no se guarda en carpetas. Di qué chat por su título; para dejar constancia de algo en un "
                        "proyecto está anotar_proyecto.", "CHATS_NO_ES", 409)
        return trabajos.fila(aqui)
    llano, chats = agenda._plano(dicho), trabajos._todo()["chats"]
    son = [c for c in chats if agenda._plano(c.get("titulo")) == llano] or [c for c in chats if llano in agenda._plano(c.get("titulo"))]
    if len(son) == 1:
        return son[0]
    if son:
        raise Fallo("Hay varios chats así: " + "; ".join(f"«{c['titulo']}»" for c in son[:6]) + ". Di cuál.", "CHATS_VARIOS", 409)
    raise Fallo(f"No hay ningún chat «{str(dicho).strip()[:60]}».", "CHATS_NADA", 404)


def usa(a: dict) -> str:
    """Ordenar los chats de «Trabajar». Nada de esto borra ni sale de LIV, y se deshace moviendolo otra vez."""
    proyecto, carpeta, titulo = (re.sub(r"\s+", " ", str(a.get(k) or "")).strip() for k in ("proyecto", "carpeta", "titulo"))
    if not (proyecto or carpeta or titulo):
        raise Fallo("Di a qué proyecto o carpeta va, o cómo se llama ahora.", "CHATS_QUE", 400)
    chat, partes = _cual(a.get("chat")), []
    if proyecto or carpeta:
        obras = vinculos.obras()
        if proyecto:
            try:
                o = _halla(proyecto, obras)
            except Fallo as fallo:
                if fallo.code != "CHATS_SIN_PROYECTO":
                    raise
                raise Fallo(f"{fallo} Si la persona lo trata como un proyecto suyo, apúntalo con apuntar_proyecto (nombre, código y, si la has visto, su carpeta) y "
                            "vuelve a esto. Si solo quiere una carpeta para sus chats, dila en `carpeta`.", fallo.code, fallo.status) from None
            cual, nombre, nueva = _su_carpeta(o, obras)
        else:
            ya = next((c for c in trabajos._todo()["carpetas"] if agenda._plano(c["nombre"]) == agenda._plano(carpeta)), None)
            cual, nombre, nueva = (ya["id"], ya["nombre"], False) if ya else (trabajos.carpeta_nueva(carpeta), carpeta, True)
            o = _de(trabajos._de(trabajos._todo()["carpetas"], cual, "Esa carpeta"), obras)
        if chat.get("carpeta") == cual:
            partes.append(f"El chat «{chat['titulo']}» ya estaba en la carpeta «{nombre}».")
        else:
            trabajos.haz({"hace": "mueve", "id": chat["id"], "carpeta": cual})
            partes.append((f"Carpeta «{nombre}» creada. " if nueva else "") + f"El chat «{chat['titulo']}» está en «{nombre}»"
                          + (", y sale en la ficha del proyecto con lo que se haga en él." if o else ". Esa carpeta no es de ningún proyecto apuntado."))
    if titulo:
        trabajos.haz({"hace": "titulo", "id": chat["id"], "titulo": titulo})
        partes.append(f"Ahora se llama «{trabajos.fila(chat['id'])['titulo']}».")
    return " ".join(partes)


def ve(a: dict) -> str:
    donde = a.get("proyecto") or a.get("carpeta")
    return "ordenar chats · " + (str(donde)[:50] if donde else "poner nombre")
