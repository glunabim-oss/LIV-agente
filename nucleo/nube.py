"""La conexion con Claude: el paquete, la clave, el cliente y lo que cuesta.

Aqui no se decide nada: `agente.py` decide. Esto es la parte aburrida, y la que
mas veces falla por motivos de fuera (sin paquete, sin clave, sin internet), asi
que cada fallo sale con su motivo y con lo que hay que hacer.
"""
from __future__ import annotations

import os
import threading
import time

from . import cofre, lugar, paquetes
from .errores import Fallo

# Precio oficial por millon de tokens: (entrada, salida, lectura de cache,
# escritura de cache). La escritura cuesta 1,25 veces la entrada.
PRECIOS = {
    "claude-opus-5-6":   (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5":  (0.10, 0.50, 0.01, 0.125),
}
NOMBRES = {"claude-opus-5-6": "Opus", "claude-sonnet-5-6": "Sonnet",
           "claude-haiku-5-5": "Haiku"}
MODELO = "claude-opus-5-6"
# «Auto»: la conversacion va con el rapido, y lo que pide pensar despacio se le
# consulta al capaz. Asi lo facil sale al momento y barato, y lo dificil no se improvisa.
AUTO, RAPIDO, CAPAZ = "auto", "claude-haiku-5-5", "claude-opus-5-6"
BUSQUEDA = 10.0 / 1000          # dolares por busqueda en internet

_CLIENTE = None


# ───── El paquete ─────────────────────────────────────────────────────────

def calienta() -> None:
    """Cargar el paquete de Claude al abrir: tarda uno o dos segundos, y si no
    los paga la primera frase. No llama a Claude ni gasta nada."""
    try:
        _sdk()
        if hay_clave():
            cliente()
    except Fallo:
        pass


def paquete_listo() -> bool:
    """Si el paquete de Claude se puede cargar. Mira, no carga."""
    return paquetes.hay("anthropic")


def _sdk():
    paquetes.al_camino()
    try:
        import anthropic
    except ImportError as exc:
        raise Fallo("Falta el paquete de Claude. Cierra LIV y vuelve a abrir "
                    "INICIAR_LIV.cmd con internet: lo instala solo.",
                    "SIN_PAQUETE", 409) from exc
    return anthropic


# ───── La clave ───────────────────────────────────────────────────────────

def hay_clave() -> bool:
    """Si hay con que llamar. No devuelve la clave: solo dice si esta."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return True
    try:
        return bool(cofre.lee_suelta(lugar.CLAVE))
    except OSError:
        return False


def _clave() -> str:
    got = os.environ.get("ANTHROPIC_API_KEY") or ""
    if not got:
        try:
            got = cofre.lee_suelta(lugar.CLAVE)
        except OSError:
            got = ""
    if not got:
        raise Fallo("Falta tu clave de Claude. Pegala en la pantalla de LIV.",
                    "SIN_CLAVE", 409)
    return got


def _pulida(valor) -> str:
    valor = "".join(str(valor or "").split())
    if not valor:
        raise Fallo("La clave esta vacia.", "CLAVE_VACIA", 400)
    if not valor.startswith("sk-ant-"):
        raise Fallo("Eso no parece una clave de Claude: empiezan por sk-ant-.",
                    "CLAVE_RARA", 400)
    return valor


def comprueba_clave(valor: str, hace=None) -> bool:
    """Pregunta a Claude si esa clave vale, antes de guardarla. No gasta nada.

    Devuelve True si Claude la acepta y False si no se ha podido preguntar (sin
    internet, Claude caido): entonces se guarda igual y se dice. Si Claude la
    rechaza, lanza el fallo y NO se guarda: una clave mal copiada no se queda
    puesta sin forma de saberlo.
    """
    valor = _pulida(valor)
    a = _sdk()
    preguntador = hace(valor) if hace else a.Anthropic(api_key=valor, max_retries=0, timeout=20.0)
    try:
        preguntador.models.list(limit=1)           # la llamada mas barata que pide la clave
    except a.AuthenticationError:
        raise Fallo("Claude no acepta esa clave. Copiala entera desde platform.claude.com "
                    "(API keys) y pegala otra vez.", "CLAVE_MALA", 401) from None
    except a.PermissionDeniedError:
        return True                                # la clave existe; lo que pueda hacer se vera al usarla
    except a.APIError:
        return False
    return True


def guarda_clave(valor: str) -> dict:
    valor = _pulida(valor)
    try:
        cofre.pon_suelta(lugar.CLAVE, valor)
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar la clave ({type(exc).__name__}).",
                    "CLAVE_DISCO", 500) from exc
    olvida_cliente()
    return {"guardada": True}


def quita_clave() -> dict:
    try:
        lugar.CLAVE.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise Fallo(f"No se ha podido borrar la clave ({type(exc).__name__}).",
                    "CLAVE_DISCO", 500) from exc
    olvida_cliente()
    return {"guardada": False}


# ───── El cliente ─────────────────────────────────────────────────────────

def cliente():
    """El cliente, guardado entre llamadas para no abrir conexion cada vez."""
    global _CLIENTE
    if _CLIENTE is None:
        _CLIENTE = _sdk().Anthropic(api_key=_clave(), max_retries=2, timeout=120.0)
    return _CLIENTE


def olvida_cliente() -> None:
    global _CLIENTE
    _CLIENTE = None


def traduce(exc) -> Fallo:
    """El fallo del paquete, dicho de forma que se pueda arreglar."""
    if isinstance(exc, Fallo):
        return exc
    try:
        a = _sdk()
    except Fallo as sin:
        return sin
    # Lo que dice la API, sin la respuesta entera: es lo que hay que leer.
    cuerpo = getattr(exc, "body", None)
    dicho = ""
    if isinstance(cuerpo, dict):
        dicho = str((cuerpo.get("error") or {}).get("message") or "")
    dicho = " ".join((dicho or str(exc)).split())[:300]
    if isinstance(exc, a.AuthenticationError):
        return Fallo("La clave de Claude no vale. Pega otra en la pantalla de LIV.",
                     "CLAVE_MALA", 401)
    if isinstance(exc, a.PermissionDeniedError):
        return Fallo("Tu clave no tiene permiso para esto. " + dicho, "CLAVE_PERMISO", 403)
    if isinstance(exc, a.NotFoundError):
        return Fallo("Ese modelo no esta disponible para tu cuenta. " + dicho,
                     "MODELO_FALTA", 404)
    if isinstance(exc, a.RateLimitError):
        return Fallo("Claude va saturado o has llegado a tu limite. Prueba en un "
                     "momento. " + dicho, "NUBE_LLENA", 429)
    if isinstance(exc, a.APIConnectionError):
        return Fallo("No hay conexion con Claude. Comprueba internet.", "SIN_RED", 503)
    if isinstance(exc, a.APIStatusError):
        codigo = getattr(exc, "status_code", 0)
        if codigo >= 500:
            return Fallo("Claude ha fallado por su lado. Prueba otra vez.", "NUBE_CAIDA", 502)
        return Fallo("Claude ha rechazado la peticion: " + dicho, "NUBE_RECHAZA", 502)
    return Fallo(f"Fallo hablando con Claude ({type(exc).__name__}): {dicho}",
                 "NUBE_FALLO", 502)


# ───── Lo que cuesta ──────────────────────────────────────────────────────

def coste(uso, modelo: str) -> dict:
    """Lo que costo una llamada, en dolares, a partir de lo que dice la API."""
    def n(nombre):
        try:
            return int(getattr(uso, nombre, 0) or 0)
        except (TypeError, ValueError):
            return 0
    entra, sale = n("input_tokens"), n("output_tokens")
    lee, escribe = n("cache_read_input_tokens"), n("cache_creation_input_tokens")
    busca = 0
    servidor = getattr(uso, "server_tool_use", None)
    if servidor is not None:
        try:
            busca = int(getattr(servidor, "web_search_requests", 0) or 0)
        except (TypeError, ValueError):
            busca = 0
    p = PRECIOS.get(modelo) or PRECIOS[MODELO]
    usd = (entra * p[0] + sale * p[1] + lee * p[2] + escribe * p[3]) / 1e6 + busca * BUSQUEDA
    return {"usd": round(usd, 6), "entra": entra, "sale": sale, "cache": lee,
            "escribe": escribe, "busquedas": busca}


_SUMA = threading.Lock()


def apunta(usd: float, en: str = "") -> dict:
    """Sumar al gasto del mes, y al del dia con el programa en que se trabajaba (`en`). Es una cuenta de LIV: la
    factura la da Anthropic."""
    mes = time.strftime("%Y-%m")
    with _SUMA:                   # leer, sumar y guardar de una vez: los encargos tambien apuntan
        got = lugar.lee(lugar.GASTO, {})
        if not isinstance(got, dict) or got.get("mes") != mes:
            got = {"mes": mes, "usd": 0.0, "llamadas": 0}
        got["usd"] = round(float(got.get("usd", 0.0)) + float(usd), 6)
        got["llamadas"] = int(got.get("llamadas", 0)) + 1
        dias = got["dias"] = got["dias"] if isinstance(got.get("dias"), dict) else {}
        hoy = dias.setdefault(time.strftime("%Y-%m-%d"), {})
        hoy[en or ""] = round(float(hoy.get(en or "", 0.0)) + float(usd), 6)
        try:
            lugar.guarda(lugar.GASTO, got)
        except OSError:
            pass                  # No poder apuntar no es motivo para no contestar.
    return got


TOPE_CODIGO = "TOPE_MES"
AVISA = 0.8                       # con esto gastado se avisa, antes de llegar


def tope_mes() -> float | None:
    """Lo mas que la persona quiere gastar en Claude al mes, en dolares. None: no ha puesto tope."""
    dicho = lugar.ajustes().get("tope_mes")
    return float(dicho) if isinstance(dicho, (int, float)) and not isinstance(dicho, bool) and 0 < dicho < 100_000 else None


def deja() -> None:
    """Antes de cada llamada a Claude: con el tope del mes alcanzado, no se hace."""
    tope = tope_mes()
    if tope is not None and float(gasto().get("usd", 0.0)) >= tope:
        raise Fallo(f"He llegado al tope de {_dolares(tope)} que pusiste para este mes, así que no gasto más en Claude. Puedes subirlo en "
                    "Ajustes, en «Gasto».", TOPE_CODIGO, 402)


def _dolares(n: float) -> str:
    return (f"{n:.0f}" if n == int(n) else f"{n:.2f}".replace(".", ",")) + " dólares"


def aviso_tope() -> str:
    """Lo que hay que decirle a la persona del tope del mes, una sola vez por escalon. Vacio si no toca."""
    tope = tope_mes()
    if tope is None:
        return ""
    with _SUMA:
        got = gasto()
        va = float(got.get("usd", 0.0))
        paso = 2 if va >= tope else 1 if va >= AVISA * tope else 0
        if not paso or (got.get("avisado") == paso and got.get("de") == tope) or (got.get("de") == tope and int(got.get("avisado") or 0) > paso):
            return ""
        try:
            lugar.guarda(lugar.GASTO, {**gasto_de_aqui(), "avisado": paso, "de": tope})
        except OSError:
            return ""
    if paso == 2:
        return f"He llegado al tope de {_dolares(tope)} de este mes en Claude. Hasta que lo subas en Ajustes, o empiece el mes, no puedo seguir."
    return f"Llevas gastados {_dolares(round(va, 2))} en Claude este mes, de los {_dolares(tope)} que pusiste como tope."


def pon_topes(dato: dict) -> dict:
    """Desde Ajustes: el tope del mes y los de un encargo o un modelado. Vacio quita el del mes."""
    cambia = {}
    for clave, menos, mas in (("tope_mes", 1.0, 5000.0), ("tope_modelo", 0.25, 20.0), ("tope_encargo", 0.05, 20.0)):
        if clave not in dato:
            continue
        dicho = dato[clave]
        if clave == "tope_mes" and dicho in (None, "", 0):
            cambia[clave] = None
            continue
        try:
            n = float(str(dicho).replace(",", ".").replace("$", "").strip())
        except ValueError:
            n = float("nan")
        if not menos <= n <= mas:
            raise Fallo(f"Pon una cantidad en dólares, entre {menos:g} y {mas:g}.".replace("0.", "0,"), "TOPE_RARO", 400)
        cambia[clave] = round(n, 2)
    if cambia:
        lugar.ajusta(**cambia)
    return topes()


def topes() -> dict:
    from . import encargos, modela               # aqui: los dos importan este modulo
    return {"mes": tope_mes(), "modelo": modela.tope(), "encargo": encargos.tope(), "gastado": round(float(gasto().get("usd", 0.0)), 2)}


def gasto_de_aqui() -> dict:
    """Lo apuntado en este sitio."""
    mes = time.strftime("%Y-%m")
    got = lugar.lee(lugar.GASTO, {})
    if not isinstance(got, dict) or got.get("mes") != mes:
        return {"mes": mes, "usd": 0.0, "llamadas": 0}
    return got


def gasto() -> dict:
    """Lo de este mes. El PC y el servidor gastan de la misma cuenta: con los dos enlazados, la suma."""
    got = gasto_de_aqui()
    otro = lugar.lee(lugar.GEMELA / "gasto-del-otro.json", {})
    if not isinstance(otro, dict) or otro.get("mes") != got["mes"]:
        return got
    return {**got, "usd": round(float(got.get("usd", 0.0)) + float(otro.get("usd") or 0.0), 6)}
