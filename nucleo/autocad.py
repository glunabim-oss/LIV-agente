"""Hablar con AutoCAD: preguntarle, saber que dibujo tiene delante, dejarlo fijado y saber si ya ha acabado con lo de antes.

Aqui no se decide nada: ni si un dibujo esta libre (control_cad), ni como se lleva un cambio (ejecuta_cad).
"""
from __future__ import annotations

import json
import threading
import time

from . import enlaces, evidencia_cad as ev, procesos, programas
from .errores import Fallo

CABE = 4_000_000
PACIENCIA = 90                                    # segundos que se espera a que AutoCAD vuelva a contestar
PAUSA = 1.5
# Su conector recuerda UN dibujo para todo LIV. Quien lo fija y luego escribe (o lee para proponer) coge esto antes,
# para que otra pregunta no se lo cambie entre medias.
CAD = threading.RLock()
# Piden permiso, pero no cambian el dibujo: abrir otro, y sacar una imagen de lo que se ve.
NO_ESCRIBEN = frozenset({"dwg_open_drawing", "dwg_activate_document", "dwg_capture_view_image", "dwg_inspect_view_region"})
# Lo que hacen no se nota en el contador de cambios del dibujo: escriben un archivo, tocan una variable o son codigo libre.
SIN_RASTRO = frozenset({"dwg_save_drawing", "dwg_export_dxf", "dwg_set_system_variable", "dwg_record_change", "dwg_send_code", "dwg_run_lisp"})


def deja_rastro(herramienta: str, datos: dict) -> bool:
    if herramienta != "dwg_batch_execute":
        return herramienta not in SIN_RASTRO
    try:
        pasos = json.loads(datos["commands"]) if isinstance(datos.get("commands"), str) else datos["commands"]
        return not any("dwg_" + str(p["cmd"]) in SIN_RASTRO for p in pasos)
    except (KeyError, TypeError, ValueError):
        return False


def pregunta(herramienta: str, datos: dict | None = None, plazo: float | None = None) -> dict:
    """Una pregunta a su conector sobre el propio enlace. No toca el dibujo."""
    dicho = programas._mcp()._resultado(enlaces.ACTIVOS.llama("autocad", herramienta, datos or {}, *([plazo] if plazo else [])), CABE)
    try:
        hay = json.loads(dicho)
    except (TypeError, ValueError):
        return {}
    hay = hay.get("result", hay) if isinstance(hay, dict) else {}
    return hay if isinstance(hay, dict) else {}


def pide(herramienta: str, datos: dict | None = None, plazo: float = 60) -> dict:
    p = programas.POR_ID["autocad"]
    try:
        dicho = programas._mcp()._resultado(enlaces.ACTIVOS.llama("autocad", herramienta, datos or {}, plazo), CABE)
        if programas._cerrado(p, dicho):
            raise programas._esta_cerrado(p, True)
        hay = json.loads(dicho)
    except Fallo as fallo:
        if "UNSUPPORTED" in str(fallo):
            raise Fallo("El conector de AutoCAD es antiguo y no sabe hacer esto. Ponlo al día en «Conexiones» y reinicia AutoCAD.", "PLANO_VIEJO", 409) from None
        fallo.claro = getattr(fallo, "claro", "") or programas.en_breve(p, fallo)
        raise
    except (TypeError, ValueError):
        raise Fallo("AutoCAD ha contestado algo que no entiendo.", "PLANO_RARO", 502) from None
    return hay["result"] if isinstance(hay, dict) and isinstance(hay.get("result"), dict) else {}


def abre() -> None:
    """Que el conector este puesto y abierto, con las mismas comprobaciones que `usar_programa`."""
    programas._mira({"programa": "autocad", "herramienta": "dwg_query_entities", "datos": {}})


def confirma(sin_dibujo: bool = False) -> dict:
    """Su conector no deja escribir hasta que se confirma en que AutoCAD y en que dibujo. Se hace ANTES de pedir
    permiso, para que la persona sepa donde se escribe y no tenga que aprobar dos veces."""
    estado = pregunta("dwg_get_current_target")
    if estado.get("state") == "bound" and estado.get("pid"):
        cual, cambia = estado["pid"], False
    else:
        abiertos = [t for t in pregunta("dwg_list_available_targets").get("targets") or [] if isinstance(t, dict) and t.get("pid")]
        if not abiertos:
            raise programas._esta_cerrado(programas.POR_ID["autocad"], True)
        if len(abiertos) > 1:
            raise Fallo("Hay más de un AutoCAD abierto. Pregunta a la persona en cuál, y elígelo con dwg_switch_target.", "AUTOCAD_CUAL", 409)
        cual, cambia = abiertos[0]["pid"], estado.get("state") == "lost"
    orden = {"target": f"pid:{cual}", "verify": True, **({"rebind": True} if cambia else {})}
    try:
        estado = pregunta("dwg_switch_target", orden)
    except Fallo as fallo:
        if "DOCUMENT_CHANGED" not in str(fallo):
            raise
        # Lo que se miro era de otro dibujo: se pasa al de ahora, pero no se escribe en el sin mirarlo.
        estado = pregunta("dwg_switch_target", {**orden, "rebind": True})
        raise Fallo(f"El dibujo abierto ahora es otro: «{programas._corto(estado.get('document_title'), 90) or 'sin nombre'}». No he tocado nada. "
                    "Míralo antes de cambiarlo y, si no es el que quería la persona, pregúntale.", "AUTOCAD_OTRO", 409) from None
    if not estado.get("document_id") and not sin_dibujo:
        raise Fallo("AutoCAD está abierto, pero sin ningún dibujo. Abre uno y vuelve a pedirlo.", "AUTOCAD_VACIO", 409)
    return {"id": str(estado.get("document_id") or ""), "titulo": programas._corto(estado.get("document_title"), 90), "pid": cual}


def fija(dibujo: dict) -> None:
    """Justo antes de escribir: dejar el conector en el dibujo APROBADO, este donde este. Si en pantalla hay otro, no
    se hace nada y se dice cual. Lo comprueba AutoCAD, y vuelve a comprobarlo al empezar la orden."""
    orden = {"target": f"pid:{dibujo['pid']}", "verify": True, "rebind": True}
    suyo, hay = dibujo.get("id") or "", {}
    try:
        hay = pregunta("dwg_switch_target", {**orden, "expected_document_id": suyo} if suyo else orden)
    except Fallo as fallo:
        if "DOCUMENT_CHANGED" not in str(fallo):
            fallo.claro = programas.en_breve(programas.POR_ID["autocad"], fallo)
            raise
    if hay and (not suyo or hay.get("document_id") == suyo):
        return
    otro = delante()
    raise Fallo(f"Lo que aprobaste es para «{dibujo.get('titulo') or 'sin nombre'}», y en AutoCAD "
                + (f"está delante «{otro}»." if otro else "ese dibujo ya no está delante.")
                + " No he tocado nada. Vuelve a ese dibujo y pídelo otra vez.", "AUTOCAD_OTRO", 409)


def ha_acabado(pid: str = "") -> bool:
    """Si ese AutoCAD (o todos) ya no puede seguir con algo que se le mando antes. Consta de dos maneras: ya no esta abierto,
    o ha contestado a una pregunta, que atiende en orden y de una en una. Si no consta, no."""
    if procesos.vive("acad.exe", pid) is False:
        return True
    if not CAD.acquire(timeout=3):                # LIV esta escribiendo ahora mismo desde otro chat
        return False
    try:
        programas._mira({"programa": "autocad", "herramienta": "dwg_query_entities", "datos": {}})      # que el conector este abierto
        cuales = [pid] if pid else [str(t["pid"]) for t in pregunta("dwg_list_available_targets", None, 10).get("targets") or [] if isinstance(t, dict) and t.get("pid")]
        for cual in cuales:
            pregunta("dwg_switch_target", {"target": f"pid:{cual}", "verify": True, "rebind": True}, 10)
            pregunta("dwg_list_open_documents", None, 10)
        return bool(cuales)
    except Fallo:
        return False
    finally:
        CAD.release()


def delante() -> str:
    """El dibujo que la persona tiene delante, para decirlo. Si no se sabe, vacio."""
    try:
        abiertos = pregunta("dwg_list_open_documents").get("documents") or []
    except Fallo:
        return ""
    return next((programas._corto(d.get("name"), 90) for d in abiertos if isinstance(d, dict) and d.get("active")), "")


def contesta() -> bool:
    """AutoCAD atiende en orden: si contesta a una lectura, lo de antes ya acabo. Leer es lo unico que se repite."""
    hasta = time.monotonic() + PACIENCIA
    while time.monotonic() < hasta:
        try:
            ev.contador(pide)
            return True
        except Fallo:
            try:
                abre()                           # si se cayo el conector, otro
            except Fallo:
                pass
            time.sleep(PAUSA)
    return False
