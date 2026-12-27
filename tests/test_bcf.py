"""Los BCF: lo que se lee de otros, lo que se escribe y lo que se contesta. Sin ningún paquete aparte.

Lo que se vigila: que nada de lo que no se toca cambie al contestar, que el orden de los campos sea el que pide el
formato (un programa lo rechaza si no), que una incidencia que ya existía conserve su identidad, y que un archivo
hecho para hacer daño no pase.
"""
import datetime as dt
import io
import re
import struct
import unittest
import uuid
import zipfile
from unittest import mock
from xml.etree import ElementTree as ET

from nucleo import bcf
from nucleo.errores import Fallo
from tests.apoyo import jpeg, png

DUCTO, VIGA = "0aBcDeFgHiJkLmNoPqRs1$", "3_zYxWvUtSrQpOnMlKjIh2"
GUIA = "11111111-2222-4333-8444-555555555555"
CAMARA = {"ojo": [100000.125, -3.5, 12], "hacia": [0, 1, 0], "arriba": [0, 0, 1], "abre": 60}


def zip_de(piezas, **mas) -> bytes:
    saco = io.BytesIO()
    with zipfile.ZipFile(saco, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, dato in piezas.items():
            z.writestr(nombre, dato, **mas)
    return saco.getvalue()


def piezas(crudo) -> dict:
    with zipfile.ZipFile(io.BytesIO(crudo)) as z:
        return {n: z.read(n) for n in z.namelist()}


def etiquetas(e) -> list[str]:
    return [h.tag.rsplit("}", 1)[-1] for h in e]


VERSION = '<?xml version="1.0"?><Version VersionId="{}"><DetailedVersion>{}</DetailedVersion></Version>'


def bcf21(**mas) -> dict:
    """Como lo escribe otro programa: con sus vistas detras de los comentarios y cosas suyas que LIV no usa."""
    marca = f'''<?xml version="1.0" encoding="utf-8"?>
<Markup xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <Header><File IfcProject="{DUCTO}" isExternal="true"><Filename>Clima.ifc</Filename><Date>2026-12-01T10:00:00Z</Date></File></Header>
  <Topic Guid="{GUIA}" TopicType="Clash" TopicStatus="Active">
    <ReferenceLink>https://ejemplo.test/1</ReferenceLink><Title>Ducto &amp; viga</Title><Priority>High</Priority><Index>7</Index>
    <Labels>Clima</Labels><Labels>Nivel 2</Labels><CreationDate>2026-12-01T10:00:00+01:00</CreationDate>
    <CreationAuthor>ana@ejemplo.test</CreationAuthor><AssignedTo>luis@ejemplo.test</AssignedTo><Stage>Fase 1</Stage>
    <Description>Se cruzan</Description><RelatedTopic Guid="cccccccc-0000-4000-8000-000000000001"/>
  </Topic>
  <Comment Guid="aaaaaaaa-0000-4000-8000-000000000001"><Date>2026-12-02T09:00:00Z</Date><Author>ana@ejemplo.test</Author>
    <Comment>Míralo</Comment><Viewpoint Guid="bbbbbbbb-0000-4000-8000-000000000001"/></Comment>
  <Viewpoints Guid="bbbbbbbb-0000-4000-8000-000000000001"><Viewpoint>mio.bcfv</Viewpoint><Snapshot>mia.png</Snapshot></Viewpoints>
</Markup>'''
    vista = f'''<VisualizationInfo Guid="bbbbbbbb-0000-4000-8000-000000000001"><Components><Selection>
      <Component IfcGuid="{DUCTO}"/><Component IfcGuid="{VIGA}"/><Component IfcGuid="no-es-uno"/><Component IfcGuid="{DUCTO}"/></Selection>
      <Visibility DefaultVisibility="false"/></Components>
      <PerspectiveCamera><CameraViewPoint><X>1</X><Y>2</Y><Z>3</Z></CameraViewPoint><CameraDirection><X>0</X><Y>1</Y><Z>0</Z></CameraDirection>
      <CameraUpVector><X>0</X><Y>0</Y><Z>1</Z></CameraUpVector><FieldOfView>60</FieldOfView></PerspectiveCamera></VisualizationInfo>'''
    return {"bcf.version": VERSION.format("2.1", "2.1"), "project.bcfp": '<ProjectExtension><Project ProjectId="x"><Name>Hospital de Talca</Name>'
            '</Project><ExtensionSchema/></ProjectExtension>', f"{GUIA}/markup.bcf": marca, f"{GUIA}/mio.bcfv": vista, f"{GUIA}/mia.png": png(), **mas}


def bcf30() -> dict:
    marca = f'''<Markup><Header><Files><File IsExternal="false"><Reference>../Clima.ifc</Reference></File></Files></Header>
<Topic Guid="{GUIA}" ServerAssignedId="A-12" TopicType="Clash" TopicStatus="Open"><Title>Uno</Title><Labels><Label>Clima</Label></Labels>
<CreationDate>2026-12-01T10:00:00</CreationDate><CreationAuthor>ana@ejemplo.test</CreationAuthor>
<Viewpoints><ViewPoint Guid="bbbbbbbb-0000-4000-8000-000000000001"><Snapshot>s.jpg</Snapshot></ViewPoint></Viewpoints></Topic></Markup>'''
    return {"bcf.version": '<Version VersionId="3.0"/>', f"{GUIA}/markup.bcf": marca, f"{GUIA}/s.jpg": jpeg()}


class Caso(unittest.TestCase):
    def falla(self, codigo, hace, *args, **kw):
        with self.assertRaises(Fallo) as fallo:
            hace(*args, **kw)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        return str(fallo.exception)


class LeerTests(Caso):
    def test_a_file_from_another_program_is_read_whole(self):
        dado = bcf.lee(zip_de(bcf21()))
        self.assertEqual((dado["version"], dado["proyecto"], dado["sin_leer"]), ("2.1", "Hospital de Talca", 0))
        una, = dado["incidencias"]
        self.assertEqual((una["guid"], una["numero"], una["titulo"], una["clase"], una["estado"], una["prioridad"], una["etapa"], una["asignada"]),
                         (GUIA, "7", "Ducto & viga", "Clash", "Active", "High", "Fase 1", "luis@ejemplo.test"))
        self.assertEqual(una["etiquetas"], ["Clima", "Nivel 2"])
        self.assertEqual(una["objetos"], [DUCTO, VIGA], "ni repetidos ni lo que no es un GUID de IFC")
        self.assertEqual(una["modelos"], ["Clima.ifc"])
        self.assertEqual([(c["quien"], c["dice"]) for c in una["comentarios"]], [("ana@ejemplo.test", "Míralo")])
        self.assertEqual(una["vistas"][0]["camara"], {"ojo": [1, 2, 3], "hacia": [0, 1, 0]})
        self.assertEqual(bcf.imagen(zip_de(bcf21()), una), (png(), "png"))

    def test_version_3_keeps_its_comments_and_views_inside_the_topic(self):
        crudo = zip_de(bcf30())
        una, = bcf.lee(crudo)["incidencias"]
        self.assertEqual((una["numero"], una["etiquetas"], una["modelos"], una["fotos"]), ("A-12", ["Clima"], ["../Clima.ifc"], ["s.jpg"]))
        self.assertEqual(bcf.imagen(crudo, una)[1], "jpeg")

    def test_version_2_says_in_each_object_if_it_is_selected(self):
        vista = (f'<VisualizationInfo><Components><Component IfcGuid="{DUCTO}" Selected="true" Visible="true"/>'
                 f'<Component IfcGuid="{VIGA}" Selected="false" Visible="true"/></Components></VisualizationInfo>')
        marca = f'<Markup><Header/><Topic Guid="{GUIA}" TopicStatus="Open"><Title>De antes</Title></Topic></Markup>'
        una, = bcf.lee(zip_de({"bcf.version": VERSION.format("2.0", "2.0"), f"{GUIA}/markup.bcf": marca, f"{GUIA}/viewpoint.bcfv": vista,
                               f"{GUIA}/snapshot.png": png()}))["incidencias"]
        self.assertEqual(una["objetos"], [DUCTO], "solo la elegida")
        self.assertEqual(una["fotos"], ["snapshot.png"], "sin nombrarlas, valen las de siempre")

    def test_a_broken_card_is_counted_and_the_others_are_read(self):
        otra = str(uuid.uuid4())
        dado = bcf.lee(zip_de(bcf21(**{f"{otra}/markup.bcf": "<Markup><Topic"})))
        self.assertEqual((len(dado["incidencias"]), dado["sin_leer"]), (1, 1))

    def test_what_is_not_a_bcf_is_said_without_a_trace(self):
        self.falla("BCF_ROTO", bcf.lee, b"no soy un zip")
        self.falla("BCF_ROTO", bcf.lee, zip_de({"hola.txt": "nada"}))
        self.assertEqual(bcf.lee(zip_de({"bcf.version": VERSION.format("2.1", "2.1")}))["incidencias"], [], "vacío, pero es un BCF")

    def test_a_picture_that_is_not_there_or_is_not_one_is_said(self):
        malo = bcf21()
        malo[f"{GUIA}/mia.png"] = b"<svg onload=1>"
        una, = bcf.lee(zip_de(malo))["incidencias"]
        self.falla("BCF_FOTO", bcf.imagen, zip_de(malo), una)
        self.falla("BCF_FOTO", bcf.imagen, zip_de(malo), una, 2)


class AtaquesTests(Caso):
    """El archivo lo manda otro."""

    def test_type_declarations_are_refused_in_any_encoding(self):
        bomba = '<!DOCTYPE x [<!ENTITY a "ja"><!ENTITY b SYSTEM "file:///etc/passwd">]><Markup><Topic Guid="1"><Title>&b;</Title></Topic></Markup>'
        for codigo in ("utf-8", "utf-16", "utf-16-le", "utf-16-be"):
            with self.subTest(codigo=codigo):
                self.falla("BCF_RARO", bcf.lee, zip_de(bcf21(**{f"{GUIA}/markup.bcf": bomba.encode(codigo)})))

    def test_huge_pieces_are_refused_even_if_the_header_lies(self):
        with mock.patch.object(bcf, "XML", 5_000):
            gordo = bcf21()
            gordo[f"{GUIA}/markup.bcf"] = "<Markup>" + " " * 6_000 + "</Markup>"
            dado = bcf.lee(zip_de(gordo))
            self.assertEqual((dado["incidencias"], dado["sin_leer"]), ([], 1))
        with mock.patch.object(bcf, "TODO", 1_000):
            self.falla("BCF_GRANDE", bcf.lee, zip_de(bcf21(**{"relleno.bin": b"0" * 2_000})))
        with mock.patch.object(bcf, "PIEZAS", 3):
            self.falla("BCF_GRANDE", bcf.lee, zip_de(bcf21()))
        # La cabecera dice que mide 10 y trae 6000: no se lee mas de lo que cabe.
        crudo = bytearray(zip_de({"a.txt": "0" * 6_000}))
        sitio = crudo.rfind(b"PK\x01\x02")
        crudo[sitio + 24:sitio + 28] = struct.pack("<I", 10)
        with zipfile.ZipFile(io.BytesIO(bytes(crudo))) as saco:
            self.assertEqual(saco.getinfo("a.txt").file_size, 10)
            with self.assertRaises(Fallo):
                bcf._pieza(saco, "a.txt", 100)

    def test_names_that_climb_out_are_never_written_to_disk(self):
        crudo = zip_de(bcf21(**{"../../fuera/markup.bcf": bcf21()[f"{GUIA}/markup.bcf"], "../markup.bcf": "<Markup/>"}))
        with mock.patch("builtins.open", side_effect=AssertionError("ha tocado el disco")):
            self.assertEqual([i["guid"] for i in bcf.lee(crudo)["incidencias"]], [GUIA])


class EscribirTests(Caso):
    def una(self, **mas):
        return {"titulo": "Ducto con viga", "descripcion": "Se meten 50 mm\nen dos sitios", "clase": "Clash", "estado": "Active", "prioridad": "High",
                "asignada": "luis@ejemplo.test", "vence": "2026-12-24", "etiquetas": ["Clima", " ", "Nivel 2"], "comentario": "Bajar 5 cm",
                "objetos": [DUCTO, VIGA, "malo"], "camara": CAMARA, "colores": {"#c62828": [DUCTO]}, "foto": png(),
                "modelos": [{"nombre": "Clima.ifc", "proyecto": DUCTO}, {"nombre": ""}], **mas}

    def test_what_is_written_is_read_back_the_same(self):
        crudo = bcf.escribe([self.una(), {"titulo": ""}], "ana@ejemplo.test", "Hospital de Talca")
        dado = bcf.lee(crudo)
        self.assertEqual((dado["version"], dado["proyecto"], len(dado["incidencias"])), ("2.1", "Hospital de Talca", 2))
        una = next(i for i in dado["incidencias"] if i["numero"] == "1")
        for campo in ("titulo", "descripcion", "clase", "estado", "prioridad", "asignada"):
            self.assertEqual(una[campo], self.una()[campo])
        self.assertEqual((una["etiquetas"], una["objetos"], una["modelos"], una["la_creo"]),
                         (["Clima", "Nivel 2"], [DUCTO, VIGA], ["Clima.ifc"], "ana@ejemplo.test"))
        self.assertTrue(una["vence"].startswith("2026-12-24T23:59:59"), "un día sin hora llega hasta el final del día")
        self.assertEqual(una["comentarios"][0]["dice"], "Bajar 5 cm")
        self.assertEqual(bcf.imagen(crudo, una)[0], png())
        otra = next(i for i in dado["incidencias"] if i["numero"] == "2")
        self.assertEqual((otra["titulo"], otra["clase"], otra["estado"], otra["vistas"]), ("Incidencia 2", "Issue", "Open", []))

    def test_the_order_of_the_fields_is_the_one_the_format_demands(self):
        dentro = piezas(bcf.escribe([self.una(etapa="Fase 1")], "ana@ejemplo.test"))
        marca = ET.fromstring(next(v for n, v in dentro.items() if n.endswith("markup.bcf")))
        self.assertEqual(etiquetas(marca), ["Header", "Topic", "Comment", "Viewpoints"])
        self.assertEqual(etiquetas(marca.find("Topic")), ["Title", "Priority", "Index", "Labels", "Labels", "CreationDate", "CreationAuthor", "DueDate",
                                                          "AssignedTo", "Stage", "Description"])
        self.assertEqual(etiquetas(marca.find("Comment")), ["Date", "Author", "Comment", "Viewpoint"])
        vista = ET.fromstring(next(v for n, v in dentro.items() if n.endswith(".bcfv")))
        self.assertEqual(etiquetas(vista), ["Components", "PerspectiveCamera"])
        self.assertEqual(etiquetas(vista.find("Components")), ["Selection", "Visibility", "Coloring"])
        self.assertEqual(vista.find("Components/Coloring/Color").get("Color"), "C62828", "sin almohadilla y en mayúsculas")
        self.assertEqual(etiquetas(vista.find("PerspectiveCamera")), ["CameraViewPoint", "CameraDirection", "CameraUpVector", "FieldOfView"])
        self.assertEqual(vista.find("PerspectiveCamera/CameraViewPoint/X").text, "100000.125", "a cien kilómetros no se pierden los milímetros")

    def test_the_angle_stays_within_what_the_format_admits(self):
        for abre, sale in ((60, "60"), (120, "60"), (20, "45"), (52.5, "52.5")):
            dentro = piezas(bcf.escribe([self.una(camara={**CAMARA, "abre": abre})], "x"))
            vista = ET.fromstring(next(v for n, v in dentro.items() if n.endswith(".bcfv")))
            self.assertEqual(vista.find("PerspectiveCamera/FieldOfView").text, sale)

    def test_an_issue_that_came_from_elsewhere_keeps_its_identity(self):
        vista, nota = str(uuid.uuid4()), str(uuid.uuid4())
        crudo = bcf.escribe([self.una(guid=GUIA.upper(), numero="31", creada="2026-11-02T08:00:00+01:00", la_creo="marta@ejemplo.test", vista=vista,
                                      foto=jpeg(), camara={"ojo": [0, 0, 9], "hacia": [0, 0, -1], "arriba": [0, 1, 0], "escala": 12.5},
                                      comentario="", comentarios=[
                                          {"guid": nota, "fecha": "2026-11-03T08:00:00Z", "quien": "marta@ejemplo.test", "dice": "Visto", "vista": vista.upper()},
                                          {"guid": "roto", "fecha": "ayer", "quien": "", "dice": "", "vista": ""}])], "LIV")
        una, = bcf.lee(crudo)["incidencias"]
        self.assertEqual((una["guid"], una["numero"], una["creada"], una["la_creo"]), (GUIA, "31", "2026-11-02T08:00:00+01:00", "marta@ejemplo.test"))
        self.assertEqual(una["vistas"][0]["guid"], vista)
        dentro = piezas(crudo)
        self.assertIn(f"{GUIA}/snapshot.jpg", dentro)
        marca = ET.fromstring(dentro[f"{GUIA}/markup.bcf"])
        uno, dos = marca.findall("Comment")
        self.assertEqual((uno.get("Guid"), uno.find("Viewpoint").get("Guid")), (nota, vista))
        self.assertIsNone(dos.find("Viewpoint"))
        self.assertTrue(uuid.UUID(dos.get("Guid")))
        self.assertEqual(dos.find("Author").text, "?")
        camara = ET.fromstring(dentro[f"{GUIA}/viewpoint.bcfv"]).find("OrthogonalCamera")
        self.assertEqual(camara.find("ViewToWorldScale").text, "12.5")

    def test_characters_that_break_an_xml_do_not_reach_it(self):
        malo = "a\x00b\x0b<c> & \ud800 «ñ» 🙂\r\nfin"
        una, = bcf.lee(bcf.escribe([{"titulo": malo, "descripcion": malo, "comentario": malo}], "x"))["incidencias"]
        self.assertEqual(una["descripcion"], "ab<c> &  «ñ» 🙂\nfin")

    def test_a_date_that_is_not_one_is_refused_and_every_date_has_its_zone(self):
        self.falla("BCF_FECHA", bcf.escribe, [self.una(vence="el viernes")], "x")
        marca = next(v for n, v in piezas(bcf.escribe([self.una()], "x")).items() if n.endswith("markup.bcf")).decode()
        for cuando in re.findall(r"<(?:CreationDate|DueDate|Date)>([^<]+)<", marca):
            self.assertRegex(cuando, r"T\d\d:\d\d:\d\d(Z|[+-]\d\d:\d\d)$")
            dt.datetime.fromisoformat(cuando)


def tema(guid, titulo, numero="", estado="Active") -> str:
    return (f'<Markup><Topic Guid="{guid}" TopicStatus="{estado}"><Title>{titulo}</Title>' + (f"<Index>{numero}</Index>" if numero else "")
            + "<CreationDate>2026-12-05T10:00:00Z</CreationDate></Topic></Markup>")


OTRA, TERCERA = (f"{n * 8}-2222-4333-8444-555555555555" for n in "23")


class NumerosTests(Caso):
    """Contestar a la que no era es peor que no contestar."""

    def test_with_numbers_missing_the_place_counts_and_a_doubtful_number_is_asked(self):
        crudo = zip_de(bcf21(**{f"{OTRA}/markup.bcf": tema(OTRA, "Sin número"), f"{TERCERA}/markup.bcf": tema(TERCERA, "Lleva el 2", "2")}))
        fichas = bcf.lee(crudo)["incidencias"]
        self.assertEqual([f["n"] for f in fichas], [1, 2, 3])
        self.assertEqual(fichas[0]["numero"], "7")
        self.assertIn("Di su guid", self.falla("BCF_INCIDENCIA", bcf.responde, crudo, [{"incidencia": "2", "comentario": "x"}], "a"))
        _, hecho = bcf.responde(crudo, [{"incidencia": TERCERA, "comentario": "x"}, {"incidencia": 1, "comentario": "x"}], "a")
        self.assertIn("Lleva el 2", hecho[0])
        self.assertIn("Ducto", hecho[1])

    def test_when_all_have_their_own_number_that_is_the_one(self):
        crudo = zip_de(bcf21(**{f"{OTRA}/markup.bcf": tema(OTRA, "La nueve", "9")}))
        self.assertEqual([f["n"] for f in bcf.lee(crudo)["incidencias"]], [7, 9])
        self.falla("BCF_INCIDENCIA", bcf.responde, crudo, [{"incidencia": "1", "comentario": "x"}], "a")

    def test_a_project_with_its_list_only_takes_what_is_in_it(self):
        listas = ("<Extensions><TopicStatuses><TopicStatus>Open</TopicStatus><TopicStatus>Resolved</TopicStatus></TopicStatuses>"
                  "<Users><User>ana@ejemplo.test</User></Users></Extensions>")
        crudo = zip_de({**bcf30(), "extensions.xml": listas})
        self.assertIn("Admite: Open, Resolved", self.falla("BCF_LISTA", bcf.responde, crudo, [{"incidencia": GUIA, "estado": "Cerrada"}], "a"))
        nuevo, _ = bcf.responde(crudo, [{"incidencia": GUIA, "estado": "resolved"}], "a")
        self.assertEqual(bcf.lee(nuevo)["incidencias"][0]["estado"], "Resolved", "escrito como lo escribe el proyecto")


class DeOtrosTests(Caso):
    """Lo que hacen otros programas y no se puede perder ni entender al revés."""

    def test_a_damaged_view_does_not_take_the_issue_with_it(self):
        una, = bcf.lee(zip_de(bcf21(**{f"{GUIA}/mio.bcfv": "<Visual"})))["incidencias"]
        self.assertEqual((una["titulo"], una["vistas_rotas"], una["objetos"]), ("Ducto & viga", 1, []))

    def test_names_with_accents_written_without_saying_so_are_found(self):
        piezas_ = bcf21()
        piezas_[f"{GUIA}/markup.bcf"] = piezas_[f"{GUIA}/markup.bcf"].replace("mia.png", "cámara.png")
        piezas_[f"{GUIA}/cámara.png"] = piezas_.pop(f"{GUIA}/mia.png")
        crudo = zip_de(piezas_)
        sin_marca = bytearray(crudo)                 # el zip que no avisa de que sus nombres van en UTF-8
        for firma, donde in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            i = sin_marca.find(firma)
            while i >= 0:
                sin_marca[i + donde + 1] &= ~0x08 & 0xFF
                i = sin_marca.find(firma, i + 4)
        self.assertNotEqual(bytes(sin_marca), crudo)
        una, = bcf.lee(bytes(sin_marca))["incidencias"]
        self.assertEqual(bcf.imagen(bytes(sin_marca), una)[1], "png")

    def test_only_what_matters_is_shown_when_it_is_asked_for(self):
        crudo = bcf.escribe([{"titulo": "x", "objetos": [DUCTO], "visibles": [DUCTO, VIGA], "camara": CAMARA}], "a")
        vista = next(v for n, v in piezas(crudo).items() if n.endswith(".bcfv"))
        se_ve = ET.fromstring(vista).find("Components/Visibility")
        self.assertEqual(se_ve.get("DefaultVisibility"), "false")
        self.assertEqual([c.get("IfcGuid") for c in se_ve.find("Exceptions")], [DUCTO, VIGA])
        una, = bcf.lee(crudo)["incidencias"]
        self.assertEqual(una["objetos"], [DUCTO], "lo que solo se ve no es de la incidencia")


class ContestarTests(Caso):
    def test_only_what_is_asked_changes_and_the_rest_comes_out_byte_by_byte(self):
        original = bcf21(**{"otra/markup.bcf": f'<Markup><Topic Guid="{uuid.uuid4()}"><Title>Otra</Title></Topic></Markup>', "suyo.dat": b"\x00\x01"})
        crudo, hecho = bcf.responde(zip_de(original), [{"incidencia": "7", "estado": "Resolved", "comentario": "Ducto bajado 5 cm", "vence": "2026-12-30"}],
                                    "ana@ejemplo.test")
        self.assertEqual(len(hecho), 1)
        self.assertIn("estado: Active → Resolved", hecho[0])
        antes, ahora = piezas(zip_de(original)), piezas(crudo)
        self.assertEqual(list(antes), list(ahora), "las mismas piezas y en el mismo orden")
        self.assertEqual([n for n in antes if antes[n] != ahora[n]], [f"{GUIA}/markup.bcf"])
        marca = ET.fromstring(ahora[f"{GUIA}/markup.bcf"])
        self.assertEqual(etiquetas(marca), ["Header", "Topic", "Comment", "Comment", "Viewpoints"], "el comentario, detrás del último y delante de las vistas")
        tema = marca.find("Topic")
        self.assertEqual(etiquetas(tema), ["ReferenceLink", "Title", "Priority", "Index", "Labels", "Labels", "CreationDate", "CreationAuthor", "ModifiedDate",
                                           "ModifiedAuthor", "DueDate", "AssignedTo", "Stage", "Description", "RelatedTopic"])
        self.assertEqual((tema.get("TopicStatus"), tema.find("ModifiedAuthor").text, tema.find("AssignedTo").text), ("Resolved", "ana@ejemplo.test", "luis@ejemplo.test"))
        una = next(i for i in bcf.lee(crudo)["incidencias"] if i["guid"] == GUIA)
        self.assertEqual([c["dice"] for c in una["comentarios"]], ["Míralo", "Ducto bajado 5 cm"])

    def test_in_version_3_the_comment_goes_inside_and_before_the_views(self):
        crudo, _ = bcf.responde(zip_de(bcf30()), [{"incidencia": GUIA, "comentario": "uno"}, {"incidencia": "A-12", "comentario": "dos"}], "ana@ejemplo.test")
        tema = ET.fromstring(piezas(crudo)[f"{GUIA}/markup.bcf"]).find("Topic")
        self.assertEqual(etiquetas(tema), ["Title", "Labels", "CreationDate", "CreationAuthor", "ModifiedDate", "ModifiedAuthor", "Comments", "Viewpoints"])
        self.assertEqual([c.find("Comment").text for c in tema.find("Comments")], ["uno", "dos"], "dos cambios a la misma se suman")

    def test_what_cannot_be_answered_is_said(self):
        crudo = zip_de(bcf21())
        self.falla("BCF_INCIDENCIA", bcf.responde, crudo, [{"incidencia": "99", "comentario": "x"}], "a")
        self.falla("BCF_NADA", bcf.responde, crudo, [{"incidencia": "7"}], "a")
        viejo = {**bcf21(), "bcf.version": VERSION.format("2.0", "2.0")}
        self.assertIn("Expórtalo como 2.1", self.falla("BCF_VERSION", bcf.responde, zip_de(viejo), [{"incidencia": "7", "comentario": "x"}], "a"))


if __name__ == "__main__":
    unittest.main()
