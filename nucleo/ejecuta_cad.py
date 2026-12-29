"""Un cambio en AutoCAD, de principio a fin y siempre igual: coger el dibujo, dejarlo delante, anotarlo, mandarlo UNA vez y mirar.

Lo usan los cambios preparados (`plano`) y las ordenes de una en una (`usar_programa`). Lo que cambia entre unos y otras es que
se prepara, que se manda y que se mira despues; el orden y lo que se anota, no. Si no se sabe como quedo, no se repite.
"""
from __future__ import annotations

import dataclasses
import hashlib
import os
import re
import time

from . import almacen, autocad, control_cad, evidencia_cad as ev, historial, operaciones, orden_cad, programas
from .errores import Fallo
from .propuesta import Propuesta

TOPE = 40_000                                     # objetos de un dibujo; con mas, se dice y no se toca


@dataclasses.dataclass
class Hecho:
    apunte: control_cad.Apunte
    prueba: dict                                  # lo de antes, para comparar
    salida: object
    fallo: Exception | None
    sabido: str


def lleva(dibujo: dict, anota, prepara, manda) -> Hecho:
    """El camino de todo cambio. `anota` da el apunte; `prepara`, la copia, lo que habra que comparar y el archivo; `manda` lo hace.
    Vuelve si se hizo o si no se sabe: lo que consta que no llego a hacerse sale como fallo. Quien llama tiene `autocad.CAD`."""
    apunte = control_cad.reclama(dibujo, anota)   # desde aqui, este dibujo es de este cambio
    try:
        autocad.fija(dibujo)
        copia, prueba, archivo = prepara()
        control_cad.o_no_se_hace(lambda: apunte.envia(copia, prueba, archivo))        # queda escrito ANTES de llamar
    except BaseException as exc:
        apunte.no_sale(exc)
        raise
    salida = fallo = None
    try:
        salida = manda()
    except BaseException as exc:                  # noqa: BLE001 - pase lo que pase, queda anotado lo que consta
        fallo = exc
    sabido = apunte.responde(fallo)
    if fallo is not None and (sabido == operaciones.RECHAZADO or not isinstance(fallo, Exception)):
        raise fallo
    return Hecho(apunte, prueba, salida, fallo, sabido)


def foto() -> ev.Foto:
    """El plano entero, objeto a objeto. Si algo cambia mientras se lee, se lee otra vez."""
    for vuelta in range(3):
        try:
            return ev.foto(autocad.pide, TOPE)
        except Fallo as fallo:
            if fallo.code == "FOTO_GRANDE":
                raise Fallo(f"El dibujo tiene más de {TOPE} objetos: es demasiado para hacerlo de una vez. No he tocado nada.", "PLANO_GRANDE", 413) from None
            if ev.codigo(fallo) not in ("QUERY_CHANGED", "FOTO_MOVIDA"):
                if fallo.code in ("FOTO_A_MEDIAS", "FOTO_CONTADOR"):
                    raise Fallo("No he podido leer el dibujo entero, así que no toco nada. Prueba otra vez cuando AutoCAD esté libre.", "PLANO_A_MEDIAS", 502) from None
                raise
            time.sleep(autocad.PAUSA)
    raise Fallo("El dibujo está cambiando mientras lo leo. Déjalo quieto un momento y vuelve a pedirlo. No he tocado nada.", "PLANO_A_MEDIAS", 409)


def como_queda(dibujo: dict, antes: ev.Foto, ordenes: list, sabido: str, mm: float | None, factor: float):
    """Releer el plano y compararlo con lo previsto. Da que se ve, en que se basa, si AutoCAD puede seguir con ello, y el plano
    tal como se ha leido (None si no se ha podido)."""
    if sabido == operaciones.SIN_RESPUESTA and not autocad.contesta():
        return operaciones.ILEGIBLE, None, True, None
    try:
        autocad.fija(dibujo)
        hay = foto()
        if sabido == operaciones.SIN_RESPUESTA and hay.contador == antes.contador:
            time.sleep(autocad.PAUSA)             # antes de decir que no se hizo, se mira dos veces
            hay = foto()
    except Fallo:
        return operaciones.ILEGIBLE, None, False, None
    if hay.dibujo != antes.dibujo:
        return operaciones.ILEGIBLE, None, False, None
    que, como = ev.observa(antes, ev.espera(antes, ordenes), hay, mm, factor)
    return que, como, False, hay


def cuenta(como) -> dict:
    if not como:
        return {}
    return {"dice": como.dice, "mal": len(como.distintos) + len(como.faltan) + len(como.vuelven),
            **({"cuales": [orden_cad.que_le_pasa(c) for c in como.casos]} if como.casos else {})}


def aclara(dibujo: dict) -> str:
    """Si en ese dibujo quedo un cambio sin saberse, se mira ahora. Si ya se sabe, se dice; si no, no se propone otro."""
    fila = control_cad.pendiente(dibujo)
    if fila is None:
        return ""
    queda = _mira_como_quedo(fila, dibujo)
    return f"Mi cambio anterior ({historial.nombre(fila)}) " + ("no dejó ningún cambio que se vea: lo acabo de mirar." if queda.estado in operaciones.SIN_EFECTO else "SÍ se hizo: lo acabo de comprobar. No lo pidas dos veces.")


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV»: mirar el plano y ver si aquel cambio se hizo. Solo lee."""
    fila = control_cad.busca(cual)
    _, pid, suyo = fila.op.destino.split(":", 2)
    dibujo = {"pid": pid, "id": suyo, "titulo": fila.tarjeta.get("dibujo") or ""}
    with autocad.CAD:
        autocad.abre()
        try:
            autocad.fija(dibujo)
        except Fallo as fallo:
            raise Fallo(f"Para comprobarlo tengo que ver «{dibujo['titulo'] or 'ese dibujo'}» tal como quedó, y no lo tengo delante. Ponlo delante en AutoCAD y vuelve a pulsar. "
                        "Si ya lo cerraste, míralo tú y dime cómo está.", "PLANO_NO_DELANTE", 409) from fallo
        queda = _mira_como_quedo(fila, dibujo)
    return "Lo he mirado: ese cambio " + ("no dejó nada que se vea; está como antes." if queda.estado in operaciones.SIN_EFECTO else "sí se hizo.")


def _mira_como_quedo(fila: almacen.Fila, dibujo: dict) -> operaciones.Operacion:
    """Releer el plano por un cambio que quedo sin saberse, y anotarlo. Si sigue sin saberse, es un fallo."""
    # Aqui nadie mas de LIV esta escribiendo: si pone «enviando» es que no se pudo anotar como acabo.
    fila, prueba = dataclasses.replace(fila, op=operaciones.al_abrir(fila.op)), almacen.evidencia(fila.op.id)
    if prueba is None:
        raise control_cad.sin_aclarar(fila)
    if "suelta" in prueba:
        que, sigue = _mira_suelta(dibujo, prueba, not historial.contesto_mal(fila.op.ultimo))
        como = None
    else:
        antes = ev.Foto.leida(prueba["foto"])
        que, como, sigue, _hay = como_queda(dibujo, antes, prueba["ordenes"], fila.op.ultimo.sabido, prueba["mm"], prueba["factor"])
    queda = control_cad.guarda_vista(fila, que, sigue, cuenta(como))
    if queda.ocupa:
        raise control_cad.sin_aclarar(fila)
    return queda


# ───── Las ordenes de una en una (`usar_programa`) ─────


def suelta(dibujo: dict, herramienta: str, datos: dict, que: str, puntos: list, manda, rastro: bool, repite: dict | None = None):
    """Mandar una orden suelta. Se apunta antes, se manda una vez y, si no se sabe como quedo, el dibujo se queda ocupado.
    `repite`: el intento anterior que la persona ha autorizado a repetir. `rastro`: si lo que hace esa orden mueve el contador de cambios del dibujo. Quien llama tiene `autocad.CAD`."""
    def prepara():
        contador, archivo = _de_antes(dibujo)
        return "", {"suelta": True, "contador": contador, "rastro": rastro, "aparte": None if rastro else _aparte(herramienta, datos, archivo)}, archivo

    control_cad.autorizado(dibujo, historial.SUELTA, control_cad.de_suelta(herramienta, datos), repite, lambda: _de_antes(dibujo)[1])
    hecho = lleva(dibujo, lambda: control_cad.Apunte.suelta(dibujo, herramienta, datos, que, puntos, (repite or {}).get("id", "")), prepara, manda)
    apunte, fallo = hecho.apunte, hecho.fallo
    if fallo is None:
        apunte.observa(operaciones.ILEGIBLE)      # AutoCAD dice que esta hecho; nadie lo ha comprobado, y asi se apunta
        return hecho.salida
    if hecho.sabido == operaciones.REVERTIDO:
        apunte.observa(operaciones.ILEGIBLE)
        raise fallo
    corto = not historial.contesto_mal(apunte.op.ultimo)
    vista, sigue = _mira_suelta(dibujo, hecho.prueba, corto)
    apunte.observa(vista, sigue)
    if apunte.op.estado in operaciones.SIN_EFECTO:
        if not corto:
            raise fallo                           # dio un error y no se ve nada: lo que dijo es lo util
        dice = historial.como_quedo(apunte.op)
        fallo = Fallo(dice + " " + control_cad.SI_LO_PIDE, "PLANO_NO_CONSTA", 502)
        fallo.claro = dice
        raise fallo
    porque = "" if corto else (f" AutoCAD contestó con un error ({str(fallo)[:300]}), "
                               + ("pero algo ha cambiado." if vista == operaciones.OTRA_COSA else "y no puedo comprobar si llegó a hacer algo."))
    fallo = control_cad.sin_saber(apunte.op, porque)
    fallo.claro = "No sé si se hizo. Mira el plano y dime si está hecho o no."
    raise fallo


def _de_antes(dibujo: dict) -> tuple[list | None, str]:
    """El contador de cambios y el archivo del dibujo. Si no se pueden leer, se sigue sin ellos: solo sirven para aclarar despues."""
    try:
        contador = list(ev.contador(autocad.pide))
    except Fallo:
        contador = None
    try:
        archivo = next((str(d.get("path") or "") for d in autocad.pide("dwg_list_open_documents").get("documents") or [] if d.get("document_id") == dibujo["id"]), "")
    except Fallo:
        archivo = ""
    return contador, archivo if re.search(r"[\\/]", archivo) else ""


def _sello(ruta: str) -> list | None:
    """Como esta un archivo ahora: su tamano, su fecha y su contenido. Vacio si no existe, None si no se puede saber."""
    try:
        s = os.stat(ruta)
        with open(ruta, "rb") as f:
            return [s.st_size, s.st_mtime_ns, hashlib.file_digest(f, "sha256").hexdigest()]
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        return None


def _variable(nombre: str):
    """Lo que vale una variable de AutoCAD. None si no es de las que se dejan leer."""
    hay = autocad.pide("dwg_get_variables").get("variables")
    vale = {str(k).upper(): v for k, v in hay.items()}.get(nombre) if isinstance(hay, dict) else None
    return None if vale is None or str(vale).startswith("error:") else [vale]


def _aparte(herramienta: str, datos: dict, archivo: str) -> dict | None:
    """Lo que hay que mirar para saber si se hizo una orden que no se nota en el dibujo: su archivo o su variable, como estan
    antes. None si no hay nada que lo demuestre: entonces, si no sale bien, no se sabe."""
    if herramienta in ("dwg_save_drawing", "dwg_export_dxf"):
        suyo = herramienta == "dwg_save_drawing" and not datos.get("output_path")
        ruta = archivo if suyo else str(datos.get("output_path") or "")
        # Solo si se esta mirando el mismo sitio donde escribe AutoCAD: una ruta entera, de una carpeta que se ve.
        if not (os.path.isabs(ruta) and ruta.lower().endswith(".dxf" if herramienta == "dwg_export_dxf" else ".dwg") and os.path.isdir(os.path.dirname(ruta))):
            return None
        sello = _sello(ruta)
        return None if sello is None or suyo and not sello else {"archivo": ruta, "sello": sello}
    if herramienta == "dwg_set_system_variable":
        nombre = str(datos.get("name") or "").upper()
        try:
            vale = _variable(nombre)
        except Fallo:
            vale = None
        return None if vale is None else {"variable": nombre, "vale": vale}
    return None


def _aparte_igual(aparte: dict | None) -> bool | None:
    """Si eso esta como antes de la orden. None si no se puede saber. Que este igual es que no se ve ningun efecto, no que
    conste que no se ejecuto: poner una variable en lo que ya valia tampoco se ve."""
    if not aparte:
        return None
    if "archivo" not in aparte:
        ahora = _variable(aparte["variable"])
        return None if ahora is None else ahora == aparte["vale"]
    ahora, sello = _sello(aparte["archivo"]), aparte["sello"]
    if ahora is None:
        return None
    return ahora[:len(sello)] == sello if sello else not ahora      # los de versiones de antes no llevan el contenido


def _mira_suelta(dibujo: dict, prueba: dict, corto: bool) -> tuple[str, bool]:
    """Que se ve despues de una orden suelta que no salio bien, y si AutoCAD puede seguir con ella. `corto`: si no contesto.
    Que haya contestado con un error no prueba que no hiciera nada, y que el dibujo no cambie solo lo prueba para lo que
    cambia el dibujo: de lo demas se mira su archivo o su variable, y si no los hay, no se sabe."""
    if corto and not autocad.contesta():
        return operaciones.ILEGIBLE, True
    if not prueba["contador"]:
        return operaciones.ILEGIBLE, False
    try:
        autocad.fija(dibujo)
        for vez in range(2 if corto else 1):      # antes de decir que no se hizo, se mira dos veces
            if vez:
                time.sleep(autocad.PAUSA)
            if list(ev.contador(autocad.pide)) != prueba["contador"]:
                return operaciones.OTRA_COSA, False
            igual = True if prueba["rastro"] else _aparte_igual(prueba.get("aparte"))
            if igual is not True:
                return operaciones.ILEGIBLE if igual is None else operaciones.OTRA_COSA, False
    except Fallo:
        return operaciones.ILEGIBLE, False
    return operaciones.SIN_CAMBIOS, False


# ───── Lo que `programas` le deja a este modulo (`programas.Ejecutor`; se lo pone `montaje`) ─────

def para_pedir(herramienta: str, datos: dict) -> dict:
    """Antes de pedir permiso: en que dibujo se va a escribir. Si en el hay un cambio sin aclarar, no se escribe otro encima.
    Abrir otro dibujo, si."""
    with autocad.CAD:
        dibujo = autocad.confirma(herramienta == "dwg_open_drawing")
        if herramienta not in autocad.NO_ESCRIBEN:
            control_cad.libre(dibujo)
            repite = control_cad.si_se_repite(dibujo, historial.SUELTA, control_cad.de_suelta(herramienta, datos), lambda: _de_antes(dibujo)[1])
            if repite:
                return {**dibujo, "repite": repite}
    return dibujo


def manda(herramienta: str, datos: dict, como: str, propuesta: Propuesta | None):
    """Una orden a AutoCAD. Si cambia algo, solo en el dibujo de la propuesta aprobada, y apuntada antes de mandarla."""
    p = programas.POR_ID["autocad"]

    def llama():
        dicho = programas.pide_a("autocad", herramienta, datos)
        if como != "lee" and programas.dice_cerrado(p, dicho):
            raise programas.fallo_cerrado(p, True)
        return dicho

    def una_vez():
        try:
            return llama()
        except Fallo as fallo:
            # Con esta clave su conector no ha llegado a empezar (se ha reiniciado): se fija otra vez y se hace, una sola vez.
            if "TARGET_UNCONFIRMED" not in str(fallo):
                raise
            autocad.fija(suyo)
            return llama()
    with autocad.CAD:
        if como == "lee":
            return llama()
        if propuesta is None or not propuesta.dibujo:
            raise Fallo("En AutoCAD no se cambia nada sin el permiso de la persona.", "AUTOCAD_PERMISO", 403)
        suyo = propuesta.dibujo
        if herramienta == "dwg_open_drawing":
            suyo = {**suyo, "id": ""}             # abrir otro no escribe en el que esta delante
        if herramienta in autocad.NO_ESCRIBEN:
            autocad.fija(suyo)
            return una_vez()
        que, puntos = orden_cad.en_corto(herramienta, datos, como)
        return suelta(suyo, herramienta, datos, que, puntos, una_vez, autocad.deja_rastro(herramienta, datos), suyo.get("repite"))

