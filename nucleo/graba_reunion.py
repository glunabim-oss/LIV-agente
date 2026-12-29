"""Empezar una reunion: grabarla, o traer un audio que ya existe. El microfono lo tiene la ventana, que manda el audio a trozos."""
from __future__ import annotations

import datetime as dt
import re
import time
from pathlib import Path

from . import agenda, aprueba_acta, archivos, lugar, procesa_reunion, proyectos, reunion, transcribe
from .errores import Fallo

TOPE = 200                    # reuniones que se guardan
GRABA = 6 * 3600              # segundos de una grabacion, como mucho
PESA = 1024 * 1024 * 1024     # bytes de un audio, como mucho
VIEJA = 90                    # segundos sin trozos tras los que una grabacion se da por cortada
MARGEN = 15                   # minutos alrededor de ahora en los que una cita de la agenda es «esta reunion»
PEDIDO_VALE = 20              # segundos en que ese pedido sigue teniendo sentido
DE_TIPO = {"audio/webm": ".webm", "video/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a",
           "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3"}
GRABANDO: dict = {}             # n -> {"partes", "bytes", "ultimo", "visto"}: lo que va llegando de una grabacion
_PEDIDO: list = [None]        # lo que LIV le pide a la ventana: empezar a grabar, o terminar


def _cita_de_ahora(ahora: dt.datetime) -> dict | None:
    """La cita de la agenda que esta pasando ahora, si es una sola: da el titulo a la grabacion."""
    margen = dt.timedelta(minutes=MARGEN)
    try:
        veces = agenda._entre(agenda._todo()["citas"], ahora - margen, ahora + margen)
    except Exception:                          # noqa: BLE001 - una agenda rota no impide grabar
        return None
    con_hora = {c["id"]: c for _i, _f, c in veces if c["hora"]}
    return next(iter(con_hora.values())) if len(con_hora) == 1 else None


def _nueva(todo: dict, **campos) -> dict:
    if len(todo["reuniones"]) >= TOPE:
        raise Fallo(f"Hay {TOPE} reuniones guardadas: antes de añadir otra hay que borrar alguna.",
                    "REUNION_LLENO", 409)
    # Si el indice se perdio y se empieza a contar otra vez, un audio que siga ahi no se pisa.
    while any(lugar.SALA.glob(f"r{todo['siguiente']}.*")):
        todo["siguiente"] = lugar.numero(todo["siguiente"] + 1)
    r = reunion.saneada({"id": todo["siguiente"], "creado": time.time(), **campos})
    todo["reuniones"].append(r)
    todo["siguiente"] = lugar.numero(todo["siguiente"] + 1)
    return r


def empieza(titulo=None, proyecto=None, tipo=None, estricto: bool = True, ahora: dt.datetime | None = None) -> dict:
    """Abrir una grabacion: la ventana manda despues el audio por trozos."""
    ahora = ahora or dt.datetime.now()
    recoge()
    extension = DE_TIPO.get(str(tipo or "").split(";")[0].strip().lower(), ".webm")
    dicho, de_cual = reunion.limpio(titulo, reunion.TITULO), reunion.cual_proyecto(proyecto, estricto)
    if not dicho:
        cita = _cita_de_ahora(ahora)
        if cita is not None:
            dicho = reunion.limpio(cita["titulo"], reunion.TITULO)
            de_cual = de_cual or proyectos.de_texto(" ".join((cita["titulo"], cita["lugar"], cita["notas"])))
    de_cual, a_mano = de_cual or proyectos.de_texto(dicho), bool(dicho)
    dicho = dicho or f"Reunión del {agenda.DIAS[ahora.weekday()]} {ahora.day} de {agenda.MESES[ahora.month - 1]}"
    sala = reunion.sala_de_audio()
    with reunion.CERROJO:
        todo = reunion.lee()
        en_marcha = next((r for r in todo["reuniones"] if r["estado"] == "grabando"), None)
        if en_marcha is not None:
            raise Fallo(f"Ya se está grabando «{en_marcha['titulo']}». Termínala antes de empezar otra.",
                        "REUNION_GRABANDO", 409)
        r = _nueva(todo, titulo=dicho, cuando=ahora.timestamp(), proyecto=de_cual, origen="grabada",
                   estado="grabando", a_mano=a_mano)
        r["audio"] = f"r{r['id']}{extension}"
        try:
            (sala / r["audio"]).write_bytes(b"")
        except OSError as exc:
            raise Fallo(f"No se puede guardar el audio en este PC ({type(exc).__name__}).", "REUNION_DISCO", 502) from exc
        reunion.guarda(todo)
        GRABANDO[r["id"]] = {"partes": 0, "bytes": 0, "ultimo": -1, "visto": time.time()}
        return dict(r)


def pide_grabar(accion=None, titulo=None, proyecto=None) -> str:
    """Lo que LIV puede hacer con una grabacion: pedirle a la ventana, que tiene el microfono, que
    empiece o que termine. La ventana lo recoge en su siguiente pulso."""
    recoge()
    en_marcha = next((r for r in reunion.lee()["reuniones"] if r["estado"] == "grabando"), None)
    if str(accion or "empezar") == "terminar":
        if en_marcha is None:
            raise Fallo("Ahora no se está grabando ninguna reunión.", "REUNION_QUIETA", 409)
        _PEDIDO[0] = {"termina": en_marcha["id"], "vez": time.time()}
        return f"La ventana cierra ya la grabación de «{en_marcha['titulo']}». Después se pasa a texto y se levanta el acta."
    if en_marcha is not None:
        raise Fallo(f"Ya se está grabando «{en_marcha['titulo']}».", "REUNION_GRABANDO", 409)
    de_cual = reunion.cual_proyecto(proyecto, False)
    _PEDIDO[0] = {"empieza": True, "titulo": reunion.limpio(titulo, reunion.TITULO), "proyecto": de_cual, "vez": time.time()}
    return ("La ventana empieza a grabar ahora mismo. Mientras graba, LIV no escucha órdenes ni habla: se termina con el "
            "botón «Terminar» de la ventana. Díselo en una frase muy corta y no digas nada más.")


def pedido() -> dict | None:
    """Lo que LIV le ha pedido a la ventana, una vez. Si nadie lo recogio a tiempo, ya no vale."""
    pide, _PEDIDO[0] = _PEDIDO[0], None
    if pide is None or time.time() - pide["vez"] > PEDIDO_VALE:
        return None
    return {k: v for k, v in pide.items() if k != "vez"}


def trae(nombre=None, pesa=None, proyecto=None, ahora: dt.datetime | None = None) -> dict:
    """Abrir una reunion para un audio que la ventana va a subir (del movil, de una llamada)."""
    ahora = ahora or dt.datetime.now()
    recoge()
    nombre = Path(str(nombre or "").replace("\\", "/")).name
    extension = Path(nombre).suffix.lower()
    if extension not in reunion.SUENAN:
        raise Fallo("Eso no parece un audio ni un vídeo. Valen: " + ", ".join(sorted(e[1:] for e in reunion.SUENAN)) + ".",
                    "REUNION_CLASE", 415)
    try:
        cabe = int(pesa or 0) <= PESA
    except (TypeError, ValueError):
        cabe = True
    if not cabe:
        raise Fallo(f"Ese audio pesa más de {reunion.cuanto_pesa(PESA)}. Pásalo a solo sonido (m4a o mp3) y vuelve a traerlo.",
                    "REUNION_GRANDE", 413)
    titulo = reunion.limpio(re.sub(r"[_\-.]+", " ", Path(nombre).stem), reunion.TITULO) or "Reunión"
    sala = reunion.sala_de_audio()
    with reunion.CERROJO:
        todo = reunion.lee()
        r = _nueva(todo, titulo=titulo, cuando=ahora.timestamp(), origen="archivo", estado="subiendo",
                   proyecto=reunion.cual_proyecto(proyecto, True) or proyectos.de_texto(titulo))
        r["audio"] = f"r{r['id']}{extension}"
        try:
            (sala / r["audio"]).write_bytes(b"")
        except OSError as exc:
            raise Fallo(f"No se puede guardar el audio en este PC ({type(exc).__name__}).", "REUNION_DISCO", 502) from exc
        reunion.guarda(todo)
        GRABANDO[r["id"]] = {"partes": 0, "bytes": 0, "ultimo": -1, "visto": time.time()}
        return dict(r)


def trozo(n: int, parte, datos: bytes) -> dict:
    """Un trozo del audio, en orden. Repetir el ultimo (la red se corto al contestar) no lo pone dos veces."""
    datos = bytes(datos or b"")
    try:
        parte = int(parte)
    except (TypeError, ValueError):
        raise Fallo("Falta decir qué trozo es.", "REUNION_TROZO", 400) from None
    with reunion.CERROJO:
        r = reunion.una(reunion.lee(), n)
        lleva = GRABANDO.get(n)
        if r["estado"] not in ("grabando", "subiendo") or lleva is None:
            raise Fallo("Esa reunión ya no está recibiendo audio.", "REUNION_CERRADA", 409)
        if parte == lleva["partes"] - 1 and lleva["ultimo"] == len(datos):
            lleva["visto"] = time.time()
            return {"partes": lleva["partes"], "bytes": lleva["bytes"]}
        if parte != lleva["partes"]:
            raise Fallo(f"Los trozos llegan desordenados: toca el {lleva['partes']}.", "REUNION_ORDEN", 409)
        if not datos:
            raise Fallo("Ese trozo viene vacío.", "REUNION_TROZO", 400)
        if lleva["bytes"] + len(datos) > PESA or (r["estado"] == "grabando" and time.time() - r["creado"] > GRABA + 600):
            raise Fallo(f"La grabación ha llegado al tope ({GRABA // 3600} horas o {reunion.cuanto_pesa(PESA)}). Termínala.",
                        "REUNION_GRANDE", 413)
        try:
            with open(lugar.SALA / r["audio"], "ab") as f:
                f.write(datos)
        except OSError as exc:
            raise Fallo(f"No se ha podido guardar el audio ({type(exc).__name__}).", "REUNION_DISCO", 502) from exc
        lleva.update(partes=lleva["partes"] + 1, bytes=lleva["bytes"] + len(datos), ultimo=len(datos), visto=time.time())
        return {"partes": lleva["partes"], "bytes": lleva["bytes"]}


def _cierra_audio(todo: dict, r: dict, dura=None, cortada: bool = False) -> bool:
    """Dar por acabado el audio de una reunion. Devuelve si queda algo que guardar."""
    GRABANDO.pop(r["id"], None)
    try:
        pesa = (lugar.SALA / r["audio"]).stat().st_size if r["audio"] else 0
    except OSError:
        pesa = 0
    if not pesa:
        todo["reuniones"].remove(r)
        reunion.borra_archivos(r)
        return False
    try:
        dicho = int(float(dura))
    except (TypeError, ValueError):
        dicho = 0
    if r["origen"] == "grabada":
        r["dura"] = min(GRABA, dicho if dicho > 0 else max(1, int(time.time() - r["creado"])))
    r.update(estado="grabada", bytes=pesa, cortada=cortada)
    return True


def termina(n: int, dura=None) -> dict:
    """Cerrar la grabacion (o la subida). Sin audio no queda nada guardado. Si hay con que,
    se pasa a texto y se levanta el acta sin que nadie lo pida."""
    with reunion.CERROJO:
        todo = reunion.lee()
        r = reunion.una(todo, n)
        if r["estado"] not in ("grabando", "subiendo"):
            return {"id": n, "guardada": True}
        queda = _cierra_audio(todo, r, dura)
        reunion.guarda(todo)
    if not queda:
        return {"id": n, "guardada": False}
    if transcribe.motores()["elegido"]:
        try:
            procesa_reunion.procesa(n)
        except Fallo as exc:                   # guardada esta: que no se pueda seguir no la pierde
            reunion.cambia(n, fallo=str(exc))
    return {"id": n, "guardada": True}


def de_archivo(ruta, titulo=None, proyecto=None, al_tocar=None, ahora: dt.datetime | None = None) -> str:
    """Una reunion a partir de un audio que ya esta en este PC: no se copia, se lee donde esta."""
    ahora = ahora or dt.datetime.now()
    recoge()
    origen = archivos._dentro(Path(str(ruta or "").strip().strip('"')).expanduser())
    if not origen.is_file():
        raise Fallo("No encuentro ese archivo.", "REUNION_ARCHIVO", 404)
    if origen.suffix.lower() not in reunion.SUENAN:
        raise Fallo("Eso no parece un audio ni un vídeo. Valen: " + ", ".join(sorted(e[1:] for e in reunion.SUENAN)) + ".",
                    "REUNION_CLASE", 415)
    pesa = origen.stat().st_size
    if not pesa or pesa > PESA:
        raise Fallo("Ese archivo está vacío." if not pesa else
                    f"Ese archivo pesa más de {reunion.cuanto_pesa(PESA)}. Pásalo a solo sonido (m4a o mp3).", "REUNION_GRANDE", 413)
    dicho = reunion.limpio(titulo, reunion.TITULO) or reunion.limpio(re.sub(r"[_\-.]+", " ", origen.stem), reunion.TITULO) or "Reunión"
    with reunion.CERROJO:
        todo = reunion.lee()
        r = _nueva(todo, titulo=dicho, cuando=min(ahora.timestamp(), origen.stat().st_mtime), origen="archivo",
                   estado="grabada", ruta=str(origen), bytes=pesa, a_mano=bool(reunion.limpio(titulo, reunion.TITULO)),
                   proyecto=reunion.cual_proyecto(proyecto, False) or proyectos.de_texto(dicho))
        reunion.guarda(todo)
        reunion.toca(r["id"])
    if al_tocar:
        al_tocar(origen, "leído")
    con = transcribe.motores()
    if not con["elegido"]:
        return (f"Guardada como reunión n.º {r['id']} «{r['titulo']}», pero todavía no se puede pasar a texto: "
                + transcribe.falta_motor(con) + " Díselo así.")
    procesa_reunion.procesa(r["id"])
    return (f"Reunión n.º {r['id']} «{r['titulo']}» en marcha: se pasa a texto con {reunion.MOTORES[con['elegido']]} y luego se "
            "levanta el acta. Se hace aparte y LIV avisará cuando esté. Dile en una frase que te pones con ello.")


def recoge() -> None:
    """Lo que quedo a medias: una grabacion sin trozos desde hace rato se da por cortada, y lo que
    se estaba trabajando al cerrar LIV vuelve a quedar pendiente."""
    with reunion.CERROJO:
        todo, cambio, ahora = reunion.lee(), False, time.time()
        for r in list(todo["reuniones"]):
            if r["estado"] in ("grabando", "subiendo"):
                lleva = GRABANDO.get(r["id"])
                if lleva is None or ahora - lleva["visto"] > VIEJA:
                    _cierra_audio(todo, r, cortada=True)
                    cambio = True
            elif r["estado"] in ("cola", "transcribiendo", "redactando") and r["id"] not in procesa_reunion.EN_ELLO:
                r["estado"] = "transcrita" if r["texto"] else "grabada"
                cambio = True
        if cambio:
            reunion.guarda(todo)
    aprueba_acta.acaba(calla=True)
