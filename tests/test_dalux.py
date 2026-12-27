"""Dalux, contra un Dalux de mentira.

Las formas son las de su especificación oficial (DaluxBuild-api 4.16): listas con `items`, `links` y `nextPage`, unas
con {data, links} y otras con la cosa a secas, y «no hay ninguna» dicho con un error 404. Lo que se vigila es que
los números de un informe cuadren, que lo que no se sabe se diga, y que la llave no salga nunca de dalux.com.
"""
import datetime as dt
import io
import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from nucleo import dalux_mcp, llaves, lugar, pc, programas
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, jpeg, llama_a, png

ABRE = dalux_mcp._abre               # la de verdad: la casa de pruebas la tapa
BASE, LLAVE = "https://nodo7.dalux.com/service/api", "llave-de-prueba-0123456789"
HOY = dt.date.today()


def dia(n: int) -> str:
    return (HOY + dt.timedelta(days=n)).isoformat()


def hora(n: int, h: int = 15) -> str:
    return f"{dia(n)}T{h:02d}:00:00Z"


class Papel(io.BytesIO):
    """Lo que devuelve la red."""

    def __init__(self, dato: bytes, cabeceras=None):
        super().__init__(dato)
        self.headers = cabeceras or {}


class Dalux:
    """Contesta por ruta. Un valor puede ser una lista (una hoja), {"hojas": [...]}, un número (ese error) o bytes."""

    def __init__(self, rutas):
        self.rutas, self.pedidos = rutas, []

    def open(self, pedido, timeout=None):
        self.pedidos.append(pedido)
        trozos = urllib.parse.urlsplit(pedido.full_url)
        ruta = urllib.parse.unquote(trozos.path).removeprefix("/service/api")
        dato = self.rutas.get(ruta, 404)
        if isinstance(dato, tuple):
            codigo, cuerpo = dato
            raise urllib.error.HTTPError(pedido.full_url, codigo, "x", {}, io.BytesIO(json.dumps(cuerpo).encode()))
        if isinstance(dato, int):
            raise urllib.error.HTTPError(pedido.full_url, dato, "x", {}, io.BytesIO(b'{"errorCode": "E1", "message": "no"}'))
        if isinstance(dato, bytes):
            return Papel(dato)
        if isinstance(dato, dict) and "hojas" in dato:
            n = int(dict(urllib.parse.parse_qsl(trozos.query)).get("bookmark") or 0)
            propio = f"{BASE}{ruta}" + (f"?bookmark={n}" if n else "")
            lazos = [{"rel": "self", "href": propio}]
            if n + 1 < len(dato["hojas"]):
                lazos.append({"rel": "nextPage", "href": f"{BASE}{ruta}?bookmark={n + 1}"})
            elif dato.get("se_senala"):
                lazos.append({"rel": "nextPage", "href": propio})
            return Papel(json.dumps({"items": dato["hojas"][n], "links": lazos, "metadata": {}}).encode())
        return Papel(json.dumps(dato if isinstance(dato, dict) else {"items": dato, "links": []}).encode())


def d(**dato):
    return {"data": dato, "links": []}


def cambio(tarea, cuando, accion="update", dice="", **campos):
    return {"taskId": tarea, "timestamp": cuando, "action": accion, "description": dice, "fields": campos}


OBRA = "/6.0/projects"
P = "/projects/77"


def rutas():
    """Una obra con seis incidencias, cada una en un caso distinto."""
    return {
        OBRA: [d(projectId="77", projectName="Hospital de Talca", number="2401", type="building", created=hora(-300), address="Calle 1",
                 modules=[{"type": "field", "tier": "pro"}, {"type": "box", "tier": "basic", "restriction": "readOnly"}]),
               d(projectId="78", projectName="Hospital de Curicó", type="building")],
        OBRA + "/77": d(projectId="77"),
        "/1.2" + P + "/users": [{"userId": "u1", "userType": "end_user", "email": "ana@ejemplo.test", "firstName": "Ana", "lastName": "Ruiz", "companyId": "c1"},
                                {"userId": "u2", "firstName": "Luis", "lastName": "Ortega", "companyId": "c2"},
                                {"userId": "api", "userType": "api_identity"}],
        "/3.1" + P + "/companies": [{"companyId": "c1", "name": "Hidrotec"}, {"companyId": "c2", "name": "Constructora Andes"}],
        "/1.0" + P + "/workpackages": [{"workpackageId": "w1", "companyId": "c1", "name": "Clima"}],
        "/5.2" + P + "/tasks": {"hojas": [
            [d(taskId="t1", subject="Ducto golpeado", usage="Task", type={"name": "Defecto"}, number="1", created=hora(-40), createdBy={"userId": "u1"},
               location={"building": {"name": "Torre A"}, "level": {"name": "Nivel 2"}, "drawing": {"name": "CL-02"},
                         "bimObject": {"categoryName": "Ductos", "name": "Ducto 600x400"}},
               userDefinedFields={"items": [{"name": "Disciplina", "values": [{"text": "Clima"}]}]}),
             d(taskId="t2", subject="Falta aislación", usage="Task", type={"name": "Defecto"}, number="2", created=hora(-30))],
            [d(taskId="t3", subject="Aprobar equipo", usage="Approval", number="3", created=hora(-3)),
             d(taskId="t4", subject="Baranda suelta", usage="SafetyIssue", number="4", created=hora(-20)),
             d(taskId="t5", subject="Sin historia", usage="GoodPractice", number="5", created=hora(-2)),
             d(taskId="t6", subject="Aplazada", usage="Task", number="6", created=hora(-25))]]},
        "/3.0" + P + "/tasks/changes": {"se_senala": True, "hojas": [
            # Desordenados a propósito: cuenta la fecha de cada cambio, no el orden en que llegan.
            [cambio("t1", hora(-2), "assign", "Te toca", status="En curso", currentResponsible={"userId": "u2"}, modifiedBy={"userId": "u1"}),
             cambio("t1", hora(-39), "assign", status="Creada", deadline={"value": dia(-5)}, currentResponsible={"userId": "u1"}, modifiedBy={"userId": "u1"}),
             cambio("t2", hora(-29), status="Creada", deadline={"value": dia(-1)}),
             cambio("t2", hora(-20), "complete", "Aislado", status="Cerrada")],
            [cambio("t3", hora(-3), status="Pendiente de aprobar", workpackageId="w1", deadline={"value": dia(10)}),
             cambio("t4", hora(-20), status="Abierta", assignedTo={"roleName": "Prevención"}, title="Baranda suelta en escalera"),
             cambio("t6", hora(-24), status="Abierta", deadline={"value": dia(-10)}),
             cambio("t6", hora(-23), "update", "Se quita el plazo", deadline={"empty": True})]]},
        "/1.1" + P + "/tasks/attachments": [
            {"taskId": "t1", "mediaFile": {"name": "a.png", "fileDownload": f"{BASE}/fotos/1"}, "created": hora(-39)},
            {"taskId": "t1", "mediaFile": {"name": "b.jpg", "fileDownload": "/service/api/fotos/2"}, "created": hora(-2)},
            {"taskId": "t2", "mediaFile": {"name": "c.png", "fileDownload": "https://otro-sitio.test/robo"}, "created": hora(-2)}],
        "/fotos/1": png(), "/fotos/2": jpeg(),
        "/2.3" + P + "/forms": [d(formId="f1", number="10", template={"name": "Protocolo de estanqueidad"}, status="open", created=hora(-9), createdBy={"userId": "u1"}),
                                d(formId="f1", number="10", template={"name": "Protocolo de estanqueidad"}, status="closed", created=hora(-9), modified=hora(-1)),
                                d(formId="f2", number="11", template={"name": "Control de soportes"}, status="open", created=hora(-4)),
                                d(formId="f3", template={"name": "Borrado"}, status="open", deleted=True)],
        "/5.1" + P + "/file_areas": [d(fileAreaId="a1", fileAreaName="Proyecto", fileAreaType="files"), d(fileAreaId="a2", fileAreaName="Compartida")],
        "/5.1" + P + "/file_areas/a1/folders": [d(folderId="r", folderName="Clima"), d(folderId="s", folderName="Modelos", parentFolderId="r")],
        "/5.1" + P + "/file_areas/a2/folders": (404, {"errorCode": "E40402", "message": "No folders"}),
        "/6.1" + P + "/file_areas/a1/files": [
            d(fileId="i1", fileRevisionId="rv3", fileName="Clima.ifc", folderId="s", version="3", fileType="model", fileSize=11, lastModified=dia(-1)),
            d(fileId="i2", fileRevisionId="rv1", fileName="CL-02.pdf", folderId="r", version="1", fileType="drawing", fileSize=5, uploaded=dia(-7)),
            d(fileId="i3", fileRevisionId="rv1", fileName="viejo.pdf", folderId="r", deleted=True),
            d(fileId="i4", fileRevisionId="rv1", fileName="instala.exe", folderId="r", fileSize=2)],
        "/6.1" + P + "/file_areas/a2/files": [d(fileId="i5", fileRevisionId="rv9", fileName="CL-02.pdf", folderId="", version="9", fileType="drawing", fileSize=9)],
        "/2.0" + P + "/file_areas/a1/files/i1/revisions/rv3/content": b"ISO-10303-2",
    }


class Caso(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        llaves.guarda("dalux", base=BASE)
        llaves.pon("dalux", "token", LLAVE)
        self.dalux = Dalux(rutas())
        for parche in (mock.patch.object(dalux_mcp, "_abre", ABRE), mock.patch.object(urllib.request, "build_opener", lambda *a: self.dalux),
                       mock.patch.object(pc, "carpeta", lambda n: self.raiz / "Documentos")):
            parche.start()
            self.addCleanup(parche.stop)

    def falla(self, codigo, hace, *args, **kw):
        with self.assertRaises(Fallo) as fallo:
            hace(*args, **kw)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        self.assertNotIn(LLAVE, str(fallo.exception))
        return str(fallo.exception)

    def otra(self, **cambia):
        """El mismo Dalux con algo cambiado, y sin lo recordado."""
        self.dalux.rutas.update(cambia.pop("rutas", {}))
        dalux_mcp._GUARDADO.clear()


class ObraTests(Caso):
    def test_the_summary_adds_up(self):
        dado = dalux_mcp.resumen("Hospital de Talca")
        self.assertEqual((dado["incidencias"], dado["abiertas"], dado["cerradas"], dado["sin_estado_conocido"]), (6, 4, 1, 1))
        self.assertEqual(dado["abiertas"] + dado["cerradas"] + dado["sin_estado_conocido"], dado["incidencias"])
        self.assertEqual(dado["vencidas"], 1, "t1 pasó su fecha; t2 también, pero está cerrada; a t6 le quitaron el plazo")
        self.assertEqual(dado["por_estado"]["Pendiente de aprobar"], {"cuantas": 1, "cuenta_como": "abierta"}, "«por aprobar» no es aprobada")
        self.assertEqual(dado["por_estado"]["(sin dato)"], {"cuantas": 1, "cuenta_como": "sin estado"})
        self.assertEqual(dado["sin_mover_en_14_dias"], 2, "t4 y t6")
        self.assertEqual(dado["creadas_en_7_dias"], 2)
        self.assertEqual(dado["formularios"], {"cerrado": 1, "abierto": 1}, "el que viene dos veces cuenta una, y el borrado ninguna")
        self.assertIn("fíjate en el nombre del estado", dado["nota"])

    def test_each_issue_is_as_it_is_today(self):
        filas = {f["numero"]: f for f in dalux_mcp.incidencias("talca")["incidencias"]}
        self.assertEqual(list(filas)[0], "1", "las vencidas, primero")
        uno = filas["1"]
        self.assertEqual((uno["estado"], uno["responsable"], uno["empresa"], uno["vence"], uno["vencida"], uno["sitio"], uno["movida"]),
                         ("En curso", "Luis Ortega", "Constructora Andes", dia(-5), True, "Torre A · Nivel 2", dia(-2)))
        self.assertEqual((filas["3"]["empresa"], filas["3"]["clase"]), ("Hidrotec", "aprobación"), "sin responsable, la empresa sale del paquete")
        self.assertEqual((filas["4"]["asunto"], filas["4"]["responsable"]), ("Baranda suelta en escalera", "Prevención"))
        self.assertEqual(filas["5"]["estado"], "desconocido")
        self.assertNotIn("vence", filas["6"])

    def test_filters(self):
        cuales = lambda **f: [i["numero"] for i in dalux_mcp.incidencias("2401", **f)["incidencias"]]      # noqa: E731
        self.assertEqual(cuales(vencidas=True), ["1"])
        self.assertEqual(cuales(estado="cerradas"), ["2"])
        self.assertEqual(cuales(estado="en curso"), ["1"])
        self.assertEqual(cuales(clase="seguridad"), ["4"])
        self.assertEqual(cuales(responsable="andes"), ["1"])
        self.assertEqual(cuales(texto="escalera"), ["4"])
        self.assertEqual(sorted(cuales(desde=dia(-3))), ["1", "3", "5"])
        self.assertEqual(cuales(texto="nada de eso"), [])
        self.falla("DALUX_FECHA", dalux_mcp.incidencias, "2401", desde="ayer")
        dado = dalux_mcp.incidencias("2401", tope=2, salta=2)
        self.assertEqual((dado["cuantas"], len(dado["incidencias"]), dado["quedan"]), (6, 2, 2))

    def test_one_issue_tells_its_story_in_order(self):
        una = dalux_mcp.incidencia("2401", "#1")
        self.assertEqual([h["estado"] for h in una["historia"]], ["Creada", "En curso"])
        self.assertEqual((una["historia"][1]["quien"], una["historia"][1]["responsable"], una["historia"][1]["dice"]), ("Ana Ruiz", "Luis Ortega", "Te toca"))
        self.assertEqual((una["plano"], una["objeto_del_modelo"], una["campos"]), ("CL-02", "Ductos · Ducto 600x400", {"Disciplina": "Clima"}))
        self.assertEqual([f["nombre"] for f in una["fotos"]], ["a.png", "b.jpg"])
        self.assertEqual(dalux_mcp.incidencia("2401", "6")["historia"][1]["vence"], "sin fecha")
        self.falla("DALUX_INCIDENCIA", dalux_mcp.incidencia, "2401", "99")

    def test_the_site_is_found_by_name_number_or_id_and_doubts_are_asked(self):
        for dicho in ("hospital de talca", "2401", "77", "TALCA"):
            self.assertEqual(dalux_mcp._obra(dicho)["projectId"], "77")
        self.assertIn("Hospital de Curicó", self.falla("DALUX_OBRA", dalux_mcp._obra, "hospital"))
        self.falla("DALUX_OBRA", dalux_mcp._obra, "")
        self.falla("DALUX_OBRA", dalux_mcp._obra, "Torre Norte")
        self.assertEqual(dalux_mcp.proyectos()["obras"][0]["modulos"], ["field pro", "box basic (readOnly)"])

    def test_without_the_right_module_the_rest_still_works_and_what_is_missing_is_said(self):
        self.otra(rutas={"/1.2" + P + "/users": 403, "/3.1" + P + "/companies": 403, "/2.3" + P + "/forms": 403})
        dado = dalux_mcp.resumen("77")
        self.assertEqual((dado["incidencias"], dado["formularios"]), (6, "Dalux no deja verlos con esta llave"))
        self.assertIn("Dalux no deja ver quién", dalux_mcp.incidencias("77")["incidencias"][0]["responsable"])
        self.otra(rutas={"/3.0" + P + "/tasks/changes": 403})
        self.falla("DALUX_PERMISO", dalux_mcp.resumen, "77")

    def test_an_empty_site_is_zero_and_not_an_error(self):
        nada = (404, {"errorCode": "E40402", "message": "nothing"})
        self.otra(rutas={"/5.2" + P + "/tasks": nada, "/3.0" + P + "/tasks/changes": nada, "/2.3" + P + "/forms": nada})
        self.assertEqual(dalux_mcp.resumen("77")["incidencias"], 0)
        self.assertEqual(dalux_mcp.incidencias("77")["cuantas"], 0)

    def test_half_a_list_is_never_given(self):
        with mock.patch.object(dalux_mcp, "PLAZO", -1):
            self.assertIn("No te doy media", self.falla("DALUX_LENTO", dalux_mcp.resumen, "77"))
        self.assertFalse([u for u in dalux_mcp._GUARDADO if u.endswith("/tasks")], "ni se queda guardada")

    def test_forms(self):
        dado = dalux_mcp.formularios("77")
        self.assertEqual((dado["cuantos"], dado["por_estado"]), (2, {"cerrado": 1, "abierto": 1}))
        self.assertEqual([f["nombre"] for f in dalux_mcp.formularios("77", estado="abiertos")["formularios"]], ["Control de soportes"])
        self.assertEqual(dalux_mcp.formularios("77", texto="estanqueidad")["cuantos"], 1)

    def test_words_of_a_status(self):
        for texto, es in (("Cerrada", True), ("Closed", True), ("Aprobado", True), ("Completed", True), ("No aprobada", False), ("Pendiente de cierre", False),
                          ("Por aprobar", False), ("Not approved", False), ("En curso", False), ("", None),
                          # Lo que va después de la palabra no la niega; lo que va justo delante, sí.
                          ("Aprobada por ITO", True), ("Cerrada sin observaciones", True), ("No conformidad cerrada", True), ("Approved with comments", True),
                          ("To be approved", False), ("Ready to be closed", False), ("Falta completar", False), ("Esperando ser aprobada", False),
                          ("Parcialmente completada", False), ("Completar", False), ("Finalizar obra", False), ("Pending: approved by site", False)):
            self.assertIs(dalux_mcp.cerrada(texto), es, texto)


class NumerosTests(Caso):
    """Lo que encontró una revisión independiente: números que no cuadraban y cosas que se perdían sin decirlo."""

    def test_an_issue_without_a_known_status_is_neither_open_nor_overdue(self):
        cambios = "/3.0" + P + "/tasks/changes"
        self.dalux.rutas[cambios]["hojas"][1].append(cambio("t5", hora(-2), deadline={"value": dia(-1)}))
        dado = dalux_mcp.resumen("77")
        self.assertEqual((dado["abiertas"], dado["sin_estado_conocido"], dado["vencidas"]), (4, 1, 1))
        for corte in ("clase", "tipo", "empresa", "responsable"):
            self.assertEqual(sum(dado[f"abiertas_por_{corte}"].values()), dado["abiertas"], corte)
        cuales = lambda estado: sorted(i["numero"] for i in dalux_mcp.incidencias("77", estado=estado)["incidencias"])      # noqa: E731
        self.assertEqual((cuales("abiertas"), cuales("desconocido"), cuales("sin estado")), (["1", "3", "4", "6"], ["5"], ["5"]))

    def test_a_status_that_is_not_there_answers_with_the_ones_that_are(self):
        dado = dalux_mcp.incidencias("77", estado="En revisión")
        self.assertEqual(dado["cuantas"], 0)
        self.assertEqual(dado["estados_que_hay"], ["Abierta", "Cerrada", "En curso", "Pendiente de aprobar", "desconocido"])
        self.assertEqual(dalux_mcp.incidencias("77", desde=dia(-3).replace("-", ""))["cuantas"], 3, "20261224 también es una fecha")
        self.assertEqual(dalux_mcp.formularios("77", estado="open")["cuantos"], 1)

    def test_a_long_story_keeps_the_newest_and_says_how_much_is_missing(self):
        largo = "x" * 1400 + " y el plazo se corre al 15 de enero."
        self.dalux.rutas["/3.0" + P + "/tasks/changes"]["hojas"][1] += [cambio("t1", hora(-1, n), dice=f"{n} {largo}") for n in range(1, 21)]
        una = dalux_mcp.incidencia("77", "1")
        self.assertLessEqual(len(json.dumps(una, ensure_ascii=False)), programas.CABE)
        self.assertTrue(una["historia"][-1]["dice"].startswith("20 "))
        self.assertTrue(una["historia"][-1]["dice"].endswith("15 de enero."), "entero")
        self.assertEqual(una["cambios_anteriores"] + len(una["historia"]), 22)
        self.assertEqual(len(una["fotos"]), 2)

    def test_a_long_list_says_what_is_left_and_where_to_go_on(self):
        self.dalux.rutas["/5.2" + P + "/tasks"]["hojas"].append(
            [d(taskId=f"n{n}", subject="Rejilla sin conectar " * 9, usage="Task", number=str(100 + n), created=hora(-3)) for n in range(120)])
        vistas, salta = [], 0
        while True:
            dado = dalux_mcp.incidencias("77", tope=60, salta=salta)
            self.assertLessEqual(len(json.dumps(dado, ensure_ascii=False)), programas.CABE)
            vistas += [i["numero"] for i in dado["incidencias"]]
            self.assertEqual(dado.get("quedan", 0), 126 - len(vistas))
            if "sigue_en" not in dado:
                break
            salta = int(dado["sigue_en"].split()[1])
        self.assertEqual((len(vistas), len(set(vistas))), (126, 126), "ninguna se pierde ni se repite")

    def test_no_photos_and_photos_that_cannot_be_seen_are_different(self):
        self.otra(rutas={"/1.1" + P + "/tasks/attachments": 403})
        self.assertIn("no sé si tiene", dalux_mcp.incidencia("77", "1")["fotos"])
        self.assertIn("no sé si tiene", self.falla("DALUX_FOTO", dalux_mcp.foto, "77", "1"))

    def test_an_issue_that_moved_shows_the_drawing_of_the_new_place(self):
        cambios = self.dalux.rutas["/3.0" + P + "/tasks/changes"]["hojas"][1]
        nuevo = {"building": {"name": "Torre B"}, "drawing": {"name": "CL-33"}, "bimObject": {"name": "Ducto 400x300"}}
        cambios.append(cambio("t1", hora(-1), location={"value": nuevo}))
        una = dalux_mcp.incidencia("77", "1")
        self.assertEqual((una["sitio"], una["plano"], una["objeto_del_modelo"]), ("Torre B", "CL-33", "Ducto 400x300"))
        cambios.append(cambio("t1", hora(0, 0), location={"empty": True}))
        dalux_mcp._GUARDADO.clear()
        una = dalux_mcp.incidencia("77", "1")
        self.assertFalse({"sitio", "plano", "objeto_del_modelo"} & set(una))

    def test_a_field_that_points_at_a_person_says_who_and_the_role_is_told(self):
        tarea = self.dalux.rutas["/5.2" + P + "/tasks"]["hojas"][0][0]["data"]
        tarea["userDefinedFields"]["items"] += [{"name": "Inspector", "values": [{"relation": {"userId": "u2"}}]},
                                                {"name": "Contratista", "values": [{"relation": {"companyId": "c1"}}]}]
        self.assertEqual(dalux_mcp.incidencia("77", "1")["campos"], {"Disciplina": "Clima", "Inspector": "Luis Ortega", "Contratista": "Hidrotec"})
        self.assertEqual(dalux_mcp.incidencia("77", "4")["historia"][0]["a"], "Prevención")

    def test_checking_the_connection_really_asks(self):
        dalux_mcp.proyectos()
        self.dalux.rutas[OBRA] = 401
        self.falla("DALUX_LLAVE", dalux_mcp.proyectos)


class LlaveTests(Caso):
    """La llave viaja en una cabecera y solo a dalux.com."""

    def test_every_request_is_a_get_with_the_key_in_a_header_that_does_not_travel_on(self):
        dalux_mcp.resumen("77")
        self.assertGreater(len(self.dalux.pedidos), 8)
        for pedido in self.dalux.pedidos:
            self.assertEqual((pedido.get_method(), pedido.unredirected_hdrs.get("X-api-key")), ("GET", LLAVE))
            self.assertNotIn(LLAVE, pedido.full_url)
            self.assertNotIn(LLAVE, str(pedido.headers))

    def test_a_jump_to_another_place_goes_without_the_key(self):
        salto, pedido = dalux_mcp._Salto(), urllib.request.Request(BASE + "/x")
        pedido.add_unredirected_header("X-API-KEY", LLAVE)
        fuera = salto.redirect_request(pedido, None, 302, "", {}, "https://almacen.ejemplo.test/x?firma=1")
        self.assertNotIn(LLAVE, str(fuera.headers) + str(fuera.unredirected_hdrs))
        dentro = salto.redirect_request(pedido, None, 302, "", {}, "https://otro.dalux.com/x")
        self.assertEqual(dentro.unredirected_hdrs.get("X-api-key"), LLAVE)
        self.falla("DALUX_SALTO", salto.redirect_request, pedido, None, 302, "", {}, "http://nodo7.dalux.com/x")

    def test_a_download_link_to_another_place_is_not_opened(self):
        antes = len(self.dalux.pedidos)
        self.falla("DALUX_SALTO", dalux_mcp.foto, "77", "2")
        self.assertFalse([p for p in self.dalux.pedidos[antes:] if "otro-sitio" in p.full_url])

    def test_only_addresses_of_dalux_are_taken(self):
        self.assertEqual(dalux_mcp.direccion(" nodo7.dalux.com/service/api/ "), BASE)
        self.assertEqual(dalux_mcp.direccion(BASE + "/6.0/projects?x=1"), BASE, "si la copian con un servicio detrás")
        for mala in ("", "https://dalux.com.malo.test/api", "http://nodo7.dalux.com/api", "https://malo.test/dalux.com", "https://yo:clave@nodo7.dalux.com/api",
                     "https://nodo7.dalux.com:8443/api", "https://dalux.com"):
            self.falla("DALUX_DIRECCION", dalux_mcp.direccion, mala)

    def test_every_answer_of_dalux_is_put_in_words(self):
        for codigo, nuestro, dice in ((401, "DALUX_LLAVE", "no acepta la llave"), (403, "DALUX_PERMISO", "le falta el módulo"), (429, "DALUX_DESPACIO", "más despacio"),
                                      (500, "DALUX_ERROR", "error 500")):
            self.otra(rutas={OBRA: codigo})
            self.assertIn(dice, self.falla(nuestro, dalux_mcp.proyectos))
        self.otra(rutas={OBRA: b"<html>entra</html>"})
        self.falla("DALUX_RARO", dalux_mcp.proyectos)

    def test_the_address_of_another_company_is_noticed(self):
        self.otra(rutas={OBRA + "/77": 404})
        self.assertIn("no es la de tu empresa", self.falla("DALUX_DIRECCION", dalux_mcp.proyectos))


class ArchivosTests(Caso):
    def test_files_come_with_their_folder_and_version_and_without_the_deleted(self):
        dado = dalux_mcp.los_archivos("77")
        self.assertEqual((dado["cuantos"], dado["areas"]), (4, ["Proyecto", "Compartida"]))
        modelo, = dalux_mcp.los_archivos("77", clase="modelos")["archivos"]
        self.assertEqual((modelo["nombre"], modelo["carpeta"], modelo["version"], modelo["clase"]), ("Clima.ifc", "Clima / Modelos", "3", "modelo"))
        self.assertEqual(dalux_mcp.los_archivos("77", area="compartida", texto="cl-02")["cuantos"], 1)
        self.assertIn("Proyecto; Compartida", self.falla("DALUX_AREA", dalux_mcp.los_archivos, "77", area="otra"))

    def test_a_file_is_kept_in_its_folder_and_never_over_another(self):
        uno, dos = dalux_mcp.bajar("77", "clima.ifc"), dalux_mcp.bajar("77", "i1")
        self.assertEqual(Path(uno["guardado_en"]), self.raiz / "Documentos" / "LIV" / "Dalux" / "Hospital de Talca" / "Clima.ifc")
        self.assertEqual((Path(dos["guardado_en"]).name, uno["version"]), ("Clima (2).ifc", "3"))
        self.assertEqual(Path(uno["guardado_en"]).read_bytes(), b"ISO-10303-2")

    def test_a_half_download_an_executable_and_a_repeated_name_are_not_kept(self):
        self.dalux.rutas["/2.0" + P + "/file_areas/a1/files/i1/revisions/rv3/content"] = b"ISO"
        self.assertIn("a medias", self.falla("DALUX_MEDIAS", dalux_mcp.bajar, "77", "i1"))
        self.assertEqual([p for p in (self.raiz / "Documentos").rglob("*") if p.is_file()], [])
        self.falla("DALUX_PELIGRO", dalux_mcp.bajar, "77", "instala.exe")
        self.assertIn("Di cuál con su id", self.falla("DALUX_ARCHIVO", dalux_mcp.bajar, "77", "CL-02.pdf"))
        self.falla("DALUX_ARCHIVO", dalux_mcp.bajar, "77", "no-esta.pdf")

    def test_what_arrives_cut_is_not_taken_for_good_even_if_nobody_said_its_size(self):
        """El cliente HTTP de Python no avisa: devuelve lo que ha llegado, y `length` dice lo que faltaba."""
        class Cortado(Papel):
            length = 700
        ruta, lista = "/2.0" + P + "/file_areas/a1/files/i1/revisions/rv3/content", "/6.1" + P + "/file_areas/a1/files"
        del self.dalux.rutas[lista][0]["data"]["fileSize"]
        abre = self.dalux.open
        cortadas = (ruta, "/fotos/1")
        with mock.patch.object(self.dalux, "open", lambda p, timeout=None: Cortado(png()) if p.full_url.endswith(cortadas) else abre(p, timeout)):
            self.falla("DALUX_MEDIAS", dalux_mcp.bajar, "77", "i1")
            self.falla("DALUX_MEDIAS", dalux_mcp.foto, "77", "1")

        class Mudo(Papel):
            def read(self, n=-1):
                raise TimeoutError
        with mock.patch.object(self.dalux, "open", lambda p, timeout=None: Mudo(b"") if p.full_url.endswith(cortadas) else abre(p, timeout)):
            self.assertIn("no lo he guardado", self.falla("DALUX_RED", dalux_mcp.bajar, "77", "i1"))
            self.falla("DALUX_RED", dalux_mcp.foto, "77", "1")
        self.assertEqual([p for p in (self.raiz / "Documentos").rglob("*") if p.is_file()], [])

    def test_two_at_once_with_the_same_name_end_in_two_files(self):
        lista = self.dalux.rutas["/6.1" + P + "/file_areas/a2/files"]
        lista.append(d(fileId="i6", fileRevisionId="r", fileName="Clima.ifc", folderId="", fileSize=11))
        self.dalux.rutas["/2.0" + P + "/file_areas/a2/files/i6/revisions/r/content"] = b"otro modelo"
        dado, hilos = {}, []
        for cual in ("i1", "i6") * 3:
            hilos.append(threading.Thread(target=lambda c=cual, n=len(hilos): dado.__setitem__(n, (c, dalux_mcp.bajar("77", c)["guardado_en"]))))
        [h.start() for h in hilos]
        [h.join(20) for h in hilos]
        self.assertEqual(len({ruta for _, ruta in dado.values()}), 6)
        for cual, ruta in dado.values():
            self.assertEqual(Path(ruta).read_bytes(), b"ISO-10303-2" if cual == "i1" else b"otro modelo")
        self.assertEqual(list((self.raiz / "Documentos").rglob("*.parte")), [])

    def test_the_half_done_file_of_another_download_can_vanish_while_it_is_looked_at(self):
        with mock.patch.object(Path, "glob", lambda carpeta, _p: [carpeta / "bajando-de-otra.parte"]):
            self.assertTrue(Path(dalux_mcp.bajar("77", "i1")["guardado_en"]).is_file())

    def test_a_long_name_keeps_its_extension(self):
        self.dalux.rutas["/6.1" + P + "/file_areas/a1/files"][0]["data"]["fileName"] = "Modelo de climatización " * 7 + "Rev C03.ifc"
        self.assertTrue(dalux_mcp.bajar("77", "i1")["guardado_en"].endswith(".ifc"))
        self.dalux.rutas["/6.1" + P + "/file_areas/a1/files"][0]["data"]["fileName"] = "x" * 130 + ".exe"
        dalux_mcp._GUARDADO.clear()
        self.falla("DALUX_PELIGRO", dalux_mcp.bajar, "77", "i1")

    def test_pictures(self):
        self.assertEqual(dalux_mcp.foto("77", "1"), (png(), "png"))
        self.assertEqual(dalux_mcp.foto("77", "1", 2)[1], "jpeg", "la dirección a medias se completa")
        self.falla("DALUX_FOTO", dalux_mcp.foto, "77", "1", 3)
        self.falla("DALUX_FOTO", dalux_mcp.foto, "77", "3")
        self.otra(rutas={"/fotos/1": b"%PDF-1.7"})
        self.falla("DALUX_FOTO", dalux_mcp.foto, "77", "1")


class HerramientasTests(Caso):
    def test_every_tool_passes_each_field_to_its_place(self):
        try:
            su = dalux_mcp.servidor()
        except ImportError:
            self.skipTest("falta el paquete mcp")
        usa = lambda que, **datos: llama_a(su, que, **datos)      # noqa: E731
        numeros = lambda **f: [i["numero"] for i in usa("incidencias", proyecto="77", **f)["incidencias"]]      # noqa: E731
        self.assertEqual(len(usa("proyectos")["obras"]), 2)
        self.assertEqual(usa("resumen", proyecto="talca")["incidencias"], 6)
        self.assertEqual((numeros(estado="cerradas"), numeros(clase="seguridad"), numeros(responsable="andes"), numeros(texto="escalera"), numeros(vencidas=True)),
                         (["2"], ["4"], ["1"], ["4"], ["1"]))
        self.assertEqual((sorted(numeros(desde=dia(-3))), len(numeros(tope=2)), len(numeros(salta=5))), (["1", "3", "5"], 2, 1))
        self.assertEqual(len(usa("incidencia", proyecto="77", numero="1")["historia"]), 2)
        self.assertEqual(usa("foto", proyecto="77", numero="1", cual=2), (jpeg(), "image/jpeg"))
        self.assertEqual((usa("formularios", proyecto="77", estado="abierto")["cuantos"], usa("formularios", proyecto="77", texto="estanqueidad")["cuantos"]), (1, 1))
        archivos_ = lambda **f: usa("archivos", proyecto="77", **f)["cuantos"]      # noqa: E731
        self.assertEqual((archivos_(texto="cl-02"), archivos_(area="compartida"), archivos_(carpeta="modelos"), archivos_(clase="plano")), (2, 1, 1, 2))
        self.assertTrue(usa("bajar_archivo", proyecto="77", archivo="Clima.ifc")["guardado_en"].endswith("Clima.ifc"))


class PanelTests(Caso):
    """Desde la ventana: la dirección y la llave, juntas."""

    def test_both_things_are_asked_for_and_the_key_is_kept_encrypted(self):
        llaves.olvida("dalux")
        p = programas.POR_ID["dalux"]
        self.assertEqual(programas.falta(p), "token")
        with mock.patch.object(programas, "conecta"):
            for malo in ({"base": BASE, "token": ""}, {"base": BASE, "token": "con espacios no"}, {"base": "https://malo.test", "token": LLAVE}):
                with self.assertRaises(Fallo):
                    programas.desde_ventana({"programa": "dalux", "hace": "llave", **malo})
            self.assertEqual(programas.falta(p), "token")
            programas.desde_ventana({"programa": "dalux", "hace": "llave", "base": BASE, "token": LLAVE})
        self.assertEqual((programas.falta(p), llaves.saca("dalux", "token")), ("", LLAVE))
        fila = programas._fila(p)
        self.assertEqual(fila["carpeta"], "nodo7.dalux.com/service/api")
        self.assertNotIn(LLAVE, json.dumps(programas.panel()) + lugar.CONEXIONES.read_text(encoding="utf-8"))
        self.assertIn("identidades de API", programas.desconecta(p))
        self.assertFalse(llaves.hay("dalux", "token"))
        self.assertEqual(llaves.lee("dalux").get("base"), BASE, "la dirección no es un secreto: se queda")

    def test_there_is_nothing_that_looks_like_writing_in_dalux(self):
        try:
            import asyncio
            from mcp.server.mcpserver import MCPServer
        except ImportError:
            self.skipTest("falta el paquete mcp")
        su = dalux_mcp.servidor()
        self.assertIsInstance(su, MCPServer)
        todas = asyncio.run(su.list_tools())
        self.assertEqual({t.name for t in todas if not t.annotations.read_only_hint}, {"bajar_archivo"})
        self.assertEqual({t.name for t in todas} - {"bajar_archivo"}, set(programas.POR_ID["dalux"].lee))


if __name__ == "__main__":
    unittest.main()
