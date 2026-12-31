"""La puerta entre la pantalla y el agente. Solo escucha en este PC.

Dos clases de respuesta: las normales, que contestan y acaban, y los turnos, que
van contando lo que pasa linea a linea mientras pasa (texto, acciones, audio).

Lo que protege la puerta: solo atiende a 127.0.0.1, solo a quien trae la clave
de la ventana —que viaja en la direccion, tras la almohadilla, y nunca llega al
servidor en una peticion de pagina—, y solo sirve los archivos de una lista.
"""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (MOVIL, TRAE, VERSION, actualiza, agenda, aprendido, aprueba_acta, averias, avisos, balance, boletas_vista, cartera, cobros, conectores, consultas, control, copia, copia_plano, correo, cuaderno, declara, despacho, diario,
               ejecuta_boleta, ejecuta_correo, en_nube, encargos, enlace, entrega, escenas, estante, fluida, formatos, gemela, gente, graba_reunion, habilidades, historial, informes, iniciativa, instala, lugar, maquetas, maquina, membrete, monday,
               monday_agentes, monday_guia, monday_proyectos, monday_tablero, montaje, nube, obra_chats, ofertas, oye, papel, para_pc, pc, papelera, pedidos, pestillo, porcobrar, previa, procesa_reunion, procesos, programas, proyectos, recados, respuestas, reunion, reuniones,
               reuniones_vista, rutinas, sin_contestar, tablero, taller, tareas, tecla, tiempo, vista_plano, vozpro)
from .coordinador import Coordinador
from .errores import Fallo
from . import buzones, cierre, habla, hilo, llegada, remite, trabajos, trabajos_vista, turno
from .habla import nombra, sin_marcas

WEB = Path(__file__).resolve().parent.parent / "ui"
ARCHIVOS = {
    "/": ("index.html", "text/html"), "/cara.css": ("cara.css", "text/css"),
    "/cara.js": ("cara.js", "text/javascript"), "/oido.js": ("oido.js", "text/javascript"),
    "/puente.js": ("puente.js", "text/javascript"), "/tablero.js": ("tablero.js", "text/javascript"), "/equipo.js": ("equipo.js", "text/javascript"),
    "/escenas.js": ("escenas.js", "text/javascript"), "/tareas.js": ("tareas.js", "text/javascript"),
    "/carta.js": ("carta.js", "text/javascript"), "/programa.js": ("programa.js", "text/javascript"), "/nube.js": ("nube.js", "text/javascript"), "/pestillo.js": ("pestillo.js", "text/javascript"), "/vela.js": ("vela.js", "text/javascript"),
    "/parte.js": ("parte.js", "text/javascript"), "/cita.js": ("cita.js", "text/javascript"), "/atenta.js": ("atenta.js", "text/javascript"),
    "/gasto.js": ("gasto.js", "text/javascript"), "/aprende.js": ("aprende.js", "text/javascript"), "/maqueta.js": ("maqueta.js", "text/javascript"), "/papel.js": ("papel.js", "text/javascript"), "/cuenta.js": ("cuenta.js", "text/javascript"), "/previa.js": ("previa.js", "text/javascript"), "/cielo.js": ("cielo.js", "text/javascript"), "/cobro.js": ("cobro.js", "text/javascript"), "/pedido.js": ("pedido.js", "text/javascript"),
    # Las reuniones: grabarlas con el microfono de la ventana, y su panel.
    "/graba.js": ("graba.js", "text/javascript"), "/reuniones.js": ("reuniones.js", "text/javascript"),
    # Las conexiones con los programas de la persona, y su panel.
    "/conexiones.js": ("conexiones.js", "text/javascript"),
    # Lo que escribe, con su formato; y el sitio de trabajo: el programa y las imagenes que se le mandan.
    "/sonido.js": ("sonido.js", "text/javascript"),
    "/archivos.js": ("archivos.js", "text/javascript"),
    # Los logos de los programas que se conectan: son de sus duenos, y solo dicen cual es cual.
    **{f"/logo-{cual}": (f"logo-{cual}", "image/svg+xml" if cual.endswith("svg") else "image/png") for cual in
       ("revit.svg", "autocad.svg", "sketchup.svg", "blender.svg", "gmail.svg", "calendar.svg", "whatsapp.svg", "opera.svg",
        "monday.png", "dalux.png", "bimcollab.png", "cype.png", "openbim.png")},
    "/cuaderno.js": ("cuaderno.js", "text/javascript"), "/boletas.js": ("boletas.js", "text/javascript"), "/monday.js": ("monday.js", "text/javascript"), "/sistema.js": ("sistema.js", "text/javascript"), "/cambios.js": ("cambios.js", "text/javascript"), "/tablon.js": ("tablon.js", "text/javascript"),
    # Las peticiones, las tarjetas que esperan un clic, y seguir donde se estaba si se recarga o se corta.
    "/red.js": ("red.js", "text/javascript"), "/permisos.js": ("permisos.js", "text/javascript"), "/corrige.js": ("corrige.js", "text/javascript"), "/sesion.js": ("sesion.js", "text/javascript"),
    # Los ajustes, la cuenta de correo y su firma, lo que se adjunta, y como oye y habla.
    "/ajustes.js": ("ajustes.js", "text/javascript"), "/buzon.js": ("buzon.js", "text/javascript"), "/adjuntos.js": ("adjuntos.js", "text/javascript"), "/voces.js": ("voces.js", "text/javascript"),
    "/formato.js": ("formato.js", "text/javascript"), "/taller.js": ("taller.js", "text/javascript"), "/para_pc.js": ("para_pc.js", "text/javascript"), "/avisa.js": ("avisa.js", "text/javascript"), "/ahora.js": ("ahora.js", "text/javascript"), "/planos.js": ("planos.js", "text/javascript"), "/compara.js": ("compara.js", "text/javascript"), "/informe.js": ("informe.js", "text/javascript"), "/trabajos.js": ("trabajos.js", "text/javascript"),
    # El oido en directo de la conversacion fluida, y su microfono.
    "/escucha.js": ("escucha.js", "text/javascript"), "/escucha-entra.js": ("escucha-entra.js", "text/javascript"),
    "/rostro.jpg": ("rostro.jpg", "image/jpeg"), "/cerrados.jpg": ("cerrados.jpg", "image/jpeg"),
    "/boca1.jpg": ("boca1.jpg", "image/jpeg"), "/boca2.jpg": ("boca2.jpg", "image/jpeg"),
    # El busto sobre el que va la cara, su relieve (para que la cabeza gire) y su silueta.
    "/busto.jpg": ("busto.jpg", "image/jpeg"), "/relieve.png": ("relieve.png", "image/png"),
    "/silueta.png": ("silueta.png", "image/png"),
    "/icono-liv.svg": ("icono-liv.svg", "image/svg+xml"), "/nombre-liv.svg": ("nombre-liv.svg", "image/svg+xml"),
    # La marca de GELA Engineering Lab (la cabecera) y los trazos de plano de detras del retrato.
    "/gela.svg": ("gela.svg", "image/svg+xml"), "/plano.svg": ("plano.svg", "image/svg+xml"),
    # La letra de la ventana donde no hay Segoe UI (Selawik, con licencia abierta): viaja con LIV, no se pide a internet.
    "/selawik-400.woff2": ("selawik-400.woff2", "font/woff2"),
    "/selawik-600.woff2": ("selawik-600.woff2", "font/woff2"),
    "/selawik-700.woff2": ("selawik-700.woff2", "font/woff2"),
    "/atuendo.png": ("atuendo.png", "image/png"),
    # LIV en video (ui/video.js): un clip por cada cosa que hace, sacados de su dibujo.
    "/video.js": ("video.js", "text/javascript"),
    "/celular.js": ("celular.js", "text/javascript"),      # la ventana de un telefono: el teclado, volver y lo que cabe
    "/celular.css": ("celular.css", "text/css"),
    "/menu.js": ("menu.js", "text/javascript"),            # el boton derecho
    "/marco.js": ("marco.js", "text/javascript"),          # el buscador, la frase de su columna y las pestanas
    "/elige.js": ("elige.js", "text/javascript"),          # que tablero de Monday, y cuales se ocultan
    "/empresas.js": ("empresas.js", "text/javascript"),    # los proyectos, separados por empresa
    "/cartera.js": ("cartera.js", "text/javascript"),      # los proyectos, en lista y uno entero
    "/entregado.js": ("entregado.js", "text/javascript"),  # y lo que se ha entregado de cada uno
    "/antes.js": ("antes.js", "text/javascript"),          # lo que conviene mirar antes de enviar un correo
    "/gente.js": ("gente.js", "text/javascript"),          # los contactos, en lista y uno entero
    "/semana.js": ("semana.js", "text/javascript"),        # la agenda por horas
    "/modulos.css": ("modulos.css", "text/css; charset=utf-8"),
    "/tinta.js": ("tinta.js", "text/javascript"),          # y como tinta de luz, para quien no la quiere ver como persona
    "/pantalla.js": ("pantalla.js", "text/javascript"),    # siempre a pantalla completa en tablet y celular
    "/clip-espera.webm": ("clip-espera.webm", "video/webm"), "/clip-oye.webm": ("clip-oye.webm", "video/webm"),
    "/clip-piensa.webm": ("clip-piensa.webm", "video/webm"), "/clip-habla.webm": ("clip-habla.webm", "video/webm"),
    "/clip-espera2.webm": ("clip-espera2.webm", "video/webm"), "/clip-habla2.webm": ("clip-habla2.webm", "video/webm"),
    "/clip-cuerpo-espera.webm": ("clip-cuerpo-espera.webm", "video/webm"),
    "/clip-cuerpo-habla.webm": ("clip-cuerpo-habla.webm", "video/webm"),
    "/clip-cuerpo-saluda.webm": ("clip-cuerpo-saluda.webm", "video/webm"),
    "/clip-cuerpo-gira.webm": ("clip-cuerpo-gira.webm", "video/webm"),
    "/clip-cuerpo-baila.webm": ("clip-cuerpo-baila.webm", "video/webm"),
    "/clip-asiente.webm": ("clip-asiente.webm", "video/webm"), "/clip-sonrie.webm": ("clip-sonrie.webm", "video/webm"),
    # LIV de cuerpo entero (ui/cuerpo.js): como se mueve (gestos.js), three.js, que viaja con ella en un solo
    # archivo, y el modelo: la malla con su esqueleto y las formas de la cara (sin imagenes dentro), una imagen
    # por material (y del pelo, ademas, su color visto de frente, de lado y de espaldas), la luz de la piel y la
    # postura de la hoja de diseno. El modelo lo trae taller/trae_modelo.py.
    "/gestos.js": ("gestos.js", "text/javascript"), "/cuerpo.js": ("cuerpo.js", "text/javascript"),
    "/three.js": ("three.js", "text/javascript"),
    "/liv.glb": ("liv.glb", "model/gltf-binary"),
    "/liv-cara.jpg": ("liv-cara.jpg", "image/jpeg"), "/liv-piel.jpg": ("liv-piel.jpg", "image/jpeg"),
    "/liv-ojos.jpg": ("liv-ojos.jpg", "image/jpeg"), "/liv-dientes.jpg": ("liv-dientes.jpg", "image/jpeg"),
    "/liv-lengua.jpg": ("liv-lengua.jpg", "image/jpeg"), "/liv-pelo.png": ("liv-pelo.png", "image/png"),
    "/liv-pelo-frente.jpg": ("liv-pelo-frente.jpg", "image/jpeg"), "/liv-pelo-lado.jpg": ("liv-pelo-lado.jpg", "image/jpeg"),
    "/liv-pelo-espalda.jpg": ("liv-pelo-espalda.jpg", "image/jpeg"),
    "/liv-chaqueta.jpg": ("liv-chaqueta.jpg", "image/jpeg"), "/liv-cuello.jpg": ("liv-cuello.jpg", "image/jpeg"),
    "/liv-pantalon.jpg": ("liv-pantalon.jpg", "image/jpeg"), "/liv-botas.jpg": ("liv-botas.jpg", "image/jpeg"),
    "/liv-aspecto.json": ("liv-aspecto.json", "application/json"),
    "/liv-postura-hoja.json": ("liv-postura-hoja.json", "application/json"),
    # Como se mueve: capturas de personas de verdad, llevadas a su esqueleto (que clips hay, y sus datos).
    # De donde salen y su licencia, en ui/movimientos.LICENCIA.txt. Las lee ui/gestos.js. No son del modelo
    # (de lo que empieza por «liv-» se ocupa taller/trae_modelo.py): valen para cualquiera con estos huesos.
    "/movimientos.json": ("movimientos.json", "application/json"),
    "/movimientos.bin": ("movimientos.bin", "application/octet-stream"),
}
# La ventana solo habla con este servidor y, en la conversacion fluida, con el oido de ElevenLabs.
NORMA = ("default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
         "form-action 'none'; media-src blob:; img-src 'self' blob:; object-src 'none'; "
         "connect-src 'self' wss://api.elevenlabs.io")
SOLAS = ("pulso", "estado", "tablero", "sesion", "oido", "trabajos", "taller", "voz_consumo", "correo_repasa")      # lo que la ventana pide sin que nadie toque nada
# Lo que no es trabajo que un reinicio pueda cortar, o es justo para parar o reiniciar.
QUIETAS = (*SOLAS, "programa", "para", "calla", "salir", "nube", "pestillo")
CABE = 8 * 1024 * 1024     # lo mas que se acepta en una peticion
SUBE = correo.ENVIA + 4096 # ...salvo un archivo para adjuntar a un correo: lo que cabe en un correo
MICROS = ("granted", "prompt", "denied")       # lo que un navegador dice de un permiso
GUARDA = 40                # audios que se tienen listos a la vez


# De mejor a peor entendiendo español. El pequeño lo entiende a medias.
OIDOS = ("large-v3", "medium", "small")


class Sentidos:
    """El oido y la voz, tal como los usa el servidor. Las pruebas ponen otros."""

    def __init__(self):
        self._elegido = False
        self._sin_filtro = False

    def _elige_oido(self) -> None:
        """El mejor oído que tengas bajado, una vez. Sin esto se quedaba en el pequeño."""
        if self._elegido:
            return
        self._elegido = True
        from sentidos import voice
        bajados = voice.ears_here()
        quiere = lugar.ajustes().get("oido")
        orden = OIDOS
        if voice.chosen_device() == "cpu" or maquina.plan(maquina.mira())["oido"] == "small":
            # Sin una grafica que pueda con el, el mediano tarda varios segundos por
            # frase y el grande mucho mas: para conversar vale el pequeno. Lo dice
            # el plan del equipo, o que la grafica ya fallo. Salvo que tu pidas otro.
            orden = tuple(reversed(OIDOS))
        for cual in ([quiere] if quiere in bajados else []) + [o for o in orden if o in bajados]:
            try:
                voice.ear_size(cual)
                return
            except Fallo:
                continue

    def oye(self, audio: bytes) -> str:
        from sentidos import voice
        self._elige_oido()
        if not self._sin_filtro:
            # Con el filtro de voz, el silencio y el ruido se quitan antes de
            # transcribir. Sin él, Whisper se inventa frases donde no hay nadie
            # hablando, y LIV contestaba a cosas que nadie dijo.
            try:
                return " ".join(voice.MARK.sub("", voice.transcribe(audio, dictate=False)).split())
            except Fallo as fallo:
                if fallo.code in ("VOICE_NO_SPEECH", "VOICE_EMPTY"):
                    return ""
                if fallo.code in ("VOICE_MISSING", "VOICE_TIMEOUT"):
                    raise
                self._sin_filtro = True           # si el filtro no va en este PC, se oye como antes
        return voice.transcribe(audio, dictate=True)

    def di(self, texto: str):
        texto = nombra(texto)                      # «LIV» en mayusculas, una voz lo deletrea
        # La voz profesional, si la persona ha puesto una. Si falla, sigue la de antes.
        audio = vozpro.di(texto)
        if audio is not None:
            return audio
        aqui = lugar.modo() == "local"
        if not aqui and not lugar.voz_pc():
            return None                            # habla la ventana, con la voz en línea
        from sentidos import voice
        # Escuchando en línea la ventana tiene una voz con la que seguir: si la
        # de este PC aún está cargando no se espera, habla la ventana.
        hecho = voice.say(sin_marcas(texto), wait=aqui)   # la voz del PC diria las indicaciones en alto
        if not aqui:
            # Tras un rato callada suelta la gráfica; al volver a hablarle recarga,
            # y mientras tanto habla la ventana. En este PC no: ahí no hay otra voz buena.
            voice.rest_after()
        if not hecho:
            return None
        try:
            # El motor borra cada audio al hacer el siguiente: se lee ya.
            return Path(hecho["wav"]).read_bytes()
        except OSError:
            return None

    def estado(self) -> dict:
        from sentidos import voice
        voz = voice.speak_state()
        oido = voice.hear_state()
        return {"voz": {"instalada": voz["installed"], "viva": voz["alive"],
                        "donde": voz["where"], "porque": voz["why"],
                        "cargando": bool(voz.get("loading")), "justa": bool(voz.get("tight")),
                        "reposo": bool(voz.get("rested")),
                        "sitio": voz.get("room")},
                "oido": {"listo": voice.audio_ready(), "porque": oido["why"],
                         "cual": oido["size"], "donde": oido["where"] or voice.chosen_device() or ""}}

    def calienta(self) -> None:
        """Cargar la voz y el oído al abrir, para que no lo pague la primera frase."""
        if lugar.modo() != "local":
            # En línea no se carga nada en este PC, salvo que la persona quiera
            # hablar con la voz de aquí: entonces la voz sí, y el oído no.
            if lugar.voz_pc():
                from sentidos import voice
                if voice.warm_voice():
                    voice.rest_after()             # si nadie le habla, no se queda ocupando la gráfica
            return
        from sentidos import voice
        if maquina.cambio():
            # Otra tarjeta u otro procesador que la ultima vez: lo que se apunto de
            # si la grafica servia ya no vale. Se vuelve a probar.
            voice.forget_device()
        voice.warm_voice()
        if not voice.audio_ready():
            return
        self._elige_oido()
        sabido = voice.chosen_device()
        if sabido:
            threading.Thread(target=voice.start_hearing, args=(sabido,), daemon=True,
                             name="liv-oido").start()

    def cierra(self) -> None:
        from sentidos import voice
        voice.forget_rest()
        voice.stop_speaking()
        voice.retire_hearing(force=True)

    def recarga(self) -> None:
        """Tras instalar algo: volver a elegir el oído y cargarlo, sin cerrar LIV."""
        self._elegido = False
        self._sin_filtro = False
        threading.Thread(target=self.calienta, daemon=True, name="liv-recarga").start()


class Liv(Coordinador):
    """Lo que vive mientras LIV esta abierta: los agentes y sus trabajos (nucleo/coordinador.py), los audios listos y la tecla."""

    def __init__(self, agente=None, sentidos=None):
        super().__init__(lambda v: cierre.aparte(turno.SinVentana(self, v).haz, nombre="liv-reparto"), agente)
        self.clave = secrets.token_urlsafe(32)
        self.sentidos = sentidos or Sentidos()
        self.audios: dict[int, bytes] = {}
        self.cuenta = 0
        self.cerrojo = threading.Lock()
        self._contando = threading.Lock()          # dos latidos a la vez no apuntan dos veces lo mismo
        self.llamada = threading.Event()
        self.pulso, self.repaso = 0.0, -60.0
        self.tocada = 0.0                          # la ultima vez que la ventana dijo que alguien la usa
        self.pestillo = pestillo.Pestillo()
        self.reinicia = False                      # si al cerrar hay que volver a abrir
        self.decir: list[str] = []                 # lo que LIV tiene que contar al arrancar
        self.micro = ""                            # «granted», «prompt» o «denied», cuando la ventana lo cuenta
        # Los encargos aparte trabajan con la clave, el modelo y los conectores de este agente.
        encargos.conecta(self.agente)
        encargos.recupera()                        # los que se cortaron al cerrarse LIV: se cuentan con el primer latido
        recados.recupera()                         # y lo que no se le llego a decir

    def apunta_encargos(self) -> None:
        """Los encargos que han acabado, en la conversacion que los pidio: una vez cada uno. El que no se pueda escribir se queda
        para el latido siguiente, y su hoja no se retira hasta entonces."""
        with self._contando:
            for e in encargos.sin_apuntar():
                suyo = e.chat if trabajos.hay(e.chat) else ""
                bien = e.como == "hecho"
                try:
                    if suyo:
                        trabajos.llega(suyo, [{"t": "accion", "ve": f"encargo · {e.titulo}", "ok": bien, **({} if bien else {"dice": encargos.COMO[e.como]})},
                                              {"t": "texto", "d": e.dice}, *([{"t": "nota", "d": e.ojo}] if e.ojo else [])], round(e.usd, 5), e.id)
                except OSError:
                    continue
                except Fallo:                      # la hoja del chat no se puede leer: la ventana lo ensena igual
                    pass
                que = f"La rutina «{e.titulo}» ha saltado" if e.origen == "rutina" else f"El encargo {e.numero} «{e.titulo}» ha acabado"
                self.agente(suyo).anota(f"[{que} ({encargos.COMO[e.como]}) y LIV ya se lo ha dicho: {e.dice[:3000 if e.chat else 340]}]")
                encargos.apuntados([e])

    def cuida(self) -> None:
        """Lo que se mira de fondo con cada latido, haya ventana o no."""
        try:
            if not lugar.nube():                      # el servidor se pone al dia el solo (liv_nube.py)
                actualiza.con_el_pulso()
            copia.con_el_pulso()
        except Exception as exc:                      # noqa: BLE001 - ni la version ni la copia tumban lo demas
            averias.de_fondo(exc, "version y copia")
        if time.monotonic() - self.repaso > 20:       # lo que se quedo a medias de guardar, si lo hay
            self.repaso = time.monotonic()
            gemela.repasa()
            aprueba_acta.acaba(calla=True)
            proyectos.acaba(calla=True)
            try:
                proyectos.da_formato()
            except Fallo as fallo:
                averias.de_fondo(fallo, "nombres de los proyectos")
        try:
            monday_proyectos.con_el_pulso()
            cuaderno.si_cambia()
        except Exception as exc:                      # noqa: BLE001 - el cuaderno no tumba la tecla ni los avisos
            averias.de_fondo(exc, "cuaderno")

    def descubre(self) -> None:
        """Con cada latido: lo que haya que decirle sin que pregunte. Lo que se descubre se deja en los recados y se da desde alli
        hasta que la ventana lo confirma. Una fuente que falla no calla a las demas."""
        def deja(de, nota):
            return lambda cual, dato, clave: recados.deja(cual, "avisos", dato, nota(dato), de, clave)

        def tope():
            while self.decir:
                yield {"clase": "liv", "titulo": "versión y copia", "texto": self.decir.pop(0)}
            para_pc.noticias(lambda cual, dato, nota: recados.deja(cual, "novedades", dato, nota))      # lo que ha hecho su PC, si esto es el servidor
            while enlace.DICE:
                yield {"clase": "liv", "titulo": "servidor", "texto": enlace.DICE.pop(0)}
            if texto := nube.aviso_tope():
                yield {"clase": "liv", "titulo": "gasto", "texto": texto}

        for donde, mira in (("avisos", lambda: avisos.vencidos(deja=deja("aviso", lambda d: f"[Saltó un aviso y ya se lo has dicho: {d['texto']}]"))),
                            ("agenda", lambda: agenda.vencidas(deja=deja("agenda", lambda d: f"[LIV le ha avisado de una cita de su agenda: {d['texto']}]"))),
                            # Los recordatorios de las tareas: se dicen una vez, y la tarea sigue pendiente.
                            ("tareas", lambda: tareas.recuerda(deja=deja("tarea", lambda d: f"[LIV le ha recordado la tarea n.º {d['tarea']}, diciendo: {d['texto']}]")))):
            if enlace.por_preguntar():
                break
            try:
                mira()
            except Exception as exc:                  # noqa: BLE001 - una agenda rota no tumba la tecla ni los avisos
                averias.de_fondo(exc, donde)
        # Lo que hace sola: las rutinas y las carpetas que vigila, las actas que ya estan, lo que le ponen en Monday, el resumen y
        # los avisos importantes, y los pagos y las peticiones que llegan por correo.
        # Con el PC y el servidor enlazados, eso lo lleva uno de los dos (nucleo/gemela.py): si no, se haria dos veces.
        sola = (("rutinas", rutinas.toca), ("encargos de Monday", monday_agentes.toca), ("iniciativa", lambda: iniciativa.toca(ocupada=self.ocupada())),
                ("pagos", cobros.toca), ("pedidos de correo", pedidos.toca), ("respuestas", respuestas.toca), ("sin contestar", lambda: sin_contestar.toca(ocupada=self.ocupada()))) if gemela.me_toca() else ()
        for donde, mira in (*sola, ("por cobrar", lambda: porcobrar.toca(ocupada=self.ocupada())), ("planos observados", pedidos.guarda_planos), ("reuniones", procesa_reunion.acabadas), ("gasto", tope)):
            if cierre.cerrando():
                return
            try:
                with cierre.trabaja(donde):
                    for novedad in mira():
                        recados.novedad(novedad)
                        enlace.avisa(novedad)
            except cierre.Cerrando:
                return
            except Exception as exc:                  # noqa: BLE001 - lo que hace sola no tumba la tecla ni los avisos
                averias.de_fondo(exc, donde)

    def de_la_tablet(self) -> bool:
        """En el PC, cada vez que se habla con el servidor: empezar lo que se ha pedido desde la tablet, y contar alli como va lo demas."""
        def empieza() -> None:
            for titulo in para_pc.recoge(enlace.coge, lambda van: self.reparte("", van), self.hay_sitio, self.sin_empezar):
                recados.novedad({"clase": "liv", "titulo": "pedido desde la tablet", "texto": f"He empezado lo que pediste desde la tablet: «{titulo}». Está en «Trabajar»."})
        try:
            with contextlib.suppress(cierre.Cerrando), cierre.trabaja("liv-reparto"):
                empieza()
            return para_pc.cuenta(lambda: self.trabajos()["chats"], self.que_espera)
        except Exception as exc:                      # noqa: BLE001 - un pedido que falla no para la puesta en comun
            averias.de_fondo(exc, "pedidos de la tablet")
            return False

    def recoge(self) -> dict:
        """Lo que haya que decirle, para la ventana que pregunta."""
        self.descubre()
        van = recados.dame()
        for x in van:
            if x["nota"]:
                self.agente("").anota(x["nota"])
        return {clase: [x["dato"] for x in van if x["clase"] == clase] for clase in recados.CLASES}

    def guarda(self, audio: bytes) -> int:
        with self.cerrojo:
            self.cuenta += 1
            self.audios[self.cuenta] = audio
            for viejo in sorted(self.audios)[:-GUARDA]:
                del self.audios[viejo]
            return self.cuenta

    def audio(self, numero) -> bytes:
        with self.cerrojo:
            try:
                return self.audios.pop(int(numero))
            except (KeyError, TypeError, ValueError):
                raise Fallo("Ese audio ya no esta.", "AUDIO_NADA", 404) from None

    def estado(self) -> dict:
        agente = self.agente("")
        out = {"version": VERSION, "trae": TRAE, "movil": MOVIL if lugar.nube() else "", "clave": nube.hay_clave(), "paquete": nube.paquete_listo(),
               "modelo": agente.elegido, "esfuerzo": agente.esfuerzo,
               "modelos": [{"id": nube.AUTO, "nombre": "Auto"}]
                          + [{"id": m, "nombre": nube.NOMBRES[m]} for m in nube.PRECIOS],
               # Con que piensa de verdad: quien lleva la conversacion y a quien se le consulta lo dificil.
               "cerebros": {"charla": nube.NOMBRES.get(agente.modelo, agente.modelo),
                            "fondo": nube.NOMBRES.get(agente.fondo, agente.fondo)},
               "gasto": nube.gasto(), "tecla": tecla.estado(),
               "internet": agente.internet, "ocupada": self.ocupada(),
               "conectores": conectores.ACTIVOS.estado(),
               "equipo": maquina.estado(),
               "modo": lugar.modo(),
               "voz_pro": vozpro.estado(), "oye": oye.estado(),
               "voz_navegador": str(lugar.ajustes().get("voz_navegador") or ""),
               "voz_pc": lugar.voz_pc(),
               "cuando_habla": lugar.cuando_habla(),
               "velocidad": vozpro.ritmo(),
               "fluida": fluida.estado(),
               "instalando": instala.estado(),
               "habilidades": sorted(habilidades.todas()),
               # Cuanto recuerda de lo hablado, y desde cuando.
               "diario": diario.resumen(),
               # Si hay cuenta de correo puesta y cual. La contrasena no sale de su archivo.
               "correo": correo.estado(),
               # Si esta LIV es la del servidor, y en el PC, con cual comparte sus datos.
               "nube": lugar.nube(), "enlace": enlace.estado()}
        out.update(self.sentidos.estado())
        return out


def _dura(audio: bytes):
    """Los segundos de un WAV de 16 kHz, que es lo que manda la ventana. Otra cosa, None."""
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE" or len(audio) <= 44:
        return None
    return round((len(audio) - 44) / 32000, 1)


def _para_su_pc() -> dict:
    """En el servidor, lo que espera a su PC o esta haciendo alli."""
    return {"para_pc": para_pc.panel(gemela.lo_lleva_el_pc())} if lugar.nube() else {}


def _json(dato) -> bytes:
    return json.dumps(dato, ensure_ascii=False).encode("utf-8")


class Puerta(turno.Cuenta, BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "LIV"
    sys_version = ""

    def log_message(self, *_):                    # nada a la consola: llevaria lo que dices
        pass

    @property
    def liv(self) -> Liv:
        return self.server.liv

    def _cabeceras(self, codigo, tipo, largo=None, mas=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", NORMA)
        for nombre, valor in (mas or {}).items():
            self.send_header(nombre, valor)
        if largo is None:
            # Un turno no sabe cuanto va a ocupar: acaba cuando se cierra.
            self.send_header("Connection", "close")
            self.close_connection = True
        else:
            self.send_header("Content-Length", str(largo))
        self.end_headers()

    def _abre(self) -> None:
        self._cabeceras(200, "application/x-ndjson; charset=utf-8")

    def _sale(self, evento: dict) -> None:
        self.wfile.write(_json(evento) + b"\n")
        self.wfile.flush()

    def _responde(self, datos: bytes, tipo="application/json; charset=utf-8", codigo=200, mas=None):
        self._cabeceras(codigo, tipo, len(datos), mas)
        self.wfile.write(datos)

    def _falla(self, fallo: Fallo):
        # Aqui lee la persona. Lo que lleva instrucciones para el modelo tiene su propia frase para ella.
        self._responde(_json({"error": getattr(fallo, "claro", "") or str(fallo), "codigo": fallo.code}), codigo=fallo.status)

    def do_GET(self):
        ruta = self.path.split("?", 1)[0]
        hallado = ARCHIVOS.get(ruta)
        if hallado is None:
            self._responde(b"No existe.", "text/plain; charset=utf-8", 404)
            return
        nombre, tipo = hallado
        texto = tipo.startswith(("text/", "application/json", "image/svg+xml"))
        self._responde((WEB / nombre).read_bytes(), tipo + ("; charset=utf-8" if texto else ""))

    def do_POST(self):
        try:
            self._atiende()
        except Fallo as fallo:
            self._falla(fallo)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:                  # noqa: BLE001 - la puerta no se cae
            self._falla(Fallo(averias.frase(exc, "ventana", orden=self.path.partition("?")[0]), "INTERNO", 500))

    def _cuerpo(self) -> bytes:
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if not 0 <= largo <= (SUBE if self.path in ("/api/correo_bandeja", "/api/monday_archivo", "/api/monday_guia", "/api/taller_archivo", "/api/formato") else CABE):
            self.close_connection = True
            raise Fallo("Eso es demasiado grande.", "GRANDE", 413)
        return self.rfile.read(largo) if largo else b""

    def _mi_origen(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}"

    def _atiende(self):
        cuerpo = self._cuerpo()
        if not self.path.startswith("/api/"):
            raise Fallo("No existe.", "NO_EXISTE", 404)
        if not secrets.compare_digest(self.headers.get("X-Liv") or "", self.liv.clave):
            raise Fallo("Abre LIV desde su icono, o desde INICIAR_LIV.cmd.", "SIN_LLAVE", 403)
        origen = self.headers.get("Origin")
        if origen and origen != self._mi_origen():
            raise Fallo("Esa peticion no viene de la ventana de LIV.", "ORIGEN", 403)
        ruta = self.path[len("/api/"):]
        # Un cuerpo que no es JSON sino bytes tal cual: lo dicho al microfono, un archivo para adjuntar
        # o la imagen de la firma.
        en_bytes = (self.headers.get("Content-Type") or "").startswith(("audio/", "application/octet"))
        if en_bytes:
            dato = {}
        else:
            try:
                dato = json.loads(cuerpo or b"{}")
            except ValueError:
                raise Fallo("Peticion ilegible.", "ILEGIBLE", 400) from None
            if not isinstance(dato, dict):
                raise Fallo("Peticion ilegible.", "ILEGIBLE", 400)
        a = self.liv
        en_nube.deja(ruta, dato)
        echado = a.pestillo.deja(ruta)            # con el PIN sin poner no se contesta nada mas
        with contextlib.nullcontext() if ruta in QUIETAS else cierre.trabaja(ruta):
            self._hace(ruta, dato, cuerpo, en_bytes, echado)

    def _hace(self, ruta: str, dato: dict, cuerpo: bytes, en_bytes: bool, echado: bool) -> None:
        a = self.liv
        if ruta == "turno":
            self._turno(cuerpo if en_bytes else None, str(dato.get("texto") or ""))
        elif ruta == "permiso":
            de = a.de_permiso(dato.get("n"))
            if dato.get("si"):
                a.agente(de).comprueba(dato.get("n"), str(dato.get("huella") or ""), str(dato.get("lleva") or "")[:64])

            def decide(emite):
                suya = next((t.get("id", "") for t in a.tarjetas() if t["n"] == dato.get("n")), "")
                dicho = a.contesta(self._v, dato.get("n"), bool(dato.get("si")))
                if dicho and not self._v.chat:     # hablando con ella no hay hoja: se apunta en lo que esta a medias
                    self._pedido, self._solo_no = dicho, not dato.get("si")
                    self._apunta(suya)
                self._segun_lo_dicho("")
                return a.agente(self._v.chat).decide(dato.get("n"), bool(dato.get("si")), emite)
            self._fluye(decide, de=de)
        elif ruta == "permiso_imagen":
            # Una imagen que pone ella en el correo que esta corrigiendo. Si no lo guarda, no queda en ningun sitio.
            if not en_bytes:
                raise Fallo("Falta la imagen.", "IMAGEN_TIPO", 415)
            self._responde(_json(correo.pon_nueva(cuerpo, urllib.parse.unquote(self.headers.get("X-Nombre") or ""))))
        elif ruta == "permiso_corrige":
            # Ha cambiado el correo en su tarjeta. No sale nada: vuelve la tarjeta nueva, y es esa la que se aprueba.
            de = a.de_permiso(dato.get("n"))
            self._responde(_json({**a.agente(de).corrige(dato.get("n"), str(dato.get("huella") or ""), dato), **({"hilo": de} if de else {})}))
        elif ruta == "permiso_borrador":
            # El correo de la tarjeta, a los borradores de su cuenta. No sale; la tarjeta se cierra despues, con su «no».
            self._responde(_json({"dice": a.agente(a.de_permiso(dato.get("n"))).a_borradores(dato.get("n"), str(dato.get("huella") or ""))}))
        elif ruta == "sesion":
            # Al abrir, al recargar o si se corto: el turno desde donde se quedo, y lo que espera a la persona.
            self._responde(_json(a.sigue(str(dato.get("turno") or ""), dato.get("sec"), "turno" not in dato, dato.get("hilo"), str(dato.get("pedido") or ""))))
        elif ruta == "aclara":
            # Un cambio en un plano que quedo sin saberse, o que no llego a salir: lo que dice la persona con su clic.
            como = str(dato.get("como") or "")
            if como == "mira":
                dice = montaje.comprueba(str(dato.get("id") or ""))
            elif como == "revisado":
                dice = declara.revisa(str(dato.get("id") or ""))
                a.agente(self._chat(dato)).anota(f"[Sobre cambios en planos que el historial no puede leer, la persona ha mirado sus planos y ha pulsado que siga: {dice}]")
            else:
                fila = control.busca(str(dato.get("id") or ""))
                dice, correo_ = declara.cierra(fila, como), fila.op.accion == ejecuta_correo.ACCION
                if fila.op.accion in ejecuta_boleta.ACCIONES:
                    ejecuta_boleta.al_dia()
                a.agente(self._chat(dato)).anota(f"[Sobre {'un correo que no se sabía si había salido' if correo_ else 'una boleta que no se sabía si había salido' if fila.op.accion in ejecuta_boleta.ACCIONES else 'un cambio en un plano que no se sabía cómo quedó'}, la persona ha pulsado: {dice}]")
            self._responde(_json({"dice": dice}))
        elif ruta == "otra_vez":
            fila = control.busca(str(dato.get("id") or ""))
            if fila.op.estado != "esperando":
                raise Fallo("De ese cambio no se sabe si se hizo: primero hay que aclararlo.", "PLANO_SIN_ACLARAR", 409)
            if fila.op.accion != "plano_autocad":
                raise Fallo("De esa orden no guardo los datos: pídemela otra vez.", "PLANO_SUELTA", 409)
            args = {"pasos": fila.op.contenido["parametros"]["pasos"], "para_que": fila.tarjeta.get("para") or ""}

            def repite(emite):
                if a.agente(self._v.chat).otra_vez(fila.op.accion, args, emite):
                    declara.cierra(fila, "")     # la tarjeta nueva ocupa su sitio
            self._fluye(repite)
        elif ruta == "voz":
            audio = a.audio(dato.get("n"))
            self._responde(audio, _tipo(audio))
        elif ruta == "voz_navegador":
            # Que voz del navegador prefiere la persona. Vacio: la que LIV elija.
            lugar.ajusta(voz_navegador=str(dato.get("nombre") or "")[:160])
            self._responde(_json(a.estado()))
        elif ruta == "velocidad":
            # A qué ritmo habla. Se guarda entre los límites; lo que no es un número, se dice.
            try:
                pedida = float(dato.get("valor"))
            except (TypeError, ValueError):
                raise Fallo("Esa velocidad no es un número.", "VELOCIDAD_RARA", 400) from None
            if pedida != pedida:
                raise Fallo("Esa velocidad no es un número.", "VELOCIDAD_RARA", 400)
            lugar.ajusta(velocidad=round(min(lugar.VELOCIDAD_MAX, max(lugar.VELOCIDAD_MIN, pedida)), 2))
            self._responde(_json(a.estado()))
        elif ruta == "voz_trabajo":
            if dato.get("cuando") not in lugar.HABLA:
                raise Fallo("Eso no es una manera de hablar que LIV conozca.", "HABLA_RARA", 400)
            lugar.ajusta(cuando_habla=dato["cuando"])
            self._responde(_json(a.estado()))
        elif ruta == "voz_pc":
            # Hablar con la voz de este PC aunque se escuche en línea: la voz se
            # carga en la gráfica y el oído sigue fuera. Al quitarla, se suelta.
            usar = bool(dato.get("usar"))
            lugar.ajusta(voz_pc=usar)
            if usar:
                a.sentidos.recarga()
            elif lugar.modo() != "local":
                a.sentidos.cierra()
            self._responde(_json(a.estado()))
        elif ruta == "voz_clave":
            lista = vozpro.guarda_clave(dato.get("clave"))
            self._responde(_json({**a.estado(), **lista}))
        elif ruta == "voz_voces":
            self._responde(_json({"voces": vozpro.voces()}))
        elif ruta == "voz_elige":
            lista = vozpro.elige(dato.get("voz"))
            self._responde(_json({**a.estado(), **lista}))
        elif ruta == "voz_tono":
            # Como habla la voz de ElevenLabs: natural, tal cual, tranquila o suave.
            vozpro.entona(dato.get("tono"))
            self._responde(_json(a.estado()))
        elif ruta == "voz_quita":
            vozpro.quita_clave()
            self._responde(_json(a.estado()))
        elif ruta == "voz_consumo":
            # Lo gastado en ElevenLabs, contado por ElevenLabs: creditos usados y tope del plan.
            self._responde(_json(vozpro.consumo(bool(dato.get("fresco")))))
        elif ruta == "taller":
            # El sitio de trabajo: el programa elegido y como va. Con `programa`, se elige otro.
            # `chat`: el que se tiene abierto; sin el, lo que se elija es para el proximo.
            chat = str(dato.get("chat") or "")
            with hilo.dentro(chat if trabajos.hay(chat) else ""):
                if "programa" in dato:
                    taller.elige(dato["programa"])
                self._responde(_json(taller.panel()))
        elif ruta == "informe":
            # Los botones del informe de un chat: poner un dato, sacarlo en Word o en PDF, traer lo de Word, deshacer...
            # Con una imagen en el cuerpo, la que ha elegido para un hueco.
            chat = str((self.headers.get("X-Chat") if en_bytes else dato.get("chat")) or "")
            trabajos.fila(chat)
            if en_bytes:
                marca, nombre = (urllib.parse.unquote(self.headers.get(c) or "") for c in ("X-Marca", "X-Nombre"))
                self._responde(_json(informes.pon_imagen(chat, marca, cuerpo, nombre)))
                return
            self._responde(_json((entrega if dato.get("hace") in entrega.SUYAS else informes).haz(chat, dato, tablero.anota_archivo)))
        elif ruta == "informe_foto":
            self._responde(*informes.foto(str(dato.get("chat") or ""), dato.get("n")))
        elif ruta == "planos":
            # Lo que LIV ha cambiado en cada plano. Con `abre`, la copia de antes de ese cambio; con `carpeta`, donde estan todas.
            if dato.get("abre") or dato.get("carpeta"):
                self._responde(_json({"dice": historial.abre_copia(dato["abre"]) if dato.get("abre") else copia_plano.abre_carpeta()}))
            else:
                self._responde(_json({"planos": historial.por_plano(), "guarda": copia_plano.GUARDA, "donde": copia_plano.DONDE}))
        elif ruta == "trabajos":
            self._responde(_json({**obra_chats.por_poner(a.trabajos()), **_para_su_pc()}))
        elif ruta == "trabajo_abre":
            # Un chat entero: lo que se pidio y lo que paso. El turno en marcha no va: lo cuenta la sesion.
            chat = str(dato.get("id") or "")
            va = a.vuelta(chat) if chat else None
            marcha = va.sesion.id if va else ""
            self._responde(_json({**trabajos_vista.abre(chat, marcha, bool(dato.get("todo")), a.retoma.como_espera(chat), a.retoma.sin_escribir(chat), a.retoma.pedido(chat)),
                                  "maquetas": maquetas.de_chat(chat, {str((t.get("claro") or {}).get("maqueta") or "") for t in a.tarjetas()}) if chat else []}))
        elif ruta == "trabajo":
            # Ordenar: carpetas, nombres, mover y borrar.
            if dato.get("hace") == "empieza":      # lo que quedo sin empezar al cerrarse LIV: uno, o todos
                tocado = {"id": str(dato.get("id") or "")}
                a.empieza_parados(tocado["id"])
            elif dato.get("hace") == "acabado":
                tocado = {"id": str(dato.get("id") or "")}
                a.retoma.da_por_acabado(tocado["id"])
            elif dato.get("hace") == "pide_pc":    # desde la tablet, para que lo haga el PC
                tocado = {"pedido": para_pc.pide(dato.get("que"), programa=dato.get("programa"))["id"]}
            elif dato.get("hace") == "quita_pc":
                tocado = {"pedido": para_pc.quita(str(dato.get("id") or ""))["id"]}
            elif dato.get("hace") == "a_proyecto":  # a la carpeta de su proyecto, que se hace si no estaba
                tocado = obra_chats.a_proyecto(dato.get("proyecto"), dato.get("id") or "")
            else:
                tocado = trabajos.haz(dato, a.en_marcha())
            if dato.get("hace") == "borra":
                a.olvida_trabajo(tocado["id"])
                informes.borra(tocado["id"])
                maquetas.borra_chat(tocado["id"])
                papel.borra_chat(tocado["id"])
            self._responde(_json({**obra_chats.por_poner(a.trabajos()), **_para_su_pc(), **tocado}))
        elif ruta == "taller_imagen":
            # Una imagen para LIV, en el cuerpo; o quitar una (`quita`) o todas.
            puesta = 0
            if en_bytes:
                puesta = taller.pon(cuerpo, urllib.parse.unquote(self.headers.get("X-Nombre") or ""))
            elif dato.get("todas"):
                taller.quita()
            elif dato.get("quita") is not None:
                taller.quita(dato["quita"])
            self._responde(_json({"n": puesta, "imagenes": taller.puestas(), "cobra": cobros.tablero() is not None}))
        elif ruta == "taller_archivo":
            # Un Word, un Excel, un PDF... para LIV, en el cuerpo; o quitar uno antes de mandarlo.
            if en_bytes:
                self._responde(_json({"n": taller.pon_archivo(cuerpo, urllib.parse.unquote(self.headers.get("X-Nombre") or ""))}))
            else:
                taller.quita_archivo(dato.get("quita"))
                self._responde(_json({}))
        elif ruta == "formato":
            # Los Word y Excel suyos sobre los que se hacen los siguientes: guardar uno, abrirlo o quitarlo.
            if en_bytes:
                self._responde(_json(formatos.recibe(cuerpo, *(urllib.parse.unquote(self.headers.get(c) or "") for c in ("X-Nombre", "X-Empresa")))))
            else:
                self._responde(_json(formatos.desde_ventana(dato)))
        elif ruta == "boletas":
            # Las boletas de honorarios y el F29: importar, preparar, aprobar, conciliar. Su RUT y sus cifras no pasan por Claude.
            if en_bytes:
                self._responde(_json(boletas_vista.recibe(cuerpo, *(urllib.parse.unquote(self.headers.get(c) or "") for c in ("X-Nombre", "X-Para", "X-Cual")))))
            else:
                self._responde(_json(boletas_vista.desde_ventana(dato, tablero.anota_archivo)))
        elif ruta == "fluida_pase":
            self._responde(_json(fluida.pase()))
        elif ruta == "fluida_apunta":
            self._responde(_json(fluida.apunta(dato)))
        elif ruta == "voz_prueba":
            audio = vozpro.prueba(str(dato.get("voz") or ""))
            self._responde(audio, _tipo(audio))
        elif ruta == "di":
            audio = a.sentidos.di(str(dato.get("texto") or "")[:600])
            if audio is None:
                raise Fallo("La voz natural no esta disponible.", "SIN_VOZ", 409)
            self._responde(audio, _tipo(audio))
        elif ruta == "estado":
            self._responde(_json(a.estado()))
        elif ruta == "tablero":
            # Lo que pintan los paneles: se lee en este PC y no sale de el. Con «ligero», sin medir el PC.
            self._responde(_json(tablero.vivo(bool(dato.get("ligero")))))
        elif ruta == "correo_repasa":
            self._responde(_json(escenas.repasa(dato)))
        elif ruta == "escena":
            # Lo que ensena el panel de un tema: el mes de la agenda o el buzon. Va a la ventana, no al modelo.
            vista = escenas.datos(dato)
            if dato.get("cual") == "correo" and dato.get("abre") is not None and vista.get("abierto"):
                # Al modelo solo se le dice cual ha abierto, por si luego habla de «este correo».
                quien = a.agente("")
                quien.notas[:] = [n for n in quien.notas if not n.startswith(escenas.ABIERTO)]
                quien.anota(escenas.nota_de_abierto(vista))
            self._responde(_json(vista))
        elif ruta == "tablero_abre":
            self._responde(_json({"dice": tablero.abre(str(dato.get("que") or ""), dato.get("n"),
                                                       str(dato.get("nombre") or ""))}))
        elif ruta == "tablero_ventanas":
            tablero.ver_ventanas(bool(dato.get("ver")))
            self._responde(_json(tablero.vivo()))
        elif ruta == "procesos":
            self._responde(_json(procesos.desde_ventana(dato)))
        elif ruta == "sonido":
            self._responde(_json({"dice": tablero.tecla(str(dato.get("accion") or ""))}))
        elif ruta == "tiempo_busca":
            # Lo unico de los paneles que sale del PC, y solo cuando la persona escribe su ciudad.
            self._responde(_json({"lugares": tiempo.busca(dato.get("ciudad"))}))
        elif ruta == "tiempo_pon":
            tiempo.pon(dato.get("nombre"), dato.get("lat"), dato.get("lon"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "tiempo_quita":
            tiempo.quita()
            self._responde(_json(tablero.vivo()))
        elif ruta == "pulso":
            a.pulso = time.monotonic()
            if dato.get("uso") is True:
                a.tocada = a.pulso                 # hay alguien, no solo una ventana abierta
            if dato.get("mic") in MICROS:
                a.micro = dato["mic"]              # el permiso de microfono que ve la ventana
            llamada = a.llamada.is_set()
            a.llamada.clear()
            a.cuida()
            if echado:                             # sigue viva, y no cuenta nada: solo cuantos avisos esperan
                a.descubre()
                a.retoma.por_registrar()
                self._responde(_json({"echado": True, "avisan": recados.esperan()}))
                return
            por_decir = a.recoge()
            hechos = encargos.acabados()
            for hecho in hechos:
                hecho["chat"] = hecho["chat"] if trabajos.hay(hecho["chat"]) else ""
            a.apunta_encargos()
            faltaba = bool(a.retoma.sin_guardar())
            self._responde(_json({"llamada": llamada, "guardado": a.retoma.por_registrar() and faltaba, "solas": a.solas(), "marchan": sorted(a.en_marcha()), "esperan": [t["n"] for t in a.tarjetas()], **por_decir, "encargos": hechos,
                                  # Si LIV ha pedido grabar una reunion: el microfono lo tiene la ventana.
                                  "graba": graba_reunion.pedido(),
                                  "enlace": enlace.estado(), "para_pc": para_pc.sello() if lugar.nube() else "",
                                  "danados": [d["que"] for d in lugar.danados()],
                                  "version_nueva": (actualiza.hay() or {}).get("version", "")}))
        elif ruta == "para":
            # Parar lo que hace, no solo su voz. Solo en el chat que se dice: los demas siguen.
            chat = self._chat(dato)
            parada, va = a.agente(chat).para(), a.vuelta(chat)
            if parada and va and va.hablador is not None:
                va.hablador.calla()
            self._responde(_json({"parada": parada}))
        elif ruta == "mientras":
            # Algo dicho con ella trabajando: le llega en el paso siguiente.
            chat = self._chat(dato)
            cogida, va = a.agente(chat).dice_mientras(dato.get("texto")), a.vuelta(chat)
            if cogida and va:                      # para que se vea tambien al volver a este turno
                va.sesion.apunta(va.sesion.id, {"t": "mientras", "d": str(dato.get("texto"))[:4000]})
            self._responde(_json({"cogida": cogida}))
        elif ruta == "pestillo":
            self._responde(_json(a.pestillo.haz(dato)))
        elif ruta == "calla":
            a.calla()
            self._responde(_json({"callada": True}))
        elif ruta == "modo":
            elegido = str(dato.get("modo") or "")
            if elegido not in lugar.MODOS:
                raise Fallo("Ese modo no existe.", "MODO_RARO", 400)
            if elegido == "local" and lugar.nube():
                raise Fallo("En el servidor no hay voz ni oído propios. Elige «en línea» o «fluida».", "MODO_RARO", 409)
            lugar.ajusta(modo=elegido)
            if elegido == "local":
                # Con los motores de este PC: se instala lo que falte y se cargan.
                if not instala.automatica(a.sentidos.cierra, a.sentidos.recarga):
                    a.sentidos.recarga()
            else:
                a.sentidos.cierra()                # se sueltan: dejan libre el procesador y la gráfica
            self._responde(_json(a.estado()))
        elif ruta == "instala":
            # Lo pide la persona con un clic: aquí sí entra la voz natural.
            instala.empieza(bool(dato.get("voz")), a.sentidos.cierra, a.sentidos.recarga)
            self._responde(_json(a.estado()))
        elif ruta == "clave":
            # Primero se pregunta a Claude si vale: una clave rechazada no se guarda
            # y la que habia sigue puesta.
            comprobada = nube.comprueba_clave(dato.get("clave"))
            nube.guarda_clave(dato.get("clave"))
            self._responde(_json({**a.estado(), "clave_comprobada": comprobada}))
        elif ruta == "quita_clave":
            nube.quita_clave()
            self._responde(_json(a.estado()))
        elif ruta == "correo_pon":
            # Se entra de verdad a leer y a enviar antes de guardar: lo que no entra, no se guarda.
            correo.pon(dato.get("direccion"), dato.get("clave"), dato.get("nombre"),
                       dato.get("imap"), dato.get("smtp"), otra=dato.get("otra") is True)
            self._responde(_json(a.estado()))
        elif ruta == "correo_quita":
            correo.quita(dato.get("cuenta"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_empresa":
            # De que empresa es una cuenta: con eso se sabe desde cual sale cada correo.
            buzones.pon_empresa(dato.get("cuenta"), dato.get("empresa"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_avisa":
            # Avisar cuando llega un correo: en este PC, o desde el servidor en la tablet y el telefono.
            llegada.pon(dato.get("avisa"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_imagen":
            # Una imagen del correo que se esta viendo, para pintarla. Va a la ventana y no al modelo;
            # de que clase es se mira en sus bytes, y no se guarda en ningun sitio.
            imagen, clase = correo.imagen(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))
            self._responde(imagen, clase)
        elif ruta == "correo_metida":
            # Una imagen que va dentro de un correo por aprobar: lo que se aprueba se tiene que ver.
            imagen, clase = correo.metida(dato.get("k"))
            self._responde(imagen, clase)
        elif ruta == "correo_remota":
            # Una imagen que el correo tiene en internet. Solo cuando la persona pide verlas: pedirla avisa a quien lo mando.
            imagen, clase = correo.remota(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))
            self._responde(imagen, clase)
        elif ruta == "correo_enlace":
            # Un clic de la persona en un enlace del correo que tiene delante: se abre en su navegador.
            self._responde(_json(correo.enlace(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))))
        elif ruta == "correo_borra":
            # A la Papelera, o de vuelta: solo con el clic de la persona. El modelo no tiene herramienta para esto.
            hecho = (papelera.devuelve if dato.get("vuelve") is True else papelera.borra)(dato.get("n"), dato.get("carpeta"))
            a.agente("").anota(hecho.pop("nota"))
            self._responde(_json(hecho))
        elif ruta == "correo_envia":
            # Un correo escrito por la persona en la ventana y enviado con su clic. No pasa por Claude; solo se le
            # cuenta que lo ha hecho, por si luego habla de el.
            hecho = correo.escribe(dato)
            a.agente("").anota(hecho["nota"])
            self._responde(_json(hecho))
        elif ruta == "correo_adjunto":
            # Un clic de la persona sobre un adjunto: guardarlo y, si lo pide, abrirlo con el programa del PC.
            # Con `proyecto`, va a la carpeta de ese proyecto.
            if dato.get("proyecto"):
                self._responde(_json(despacho.guarda(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("adjunto"),
                                                     dato["proyecto"], tablero.anota_archivo)))
                return
            self._responde(_json(correo.guarda_pieza(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("adjunto"),
                                                     dato.get("foto"), bool(dato.get("abre")), tablero.anota_archivo)))
        elif ruta == "archivos":
            # Un clic en el panel de archivos: ver la lista, uno por dentro, o llevarlo a otro sitio.
            self._responde(_json(estante.desde_ventana(dato)))
        elif ruta == "archivo_vista":
            datos, tipo, paginas = estante.vista(dato.get("id"), dato.get("pagina"))
            self._responde(datos, tipo, mas={"X-Paginas": str(paginas)})
        elif ruta == "correo_antes":
            # Lo que conviene mirar antes de enviar lo que se escribe, o los archivos de la carpeta de su proyecto.
            if dato.get("halla") is not None:
                self._responde(_json(despacho.halla(dato.get("proyecto"), dato["halla"])))
            elif dato.get("pon"):
                self._responde(_json(despacho.pon(dato.get("proyecto"), dato["pon"])))
            else:
                self._responde(_json({**despacho.antes(dato), **remite.al_escribir(dato)}))
        elif ruta == "correo_carpeta":
            self._responde(_json(correo.abre_carpeta()))
        elif ruta == "correo_bandeja":
            # Lo que la persona adjunta al proximo correo. Con un archivo en el cuerpo, se pone (su nombre
            # viene en una cabecera); con `quita`, se quita ese; con `todos`, todos; sin nada, se dice que hay.
            if en_bytes:
                correo.adjunta(urllib.parse.unquote(self.headers.get("X-Nombre") or ""), cuerpo)
            elif dato.get("de"):
                # Los de un correo que se va a reenviar.
                self._responde(_json(correo.adjunta_los_de(dato["de"], str(dato.get("carpeta") or ""))))
                return
            elif dato.get("todos"):
                correo.desadjunta()
            elif dato.get("quita") is not None:
                correo.desadjunta(dato.get("quita"))
            self._responde(_json(correo.bandeja()))
        elif ruta == "correo_firma":
            # La imagen que va al pie de los correos. Con la imagen en el cuerpo, se pone; con `ancho`,
            # se cambia a que ancho se ensena; con `quita`, se quita.
            # `cuenta`, o su cabecera: de cual es, si hay varias.
            if en_bytes:
                correo.pon_firma(cuerpo, urllib.parse.unquote(self.headers.get("X-Cuenta") or "") or None)
            elif dato.get("quita"):
                correo.quita_firma(dato.get("cuenta"))
            elif dato.get("ancho") is not None:
                correo.ajusta_firma(dato.get("ancho"), dato.get("cuenta"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_firma_ve":
            imagen, clase = correo.firma_imagen(dato.get("cuenta"))
            self._responde(imagen, clase)
        elif ruta == "membrete":
            # El logo y los textos fijos de una empresa. Con la imagen en el cuerpo, su logo; con `quita`, se quita.
            if en_bytes:
                membrete.pon_logo(urllib.parse.unquote(self.headers.get("X-Empresa") or ""), cuerpo)
                self._responde(_json({"membretes": membrete.vistas()}))
            else:
                self._responde(_json(membrete.desde_ventana(dato)))
        elif ruta == "membrete_ve":
            self._responde(*membrete.imagen(dato.get("empresa")))
        elif ruta == "modelo":
            a.cambia(str(dato.get("modelo") or ""), str(dato.get("esfuerzo") or ""))
            self._responde(_json(a.estado()))
        elif ruta == "nueva":
            quien = a.agente("")                   # la que habla con ella: los chats de «Trabajar» no se tocan
            if not quien.cerrojo.acquire(blocking=False):
                raise Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)
            try:
                quien.nueva()
                a.olvida_lo_hablado()
            finally:
                quien.cerrojo.release()
            self._responde(_json({"nueva": True}))
        elif ruta == "agenda_abre":
            self._responde(_json({"dice": agenda.al_calendario(dato.get("n"), tablero.anota_archivo)}))
        elif ruta == "balance":
            # Los clics en una cita o una tarea (verla, completarla, posponerla) y como ha ido el dia. No pasa por Claude.
            self._responde(_json(balance.desde_ventana(dato)))
        elif ruta == "rutina_quita":
            rutinas.quita(dato.get("n"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "tarea":
            # La tarjeta de tareas: anadir una con sus opciones, cambiarla, marcarla hecha o borrarla. No pasa por Claude.
            tareas.desde_ventana(dato)
            self._responde(_json(tablero.vivo(True)))
        elif ruta == "contacto":
            # Un clic en el panel de contactos: anadir a alguien, cambiar sus datos o borrarlo. No pasa por Claude.
            self._responde(_json(gente.desde_ventana(dato)))
        elif ruta == "proyecto":
            # Un clic en el panel de proyectos: apuntar uno, cambiar sus datos, su gente o su carpeta, darle
            # una tarea o una nota, o borrarlo. No pasa por Claude.
            # Con `correo`, de que proyecto es el que esta abierto.
            self._responde(_json(despacho.es_de(dato) if dato.get("correo") else cartera.desde_ventana(dato)))
        elif ruta == "cuaderno":
            # Un clic en el cuaderno: apuntar, escribir en una nota, quitarla o abrirla en este PC. No pasa por Claude.
            self._responde(_json(cuaderno.desde_ventana(dato)))
        elif ruta == "proyecto_carpetas":
            # Para elegir la carpeta de un proyecto: las carpetas de dentro de la del usuario. No sale del PC.
            self._responde(_json(proyectos.carpetas(dato.get("ruta"))))
        elif ruta == "proyecto_abre":
            # Un clic en la carpeta de un proyecto o en uno de sus archivos: lo abre este PC.
            self._responde(_json({"dice": proyectos.abre(proyectos._solo_numero(dato.get("n")), dato.get("rel"),
                                                         tablero.anota_archivo)}))
        elif ruta == "conexion":
            # Lo que la persona pulsa en «Conexiones»: conectar, poner una llave, encender scripts.
            self._responde(_json(programas.desde_ventana(dato)))
        elif ruta == "monday":
            # Un clic en el panel de Monday: recorrerlo, elegir tableros, escribir una nota, o cambiar una tarea o un agente a mano.
            self._responde(_json(monday.desde_ventana(dato)))
        elif ruta == "monday_tabla":
            # Un tablero de Monday, una tarea suya entera, o lo que la persona cambia o escribe en ella con su mano.
            self._responde(_json(monday_tablero.desde_ventana(dato)))
        elif ruta == "monday_archivo":
            # Un archivo que la persona pone en una celda del tablero. De donde es va en las cabeceras.
            donde = [urllib.parse.unquote(self.headers.get(c) or "") for c in ("X-Tablero", "X-Tarea", "X-Columna", "X-Nombre")]
            if not en_bytes:
                raise Fallo("Falta el archivo.", "SUBE_VACIO", 400)
            self._responde(_json(monday_tablero.sube_de_ventana(*donde, cuerpo)))
        elif ruta == "monday_guia":
            # Su guia de como se trabaja en su Monday: se lee aqui y se guarda en este PC.
            if not en_bytes:
                raise Fallo("Falta el archivo.", "SUBE_VACIO", 400)
            monday_guia.pon(urllib.parse.unquote(self.headers.get("X-Nombre") or ""), cuerpo)
            self._responde(_json(monday.panel()))
        elif ruta == "plano_visto":
            # El antes y el despues de un cambio en un plano, por su nombre.
            self._responde(vista_plano.abre(dato.get("cual")), "application/json")
        elif ruta == "conexion_imagen":
            crudo, tipo = programas.imagen(dato.get("n"))
            self._responde(crudo, tipo)
        elif ruta == "reunion":
            # Un clic en el panel de reuniones: grabar, traer un audio, pasarlo a texto, o usar su acta.
            self._responde(_json(reuniones.desde_ventana(dato, tablero.anota_archivo)))
        elif ruta == "reunion_oye":
            # El audio de una reunion, para oirlo en la ventana. No sale de este PC.
            audio, tipo = reuniones_vista.oye(reunion.solo_numero(dato.get("n")))
            self._responde(audio, tipo)
        elif ruta == "reunion_audio":
            # Un trozo de la grabacion (o del audio que se trae), en orden: de que reunion es y cual hace.
            if not en_bytes:
                raise Fallo("Falta el audio.", "REUNION_TROZO", 400)
            self._responde(_json(graba_reunion.trozo(reunion.solo_numero(self.headers.get("X-Reunion")),
                                                 self.headers.get("X-Parte"), cuerpo)))
        elif ruta == "oido":
            # Lo que la ventana ya ha ensenado: hasta aqui sigue en el disco.
            encargos.oido(dato.get("ids"))
            recados.oido(dato.get("ids"))
            self._responde(_json({"vale": True}))
        elif ruta == "encargo_para":
            encargos.para(dato.get("n"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "maqueta":
            # Un modelo preparado en un chat: su geometria, ponerlo en SketchUp (el clic es el permiso), decir que ya esta, o quitarlo.
            antes = maquetas.lee(str(dato.get("id") or "")) if dato.get("hace") in ("pon", "esta") else None
            salida = maquetas.desde_ventana(dato)
            if antes:
                a.agente(antes["chat"] if trabajos.hay(antes["chat"]) else "").anota(
                    f"[«{antes['nombre']}», el boceto {antes['boceto']}, ya está en su modelo de SketchUp: lo ha puesto la persona con su clic.]")
            self._responde(_json(salida))
        elif ruta == "papel":
            # Un documento que LIV ha dejado en el chat: verlo, pasarlo a PDF, abrirlo o quitar su tarjeta. No pasa por Claude.
            self._responde(_json(papel.desde_ventana(dato, tablero.anota_archivo)))
        elif ruta == "papel_imagen":
            self._responde(papel.imagen(str(dato.get("id") or ""), dato.get("pagina")), "image/png")
        elif ruta == "previa":
            # Como quedaria el documento que espera un clic. No se guarda nada a su lado, y no pasa por Claude.
            self._responde(_json(previa.mira(str(dato.get("id") or ""))))
        elif ruta == "previa_imagen":
            self._responde(previa.imagen(str(dato.get("id") or ""), dato.get("pagina"), dato.get("antes")), "image/png")
        elif ruta == "maqueta_imagen":
            self._responde(maquetas.imagen(str(dato.get("id") or "")), "image/png")
        elif ruta == "sketchup_mira":
            # Como esta ahora su modelo de SketchUp. No pasa por Claude: no gasta.
            chat = str(dato.get("chat") or "")
            with hilo.dentro(chat if trabajos.hay(chat) else ""):
                taller.mira_sketchup(dato.get("desde") or "actual")
                self._responde(_json(taller.panel()))
        elif ruta == "topes":
            self._responde(_json(nube.pon_topes(dato)))
        elif ruta == "oye":
            # Con audio, si es «oye LIV» (no se guarda ni sale de aqui). Sin el, encenderlo, apagarlo o como de atenta.
            if en_bytes:
                self._responde(_json(oye.escucha(cuerpo, self.headers.get("X-Empieza") == "1")))
            else:
                self._responde(_json(oye.desde_ventana(dato)))
        elif ruta == "cobros":
            # Un pago que ha llegado por correo o en una captura: prepararlo, corregirlo, descartarlo o, con su clic, registrarlo en Monday.
            self._responde(_json(cobros.desde_ventana(dato)))
        elif ruta == "pedidos":
            # Observaciones, una solicitud de presupuesto o quien pregunta por una entrega: prepararlo, descartarlo o, con su clic, apuntar las tareas.
            que = str(dato.get("que") or "")
            self._responde(_json((ofertas if que in ("bases", "oferta", "al_pc") else respuestas if que.startswith("respuesta") else sin_contestar if que.startswith("espera_") else consultas if que.startswith("consta") else pedidos).desde_ventana(dato)))
        elif ruta == "nube":
            # En el PC: enlazarlo con el servidor. En los dos: que aparatos entran, y dar paso a otro.
            self._responde(_json(self._nube(dato)))
        elif ruta == "porcobrar":
            self._responde(_json(porcobrar.desde_ventana(dato)))
        elif ruta == "iniciativa":
            self._responde(_json(iniciativa.desde_ventana(dato)))
        elif ruta == "aprende":
            self._responde(_json(aprendido.desde_ventana(dato)))
        elif ruta == "programa":
            # La version de LIV y su copia de seguridad. Lo que cambia algo de verdad pide reiniciar.
            que, reinicia = str(dato.get("que") or ""), False
            if que in ("vuelve", "recupera") and a.ocupada():
                raise Fallo("Espera a que termine lo que estoy haciendo.", "OCUPADA", 409)
            if que == "mira":
                actualiza.mira()
            elif que == "instala":
                if not actualiza.preparada():      # trabajando tambien: solo la baja y la revisa
                    actualiza.prepara()
                reinicia = True
            elif que == "vuelve":
                actualiza.pide_volver(dato.get("acepta") is True)
                reinicia = True
            elif que == "copia":
                copia.haz()
            elif que == "carpeta":
                copia.carpeta().mkdir(parents=True, exist_ok=True)
                pc._lanza(str(copia.carpeta()), "Copias")
            elif que == "recupera":
                copia.pide_recuperar(dato.get("nombre"))
                reinicia = True
            elif que == "dano_copia":              # un solo archivo que ha aparecido roto
                copia.recupera_uno(dato.get("nombre"))
            elif que == "dano_cero":
                copia.de_cero(dato.get("nombre"))
            elif que == "dano_carpeta":
                lugar.DANADOS.mkdir(parents=True, exist_ok=True)
                pc._lanza(str(lugar.DANADOS), "Dañados")
            elif que == "averias":                 # en un archivo suyo, para que pueda mandarlo
                destino = copia.carpeta().parent / "Averías de LIV.txt"
                lugar.pon(destino, averias.informe().replace("\n", "\r\n").encode("utf-8-sig"))
                pc._lanza(str(destino), "el informe de averías")
            elif que:
                raise Fallo("No se entiende qué hacer con la versión.", "PROGRAMA_ORDEN", 400)
            if reinicia and not cierre.cierra(actualiza.libre):      # queda algo en marcha: cuando acabe (liv.py, liv_nube.py)
                actualiza.al_acabar()
                reinicia = False
            try:
                if reinicia:
                    a.reinicia = True
                    self._despide()
                self._responde(_json({"programa": actualiza.estado(), "copia": copia.estado(), "averias": averias.estado(), "reinicia": reinicia}))
            finally:
                if reinicia:                       # la puerta ya esta cerrada: aunque la ventana no llegue a oirlo, hay que salir
                    a.salir.set()
        elif ruta == "salir":
            self._despide()
            self._responde(_json({"adios": True}))
            a.salir.set()
        else:
            raise Fallo("No existe.", "NO_EXISTE", 404)

    def _nube(self, dato: dict) -> dict:
        return enlace.desde_ventana(dato)

    @staticmethod
    def _despide() -> None:
        encargos.cierra()                          # que nada siga gastando con LIV cerrada
        procesa_reunion.cierra()
        correo._suelta_buzon()

    # ───── Los turnos ─────────────────────────────────────────────────────

    def _chat(self, dato) -> str:
        """De que chat habla la ventana. Si no lo dice, del ultimo."""
        chat = str(dato.get("chat", self.liv.activo) or "")
        return chat if trabajos.hay(chat) else ""

    def _turno(self, audio, texto):
        a = self.liv

        nuevo = self.headers.get("X-Hilo") == "nuevo"

        def trabajo(emite):
            dicho = texto
            if audio is not None:
                empezo = time.monotonic()
                try:
                    dicho = a.sentidos.oye(audio)
                except Fallo as fallo:
                    if fallo.code not in ("VOICE_NO_SPEECH", "VOICE_EMPTY"):
                        raise
                    dicho = ""
                dicho = " ".join(str(dicho or "").split())
                if not dicho:
                    emite({"t": "nada"})
                    return {}
                emite({"t": "oido", "d": dicho, "s": round(time.monotonic() - empezo, 1),
                       "audio": _dura(audio)})
            self._dicho = dicho
            if nuevo and dicho.strip():
                chat = a.nuevo_trabajo(dicho, self.headers.get("X-Carpeta") or "")
                a.nombra(self._v, chat["id"])
                emite({"t": "trabajo", "trabajo": trabajos_vista.vista(chat, {chat["id"]})})
            # Las imagenes que haya puesto en la ventana van con lo que diga, y en un chat se guardan con lo pedido antes de empezar.
            van, papeles = taller.toma(), taller.toma_archivos()
            try:
                return manda(taller.con_archivos(dicho, papeles), emite, van)
            except BaseException:
                if self._v.encargo is None:       # no se han guardado con ningun encargo: siguen puestas
                    taller.devuelve(van)
                    taller.devuelve_archivos(papeles)
                raise

        def manda(dicho, emite, van):
            espero = a.consta(self._v, dicho, van)
            if not self._v.chat:
                self._pedido = dicho              # hablando, lo dicho no se sabia al empezar el turno
                self._apunta()
            self._segun_lo_dicho(dicho)
            if not self._v.chat:
                otros = a.como_van()
                if otros:
                    a.agente("").anota(otros)
            fotos = self._v.fotos = [*(espero["fotos"] if espero else ()), *van]
            if not fotos:
                return a.agente(self._v.chat).turno(dicho, emite)
            emite({"t": "con", "d": [f["nombre"] for f in fotos]})
            return a.agente(self._v.chat).turno(dicho, emite, imagenes=fotos)
        self._fluye(trabajo, texto, nuevo=nuevo)

    def _segun_lo_dicho(self, dicho) -> None:
        """Si esto se contesta en voz alta. Solo con «consulta», si es lo que la persona tiene puesto; y un trabajo que va a
        la vez que otras cosas se calla: dos voces una detras de otra no se entienden, y se pagan."""
        a, v = self.liv, self._v
        if habla.consulta(dicho):
            v.hablador.consulta = True
            a.agente(v.chat).anota("[Quiere oír la respuesta: contéstale hablando, claro y en dos o tres frases.]")
        elif lugar.cuando_habla() == "consulta" or v.chat and a.van_varios():
            v.hablador.calla()

    def _fluye(self, trabajo, dicho="", de: str | None = None, nuevo: bool = False):
        """Un turno entero, que siempre acaba en `fin` y dice como: completo, parado o fallo. Sin `fin`, es que se corto.
        `de`: de que conversacion es; si no se dice, de la que tenga delante la ventana. `nuevo`: de un chat que empieza."""
        a, donde = self.liv, self.headers.get("X-Hilo") or ""
        if de is None:
            de = donde if donde.startswith("t_") else ""
        if de and not trabajos.hay(de):
            raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
        self._dicho = dicho
        pedido = str(self.headers.get("X-Pedido") or "")[:80]
        a.llega(pedido)
        try:
            self._v = a.arranca(None if nuevo else de, dicho, de or donde)
        except BaseException:
            a.queda(pedido, "no")
            raise
        a.queda(pedido, self._v.sesion.id)
        try:
            self._entero(trabajo)
        finally:
            a.acaba(self._v)


def _tipo(audio: bytes) -> str:
    """De que clase es un audio. La voz del PC da WAV; la profesional, MP3."""
    return "audio/wav" if audio[:4] == b"RIFF" else "audio/mpeg"


# Los puertos de casa. Con el mismo puerto, la ventana tiene siempre la misma direccion y el
# navegador le guarda lo que se le permite (el microfono). Si estan ocupados, uno cualquiera.
PUERTOS = (47821, 47822, 47823)


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la direccion deja que dos programas escuchen en el mismo puerto:
    # con un puerto fijo, dos LIV abiertas se pisarian. Alli se pide el puerto en exclusiva.
    allow_reuse_address = os.name != "nt"

    def __init__(self, liv: Liv | None = None, puerto: int = 0, puerta: type = Puerta):
        super().__init__(("127.0.0.1", puerto), puerta)
        self.liv = liv or Liv()

    def server_bind(self):
        exclusivo = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusivo is not None and not self.allow_reuse_address:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusivo, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        """Que la ventana corte una conexion (se cierra, se recarga) no es un fallo. Lo demas queda apuntado con las averias."""
        exc = sys.exc_info()[1]
        if exc is not None and not isinstance(exc, (ConnectionError, TimeoutError)):
            averias.apunta(exc, "servidor")

    @classmethod
    def en_casa(cls, liv: Liv | None = None) -> "Servidor":
        """El servidor en el primer puerto de casa que este libre, o en uno cualquiera."""
        liv = liv or Liv()
        for puerto in (*PUERTOS, 0):
            try:
                return cls(liv, puerto)
            except OSError:
                if not puerto:
                    raise
        raise OSError("sin puerto")                # no se llega: el 0 siempre da uno o lanza

    @property
    def enlace(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/#{self.liv.clave}"
