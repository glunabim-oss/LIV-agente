"""La puerta de la LIV del servidor: lo que hay entre internet y su ventana.

LIV escucha solo dentro de su maquina; de fuera llega por Caddy, que pone el HTTPS (instalar/servidor.sh). Aqui se mira quien es:
  /            la entrada. Es lo unico que se sirve a quien no ha entrado, y no dice nada de la persona
  /entra/...   dar de alta un aparato con su codigo, o entrar con su PIN
  /liv, /api/  la ventana de siempre, y lo que pide: hace falta el aparato, el PIN y no llevar dos horas sin tocar nada
  /gemela/...  el PC, con su llave: los mismos datos en los dos sitios (nucleo/gemela.py) y los aparatos. No llega a la ventana
A quien no ha entrado no se le lee ni el cuerpo de lo que manda.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import zoneinfo
from http.cookies import CookieError, SimpleCookie

from . import VERSION, aparatos, app_android, buzones, cierre, cofre, correo, empuja, enlace, gemela, llaves, lugar, nube, para_pc, pc
from .errores import Fallo
from .servidor import ARCHIVOS, SOLAS, WEB, Puerta, _json

QUIETA = 2 * 3600                # segundos sin que la persona toque nada para volver a pedir el PIN
ANYO = 366 * 86400
APARATO, SESION = "__Host-liv", "__Host-liv-sesion"
ENTRADA = {"/": ("entrada.html", "text/html"), "/entrada.js": ("entrada.js", "text/javascript"), "/entrada.css": ("entrada.css", "text/css"),
           "/avisos-sw.js": ("avisos-sw.js", "text/javascript"), "/icono-aviso.png": ("icono-aviso.png", "image/png"),
           "/liv.webmanifest": ("liv.webmanifest", "application/manifest+json"), "/icono-liv.png": ("icono-liv.png", "image/png"),
           "/icono-liv-192.png": ("icono-liv-192.png", "image/png"),
           **{r: ARCHIVOS[r] for r in ("/pantalla.js", "/icono-liv.svg", "/nombre-liv.svg", "/gela.svg", "/selawik-400.woff2", "/selawik-600.woff2", "/selawik-700.woff2")}}
# La misma cabecera que la entrada: si se instala como app estando ya dentro, que tambien sea LIV entera y no una pestana suelta.
DE_APP = (b'<link rel="icon" href="/icono-liv.svg">', b'<link rel="icon" href="/icono-liv.svg"><link rel="apple-touch-icon" href="/icono-liv.png">'
          b'<link rel="manifest" href="/liv.webmanifest"><meta name="mobile-web-app-capable" content="yes">'
          b'<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="LIV">')
CABE_ENTRADA, CABE_GEMELA = 4096, 16 * 1024 * 1024

_SESIONES: dict[str, dict] = {}  # huella de la sesion -> {aparato, vez}. Solo en memoria: al reiniciarse el servidor se pide el PIN
_OJO = threading.Lock()
_TOCADA = [0.0]                  # la ultima vez que la persona hizo algo en alguna ventana


def sin_tocar() -> float:
    """Segundos desde que la persona hizo algo. Una ventana abierta que nadie toca no cuenta: pregunta sola, y no es ella."""
    with _OJO:
        return time.monotonic() - _TOCADA[0] if _TOCADA[0] else float("inf")


def _huella(x: str) -> str:
    return hashlib.sha256(x.encode("utf-8")).hexdigest()


def abre_sesion(cual: str) -> str:
    nueva = secrets.token_urlsafe(32)
    with _OJO:
        for k in [k for k, s in _SESIONES.items() if s["aparato"] == cual or time.monotonic() - s["vez"] > QUIETA]:
            del _SESIONES[k]
        _SESIONES[_huella(nueva)] = {"aparato": cual, "vez": time.monotonic()}
    return nueva


def sesion(dicha: str, toca: bool = False) -> str:
    """De que aparato es esa sesion, o nada si no vale."""
    if not dicha:
        return ""
    with _OJO:
        s = _SESIONES.get(_huella(dicha))
        if s is None:
            return ""
        if time.monotonic() - s["vez"] > QUIETA or not aparatos.vale(s["aparato"]):
            del _SESIONES[_huella(dicha)]
            return ""
        if toca:
            s["vez"] = _TOCADA[0] = time.monotonic()
        return s["aparato"]


def cierra_sesion(dicha: str) -> None:
    with _OJO:
        _SESIONES.pop(_huella(dicha), None)


class PuertaNube(Puerta):
    direccion = ""               # https://..., por donde se entra desde fuera
    timeout = 90                 # segundos callado: nadie deja aqui una conexion abierta porque si

    def _mi_origen(self) -> str:
        return self.direccion

    # ───── Las galletas ─────

    def _galleta(self, nombre: str) -> str:
        try:
            hay = SimpleCookie(self.headers.get("Cookie") or "").get(nombre)
        except CookieError:
            return ""
        return hay.value if hay else ""

    def _pon(self, nombre: str, valor: str, dura: int | None = None) -> None:
        self._nuevas = [*getattr(self, "_nuevas", []), f"{nombre}={valor}; Path=/; Secure; HttpOnly; SameSite=Strict" + ("" if dura is None else f"; Max-Age={dura}")]

    def end_headers(self):
        for g in getattr(self, "_nuevas", []):
            self.send_header("Set-Cookie", g)
        self._nuevas = []
        self.send_header("X-Frame-Options", "DENY")
        va = getattr(pc.POR_ABRIR, "va", "")
        if va:                                     # un enlace que ha pulsado: lo abre su navegador, no el servidor
            self.send_header("X-Abre", urllib.parse.quote(va, safe=":/?#[]@!$&'()*+,;=%~"))
            pc.POR_ABRIR.va = ""
        super().end_headers()

    # ───── Que se le da a cada uno ─────

    def do_GET(self):
        ruta = self.path.split("?", 1)[0]
        dentro = sesion(self._galleta(SESION))
        if ruta == "/LIV.apk":                     # sin PIN: quien la baja sabe ya la direccion, y dentro no lleva nada mas
            try:
                self._responde(app_android.entrega(self.direccion), app_android.TIPO, 200, {"Content-Disposition": 'attachment; filename="LIV.apk"'})
            except Fallo as exc:
                self._falla(exc)
            except OSError:
                self._falla(Fallo("Ahora mismo no puedo darte la app. Prueba en un momento.", "APP_LUEGO", 503))
            return
        if ruta in ENTRADA:
            nombre, tipo = ENTRADA[ruta]
        elif not dentro:
            self._cabeceras(303, "text/plain; charset=utf-8", 0, {"Location": "/"})
            return
        else:
            hay = ARCHIVOS["/"] if ruta == "/liv" else ARCHIVOS.get(ruta)
            if hay is None:
                self._responde(b"No existe.", "text/plain; charset=utf-8", 404)
                return
            nombre, tipo = hay
        texto = tipo.startswith(("text/", "application/json", "application/manifest", "image/svg+xml"))
        crudo = (WEB / nombre).read_bytes()
        self._responde(crudo.replace(*DE_APP, 1) if ruta == "/liv" else crudo, tipo + ("; charset=utf-8" if texto else ""))

    def _cuerpo(self) -> bytes:
        """Primero quien es, y luego lo que trae."""
        quiere = self.path
        try:
            if quiere.startswith("/entra/"):
                cabe = CABE_ENTRADA
                if self.headers.get("Origin") != self.direccion:
                    raise Fallo("Esa petición no viene de la página de LIV.", "ORIGEN", 403)
            elif quiere == "/gemela/entra":
                cabe = CABE_ENTRADA
            elif quiere.startswith("/gemela/"):
                cabe = CABE_GEMELA
                dicha = self.headers.get("Authorization") or ""
                self._pc = aparatos.de_llave(dicha[7:] if dicha.startswith("Bearer ") else "", "pc")
                if self._pc is None:
                    raise Fallo("El servidor ya no reconoce a la LIV de este PC. Enlázala otra vez con un código nuevo.", "APARATO_NO", 403)
            else:
                if self.headers.get("Origin") != self.direccion:
                    raise Fallo("Esa petición no viene de la página de LIV.", "ORIGEN", 403)
                self._quien = sesion(self._galleta(SESION), quiere[len("/api/"):] not in SOLAS)
                if not self._quien:
                    raise Fallo("Hay que volver a poner el PIN.", "SESION_FUERA", 401)
                return super()._cuerpo()
            try:
                largo = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                largo = -1
            if not 0 <= largo <= cabe:
                raise Fallo("Eso es demasiado grande.", "GRANDE", 413)
        except Fallo:
            self.close_connection = True
            raise
        return self.rfile.read(largo) if largo else b""

    def _atiende(self):
        if not self.path.startswith(("/entra/", "/gemela/")):
            super()._atiende()
            return
        crudo = self._cuerpo()
        try:
            dato = json.loads(crudo or b"{}")
        except ValueError:
            dato = None
        if not isinstance(dato, dict):
            raise Fallo("Petición ilegible.", "ILEGIBLE", 400)
        if self.path.startswith("/entra/"):
            self._entra(self.path[len("/entra/"):], dato)
        else:
            try:
                self._gemela(self.path[len("/gemela/"):], dato)
            except gemela.Ocupado as exc:          # no es un fallo: el PC vuelve en unos segundos
                raise Fallo("Ahora mismo se está tocando eso.", "GEMELA_OCUPADO", 409) from exc

    # ───── Entrar ─────

    def _entra(self, que: str, dato: dict) -> None:
        if que == "estado":
            suyo = aparatos.de_llave(self._galleta(APARATO), "ventana")
            dentro = bool(suyo) and sesion(self._galleta(SESION)) == suyo["id"]
            self._responde(_json({"aparato": suyo["nombre"] if suyo else "", "clave": self.liv.clave if dentro else "", "app": app_android.VERSION if app_android.hay() else 0}))
        elif que == "alta":
            suyo, llave = aparatos.alta(dato.get("codigo"), dato.get("nombre"), "ventana", str(dato.get("pin") or ""))
            pon_zona(dato.get("zona"))
            self._pon(APARATO, llave, ANYO)
            self._pon(SESION, abre_sesion(suyo["id"]))
            self._responde(_json({"clave": self.liv.clave}))
        elif que == "pin":
            suyo = aparatos.de_llave(self._galleta(APARATO), "ventana")
            if suyo is None:
                raise Fallo("Este aparato ya no está dado de alta.", "APARATO_NO", 403)
            aparatos.comprueba(suyo["id"], dato.get("pin"))
            pon_zona(dato.get("zona"))
            self._pon(SESION, abre_sesion(suyo["id"]))
            self._responde(_json({"clave": self.liv.clave}))
        elif que == "aviso":                       # un boton de un recordatorio, con LIV cerrada: el aparato si, el PIN no
            if aparatos.de_llave(self._galleta(APARATO), "ventana") is None:
                raise Fallo("Este aparato ya no está dado de alta.", "APARATO_NO", 403)
            with cierre.trabaja("aviso"):
                empuja.contesta(str(dato.get("id") or ""), str(dato.get("hace") or ""))
            self._responde(_json({"vale": True}))
        elif que == "voz":                         # la app de Android dice un recordatorio con LIV cerrada
            if aparatos.de_llave(self._galleta(APARATO), "ventana") is None:
                raise Fallo("Este aparato ya no está dado de alta.", "APARATO_NO", 403)
            with cierre.trabaja("aviso"):
                audio = empuja.voz(str(dato.get("id") or ""))
            self._responde(audio, "audio/mpeg")
        elif que == "sal":
            cierra_sesion(self._galleta(SESION))
            self._pon(SESION, "", 0)
            self._responde(_json({"fuera": True}))
        else:
            raise Fallo("No existe.", "NO_EXISTE", 404)

    # ───── El PC ─────

    def _gemela(self, que: str, dato: dict) -> None:
        if que == "entra":
            suyo, llave = aparatos.alta(dato.get("codigo"), dato.get("nombre"), "pc")
            self._responde(_json({"llave": llave, "hueco": suyo["hueco"], "casa": aparatos.casa(), "formato": gemela.FORMATO, "vacio": gemela.vacio(), "version": VERSION}))
            return
        aparatos.visto(self._pc["id"])
        if que == "estado":
            toca = bool(dato.get("lleva")) and gemela.pc_vivo(self._pc["id"])       # esta encendido: lo de fondo lo hace un PC, uno solo
            gemela.oye_cuenta(dato, self._pc["id"])
            self._responde(_json({**gemela.estado(self._pc["id"]), "te_toca": toca, "casa": aparatos.casa(), "version": VERSION}))
        elif que == "dame" and "cuales" in dato:
            self._responde(_json({"datos": gemela.dame_varios(dato["cuales"], dato.get("eran"), self._pc["id"])}))
        elif que == "pon" and "van" in dato:
            gemela.pon_varios(dato["van"], self._pc["id"])
            self._responde(_json({"vale": True}))
        elif que == "dame":
            hay = gemela.dame(str(dato.get("cual") or ""), self._pc["id"])
            self._responde(_json({"marca": gemela.marca(hay), "hay": hay is not gemela.mezcla.NADA, "dato": None if hay is gemela.mezcla.NADA else hay}))
        elif que == "pon":
            self._responde(_json({"marca": gemela.pon(str(dato.get("cual") or ""), str(dato.get("era") or ""), dato.get("dato"), self._pc["id"])}))
        elif que == "suelto":
            if "era" in dato:
                gemela.pon_suelto(str(dato.get("cual") or ""), str(dato["era"] or ""), dato.get("datos"))
                self._responde(_json({"vale": True}))
            else:
                self._responde(_json({"datos": gemela.lee_suelto(str(dato.get("cual") or ""))}))
        elif que == "coge":                        # lo que se pidio desde la tablet para hacerlo en el PC
            self._responde(_json(para_pc.coge(str(dato.get("pedido") or ""), self._pc["id"])))
        elif que == "avisa":                       # algo que ha visto la LIV del PC, con la persona fuera
            empuja.llega(dato)
            self._responde(_json({"vale": True}))
        elif que == "adios":
            gemela.pc_vivo(self._pc["id"], False)
            self._responde(_json({"vale": True}))
        elif que == "claves":
            self._responde(_json({"puestas": pon_claves(dato)}))
        elif que == "fuera":                       # el PC se desenlaza
            self._quita(self._pc["id"])
            self._responde(_json({"vale": True}))
        elif que == "aparatos":
            self._responde(_json(self._los_aparatos(dato, self._pc["id"])))
        else:
            raise Fallo("No existe.", "NO_EXISTE", 404)

    def _quita(self, cual: str) -> None:
        aparatos.quita(cual)
        if dice := gemela.olvida(cual):
            self.liv.decir.append(dice)

    def _los_aparatos(self, dato: dict, este: str) -> dict:
        nuevo = None
        if dato.get("quita"):
            self._quita(str(dato["quita"]))
        elif dato.get("nuevo"):
            nuevo = aparatos.codigo(str(dato["nuevo"]), este if dato.get("pasa") is True and dato["nuevo"] == "ventana" else "")
        return {"aparatos": aparatos.lista(este), "nuevo": nuevo, "direccion": self.direccion}

    def _nube(self, dato: dict) -> dict:
        """El apartado «Nube» de los ajustes, en la ventana del servidor."""
        if dato.get("sal"):
            cierra_sesion(self._galleta(SESION))
            self._pon(SESION, "", 0)
            return {"fuera": True}
        suyos = empuja.desde_ventana(self._quien, dato["avisos"]) if isinstance(dato.get("avisos"), dict) else empuja.estado(self._quien)
        return {"servidor": True, **self._los_aparatos(dato, self._quien), "avisos": suyos, "app": app_android.VERSION if app_android.hay() else 0, "dice": suyos.pop("dice", "")}


def pon_zona(dicha) -> None:
    """La hora del sitio donde esta la persona. El servidor suele estar en otro pais, y «manana a las nueve» es a las nueve de ella."""
    dicha = str(dicha or "")
    if not re.fullmatch(r"[A-Za-z0-9_+-]{1,40}(/[A-Za-z0-9_+-]{1,40}){0,2}", dicha) or dicha == lugar.ajustes().get("zona") or not hasattr(time, "tzset"):
        return
    try:
        zoneinfo.ZoneInfo(dicha)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        return
    lugar.ajusta(zona=dicha)
    os.environ["TZ"] = dicha
    time.tzset()


def pon_claves(dato: dict) -> list[str]:
    """Las claves que la persona manda desde su PC con un clic. Se cierran con la llave de este servidor nada mas llegar."""
    puestas = []
    if dato.get("clave"):
        nube.guarda_clave(dato["clave"])
        puestas.append("Claude")
    if dato.get("voz"):
        cofre.pon_suelta(lugar.CLAVE_VOZ, str(dato["voz"]).strip())
        puestas.append("ElevenLabs")
    cuenta = dato.get("correo")
    if isinstance(cuenta, dict) and cuenta.get("clave") and correo.DIRECCION.fullmatch(str(cuenta.get("direccion") or "")):
        lugar.guarda(lugar.CORREO, {**{k: v for k, v in cuenta.items() if k != "clave"}, "secreto": cofre.cifra(str(cuenta["clave"]))})
        # Las demas, si el PC las dice: una LIV de antes no sabe de ellas, y entonces se dejan las que haya.
        demas = dato.get("correos")
        if isinstance(demas, list):
            buzones.pon_las_demas([{**{k: v for k, v in c.items() if k != "clave"}, "secreto": cofre.cifra(str(c["clave"]))} for c in demas if isinstance(c, dict) and c.get("clave")])
        correo.estrena()
        puestas.append(f"los {len(buzones.cuentas())} correos" if buzones.varias() else "el correo")
    if dato.get("monday"):
        llaves.pon("monday", "token", str(dato["monday"]))
        llaves.guarda("monday", puesta=True)
        puestas.append("Monday")
    if isinstance(dato.get("ajustes"), dict):
        lugar.ajusta(**{k: v for k, v in dato["ajustes"].items() if k in enlace.AJUSTES})
    return puestas
