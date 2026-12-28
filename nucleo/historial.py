"""Que ha hecho LIV en los planos de la persona: se anota antes y despues, y se cuenta en palabras.

Dos reglas. Si no se puede anotar que se va a hacer, no se hace. Y de lo que no se sabe se dice que no se sabe: cuando
AutoCAD no contesta, el cambio puede estar hecho.

Por ahora solo pasan por aqui los cambios de `plano_autocad`. No se comprueba releyendo el plano: «hecho» es lo que ha
contestado AutoCAD, y asi se dice.
"""
from __future__ import annotations

import collections
import hashlib
import json
from datetime import datetime

from . import almacen, evidencia_cad as ev, operaciones as op, programas
from .errores import Fallo

CUANTAS = 8
PORQUE = {"AUTOCAD_OTRO": "tenías delante otro dibujo", "PLANO_CAMBIO": "el dibujo había cambiado desde que lo aprobaste",
          "PLANO_BLOQUEADA": "había capas bloqueadas", "PROGRAMA_CERRADO": "AutoCAD no contestaba", "PLANO_A_MEDIAS": "no pude leer el dibujo entero",
          "DOCUMENT_CHANGED": "cambiaste de dibujo en ese momento", "HOST_BUSY": "AutoCAD estaba ocupado"}


def destino(dibujo: dict) -> str:
    return f"autocad:{dibujo.get('pid') or ''}:{dibujo.get('id') or ''}"


class Apunte:
    """Un cambio que se esta haciendo. Quien lo hace avisa aqui de cada paso."""

    def __init__(self, dibujo: dict, accion: str, pasos: list, ordenes: list, tarjeta: dict):
        """El clic ya esta dado. Se anota y se gasta en el mismo momento."""
        cuenta = collections.Counter()
        for o in ordenes:
            cuenta[o["cmd"]] += len(o["params"]["handles"])
        propuesta = op.crea(destino(dibujo), accion, parametros={"pasos": pasos}, alcance={
            "objetos": len({h for o in ordenes for h in o["params"]["handles"]}), "ordenes": dict(cuenta),
            "huella": hashlib.sha256(json.dumps(ordenes, sort_keys=True).encode("utf-8")).hexdigest()})
        ensenada = op.ensena(propuesta)
        lista = op.decide(ensenada, True, ensenada.huella)
        self.op = op.reclama(lista)
        almacen.nueva([propuesta, ensenada, lista, self.op], tarjeta)

    def _da(self, *pasos: op.Operacion) -> None:
        almacen.cambia(self.op, *pasos)
        self.op = pasos[-1]

    def envia(self) -> None:
        """Lo ultimo antes de llamar a AutoCAD. Si no se puede escribir, no se llama."""
        self._da(op.envia(self.op))

    def no_sale(self, exc: BaseException) -> None:
        """No se ha llegado a mandar nada."""
        self._cierra(op.responde(self.op, op.NO_ENVIADO, _codigo(exc)))

    def responde(self, exc: BaseException | None = None) -> tuple[str, bool]:
        """Lo que ha contestado AutoCAD. Da lo que consta, y si se ha podido anotar."""
        sabido = ev.sabido(exc)
        dicho = op.responde(self.op, sabido, _codigo(exc) if exc else "")
        pasos = [dicho]
        if sabido in (op.RESPONDIDO, op.REVERTIDO):       # no se ha releido el plano: queda como lo que dice el programa
            pasos.append(op.observa(dicho, op.ILEGIBLE, datos={"por": "sin releer"}))
        return sabido, self._cierra(*pasos)

    def _cierra(self, *pasos: op.Operacion) -> bool:
        """Lo de AutoCAD ya ha pasado: que no se pueda anotar no lo cambia. Al volver a abrir LIV sale como que no se sabe."""
        try:
            self._da(*pasos)
            return True
        except Fallo:
            return False


def _codigo(exc: BaseException) -> str:
    return (ev.codigo(exc) if isinstance(exc, Fallo) else type(exc).__name__)[:60]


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
    if o.estado == "completada":
        return "Hecho, según AutoCAD. No lo he comprobado releyendo el plano." if o.veredicto.como == "segun_el_programa" else dice
    if o.estado == "fallida":
        if sabido == op.REVERTIDO:
            return "Falló a la mitad y AutoCAD lo deshizo entero."
        if sabido == op.SIN_RESPUESTA:
            return dice
        return "No se hizo" + (f": {porque}." if porque else ". No llegó a empezar.")
    if o.estado == "incierta":
        return ("NO SÉ SI SE HIZO: " + ("LIV se cerró mientras AutoCAD trabajaba." if intento.codigo == "LIV_CERRADA" else "AutoCAD no contestó.")
                + " Hay que mirar el dibujo.")
    if o.estado == "resuelta_por_ti":
        return op.DECLARA.get(o.declarado, "")
    if o.estado in ("reclamada", "enviando", "verificando"):
        return "Está en marcha."
    if o.estado in ("esperando", "lista", "propuesta"):
        return "No se hizo: LIV se cerró antes de empezar."
    return {"cancelada": "No lo aprobaste."}.get(o.estado, dice)


def dudoso(dibujo: dict) -> str:
    """El aviso para la tarjeta si lo ultimo que LIV hizo en ese dibujo quedo sin saberse. Escalar dos veces no es escalar una."""
    try:
        ultima = almacen.lista(1, destino(dibujo))
    except Fallo:
        return ""
    if not ultima or ultima[0].op.estado != "incierta":
        return ""
    return (f"No sé si se hizo mi cambio anterior en este dibujo («{ultima[0].tarjeta.get('que') or 'sin nombre'}», {_cuando(ultima[0].op.creada)}). "
            "Míralo antes de aprobar: podrías hacerlo dos veces.")


def cuenta(args: dict) -> str:
    """Lo que se contesta a «¿que le hiciste al plano?»."""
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
    if not filas:
        lineas.append("No tengo apuntado ningún cambio" + (f" en un dibujo que se llame «{busca}»" if busca else "") + ". El historial empieza en la versión 0.61.0.")
    if almacen.apartadas():
        lineas.append("\nHubo un historial anterior que apareció dañado. No está en esta lista, pero el archivo sigue guardado aparte.")
    return "Cambios de `plano_autocad`, el más nuevo primero:\n" + "\n".join(lineas).strip() + _sueltas()


def _sueltas() -> str:
    """Las ordenes de una en una (`usar_programa`) aun no pasan por la base: se dicen aparte, para no callarlas."""
    suyas = [a for a in programas.actos(200, "autocad") if a.get("permiso")][:6]
    if not suyas:
        return ""
    return ("\n\nAdemás, órdenes sueltas en AutoCAD (de estas solo consta la orden y si salió bien, no el dibujo):\n"
            + "\n".join(f"- {str(a.get('cuando') or '')[:16]} · {a.get('accion')} · {'bien' if a.get('bien') else 'falló'}" for a in suyas))


def ve(args: dict) -> str:
    return "AutoCAD · lo que he cambiado en tus planos"
