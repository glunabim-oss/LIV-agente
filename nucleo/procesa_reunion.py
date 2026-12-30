"""El trabajo de las reuniones, aparte y de una en una: pasar a texto (`transcribe`) y levantar el acta (`redacta_acta`).

Aqui se decide que toca, se guarda lo que va saliendo y se le cuenta a la persona cuando esta.
"""
from __future__ import annotations

import queue
import threading
import time

from . import aprueba_acta, averias, hilo, proyectos, redacta_acta, registro, reunion, transcribe
from .errores import Fallo

_COLA: "queue.Queue" = queue.Queue()
_HILO = [None]
EN_ELLO: set = set()         # las que estan en la cola o trabajandose
BORRADAS: dict = {}          # las borradas mientras se trabajaba en ellas: al soltarlas se borran sus archivos
_NUEVAS: list = []            # lo que hay que contarle a la persona; se da una vez


def procesa(n: int, de_nuevo: str = "") -> None:
    """Poner una reunion a la cola: se pasa a texto (si no lo esta) y se levanta el acta.
    `de_nuevo` es «texto» para volver a transcribirla o «acta» para volver a redactarla."""
    with reunion.CERROJO:
        aprueba_acta.acaba(n)
        todo = reunion.lee()
        r = reunion.una(todo, n)
        if r["estado"] in ("grabando", "subiendo"):
            raise Fallo("Esa reunión todavía está recibiendo audio.", "REUNION_ABIERTA", 409)
        if n in EN_ELLO:
            raise Fallo("Ya se está trabajando en esa reunión.", "REUNION_EN_ELLO", 409)
        if de_nuevo == "texto" or not r["texto"]:
            if reunion.su_audio(r) is None:
                raise Fallo("El audio de esa reunión ya no está: no se puede volver a pasar a texto.",
                            "REUNION_SIN_AUDIO", 409)
            con = transcribe.motores()
            if not con["elegido"]:
                raise Fallo(transcribe.falta_motor(con), "REUNION_SIN_MOTOR", 409)
            r.update(texto=False, hablantes=False, a_medias=False, acta=None, aprobada=False, hechas={"bitacora": False, "word": ""})
        elif de_nuevo == "acta" or not r["acta"]:
            redacta_acta.quien_redacta()
            r.update(acta=None, aprobada=False, hechas={"bitacora": False, "word": ""})
        else:
            return
        r.update(estado="cola", fallo="")
        reunion.guarda(todo)
        EN_ELLO.add(n)
        transcribe.PARA.discard(n)
    _COLA.put(n)
    with reunion.CERROJO:
        if _HILO[0] is None or not _HILO[0].is_alive():
            _HILO[0] = threading.Thread(target=_bucle, args=(_COLA,), daemon=True, name="liv-reuniones")
            _HILO[0].start()


def _bucle(cola) -> None:
    while True:
        n = cola.get()
        if n is None:
            return
        try:
            with hilo.ejecuta(f"reunion_{n}"):     # quien redacta solo entrega el acta: no puede cambiar nada mas
                try:
                    _trabaja(n)
                except Exception as exc:       # noqa: BLE001 - una reunion que falla no tumba la cola
                    try:
                        reunion.cambia(n, estado="grabada", fallo=averias.frase(exc, "reunion"))
                    except Fallo:
                        pass
        finally:
            with reunion.CERROJO:
                EN_ELLO.discard(n)
                transcribe.PARA.discard(n)
                transcribe.VA.pop(n, None)
                borrada = BORRADAS.pop(n, None)
            if borrada is not None:
                reunion.borra_archivos(borrada)


def cierra() -> None:
    """Al cerrar LIV: que el hilo no se quede esperando, y que lo que este transcribiendo pare."""
    with reunion.CERROJO:
        transcribe.PARA.update(EN_ELLO)
    _COLA.put(None)


def para(n: int) -> dict:
    """Dejar de pasar a texto una reunion."""
    with reunion.CERROJO:
        if n not in EN_ELLO:
            raise Fallo("En esa reunión no se está trabajando ahora.", "REUNION_QUIETA", 409)
        transcribe.PARA.add(n)
    return {"parando": True}


def _trabaja(n: int) -> None:
    r = reunion.una(reunion.lee(), n)
    empezo = time.time()
    if not r["texto"]:
        if not _pasa_a_texto(r):
            return
        r = reunion.una(reunion.lee(), n)
    if n in transcribe.PARA:
        reunion.cambia(n, estado="transcrita")
        return
    reunion.cambia(n, estado="redactando")
    try:
        acta, propuesto, usd = redacta_acta.escribe(r, reunion.texto(n))
    except Fallo as exc:
        reunion.cambia(n, estado="transcrita", fallo=str(exc))
        if exc.code != "REUNION_SIN_CLAUDE":
            _cuenta(r, f"He pasado a texto la reunión «{r['titulo']}», pero no he podido levantar el acta: {exc}")
        return
    # Un titulo que no decia nada (la fecha, el nombre del archivo) se cambia por el que pone el acta.
    r = reunion.una(reunion.lee(), n)                       # mientras tanto se le ha podido cambiar el titulo o el proyecto
    titulo = propuesto if propuesto and not r["a_mano"] else r["titulo"]
    gasto = {"usd": round(r["gasto"]["usd"] + usd, 5), "creditos": r["gasto"]["creditos"]}
    hecha = reunion.cambia(n, estado="lista", acta=acta, titulo=titulo, gasto=gasto, fallo=r["fallo"] if r["a_medias"] else "",
                    proyecto=r["proyecto"] or _de_cual(titulo, acta))
    registro.apunta({"reunion": hecha["titulo"], "fin": "acta", "usd": round(usd, 5), "motor": hecha["motor"],
                     "segundos": round(time.time() - empezo, 1)})
    cuantos = [f"{len(acta['acuerdos'])} acuerdo" + ("s" if len(acta["acuerdos"]) != 1 else ""),
               f"{len(acta['pendientes'])} pendiente" + ("s" if len(acta["pendientes"]) != 1 else "")]
    _cuenta(hecha, f"Ya tengo el acta de «{hecha['titulo']}»: {cuantos[0]} y {cuantos[1]}. {_donde(hecha)}")


def _de_cual(titulo: str, acta: dict) -> int:
    """El proyecto de una reunion que no lo tenia dicho: el que nombra su titulo; si no, el unico del resumen; si no, el unico de
    toda el acta. Con varios en el mismo sitio no se sigue buscando ni se adivina: 0."""
    todo = [acta.get("resumen"), *(x for t in acta.get("temas") or [] for x in (t.get("tema"), t.get("dicho"))), *(a if isinstance(a, str) else a.get("que") for a in acta.get("acuerdos") or [])]
    for texto in (titulo, acta.get("resumen"), "\n".join(str(x) for x in todo if x)):
        n = proyectos.de_texto(texto)
        if n:
            return n
    return 0


def _donde(r: dict) -> str:
    """Donde ha quedado el resumen, o que falta para que quede en su proyecto."""
    suyo = reunion.nombre_proyecto(r)
    if suyo:
        return f"Su resumen ya sale en la ficha de «{suyo}», con la fecha de la reunión. Si no es de ese proyecto, cámbialo en la pestaña Reuniones."
    if proyectos._todo()["proyectos"]:
        return "No tengo claro de qué proyecto es: elígelo en la pestaña Reuniones y su resumen quedará en la ficha."
    return "Está en la pestaña Reuniones."


def _pasa_a_texto(r: dict) -> bool:
    """Transcribir. Devuelve si hay texto con el que seguir."""
    n = r["id"]
    con = transcribe.motores()
    ruta = reunion.su_audio(r)
    if ruta is None or not con["elegido"]:
        reunion.cambia(n, estado="grabada", fallo="El audio ya no está." if ruta is None else transcribe.falta_motor(con))
        return False
    transcribe.VA[n] = {"va": 0, "de": r["dura"]}
    reunion.cambia(n, estado="transcribiendo", motor=con["elegido"])
    try:
        hecho = transcribe.en_el_pc(ruta, n) if con["elegido"] == "pc" else transcribe.en_la_nube(ruta, r["dura"])
    except Fallo as exc:
        a_medias = str(getattr(exc, "partial", "") or "")
        if exc.code == "VOICE_STOPPED":
            reunion.cambia(n, estado="grabada", fallo="")
            return False
        if not a_medias:
            reunion.cambia(n, estado="grabada", fallo=str(exc))
            _cuenta(r, f"No he podido pasar a texto la reunión «{r['titulo']}»: {exc}")
            return False
        hecho = {"texto": a_medias, "oido": "", "hablantes": False, "creditos": 0, "dura": 0, "cortado": str(exc)}
    try:
        reunion.sala_de_audio()
        reunion.su_texto(n).write_text(hecho["texto"], encoding="utf-8")
    except OSError as exc:
        reunion.cambia(n, estado="grabada", fallo=f"No se ha podido guardar el texto ({type(exc).__name__}).")
        return False
    cortado = hecho.get("cortado")
    reunion.cambia(n, estado="transcrita", texto=True, oido=hecho["oido"], hablantes=hecho["hablantes"], a_medias=bool(cortado),
            dura=r["dura"] or hecho["dura"], gasto={"usd": r["gasto"]["usd"], "creditos": r["gasto"]["creditos"] + hecho["creditos"]},
            fallo=f"La transcripción se cortó antes del final: {cortado}" if cortado else "")
    return True


def _cuenta(r: dict, dicho: str) -> None:
    with reunion.CERROJO:
        _NUEVAS.append({"clase": "reunion", "titulo": r["titulo"], "texto": dicho,
                        "nota": f"[LIV le ha dicho por su cuenta, sobre la reunión n.º {r['id']}: {dicho}]"})


def acabadas() -> list[dict]:
    """Lo que hay que contarle a la persona de las reuniones que se trabajaban aparte. Se da UNA vez."""
    with reunion.CERROJO:
        out = list(_NUEVAS)
        _NUEVAS.clear()
    return out
