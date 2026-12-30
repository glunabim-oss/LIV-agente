"""Las cuentas de correo puestas, y de cual es cada correo.

Un correo se dice por su numero y su carpeta, y el numero 45 de una cuenta no es el 45 de la otra. Con una sola cuenta no
hace falta decir mas. Con varias, la carpeta lleva delante su cuenta («ana@acme.test: Enviados»): la marca viaja con el
correo por la lista, la tarjeta, lo que se le cuenta a Claude y lo que queda guardado, y vuelve con el. Asi leerlo,
contestarlo, borrarlo o registrar su pago va por fuerza a su buzon.

Con varias y sin marca no se elige ninguna: se dice que falta. Aqui nada supone una cuenta.

La primera sigue en su archivo de siempre, y una LIV de antes la entiende; las demas van aparte. Las contrasenas, cifradas.
Cada cuenta puede ser de una empresa: los formatos usan la de su empresa principal.
"""
from __future__ import annotations

import os
import re
import threading

from . import lugar
from .errores import Fallo

DIRECCION = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
                       r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+")
MARCADA = re.compile(rf"\s*({DIRECCION.pattern}):\s*(.*)", re.S)
LLAVE = re.compile(rf"({DIRECCION.pattern})\|(.*)\|(\d+)", re.S)
TOPE = 4
CERROJO = threading.RLock()


# ───── Las que hay ─────

def _entiende(got) -> dict | None:
    if not isinstance(got, dict) or not DIRECCION.fullmatch(str(got.get("direccion") or "")):
        return None
    try:
        return {**got, "imap": (str(got["imap"][0]), int(got["imap"][1])),
                "smtp": (str(got["smtp"][0]), int(got["smtp"][1]), str(got["smtp"][2]))}
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _demas() -> dict:
    """Las que no son la primera, y de cual era lo que se guardo sin marca, cuando solo habia una."""
    got = lugar.lee(lugar.CORREOS, None)
    got = got if isinstance(got, dict) else {}
    suyas = got.get("cuentas") if isinstance(got.get("cuentas"), list) else []
    return {"cuentas": [c for c in map(_entiende, suyas) if c], "antes": str(got.get("antes") or "")}


def _todas() -> tuple[list[dict], dict]:
    demas = _demas()
    out = []
    for c in [_entiende(lugar.lee(lugar.CORREO, None)), *demas["cuentas"]]:
        if c and not any(igual(c["direccion"], o["direccion"]) for o in out):
            out.append(c)
    return out, demas


def igual(una, otra) -> bool:
    return str(una or "").strip().lower() == str(otra or "").strip().lower()


def cuentas() -> list[dict]:
    """Todas, la primera delante. La contrasena va dentro, cifrada."""
    return _todas()[0]


def varias() -> bool:
    """Si hay que decir de cual es cada correo. Lo dice el archivo de las demas: que la primera no se pueda leer no deja a la otra
    como si fuera la unica."""
    return bool(_demas()["cuentas"])


def propias() -> set[str]:
    return {c["direccion"].lower() for c in cuentas()}


def cuenta(cual=None) -> dict | None:
    """Una por su direccion; sin decir cual, la primera."""
    hay = cuentas()
    return next((c for c in hay if cual is None or igual(c["direccion"], cual)), None)


def _se_dicen(hay: list[dict]) -> str:
    return "; ".join(c["direccion"] + (f" ({e['nombre']})" if (e := empresa(c)) else "") for c in hay)


def exige(cual=None) -> dict:
    """La cuenta con la que se va a hacer algo. Sin decir cual solo vale si hay una."""
    hay = cuentas()
    if not hay:
        raise Fallo("No hay ninguna cuenta de correo puesta. Dile que pulse «correo», arriba en la ventana, y "
                    "ponga su dirección y una contraseña de aplicación.", "CORREO_SIN_CUENTA", 409)
    if cual:
        una = next((c for c in hay if igual(c["direccion"], cual)), None)
        if una is None:
            raise Fallo(f"La cuenta «{str(cual)[:120]}» no está puesta en LIV. Están: {_se_dicen(hay)}.", "CORREO_CUENTA", 409)
        return una
    if varias():
        raise que_cual(hay)
    return hay[0]


def que_cual(hay: list[dict] | None = None, porque: str = "") -> Fallo:
    dichas = _se_dicen(hay or cuentas())
    fallo = Fallo((porque or "Hay varias cuentas de correo puestas y no has dicho de cuál se trata.") + f" Son: {dichas}. Dilo en `cuenta`; si no lo sabes de "
                  "seguro, pregúntaselo a la persona. No lo supongas: un correo no puede salir desde la empresa que no es.", "CORREO_CUAL", 409)
    fallo.claro = (porque or "Tienes varias cuentas de correo.") + " Elige con cuál."
    return fallo


def elige(dicho) -> dict:
    """La cuenta que nombra la persona o el modelo: por su direccion entera, o por su empresa."""
    texto = str(dicho or "").strip()
    if not texto:
        return exige()
    if "@" in texto:
        return exige(texto.strip("<> "))
    from . import empresas                         # aqui y no arriba: empresas llega hasta este modulo
    hay = cuentas()
    if not hay:
        return exige()
    una = empresas.una(texto)
    suyas = [c for c in hay if empresa_id(c) == (una["de"] or una["id"])]
    if len(suyas) == 1:
        return suyas[0]
    if suyas:
        raise que_cual(suyas, f"Hay varias cuentas de {una['nombre']}.")
    raise Fallo(f"Ninguna cuenta de correo está marcada como de {una['nombre']}. Están: {_se_dicen(hay)}. Se dice en Ajustes, «correo». "
                "Pregúntale a la persona con cuál, y pon su dirección en `cuenta`.", "CORREO_CUAL", 409)


# ───── De que empresa ─────

def empresa(c: dict) -> dict | None:
    """La empresa principal de una cuenta, si se ha dicho y sigue estando."""
    from . import empresas
    hay = empresas.lista()
    suya = next((e for e in hay if e["id"] == c.get("empresa")), None)
    return next((e for e in hay if e["id"] == suya["de"]), None) if suya and suya["de"] else suya


def principales() -> list[dict]:
    """Las empresas entre las que se elige la de una cuenta: los formatos no tienen correo suyo."""
    from . import empresas
    return [{k: e[k] for k in ("id", "nombre", "color")} for e in empresas.lista() if not e["de"]]


def empresa_id(c: dict) -> str:
    return (empresa(c) or {}).get("id", "")


def de_empresa(cual: str) -> list[dict]:
    return [c for c in cuentas() if cual and empresa_id(c) == cual]


def _por_dominio(direccion: str) -> str:
    """La empresa que se llama como el dominio («ana@acme.test», Acme). Se ve al poner la cuenta, y se cambia alli."""
    from . import agenda, empresas
    sin = lambda t: re.sub(r"[^a-z0-9]", "", agenda._plano(t))         # noqa: E731
    dominio = sin(direccion.rsplit("@", 1)[1].split(".")[0])
    son = {e["de"] or e["id"] for e in empresas.lista() if sin(e["nombre"]) == dominio}
    return son.pop() if len(son) == 1 else ""


def pon_empresa(direccion, cual) -> None:
    """La persona dice de que empresa es una cuenta; vacio, de ninguna en concreto."""
    from . import empresas
    una = empresas.una(cual) if cual else None
    with CERROJO:
        guarda({**exige(direccion), "empresa": (una["de"] or una["id"]) if una else ""})


# ───── La marca ─────

def separa(carpeta) -> tuple[str, str]:
    """(la cuenta que lleva delante o vacio, la carpeta sola)."""
    hallado = MARCADA.fullmatch(str(carpeta or ""))
    return (hallado[1], hallado[2].strip()) if hallado else ("", str(carpeta or ""))


def marca(direccion: str, sola: str) -> str:
    """Como se dice una carpeta de esa cuenta: con la marca, salvo si es la unica que hay."""
    if not direccion or not varias() and igual((cuenta() or {}).get("direccion", direccion), direccion):
        return sola
    return f"{direccion}: {sola}"


def de_carpeta(carpeta) -> tuple[dict, str]:
    """La cuenta y la carpeta que dice una carpeta, con su marca o sin ella."""
    direccion, sola = separa(carpeta)
    return exige(direccion or None), sola


def donde(cual="", carpeta="") -> str:
    """Juntar una cuenta dicha aparte con una carpeta. Si cada una dice una cuenta distinta, no se sigue."""
    direccion, sola = separa(carpeta)
    if not cual:
        return str(carpeta or "")
    una = elige(cual)["direccion"]
    if direccion and not igual(direccion, una):
        raise Fallo(f"Ese correo está en la cuenta {direccion}, y no en {una}: se lee y se contesta desde la que lo recibió.", "CORREO_OTRA_CUENTA", 409)
    return marca(una, sola)


def llave(carpeta, numero) -> str:
    """Un correo dicho entero, para guardarlo: su cuenta, su carpeta y su numero. No cambia aunque luego se ponga otra cuenta."""
    una, sola = de_carpeta(carpeta)
    return f"{una['direccion']}|{sola}|{numero}"


def de_llave(dicha, si_no: str = "") -> str:
    """La carpeta de un correo guardado, dicha como toca ahora."""
    hallado = LLAVE.fullmatch(str(dicha or ""))
    return marca(hallado[1], hallado[2]) if hallado else si_no


def guardada(direccion, carpeta) -> str:
    """Igual, de lo que se guardo con la cuenta al lado. Sin ella es de cuando solo habia una."""
    ya, sola = separa(carpeta)
    return marca(ya or str(direccion or "") or _demas()["antes"], sola)


# ───── Guardarlas ─────

def _escribe(ruta, dato: dict) -> None:
    try:
        lugar.guarda(ruta, dato)
        os.chmod(ruta, 0o600)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar la cuenta ({type(exc).__name__}).", "CORREO_DISCO", 500) from exc


def cabe(direccion: str) -> None:
    hay = cuentas()
    if len(hay) >= TOPE and not any(igual(c["direccion"], direccion) for c in hay):
        raise Fallo(f"Caben {TOPE} cuentas de correo. Quita alguna antes.", "CORREO_MUCHAS", 409)


def guarda(dato: dict, otra: bool = False) -> None:
    """Una cuenta comprobada: la que ya estaba se pone al dia; una nueva se anade si es `otra`, y si no sustituye a la primera."""
    with CERROJO:
        cabe(dato["direccion"])
        hay, demas = _todas()
        ya = next((c for c in hay if igual(c["direccion"], dato["direccion"])), None)
        if "empresa" not in dato:
            dato = {**dato, "empresa": (ya or {}).get("empresa") or _por_dominio(dato["direccion"])}
        dato = {**dato, "imap": list(dato["imap"]), "smtp": list(dato["smtp"])}
        de_las_demas = any(igual(c["direccion"], dato["direccion"]) for c in demas["cuentas"])
        if de_las_demas or otra and hay and ya is None:
            suyas = [dato if igual(c["direccion"], dato["direccion"]) else c for c in demas["cuentas"]] + ([] if de_las_demas else [dato])
            _escribe(lugar.CORREOS, {"cuentas": suyas, "antes": demas["antes"] or hay[0]["direccion"]})
        else:
            _escribe(lugar.CORREO, dato)


def quita(cual=None) -> None:
    """Quitar una cuenta de este sitio. Si es la primera y hay mas, la siguiente pasa a su lugar."""
    with CERROJO:
        hay, demas = _todas()
        fuera = exige(cual)["direccion"] if hay else ""
        quedan = [c for c in demas["cuentas"] if not igual(c["direccion"], fuera)]
        if len(quedan) != len(demas["cuentas"]):
            _escribe(lugar.CORREOS, {**demas, "cuentas": quedan})
            if hay and igual(hay[0]["direccion"], fuera):
                _borra()                          # estaba repetida, de un cierre a medias
        elif quedan:
            _escribe(lugar.CORREO, quedan[0])       # si se corta aqui, esta en los dos sitios y se lee una vez
            _escribe(lugar.CORREOS, {**demas, "cuentas": quedan[1:]})
        else:
            _borra()


def _borra() -> None:
    try:
        lugar.CORREO.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise Fallo(f"No se ha podido quitar la cuenta ({type(exc).__name__}).", "CORREO_DISCO", 500) from exc


def pon_las_demas(otras: list[dict]) -> None:
    """Las que manda el PC a su servidor, ademas de la primera. Vacio: solo tiene una."""
    with CERROJO:
        demas, primera = _demas(), _entiende(lugar.lee(lugar.CORREO, None))
        otras = [{**c, "imap": list(c["imap"]), "smtp": list(c["smtp"])} for c in map(_entiende, otras[:TOPE - 1]) if c]
        if otras or demas["cuentas"]:
            _escribe(lugar.CORREOS, {"cuentas": otras, "antes": demas["antes"] or (primera or {}).get("direccion", "")})
