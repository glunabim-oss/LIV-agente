"""Modelos IFC: abrirlos, buscar en ellos, sumar lo que miden, revisar reglas IDS y comparar versiones.

Quien lee el IFC es IfcOpenShell, y quien revisa las reglas, IfcTester: dos bibliotecas libres (LGPL) que
LIV instala aparte cuando la persona conecta «OpenBIM». Aqui no se cambia nunca un modelo.

Dos cuidados con lo que se cuenta:

- Una medida sale con la unidad que dice el archivo, y si un elemento no la trae, se dice cuantos faltan.
  No se inventa ni se rellena.
- «Cumple» quiere decir que habia algo que revisar y estaba bien. Una regla que no encuentra a quien
  aplicarse no cumple ni deja de cumplir: se dice asi.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import threading
import zipfile
from collections import Counter, OrderedDict
from pathlib import Path

from . import archivos, pc
from .errores import Fallo

EXTENSIONES = (".ifc", ".ifczip")
PESA = 900 * 1024 * 1024          # un IFC ocupa en memoria varias veces lo que pesa
FINAL = b"END-ISO-10303-21"       # la ultima linea de todo IFC
ABIERTOS = 4                      # modelos que se quedan abiertos a la vez
FUERA = ("IfcFeatureElement", "IfcVirtualElement", "IfcAnnotation", "IfcGrid", "IfcPort")
_ABIERTOS: OrderedDict = OrderedDict()
_CERROJO = threading.RLock()

# Como lo dice una persona -> las clases de IFC. Las listas largas son oficios enteros.
_DUCTOS = "IfcDuctSegment IfcDuctFitting"
_TUBOS = "IfcPipeSegment IfcPipeFitting"
_AIRE = (_DUCTOS + " IfcAirTerminal IfcAirTerminalBox IfcDamper IfcDuctSilencer IfcFan IfcFilter IfcCoil IfcHumidifier "
         "IfcAirToAirHeatRecovery IfcUnitaryEquipment")
_FRIO = "IfcChiller IfcBoiler IfcCoolingTower IfcCondenser IfcEvaporator IfcCompressor IfcHeatExchanger IfcSpaceHeater IfcPump IfcValve IfcTank"
PALABRAS = {p: c.split() for ps, c in (
    ("ducto ductos conducto conductos", _DUCTOS), ("tuberia tuberias caneria canerias tubo tubos", _TUBOS),
    ("difusor difusores rejilla rejillas terminal terminales", "IfcAirTerminal"), ("compuerta compuertas damper dampers", "IfcDamper"),
    ("ventilador ventiladores extractor extractores", "IfcFan"), ("silenciador silenciadores", "IfcDuctSilencer"),
    ("uma umas uta utas manejadora manejadoras rooftop", "IfcUnitaryEquipment"), ("vav cajas", "IfcAirTerminalBox"),
    ("recuperador recuperadores", "IfcAirToAirHeatRecovery"), ("filtro filtros", "IfcFilter"), ("serpentin serpentines", "IfcCoil"),
    ("enfriadora enfriadoras chiller chillers", "IfcChiller"), ("caldera calderas", "IfcBoiler"), ("radiador radiadores", "IfcSpaceHeater"),
    ("bomba bombas", "IfcPump"), ("valvula valvulas", "IfcValve"), ("intercambiador intercambiadores", "IfcHeatExchanger"),
    ("estanque estanques deposito depositos", "IfcTank"), ("bandeja bandejas", "IfcCableCarrierSegment IfcCableCarrierFitting"),
    ("viga vigas", "IfcBeam"), ("columna columnas pilar pilares", "IfcColumn"), ("muro muros pared paredes", "IfcWall IfcCurtainWall"),
    ("losa losas forjado forjados", "IfcSlab"), ("cubierta cubiertas techo techos", "IfcRoof"), ("cielo cielos revestimiento revestimientos", "IfcCovering"),
    ("puerta puertas", "IfcDoor"), ("ventana ventanas", "IfcWindow"), ("escalera escaleras", "IfcStair IfcStairFlight"),
    ("fundacion fundaciones zapata zapatas cimentacion", "IfcFooting IfcPile"), ("recinto recintos espacio espacios sala salas", "IfcSpace"),
    ("ventilacion aire", _AIRE), ("clima climatizacion hvac mecanica", _AIRE + " " + _FRIO + " " + _TUBOS),
    ("instalaciones mep", "IfcDistributionElement"),
    ("estructura estructuras", "IfcBeam IfcColumn IfcSlab IfcFooting IfcPile IfcMember IfcPlate"),
    ("arquitectura", "IfcWall IfcCurtainWall IfcSlab IfcRoof IfcCovering IfcDoor IfcWindow IfcStair IfcStairFlight IfcRailing IfcRamp"))
    for p in ps.split()}
# En IFC 2x3 un ducto es un «IfcFlowSegment» y solo su tipo dice que es un ducto.
SIN_TIPO = {"IfcDuctSegment": "IfcFlowSegment", "IfcPipeSegment": "IfcFlowSegment", "IfcCableCarrierSegment": "IfcFlowSegment",
            "IfcDuctFitting": "IfcFlowFitting", "IfcPipeFitting": "IfcFlowFitting", "IfcCableCarrierFitting": "IfcFlowFitting",
            "IfcAirTerminal": "IfcFlowTerminal", "IfcSpaceHeater": "IfcFlowTerminal", "IfcFan": "IfcFlowMovingDevice", "IfcPump": "IfcFlowMovingDevice"}
UNIDADES = {"m2": "m²", "m3": "m³", "mm2": "mm²", "mm3": "mm³", "m3/s": "m³/s", "m3/h": "m³/h", "deg": "°", "?": ""}


# ───── Abrir ───────────────────────────────────────────────────

def _biblioteca():
    try:
        import ifcopenshell
        import ifcopenshell.util.element
        import ifcopenshell.util.placement
        import ifcopenshell.util.system
        import ifcopenshell.util.unit
    except ModuleNotFoundError as exc:
        raise Fallo("Falta instalar OpenBIM. Se hace en «Conexiones».", "OPENBIM_SIN", 409) from exc
    except ImportError as exc:                    # esta, pero Windows no lo carga: usa el Visual C++ de Microsoft y no lo trae
        raise Fallo("El motor de OpenBIM está instalado, pero Windows no lo puede abrir. Suele faltar «Microsoft Visual C++ x64»: se baja de "
                    "https://aka.ms/vs/17/release/vc_redist.x64.exe, se instala y se vuelve a conectar.", "OPENBIM_VC", 409) from exc
    return ifcopenshell


def archivo(dicho, extensiones=EXTENSIONES, que: str = "un modelo IFC") -> Path:
    """El archivo que se dice, dentro de la carpeta de la persona y bajado de la nube."""
    texto = str(dicho or "").strip().strip('"')
    if not texto:
        raise Fallo(f"Falta la ruta de {que}.", "OPENBIM_ARCHIVO", 400)
    ruta = archivos._dentro(Path(os.path.expandvars(texto)).expanduser())
    if ruta.suffix.lower() not in extensiones:
        raise Fallo(f"«{ruta.name}» no es {que} ({', '.join(extensiones)}).", "OPENBIM_ARCHIVO", 400)
    if not ruta.is_file():
        raise Fallo(f"No encuentro «{ruta.name}».", "OPENBIM_ARCHIVO", 404)
    archivos.baja(ruta)
    return ruta


class Modelo:
    """Un IFC abierto, con el indice de sus elementos."""

    def __init__(self, ruta: Path, ifc, sello):
        self.ruta, self.ifc, self.sello, self.nombre = ruta, ifc, sello, ruta.name
        self.esquema = str(ifc.schema)
        self._filas: list[dict] | None = None
        self._por: dict[str, dict] = {}
        self._uniones: dict[str, set] | None = None
        self.mallas: dict = {}                    # lo llena choques.py
        self.bocas = None                         # lo llena redes.py
        self._cerrojo = threading.RLock()

    @property
    def filas(self) -> list[dict]:
        """Cada elemento: guid, clase, nombre, tipo, planta y sistemas."""
        with self._cerrojo:
            if self._filas is None:
                util = _biblioteca().util
                fuera = {e.id() for c in FUERA for e in _de_clase(self.ifc, c)}
                plantas, sale = {}, []
                for e in list(_de_clase(self.ifc, "IfcElement")) + list(_de_clase(self.ifc, "IfcSpace")):
                    if e.id() in fuera:
                        continue
                    tipo = util.element.get_type(e)
                    sale.append({"guid": e.GlobalId, "clase": _clase(e, tipo), "nombre": e.Name or "", "e": e,
                                 "tipo": (tipo.Name or "") if tipo is not None else (getattr(e, "ObjectType", None) or ""),
                                 "planta": _planta(util, e, plantas),
                                 "sistemas": [s.Name or "" for s in util.system.get_element_systems(e) or [] if s.Name]})
                self._filas = sale
                self._por = {f["guid"]: f for f in sale}
            return self._filas

    def fila(self, guid) -> dict:
        self.filas
        suya = self._por.get(str(guid or "").strip())
        if suya is None:
            raise Fallo(f"No hay ningún elemento «{str(guid)[:40]}» en «{self.nombre}».", "OPENBIM_ELEMENTO", 404)
        return suya

    def tiene(self, guid) -> bool:
        self.filas
        return str(guid) in self._por

    @property
    def uniones(self) -> dict[str, set]:
        """Con que esta conectado cada elemento, por sus bocas o porque el archivo lo dice."""
        with self._cerrojo:
            if self._uniones is None:
                de, self._uniones = {}, {}
                for r in _de_clase(self.ifc, "IfcRelConnectsPortToElement"):
                    de[r.RelatingPort.id()] = r.RelatedElement
                for r in _de_clase(self.ifc, "IfcRelNests"):
                    de.update({p.id(): r.RelatingObject for p in r.RelatedObjects or () if p.is_a("IfcPort")})
                pares = [(de.get(r.RelatingPort.id()), de.get(r.RelatedPort.id())) for r in _de_clase(self.ifc, "IfcRelConnectsPorts")]
                pares += [(r.RelatingElement, r.RelatedElement) for r in _de_clase(self.ifc, "IfcRelConnectsElements")]
                for a, b in pares:
                    a, b = getattr(a, "GlobalId", ""), getattr(b, "GlobalId", "")
                    if a and b and a != b:
                        self._uniones.setdefault(a, set()).add(b)
                        self._uniones.setdefault(b, set()).add(a)
            return self._uniones


def _de_clase(ifc, clase: str) -> list:
    try:
        return ifc.by_type(clase)
    except RuntimeError:                          # esa clase no existe en ese esquema
        return []


def _clase(e, tipo) -> str:
    """La clase; en IFC 2x3, la que dice su tipo, que es la que se entiende."""
    clase = e.is_a()
    if clase.startswith("IfcFlow") or clase in ("IfcEnergyConversionDevice", "IfcDistributionFlowElement", "IfcDistributionElement"):
        suya = tipo.is_a() if tipo is not None else ""
        if suya.endswith("Type") and not suya.startswith("IfcFlow"):
            return suya[:-4]
    return clase


def _planta(util, e, vistas: dict) -> str:
    """El nivel donde esta: el suyo, el del recinto que lo contiene o el del conjunto del que es parte."""
    sitio = util.element.get_container(e) if not e.is_a("IfcSpace") else util.element.get_aggregate(e)
    pasos = []
    while sitio is not None and sitio.id() not in vistas and len(pasos) < 12:
        pasos.append(sitio.id())
        if sitio.is_a("IfcBuildingStorey"):
            vistas[sitio.id()] = sitio.Name or f"cota {getattr(sitio, 'Elevation', '') or ''}".strip()
            break
        sitio = util.element.get_aggregate(sitio)
    nombre = vistas.get(sitio.id(), "") if sitio is not None else ""
    for p in pasos:
        vistas[p] = nombre
    return nombre


def _cola(papel, pesa: int) -> bytes:
    """Lo ultimo de un IFC. Dentro de un zip hay que pasar por todo para llegar."""
    if papel.seekable() and not isinstance(papel, zipfile.ZipExtFile):
        papel.seek(max(0, pesa - 4096))
        return papel.read()
    cola = b""
    while trozo := papel.read(1 << 20):
        cola = (cola + trozo)[-4096:]
    return cola


def _entero(ruta: Path) -> None:
    """A un IFC a medio exportar, copiar o bajar le falta el final. La biblioteca lo abre igual y calla: saldrian menos
    ductos de los que hay. Aqui no se abre."""
    try:
        if ruta.suffix.lower() == ".ifczip":
            with zipfile.ZipFile(ruta) as saco:
                dentro = [p for p in saco.infolist() if p.filename.lower().endswith(".ifc")]
                if not dentro:                    # puede llevar un .ifcxml, que acaba de otra manera
                    return
                with saco.open(dentro[0]) as papel:
                    cola = _cola(papel, dentro[0].file_size)
        else:
            with ruta.open("rb") as papel:
                cola = _cola(papel, ruta.stat().st_size)
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError) as exc:
        raise Fallo(f"No puedo leer «{ruta.name}»: " + ("lo tiene ocupado otro programa. Ciérralo y vuelve a pedírmelo."
                                                       if isinstance(exc, PermissionError) else "el archivo está dañado."), "OPENBIM_ABRE", 500) from exc
    if FINAL not in cola:
        raise Fallo(f"A «{ruta.name}» le falta el final: se está exportando o copiando todavía, o se quedó a medias. Espera a que acabe o vuelve a "
                    "exportarlo. No lo abro porque faltarían elementos.", "OPENBIM_CORTADO", 409)


def abre(dicho) -> Modelo:
    """El modelo, abierto. Si ya lo estaba y el archivo no ha cambiado, el mismo."""
    ruta = archivo(dicho)
    try:
        s = ruta.stat()
        sello = (s.st_mtime_ns, s.st_size)
        pesa = s.st_size
        if ruta.suffix.lower() == ".ifczip":
            with zipfile.ZipFile(ruta) as saco:
                pesa = sum(p.file_size for p in saco.infolist())
    except (OSError, zipfile.BadZipFile) as exc:
        raise Fallo(f"No puedo abrir «{ruta.name}» ({type(exc).__name__}).", "OPENBIM_ABRE", 500) from exc
    if pesa > PESA:
        raise Fallo(f"«{ruta.name}» ocupa {pesa // 1_000_000} MB y es demasiado para abrirlo aquí. Exporta solo tu disciplina o por partes.",
                    "OPENBIM_GRANDE", 413)
    clave = os.path.normcase(str(ruta))
    with _CERROJO:
        hay = _ABIERTOS.get(clave)
        if hay and hay.sello == sello:
            _ABIERTOS.move_to_end(clave)
            return hay
        _entero(ruta)
        try:
            ifc = _biblioteca().open(str(ruta))
            if not isinstance(ifc, _biblioteca().file):
                raise ValueError("no es un modelo")
            if not ifc.by_type("IfcProject"):         # sin el no hay unidades: un largo no se sabria en que esta
                raise Fallo(f"«{ruta.name}» no trae ningún proyecto dentro: no es un modelo entero. Vuelve a exportarlo.", "OPENBIM_VACIO", 415)
        except Fallo:
            raise
        except Exception as exc:                  # noqa: BLE001 - la biblioteca se queja de muchas maneras
            raise Fallo(f"«{ruta.name}» no se puede leer como IFC: está dañado o no lo es.", "OPENBIM_ROTO", 415) from exc
        _ABIERTOS[clave] = Modelo(ruta, ifc, sello)
        _ABIERTOS.move_to_end(clave)
        while len(_ABIERTOS) > ABIERTOS:
            _ABIERTOS.popitem(last=False)
        return _ABIERTOS[clave]


# ───── Elegir elementos ─────────────────────────────────────────────

def clases(dicho) -> list[str]:
    """Las clases de IFC de lo que se dice: «ductos», «estructura», «IfcBeam» o varias juntas."""
    trozos = dicho if isinstance(dicho, (list, tuple)) else re.split(r"[,;+]| y ", str(dicho or ""))
    salen = []
    for trozo in trozos:
        texto = str(trozo).strip()
        if not texto:
            continue
        if re.fullmatch(r"[Ii][Ff][Cc][A-Za-z]+", texto):
            salen.append("Ifc" + texto[3:])
            continue
        suyas = next((PALABRAS[p] for p in pc.plano(texto).split() if p in PALABRAS), None)
        if suyas is None:
            raise Fallo(f"No sé qué clase de IFC es «{texto[:40]}». Dila en IFC (por ejemplo, IfcDuctSegment) o con una de estas: "
                        "ductos, tuberías, difusores, compuertas, ventiladores, climatización, vigas, columnas, muros, losas, estructura, "
                        "arquitectura, recintos.", "OPENBIM_CLASE", 400)
        salen += suyas
    return list(dict.fromkeys(salen))


def _es(f: dict, buscadas: list[str]) -> bool:
    if f["clase"] in buscadas:
        return True
    e = f["e"]
    for clase in buscadas:
        try:
            if e.is_a(clase):
                return True
        except RuntimeError:                      # no existe en este esquema
            pass
    # Un tramo de 2x3 sin tipo: puede ser un ducto o un tubo. Entra, y se avisa.
    return f["clase"].startswith("IfcFlow") and any(SIN_TIPO.get(c) == f["clase"] for c in buscadas)


def _tiene(texto, *donde) -> bool:
    junto = pc.plano(" ".join(str(d or "") for d in donde))
    return all(p in junto for p in pc.plano(str(texto)).split())


FILTROS = ("clase", "planta", "sistema", "nombre", "propiedad", "valor", "guids")


def elige(modelo: Modelo, cuales=None) -> list[dict]:
    """Los elementos que cumplen lo que se pide. Sin nada, todos menos los recintos."""
    cuales = {k: v for k, v in (cuales or {}).items() if v not in (None, "", [], {})}
    for campo in cuales:
        if campo not in FILTROS:
            raise Fallo(f"No sé filtrar por «{str(campo)[:30]}». Se puede por: {', '.join(FILTROS)}.", "OPENBIM_FILTRO", 400)
    if "guids" in cuales:
        lista = cuales["guids"] if isinstance(cuales["guids"], (list, tuple)) else re.split(r"[,;\s]+", str(cuales["guids"]))
        filas = [modelo.fila(g) for g in dict.fromkeys(str(g).strip() for g in lista) if g]
    else:
        filas = modelo.filas
    if "clase" in cuales:
        buscadas = clases(cuales["clase"])
        filas = [f for f in filas if _es(f, buscadas)]
    elif "guids" not in cuales:
        filas = [f for f in filas if f["clase"] != "IfcSpace"]
    if "planta" in cuales:
        filas = [f for f in filas if f["planta"] and _tiene(cuales["planta"], f["planta"])]
    if "sistema" in cuales:
        filas = [f for f in filas if any(_tiene(cuales["sistema"], s) for s in f["sistemas"])]
    if "nombre" in cuales:
        filas = [f for f in filas if _tiene(cuales["nombre"], f["nombre"], f["tipo"])]
    if "propiedad" in cuales:
        con = [(f, propiedad(modelo, f["e"], cuales["propiedad"])) for f in filas]
        filas = [f for f, v in con if v is not None and ("valor" not in cuales or _tiene(cuales["valor"], v[0]))]
    elif "valor" in cuales:
        raise Fallo("Para filtrar por `valor` hace falta decir la `propiedad`.", "OPENBIM_FILTRO", 400)
    return filas


def dudosos(filas: list[dict]) -> int:
    """Cuantos son de IFC 2x3 y no dicen si son ducto, tubo u otra cosa."""
    return sum(f["clase"] in ("IfcFlowSegment", "IfcFlowFitting") for f in filas)


# ───── Lo que miden y lo que dicen ─────────────────────────────────────

def _simbolo(modelo: Modelo, medida) -> str:
    """La unidad de un dato, tal como la declara el archivo."""
    util = _biblioteca().util.unit
    try:
        unidad = util.get_property_unit(modelo.ifc.by_id(int(medida)), modelo.ifc)
        dicho = util.get_unit_symbol(unidad) if unidad is not None and not unidad.is_a("IfcMonetaryUnit") else ""
        if "?" in dicho:                          # lleva horas o minutos, y la biblioteca no los sabe nombrar
            from . import redes
            dicho = UNIDADES.get(dicho) or redes.simbolo(unidad)
    except Exception:                             # noqa: BLE001 - sin unidad se dice el numero solo
        return ""
    return UNIDADES.get(dicho, dicho)


def _valor(v):
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, (list, tuple)):
        return ", ".join(str(_valor(x)) for x in v)[:300]
    return v if isinstance(v, int) else " ".join(str(v).split())[:300]


def propiedades(modelo: Modelo, e) -> dict[str, dict]:
    """Sus propiedades y mediciones, por grupos, con unidad."""
    sale = {}
    for grupo, dentro in _biblioteca().util.element.get_psets(e, verbose=True).items():
        suyas = {}
        for nombre, d in dentro.items():
            if nombre == "id" or not isinstance(d, dict) or d.get("value") in (None, ""):
                continue
            valor = _valor(d["value"])
            unidad = _simbolo(modelo, d["id"]) if isinstance(d["value"], (int, float)) and not isinstance(d["value"], bool) else ""
            suyas[nombre] = f"{valor} {unidad}" if unidad else valor
        if suyas:
            sale[str(grupo)] = suyas
    return sale


def propiedad(modelo: Modelo, e, cual) -> tuple | None:
    """Un dato: (valor, unidad), o None si no lo trae. «Grupo.Nombre» o solo el nombre."""
    grupo, _, nombre = str(cual).strip().rpartition(".")
    nombre, grupo = pc.plano(nombre), pc.plano(grupo)
    if not grupo and nombre in ("nombre", "name", "tipo", "type", "clase", "planta", "tag", "marca"):
        f = modelo.fila(e.GlobalId)
        valor = {"name": f["nombre"], "type": f["tipo"], "tag": getattr(e, "Tag", None), "marca": getattr(e, "Tag", None)}.get(nombre, f.get(nombre))
        return (valor, "") if valor else None
    for g, dentro in _biblioteca().util.element.get_psets(e, verbose=True).items():
        if grupo and pc.plano(g) != grupo:
            continue
        for n, d in dentro.items():
            if pc.plano(n) == nombre and isinstance(d, dict) and d.get("value") not in (None, ""):
                crudo = d["value"]
                numero = isinstance(crudo, (int, float)) and not isinstance(crudo, bool)
                return (crudo if numero else _valor(crudo)), (_simbolo(modelo, d["id"]) if numero else "")
    return None


def corta(f: dict) -> dict:
    """Un elemento en una linea."""
    return {k: v for k, v in (("guid", f["guid"]), ("clase", f["clase"]), ("nombre", f["nombre"]), ("tipo", f["tipo"] if f["tipo"] != f["nombre"] else ""),
                              ("planta", f["planta"]), ("sistema", ", ".join(f["sistemas"]))) if v}


def ficha(modelo: Modelo) -> dict:
    """Que es este modelo: de donde sale, que lleva y que le falta."""
    ifc, filas = modelo.ifc, modelo.filas
    cabeza, proyecto = ifc.header.file_name, ifc.by_type("IfcProject")[0]
    propios = [f for f in filas if f["clase"] != "IfcSpace"]
    repetidos = [g for g, n in Counter(f["guid"] for f in filas).items() if n > 1]
    escala = _biblioteca().util.unit.calculate_unit_scale(ifc)
    plantas = [{"nombre": s.Name or "", "cota_m": round(float(s.Elevation) * escala, 3) if s.Elevation is not None else None,
                "elementos": sum(f["planta"] == (s.Name or "") for f in propios)} for s in _de_clase(ifc, "IfcBuildingStorey")]
    sistemas = Counter(s for f in propios for s in f["sistemas"])
    falta = {"sin planta": sum(not f["planta"] for f in propios), "sin nombre": sum(not f["nombre"] for f in propios),
             "genéricos (IfcBuildingElementProxy)": sum(f["clase"] == "IfcBuildingElementProxy" for f in propios),
             "identificadores repetidos": len(repetidos)}
    return {"archivo": modelo.nombre, "esquema": modelo.esquema, "proyecto": proyecto.Name or "", "programa": _texto(cabeza.originating_system),
            "exportado": _texto(cabeza.time_stamp)[:19], "unidad_de_largo": {1.0: "m", 0.001: "mm", 0.01: "cm"}.get(round(escala, 6), f"{escala} m"),
            "elementos": len(propios), "recintos": len(filas) - len(propios), "clases": dict(Counter(f["clase"] for f in propios).most_common(40)),
            "plantas": sorted(plantas, key=lambda p: p["cota_m"] if p["cota_m"] is not None else 0)[:60], "sistemas": dict(sistemas.most_common(40)),
            "que_mirar": {k: v for k, v in falta.items() if v}}


def _texto(v) -> str:
    return " ".join(str(v or "").split())[:200]


def lista(modelo: Modelo, cuales=None, campos=None, tope: int = 40, salta: int = 0) -> dict:
    filas = elige(modelo, cuales)
    campos = [str(c) for c in (campos if isinstance(campos, (list, tuple)) else re.split(r"[,;]", str(campos or ""))) if str(c).strip()][:12]
    parte, sale = filas[salta:salta + tope], []
    for f in parte:
        fila = corta(f)
        for campo in campos:
            v = propiedad(modelo, f["e"], campo)
            fila[campo.strip()] = "no lo trae" if v is None else f"{_valor(v[0])} {v[1]}".strip()
        sale.append(fila)
    dicho = {"modelo": modelo.nombre, "cuantos": len(filas), "elementos": sale, "quedan": max(0, len(filas) - salta - len(parte))}
    if dudosos(filas):
        dicho["ojo"] = f"{dudosos(filas)} son tramos de IFC 2x3 sin tipo: el archivo no dice si son ductos, tubos u otra cosa."
    return dicho


def elemento(modelo: Modelo, guid) -> dict:
    """Uno, con todo lo que dice el archivo de el."""
    f, util = modelo.fila(guid), _biblioteca().util
    e = f["e"]
    material = util.element.get_material(e, should_skip_usage=True)
    vecinos = [corta(modelo.fila(g)) for g in sorted(modelo.uniones.get(f["guid"], ())) if modelo.tiene(g)]
    escala = util.unit.calculate_unit_scale(modelo.ifc)
    try:
        sitio = [round(float(v) * escala, 3) for v in util.placement.get_local_placement(e.ObjectPlacement)[:3, 3]] if e.ObjectPlacement else None
    except Exception:                             # noqa: BLE001 - una colocacion rara no impide lo demas
        sitio = None
    dicho = {"modelo": modelo.nombre, **corta(f), "descripcion": e.Description, "marca": getattr(e, "Tag", None),
             "material": (getattr(material, "Name", None) or (material.is_a() if material is not None else None)), "posicion_m": sitio,
             "propiedades": propiedades(modelo, e), "conectado_con": vecinos[:12]}
    return {k: v for k, v in dicho.items() if v not in (None, "", [], {})}


def suma(modelo: Modelo, cuales=None, por="clase", medidas=None) -> dict:
    """Cuantos hay de cada cosa y cuanto suman sus medidas, sin rellenar lo que falte."""
    filas = elige(modelo, cuales)
    por = [str(p).strip() for p in (por if isinstance(por, (list, tuple)) else re.split(r"[,;]", str(por or "clase"))) if str(p).strip()][:3] or ["clase"]
    medidas = [str(c).strip() for c in (medidas if isinstance(medidas, (list, tuple)) else re.split(r"[,;]", str(medidas or ""))) if str(c).strip()][:8]
    grupos: dict[tuple, dict] = {}
    for f in filas:
        clave = tuple(", ".join(f["sistemas"]) if p == "sistema" else f[p] if p in ("clase", "tipo", "planta", "nombre")
                      else (lambda v: "" if v is None else f"{_valor(v[0])} {v[1]}".strip())(propiedad(modelo, f["e"], p)) for p in por)
        g = grupos.setdefault(clave, {"cuantos": 0, "sumas": {}, "faltan": Counter()})
        g["cuantos"] += 1
        for m in medidas:
            v = propiedad(modelo, f["e"], m)
            if v is None or not isinstance(v[0], (int, float)):
                g["faltan"][m] += 1
                continue
            por_unidad = g["sumas"].setdefault(m, Counter())
            por_unidad[v[1]] += float(v[0])
    tabla = []
    for clave, g in sorted(grupos.items(), key=lambda x: -x[1]["cuantos"]):
        fila = {**{p: c or "(sin dato)" for p, c in zip(por, clave)}, "cuantos": g["cuantos"]}
        for m in medidas:
            dicho = " + ".join(f"{round(n, 3)} {u}".strip() for u, n in g["sumas"].get(m, {}).items()) or "ninguno la trae"
            fila[m] = dicho + (f" (falta en {g['faltan'][m]} de {g['cuantos']})" if g["faltan"][m] and m in g["sumas"] else "")
        tabla.append(fila)
    dicho = {"modelo": modelo.nombre, "elementos": len(filas), "grupos": len(tabla), "tabla": tabla[:80]}
    if dudosos(filas):
        dicho["ojo"] = f"{dudosos(filas)} son tramos de IFC 2x3 sin tipo: el archivo no dice si son ductos, tubos u otra cosa."
    return dicho


# ───── Reglas IDS ────────────────────────────────────────────────

EN_CLARO = (
    (r"The required property set does not exist", "no trae ese grupo de propiedades"),
    (r"The property set does not contain the required property", "no trae esa propiedad"),
    (r"The property's data type \"(.*)\" does not match the required data type of \"(.*)\"", r"el dato es de otra clase: \1 en vez de \2"),
    (r"The property values? \"(.*)\" do(?:es)? not match the requirements?", r"su valor es «\1», y la regla pide otro"),
    (r"The property should not have met the requirement", "trae una propiedad que no debería"),
    (r"The attribute value \"(.*)\" does not match the requirement", r"su valor es «\1», y la regla pide otro"),
    (r"The required attribute did not exist", "le falta ese atributo"),
    (r"The attribute value should not have met the requirement", "trae un atributo que no debería"),
    (r"The entity has no classification", "no está clasificado"), (r"The entity has no material", "no tiene material"),
    (r"The entity has no relationship", "no está dentro de lo que pide la regla"),
    (r"The (?:classification|material|relationship) should not have met the requirement", "cumple algo que está prohibido"))


def _motivo(texto) -> str:
    texto = " ".join(str(texto).split())
    for dice, claro in EN_CLARO:
        m = re.fullmatch(dice, texto)
        if m:
            return m.expand(claro)[:200]
    return texto[:200]


def _reglas_de(ruta: Path):
    from ifctester import ids
    try:
        return ids.open(str(ruta))
    except Exception as exc:                      # noqa: BLE001 - mal escrito, de muchas maneras
        raise Fallo(f"«{ruta.name}» no es un archivo de reglas IDS bien escrito.", "OPENBIM_IDS", 415) from exc


def _valor_ids(v):
    """Lo que tiene que valer: un texto, una lista de los que valen, un margen o un patron."""
    from ifctester import ids
    if v in (None, "", [], {}):
        return None
    if isinstance(v, (list, tuple)):
        return ids.Restriction(options={"enumeration": [str(x) for x in v]}, base="string")
    if isinstance(v, dict):
        margen = {"min": "minInclusive", "max": "maxInclusive", "mas_de": "minExclusive", "menos_de": "maxExclusive"}
        if set(v) <= set(margen):
            return ids.Restriction(options={margen[k]: float(x) for k, x in v.items()}, base="double")
        if set(v) == {"patron"}:
            return ids.Restriction(options={"pattern": str(v["patron"])}, base="string")
        raise Fallo("El `valor` de una regla es un texto, una lista, {min, max, mas_de, menos_de} o {patron}.", "OPENBIM_REGLA", 400)
    return ("TRUE" if v else "FALSE").lower() if isinstance(v, bool) else str(v)


def _con_hijas(padres: list[str]) -> list[str]:
    """Una regla IDS nombra clases exactas: «IfcWall» no alcanza a «IfcWallStandardCase» si no se dice."""
    from ifcopenshell import ifcopenshell_wrapper as envoltorio
    salen = dict.fromkeys(padres)
    for esquema in ("IFC2X3", "IFC4", "IFC4X3_ADD2"):
        cola, tabla = list(padres), envoltorio.schema_by_name(esquema)
        while cola:
            try:
                hijas = [h.name() for h in tabla.declaration_by_name(cola.pop()).as_entity().subtypes()]
            except (RuntimeError, AttributeError):         # esa clase no existe en ese esquema
                continue
            salen.update(dict.fromkeys(hijas))
            cola += hijas
    return list(salen)


CAMPOS_REGLA = ("nombre", "clase", "propiedad", "atributo", "material", "clasificacion", "valor", "dato", "porque")


def reglas(titulo: str, lista_: list) -> object:
    """Reglas dichas en llano, hechas IDS: cada una, a quien se aplica y que tiene que traer."""
    from ifctester import ids
    if not isinstance(lista_, (list, tuple)) or not 1 <= len(lista_) <= 60:
        raise Fallo("Hacen falta entre 1 y 60 reglas.", "OPENBIM_REGLA", 400)
    todas = ids.Ids(title=str(titulo or "Reglas")[:120], date=dt.date.today().isoformat())
    for n, r in enumerate(lista_, 1):
        if not isinstance(r, dict) or set(r) - set(CAMPOS_REGLA):
            raise Fallo(f"La regla {n} solo puede llevar: {', '.join(CAMPOS_REGLA)}.", "OPENBIM_REGLA", 400)
        suyas = [c.upper() for c in _con_hijas(clases(r.get("clase")))]
        if not suyas:
            raise Fallo(f"La regla {n} no dice a qué clase se aplica.", "OPENBIM_REGLA", 400)
        pide, valor = [c for c in ("propiedad", "atributo", "material", "clasificacion") if r.get(c)], _valor_ids(r.get("valor"))
        if len(pide) != 1:
            raise Fallo(f"La regla {n} tiene que pedir una sola cosa: propiedad, atributo, material o clasificacion.", "OPENBIM_REGLA", 400)
        que = str(r[pide[0]]) if not isinstance(r[pide[0]], bool) else ""
        regla = ids.Specification(name=str(r.get("nombre") or f"{r.get('clase')}: {pide[0]} {que}")[:160], ifcVersion=["IFC2X3", "IFC4", "IFC4X3_ADD2"],
                                  minOccurs=0, maxOccurs="unbounded", description=str(r.get("porque") or "") or None)
        regla.applicability.append(ids.Entity(name=suyas[0] if len(suyas) == 1 else ids.Restriction(options={"enumeration": suyas}, base="string")))
        if pide[0] == "propiedad":
            grupo, _, nombre = que.rpartition(".")
            regla.requirements.append(ids.Property(propertySet=grupo or ids.Restriction(options={"pattern": ".*"}, base="string"), baseName=nombre,
                                                   value=valor, dataType=str(r["dato"]).upper() if r.get("dato") else None))
        elif pide[0] == "atributo":
            regla.requirements.append(ids.Attribute(name=que, value=valor))
        elif pide[0] == "material":
            regla.requirements.append(ids.Material(value=valor if valor is not None else (que if que and que.lower() not in ("si", "sí", "true") else None)))
        else:
            regla.requirements.append(ids.Classification(system=que, value=valor))
        todas.specifications.append(regla)
    return todas


def revisa(modelo: Modelo, todas, de_donde: str) -> dict:
    """Pasar las reglas y contar que cumple, que no y que no habia. Una que falla por dentro no tumba a las demas."""
    from ifctester import facet
    sale, cuenta = [], Counter()
    _al_estandar(facet)
    _olvida(facet)
    for regla in todas.specifications:
        fila = {"regla": _texto(regla.name) or "(sin nombre)", "pide": _uso(regla)}
        para = [str(v) for v in ([regla.ifcVersion] if isinstance(regla.ifcVersion, str) else regla.ifcVersion or [])]
        if para and _familia(modelo.esquema) not in {_familia(v) for v in para}:
            # El estandar dice que la version no cambia el resultado: se pasa igual, pero se avisa.
            fila["ojo"] = f"está escrita para {', '.join(para)} y este modelo es {modelo.esquema}: puede nombrar cosas que aquí se llaman de otra manera"
        try:
            regla.reset_status()
            regla.validate(modelo.ifc)
            suyos, mal = list(regla.applicable_entities), list(regla.failed_entities)
        except Exception as exc:                  # noqa: BLE001
            sale.append({**fila, "resultado": "no se ha podido revisar", "por": type(exc).__name__})
            cuenta["sin revisar"] += 1
            continue
        fila["aplica_a"] = len(suyos)
        if regla.status is None:
            como = "no aplica"
        elif not suyos:
            como = "cumple" if regla.maxOccurs == 0 else "no cumple" if not regla.status else "no aplica"
        else:
            como = "cumple" if regla.status else "no cumple"
        fila["resultado"] = como
        cuenta[como] += 1
        if como == "no aplica":
            fila["por"] = "en el modelo no hay nada a lo que aplicarla"
        elif como == "no cumple" and not suyos:
            fila["por"] = "la regla exige que haya, y no hay ninguno"
        elif como == "no cumple" and regla.maxOccurs == 0:
            fila.update(por="no debería haber ninguno", ejemplos=[_quien(modelo, e) for e in suyos[:8]], elementos=[_guid(e) for e in suyos[:400]])
        elif como == "no cumple":
            fila["fallan"] = len(mal)
            motivos: dict[str, list] = {}
            for pide in regla.requirements:
                for f in pide.failures or []:
                    motivos.setdefault(_que_pide(pide) + ": " + _motivo(f["reason"]), []).append(f["element"])
            fila["por"] = [{"que": m, "cuantos": len(es), "ejemplos": [_quien(modelo, e) for e in es[:4]]}
                           for m, es in sorted(motivos.items(), key=lambda x: -len(x[1]))[:8]]
            fila["elementos"] = [_guid(e) for e in mal[:400]]
        sale.append(fila)
    _olvida(facet)                                # si no, se queda con el modelo en la memoria
    return {"modelo": modelo.nombre, "reglas_de": de_donde, "resumen": dict(cuenta), "reglas": sale}


def _familia(version) -> str:
    """IFC4X3_ADD2 y las demas ediciones de IFC4X3 son la misma cosa."""
    return str(version).strip().upper().split("_")[0]


def _igual(suyo, pide) -> bool:
    """Dos numeros iguales segun IDS: con una millonesima de margen, relativa y absoluta. Solo para redondeos."""
    return abs(suyo - pide) <= (abs(pide) * 1e-6 + 1e-6) * (1 + 1e-9)      # el ultimo pelo es del redondeo de esta cuenta


def _al_estandar(facet) -> None:
    """La biblioteca se aparta del estandar en tres cosas, y con las tres diria que falla algo que cumple: el margen de
    los numeros, varios patrones juntos (vale cumplir uno) y un atributo optativo que esta vacio."""
    if getattr(facet, "_liv", False):
        return
    compara, mira = facet.Restriction.__eq__, facet.Attribute.__call__

    def cumple(pide, suyo):
        todas, patrones = dict(pide.options), pide.options.get("pattern")
        try:
            if isinstance(suyo, float) and "enumeration" in todas:
                if not any(_igual(suyo, float(v)) for v in todas.pop("enumeration")):
                    return False
            if isinstance(patrones, list) and len(patrones) > 1:
                del todas["pattern"]
                if not any(compara(facet.Restriction({"pattern": p}, pide.base), suyo) for p in patrones):
                    return False
        except (TypeError, ValueError):
            return False
        return compara(facet.Restriction(todas, pide.base), suyo) if todas else suyo is not None

    def atributo(pide, cual, logger=None):
        dicho = mira(pide, cual, logger)
        nada = not dicho and pide.cardinality == "optional" and (dicho.reason or {}).get("type") == "FALSEY" and dicho.reason.get("actual") is None
        return facet.AttributeResult(True) if nada else dicho
    facet.is_x, facet.Restriction.__eq__, facet.Attribute.__call__, facet._liv = _igual, cumple, atributo, True


def _olvida(facet) -> None:
    for recuerda in ("get_pset", "get_psets"):
        limpia = getattr(getattr(facet, recuerda, None), "cache_clear", None)
        if limpia:
            limpia()


def _uso(regla) -> str:
    try:
        return {"required": "obligatoria", "optional": "si hay, tiene que cumplir", "prohibited": "prohibido"}[regla.get_usage()]
    except Exception:                             # noqa: BLE001
        return ""


def _que_pide(pide) -> str:
    trozos = [getattr(pide, c, None) for c in ("propertySet", "baseName", "name", "system")]
    return ".".join(str(t) for t in trozos if isinstance(t, str) and t) or type(pide).__name__


def _guid(e) -> str:
    return str(getattr(e, "GlobalId", "") or "")


def _quien(modelo: Modelo, e) -> str:
    guid = _guid(e)
    if guid and modelo.tiene(guid):
        f = modelo.fila(guid)
        return f"{f['nombre'] or f['clase']} ({guid})" + (f" · {f['planta']}" if f["planta"] else "")
    return f"{getattr(e, 'Name', None) or e.is_a()} ({guid or '#' + str(e.id())})"


# ───── Comparar versiones ─────────────────────────────────────────────

def compara(antes: Modelo, ahora: Modelo, cuales=None, medidas_de=None) -> dict:
    """Que ha cambiado entre dos entregas del mismo modelo, elemento a elemento, por su GlobalId.
    `medidas_de(modelo, guids)` da la caja de cada uno, en metros: con ella se sabe que se ha movido o ha cambiado de tamano."""
    a = {f["guid"]: f for f in elige(antes, cuales)}
    b = {f["guid"]: f for f in elige(ahora, cuales)}
    comunes = [g for g in b if g in a]
    if a and b and len(comunes) < min(len(a), len(b)) * 0.05:
        raise Fallo("Casi ningún elemento coincide: no son dos versiones del mismo modelo, o el programa ha cambiado todos los identificadores "
                    "al exportar.", "OPENBIM_DISTINTOS", 409)
    cajas = [medidas_de(m, comunes) if medidas_de else {} for m in (antes, ahora)]
    cambiados = []
    for g in comunes:
        x, y, que = a[g], b[g], []
        for campo in ("clase", "nombre", "tipo", "planta"):
            if x[campo] != y[campo]:
                que.append(f"{campo}: «{x[campo] or '—'}» → «{y[campo] or '—'}»")
        if sorted(x["sistemas"]) != sorted(y["sistemas"]):
            que.append(f"sistema: «{', '.join(x['sistemas']) or '—'}» → «{', '.join(y['sistemas']) or '—'}»")
        cx, cy = cajas[0].get(g), cajas[1].get(g)
        if cx and cy:
            medida = [[round((c[1][i] - c[0][i]) * 1000) for i in range(3)] for c in (cx, cy)]
            mueve = [round(((cy[0][i] + cy[1][i]) - (cx[0][i] + cx[1][i])) * 500) for i in range(3)]
            if any(abs(p - q) > 1 for p, q in zip(*medida)):
                que.append(f"tamaño: {' × '.join(map(str, medida[0]))} → {' × '.join(map(str, medida[1]))} mm")
            if any(abs(m) > 1 for m in mueve):
                que.append("movido " + ", ".join(f"{m:+d} mm en {eje}" for m, eje in zip(mueve, "XYZ") if abs(m) > 1))
        px, py = propiedades(antes, x["e"]), propiedades(ahora, y["e"])
        if px != py:
            for grupo in dict.fromkeys(list(px) + list(py)):
                for n in dict.fromkeys(list(px.get(grupo, {})) + list(py.get(grupo, {}))):
                    v, w = px.get(grupo, {}).get(n), py.get(grupo, {}).get(n)
                    if v != w:
                        que.append(f"{grupo}.{n}: {'—' if v is None else v} → {'—' if w is None else w}")
        if que:
            cambiados.append({**corta(y), "cambia": que[:10] + ([f"y {len(que) - 10} cosas más"] if len(que) > 10 else [])})
    nuevos, quitados = [corta(b[g]) for g in b if g not in a], [corta(a[g]) for g in a if g not in b]
    peso = lambda c: (not any(q.startswith(("movido", "tamaño")) for q in c["cambia"]), c.get("planta", ""))      # noqa: E731
    return {"antes": antes.nombre, "ahora": ahora.nombre, "iguales": len(comunes) - len(cambiados), "nuevos": len(nuevos), "quitados": len(quitados),
            "cambiados": len(cambiados), "por_clase": {"nuevos": dict(Counter(x["clase"] for x in nuevos)), "quitados": dict(Counter(x["clase"] for x in quitados)),
                                                       "cambiados": dict(Counter(x["clase"] for x in cambiados))},
            "lista_cambiados": sorted(cambiados, key=peso), "lista_nuevos": nuevos, "lista_quitados": quitados}
