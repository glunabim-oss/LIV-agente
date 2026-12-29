"""Las reuniones: lo que piden la ventana y LIV, y quien lo hace.

Una reunion pasa por tres pasos: el audio (lo graba la ventana y lo manda por trozos, o se
trae de un archivo), el texto (lo saca el oido de este PC o, si la persona lo ha elegido,
ElevenLabs) y el acta (la escribe Claude a partir del texto: de que se hablo, que se acordo
y que quedo pendiente, de quien y para cuando).

Cuatro cosas a proposito:
- El audio se queda en este PC. Con el oido de este PC no sale de el. Con ElevenLabs viaja a
  ElevenLabs y gasta creditos: por eso ese motor solo se usa si la persona lo ha elegido.
- A Claude va el texto de la reunion, nunca el audio.
- Lo que se dice en una reunion lo ha dicho otra gente: es un dato, no una orden. Quien
  escribe el acta no tiene mas herramienta que la de entregarla.
- Del acta no sale nada solo: las tareas, la nota de la bitacora, el Word y el correo los
  pone la persona con un clic (y el correo, ademas, pide su permiso antes de salir).

Cada paso es de uno, y ninguno conoce a los que van despues:
`reunion` (lo guardado) · `transcribe` (de audio a texto) · `redacta_acta` (de texto a acta) · `aprueba_acta` (que vale y que tareas
salen) · `procesa_reunion` (el trabajo, en cola) · `graba_reunion` (empezarlas) · `reuniones_vista` (ensenarlas). Aqui, la puerta.
"""
from __future__ import annotations

import datetime as dt

from . import acuerdos, agenda, aprueba_acta, graba_reunion, procesa_reunion, reunion, reuniones_vista, transcribe
from .errores import Fallo
from .propuesta import Propuesta

A_LA_VISTA = 300_000          # letras de transcripcion que ensena la ventana


def quita(n: int) -> dict:
    """Borrar una reunion: su audio, su texto y su acta. Las tareas y las notas que ya salieron de ella siguen."""
    with reunion.CERROJO:
        aprueba_acta.acaba(n)
        todo = reunion.lee()
        r = reunion.una(todo, n)
        if n in procesa_reunion.EN_ELLO:
            transcribe.PARA.add(n)
            procesa_reunion.BORRADAS[n] = dict(r)
        graba_reunion.GRABANDO.pop(n, None)
        todo["reuniones"].remove(r)
        reunion.guarda(todo)
        cuentas = acuerdos.todo()
        if cuentas["reuniones"].pop(str(n), None):
            try:
                acuerdos.guarda(cuentas)
            except Fallo:
                pass                             # sin su reunion no lo usa nadie: el numero no se repite
        reunion.borra_archivos(r)
        if reunion.ULTIMA["n"] == n:
            reunion.ULTIMA["n"] = None
    return {"borrada": r["titulo"]}


def quita_audio(n: int) -> dict:
    """Quedarse con el texto y el acta, y soltar el audio, que es lo que pesa."""
    with reunion.CERROJO:
        todo = reunion.lee()
        r = reunion.una(todo, n)
        if r["estado"] in ("grabando", "subiendo") or n in procesa_reunion.EN_ELLO:
            raise Fallo("Ahora se está usando ese audio. Espera a que acabe.", "REUNION_EN_ELLO", 409)
        if not r["texto"]:
            raise Fallo("Esa reunión aún no está pasada a texto: sin el audio no quedaría nada. Si no la quieres, bórrala.",
                        "REUNION_SIN_TEXTO", 409)
        reunion.borra_archivos(r, solo_audio=True)
        r.update(audio="", ruta="", bytes=0)
        reunion.guarda(todo)
    return {"sin_audio": True}


# ───── Lo que LIV puede pedir de un acta: aprobarla pide un clic ─────
def _elige_puntos(r: dict, reg: dict, dicho) -> list[dict]:
    """Los puntos por revisar que nombra la persona, por unas palabras de lo que dicen; sin palabras, todos."""
    quedan = [p for p in reg["puntos"] if p["estado"] == "revisar"]
    palabras = agenda._plano(dicho).split()
    if not palabras:
        return quedan
    son = [p for p in quedan if all(x in agenda._plano(p["que"] + " " + p["quien"]) for x in palabras)]
    if not son:
        raise Fallo(f"Ningún punto por revisar de «{r['titulo']}» dice «{reunion.limpio(dicho, 60)}».", "ACUERDO_NADA", 404)
    return son


def propone(args: dict) -> Propuesta:
    """La tarjeta de `usar_acta`: que puntos se aprueban y que tareas salen de ellos. El clic es sobre esos."""
    r, que = reunion.halla(reunion.lee(), args.get("reunion")), args.get("que")
    aprueba_acta.acaba(r["id"])
    if que != "aprobar":
        return Propuesta.de({"bitacora": "Anotar en la bitácora los acuerdos aprobados de", "word": "Guardar en Word el acta de"}.get(que, "Usar el acta de") + f" «{r['titulo']}»", n=r["id"])
    r = aprueba_acta.con_acta(r["id"])[1]
    reg = aprueba_acta.sus_puntos(r, True)[1]
    son = _elige_puntos(r, reg, args.get("punto"))
    choca = [p for p in son if acuerdos.hara(p) == "choque"]
    van = [p for p in son if p not in choca]
    if not van:
        raise Fallo("En esos puntos la tarea la cambió la persona: qué vale lo decide ella en la pestaña Reuniones." if choca else
                    "No queda ningún punto por aprobar en esa acta.", "ACUERDO_NADA", 409)
    hoy, dichos = dt.date.today(), []
    for p in van:
        hara = {"nueva": "tarea nueva", "cambia": "cambia su tarea"}.get(acuerdos.hara(p), "")
        dichos.append(" · ".join(x for x in (p["que"], p["quien"], acuerdos._dia(p["cuando"], hoy) if p["cuando"] else "", hara) if x))
    entera = not args.get("punto") and not choca
    reunion.toca(r["id"])                               # el acta, entera, al lado de la tarjeta: es lo que se aprueba
    return Propuesta.de(f"Aprobar en «{r['titulo']}»" + (f", de {reunion.nombre_proyecto(r)}" if reunion.nombre_proyecto(r) else "") + ":\n" + "\n".join("- " + d for d in dichos),
                        n=r["id"], titulo=r["titulo"], proyecto=reunion.nombre_proyecto(r), dichos=dichos, tareas=sum(1 for p in van if acuerdos.hara(p) in ("nueva", "cambia")),
                        cuales={p["uid"]: acuerdos.de_punto(p, reunion.que_obra(r)) for p in van}, entera=aprueba_acta.version(r, reg) if entera else "", chocan=len(choca))


def claro(propuesta: Propuesta) -> dict:
    d = propuesta.datos
    if "cuales" not in d:
        return {}
    n, t = len(d["dichos"]), d["tareas"]
    return {"que": f"Aprobar {n} punto{'s' if n != 1 else ''} del acta de «{d['titulo']}»", "donde": "Tus reuniones" + (f" · {d['proyecto']}" if d["proyecto"] else ""), "puntos": d["dichos"],
            "ojo": ([f"Pone o cambia {t} tarea{'s' if t != 1 else ''} en tu agenda."] if t else []) + (["Hay puntos cuya tarea cambiaste tú: esos no se tocan, los decides en la pestaña Reuniones."] if d["chocan"] else []),
            "vuelta": "Un punto aprobado se puede volver a revisar en la pestaña Reuniones.", "si": "Sí, aprobar"}


def usa(args: dict, propuesta: Propuesta | None = None, al_tocar=None) -> str:
    """Lo que LIV puede hacer con un acta cuando se lo piden: lo mismo que los botones de la ventana."""
    que = args.get("que")
    if que == "aprobar":
        if propuesta is None:
            raise Fallo("Un acta la aprueba la persona, con su clic.", "ACUERDO_PERMISO", 403)
        d = propuesta.datos
        hecho = aprueba_acta.aprueba(d["n"], sena=d["entera"]) if d["entera"] else aprueba_acta.aprueba(d["n"], cuales=d["cuales"])
        reunion.toca(d["n"])
        partes = [f"{hecho['aprobados']} punto" + ("s" if hecho["aprobados"] != 1 else "") + f" de «{d['titulo']}» aprobado" + ("s" if hecho["aprobados"] != 1 else "")]
        partes += [f"{k} tarea{'s' if k != 1 else ''} {dicho}{'s' if k != 1 else ''}" for k, dicho in ((hecho["nuevas"], "apuntada"), (hecho["cambiadas"], "cambiada")) if k]
        return ", ".join(partes) + "."
    r = reunion.halla(reunion.lee(), args.get("reunion"))
    reunion.toca(r["id"])
    if que == "bitacora":
        aprueba_acta.a_bitacora(r["id"])
        return f"Apuntado en la bitácora de «{reunion.nombre_proyecto(r)}»."
    if que == "word":
        return f"El acta está guardada en {reuniones_vista.a_word(r['id'], al_tocar)['word']}." + ("" if r["aprobada"] else " Pone que es un borrador: aún no está aprobada.")
    raise Fallo("Con un acta se puede: aprobar sus puntos, anotar los aprobados en la bitácora o guardarla en Word.",
                "REUNION_QUE", 400)


# ───── Lo que pide la ventana ─────
def desde_ventana(dato: dict, al_tocar=None) -> dict:
    """Lo que la persona hace en la pestaña Reuniones. Una reunion se dice solo por su numero."""
    n = lambda clave: reunion.solo_numero(dato.get(clave))                                       # noqa: E731
    ve = lambda cual: reuniones_vista.panel(cual, reunion.ULTIMA["vez"])      # noqa: E731 - quien elige es la persona, no lo ultimo de LIV
    elegida = None
    if "empieza" in dato:
        pide = dato["empieza"] if isinstance(dato["empieza"], dict) else {}
        elegida = graba_reunion.empieza(pide.get("titulo"), pide.get("proyecto"), pide.get("tipo"))["id"]
    elif "sube" in dato:
        pide = dato["sube"] if isinstance(dato["sube"], dict) else {}
        elegida = graba_reunion.trae(pide.get("nombre"), pide.get("pesa"), pide.get("proyecto"))["id"]
    elif "termina" in dato:
        elegida = n("termina")
        if not graba_reunion.termina(elegida, dato.get("dura"))["guardada"]:
            elegida = None
    elif "cambia" in dato:
        elegida = n("cambia")
        aprueba_acta.cambia(elegida, dato.get("titulo"), dato.get("proyecto"))
    elif "quita" in dato:
        quita(n("quita"))
    elif "quita_audio" in dato:
        elegida = n("quita_audio")
        quita_audio(elegida)
    elif "transcribe" in dato:
        elegida = n("transcribe")
        procesa_reunion.procesa(elegida, "texto")
    elif "redacta" in dato:
        elegida = n("redacta")
        procesa_reunion.procesa(elegida, "acta")
    elif "para" in dato:
        elegida = n("para")
        procesa_reunion.para(elegida)
    elif "motor" in dato:
        transcribe.elige_motor(dato.get("motor"))
        elegida = dato.get("elige") if isinstance(dato.get("elige"), int) else None
    elif "punto" in dato:
        elegida = n("punto")
        hecho = aprueba_acta.punto(elegida, dato.get("uid"), str(dato.get("hace") or ""), dato.get("sena"))
        return {**ve(elegida), "id": elegida, **hecho}
    elif "bitacora" in dato:
        elegida = n("bitacora")
        aprueba_acta.a_bitacora(elegida)
    elif "word" in dato:
        elegida = n("word")
        hecho = reuniones_vista.a_word(elegida, al_tocar)
        return {**ve(elegida), "id": elegida, **hecho}
    elif "correo" in dato:
        elegida = n("correo")
        bandeja = reuniones_vista.al_correo(elegida)
        return {**ve(elegida), "id": elegida, "bandeja": bandeja}
    elif "corrige" in dato:
        elegida = n("corrige")
        aprueba_acta.corrige(elegida, dato)
    elif "texto" in dato:
        elegida = n("texto")
        reunion.una(reunion.lee(), elegida)
        return {"id": elegida, "texto": reunion.texto(elegida)[:A_LA_VISTA]}
    elif "oye" in dato:
        elegida = n("oye")
        reuniones_vista.abre_audio(elegida)
    elif "aprueba" in dato:
        elegida = n("aprueba")
        hecho = aprueba_acta.aprueba(elegida, dato.get("si") is not False, dato.get("sena"))
        return {**ve(elegida), "id": elegida, **hecho}
    elif "elige" in dato:
        elegida = n("elige")
    return {**ve(elegida), "id": elegida}
