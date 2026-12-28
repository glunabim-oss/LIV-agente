"""La puerta entre la pantalla y el agente. Solo escucha en este PC.

Dos clases de respuesta: las normales, que contestan y acaban, y los turnos, que
van contando lo que pasa linea a linea mientras pasa (texto, acciones, audio).

Lo que protege la puerta: solo atiende a 127.0.0.1, solo a quien trae la clave
de la ventana —que viaja en la direccion, tras la almohadilla, y nunca llega al
servidor en una peticion de pagina—, y solo sirve los archivos de una lista.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import (VERSION, actualiza, agenda, avisos, cartera, conectores, copia, cobros, correo, cuaderno, despacho, diario, encargos, escenas, estante, fluida, gente, habilidades, historial, iniciativa, instala, lugar, maquina, monday, monday_agentes, monday_guia, monday_proyectos, monday_tablero, nube, oye, pc, pedidos, procesos, programas, proyectos, registro, reuniones, rutinas, tareas,
               tablero, taller,
               tecla, tiempo, vozpro)
from .agente import Agente
from .errores import Fallo
from . import habla, hilo, plano, sesion, trabajos
from .habla import CONFIRMA, DATO, Hablador, SinMarcas, nombra, sin_marcas

WEB = Path(__file__).resolve().parent.parent / "ui"
ARCHIVOS = {
    "/": ("index.html", "text/html"), "/cara.css": ("cara.css", "text/css"),
    "/cara.js": ("cara.js", "text/javascript"), "/oido.js": ("oido.js", "text/javascript"),
    "/puente.js": ("puente.js", "text/javascript"), "/tablero.js": ("tablero.js", "text/javascript"), "/equipo.js": ("equipo.js", "text/javascript"),
    "/escenas.js": ("escenas.js", "text/javascript"), "/tareas.js": ("tareas.js", "text/javascript"),
    "/carta.js": ("carta.js", "text/javascript"), "/programa.js": ("programa.js", "text/javascript"),
    "/parte.js": ("parte.js", "text/javascript"), "/atenta.js": ("atenta.js", "text/javascript"),
    "/gasto.js": ("gasto.js", "text/javascript"), "/cielo.js": ("cielo.js", "text/javascript"), "/cobro.js": ("cobro.js", "text/javascript"), "/pedido.js": ("pedido.js", "text/javascript"),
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
    "/cuaderno.js": ("cuaderno.js", "text/javascript"), "/monday.js": ("monday.js", "text/javascript"), "/sistema.js": ("sistema.js", "text/javascript"), "/tablon.js": ("tablon.js", "text/javascript"),
    # Las peticiones, las tarjetas que esperan un clic, y seguir donde se estaba si se recarga o se corta.
    "/red.js": ("red.js", "text/javascript"), "/permisos.js": ("permisos.js", "text/javascript"), "/sesion.js": ("sesion.js", "text/javascript"),
    "/formato.js": ("formato.js", "text/javascript"), "/taller.js": ("taller.js", "text/javascript"), "/trabajos.js": ("trabajos.js", "text/javascript"),
    # El oido en directo de la conversacion fluida, y su microfono.
    "/escucha.js": ("escucha.js", "text/javascript"), "/escucha-entra.js": ("escucha-entra.js", "text/javascript"),
    "/rostro.jpg": ("rostro.jpg", "image/jpeg"), "/cerrados.jpg": ("cerrados.jpg", "image/jpeg"),
    "/boca1.jpg": ("boca1.jpg", "image/jpeg"), "/boca2.jpg": ("boca2.jpg", "image/jpeg"),
    # El busto sobre el que va la cara, su relieve (para que la cabeza gire) y su silueta.
    "/busto.jpg": ("busto.jpg", "image/jpeg"), "/relieve.png": ("relieve.png", "image/png"),
    "/silueta.png": ("silueta.png", "image/png"),
    "/liv.svg": ("liv.svg", "image/svg+xml"),
    # La marca de GELA Engineering Lab (la cabecera) y los trazos de plano de detras del retrato.
    "/gela.svg": ("gela.svg", "image/svg+xml"), "/plano.svg": ("plano.svg", "image/svg+xml"),
    # La letra de la ventana donde no hay Segoe UI (Selawik, con licencia abierta): viaja con LIV, no se pide a internet.
    "/selawik-400.woff2": ("selawik-400.woff2", "font/woff2"),
    "/selawik-600.woff2": ("selawik-600.woff2", "font/woff2"),
    "/selawik-700.woff2": ("selawik-700.woff2", "font/woff2"),
    "/atuendo.png": ("atuendo.png", "image/png"),
    # LIV en video (ui/video.js): un clip por cada cosa que hace, sacados de su dibujo.
    "/video.js": ("video.js", "text/javascript"),
    "/marco.js": ("marco.js", "text/javascript"),          # el buscador, la frase de su columna y las pestanas
    "/elige.js": ("elige.js", "text/javascript"),          # que tablero de Monday, y cuales se ocultan
    "/cartera.js": ("cartera.js", "text/javascript"),      # los proyectos, en lista y uno entero
    "/antes.js": ("antes.js", "text/javascript"),          # lo que conviene mirar antes de enviar un correo
    "/gente.js": ("gente.js", "text/javascript"),          # los contactos, en lista y uno entero
    "/semana.js": ("semana.js", "text/javascript"),        # la agenda por horas
    "/modulos.css": ("modulos.css", "text/css; charset=utf-8"),
    "/tinta.js": ("tinta.js", "text/javascript"),          # y como tinta de luz, para quien no la quiere ver como persona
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
CABE = 8 * 1024 * 1024     # lo mas que se acepta en una peticion
SUBE = correo.ENVIA + 4096 # ...salvo un archivo para adjuntar a un correo: lo que cabe en un correo
MICROS = ("granted", "prompt", "denied")       # lo que un navegador dice de un permiso
GUARDA = 40                # audios que se tienen listos a la vez
DESPIERTOS = 7             # conversaciones con Claude a la vez en memoria: la de ella y los ultimos chats
POR_AGENTE = 10_000        # la numeracion de los permisos de cada una, para que no se confundan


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


class Liv:
    """Lo que vive mientras LIV esta abierta: el agente, los audios listos y la tecla."""

    def __init__(self, agente=None, sentidos=None):
        self.clave = secrets.token_urlsafe(32)
        # Uno por conversacion: «» es el que habla con ella; los demas, cada uno con un chat de «Trabajar».
        self._agentes: dict[str, Agente] = {}
        if agente is not None:
            agente.lleva_diario = True     # quien atiende a la persona es quien apunta lo hablado
            self._agentes[""] = agente
        self._muestra = agente             # el primero: de el se copian el modelo y los conectores de los demas
        self._van = len(self._agentes)     # cuantos se han hecho: los permisos de cada uno llevan su numeracion
        self._recados: list[str] = []      # lo que debe saber el que habla con ella cuando se haga otro
        self._reparto = threading.RLock()
        self.activo = ""                   # de quien es el turno en marcha, o el ultimo
        self.uno = threading.Lock()        # se hace un turno cada vez, sea de quien sea
        self.sentidos = sentidos or Sentidos()
        self.audios: dict[int, bytes] = {}
        self.cuenta = 0
        self.cerrojo = threading.Lock()
        self.llamada = threading.Event()
        self.salir = threading.Event()
        self.pulso = 0.0
        self.reinicia = False                      # si al cerrar hay que volver a abrir
        self.decir: list[str] = []                 # lo que LIV tiene que contar al arrancar
        self.micro = ""                            # «granted», «prompt» o «denied», cuando la ventana lo cuenta
        self.hablador = None
        self.sesion = sesion.Sesion()
        # Los encargos aparte trabajan con la clave, el modelo y los conectores de este agente.
        encargos.conecta(self.agente)

    def agente(self, chat: str | None = None) -> Agente:
        """El del turno en marcha (o el ultimo), el que habla con ella (`\"\"`) o el de un chat."""
        chat = self.activo if chat is None else chat
        with self._reparto:
            suyo = self._agentes.get(chat)
            if suyo is None:
                if self._muestra is None:
                    self._muestra = suyo = Agente(extra=conectores.herramientas, diario=True, chat=chat)
                else:
                    suyo = self._muestra.otro(chat)
                suyo._numero = POR_AGENTE * self._van
                self._van += 1
                if not chat:
                    suyo.notas, self._recados = suyo.notas + self._recados, []
                self._agentes[chat] = suyo
                self._descansa()
            return suyo

    def _descansa(self) -> None:
        """Los chats que llevan mas rato sin tocar se sueltan: lo suyo esta guardado, y se retoman igual."""
        quietos = sorted((a.ultima, c) for c, a in self._agentes.items()
                         if c and c != self.activo and not a.pendientes and not a.cerrojo.locked())
        for _t, chat in quietos[:max(0, len(self._agentes) - DESPIERTOS)]:
            del self._agentes[chat]

    def ocupada(self) -> bool:
        with self._reparto:
            return any(a.cerrojo.locked() for a in self._agentes.values())

    def de_permiso(self, numero) -> str:
        """De que conversacion es algo que espera un clic. Si no es de ninguna, de la ultima: ella dira que ya no esta."""
        with self._reparto:
            return next((c for c, a in self._agentes.items() if isinstance(numero, int) and numero in a.pendientes), self.activo)

    def tarjetas(self) -> list[dict]:
        with self._reparto:
            return [{**t, **({"hilo": c} if c else {})} for c, a in self._agentes.items() for _n, t in sorted(a.tarjetas.items())]

    def esperan(self) -> set[str]:
        with self._reparto:
            return {c for c, a in self._agentes.items() if c and a.pendientes}

    def nuevo_trabajo(self, dicho: str, carpeta: str = "") -> dict:
        """Lo que se pide en «Trabajar» sin ningun chat abierto empieza uno, con el programa que este elegido alli."""
        chat = trabajos.nuevo(dicho, carpeta, taller.elegido())
        self.activo = chat["id"]
        return chat

    def pasa_a_trabajo(self, suceso: dict, dicho: str) -> dict | None:
        """Hablando con ella ha salido trabajo en un programa: esa conversacion pasa entera a un chat, y ella queda libre
        para otra cosa. Se llama desde el propio turno, asi que lo que siga ya es del chat."""
        quien = self.agente("")
        programa = quien._donde if quien._donde in taller.OFICIO else ""
        if suceso.get("tema") == "charla" and suceso.get("programa"):
            programa = taller.elegido()            # «vamos a trabajar en Revit»: se acaba de elegir
        try:
            chat = trabajos.nuevo(dicho or suceso.get("ve"), programa=programa)
            trabajos.empieza(chat["id"], self.sesion.turno("")["id"], dicho)
        except Fallo:
            return None                            # sin poder guardarlo, se trabaja igual, como antes
        with self._reparto:
            quien.chat = chat["id"]
            self._agentes[quien.chat] = self._agentes.pop("")
            self._recados.append(f"[Lo de «{chat['titulo']}» que te pidió sigue en su propio chat, en «Trabajar».]")
        self.activo = quien.chat
        hilo.entra(quien.chat)
        self.sesion.muda(quien.chat)
        return chat

    def trabajos(self) -> dict:
        return trabajos.panel(self.activo if self.uno.locked() else "", self.esperan())

    def olvida_trabajo(self, chat: str) -> None:
        with self._reparto:
            self._agentes.pop(chat, None)
            if self.activo == chat:
                self.activo = ""

    def cambia(self, modelo: str, esfuerzo: str) -> None:
        """Otro modelo: para ella y para todos los chats, que lo cogen al retomarlos."""
        self.agente("").cambia(modelo, esfuerzo)
        with self._reparto:
            self._muestra = self._agentes[""]
            for chat, a in list(self._agentes.items()):
                if chat and a.pendientes:
                    a.cambia(modelo, esfuerzo)
                elif chat:
                    del self._agentes[chat]

    def sigue(self, turno: str, sec, entera: bool) -> dict:
        """Lo que hace falta para seguir donde se estaba. `entera`: al abrir la ventana, tambien lo que quedo sin aclarar."""
        out = {"v": sesion.V, "turno": self.sesion.turno(turno, sec), "permisos": self.tarjetas()}
        if entera:
            out["abiertas"] = self.por_aclarar(todas=True)
        return out

    def por_aclarar(self, todas: bool = False) -> list[dict]:
        """Los cambios en planos que esperan a la persona: todos, o solo los que la ventana aun no ha visto."""
        try:
            hay = historial.por_aclarar()
        except Fallo:
            return []                              # sin historial, el propio plano lo dira al ir a cambiarlo
        nuevas = [x for x in hay if todas or x["id"] not in self.sesion.contadas]
        self.sesion.contadas.update(x["id"] for x in hay)
        return nuevas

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
        out = {"version": VERSION, "clave": nube.hay_clave(), "paquete": nube.paquete_listo(),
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
               "correo": correo.estado()}
        out.update(self.sentidos.estado())
        return out


def _dura(audio: bytes):
    """Los segundos de un WAV de 16 kHz, que es lo que manda la ventana. Otra cosa, None."""
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE" or len(audio) <= 44:
        return None
    return round((len(audio) - 44) / 32000, 1)


def _json(dato) -> bytes:
    return json.dumps(dato, ensure_ascii=False).encode("utf-8")


class Puerta(BaseHTTPRequestHandler):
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

    def _responde(self, datos: bytes, tipo="application/json; charset=utf-8", codigo=200, mas=None):
        self._cabeceras(codigo, tipo, len(datos), mas)
        self.wfile.write(datos)

    def _falla(self, fallo: Fallo):
        self._responde(_json({"error": str(fallo), "codigo": fallo.code}), codigo=fallo.status)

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
            self._falla(Fallo(f"LIV ha fallado por dentro ({type(exc).__name__}).",
                              "INTERNO", 500))

    def _cuerpo(self) -> bytes:
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if not 0 <= largo <= (SUBE if self.path in ("/api/correo_bandeja", "/api/monday_archivo", "/api/monday_guia") else CABE):
            self.close_connection = True
            raise Fallo("Eso es demasiado grande.", "GRANDE", 413)
        return self.rfile.read(largo) if largo else b""

    def _atiende(self):
        cuerpo = self._cuerpo()
        if not self.path.startswith("/api/"):
            raise Fallo("No existe.", "NO_EXISTE", 404)
        if not secrets.compare_digest(self.headers.get("X-Liv") or "", self.liv.clave):
            raise Fallo("Abre LIV desde INICIAR_LIV.cmd.", "SIN_LLAVE", 403)
        origen = self.headers.get("Origin")
        if origen and origen != f"http://127.0.0.1:{self.server.server_port}":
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
        if ruta == "turno":
            self._turno(cuerpo if en_bytes else None, str(dato.get("texto") or ""))
        elif ruta == "permiso":
            de = a.de_permiso(dato.get("n"))
            if dato.get("si"):
                a.agente(de).comprueba(dato.get("n"), str(dato.get("huella") or ""))

            def decide(emite):
                self._segun_lo_dicho("")
                return a.agente().decide(dato.get("n"), bool(dato.get("si")), emite)
            self._fluye(decide, de=de)
        elif ruta == "sesion":
            # Al abrir, al recargar o si se corto: el turno desde donde se quedo, y lo que espera a la persona.
            self._responde(_json(a.sigue(str(dato.get("turno") or ""), dato.get("sec"), "turno" not in dato)))
        elif ruta == "aclara":
            # Un cambio en un plano que quedo sin saberse, o que no llego a salir: lo que dice la persona con su clic.
            como = str(dato.get("como") or "")
            if como == "mira":
                dice = plano.comprueba(str(dato.get("id") or ""))
            else:
                dice = historial.cierra(historial.busca(str(dato.get("id") or "")), como)
                a.agente().anota(f"[Sobre un cambio en un plano que no se sabía cómo quedó, la persona ha pulsado: {dice}]")
            self._responde(_json({"dice": dice}))
        elif ruta == "otra_vez":
            fila = historial.busca(str(dato.get("id") or ""))
            if fila.op.estado != "esperando":
                raise Fallo("De ese cambio no se sabe si se hizo: primero hay que aclararlo.", "PLANO_SIN_ACLARAR", 409)
            args = {"pasos": fila.op.contenido["parametros"]["pasos"], "para_que": fila.tarjeta.get("para") or ""}

            def repite(emite):
                if a.agente().otra_vez(fila.op.accion, args, emite):
                    historial.cierra(fila, "")     # la tarjeta nueva ocupa su sitio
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
        elif ruta == "trabajos":
            self._responde(_json(a.trabajos()))
        elif ruta == "trabajo_abre":
            # Un chat entero: lo que se pidio y lo que paso. El turno en marcha no va: lo cuenta la sesion.
            chat = str(dato.get("id") or "")
            marcha = a.sesion.turno("")["id"] if a.uno.locked() and a.activo == chat else ""
            self._responde(_json({**trabajos.abre(chat, marcha, bool(dato.get("todo"))),
                                  "dibujos": [e for e in reversed(encargos.vistos()) if e["chat"] == chat and e.get("boceto") and e["como"] != "marcha"]}))
        elif ruta == "trabajo":
            # Ordenar: carpetas, nombres, mover y borrar.
            tocado = trabajos.haz(dato, a.activo if a.uno.locked() else "")
            if dato.get("hace") == "borra":
                a.olvida_trabajo(tocado["id"])
            self._responde(_json({**a.trabajos(), **tocado}))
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
            if dato.get("mic") in MICROS:
                a.micro = dato["mic"]              # el permiso de microfono que ve la ventana
            llamada = a.llamada.is_set()
            a.llamada.clear()
            try:
                actualiza.con_el_pulso()
                copia.con_el_pulso()
            except Exception:                  # noqa: BLE001 - ni la version ni la copia tumban lo demas
                pass
            try:
                monday_proyectos.con_el_pulso()
                cuaderno.si_cambia()
            except Exception:                  # noqa: BLE001 - el cuaderno no tumba la tecla ni los avisos
                pass
            tocan = avisos.vencidos()
            for aviso in tocan:
                a.agente("").anota(f"[Saltó un aviso y ya se lo has dicho: {aviso['texto']}]")
            try:
                citas = agenda.vencidas()
            except Exception:                  # noqa: BLE001 - una agenda rota no tumba la tecla ni los avisos
                citas = []
            for cita in citas:
                a.agente("").anota(f"[LIV le ha avisado de una cita de su agenda: {cita['texto']}]")
            # Los recordatorios de las tareas: se dicen una vez, y la tarea sigue pendiente.
            try:
                recuerdos = tareas.recuerda()
            except Exception:                  # noqa: BLE001 - unas tareas rotas no tumban la tecla ni los avisos
                recuerdos = []
            for r in recuerdos:
                a.agente("").anota(f"[LIV le ha recordado la tarea n.º {r['tarea']}, diciendo: {r['texto']}]")
            tocan = tocan + [c | {"cita": True} for c in citas] + recuerdos
            # Lo que hace sola: las rutinas a las que les llega la hora y las carpetas que vigila.
            try:
                novedades = rutinas.toca()
            except Exception:                  # noqa: BLE001 - lo que hace sola no tumba la tecla ni los avisos
                novedades = []
            novedades = novedades + reuniones.acabadas()       # y las actas que ya estan
            try:
                novedades = novedades + monday_agentes.toca()  # y los encargos que le ponen a LIV en Monday
            except Exception:                  # noqa: BLE001 - Monday no tumba la tecla ni los avisos
                pass
            try:
                novedades = novedades + iniciativa.toca(ocupada=a.ocupada())
            except Exception:                  # noqa: BLE001 - el resumen y los avisos tampoco
                pass
            try:
                novedades = novedades + cobros.toca()          # y los pagos que han llegado por correo
            except Exception:                  # noqa: BLE001 - un correo raro tampoco
                pass
            try:
                novedades = novedades + pedidos.toca()         # las observaciones y las solicitudes de presupuesto
            except Exception:                  # noqa: BLE001 - ni otro
                pass
            while a.decir:
                novedades.append({"clase": "liv", "titulo": "versión y copia", "texto": a.decir.pop(0)})
            tope = nube.aviso_tope()
            if tope:
                novedades.append({"clase": "liv", "titulo": "gasto", "texto": tope})
            for novedad in novedades:
                a.agente("").anota(novedad.pop("nota", "") or f"[LIV le ha dicho por su cuenta: {novedad['texto']}]")
            hechos = encargos.acabados()
            for hecho in hechos:
                que = (f"La rutina «{hecho['titulo']}» ha saltado" if hecho.get("origen") == "rutina"
                       else f"El encargo {hecho['n']} «{hecho['titulo']}» ha acabado")
                suyo = hecho["chat"] = hecho.get("chat") if trabajos.hay(hecho.get("chat")) else ""
                a.agente(suyo).anota(f"[{que} ({encargos.COMO[hecho['como']]}) y LIV ya se lo ha dicho: "
                                     f"{hecho['dice'][:340]}]")
                if suyo:
                    try:
                        trabajos.llega(suyo, [{"t": "accion", "ve": f"encargo · {hecho['titulo']}", "ok": hecho["como"] == "hecho",
                                               **({} if hecho["como"] == "hecho" else {"dice": encargos.COMO[hecho["como"]]})},
                                              {"t": "texto", "d": hecho["corto"] or hecho["dice"]}])
                    except (OSError, Fallo):       # la ventana lo ensena igual; al reabrir el chat no saldria
                        pass
            self._responde(_json({"llamada": llamada, "avisos": tocan, "encargos": hechos, "novedades": novedades,
                                  # Si LIV ha pedido grabar una reunion: el microfono lo tiene la ventana.
                                  "graba": reuniones.pedido(),
                                  "danados": [d["que"] for d in lugar.danados()],
                                  "version_nueva": (actualiza.hay() or {}).get("version", "")}))
        elif ruta == "para":
            # Parar lo que hace, no solo su voz.
            parada = a.agente().para()
            if parada and a.hablador is not None:
                a.hablador.calla()
            self._responde(_json({"parada": parada}))
        elif ruta == "mientras":
            # Algo dicho con ella trabajando: le llega en el paso siguiente.
            cogida = a.agente().dice_mientras(dato.get("texto"))
            if cogida:                             # para que se vea tambien al volver a este turno
                a.sesion.apunta(a.sesion.turno("")["id"], {"t": "mientras", "d": str(dato.get("texto"))[:4000]})
            self._responde(_json({"cogida": cogida}))
        elif ruta == "calla":
            if a.hablador is not None:
                a.hablador.calla()
            self._responde(_json({"callada": True}))
        elif ruta == "modo":
            elegido = str(dato.get("modo") or "")
            if elegido not in lugar.MODOS:
                raise Fallo("Ese modo no existe.", "MODO_RARO", 400)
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
                       dato.get("imap"), dato.get("smtp"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_quita":
            correo.quita()
            self._responde(_json(a.estado()))
        elif ruta == "correo_imagen":
            # Una imagen del correo que se esta viendo, para pintarla. Va a la ventana y no al modelo;
            # de que clase es se mira en sus bytes, y no se guarda en ningun sitio.
            imagen, clase = correo.imagen(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))
            self._responde(imagen, clase)
        elif ruta == "correo_remota":
            # Una imagen que el correo tiene en internet. Solo cuando la persona pide verlas: pedirla avisa a quien lo mando.
            imagen, clase = correo.remota(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))
            self._responde(imagen, clase)
        elif ruta == "correo_enlace":
            # Un clic de la persona en un enlace del correo que tiene delante: se abre en su navegador.
            self._responde(_json(correo.enlace(dato.get("n"), str(dato.get("carpeta") or ""), dato.get("k"))))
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
                self._responde(_json(despacho.antes(dato)))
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
            if en_bytes:
                correo.pon_firma(cuerpo)
            elif dato.get("quita"):
                correo.quita_firma()
            elif dato.get("ancho") is not None:
                correo.ajusta_firma(dato.get("ancho"))
            self._responde(_json(a.estado()))
        elif ruta == "correo_firma_ve":
            imagen, clase = correo.firma_imagen()
            self._responde(imagen, clase)
        elif ruta == "modelo":
            a.cambia(str(dato.get("modelo") or ""), str(dato.get("esfuerzo") or ""))
            self._responde(_json(a.estado()))
        elif ruta == "nueva":
            quien = a.agente("")                   # la que habla con ella: los chats de «Trabajar» no se tocan
            if not quien.cerrojo.acquire(blocking=False):
                raise Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)
            try:
                quien.nueva()
                a.sesion.olvida()
            finally:
                quien.cerrojo.release()
            self._responde(_json({"nueva": True}))
        elif ruta == "agenda_abre":
            self._responde(_json({"dice": agenda.al_calendario(dato.get("n"), tablero.anota_archivo)}))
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
            self._responde(_json(cartera.desde_ventana(dato)))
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
        elif ruta == "conexion_imagen":
            crudo, tipo = programas.imagen(dato.get("n"))
            self._responde(crudo, tipo)
        elif ruta == "reunion":
            # Un clic en el panel de reuniones: grabar, traer un audio, pasarlo a texto, o usar su acta.
            self._responde(_json(reuniones.desde_ventana(dato, tablero.anota_archivo)))
        elif ruta == "reunion_oye":
            # El audio de una reunion, para oirlo en la ventana. No sale de este PC.
            audio, tipo = reuniones.oye(reuniones._solo_numero(dato.get("n")))
            self._responde(audio, tipo)
        elif ruta == "reunion_audio":
            # Un trozo de la grabacion (o del audio que se trae), en orden: de que reunion es y cual hace.
            if not en_bytes:
                raise Fallo("Falta el audio.", "REUNION_TROZO", 400)
            self._responde(_json(reuniones.trozo(reuniones._solo_numero(self.headers.get("X-Reunion")),
                                                 self.headers.get("X-Parte"), cuerpo)))
        elif ruta == "encargo_para":
            encargos.para(dato.get("n"))
            self._responde(_json(tablero.vivo()))
        elif ruta == "encargo_imagen":
            self._responde(encargos.imagen(dato.get("n")), "image/png")
        elif ruta == "encargo_pon":
            # El boceto de un encargo, a SketchUp: el clic en la ventana es el permiso.
            puesto = encargos.pon_boceto(dato.get("n"))
            de = encargos.chat_de(dato.get("n"))
            a.agente(de if trabajos.hay(de) else "").anota(f"[La persona ha puesto en su modelo de SketchUp «{puesto['puesto']}», el boceto que le hiciste aparte.]")
            self._responde(_json(puesto))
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
            # Observaciones o una solicitud de presupuesto de un correo: prepararlo, descartarlo o, con su clic, apuntar las tareas.
            self._responde(_json(pedidos.desde_ventana(dato)))
        elif ruta == "iniciativa":
            self._responde(_json(iniciativa.desde_ventana(dato)))
        elif ruta == "programa":
            # La version de LIV y su copia de seguridad. Lo que cambia algo de verdad pide reiniciar.
            que, reinicia = str(dato.get("que") or ""), False
            if que in ("instala", "vuelve", "recupera") and a.ocupada():
                raise Fallo("Espera a que termine lo que estoy haciendo.", "OCUPADA", 409)
            if que == "mira":
                actualiza.mira()
            elif que == "instala":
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
            elif que:
                raise Fallo("No se entiende qué hacer con la versión.", "PROGRAMA_ORDEN", 400)
            if reinicia:
                a.reinicia = True
                self._despide()
            self._responde(_json({"programa": actualiza.estado(), "copia": copia.estado(), "reinicia": reinicia}))
            if reinicia:
                a.salir.set()
        elif ruta == "salir":
            self._despide()
            self._responde(_json({"adios": True}))
            a.salir.set()
        else:
            raise Fallo("No existe.", "NO_EXISTE", 404)

    @staticmethod
    def _despide() -> None:
        encargos.cierra()                          # que nada siga gastando con LIV cerrada
        reuniones.cierra()
        correo._suelta_buzon()

    # ───── Los turnos ─────────────────────────────────────────────────────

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
                a.sesion.muda(chat["id"])
                emite({"t": "trabajo", "trabajo": trabajos.vista(chat, chat["id"])})
            if a.activo:
                trabajos.empieza(a.activo, self._cual, dicho)
            self._segun_lo_dicho(dicho)
            # Las imagenes que haya puesto en la ventana van con lo que diga. Si falla, siguen puestas.
            van = taller.toma()
            if not van:
                return a.agente().turno(dicho, emite)
            emite({"t": "con", "d": [f["nombre"] for f in van]})
            try:
                return a.agente().turno(dicho, emite, imagenes=van)
            except BaseException:
                taller.devuelve(van)
                raise
        self._fluye(trabajo, texto)

    def _segun_lo_dicho(self, dicho) -> None:
        """Si esto se contesta en voz alta. Solo con «consulta», si es lo que la persona tiene puesto."""
        a = self.liv
        if habla.consulta(dicho):
            a.hablador.consulta = True
            a.agente().anota("[Quiere oír la respuesta: contéstale hablando, claro y en dos o tres frases.]")
        elif lugar.cuando_habla() == "consulta":
            a.hablador.calla()

    def _linea(self, evento) -> bool:
        """Contarle algo a la ventana. Aunque ya no este, queda apuntado: al volver lo pide."""
        evento = self.liv.sesion.apunta(self._cual, evento)
        if not self._hay:
            return False
        try:
            self.wfile.write(_json(evento) + b"\n")
            self.wfile.flush()
            return True
        except OSError:
            self._hay = False
            return False

    def _fluye(self, trabajo, dicho="", de: str | None = None):
        """Un turno entero, que siempre acaba en `fin` y dice como: completo, parado o fallo. Sin `fin`, es que se corto.
        `de`: de que conversacion es; si no se dice, de la que tenga delante la ventana."""
        a, donde = self.liv, self.headers.get("X-Hilo") or ""
        if de is None:
            de = donde if donde.startswith("t_") else ""
        if de and not trabajos.hay(de):
            raise Fallo("Ese chat ya no está.", "TRABAJO_NADA", 404)
        # El turno anterior acaba un instante antes de soltar esto: se le espera, para no decir «ocupada» sin estarlo.
        if a.ocupada() or not a.uno.acquire(timeout=3):
            raise Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)
        try:
            a.activo, self._dicho = de, dicho
            self._entero(trabajo, dicho, de or donde)
        finally:
            a.uno.release()

    def _entero(self, trabajo, dicho, donde):
        a = self.liv
        self._hay, self._cual, fin = True, a.sesion.empieza(dicho, donde), {"como": "fallo"}
        try:
            self._cabeceras(200, "application/x-ndjson; charset=utf-8")
        except OSError:
            self._hay = False
        try:
            fin = self._cuenta(trabajo)
        finally:
            for x in a.por_aclarar():
                self._linea({"t": "operacion", "operacion": x})
            if a.activo:
                try:
                    trabajos.acaba(a.activo, self._cual, a.sesion.turno("")["eventos"] + [{"t": "fin", **fin}])
                except (OSError, Fallo):
                    self._linea({"t": "nota", "d": "No he podido guardar esto en el disco: al volver a abrir el chat no saldrá."})
            self._linea({"t": "fin", **fin})

    def _cuenta(self, trabajo) -> dict:
        """El agente trabaja en su hilo y aqui se va contando lo que pasa. Da lo que lleva el `fin`."""
        a = self.liv
        cola: queue.Queue = queue.Queue()
        hablador = a.hablador = Hablador(cola.put, a.sentidos.di, a.guarda)
        visto = SinMarcas()                       # a la pantalla no van las indicaciones para la voz

        def cuenta(evento):
            # Trabajo en un programa pedido hablando con ella: pasa a su propio chat, y la ventana lo sabe antes de verlo.
            if not a.activo and (evento.get("trabaja") or evento.get("pedido") and evento.get("tema") == "charla" and evento.get("programa")):
                chat = a.pasa_a_trabajo(evento, self._dicho)
                if chat:
                    cola.put({"t": "trabajo", "trabajo": trabajos.vista(chat, chat["id"])})
            cola.put(evento)

        def corre():
            try:
                fin = trabajo(cuenta) or {}
            except Fallo as fallo:
                cola.put({"t": "fallo", "d": str(fallo), "codigo": fallo.code})
                fin = {}
            except Exception as exc:              # noqa: BLE001
                cola.put({"t": "fallo", "d": f"LIV ha fallado por dentro "
                                             f"({type(exc).__name__}).", "codigo": "INTERNO"})
                fin = {}
            cola.put({"t": "_fin", "fin": fin})
        threading.Thread(target=corre, daemon=True, name="liv-turno").start()
        fin, como = {}, "completo"
        # Cuánto tarda cada parte: sin esto, «va lento» no dice dónde.
        empezo, oido_s, primera, voz, oyo, fallo = time.monotonic(), 0.0, None, None, "", ""
        audio_s, acabo, frases = None, None, []
        while True:
            evento = cola.get()
            tipo = evento["t"]
            if tipo == "oido":
                oido_s, oyo, audio_s = float(evento.get("s") or 0), evento["d"], evento.get("audio")
            elif tipo == "fallo":
                fallo, como = evento.get("codigo", ""), "fallo"
            elif tipo == "parado":
                como = "parado"
            elif tipo in ("voz", "muda") and voz is None:
                voz = time.monotonic()
            if tipo == "_dicha":
                frases.append({k: v for k, v in evento.items() if k != "t"})
                continue
            suelto = ""
            if tipo == "texto":
                if primera is None:
                    primera = time.monotonic()
                hablador.alimenta(evento["d"])
                evento = {**evento, "d": visto.pasa(evento["d"])}
                if not evento["d"]:
                    continue                      # era una indicacion, o un trozo de una
            elif tipo in ("accion", "permiso"):
                hablador.paso()                   # lo que dijo antes de hacerlo no hace falta oirlo
                if hablador.consulta:
                    pass                          # la ha pedido para oirla: entera
                elif evento.get("breve") == "dato":
                    if hablador.queda is None:
                        hablador.breve(DATO)
                elif evento.get("breve"):
                    # Al trabajar, una frase; o ninguna, si la persona la quiere callada. Un fallo y lo que
                    # espera su clic se dicen siempre: sin oirlo, no se enteraria.
                    hecho = tipo == "accion" and evento.get("ok")
                    hablador.breve(0 if hecho and lugar.cuando_habla() == "callada" else CONFIRMA)
                elif hablador.queda is not None and not evento.get("ok"):
                    hablador.breve()
            elif tipo == "sigue":
                hablador.paso()
                suelto = visto.resto()
            elif tipo == "_fin":
                fin, acabo = evento["fin"], time.monotonic()
                hablador.cierra()
                suelto = visto.resto()
            # Un corchete que se quedo abierto no era una indicacion: sale como texto.
            if suelto and not self._linea({"t": "texto", "d": suelto}):
                hablador.calla()
            if tipo == "_fin":
                continue
            elif tipo == "_voz_fin":
                break
            # Si la ventana se fue, el turno se termina: cortarlo a medias dejaria al agente a mitad de una
            # accion. Sin nadie que lo oiga, no se gasta voz.
            if not self._linea(evento):
                hablador.calla()
        tiempos = {"audio": audio_s, "oido": round(oido_s, 1),
                   "piensa": round(max(0.0, primera - empezo - oido_s), 1) if primera else None,
                   # de la primera palabra a la ultima: lo que tarda Claude en escribirlo todo
                   "escribe": round(acabo - primera, 1) if acabo and primera else None,
                   "voz": round(voz - primera, 1) if voz and primera else None,
                   "muda": any(not f["ok"] for f in frases),
                   "letras": sum(f["letras"] for f in frases if f["paga"]),
                   "total": round(time.monotonic() - empezo, 1)}
        if fin or fallo:
            agente = a.agente()
            registro.apunta({"modelo": agente.modelo, **tiempos, "usd": fin.get("usd", 0),
                             "oyo": oyo[:200], "dijo": str(fin.get("dijo", ""))[:200],
                             "fallo": fallo, "frases": frases,
                             **{k + "_estado": v for k, v in a.sentidos.estado().items()}})
        fin = {k: v for k, v in fin.items() if k != "dijo"}
        if fin:
            fin["tiempos"] = tiempos
            fin["con"] = nube.NOMBRES.get(a.agente().modelo, "")
        return {"como": como, **fin}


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

    def __init__(self, liv: Liv | None = None, puerto: int = 0):
        super().__init__(("127.0.0.1", puerto), Puerta)
        self.liv = liv or Liv()

    def server_bind(self):
        exclusivo = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusivo is not None and not self.allow_reuse_address:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusivo, 1)
        super().server_bind()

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
