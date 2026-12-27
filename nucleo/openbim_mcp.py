"""El servidor MCP de OpenBIM: modelos IFC, choques, reglas IDS e incidencias BCF, sin abrir ningun programa.

Lo usan todos los que hablan estos formatos: BIMcollab y Zoom, Revit, CYPE, Edificius o Dalux, por los archivos
que exportan. Nunca cambia un modelo. Lo que escribe (reglas, incidencias, listas) va a Documentos\\LIV\\OpenBIM,
con otro nombre si ya hay uno, y LIV pide permiso antes.

    estado · ver_modelo · buscar_elementos · ver_elemento · cubicar · comparar_modelos
    buscar_choques · seguir_choques · ver_choques · ver
    revisar_reglas · leer_bcf · cruzar_bcf · imagen_bcf · revisar_red · datos_red
    preparar_reglas · preparar_bcf · responder_bcf · guardar_lista · crear_red     (estas escriben)

Tambien vale para otros asistentes: es un servidor MCP normal, por stdio.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import VERSION, archivos, bcf, choques, dibujo3d, documentos, lugar, medida, openbim, pc, redacta, redes
from .errores import Fallo

ESPERA = 85                       # segundos que se espera un trabajo largo antes de decir «sigue»
BCFS = (".bcf", ".bcfzip")
FOTO = 3_500_000                  # bytes de una captura para Claude
INCIDENCIAS = 60                  # por archivo: cada una lleva su imagen
ALREDEDOR = 70                    # elementos vecinos que se dibujan
MUCHOS = 3000                     # a partir de aqui no se prepara el modelo entero solo para una imagen
VISTOS = 300                      # elementos de alrededor que se dejan a la vista en una incidencia
_TRABAJO: list = [None]
_CERROJO = threading.RLock()

NOMBRES = {"IfcDuctSegment": "Ducto", "IfcDuctFitting": "Pieza de ducto", "IfcPipeSegment": "Tubería", "IfcPipeFitting": "Pieza de tubería",
           "IfcFlowSegment": "Tramo", "IfcFlowFitting": "Pieza", "IfcAirTerminal": "Difusor", "IfcFlowTerminal": "Terminal", "IfcDamper": "Compuerta",
           "IfcAirTerminalBox": "Caja VAV", "IfcFan": "Ventilador", "IfcUnitaryEquipment": "Equipo", "IfcDuctSilencer": "Silenciador",
           "IfcPump": "Bomba", "IfcValve": "Válvula", "IfcCableCarrierSegment": "Bandeja", "IfcCableCarrierFitting": "Pieza de bandeja",
           "IfcBeam": "Viga", "IfcColumn": "Columna", "IfcWall": "Muro", "IfcWallStandardCase": "Muro", "IfcSlab": "Losa", "IfcRoof": "Cubierta",
           "IfcCovering": "Revestimiento", "IfcDoor": "Puerta", "IfcWindow": "Ventana", "IfcStair": "Escalera", "IfcStairFlight": "Escalera",
           "IfcMember": "Perfil", "IfcPlate": "Placa", "IfcFooting": "Fundación", "IfcPile": "Pilote", "IfcRailing": "Baranda",
           "IfcBuildingElementProxy": "Elemento"}


def _nombre(corta: dict) -> str:
    suyo = corta.get("nombre") or corta.get("tipo") or corta["guid"]
    return f"{NOMBRES.get(corta['clase'], corta['clase'])} «{suyo[:60]}»"


def _guarda(nombre: str, extension: str, dato: bytes) -> str:
    return archivos.nuevo("OpenBIM", nombre, extension, dato)


def _hasta_donde_cabe(filas: list, base: dict, desde: int = 1, cuantas: int = 40) -> dict:
    """Las filas que caben en una respuesta, y por donde seguir."""
    desde = max(1, int(desde or 1))
    sale = filas[desde - 1:]
    sale = sale[:medida.caben(sale, base, max(1, int(cuantas or 40)))]
    quedan = len(filas) - (desde - 1) - len(sale)
    return {**base, **({"quedan": quedan, "sigue_en": f"desde: {desde + len(sale)}"} if quedan > 0 else {}), "lista": sale}


# ───── Redes de ductos y tuberías ─────────────────────────────────────────

def datos_red(archivo, cuales=None, campos=None, desde: int = 1, cuantos: int = 40) -> dict:
    filas, base = redes.datos(openbim.abre(archivo), cuales, campos)
    return _hasta_donde_cabe(filas, base, desde, cuantos)


def crear_red(nombre: str, tramos, equipos=None, sistema="", uso="", plantas=None, referencia="", proyecto="", esquema="IFC4", radio_ancho=1.0,
              carpeta: str = "OpenBIM") -> dict:
    """La red, dibujada, guardada y vuelta a leer: lo que se cuenta es lo que hay en el archivo."""
    dato, dicho = redes.crea(tramos, equipos, sistema=sistema, uso=uso, plantas=plantas, referencia=openbim.abre(referencia) if referencia else None,
                             proyecto=proyecto, esquema=str(esquema or "IFC4").upper(), radio_ancho=radio_ancho, version=VERSION)
    donde = archivos.nuevo(carpeta, nombre, ".ifc", dato)
    leida = redes.revisa(openbim.abre(donde))
    return {"guardado_en": donde, **dicho, "revisada": {k: leida[k] for k in ("continua", "uniones", "redes_separadas", "bocas_que_no_coinciden") if k in leida}}


# ───── Modelos ──────────────────────────────────────────────────

def estado() -> dict:
    """Si el motor esta y mide bien: corta dos cajas de medida conocida."""
    ifcopenshell = openbim._biblioteca()
    from importlib.metadata import version

    from ifctester import ids
    ids.Ids(title="prueba")                       # si falta algo suyo, se sabe aqui
    return {"listo": True, "ifcopenshell": ifcopenshell.version, "ifctester": version("ifctester"), "esquemas": ["IFC2X3", "IFC4", "IFC4X3"],
            "bcf": {"lee": ["2.0", "2.1", "3.0"], "escribe": "2.1"}, "prueba": _prueba(ifcopenshell)}


def _prueba(ifcopenshell) -> str:
    m = ifcopenshell.file(schema="IFC4")
    punto, dire = (lambda *c: m.create_entity("IfcCartesianPoint", tuple(map(float, c)))), (lambda *c: m.create_entity("IfcDirection", tuple(map(float, c))))
    ejes = m.create_entity("IfcAxis2Placement3D", punto(0, 0, 0), dire(0, 0, 1), dire(1, 0, 0))
    contexto = m.create_entity("IfcGeometricRepresentationContext", None, "Model", 3, 1e-5, ejes, None)
    m.create_entity("IfcProject", ifcopenshell.guid.new(), None, "prueba", None, None, None, None, [contexto], m.create_entity(
        "IfcUnitAssignment", [m.create_entity("IfcSIUnit", None, "LENGTHUNIT", None, "METRE")]))
    piezas = []
    for x in (0.0, 0.9):
        perfil = m.create_entity("IfcRectangleProfileDef", "AREA", None, m.create_entity("IfcAxis2Placement2D", punto(0, 0), None), 1.0, 1.0)
        cuerpo = m.create_entity("IfcExtrudedAreaSolid", perfil, m.create_entity("IfcAxis2Placement3D", punto(x, 0, 0), None, None), dire(0, 0, 1), 1.0)
        dibujo = m.create_entity("IfcShapeRepresentation", contexto, "Body", "SweptSolid", [cuerpo])
        piezas.append(m.create_entity("IfcBeam", ifcopenshell.guid.new(), None, "caja", None, None, m.create_entity("IfcLocalPlacement", None, ejes),
                                      m.create_entity("IfcProductDefinitionShape", None, None, [dibujo]), None, None))
    modelo = openbim.Modelo(Path("prueba.ifc"), m, None)
    cero = (0.0, 0.0, 0.0)
    choques.mallas(modelo, modelo.filas, cero)
    dicho = choques.Medidor(modelo, modelo, cero).mide(piezas[0].GlobalId, piezas[1].GlobalId)
    if not dicho or dicho["mm"] is None or abs(dicho["mm"] - 100) > 0.5 or abs(dicho["dm3"] - 100) > 0.5:
        raise Fallo("El motor de geometría no mide bien en este PC: dos cajas que se meten 100 mm no le salen.", "OPENBIM_MIDE", 500)
    return "dos cajas que se meten 100 mm: medidas bien"


def buscar_elementos(archivo, cuales=None, campos=None, tope: int = 30, salta: int = 0) -> dict:
    return openbim.lista(openbim.abre(archivo), cuales, campos, max(1, min(int(tope or 30), 80)), max(0, int(salta or 0)))


def comparar(antes, ahora, cuales=None, tope: int = 25) -> dict:
    a, b = openbim.abre(antes), openbim.abre(ahora)

    def medidas(modelo, guids):
        cero = choques.origen(a)                  # el mismo para los dos: lo que se busca es si algo se ha movido
        return {g: (p.min(0).tolist(), p.max(0).tolist())
                for g, (p, _) in choques.mallas(modelo, [modelo.fila(g) for g in guids], cero).items()}
    dicho = openbim.compara(a, b, cuales, medidas)
    for lista in ("lista_cambiados", "lista_nuevos", "lista_quitados"):
        if len(dicho[lista]) > tope:
            dicho[lista] = dicho[lista][:tope] + [f"y {len(dicho[lista]) - tope} más"]
    return dicho


# ───── Choques ──────────────────────────────────────────────────

def buscar_choques(archivo_a, archivo_b, cuales_a=None, cuales_b=None, minimo_mm: float = 5, holgura_mm: float = 0) -> dict:
    minimo, holgura = float(minimo_mm), float(holgura_mm or 0)
    if not 0 <= minimo <= 1000 or not 0 <= holgura <= 2000:
        raise Fallo("El mínimo va de 0 a 1000 mm y la holgura de 0 a 2000 mm.", "OPENBIM_MEDIDA", 400)
    a, b = openbim.archivo(archivo_a), openbim.archivo(archivo_b or archivo_a)
    for cuales in (cuales_a, cuales_b):           # un filtro mal dicho se sabe ahora, no dentro de un minuto
        if (cuales or {}).get("clase"):
            openbim.clases(cuales["clase"])
    if a == b and (cuales_a or {}) == (cuales_b or {}) and not cuales_a:
        raise Fallo("Con un solo modelo hay que decir qué contra qué: por ejemplo, ductos contra vigas.", "OPENBIM_CHOQUES", 400)
    with _CERROJO:
        if _TRABAJO[0] is not None and not _TRABAJO[0].acabado.is_set():
            raise Fallo(f"Ya hay una búsqueda en marcha ({_TRABAJO[0].como_va()}). Espérala con `seguir_choques` o párala.", "OPENBIM_OCUPADO", 409)
        _TRABAJO[0] = choques.Trabajo({"a": {"archivo": str(a), "cuales": cuales_a or {}}, "b": {"archivo": str(b), "cuales": cuales_b or {}},
                                       "minimo_mm": minimo, "holgura_mm": holgura})
    return seguir_choques()


def seguir_choques(parar: bool = False) -> dict:
    trabajo = _TRABAJO[0]
    if trabajo is None:
        raise Fallo("No hay ninguna búsqueda de choques en marcha. Si la había, se ha cortado al cerrarse el motor: pídela otra vez.",
                    "OPENBIM_NADA", 404)
    if parar:
        trabajo.para()
        trabajo.acabado.wait(10)
        _TRABAJO[0] = None
        return {"parada": True}
    if not trabajo.acabado.wait(ESPERA):
        return {"en_marcha": trabajo.como_va(), "que_hacer": "No ha acabado. Vuelve a llamar a `seguir_choques` para esperar un poco más."}
    _TRABAJO[0] = None
    if trabajo.fallo:
        raise trabajo.fallo
    hecho = choques.cuenta(trabajo, openbim.abre(trabajo.pedido["a"]["archivo"]), openbim.abre(trabajo.pedido["b"]["archivo"]))
    choques.guarda(hecho)
    return choques.resumen(hecho, 8)


def _filtra(hecho: dict, planta="", clase="", cerca: bool = False) -> list[dict]:
    todos = hecho["cerca"] if cerca else hecho["choques"]
    if planta:
        todos = [c for c in todos if openbim._tiene(planta, c["planta"] or "sin planta")]
    if clase:
        suyas = openbim.clases(clase)
        todos = [c for c in todos if c["a"]["clase"] in suyas or c["b"]["clase"] in suyas]
    return todos


def ver_choques(busqueda, planta: str = "", clase: str = "", cerca: bool = False, desde: int = 1, cuantos: int = 30) -> dict:
    hecho = choques.recuerda(busqueda)
    todos = _filtra(hecho, planta, clase, cerca)
    dicho = _hasta_donde_cabe(todos, {"busqueda": hecho["numero"], "hay": len(todos), "desde": max(1, int(desde or 1))}, desde, min(int(cuantos or 30), 40))
    return {**{k: v for k, v in dicho.items() if k != "lista"}, "quedan": dicho.get("quedan", 0), "choques": dicho["lista"]}


def _igual(hecho: dict, parte: str):
    """El modelo con el que se hizo la busqueda, si sigue siendo el mismo."""
    modelo = openbim.abre(hecho[parte]["archivo"])
    if list(modelo.sello) != list(hecho[parte]["sello"]):
        raise Fallo(f"«{modelo.nombre}» ha cambiado desde esa búsqueda. Vuelve a buscar los choques.", "OPENBIM_VIEJO", 409)
    return modelo


def _escena(hecho: dict, suyos: list[dict]):
    """Los elementos de unos choques, los de alrededor y la zona que importa. En metros desde el origen de la busqueda."""
    a, b, cero = _igual(hecho, "a"), _igual(hecho, "b"), tuple(hecho["cero"])
    np = dibujo3d._np()
    piezas = []
    for modelo, lado, color in ((a, "a", dibujo3d.ROJO), (b, "b", dibujo3d.AZUL)):
        filas = [modelo.fila(g) for g in dict.fromkeys(c[lado]["guid"] for c in suyos)]
        piezas += [(m, color) for m in choques.mallas(modelo, filas, cero).values()]
    if not piezas:
        raise Fallo("Esos elementos no tienen geometría que dibujar.", "OPENBIM_NADA", 404)
    centros = np.array([c["punto_m"] for c in suyos]) - np.array(cero)
    medias = np.array([c.get("zona_mm") or [0, 0, 0] for c in suyos]) / 2000
    foco = ((centros - medias).min(0).tolist(), (centros + medias).max(0).tolist())
    medio, radio = (np.array(foco[0]) + np.array(foco[1])) / 2, max(3.0, float(np.linalg.norm(np.array(foco[1]) - np.array(foco[0]))) * 1.5)
    contexto = {}
    for modelo, lado in ((a, "a"), (b, "b")):
        fuera, cajas = {c[lado]["guid"] for c in suyos}, hecho["cajas"].get(lado) or {}
        if not cajas:
            continue
        guids, bordes = list(cajas), np.array(list(cajas.values()))
        lejos = np.linalg.norm(np.maximum(0, np.maximum(bordes[:, :3] - medio, medio - bordes[:, 3:])), axis=1)
        cerca = [guids[i] for i in np.argsort(lejos)[:ALREDEDOR] if lejos[i] < radio and guids[i] not in fuera and modelo.tiene(guids[i])]
        contexto |= choques.mallas(modelo, [modelo.fila(g) for g in cerca], cero)
    return piezas, contexto, foco, cero


def _foto(piezas, contexto: dict, foco, cero) -> tuple[bytes, dict, list[str]]:
    """La imagen, su camara y lo de alrededor que en ella se ve. Lo que la imagen quita de delante (una losa) tambien hay
    que quitarlo de la vista de la incidencia: si no, quien la abra en su programa solo ve la losa."""
    grises = [(m, None) for m in contexto.values()]
    camara = dibujo3d.encuadre(piezas, grises, foco)
    crudo = dibujo3d.pinta(piezas, grises, camara, foco)
    detras = dibujo3d.detras(contexto, camara, dibujo3d._corte(piezas, camara, foco), foco or piezas)
    return crudo, {**camara, "ojo": [o + c for o, c in zip(camara["ojo"], cero)]}, detras[:VISTOS]


def _de_modelo(archivo, cuales) -> tuple[bytes, dict, list[str], list[dict]]:
    """Unos elementos de un modelo, con lo demas en gris."""
    modelo = openbim.abre(archivo)
    filas = openbim.elige(modelo, cuales)
    if not filas:
        raise Fallo("En ese modelo no hay elementos que cumplan lo que pides.", "OPENBIM_NADA", 404)
    if len(filas) > MUCHOS:
        raise Fallo(f"Son {len(filas)} elementos: demasiados para una imagen. Acótalo por planta, por sistema o por clase.", "OPENBIM_MUCHO", 413)
    cero, suyos = choques.origen(modelo), {f["guid"] for f in filas}
    mallas = choques.mallas(modelo, choques.con_partes(modelo, filas), cero)
    piezas = [(m, dibujo3d.AZUL) for m in mallas.values()]
    if not piezas:
        raise Fallo("Esos elementos no tienen geometría que dibujar.", "OPENBIM_NADA", 404)
    plantas = {f["planta"] for f in filas}
    resto = [f for f in modelo.filas if f["guid"] not in suyos and f["clase"] != "IfcSpace"]
    if len(resto) > MUCHOS:
        resto = [f for f in resto if f["planta"] in plantas]
    contexto = choques.mallas(modelo, resto, cero) if len(resto) <= MUCHOS else {}
    foto, camara, detras = _foto(piezas, contexto, None, cero)
    return foto, camara, [*mallas, *detras], filas


def ver(archivo=None, cuales=None, busqueda=None, choque=None) -> bytes:
    if busqueda not in (None, "", 0):
        hecho = choques.recuerda(busqueda)
        return _foto(*_escena(hecho, [choques.el_choque(hecho, choque or 1)]))[0]
    return _de_modelo(archivo, cuales)[0]


# ───── Reglas ──────────────────────────────────────────────────

def _las_reglas(ids: str, lista):
    if ids and lista:
        raise Fallo("Di un archivo .ids o las reglas, no las dos cosas.", "OPENBIM_REGLA", 400)
    if ids:
        ruta = openbim.archivo(ids, (".ids", ".xml"), "un archivo de reglas IDS")
        return openbim._reglas_de(ruta), ruta.name
    return openbim.reglas("Reglas dichas a LIV", lista), "las que has dicho"


def revisar_reglas(archivo, ids: str = "", reglas=None, tope: int = 40) -> dict:
    todas, de_donde = _las_reglas(ids, reglas)
    dicho = openbim.revisa(openbim.abre(archivo), todas, de_donde)
    for r in dicho["reglas"]:
        if len(r.get("elementos") or []) > tope:
            r["elementos"] = r["elementos"][:tope] + [f"y {r.get('fallan', r['aplica_a']) - tope} más"]
    return dicho


def preparar_reglas(nombre: str, reglas) -> dict:
    todas = openbim.reglas(nombre, reglas)
    return {"guardado_en": _guarda(nombre, ".ids", todas.to_string().encode("utf-8")), "reglas": len(todas.specifications)}


# ───── Incidencias BCF ─────────────────────────────────────────────

def _bcf(archivo) -> tuple[bytes, dict]:
    crudo = bcf.de_archivo(openbim.archivo(archivo, BCFS, "un BCF"))
    return crudo, bcf.lee(crudo)


def leer_bcf(archivo, incidencia="", estado: str = "", desde: int = 1) -> dict:
    _, dicho = _bcf(archivo)
    if incidencia not in (None, ""):
        ficha = dict(bcf._la_de(dicho["incidencias"], incidencia))
        fotos = len(ficha.pop("fotos"))
        for sobra in ("carpeta", "vistas"):
            ficha.pop(sobra, None)
        objetos, dichos = ficha["objetos"], ficha["comentarios"]
        ficha.update(objetos=objetos[:100], mas_objetos=max(0, len(objetos) - 100) or "", comentarios_anteriores=max(0, len(dichos) - 40) or "",
                     comentarios=[{**c, "dice": medida.corta(c["dice"], 1200)} for c in dichos[-40:]], descripcion=medida.corta(ficha["descripcion"], 3000),
                     admite=dicho["admite"], vistas_rotas=ficha["vistas_rotas"] or "", objetos_sin_guid=ficha["objetos_sin_guid"] or "")
        while len(ficha["comentarios"]) > 1 and medida.largo(ficha) > medida.CABE:
            ficha["comentarios"] = ficha["comentarios"][1:]
            ficha["comentarios_anteriores"] = len(dichos) - len(ficha["comentarios"])
        return {k: v for k, v in {**ficha, "capturas": fotos}.items() if v not in ("", [], None)}
    todas = [f for f in dicho["incidencias"] if not estado or openbim._tiene(estado, f["estado"])]
    cuentas = {n: dict(choques.Counter(f[c] or "(sin dato)" for f in dicho["incidencias"]).most_common(15))
               for n, c in (("por_estado", "estado"), ("por_clase", "clase"), ("por_asignada", "asignada"))}
    lista = [{k: v for k, v in {"n": f["n"], "guid": f["guid"], "titulo": f["titulo"][:140], "estado": f["estado"], "clase": f["clase"], "prioridad": f["prioridad"],
                                "asignada": f["asignada"], "vence": f["vence"][:10], "objetos": len(f["objetos"]), "comentarios": len(f["comentarios"]),
                                "capturas": len(f["fotos"]), "ultimo": (f["comentarios"][-1]["dice"][:160] if f["comentarios"] else "")}.items() if v not in ("", 0)}
             for f in todas]
    base = {"version": dicho["version"], "proyecto": dicho["proyecto"], "incidencias": len(dicho["incidencias"]), **_sin_leer(dicho), **cuentas,
            **({"admite": {k: v[:30] for k, v in dicho["admite"].items()}} if dicho["admite"] else {})}
    return _hasta_donde_cabe(lista, base, desde)


def _sin_leer(dicho: dict) -> dict:
    """Lo que venia y no se ha podido leer: sin esto, un choque con su incidencia rota pareceria no tenerla."""
    vistas = sum(f["vistas_rotas"] for f in dicho["incidencias"])
    return {**({"sin_leer": dicho["sin_leer"], "ojo": "Hay incidencias que vienen dañadas y no se han podido leer."} if dicho["sin_leer"] else {}),
            **({"vistas_sin_leer": vistas} if vistas else {})}


class _Cruce:
    """Lo que una busqueda de choques sabe de los objetos de una incidencia. Un objeto son tambien sus partes: una escalera
    choca por sus tramos."""

    def __init__(self, hecho: dict, modelos: list):
        self.hecho, self.modelos = hecho, modelos
        cajas = hecho.get("cajas") or {}
        self.a, self.b = set(cajas.get("a") or {}), set(cajas.get("b") or {})
        self.unidos = {frozenset(p) for p in hecho.get("van_unidos") or []}
        self.sin = {frozenset(p) for p in hecho.get("sin_medir") or []}

    def _partes(self, guid: str) -> set:
        for modelo in self.modelos:
            if modelo.tiene(guid):
                return {guid} | {f["guid"] for f in choques.con_partes(modelo, [modelo.fila(guid)])}
        return {guid}

    def mira(self, objetos: list[str]) -> tuple[dict, set]:
        """Como estan sus objetos, y los numeros de los choques que son los suyos."""
        de: dict = {}
        for g in objetos:
            for parte in self._partes(g):
                de.setdefault(parte, set()).add(g)
        uno = len(objetos) == 1

        def suyo(x, y) -> bool:                   # entre dos objetos distintos de la incidencia; con uno solo, cualquiera suyo
            gx, gy = de.get(x) or set(), de.get(y) or set()
            return bool(gx or gy) if uno else bool(gx and gy) and len(gx | gy) > 1
        nuestros = lambda filas: [c for c in filas if suyo(c["a"]["guid"], c["b"]["guid"])]      # noqa: E731
        siguen = nuestros(self.hecho["choques"])
        if siguen:
            hondo = max((c["se_meten_mm"] for c in siguen if c.get("se_meten_mm") is not None), default=None)
            return {"estado": "sigue chocando" if not uno else "su objeto choca (la incidencia no dice con qué)", "choques": [c["n"] for c in siguen][:20],
                    "se_meten_mm": hondo}, {c["n"] for c in siguen}
        rozan = [r[2] for r in self.hecho.get("rozan") or [] if suyo(r[0], r[1])]
        if rozan and not any(rozan):              # de estos solo se sabe que sus cajas casi no se cruzan
            return {"estado": f"no chocan, o se rozan menos de los {self.hecho['minimo_mm']:g} mm que cuenta esta búsqueda"}, set()
        if rozan:
            return {"estado": f"se siguen metiendo, pero menos de los {self.hecho['minimo_mm']:g} mm que cuenta esta búsqueda", "se_meten_mm": max(filter(None, rozan))}, set()
        cerca = nuestros(self.hecho["cerca"])
        if cerca:
            return {"estado": "no se tocan, pero siguen a menos de la holgura pedida", "choques": [c["n"] for c in cerca][:20],
                    "separacion_mm": min(c["separacion_mm"] for c in cerca)}, {c["n"] for c in cerca}
        return self._limpios(objetos, de, uno), set()

    def _limpios(self, objetos: list[str], de: dict, uno: bool) -> dict:
        """No sale en la busqueda: porque ya no choca, o porque no se ha mirado."""
        if self.hecho.get("a_medias"):
            return {"estado": "esta búsqueda no lo ha mirado"}
        a, b = [g for g in de if g in self.a], [g for g in de if g in self.b]
        if uno:
            return {"estado": "su objeto no choca en esta búsqueda" if a or b else "esta búsqueda no lo ha mirado"}
        mirados, unidos, sin = set(), False, False
        for x in a:
            for y in b:
                if x == y or len(de[x] | de[y]) < 2:
                    continue
                par = frozenset((x, y))
                if par in self.unidos:
                    unidos = True
                elif par in self.sin:
                    sin = True
                else:
                    mirados |= de[x] | de[y]
        if not mirados or sin:
            return {"estado": "van conectados entre sí: esta búsqueda no los mira" if unidos and not sin else "esta búsqueda no lo ha mirado"}
        if len(mirados) < len(objetos):
            return {"estado": "no choca lo que se ha mirado, pero no se han mirado todos sus objetos"}
        lados = [sum(any(p in lado for p in partes) for partes in self._por_objeto(de)) for lado in (self.a, self.b)]
        junto = self.a != self.b and (min(lados[0], len(objetos)) > 1 or lados[1] > 1)
        return {"estado": "ya no choca", **({"nota": "entre los del mismo lado de la búsqueda no se ha mirado"} if junto else {}),
                **({"y_ademas": "algunos van conectados y esos pares no se miran"} if unidos else {})}

    @staticmethod
    def _por_objeto(de: dict) -> list[set]:
        sale: dict = {}
        for parte, suyos in de.items():
            for g in suyos:
                sale.setdefault(g, set()).add(parte)
        return list(sale.values())


def _esta(modelo, guid: str) -> dict | None:
    """Que es ese GUID en el modelo. Tambien lo que no se cuenta como elemento: un hueco, una planta."""
    if modelo.tiene(guid):
        return openbim.corta(modelo.fila(guid))
    try:
        e = modelo.ifc.by_guid(guid)
    except RuntimeError:
        return None
    return {"guid": guid, "clase": e.is_a(), "nombre": getattr(e, "Name", None) or ""}


def cruzar_bcf(archivo, modelos=None, busqueda=None, estado: str = "", desde: int = 1) -> dict:
    """Las incidencias de un BCF contra los modelos de ahora y, si se da, contra una busqueda de choques."""
    _, dicho = _bcf(archivo)
    hecho = choques.recuerda(busqueda) if busqueda not in (None, "", 0) else None
    abiertos = [_igual(hecho, "a"), _igual(hecho, "b")] if hecho else []
    for ruta in [modelos] if isinstance(modelos, str) else modelos or []:
        abiertos.append(openbim.abre(ruta))
    abiertos = list({str(m.ruta): m for m in abiertos}.values())
    if not abiertos:
        raise Fallo("Di con qué modelos IFC se cruza, o con qué `busqueda` de choques.", "OPENBIM_CRUZA", 400)
    if len(abiertos) > 6:
        raise Fallo("Como mucho seis modelos a la vez.", "OPENBIM_CRUZA", 413)
    cruce = _Cruce(hecho, abiertos) if hecho else None
    filas, avisados, cerradas, sueltos, cuentas, van = [], set(), [], set(), choques.Counter(), choques.Counter()
    for f in dicho["incidencias"]:
        estan, faltan = [], []
        for g in f["objetos"]:
            suyo = next(((m, e) for m in abiertos if (e := _esta(m, g)) is not None), None)
            if suyo is None:
                faltan.append(g)
            else:
                estan.append({**{k: suyo[1][k] for k in ("guid", "clase", "nombre", "planta") if suyo[1].get(k)},
                              **({"modelo": suyo[0].nombre} if len(abiertos) > 1 else {})})
        cuentas[("sus objetos no traen GUID de IFC" if f["objetos_sin_guid"] else "su vista viene dañada" if f["vistas_rotas"] else "sin objetos señalados")
                if not f["objetos"] else "todos sus objetos están" if not faltan else "ninguno de sus objetos está" if not estan
                else "falta alguno de sus objetos"] += 1
        fila = {"n": f["n"], "guid": f["guid"], "titulo": f["titulo"][:120], "estado": f["estado"], "asignada": f["asignada"], "objetos": estan[:4],
                "mas_objetos": max(0, len(estan) - 4), "no_estan": faltan[:4], "mas_que_no_estan": max(0, len(faltan) - 4),
                "sin_guid_de_ifc": f["objetos_sin_guid"]}
        if cruce and f["objetos"]:
            fila["choque"], suyos = cruce.mira(f["objetos"])
            van[fila["choque"]["estado"]] += 1
            if len(f["objetos"]) == 1:
                sueltos |= suyos                  # solo senala una pieza: puede ser ese choque, u otra cosa
            else:
                avisados |= suyos
                if suyos and fila["choque"]["estado"] == "sigue chocando" and re.search(r"\b(closed|cerrad[ao]s?)\b", pc.plano(f["estado"])):
                    cerradas.append({"n": f["n"], "guid": f["guid"]})
        if not estado or openbim._tiene(estado, f["estado"]):
            filas.append({k: v for k, v in fila.items() if v not in ("", 0, [])})
    base = {"incidencias": len(dicho["incidencias"]), **_sin_leer(dicho), "modelos": [m.nombre for m in abiertos], "en_los_modelos": dict(cuentas)}
    if hecho:
        numeros = [c["n"] for c in hecho["choques"]]
        nuevos = [n for n in numeros if n not in avisados]
        base["choques"] = {"busqueda": hecho["numero"], "hay": len(numeros), "ya_tienen_incidencia": len(numeros) - len(nuevos),
                           "sin_incidencia": len(nuevos), "numeros_sin_incidencia": nuevos[:300],
                           "de_esos_quiza_ya_avisados": sorted(sueltos & set(nuevos))[:60], "como_van_las_incidencias": dict(van),
                           "cerradas_que_siguen_chocando": cerradas[:40]}
        base["choques"] = {k: v for k, v in base["choques"].items() if v not in ([], {})}
        if hecho["ojo"]:
            base["choques"]["ojo"] = hecho["ojo"]
    return _hasta_donde_cabe(filas, base, desde)


def imagen_bcf(archivo, incidencia, cual: int = 1) -> tuple[bytes, str]:
    crudo, dicho = _bcf(archivo)
    return _ligera(*bcf.imagen(crudo, bcf._la_de(dicho["incidencias"], incidencia), int(cual or 1)))


def _ligera(dato: bytes, clase: str) -> tuple[bytes, str]:
    """Una captura que Claude admita. Una demasiado grande tumbaria la conversacion entera."""
    suya = documentos._clase(dato)
    if len(dato) <= FOTO and suya and max(suya[1], suya[2]) <= documentos.LADO:
        return dato, clase
    lugar.CAPTURAS.mkdir(parents=True, exist_ok=True)
    ruta = lugar.CAPTURAS / f"bcf-{uuid.uuid4().hex}.{clase}"
    try:
        ruta.write_bytes(dato)
        return pc.encoge(ruta), "jpeg"
    except OSError as exc:
        raise Fallo(f"No he podido preparar esa captura ({type(exc).__name__}).", "BCF_FOTO", 500) from exc
    finally:
        ruta.unlink(missing_ok=True)


def _modelo_de(modelo) -> dict:
    proyecto = modelo.ifc.by_type("IfcProject")[0]
    return {"nombre": modelo.nombre, "proyecto": proyecto.GlobalId}


def _de_choques(hecho: dict, cuales, planta: str, agrupar: str, comunes: dict) -> list[dict]:
    """Los choques de una busqueda, hechos incidencias: con sus dos objetos, su vista y su imagen."""
    if cuales in (None, "", [], "todos"):
        suyos = _filtra(hecho, planta)
    else:
        lista = cuales if isinstance(cuales, (list, tuple)) else re.split(r"[,;\s]+", str(cuales))
        suyos = [choques.el_choque(hecho, n) for n in lista if str(n).strip()]
    grupos: dict = {}
    for c in suyos:
        grupos.setdefault(c[agrupar]["guid"] if agrupar else c["n"], []).append(c)
    if not grupos:
        raise Fallo("No hay ningún choque de esos.", "OPENBIM_NADA", 404)
    if len(grupos) > INCIDENCIAS:
        raise Fallo(f"Saldrían {len(grupos)} incidencias y en cada archivo pongo {INCIDENCIAS} como mucho. Hazlo por plantas, por números, o con `agrupar`.",
                    "OPENBIM_MUCHO", 413)
    modelos, sale = [_modelo_de(_igual(hecho, p)) for p in ("a", "b")], []
    modelos = modelos[:1] if hecho["a"]["archivo"] == hecho["b"]["archivo"] else modelos
    for suyos in grupos.values():
        foto, camara, detras = _foto(*_escena(hecho, suyos))
        cerca = all("separacion_mm" in c for c in suyos)
        peor = min(suyos, key=lambda c: c["separacion_mm"]) if cerca else max(suyos, key=lambda c: c.get("se_meten_mm") or 0)
        uno, otro = _nombre(peor["a"]), _nombre(peor["b"])
        mide = (f"se meten {peor['se_meten_mm']:g} mm" if peor.get("se_meten_mm") else f"a {peor['separacion_mm']:g} mm" if "separacion_mm" in peor
                else "se cruzan")
        titulo = f"{uno} con {otro}: {mide}" if len(suyos) == 1 else \
            f"{uno if agrupar == 'a' else otro}: {_varios(suyos, peor, cerca)}"
        lineas = [f"{_nombre(c['a'])} ({c['a']['guid']}) con {_nombre(c['b'])} ({c['b']['guid']})"
                  + (f": se meten {c['se_meten_mm']:g} mm, zona común de {' × '.join(map(str, c['zona_mm']))} mm" if c.get("se_meten_mm") else
                     f": quedan a {c['separacion_mm']:g} mm" if "separacion_mm" in c else ": se cruzan (sin medir: uno no es un cuerpo cerrado)")
                  + f". En X {c['punto_m'][0]:.2f}, Y {c['punto_m'][1]:.2f}, Z {c['punto_m'][2]:.2f} m." for c in suyos]
        planta_ = peor["planta"]
        sale.append({**comunes, "titulo": (f"{planta_} · " if planta_ else "") + titulo, "clase": comunes.get("clase") or "Clash",
                     "descripcion": "\n".join(lineas + ([comunes["descripcion"]] if comunes.get("descripcion") else [])),
                     "objetos": list(dict.fromkeys(g for c in suyos for g in (c["a"]["guid"], c["b"]["guid"]))), "foto": foto, "camara": camara,
                     "visibles": detras or list(dict.fromkeys(g for c in suyos for g in (c["a"]["guid"], c["b"]["guid"]))),
                     "colores": {"C62828": list(dict.fromkeys(c["a"]["guid"] for c in suyos)), "1565C0": list(dict.fromkeys(c["b"]["guid"] for c in suyos))},
                     "modelos": modelos})
    return sale


def _varios(suyos: list[dict], peor: dict, cerca: bool) -> str:
    if cerca:
        return f"{len(suyos)} sitios a menos de la holgura, el más justo a {peor['separacion_mm']:g} mm"
    if not peor.get("se_meten_mm"):
        return f"{len(suyos)} choques sin medir"
    return f"{len(suyos)} choques, el mayor de {peor['se_meten_mm']:g} mm"


CAMPOS = ("titulo", "descripcion", "clase", "estado", "prioridad", "asignada", "vence", "etiquetas", "comentario")


def _comunes(dicho, mas=()) -> dict:
    dicho = {k: v for k, v in (dicho or {}).items() if v not in (None, "", [])}
    for campo in dicho:
        if campo not in CAMPOS + tuple(mas):
            raise Fallo(f"Una incidencia no lleva «{str(campo)[:30]}». Puede llevar: {', '.join(CAMPOS + tuple(mas))}.", "OPENBIM_INCIDENCIA", 400)
    if "etiquetas" in dicho and not isinstance(dicho["etiquetas"], list):
        dicho["etiquetas"] = [t.strip() for t in str(dicho["etiquetas"]).split(",") if t.strip()]
    bcf.fecha(dicho.get("vence"))
    return dicho


def preparar_bcf(nombre: str, busqueda=None, numeros=None, planta: str = "", agrupar: str = "", datos=None, incidencias=None, autor: str = "") -> dict:
    """Un BCF 2.1 nuevo, desde una busqueda de choques o con las incidencias que se dicen."""
    if (busqueda in (None, "", 0)) == (not incidencias):
        raise Fallo("Di de qué `busqueda` salen, o las `incidencias` una a una.", "OPENBIM_INCIDENCIA", 400)
    if incidencias:
        if len(incidencias) > INCIDENCIAS:
            raise Fallo(f"Como mucho {INCIDENCIAS} incidencias por archivo.", "OPENBIM_MUCHO", 413)
        todas, base = [], _comunes(datos)
        for i in incidencias:
            una = {**base, **_comunes(i, ("archivo", "objetos"))}
            if not una.get("titulo"):
                raise Fallo("Cada incidencia necesita su `titulo`.", "OPENBIM_INCIDENCIA", 400)
            if una.get("objetos"):
                if not una.get("archivo"):
                    raise Fallo("Para señalar objetos hace falta decir el `archivo` IFC en el que están.", "OPENBIM_INCIDENCIA", 400)
                if len(set(una["objetos"])) > bcf.OBJETOS:
                    raise Fallo(f"«{str(una['titulo'])[:60]}» señala {len(set(una['objetos']))} objetos, y en una incidencia caben {bcf.OBJETOS}. "
                                "Pártela en varias.", "OPENBIM_MUCHO", 413)
                foto, camara, visibles, filas = _de_modelo(una["archivo"], {"guids": una["objetos"]})
                una.update(foto=foto, camara=camara, visibles=visibles, objetos=[f["guid"] for f in filas], modelos=[_modelo_de(openbim.abre(una["archivo"]))])
            todas.append(una)
    else:
        agrupar = str(agrupar or "").strip().lower()
        if agrupar not in ("", "a", "b"):
            raise Fallo("`agrupar` es «a» (por cada elemento del primer modelo), «b» (del segundo) o nada.", "OPENBIM_INCIDENCIA", 400)
        todas = _de_choques(choques.recuerda(busqueda), numeros, planta, agrupar, _comunes(datos))
    crudo = bcf.escribe(todas, autor or "LIV", nombre)
    return {"guardado_en": _guarda(nombre, ".bcf", crudo), "incidencias": len(todas), "version": "2.1", "titulos": [i["titulo"][:160] for i in todas[:12]],
            "que_falta": "Nada se ha subido a ningún sitio: hay que importarlo en BIMcollab, Zoom, Revit o el programa que se use."}


def responder_bcf(archivo, cambios, autor: str = "") -> dict:
    ruta = openbim.archivo(archivo, BCFS, "un BCF")
    if not isinstance(cambios, (list, tuple)) or not cambios:
        raise Fallo("Di qué cambia en cada incidencia.", "BCF_NADA", 400)
    for c in cambios:
        sobran = set(c) - {"incidencia", "comentario", "estado", "asignada", "prioridad", "vence"} if isinstance(c, dict) else {"?"}
        if sobran:
            raise Fallo("Cada cambio lleva `incidencia` y lo que cambia: comentario, estado, asignada, prioridad o vence.", "BCF_NADA", 400)
    original = bcf.de_archivo(ruta)
    crudo, hecho = bcf.responde(original, list(cambios), autor or "LIV")
    return {"guardado_en": _guarda(f"{ruta.stem} - respuesta", ruta.suffix.lower(), crudo), "cambios": hecho, **_sin_leer(bcf.lee(original)),
            "que_falta": "El archivo original no se ha tocado. Para que llegue a los demás hay que importarlo en su programa."}


def excel(filas: list[list]) -> bytes:
    """Unas filas, en un Excel. La primera es la cabecera."""
    def celda(v) -> str:
        texto = " ".join(str("" if v is None else v).replace("|", "/").split())
        texto = "'" + texto if texto.startswith("=") else texto        # un nombre de otro no es una formula
        return '"' + texto.replace('"', '""') + '"' if '"' in texto else texto
    return redacta.excel("\n".join("\t".join(celda(v) for v in f) for f in filas))[0]


def guardar_lista(busqueda, nombre: str = "") -> dict:
    """La lista entera de choques, en un Excel."""
    hecho = choques.recuerda(busqueda)
    cabeza = ["N", "Planta", "Elemento A", "Clase A", "GUID A", "Elemento B", "Clase B", "GUID B", "Se meten (mm)", "Volumen (dm3)", "Separación (mm)",
              "X (m)", "Y (m)", "Z (m)"]
    filas = [[c["n"], c["planta"], c["a"].get("nombre"), c["a"]["clase"], c["a"]["guid"], c["b"].get("nombre"), c["b"]["clase"], c["b"]["guid"],
              c["se_meten_mm"] if c.get("se_meten_mm") is not None else "" if "separacion_mm" in c else "sin medir",
              c.get("volumen_dm3"), c.get("separacion_mm"), *c["punto_m"]] for c in hecho["choques"] + hecho["cerca"]]
    if not filas:
        raise Fallo("Esa búsqueda no encontró ningún choque: no hay nada que listar.", "OPENBIM_NADA", 404)
    crudo = excel([cabeza, *filas])
    return {"guardado_en": _guarda(nombre or f"Choques {hecho['a']['nombre']} - {hecho['b']['nombre']} {time.strftime('%Y-%m-%d')}", ".xlsx", crudo),
            "filas": len(filas)}


# ───── El servidor ──────────────────────────────────────────────────

DATOS_RED = (
    "Cada tramo de ducto o tubería de un modelo IFC con su sección, largo, caudal, velocidad y pérdida, pasados a mm, m, m³/h, m/s y Pa. Dice qué "
    "propiedad del archivo ha usado para cada dato (`campos_usados`) y cuáles otras podrían ser; si no es la buena, dila en `campos`: {caudal_m3h: "
    "«Grupo.Nombre»}, y con su unidad si el archivo no la trae: «Grupo.Nombre [m3/h]». Lo que falta, falta: no lo estimes.")
CREAR_RED = (
    "`tramos`: [{id, desde: [x, y, z], hasta: [x, y, z] (en metros, en el sentido del aire), ancho_mm y alto_mm o diametro_mm, caudal_m3h, "
    "velocidad_m_s, perdida_pa, material, planta}]. Los extremos que coinciden se unen, y ahí se ponen solos los codos, reducciones y derivaciones: un "
    "tramo con un ramal se parte en dos en ese punto. `equipos`: [{id, tipo (" + ", ".join(redes.EQUIPOS) + "), en: [x, y, z] (su centro; en difusor y "
    "rejilla, la boca), hacia: [dx, dy, dz] (por donde sale el aire), medidas_mm: [largo, ancho, alto], caudal_m3h, modelo}]. `uso`: " + ", ".join(redes.USOS) +
    ". `plantas`: [{nombre, cota_m}], o `referencia`: un IFC del que copiarlas. `radio_ancho`: el radio de los codos entre su ancho. No inventes medidas ni "
    "caudales: pídelos o calcúlalos antes con GELA.")


def servidor():
    from mcp.server.mcpserver import Image, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira = ToolAnnotations(read_only_hint=True)
    escribe = ToolAnnotations(read_only_hint=False, destructive_hint=False)
    su = MCPServer("OpenBIM", version="1.0")

    def hace(que, *args):
        try:
            return que(*args)
        except Fallo as fallo:
            raise ToolError(f"{fallo} [{fallo.code}]") from None
        except (TypeError, ValueError) as exc:
            raise ToolError(f"Algún dato no vale ({str(exc)[:160]}). [OPENBIM_DATO]") from None

    def dice(que, *args) -> str:
        return json.dumps(hace(que, *args), ensure_ascii=False)

    filtro = ("`cuales` acota: {clase, planta, sistema, nombre, propiedad, valor, guids}. clase: en llano (ductos, tuberías, difusores, "
              "climatización, vigas, columnas, muros, losas, estructura, arquitectura, recintos…) o en IFC (IfcDuctSegment).")

    @su.tool(name="estado", annotations=mira, description="Si el motor de modelos IFC está instalado y mide bien.")
    def _estado() -> str:
        return dice(estado)

    @su.tool(name="ver_modelo", annotations=mira, description=(
        "Qué hay en un modelo IFC: programa y fecha, unidades, clases y cuántos, plantas con su cota, sistemas, y lo que le falta "
        "(elementos sin planta, sin nombre, genéricos, identificadores repetidos). `archivo`: su ruta."))
    def _ver_modelo(archivo: str) -> str:
        return dice(lambda: openbim.ficha(openbim.abre(archivo)))

    @su.tool(name="buscar_elementos", annotations=mira, description=(
        "Los elementos de un modelo IFC. " + filtro + " `campos`: propiedades que quieres ver de cada uno, como «Grupo.Nombre» o solo el "
        "nombre; si no la trae, lo dice."))
    def _buscar(archivo: str, cuales: dict[str, Any] | None = None, campos: list[str] | None = None, tope: int = 30, salta: int = 0) -> str:
        return dice(buscar_elementos, archivo, cuales, campos, tope, salta)

    @su.tool(name="ver_elemento", annotations=mira, description=(
        "Un elemento de un modelo IFC por su `guid`: tipo, material, planta, sistema, posición, todas sus propiedades con su unidad y con "
        "qué está conectado."))
    def _elemento(archivo: str, guid: str) -> str:
        return dice(lambda: openbim.elemento(openbim.abre(archivo), guid))

    @su.tool(name="cubicar", annotations=mira, description=(
        "Cuenta y suma. " + filtro + " `por`: clase, tipo, planta, sistema o una propiedad (hasta tres). `medidas`: las propiedades o "
        "cantidades que sumar (p. ej. Length, NetVolume), con la unidad del archivo. Dice en cuántos elementos falta el dato: no lo "
        "estimes."))
    def _cubicar(archivo: str, cuales: dict[str, Any] | None = None, por: list[str] | None = None, medidas: list[str] | None = None) -> str:
        return dice(lambda: openbim.suma(openbim.abre(archivo), cuales, por or "clase", medidas))

    @su.tool(name="comparar_modelos", annotations=mira, description=(
        "Qué ha cambiado entre dos entregas del mismo modelo IFC: nuevos, quitados, movidos (mm), de otro tamaño y con otras propiedades. "
        "`antes` y `ahora`: las dos rutas. " + filtro))
    def _comparar(antes: str, ahora: str, cuales: dict[str, Any] | None = None) -> str:
        return dice(comparar, antes, ahora, cuales)

    @su.tool(name="buscar_choques", annotations=mira, description=(
        "Busca choques entre dos modelos IFC (o entre dos partes del mismo) y mide cuántos mm se meten. " + filtro.replace("`cuales`", "`cuales_a` y `cuales_b`")
        + " Acota siempre las clases: climatización contra estructura, por ejemplo. `minimo_mm`: los roces de menos no se cuentan. "
        "`holgura_mm`: además, los que quedan a menos de esa distancia sin tocarse. Devuelve un número de `busqueda`. Si tarda, dice «en_marcha»: "
        "sigue con `seguir_choques`. Cuenta también lo que no ha podido mirar."))
    def _choques(archivo_a: str, archivo_b: str = "", cuales_a: dict[str, Any] | None = None, cuales_b: dict[str, Any] | None = None,
                 minimo_mm: float = 5, holgura_mm: float = 0) -> str:
        return dice(buscar_choques, archivo_a, archivo_b, cuales_a, cuales_b, minimo_mm, holgura_mm)

    @su.tool(name="seguir_choques", annotations=mira, description="Espera la búsqueda de choques que está en marcha y da el resultado. `parar`: la deja.")
    def _seguir(parar: bool = False) -> str:
        return dice(seguir_choques, parar)

    @su.tool(name="ver_choques", annotations=mira, description=(
        "La lista de choques de una `busqueda` ya hecha, con su número, los dos elementos, cuánto se meten y dónde. Se acota por `planta` y `clase`. "
        "`cerca`: los que no se tocan pero incumplen la holgura."))
    def _lista(busqueda: int, planta: str = "", clase: str = "", cerca: bool = False, desde: int = 1, cuantos: int = 30) -> str:
        return dice(ver_choques, busqueda, planta, clase, cerca, desde, cuantos)

    @su.tool(name="ver", annotations=mira, description=(
        "Una imagen. De un choque: `busqueda` y `choque` (su número); el primer elemento sale en rojo y el segundo en azul. De unos elementos: "
        "`archivo` y `cuales`; salen en azul y el resto en gris."))
    def _ver(archivo: str = "", cuales: dict[str, Any] | None = None, busqueda: int = 0, choque: int = 0):
        return Image(data=hace(ver, archivo, cuales, busqueda, choque), format="png")

    regla = ("Cada regla: {clase, y UNA de: propiedad «Grupo.Nombre» | atributo (Name, Description…) | material | clasificacion}, con `valor` si tiene "
             "que valer algo (un texto, una lista, {min, max} o {patron}), `dato` (clase IFC del valor, p. ej. IfcLengthMeasure), `nombre` y `porque`. "
             "En una regla las medidas van en unidades SI: metros, m², Pa.")

    @su.tool(name="revisar_reglas", annotations=mira, description=(
        "Comprueba si un modelo IFC cumple unas reglas de información: un archivo `ids`, o `reglas` dichas aquí. " + regla + " Una regla que no "
        "encuentra a quién aplicarse sale como «no aplica»: no es que cumpla."))
    def _revisar(archivo: str, ids: str = "", reglas: list[dict[str, Any]] | None = None) -> str:
        return dice(revisar_reglas, archivo, ids, reglas)

    @su.tool(name="leer_bcf", annotations=mira, description=(
        "Las incidencias de un archivo BCF (de BIMcollab, Zoom, Revit, Dalux…): cuántas, de quién y en qué estado; o una entera, con sus comentarios y "
        "los objetos que señala (`incidencia`: su `n` o su guid). `estado` acota; `desde` sigue la lista. `admite`: los estados, personas y "
        "prioridades que acepta ese proyecto."))
    def _leer(archivo: str, incidencia: str | int = "", estado: str = "", desde: int = 1) -> str:
        return dice(leer_bcf, archivo, incidencia, estado, desde)

    @su.tool(name="cruzar_bcf", annotations=mira, description=(
        "Cruza las incidencias de un BCF con los modelos de ahora: qué objeto es cada GUID, en qué planta está y cuáles ya no están. Con una "
        "`busqueda` de choques dice además cuáles siguen chocando, cuáles ya no, y qué choques no tienen incidencia todavía (sus números valen para "
        "`preparar_bcf`). `modelos`: rutas de IFC. No decide por la persona: que algo ya no choque no cierra su incidencia."))
    def _cruzar(archivo: str, modelos: list[str] | None = None, busqueda: int = 0, estado: str = "", desde: int = 1) -> str:
        return dice(cruzar_bcf, archivo, modelos, busqueda, estado, desde)

    @su.tool(name="imagen_bcf", annotations=mira, description="La captura que trae una incidencia de un BCF. `cual`: si hay varias.")
    def _imagen(archivo: str, incidencia: str, cual: int = 1):
        dato, clase = hace(imagen_bcf, archivo, incidencia, cual)
        return Image(data=dato, format=clase)

    @su.tool(name="preparar_reglas", annotations=escribe, description=(
        "Guarda unas reglas como archivo .ids, para dárselo a quien modela. " + regla))
    def _preparar_reglas(nombre: str, reglas: list[dict[str, Any]]) -> str:
        return dice(preparar_reglas, nombre, reglas)

    @su.tool(name="preparar_bcf", annotations=escribe, description=(
        "Crea un BCF 2.1 con incidencias, para importarlo en BIMcollab, Zoom o Revit. De una `busqueda` de choques: todos, unos `numeros` o una "
        "`planta`; `agrupar`: «a» junta en una los choques de cada elemento del primer modelo (un ducto contra cinco vigas), «b» los de cada uno del "
        "segundo. O con `incidencias` sueltas: {titulo, descripcion, archivo, objetos: "
        "[guids]}. `datos` vale para todas: {estado, prioridad, asignada, vence, etiquetas, descripcion, comentario, clase}. Cada una lleva su vista y "
        "su imagen. `autor` y `asignada`: el correo con el que esa persona entra en BIMcollab; si no lo sabes, no lo inventes."))
    def _preparar(nombre: str, busqueda: int = 0, numeros: list[int] | None = None, planta: str = "", agrupar: str = "",
                  datos: dict[str, Any] | None = None, incidencias: list[dict[str, Any]] | None = None, autor: str = "") -> str:
        return dice(preparar_bcf, nombre, busqueda, numeros, planta, agrupar, datos, incidencias, autor)

    @su.tool(name="responder_bcf", annotations=escribe, description=(
        "Contesta un BCF recibido, en una copia con los comentarios o estados nuevos y todo lo demás igual. `cambios`: [{incidencia, comentario, "
        "estado, asignada, prioridad, vence}]. Usa los nombres de estado que ya trae el archivo. No cierres una incidencia si la persona no lo ha "
        "pedido."))
    def _responder(archivo: str, cambios: list[dict[str, Any]], autor: str = "") -> str:
        return dice(responder_bcf, archivo, cambios, autor)

    @su.tool(name="revisar_red", annotations=mira, description=(
        "Si una red de ductos o tuberías de un modelo IFC está entera: elementos sin bocas, sueltos o con un extremo abierto, bocas unidas que no "
        "coinciden (más de `tolerancia_mm`), saltos de sección sin pieza, en cuántos trozos está y qué unidades declara el archivo. " + filtro))
    def _revisar_red(archivo: str, cuales: dict[str, Any] | None = None, tolerancia_mm: float = 5) -> str:
        return dice(lambda: redes.revisa(openbim.abre(archivo), cuales, tolerancia_mm))

    @su.tool(name="datos_red", annotations=mira, description=DATOS_RED + " " + filtro)
    def _datos_red(archivo: str, cuales: dict[str, Any] | None = None, campos: dict[str, str] | None = None, desde: int = 1, cuantos: int = 40) -> str:
        return dice(datos_red, archivo, cuales, campos, desde, cuantos)

    @su.tool(name="crear_red", annotations=escribe, description=(
        "Dibuja una red nueva de ductos o tuberías en un IFC aparte. " + CREAR_RED + " `esquema`: IFC4 o IFC2X3."))
    def _crear_red(nombre: str, tramos: list[dict[str, Any]], equipos: list[dict[str, Any]] | None = None, sistema: str = "", uso: str = "",
                   plantas: list[dict[str, Any]] | None = None, referencia: str = "", proyecto: str = "", esquema: str = "IFC4",
                   radio_ancho: float = 1.0) -> str:
        return dice(crear_red, nombre, tramos, equipos, sistema, uso, plantas, referencia, proyecto, esquema, radio_ancho)

    @su.tool(name="guardar_lista", annotations=escribe, description="Guarda en un Excel la lista completa de choques. `busqueda`: su número.")
    def _guardar(busqueda: int, nombre: str = "") -> str:
        return dice(guardar_lista, busqueda, nombre)
    return su


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
