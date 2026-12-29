"""La vuelta del navegador: donde llega el codigo cuando la persona acepta un permiso.

Google y BIMcollab funcionan igual: LIV abre su pagina en el navegador de la persona, ella
acepta alli, y el navegador vuelve a una direccion de este PC con un codigo de un solo uso.
Aqui esta esa direccion: solo escucha en este PC, solo vale para la peticion que ha abierto LIV
(lleva un numero secreto) y se cierra en cuanto llega, o a los cinco minutos.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import averias
from .errores import Fallo

ESPERA = 5 * 60                       # lo que se espera a que la persona acepte

PAGINA = ("<!doctype html><html lang=es><meta charset=utf-8><title>LIV</title>"
          "<body style='font:18px system-ui;margin:15vh auto;max-width:32em;text-align:center;color:#12304f'>"
          "<h1 style='font-weight:600'>%s</h1><p>%s</p>")


class Oido(HTTPServer):
    # En Windows, reutilizar la direccion deja que otro programa escuche en el mismo puerto. Alli se pide en exclusiva.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        exclusivo = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusivo is not None and not self.allow_reuse_address:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusivo, 1)
        super().server_bind()


def reto() -> tuple[str, str]:
    """La prueba de que quien pide y quien canjea son el mismo (PKCE): lo que se guarda y lo que se ensena."""
    prueba = secrets.token_urlsafe(64)
    return prueba, base64.urlsafe_b64encode(hashlib.sha256(prueba.encode("ascii")).digest()).decode("ascii").rstrip("=")


def escucha(quien: str, estado: str, canjea, curso: dict, sigue, al_acabar=None, sitio: str = "127.0.0.1", puerto: int = 0,
            camino: str = "/") -> str:
    """Se queda esperando la vuelta de `quien` y devuelve la direccion a la que tiene que volver.

    `canjea(codigo, direccion)` cambia el codigo por la llave. `curso` cuenta como va: esperando, hecho o fallo.
    `sigue()` dice si esta peticion es todavia la buena: pedir otra deja sin valor a la anterior."""

    class Vuelta(BaseHTTPRequestHandler):
        timeout = 20

        def log_message(self, *_a):               # la direccion trae el codigo: no se escribe en ningun sitio
            pass

        def do_GET(self):
            partes = urllib.parse.urlsplit(self.path)
            pide = {k: v[0] for k, v in urllib.parse.parse_qs(partes.query).items()}
            # Solo vale la vuelta de la peticion que ha abierto LIV: cualquier otra se ignora.
            if partes.path != camino or not secrets.compare_digest(str(pide.get("state") or "").encode(), estado.encode()):
                self.send_error(404)
                return
            try:
                if pide.get("error") or not pide.get("code"):
                    raise Fallo(f"No le has dado permiso a LIV en {quien}.", quien.upper() + "_NO", 403)
                canjea(pide["code"], vuelve)
                curso.update(estado="hecho", dice="")
                titulo, cuerpo = "Listo", "LIV ya tiene permiso. Puedes cerrar esta pestaña y volver a LIV."
            except Fallo as fallo:
                curso.update(estado="fallo", dice=str(fallo))
                titulo, cuerpo = "No ha podido ser", "Vuelve a LIV: ahí dice qué ha pasado."
            except Exception as exc:              # noqa: BLE001 - si no, se quedaria esperando una vuelta que ya llego
                averias.apunta(exc, "permiso de " + quien)
                curso.update(estado="fallo", dice=f"{quien} ha dado el permiso, pero no lo he podido guardar. Pulsa «Conectar» otra vez.")
                titulo, cuerpo = "No ha podido ser", "Vuelve a LIV: ahí dice qué ha pasado."
            dentro = (PAGINA % (titulo, cuerpo)).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(dentro)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(dentro)

    servidor = Oido(("127.0.0.1", puerto), Vuelta)
    servidor.timeout = 1
    vuelve = f"http://{sitio}:{servidor.server_address[1]}{camino}"

    def espera():
        limite = time.monotonic() + ESPERA
        try:
            while curso["estado"] == "esperando" and sigue() and time.monotonic() < limite:
                servidor.handle_request()
        finally:
            servidor.server_close()
        if curso["estado"] == "esperando":
            curso.update(estado="fallo", dice=f"No ha llegado la respuesta de {quien}. Pulsa «Conectar» otra vez.")
        if curso["estado"] == "hecho" and al_acabar is not None:
            al_acabar()
    threading.Thread(target=espera, daemon=True, name="liv-" + quien.lower()).start()
    return vuelve
