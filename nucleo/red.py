"""Bajar algo de internet sin que quien escribio la direccion pueda usar LIV contra la casa.

Una direccion puede venir de un correo o de una pagina. Por eso, antes de llamar se mira a que numero
lleva su nombre y se llama a ese numero: nunca a este PC, ni al router, ni a nada de la red de aqui.
Cada salto a otro sitio pasa por la misma puerta. Sin galletas de otro dia, sin claves y sin decir
quien pregunta.
"""
from __future__ import annotations

import http.client
import http.cookiejar
import ipaddress
import socket
import ssl
import time
import urllib.parse
import urllib.request
import zlib


def es_de_fuera(numero: str) -> bool:
    """Si una direccion es de internet, y no de este PC ni de la red de casa."""
    sitio = ipaddress.ip_address(numero.split("%")[0])
    sitio = getattr(sitio, "ipv4_mapped", None) or sitio
    return sitio.is_global and not sitio.is_multicast


def _llama(sitio: str, puerto: int, espera) -> socket.socket:
    numeros = list(dict.fromkeys(s[4][0] for s in socket.getaddrinfo(sitio, puerto, type=socket.SOCK_STREAM)))
    de_aqui = next((n for n in numeros if not es_de_fuera(n)), None)
    if not numeros or de_aqui:
        raise OSError(f"no es de internet: {de_aqui or 'sin dirección'}")
    fallo = None
    for numero in numeros[:4]:                    # si uno no contesta (IPv6 sin red), el siguiente
        try:
            return socket.create_connection((numero, puerto), espera)
        except OSError as exc:
            fallo = exc
    raise fallo


class _Web(http.client.HTTPConnection):
    def connect(self):
        self.sock = _llama(self.host, self.port, self.timeout)


class _WebSegura(http.client.HTTPSConnection):
    def connect(self):
        self.sock = self._context.wrap_socket(_llama(self.host, self.port, self.timeout), server_hostname=self.host)


class _Abre(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Web, req)


class _AbreSegura(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_WebSegura, req, context=ssl.create_default_context())


def _abre(direccion: str, acepta: str, espera: float):
    va = urllib.request.OpenerDirector()
    for pieza in (_Abre(), _AbreSegura(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                  urllib.request.HTTPRedirectHandler(), urllib.request.HTTPErrorProcessor(),
                  urllib.request.HTTPDefaultErrorHandler(), urllib.request.UnknownHandler()):
        va.add_handler(pieza)
    va.addheaders = []
    return va.open(urllib.request.Request(direccion, headers={"User-Agent": "Mozilla/5.0", "Accept": acepta}),
                   timeout=espera)


def manda(direccion: str, datos: bytes, cabeceras: dict, espera: float = 15) -> int:
    """Mandar algo a una direccion https de internet. Da lo que contesta, sin seguirla si lleva a otro sitio."""
    partes = urllib.parse.urlsplit(direccion)
    va = _WebSegura(partes.hostname, partes.port or 443, timeout=espera, context=ssl.create_default_context())
    try:
        va.request("POST", partes.path + (f"?{partes.query}" if partes.query else ""), datos, cabeceras)
        return va.getresponse().status
    finally:
        va.close()


def baja(direccion: str, tope: int, acepta: str = "*/*", espera: float = 10, plazo: float = 60) -> tuple[bytes, str, str]:
    """(lo que hay, de que tipo dice que es, desde donde ha llegado al final). Hasta `tope` bytes y uno mas,
    para saber si habia mas. Falla con OSError, ValueError o HTTPException."""
    fin, trozos, van = time.monotonic() + plazo, [], 0
    with _abre(direccion, acepta, espera) as vuelve:
        infla = zlib.decompressobj(47) if (vuelve.headers.get("Content-Encoding") or "").lower() in ("gzip", "deflate") else None
        while van <= tope:
            trozo = vuelve.read1(65536)
            if not trozo:
                break
            if infla:                             # aunque no se le ha pedido comprimido, alguno lo manda
                try:
                    trozo = infla.decompress(trozo, tope + 1 - van)
                except zlib.error as exc:
                    raise ValueError("mal comprimido") from exc
            trozos.append(trozo)
            van += len(trozo)
            if time.monotonic() > fin:
                raise TimeoutError("tarda demasiado")
        return b"".join(trozos)[:tope + 1], str(vuelve.headers.get("Content-Type") or ""), str(vuelve.geturl() or direccion)
