"""Cada correo que sale: apuntado antes, entregado UNA vez y, si se corta, buscado despues.

Un correo entregado no se puede deshacer, y entregarlo dos veces son dos correos. Por eso va por el mismo camino que los
cambios en un plano o en Monday (`camino`): primero queda escrito que se va a mandar, luego se manda, y luego se anota lo que
consta. Lo que se sabe en cada caso:

- el servidor dijo que si: salio. Que lo lea quien lo recibe es otra cosa, y no se dice.
- el servidor dijo que no, o se corto antes de entregarle el correo: consta que no salio.
- el servidor lo acepto, pero no para todos: salio, y consta a quien no. No es una entrega a todos.
- se corto con el correo ya en camino: NO SE SABE. Se busca su seña en el buzon, que es distinta en cada correo. Encontrarla
  prueba que salio. No encontrarla no prueba nada: en muchas cuentas la copia de «Enviados» la deja LIV despues.

Mientras no se sepa, a esas personas y con ese asunto no sale otro. Los demas correos siguen igual.

En el historial no queda ni el texto, ni a quien iba, ni que llevaba: el asunto, a cuantos, y huellas. Si lleva documentos, es una
entrega: cuales, a quien y de que proyecto se apunta aparte (`entregado`), tambien antes de que salga.

El clic aprueba lo que se veia: esas personas, ese texto y esos archivos con lo que llevaban dentro. Si algo de eso es otra cosa al
ir a salir, no sale, y se vuelve a ensenar.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid

from . import almacen, buzones, control, correo, despacho, en_palabras, entregado, figuras, operaciones as op, remite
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


def _fotos(listo: dict) -> list:
    """Que imagenes van dentro del texto: con otra en su lugar no es el mismo correo."""
    return [f["huella"] for f in listo.get("fotos") or ()]


def _parametros(listo: dict, clase: str, mensaje=None) -> dict:
    """Que correo es: lo que dice, lo que cita debajo y lo que lleva. El mismo texto con otro plano no es el mismo correo."""
    mas = []
    if listo.get("cita"):
        mas.append(listo["cita"])
    if not clase and mensaje is not None and (listo["adjuntos"] or listo.get("bandeja")):
        mas.append(sorted(hashlib.sha256(p.get_payload(decode=True) or b"").hexdigest() for p in mensaje.iter_attachments()))
    return {"herramienta": ACCION, "huella": _huella(listo["texto"], clase, *mas, *_fotos(listo))}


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
    rutas = ["" if figuras.es_mandada(r) else str(r) for r in listo["adjuntos"]] + [str(a.get("ruta") or "") for a in listo.get("bandeja") or ()]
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


# ───── Lo que se aprobo ─────

def _fija(listo: dict, mensaje) -> dict:
    """Lo que se aprueba con el clic. Los archivos que pone la persona en la ventana van aparte (`lleva`): son suyos y los puede cambiar
    hasta que pulsa."""
    suyos = list(mensaje.iter_attachments())[:len(listo["adjuntos"])] if mensaje is not None else []
    return {"sitio": _sitio(listo)["id"], "dice": _huella(listo["texto"], hashlib.sha256((listo["firma"] or {}).get("datos") or b"").hexdigest(), *_fotos(listo)),
            "adjuntos": [[p.get_filename(), entregado.huella(p.get_payload(decode=True) or b"")] for p in suyos]}


def _es_lo_aprobado(listo: dict, mensaje, fijo: dict | None) -> None:
    """Se mira en el correo ya montado, que es el que sale: despues no se vuelve a leer nada del disco."""
    if not fijo:
        return
    if fijo.get("lleva") and correo.sella(listo.get("bandeja") or []) != fijo["lleva"]:
        raise _claro(Fallo("No lo he enviado: los archivos que la persona había adjuntado en la ventana han cambiado mientras pulsaba. Que los mire y lo vuelva a aprobar.", "ADJUNTO_CAMBIADO", 409),
                     "No lo he enviado: los archivos que habías adjuntado ya no son los que veías al pulsar. Míralos y vuelve a enviarlo.")
    if "sitio" not in fijo:
        return
    es = _fija(listo, mensaje)
    otros = [n for (n, h), (_n, era) in zip(es["adjuntos"], fijo["adjuntos"]) if h != era]
    if otros or len(es["adjuntos"]) != len(fijo["adjuntos"]):
        que = ", ".join(f"«{n}»" for n in otros) or "un adjunto"
        raise _claro(Fallo(f"No lo he enviado: {que} ha cambiado en el disco desde que se lo enseñé a la persona. Lo aprobado era lo de antes. Vuelve a pedirlo y que lo mire.",
                           "ADJUNTO_CAMBIADO", 409), f"No lo he enviado: {que} ha cambiado desde que te lo enseñé. Míralo y vuelve a aprobarlo.")
    if any(es[k] != fijo[k] for k in ("sitio", "dice")):
        raise _claro(Fallo("No lo he enviado: ya no es el correo que se le enseñó a la persona (la cuenta, a quién va, el texto o la firma). Vuelve a pedirlo y que lo mire.", "CORREO_CAMBIADO", 409),
                     "No lo he enviado: ya no es el correo que te enseñé. Míralo y vuelve a aprobarlo.")


# ───── Repetirlo ─────

def _salio(f: almacen.Fila) -> bool:
    """Si salio, pudo salir o esta saliendo."""
    return f.op.estado == "reclamada" or f.op.estado not in control.NO_SALIERON and f.op.declarado != "no_se_hizo"


def _ultimo(filas: list, dibujo: dict, parametros: dict) -> almacen.Fila | None:
    """La ultima vez que se mando este mismo correo, si salio o pudo salir."""
    return next((f for f in filas if f.op.destino == control.destino(dibujo) and f.op.contenido["parametros"] == parametros and _salio(f)), None)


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
                         f"Este mismo correo ya lo enviaste el {en_palabras.fecha(ultimo.op.creada)}. Si lo quieres mandar otra vez, pulsa «Enviar otra vez».")
        raise _claro(almacen.Repetida("Este mismo correo ya salió después de enseñarle la tarjeta a la persona. El clic no era para repetirlo: no lo he enviado otra vez.", "CORREO_YA_SALIO", 409),
                     "Este mismo correo ya salió hace un momento. No lo envío dos veces.")
    return repasa


def _si_habia(dibujo: dict, parametros: dict) -> None:
    """Si a esas personas y con ese asunto hay uno que no se sabe si salio, se busca ahora. Si sigue sin saberse, no sale otro."""
    era = []
    try:
        control.aclara(dibujo, _mira, lambda f, queda: era.append(f) if queda.estado not in op.SIN_EFECTO and f.op.contenido["parametros"] == parametros else None)
    except Fallo as fallo:
        raise _en_correo(fallo) from fallo
    if era:
        raise _claro(Fallo("Ese correo ya había salido: se cortó la conexión al enviarlo, y al buscarlo ahora consta. No lo he repetido.", "CORREO_YA_SALIO", 409),
                     "Ese correo ya salió: lo acabo de comprobar. No lo he repetido.")


def propone(args: dict, **mas) -> Propuesta:
    """La tarjeta: el correo entero. Si es repetir uno que ya salio, lo dice arriba, y el clic es para repetir ESE."""
    args = remite.completa(args)
    listo, texto = correo.para_aprobar(args)
    mensaje = correo._monta(listo) if listo["adjuntos"] or listo["bandeja"] else None
    dibujo, parametros = _sitio(listo), _parametros(listo, "", mensaje)
    _si_habia(dibujo, parametros)
    antes = _ultimo(almacen.lista(1000, accion=ACCION), dibujo, parametros)
    ojo = remite.ojo(listo, args)
    ojo += f"OJO: este mismo correo ya lo mandé el {en_palabras.fecha(antes.op.creada)}. {en_palabras.como_quedo(antes.op)} Si lo apruebas, sale otra vez.\n\n" if antes else ""
    tienen = []
    if mensaje is not None:
        docs, obra, _de, _hilo = _lo_que_lleva(listo, mensaje)
        tienen = entregado.contra(docs, _gente(listo), obra or 0)
    ojo += "".join(("OJO: " if a["ojo"] else "") + f"{a['que']}. {a['dice']}\n" for a in tienen) + ("\n" if tienen else "")
    return Propuesta.de(ojo + texto, visto=antes.op.id if antes else "", envio=uuid.uuid4().hex, fijo=_fija(listo, mensaje),
                        **({"fotos": [{"k": f["huella"], "marca": f["marca"], "pie": f["pie"]} for f in listo["fotos"]]} if listo["fotos"] else {}),
                        carta=_carta(listo), firma=bool(listo["firma"]), **({"cuenta": listo["cuenta"]["direccion"]} if buzones.varias() else {}), **mas)


def al_pie(propuesta: Propuesta) -> str:
    """Si lleva la imagen de firma, dicho al modelo: la pone LIV y el no la ve, y sin saberlo contestaria que no va."""
    if propuesta.datos.get("firma"):
        return " Al pie LIV pone sola su imagen de firma, y ella la ve en la tarjeta: si pregunta por su firma, sí va. No rehagas el correo por eso."
    return " Sale SIN imagen de firma: la cuenta desde la que va no tiene ninguna puesta. Si pregunta por ella, se pone en Ajustes, «Correo y firma»."


def _carta(listo: dict) -> dict:
    """El correo por partes, para que lo corrija en la tarjeta: cada imagen, por su numero."""
    return {"para": correo._quienes(listo["para"]), "cc": correo._quienes(listo["cc"]), "asunto": listo["asunto"], "adjuntos": [a.name for a in listo["adjuntos"]],
            "trozos": [t.strip("\n") if isinstance(t, str) else t["n"] for t in listo["trozos"] or [listo["texto"]]],
            # Con varias cuentas, desde cual sale; si es una respuesta, no se elige.
            **({"cuenta": listo["cuenta"]["direccion"], "cuentas": [] if listo["original"] else [c["direccion"] for c in buzones.cuentas()]} if buzones.varias() else {})}


def otra_version(args: dict, propuesta: Propuesta, antes: dict, de_antes: Propuesta) -> bool:
    """Si un correo por aprobar es el de antes, rehecho: contesta al mismo, o va a la misma gente con el mismo asunto."""
    if args.get("responde_a") and antes.get("responde_a"):
        a, b = ((str(x["responde_a"]), buzones.donde(x.get("cuenta"), x.get("carpeta")).strip().lower()) for x in (args, antes))
        return a == b
    def sena(p):
        carta = p.datos["carta"]
        return frozenset(d.addr_spec.lower() for d in correo._direcciones(carta["para"], "para")), re.sub(r"(?i)^(?:\s*(?:re|rv|fwd?)\s*:)+", "", carta["asunto"]).strip().lower()
    return sena(propuesta) == sena(de_antes)


def corrige(args: dict, propuesta: Propuesta, dato: dict) -> tuple[dict, Propuesta]:
    """La persona cambia el correo en la tarjeta: los datos nuevos y su propuesta. No sale nada: sigue esperando su clic."""
    try:
        nuevos = correo.corregido(args, propuesta.datos.get("fotos") or [], dato)
        if propuesta.datos.get("cuenta"):          # la que se eligio no vuelve a decidirse porque cambie el asunto: la cambia ella
            nuevos["cuenta"] = str(dato.get("cuenta") or propuesta.datos["cuenta"])
        nuevas = propuesta.datos.get("nuevas") or any(isinstance(t, dict) and "nueva" in t for t in dato["trozos"])
        return nuevos, propone(nuevos, corregido=True, **({"nuevas": True} if nuevas else {}))
    except Fallo as fallo:
        raise correo.llano(fallo) from fallo


def envia(args: dict, propuesta: Propuesta | None = None) -> str:
    """La herramienta `enviar_correo`, con el clic de la persona en la tarjeta que vio."""
    if propuesta is None:
        raise Fallo("Un correo no sale sin que la persona lo apruebe.", "CORREO_PERMISO", 403)
    dicho = correo.envia(args.get("para", ""), args.get("asunto", ""), args.get("texto", ""), args.get("cc", ""), args.get("responde_a"), args.get("carpeta", ""),
                        args.get("adjuntos"), visto=propuesta.datos["visto"], envio=propuesta.datos["envio"],
                        fijo={**propuesta.datos["fijo"], "lleva": propuesta.datos.get("lleva") or ""}, cuenta_=propuesta.datos.get("cuenta") or args.get("cuenta") or "")
    if not propuesta.datos.get("corregido"):
        return dicho
    return dicho + " Ha salido como ELLA LO CORRIGIÓ en la tarjeta, y no como lo escribiste."


def a_borradores(args: dict, propuesta: Propuesta) -> str:
    """El correo de la tarjeta, a los borradores de su cuenta y no a quien iba. Con el clic de la persona."""
    try:
        args = remite.completa(args)
        return correo.borrador(args.get("para", ""), args.get("asunto", ""), args.get("texto", ""), args.get("cc", ""), args.get("responde_a"), args.get("carpeta", ""),
                               args.get("adjuntos"), propuesta.datos.get("cuenta") or args.get("cuenta") or "")
    except Fallo as fallo:
        raise correo.llano(fallo) from fallo


def corregido(args: dict, propuesta: Propuesta) -> str:
    """Como ha quedado el correo que ha corregido ella, para quien lo escribio: si le pide otra version, parte de esta."""
    c = propuesta.datos["carta"]
    return (f"Ha cambiado ella el correo en su tarjeta, que sigue esperando su clic. Si te pide otra versión, parte de esta y no de la tuya. Para: {c['para']}."
            + (f" Con copia: {c['cc']}." if c["cc"] else "") + f" Asunto: {c['asunto']}." + al_pie(propuesta)
            + (" Las imágenes que no conozcas las ha puesto ella ahí: si necesitas saber qué enseñan, míralas con mirar_archivo." if propuesta.datos.get("nuevas") else "") + f"\n{args['texto'][:4000]}")


# ───── Mandarlo ─────

def _sabe(exc):
    """Solo hay un fallo que no aclara si salio: el corte con el correo ya en camino. Uno que no se conoce tampoco lo aclara."""
    codigo = str(getattr(exc, "code", "") or type(exc).__name__)
    return op.RECHAZADO if isinstance(exc, Fallo) and codigo != "CORREO_DUDA" else op.SIN_RESPUESTA, codigo


def hace(listo: dict, mensaje, clase: str = "", mano: bool = False, visto: str | None = None, envio: str = "", fijo: dict | None = None) -> str:
    """Por aqui sale todo correo (`correo._sale`). `visto`: el ultimo igual que se le dijo a la persona al pedirle permiso (None, no se
    mira). `envio`: la marca de lo que autorizo su clic; con la misma no salen dos. `fijo`: lo que aprobo; si ya es otra cosa, no sale."""
    _es_lo_aprobado(listo, mensaje, fijo)
    dibujo, parametros = _sitio(listo), _parametros(listo, clase, mensaje)
    _si_habia(dibujo, parametros)
    # Una invitacion lleva su cita, no un documento.
    entrega = uuid.uuid4().hex if not clase and (listo["adjuntos"] or listo.get("bandeja")) else ""
    apuntada, quien_no = [True], [True]

    def prepara():
        if entrega:
            apuntada[0] = _apuntada(lambda: _entrega(listo, mensaje, entrega))
        return "", prueba, ""
    prueba = {"sena": str(mensaje["Message-ID"]), "cuenta": _huella(listo["cuenta"]["direccion"].lower())}
    try:
        hecho = lleva(dibujo, lambda _d: None, lambda: control.Apunte(dibujo, ACCION, [], [], _tarjeta(listo, mensaje, clase, mano, entrega, envio), parametros, _repasa(dibujo, parametros, visto, envio, mano)), prepara,
                      lambda: correo.entrega(listo, mensaje), _sabe)
    except Fallo as fallo:
        if entrega:
            _apuntada(lambda: entregado.cierra(entrega, entregado.NO))
        raise _en_correo(fallo) from fallo
    sin_anotar = lambda: (("" if hecho.apunte.anotado else " OJO: esto no lo he podido anotar en el historial. Mira si queda sitio en el disco.")       # noqa: E731
                          + (" OJO: no lo he podido apuntar entre lo entregado de su proyecto." if not apuntada[0]
                             else " OJO: a quién no le ha llegado no lo he podido apuntar aún en su proyecto. Lo vuelvo a intentar yo." if not quien_no[0] else ""))

    def consta(malos: list[str], datos: dict | None = None) -> dict:
        """A cuantos no admitio y, sin decir quienes son, cuales: con eso se puede rehacer lo entregado si no se pudo apuntar."""
        return {**(datos or {}), "no_admitio": len(malos), **({"sin": [entregado.sena(entrega, m) for m in malos]} if entrega and malos else {})}
    if hecho.sabido == op.RESPONDIDO:
        malos = list(hecho.salida)
        if entrega:
            quien_no[0] = _apuntada(lambda: entregado.cierra(entrega, entregado.SALIO, malos)) or not malos
        hecho.apunte.observa(op.OTRA_COSA if malos else op.ILEGIBLE, datos=consta(malos) if malos else None)
        return correo.enviado(listo, mensaje, malos) + sin_anotar()
    malos = getattr(hecho.fallo, "malos", None)         # None: ni eso se sabe
    if entrega and malos is not None:
        quien_no[0] = _apuntada(lambda: entregado.admite(entrega, malos)) or not malos
    que, datos = _busca(prueba, ESPERAS)
    salio, a_quien = que == op.COMO_EL_RESULTADO, " El servidor NO ha admitido a: " + ", ".join(malos[:5]) + "." if malos else ""
    hecho.apunte.observa(que, not salio, datos if malos is None else consta(malos, datos))
    if salio:
        if entrega:
            _apuntada(entregado.al_dia)
        return f"El correo salió: se cortó la conexión al enviarlo, pero lo he buscado y {PRUEBA[datos['prueba']]}. No lo repitas." + a_quien + sin_anotar()
    raise _duda(listo["cuenta"], a_quien + sin_anotar()) from hecho.fallo


def _su_cuenta(prueba: dict | None) -> dict | None:
    """La cuenta desde la que se mando, si sigue puesta. En el historial solo queda su huella."""
    return next((c for c in buzones.cuentas() if _huella(c["direccion"].lower()) == (prueba or {}).get("cuenta")), None)


def _busca(prueba: dict, esperas: tuple = (0.0,)) -> tuple[str, dict]:
    """Buscar en el buzon la seña de un correo. Solo vale en la cuenta desde la que se mando."""
    que = op.ILEGIBLE
    cuenta = _su_cuenta(prueba)
    if cuenta is None:
        return que, {}
    for espera in esperas:
        time.sleep(espera)
        try:
            donde = correo.consta(prueba["sena"], cuenta["direccion"])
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
        raise control.sin_aclarar(fila)
    que, datos = _busca(prueba)
    # No encontrarlo no dice nada nuevo: no se apunta otra vez lo mismo en cada ronda.
    if que != op.COMO_EL_RESULTADO:
        return fila.op
    # Que saliera no quiere decir que saliera para todos: lo que dijo el servidor al enviarlo sigue valiendo.
    ya = fila.op.ultimo.observado
    sabia = {k: v for k, v in (json.loads(ya[-1].datos) if ya else {}).items() if k in ("no_admitio", "sin")}
    return control.guarda_vista(fila, que, False, {**datos, **sabia})


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV»."""
    ya = next((f for f in almacen.lista(400, accion=ACCION) if f.op.id == cual and f.op.estado == "completada"), None)
    if ya:                                        # lo encontro ella sola en una ronda, con la tarjeta aun puesta
        return en_palabras.como_quedo(ya.op)
    queda = _mira(control.busca(cual), {})
    if queda.ocupa:
        raise _claro(Fallo("Lo he buscado y no consta que saliera, pero eso no prueba que no saliera.", "CORREO_SIN_ACLARAR", 409),
                     "Lo he buscado y no lo encuentro, ni nadie lo ha contestado aún. " + _como_saberlo(_su_cuenta(almacen.evidencia(cual)) or correo.cuenta()))
    return en_palabras.como_quedo(queda)


def repasa() -> None:
    """Con cada ronda del correo: si aparece uno de los que no se sabia, o alguien lo contesta, se da por salido sin preguntar mas."""
    dudas = [f for f in almacen.lista(400, solo_abiertas=True, accion=ACCION) if f.op.estado == "incierta"]
    for f in dudas[:REPASA]:
        try:
            _mira(f, {})
        except Fallo:
            continue
    _apuntada(entregado.al_dia)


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

