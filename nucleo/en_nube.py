"""Lo que cambia cuando LIV vive en un servidor y no en el PC (LIV_SERVIDOR=1, instalar/servidor.sh).

Alli no hay Windows, ni pantalla, ni programas, ni las carpetas de la persona: lo que necesita eso no se ofrece ni se puede pedir.
Las dos listas son de lo que SI vale. Una herramienta o una ruta nueva no llega al servidor hasta que alguien la apunte aqui: es la
puerta que da a internet, y olvidarse de cerrar algo seria peor que olvidarse de abrirlo.
"""
from __future__ import annotations

from . import lugar
from .errores import Fallo

HERRAMIENTAS = frozenset("""
recordar olvidar avisar avisos_puestos quitar_aviso habilidad guardar_habilidad borrar_habilidad cambiar_caracter tiempo_que_hace encargar encargos
pensar_a_fondo lo_hablado borrar_lo_hablado rutina rutinas correo leer_correo enviar_correo guardar_borrador agenda apuntar_cita cambiar_cita borrar_cita
enviar_cita tareas apuntar_tarea cambiar_tarea borrar_tarea contactos apuntar_contacto cambiar_contacto borrar_contacto proyectos apuntar_proyecto
cambiar_proyecto anotar_proyecto borrar_proyecto reuniones usar_acta programas usar_programa leer_pagina mostrar monday monday_anotar monday_agente
monday_responder consumo mirar_web resumen_y_avisos registrar_pago pedido_de_correo repartir entregas apuntar_entrega pagos lo_aprendido al_pc ordenar_chats membrete
""".split())

RUTAS = frozenset("""
turno permiso permiso_corrige permiso_borrador permiso_imagen sesion aclara otra_vez voz voz_navegador velocidad voz_trabajo voz_clave voz_voces voz_elige voz_tono voz_quita voz_consumo voz_prueba di
taller trabajos trabajo_abre trabajo taller_imagen fluida_pase fluida_apunta estado tablero escena tiempo_busca tiempo_pon tiempo_quita pulso para
mientras calla modo clave quita_clave correo_pon correo_quita correo_empresa correo_avisa correo_repasa correo_imagen correo_metida correo_remota correo_borra correo_envia correo_antes correo_bandeja correo_firma
correo_firma_ve membrete membrete_ve modelo nueva rutina_quita balance tarea contacto proyecto conexion monday monday_tabla monday_archivo monday_guia conexion_imagen reunion oido
encargo_para topes cobros pedidos iniciativa aprende programa nube
""".split())

SOLO_AQUI = ("al_pc",)                   # las que en el PC no tienen sentido: alli se hace, no se pide
# De los botones que comparten ruta, los que alli no tienen con que.
CLASES = ("remoto",)                     # los programas a los que se llega por internet
VERSION = ("", "mira", "copia", "instala")        # del apartado de la version. Poner la nueva, si: siempre es una comprobada
REUNION_NO = ("empieza", "sube", "termina", "transcribe", "motor", "word")        # grabar, pasar a texto y dejar un Word en una carpeta

ES = ("Ahora mismo no estás en su PC: estás en su servidor, encendida siempre, y te habla desde la tablet o el navegador. Desde aquí llegas a su "
      "Monday, su correo, su agenda, sus tareas, contactos, proyectos y actas, e internet. A su PC no llegas: ni a sus carpetas, ni a AutoCAD, Revit, "
      "SketchUp u Office. Si te pide algo de eso, déjaselo pedido a su PC con `al_pc`, sin preguntarle si quiere: lo hace la LIV de allí en cuanto esté encendido y "
      "abierta. No está hecho hasta que su PC lo diga.")
SOLO_PC = "Eso se hace en la LIV de tu PC: aquí, en el servidor, no están tus carpetas ni tus programas. Puedes dejárselo pedido en «Trabajar», con «Pedir a mi PC»."


def quedan(catalogo) -> tuple:
    """De esas herramientas, las que valen donde esta LIV. Las que solo devuelven lo suyo a quien las pidio (un acta) valen siempre."""
    return tuple(h for h in catalogo if h.entrega or h.nombre in HERRAMIENTAS) if lugar.nube() else tuple(h for h in catalogo if h.nombre not in SOLO_AQUI)


def ofrece(p) -> bool:
    """Si ese programa se puede usar desde aqui."""
    return not lugar.nube() or p.clase in CLASES


def deja(ruta: str, dato: dict) -> None:
    """Si lo que pide la ventana se puede hacer aqui."""
    if not lugar.nube():
        return
    if ruta not in RUTAS or ruta == "programa" and str(dato.get("que") or "") not in VERSION or ruta == "reunion" and any(x in dato for x in REUNION_NO):
        raise Fallo(SOLO_PC, "SOLO_EN_EL_PC", 409)
    if ruta == "modo" and dato.get("modo") == "local":
        raise Fallo("En el servidor no hay motores de voz: elige una de las otras dos.", "SOLO_EN_EL_PC", 409)
