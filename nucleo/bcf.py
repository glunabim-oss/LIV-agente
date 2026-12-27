"""BCF: las incidencias de un modelo, en el archivo que entienden BIMcollab, Zoom, Revit, Navisworks o Dalux.

    lee         lo que trae un BCF 2.0, 2.1 o 3.0
    imagen      la captura de una incidencia
    escribe     un BCF 2.1 nuevo, el que abren todos
    responde    una copia de un BCF con comentarios o estados nuevos; lo demas queda como estaba

Un BCF es un zip: una carpeta por incidencia, con su ficha (markup.bcf), sus vistas (.bcfv: la camara y
los objetos elegidos, por su GlobalId de IFC) y sus capturas. Aqui no hace falta ningun paquete: es la
biblioteca de Python. Lo que viene dentro lo ha escrito otra persona, y se trata como tal: sin
declaraciones de tipos, con medida, y sin sacar nada a disco con el nombre que traiga.
"""
from __future__ import annotations

import datetime as dt
import io
import lzma
import re
import uuid
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

from .errores import Fallo

PIEZA, TODO, PIEZAS = 30 * 1024 * 1024, 600 * 1024 * 1024, 40_000
XML = 12 * 1024 * 1024
IMAGENES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"))
IFC = re.compile(r"[0-9A-Za-z_$]{22}")
GUID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
ILEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
OBJETOS = 1000                    # los que caben en una incidencia nueva: con mas, el propio estandar avisa de que es demasiado


def _abre(crudo: bytes) -> zipfile.ZipFile:
    try:
        try:                                      # hay programas que escriben los acentos en UTF-8 sin avisarlo en el zip
            saco = zipfile.ZipFile(io.BytesIO(crudo), metadata_encoding="utf-8")
        except UnicodeDecodeError:
            saco = zipfile.ZipFile(io.BytesIO(crudo))
        piezas = saco.infolist()
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError) as exc:
        raise Fallo("Eso no es un BCF: tendría que ser un .bcf o un .bcfzip.", "BCF_ROTO", 415) from exc
    if len(piezas) > PIEZAS or sum(p.file_size for p in piezas) > TODO:
        raise Fallo("Ese BCF es demasiado grande.", "BCF_GRANDE", 413)
    return saco


def _pieza(saco: zipfile.ZipFile, nombre: str, tope: int = PIEZA) -> bytes:
    try:
        if saco.getinfo(nombre).file_size > tope:
            raise Fallo("Una de las piezas de ese BCF es demasiado grande.", "BCF_GRANDE", 413)
        with saco.open(nombre) as papel:
            crudo = papel.read(tope + 1)
    except KeyError:
        return b""
    except (zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError, ValueError, zlib.error, EOFError, lzma.LZMAError) as exc:
        raise Fallo("Ese BCF está dañado o lleva contraseña.", "BCF_ROTO", 415) from exc
    if len(crudo) > tope:                         # la cabecera del zip puede mentir
        raise Fallo("Una de las piezas de ese BCF es demasiado grande.", "BCF_GRANDE", 413)
    return crudo


def _xml(crudo: bytes) -> ET.Element | None:
    """Un XML ajeno. Con declaracion de tipos no se lee: por ahi van las bombas y los archivos de fuera."""
    if not crudo:
        return None
    junto = crudo.replace(b"\0", b"").upper()     # tambien si viene en UTF-16
    if b"<!DOCTYPE" in junto or b"<!ENTITY" in junto:
        raise Fallo("Ese BCF lleva cosas que un BCF no lleva, y no lo abro.", "BCF_RARO", 415)
    try:
        return ET.fromstring(crudo)
    except (ET.ParseError, LookupError, ValueError) as exc:
        raise Fallo("Una de las fichas de ese BCF está mal escrita.", "BCF_ROTO", 415) from exc


def _seco(e: ET.Element) -> str:
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def _hijo(e, nombre: str):
    return next((h for h in e if _seco(h) == nombre), None) if e is not None else None


def _hijos(e, nombre: str) -> list:
    return [h for h in e if _seco(h) == nombre] if e is not None else []


def _todos(e, nombre: str) -> list:
    return [h for h in e.iter() if _seco(h) == nombre] if e is not None else []


def _texto(e, nombre: str) -> str:
    h = _hijo(e, nombre)
    return (h.text or "").strip() if h is not None else ""


def _tres(e) -> list[float] | None:
    try:
        return [float(_texto(e, c)) for c in "XYZ"] if e is not None else None
    except ValueError:
        return None


# ───── Leer ────────────────────────────────────────────────────

def _vista(saco: zipfile.ZipFile, carpeta: str, guid: str, archivo: str, foto: str) -> dict:
    """Una vista: que objetos senala y desde donde se mira."""
    vista = {"guid": guid, "foto": foto if foto and carpeta + foto in _nombres(saco) else ""}
    try:
        raiz = _xml(_pieza(saco, carpeta + archivo, XML)) if archivo else None
    except Fallo as fallo:                        # una vista rota o enorme no se lleva por delante la incidencia
        if fallo.code == "BCF_RARO":
            raise
        return {**vista, "rota": True}
    if raiz is None:
        return vista
    vista["archivo"] = archivo
    partes, elegidos = _hijo(raiz, "Components"), []
    if partes is not None:
        elegidos = _todos(_hijo(partes, "Selection"), "Component")
        if not elegidos:                          # en BCF 2.0 cada objeto dice si esta elegido
            sueltos = _hijos(partes, "Component")
            elegidos = [c for c in sueltos if str(c.get("Selected")).lower() in ("true", "1")] or \
                [c for c in sueltos if str(c.get("Visible")).lower() not in ("false", "0")]      # lo que se escondio no es el asunto
    guids = [c.get("IfcGuid") or "" for c in elegidos]
    vista["objetos"] = list(dict.fromkeys(g for g in guids if IFC.fullmatch(g)))
    vista["sin_guid"] = sum(not IFC.fullmatch(g) for g in guids)
    for clase in ("PerspectiveCamera", "OrthogonalCamera"):
        camara = _hijo(raiz, clase)
        if camara is not None:
            vista["camara"] = {"ojo": _tres(_hijo(camara, "CameraViewPoint")), "hacia": _tres(_hijo(camara, "CameraDirection"))}
    return vista


def _ficha(saco: zipfile.ZipFile, carpeta: str) -> dict | None:
    raiz = _xml(_pieza(saco, carpeta + "markup.bcf", XML))
    tema = _hijo(raiz, "Topic")
    if tema is None:
        return None
    etiquetas = [t for t in ((e.text or "").strip() for e in _hijos(tema, "Labels") + _todos(_hijo(tema, "Labels"), "Label")) if t]
    fotos, vistas = [], []
    for v in _hijos(raiz, "Viewpoints") + _hijos(_hijo(tema, "Viewpoints"), "ViewPoint"):
        vistas.append(_vista(saco, carpeta, v.get("Guid") or "", _texto(v, "Viewpoint"), _texto(v, "Snapshot")))
    if not vistas and any(carpeta + n in _nombres(saco) for n in ("viewpoint.bcfv", "snapshot.png")):
        vistas = [_vista(saco, carpeta, "", "viewpoint.bcfv", "snapshot.png")]
    fotos = [v["foto"] for v in vistas if v["foto"]]
    comentarios = [{"dia": _texto(c, "Date"), "quien": _texto(c, "Author"), "dice": _texto(c, "Comment")}
                   for c in _hijos(raiz, "Comment") + _hijos(_hijo(tema, "Comments"), "Comment")]
    cabeza = _hijo(raiz, "Header")
    return {
        "guid": tema.get("Guid") or carpeta.strip("/"), "carpeta": carpeta, "numero": tema.get("ServerAssignedId") or _texto(tema, "Index"),
        "titulo": _texto(tema, "Title"), "clase": tema.get("TopicType") or "", "estado": tema.get("TopicStatus") or "",
        "prioridad": _texto(tema, "Priority"), "etapa": _texto(tema, "Stage"), "etiquetas": list(dict.fromkeys(etiquetas)),
        "asignada": _texto(tema, "AssignedTo"), "vence": _texto(tema, "DueDate"), "creada": _texto(tema, "CreationDate"),
        "la_creo": _texto(tema, "CreationAuthor"), "cambiada": _texto(tema, "ModifiedDate"), "descripcion": _texto(tema, "Description"),
        "comentarios": sorted(comentarios, key=lambda c: c["dia"]), "vistas": vistas, "fotos": fotos,
        "vistas_rotas": sum(bool(v.get("rota")) for v in vistas), "objetos_sin_guid": max((v.get("sin_guid", 0) for v in vistas), default=0),
        "objetos": list(dict.fromkeys(g for v in vistas for g in v.get("objetos", []))),
        "modelos": list(dict.fromkeys(t for t in (_texto(f, "Filename") or _texto(f, "Reference") for f in _todos(cabeza, "File")) if t))}


def _nombres(saco: zipfile.ZipFile) -> set:
    """Lo que hay en el zip, hecho una vez: con miles de vistas, recorrerlo por cada una tardaria una eternidad."""
    if not hasattr(saco, "liv_nombres"):
        saco.liv_nombres = set(saco.namelist())
    return saco.liv_nombres


def _carpetas(saco: zipfile.ZipFile) -> list[str]:
    return [n[:-len("markup.bcf")] for n in saco.namelist() if n.endswith("/markup.bcf") and n.count("/") == 1]


def _version(saco: zipfile.ZipFile) -> str:
    raiz = _xml(_pieza(saco, "bcf.version", XML))
    return (raiz.get("VersionId") or _texto(raiz, "DetailedVersion")) if raiz is not None else ""


LISTAS = {"estado": ("TopicStatus", "TopicStatuses"), "prioridad": ("Priority", "Priorities"), "asignada": ("User", "Users"),
          "clase": ("TopicType", "TopicTypes")}


def _admite(saco: zipfile.ZipFile, proyecto, fichas: list[dict]) -> dict:
    """Los estados, prioridades, personas y clases que acepta el proyecto de donde sale: los de su lista (extensions.xml
    en la 3.0, un esquema en la 2.1) y los que ya se usan en sus incidencias."""
    sale: dict = {}
    try:
        raiz = _xml(_pieza(saco, "extensions.xml", XML))
        esquema = _xml(_pieza(saco, (_texto(proyecto, "ExtensionSchema") or "extensions.xsd").replace("\\", "/").split("/")[-1], XML)) if raiz is None else None
    except Fallo as fallo:
        if fallo.code == "BCF_RARO":
            raise
        return sale
    for campo, (uno, varios) in LISTAS.items():
        if raiz is not None:
            suyos = [(e.text or "").strip() for e in _hijos(_hijo(raiz, varios), uno)]
        else:
            tipo = next((e for e in _todos(esquema, "simpleType") if e.get("name") == ("UserIdType" if uno == "User" else uno)), None)
            suyos = [str(e.get("value") or "").strip() for e in _todos(tipo, "enumeration")]
        if any(suyos):
            sale[campo] = list(dict.fromkeys(t for t in suyos + [f[campo] for f in fichas] if t))
    return sale


def _numera(fichas: list[dict]) -> None:
    """El numero con que se nombra cada incidencia, `n`: el suyo si todas lo traen y no se repite; si no, su puesto en el
    archivo. Es el unico que vale para pedirla: con dos maneras de contar se acaba contestando a la que no era."""
    suyos = [f["numero"] for f in fichas]
    propios = all(suyos) and len(set(suyos)) == len(suyos)
    for puesto, f in enumerate(fichas, 1):
        n = f["numero"] if propios else str(puesto)
        f["n"] = int(n) if n.isdecimal() and str(int(n[:12])) == n else n


def lee(crudo: bytes) -> dict:
    """El BCF entero: su version, su proyecto y sus incidencias."""
    with _abre(crudo) as saco:
        version, proyecto = _version(saco), _xml(_pieza(saco, "project.bcfp", XML))
        fichas, rotas = [], 0
        for carpeta in _carpetas(saco):
            try:
                ficha = _ficha(saco, carpeta)
            except Fallo as fallo:
                if fallo.code == "BCF_RARO":
                    raise
                ficha = None
            rotas += ficha is None
            fichas += [ficha] if ficha else []
        admite = _admite(saco, proyecto, fichas)
    if not fichas and not version:
        raise Fallo("Ese archivo es un zip, pero no lleva incidencias dentro.", "BCF_ROTO", 415)
    fichas.sort(key=lambda f: (f["creada"], int(f["numero"]) if f["numero"].isdecimal() and len(f["numero"]) < 10 else 0, f["guid"]))
    _numera(fichas)
    suyo = _hijo(proyecto, "Project")
    return {"version": version or "?", "proyecto": _texto(suyo, "Name"), "incidencias": fichas, "sin_leer": rotas, "admite": admite}


def imagen(crudo: bytes, ficha: dict, cual: int = 1) -> tuple[bytes, str]:
    fotos = ficha.get("fotos") or []
    if not 1 <= cual <= len(fotos):
        raise Fallo("Esa incidencia no trae esa captura." if fotos else "Esa incidencia no trae captura.", "BCF_FOTO", 404)
    with _abre(crudo) as saco:
        dato = _pieza(saco, ficha["carpeta"] + fotos[cual - 1])
    clase = next((c for cabeza, c in IMAGENES if dato.startswith(cabeza)), "")
    if not clase:
        raise Fallo("La captura de esa incidencia no es una imagen que sepa abrir.", "BCF_FOTO", 415)
    return dato, clase


# ───── Escribir ──────────────────────────────────────────────────

def _limpio(texto) -> str:
    return ILEGAL.sub("", str(texto if texto is not None else "")).replace("\r\n", "\n").strip()


def _ahora() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def fecha(dicha) -> str:
    """Una fecha limite, con su hora: BCF la pide entera."""
    texto = str(dicha or "").strip()
    if not texto:
        return ""
    try:
        cuando = dt.datetime.fromisoformat(texto)
    except ValueError:
        raise Fallo("La fecha límite se escribe como 2026-12-24.", "BCF_FECHA", 400) from None
    if len(texto) == 10:
        cuando = cuando.replace(hour=23, minute=59, second=59)
    return (cuando if cuando.tzinfo else cuando.astimezone()).isoformat(timespec="seconds")


def _cuando(dicha) -> str:
    """Una fecha que viene de otro programa: la suya si se entiende, y si no, nada."""
    try:
        return dt.datetime.fromisoformat(str(dicha or "")).isoformat(timespec="seconds")
    except ValueError:
        return ""


def _guid(dicho) -> str:
    """El suyo, si lo es; y si no, uno nuevo."""
    try:
        return str(uuid.UUID(str(dicho or "")))
    except ValueError:
        return str(uuid.uuid4())


def _pon(padre: ET.Element, nombre: str, texto=None, **atributos) -> ET.Element:
    e = ET.SubElement(padre, nombre, {k: str(v) for k, v in atributos.items() if v not in (None, "")})
    if texto is not None:
        e.text = _limpio(texto)
    return e


def _dato(raiz: ET.Element) -> bytes:
    ET.indent(raiz, " ")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(raiz, encoding="utf-8")


def _numero(v: float) -> str:
    return format(float(v), ".9g") if float(v) else "0"


def _punto(padre: ET.Element, nombre: str, tres) -> None:
    e = _pon(padre, nombre)
    for eje, v in zip("XYZ", tres):
        _pon(e, eje, _numero(v))


def _bcfv(guid: str, objetos: list[str], camara: dict | None, colores: dict[str, list[str]] | None, visibles=None) -> bytes:
    """`visibles`: lo unico que se ve al abrirla. Sin el, todo el modelo, con los suyos elegidos."""
    raiz = ET.Element("VisualizationInfo", {"Guid": guid})
    partes = _pon(raiz, "Components")
    if objetos:
        elegidos = _pon(partes, "Selection")
        for g in objetos:
            _pon(elegidos, "Component", IfcGuid=g)
    se_ve = _pon(partes, "Visibility", DefaultVisibility="false" if visibles else "true")
    if visibles:
        menos = _pon(se_ve, "Exceptions")
        for g in dict.fromkeys([*objetos, *visibles]):
            _pon(menos, "Component", IfcGuid=g)
    if colores:
        pinta = _pon(partes, "Coloring")
        for color, suyos in colores.items():
            tinte = _pon(pinta, "Color", Color=color.lstrip("#").upper())
            for g in suyos:
                _pon(tinte, "Component", IfcGuid=g)
    if camara:
        c = _pon(raiz, "OrthogonalCamera" if "escala" in camara else "PerspectiveCamera")
        _punto(c, "CameraViewPoint", camara["ojo"])
        _punto(c, "CameraDirection", camara["hacia"])
        _punto(c, "CameraUpVector", camara["arriba"])
        if "escala" in camara:
            _pon(c, "ViewToWorldScale", _numero(camara["escala"]))
        else:
            _pon(c, "FieldOfView", _numero(min(60.0, max(45.0, camara.get("abre", 60.0)))))
    return _dato(raiz)


def escribe(incidencias: list[dict], autor: str, proyecto: str = "") -> bytes:
    """Un BCF 2.1 nuevo. Cada incidencia: titulo, descripcion, clase, estado, prioridad, asignada, vence, etiquetas,
    comentario, objetos (GlobalId), visibles (los de alrededor que se dejan a la vista), camara, colores, foto (PNG) y modelos ({nombre, proyecto, fecha}). Si viene de otro
    sitio, tambien lo que ya tenia: guid, numero, creada, la_creo, etapa, vista (su guid) y comentarios ({guid, fecha,
    quien, dice, vista}). Con el mismo guid, el programa que lo importe sabe que es la misma."""
    autor, ahora, saco = _limpio(autor) or "LIV", _ahora(), io.BytesIO()
    with zipfile.ZipFile(saco, "w", zipfile.ZIP_DEFLATED) as sale:
        version = ET.Element("Version", {"VersionId": "2.1"})
        _pon(version, "DetailedVersion", "2.1")
        sale.writestr("bcf.version", _dato(version))
        if _limpio(proyecto):
            raiz = ET.Element("ProjectExtension")
            _pon(_pon(raiz, "Project", ProjectId=str(uuid.uuid4())), "Name", proyecto)
            _pon(raiz, "ExtensionSchema", "")
            sale.writestr("project.bcfp", _dato(raiz))
        for n, i in enumerate(incidencias, 1):
            guid, vista = _guid(i.get("guid")), _guid(i.get("vista"))
            objetos = [g for g in dict.fromkeys(i.get("objetos") or []) if IFC.fullmatch(str(g))]
            foto, con_vista = i.get("foto") or b"", bool(objetos or i.get("camara"))
            suya = "snapshot.jpg" if foto.startswith(b"\xff\xd8\xff") else "snapshot.png"
            sale.writestr(f"{guid}/", b"")        # la guia oficial pide que cada carpeta tenga su entrada
            raiz = ET.Element("Markup")
            modelos = [m for m in i.get("modelos") or [] if m.get("nombre")]
            if modelos:
                cabeza = _pon(raiz, "Header")
                for m in modelos:
                    suyo = str(m.get("proyecto") or "")
                    archivo = _pon(cabeza, "File", IfcProject=suyo if IFC.fullmatch(suyo) else "", isExternal="true")
                    _pon(archivo, "Filename", m["nombre"])
                    if m.get("fecha"):
                        _pon(archivo, "Date", m["fecha"])
            tema = _pon(raiz, "Topic", Guid=guid, TopicType=_limpio(i.get("clase")) or "Issue", TopicStatus=_limpio(i.get("estado")) or "Open")
            _pon(tema, "Title", _limpio(i.get("titulo")) or f"Incidencia {n}")
            if _limpio(i.get("prioridad")):
                _pon(tema, "Priority", i["prioridad"])
            _pon(tema, "Index", i["numero"] if re.fullmatch(r"\d{1,9}", str(i.get("numero") or "")) else str(n))
            for etiqueta in i.get("etiquetas") or []:
                if _limpio(etiqueta):
                    _pon(tema, "Labels", etiqueta)
            _pon(tema, "CreationDate", _cuando(i.get("creada")) or ahora)
            _pon(tema, "CreationAuthor", _limpio(i.get("la_creo")) or autor)
            for campo, valor in (("DueDate", fecha(i.get("vence"))), ("AssignedTo", _limpio(i.get("asignada"))), ("Stage", _limpio(i.get("etapa"))),
                                 ("Description", _limpio(i.get("descripcion")))):
                if valor:
                    _pon(tema, campo, valor)
            for dicho in i.get("comentarios") or []:
                c = _pon(raiz, "Comment", Guid=_guid(dicho.get("guid")))
                _pon(c, "Date", _cuando(dicho.get("fecha")) or ahora)
                _pon(c, "Author", _limpio(dicho.get("quien")) or "?")
                _pon(c, "Comment", dicho.get("dice") or "")
                if (con_vista or foto) and str(dicho.get("vista") or "").lower() == vista.lower():
                    _pon(c, "Viewpoint", Guid=vista)
            if _limpio(i.get("comentario")):
                c = _pon(raiz, "Comment", Guid=str(uuid.uuid4()))
                _pon(c, "Date", ahora)
                _pon(c, "Author", autor)
                _pon(c, "Comment", i["comentario"])
                if con_vista or foto:
                    _pon(c, "Viewpoint", Guid=vista)
            if con_vista or foto:
                v = _pon(raiz, "Viewpoints", Guid=vista)
                if con_vista:
                    _pon(v, "Viewpoint", "viewpoint.bcfv")
                    sale.writestr(f"{guid}/viewpoint.bcfv", _bcfv(vista, objetos, i.get("camara"), i.get("colores"), i.get("visibles")))
                if foto:
                    _pon(v, "Snapshot", suya)
                    sale.writestr(f"{guid}/{suya}", foto, zipfile.ZIP_STORED)
            sale.writestr(f"{guid}/markup.bcf", _dato(raiz))
    return saco.getvalue()


# El orden de los campos de una incidencia es obligado: uno nuevo va justo detras de los que lo preceden.
ORDEN = ("ReferenceLink", "ReferenceLinks", "Title", "Priority", "Index", "Labels", "CreationDate", "CreationAuthor", "ModifiedDate",
         "ModifiedAuthor", "DueDate", "AssignedTo", "Stage", "Description", "BimSnippet", "DocumentReference", "DocumentReferences",
         "RelatedTopic", "RelatedTopics", "Comments", "Viewpoints")


def _cambia(tema: ET.Element, nombre: str, valor: str) -> ET.Element:
    """Un campo de la incidencia, cambiado o puesto en su sitio."""
    e = _hijo(tema, nombre)
    if e is None:
        antes = set(ORDEN[:ORDEN.index(nombre)])
        donde = max((n for n, h in enumerate(tema, 1) if _seco(h) in antes), default=0)
        e = ET.Element(nombre)
        tema.insert(donde, e)
    if valor:
        e.text = _limpio(valor)
    return e


def _la_de(fichas: list[dict], dicho) -> dict:
    """La incidencia que se dice, por su guid o por el `n` con que se ensena. Nunca por otra cuenta."""
    texto = "" if dicho is None else str(dicho).strip()
    suya = next((f for f in fichas if texto and f["guid"].lower() == texto.lower()), None) or \
        next((f for f in fichas if texto and texto.lstrip("#") == str(f["n"])), None)
    if suya is None:                              # el numero de su programa, si solo lo lleva una
        suyas = [f for f in fichas if texto and texto.lstrip("#") == f["numero"]]
        suya = suyas[0] if len(suyas) == 1 else None
    if suya is None:
        raise Fallo(f"No veo la incidencia «{texto[:60]}» en ese BCF. Mira su número con `leer_bcf`.", "BCF_INCIDENCIA", 404)
    otra = next((f for f in fichas if f is not suya and f["numero"] == texto.lstrip("#") and suya["guid"].lower() != texto.lower()), None)
    if otra is not None:                          # numeros a medias o repetidos: ese numero podria querer decir otra
        raise Fallo(f"Ese número puede ser «{suya['titulo'][:60]}» (guid {suya['guid']}) o «{otra['titulo'][:60]}» (guid {otra['guid']}). "
                    "Di su guid.", "BCF_INCIDENCIA", 409)
    return suya


def _vale(admite: dict, fichas: list[dict], campo: str, dicho) -> str:
    """El valor, escrito como lo escribe el proyecto. Si trae su lista y no esta en ella, no se inventa."""
    valor = _limpio(dicho)
    if not valor:
        return ""
    suyos = admite.get(campo) or []
    igual = next((v for v in suyos + [f[campo] for f in fichas] if v.casefold() == valor.casefold()), None)
    if igual is None and suyos:
        raise Fallo(f"Ese proyecto no tiene «{valor[:60]}» en {campo}. Admite: {', '.join(suyos[:20])}.", "BCF_LISTA", 400)
    return igual or valor


def responde(crudo: bytes, cambios: list[dict], autor: str) -> tuple[bytes, list[str]]:
    """Una copia del BCF con lo nuevo de cada incidencia: comentario, estado, asignada, prioridad o vence. Lo que
    no se toca sale tal como entro. Devuelve la copia y que se ha hecho."""
    autor, ahora, hecho, nuevos = _limpio(autor) or "LIV", _ahora(), [], {}
    leido = lee(crudo)
    if not leido["version"].startswith(("2.1", "3")):
        raise Fallo(f"Ese BCF es de la versión {leido['version']} y no sé contestar en ella. Expórtalo como 2.1.", "BCF_VERSION", 415)
    with _abre(crudo) as saco:
        for cambio in cambios:
            ficha = _la_de(leido["incidencias"], cambio.get("incidencia"))
            nombre = ficha["carpeta"] + "markup.bcf"
            raiz = nuevos[nombre] if nombre in nuevos else _xml(_pieza(saco, nombre, XML))
            tema, dicho = _hijo(raiz, "Topic"), []
            estado, asignada, prioridad = (_vale(leido["admite"], leido["incidencias"], c, cambio.get(c)) for c in ("estado", "asignada", "prioridad"))
            if estado:
                tema.set("TopicStatus", estado)
                dicho.append(f"estado: {ficha['estado'] or '—'} → {estado}")
            for campo, suyo, valor in (("asignada", "AssignedTo", asignada), ("prioridad", "Priority", prioridad), ("vence", "DueDate", fecha(cambio.get("vence")))):
                if valor:
                    _cambia(tema, suyo, valor)
                    dicho.append(f"{campo}: {ficha[campo] or '—'} → {valor}")
            if _limpio(cambio.get("comentario")):
                c = ET.Element("Comment", {"Guid": str(uuid.uuid4())})
                _pon(c, "Date", ahora)
                _pon(c, "Author", autor)
                _pon(c, "Comment", cambio["comentario"])
                if leido["version"].startswith("3"):
                    _cambia(tema, "Comments", "").append(c)
                else:                             # en 2.1 van detras de la incidencia y delante de las vistas
                    donde = max(n for n, h in enumerate(raiz, 1) if _seco(h) in ("Header", "Topic", "Comment"))
                    raiz.insert(donde, c)
                dicho.append("comentario nuevo")
            if not dicho:
                raise Fallo(f"No has dicho qué cambiar en «{ficha['titulo'][:80]}».", "BCF_NADA", 400)
            _cambia(tema, "ModifiedDate", ahora)
            _cambia(tema, "ModifiedAuthor", autor)
            nuevos[nombre] = raiz
            hecho.append(f"«{ficha['titulo'][:100]}»: " + "; ".join(dicho))
        salida = io.BytesIO()
        with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as sale:
            for info in saco.infolist():
                if info.is_dir():
                    sale.writestr(zipfile.ZipInfo(info.filename, info.date_time), b"")
                    continue
                dato = _dato(nuevos[info.filename]) if info.filename in nuevos else _pieza(saco, info.filename, TODO)
                sale.writestr(zipfile.ZipInfo(info.filename, info.date_time), dato,
                              zipfile.ZIP_STORED if info.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED)
    return salida.getvalue(), hecho


def de_archivo(ruta: Path) -> bytes:
    try:
        if ruta.stat().st_size > TODO:
            raise Fallo("Ese BCF es demasiado grande.", "BCF_GRANDE", 413)
        return ruta.read_bytes()
    except OSError as exc:
        raise Fallo(f"No he podido abrir «{ruta.name}» ({type(exc).__name__}).", "BCF_ABRE", 500) from exc
