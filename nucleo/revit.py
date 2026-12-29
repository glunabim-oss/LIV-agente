"""Hablar con Revit: preguntarle, seguir lo que tarda hasta que acaba, saber que modelo tiene delante y si ya ha acabado con lo de antes.

Aqui no se decide nada: ni si un modelo esta libre (control_cad), ni como se lleva un cambio (ejecuta_revit).

Tres cosas de su conector que no se ven a simple vista. Lo que pasa de 25 segundos contesta «sigue en marcha», y eso no es estar
hecho. Un fallo puede venir como una respuesta normal, con `success` en falso. Y reconoce el modelo por su «Informacion de
proyecto»: dos hechos con la misma plantilla tienen la misma, asi que aqui se mira tambien el archivo.
"""
from __future__ import annotations

import json
import re
import threading
import time

from . import procesos, programas
from .errores import Fallo

CABE = 4_000_000
LEER, ESCRIBIR = 300, 600                         # segundos que se espera a que acabe, segun lo que sea
CUADRO = 45                                       # y con un cuadro abierto en Revit, que solo puede cerrar la persona
PAUSA = 1.0
REVIT = threading.RLock()                         # quien escribe lo coge: nadie le cambia el modelo entre medias
# Piden permiso, pero no cambian el modelo: contestar un cuadro, elegir en pantalla, abrir Revit, apuntar una nota.
NO_ESCRIBEN = frozenset({"manage_selection", "manage_dialogs", "launch_revit", "record_lesson", "cancel_job", "select_revit_instance"})
# De los archivos, solo sincronizar toca lo que ven los demas; lo otro abre, guarda o cierra.
ARCHIVO = frozenset({"open", "activate", "new_project", "new_family", "edit_family", "close", "save", "save_as"})
GUARDA = frozenset({"save", "save_as", "close"})


def no_escribe(herramienta: str, datos: dict) -> bool:
    return herramienta in NO_ESCRIBEN or herramienta == "manage_documents" and datos.get("action") in ARCHIVO


def _json(dicho) -> dict | list | None:
    if not isinstance(dicho, str) or dicho.lstrip()[:1] not in ("{", "["):
        return None
    try:
        return json.loads(dicho)
    except ValueError:
        return None


def _en_marcha(dicho) -> dict | None:
    hay = _json(dicho)
    return hay if isinstance(hay, dict) and hay.get("status") in ("running", "modal_blocked") and hay.get("jobId") else None


def _cuadro(trabajo: dict) -> str:
    for d in trabajo.get("activeDialogs") or []:
        titulo = next((d[k] for k in ("title", "windowTitle", "caption", "name") if isinstance(d, dict) and d.get(k)), "")
        return programas.en_corto(titulo, 80) or "un cuadro sin título"
    return ""


def llama(herramienta: str, datos: dict | None = None, tope: float = LEER, cabe: int = 0):
    """Una llamada, seguida hasta que Revit acaba. Se manda una vez: lo que se repite es preguntar como va."""
    dicho = programas.pide_a("revit", herramienta, datos or {}, cabe=cabe or CABE)
    trabajo, empezo, parado = _en_marcha(dicho), time.monotonic(), None
    if herramienta == "get_job_status":
        return dicho
    while trabajo:
        cuadro = _cuadro(trabajo) if trabajo["status"] == "modal_blocked" else ""
        parado = (parado or time.monotonic()) if cuadro else None
        if time.monotonic() - empezo > tope or parado and time.monotonic() - parado > CUADRO:
            fallo = Fallo("Revit sigue con ello y no ha dicho cómo acaba." + (f" Tiene un cuadro abierto que espera a la persona: «{cuadro}»." if cuadro else ""), "REVIT_SIGUE", 504)
            fallo.claro = f"Revit está esperando en un cuadro: «{cuadro}». Contéstalo tú." if cuadro else "Revit sigue trabajando en ello y aún no ha contestado."
            raise fallo
        if cuadro:
            time.sleep(PAUSA)                     # con un cuadro abierto contesta al momento
        dicho = programas.pide_a("revit", "get_job_status", {"jobId": trabajo["jobId"], "waitSeconds": 20}, cabe=cabe or CABE)
        trabajo = _en_marcha(dicho)
    return dicho


def dice_que_no(dicho) -> str:
    """Lo que cuenta de un fallo que ha venido como una respuesta normal, o vacio si no lo es."""
    hay = _json(dicho)
    if not isinstance(hay, dict) or hay.get("success") is not False:
        return ""
    return " ".join(str(hay[k]) for k in ("errorCode", "errorMessage") if hay.get(k)) or "Revit ha dicho que no, sin decir por qué."


def pide(herramienta: str, datos: dict | None = None, tope: float = LEER):
    """Una pregunta, ya leida. Un «no» de Revit sale como fallo, venga como venga."""
    p = programas.POR_ID["revit"]
    try:
        dicho = llama(herramienta, datos, tope)
    except Fallo as fallo:
        if programas.dice_cerrado(p, str(fallo)):
            raise programas.fallo_cerrado(p, True) from None
        fallo.claro = getattr(fallo, "claro", "") or programas.en_breve(p, fallo)
        raise
    if programas.dice_cerrado(p, dicho):
        raise programas.fallo_cerrado(p, True)
    if no := dice_que_no(dicho):
        raise Fallo(no, "MCP_FALLO", 502)
    hay = _json(dicho)
    if hay is None:
        raise Fallo("Revit ha contestado algo que no entiendo.", "REVIT_RARO", 502)
    if isinstance(hay, dict) and hay.get("truncated") is True and "success" not in hay:
        raise Fallo("La respuesta de Revit es demasiado larga.", "REVIT_LARGO", 413)
    return hay


def delante() -> dict:
    """El modelo que tiene delante el Revit con el que se trabaja."""
    pid = pide("ping").get("processId")
    suyo = next((s for s in pide("list_revit_instances") if isinstance(s, dict) and s.get("processId") == pid), {})
    if not suyo.get("activeDocumentKey") or suyo.get("isDocumentOpen") is False:
        raise Fallo("Revit está abierto, pero sin ningún modelo. Abre uno y vuelve a pedirlo.", "REVIT_VACIO", 409)
    return {"programa": "revit", "pid": str(pid), "id": str(suyo["activeDocumentKey"]), "titulo": programas.en_corto(suyo.get("activeDocumentTitle"), 90),
            "archivo": str(suyo.get("activeDocumentPath") or "")}


def filas(sql: str, modelo: str, cuantas: int = 1) -> list[dict]:
    """Una consulta corta a la copia que guarda el conector."""
    hay = pide("query_sql", {"sql": sql, "limit": cuantas, "docKey": modelo})
    return [dict(zip(hay.get("columns") or [], f)) if isinstance(f, list) else f for f in hay.get("rows") or []]


def copia(modelo: str) -> dict:
    """Lo que el conector sabe de su copia de ese modelo. Vacio si no hay copia."""
    try:
        return {str(f.get("key")): f.get("value") for f in filas("SELECT key, value FROM meta", modelo, 200)}
    except Fallo as fallo:
        if re.search(r"DB_NOT_(?:FOUND|SYNCED)|does not exist|no such table|sync_db first", str(fallo)):
            return {}
        raise


def al_dia(dibujo: dict) -> dict:
    """Poner al dia la copia, con lo mismo que ya tenia, y de paso confirmar cual es el modelo que hay delante AHORA. Vacio si no hay copia."""
    sabe = copia(dibujo["id"])
    if not sabe:
        return {}
    try:
        alcance = json.loads(sabe.get("scope_json") or "{}")
    except ValueError:
        alcance = {}
    hay = pide("sync_db", {"actionSummary": "LIV: leer el modelo", **{k: v for k, v in alcance.items() if v not in (None, [])}})
    otro = programas.en_corto(hay.get("docTitle"), 90)
    if hay.get("docKey") != dibujo["id"] or dibujo.get("titulo") and otro and otro != dibujo["titulo"] or _otro_archivo(hay.get("docPath"), dibujo.get("archivo")):
        raise es_otro(dibujo, otro)
    return {**copia(dibujo["id"]), "borrados": int(hay.get("deltaDeletedElements") or 0) if hay.get("syncMode") == "delta" else None}


def _otro_archivo(uno, otro) -> bool:
    """Si son dos archivos distintos. Los de la nube no dicen su ruta por los dos sitios: entonces no se sabe, y manda el nombre."""
    rutas = [str(r or "") for r in (uno, otro)]
    return all(re.search(r"[\\/]", r) for r in rutas) and rutas[0].casefold() != rutas[1].casefold()


def es_otro(dibujo: dict, otro: str = "") -> Fallo:
    return Fallo(f"Lo que aprobaste es para «{dibujo.get('titulo') or 'sin nombre'}», y en Revit " + (f"está delante «{otro}»." if otro and otro != dibujo.get("titulo") else "hay delante otro modelo.")
                 + " No he tocado nada. Vuelve a ese modelo y pídelo otra vez.", "REVIT_OTRO", 409)


def fija(dibujo: dict) -> None:
    """Justo antes de escribir: que delante siga el modelo aprobado."""
    ahora = delante()
    if ahora["pid"] != dibujo["pid"] or ahora["id"] != dibujo["id"] or ahora["titulo"] != dibujo["titulo"] or _otro_archivo(ahora["archivo"], dibujo.get("archivo")):
        raise es_otro(dibujo, ahora["titulo"])


def contador(dibujo: dict, ahora: bool = False) -> list | None:
    """El numero de cambios que lleva anotados el conector en ese modelo: el de la ultima lectura o, con `ahora`, el de este momento,
    que puede tardar. None si no lo sabe: sin copia, o en una familia."""
    if dibujo["id"].startswith(("fam_", "doc_")):
        return None
    try:
        sabe = al_dia(dibujo) if ahora else copia(dibujo["id"])
    except Fallo:
        return None
    lleva = [str(sabe.get(k) or "") for k in ("plugin_session_id", "plugin_change_seq")]
    return lleva if all(lleva) else None


def contesta() -> bool:
    """Si Revit ha vuelto a atender. Lo atiende todo en orden y de uno en uno: si contesta a esto, ha acabado con lo de antes."""
    try:
        dicho = programas.pide_a("revit", "manage_selection", {"action": "get", "actionSummary": "LIV: ver si Revit contesta"}, cabe=CABE)
        return _en_marcha(dicho) is None and not dice_que_no(dicho) and not programas.dice_cerrado(programas.POR_ID["revit"], dicho)
    except Fallo:
        return False


def ha_acabado(pid: str = "") -> bool:
    """Si ese Revit (o todos) ya no puede seguir con algo que se le mando antes: ya no esta abierto, o ha vuelto a contestar."""
    if procesos.vive("revit.exe", pid) is False:
        return True
    if not REVIT.acquire(timeout=3):              # LIV esta escribiendo ahora mismo desde otro chat
        return False
    try:
        programas.valida({"programa": "revit", "herramienta": "ping", "datos": {}})      # que el conector este abierto
        if pid and str(pide("ping").get("processId")) != str(pid):
            return False
        return contesta()
    except Fallo:
        return False
    finally:
        REVIT.release()
