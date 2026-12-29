"""De quien es cada dibujo de AutoCAD y cada modelo de Revit: un cambio lo coge, lo ocupa mientras no se sepa como quedo, y solo se suelta cuando consta.

Dos reglas. Si no se puede anotar que se va a hacer, no se hace. Y de lo que no se sabe se dice que no se sabe: cuando
AutoCAD no contesta, el cambio puede estar hecho.

Por aqui pasa todo lo que LIV escribe en ellos: los cambios de `plano_autocad`, los preparados en Revit y las ordenes de una en
una de `usar_programa`. Lo que aqui se llama dibujo es lo abierto, sea un plano o un modelo (`sitios`).
Mientras uno siga sin saberse, en ese dibujo no se escribe nada mas, ni con el raton. Que la persona diga
como quedo aclara el cambio, pero el dibujo no se suelta hasta que consta que AutoCAD ya no sigue con el.
"""
from __future__ import annotations

import collections
import hashlib
import json

from . import almacen, autocad, evidencia_cad as ev, hilo, historial, operaciones as op, procesos, revit, sitios
from .errores import Fallo
from .propuesta import Propuesta


NO_SALIERON = ("fallida", "cancelada", "esperando", "lista", "propuesta", "reclamada")
SI_LO_PIDE = "No lo vuelvas a proponer por tu cuenta: díselo a la persona y, si después de mirar el plano lo pide otra vez, se prepara de nuevo."


destino = sitios.destino


def si_lo_pide(o: op.Operacion) -> str:
    return SI_LO_PIDE.replace("el plano", sitios.de(o.destino).el)


class Apunte:
    """Un cambio que se esta haciendo. Quien lo hace avisa aqui de cada paso."""

    def __init__(self, dibujo: dict, accion: str, pasos: list, ordenes: list, tarjeta: dict, parametros: dict | None = None, repasa=None):
        """El clic ya esta dado. Se anota y se gasta en el mismo momento. `repasa`: ver `almacen.nueva`."""
        cuenta = collections.Counter()
        for o in ordenes:
            cuenta[o["cmd"]] += len(o["params"]["handles"])
        propuesta = op.crea(destino(dibujo), accion, parametros=parametros or {"pasos": pasos}, alcance={
            "objetos": len({h for o in ordenes for h in o["params"]["handles"]}), "ordenes": dict(cuenta),
            "huella": hashlib.sha256(json.dumps(ordenes, sort_keys=True).encode("utf-8")).hexdigest(), **({"recursos": list(dibujo["recursos"])} if dibujo.get("recursos") else {})})
        ensenada = op.ensena(propuesta)
        lista = op.decide(ensenada, True, ensenada.huella)
        self.op, self.anotado = op.reclama(lista), True
        # De que turno y de que chat es: si se corta, con esto se sabe que llego a hacer.
        almacen.nueva([propuesta, ensenada, lista, self.op], {**tarjeta, **{k: v for k, v in (("chat", hilo.en()), ("turno", hilo.turno())) if v}}, repasa)

    @classmethod
    def suelta(cls, dibujo: dict, herramienta: str, datos: dict, que: str, puntos: list, repite: str = "") -> "Apunte":
        """Una orden de una en una. De sus datos se guarda la huella, no el contenido."""
        return cls(dibujo, historial.SUELTA, [], [], {"dibujo": dibujo.get("titulo") or "", "que": que, "puntos": puntos, "suelta": True, **({"repite": repite} if repite else {})},
                   de_suelta(herramienta, datos))

    def envia(self, copia: str = "", prueba: dict | None = None, archivo: str = "") -> None:
        """Lo ultimo antes de llamar a AutoCAD. Si no se puede escribir, o ya no es suyo, no se llama."""
        sigue = op.envia(self.op)
        almacen.cambia(self.op, sigue, tarjeta={"copia": copia, "archivo": archivo} if copia or archivo else None, prueba=prueba)
        self.op = sigue

    def no_sale(self, exc: BaseException) -> None:
        """No se ha llegado a mandar nada."""
        self._cierra(op.responde(self.op, op.NO_ENVIADO, _codigo(exc)))

    def responde(self, exc: BaseException | None = None, sabe=None) -> str:
        """Lo que ha contestado el programa, en una de las palabras de `operaciones`. `sabe` lo entiende en los que no son AutoCAD."""
        sabido, codigo = sabe(exc) if sabe and exc else (ev.sabido(exc), _codigo(exc) if exc else "")
        self._cierra(op.responde(self.op, sabido, codigo[:60]))
        return sabido

    def observa(self, que: str, puede_seguir: bool = False, datos: dict | None = None) -> None:
        """Lo que se ha visto al releer el plano."""
        self._cierra(op.observa(self.op, que, puede_seguir, datos))

    def _cierra(self, *pasos: op.Operacion) -> None:
        """Lo de AutoCAD ya ha pasado: que no se pueda anotar no lo cambia. En la base se queda en marcha, y la proxima vez se mira."""
        try:
            if self.anotado:
                almacen.cambia(self.op, *pasos)
        except Fallo:
            self.anotado = False
        self.op = pasos[-1]


def _codigo(exc: BaseException) -> str:
    if not isinstance(exc, Fallo):
        return type(exc).__name__[:60]
    dijo = ev.sabido(exc) == op.SIN_RESPUESTA and not ev.se_corto(exc)
    return ((historial.CON_ERROR if dijo else "") + ev.codigo(exc))[:60]


def de_suelta(herramienta: str, datos: dict) -> dict:
    crudo = json.dumps(datos, ensure_ascii=False, sort_keys=True, default=str)
    return {"herramienta": herramienta, "huella": hashlib.sha256(crudo.encode("utf-8")).hexdigest()}


def _en_el_mismo(f: almacen.Fila, dibujo: dict, archivo) -> bool:
    """Si aquel cambio fue en este dibujo, aunque desde entonces se haya cerrado AutoCAD: entonces lo que consta es su archivo, y
    si falta, su nombre. `archivo` se pregunta solo si hace falta."""
    if f.op.destino == destino(dibujo):
        return True
    if not sitios.de(dibujo).exe or sitios.de(dibujo) != sitios.de(f.op.destino):
        return False                              # una tarea de Monday tiene siempre el mismo numero: que se llamen igual no dice nada
    uno, otro = str(f.tarjeta.get("archivo") or "").casefold(), str(archivo() if callable(archivo) else archivo).casefold()
    return uno == otro if uno and otro else bool(dibujo.get("titulo")) and f.tarjeta.get("dibujo") == dibujo["titulo"]


def anterior(dibujo: dict, accion: str, parametros: dict, archivo="") -> almacen.Fila | None:
    """La ultima vez que se mando esto mismo en este dibujo, si no consta que quedara bien. Vale entre turnos, entre chats y aunque
    se hayan cerrado LIV o AutoCAD. Las que consta que no se hicieron no cuentan."""
    for f in almacen.lista(1000, accion=accion):
        if f.op.contenido["parametros"] != parametros or f.op.estado in NO_SALIERON and not op.no_consta(f.op) or not _en_el_mismo(f, dibujo, archivo):
            continue
        return f if op.se_puede_proponer(f.op) == op.SI_LO_PIDES else None
    return None


def si_se_repite(dibujo: dict, accion: str, parametros: dict, archivo="") -> dict:
    """Al preparar una tarjeta. Si es repetir algo que no consta como quedo, la tarjeta lo dice con su nombre, y su clic autoriza a
    repetir ESO: va atado a aquel cambio. En el mismo turno no se prepara: seria el agente insistiendo por su cuenta."""
    f = anterior(dibujo, accion, parametros, archivo)
    if f is None:
        return {}
    s = sitios.de(dibujo)
    if hilo.turno() and f.tarjeta.get("turno") == hilo.turno():
        fallo = Fallo(f"Esto mismo se acaba de mandar en {s.este} ({historial.nombre(f)}) y quedó así: {historial.como_quedo(f.op)} {si_lo_pide(f.op)} No he tocado nada.",
                      "PLANO_NO_INSISTAS", 409)
        fallo.claro = f"Ya lo he intentado y no me consta que quedara bien. Mira {s.el} y dime si lo quieres otra vez."
        raise fallo
    return {"id": f.op.id, "dice": f"Esto ya lo mandé una vez en {s.en_este} ({historial.nombre(f)}). {historial.como_quedo(f.op)} Mira {s.el}: si pulsas que sí, lo hago otra vez."}


def boton(repite: dict | None) -> str:
    return "Sí, hazlo otra vez" if repite else "Sí, hazlo"


def autorizado(dibujo: dict, accion: str, parametros: dict, repite: dict | None, archivo="") -> None:
    """Justo antes de mandarlo: si es repetir algo que no consta como quedo, el clic tiene que ser para repetir eso. Una tarjeta
    preparada antes de saberlo (dos iguales delante, por ejemplo) no vale."""
    f = anterior(dibujo, accion, parametros, archivo)
    if f is not None and f.op.id != (repite or {}).get("id"):
        s = sitios.de(dibujo)
        fallo = Fallo(f"Después de enseñar esta tarjeta se mandó lo mismo en {s.este} ({historial.nombre(f)}) y quedó así: {historial.como_quedo(f.op)} "
                      f"El clic no era para repetirlo. {si_lo_pide(f.op)} No he tocado nada.", "PLANO_YA_MANDADO", 409)
        fallo.claro = f"Esto mismo ya se mandó después de enseñarte la tarjeta, y no me consta que quedara bien. No lo repito: mira {s.el} y dime si lo quieres otra vez."
        raise fallo


def pendiente(dibujo: dict) -> almacen.Fila | None:
    """El cambio que ocupa ese dibujo, o parte de lo que se va a tocar, si lo hay. Si no se sabe lo que hay, es un fallo: no saberlo no
    es estar libre."""
    return next(iter(_pendientes(dibujo)), None)


def _pendientes(dibujo: dict) -> list[almacen.Fila]:
    suyo, s = sitios.recursos(dibujo), sitios.de(dibujo)
    filas = almacen.abiertas(tocan=suyo)
    almacen.sin_revisar()                         # despues de leer: si la base estaba rota, la marca es de ahora mismo
    if rota := next(iter(almacen.ilegibles(tocan=suyo)), None):
        fallo = Fallo(f"En {s.este} hay un cambio de LIV que no puedo leer en el historial ({historial._rota(rota)}): no sé qué era ni si se hizo. No cambio nada ahí hasta que la "
                      "persona lo mire y lo diga en la tarjeta que tiene en la ventana. No he tocado nada.", "PLANO_SIN_ACLARAR", 409)
        fallo.claro = f"Hay un cambio anterior en {s.en_este} que no puedo leer en mi historial. Mira {s.el} y pulsa el botón de la tarjeta."
        raise fallo
    for fila in filas:
        if fila.op.estado == "declarada" and not _suelta(fila):
            fallo = Fallo(f"La persona ya ha dicho cómo quedó el cambio anterior, pero {s.nombre} no ha vuelto a contestar y puede seguir con él. No escribo en {s.ese} "
                          "hasta que conteste. No he tocado nada: prueba dentro de un momento.", "PLANO_SIGUE", 409)
            fallo.claro = f"{s.nombre} aún no ha vuelto a contestar y puede seguir con el cambio anterior. Espera un momento, o ciérralo si se ha quedado colgado."
            raise fallo
    return [f for f in filas if f.op.estado != "declarada"]


_QUIEN = {"autocad": autocad, "revit": revit}     # quien sabe hablar con cada uno


def _ha_acabado(sitio: str) -> bool:
    """Si consta que el programa de ese destino ya no puede seguir con nada de antes. De un servicio de internet no consta nunca."""
    s = sitios.de(sitio)
    return not s.remoto and _QUIEN[s.id].ha_acabado(sitios.partes(sitio)[0])


def _se_suelta(o: op.Operacion) -> bool:
    """Si lo que ha dicho la persona basta para volver a escribir ahi. En un programa de este PC se espera a que conste que ha acabado. De
    Monday no puede constar: decide ella, y la tarjeta le dice antes lo que puede pasar."""
    return sitios.de(o.destino).remoto or not op.puede_seguir(o) or _ha_acabado(o.destino)


def _suelta(fila: almacen.Fila) -> bool:
    if not sitios.de(fila.op.destino).remoto and not _ha_acabado(fila.op.destino):
        return False
    almacen.cambia(fila.guardada, op.suelta(fila.op))
    return True


def quieto(programa: str = "autocad") -> str:
    """Por que no se puede usar el raton ni el teclado en ese programa ahora mismo, o vacio. Por ahi tambien se cambia un plano."""
    s = sitios.SITIOS[programa]
    try:
        filas, rotas = almacen.abiertas(), almacen.ilegibles()
        if almacen.por_revisar() is not None:
            return almacen.con_marca().claro
    except Fallo:
        return f"No puedo leer el historial de cambios en tus planos: sin él no toco {s.nombre}."
    for f in filas:
        if sitios.de(f.op.destino) != s:
            continue
        if f.op.estado == "declarada" and _suelta(f):
            continue
        if procesos.vive(s.exe, sitios.partes(f.op.destino)[0]) is not False:
            return f"En {s.nombre} hay un cambio mío en marcha o sin aclarar ({historial.nombre(f)}). Hasta saber cómo quedó no toco {s.nombre}, tampoco con el ratón."
    if any(sitios.de(r["destino"]) == s and procesos.vive(s.exe, sitios.partes(r["destino"])[0]) is not False for r in rotas):
        return f"En {s.nombre} hay un cambio mío sin aclarar. Hasta que lo mires no toco {s.nombre}, tampoco con el ratón."
    return ""


def libre(dibujo: dict) -> None:
    """Para una orden suelta: que en ese dibujo no haya un cambio de LIV sin aclarar."""
    if fila := pendiente(dibujo):
        raise sin_aclarar(fila)


def aclara(dibujo: dict, mira, visto=None) -> str:
    """Si ahi quedo un cambio sin saberse, se mira ahora. Si ya se sabe, se dice; si no, no se propone otro. `mira` lo lee y lo anota.
    Lo que se va a tocar puede chocar con varios: se miran todos. `visto` recibe cada uno y como ha quedado."""
    dichos, duda = [], None
    for fila in _pendientes(dibujo):
        queda = mira(fila, dibujo)
        if queda.ocupa:
            duda = duda or fila
            continue
        if visto:
            visto(fila, queda)
        dichos.append(f"Mi cambio anterior ({historial.nombre(fila)}) " + ("no dejó ningún cambio que se vea: lo acabo de mirar." if queda.estado in op.SIN_EFECTO else
                                                                           "SÍ se hizo: lo acabo de comprobar. No lo pidas dos veces."))
    if duda:
        raise sin_aclarar(duda)
    return " ".join(dichos)


def lo_que_se_vio(fila: almacen.Fila, queda: op.Operacion) -> str:
    """Lo que se contesta al boton «Que lo mire LIV»."""
    if queda.ocupa and sitios.de(queda.destino).remoto and op.puede_seguir(queda) and queda.ultimo.observado and queda.ultimo.observado[-1].que != op.ILEGIBLE:
        s = sitios.de(queda.destino)
        fallo = sin_aclarar(fila)
        fallo.claro = (f"Lo he mirado y aún no se ve hecho. {s.nombre} no me confirmó nada, así que todavía podría llegar. Vuelve a mirarlo dentro de unos minutos o, si ya "
                       "no lo esperas, pulsa «No se hizo».")
        raise fallo
    if queda.ocupa:
        raise sin_aclarar(fila)
    return "Lo he mirado: ese cambio " + ("no dejó nada que se vea; está como antes." if queda.estado in op.SIN_EFECTO else "sí se hizo.")


def sin_aclarar(fila: almacen.Fila) -> Fallo:
    s = sitios.de(fila.op.destino)
    fallo = Fallo(f"En {s.este} hay un cambio de LIV que no se sabe si se hizo: {historial.nombre(fila)}. Hasta aclararlo no cambio nada más ahí. Pregúntale a la "
                  f"persona cómo ve {s.el} y, con lo que diga, usa `cambios_en_planos` con `resuelve`. No he tocado nada.", "PLANO_SIN_ACLARAR", 409)
    fallo.claro = f"Hay un cambio anterior en {s.en_este} que no sé si se hizo. Mira {s.el} y dime si está hecho."
    return fallo


def sin_saber(o: op.Operacion, cola: str = "") -> Fallo:
    """Lo que se dice cuando no se sabe como quedo: que no se sabe, y que no se repita."""
    s = sitios.de(o.destino)
    return Fallo("NO SÉ si el cambio se ha hecho. " + (o.veredicto.dice if o.veredicto else "") + f" No lo repitas. Díselo a la persona con esas palabras y que mire {s.el}; "
                 f"con lo que diga, usa `cambios_en_planos` con `resuelve`. Mientras, en {s.ese} no se cambia nada más." + cola, "PLANO_SIN_SABER", 504)


def guarda_vista(fila: almacen.Fila, que: str, puede_seguir: bool = False, datos: dict | None = None) -> op.Operacion:
    """Anotar una lectura nueva de un cambio que quedo sin saberse."""
    queda = op.observa(fila.op, que, puede_seguir, datos)
    almacen.cambia(fila.guardada, *(() if fila.op == fila.guardada else (fila.op,)), queda)
    return queda


def busca(cual: str) -> almacen.Fila:
    fila = next((f for f in almacen.lista(400, solo_abiertas=True) if f.op.id == cual), None)
    if fila is None or fila.op.estado not in ("incierta", "esperando"):
        raise Fallo("Ese cambio ya estaba aclarado.", "PLANO_NADA_QUE_ACLARAR", 404)
    return fila


def cierra(fila: almacen.Fila, que: str) -> str:
    """El clic de la persona: como quedo, o «ya no hace falta» para lo que no llego a salir.

    Lo que dice queda apuntado siempre. Soltar el dibujo es otra cosa: solo si AutoCAD ya no puede seguir con aquello."""
    if fila.op.estado == "esperando":
        pasos, dice = [op.cancela(fila.op)], "No se hizo y ya no hace falta."
    else:
        pasos, dice = [op.resuelve(fila.op, que)], op.DECLARA[que]
        if _se_suelta(fila.op):
            pasos.append(op.suelta(pasos[0]))
        else:
            s = sitios.de(fila.op.destino)
            dice += f" Queda apuntado. {s.nombre} aún no ha vuelto a contestar y puede seguir con ello: hasta que conteste no escribo en {s.ese}."
    almacen.cambia(fila.guardada, *(() if fila.op == fila.guardada else (fila.op,)), *pasos)
    return dice


def revisa(cual: str) -> str:
    """El clic «Ya los he mirado», cuando no consta que cambio era. Aqui no hay a quien preguntarle luego: AutoCAD tiene que
    haber acabado ya."""
    rota = None if cual == historial.REVISAR else next((r for r in almacen.ilegibles() if r["id"] == cual), None)
    if rota is None and (cual != historial.REVISAR or almacen.por_revisar() is None):
        raise Fallo("Eso ya estaba aclarado.", "PLANO_NADA_QUE_ACLARAR", 404)
    sigue = next((s for s in sitios.SITIOS.values() if s.exe and (sitios.de(rota["destino"]) == s if rota else True)
                  and not _QUIEN[s.id].ha_acabado(sitios.partes(rota["destino"])[0] if rota else "")), None)
    if sigue:
        raise Fallo(f"{sigue.nombre} está abierto y no me contesta: puede seguir con un cambio de antes. Espera a que responda, o guarda y ciérralo, y vuelve a pulsar.", "PLANO_SIGUE", 409)
    if rota:
        almacen.cierra_ilegible(cual)
        return f"Apuntado. Ya puedo volver a cambiar {sitios.de(rota['destino']).en_ese}."
    almacen.revisado()
    return "Apuntado. Ya puedo volver a hacer cambios."


def _la_dudosa(args: dict) -> almacen.Fila:
    busca = str(args.get("dibujo") or "").strip().lower()
    dudosas = [f for f in almacen.lista(400, solo_abiertas=True) if f.op.estado == "incierta" and busca in str(f.tarjeta.get("dibujo") or "").lower()]
    if not dudosas:
        raise Fallo("No hay ningún cambio sin aclarar" + (" en ese dibujo." if busca else "."), "PLANO_NADA_QUE_ACLARAR", 404)
    return dudosas[0]


def propone(args: dict) -> Propuesta:
    """La tarjeta para apuntar lo que dice la persona de un cambio que LIV no sabe como acabo."""
    if args.get("resuelve") not in op.DECLARA:
        raise Fallo("`resuelve` es: se_hizo, no_se_hizo o arreglado.", "OPERACION_DECLARA", 400)
    fila, dice = _la_dudosa(args), op.DECLARA[args["resuelve"]]
    dibujo, s = fila.tarjeta.get("dibujo") or "sin nombre", sitios.de(fila.op.destino)
    if args["resuelve"] == "no_se_hizo" and s.remoto and op.puede_seguir(fila.op):
        dice += " " + historial.aun_puede(s)
    return Propuesta.de(f"{s.cosa.capitalize()}: {dibujo}\nCambio: {historial.nombre(fila)}\n{dice}\nNo se toca {s.el}: solo queda apuntado.", id=fila.op.id, dice=dice, dibujo_dicho=dibujo,
                        cambio=historial.nombre(fila), sitio=s.id)


def claro(propuesta: Propuesta | None) -> dict:
    d = propuesta.datos if propuesta else {}
    s = sitios.SITIOS[d.get("sitio") or "autocad"]
    return {"que": "Apuntar cómo quedó un cambio que no estaba claro", "donde": f"{s.nombre} · " + d["dibujo_dicho"], "puntos": [d["cambio"][:1].upper() + d["cambio"][1:], d["dice"]],
            "vuelta": f"No toca {s.el}. Después puedo volver a cambiar {s.en_ese}.", "si": "Sí, es así"} if d else {}


def _resuelve(args: dict, propuesta: Propuesta | None) -> str:
    if propuesta is None:
        raise Fallo("Eso lo confirma la persona con su clic.", "AUTOCAD_PERMISO", 403)
    dice = cierra(busca(propuesta.datos["id"]), args["resuelve"])
    if not propuesta.datos["dice"].startswith(dice):
        return "Apuntado: " + dice
    s = sitios.SITIOS[propuesta.datos.get("sitio") or "autocad"]
    return "Apuntado: " + dice + f" Ya se puede volver a cambiar {s.ese}. Si hay que repetir algo, mira antes {s.el} y pide permiso otra vez."


def cambios(args: dict, propuesta: Propuesta | None = None) -> str:
    """La herramienta `cambios_en_planos`: contar lo hecho o, con el clic de la persona, apuntar como quedo lo dudoso."""
    return _resuelve(args, propuesta) if args.get("resuelve") else historial.cuenta(args)


def reclama(dibujo: dict, apunta) -> Apunte:
    """Coger el dibujo para un cambio. Si ya lo tiene otro, o no se sabe, no se hace."""
    try:
        return o_no_se_hace(apunta)
    except almacen.Ocupado:
        fila = pendiente(dibujo)
        en_marcha = fila and fila.op.estado in ("reclamada", "enviando", "verificando")       # los de otra vez que LIV estuvo abierta ya no se leen asi
        raise (sin_aclarar(fila) if fila and not en_marcha else Fallo(f"Hay otro cambio en marcha en {sitios.de(dibujo).este}. No he tocado nada.", "PLANO_OCUPADO", 409)) from None


def o_no_se_hace(anota):
    """Lo que no se puede anotar no se hace."""
    try:
        return anota()
    except almacen.Repetida:
        raise
    except Fallo as fallo:
        if fallo.code in ("ALMACEN_NUEVO", "ALMACEN_OCUPADO", "HISTORIAL_POR_REVISAR"):
            raise
        if fallo.code == "ALMACEN_OTRO":
            raise Fallo("Otro cambio se me ha adelantado. No he tocado nada: vuelve a pedirlo.", "PLANO_OCUPADO", 409) from fallo
        raise Fallo("No he tocado nada: antes de cambiar algo lo anoto en el historial, y el disco no me deja escribir. Mira si queda sitio "
                    "y vuelve a pedirlo.", "PLANO_SIN_ANOTAR", 507) from fallo
