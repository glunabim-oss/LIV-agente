"""Archivar un informe terminado en la carpeta «Entregables» de su proyecto: una copia, con su revision.

Primero se dice a donde va y con que nombre, y solo con un clic se copia. Si entre medias cambia el informe o la carpeta,
no se hace: se vuelve a preguntar. Nunca se pisa nada, y una revision archivada queda cerrada: lo que se cambie despues
sale con el numero siguiente.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import archivos, edita, hilo, informes, pc, proyectos, trabajos
from .errores import Fallo
from .propuesta import Propuesta

SUYAS = ("archiva", "abre_archivado")
COMPARTE = "Es una copia: no se pisa ni se borra nada. Si esa carpeta está compartida en OneDrive, quien tenga acceso lo verá."


def _proyecto(chat: str, d: dict, cual=None) -> dict | None:
    """De que proyecto es: el que se diga, donde se archivo la otra vez, el de la carpeta del chat o el que pone en el informe."""
    if cual not in (None, ""):
        return proyectos.uno(cual)
    todo = trabajos._todo()
    suya = next((c.get("carpeta") for c in todo["chats"] if c["id"] == chat), "")
    for posible in ((d.get("archivado") or {}).get("proyecto"), next((c.get("proyecto") for c in todo["carpetas"] if c["id"] == suya), 0), d.get("proyecto")):
        if posible:
            try:
                return proyectos.uno(posible)
            except Fallo:
                continue
    return None


def _igual(a: Path, b: Path) -> bool:
    return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()


def _plan(chat: str, d: dict, cual=None, con_word: bool = True) -> dict:
    """Lo que se haria, sin tocar nada."""
    p = _proyecto(chat, d, cual)
    if p is None:
        raise Fallo("No sé de qué proyecto es este informe.", "ENTREGA_PROYECTO", 409)
    base, porque = proyectos._carpeta(p)
    if base is None:
        raise Fallo(porque or f"«{p['nombre']}» no tiene carpeta. Enlázala en la pestaña Proyectos y lo archivo.", "ARCHIVA_CARPETA", 409)
    sitio = archivos._dentro(edita._entregables(base))
    informes.se_sabe(d)
    nombre, n, vivo = informes.nombre_de(d), int(informes.rev(d)[1:]), informes.esta_al_dia(d)
    clases = [".pdf"] + ([".docx"] if con_word else [])
    fuentes = {".pdf": informes.pdf_vigente(d), ".docx": Path(d["word"]["ruta"]) if vivo else None}
    usadas = [int(m[1]) for h in (sitio.iterdir() if sitio.is_dir() else ()) if (m := re.fullmatch(re.escape(nombre) + r" - R(\d{2,})\.(?:pdf|docx)", h.name, re.I))]
    destino = {c: sitio / f"{nombre} - R{n:02d}{c}" for c in clases}
    hechos = [c for c in clases if fuentes[c] and destino[c].is_file() and _igual(fuentes[c], destino[c])]
    antes = d.get("archivado") or {}
    # Lo mismo que ya se archivo, aunque despues se haya borrado el Word o el PDF de Documentos.
    mismo = antes.get("sitio") == str(sitio) and informes.como_archivado(d).get("al_dia") and all((sitio / f"{nombre} - {antes['rev']}{c}").is_file() for c in clases)
    if mismo or len(hechos) == len(clases):
        raise Fallo(f"Ya está archivado en «{p['nombre']}», y es el mismo.", "ARCHIVA_YA", 409)
    otro = any(c not in hechos and destino[c].exists() for c in clases) or max(usadas, default=0) > n
    if informes.como_word(d) == "tuyo" and (otro or not vivo):
        raise Fallo("Has cambiado el Word de este informe y eso no está en el borrador. Pulsa «Traer mis cambios de Word» y luego lo archivo.", "ENTREGA_WORD", 409)
    if otro:                                      # ese numero ya tiene otra cosa dentro: este sale con el siguiente, en un Word nuevo
        n, vivo = max(usadas) + 1, False
    plan = {"proyecto": p["id"], "nombre": p["nombre"], "sitio": str(sitio), "donde": f"{base.name} › {sitio.name}", "rev": f"R{n:02d}", "titulo": d["titulo"],
            "archivos": [f"{nombre} - R{n:02d}{c}" for c in clases], "word": con_word, "faltan": informes.que_falta(d), "version": d["version"],
            "huella": informes.huella_word(d) if vivo else ""}
    plan["sello"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:20]
    return plan


def _archiva(chat: str, visto: dict, al_tocar=None) -> tuple[str, str]:
    """Lo que se ha aprobado, y nada mas. Lo que se ha hecho, y lo que no ha salido bien."""
    with informes.CERROJO:
        d = informes.con_informe(chat)
        plan = _plan(chat, d, visto.get("proyecto"), visto.get("word") is not False)
        if plan["sello"] != visto.get("sello"):
            raise Fallo("El informe o la carpeta han cambiado desde que te lo enseñé. No he archivado nada: vuelve a pedirlo.", "ENTREGA_CAMBIA", 409)
        if informes.rev(d) != plan["rev"]:
            d["minimo"] = int(plan["rev"][1:])
            informes.guarda_hoja(chat, d)
    informes.exporta(chat, "pdf", True, al_tocar)                 # el Word y el PDF de esa revision, si no estan hechos
    with informes.CERROJO:
        d = informes.con_informe(chat)
        pdf, word = informes.pdf_vigente(d), Path(d["word"]["ruta"])
        if d["version"] != plan["version"] or informes.rev(d) != plan["rev"] or pdf is None or (plan["huella"] and informes.huella_word(d) != plan["huella"]):
            raise Fallo("El informe ha cambiado mientras hacía el PDF. No he archivado nada: vuelve a pedirlo.", "ENTREGA_CAMBIA", 409)
        sitio, hechos = Path(plan["sitio"]), []
        try:
            sitio.mkdir(exist_ok=True)
            for nombre in plan["archivos"]:
                de, a = pdf if nombre.endswith(".pdf") else word, sitio / nombre
                if not (a.is_file() and _igual(de, a)):
                    edita._guarda(a, de.read_bytes(), encima=False)
                    if not _igual(de, a):
                        raise Fallo("la copia no ha quedado igual que el original", "ARCHIVA_FALLO", 502)
                hechos.append(nombre)
                if al_tocar:
                    al_tocar(a, "escrito")
        except (Fallo, OSError) as exc:
            porque = str(exc) if isinstance(exc, Fallo) else type(exc).__name__
            raise Fallo((f"He archivado {' y '.join(hechos)}, pero no el resto: " if hechos else "No he archivado nada: ") + porque.rstrip(".") + ".",
                        "ARCHIVA_FALLO", 502) from exc
        d["archivado"] = {"rev": plan["rev"], "version": d["version"], "huella": informes.huella_word(d), "base": d["word"]["huella"], "proyecto": plan["proyecto"],
                          "nombre": plan["nombre"], "donde": plan["donde"], "sitio": plan["sitio"], "cuando": int(time.time())}
        informes.guarda_hoja(chat, d)
    que = "PDF y Word" if plan["word"] else "PDF"
    aviso, dice = "", f"Archivado el {plan['rev']} en «{plan['nombre']}», en {plan['donde']}: {que}."
    try:
        proyectos.anota(plan["proyecto"], f"Informe archivado: «{plan['titulo']}», {plan['rev']} ({que})."
                        + (f" Con {len(plan['faltan'])} por confirmar." if plan["faltan"] else ""))
    except Fallo:
        aviso = "Está archivado, pero no he podido apuntarlo en la bitácora."
    return dice, aviso


# ───── En la ventana ─────

def haz(chat: str, dato: dict, al_tocar=None) -> dict:
    """El boton de archivar: sin `sello`, ensena que haria; con el, lo hace. Con el informe como queda."""
    d = informes.con_informe(chat)
    if dato.get("hace") == "abre_archivado":
        sitio = archivos._dentro(Path((d.get("archivado") or {}).get("sitio") or archivos.casa()))
        if not d.get("archivado") or not sitio.is_dir():
            raise Fallo("Esa carpeta ya no está donde estaba.", "ENTREGA_CARPETA", 404)
        pc._lanza(str(sitio), "la carpeta de entregables")
        return {**informes.vista(chat), "dice": ""}
    cual = dato.get("proyecto")
    if cual is not None and (type(cual) is not int):
        raise Fallo("Ese proyecto no vale.", "ENTREGA_PROYECTO", 400)
    if dato.get("sello"):
        aviso = _archiva(chat, dato, al_tocar)[1]      # lo hecho ya lo dice su sitio en la ventana
        return {**informes.vista(chat), "dice": aviso}
    w = d.get("word") or {}
    sale = {"proyectos": proyectos.con_carpeta(), "word": dato.get("word") is not False, "abierto": bool(w) and edita._abierto(Path(w["ruta"]))}
    try:
        plan = _plan(chat, d, cual, sale["word"])
        sale.update({k: plan[k] for k in ("proyecto", "nombre", "donde", "rev", "archivos", "sello")}, faltan=len(plan["faltan"]))
    except Fallo as fallo:
        try:
            p = _proyecto(chat, d, cual)
        except Fallo:
            p = None
        sale.update(proyecto=p["id"] if p else 0, porque=str(fallo))
    return {**informes.vista(chat), "dice": "", "plan": sale}


# ───── Lo que pide LIV ─────

def propone(args: dict) -> Propuesta:
    chat = hilo.en()
    if not chat:
        raise Fallo("Un informe se archiva desde su chat de «Trabajar»: hay que abrirlo y pedirlo ahí.", "INFORME_SIN_CHAT", 409)
    plan = _plan(chat, informes.con_informe(chat), args.get("proyecto"))
    return Propuesta.de("Copiar en  " + plan["sitio"] + "\n" + "\n".join(plan["archivos"]) + "\n" + COMPARTE, chat=chat, plan=plan)


def claro(propuesta: Propuesta) -> dict:
    p = propuesta.datos["plan"]
    return {"que": f"Archivar el informe «{p['titulo']}» como {p['rev']} en «{p['nombre']}»", "donde": p["donde"], "puntos": p["archivos"],
            "ojo": ["Falta por confirmar: " + "; ".join(p["faltan"][:6]) + ". Saldría en amarillo."] if p["faltan"] else [], "vuelta": COMPARTE, "si": "Sí, archivar"}


def usa(propuesta: Propuesta, al_tocar=None) -> str:
    dato = propuesta.datos
    return " ".join(_archiva(dato["chat"], dato["plan"], al_tocar)).strip()
