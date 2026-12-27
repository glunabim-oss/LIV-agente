"""El permiso de BIMcollab: entrar con la cuenta de la persona, en su navegador, sin que LIV vea la contrasena.

BIMcollab no da llaves: cada programa necesita un «cliente» (un ID y un secreto) que ellos entregan por
correo para unos espacios y una direccion de vuelta concretos. Por eso la direccion de vuelta de LIV es fija:
es la misma que usa su espacio de pruebas (Playground), asi que los datos de alli tambien valen.

Con el permiso se reciben dos llaves: una de una hora, que solo vive en memoria, y otra para renovarla. Esa
cambia cada vez que se usa, y vale 15 dias sin usarla y 30 como mucho: una vez al mes hay que volver a entrar.

La que renueva va en un archivo suyo (`bimcollab.json`), y no con las demas, porque la cambia el conector, que es
otro proceso: si los dos escribieran en el mismo archivo, uno podria borrar lo del otro. Lo escribe LIV al dar
el permiso, con el conector cerrado, y despues solo el conector.
"""
from __future__ import annotations

import base64
import http.client
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from . import cofre, llaves, lugar, vuelta
from .errores import Fallo

CUAL = "bimcollab"
VERSION = "bc_2.1"
SITIO, PUERTO, CAMINO = "localhost", 5000, "/Callback"
VUELTA = f"http://{SITIO}:{PUERTO}{CAMINO}"        # la que hay que decirles al pedir el cliente, letra por letra
ALCANCE = "openid offline_access bcf"
PLAZO = 25
CASA = re.compile(r"[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)*\.bimcollab\.com")
IDENT = re.compile(r"[\x21-\x7e]{3,200}")          # no dicen que forma tienen: solo que no lleva espacios

_ACCESO: list = ["", 0.0]                          # la llave de una hora: solo en memoria
_CURSO: list = [{}]                                # como va el permiso que se esta pidiendo
_CERROJO = threading.RLock()


# ───── El espacio y el cliente ──────────────────────────────────────────

def espacio(dicho) -> str:
    """El espacio, dicho de cualquier manera: «miempresa» o la direccion entera. Sale como direccion."""
    texto = str(dicho or "").strip().strip("\"'<>").lower()
    texto = re.sub(r"^https?://", "", texto).split("/")[0].split("?")[0].rstrip(".")
    if texto and "." not in texto:
        texto += ".bimcollab.com"
    if not CASA.fullmatch(texto):
        raise Fallo("Ese no es un espacio de BIMcollab: es lo que va delante de «.bimcollab.com» cuando entras en su web.",
                    "BIMCOLLAB_ESPACIO", 400)
    return "https://" + texto


def pon_cliente(donde, ident, secreto) -> None:
    donde, ident, secreto = espacio(donde), str(ident or "").strip(), str(secreto or "").strip()
    if not IDENT.fullmatch(ident) or not IDENT.fullmatch(secreto):
        raise Fallo("El ID de cliente y el secreto van sin espacios. Cópialos otra vez del correo de BIMcollab.", "BIMCOLLAB_CLIENTE", 400)
    olvida_permiso()                               # el de antes era de otro cliente o de otro espacio
    llaves.guarda(CUAL, espacio=donde, cliente=ident, puesta=False)
    llaves.pon(CUAL, "secreto", secreto)


def hay_cliente() -> bool:
    dato = llaves.lee(CUAL)
    return bool(dato.get("espacio") and dato.get("cliente")) and llaves.hay(CUAL, "secreto")


def base() -> str:
    casa = str(llaves.lee(CUAL).get("espacio") or "")
    if not casa.startswith("https://") or not CASA.fullmatch(casa[8:]):
        raise Fallo("Falta decir cuál es tu espacio de BIMcollab. Ponlo en «Conexiones».", "BIMCOLLAB_SIN_CLIENTE", 409)
    return casa


def _cliente() -> tuple[str, str]:
    ident, secreto = str(llaves.lee(CUAL).get("cliente") or ""), llaves.saca(CUAL, "secreto")
    if not (ident and secreto):
        raise Fallo("Faltan los datos de tu cliente de BIMcollab. Ponlos en «Conexiones».", "BIMCOLLAB_SIN_CLIENTE", 409)
    return ident, secreto


# ───── La llave que renueva ─────────────────────────────────────────

def dado() -> bool:
    dato = lugar.lee(lugar.BIMCOLLAB, {})
    return isinstance(dato, dict) and bool(dato.get("renueva"))


def _guarda_permiso(llave: str) -> None:
    lugar.guarda(lugar.BIMCOLLAB, {"renueva": cofre.cifra(llave), "cuando": time.time()})


def olvida_permiso() -> None:
    _ACCESO[:] = ["", 0.0]
    if dado():
        lugar.guarda(lugar.BIMCOLLAB, {})


def _permiso() -> str:
    dato = lugar.lee(lugar.BIMCOLLAB, {})
    secreto = dato.get("renueva") if isinstance(dato, dict) else None
    if not secreto:
        raise Fallo("LIV no tiene permiso en BIMcollab. Pulsa «Conectar» en «Conexiones».", "BIMCOLLAB_SIN_PERMISO", 409)
    try:
        return cofre.abre(secreto)
    except (OSError, ValueError) as exc:
        raise Fallo("No puedo abrir el permiso de BIMcollab guardado en este PC. Pulsa «Conectar» otra vez.", "LLAVE_ROTA", 409) from exc


# ───── Hablar con su puerta ─────────────────────────────────────────

def es_suya(url) -> bool:
    """Si es una direccion de BIMcollab: a ninguna otra se le ensena una llave."""
    try:
        trozos = urllib.parse.urlsplit(str(url))
        return (trozos.scheme == "https" and trozos.port in (None, 443) and not trozos.username
                and bool(CASA.fullmatch((trozos.hostname or "").lower())))
    except ValueError:
        return False


class _Quieto(urllib.request.HTTPRedirectHandler):
    """Un salto se llevaria la llave detras: no se sigue ninguno."""

    def redirect_request(self, *_a):
        return None


def _abre(peticion, espera: float = PLAZO):
    return urllib.request.build_opener(_Quieto).open(peticion, timeout=espera)


def _puertas() -> dict:
    """Donde se entra y donde se canjea. Lo dice su propio espacio, y es publico."""
    try:
        with _abre(urllib.request.Request(f"{base()}/bcf/{VERSION}/auth", headers={"Accept": "application/json", "User-Agent": "LIV"})) as r:
            dato = json.loads(r.read(100_000).decode("utf-8-sig"))
    except urllib.error.HTTPError as exc:
        raise Fallo(f"El espacio «{base()[8:]}» no contesta como BIMcollab (error {exc.code}). Mira si está bien escrito.",
                    "BIMCOLLAB_ESPACIO", 502) from None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise Fallo(f"No he podido llegar a «{base()[8:]}» ({type(getattr(exc, 'reason', exc)).__name__}). Mira si el espacio está bien escrito.",
                    "BIMCOLLAB_RED", 502) from None
    dato = dato if isinstance(dato, dict) else {}
    entra, canjea = str(dato.get("oauth2_auth_url") or ""), str(dato.get("oauth2_token_url") or "")
    if not es_suya(entra) or not es_suya(canjea):
        raise Fallo("BIMcollab no ha dicho por dónde se entra.", "BIMCOLLAB_RARO", 502)
    return {"entra": entra, "canjea": canjea}


def _pide(url: str, campos: dict, en_cuerpo: bool = False) -> dict:
    """Una peticion a su puerta. El cliente va en la cabecera, como dicen ellos; los errores salen sin lo mandado."""
    ident, secreto = _cliente()
    if not es_suya(url):
        raise Fallo("Esa dirección no es de BIMcollab.", "BIMCOLLAB_RARO", 502)
    cabeceras = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", "User-Agent": "LIV"}
    if en_cuerpo:
        campos = {**campos, "client_id": ident, "client_secret": secreto}
    else:
        cabeceras["Authorization"] = "Basic " + base64.b64encode(f"{ident}:{secreto}".encode()).decode("ascii")
    try:
        with _abre(urllib.request.Request(url, data=urllib.parse.urlencode(campos).encode("ascii"), headers=cabeceras)) as r:
            crudo = r.read(200_000)
    except urllib.error.HTTPError as exc:
        try:
            dicho = json.loads(exc.read(20_000).decode("utf-8", "replace"))
        except (OSError, ValueError):
            dicho = {}
        cual = str(dicho.get("error") or "")[:60] if isinstance(dicho, dict) else ""
        if cual == "invalid_client" and not en_cuerpo:
            # Un secreto con «+» o «%» se puede leer mal en la cabecera. En el cuerpo no hay duda, y tambien lo admiten.
            return _pide(url, campos, True)
        if cual == "invalid_grant":
            raise Fallo("BIMcollab ya no acepta el permiso que le diste a LIV (dura 30 días como mucho). Pulsa «Conectar» otra vez en "
                        "«Conexiones».", "BIMCOLLAB_CADUCA", 401) from None
        if cual in ("invalid_client", "unauthorized_client"):
            raise Fallo("BIMcollab no reconoce el ID de cliente o su secreto para ese espacio. Cópialos otra vez.", "BIMCOLLAB_CLIENTE", 401) from None
        raise Fallo(f"BIMcollab ha contestado con un error ({cual or exc.code}).", "BIMCOLLAB_FALLO", 502) from None
    except (OSError, http.client.HTTPException) as exc:
        raise Fallo(f"No he podido hablar con BIMcollab ({type(getattr(exc, 'reason', exc)).__name__}).", "BIMCOLLAB_RED", 502) from None
    try:
        dato = json.loads(crudo.decode("utf-8-sig") or "{}")
    except ValueError:
        dato = {}
    return dato if isinstance(dato, dict) else {}


# ───── Pedir el permiso ─────────────────────────────────────────────

def como_va() -> dict:
    return dict(_CURSO[0])


def empieza(al_acabar=None, abre=None) -> str:
    """Abre BIMcollab en el navegador y se queda esperando la vuelta. Devuelve la direccion abierta."""
    ident, _secreto = _cliente()
    puertas, estado, (prueba, reto) = _puertas(), secrets.token_urlsafe(24), vuelta.reto()
    curso = {"estado": "esperando", "dice": ""}
    with _CERROJO:
        _CURSO[0] = curso                          # uno nuevo deja sin valor al anterior, que suelta el puerto

    def canjea(codigo: str, vuelve: str) -> None:
        got = _pide(puertas["canjea"], {"grant_type": "authorization_code", "code": codigo, "redirect_uri": vuelve, "code_verifier": prueba})
        if not got.get("access_token") or not got.get("refresh_token"):
            raise Fallo("BIMcollab no ha dado un permiso que dure. Pulsa «Conectar» otra vez.", "BIMCOLLAB_CORTO", 502)
        dados = str(got.get("scope") or "").split()
        if dados and "bcf" not in dados:
            raise Fallo("En la página de BIMcollab ha quedado sin marcar el permiso para leer las incidencias (bcf). Pulsa «Conectar» "
                        "otra vez y acéptalo.", "BIMCOLLAB_CORTO", 403)
        _guarda_permiso(str(got["refresh_token"]))
    for intento in range(12):
        try:
            vuelve = vuelta.escucha("BIMcollab", estado, canjea, curso, lambda: _CURSO[0] is curso, al_acabar, SITIO, PUERTO, CAMINO)
            break
        except OSError:                            # el de un intento anterior tarda un segundo en soltarlo
            if intento == 11:
                curso.update(estado="fallo", dice="")
                raise Fallo(f"Otro programa está usando el puerto {PUERTO} de este PC, y BIMcollab solo puede volver por ahí. "
                            "Ciérralo y pulsa «Conectar» otra vez.", "BIMCOLLAB_PUERTO", 409) from None
            time.sleep(0.25)
    url = puertas["entra"] + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": ident, "redirect_uri": vuelve, "scope": ALCANCE, "state": estado,
        "code_challenge": reto, "code_challenge_method": "S256"})
    (abre or webbrowser.open)(url)
    return url


def acceso(otra: bool = False) -> str:
    """La llave de una hora, renovada cuando toca. `otra`: aunque parezca buena, pedir una nueva."""
    with _CERROJO:
        if _ACCESO[0] and time.time() < _ACCESO[1] and not otra:
            return _ACCESO[0]
        guardada = _permiso()
        try:
            got = _pide(_puertas()["canjea"], {"grant_type": "refresh_token", "refresh_token": guardada})
        except Fallo as fallo:
            otro = _permiso() if fallo.code == "BIMCOLLAB_CADUCA" else guardada
            if otro != guardada:                   # otro asistente lo ha renovado a la vez: vale el que ha dejado
                got = _pide(_puertas()["canjea"], {"grant_type": "refresh_token", "refresh_token": otro})
            else:
                if fallo.code == "BIMCOLLAB_CADUCA":
                    olvida_permiso()               # ya no vale: que la ventana lo diga
                raise
        if not got.get("access_token"):
            raise Fallo("BIMcollab no ha renovado el permiso.", "BIMCOLLAB_FALLO", 502)
        if got.get("refresh_token"):
            _guarda_permiso(str(got["refresh_token"]))
        try:
            dura = max(60, int(got.get("expires_in") or 3600))
        except (TypeError, ValueError):
            dura = 3600
        _ACCESO[:] = [str(got["access_token"]), time.time() + dura - 60]
        return _ACCESO[0]


def quita() -> bool:
    """Olvida el permiso y le pide a BIMcollab que lo anule. Falso si no ha contestado."""
    with _CERROJO:
        _CURSO[0] = {}
        try:
            guardada = _permiso()
        except Fallo:
            guardada = ""
        bien = True
        if guardada:
            try:
                _pide(re.sub(r"/token$", "/revocation", _puertas()["canjea"]), {"token": guardada, "token_type_hint": "refresh_token"})
            except Fallo:
                bien = False
        olvida_permiso()
        return bien
