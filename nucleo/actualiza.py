"""LIV se pone al dia: mira si hay una version nueva, la baja y la deja lista para el siguiente arranque.

Solo ofrece una version que haya pasado todas sus comprobaciones, las de Windows incluidas. Se instala cuando
la persona pulsa el boton, nunca sola. Aqui solo se baja y se revisa: cambiar los archivos del programa lo hace
instalar/cambia.py con LIV ya cerrada, porque la copia de seguridad del programa anterior y la vuelta atras
tienen que funcionar aunque la version nueva no arranque.

Lo unico que sale del PC es la pregunta a GitHub, sin decir quien pregunta.
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import zipfile
from pathlib import Path, PurePosixPath

from . import TRAE, BETA, VERSION, almacen, cierre, encargos, historial, lugar, procesa_reunion, red, reunion
from .errores import Fallo

REPO = "glunabim-oss/LIV-agente"
API = f"https://api.github.com/repos/{REPO}/"
CODIGO = f"https://codeload.github.com/{REPO}/zip/"
RAMA = "main"
CADA = 5 * 60                   # segundos entre dos miradas: que una version nueva se sepa enseguida. GitHub deja sesenta a la hora
MIRADAS = 2                     # subidas hacia atras en las que se busca una comprobada; si no la hay, la ultima entregada
COMPROBACIONES = 3              # las que tiene que haber pasado: Windows, Linux y un Windows sin nada
PESA, SUELTO = 150_000_000, 600_000_000
REINICIA = 75                   # con este codigo de salida, INICIAR_LIV.cmd pone lo que haya y vuelve a abrir LIV
PROGRAMA = Path(__file__).resolve().parent.parent
_VERSION = re.compile(r'^VERSION = "(\d+\.\d+\.\d+)"', re.M)
_TRAE = re.compile(r'^NUEVO = \("(\d+\.\d+\.\d+)", "([^"\\\n]*)"\)', re.M)
_MOVIL = re.compile(r'^MOVIL = "([^"\\\n]*)"', re.M)       # lo que solo es de la tablet y el celular: en el PC no se cuenta

CERROJO = threading.RLock()
PAUSAS = (2, 6)                 # segundos, cuando GitHub esta saturado
_VA = {"que": "", "mal": ""}    # lo que se esta haciendo ahora, y por que fallo lo ultimo
_VISTO = [0.0]                  # la ultima vez que el pulso miro si tocaba

# A que se espera para reiniciar, dicho a la persona. La llave es el nombre con que ese trabajo entro (cierre.py), o su principio.
ESPERA_A = (("turno", "lo que me has pedido"), ("permiso", "lo que me has pedido"), ("liv-reparto", "un trabajo de «Trabajar»"), ("liv-cola", "un trabajo de «Trabajar»"),
            ("liv-encargo", "un encargo"), ("liv-planos", "la copia de unos planos"), ("liv-pedido", "una petición que llegó por correo"), ("pedidos de correo", "una petición que llegó por correo"),
            ("liv-cobro", "un pago que llegó por correo"), ("pagos", "un pago que llegó por correo"), ("liv-correo", "mirar tu correo"),
            ("liv-ensayo-monday", "el ensayo de Monday"), ("liv-monday", "algo de Monday"), ("encargos de Monday", "algo de Monday"),
            ("liv-conecta", "la conexión con un programa"), ("liv-aprende", "apuntar lo que he aprendido"), ("rutinas", "una rutina"), ("liv-por-cobrar", "mirar lo que falta por cobrar"), ("liv-sin-contestar", "mirar quién te ha contestado"), ("sin contestar", "mirar quién te ha contestado"), ("por cobrar", "mirar lo que falta por cobrar"),
            ("iniciativa", "el resumen del día"))


def sitio() -> Path:
    return lugar.AGENTE / "actualiza"


def _todo() -> dict:
    got = lugar.lee(sitio() / "estado.json", {})
    return got if isinstance(got, dict) else {}


def _numero(version) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", str(version or ""))[:3])


# ───── Mirar si hay algo nuevo ───────────────────────────────────────────

def _baja(*que, **como):
    """Bajar de GitHub. Si es el quien esta saturado (un 5xx), se le vuelve a pedir dos veces mas; lo demas falla ya."""
    for pausa in (*PAUSAS, None):
        try:
            return red.baja(*que, **como)
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or pausa is None:
                raise
            exc.close()
            time.sleep(pausa)


def _json(ruta: str):
    crudo, _, _ = _baja(API + ruta, 3_000_000, "application/vnd.github+json", plazo=30)
    return json.loads(crudo)


def _comprobada(sha: str) -> bool:
    """Si esa version ha pasado todo. Con algo sin acabar o en rojo, no."""
    pruebas = _json(f"commits/{sha}/check-runs?per_page=50").get("check_runs") or []
    return len(pruebas) >= COMPROBACIONES and all(p.get("conclusion") == "success" for p in pruebas)


def _version_de(sha: str) -> tuple[str, str | None]:
    """Que version es, y lo que trae para la persona en este aparato: nada que contar es "", y no haberlo dicho, None."""
    crudo, _, _ = _baja(f"https://raw.githubusercontent.com/{REPO}/{sha}/nucleo/__init__.py", 20_000, plazo=20)
    texto = crudo.decode("utf-8", "replace")
    hay, trae = _VERSION.search(texto), _TRAE.search(texto)
    if not hay or not trae or trae[1] != hay[1]:
        return (hay[1] if hay else ""), None
    movil = _MOVIL.search(texto) if lugar.nube() else None
    return hay[1], " ".join(x[:200] for x in (movil[1] if movil else "", trae[2]) if x)


def _entregada() -> str:
    """La ultima version entregada (la que lleva instalador). Asi unas subidas seguidas en rojo no tapan la ultima buena."""
    try:
        sha = str(_json("releases/latest").get("target_commitish") or "")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:                        # todavia no hay ninguna
            raise
        exc.close()
        return ""
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else ""


def busca() -> dict | None:
    """La version comprobada mas nueva, si lo es mas que esta."""
    for c in _json(f"commits?sha={RAMA}&per_page={MIRADAS}"):
        sha = str(c.get("sha") or "")
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            continue
        version, trae = _version_de(sha)
        if not version or _numero(version) <= _numero(VERSION):
            return None                            # de aqui hacia atras, todo es esto o mas viejo
        if sha != _todo().get("rota") and _comprobada(sha):
            titulo = str((c.get("commit") or {}).get("message") or "").split("\n")[0]
            return {"version": version, "sha": sha, "titulo": re.sub(r"\s*\(\d[\d.]*\)\s*$", "", titulo)[:140] if trae is None else trae}
    sha = _entregada()
    if not sha or sha == _todo().get("rota"):
        return None
    version, trae = _version_de(sha)
    return {"version": version, "sha": sha, "titulo": trae or ""} if version and _numero(version) > _numero(VERSION) and _comprobada(sha) else None


def mira() -> None:
    """Preguntar ahora. Lo que haya queda apuntado; si no se llega, se dice y se conserva lo que se sabia."""
    with CERROJO:
        if _VA["que"]:
            return
        _VA.update(que="mira", mal="")
    try:
        nueva = busca()
        lugar.guarda(sitio() / "estado.json", {**_todo(), "mirado": time.time(), "nueva": nueva})
    except (OSError, ValueError, http.client.HTTPException, AttributeError, TypeError):
        _VA["mal"] = "No he podido mirar si hay una versión nueva. Comprueba que hay internet."
    finally:
        _VA["que"] = ""


def con_el_pulso() -> None:
    """De vez en cuando, aparte y sin molestar."""
    if time.monotonic() - _VISTO[0] < CADA and _VISTO[0]:
        return
    _VISTO[0] = time.monotonic()                   # tambien si luego no se llega: no se insiste antes
    if se_puede():
        threading.Thread(target=mira, daemon=True, name="liv-version").start()


def se_puede() -> bool:
    """Si esta LIV se puede cambiar sola: abierta con su iniciador, y no desde la carpeta de quien la escribe."""
    return bool(os.environ.get("LIV_INICIADOR")) and not (PROGRAMA / ".git").exists()


def hay() -> dict | None:
    nueva = _todo().get("nueva")
    if isinstance(nueva, dict) and _numero(nueva.get("version")) > _numero(VERSION) and nueva.get("sha") != _todo().get("rota"):
        return nueva
    return None


# ───── Bajarla y dejarla lista ───────────────────────────────────────────

def _revisa(crudo: bytes, nueva: dict) -> dict[str, bytes]:
    """Los archivos del ZIP, si es de verdad esa version de LIV y viene entero."""
    with zipfile.ZipFile(io.BytesIO(crudo)) as z:
        if sum(i.file_size for i in z.infolist()) > SUELTO:
            raise ValueError("demasiado grande")
        if z.comment.decode("ascii", "replace") != nueva["sha"]:
            raise ValueError("no es la version pedida")
        out = {}
        for i in z.infolist():
            partes = PurePosixPath(i.filename).parts[1:]           # la primera es la carpeta que le pone GitHub
            if i.is_dir() or not partes:
                continue
            if ".." in partes or any(re.search(r'[\\:<>"|?*\x00-\x1f]', p) or p != p.strip(" .") and not p.startswith(".") for p in partes):
                raise ValueError("un nombre raro: " + i.filename[:80])
            out["/".join(partes)] = z.read(i)                       # comprueba tambien que no viene roto
    for falta in ("liv.py", "INICIAR_LIV.cmd", "instalar/cambia.py", "nucleo/__init__.py", "ui/index.html"):
        if falta not in out:
            raise ValueError("falta " + falta)
    dicha = _VERSION.search(out["nucleo/__init__.py"].decode("utf-8", "replace"))
    if not dicha or dicha[1] != nueva["version"]:
        raise ValueError("la version no es la que dice")
    for nombre, dentro in out.items():
        if nombre.endswith(".py"):
            compile(dentro, nombre, "exec", dont_inherit=True)
    return out


def _libre() -> None:
    """No se reinicia con algo a medias."""
    if any(e.como == "marcha" for e in encargos.TODOS):
        raise Fallo("Tengo un encargo en marcha. Cuando acabe, o si lo paras, me reinicio.", "OCUPADA", 409)
    if any(r["estado"] == "grabando" for r in reunion.lee()["reuniones"]):
        raise Fallo("Estoy grabando una reunión. Termínala y me reinicio.", "OCUPADA", 409)
    if procesa_reunion.EN_ELLO:
        raise Fallo("Estoy pasando una reunión a texto. Cuando acabe, o si lo paras, me reinicio.", "OCUPADA", 409)


def libre() -> bool:
    try:
        _libre()
        return True
    except Fallo:
        return False


def _escribible() -> None:
    prueba = PROGRAMA / f".liv-{os.getpid()}"
    try:
        prueba.write_bytes(b"")
        prueba.unlink()
    except OSError as exc:
        raise Fallo(f"No puedo escribir en la carpeta donde está LIV ({PROGRAMA}). Muévela a una carpeta tuya, "
                    "por ejemplo a Documentos, y ábrela desde ahí.", "ACTUALIZA_CARPETA", 409) from exc


def preparada() -> bool:
    """Si la que se ofrece ya esta bajada y revisada, a falta de reiniciar."""
    lista, nueva = lugar.lee(sitio() / "lista.json", {}), hay()
    return bool(nueva) and isinstance(lista, dict) and lista.get("sha") == nueva["sha"] and lista.get("programa") == str(PROGRAMA)


def al_acabar() -> None:
    """La persona ha pedido reiniciar y queda algo en marcha: en cuanto acabe."""
    if not espera():
        print("Reinicio pendiente. Queda en marcha: " + (", ".join(que for que, _ in cierre.dentro()) or "un encargo o una reunion") + ".", flush=True)
    _VA["espera"] = True


def por_que() -> list[str]:
    """Lo que retrasa el reinicio, de lo que lleva mas a lo que lleva menos, con sus minutos: una espera larga se tiene que poder entender."""
    ahora, van = time.time(), []
    for e in list(encargos.TODOS):
        if e.como == "marcha":
            van.append((ahora - e.empezo, f"el encargo «{e.titulo}»"))
    if any(r["estado"] == "grabando" for r in reunion.lee()["reuniones"]):
        van.append((0.0, "la reunión que se está grabando"))
    if procesa_reunion.EN_ELLO:
        van.append((0.0, "pasar una reunión a texto"))
    for que, lleva in cierre.dentro():
        if que.startswith("liv-encargo") and any(e.como == "marcha" for e in encargos.TODOS):
            continue                               # ya esta dicho, con su titulo
        van.append((lleva, next((dicho for llave, dicho in ESPERA_A if que.startswith(llave)), "algo que has hecho en la ventana")))
    sale: dict[str, float] = {}
    for lleva, dicho in sorted(van, reverse=True):
        sale.setdefault(dicho, lleva)
    return [dicho + (f", desde hace {int(lleva // 60)} min" if lleva >= 60 else "") for dicho, lleva in sale.items()][:4]


def espera() -> bool:
    return bool(_VA.get("espera"))


def prepara() -> dict:
    """Bajar la version nueva, revisarla y dejarla al lado. Al reiniciar se pone. Se puede trabajando: cerrarse es otro paso (cierre.py)."""
    nueva = hay()
    if not se_puede():
        raise Fallo("Esta LIV no se abrió con su icono ni con INICIAR_LIV.cmd, así que no puedo cambiarla yo.", "ACTUALIZA_NO", 409)
    if nueva is None:
        raise Fallo("No hay una versión más nueva.", "ACTUALIZA_NADA", 409)
    _escribible()
    with CERROJO:
        if _VA["que"]:
            raise Fallo("Ya estoy en ello.", "ACTUALIZA_YA", 409)
        _VA.update(que="baja", mal="")
    try:
        crudo, _, _ = _baja(CODIGO + nueva["sha"], PESA, "application/zip", espera=30, plazo=600)
        if len(crudo) > PESA:
            raise ValueError("pesa demasiado")
        archivos = _revisa(crudo, nueva)
        destino = sitio() / "nueva"
        (sitio() / "lista.json").unlink(missing_ok=True)           # la de otra preparada antes: ya no vale
        shutil.rmtree(destino, ignore_errors=True)
        for nombre, dentro in archivos.items():
            ruta = destino / nombre
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(dentro)
        # La lista se escribe la ultima: sin ella no hay nada que poner.
        lugar.guarda(sitio() / "lista.json", {
            "version": nueva["version"], "sha": nueva["sha"], "antes": VERSION, "programa": str(PROGRAMA),
            "archivos": {n: hashlib.sha256(d).hexdigest() for n, d in archivos.items()}})
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile, http.client.HTTPException) as exc:
        shutil.rmtree(sitio() / "nueva", ignore_errors=True)
        raise Fallo("No he podido bajar bien la versión nueva. Sigo con la que tengo; prueba otra vez en un rato.",
                    "ACTUALIZA_BAJA", 502) from exc
    finally:
        _VA["que"] = ""
    print(f"Version {nueva['version']} preparada. Se pone al reiniciar.", flush=True)
    return nueva


# ───── Volver a la anterior, y lo que paso al arrancar ───────────────────

def anterior() -> str:
    """La version de antes, si se guarda entera para volver a ella."""
    dato = lugar.lee(sitio() / "anterior.json", {})
    try:
        vale = isinstance(dato, dict) and os.path.samefile(str(dato.get("programa")), PROGRAMA) and (sitio() / "anterior" / "liv.py").is_file()
    except (OSError, ValueError):
        vale = False                               # esa carpeta ya no esta, o se ha movido
    return str(dato.get("version") or "") if vale else ""


def pide_volver(acepta: bool = False) -> str:
    """Volver a la version de antes. Con algun cambio de un plano sin aclarar, primero se dice: la de antes no lo repite,
    pero es mejor aclararlo con la que sabe mirarlo. Si la de antes no entiende como quedo apuntado lo de los planos, tambien."""
    version = anterior()
    if not version or not se_puede():
        raise Fallo("No guardo ninguna versión anterior a la que volver.", "ACTUALIZA_ANTES", 409)
    _libre()
    hay, avisa = historial.por_aclarar(), []
    if hay:
        avisa.append("no sé cómo quedó " + "; ".join(f"«{x['que']}» en «{x['dibujo']}»" if x["que"] else "lo último que cambié en tus planos" for x in hay[:4])
                     + ". Es mejor aclararlo ahora; si aun así quieres volver, no se pierde: sigue apuntado.")
    if lugar.OPERACIONES.is_file() and tuple(map(int, re.findall(r"\d+", version)[:3])) < tuple(map(int, almacen.ESCRIBE_DESDE.split("."))):
        avisa.append(f"con la {version} no podré preparar planos de AutoCAD, porque no entiende cómo queda apuntado ahora. Y sus órdenes sueltas en AutoCAD no miran si hay algo sin "
                     "aclarar.")
    if avisa and not acepta:
        raise Fallo("Antes de volver, mira esto: " + " Además, ".join(avisa), "ACTUALIZA_SIN_ACLARAR", 409)
    lugar.guarda(sitio() / "vuelve.json", {"version": version})
    return version


def ha_arrancado() -> str:
    """La ventana ya responde: la version nueva se da por buena. Lo que haya que contar a la persona, si hay algo."""
    recien, fallo, no_puesta = (sitio() / n for n in ("recien.json", "fallo.json", "no_puesta.json"))
    dice = ""
    if recien.is_file():
        # En el servidor lo dice cada tablet y telefono al abrirse (ui/puente.js): asi no se lo queda el primero.
        dice = "" if lugar.nube() else f"Ya tengo la versión {VERSION}. {TRAE}".strip()
        recien.unlink(missing_ok=True)
    elif fallo.is_file():
        dato = lugar.lee(fallo, {})
        dice = (f"La versión {dato.get('version', 'nueva')} no ha llegado a arrancar, así que he vuelto a la {VERSION}. "
                "No has perdido nada, y no te la volveré a ofrecer.")
        lugar.guarda(sitio() / "estado.json", {**_todo(), "rota": dato.get("sha"), "nueva": None})
        fallo.unlink(missing_ok=True)
    elif no_puesta.is_file():
        version = lugar.lee(no_puesta, {}).get("version") or "nueva"
        dice = f"No he podido poner la versión {version}, así que sigo con la {VERSION}. Puedes probar otra vez con «Actualizar»."
    no_puesta.unlink(missing_ok=True)
    return dice


def estado() -> dict:
    nueva = hay()
    return {"version": VERSION, "beta": BETA, "solo": lugar.nube(), "se_puede": se_puede() and not lugar.nube(), "nueva": nueva and {"version": nueva["version"], "titulo": nueva["titulo"]},
            "mirado": _todo().get("mirado") or 0, "va": _VA["que"], "espera": espera(), "por": por_que() if espera() else [], "mal": _VA["mal"], "anterior": anterior() if se_puede() else ""}
