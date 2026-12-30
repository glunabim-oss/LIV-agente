"""Desde que cuenta sale un correo, cuando hay varias.

Una respuesta sale desde la que recibio el correo. Uno nuevo, desde la que dice la persona; y si no la dice, desde la de la
empresa de su proyecto: el que se nombra, el del asunto, el de los archivos que lleva o el del chat donde se trabaja. Si eso
no lo deja claro, o dice dos, no se elige: se pregunta. Y si la elegida no cuadra con el proyecto, la tarjeta lo dice antes
del clic.
"""
from __future__ import annotations

from . import buzones, correo, despacho, empresas, obra_chats, vinculos
from .errores import Fallo


def _de_que(args: dict, conversa: str = "", asunto: str = "") -> list[dict]:
    """De que proyectos parece un correo y de que empresa es cada uno. `seguro`: no solo por la gente a la que va."""
    obras, todo = vinculos.obras(), empresas._todo()

    def una(o: dict, seguro: bool = True) -> dict:
        return {"proyecto": o["nombre"], "empresa": empresas._principal(todo, empresas.de(o, todo)[0]), "seguro": seguro}
    if args.get("proyecto"):
        return [una(obra_chats._halla(args["proyecto"], obras))]
    try:
        gente = [d.addr_spec for campo in ("para", "cc") for d in correo._direcciones(args.get(campo), campo)]
    except Fallo:
        gente = []                                 # la direccion que no vale ya se dice al preparar el correo
    rutas = args.get("adjuntos") or []
    n, como = despacho.obra_de(conversa, asunto or args.get("asunto") or "", gente, [str(r) for r in ([rutas] if isinstance(rutas, str) else rutas)])
    de_ahi = next((o for o in obras if n and o["p"] and o["p"]["id"] == n), None)
    del_chat = obra_chats.en_curso(obras)
    out = [una(de_ahi)] if de_ahi and como != "gente" else []
    out += [una(del_chat)] if del_chat and (como == "gente" or del_chat is not de_ahi) else []
    return out or ([una(de_ahi, False)] if de_ahi else [])


def completa(args: dict) -> dict:
    """Los datos de un correo por escribir, con su cuenta puesta. Con una sola no hay nada que decidir."""
    if not buzones.varias():
        return args
    if args.get("responde_a"):
        carpeta = buzones.donde(args.get("cuenta"), args.get("carpeta"))
        suya, _sola = buzones.separa(carpeta)
        if not suya:
            raise buzones.que_cual(porque=f"Falta de qué cuenta es el correo n.º {args['responde_a']} al que se contesta.")
        return {**args, "carpeta": carpeta, "cuenta": suya}
    if args.get("cuenta"):
        return {**args, "cuenta": buzones.elige(args["cuenta"])["direccion"]}
    son = [x for x in _de_que(args) if x["empresa"]]
    de = {x["empresa"]: x["proyecto"] for x in son}
    if len(de) > 1:
        raise buzones.que_cual(porque="No está claro de qué empresa es este correo: " + " y ".join(f"«{p}» es de {_nombre(e)}" for e, p in de.items()) + ".")
    if not de:
        raise buzones.que_cual(porque="No sé desde qué cuenta sale este correo: no consta de qué empresa es.")
    (cual, proyecto), = de.items()
    suyas = buzones.de_empresa(cual)
    if len(suyas) != 1:
        raise buzones.que_cual(suyas or None, f"«{proyecto}» es de {_nombre(cual)}, y " + (f"hay {len(suyas)} cuentas suyas." if suyas else "ninguna cuenta está marcada como suya."))
    return {**args, "cuenta": suyas[0]["direccion"]}


def _nombre(cual: str) -> str:
    return next((e["nombre"] for e in empresas.lista() if e["id"] == cual), "")


def ojo(listo: dict, args: dict) -> str:
    """Lo que hay que mirar antes del clic: que la cuenta desde la que sale no es de la empresa del proyecto. Vacio si cuadra o no se sabe."""
    suya, original = buzones.empresa_id(listo["cuenta"]), listo["original"] or {}
    try:
        otras = [x for x in _de_que(args, original.get("conversa", ""), listo["asunto"]) if x["empresa"] and x["empresa"] != suya and (suya or buzones.de_empresa(x["empresa"]))]
    except Fallo:
        return ""
    if not otras:
        return ""
    x = otras[0]
    quien = _nombre(suya) or listo["cuenta"]["direccion"]
    que = f"«{x['proyecto']}» es de {_nombre(x['empresa'])}" if x["seguro"] else f"a quien va lleva «{x['proyecto']}», que es de {_nombre(x['empresa'])}"
    return (f"OJO: contestas desde la cuenta de {quien}, que es la que recibió el correo, y {que}." if original else
            f"OJO: sale desde la cuenta de {quien}, y {que}. Si no es la que toca, cámbiala con «Corregir».") + "\n\n"


def al_escribir(dato: dict) -> dict:
    """Para la hoja donde escribe la persona: si la cuenta elegida no es la de la empresa del proyecto, y cual lo es. No decide nada."""
    if not buzones.varias():
        return {}
    marcada, _sola = buzones.separa(dato.get("carpeta"))
    abierto = correo.visto().get("abierto") or {}
    responde = bool(dato.get("responde_a"))
    conversa = str(abierto.get("hilo") or "") if responde and str(dato["responde_a"]) == str(abierto.get("n")) and dato.get("carpeta") == abierto.get("carpeta") else ""
    suya = buzones.cuenta(str((marcada if responde else dato.get("cuenta")) or ""))
    args = {"para": dato.get("para"), "asunto": str(dato.get("asunto") or "")[:300], "adjuntos": [a["ruta"] for a in correo.puestos() if a["ruta"]]}
    try:
        if dato.get("proyecto") is None:
            son = _de_que(args, conversa)
        else:                                      # el que ha elegido al lado; 0, ninguno
            o = next((o for o in vinculos.obras() if o["p"] and dato["proyecto"] and str(o["p"]["id"]) == str(dato["proyecto"])), None)
            todo = empresas._todo()
            son = [{"proyecto": o["nombre"], "empresa": empresas._principal(todo, empresas.de(o, todo)[0]), "seguro": True}] if o else []
    except Fallo:
        son = []
    mia = buzones.empresa_id(suya) if suya else ""
    x = next((x for x in son if x["empresa"] and x["empresa"] != mia and (mia or buzones.de_empresa(x["empresa"]))), None)
    if x is None or suya is None:
        return {"desde": None}
    otras = buzones.de_empresa(x["empresa"])
    que = f"«{x['proyecto']}» es de {_nombre(x['empresa'])}" if x["seguro"] else f"A quien va lleva «{x['proyecto']}», que es de {_nombre(x['empresa'])}"
    return {"desde": {"dice": f"{que}, y este correo sale desde la cuenta de {_nombre(mia) or suya['direccion']}"
                              + (", que es la que recibió el que contestas." if responde else "."), "cuenta": otras[0]["direccion"] if len(otras) == 1 and not responde else ""}}


def de_cita(c: dict, cuenta="") -> str:
    """Desde que cuenta se manda una cita. Los cambios y la anulacion, desde la misma que la invitacion: es quien la organiza."""
    if not buzones.varias():
        return str(cuenta or "")
    dicha = buzones.elige(cuenta)["direccion"] if cuenta else ""
    ya = buzones.cuenta(c["desde"]) if c.get("desde") else None
    if ya:
        if dicha and not buzones.igual(dicha, ya["direccion"]):
            raise Fallo(f"Esa cita se envió desde {ya['direccion']}: los cambios y la anulación van desde la misma, o a quien la recibió le saldrá como otra.",
                        "CORREO_OTRA_CUENTA", 409)
        return ya["direccion"]
    if dicha:
        return dicha
    try:
        return completa({"proyecto": c["proyecto"], "asunto": c["titulo"]})["cuenta"]
    except Fallo as fallo:
        raise fallo if fallo.code == "CORREO_CUAL" else buzones.que_cual(porque="No sé desde qué cuenta enviar esta cita.") from fallo
