"""Tus archivos: buscarlos, leerlos y dejarte uno escrito.

Dos limites que no se negocian: LIV solo mira dentro de tu carpeta de usuario,
y nunca en los sitios donde viven claves y contrasenas. Leer un archivo es
mandarlo a Claude, asi que cada lectura se ve en la pantalla.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import documentos, pc, redacta
from .errores import Fallo, sin_tocar

TEXTO = {".txt", ".md", ".csv", ".json", ".log", ".ini", ".xml", ".html", ".htm",
         ".py", ".js", ".ts", ".css", ".bat", ".cmd", ".ps1", ".yaml", ".yml",
         ".toml", ".tex", ".rtf", ".srt", ".sql"}
# Donde no se entra: claves, perfiles de navegador, lo interno de los programas.
VETADO = {"appdata", ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".config",
          ".docker", "application data", "cookies", "ntuser.dat"}
SALTA = VETADO | {"node_modules", ".git", "__pycache__", "$recycle.bin", ".venv", "venv"}
TOPE = documentos.TOPE     # letras que se leen de un archivo
SITIOS = ("escritorio", "documentos", "descargas")
FONDO = 8                  # carpetas dentro de carpetas que se miran al buscar
BAJA = 100                 # MB: lo que se espera a que OneDrive baje un archivo para leerlo


def casa() -> Path:
    return Path.home().resolve()


def sin_red(ruta) -> None:
    """Una ruta de red (\\\\servidor\\...) se rechaza por como esta escrita. Solo mirarla ya haria que Windows
    llamase a ese servidor y se identificase, y la ruta puede venir de un texto escrito por otro."""
    dicha = os.path.expanduser(os.path.expandvars(str(ruta).strip().strip('"'))).replace("/", "\\")
    suya = str(casa()).replace("/", "\\").lower()
    if dicha.startswith("\\\\") and dicha.lower() != suya and not dicha.lower().startswith(suya + "\\"):
        raise Fallo("Solo miro dentro de tu carpeta de usuario.", "RUTA_FUERA", 403)


def _dentro(ruta: Path) -> Path:
    """La ruta, comprobada: dentro de tu carpeta y fuera de lo vetado."""
    sin_red(ruta)
    try:
        real = Path(os.path.expandvars(str(ruta))).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise Fallo("Esa ruta no se puede leer.", "RUTA_MALA", 400) from exc
    raiz = casa()
    if real != raiz and raiz not in real.parents:
        if pc.nube_fuera(real):
            raise Fallo("Tu OneDrive está fuera de tu carpeta de usuario, y solo miro dentro de ella.", "RUTA_FUERA", 403)
        raise Fallo("Solo miro dentro de tu carpeta de usuario.", "RUTA_FUERA", 403)
    partes = {p.lower() for p in real.relative_to(raiz).parts}
    if partes & VETADO or real.name.lower().startswith(("clave", "id_rsa", "id_ed25519")):
        raise Fallo("Ahi no entro: es donde se guardan claves y datos de programas.",
                    "RUTA_VETADA", 403)
    return real


def raices(donde: str = "") -> list[Path]:
    """Las carpetas donde se busca: una, o las tres de siempre y todo lo de OneDrive."""
    if donde:
        if pc.clave_de(donde) == "onedrive" and pc.nubes():
            return pc.nubes()                         # la personal y la de empresa
        sitio = pc.carpeta(donde)
        if sitio is None:
            sin_red(donde)
            ruta = Path(os.path.expandvars(donde)).expanduser()
            sitio = ruta if ruta.is_absolute() and ruta.is_dir() else None
        if sitio is None:
            raise Fallo(f"No encuentro la carpeta «{donde}».", "CARPETA_NADA", 404)
        return [_dentro(sitio)]
    out = []
    for nombre in SITIOS:
        sitio = pc.carpeta(nombre)
        if sitio is not None and sitio.resolve() not in out:
            out.append(sitio.resolve())
    out += [nube for nube in pc.nubes() if nube not in out]
    return out or [casa()]


def _lo_ultimo(donde: str, tope: int = 15) -> str:
    """Los archivos mas recientes de una carpeta, sin entrar en las de dentro: el pantallazo de ahora, lo recien bajado."""
    hay = []
    for raiz in raices(donde):
        try:
            with os.scandir(raiz) as cosas:
                hay += [(c.stat().st_mtime, c) for c in cosas if c.is_file(follow_symlinks=False) and not c.name.startswith(".") and c.name.lower() != "desktop.ini"]
        except OSError:
            continue
    if not hay:
        return "En esa carpeta no hay ningún archivo suelto."
    hay.sort(key=lambda x: x[0], reverse=True)
    return "Lo último, primero lo más reciente:\n" + "\n".join(
        f"{c.path} · {max(1, c.stat().st_size // 1024)} KB · {time.strftime('%d/%m/%Y %H:%M', time.localtime(cuando))}" for cuando, c in hay[:tope])


def anda(palabras: list[str], sitios: list[Path], tope: int, segundos: float, vale=None) -> tuple[list[Path], bool, bool]:
    """Lo que lleva todas las palabras en el nombre; si se ha dejado algo por mirar, y si ha sido por falta de tiempo.
    `vale`: ademas, que el nombre lo cumpla."""
    hallados, limite = [], time.monotonic() + segundos
    ya = {os.path.normcase(str(s)) for s in sitios}      # Documentos puede estar dentro de OneDrive: una sola vez
    for raiz in sitios:
        for actual, carpetas, ficheros in os.walk(raiz):
            carpetas[:] = [c for c in carpetas
                           if c.lower() not in SALTA and not c.startswith(".")]
            for item in carpetas + ficheros:
                if all(p in pc.plano(item) for p in palabras) and (vale is None or vale(item)):
                    hallados.append(Path(actual) / item)
            carpetas[:] = [] if len(Path(actual).relative_to(raiz).parts) >= FONDO else [
                c for c in carpetas if os.path.normcase(os.path.join(actual, c)) not in ya]
            tarde = time.monotonic() > limite
            if len(hallados) >= tope or tarde:
                return hallados, True, tarde
    return hallados, False, False


def buscar(nombre: str, donde: str = "", tope: int = 30, segundos: float = 8.0) -> str:
    """Archivos y carpetas cuyo nombre contiene todas las palabras dichas. Sin nombre, lo ultimo de una carpeta."""
    palabras = pc.plano(nombre).replace("*", " ").split()
    if not palabras and donde:
        return _lo_ultimo(donde)
    if not palabras:
        raise Fallo("Dime que nombre buscar.", "BUSCA_VACIO", 400)
    sitios = raices(donde)
    hallados, cortado, tarde = anda(palabras, sitios, tope * 4, segundos)
    if not hallados:
        en = ", ".join(str(r) for r in sitios)
        if tarde:
            return (f"No he encontrado nada con «{nombre}», pero no me ha dado tiempo a mirarlo todo en {en}. "
                    "Dime en qué carpeta puede estar.")
        return f"No hay nada con «{nombre}» en {en}."

    def fecha(ruta):
        try:
            return ruta.stat().st_mtime
        except OSError:
            return 0.0
    hallados.sort(key=fecha, reverse=True)           # lo mas reciente, primero
    lineas = []
    for ruta in hallados[:tope]:
        try:
            dato = ruta.stat()
            que = "carpeta" if ruta.is_dir() else f"{max(1, dato.st_size // 1024)} KB"
            cuando = time.strftime("%d/%m/%Y", time.localtime(dato.st_mtime))
            if not ruta.is_dir() and pc.sin_bajar(ruta):
                cuando += " · solo en la nube"
        except OSError:
            que, cuando = "?", "?"
        lineas.append(f"{ruta} · {que} · {cuando}")
    cola = "\n(hay mas: afina el nombre)" if cortado or len(hallados) > tope else ""
    return "\n".join(lineas) + cola


def baja(real: Path) -> None:
    """Si el archivo esta solo en la nube, esperar a que OneDrive lo baje: leerlo es lo que lo trae. Asi lo
    que lo abre despues lo encuentra entero, y si no baja se dice por que en vez de «no se deja leer»."""
    if not pc.sin_bajar(real):
        return
    try:
        pesa = real.stat().st_size // (1024 * 1024)
        if pesa > BAJA:
            raise Fallo(f"Ese archivo está solo en la nube y pesa {pesa} MB. En el Explorador, con el botón derecho, "
                        "elige «Mantener siempre en este dispositivo»; cuando baje, lo leo.", "NUBE_GRANDE", 409)
        with real.open("rb") as archivo:
            while archivo.read(1024 * 1024):
                pass
    except OSError as exc:
        raise Fallo("Ese archivo está solo en la nube y OneDrive no lo ha bajado. Mira que OneDrive esté abierto y "
                    "haya internet.", "NUBE_FALLO", 502) from exc


def leer(ruta: str, al_tocar=None, paginas="", hoja="", filas="", formulas=False) -> str:
    """El texto de un archivo tuyo. Lo que devuelve sale del PC hacia Claude.
    Si alguien quiere enterarse de que archivo se leyo (los paneles), se le avisa."""
    real = _dentro(Path(str(ruta or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "LEER_NADA", 404)
    baja(real)
    tipo = real.suffix.lower()
    documento = documentos.lee(real, paginas, hoja, filas, formulas)
    if documento is not None:                 # PDF, Word, Excel, PowerPoint: ya viene medido
        if al_tocar:
            al_tocar(real, "leído")
        return documento
    if tipo in TEXTO or tipo == "":
        try:
            crudo = real.read_bytes()[:TOPE * 4]
        except OSError as exc:
            raise Fallo(f"No se ha podido leer ({type(exc).__name__}).",
                        "LEER_FALLO", 502) from exc
        if b"\x00" in crudo[:2000]:
            raise Fallo("Eso no es un archivo de texto.", "LEER_TIPO", 415)
        for como in ("utf-8-sig", "cp1252"):
            try:
                texto = crudo.decode(como)
                break
            except UnicodeDecodeError:
                continue
        else:
            texto = crudo.decode("latin-1")
    else:
        raise Fallo(f"No sé leer archivos {tipo}. Leo texto, Word, Excel, PowerPoint y PDF.",
                    "LEER_TIPO", 415)
    if al_tocar:
        al_tocar(real, "leído")
    texto = texto.strip()
    if not texto:
        return "(el archivo esta vacio)"
    if len(texto) > TOPE:
        return texto[:TOPE] + f"\n\n(cortado: el archivo tiene {len(texto)} letras y leo {TOPE})"
    return texto


def mirar(ruta: str, paginas="", al_tocar=None) -> list:
    """Una imagen o unas paginas de un PDF, tal como se ven. Salen del PC hacia Claude."""
    real = _dentro(Path(str(ruta or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "LEER_NADA", 404)
    baja(real)
    bloques = documentos.mira(real, paginas)
    if al_tocar:
        al_tocar(real, "visto")
    return bloques


def limpio(nombre, si_no: str) -> str:
    """Un nombre de archivo que Windows admite."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(nombre or "")).strip(" .")[:90].strip(" .") or si_no


def nuevo(carpeta: str, nombre: str, extension: str, dato: bytes) -> str:
    """Un archivo nuevo en Documentos\\LIV\\<carpeta>. Nunca encima de otro. Devuelve donde ha quedado."""
    base = (pc.carpeta("documentos") or casa()) / "LIV" / carpeta
    dicho = limpio(re.sub(rf"{re.escape(extension)}\s*$", "", str(nombre or ""), flags=re.I), carpeta)
    try:
        base.mkdir(parents=True, exist_ok=True)
        n = 1
        while True:
            salida = base / (dicho + (f" ({n})" if n > 1 else "") + extension)
            try:
                with open(salida, "xb") as papel:
                    papel.write(dato)
                return str(salida)
            except FileExistsError:
                n += 1
    except OSError as exc:
        raise Fallo(f"No he podido guardar «{dicho}{extension}» ({type(exc).__name__}).", "ARCHIVO_GUARDA", 500) from exc


def _word(contenido: str, logo: str, suyo: dict | None = None) -> bytes:
    """Un Word nuevo, con sus imagenes (`![Pie](ruta)`, cada una en su renglon) y el logo arriba de cada pagina, o el membrete de su empresa."""
    from . import edita, edita_word                    # ellos usan este modulo
    from .cirugia import Paquete
    fotos, renglones = {}, []
    for linea in str(contenido or "").replace("\r\n", "\n").split("\n"):
        if foto := edita_word.IMAGEN.match(linea):
            una = edita.trae(foto[2])
            fotos[n := len(fotos) + 1] = (una["datos"], una["tipo"].split("/")[1], una["ancho"], una["alto"])
            linea = f"![{foto[1]}](fig:{n})"
        renglones.append(linea)
    datos = redacta.word("\n".join(renglones), fotos)
    if suyo:
        # Un logo dicho aparte manda sobre el suyo; los textos son los de la empresa.
        foto = {"cm": 4, **edita.trae(logo)} if logo else suyo["logo"]
        return edita_word.edita(Paquete(datos, "Word"), [{"que": "membrete", "membrete": {**suyo, "logo": foto}}])[0]
    if not logo:
        return datos
    return edita_word.edita(Paquete(datos, "Word"), [{"que": "imagen", "imagen": logo, "donde": "encabezado"}], edita.trae)[0]


def deja(nombre: str, contenido: str, al_tocar=None, logo: str = "", proyecto: str = "", empresa: str = "") -> tuple[Path, str]:
    """Un archivo nuevo en Documentos\\LIV: texto, un Word o un Excel, segun la extension del
    nombre. Nunca pisa uno que exista. Devuelve donde ha quedado y lo que haya que contar de el."""
    limpio = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", str(nombre or "")).strip(" .")[:80]
    if not limpio:
        with sin_tocar():
            raise Fallo("Hace falta un nombre para el archivo.", "ESCRIBE_NOMBRE", 400)
    clase = Path(limpio).suffix.lower()
    if clase not in (".txt", ".md", ".csv", ".docx", ".xlsx"):
        limpio, clase = limpio + ".txt", ".txt"
    nota = ""
    with sin_tocar():                                 # antes de tocar el disco: si no vale, no deja nada
        if clase == ".docx":
            from . import membrete
            logo = str(logo or "").strip()
            sin = logo.lower() in ("no", "ninguno", "sin logo")
            suyo, nota = (None, "") if sin else membrete.para_documento(proyecto, empresa)
            datos = _word(contenido, "" if sin else logo, suyo)
            if logo and not suyo:
                nota = ""                             # ya se dijo con que logo va
        elif clase == ".xlsx":
            datos, nota = redacta.excel(contenido)
        else:
            datos = str(contenido or "").encode("utf-8")
    base, empezado = (pc.carpeta("documentos") or casa()) / "LIV", None
    try:
        base.mkdir(parents=True, exist_ok=True)
        destino, n = base / limpio, 1
        while destino.exists():
            n += 1
            destino = base / f"{Path(limpio).stem}-{n}{Path(limpio).suffix}"
        with destino.open("xb") as f:                 # nunca encima de uno que acabe de aparecer
            empezado = destino
            f.write(datos)
    except OSError as exc:
        fallo = Fallo(f"No se ha podido escribir ({type(exc).__name__}).", "ESCRIBE_FALLO", 502)
        try:
            if empezado:
                empezado.unlink(missing_ok=True)      # medio archivo no se deja
            fallo.intacto = True
        except OSError:
            pass                                      # ha quedado a medias, y asi se cuenta
        raise fallo from exc
    if al_tocar:
        al_tocar(destino, "escrito")
    return destino, nota


def escribir(nombre: str, contenido: str, al_tocar=None, logo: str = "", proyecto: str = "", empresa: str = "") -> str:
    """Lo mismo, dicho para el modelo."""
    destino, nota = deja(nombre, contenido, al_tocar, logo, proyecto, empresa)
    return f"Guardado en {destino}." + (" " + nota if nota else "")
