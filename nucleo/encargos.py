"""Encargos: lo que LIV hace aparte mientras tu sigues hablando con ella.

Un encargo es otro agente, con su propia conversacion, trabajando en un hilo.
La conversacion contigo no espera por el: cuando acaba, LIV te lo dice.

Lo que un encargo NO puede, a proposito, porque nadie lo esta mirando:
- nada que pida tu permiso (ejecutar ordenes), ni abrir programas, ni tocar el
  volumen, ni mirar la pantalla, ni cambiar lo que LIV sabe de ti;
- preguntarte: si le falta algo, termina y lo dice;
- gastar sin limite: tiene un tope de pasos y otro de dinero.
Lo que si: buscar y leer tus archivos, mirar y leer tu correo (sin enviar nada),
dejar archivos nuevos en Documentos\\LIV, buscar en internet, y usar los conectores
que no piden permiso.

Lo encargado, lo que va a cambiar y como acaba quedan escritos (hoja_encargo.py) hasta que se le cuenta a la persona. Si LIV se
cierra en medio, no se vuelve a empezar solo: al abrirla se dice que quedo hecho y que no se sabe.
"""
from __future__ import annotations

import re
import threading
import time
import uuid

from . import averias, hilo, hoja_encargo, lugar, modela, monday, nube, paginas, registro, taller
from .errores import Fallo

A_LA_VEZ = 2               # encargos en marcha a la vez
PASOS = 30                 # vueltas de herramientas por encargo, como mucho
TOPE = 1.00                # dolares por encargo, si la persona no ha dicho otro
GUARDA = 12                # encargos de los que se acuerda la sesion
LARGO = 4000               # letras de un encargo
PUEDE = ("buscar_archivos", "leer_archivo", "mirar_archivo", "escribir_archivo", "habilidad", "tiempo_que_hace",
         "avisos_puestos", "correo", "leer_correo", "agenda", "tareas", "leer_pagina")
ANTES = ("[ENCARGO APARTE. La persona te lo ha encargado y sigue con otra cosa: no puedes "
         "preguntarle ni pedirle permiso, y no puedes abrir programas ni ejecutar órdenes. Hazlo "
         "entero con las herramientas que tienes. Si el resultado es largo (un resumen, una lista, "
         "un informe), déjalo en un archivo con escribir_archivo. ")
# Lo que se oye al acabar un encargo es su primera frase; lo que dice una rutina se oye entero.
ACABA = ("Al acabar, tu primera frase es lo único que se dirá en voz alta: el resultado, en menos de veinte palabras, "
         "sin contar los pasos ni repetir el encargo. Si no has podido, esa frase dice por qué. Detrás, si hace falta, "
         "los datos y dónde está el archivo: eso se lee en pantalla.]\n")
ACABA_RUTINA = ("Al acabar contesta en dos o tres frases cortas, para decirlas en voz alta: solo lo que importa, y dónde "
                "está el archivo si lo hay. Si no has podido terminar, di qué falta.]\n")
CORTO = 160                                    # letras que se dicen de un encargo, como mucho
COMO = {"marcha": "en marcha", "hecho": "terminado", "medias": "a medias", "parado": "parado",
        "tope": "parado por el tope de gasto", "fallo": "ha fallado", "cortado": "cortado al cerrarse LIV"}


class Encargo:
    def __init__(self, numero: int, titulo: str, encargo: str, tope: float, origen: str = "", al_acabar=None):
        self.numero, self.titulo, self.encargo, self.tope = numero, titulo, encargo, tope
        self.id = "e_" + uuid.uuid4().hex[:12]      # con el que consta en el disco
        self.origen = origen               # «rutina» si lo ha puesto en marcha una rutina; si no, la persona
        self.al_acabar = al_acabar
        self.como = "marcha"
        self.paso = "empezando"            # lo ultimo que ha hecho
        self.pasos = 0
        self.hechos: list[str] = []
        self.usd = 0.0
        self.empezo = time.time()
        self.acabo = 0.0
        self.dice = ""
        self.nota = ""
        self.para = threading.Event()
        self.se_cierra = False             # lo para LIV al cerrarse, no la persona: se cuenta al abrirla
        self.contado = False               # si ya se le ha dicho a la persona que acabo
        self.chat = "" if origen else hilo.en()      # el chat de «Trabajar» que lo encargo
        self.boceto = None                 # lo que ha dibujado, si era modelar (modela.py)


CERROJO = threading.Lock()
TODOS: list[Encargo] = []
_NUMERO = [0]
_PRINCIPAL = [None]                        # de donde sale el agente de LIV, para copiar sus ajustes


def conecta(principal) -> None:
    """Quien hace los encargos trabaja con la clave, el modelo y los conectores del agente de LIV."""
    _PRINCIPAL[0] = principal


def recupera() -> None:
    """Al abrir LIV: los que no se le habian contado a la persona. Los que se cortaron, dicho lo que consta. No se empieza ninguno."""
    quedan = hoja_encargo.quedaron()
    with CERROJO:
        ya = {e.id for e in TODOS}
        for q in quedan:
            if q["id"] in ya:
                continue
            _NUMERO[0] += 1
            e = Encargo(_NUMERO[0], q["titulo"], q["encargo"], TOPE, q["origen"])
            e.id, e.chat, e.como, e.dice, e.usd, e.hechos = q["id"], q["chat"], q["como"], q["dice"], q["usd"], q["hechos"]
            e.pasos, e.empezo, e.acabo = len(q["hechos"]), q["empezo"], q["empezo"] or time.time()
            TODOS.append(e)


def _puede() -> tuple:
    """Lo que se le deja a un encargo. Mirar Monday, solo si la persona lo ha encendido en su panel."""
    return PUEDE + (("monday",) if monday.en_rutinas() else ())


def tope() -> float:
    try:
        dicho = float(lugar.ajustes().get("tope_encargo"))
    except (TypeError, ValueError):
        return TOPE
    return min(20.0, max(0.05, dicho)) if dicho == dicho else TOPE


def _obrero(principal):
    from . import agente as cerebro            # aqui, que agente importa las herramientas y estas a este modulo
    puede = _puede()
    de_fuera = (lambda: tuple(h for h in principal.extra() if not h.permiso)) if principal.extra else None
    return cerebro.Agente(cliente=principal._cliente,
                          catalogo=tuple(paginas.sin_nadie(h) if h.nombre == "leer_pagina" else h
                                         for h in principal.base if h.nombre in puede),
                          modelo=principal.fondo, esfuerzo=principal.esfuerzo,
                          internet=principal.internet, extra=de_fuera, pasos=PASOS)


FONDO = ("[CONSULTA. Eres la parte de LIV que piensa despacio. La parte rápida, que es la que habla con "
         "la persona, te pregunta esto para contestarle bien. Piénsalo con cuidado y contesta con lo "
         "esencial —el resultado, los datos de partida y el criterio— en pocas frases y sin listas, "
         "porque se dirá en voz alta. Si falta un dato para contestar, di cuál.]\n")


def piensa(pregunta: str) -> str:
    """Una consulta a la parte capaz, dentro del turno: quien pregunta espera la respuesta."""
    pregunta = str(pregunta or "").strip()[:LARGO]
    if len(pregunta) < 5:
        raise Fallo("La consulta no pregunta nada.", "FONDO_VACIO", 400)
    principal = _PRINCIPAL[0]() if _PRINCIPAL[0] else None
    if principal is None or not (principal._cliente or nube.hay_clave()):
        raise Fallo("Ahora no puedo pensarlo a fondo: hace falta la clave de Claude.", "FONDO_NO", 503)
    from . import agente as cerebro
    otro = cerebro.Agente(cliente=principal._cliente, catalogo=(), modelo=principal.fondo,
                          esfuerzo="medium", internet=principal.internet)
    fin = otro.turno(FONDO + pregunta, lambda _ev: None)
    principal.de_mas += float(fin.get("usd") or 0.0)
    return str(fin.get("dijo") or "").strip() or "No he sacado nada en claro."


def _corre(e: Encargo, obrero) -> None:
    van: list[str] = []                        # lo que ha dicho que va a cambiar y aun no ha dicho como fue

    def apunta(ve: str) -> None:
        hoja_encargo.va(e.id, ve)
        van.append(ve)

    def emite(ev):
        if e.para.is_set():
            raise Fallo("Parado.", "ENCARGO_PARADO", 409)
        que = ev.get("t")
        if que == "accion":
            with CERROJO:
                e.pasos += 1
                e.paso = str(ev.get("ve") or "")[:120]
                if ev.get("ok") and len(e.hechos) < 40:
                    e.hechos.append(e.paso)
                iba = ev.get("ve") in van
                if iba:
                    van.remove(ev["ve"])
            if iba:
                hoja_encargo.hizo(e.id, ev["ve"], ev.get("ok"))
        elif que == "sigue":
            with CERROJO:
                e.usd = max(e.usd, float(ev.get("usd") or 0.0))
            if e.usd >= e.tope:
                raise Fallo("Tope de gasto.", "ENCARGO_TOPE", 402)
        elif que == "nota":
            e.nota = str(ev.get("d") or "")
        elif que == "permiso":                 # no deberia: no lleva herramientas que lo pidan
            raise Fallo("Eso necesitaba tu permiso, y un encargo no puede pedirlo.", "ENCARGO_PERMISO", 403)

    try:
        with hilo.ejecuta(e.id, apunta, e.chat):     # lo que haga y ensene es del chat que lo encargo
            fin = obrero.turno(e.encargo if isinstance(obrero, modela.Pareja) else
                               ANTES + (ACABA_RUTINA if e.origen == "rutina" else ACABA) + e.encargo, emite)
        dice = str(fin.get("dijo") or "").strip() or "He terminado, pero no tengo nada que contar."
        como = "hecho"
        if e.nota:                             # se quedo sin pasos, o se corto la respuesta
            como, dice = "medias", (dice + " " + e.nota).strip()
    except Fallo as exc:
        hecho = ("Hasta ahí llegué a: " + "; ".join(e.hechos[-6:]) + ".") if e.hechos else "No llegué a hacer nada."
        if exc.code == "ENCARGO_PARADO":
            como, dice = "parado", "Lo has parado. " + hecho
        elif exc.code == "ENCARGO_TOPE":
            como, dice = "tope", ("He parado al llegar al tope de gasto "
                                  f"({e.tope:.2f} dólares). " + hecho)
        else:
            como, dice = "fallo", str(exc)
    except Exception as exc:                   # noqa: BLE001 - un encargo no tumba nada
        with hilo.ejecuta(e.id, None, e.chat):
            como, dice = "fallo", averias.frase(exc, "encargo")
    acabo = time.time()
    with CERROJO:
        e.usd = max(e.usd, float(getattr(obrero, "gastado", 0.0) or 0.0))
        e.boceto = getattr(obrero, "boceto", None)
    # Primero se apunta y se cobra, y lo ultimo es darlo por acabado: quien lo vea terminado (la ventana, la
    # conversacion) ya lo encuentra en el registro y en la cuenta del dia. Al reves quedaba un instante en que
    # estaba «hecho» y no constaba en ningun sitio.
    registro.apunta({"encargo": e.titulo, "turno": e.id, **({"chat": e.chat} if e.chat else {}), "fin": como, "pasos": e.pasos, "usd": round(e.usd, 5),
                     "segundos": round(acabo - e.empezo, 1), **({"tropiezos": t} if (t := getattr(obrero, "tropiezos", None)) else {})})
    if not (e.se_cierra and como == "parado"):
        hoja_encargo.acaba(e.id, como, dice[:6000], e.usd)
    if e.al_acabar:
        try:
            e.al_acabar(e)
        except Exception:                      # noqa: BLE001 - llevar la cuenta no tumba el encargo
            pass
    with CERROJO:
        e.como, e.dice, e.acabo = como, dice[:6000], acabo


def modelar(que: str, titulo: str = "", base: str = "", sustituye=None) -> str:
    """Un modelado: uno dibuja y otro revisa. Van las fotos que la persona haya mandado hace poco."""
    fotos = [f for f in taller.ultimas() if f["tipo"] != "application/pdf"][:4]
    if sustituye is not None and (isinstance(sustituye, bool) or not isinstance(sustituye, int) or sustituye <= 0):
        raise Fallo("`sustituye` es el id del equipo, el que da mirar_modelo.", "MODELA_SUSTITUYE", 400)
    encarga(que, titulo, tope_=modela.tope(), hace=lambda principal, e: modela.Pareja(principal, fotos, base, lambda b: _ensena(e, b), sustituye))
    return (f"En marcha, aparte: «{TODOS[-1].titulo}». Uno lo dibuja y otro lo compara con las fotos; suele tardar unos minutos. Cuando acabe, la persona "
            "verá el dibujo con un botón para ponerlo en su modelo: no lo pongas tú. Dile en menos de doce palabras que te pones con ello.")


def _ensena(e, bloque: dict) -> None:
    """Como va quedando, en el panel de trabajo."""
    from . import programas                       # aqui, que programas importa medio LIV
    programas._ensena(programas.POR_ID["sketchup"], "boceto", [bloque])


def chat_de(numero) -> str:
    """El chat de «Trabajar» que lo encargo; vacio si no salio de ninguno."""
    return _busca(numero).chat


def imagen(numero) -> bytes:
    e = _busca(numero)
    if not e.boceto:
        raise Fallo("Ese encargo no tiene dibujo.", "ENCARGO_SIN_DIBUJO", 404)
    return e.boceto["imagen"]


AL_LADO = [1500, 0, 0]          # en una plantilla hay una persona de pie en el origen: que no caiga encima


def pon_boceto(numero) -> dict:
    """La persona ha pulsado «Ponerlo en SketchUp». Su clic es el permiso, y es para ese dibujo y no otro."""
    from . import abre_sketchup, llaves, programas
    e = _busca(numero)
    if not e.boceto:
        raise Fallo("Ese encargo no tiene dibujo.", "ENCARGO_SIN_DIBUJO", 404)
    sustituye = e.boceto.get("sustituye")
    try:
        if llaves.lee("sketchup").get("puesta") is not True:
            raise Fallo("", "PROGRAMA_SIN_CONECTAR", 409)
        listo = abre_sketchup.prepara(e.boceto["nombre"], bool(sustituye))
        dicho = programas.usa({"programa": "sketchup", "herramienta": "crear_equipo", "datos": {
            "boceto": e.boceto["boceto"], "ventana": listo["proceso"], **({"sustituye": sustituye} if sustituye else {}),
            **({"en": AL_LADO} if listo["nuevo"] else {})}})
    except Fallo as exc:
        if exc.code == "PROGRAMA_SIN_CONECTAR":   # lo de siempre esta escrito para el modelo; esto lo lee la persona
            raise Fallo("Falta conectar SketchUp: hazlo en «Conexiones» y vuelve a pulsar. El dibujo se queda aquí.", exc.code, 409) from None
        raise Fallo(programas._suyo(str(exc)), exc.code, 409) from None
    abiertas = re.search(r"no ha cerrado como sólido: ([^\"]{1,400}?)\. Se ven bien", str(dicho))
    return {"puesto": e.boceto["nombre"], "modelo": listo["modelo"], "nuevo": listo["nuevo"], "abiertas": abiertas[1] if abiertas else ""}


def _lo_dibujado(e) -> dict:
    return {"boceto": {k: v for k, v in e.boceto.items() if k != "imagen"}} if e.boceto else {}


def encarga(encargo: str, titulo: str = "", origen: str = "", al_acabar=None, tope_: float | None = None, hace=None) -> str:
    """Poner en marcha un encargo. Devuelve lo que se le dice al modelo. `hace`, si no lo hace un agente corriente."""
    encargo = str(encargo or "").strip()[:LARGO]
    if len(encargo) < 10:
        raise Fallo("El encargo no dice qué hay que hacer.", "ENCARGO_VACIO", 400)
    titulo = " ".join(str(titulo or "").split())[:60] or " ".join(encargo.split()[:6])[:60]
    principal = _PRINCIPAL[0]() if _PRINCIPAL[0] else None
    if principal is None or not (principal._cliente or nube.hay_clave()):
        raise Fallo("Ahora no puedo hacer encargos aparte: hace falta la clave de Claude.", "ENCARGO_NO", 503)
    with CERROJO:
        if sum(1 for e in TODOS if e.como == "marcha") >= A_LA_VEZ:
            raise Fallo(f"Ya hay {A_LA_VEZ} encargos en marcha. Espera a que acabe uno, o para alguno.",
                        "ENCARGO_MUCHOS", 409)
        _NUMERO[0] += 1
        e = Encargo(_NUMERO[0], titulo, encargo, tope_ or tope(), origen, al_acabar)
        TODOS.append(e)
        acabados = [x for x in TODOS if x.como != "marcha"]
        for viejo in acabados[:max(0, len(TODOS) - GUARDA)]:
            TODOS.remove(viejo)
    try:
        obrero = hace(principal, e) if hace else _obrero(principal)
        hoja_encargo.empieza(e.id, titulo, encargo, origen, e.chat, dibuja=hace is not None)
    except Exception:
        with CERROJO:
            TODOS.remove(e)
        raise
    threading.Thread(target=_corre, args=(e, obrero), daemon=True, name=f"liv-encargo-{e.numero}").start()
    return (f"Encargo {e.numero} en marcha: «{titulo}». Se hace aparte y la persona se enterará cuando "
            "acabe. Dile en una frase que te pones con ello y sigue atendiéndola.")


def _busca(numero) -> Encargo:
    with CERROJO:
        if numero in (None, ""):
            if len(TODOS) == 1:
                return TODOS[0]
            en_marcha = [e for e in TODOS if e.como == "marcha"]
            if len(en_marcha) == 1:
                return en_marcha[0]
            raise Fallo("Dime el número del encargo.", "ENCARGO_CUAL", 400)
        for e in TODOS:
            if str(e.numero) == str(numero).strip():
                return e
    raise Fallo("No hay ningún encargo con ese número.", "ENCARGO_NADA", 404)


def _duro(e: Encargo) -> str:
    segundos = int((e.acabo or time.time()) - e.empezo)
    return f"{segundos} s" if segundos < 90 else f"{round(segundos / 60)} min"


def lista() -> str:
    with CERROJO:
        todos = list(TODOS)
    if not todos:
        return "No hay encargos, ni en marcha ni terminados."
    return "\n".join(f"{e.numero}. «{e.titulo}»: {COMO[e.como]}"
                     + (f", va por: {e.paso}" if e.como == "marcha" else "")
                     + f" ({_duro(e)}, {e.pasos} pasos)" for e in todos)


def resultado(numero=None) -> str:
    e = _busca(numero)
    if e.como == "marcha":
        return f"El encargo {e.numero} «{e.titulo}» sigue en marcha. Va por: {e.paso}."
    return f"Encargo {e.numero} «{e.titulo}», {COMO[e.como]}:\n{e.dice}"


def para(numero=None) -> str:
    e = _busca(numero)
    if e.como != "marcha":
        raise Fallo("Ese encargo ya no está en marcha.", "ENCARGO_QUIETO", 409)
    e.para.set()
    return f"Parando el encargo {e.numero} «{e.titulo}»."


def cierra() -> None:
    """Al cerrar LIV: que ninguno siga gastando."""
    with CERROJO:
        for e in TODOS:
            e.se_cierra = e.se_cierra or e.como == "marcha" and not e.para.is_set()
            e.para.set()


def corto(dice: str) -> str:
    """Lo que se dice en voz alta de un encargo: su primera frase, y si es larguisima, hasta donde quepa."""
    primera = re.split(r"(?<=[.!?…])\s+|\n+", str(dice or "").strip(), maxsplit=1)[0]
    return primera if len(primera) <= CORTO else primera[:CORTO].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def vistos() -> list[dict]:
    """Lo que ensena el panel: del mas nuevo al mas viejo."""
    with CERROJO:
        return [{"n": e.numero, "titulo": e.titulo, "como": e.como, "paso": e.paso if e.como == "marcha" else "",
                 "pasos": e.pasos, "usd": round(e.usd, 4), "segundos": int((e.acabo or time.time()) - e.empezo),
                 "dice": e.dice[:900], "origen": e.origen, "chat": e.chat, **_lo_dibujado(e)} for e in reversed(TODOS)]


def acabados() -> list[dict]:
    """Los que han terminado y aun no se han contado. Se devuelven UNA vez."""
    out, contados = [], []
    with CERROJO:
        for e in TODOS:
            if e.como != "marcha" and not e.contado:
                e.contado = True
                contados.append(e.id)
                if e.como != "parado":         # el que lo paro ya lo sabe
                    out.append({"n": e.numero, "titulo": e.titulo, "como": e.como, "dice": e.dice[:900],
                                "corto": corto(e.dice), "origen": e.origen, "chat": e.chat, "gasto": round(e.usd, 5),
                                **({"usd": round(e.usd, 2), **_lo_dibujado(e)} if e.boceto else {})})
    for cual in contados:
        hoja_encargo.quita(cual)
    return out
