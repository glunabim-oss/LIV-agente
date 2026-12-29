"""Lo que dice la persona de un cambio que LIV no sabe como quedo: con su clic, y apuntado aparte de lo que consta.

Que lo diga aclara el cambio. Si eso basta para volver a escribir ahi lo decide `control`.
"""
from __future__ import annotations

from . import almacen, control, en_palabras, historial, operaciones as op, sitios
from .errores import Fallo
from .propuesta import Propuesta


def cierra(fila: almacen.Fila, que: str) -> str:
    """El clic de la persona: como quedo, o «ya no hace falta» para lo que no llego a salir.

    Lo que dice queda apuntado siempre. Soltar el dibujo es otra cosa: solo si el programa ya no puede seguir con aquello."""
    if fila.op.estado == "esperando":
        pasos, dice = [op.cancela(fila.op)], "No se hizo y ya no hace falta."
    else:
        pasos, dice = [op.resuelve(fila.op, que)], op.DECLARA[que]
        if control.se_suelta(fila.op):
            pasos.append(op.suelta(pasos[0]))
        else:
            s = sitios.de(fila.op.destino)
            dice += f" Queda apuntado. {s.nombre} aún no ha vuelto a contestar y puede seguir con ello: hasta que conteste no escribo en {s.ese}."
    almacen.cambia(fila.guardada, *(() if fila.op == fila.guardada else (fila.op,)), *pasos)
    return dice


def revisa(cual: str) -> str:
    """El clic «Ya los he mirado», cuando no consta que cambio era. Aqui no hay a quien preguntarle luego: el programa
    tiene que haber acabado ya."""
    rota = None if cual == en_palabras.REVISAR else next((r for r in almacen.ilegibles() if r["id"] == cual), None)
    if rota is None and (cual != en_palabras.REVISAR or almacen.por_revisar() is None):
        raise Fallo("Eso ya estaba aclarado.", "PLANO_NADA_QUE_ACLARAR", 404)
    sigue = next((s for s in sitios.SITIOS.values() if s.exe and (sitios.de(rota["destino"]) == s if rota else True)
                  and not control.ha_acabado(s, sitios.partes(rota["destino"])[0] if rota else "")), None)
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
        dice += " " + en_palabras.aun_puede(s)
    return Propuesta.de(f"{s.cosa.capitalize()}: {dibujo}\nCambio: {en_palabras.nombre(fila)}\n{dice}\nNo se toca {s.el}: solo queda apuntado.", id=fila.op.id, dice=dice, dibujo_dicho=dibujo,
                        cambio=en_palabras.nombre(fila), sitio=s.id)


def claro(propuesta: Propuesta | None) -> dict:
    d = propuesta.datos if propuesta else {}
    s = sitios.SITIOS[d.get("sitio") or "autocad"]
    return {"que": "Apuntar cómo quedó un cambio que no estaba claro", "donde": f"{s.nombre} · " + d["dibujo_dicho"], "puntos": [d["cambio"][:1].upper() + d["cambio"][1:], d["dice"]],
            "vuelta": f"No toca {s.el}. Después puedo volver a cambiar {s.en_ese}.", "si": "Sí, es así"} if d else {}


def _resuelve(args: dict, propuesta: Propuesta | None) -> str:
    if propuesta is None:
        raise Fallo("Eso lo confirma la persona con su clic.", "AUTOCAD_PERMISO", 403)
    dice = cierra(control.busca(propuesta.datos["id"]), args["resuelve"])
    if not propuesta.datos["dice"].startswith(dice):
        return "Apuntado: " + dice
    s = sitios.SITIOS[propuesta.datos.get("sitio") or "autocad"]
    return "Apuntado: " + dice + f" Ya se puede volver a cambiar {s.ese}. Si hay que repetir algo, mira antes {s.el} y pide permiso otra vez."


def cambios(args: dict, propuesta: Propuesta | None = None) -> str:
    """La herramienta `cambios_en_planos`: contar lo hecho o, con el clic de la persona, apuntar como quedo lo dudoso."""
    return _resuelve(args, propuesta) if args.get("resuelve") else historial.cuenta(args)
