"""Cambiar un Word o un Excel que ya existe, sin tocar el original: se trabaja en una copia con su revision.

«Memoria_Rev02.docx» pasa a «Memoria_Rev03.docx», al lado. El original no se escribe nunca, este
firmado o no. La copia que ha hecho LIV y nadie mas ha tocado (se sabe por su huella) si se sigue
cambiando, para no dejar una revision por cada retoque. Tambien aqui: pasar uno a PDF para revisarlo y
archivar un entregable en la carpeta de su proyecto.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import a_fondo, archivos, edita_excel, edita_word, figuras, hilo, lugar, pc, proyectos
from .cirugia import Paquete
from .errores import Fallo

CERROJO = threading.RLock()
WORD, EXCEL = (".docx", ".docm"), (".xlsx", ".xlsm")
PESA = 80_000_000
GUARDA = 400                       # copias de las que se recuerda la huella
REVISION = re.compile(r"(?i)^(.*?)([ _.-]*)(rev(?:isi[oó]n)?[ _.-]*)(\d{1,3}|[A-Y])$")
ENTREGABLES = "Entregables"
ESPERA_PDF = 150


# ───── La copia y su nombre ─────────────────────────────────────

def _huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _revision(nombre: str) -> tuple[str, str]:
    """El nombre sin su revision, y la revision como esta escrita («_Rev02»), o vacio."""
    m = REVISION.match(nombre)
    return (m.group(1), nombre[len(m.group(1)):]) if m and m.group(1) else (nombre, "")


def siguiente(nombre: str) -> str:
    """«Memoria_Rev02» -> «Memoria_Rev03»; «Plano-RevB» -> «Plano-RevC»; sin revision, «_Rev01»."""
    m = REVISION.match(nombre)
    if not m or not m.group(1):
        return nombre + "_Rev01"
    vieja = m.group(4)
    nueva = f"{int(vieja) + 1:0{len(vieja)}d}" if vieja.isdigit() else chr(ord(vieja) + 1)
    return m.group(1) + m.group(2) + m.group(3) + nueva


def _hueco(real: Path, clase: str | None = None) -> Path:
    """La primera revision que no exista, al lado del original. Nunca pisa nada."""
    nombre = real.stem
    for _ in range(600):
        nombre = siguiente(nombre)
        destino = real.with_name(nombre + (clase or real.suffix))
        if not destino.exists():
            return destino
    raise Fallo("Hay demasiadas revisiones de ese archivo.", "EDITA_NOMBRE", 409)


def _copias() -> dict:
    hay = lugar.lee(lugar.REVISIONES, {})
    return hay if isinstance(hay, dict) else {}


def _mia(real: Path, datos: bytes) -> bool:
    """Si es una copia que hizo LIV y sigue tal cual la dejo."""
    dato = _copias().get(str(real))
    return isinstance(dato, dict) and dato.get("huella") == _huella(datos)


def _recuerda(destino: Path, datos: bytes, de: Path | None = None) -> None:
    with CERROJO:
        todas = _copias()
        antes = todas.pop(str(destino), {})
        todas[str(destino)] = {"huella": _huella(datos), "de": str(de) if de else antes.get("de", ""), "cuando": time.time()}
        try:
            lugar.guarda(lugar.REVISIONES, dict(list(todas.items())[-GUARDA:]))
        except OSError:
            pass                                  # lo peor que pasa es una revision mas


def _abierto(real: Path) -> bool:
    """Word y Excel dejan al lado un «~$nombre» mientras lo tienen abierto."""
    nombre = real.name
    return any(real.with_name(n).exists() for n in ("~$" + nombre, "~$" + nombre[2:]))


def _guarda(destino: Path, datos: bytes, encima: bool) -> None:
    """Entero o nada: primero al lado, con otro nombre, y luego se cambia."""
    nuevo = None
    try:
        if not encima and destino.exists():
            raise Fallo("Ese nombre ya está cogido.", "EDITA_NOMBRE", 409)
        cual, nuevo = tempfile.mkstemp(prefix="~liv-", suffix=destino.suffix, dir=destino.parent)
        with os.fdopen(cual, "wb") as sale:
            sale.write(datos)
        lugar.insiste(lambda: os.replace(nuevo, destino))
        nuevo = None
    except PermissionError as exc:
        raise Fallo("No me deja escribir ahí. Si lo tienes abierto, ciérralo y lo intento otra vez.", "EDITA_ABIERTO", 409) from exc
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar ({type(exc).__name__}).", "EDITA_GUARDAR", 502) from exc
    finally:
        if nuevo:
            try:
                os.unlink(nuevo)
            except OSError:
                pass


def _coge(archivo, clases: tuple, que: str) -> Path:
    real = archivos._dentro(Path(str(archivo or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe. Búscalo antes con buscar_archivos.", "EDITA_NADA", 404)
    clase = real.suffix.lower()
    if clase not in clases:
        if clase in (".doc", ".xls", ".xlsb", ".rtf"):
            raise Fallo(f"Es del formato antiguo ({clase}). Ábrelo y guárdalo como {clases[0]}; entonces lo cambio.", "EDITA_VIEJO", 415)
        raise Fallo(f"Eso no es un {que} ({' o '.join(clases)}).", "EDITA_TIPO", 415)
    if real.stat().st_size > PESA:
        raise Fallo(f"Ese {que} es demasiado grande para cambiarlo sin abrirlo.", "EDITA_GRANDE", 413)
    archivos.baja(real)
    return real


def _cambia(archivo, cambios, clases, que, con, tope, al_tocar) -> str:
    if not isinstance(cambios, list) or not cambios:
        raise Fallo("Hace falta qué cambiar, en `cambios`.", "EDITA_CAMBIOS", 400)
    if len(cambios) > tope:
        raise Fallo(f"Son demasiados cambios de una vez: como mucho {tope}.", "EDITA_CAMBIOS", 413)
    with CERROJO:
        real = _coge(archivo, clases, que)
        paquete = Paquete(real, que)
        mia = _mia(real, paquete.crudo)
        if mia and _abierto(real):
            raise Fallo(f"«{real.name}» está abierto en {que}: ciérralo y sigo cambiándolo.", "EDITA_ABIERTO", 409)
        datos, hechos, notas = con(paquete, cambios)
        destino = real if mia else _hueco(real)
        _guarda(destino, datos, encima=mia)
        _recuerda(destino, datos, None if mia else real)
    from . import coteja, cuenta_obra, ofertas    # los tres usan este modulo
    coteja.sigue(real, destino)
    cuenta_obra.sigue(real, destino)
    if al_tocar:
        al_tocar(destino, "escrito")
    if mia:
        cabeza = f"Hecho en {destino} (la copia que ya había hecho yo)."
    else:
        cabeza = f"Hecho en una copia: {destino}. El original queda como estaba."
        if _abierto(real):
            notas = [f"Tienes el original abierto en {que}: he partido de lo último que guardaste.", *notas]
    return "\n".join([cabeza, *("- " + h for h in hechos), *(("Conviene saber: " + n) for n in dict.fromkeys(notas))]) + coteja.nota(destino) + cuenta_obra.nota(destino) + ofertas.nota(destino)


def word(archivo, cambios, al_tocar=None) -> str:
    return _cambia(archivo, cambios, WORD, "Word", _edita_word, edita_word.CAMBIOS, al_tocar)


def _por_pasos(paquete, van, que, hace, clase):
    """Los cambios, en orden. Los que van por dentro se hacen aparte, y entonces el resultado solo vale si el programa de verdad lo abre."""
    if not any(isinstance(c, dict) and c.get("que") == "xml" for c in van):
        return hace(paquete, van)
    hechos, notas, datos, tramo = [], [], b"", []

    def suelta():
        nonlocal datos, paquete
        if tramo:
            datos, dichos, mas = hace(paquete, tramo[:])
            hechos.extend(dichos), notas.extend(mas), tramo.clear()
            paquete = Paquete(datos, que)
    for c in van:
        if isinstance(c, dict) and c.get("que") == "xml":
            suelta()
            hechos.append(a_fondo.cambia(paquete, c))
            datos = paquete.hecho()
            paquete = Paquete(datos, que)
        else:
            tramo.append(c)
    suelta()
    with tempfile.TemporaryDirectory(prefix="liv-ve-", ignore_cleanup_errors=True) as carpeta:
        suyo = Path(carpeta) / ("mira" + clase)
        suyo.write_bytes(datos)
        try:
            _a_pdf(suyo, Path(carpeta), solo_suyo=True)
        except Fallo as fallo:
            raise Fallo(f"No he guardado nada: con ese cambio por dentro, {que} no abre el documento (o no lo he podido comprobar).", "FONDO_NO_ABRE", 422) from fallo
    return datos, hechos, notas


def por_dentro(archivo, cual, busca="", al_tocar=None) -> str:
    """El XML de un Word o un Excel: que piezas tiene, o un trozo de una."""
    real = _coge(archivo, WORD + EXCEL, "Word o Excel")
    sale = a_fondo.ve(Paquete(real, "archivo"), cual, busca)
    if al_tocar:
        al_tocar(real, "leído")
    return sale


def mira(archivo, paginas="", al_tocar=None) -> list:
    """Un Word o un Excel tal como se ve impreso: sus paginas, para comprobar como ha quedado."""
    from . import documentos
    real = _coge(archivo, WORD + EXCEL, "Word o Excel")
    with tempfile.TemporaryDirectory(prefix="liv-ve-", ignore_cleanup_errors=True) as carpeta:
        bloques = documentos.mira(_a_pdf(real, Path(carpeta)), paginas)
    if al_tocar:
        al_tocar(real, "visto")
    return bloques


def _edita_word(paquete, van):
    datos, hechos, notas = _por_pasos(paquete, van, "Word", lambda p, suyos: edita_word.edita(p, _con_membrete(suyos), trae), ".docx")
    if b'"liv-indice"' in Paquete(datos, "Word").lee(edita_word.Word(Paquete(datos, "Word"), proteje=False).parte):
        try:
            datos = edita_word.con_paginas(datos, _textos_de)
        except Fallo:
            notas = [*notas, "No he podido ver en qué página cae cada apartado: en Word, botón derecho sobre el índice y «Actualizar campos»."]
    return datos, hechos, notas


def _textos_de(datos: bytes, clase: str = ".docx") -> list[str]:
    """Lo que dice cada pagina de ese documento, tal como la monta Word."""
    import pypdf
    with tempfile.TemporaryDirectory(prefix="liv-ve-", ignore_cleanup_errors=True) as carpeta:
        suyo = Path(carpeta) / ("mira" + clase)
        suyo.write_bytes(datos)
        with open(_a_pdf(suyo, Path(carpeta)), "rb") as f:
            return [p.extract_text() or "" for p in pypdf.PdfReader(f).pages]


def _con_membrete(cambios: list) -> list:
    """El membrete sale de lo que puso la persona, no de lo que traiga el cambio: el modelo solo dice de que empresa o proyecto."""
    from . import membrete
    return [{"que": "membrete", "membrete": membrete.exige(c.get("empresa"), c.get("proyecto"))} if isinstance(c, dict) and c.get("que") == "membrete" else c for c in cambios]


def trae(origen: str) -> dict:
    """La imagen que se nombra en un cambio: de este chat, de su PC, o el logo."""
    return figuras.para_word(hilo.en(), origen)


def excel(archivo, cambios, al_tocar=None) -> str:
    return _cambia(archivo, cambios, EXCEL, "Excel", lambda p, van: _por_pasos(p, van, "Excel", edita_excel.edita, ".xlsx"), edita_excel.CAMBIOS, al_tocar)


DE_FORMA = {*edita_word.hechura_word.QUE, *edita_excel.hechura_excel.QUE}


def _dice_forma(c: dict) -> str:
    """Un cambio de aspecto o de estructura, dicho para quien lo aprueba: que se hace y con que."""
    def dice(v):
        return "sí" if v is True else "no" if v is False else ", ".join(map(str, v)) if isinstance(v, list) else str(v)
    datos = [f"{k.replace('_', ' ')} {dice(v)}" for k, v in c.items() if k != "que" and v not in (None, "", [])]
    return f"{str(c['que']).replace('_', ' ')}: " + "; ".join(datos)[:400]


def _dice_imagen(c: dict) -> str:
    cual = str(c.get("imagen") or "")
    cual = figuras.enviada(cual) or re.split(r"[\\/]", cual)[-1]
    if c["que"] == "quitar_imagen":
        return f"quitar la imagen {c.get('numero') or 1}"
    if c["que"] == "cambiar_imagen":
        return f"cambiar la imagen {c.get('numero') or 1} por «{cual}»"
    donde = str(c.get("donde") or "") or (f"tabla {c.get('tabla') or 1}, fila {c.get('fila')}, columna {c.get('columna')}" if c.get("fila") else
                                          f"detrás de «{c['busca']}»" if c.get("busca") else "final")
    return f"poner la imagen «{cual}»: {donde}" + (f", {c['ancho']} cm de ancho" if c.get("ancho") else "")


def detalle(args: dict) -> str:
    """Lo que se ensena si hay que dar permiso: el archivo y los cambios, uno por linea."""
    lineas = [str(args.get("archivo") or ""), "Se hace en una copia con la revisión siguiente; el original no se toca."]
    for c in (args.get("cambios") or [])[:40]:
        if not isinstance(c, dict):
            continue
        if c.get("que") == "membrete":
            lineas.append("poner el membrete de " + str(c.get("empresa") or c.get("proyecto") or "la empresa de este proyecto") + ", en lugar del logo que haya arriba")
        elif "imagen" in str(c.get("que") or ""):
            lineas.append(_dice_imagen(c))
        elif c.get("que") == "xml":
            lineas.append(f"cambiar por dentro {c.get('parte')}: «{str(c.get('busca') or '')[:200]}» → «{str(c.get('pon') or '')[:400]}»")
        elif c.get("que") in DE_FORMA:
            lineas.append(_dice_forma(c))
        elif c.get("celda"):
            lineas.append(f"{(str(c.get('hoja')) + '!') if c.get('hoja') else ''}{c['celda']} = {c.get('pon', '')}")
        else:
            sitio = str(c.get("busca") or "") or (f"tabla {c.get('tabla') or 1}" + (f", fila {c['fila']}" if c.get("fila") else "") +
                                                 (f", columna {c['columna']}" if c.get("columna") else "") if c.get("que") in ("celda", "fila", "quitar") else "")
            pon = " | ".join(map(str, c["valores"])) if isinstance(c.get("valores"), list) else str(c.get("pon") or "")
            lineas.append(f"{str(c.get('que') or '').replace('_', ' ')}: {sitio}" + (f" → {pon}" if pon else ""))
    return "\n".join(lineas)


# ───── A PDF, para revisarlo ────────────────────────────────────

# El archivo y el destino van en variables de entorno: su nombre no puede colar ordenes. Se abre para
# leer, sin macros y sin preguntar nada; la contrasena de mentira hace que uno protegido falle en vez
# de quedarse esperando con una ventana que nadie ve.
CON_WORD = r"""
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject Word.Application
try {
  $w.Visible = $false; $w.DisplayAlerts = 0; $w.AutomationSecurity = 3
  $d = $w.Documents.Open($env:LIV_ENTRA, $false, $true, $false, 'x')
  $d.ExportAsFixedFormat($env:LIV_SALE, 17)
  $d.Close($false)
} finally { $w.Quit() }
"""
CON_EXCEL = r"""
$ErrorActionPreference = 'Stop'
$e = New-Object -ComObject Excel.Application
try {
  $e.Visible = $false; $e.DisplayAlerts = $false; $e.AskToUpdateLinks = $false; $e.AutomationSecurity = 3
  $l = $e.Workbooks.Open($env:LIV_ENTRA, 0, $true, [Type]::Missing, 'x')
  $l.ExportAsFixedFormat(0, $env:LIV_SALE)
  $l.Close($false)
} finally { $e.Quit() }
"""


def _libreoffice() -> str:
    hallado = shutil.which("soffice") or shutil.which("libreoffice")
    if hallado:
        return hallado
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        suyo = Path(base or "") / "LibreOffice" / "program" / "soffice.exe"
        if base and suyo.is_file():
            return str(suyo)
    return ""


def _a_pdf(real: Path, carpeta: Path, solo_suyo: bool = False) -> Path:
    """El PDF, hecho en una carpeta aparte por Word o Excel; si no estan, por LibreOffice. `solo_suyo`: LibreOffice perdona errores que Word
    no, asi que en Windows no vale para comprobar que un documento esta bien."""
    sale = carpeta / "revision.pdf"
    if sys.platform == "win32":
        guion = CON_WORD if real.suffix.lower() in WORD else CON_EXCEL
        try:
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", guion],
                           env={**os.environ, "LIV_ENTRA": str(real), "LIV_SALE": str(sale)},
                           capture_output=True, timeout=ESPERA_PDF, creationflags=pc.SIN_VENTANA)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if sale.is_file() and sale.stat().st_size:
            return sale
        if solo_suyo:
            raise Fallo("No lo abre.", "PDF_FALLO", 502)
    programa = _libreoffice()
    if not programa:
        raise Fallo("Para pasarlo a PDF hace falta Word o Excel (o LibreOffice) en este PC, y no lo he conseguido con ninguno.", "PDF_CON_QUE", 409)
    copia = carpeta / ("documento" + real.suffix.lower())
    shutil.copyfile(real, copia)
    try:
        subprocess.run([programa, f"-env:UserInstallation={(carpeta / 'perfil').as_uri()}", "--headless", "--norestore",
                        "--convert-to", "pdf", "--outdir", str(carpeta), str(copia)],
                       capture_output=True, timeout=ESPERA_PDF, creationflags=pc.SIN_VENTANA)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fallo("El programa que hace el PDF no ha contestado.", "PDF_FALLO", 502) from exc
    hecho = carpeta / "documento.pdf"
    if not hecho.is_file() or not hecho.stat().st_size:
        raise Fallo("No ha salido el PDF: ese archivo no se deja abrir.", "PDF_FALLO", 502)
    return hecho


def pdf(archivo, al_tocar=None) -> str:
    return f"PDF hecho: {hace_pdf(archivo, al_tocar)}."


def hace_pdf(archivo, al_tocar=None, hecho: bytes = b"") -> Path:
    """El PDF, al lado del documento. `hecho`: el que ya se hizo para verlo, si el documento sigue igual."""
    real = _coge(archivo, WORD + EXCEL, "Word o Excel")
    datos = hecho
    if not datos:
        with tempfile.TemporaryDirectory(prefix="liv-pdf-", ignore_cleanup_errors=True) as carpeta:
            datos = _a_pdf(real, Path(carpeta)).read_bytes()
    if not datos.startswith(b"%PDF"):
        raise Fallo("No ha salido el PDF.", "PDF_FALLO", 502)
    destino, n = real.with_suffix(".pdf"), 1
    with CERROJO:
        while destino.exists() and not _mia(destino, destino.read_bytes()):
            n += 1
            destino = real.with_name(f"{real.stem}-{n}.pdf")
        _guarda(destino, datos, encima=destino.exists())
        _recuerda(destino, datos, real)
    if al_tocar:
        al_tocar(destino, "escrito")
    return destino


# ───── Archivar un entregable ───────────────────────────────────

def _entregables(base: Path) -> Path:
    """La carpeta de entregables del proyecto, con el nombre que ya tenga («04 Entregables»), o una nueva."""
    try:
        for hija in sorted(base.iterdir()):
            if hija.is_dir() and not proyectos._enlace(hija) and "entregable" in hija.name.lower():
                return hija
    except OSError as exc:
        raise Fallo("Esa carpeta no se deja mirar.", "ARCHIVA_FALLO", 502) from exc
    return base / ENTREGABLES


def _plan(cual, archivo) -> dict:
    """Donde iria ese entregable, sin tocar nada."""
    p = proyectos.uno(cual)
    base, porque = proyectos._carpeta(p)
    if base is None:
        raise Fallo(porque or f"«{p['nombre']}» no tiene carpeta. Enlázala en la pestaña Proyectos y lo archivo.", "ARCHIVA_CARPETA", 409)
    real = archivos._dentro(Path(str(archivo or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe.", "ARCHIVA_NADA", 404)
    sitio = archivos._dentro(_entregables(base))
    if sitio in real.parents:
        raise Fallo(f"Ese archivo ya está en «{sitio.name}».", "ARCHIVA_YA", 409)
    archivos.baja(real)
    huella = _huella(real.read_bytes())
    raiz, suya = _revision(real.stem)
    guardados = {}
    if sitio.is_dir():
        for hija in sitio.iterdir():
            if hija.is_file() and hija.suffix.lower() == real.suffix.lower() and _revision(hija.stem)[0].casefold() == raiz.casefold():
                guardados[hija.name.casefold()] = hija
    igual = next((h for h in guardados.values() if h.stat().st_size == real.stat().st_size and _huella(h.read_bytes()) == huella), None)
    if igual is not None:
        raise Fallo(f"Ya está archivado, y es el mismo: {igual}.", "ARCHIVA_YA", 409)
    if suya:
        destino = sitio / real.name
        if destino.name.casefold() in guardados:
            raise Fallo(f"En «{sitio.name}» ya hay un {destino.name} y no es igual que este. No lo piso: sube la revisión del nuevo "
                        f"({siguiente(real.stem)}{real.suffix}) y lo archivo.", "ARCHIVA_DISTINTO", 409)
    else:
        nombre = raiz + "_Rev01"
        while (nombre + real.suffix).casefold() in guardados:
            nombre = siguiente(nombre)
        destino = sitio / (nombre + real.suffix)
    return {"proyecto": p, "de": real, "a": destino, "huella": huella}


def detalle_archiva(args: dict) -> str:
    try:
        plan = _plan(args.get("proyecto"), args.get("archivo"))
    except Fallo as fallo:
        return str(fallo)
    return (f"Copiar  {plan['de']}\na  {plan['a']}\nEs una copia: el original se queda donde está, no se pisa ni se borra nada, y no se "
            "crea ningún enlace para compartir. Si esa carpeta está compartida en OneDrive, quien tenga acceso lo verá.")


def archiva(cual, archivo, nota="", al_tocar=None) -> str:
    with CERROJO:
        plan = _plan(cual, archivo)
        destino = plan["a"]
        try:
            destino.parent.mkdir(exist_ok=True)
        except OSError as exc:
            raise Fallo("No se ha podido crear la carpeta de entregables.", "ARCHIVA_FALLO", 502) from exc
        datos = plan["de"].read_bytes()
        if _huella(datos) != plan["huella"]:
            raise Fallo("Ese archivo acaba de cambiar. Guárdalo, ciérralo y lo archivo.", "ARCHIVA_CAMBIA", 409)
        _guarda(destino, datos, encima=False)
        if _huella(destino.read_bytes()) != plan["huella"]:
            raise Fallo("La copia no ha quedado igual que el original. Mírala antes de usarla.", "ARCHIVA_FALLO", 502)
    if al_tocar:
        al_tocar(destino, "escrito")
    dicha = " ".join(str(nota or "").split())[:300]
    proyectos.anota(plan["proyecto"]["id"], f"Entregable archivado: {destino.name}" + (f". {dicha}" if dicha else "."))
    return f"Archivado en {destino}, y apuntado en la bitácora de «{plan['proyecto']['nombre']}». El original sigue en su sitio."
