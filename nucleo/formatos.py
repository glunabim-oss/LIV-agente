"""Los formatos de la persona: un Word o un Excel suyo que LIV guarda y sobre el que hace los siguientes.

«Sigue este formato» es esto: el archivo se guarda entero, y cada documento nuevo empieza siendo una copia suya, con sus tablas, su
letra, su encabezado y sus formulas. No se describe el formato para imitarlo despues: se usa el mismo. Luego se cambian los datos
(nucleo/edita.py) o, si es un documento de texto, se rehace el cuerpo con sus estilos.

Estan en el PC, que es donde se hacen los documentos. Entran en la copia de seguridad.
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from pathlib import Path

from . import agenda, archivos, coteja, edita, edita_word, empresas, lugar, membrete, pc, proyectos
from .cirugia import Paquete
from .errores import Fallo

CERROJO = threading.RLock()
TOPE, NOMBRE, NOTAS = 40, 60, 600
PESA = 10 * 1024 * 1024
DATOS = ("Trae los datos del documento del que salió. Cambia TODOS los que no sean de este (cliente, proyecto, fechas, números, montos, partidas) y no dejes ninguno de "
         "antes: lo que no sepas, escríbelo «[Por confirmar]» y díselo.")


def _todos() -> list[dict]:
    dato = lugar.lee(lugar.FORMATOS, {})
    sale = []
    lista = dato.get("formatos") if isinstance(dato, dict) else None
    for f in lista if isinstance(lista, list) else []:
        if isinstance(f, dict) and re.fullmatch(r"f_[0-9a-f]{12}", str(f.get("id"))) and str(f.get("clase")) in (*edita.WORD, *edita.EXCEL) and str(f.get("nombre") or "").strip():
            sale.append({"id": f["id"], "nombre": str(f["nombre"])[:NOMBRE], "clase": f["clase"], "empresa": str(f.get("empresa") or ""), "notas": str(f.get("notas") or "")[:NOTAS],
                         "cuando": f.get("cuando") or 0, "fijos": [str(x) for x in f["fijos"] if re.fullmatch(r"[0-9a-f]{10}", str(x))][-200:] if isinstance(f.get("fijos"), list) else []})
    return [f for f in sale if _sitio(f).is_file()]


def _guarda(todos: list[dict]) -> None:
    try:
        lugar.guarda(lugar.FORMATOS, {"formatos": todos})
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar el formato ({type(exc).__name__}).", "FORMATO_DISCO", 500) from exc


def _sitio(f: dict) -> Path:
    return lugar.FORMATOS_HOJAS / (f["id"] + f["clase"])


def _empresa(f: dict) -> str:
    return next((e["nombre"] for e in empresas.lista() if e["id"] == f["empresa"]), "")


def _dicho(f: dict) -> str:
    return f"«{f['nombre']}»" + (f" ({de})" if (de := _empresa(f)) else "")


def _es(clase: str) -> str:
    return "Excel" if clase in edita.EXCEL else "Word"


def _revisa(datos_o_ruta, clase: str) -> bytes:
    """Que se pueda abrir y cambiar: un formato que luego no se deja usar no sirve."""
    paquete = Paquete(datos_o_ruta, _es(clase))
    if clase in edita.WORD:
        edita_word.Word(paquete)
    if len(paquete.crudo) > PESA:
        raise Fallo("Ese archivo pesa más de 10 MB: para un formato, quítale las fotos.", "FORMATO_GRANDE", 413)
    return paquete.crudo


def guarda(archivo, nombre="", empresa="", notas="") -> dict:
    """Uno nuevo; o el que ya se llamaba asi en esa empresa, puesto al dia."""
    if not str(archivo or "").strip():
        raise Fallo("Falta qué archivo es, en `archivo`: su ruta completa.", "FORMATO_ARCHIVO", 400)
    ruta = Path(str(archivo or "").strip().strip('"'))
    clase = ruta.suffix.lower()
    real = edita._coge(archivo, edita.EXCEL if clase.startswith(".xl") else edita.WORD, "Word o un Excel")
    return _apunta(_revisa(real, real.suffix.lower()), real.suffix.lower(), nombre or edita._revision(real.stem)[0], empresa, notas)


def _apunta(datos: bytes, clase: str, nombre, empresa, notas) -> dict:
    nombre = re.sub(r"(?i)^formato(?:\s+de)?\s+|[_]+", " ", agenda._texto(str(nombre).replace("_", " "), 200)).strip()[:NOMBRE].strip() or "Formato"
    de = empresas.una(empresa)["id"] if str(empresa or "").strip() else ""
    with CERROJO:
        todos = _todos()
        ya = next((f for f in todos if agenda._plano(f["nombre"]) == agenda._plano(nombre) and f["empresa"] == de), None)
        if ya is None and len(todos) >= TOPE:
            raise Fallo(f"Caben {TOPE} formatos: quita alguno.", "FORMATO_LLENO", 409)
        f = {"id": "f_" + hashlib.sha256(os.urandom(16)).hexdigest()[:12], "nombre": nombre, "clase": clase, "empresa": de,
             "notas": membrete._limpio(notas, NOTAS) or (ya["notas"] if ya else ""), "cuando": int(time.time()), "fijos": ya["fijos"] if ya else []}
        try:
            lugar.FORMATOS_HOJAS.mkdir(parents=True, exist_ok=True)
            _sitio(f).write_bytes(datos)
        except OSError as exc:
            raise Fallo(f"No se ha podido guardar el formato ({type(exc).__name__}).", "FORMATO_DISCO", 500) from exc
        _guarda([*(x for x in todos if x is not ya), f])
        if ya:
            _fuera(ya)
    return {**f, "ya": ya is not None}


def fija(cual, dato: str) -> None:
    """Un dato que en este formato va siempre igual: no se marca mas."""
    with CERROJO:
        todos = _todos()
        f = next((f for f in todos if f["id"] == str(cual or "")), None)
        if f is None:
            raise Fallo("Ese formato ya no está guardado.", "FORMATO_NADA", 404)
        f["fijos"] = [*(x for x in f["fijos"] if x != dato), dato][-200:]
        _guarda(todos)


def _fuera(f: dict) -> None:
    try:
        _sitio(f).unlink(missing_ok=True)
    except OSError:
        pass                                      # abierto en Word: sin apuntar, ya no cuenta


def halla(dicho, empresa="") -> dict:
    todos, llano = _todos(), agenda._plano(dicho)
    if not todos:
        raise Fallo("Aún no hay ningún formato guardado: se guarda con que=guardar y su `archivo`.", "FORMATO_NADA", 404)
    de = empresas.una(empresa)["id"] if str(empresa or "").strip() else ""
    son = [f for f in todos if f["id"] == str(dicho).strip()] or [f for f in todos if agenda._plano(f["nombre"]) == llano]
    if not son:
        palabras = set(proyectos._palabras(dicho)) - {"formato", "de", "del", "la", "el"}
        son = [f for f in todos if palabras and palabras <= set(proyectos._palabras(f"{f['nombre']} {_empresa(f)}"))]
    if len(son) > 1 and de:
        son = [f for f in son if f["empresa"] == de] or son
    if len(son) == 1:
        return son[0]
    if son:
        raise Fallo("Hay varios formatos así: " + "; ".join(_dicho(f) for f in son[:8]) + ". Di cuál, o de qué empresa.", "FORMATO_VARIOS", 409)
    raise Fallo(f"No hay ningún formato «{str(dicho)[:50]}». Los que hay: " + "; ".join(_dicho(f) for f in todos[:20]) + ".", "FORMATO_NADA", 404)


def quita(cual, empresa="") -> dict:
    with CERROJO:
        f = halla(cual, empresa)
        _guarda([x for x in _todos() if x["id"] != f["id"]])
        _fuera(f)
    return f


def nuevo(cual="", archivo="", nombre="", contenido="", empresa="", proyecto="", al_tocar=None, continua="") -> str:
    """Un documento que empieza siendo el formato. Queda como copia de LIV, asi que lo que se le cambie va en el mismo archivo.
    `continua`: es el siguiente de uno del mismo proyecto, y esto es lo que hay que cambiarle."""
    if not str(cual or "").strip() and not str(archivo or "").strip():
        raise Fallo("Di sobre qué formato, en `formato`, o qué `archivo`.", "FORMATO_ARCHIVO", 400)
    if str(cual or "").strip():
        f = halla(cual, empresa)
        base, clase, dicho, notas = _sitio(f), f["clase"], _dicho(f), f["notas"]
    else:
        base = edita._coge(archivo, edita.EXCEL if str(archivo or "").strip().strip('"').lower().endswith((".xlsx", ".xlsm", ".xls")) else edita.WORD, "Word o un Excel")
        f, clase, dicho, notas = None, base.suffix.lower(), f"«{base.name}»", ""
    datos = _revisa(base, clase)
    if str(contenido or "").strip():
        if clase not in edita.WORD:
            raise Fallo("Con `contenido` solo se rehace un Word. En un Excel, cambia sus celdas con editar_excel.", "FORMATO_CONTENIDO", 400)
        doc = edita_word.Word(Paquete(datos, "Word"), edita.trae)
        doc.rehace(str(contenido))
        datos = doc.paquete.hecho()
    destino = Path(archivos.nuevo("", str(nombre or "").strip() or (f["nombre"] if f else edita._revision(base.stem)[0]), clase, datos))
    edita._recuerda(destino, datos)
    coteja.apunta(destino, base, clase, f["nombre"] if f else base.name, f["id"] if f else "", proyecto, bool(continua))
    if al_tocar:
        al_tocar(destino, "escrito")
    partes = [f"Hecho en {destino}, sobre {dicho}: lleva su encabezado, su letra y sus tablas."]
    if f and f["empresa"] and str(proyecto or "").strip():
        suya, _como = membrete.cual(proyecto)
        principal = {e["id"]: e["de"] or e["id"] for e in empresas.lista()}
        if suya and principal.get(suya) != principal.get(f["empresa"]):
            partes.append(f"OJO: ese formato es de {_empresa(f)}, y el proyecto es de {membrete.de(suya)['nombre']}. Díselo antes de seguir.")
    if notas:
        partes.append(f"Lo que pidió la persona para este formato: {' '.join(notas.split())}")
    if f and f["empresa"] and (fijo := membrete._guias(membrete.de(f["empresa"]))):
        partes.append(f"Lo fijo al escribir por {_empresa(f)}: {fijo}")
    if str(contenido or "").strip():
        partes.append("El texto es el que has dado. Revisa que el encabezado y el pie no lleven datos de otro documento: léelo con leer_archivo." + coteja.nota(destino))
    else:
        partes.append((continua or DATOS) + f" Con {'editar_excel' if clase in edita.EXCEL else 'editar_word'} sobre esa misma ruta, todo en una llamada. Esto es lo que lleva ahora:\n\n"
                      + str(archivos.leer(str(destino))))
    return "\n".join(partes)


# ───── Lo que sabe Claude, y la herramienta ─────

def para_el_modelo() -> str:
    todos = _todos()
    if not todos:
        return ""
    return ("\n\nFORMATOS SUYOS, que te dio para seguirlos siempre: " + "; ".join(_dicho(f) + (f" [{' '.join(f['notas'].split())[:160]}]" if f["notas"] else "") for f in todos)
            + ". Si pide un documento de esos, hazlo sobre su formato (`formato`, que=nuevo) sin que lo diga ni preguntar, no con escribir_archivo.")


def usa(a: dict, al_tocar=None) -> str:
    que = str(a.get("que") or "")
    if que == "guardar":
        f = guarda(a.get("archivo"), a.get("formato") or a.get("nombre"), a.get("empresa"), a.get("notas"))
        return (f"{'Puesto al día' if f['ya'] else 'Guardado'} el formato {_dicho(f)}. Desde ahora los documentos así salen de él, sin que lo repita."
                + ("" if f["empresa"] or not empresas.lista() else f" No está dicho de qué empresa es ({empresas.cuales()}): si lo sabes, guárdalo otra vez con `empresa`."))
    if que == "nuevo":
        return nuevo(a.get("formato"), a.get("archivo"), a.get("nombre"), a.get("contenido"), a.get("empresa"), a.get("proyecto"), al_tocar)
    if que == "ver":
        if not str(a.get("formato") or "").strip():
            return "; ".join(f"{_dicho(f)}, {_es(f['clase'])}" for f in _todos()) or "No hay ningún formato guardado."
        f = halla(a["formato"], a.get("empresa"))
        from . import documentos
        return f"{_dicho(f)}" + (f". Notas: {f['notas']}" if f["notas"] else "") + f"\n\n{documentos.lee(_sitio(f))}"
    if que == "quitar":
        return f"Quitado el formato {_dicho(quita(a.get('formato'), a.get('empresa')))}. Los documentos hechos con él siguen donde están."
    raise Fallo("`que` es: guardar, nuevo, ver o quitar.", "FORMATO_QUE", 400)


def ve(a: dict) -> str:
    que = {"guardar": "guardar formato", "nuevo": "documento nuevo sobre un formato", "ver": "mirar los formatos", "quitar": "quitar formato"}.get(str(a.get("que")), "formato")
    dicho = str(a.get("nombre") if a.get("que") == "nuevo" and a.get("nombre") else a.get("formato") or re.split(r"[\\/]", str(a.get("archivo") or ""))[-1])
    return que + (f" · {dicho[:50]}" if dicho else "")


# ───── La ventana ─────

def vista() -> list[dict]:
    return [] if lugar.nube() else [{"id": f["id"], "nombre": f["nombre"], "empresa": f["empresa"], "es": _es(f["clase"])} for f in _todos()]


def recibe(datos: bytes, nombre: str, empresa: str) -> dict:
    clase = Path(str(nombre)).suffix.lower()
    if clase not in (*edita.WORD, *edita.EXCEL):
        raise Fallo("Un formato es un Word (.docx) o un Excel (.xlsx). Si es de los antiguos, ábrelo y guárdalo así.", "FORMATO_TIPO", 415)
    _apunta(_revisa(bytes(datos or b""), clase), clase, edita._revision(Path(str(nombre)).stem)[0], empresa, "")
    return {"formatos": vista()}


def desde_ventana(dato: dict) -> dict:
    if dato.get("quita"):
        quita(dato["quita"])
    elif dato.get("abre"):
        f = halla(dato["abre"])
        pc._lanza(str(_sitio(f)), f["nombre"])
    return {"formatos": vista()}
