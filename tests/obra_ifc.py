"""Modelos IFC de mentira, con medidas conocidas: una obra de tres plantas con su clima y su estructura.

Cada pieza se coloca en milimetros, asi que cada choque tiene una respuesta exacta que se puede sacar a mano.
Hace falta IfcOpenShell: las pruebas que lo usan se saltan donde no esta.
"""
import importlib.util
import math

HAY = importlib.util.find_spec("ifcopenshell") is not None


def guid(n: int) -> str:
    """Un identificador de IFC siempre igual para el mismo numero."""
    import uuid

    import ifcopenshell.guid
    return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, f"liv-{n}").hex)


class Obra:
    """Un IFC que se va llenando. Medidas en mm."""

    def __init__(self, nombre="Hospital de Talca", esquema="IFC4", semilla=0, cero=(0, 0, 0), plantas=((1, 0), (2, 3500), (3, 7000))):
        import ifcopenshell
        self.m = m = ifcopenshell.file(schema=esquema)
        self.n, self.cero, self.esquema = semilla * 100_000, cero, esquema
        self.ejes = self.sitio(0, 0, 0)
        self.contexto = m.create_entity("IfcGeometricRepresentationContext", None, "Model", 3, 1e-5, self.ejes, None)
        unidades = [m.create_entity("IfcSIUnit", None, "LENGTHUNIT", "MILLI", "METRE"), m.create_entity("IfcSIUnit", None, "AREAUNIT", None, "SQUARE_METRE"),
                    m.create_entity("IfcSIUnit", None, "VOLUMEUNIT", None, "CUBIC_METRE")]
        self.duenio = None
        if esquema == "IFC2X3":
            persona = m.create_entity("IfcPerson", FamilyName="Prueba")
            empresa = m.create_entity("IfcOrganization", Name="Prueba")
            ambos = m.create_entity("IfcPersonAndOrganization", persona, empresa)
            self.duenio = m.create_entity("IfcOwnerHistory", ambos, m.create_entity("IfcApplication", empresa, "1", "Prueba", "prueba"), None, "ADDED", None, None, None, 0)
        self.proyecto = m.create_entity("IfcProject", self.guid(), self.duenio, nombre, None, None, None, None, [self.contexto],
                                        m.create_entity("IfcUnitAssignment", unidades))
        self.edificio = m.create_entity("IfcBuilding", GlobalId=self.guid(), OwnerHistory=self.duenio, Name="Edificio", CompositionType="ELEMENT")
        self.plantas, self.dentro, self.sistemas = {}, {}, {}
        for numero, cota in plantas:
            self.plantas[numero] = m.create_entity("IfcBuildingStorey", GlobalId=self.guid(), OwnerHistory=self.duenio, Name=f"Nivel {numero}",
                                                   CompositionType="ELEMENT", Elevation=float(cota))
        self._junta(self.proyecto, [self.edificio])
        if self.plantas:
            self._junta(self.edificio, list(self.plantas.values()))

    def guid(self):
        self.n += 1
        return guid(self.n)

    def punto(self, *c):
        return self.m.create_entity("IfcCartesianPoint", tuple(map(float, c)))

    def dire(self, *c):
        return self.m.create_entity("IfcDirection", tuple(map(float, c)))

    def sitio(self, x, y, z, eje=(0, 0, 1), frente=(1, 0, 0)):
        return self.m.create_entity("IfcAxis2Placement3D", self.punto(x, y, z), self.dire(*eje), self.dire(*frente))

    def _junta(self, padre, hijos):
        self.m.create_entity("IfcRelAggregates", self.guid(), self.duenio, None, None, padre, hijos)

    def pieza(self, clase, nombre, cuerpo, sitio, planta=1, sistema="", tipo="", datos=None, cantidades=None, clase_dibujo="SweptSolid"):
        """Un elemento con su cuerpo. `datos`: {grupo: {propiedad: (clase IFC, valor)}}."""
        m = self.m
        colocado = m.create_entity("IfcLocalPlacement", None, sitio)
        dibujo = m.create_entity("IfcProductDefinitionShape", None, None, [m.create_entity("IfcShapeRepresentation", self.contexto, "Body", clase_dibujo, cuerpo)]) \
            if cuerpo else None
        e = m.create_entity(clase, GlobalId=self.guid(), OwnerHistory=self.duenio, Name=nombre, ObjectPlacement=colocado, Representation=dibujo)
        if planta in self.plantas:
            self.dentro.setdefault(planta, []).append(e)
        if sistema:
            self.sistemas.setdefault(sistema, []).append(e)
        for grupo, suyos in (datos or {}).items():
            juego = m.create_entity("IfcPropertySet", self.guid(), self.duenio, grupo, None, [
                m.create_entity("IfcPropertySingleValue", n, None, m.create_entity(c, v), None) for n, (c, v) in suyos.items()])
            m.create_entity("IfcRelDefinesByProperties", self.guid(), self.duenio, None, None, [e], juego)
        if cantidades:
            clases = {"Length": "IfcQuantityLength", "NetVolume": "IfcQuantityVolume", "OuterSurfaceArea": "IfcQuantityArea"}
            juego = m.create_entity("IfcElementQuantity", self.guid(), self.duenio, "Qto_BaseQuantities", None, None, [
                m.create_entity(clases[n], n, None, None, float(v)) for n, v in cantidades.items()])
            m.create_entity("IfcRelDefinesByProperties", self.guid(), self.duenio, None, None, [e], juego)
        if tipo:
            self.tipos = getattr(self, "tipos", {})
            if tipo not in self.tipos:
                suya = {"IfcFlowSegment": "IfcDuctSegmentType", "IfcFlowTerminal": "IfcAirTerminalType"}.get(clase, clase.replace("StandardCase", "") + "Type")
                self.tipos[tipo] = (m.create_entity(suya, GlobalId=self.guid(), OwnerHistory=self.duenio, Name=tipo, PredefinedType="NOTDEFINED"), [])
            self.tipos[tipo][1].append(e)
        return e

    def caja(self, clase, nombre, en, medidas, **mas):
        """Una caja recta: `en` es su esquina mas baja."""
        (x, y, z), (dx, dy, dz) = en, medidas
        x, y, z = x + self.cero[0], y + self.cero[1], z + self.cero[2]
        perfil = self.m.create_entity("IfcRectangleProfileDef", "AREA", None, self.m.create_entity("IfcAxis2Placement2D", self.punto(dx / 2, dy / 2), None),
                                      float(dx), float(dy))
        return self.pieza(clase, nombre, [self.m.create_entity("IfcExtrudedAreaSolid", perfil, self.sitio(0, 0, 0), self.dire(0, 0, 1), float(dz))],
                          self.sitio(x, y, z), **mas)

    def tubo(self, clase, nombre, en, diametro, largo, giro=0.0, **mas):
        """Un cilindro tumbado: `en` es el centro de su extremo, `giro` en planta."""
        x, y, z = (a + b for a, b in zip(en, self.cero))
        g = math.radians(giro)
        perfil = self.m.create_entity("IfcCircleProfileDef", "AREA", None, self.m.create_entity("IfcAxis2Placement2D", self.punto(0, 0), None), diametro / 2.0)
        return self.pieza(clase, nombre, [self.m.create_entity("IfcExtrudedAreaSolid", perfil, self.sitio(0, 0, 0), self.dire(0, 0, 1), float(largo))],
                          self.sitio(x, y, z, (math.cos(g), math.sin(g), 0), (0, 0, 1)), **mas)

    def malla(self, clase, nombre, puntos, caras, cerrada=True, en=(0, 0, 0), **mas):
        """Una malla de triangulos (solo IFC4)."""
        lista = self.m.create_entity("IfcCartesianPointList3D", [tuple(map(float, p)) for p in puntos])
        cuerpo = self.m.create_entity("IfcTriangulatedFaceSet", lista, None, cerrada, [tuple(i + 1 for i in c) for c in caras])
        return self.pieza(clase, nombre, [cuerpo], self.sitio(*(a + b for a, b in zip(en, self.cero))), clase_dibujo="Tessellation", **mas)

    def une(self, a, b):
        """Dos piezas conectadas por sus bocas."""
        bocas = []
        for e in (a, b):
            boca = self.m.create_entity("IfcDistributionPort", GlobalId=self.guid(), OwnerHistory=self.duenio, Name="boca")
            self.m.create_entity("IfcRelConnectsPortToElement", self.guid(), self.duenio, None, None, boca, e)
            bocas.append(boca)
        self.m.create_entity("IfcRelConnectsPorts", self.guid(), self.duenio, None, None, bocas[0], bocas[1], None)

    def guarda(self, ruta):
        """Se cierran las relaciones y se escribe."""
        for planta, suyos in self.dentro.items():
            self.m.create_entity("IfcRelContainedInSpatialStructure", self.guid(), self.duenio, None, None, suyos, self.plantas[planta])
        for nombre, suyos in self.sistemas.items():
            sistema = self.m.create_entity("IfcSystem", self.guid(), self.duenio, nombre, None, None)
            self.m.create_entity("IfcRelAssignsToGroup", self.guid(), self.duenio, None, None, suyos, None, sistema)
        for tipo, suyos in getattr(self, "tipos", {}).values():
            self.m.create_entity("IfcRelDefinesByType", self.guid(), self.duenio, None, None, suyos, tipo)
        self.dentro, self.sistemas, self.tipos = {}, {}, {}
        self.m.write(str(ruta))
        return ruta


def cubo(lado=1000.0):
    puntos = [(x, y, z) for x in (0, lado) for y in (0, lado) for z in (0, lado)]
    return puntos, [(0, 1, 3), (0, 3, 2), (4, 7, 5), (4, 6, 7), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def estructura(ruta, cero=(0, 0, 0), **mas):
    """Pilares de 500 x 500 cada 7 m, vigas de 300 x 600 bajo una losa de 200, en tres plantas."""
    o = Obra(semilla=1, cero=cero, **mas)
    for n in (1, 2, 3):
        z = (n - 1) * 3500
        for x in range(4):
            for y in range(3):
                o.caja("IfcColumn", f"P{x + 1}{'ABC'[y]}", (x * 7000 - 250, y * 6000 - 250, z), (500, 500, 3300), planta=n, tipo="Pilar 50x50")
        for y in range(3):
            o.caja("IfcBeam", f"V-{n}{'ABC'[y]}", (-250, y * 6000 - 150, z + 2700), (21500, 300, 600), planta=n, tipo="Viga 30x60",
                   cantidades={"Length": 21500, "NetVolume": 3.87})
        for x in range(4):
            o.caja("IfcBeam", f"V-{n}{x + 1}", (x * 7000 - 150, 150, z + 2700), (300, 11700, 600), planta=n, tipo="Viga 30x60",
                   cantidades={"Length": 11700, "NetVolume": 2.106})
        o.caja("IfcSlab", f"Losa {n}", (-250, -250, z + 3300), (21500, 12500, 200), planta=n)
    return o.guarda(ruta), o


def clima(ruta, cero=(0, 0, 0), baja=0, **mas):
    """Un ducto principal por planta con sus bajantes de aire. En el nivel 2 el principal pasa 50 mm demasiado alto y se mete en
    cuatro vigas; en el 1 pasa a 30 mm por debajo; en el 3 va holgado y su montante cruza la losa del nivel 2."""
    o = Obra(semilla=2, cero=cero, **mas)
    alto = {1: 2270, 2: 2350 - baja, 3: 2000}
    for n in (1, 2, 3):
        z = (n - 1) * 3500 + alto[n]
        datos = {"GELA": {"Caudal": ("IfcReal", 4200.0 - 600 * n), "Material": ("IfcLabel", "Acero galvanizado")}} if n != 3 else \
            {"GELA": {"Caudal": ("IfcReal", 2400.0)}}
        principal = o.caja("IfcDuctSegment", f"Impulsión {n}-01", (1000, 2800, z), (18000, 600, 400), planta=n, sistema=f"Impulsión nivel {n}",
                           tipo="Ducto rectangular", datos=datos, cantidades={"Length": 18000, "OuterSurfaceArea": 36.0})
        for k in range(3):
            ramal = o.tubo("IfcDuctSegment", f"Ramal {n}-0{k + 1}", (4500 + k * 6000, 3400, z + 200), 250, 1600, giro=90, planta=n, sistema=f"Impulsión nivel {n}",
                           tipo="Ducto circular", cantidades={"Length": 1600})
            o.une(principal, ramal)
            o.caja("IfcAirTerminal", f"Difusor {n}-0{k + 1}", (4300 + k * 6000, 5000, z), (400, 400, 100), planta=n, sistema=f"Impulsión nivel {n}",
                   tipo="Difusor 600x600")
    o.caja("IfcDuctSegment", "Montante", (9000, 8000, 5000), (500, 400, 3500), planta=2, sistema="Montante", tipo="Ducto rectangular", cantidades={"Length": 3500})
    return o.guarda(ruta), o
