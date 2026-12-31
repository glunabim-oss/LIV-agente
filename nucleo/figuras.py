"""Las imagenes de un informe: fotos y trozos de plano, cada una con su pie.

En el borrador una figura es un renglon propio, `![Pie](fig:3)`. LIV escribe de donde sale (una foto del PC, una pagina
de un PDF o una imagen que la persona ha mandado en ese chat) y aqui se saca una copia: el informe no cambia si luego se
mueve o se borra la original. La que no se puede sacar no tira el informe: queda como dato por confirmar.

Las copias no llevan lo que una foto esconde (donde y con que se hizo) y salen derechas aunque el telefono fuera tumbado.
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

from . import archivos, documentos, lugar, miniatura, pc
from .errores import Fallo

LADO = 2000                    # puntos del lado largo: en 16 cm de papel se lee
PESO = 3 * 1024 * 1024
TOPE = 40                      # figuras en un informe
RECUERDA = 12                  # imagenes mandadas a ella, fuera de un chat, que se tienen a mano
CUANTAS, PESAN = 60, 150 * 1024 * 1024      # las que guarda un chat: al pasar de ahi se van las primeras
ENVIADA = "enviada:"            # asi las nombra Claude, en un informe, al mirarlas otra vez o al adjuntarlas
DE_CLASE = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}
IMAGEN = re.compile(r"!\[([^\]\n]*)\]\(((?:[^()\n]|\([^()\n]*\))*)\)")
FIGURA = re.compile(r"^\s*!\[([^\]\n]*)\]\(fig:(\d+)\)\s*$")
FALTA = "Imagen: "
DE_PDF = re.compile(r"#pagina=(\d+)(?:&recorte=([\d.,\s]+))?$", re.I)
TIPOS = {"image/png": "png", "image/jpeg": "jpeg", "image/gif": "gif"}       # los que saben poner Word y la ventana
_MANDADAS: dict[str, list] = {}
_CERROJO = threading.Lock()


# ───── Las que manda la persona ─────

def _archivo(f: dict) -> str:
    """Como se llama su archivo: su nombre, con la terminacion que le toca."""
    clase = documentos._clase(f["datos"])
    fin = DE_CLASE.get(clase[0], "") if clase else ""
    propia = Path(f["nombre"]).suffix.lower()
    return f["nombre"] if not fin or propia == fin or (propia, fin) == (".jpeg", ".jpg") else f["nombre"] + fin


def _del_chat(chat: str) -> list[dict]:
    """Las guardadas de un chat, de la primera a la ultima. Cada una en su carpeta, «orden-tanda», para que conserve su nombre."""
    if not re.fullmatch(r"t_[0-9a-f]{12}", chat):
        return []
    out = []
    try:
        for sitio in sorted((lugar.MANDADAS / chat).iterdir()):
            orden, _, tanda = sitio.name.partition("-")
            dentro = next(iter(sitio.iterdir()), None) if orden.isdigit() and tanda.isdigit() else None
            if dentro is not None:
                out.append({"nombre": dentro.name, "ruta": dentro, "orden": int(orden), "tanda": int(tanda), "pesa": dentro.stat().st_size})
    except OSError:
        pass
    return [{**f, "ultima": f["tanda"] == out[-1]["tanda"]} for f in out]


def _hay(chat: str) -> list[dict]:
    return [*_del_chat(chat), *_MANDADAS.get(chat, [])]


def _se_llama(f: dict, cual: str) -> bool:
    return cual.lower() in (f["nombre"].lower(), Path(f["nombre"]).stem.lower())


def _guarda_mandadas(chat: str, tanda: list[dict]) -> bool:
    antes = _del_chat(chat)
    primera = orden = antes[-1]["orden"] + 1 if antes else 1
    try:
        for f in tanda:
            sitio = lugar.MANDADAS / chat / f"{orden:05d}-{primera:05d}"
            sitio.mkdir(parents=True, exist_ok=True)
            (sitio / _archivo(f)).write_bytes(f["datos"])
            orden += 1
    except OSError:
        return False
    hay = _del_chat(chat)
    while len(hay) > len(tanda) and (len(hay) > CUANTAS or sum(f["pesa"] for f in hay) > PESAN):
        shutil.rmtree(hay.pop(0)["ruta"].parent, ignore_errors=True)
    return True


def mandadas(chat: str, van) -> list[dict]:
    """Las imagenes que van con lo que acaba de pedir. Las de un chat se guardan con el, hasta que se borre; las de hablar con ella, solo
    en memoria. Devuelve `van` con el nombre con que quedan: dos distintas no se llaman igual."""
    with _CERROJO:
        hay, van, tanda = _hay(chat), [dict(f) for f in van], []
        for f in van:
            if not str(f.get("tipo", "")).startswith("image/"):
                continue
            base, n = archivos.limpio(f["nombre"], "imagen"), 1
            f["nombre"] = base
            while any(_se_llama(x, f["nombre"]) and (x.get("datos") or x["ruta"].read_bytes()) != f["datos"] for x in [*hay, *tanda]):
                n += 1
                f["nombre"] = f"{Path(base).stem} ({n}){Path(base).suffix}"
            tanda.append({"nombre": f["nombre"], "datos": f["datos"], "ultima": True})
        if tanda and not (chat and _guarda_mandadas(chat, tanda)):
            antes = [{**f, "ultima": False} for f in _MANDADAS.pop(chat, [])]
            _MANDADAS[chat] = [*antes, *tanda][-RECUERDA:]
            while len(_MANDADAS) > 6:
                _MANDADAS.pop(next(iter(_MANDADAS)))
        return van


def anade(chat: str, nombre: str, datos: bytes) -> str:
    """Una imagen que la persona pone sin mandarla en un mensaje: queda con las demas de su chat. Devuelve como se la llama."""
    nombre = re.sub(r"\s+(?=\.|$)", "", " ".join(re.sub(r"[()\[\]]+", " ", nombre).split())) or "imagen"      # va a ir escrita entre parentesis
    try:
        if _mandada(chat, nombre)["datos"] == datos:
            return nombre
    except Fallo:
        pass
    return mandadas(chat, [{"nombre": nombre, "tipo": "image/", "datos": datos}])[0]["nombre"]


def con_nombre(chat: str, origen: str) -> str:
    """«enviada:2» es la segunda de lo ultimo que mando, y cambia cuando manda mas: dicha por su nombre, ya no."""
    cual = enviada(origen)
    return origen if cual is None else ENVIADA + _mandada(chat, cual)["nombre"]


def hereda(chat: str) -> None:
    """Lo que se hablaba con ella ha pasado a su chat, con sus imagenes."""
    with _CERROJO:
        suyas = _MANDADAS.pop("", [])
    for tanda in ([f for f in suyas if not f["ultima"]], [f for f in suyas if f["ultima"]]):
        mandadas(chat, [{**f, "tipo": "image/"} for f in tanda])


def nombres(chat: str) -> list[str]:
    with _CERROJO:
        return list(dict.fromkeys(f["nombre"] for f in _hay(chat)))


def _mandada(chat: str, cual: str) -> dict:
    with _CERROJO:
        hay = _hay(chat)
    una = next((f for f in reversed(hay) if _se_llama(f, cual)), None)
    ultimas = [f for f in hay if f["ultima"]]
    if una is None and cual.isdigit() and 1 <= int(cual) <= len(ultimas):
        una = ultimas[int(cual) - 1]
    if una is None:
        raise Fallo("no tengo a mano esa imagen: " + (f"las mandadas aquí son {', '.join(nombres(chat))}" if hay else "pídele que la vuelva a mandar en este chat"),
                    "FIGURA_MANDADA", 404)
    return una if "datos" in una else {**una, "datos": una["ruta"].read_bytes()}


def enviada(origen) -> str | None:
    """El nombre, si lo que se pide es una imagen de las que ha mandado: «enviada:captura 1»."""
    dicho = str(origen or "").strip().strip("<>\"'").strip()
    return dicho[len(ENVIADA):].strip() if dicho.lower().startswith(ENVIADA) else None


def ruta(chat: str, cual: str) -> Path:
    """Su archivo, para adjuntarla o mirarla otra vez. La de fuera de un chat solo esta en memoria: se deja un dia en el disco."""
    una = _mandada(chat, cual)
    if "ruta" in una:
        return una["ruta"]
    sueltas = lugar.MANDADAS / "sueltas"
    try:
        for vieja in sueltas.iterdir() if sueltas.is_dir() else ():
            if time.time() - vieja.stat().st_mtime > 86400:
                shutil.rmtree(vieja, ignore_errors=True)
        sitio = sueltas / hashlib.sha256(una["datos"]).hexdigest()[:16] / _archivo(una)
        sitio.parent.mkdir(parents=True, exist_ok=True)
        sitio.write_bytes(una["datos"])
    except OSError:
        raise Fallo("no he podido guardarla en el disco", "FIGURA_DISCO", 500) from None
    return sitio


def es_mandada(donde) -> bool:
    return lugar.MANDADAS in Path(donde).parents


# ───── Sacar la copia ─────

def _sin_datos(jpg: bytes) -> tuple[bytes, int]:
    """Un JPEG sin lo que lleva escondido, y como estaba girado el telefono (1 es derecho)."""
    sale, i, giro = [jpg[:2]], 2, 1
    while i + 4 <= len(jpg) and jpg[i] == 0xFF:
        marca = jpg[i + 1]
        if marca == 0xFF:                         # relleno
            i += 1
            continue
        if marca == 0xDA:                         # aqui empiezan los puntos
            break
        largo = int.from_bytes(jpg[i + 2:i + 4], "big")
        trozo = jpg[i:i + 2 + largo]
        if marca == 0xE1 and trozo[4:10] == b"Exif\0\0":
            giro = _giro(trozo[10:])
        if not (marca in (0xE1, 0xED, 0xFE)):     # EXIF y XMP, IPTC, comentarios
            sale.append(trozo)
        i += 2 + largo
    return b"".join(sale) + jpg[i:], giro


def _giro(tiff: bytes) -> int:
    orden = {b"II": "little", b"MM": "big"}.get(tiff[:2])
    if not orden or len(tiff) < 14:
        return 1
    aqui = int.from_bytes(tiff[4:8], orden)
    for k in range(min(64, int.from_bytes(tiff[aqui:aqui + 2], orden))):
        campo = tiff[aqui + 2 + 12 * k:aqui + 14 + 12 * k]
        if int.from_bytes(campo[:2], orden) == 0x0112:
            giro = int.from_bytes(campo[8:10], orden)
            return giro if 1 <= giro <= 8 else 1
    return 1


def lista(datos: bytes) -> tuple[bytes, tuple]:
    """La imagen como va a ir en el informe, con (tipo, ancho, alto)."""
    datos = bytes(datos or b"")
    clase, giro, limpia = documentos._clase(datos), 1, datos
    if clase and clase[0] == "image/jpeg":
        limpia, giro = _sin_datos(datos)
    vale = clase is not None and clase[0] in TIPOS and clase[1] and clase[2]
    if not vale or giro != 1 or max(clase[1:]) > LADO or len(datos) > PESO:
        try:
            with tempfile.TemporaryDirectory(prefix="liv-figura-", ignore_cleanup_errors=True) as sitio:
                ruta = Path(sitio) / "imagen"
                ruta.write_bytes(datos)
                limpia = _sin_datos(pc.encoge(ruta, LADO))[0]
        except (Fallo, OSError) as exc:
            if not vale or len(datos) > documentos.PESO_FOTO:
                raise Fallo("no es una imagen que se pueda abrir", "FIGURA_TIPO", 415) from exc
        clase = documentos._clase(limpia)
    if not clase or clase[0] not in TIPOS or not clase[1] or not clase[2]:
        raise Fallo("no es una imagen que se pueda abrir", "FIGURA_TIPO", 415)
    return limpia, clase


def _del_pdf(real: Path, pagina: int, recorte: str) -> bytes:
    lector, total = documentos._lector(real)
    if not 1 <= pagina <= total:
        raise Fallo(f"«{real.name}» tiene {total} página{'s' if total > 1 else ''}, y no la {pagina}", "FIGURA_PAGINA", 404)
    if not recorte:
        return miniatura.pagina(real, pagina, LADO)
    import pypdf
    hoja = lector.pages[pagina - 1]
    for sobra in ("/Annots", "/B", "/StructParents"):
        hoja.pop(sobra, None)
    escritor = pypdf.PdfWriter()
    documentos._acerca(escritor.add_page(hoja), recorte)
    saco = io.BytesIO()
    escritor.write(saco)
    with tempfile.TemporaryDirectory(prefix="liv-figura-", ignore_cleanup_errors=True) as sitio:
        trozo = Path(sitio).resolve() / "trozo.pdf"
        trozo.write_bytes(saco.getvalue())
        return miniatura.pagina(trozo, 1, LADO)


def _trae(chat: str, origen: str) -> tuple[bytes, str]:
    """(imagen, de donde es) a partir de lo que ha escrito LIV."""
    origen = origen.strip().strip("<>\"'").strip()
    if (cual := enviada(origen)) is not None:
        una = _mandada(chat, cual)
        return una["datos"], una["nombre"]
    if re.match(r"(?i)(?:https?|data|file):", origen):
        raise Fallo("de internet no pongo imágenes: tiene que ser un archivo suyo o una que haya mandado", "FIGURA_WEB", 400)
    trozo = DE_PDF.search(origen)
    real = archivos._dentro(Path(origen[:trozo.start()] if trozo else origen))
    if not real.is_file():
        raise Fallo(f"«{real.name}» no está ahí", "FIGURA_NADA", 404)
    archivos.baja(real)
    clase = real.suffix.lower()
    if clase == ".pdf":
        n = int(trozo[1]) if trozo else 1
        return _del_pdf(real, n, trozo[2] if trozo else ""), f"{real.name}, página {n}"
    if clase not in documentos.FOTOS:
        raise Fallo(f"de un archivo {clase or 'sin extensión'} no saco imágenes: solo de fotos y de PDF", "FIGURA_TIPO", 415)
    if real.stat().st_size > 60 * 1024 * 1024:
        raise Fallo(f"«{real.name}» pesa demasiado", "FIGURA_GRANDE", 413)
    return real.read_bytes(), real.name


def metida(chat: str, origen: str) -> dict:
    """La imagen que va dentro de un correo: de las mandadas en el chat, de una foto suya o de una pagina de un PDF, sin lo que esconde."""
    datos, nombre = _trae(chat, origen)
    datos, clase = lista(datos)
    return {"datos": datos, "tipo": clase[0], "ancho": clase[1], "alto": clase[2], "nombre": Path(nombre).stem[:60] + "." + TIPOS[clase[0]],
            "huella": hashlib.sha256(datos).hexdigest()}


LOGO = re.compile(r"(?i)(?:el\s+)?logo(?:tipo)?(?:\s+de)?[\s:_-]*(?:gela)?|gela")
LOGO_DE = re.compile(r"(?i)(?:el\s+)?logo(?:tipo)?(?:\s+de(?:\s+la)?)?[\s:_-]+(.+)|(gela)")


def para_word(chat: str, origen: str) -> dict:
    """La que va en un Word: como las de un correo, el logo de una de sus empresas, o el de GELA, que LIV lleva dentro."""
    from . import membrete
    dicho = str(origen or "").strip().strip("«»<>\"'").strip()
    if (de := LOGO_DE.fullmatch(dicho)) and (suyo := membrete.logo_de(de[1] or de[2])):
        return suyo
    if not LOGO.fullmatch(dicho):
        try:
            return metida(chat, origen)
        except Fallo as fallo:
            raise Fallo(f"no puedo poner la imagen «{Path(str(origen).replace(chr(92), '/')).name[:80]}»: {fallo}", fallo.code, fallo.status) from fallo
    return logo_de_casa()


def logo_de_casa() -> dict:
    from . import redacta
    datos = redacta.LOGO.read_bytes()
    clase = documentos._clase(datos)
    # Sus puntos son muchos para lo que ocupa: sin pedir un ancho, sale como en los informes.
    return {"datos": datos, "tipo": clase[0], "ancho": clase[1], "alto": clase[2], "nombre": "Logo GELA", "huella": hashlib.sha256(datos).hexdigest(),
            "cm": redacta.LOGO_MIDE[0] / redacta.CM}


# ───── En el disco y en el texto ─────

def _sitio(chat: str, f: dict) -> Path:
    return lugar.INFORMES / f"{chat}-{f['huella'][:16]}.{f['clase']}"


def guarda(chat: str, d: dict, datos: bytes, nombre: str) -> int:
    """Una copia para el informe `d`. Devuelve su numero; si ya estaba, el que tenia."""
    datos, clase = lista(datos)
    huella = hashlib.sha256(datos).hexdigest()
    hay = d.setdefault("figuras", {})
    for n, f in hay.items():
        if f["huella"] == huella and _sitio(chat, f).is_file():
            return int(n)
    f = {"huella": huella, "clase": TIPOS[clase[0]], "ancho": clase[1], "alto": clase[2], "nombre": str(nombre)[:120]}
    try:
        ruta = _sitio(chat, f)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(datos)
    except OSError:
        raise Fallo("no he podido guardarla en el disco", "FIGURA_DISCO", 500) from None
    n = max(map(int, hay), default=0) + 1
    hay[str(n)] = f
    return n


def saca(chat: str, d: dict, n) -> tuple[bytes, str]:
    f = d.get("figuras", {}).get(str(n))
    try:
        return _sitio(chat, f).read_bytes(), "image/" + f["clase"]
    except (OSError, TypeError):
        raise Fallo("Esa imagen ya no está en el PC.", "FIGURA_NADA", 404) from None


def borra(chat: str) -> None:
    if re.fullmatch(r"t_[0-9a-f]{12}", chat):
        shutil.rmtree(lugar.MANDADAS / chat, ignore_errors=True)
    for ruta in lugar.INFORMES.glob(f"{chat}-*.*") if lugar.INFORMES.is_dir() else ():
        lugar.insiste(lambda r=ruta: r.unlink(missing_ok=True))


def usadas(texto: str) -> list[int]:
    return list(dict.fromkeys(int(m[2]) for m in map(FIGURA.match, str(texto or "").split("\n")) if m))


def pie(dicho) -> str:
    return " ".join(re.sub(r"[|#\[\]*`]", " ", str(dicho or "")).split())[:200]


def hueco(dicho) -> str:
    """Donde iria una imagen que no se tiene."""
    return f"[[{(FALTA + (pie(dicho) or 'sin pie'))[:80].strip()}]]"


def aparta(texto: str) -> str:
    """Cada imagen en su renglon. En una tabla no cabe: queda su pie."""
    sale = []
    for linea in str(texto or "").split("\n"):
        fotos = list(IMAGEN.finditer(linea))
        if not fotos:
            sale.append(linea)
        elif linea.lstrip().startswith("|"):
            sale.append(IMAGEN.sub(lambda m: m[1], linea))
        else:
            resto = IMAGEN.sub("", linea).rstrip()
            sale += [resto] if re.search(r"\w", re.sub(r"^\s*\d+[.)]", "", resto)) else []
            sale += [m[0].strip() for m in fotos]
    return "\n".join(sale)


def coloca(chat: str, d: dict, texto: str, trae=None) -> tuple[str, list[str]]:
    """El texto con sus figuras ya guardadas, y lo que no se ha podido poner, con su porque."""
    malas: list[str] = []
    hechas: dict[str, int] = {}

    def una(m):
        dicho, origen = pie(m[1]), m[2].strip()
        try:
            if propia := re.fullmatch(r"fig:(\d+)", origen):
                if propia[1] not in d.get("figuras", {}):
                    raise Fallo(f"no hay ninguna {origen}", "FIGURA_NADA", 404)
                n = int(propia[1])
            else:
                if origen not in hechas:
                    hechas[origen] = guarda(chat, d, *(trae or (lambda o: _trae(chat, o)))(origen))
                n = hechas[origen]
        except Fallo as fallo:
            malas.append(f"«{dicho or origen}»: {str(fallo).rstrip('.')}")
            return hueco(dicho or Path(origen).stem)
        except Exception as exc:                  # noqa: BLE001 - un PDF o una foto rotos no tiran el informe
            malas.append(f"«{dicho or origen}»: no se ha dejado leer ({type(exc).__name__})")
            return hueco(dicho or Path(origen).stem)
        return f"![{dicho}](fig:{n})"
    texto = "\n".join(IMAGEN.sub(una, linea) for linea in aparta(texto).split("\n"))
    if len(usadas(texto)) > TOPE:
        raise Fallo(f"En un informe caben {TOPE} imágenes.", "FIGURA_MUCHAS", 413)
    return texto, malas
