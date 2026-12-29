"""Cada correo que sale: apuntado antes, entregado UNA vez y, si se corta, buscado despues.

Un correo entregado no se puede deshacer, y entregarlo dos veces son dos correos. Por eso va por el mismo camino que los
cambios en un plano o en Monday (`camino`): primero queda escrito que se va a mandar, luego se manda, y luego se anota lo que
consta. Lo que se sabe en cada caso:

- el servidor dijo que si: salio. Que lo lea quien lo recibe es otra cosa, y no se dice.
- el servidor dijo que no, o se corto antes de entregarle el correo: consta que no salio.
- se corto con el correo ya en camino: NO SE SABE. Se busca su seña en el buzon, que es distinta en cada correo. Encontrarla
  prueba que salio. No encontrarla no prueba nada: en muchas cuentas la copia de «Enviados» la deja LIV despues.

Mientras no se sepa, a esas personas y con ese asunto no sale otro. Los demas correos siguen igual.

En el historial no queda ni el texto, ni a quien iba, ni que llevaba: el asunto, a cuantos, y huellas. Si lleva documentos, es una
entrega: cuales, a quien y de que proyecto se apunta aparte (`entregado`), tambien antes de que salga.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid

from . import almacen, control_cad, correo, despacho, entregado, historial, operaciones as op
from .camino import lleva
from .errores import Fallo
from .propuesta import Propuesta

ACCION = "correo_envia"
ESPERAS = (1.0, 4.0)             # segundos: la copia de «Enviados» que deja el servidor puede tardar un poco
PRUEBA = {"enviados": "está en «Enviados»", "entrada": "te ha llegado a ti también", "respuesta": "ya lo han contestado",
          "devuelto": "pero ha vuelto un aviso de que no se pudo entregar: míralo en tu bandeja"}
REPASA = 6                       # los que se buscan en cada ronda del correo


def _huella(*que) -> str:
    return hashlib.sha256(json.dumps(que, ensure_ascii=False).encode("utf-8")).hexdigest()


def _sitio(listo: dict) -> dict:
    """Lo que ocupa un correo: esas personas con ese asunto. Que cambie una coma del texto no lo hace otro."""
    quienes = sorted({d.addr_spec.lower() for d in listo["para"] + listo["cc"]})
    asunto = re.sub(r"(?i)^(\s*re\s*:)+", "", listo["asunto"]).strip().lower()
    return {"programa": "correo", "id": _huella(listo["cuenta"]["direccion"].lower(), quienes, asunto)[:24], "titulo": listo["asunto"]}


def _parametros(listo: dict, clase: str, mensaje=None) -> dict:
    """Que correo es: lo que dice, lo que cita debajo y lo que lleva. El mismo texto con otro plano no es el mismo correo."""
    mas = []
    if listo.get("cita"):
        mas.append(listo["cita"])
    if not clase and mensaje is not None and (listo["adjuntos"] or listo.get("bandeja")):
        mas.append(sorted(hashlib.sha256(p.get_payload(decode=True) or b"").hexdigest() for p in mensaje.iter_attachments()))
    return {"herramienta": ACCION, "huella": _huella(listo["texto"], clase, *mas)}


def _cuantos(n: int) -> str:
    return "una persona" if n == 1 else f"{n} personas"


def _tarjeta(listo: dict, mensaje, clase: str, mano: bool, entrega: str = "", envio: str = "") -> dict:
    lleva_ = len(listo["adjuntos"]) + len(listo.get("bandeja") or ())
    return {"dibujo": listo["asunto"], "que": ("Enviar una invitación a " if clase else "Enviar un correo a ") + _cuantos(len(listo["para"]) + len(listo["cc"])),
            "puntos": [f"Con {lleva_} adjunto{'s' if lleva_ > 1 else ''}"] if lleva_ else [], "suelta": True, "hilo": correo._hilo(mensaje, {})["hilo"], **({"mano": True} if mano else {}), **({"entrega": entrega} if entrega else {}), **({"envio": envio} if envio else {})}


# ───── Lo que lleva: una entrega ─────

def _gente(listo: dict) -> list[dict]:
    return [entregado.persona(d.display_name, d.addr_spec) for d in {x.addr_spec.lower(): x for x in (*listo["cc"], *listo["para"])}.values()]


def _lo_que_lleva(listo: dict, mensaje) -> tuple[list[dict], int | None, str, str]:
    """Los documentos que van dentro del correo de verdad (no lo que habia en el disco), su proyecto, como se sabe y la conversacion."""
    piezas = list(mensaje.iter_attachments())
    rutas = [str(r) for r in listo["adjuntos"]] + [str(a.get("ruta") or "") for a in listo.get("bandeja") or ()]
    rutas = rutas if len(rutas) == len(piezas) else [""] * len(piezas)
    hilo = correo._hilo(mensaje, {})["hilo"]
    obra, de = despacho.obra_de(hilo, listo["asunto"], [q["correo"] for q in _gente(listo)], rutas, listo.get("proyecto"))
    return [entregado.doc(p.get_filename() or "adjunto", p.get_payload(decode=True) or b"", r) for p, r in zip(piezas, rutas)], obra, de, hilo


def _entrega(listo: dict, mensaje, uid: str) -> None:
    docs, obra, de, hilo = _lo_que_lleva(listo, mensaje)
    if obra:                                      # lo que se solto en la ventana no dice de donde viene: se busca en su carpeta
        docs = [d if d["ruta"] else despacho.donde_esta(obra, d) for d in docs]
    entregado.nueva(docs, _gente(listo), uid, obra, de, hilo, listo["asunto"])


def _apuntada(trabajo) -> bool:
    """Lo de las entregas acompaña al correo: que no se pueda apuntar no lo para, pero se dice."""
    try:
        trabajo()
        return True
    except (Fallo, OSError):
        return False


# ───── Repetirlo ─────

def _salio(f: almacen.Fila) -> bool:
    """Si salio, pudo salir o esta saliendo."""
    return f.op.estado == "reclamada" or f.op.estado not in control_cad.NO_SALIERON and f.op.declarado != "no_se_hizo"


def _ultimo(filas: list, dibujo: dict, parametros: dict) -> almacen.Fila | None:
    """La ultima vez que se mando este mismo correo, si salio o pudo salir."""
    return next((f for f in filas if f.op.destino == control_cad.destino(dibujo) and f.op.contenido["parametros"] == parametros and _salio(f)), None)


def _repasa(dibujo: dict, parametros: dict, visto: str | None, envio: str, mano: bool):
    """Lo que se mira al reservar el envio, en la misma transaccion: que este clic no se haya gastado ya, y que no haya salido
    otro igual que la persona no sabia."""
    def repasa(filas: list) -> None:
        if envio and any(f.tarjeta.get("envio") == envio and _salio(f) for f in filas):
            raise _claro(almacen.Repetida("Ese envío ya se hizo: ese clic valía para uno. No lo he enviado otra vez.", "CORREO_YA_SALIO", 409), "Ese correo ya salió. No lo envío dos veces.")
        ultimo = None if visto is None else _ultimo(filas, dibujo, parametros)
        if ultimo is None or ultimo.op.id == visto:
            return
        if mano:
            raise _claro(almacen.Repetida("Este mismo correo ya salió.", "CORREO_REPETIDO", 409),
                         f"Este mismo correo ya lo enviaste el {historial._cuando(ultimo.op.creada)}. Si lo quieres mandar otra vez, pulsa «Enviar otra vez».")
        raise _claro(almacen.Repetida("Este mismo correo ya salió después de enseñarle la tarjeta a la persona. El clic no era para repetirlo: no lo he enviado otra vez.", "CORREO_YA_SALIO", 409),
                     "Este mismo correo ya salió hace un momento. No lo envío dos veces.")
    return repasa


def _si_habia(dibujo: dict, parametros: dict) -> None:
    """Si a esas personas y con ese asunto hay uno que no se sabe si salio, se busca ahora. Si sigue sin saberse, no sale otro."""
    era = []
    try:
        control_cad.aclara(dibujo, _mira, lambda f, queda: era.append(f) if queda.estado not in op.SIN_EFECTO and f.op.contenido["parametros"] == parametros else None)
    except Fallo as fallo:
        raise _en_correo(fallo) from fallo
    if era:
        raise _claro(Fallo("Ese correo ya había salido: se cortó la conexión al enviarlo, y al buscarlo ahora consta. No lo he repetido.", "CORREO_YA_SALIO", 409),
                     "Ese correo ya salió: lo acabo de comprobar. No lo he repetido.")


def propone(args: dict) -> Propuesta:
    """La tarjeta: el correo entero. Si es repetir uno que ya salio, lo dice arriba, y el clic es para repetir ESE."""
    listo, texto = correo.para_aprobar(args)
    mensaje = correo._monta(listo) if listo["adjuntos"] or listo["bandeja"] else None
    dibujo, parametros = _sitio(listo), _parametros(listo, "", mensaje)
    _si_habia(dibujo, parametros)
    antes = _ultimo(almacen.lista(1000, accion=ACCION), dibujo, parametros)
    ojo = f"OJO: este mismo correo ya lo mandé el {historial._cuando(antes.op.creada)}. {historial.como_quedo(antes.op)} Si lo apruebas, sale otra vez.\n\n" if antes else ""
    tienen = []
    if mensaje is not None:
        docs, obra, _de, _hilo = _lo_que_lleva(listo, mensaje)
        tienen = entregado.contra(docs, _gente(listo), obra or 0)
    ojo += "".join(("OJO: " if a["ojo"] else "") + f"{a['que']}. {a['dice']}\n" for a in tienen) + ("\n" if tienen else "")
    return Propuesta.de(ojo + texto, visto=antes.op.id if antes else "", envio=uuid.uuid4().hex)


def envia(args: dict, propuesta: Propuesta | None = None) -> str:
    """La herramienta `enviar_correo`, con el clic de la persona en la tarjeta que vio."""
    if propuesta is None:
        raise Fallo("Un correo no sale sin que la persona lo apruebe.", "CORREO_PERMISO", 403)
    return correo.envia(args.get("para", ""), args.get("asunto", ""), args.get("texto", ""), args.get("cc", ""), args.get("responde_a"), args.get("carpeta", ""),
                        args.get("adjuntos"), visto=propuesta.datos["visto"], envio=propuesta.datos["envio"])


# ───── Mandarlo ─────

def _sabe(exc):
    """Solo hay un fallo que no aclara si salio: el corte con el correo ya en camino. Uno que no se conoce tampoco lo aclara."""
    codigo = str(getattr(exc, "code", "") or type(exc).__name__)
    return op.RECHAZADO if isinstance(exc, Fallo) and codigo != "CORREO_DUDA" else op.SIN_RESPUESTA, codigo


def hace(listo: dict, mensaje, clase: str = "", mano: bool = False, visto: str | None = None, envio: str = "") -> str:
    """Por aqui sale todo correo (`correo._sale`). `visto`: el ultimo igual que se le dijo a la persona al pedirle permiso (None, no se
    mira). `envio`: la marca de lo que autorizo su clic; con la misma no salen dos."""
    dibujo, parametros = _sitio(listo), _parametros(listo, clase, mensaje)
    _si_habia(dibujo, parametros)
    # Una invitacion lleva su cita, no un documento.
    entrega = uuid.uuid4().hex if not clase and (listo["adjuntos"] or listo.get("bandeja")) else ""
    apuntada = [True]

    def prepara():
        if entrega:
            apuntada[0] = _apuntada(lambda: _entrega(listo, mensaje, entrega))
        return "", prueba, ""
    prueba = {"sena": str(mensaje["Message-ID"]), "cuenta": _huella(listo["cuenta"]["direccion"].lower())}
    try:
        hecho = lleva(dibujo, lambda _d: None, lambda: control_cad.Apunte(dibujo, ACCION, [], [], _tarjeta(listo, mensaje, clase, mano, entrega, envio), parametros, _repasa(dibujo, parametros, visto, envio, mano)), prepara,
                      lambda: correo.entrega(listo, mensaje), _sabe)
    except Fallo as fallo:
        if entrega:
            _apuntada(lambda: entregado.cierra(entrega, entregado.NO))
        raise _en_correo(fallo) from fallo
    sin_anotar = lambda: (("" if hecho.apunte.anotado else " OJO: esto no lo he podido anotar en el historial. Mira si queda sitio en el disco.")       # noqa: E731
                          + ("" if apuntada[0] else " OJO: no lo he podido apuntar entre lo entregado de su proyecto."))
    if hecho.sabido == op.RESPONDIDO:
        malos = list(hecho.salida)
        if entrega:
            _apuntada(lambda: entregado.cierra(entrega, entregado.SALIO, malos))
        hecho.apunte.observa(op.OTRA_COSA if malos else op.ILEGIBLE, datos={"no_admitio": len(malos)} if malos else None)
        return correo.enviado(listo, mensaje, malos) + sin_anotar()
    que, datos = _busca(prueba, ESPERAS)
    hecho.apunte.observa(que, que != op.COMO_EL_RESULTADO, datos)
    if que == op.COMO_EL_RESULTADO:
        if entrega:
            _apuntada(lambda: entregado.cierra(entrega, entregado.SALIO))
        return f"El correo salió: se cortó la conexión al enviarlo, pero lo he buscado y {PRUEBA[datos['prueba']]}. No lo repitas." + sin_anotar()
    raise _duda(listo["cuenta"], sin_anotar()) from hecho.fallo


def _busca(prueba: dict, esperas: tuple = (0.0,)) -> tuple[str, dict]:
    """Buscar en el buzon la seña de un correo. Solo vale en la cuenta desde la que se mando."""
    que = op.ILEGIBLE
    cuenta = correo.cuenta()
    if cuenta is None or _huella(cuenta["direccion"].lower()) != prueba["cuenta"]:
        return que, {}
    for espera in esperas:
        time.sleep(espera)
        try:
            donde = correo.consta(prueba["sena"])
        except Fallo:
            continue
        if donde:
            return op.COMO_EL_RESULTADO, {"prueba": donde}
        que = op.COMO_ANTES
    return que, {}


# ───── Lo que quedo sin saberse ─────

def _mira(fila: almacen.Fila, _dibujo: dict) -> op.Operacion:
    if fila.op.estado in ("reclamada", "enviando", "verificando"):      # los de otra vez que LIV estuvo abierta ya se leen como sin saberse
        raise Fallo("Ese correo se está enviando.", "PLANO_OCUPADO", 409)
    prueba = almacen.evidencia(fila.op.id)
    if not prueba or "sena" not in prueba:
        raise control_cad.sin_aclarar(fila)
    que, datos = _busca(prueba)
    # No encontrarlo no dice nada nuevo: no se apunta otra vez lo mismo en cada ronda.
    return control_cad.guarda_vista(fila, que, False, datos) if que == op.COMO_EL_RESULTADO else fila.op


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV»."""
    ya = next((f for f in almacen.lista(400, accion=ACCION) if f.op.id == cual and f.op.estado == "completada"), None)
    if ya:                                        # lo encontro ella sola en una ronda, con la tarjeta aun puesta
        return historial.como_quedo(ya.op)
    queda = _mira(control_cad.busca(cual), {})
    if queda.ocupa:
        raise _claro(Fallo("Lo he buscado y no consta que saliera, pero eso no prueba que no saliera.", "CORREO_SIN_ACLARAR", 409),
                     "Lo he buscado y no lo encuentro, ni nadie lo ha contestado aún. " + _como_saberlo(correo.cuenta()))
    return historial.como_quedo(queda)


def repasa() -> None:
    """Con cada ronda del correo: si aparece uno de los que no se sabia, o alguien lo contesta, se da por salido sin preguntar mas."""
    dudas = [f for f in almacen.lista(400, solo_abiertas=True, accion=ACCION) if f.op.estado == "incierta"]
    for f in dudas[:REPASA]:
        try:
            _mira(f, {})
        except Fallo:
            continue


def ronda(antes) -> None:
    """La ronda del correo: lo que ya se hacia con lo que entra, y las dudas."""
    try:
        antes()
    finally:
        repasa()


# ───── En palabras ─────

def _claro(fallo: Fallo, dice: str) -> Fallo:
    fallo.claro = dice
    return fallo


def _como_saberlo(cuenta: dict | None) -> str:
    if (cuenta or {}).get("copia", True):
        return "Que no esté en «Enviados» no prueba nada: en tu cuenta esa copia la dejo yo después de enviar. Lo seguro es preguntarle a quien lo recibe."
    return "Mira en «Enviados» dentro de unos minutos: si salió, tu servidor deja ahí la copia."


def _duda(cuenta: dict, cola: str = "") -> Fallo:
    como = _como_saberlo(cuenta)
    return _claro(Fallo("NO SÉ si el correo ha salido: se cortó la conexión cuando el servidor ya lo estaba recibiendo. Lo he buscado y no consta. No lo repitas ni prepares otro igual. "
                        f"Díselo a la persona con esas palabras. {como} Con lo que diga, usa `cambios_en_planos` con `resuelve`." + cola, "CORREO_DUDA", 502),
                  f"No sé si el correo ha salido: se cortó la conexión mientras lo enviaba. {como} No lo repito: tienes la tarjeta en «Trabajar».")


def _en_correo(fallo: Fallo) -> Fallo:
    """El control habla de planos y de tareas. Lo mismo, dicho de un correo."""
    if fallo.code == "PLANO_SIN_ACLARAR":
        return _claro(Fallo("A esas personas y con ese asunto ya les mandé un correo y NO SÉ si salió. Hasta aclararlo no envío otro igual. Pregúntale a la persona si les llegó y, con lo que "
                            "diga, usa `cambios_en_planos` con `resuelve`. No he enviado nada.", "CORREO_SIN_ACLARAR", 409),
                      "A esas personas y con ese asunto ya les mandé un correo y no sé si salió. No envío otro hasta que me lo digas en su tarjeta, en «Trabajar».")
    if fallo.code == "PLANO_OCUPADO":
        return _claro(Fallo("Ese correo se está enviando ahora mismo. No lo envío dos veces.", "CORREO_EN_MARCHA", 409), "Ese correo se está enviando ahora mismo.")
    if fallo.code == "PLANO_SIN_ANOTAR":
        return Fallo("No he enviado nada: antes de enviar un correo lo anoto en el historial, y el disco no me deja escribir. Mira si queda sitio y vuelve a pedirlo.", "CORREO_SIN_ANOTAR", 507)
    if fallo.code == "HISTORIAL_POR_REVISAR":
        return _claro(Fallo("No he enviado nada. " + str(fallo), "HISTORIAL_POR_REVISAR", 409),
                      "No he enviado nada: mi historial se ha dañado y puede haber un correo a medias que ya no recuerdo. Tienes la tarjeta en «Trabajar».")
    return fallo

