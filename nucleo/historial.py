"""Que ha hecho LIV en los planos de la persona: se anota antes y despues, y se cuenta en palabras.

Dos reglas. Si no se puede anotar que se va a hacer, no se hace. Y de lo que no se sabe se dice que no se sabe: cuando
AutoCAD no contesta, el cambio puede estar hecho.

Por aqui pasa todo lo que LIV escribe en AutoCAD: los cambios de `plano_autocad` y las ordenes de una en una de
`usar_programa`. Mientras uno siga sin saberse, en ese dibujo no se escribe nada mas, ni con el raton. Que la persona diga
como quedo aclara el cambio, pero el dibujo no se suelta hasta que consta que AutoCAD ya no sigue con el.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
from datetime import datetime

from . import almacen, copia_plano, evidencia_cad as ev, hilo, operaciones as op, procesos, programas
from .errores import Fallo
from .propuesta import Propuesta

CUANTAS = 8
SUELTA = "orden_suelta"
REVISAR = "revisar"                               # la tarjeta de la marca: no es de un cambio, es de que falta historial
PORQUE = {"PLANO_SIN_COPIA": "no pude hacer la copia de antes", "PLANO_SIN_ANOTAR": "no pude anotarlo", "GUION_NO_EMPEZO": "AutoCAD no aceptó el guion de LIV",
          "AUTOCAD_OTRO": "tenías delante otro dibujo", "PLANO_CAMBIO": "el dibujo había cambiado desde que lo aprobaste",
          "PLANO_BLOQUEADA": "había capas bloqueadas", "PROGRAMA_CERRADO": "AutoCAD no contestaba", "PLANO_A_MEDIAS": "no pude leer el dibujo entero",
          "DOCUMENT_CHANGED": "cambiaste de dibujo en ese momento", "HOST_BUSY": "AutoCAD estaba ocupado"}


def destino(dibujo: dict) -> str:
    return f"autocad:{dibujo.get('pid') or ''}:{dibujo.get('id') or ''}"


class Apunte:
    """Un cambio que se esta haciendo. Quien lo hace avisa aqui de cada paso."""

    def __init__(self, dibujo: dict, accion: str, pasos: list, ordenes: list, tarjeta: dict, parametros: dict | None = None):
        """El clic ya esta dado. Se anota y se gasta en el mismo momento."""
        cuenta = collections.Counter()
        for o in ordenes:
            cuenta[o["cmd"]] += len(o["params"]["handles"])
        propuesta = op.crea(destino(dibujo), accion, parametros=parametros or {"pasos": pasos}, alcance={
            "objetos": len({h for o in ordenes for h in o["params"]["handles"]}), "ordenes": dict(cuenta),
            "huella": hashlib.sha256(json.dumps(ordenes, sort_keys=True).encode("utf-8")).hexdigest()})
        ensenada = op.ensena(propuesta)
        lista = op.decide(ensenada, True, ensenada.huella)
        self.op, self.anotado = op.reclama(lista), True
        # De que turno y de que chat es: si se corta, con esto se sabe que llego a hacer.
        almacen.nueva([propuesta, ensenada, lista, self.op], {**tarjeta, **{k: v for k, v in (("chat", hilo.en()), ("turno", hilo.turno())) if v}})

    @classmethod
    def suelta(cls, dibujo: dict, herramienta: str, datos: dict, que: str, puntos: list) -> "Apunte":
        """Una orden de una en una. De sus datos se guarda la huella, no el contenido."""
        crudo = json.dumps(datos, ensure_ascii=False, sort_keys=True, default=str)
        return cls(dibujo, SUELTA, [], [], {"dibujo": dibujo.get("titulo") or "", "que": que, "puntos": puntos, "suelta": True},
                   {"herramienta": herramienta, "huella": hashlib.sha256(crudo.encode("utf-8")).hexdigest()})

    def envia(self, copia: str = "", prueba: dict | None = None, archivo: str = "") -> None:
        """Lo ultimo antes de llamar a AutoCAD. Si no se puede escribir, o ya no es suyo, no se llama."""
        sigue = op.envia(self.op)
        almacen.cambia(self.op, sigue, tarjeta={"copia": copia, "archivo": archivo} if copia or archivo else None, prueba=prueba)
        self.op = sigue

    def no_sale(self, exc: BaseException) -> None:
        """No se ha llegado a mandar nada."""
        self._cierra(op.responde(self.op, op.NO_ENVIADO, _codigo(exc)))

    def responde(self, exc: BaseException | None = None) -> str:
        """Lo que ha contestado AutoCAD, en una de las palabras de `operaciones`."""
        sabido = ev.sabido(exc)
        self._cierra(op.responde(self.op, sabido, _codigo(exc) if exc else ""))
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


CON_ERROR = "ERROR: "                             # contesto, pero con un error: no es lo mismo que callarse


def _codigo(exc: BaseException) -> str:
    if not isinstance(exc, Fallo):
        return type(exc).__name__[:60]
    dijo = ev.sabido(exc) == op.SIN_RESPUESTA and not ev.se_corto(exc)
    return ((CON_ERROR if dijo else "") + ev.codigo(exc))[:60]


def contesto_mal(intento: op.Intento) -> bool:
    return intento.sabido == op.SIN_RESPUESTA and intento.codigo.startswith(CON_ERROR)


# ───── En palabras ─────

def _cuando(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y a las %H:%M")
    except ValueError:
        return "sin fecha"


def como_quedo(o: op.Operacion) -> str:
    intento, dice = o.ultimo, o.veredicto.dice if o.veredicto else ""
    sabido = intento.sabido if intento else ""
    porque = PORQUE.get(intento.codigo, "") if intento else ""
    if o.estado in ("completada", "parcial"):
        return dice + _cuantos(intento)
    if o.estado == "fallida":
        if sabido == op.REVERTIDO:
            return "Falló a la mitad y AutoCAD lo deshizo entero."
        if sabido == op.SIN_RESPUESTA:
            return "AutoCAD dio un error y no ha cambiado nada." if contesto_mal(intento) else dice
        return "No se hizo" + (f": {porque}." if porque else ". No llegó a empezar.")
    if o.estado == "incierta":
        return ("NO SÉ SI SE HIZO: " + ("LIV se cerró mientras AutoCAD trabajaba." if intento.codigo == "LIV_CERRADA"
                                        else "AutoCAD dio un error, y el dibujo ha cambiado." if contesto_mal(intento) else "AutoCAD no contestó.")
                + " Hay que mirar el dibujo.")
    if o.estado == "resuelta_por_ti":
        return op.DECLARA.get(o.declarado, "")
    if o.estado == "declarada":
        return op.DECLARA.get(o.declarado, "") + " Pero AutoCAD aún no ha vuelto a contestar: hasta entonces no escribo en ese dibujo."
    if o.estado in ("reclamada", "enviando", "verificando"):
        return "Está en marcha."
    if o.estado in ("esperando", "lista", "propuesta"):
        return "No se hizo: LIV se cerró antes de empezar."
    return {"cancelada": "No lo aprobaste."}.get(o.estado, dice)


def _cuantos(intento: op.Intento | None) -> str:
    """Cuantos objetos se han comprobado, y como: «todo correcto» seria decir mas de lo que se sabe."""
    datos = json.loads(intento.observado[-1].datos) if intento and intento.observado else {}
    return " " + datos["dice"][:1].upper() + datos["dice"][1:] if datos.get("dice") else ""


def nombre(fila: almacen.Fila) -> str:
    return f"«{fila.tarjeta.get('que') or 'un cambio'}», del {_cuando(fila.op.creada)}"


def dudoso(dibujo: dict) -> str:
    """El aviso para la tarjeta si lo ultimo que LIV hizo en un plano con ese nombre quedo sin saberse, y el dibujo se
    ha vuelto a abrir: ya no se puede comprobar. Escalar dos veces no es escalar una."""
    try:
        ultima = next((f for f in almacen.lista(60) if (f.tarjeta.get("dibujo") or "") == (dibujo.get("titulo") or "")), None)
    except Fallo:
        return ""
    if ultima is None or ultima.op.estado != "incierta":
        return ""
    return f"No sé si se hizo mi cambio anterior en este plano ({nombre(ultima)}). Míralo antes de aprobar: podrías hacerlo dos veces."


def pendiente(dibujo: dict) -> almacen.Fila | None:
    """El cambio que ocupa ese dibujo, si lo hay. Si no se sabe lo que hay, es un fallo: no saberlo no es estar libre."""
    suyo = destino(dibujo)
    fila = next(iter(almacen.abiertas(suyo)), None)
    almacen.sin_revisar()                         # despues de leer: si la base estaba rota, la marca es de ahora mismo
    if rota := next(iter(almacen.ilegibles(suyo)), None):
        fallo = Fallo(f"En este dibujo hay un cambio de LIV que no puedo leer en el historial ({_rota(rota)}): no sé qué era ni si se hizo. No cambio nada en él hasta que la "
                      "persona lo mire y lo diga en la tarjeta que tiene en la ventana. No he tocado nada.", "PLANO_SIN_ACLARAR", 409)
        fallo.claro = "Hay un cambio anterior en este plano que no puedo leer en mi historial. Mira el plano y pulsa el botón de la tarjeta."
        raise fallo
    if fila and fila.op.estado == "declarada":
        if not _suelta(fila):
            fallo = Fallo("La persona ya ha dicho cómo quedó el cambio anterior, pero AutoCAD no ha vuelto a contestar y puede seguir con él. No escribo en ese dibujo "
                          "hasta que conteste. No he tocado nada: prueba dentro de un momento.", "PLANO_SIGUE", 409)
            fallo.claro = "AutoCAD aún no ha vuelto a contestar y puede seguir con el cambio anterior. Espera un momento, o ciérralo si se ha quedado colgado."
            raise fallo
        return None
    return fila


def _rota(r: dict) -> str:
    return f"«{r['que'] or 'un cambio'}», del {_cuando(r['creada'])}"


def _ha_acabado(sitio: str) -> bool:
    """Si el AutoCAD de ese destino ya no puede seguir con nada de antes."""
    return programas.ha_acabado((sitio.split(":") + ["", ""])[1])


def _suelta(fila: almacen.Fila) -> bool:
    if not _ha_acabado(fila.op.destino):
        return False
    almacen.cambia(fila.guardada, op.suelta(fila.op))
    return True


def quieto() -> str:
    """Por que no se puede usar el raton ni el teclado en AutoCAD ahora mismo, o vacio. Por ahi tambien se cambia un plano."""
    try:
        filas, rotas = almacen.abiertas(), almacen.ilegibles()
        if almacen.por_revisar() is not None:
            return almacen.con_marca().claro
    except Fallo:
        return "No puedo leer el historial de cambios en tus planos: sin él no toco AutoCAD."
    for f in filas:
        if f.op.estado == "declarada" and _suelta(f):
            continue
        if procesos.vive("acad.exe", f.op.destino.split(":")[1]) is not False:
            return f"En AutoCAD hay un cambio mío en marcha o sin aclarar ({nombre(f)}). Hasta saber cómo quedó no toco AutoCAD, tampoco con el ratón."
    if any(procesos.vive("acad.exe", (r["destino"].split(":") + [""])[1]) is not False for r in rotas):
        return "En AutoCAD hay un cambio mío sin aclarar. Hasta que lo mires no toco AutoCAD, tampoco con el ratón."
    return ""


def libre(dibujo: dict) -> None:
    """Para una orden suelta: que en ese dibujo no haya un cambio de LIV sin aclarar."""
    if fila := pendiente(dibujo):
        raise sin_aclarar(fila)


def sin_aclarar(fila: almacen.Fila) -> Fallo:
    fallo = Fallo(f"En este dibujo hay un cambio de LIV que no se sabe si se hizo: {nombre(fila)}. Hasta aclararlo no cambio nada más en él. Pregúntale a la "
                  "persona cómo ve el plano y, con lo que diga, usa `cambios_en_planos` con `resuelve`. No he tocado nada.", "PLANO_SIN_ACLARAR", 409)
    fallo.claro = "Hay un cambio anterior en este plano que no sé si se hizo. Mira el plano y dime si está hecho."
    return fallo


def sin_saber(o: op.Operacion, cola: str = "") -> Fallo:
    """Lo que se dice cuando no se sabe como quedo: que no se sabe, y que no se repita."""
    return Fallo("NO SÉ si el cambio se ha hecho. " + (o.veredicto.dice if o.veredicto else "") + " No lo repitas. Díselo a la persona con esas palabras y que mire el plano; "
                 "con lo que diga, usa `cambios_en_planos` con `resuelve`. Mientras, en ese dibujo no se cambia nada más." + cola, "PLANO_SIN_SABER", 504)


def guarda_vista(fila: almacen.Fila, que: str, puede_seguir: bool = False, datos: dict | None = None) -> op.Operacion:
    """Anotar una lectura nueva de un cambio que quedo sin saberse."""
    queda = op.observa(fila.op, que, puede_seguir, datos)
    almacen.cambia(fila.guardada, *(() if fila.op == fila.guardada else (fila.op,)), queda)
    return queda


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
    dibujo = fila.tarjeta.get("dibujo") or "sin nombre"
    return Propuesta.de(f"Dibujo: {dibujo}\nCambio: {nombre(fila)}\n{dice}\nNo se toca el plano: solo queda apuntado.", id=fila.op.id, dice=dice, dibujo_dicho=dibujo,
                        cambio=nombre(fila))


def por_aclarar() -> list[dict]:
    """Lo que quedo a medias y espera a la persona, para que la ventana lo ensene: la tarjeta, o que no llego a salir."""
    out, filas, rotas = [], almacen.lista(60, solo_abiertas=True), almacen.ilegibles()
    if (falta := almacen.por_revisar()) is not None:
        out.append({"id": REVISAR, "estado": REVISAR, "que": "", "dibujo": "", "cuando": _cuando(falta.get("cuando") or ""), "copia": "", "donde": copia_plano.DONDE,
                    "porque": falta.get("porque") or "danado", "dice": "", "puntos": [f"«{p.get('dibujo') or 'sin nombre'}»: {p.get('que') or 'un cambio'}, del {_cuando(p.get('cuando') or '')}"
                                                                                    for p in falta.get("planos") or []]})
    out += [{"id": r["id"], "estado": "ilegible", "que": r["que"] or "Un cambio", "dibujo": r["dibujo"] or "sin nombre", "cuando": _cuando(r["creada"]), "puntos": [],
             "copia": "", "donde": copia_plano.DONDE, "dice": ""} for r in rotas]
    for f in filas:
        if f.op.estado not in ("incierta", "esperando"):
            continue
        out.append({"id": f.op.id, "estado": f.op.estado, "que": f.tarjeta.get("que") or "Un cambio", "dibujo": f.tarjeta.get("dibujo") or "sin nombre",
                    "cuando": _cuando(f.op.creada), "puntos": list(f.tarjeta.get("puntos") or []), "copia": f.tarjeta.get("copia") or "",
                    "donde": copia_plano.DONDE, "dice": como_quedo(f.op), "suelta": f.op.accion == SUELTA, "error": bool(f.op.ultimo and contesto_mal(f.op.ultimo))})
    return out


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
        if not op.puede_seguir(fila.op) or _ha_acabado(fila.op.destino):
            pasos.append(op.suelta(pasos[0]))
        else:
            dice += " Queda apuntado. AutoCAD aún no ha vuelto a contestar y puede seguir con ello: hasta que conteste no escribo en ese dibujo."
    almacen.cambia(fila.guardada, *(() if fila.op == fila.guardada else (fila.op,)), *pasos)
    return dice


def revisa(cual: str) -> str:
    """El clic «Ya los he mirado», cuando no consta que cambio era. Aqui no hay a quien preguntarle luego: AutoCAD tiene que
    haber acabado ya."""
    rota = None if cual == REVISAR else next((r for r in almacen.ilegibles() if r["id"] == cual), None)
    if rota is None and (cual != REVISAR or almacen.por_revisar() is None):
        raise Fallo("Eso ya estaba aclarado.", "PLANO_NADA_QUE_ACLARAR", 404)
    if not (_ha_acabado(rota["destino"]) if rota else programas.ha_acabado()):
        raise Fallo("AutoCAD está abierto y no me contesta: puede seguir con un cambio de antes. Espera a que responda, o guarda y ciérralo, y vuelve a pulsar.", "PLANO_SIGUE", 409)
    if rota:
        almacen.cierra_ilegible(cual)
        return "Apuntado. Ya puedo volver a cambiar ese plano."
    almacen.revisado()
    return "Apuntado. Ya puedo volver a cambiar tus planos."


def del_turno(turno: str) -> list[str]:
    """Lo que un turno llego a hacer en AutoCAD, segun consta en el disco: vale aunque LIV se haya cerrado."""
    return [f"{f.tarjeta.get('que') or 'Un cambio'}, en «{f.tarjeta.get('dibujo') or 'sin nombre'}»: {como_quedo(f.op)}"
            for f in reversed(almacen.lista(60)) if turno and f.tarjeta.get("turno") == turno][:12]


def claro(propuesta: Propuesta | None) -> dict:
    d = propuesta.datos if propuesta else {}
    return {"que": "Apuntar cómo quedó un cambio que no estaba claro", "donde": "AutoCAD · " + d["dibujo_dicho"], "puntos": [d["cambio"][:1].upper() + d["cambio"][1:], d["dice"]],
            "vuelta": "No toca el plano. Después puedo volver a cambiarlo.", "si": "Sí, es así"} if d else {}


def _resuelve(args: dict, propuesta: Propuesta | None) -> str:
    if propuesta is None:
        raise Fallo("Eso lo confirma la persona con su clic.", "AUTOCAD_PERMISO", 403)
    dice = cierra(busca(propuesta.datos["id"]), args["resuelve"])
    if dice != propuesta.datos["dice"]:
        return "Apuntado: " + dice
    return "Apuntado: " + dice + " Ya se puede volver a cambiar ese dibujo. Si hay que repetir algo, mira antes el plano y pide permiso otra vez."


def cuenta(args: dict, propuesta: Propuesta | None = None) -> str:
    """Lo que se contesta a «¿que le hiciste al plano?»."""
    if args.get("resuelve"):
        return _resuelve(args, propuesta)
    try:
        cuantas = min(40, max(1, int(args.get("cuantos") or CUANTAS)))
    except (TypeError, ValueError):
        cuantas = CUANTAS
    busca = str(args.get("dibujo") or "").strip().lower()
    filas = [f for f in almacen.lista(400 if busca else cuantas) if busca in str(f.tarjeta.get("dibujo") or "").lower()][:cuantas]
    lineas = []
    for f in filas:
        lineas.append(f"\n{_cuando(f.op.creada)} · «{f.tarjeta.get('dibujo') or 'sin nombre'}» · {f.tarjeta.get('que') or f.op.accion}")
        lineas += ["- " + str(p) for p in f.tarjeta.get("puntos") or []]
        if f.tarjeta.get("para"):
            lineas.append("- Para: " + str(f.tarjeta["para"]))
        lineas.append("- Lo aprobó la persona. " + como_quedo(f.op))
        if f.tarjeta.get("copia"):
            lineas.append(f"- El plano de antes está en {copia_plano.DONDE}: «{f.tarjeta['copia']}»")
    if any(f.tarjeta.get("copia") for f in filas):
        lineas.append("\nLa persona tiene esta lista, con un botón para abrir cada copia, en «Trabajar», a la derecha: «Planos que he cambiado».")
    if not filas:
        lineas.append("No tengo apuntado ningún cambio" + (f" en un dibujo que se llame «{busca}»" if busca else "") + ". El historial empieza en la versión 0.61.0.")
    if almacen.por_revisar() is not None:
        lineas.append("\nOJO: " + str(almacen.con_marca()))
    if rotas := almacen.ilegibles():
        lineas.append("\nHay cambios que no puedo leer en el historial y que la persona tiene que aclarar en su tarjeta: " + "; ".join(_rota(r) for r in rotas[:6]) + ".")
    if almacen.apartadas():
        lineas.append("\nHubo un historial anterior que apareció dañado. No está en esta lista, pero el archivo sigue guardado aparte.")
    return "Cambios en AutoCAD, el más nuevo primero:\n" + "\n".join(lineas).strip() + _sueltas()


# ───── La lista de la ventana, por plano ─────

def _dia(iso: str) -> str:
    try:
        cuando = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return "sin fecha"
    dias = (datetime.now().astimezone().date() - cuando.date()).days
    return {0: "Hoy", 1: "Ayer"}.get(dias, cuando.strftime("%d/%m/%Y")) + cuando.strftime(", %H:%M")


def _color(o: op.Operacion) -> str:
    if o.estado == "completada" or (o.estado == "resuelta_por_ti" and o.declarado != "no_se_hizo"):
        return "bien"
    return "ojo" if o.estado == "parcial" or o.ocupa else "no"


def _obras(planos: list[dict]) -> None:
    """De que obra es cada plano: su carpeta «ID-…»; si no la hay, la que lo distingue de otro con el mismo nombre."""
    partes = {p["clave"]: [x for x in re.split(r"[\\/]", p["carpeta"]) if x] for p in planos}
    for p in planos:
        suyas = partes[p["clave"]][::-1]
        otras = [partes[q["clave"]] for q in planos if q is not p and q["nombre"].lower() == p["nombre"].lower() and q["carpeta"]]
        p["obra"] = next((x for x in suyas if re.match(r"ID-", x, re.I)), "") or next((x for x in suyas if otras and all(x not in o for o in otras)), "") \
            or (suyas[0] if suyas else "Carpeta sin apuntar")


def por_plano() -> list[dict]:
    """Los planos que LIV ha cambiado, el ultimo primero, cada uno con sus cambios.

    Se separan por su archivo: hay un «Planta.dwg» en cada obra. De los cambios antiguos solo consta el nombre: van con su
    plano si no hay mas que uno con ese nombre, y si no, aparte."""
    filas, quedan = almacen.lista(400), copia_plano.nombres()
    titulo = lambda f: str(f.tarjeta.get("dibujo") or "sin nombre")
    sitios = collections.defaultdict(set)
    for f in filas:
        if f.tarjeta.get("archivo"):
            sitios[titulo(f).lower()].add(str(f.tarjeta["archivo"]).lower())
    grupos: dict[str, list] = {}
    for f in filas:
        suyo, mismos = str(f.tarjeta.get("archivo") or "").lower(), sitios[titulo(f).lower()]
        grupos.setdefault(suyo or (next(iter(mismos)) if len(mismos) == 1 else titulo(f).lower()), []).append(f)
    out = []
    for clave, suyas in grupos.items():
        archivo = next((str(f.tarjeta["archivo"]) for f in suyas if f.tarjeta.get("archivo")), "")
        cambios = []
        for i, f in enumerate(suyas):
            copia = str(f.tarjeta.get("copia") or "")
            cambios.append({"id": f.op.id, "que": f.tarjeta.get("que") or "Un cambio", "cuando": _dia(f.op.creada), "puntos": [str(p) for p in f.tarjeta.get("puntos") or []],
                            "dice": como_quedo(f.op), "color": _color(f.op), "copia": ("si" if copia in quedan else "ya_no") if copia else "",
                            "misma": bool(copia) and any(g.tarjeta.get("copia") == copia for g in suyas[i + 1:]),
                            "sin_carpeta": bool(archivo) and not f.tarjeta.get("archivo")})
        out.append({"clave": hashlib.sha256(clave.encode("utf-8")).hexdigest()[:12], "nombre": titulo(suyas[0]), "carpeta": re.sub(r"[\\/][^\\/]*$", "", archivo),
                    "hechos": sum(c["color"] == "bien" or f.op.estado == "parcial" for c, f in zip(cambios, suyas)),
                    "duda": any(f.op.estado == "incierta" for f in suyas), "ultimo": cambios[0]["cuando"], "cambios": cambios})
    _obras(out)
    return out


def breve(cuantos: int = 5) -> dict:
    """Para el lado de «Trabajar». Si el historial no se puede leer, el resto del panel sale igual."""
    try:
        todos = por_plano()
    except Fallo:
        return {"filas": [], "total": 0}
    return {"filas": [{k: p[k] for k in ("clave", "nombre", "carpeta", "obra", "hechos", "duda", "ultimo")} for p in todos[:cuantos]], "total": len(todos)}


def abre_copia(cual) -> str:
    """El plano de antes de un cambio. Se dice por su numero, nunca por una ruta."""
    fila = next((f for f in almacen.lista(400) if f.op.id == cual), None)
    if fila is None or not fila.tarjeta.get("copia"):
        raise Fallo("De ese cambio no hay copia.", "COPIA_NADA", 404)
    return copia_plano.abre(str(fila.tarjeta["copia"]))


def _sueltas() -> str:
    """Las ordenes de una en una de antes de la 0.72.0, y las que no escriben en el dibujo, no estan en la base: se dicen aparte."""
    primera = next((datetime.fromisoformat(f.op.creada.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M:%S")
                    for f in reversed(almacen.lista(400)) if f.op.accion == SUELTA), "9")
    suyas = [a for a in programas.actos(200, "autocad") if a.get("permiso") and (a.get("accion") in programas.NO_ESCRIBEN or str(a.get("cuando") or "") < primera)][:6]
    if not suyas:
        return ""
    return ("\n\nAdemás, órdenes sueltas en AutoCAD (de estas solo consta la orden y si salió bien, no el dibujo):\n"
            + "\n".join(f"- {str(a.get('cuando') or '')[:16]} · {a.get('accion')} · {'bien' if a.get('bien') else 'falló'}" for a in suyas))


def ve(args: dict) -> str:
    if args.get("resuelve"):
        return "AutoCAD · apuntar cómo quedó un cambio"
    return "AutoCAD · lo que he cambiado en tus planos"
