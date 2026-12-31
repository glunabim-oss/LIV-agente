"""Arranca la LIV del servidor: encendida siempre, sin ventana ni PC. La pone en marcha instalar/servidor.sh.

  liv_nube.py            la LIV, detras de Caddy, que pone el HTTPS
  liv_nube.py codigo     un codigo para dar de alta la tablet (o el PC, con «codigo pc»), por si te quedas fuera
  liv_nube.py aparatos   quien puede entrar

Hace con su propio latido lo que en el PC marca la ventana, y se pone al dia sola en cuanto hay una version que ha pasado todas sus
comprobaciones y nadie la esta usando. Si la nueva no arranca, instalar/cambia.py deja la de antes.
"""
from __future__ import annotations

import os
import queue
import signal
import sys
import threading
import time

os.environ["LIV_SERVIDOR"] = "1"

from nucleo import (VERSION, actualiza, aparatos, averias, cierre, copia, correo, ejecuta_correo, empuja, enlace, gemela, llegada, lugar, montaje, nube, pedidos,  # noqa: E402
                    personalidad, unica)
from nucleo.errores import Fallo                  # noqa: E402
from nucleo.porton import PuertaNube, sin_tocar              # noqa: E402
from nucleo.servidor import Liv, Servidor         # noqa: E402

PUERTO = 47831
LATIDO = 5.0                    # segundos
SIN_VENTANA = 12.0              # segundos sin que ninguna ventana pregunte para latir por su cuenta
NADIE = 5 * 60.0                # segundos sin que la persona haga nada en ninguna ventana para ponerse al dia: reiniciarse pide otra vez el PIN


class SinMotores:
    """La voz y el oido del servidor: la de ElevenLabs si hay clave, y si no habla y escucha el navegador."""

    def oye(self, audio: bytes) -> str:
        raise Fallo("En el servidor no hay oído propio. Escríbeme, o usa la conversación en línea.", "SIN_OIDO", 409)

    def di(self, texto: str):
        from nucleo import vozpro
        from nucleo.habla import nombra
        return vozpro.di(nombra(texto))

    def estado(self) -> dict:
        return {"voz": {"instalada": False, "viva": False, "donde": "", "porque": "", "cargando": False, "justa": False, "reposo": False, "sitio": None},
                "oido": {"listo": False, "porque": "", "cual": "", "donde": ""}}

    def calienta(self) -> None:
        pass

    cierra = recarga = calienta


def _late(liv: Liv) -> None:
    """Lo que marca la ventana del PC cada segundo y medio, cuando no hay ninguna abierta. Lo que descubre se guarda para decirlo."""
    if time.monotonic() - liv.pulso < SIN_VENTANA and liv.pulso:
        return
    liv.cuida()
    liv.descubre()
    liv.apunta_encargos()
    liv.retoma.por_registrar()


def _sin_usar(liv: Liv) -> float:
    """Segundos desde que la persona hizo algo en alguna ventana."""
    return min(sin_tocar(), time.monotonic() - liv.tocada if liv.tocada else float("inf"))


def _al_dia(liv: Liv, vez: list) -> bool:
    """Cada pocos minutos se mira si hay otra version, la use alguien o no: asi la ventana ofrece «Actualizar». Si nadie la esta usando,
    se pone sola. True si hay que reiniciar para ponerla. `vez`: cuando se miro, y si desde entonces ya se intento poner."""
    ahora = time.monotonic()

    def quieta() -> bool:
        return _sin_usar(liv) >= NADIE and not liv.ocupada()
    if actualiza.espera() is True:                 # la ha pedido la persona: en cuanto acabe lo que haya
        return cierre.cierra(actualiza.libre)
    if not actualiza.se_puede():
        return False
    if not vez[0] or ahora - vez[0] >= actualiza.CADA:
        vez[:] = [ahora, False]                    # tambien si falla: no se insiste antes
        actualiza.mira()
    if vez[1] or actualiza.hay() is None or not quieta():
        return False
    if not actualiza.preparada():
        vez[1] = True
        actualiza.prepara()
        vez[1] = False
    # Bajarla lleva un rato, y en el puede haber vuelto alguien: se mira otra vez al cerrar. Si no, se queda preparada.
    return cierre.cierra(lambda: quieta() and actualiza.libre())


def main() -> int:
    direccion = (os.environ.get("LIV_DIRECCION") or "").rstrip("/")
    if not direccion.startswith("https://") and not direccion.startswith("http://127.0.0.1"):
        print("Falta LIV_DIRECCION: la direccion https:// por la que se entra. La pone instalar/servidor.sh.", flush=True)
        return 2
    if not unica.coge():
        print("LIV ya esta en marcha en este servidor.", flush=True)
        return 0
    zona = lugar.ajustes().get("zona")
    if zona and hasattr(time, "tzset"):
        os.environ["TZ"] = str(zona)
        time.tzset()
    gemela.recoge()
    recuperada = copia.pon_pendiente()
    for d in lugar.revisa():
        print(f"Ojo: el archivo con {d['que']} esta danado. El original esta en {lugar.DANADOS}", flush=True)
    averias.vigila()
    personalidad.siembra()
    enlace.arranca()
    montaje.monta()
    liv = Liv(sentidos=SinMotores())
    if recuperada:
        liv.decir.append(recuperada)
    # systemd avisa a LIV y a quien la abrio, asi que la senal llega repetida. Si la segunda corta a la primera dentro de salir.set(),
    # se queda esperandose a si misma. Una SimpleQueue si se puede usar desde una senal; quien toca salir es otro hilo.
    avisos: queue.SimpleQueue = queue.SimpleQueue()
    threading.Thread(target=lambda: (avisos.get(), liv.salir.set()), daemon=True, name="liv-salir").start()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: avisos.put(None))
    PuertaNube.direccion = direccion
    servidor = Servidor(liv, int(os.environ.get("LIV_PUERTO") or PUERTO), PuertaNube)
    threading.Thread(target=servidor.serve_forever, daemon=True, name="liv-servidor").start()
    threading.Thread(target=nube.calienta, daemon=True, name="liv-nube").start()
    # Con el PC encendido, los pagos y los pedidos que llegan por correo los mira el: aqui solo se asoma.
    threading.Thread(target=correo.ronda, args=(liv.salir,), daemon=True, name="liv-correo",
                     kwargs={"y_luego": lambda: ejecuta_correo.ronda(lambda: pedidos.ronda() if gemela.me_toca() else None),
                             "llegan": llegada.mira, "avisa": lambda hay: llegada.cuenta(hay, gemela.me_toca(), empuja.correo), "cada_poco": llegada.CADA}).start()
    threading.Thread(target=empuja.ronda, args=(liv.salir, lambda: _sin_usar(liv)), daemon=True, name="liv-avisos").start()
    print(f"LIV {VERSION} en marcha en el servidor.", flush=True)
    try:
        dicho = actualiza.ha_arrancado()
        if dicho:
            liv.decir.append(dicho)
    except Exception as exc:                      # noqa: BLE001
        averias.de_fondo(exc, "version y copia")
    vez: list = [0.0, False]
    while not liv.salir.wait(LATIDO):
        for que, hace in (("latido", lambda: _late(liv)), ("version y copia", lambda: _al_dia(liv, vez))):
            try:
                if hace():
                    liv.reinicia = True
                    liv.salir.set()
            except Exception as exc:              # noqa: BLE001 - lo de fondo no tumba el servidor
                averias.de_fondo(exc, que)
    servidor.shutdown()
    liv.retoma.por_registrar()
    unica.suelta()
    return actualiza.REINICIA if liv.reinicia else 0


def codigo(clase: str) -> int:
    dato = aparatos.codigo(clase)
    donde = os.environ.get("LIV_DIRECCION") or "la direccion de tu servidor"
    if clase == "pc":
        print(f"\n  En la LIV de tu PC: Ajustes, Nube.\n  Direccion: {donde}\n  Codigo:    {dato['codigo']}\n")
    else:
        print(f"\n  En la tablet, abre:  {donde}\n  y pon este codigo:   {dato['codigo']}\n")
    print(f"  Vale una vez y durante {dato['minutos']} minutos.\n")
    return 0


if __name__ == "__main__":
    pide = sys.argv[1:]
    try:
        if pide[:1] == ["codigo"]:
            sys.exit(codigo("pc" if pide[1:2] == ["pc"] else "ventana"))
        if pide[:1] == ["aparatos"]:
            for a in aparatos.lista():
                print(f"  {a['nombre']} ({'PC' if a['clase'] == 'pc' else 'ventana'})" + (" - ya no puede entrar" if a["parado"] else ""))
            sys.exit(0)
    except Fallo as fallo:
        print(fallo)
        sys.exit(1)
    sys.exit(main())
