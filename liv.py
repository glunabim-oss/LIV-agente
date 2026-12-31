"""Arranca LIV: el servidor local, la tecla de llamada, la voz y la ventana."""
from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser

from nucleo import VERSION, actualiza, averias, cierre, cofre, conectores, copia, correo, ejecuta_correo, enlace, gemela, instala, limpia, llegada, lugar, montaje, nube, pc, pedidos, personalidad, programas, tareas, tecla, unica, ventana, vozpro
from nucleo.errores import Fallo
from nucleo.servidor import Liv, Servidor

SIN_CONSOLA = bool(os.environ.get("LIV_SIN_CONSOLA"))       # la abre LIV.exe, el del instalador: nadie ve lo que se escribe aqui
SIN_VENTANA = 150          # segundos sin noticias de la ventana para darla por cerrada
# Lo que la ventana cuenta de su permiso de microfono.
MICRO = {"granted": "El microfono ya esta permitido en la ventana.",
         "prompt": "La ventana pedira permiso para usar el microfono la primera vez.",
         "denied": "El microfono esta bloqueado en la ventana: se permite en el candado, arriba a la izquierda."}


def main() -> int:
    for salida in (sys.stdout, sys.stderr):       # una consola que no pinta tildes no tumba LIV
        try:
            salida.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    # Antes que nada: si ya hay una LIV abierta, la segunda le quitaria la voz y se pisarian los datos.
    if not unica.coge():
        print("LIV ya estaba abierta. La pongo delante...", flush=True)
        como = unica.llama()
        if como == "viene":
            return 0
        if como == "nada":
            print("La LIV que esta abierta no contesta.", flush=True)
            if not SIN_CONSOLA:
                print("Cierra su ventana negra y vuelve a abrir INICIAR_LIV.cmd.", flush=True)
                time.sleep(25)
                return 0
            if not ventana.pregunta("LIV ya está abierta, pero no contesta.\n\n¿La cierro y la abro otra vez?") or not unica.cierra_colgada():
                return 0
    gemela.recoge()                               # lo que se corto a medio llegar del servidor, antes de leer nada
    recuperada = copia.pon_pendiente()            # si se eligio recuperar una copia, antes de leer nada
    for d in lugar.revisa():                      # un archivo roto se sabe ahora, no al ir a escribir en el
        print(f"Ojo: el archivo con {d['que']} esta danado. El original esta guardado en {lugar.DANADOS}")
    # Antes de cargar nada: los motores que quedaron vivos de otras veces ocupan la
    # tarjeta y hacen que la voz no quepa.
    viejos = limpia.huerfanos()
    if viejos:
        print(f"He cerrado {viejos} motor(es) de voz que quedaron abiertos de antes.")
    averias.vigila()                              # lo que se rompa en un hilo, apuntado
    for ruta in (lugar.CLAVE, lugar.CLAVE_VOZ):    # las que guardo una version anterior, sin cifrar
        if cofre.asegura(ruta):
            print("He cifrado una clave que estaba guardada sin cifrar.")
    personalidad.siembra()                        # deja a la vista el archivo del caracter
    try:
        if vozpro.asienta():                      # la voz de la casa, si no se eligio otra a mano
            print(f"LIV habla con su voz ({vozpro.CASA['nombre']}).")
        # Si esa voz tiene recargo de creditos, que se sepa. Aparte: no retrasa la ventana.
        threading.Thread(target=vozpro.mira_casa, daemon=True, name="liv-voz-casa").start()
    except Exception:                             # noqa: BLE001
        pass
    # Los conectores (MCP) arrancan aparte: uno lento no retrasa la ventana.
    try:
        tareas.ordena_viejas()                  # una sola vez: el titulo corto y el desglose en la nota
    except Fallo:
        pass                                    # el disco no deja: se quedan como estaban
    threading.Thread(target=conectores.ACTIVOS.arranca, daemon=True, name="liv-mcp").start()
    enlace.arranca()                              # si comparte sus datos con un servidor: que numeros usa cada uno
    montaje.monta()                               # quien controla cada programa: antes de que nadie pueda pedir nada
    liv = Liv()
    if recuperada:
        liv.decir.append(recuperada)
    servidor = Servidor.en_casa(liv)             # misma direccion cada vez: el microfono queda permitido
    threading.Thread(target=servidor.serve_forever, daemon=True, name="liv-servidor").start()

    def llamada():
        liv.llamada.set()
        pc.al_frente("LIV")
    tecla.pon(llamada)
    try:
        # El paquete de Claude, cargado antes de la primera frase y sin retrasar la ventana.
        threading.Thread(target=nube.calienta, daemon=True, name="liv-nube").start()
        # Y una mirada a la bandeja de entrada, si hay cuenta puesta: la ventana dice si hay correo nuevo.
        threading.Thread(target=correo.ronda, args=(liv.salir,), kwargs={"y_luego": lambda: ejecuta_correo.ronda(lambda: pedidos.ronda() if gemela.me_toca() else None),
                         "llegan": llegada.mira, "avisa": lambda hay: llegada.cuenta(hay, gemela.me_toca()), "cada_poco": llegada.CADA}, daemon=True, name="liv-correo").start()
        en_comun = threading.Thread(target=enlace.ronda, args=(liv.salir, liv.de_la_tablet), daemon=True, name="liv-enlace")
        en_comun.start()
        liv.sentidos.calienta()                 # la voz tarda en cargar: que no lo pague la primera frase
    except Exception:                             # noqa: BLE001
        pass
    proceso = ventana.abre(servidor.enlace, lugar.VENTANA)
    print(f"LIV {VERSION} en marcha.")
    # Solo si se ha elegido oir y hablar con los motores de este PC: si falta el
    # oido, se instala solo, con la ventana ya abierta. En linea no se instala nada.
    try:
        if lugar.modo() == "local":
            instala.automatica(liv.sentidos.cierra, liv.sentidos.recarga,
                               lambda texto: print(texto, flush=True))
    except Exception as exc:                      # noqa: BLE001
        print(f"No he podido empezar la instalacion del oido: {exc!r}")
    if proceso is None:
        # No se imprime el enlace con su clave salvo que no quede otra.
        print("No encuentro Edge ni Chrome. Abre esta direccion en tu navegador:")
        print(servidor.enlace)
        if SIN_CONSOLA:
            webbrowser.open(servidor.enlace)
    else:
        print("Esta ventana negra puede quedarse minimizada. Para cerrar LIV, usa «cerrar».")
        ventana.minimiza_consola()
    fuera = False                                 # la cierra el instalador, no la persona: su ventana tambien
    marca = 0                                     # las veces que se ha intentado ponerle su nombre en la barra de tareas; -1, puesto
    grande = 0                                    # igual, para abrirla a pantalla completa
    vista, micro, vigia = False, "", ventana.Vigia(proceso, servidor.enlace, lugar.VENTANA)
    try:
        while not liv.salir.wait(timeout=1):
            if unica.llaman():                    # la han vuelto a abrir: su ventana, delante; y si se cerro, otra
                fresca = liv.pulso and time.monotonic() - liv.pulso < 6
                if not (fresca and pc.al_frente("LIV")) and not (fresca and not pc.WINDOWS):
                    liv.pulso, marca, grande = time.monotonic(), 0, 0
                    liv.pestillo.echa()           # ventana nueva: si hay PIN, se pide
                    vigia = ventana.Vigia(ventana.abre(servidor.enlace, lugar.VENTANA), servidor.enlace, lugar.VENTANA)
            if actualiza.espera() and cierre.cierra(actualiza.libre):      # pidio la version nueva trabajando, y ya ha acabado
                liv.reinicia = True
                break
            if unica.piden_cerrar() and cierre.cierra(lambda: not liv.ocupada() and actualiza.libre()):
                print("El instalador pide que me cierre.", flush=True)
                fuera = True
                break
            if 0 <= grande < 90:                  # un PC lento, la primera vez, tarda en ensenarla
                grande = -1 if ventana.llena() else grande + 1
            if vista and 0 <= marca < 15:
                marca = -1 if ventana.marca() else marca + 1
            if liv.pulso and not vista:
                vista = True
                print("La ventana de LIV esta abierta y responde.", flush=True)
                try:
                    dicho = actualiza.ha_arrancado()       # la version recien puesta se da por buena
                    if dicho:
                        liv.decir.append(dicho)
                except Exception:                 # noqa: BLE001
                    pass
            elif not vista:
                aviso = vigia.mira()
                if aviso:
                    print(aviso, flush=True)
            if liv.micro and liv.micro != micro:
                micro = liv.micro
                print(MICRO.get(micro, ""), flush=True)
            # La ventana da señales cada segundo y medio. Si deja de darlas, se cerro.
            if liv.pulso and time.monotonic() - liv.pulso > SIN_VENTANA:
                break
    except KeyboardInterrupt:
        pass
    liv.salir.set()
    enlace.ya()                                   # lo ultimo, al servidor, antes de cerrar
    en_comun.join(12)
    if liv.reinicia or fuera:
        ventana.despide(vigia.proceso)
    tecla.quita()
    try:
        liv.sentidos.cierra()
    except Exception:                             # noqa: BLE001
        pass
    try:
        conectores.ACTIVOS.cierra()
        programas.cierra()
    except Exception:                             # noqa: BLE001
        pass
    servidor.shutdown()
    liv.retoma.por_registrar()                           # lo que acabo y el disco no dejo escribir: el ultimo intento
    return actualiza.REINICIA if liv.reinicia else 0


if __name__ == "__main__":
    sys.exit(main())
