"""Lo que ensena cada panel de la ventana.

La ventana tiene una escena por tema: la agenda con su calendario, el correo, los archivos, el PC.
Casi todo lo que pintan llega con el tablero. Aqui esta lo que se pide aparte, al abrir un panel:
el mes de la agenda, dia a dia (con las tareas que vencen en el), el buzon, los contactos, los
proyectos y las reuniones. Sale del disco de este PC y de su servidor de correo y va a la ventana: nada de esto pasa
por el modelo ni se guarda.
"""
from __future__ import annotations

from . import agenda, balance, boletas_vista, busca, buzones, cartera, cobros, contactos, correo, cuaderno, despacho, estante, gente, monday, monday_areas, pedidos, programas, proyectos, reuniones_vista, tareas
from .errores import Fallo

DE_UNA = 25                      # correos que trae la ventana de una vez
ABIERTO = "[La persona ha abierto en la ventana el correo"


def datos(dato: dict) -> dict:
    """Lo que pide un panel. `cual` dice cual: «agenda» (con `anio` y `mes`), «correo», «contactos»,
    «proyectos» o «reuniones» (con `n`, el que la ventana tiene elegido, y `visto`, lo ultimo que supo de LIV)."""
    cual = str(dato.get("cual") or "")
    if cual == "agenda":
        # Con las citas del mes van las tareas que vencen en el: el calendario ensena las dos cosas.
        return {"mes": agenda.del_mes(dato.get("anio"), dato.get("mes")), "balance": balance.breve(),
                "tareas": tareas.del_mes(dato.get("anio"), dato.get("mes"))}
    if cual == "semana":
        # La misma agenda por horas: las citas, las tareas y las entregas de esos siete dias, y lo que lleva en Monday.
        semana = agenda.de_la_semana(dato.get("dia"))
        dias = list(semana["dias"])
        return {**semana, "tareas": tareas.entre(dias[0], dias[-1]), "entregas": proyectos.entregas(dias[0], dias[-1]),
                "mio": monday_areas.mio() if monday.conectado() else None}
    if cual == "busca":
        estante.calienta()
        return {"hay": busca.busca(dato.get("texto"), str(dato.get("solo") or ""))}
    if cual == "conexiones":
        return programas.panel()
    if cual == "monday":
        return monday.panel(dato.get("ver_persona"), dato.get("ver_agente"))
    if cual == "correo":
        cuenta = correo.estado()
        if not cuenta["puesta"]:
            return {"cuenta": cuenta, "lista": None, "abierto": None}
        if dato.get("de_antemano"):
            # Las otras carpetas, traidas antes de que las pida: asi cambiar de una a otra es inmediato.
            return {"de_antemano": correo.de_antemano(_su_sitio(dato, "de_antemano"), DE_UNA)}
        if dato.get("abre") is not None:
            # Un clic en un correo de la lista: se baja y se ensena. No se marca como leido.
            # `ya`: de uno grande, el texto enseguida. `resto`: lo que faltaba, si aun se esta mirando ese.
            if dato.get("resto") is True:
                if not correo.completa(dato.get("abre"), str(dato.get("carpeta") or "")):
                    return {"abierto": None, "otro": True}
            else:
                correo.lee(dato.get("abre"), str(dato.get("carpeta") or ""), ya=dato.get("ya") is True)
            visto = correo.visto()
            if visto["lista"] is None:            # lo ha abierto LIV sin que nadie mirase antes el buzon
                correo.mira(str(dato.get("carpeta") or ""), cuantos=DE_UNA, tope_max=correo.LISTA_VENTANA)
            elif visto["lista"]["cuenta"] != visto["abierto"]["cuenta"]:       # al lado, la lista de su misma cuenta
                correo.mira(buzones.marca(visto["abierto"]["cuenta"], ""), cuantos=DE_UNA, tope_max=correo.LISTA_VENTANA)
        elif dato.get("sitio") or dato.get("refresca") or dato.get("cuenta") or correo.visto()["lista"] is None:
            # Otra carpeta (recibidos, enviados, borradores), mas correos de la misma o los que hayan llegado.
            correo.mira(_su_sitio(dato, "sitio"), cuantos=dato.get("cuantos") or DE_UNA, tope_max=correo.LISTA_VENTANA)
        visto, cuenta = correo.visto(), correo.estado()
        # Con el correo abierto va quien lo escribe y si ya es un contacto: la ventana ofrece guardarlo.
        return {"cuenta": cuenta, **visto, "remitente": contactos.remitente(visto.get("abierto")),
                "pago": cobros.del_abierto(visto.get("abierto")), "pagos": cobros.pendientes(),
                "pedido": pedidos.del_abierto(visto.get("abierto")), "pedidos": pedidos.pendientes(),
                "gente": contactos.para_escribir(), "proyecto": despacho.del_abierto(visto.get("abierto")), "proyectos": despacho.lista(), "obras": despacho.elegibles()}
    if cual == "contactos":
        return gente.panel()
    if cual == "proyectos":
        return cartera.finanzas(dato["finanzas"]) if dato.get("finanzas") is not None else cartera.panel(dato.get("n"), dato.get("visto"))
    if cual == "cuaderno":
        return cuaderno.panel(dato.get("n"), dato.get("visto"))
    if cual == "boletas":
        return boletas_vista.panel(str(dato.get("mes") or ""), dato.get("anio"), dato.get("filtro"))
    if cual == "reuniones":
        return reuniones_vista.panel(dato.get("n"), dato.get("visto"))
    raise Fallo("Ese panel no tiene datos aparte.", "ESCENA", 400)


def repasa(dato: dict) -> dict:
    """La carpeta que se esta mirando, puesta al dia. Sin correo puesto no hay nada que mirar."""
    if not correo.estado()["puesta"]:
        return {"lista": None}
    if dato.get("adelanta") is not None:          # los de la lista, para que al pulsarlos ya esten
        return {"adelantados": correo.adelanta(dato["adelanta"], str(dato.get("carpeta") or ""))}
    return {"lista": correo.repasa(_su_sitio(dato, "sitio"), dato.get("cuantos") or DE_UNA)}


def _su_sitio(dato: dict, que: str) -> str:
    """La carpeta que pide la ventana, con su cuenta: la que dice, la que tiene delante o la primera. Es solo para mirar."""
    sitio = str(dato.get(que) or "")
    if not buzones.varias() or buzones.separa(sitio)[0]:
        return sitio
    cual = dato.get("cuenta") or (correo.visto()["lista"] or {}).get("cuenta") or correo.cuenta()["direccion"]
    return buzones.marca(buzones.exige(cual)["direccion"], sitio)


def nota_de_abierto(vista: dict) -> str:
    """Lo que se le cuenta al modelo cuando la persona abre un correo con un clic: solo cual es,
    nada de lo que dice. Asi «contesta a este» tiene a que referirse."""
    abierto = vista.get("abierto") or {}
    return f"{ABIERTO} n.º {abierto.get('n')} de «{abierto.get('carpeta')}». Si habla de «este correo», es ese.]"
